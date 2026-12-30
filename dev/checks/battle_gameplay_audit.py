"""The rules of a battle on the map: what every order leaves in the memory, held against the ROM."""

from __future__ import annotations

import hashlib
import os
import re
import sys
import zlib
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

import game_data_ready  # the folder of the game on the path, and its data there
import assets
import audit_result
import run_game as runner


ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(assets.default_asset_dir())

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from rotk_game.data.localization import set_language  # noqa: E402
from rotk_game.data.rom_rng import rng  # noqa: E402
from rotk_game.data import scenario_data as scenario_data_module  # noqa: E402
from rotk_game.data import battle_contact as battle_contact_module  # noqa: E402
from rotk_game.data import battle_ending as battle_ending_module  # noqa: E402
from rotk_game.data import battle_init as battle_init_module  # noqa: E402
from rotk_game.data import battle_loop as battle_loop_module  # noqa: E402
from rotk_game.data import battle_move as battle_move_module  # noqa: E402
from rotk_game.data import battle_opening as battle_opening_module  # noqa: E402
from rotk_game.data import battle_player as battle_player_module  # noqa: E402
from rotk_game.data import battle_orders as battle_orders_module  # noqa: E402
from rotk_game.data import battle_records  # noqa: E402
from rotk_game.data import battle_route as battle_route_module  # noqa: E402
from rotk_game.data import battle_scene as battle_scene_module  # noqa: E402
from rotk_game.data import battle_units as battle_units_module  # noqa: E402
from rotk_game.data import console_memory  # noqa: E402
from rotk_game.data.structures import CUSTOM_PROFILES_02019A74, FIRST_CUSTOM_PROFILE, LAST_PROFILE, PROFILE_SIZE  # noqa: E402
from rotk_game.game import commands as commands_module  # noqa: E402
from rotk_game.data.battle_contact import (  # noqa: E402
    gba_battle_combat_power_core,
    GBA_BATTLE_CONFUSION_STATUS_BIT,
    may_use_fire_0802c31c,
    gba_battle_cell_position_base,
    gba_battle_ranged_after_hit_tail_0802a2d0,
    gba_battle_apply_catapult_bombard,
    gba_battle_apply_direct_assault,
    gba_battle_apply_fire_arrow,
    gba_battle_apply_ranged_attack,
)
from rotk_game.data.battle_route import gba_battle_project_neighbor, gba_battle_route_direction_order  # noqa: E402
from rotk_game.data.battle_terrain import (  # noqa: E402
    GBA_BATTLE_CELL_COUNT,
    GBA_BATTLE_HEIGHT,
    GBA_BATTLE_WIDTH,
    gba_battle_cell_index,
    gba_battle_hex_distance,
    gba_battle_low_code_at,
)
from rotk_game.data.battle_loop import (  # noqa: E402
    GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_BIT,
)


GBA_ROM_BASE = 0x08000000
GBA_ROM_ANCHOR_SIZE = 0x40
GBA_ROM_PATH = audit_result.LocalRom()
GBA_BATTLE_COM_ROM_ANCHOR_SHA256 = {
    "080B9EC8_scene_main_loop": (0x080B9EC8, "8fd0658f28275ff56f351be54871221f93629c29d9447b77ac78ce453e7d1bba"),
    "08034270_round_runner": (0x08034270, "38318d287e7a42f292ec1be049e75335dc8820613b31656544f4aa4ef7b2d9f2"),
    "0802F7B4_target_chooser": (0x0802F7B4, "ca6feed84e56df23787c2eb455b831c211b591ae3b64f8cd23f0e8adf5400b95"),
    "08028CF0_normal_attack": (0x08028CF0, "b69e54885ce05545584daecf37b38febf1af5f94bf6236d8bf7e6466aee7f518"),
    "0803090C_move_exec": (0x0803090C, "ceae9f8e58c0dd0d7216006850fec689fc78833e8e1a842f2627b6fc02895e5e"),
    "08022FA8_root_strategy_ladder": (0x08022FA8, "445457c0a1a656b03dda8929ae549227974176a41550b5637c1221ccc58af1b4"),
    "08022B60_self_preservation_precheck": (0x08022B60, "23d9a3a3f10dcaab99a2808b222e71e4d1f471bf6417d86c6084a765f7388e87"),
    "08024ACC_nearby_pressure_picker": (0x08024ACC, "8e234221772b4dc4d7ef7686fca491017d92d2bb1011e4ea14dfe8918f03ce2e"),
    "080248E4_weak_adjacent_picker": (0x080248E4, "8f496c988c491a0e903f3c8541527494cb659013898e391177096ac7cf601027"),
    "08023E34_weak_adjacent_callback": (0x08023E34, "867c30c0a19895ad943e9d1c8ae23157ee5a7687c52a7dea0430b7d899fe8638"),
    "08024A5C_strong_target_picker": (0x08024A5C, "b8ff254d9c5c5f88d91e42780acb27f5c3df3dbb3246c9f1de91d1cf7f69c600"),
    "08025F30_move_to_escape": (0x08025F30, "fd57d7a9a77f6b5b1129eabad7e6b5eac55755b565f5621724291c88b55747f9"),
    "0802646C_run_away": (0x0802646C, "e5423fba675e6a3d4ed0a05f24c7adcd16a263fc2685d7923b8c567077bd4473"),
    "08022E78_current_cell_precheck": (0x08022E78, "90a52ea04340ac02ab43c77c62c74e9fa1cd5c0af7470d0118787aa7f851daee"),
    "080260CC_relocation_selector": (0x080260CC, "c463831b8580125030cc33fff200a86658d75cd9f8deafc81e6c52610a007d69"),
    "08030F44_auto_move_executor": (0x08030F44, "c5702b8f0e54b696410ec3a089b0a959beb72a357e2eb9dd071b30d714fbb5ec"),
    "08022EE4_targeted_defection_precheck": (0x08022EE4, "bf6f5b6fca80b04e44b1af8f8cca799c28ce9027e926bc4d41ae115de54f7c6b"),
    "08031CA8_defection_resolve": (0x08031CA8, "9289cdd0d51c87c0e21ed7d2d169e8e73b0ed7be801c2afa61bfa550ed268400"),
    "080311A4_fire_clear_wrapper": (0x080311A4, "79d2de64c1548eb3d61f2a66f109dc18a2ce97b08a4752817e8526c20f18d922"),
    "0802231C_def_top_ladder": (0x0802231C, "c403f694dd9443b4488d6d9299dff5160baea887de759f147c12789fb1bfc72e"),
    "08022570_def_zako_ladder": (0x08022570, "65fa8a7af9f488f520b0d4ab0a2e5d1effbf0713ada4dbcc59cb76854fe9038d"),
    "080227EC_off_top_ladder": (0x080227EC, "445a61c9051fa05cd477a484079aaaa766df64230d4d740f031f3edcaca6fbed"),
    "080228F8_off_zako_ladder": (0x080228F8, "68b7e252dd67a47562326b5e2ba9cb990280625df70b7c050d2c0d69d4b84b5d"),
    "080277E4_appear_bushou_selector": (0x080277E4, "5401a52e7b3f32321901c4a9ea5821720b001a82bce984844c2f7bdcadbb145d"),
    "08026590_make_away_wrapper": (0x08026590, "7ca2fd288e218ca0671d929c75914cbd7a62c110228295b3f41a72f2fc9cdc71"),
    "080481D0_deploy_special_probe": (0x080481D0, "b05223d39a05ac5a7a29f76c6ff7ca3a953384e668c517b9b391beb0be37d8e3"),
    "0804DB74_deploy_special_collector": (0x0804DB74, "f369a4ba7157e5a8a0934f416e4b9f4bf4794973b685883c2fca0779647cdbf2"),
    "08058BAC_shared_retreat_result_apply": (0x08058BAC, "3a11f642e5505d5a4be6b3c637ca02f950ee3aa90bf193317baae6c037e383bd"),
    "08058D70_all_army_retreat_followup": (0x08058D70, "67470ea41d23efc7319d36807d8ffaaee156d93ef4bb08f8a7e740d419ae24c6"),
    "08057F54_same_side_non_primary_retreat": (0x08057F54, "f79eb58c771766c964a850cca4c1fc1a72cb02f2800f9fa6a1cdec08a223df35"),
    "08057AA8_retreat_city_apply_selector": (0x08057AA8, "bc0b88ef30fb1666d8ddf71991f2432c7a85c4d3c2225da44348dcd4b395168c"),
    "08057944_retreat_city_auto_picker": (0x08057944, "6abe77f3189ec2d18a3ae4dd3700f3be8c546e106f1d5f2e074c78c1b612a7da"),
    "0805746C_retreat_officer_city_apply": (0x0805746C, "e338161b2ae0dc676a98091accb036d3a6f181485b9b162906aac6d4674202d4"),
    "0805EA54_battle_officer_strategic_settlement": (0x0805EA54, "fe17981c8a4d37876d163b4a51d6a246386acb809ec543c06a1440710ca50ae6"),
    "0808B7C4_capture_city_owned_chain_clear": (0x0808B7C4, "3cd8b55892960e9b6cf0646b2c0e7636a6a017d9a527812f4a368805f42c322c"),
    "0805EE54_capture_city_officer_remove": (0x0805EE54, "39939492d983a49ee855bb19b9b8ea05fa47ed1eaf5fb746813672c56495d505"),
    "080097AC_simple_owned_chain_remove": (0x080097AC, "eda265c254a8978309769a4141b90af84fa5ad68096ae690a189c2bb92d3ae83"),
    "08097734_war_prelaunch_selected_scan": (0x08097734, "47259f70a1402329a6a2a3173d9fa7537d487ea29fa8ddebf0353c31860cebe1"),
    "08057130_retreat_pursuit_supply_transfer": (0x08057130, "6930a10672eb0089080dbd774ec4ba85ba1f7a96ce7fca297daab03574de0d28"),
    "080571C8_retreat_pursuit_damage_apply": (0x080571C8, "351aee1943c77b68a144f13b8d0bab4fe9919aa0281809fc8c9a7d1054b3d20f"),
    "0805CAA8_retreat_destination_predicate": (0x0805CAA8, "f3e66d62418caba00a541d66a2794bcc784fa07e37104c357349f243b157e436"),
    "0804D1D4_initial_weather_seed": (0x0804D1D4, "9efb1c488295d072154ddb8abafac2ace417c111525033b78cceb73a578259b8"),
    "08033100_natural_weather": (0x08033100, "295271eddad4344729b0e0df1e97543257732fe44244343fd24dd6aacebeabbd"),
    "080331C0_natural_wind": (0x080331C0, "3eaa188efe5db2a2a0417182cf17e84ae7ab4c996fe6ad15a7458415eb7e3f66"),
    "08033038_weather_wind_lock_expiry": (0x08033038, "2ff2cd9651f4acbe63b6cc41f51579422550f2739fe1883ce3ba619840dc66aa"),
    "08047268_weather_visual_refresh": (0x08047268, "e58d094d429084e7bbb1481d14e01cfbb8582e20f820bbb3f15945fc4a6baf48"),
    "0803D228_weather_redraw": (0x0803D228, "4a4b7a1a860155773eb99c07d8c8e555f63620752aa8c8ff329a866a328e278f"),
    "08047200_wind_visual_refresh": (0x08047200, "5600233677acb31aad66c75c6476b377558d18850d8bb39868d92a38123e5d44"),
    "0803D2E8_wind_redraw": (0x0803D2E8, "13ee9e6e3ee414d835b2c514ff972820d8bfcb844be4038fb062f606cb4e3a35"),
    "080553BC_weather_apply": (0x080553BC, "17b91b8dd21fc275bb4914709153e04069ef53aa5068367d53e32259e58a9f73"),
    "08055698_wind_apply": (0x08055698, "9b3a0fc06bfec0a81e65d73dd9c4615cf16200069287915689864afc6c164087"),
    "080551F0_weather_wind_selector": (0x080551F0, "7c50ed5c8fac1f09b443190a891a4657086e49d8e92a60c37c34e345a838dee4"),
    "08055348_weather_selector_wrapper": (0x08055348, "c36fa0623bc8a735842e6fbe305c84783a62b17bf1660990d224e8ddf8ec7c42"),
    "08055568_wind_selector_wrapper": (0x08055568, "2a3b026b4730268e816702f6008a98a9513f47e07212014941f09813bb4ee2ec"),
    "080550F4_weather_wind_success_gate": (0x080550F4, "4596d56d9e310a8c9a742dda7d8e8d919f3c6944ff71203f0b0da4b69b07853a"),
    "08055394_weather_success_gate_wrapper": (0x08055394, "270ca96dfb33fd55a2d7165883c004a7a3e04a185ca5897e0d4712aae5015528"),
    "08055580_wind_success_gate_wrapper": (0x08055580, "5bce2d23960f68f004bd2ba28707bdd65d4075ed92b1838ed1a8c8d935d05b6c"),
    "08055464_weather_top_apply": (0x08055464, "1e5adb674a64b5c2b327ca356b76fded2c1e4e300ecc89572c70024ba810bb32"),
    "08055798_wind_top_apply": (0x08055798, "22dc379fd8957ac6e6856972ffaea6c60f163a2ccea1f12d5faa1ad95df2a50e"),
    "0804DD10_weather_member_collector": (0x0804DD10, "b6818a006640337c53e5c3c7a1d24f1fa703ae418df97d65a868bd77dda3c9f4"),
    "0804DD3C_wind_member_collector": (0x0804DD3C, "2dcc09a88042328045d0097d294c9ba9c3bc6ae70f906d805e0d0111976c0d30"),
    "0805B200_weather_wind_wait_setter": (0x0805B200, "d99652e83c8c1d1ae582c099d01c5cb8d9c4567f9b7b26db01a48c712ab89346"),
    "08023C08_direction_atlas_reload": (0x08023C08, "c1d12665c52c4375eb273ad8a48c6ac5d73813e9144dc05bd50a59c8622a3315"),
    "08023A4C_direction_atlas_randomize": (0x08023A4C, "f1d901deebc22d2be43f7bc3cf89a071c88fd31e140be81c3cd4d9444db73786"),
    "0802F754_post_step_contact": (0x0802F754, "2af90d4b9f3d52afca860e404247f5933f0ebf34fdd7c2bcfbe79f504faf2f61"),
    "0802F690_engineering_hazard_apply": (0x0802F690, "2632e8b1622930b60c4a137bfbe8853949a2489515f2a051676477121d7f1769"),
    "0802A539_ranged_apply": (0x0802A539, "3875615df5036674b099ea6d0157cd2cfc64a5f5d83c8c69bccdc8f30795c4fb"),
    "0802C1E4_ranged_availability": (0x0802C1E4, "3d478ac245ba742b59272658fa389cd0f74cd7273620d082a3c884582ccf0847"),
    "0802B621_catapult_apply": (0x0802B621, "017b265e1f417cde5b7a87696e3198dc7637d87e1b10e1d65b619d2256bf44d2"),
    "0802C560_catapult_availability": (0x0802C560, "8245aad869eb15c6b50d5d9350d854d3a0c3de59a226d6ab54ef1f14185787b0"),
    "08029BD5_cooperative_apply": (0x08029BD5, "67c923b0c4f4e50905e5ad3ab6bd7a336d98249af04b94dd177c9510bfd901e9"),
    "0802975D_assault_wrapper": (0x0802975D, "0bf61553e9ad9f59c2c2a53177020778a01a2ffa415ecd8bca70f75683f75ce9"),
    "08029354_assault_apply": (0x08029354, "d0044fc3e57c6abeb06870935d2b023a16b251dff8a711a1b3e296cd9084bfe9"),
    "0802A8F1_fire_arrow_apply": (0x0802A8F1, "ceb0e5264ca2601eb306708725eaf80dedb96c43c4b54e4c491ef2b4f1d03add"),
    "080323C4_gate_repair_wrapper": (0x080323C4, "31adff55a766345891e998caad773c4d67b1d2d9703b0e9a711e8c8c7b7e55c0"),
    "08032334_gate_repair_predicate": (0x08032334, "9f5aaa6febddb92b9ef007b09bee35ebea951865481bd528cd6ba5bdb77bd6f9"),
    "08032A94_taunt_wrapper": (0x08032A94, "151afc3377e66da5a7ac6bcecf164ec62d514d3a34e792cb215594f79c8303b4"),
    "08032924_taunt_target_builder": (0x08032924, "c32cd880d82f9e30c0e82687711143d32cb05b652c31b4d0bf35ea5e55a3ac40"),
    "08032238_defection_wrapper": (0x08032238, "e9dfa366a493ac5e560f8e95f550b35e0affbf13878467f3416e8cbc475ed84b"),
    "08031D80_defection_member_chooser": (0x08031D80, "5cb2c9ad7198a26b44b72e589a1dcf8a510be6ddcc668d6400499aca87e84ac4"),
    "08056BE4_false_report_handler": (0x08056BE4, "eb2bbdd8eca609b777d3b95861e153f219cee6076e5d1804c8c361a493bec9cd"),
    "08056858_false_report_apply": (0x08056858, "b0568faebc71c860bc76573428a96d29dbcff764372dacd01c9627ba2e31abcb"),
    "080538C0_friendly_fire_handler": (0x080538C0, "da4fc83a2c745a32acaf0eba698e9f557905b6e7ed68ba10b8670b8814ed81a4"),
    "08053610_friendly_fire_apply": (0x08053610, "d11b7c2f72379b52cd87d8ffb80d6b434f62071bbe386861a024f7b1d275cd2f"),
    "08053170_confusion_handler": (0x08053170, "2b65880c2352f220b39f8c12d08960ecbdac2f7216d98461a77dc9c3bb8032d5"),
    "08053094_confusion_apply": (0x08053094, "d74ca43971ff6b91d3c1300ec003123433e8d41bb7d1e0ef462230104a5ba14a"),
    "08055C30_chain_handler": (0x08055C30, "451611b51748ff7928f2b41994b8e3c23a9d9e491ae6aadaf9d2896ee8a869fb"),
    "08055B3C_chain_apply": (0x08055B3C, "3720dcaf89a8aa9abd2f723b01a756120f87c65884a9bf33dad1683e7a44d30c"),
    "08055084_fire_stratagem_handler": (0x08055084, "ac821c007bf8374aa3c3ad0b12445dcb0f1233fd44a5c2b9260381d5e451f49d"),
    "08054F10_fire_stratagem_apply": (0x08054F10, "ce5315346dff0dbbb1007a4d71c6c6133fb92de4fc4b45e05cb45f9997f89a71"),
    "08053E04_rockfall_availability": (0x08053E04, "491ec223e8ac6e952556c774b20100c5fe2236413bfe6ff0509f96dd0c672191"),
    "080549A0_rockfall_apply_dispatcher": (0x080549A0, "b6a5f55538d73a6367f61a36ee34f6a1d248a7031a14ba642ee351ff435b9476"),
    "0802B3B9_duel_handler": (0x0802B3B9, "ba63af6186ba0c464a6440e8af6a0a55144e4d7197ae9e96e8d7ba5b7c13aaf7"),
    "0802AFBC_duel_challenge_wrapper": (0x0802AFBC, "b14d4b01a38e2d9e737781145521f97532dc3216b4061256c4aca1e6b48063c4"),
    "08046C14_duel_high_level_wrapper": (0x08046C14, "6e25d0d5cbd1be24ece98a587cec11ebb13b424fd06b9aa09f5056411d244838"),
    "08046C5C_duel_variant_wrapper": (0x08046C5C, "0abde2f9150dad39ec726b804ce7ba25b369011a6f2a4279ab52ba00b7c7df73"),
    "08030194_direct_move": (0x08030194, "80e8812a2ed4c2d58fcf4a229354a5b70a9996661e39a9171b0f98ed472f08ee"),
    "0802FFD0_direct_move_predicate": (0x0802FFD0, "2a07e56f5a21140fcf233bb201103ae60add5002a795f44a144d1d0a08bfea3b"),
    "080300E0_move_reachability": (0x080300E0, "c52b2151aa766c38ec394b1b3a4dd5174bf6a1b088175c4248fab1f250daf71c"),
    "0802E2A4_step_cost": (0x0802E2A4, "a81a70be76b4c98febcfce180f681c8c4520089a9a6baeb10ab453b98db0dee7"),
    "0805A7C4_runtime_xy_write": (0x0805A7C4, "7a931185256de69935e1a6d56c88e02d57d5b755341b1a8edb04f9c37240c61f"),
    "080BB390_init_entry_tween": (0x080BB390, "cbc5b756a0bfc857bb3b1aa1ae66e4d56dd14ab2bfbf8f7a10df583348dcb817"),
    "0805B044_readiness_get": (0x0805B044, "54b1793946aaa8fe45407f5088415fe9e23e95e52f6fbb47f4562390688c7745"),
    "0805C194_readiness_set": (0x0805C194, "9855a98e3446cb86cafa8f89f7084d7fa14e08924b0683ba19606df24dad2e26"),
    "0805C68C_side_compare": (0x0805C68C, "a85ecb9c5fe7dce7ac0c61fc86942a1edb51f5e6a736a7a205af39f1f42eb2cb"),
    "0802EE18_special_terrain_gate": (0x0802EE18, "d2f4adb7b6a6607138d90f73440b76f18d2d02ee4f5e6b3b67f19c49f02290f8"),
    "0802EE9C_special_terrain_clear": (0x0802EE9C, "27708d0f9289a1c602ea0164d1578e7880bb4413e3462e2907cf0ca549239960"),
    "0802EF64_special_terrain_anchor_picker": (0x0802EF64, "43b691bbfe6eefda4cd393d36bc5b728fd76ee1827a2c0196cf3fe3c0686f2c2"),
    "0802F318_special_terrain_trigger_wrapper": (0x0802F318, "db453c4d781412493185f2d9ecf43650872fac92a07737e5d9d815dae38b766d"),
    "0802F06C_special_terrain_chain_predicate": (0x0802F06C, "e62b61e2a71e615bf2fc6c18203febb222a7bd50c1e8bd0afd1b16b747d94708"),
    "0802F1A4_special_terrain_rewrite": (0x0802F1A4, "0898ec8ce0b2500751aae2bb0f20e345109c31220f0ab0788fc2736b91f460e0"),
    "0802F358_special_terrain_effect": (0x0802F358, "9896f1370414c05810ddab6e49ce72882351eba5f9efc2af024afc7518476987"),
    "0805C6D0_special_terrain_occupant_gate": (0x0805C6D0, "3a59d908721dad95a6105aee06379c8cd4ff2491f085d0a6f1db0f9ff5dda2f1"),
    "0803F000_special_terrain_global_gate": (0x0803F000, "4711723619ba00c52aab58a98e17d3e80215f92fa208fa9653c7b25ec9b6b4bb"),
    "0805BB6C_special_terrain_busy_gate": (0x0805BB6C, "c7e567d626bb9421a3799f6e3eda739776eee3c9d392c101e8f6c840bad6faf5"),
    "0803E8EC_cell_bit_getter": (0x0803E8EC, "aa1f588b729dbf4bbdf1c4a832e135bddff62f939a7e88c95f37ddb7a0402cd2"),
    "0803E968_cell_bit_setter": (0x0803E968, "d1b268e733b87f2290830375a6583b2afdd0c0143a79a3a5ca5fbd03cb0aa23e"),
    "0803EF78_cell_bit_global_gate": (0x0803EF78, "d096c56fb2d0296d91762b161821be4b94c92d0c0fc72be1d3fb3fd1e57ff9e7"),
    "0803E028_occupancy_predicate": (0x0803E028, "4caf0ff8f3b2581ab4bab935d048b4dbf42746e4e94f5b2c87847e5f94ba1580"),
    "0803E078_occupant_clear": (0x0803E078, "43d56938ac9ed18023efd5024cacff65a5117a63047c332e05d4845bae59e6f0"),
    "08035E50_cell_redraw": (0x08035E50, "dca51a03003de8b7451df6094748d1c8214a43844a87d893e2d25f0aa69556c1"),
    "0803E7A8_hidden_marker_global_gate": (0x0803E7A8, "e3dd132bed9962414d7410c3bf26a8d3a5a0c9ea46015d9e2629cc314b497c70"),
    "0803E728_hidden_marker_query": (0x0803E728, "452c2d9d729da7a3f7aa5da5444f2e55aeb67d8f062815d6a9beae619bbe93e5"),
    "0803E770_hidden_marker_clear": (0x0803E770, "ce6906a131295e57534004e01f7b5c8927520925d050af0032de85512308e2c3"),
    "0803EFBC_direct_move_current_gate": (0x0803EFBC, "7027d24ba3adf47a93ccd6203ea72d77e342c2bec6a70d9448631fc0d8cebfd5"),
    "0804D92C_direct_move_target_gate": (0x0804D92C, "2d04ffd36dfa0ea47c091fadbdb991ccbba0ac294659a8e6868c94c43014a5a3"),
    "0804D9A0_direct_move_selected_gate": (0x0804D9A0, "2165dda567abae197c705f2e087cd301e4741859c7995bab7f201d33d6e0cf40"),
    "0805C4A4_direct_move_selected_tag": (0x0805C4A4, "5964d0fda653dad10028936299ac21a447793ebf376a6e20e9217788541464d9"),
    "0803EEA8_direct_move_naval_gate": (0x0803EEA8, "63690e37383a45b6904adbaef84d0a2cab4f2423404e869009a1deb1ff5dd58a"),
    "0805BD6C_direct_move_busy_gate": (0x0805BD6C, "3ea65e5022dd6b82dc4ea7b8ebae159af5868694041d8bf00fa7de6552c36bbd"),
    "0802E7E4_route_builder": (0x0802E7E4, "1fe749275ce2c952020084709ccfcc468a5bdcc21a2cb91bf258882c871c5565"),
    "0802E420_route_core": (0x0802E420, "70a3399827009b836510298f3f26e65ca9e723ead271cc4f9cb8331a7f66e912"),
    "0802F9A4_route_reverse_path": (0x0802F9A4, "fab72a7560e2d88a57bbdf1b600b9e6284169bcda4d6f6fdcb540f49a55f8a19"),
    "0802E0D4_route_dir_shuffle": (0x0802E0D4, "3d9d245f9b623dcb177f9adb2133a193a859659acd4e1d876b3a7c0d09c59fec"),
    "0802E250_route_step_project": (0x0802E250, "54922e2d65861a6c2ed668c160f422c8d98dd8f34ab86e68eab687bc29d460d0"),
    "0802E19C_route_siege_step_project": (0x0802E19C, "e719760d6959cc73ffde41b333c966bf2bcd29e2d7f9865b15d3e1081336b097"),
    "0803F7F0_route_raw_project": (0x0803F7F0, "05e621c395d3c0deef58569d44d3d1906b1162f896df5a609fd3098ae380a2c0"),
    "0803F7B8_route_ordinary_project": (0x0803F7B8, "023611dd1da2a791e9649872c4a91e1b2219ecc171c3f68ad203f17eeb031e9c"),
    "0803F660_route_project_core": (0x0803F660, "251761e2a3b667b83793316b5c24930987d1b14af6a91f9a5d053b634a4023c4"),
    "0802E730_route_mode1_score_wrapper": (0x0802E730, "c61f63baf059b159d48348b83b534a8d88de39e23faeb37999ee0653a27f6dd5"),
    "0802E2E4_route_target_accept": (0x0802E2E4, "4596be83646dad7048c16b3b377b73835f7b60d32ad1a99934720a66d3b30097"),
    "0802E6D0_route_siege_projected_score": (0x0802E6D0, "95770611e69989ad86646e7f6ed3526ff93d10996567bccbd42547e661325d20"),
    "0804D6BC_route_target_neighbor_count": (0x0804D6BC, "31c0edde7c80308db87796143c327b445e24fb910d5f8d197d91268600ea4b60"),
    "0804D368_route_local_neighbor_scan": (0x0804D368, "b103f91fda26d266218a5306baaa266155490c458e550e2b35e07869dc996ad1"),
    "0803FF80_route_side_from_class": (0x0803FF80, "c7f9471a6efd67a33f5d32e2bdf958ee002709c75c4461649572058f95e07aea"),
    "0803F050_route_siege_side_gate": (0x0803F050, "16c7f480919f6b7bb6403cbf3cac951a45252a9a90e994166264375e6f8023f4"),
    "0803E930_route_cell_bitmap_probe": (0x0803E930, "499e10bdf197afee9f7431b6b65b4e70dba969f939531344605e095e31b05870"),
    "08071148_route_capped_projected_add": (0x08071148, "cac77d4486980af814934d21ef71cd4e73ed0963541a31cc7c0876e47664a3e2"),
    "08047F40_initial_deploy_dispatch": (0x08047F40, "384c8e816f57dba7c79878b1d94571a57ad25021152da2c3da6cdcf41c16ca59"),
    "08047FCC_initial_deploy_wrapper": (0x08047FCC, "f85d47de00677f08ba0a5ca5b794671df3ad397a95ce704bd1929a124daa0353"),
    "0804822C_initial_deploy_attacker_loop": (0x0804822C, "d4c37b933f5a0b053ca790a568e59ae8728160db8c08a08e7fb8429fde48bb68"),
    "08049100_initial_deploy_side_loop": (0x08049100, "f8356e5f17d9afc4ca4556d3e3023b2351238fa9a0251b0215f2e805dc75ed89"),
    "0804D9EC_deploy_special_shared_collector": (0x0804D9EC, "c418023c9b75fe8c14364cb32368002c456444f916e5b05af3e3a2b515e729d6"),
    "0803DD7C_deploy_available_predicate": (0x0803DD7C, "e6ec79ef62cd99bae94bc7bee89f7ae8ccd3553af3c378e7a315482cb962e8b0"),
    "08040404_deploy_mode_unit_score": (0x08040404, "692497eb544ca350d4c84e9ced409ad49846fe525fd40fd38df12a4fe7df0c6f"),
    "0802DFD4_deploy_mode_strength_hundreds": (0x0802DFD4, "1f8ba020844059a58654bce70fa55dcfd84c2815d10264ebba92c5c79c33b2ee"),
    "08047770_deploy_xy_write": (0x08047770, "7ed3a8dc90153572cc387a114fee90e82a756f3c9c2defe10a42395dcf41b39a"),
    "0803332C_everyturn_fire_chance": (0x0803332C, "4e57049b51c990bc9bdf6b9dab765a3f637b0efbfae6f4b0bd49a13bb02517b5"),
    "080333F8_everyturn_fire_extinguish": (0x080333F8, "6f77d12bb41d6918a6ecdf0359fccb300e18be77750c9b3884bb3b56102c4338"),
    "0803353C_everyturn_fire_damage": (0x0803353C, "72cfb7b0353ecc0f3e8e31a90e522732acdf74bfb200a7113e6d13178f543a57"),
    "0803369C_everyturn_fire_spread": (0x0803369C, "0e95f36c068dbfe1adf8bab952a22565c7ca9bdf5637385f27b30fb3bf8c3300"),
    "08033848_everyturn_fire_marker_burst": (0x08033848, "76b0ca6a78fd5a2f25fe422029898c15fdf1fa543404dfcb7a1994a352cd4a8d"),
    "080338FC_everyturn_fire_runner": (0x080338FC, "6f292f97cc5e2138adb3ea7375d9d735597cfe7e3e28e0434ab7be4f6e7e7f55"),
    "08033CA8_everyturn_starvation": (0x08033CA8, "b96252ea2f3c19aa3f4f42d598359cabedb516a6dba91abb097e1b27232b58af"),
    "08033CF4_everyturn_zero_morale_unit": (0x08033CF4, "6a7d504d331a218f8adb539db0f2ccfc98a77387ed698fcab19d7a9b59a5a3de"),
    "08033D98_everyturn_zero_morale_runner": (0x08033D98, "6e4785dc96adad24ca43353cd71d2518e0dcae51f7bfaa7506a96cae86a9ec43"),
    "08033E50_everyturn_root_refresh": (0x08033E50, "30316fa3dfea2f2656cbb0addf1c3866f828a9d5e5d457a3c0e05869f79d0c11"),
    "0803441C_arrival_place": (0x0803441C, "29b0de877759bf984dec200894ce69f76a301a1e3073e0ddd90a5f64745ad9c4"),
    "080344F4_arrival_activate": (0x080344F4, "369a73fe725231af4dbaaf40e8d7b6d286bd54d42e5367ba452760b1f9dc5a1d"),
    "08034604_arrival_runner": (0x08034604, "6741068e31c467c73e81a10b5b90fd0fdba312b0bb8eedaec02aff333ed00dc9"),
    "0803499C_everyturn_learning_runner": (0x0803499C, "73524ea702af15bd207c17140dd75df9d8083ad0c0900cc6586fe6e0f9c14d8a"),
    "08034CF8_everyturn_root": (0x08034CF8, "6f6e82385239df9e7f51858276b9585c801c2b16eaaa93b89cf8b10e353f7218"),
    "0804CD3C_hcom_turn_order_loop": (0x0804CD3C, "1730649b5e54992c2285880e998a52ecfb1933f933ab7bdaeaa1b0b7c26b0d0a"),
    "0804CE8C_opposite_side_retreat_followup": (0x0804CE8C, "bade898c9be944577d5f9e627c8e19fe62ebc7866a889704050921686d44db5f"),
    "080505D0_decisive_ai_gate": (0x080505D0, "700bd026c1a983967ecd8008071b7ac1a913520e2c77a39fec73f27e3cdaf6e4"),
    "080506B4_decisive_preconfirm": (0x080506B4, "c98ec71bf4b0e4e503d65f1132a4a9b47705ef5ae584dde518db98010385c3e5"),
    "080506E4_decisive_continuation": (0x080506E4, "b7002d9ff654e94522e96ed7bec4a849a2260e67f2b967f7b424dbee6c9bc9b0"),
    "08047A58_deploy_fixed_selector": (0x08047A58, "01754dded7f5c985841565b7d8dce73c91796f70d542eb2f0dd6b0f16eb73631"),
    "08047CD4_deploy_weighted_selector": (0x08047CD4, "82f0040122f34105e6d52271eae85551ecf958f75ebf9bc545c07d4521013098"),
    "08047EA8_deploy_random_selector": (0x08047EA8, "957dff1a914bfacceaf281c88dd5ea4ccc6c9332edf041bf26f03bd315b2fe2f"),
    "08047990_deploy_grid_builder": (0x08047990, "e11b046d061af151206876b7673ee0e10fdc11e07cb0659978c0205775b7481d"),
    "0803DAFC_deploy_cell_predicate": (0x0803DAFC, "e32c6aea6b67328c5387044aea9f9e6dc7378745f0ed48b977c41a396ed1b421"),
    "0803DCB4_deploy_cell_and_siege_predicate": (0x0803DCB4, "f2eb0e14921df0091d969ab037dcf17fd4b324a49397931461f688b64cf2e6b1"),
    "0802D028_deploy_score_distance": (0x0802D028, "4b783adacfcda5b09d139d7e9b104ea423ce2cc65be01d957e1b15ab26e4d44a"),
    "08047944_deploy_class0_terrain_probe": (0x08047944, "afdd9121e686d373820de2f5c9d6b814f074499d42f32979793c6343d9faa71c"),
    "0803DF44_deploy_raw_marker_0b_probe": (0x0803DF44, "fe5b8cd89dd9e0bbf6246a2b8c814712ff7381ca77578455252750163884bcd4"),
    "0805BA64_terrain_cavalry_gate": (0x0805BA64, "918ab2d400c82d50286e1a14e9eb5544f635295568fd9793574a8f82daf636ff"),
    "080474F0_template_loader": (0x080474F0, "dccc366414ca7678d1988f4f52c2605a4fc0fe21b2b380b9693658e27df93ac0"),
    "080BAEFC_template_graphics_transfer": (0x080BAEFC, "1bf5b8592dc43827c6a0e44b2ddc837c3aaeb255d788161f80e8e6ba15bdd880"),
    "080BAF68_init_materialize": (0x080BAF68, "ccd62e9f74940757c3cfd4df60b1b4a4930f9467efaa4e0b9f99f01c6a19be1d"),
    "080BA3E8_init_entry_officer_setter": (0x080BA3E8, "8216f3d90345ced04a4f82b76a645c7a565585de89d7045cd971c961336d6f02"),
    "080BA410_init_entry_officer_getter": (0x080BA410, "1f3374aeeefd02280debcb69fe25db6cd638e953a3c3502bcc8c21b1d32d8c12"),
    "080BA424_init_entry_active_set": (0x080BA424, "9d63cc2c8924f410434546c88af131762cdcf88e6326146085047871caac2bef"),
    "080BA478_init_entry_active_get": (0x080BA478, "f69394b60d834d835ed426cc72589b44a973be359bcfae4c16ee7e1c04b2fed4"),
    "080BA464_init_entry_active_clear": (0x080BA464, "698a56a8afd39007486b5cd26595898a1b595cfecc6a75048af5ee916ebbb3c8"),
    "080BA48C_init_entry_processed_get": (0x080BA48C, "4c0143e3bce2d79279c1f03da6313d92d7fcc448e5b1e4ca963321dfbc0f047f"),
    "080BA914_init_entry_clear_scene": (0x080BA914, "a97d40fb69a3bf2c0d6ae2a9ed1bb2aa3ecdafbd04f759d52b3eb6000e25a052"),
    "080BA958_init_entry_clear_no_scene": (0x080BA958, "67aaf95f3608ec35fd704ca3987cc5c33578957d7cb4fadcabfeb5c031ab663c"),
    "080BA04C_init_entry_descriptor_apply": (0x080BA04C, "805f7f8ac9750e1dcf3e2b0bec0111a9ac92d67fd3f8d12e59a0d242e8ac1c1a"),
    "080B9F44_init_entry_tile_materialize": (0x080B9F44, "14f338ccffc2f1a9b16f76d51a5ca114f286d1d2b5320af3aa7aee80e65c2c34"),
    "0805A68C_runtime_b_base_helper": (0x0805A68C, "5857c87889a6b56d526225935fcb196c497bf9161e0703462718ac430d09cb71"),
    "0805A6B8_runtime_b_linked_root_getter": (0x0805A6B8, "a3f3ca5b0096454d3716e210970e94d8f1a0491d880d96847966efc1e1153750"),
    "0805A6DC_runtime_b_linked_root_setter": (0x0805A6DC, "d007d105df327a83d55a7d95adb30657dc542ab507591e8de07778ac8826ef6c"),
    "0805A738_runtime_b_x_getter": (0x0805A738, "0a3fe0efdd99b082c4a9f97e9f6eb1cf068abd03257e456f5957bf477a68faf5"),
    "0805A75C_runtime_b_y_getter": (0x0805A75C, "486f2c8704e0da54268ed11af443c2e662382892945de3df57e9648149b08c8e"),
    "0805A780_runtime_b_xy_getter": (0x0805A780, "aa8621c0cc09d8e7d2bd0c6b756c527d961cb5ec2addd8fcd10a9be3aad29389"),
    "0805A890_runtime_b_mode_next_getter": (0x0805A890, "e5fb1de3d4d48513a4b1419b6a40a4cf05e39020b61cfc6814e3ab0a24139c35"),
    "0805AB40_runtime_b_linked_next_getter": (0x0805AB40, "de33cdfc413a5891b7217abee8b0bc67deb751214295959cc652f763f9767eb9"),
    "0805AB64_runtime_b_linked_next_setter": (0x0805AB64, "fe5148a68b8be269eedfe229915e8da7bc825aff5a38af534c4550f45cb0a67a"),
    "0805ACF8_runtime_b_troop_getter": (0x0805ACF8, "f62295cac83d85cf19dd78e24c49a00c98d49c497206ebd66c7a935404c3e283"),
    "0805AD1C_runtime_b_troop_setter": (0x0805AD1C, "c1ab7309c45b29693f4bd7f30fa6dc6896f2f99249bcf56fe2d24d73fe7781ac"),
    "0805BA08_runtime_b_flags1a_unittype_getter": (0x0805BA08, "cc6c4d05e3b47b2b9b7b9e81c349646f439e2b1683d0f116943c1e45dd7bf908"),
    "0805BC24_runtime_b_battle_class_getter": (0x0805BC24, "61bfef9536c0bf1d41668753381a434744168de51f3cfbc00cc6202d9aab758b"),
    "0805B6F8_runtime_b_readiness_seed": (0x0805B6F8, "184d09005fc30e0ddbb284c735a0d87e49f174c05b2e9283c951e083a44f3354"),
    "080BA194_placement_descriptor_builder": (0x080BA194, "8c021efaee37119c690671fc54e43e3f34e5007819047cfd5119dfebb3014cc1"),
    "08093388_victory_settlement_shell": (0x08093388, "8f40c69d928e189514ef6333f49256b86cd9ab73e4732a4026eaa3ca712ccf86"),
    "080A8960_city_owner_force_getter": (0x080A8960, "c58a60f3ee4392c5564dec609db71a1277c01c4d171f143f04036dd038a74580"),
    "08006F48_officer_owner_force_getter": (0x08006F48, "e80d9e400ec8d7f339f6ed2bd67f4d670e78a67634265bf0afa3310a0b0a9ed8"),
    "080AC36C_retreat_city_list_builder": (0x080AC36C, "2933c27c7ed7a7454eb4f8ec89f3b2348a77175bffd92e293bf04df723ee02a3"),
    "080AA7C8_retreat_city_neutral_predicate": (0x080AA7C8, "255d050ad92af037d979d537938461eeb54aae8531f557d33aa6f608a6fe5738"),
    "08058294_retreat_mode_menu": (0x08058294, "c5ed41e3340bdf1726d5f8c2e2e96fc1f46d5524fa2b4ccae453d8037cddc57c"),
    "080585C0_all_army_retreat_target_selector": (0x080585C0, "6d6f43f9d2289938614f966b5fe4782182f45ae43158a43337d231a2c06538e5"),
    "0805899C_waiting_officer_subset_retreat": (0x0805899C, "5a20d5c66094b9afc36666e7c459c48b92ffd5c851fd517fd8ec9671d170ecab"),
    "080583D0_retreat_waiting_target_selector": (0x080583D0, "3a2eacbc8bf869f20e3f794fc89579185b1894908c8445877da22b74106de977"),
    "080588EC_retreat_waiting_officer_apply": (0x080588EC, "a835d1ddf378c3b2bd6012fe42b3d278011f5eeafa84ad281f9e4da4771e32e6"),
    "08058760_retreat_prisoner_target_selector": (0x08058760, "a4f12392f0875e946dc2f35835b31e1fc3340370a4e74449258a024b0744ac1d"),
    "08058B30_retreat_prisoner_target_apply": (0x08058B30, "c11884b40aa4fff3d69002f9d384d79e282a843157cdc8ed2a91e45a2929c24d"),
    "080411FC_retreat_prisoner_city_transfer": (0x080411FC, "64e5f5def5a837d87fffc35d330a8956d5bcf091b1aa1cbfbc621704143bf5f3"),
    "080572A0_retreat_pursuit_writeback": (0x080572A0, "e2e44f001208e6f0ca5127d0d77fa1551fd3f57f8e42fea31788f87b4c0138c7"),
    "0800A9E4_officer_list_builder": (0x0800A9E4, "ee9e078519edbf6f6be0e37482a5cd6192a7ee0f7c2e50d40bf4c6feb3075660"),
    "0800A5CC_officer_list_filter": (0x0800A5CC, "8881cb41f72bfd76a2ffb90945884bcf194d7055b925f3f652ffe0b9fe2f0302"),
    "080AC090_city_candidate_filter": (0x080AC090, "c794212a6de4ded73e8bc6eaaf51be06aaf483f150a3c3c7e3ecc7382f7ed5d2"),
    "080AC458_city_candidate_exists": (0x080AC458, "93683c3169a112d920c9b41657e52217f89e3fb07cfeec574ee9650a8a48f8fa"),
    "08056FC0_retreat_city_list_clear": (0x08056FC0, "68af1bdf4efb70c0b371bdb971bf58ea700fb6886c1dbc2e27a4bfb56dd04bd5"),
    "080A8564_city_gold_getter": (0x080A8564, "7977da0244319626d92d201a55e170cc7345676bb6186ab0d24026c3edfdfaa8"),
    "080A85C4_city_gold_add": (0x080A85C4, "c5afcab7ecd0941dbb609fec5c68195f134dbdb40891a485276c8f95de5f4ba4"),
    "080A8608_city_gold_subtract": (0x080A8608, "03e043e2a524dd921893e2b6f0de24ecf1ac01978ee3719b09822578aeac8a0d"),
    "080A8644_city_food_getter": (0x080A8644, "715f86199fe9c6b78fad9fad4300b52884e886e4013b504ae0abdc3ebe932f50"),
    "080A86A4_city_food_add": (0x080A86A4, "e6b85b1aa56a07ef2b12716e3c192f2fb325921b8f2e2f1423c5e6f78a981a83"),
    "080A86E8_city_food_subtract": (0x080A86E8, "51f711cff61758289273433454fb4d76896b390f37164de68b735a42a04a8167"),
    "08006DC8_officer_lane_getter": (0x08006DC8, "00f01505e1aa5b3befe69c834d9c58bd443b15eb9cddea8fd60ac5038b806d3d"),
    "080A8724_city_metric_getter": (0x080A8724, "3b7e81d9009249e5ee6fb0bcd907612e4f1c5080ab00f7fb483221afe3076760"),
    "080AAACC_city_neighbor_slot_getter": (0x080AAACC, "257629fdf89818e62f4d29e857f47dc10049280a6ae6e455f260ed195ee6d63b"),
    "0803FE9C_mode_ring_head_getter": (0x0803FE9C, "319dde7c2ffe2dda797326deda5f772ca3a4fbc59bfa7d8f4c7c9d13e5e8366f"),
    "08040834_mode_ring_collector": (0x08040834, "2c19929e17db1bc8275a9bca3882cc6209436448537095f9aba349b9f908a56a"),
    "08040AC0_mode_linked_root_collector": (0x08040AC0, "2a94cee042a4a06e2f06ebebd8015c1235dc26ddf045eb4181d545f38eab8687"),
    "08040674_mode_weighted_b15_average": (0x08040674, "dd2989b5f59a28d0eef3f038cb7efc4f9aa7494b746eb15797e1b7c21f8dff4a"),
    "0805BD18_officer_side_getter": (0x0805BD18, "4c0a95962e8715684234d88907f891cec169691292ca557ea865406f41f9bf18"),
    "0805BD98_linked_root_active_head_test": (0x0805BD98, "7ac3a5be685846814dca9de172851c302f2672a9f130d20c0dc3bdaae0a25d79"),
    "0805C5DC_current_officer_gate": (0x0805C5DC, "ee59fe91e191e0939b38b22a5faeff4e5eaf0ee69d1e39d0e91cf9407a7b3f3d"),
    "0805BEA8_runtime_b_head_active_bit": (0x0805BEA8, "0d58fa3933f7b4fee61b7d7f2cbb397c284483434f930c286f319c973030e7ca"),
    "0805C0DC_runtime_b_supply_carry_bit": (0x0805C0DC, "dfb4b2dc52a55665822ec7c1922e63652febf45d6ee1a0a90c5a024cd60dccc4"),
    "0805C08C_runtime_b_supply_carry_setter": (0x0805C08C, "56cf867f21213aabea5841c60a01075bfad9b4afe3ff6dbd50c4d1d10d15b2ae"),
    "0805AEE8_runtime_b_training_getter": (0x0805AEE8, "c44029caad9ad2d2fb1928c1bf123446e5861c70be2a7acbc9e3ca1fd0c74ce7"),
    "0805AF48_runtime_b_morale_getter": (0x0805AF48, "c2cdd2a6455ed7a5f2f515c4bc5ba30d161729f66c3d65353719771afaef87c0"),
    "0805ECA4_run_away_status_clear_tail": (0x0805ECA4, "37c2061714ae877cb905200e55d9298ca71bb11d6aa8b8be03b76e9fe8f4062a"),
}

GBA_BATTLE_SIDE_LOCAL_RESOURCE_ROM_BODY_SHA256 = {
    "0803D79C_gold_raw_setter": (0x0803D79C, 0x0803D800, "2ac41f22421fbbc0933db71a64f5e23b69dd3243efb2afbf1d42de5d63471a11"),
    "0803D800_gold_capped_setter": (0x0803D800, 0x0803D854, "7ab051e4993d3571c917bea0d3d06b5d6c96b580f89b1f70746462c3f871a5df"),
    "0803D854_gold_getter": (0x0803D854, 0x0803D8A8, "ccda03ab5f786559934773e55f4913c77cfab9217ae010b36b1947f3d2a6a81d"),
    "0803D8A8_gold_add": (0x0803D8A8, 0x0803D900, "221e5a77f9c350db4e09e71b3b85ce27370e375e59605d68bdff89a5754460d9"),
    "0803D900_gold_subtract": (0x0803D900, 0x0803D94C, "be2a94ca18539c3bb6611baf1277251c4bb094ff5b63892b93caa9bb8d1ff535"),
    "0803D94C_food_raw_setter": (0x0803D94C, 0x0803D9B0, "8a059780c6db0e3b4730187efdfe72b22d71ddc9230ddd5ed214bc0d95151e4e"),
    "0803D9B0_food_capped_setter": (0x0803D9B0, 0x0803DA04, "92826868c4cded6697d18e26e74ea4faa761bfc195fded34ca875e53288cda94"),
    "0803DA04_food_getter": (0x0803DA04, 0x0803DA58, "b0cd0390ba2937c47ce6c67bbaa68cedba1b0218560a7e67ec2686fa353528f5"),
    "0803DA58_food_add": (0x0803DA58, 0x0803DAB0, "878933f3af08dfe11fbd64f220b69be192e1bfeae140be06d6dfc621e3f26020"),
    "0803DAB0_food_subtract": (0x0803DAB0, 0x0803DAFC, "feae5675bc36298223b50e58ec5d64bac09aff8f5c825ea3fba10b72cf48904a"),
}

GBA_BATTLE_STAGE_OUTER_ROM_BODY_SHA256 = {
    "0804D0BC_stage_ai_decision": (0x0804D0BC, 0x0804D124, "6f729d62786321c0bdadf4992173f05baa180f9156b9acd913925acac30d8eda"),
    "0804D124_stage_decision": (0x0804D124, 0x0804D17C, "bf805c0e002c571ffa99f57106679f1d54cea61fa6b8a0409dd56beee907e82e"),
    "0804A894_stage_transition": (0x0804A894, 0x0804AA34, "09bc0ae8fda27d706ff89c88da64c9b21d0c542bf1d410a8e4df4dbe143a19bd"),
    "0804D1D4_scene_outer_dispatch": (0x0804D1D4, 0x0804D2F0, "54c6c28e0044224b904a6a3e40d2c905eb7af921b4306f0f6fe9a8e14578d57f"),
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

GBA_BATTLE_EVERYTURN_ROM_BODY_SHA256 = {
    "0803332C_fire_chance": (0x0803332C, 0x080333F8, "508610a78f6895be0ce7b0d1c8c733eb47f8c1068c4e30b3eb11fa1d20e5a8c2"),
    "080333F8_fire_extinguish": (0x080333F8, 0x0803353C, "20fbab7b9983ab92d84301c6774ca04bd6c41d8db54d5d5a69e863993f97d112"),
    "0803353C_fire_damage": (0x0803353C, 0x0803369C, "10b7ca4be5556fcf2ed0cfed8599988a795f779fe3b13bd9255b07c58c337926"),
    "0803369C_fire_spread": (0x0803369C, 0x08033848, "a46020694748ae8987474a3d2c273dc5977f3b3ce0bcdc445a41f8adae49c656"),
    "08033848_fire_marker_burst": (0x08033848, 0x080338FC, "66b0676a1287662b32b62137f0bc41fc3c9e1408d40ad6899cbfbfd57c0a45ad"),
    "080338FC_fire_runner": (0x080338FC, 0x08033AEC, "0b665867f055a67bd54ee4b4c1b9b330860a730936ef3622d52c585307baec13"),
    "08033CA8_starvation_runner": (0x08033CA8, 0x08033CF4, "263600cb3882422045b0f313c3533c2da445313b85ab8ed5dcf1f786f44cbe2f"),
    "08033CF4_zero_morale_unit": (0x08033CF4, 0x08033D98, "9412f0c67f3cd67060888a4f31c2841595737d41283385f85c4a2b6c0b263c81"),
    "08033D98_zero_morale_runner": (0x08033D98, 0x08033E50, "3fefe053109bafed216c76dec613a53d19282198d17d436b9460b335a2fc65ae"),
    "08033E50_root_refresh": (0x08033E50, 0x08033F44, "8fc84ac18c126a75121863b700c36eb7a322c43d87f5bbded6b84ebe5fe5ec5e"),
    "0803441C_arrival_place": (0x0803441C, 0x080344F4, "271058cea5d0ea4c1a0cb30b861cea4519e41b11ea183820342448b4b0b89d4e"),
    "080344F4_arrival_activate": (0x080344F4, 0x08034604, "cdb54ce944f79f6695dbac17e7abfedb5fe3f6f43ea89d0b55e097755db80750"),
    "08034604_arrival_runner": (0x08034604, 0x080346EC, "191a043a5388f49ad2beed7bf1afc78c9d9ff29a2d9edd61297b7991af93f34e"),
    "0803486C_learning_unit": (0x0803486C, 0x0803499C, "ac4c12739fa1edad55032acf512f8a25fd5e684e957f9a0f064746a0aac9284d"),
    "0803499C_learning_runner": (0x0803499C, 0x08034B60, "a492d122e2d6b8cd658c9d61404000b0d3c15b70b272379e3a99dadc42ef3652"),
    "08034CF8_everyturn_root": (0x08034CF8, 0x08034D8C, "5d53dabcea22d4a52129c43682531df89b74ac29fd9626b30db5cb1cda329c82"),
    "08047770_deploy_apply": (0x08047770, 0x0804787C, "f9ea580317d3f893cc6be43e46f12d0c78cafa669348c4eafa5130f2b99f0de6"),
}

GBA_BATTLE_DECISIVE_PREFIX_ROM_BODY_SHA256 = {
    "0804CE8C_opposite_side_retreat_followup": (0x0804CE8C, 0x0804CEB4, "ce92cacdbfea3b921cf50a9cf7a8f3a1a0571756d1c5a09da6c9b52b84b9875a"),
    "0804E598_decisive_three_match_selector": (0x0804E598, 0x0804E774, "56d4b60dc8e2867b38d278aefc6c3dab26876e92f7f227abbbf96e1a3455ffa2"),
    "0804E774_decisive_five_match_selector": (0x0804E774, 0x0804E9FC, "87e3a71fb5f93638bec7b57efae8625cd3bc4ec54ab49cdf0bd49e609a17c79a"),
    "0804E9FC_decisive_ai_setup_normalizer": (0x0804E9FC, 0x0804EA70, "aa5f4dc6e50506df27bb5b6f694029d1e50e6e74975273dcdd8fe3855af98163"),
    "0804EAB8_decisive_ai_setup_predicate": (0x0804EAB8, 0x0804EB38, "87aecf30f00289dd7e3b24f8bd7786bbd7c9da4460f0d2f788bbb2d3916eacc6"),
    "0804EB38_decisive_prebracket_normalizer": (0x0804EB38, 0x0804EC48, "550445384deb5ee8e6e7a9455a625434c9d4b2e82838aa5e7702cf51f98c6f37"),
    "0804EC48_decisive_setup_code": (0x0804EC48, 0x0804ECD8, "56ab17daee47dad52174bb5894f96ac98428b3e4aef838c1dcea5f89fe6255f5"),
    "0804F184_decisive_biased_lineup": (0x0804F184, 0x0804F330, "57466a9de6c92006ab2c2033d1a8be42c21f81875604ae30c9dc8739149f9dc9"),
    "0804F330_decisive_shuffled_lineup": (0x0804F330, 0x0804F450, "1324c1ce4f22157c58a15b3216e2d4847b09e0437c43330f4bb4e4a1c2ebe92b"),
    "0804F450_decisive_ai_lineup": (0x0804F450, 0x0804F52C, "a90bfc8778ac7831ae4d790eb716536e1c6e1e5708bad3b808071b53d8696a3d"),
    "0804F52C_decisive_lineup_wrapper_and_presenter": (0x0804F52C, 0x0804F814, "54aaea4ff86373c1aff41d46e8ed271e24c5d7c1646260ddbd743f3a36419e94"),
    "0804F814_decisive_result_map": (0x0804F814, 0x0804F878, "c0347ff2c3868077d1f76fcec55a0ff7973d33856373b3b83f03215656e2cb0c"),
    "0804F878_decisive_score_tally": (0x0804F878, 0x0804F8EC, "e7d36a222bbef9ea31ee2b6db64669d9c8bc1500a7866b88b3e4dddd7ecdb3b9"),
    "0804F8EC_decisive_early_stop": (0x0804F8EC, 0x0804F958, "718d963a580e6e725ab3f783d06a41fc8f1a45a5b319c2bbe535a0d992086049"),
    "0804F958_decisive_bracket_resolver": (0x0804F958, 0x0804FBF4, "5463fca64d15e9ef35b91ad891d91f6d4d49d10e8bbb3ace543a27e519255aa3"),
    "0804FBF4_decisive_bracket_apply": (0x0804FBF4, 0x0804FD80, "293ea77499e02f49e0ec94aa08a7fd13fbea5d529308989eeae774e495b1258f"),
    "0804FD80_decisive_siege_unit_normalize": (0x0804FD80, 0x0804FE00, "c0a2f3a15c0d9160dd04e7aff4e79a2f64fc760300df135879a4137febee1930"),
    "0804FE00_decisive_support_prelude": (0x0804FE00, 0x0804FF64, "22aff1765123967d25c360be91c69e29b133063f215f24ed4173ff62faec0afe"),
    "0805040C_decisive_support_pair_wrapper": (0x0805040C, 0x08050424, "12b2bf99ef4eed78bc48bee8a1b95e427b5f48134ce87e02c06b70254d960b8c"),
    "08050424_decisive_accepted_apply": (0x08050424, 0x080504BC, "dab8e4da5af90c2e090e629385f01a70a06e2379de9a464ae6824d2c26c89f7f"),
    "080504BC_decisive_confirm_wrapper": (0x080504BC, 0x08050514, "dc87f207a8342bc734106799bdeb14dbd2e62c259ca50057683bf4c168b9b8a0"),
    "080505D0_decisive_ai_gate": (0x080505D0, 0x080506B4, "bc2a2f62d01ad5337d1b82e1dfa9f306efc3a3f523b4873e9ef89ca500d9e127"),
    "080506B4_decisive_preconfirm": (0x080506B4, 0x080506E4, "17ee0506c1933c174387992047cc2a91e991f2f0a538fe147bf667e47dfe7334"),
    "080506E4_decisive_continuation": (0x080506E4, 0x0805075C, "b5738a6b8fc7f65f731dae2857ff5bf044582c603cb26ca1de85d20e7757e6cd"),
}

GBA_BATTLE_DUEL_ROM_BODY_SHA256 = {
    "08043A94_duel_approach_state": (0x08043A94, 0x08043AF8, "2b60f7765e3d0129cbf2d9b802c4268bdfd4aa8a88054b04cbee63512dfe1c10"),
    "08043B24_duel_chatter": (0x08043B24, 0x08043C60, "86fd7451e570703edf76045729daa258162a0eb40cc1e58f7affdb4e198d4a53"),
    "08043C60_duel_escape_selector": (0x08043C60, 0x08043D48, "236cddd99ff19eaf0449b8e1bef55f178389b37d09c2c78073877e4954b50d19"),
    "08043D48_duel_advantage_selector": (0x08043D48, 0x08043E20, "b07dc0bd236c4e703f694e5ff778cb954d8e5c80f149b45207ec7d3704316b74"),
    "08043E20_duel_combat_score": (0x08043E20, 0x08043F74, "f8b3dc186effb791c7811b8d45bb633aea07cb7fbaf2e6e7c92bfbee5a1386e8"),
    "08043F74_duel_damage": (0x08043F74, 0x08043FBC, "41c246622ba2621548ef1970774ebd446a9e24086ecb10eb05fac6181539c383"),
    "08043FBC_duel_attacker_selector": (0x08043FBC, 0x080440B0, "b7d72d51935245fbefacb8540d7206befbab2af53e38f471a56d467c401900b5"),
    "080440B0_duel_block": (0x080440B0, 0x08044118, "c367113cc21e4bef91a8af9fa055f0af6948fc3f314e67a2ebb90dd4e7183dec"),
    "08044118_duel_death_check": (0x08044118, 0x080441B8, "df784d54dc5f3d98e804dfdf7e757bcd99ba3c6a12cd9078886a1770304c92d7"),
    "080441B8_duel_wound_apply": (0x080441B8, 0x08044354, "e10626127332424be3e4fc870990d77b2b2374d5cdb631efb1be260c7bddba29"),
    "08044354_duel_combat_turn": (0x08044354, 0x0804483C, "34c2386fe851b07e592216c614b90b84350fb5db1695ed7553b38f05546dd367"),
    "0804483C_duel_pre_turn_event": (0x0804483C, 0x080449B4, "1f6155bac5d8515248c3d19b21738b4cb1e6d53ae59f25c25f8392b005eb858f"),
    "080449B4_duel_round_state": (0x080449B4, 0x08044B04, "44f40a2a6e3e2375e9a6b4ff40a6f94ead0ac918a1e2cde941730131d5ab3c9a"),
    "08045020_duel_pursuit_sequence": (0x08045020, 0x08045130, "7553b9032fd5d56f8aba3e3d9c58634a534964b19b3b29dfa3ed7162cbe48b2c"),
    "08045130_duel_horse_test_bridge": (0x08045130, 0x08045158, "4c708bfc4af5d8bbe600a667d182c35523d0105384715d8e8a43a1f2cc480808"),
    "08045158_duel_pursuit_mode": (0x08045158, 0x08045378, "ddd496c3b76fd5652a16bd6b22ecc46d53cb903dab3e935674c49d47057a105d"),
    "08045378_duel_pursuer_special": (0x08045378, 0x08045484, "6b281c9e64fc30c8aba941c7117da2f90ffc34dca8f2119df1ceb339f30c701f"),
    "08045484_duel_flee_special": (0x08045484, 0x08045708, "b17acfa3acb533f113787812a693f3ff998cc07050c89088cef09b317bbdd4e4"),
    "08045708_duel_escape_state": (0x08045708, 0x08045AF8, "c60983078d1b7a5ed3f02e378e84b089e4ae0bbd950f77bd493249e75c15c2a8"),
    "08045C08_duel_fsm_dispatch": (0x08045C08, 0x08045C3C, "c104368cc806a40603be611e827d5d5daccef9802991243cc56eca1780fef107"),
    "08045C3C_duel_fighter_core": (0x08045C3C, 0x08045CEC, "b1906f18076f9f4b2bc4b2f2319b50af7775a4aab78dcbb7ff2f35bff7f442a5"),
    "08045CEC_duel_fighter_builder": (0x08045CEC, 0x08046034, "9598a3cf21bb78eabeeb14e71fe094059b9473cc04ad8bd44d845452fa7b0020"),
    "08046034_duel_wait_writeback": (0x08046034, 0x08046080, "0a8ebb5a8f972e9bc58fea3d4cf971821eb9c0fe3b0231515f3544094b1e9c84"),
    "08046080_duel_result_tail": (0x08046080, 0x08046198, "481efd317232f3f79540f73bce2c90bc94d0fb255df30c07127f41dfc789d2e9"),
    "08046810_duel_scene_init": (0x08046810, 0x080469E4, "6bff701f14780fd94f73bc5c6c73e32c4462f05687f1b3cad63a30018f27c23f"),
    "080469E4_duel_scene_init_tail": (0x080469E4, 0x08046AD8, "633fb17c48b7b6b29fc2112846db487102fde6fca36a6d52eacd8de58835ed97"),
    "08046AD8_duel_common_wrapper": (0x08046AD8, 0x08046C14, "e0b7db1f2eca8951b773f97dd4f396721354e1cf7effcb10a60289769c3973b2"),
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
GBA_BATTLE_ROUTE_AND_OUTER_TAIL_DIRECT_CALLERS = {
    0x0802E7E4: (0x0803099E, 0x08031138, 0x0803C666),
    0x0802F9A4: (0x080309BA,),
    0x0802646C: (
        0x08022BF2,
        0x08022C2C,
        0x08022C8E,
        0x08022D8A,
        0x08022E3E,
        0x08022E5C,
        0x08022EC6,
    ),
    0x08023780: (0x0804C976,),
    0x080506E4: (0x0804D2C0, 0x0804D2D4),
    0x08034D8C: (0x0804CE54,),
}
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
    "08047FCC_deploy_manual_or_auto_wrapper": (0x08047FCC, 0x0804802C, "0b92fb936892a23b4642a2b77f0eb8bda91671ad7f85d4543308df4c83842aca"),
    "0804822C_initial_mode_ring_deploy": (0x0804822C, 0x080484F8, "8c1b1bf53c70ae61e6887ea84093e357439b2c44d14094453f40fd94efc9475e"),
    "08049100_inactive_mode_ring_deploy": (0x08049100, 0x0804936C, "8ad4fab10b36b658b77e9ee2390cf2d461025f0cd10430e428318f6fc6b49ff6"),
    "08049370_two_side_inactive_deploy": (0x08049370, 0x08049390, "32d7f8ac8fadfd03e9cf4f3af09f74d13444f60ee474d79630227c7354971334"),
    "0804AA38_fresh_scene_through_deploy": (0x0804AA38, 0x0804AC8C, "3ad6ee570e5b294033def43ced3766c12866f9bd8d75a8ab9ca39416c6eab5ef"),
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
    "080BA8A0_init_entry_visual_delta": (0x080BA8A0, 0x080BA914, "733b290ba957f7492e8b0d7e67fec785eb2a71a762a5f8672838369bd66e859e"),
    "080BB390_init_entry_movement_tween": (0x080BB390, 0x080BB480, "5a225ca15e467d33d8c6b84ac52b50b781cd1eb9ad1765db89bb1299389f2bbb"),
    "080BF204_auto_move_presenter_reset": (0x080BF204, 0x080BF228, "b4a159ff5af68ab4cb2eb10ac91fe514227b82245bff0531cfad2e52fb1fcfd1"),
    "080BC254_presenter_helper_close": (0x080BC254, 0x080BC2B4, "cc13c227c3bfa65cd497a41a2114e635b1ac8e504544935146717873a645b34c"),
    "080D0B78_cursor_active_predicate": (0x080D0B78, 0x080D0B8A, "4edde84a4e4e962bd096069b1ac12d15051920a9fba81be71af52f4e1715b0e3"),
    "08035E50_gated_cell_redraw": (0x08035E50, 0x08035E90, "dca51a03003de8b7451df6094748d1c8214a43844a87d893e2d25f0aa69556c1"),
    "08036444_overlay_transform": (0x08036444, 0x080364C2, "3b82a1a52deaf32be55a5be45b21f89d6508a414efd1239cf02ba7ac94ae1978"),
    "08034E30_overlay_packed_ptr": (0x08034E30, 0x08034E70, "646c97fe65ce247e707a7bc4a4680a05a988551a32afbab897e7932c76f4f698"),
    "08034E98_overlay_snapshot_seed": (0x08034E98, 0x08034EF8, "c8f8b00df6f9479167e6f8d28c31089c0c871506bef0859d408042aa0fa96c4a"),
    "080BED20_overlay_copy_l0": (0x080BED20, 0x080BED8C, "d9f424bb5c395a9c818172bf36c216d9623c20d7355075ff26accf97fa285d42"),
    "080BED8C_overlay_copy_l1": (0x080BED8C, 0x080BEDF8, "cb5d2a7f6ade51e727ad97d8ece0aed99b8387b50ca2d537e9620e751a8901f4"),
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

GBA_BATTLE_DEPLOY_WRAPPER_08047FCC_BL_CALLS = (
    (0x08047FE8, 0x0805C5DC),
    (0x08047FFA, 0x0805BE20),
    (0x08048010, 0x0804787C),
    (0x08048020, 0x08047F40),
)

GBA_BATTLE_DEPLOY_WRAPPER_08047FCC_DIRECT_CALLERS = (
    0x08048434,
    0x08049320,
)

GBA_BATTLE_DIRECT_HEAD_BIT_WRITE_0805BF08_DIRECT_CALLERS = (
    0x080319CE,
    0x08047854,
    0x08047860,
    0x0805DCF6,
    0x0805DD02,
    0x080652AA,
    0x080652B6,
    0x080B8122,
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
    "08030218_auto_route_consumer": (0x08030218, 0x0803090C, "5239b2123536e866cc22e2dae83dd2980024a1b89560b796909cbc1b17c2f906"),
    "0802FC28_route_next_direction": (0x0802FC28, 0x0802FF9C, "e9f8d030ea18c92f0eab42e29caee49f9bf14f432bb5866a7bf6015a14204673"),
    "0802FF9C_selected_route_next_direction": (0x0802FF9C, 0x0802FFD0, "641909b8919eda72ace3ab2a615b3bb95437b791ce7b1050dd33d7da007733af"),
    "0802C85C_enemy_target_menu_dispatcher": (0x0802C85C, 0x0802C9E0, "c25e966fee78c20be7b4f35d1ae3f8c870b9caf4bb168884187e7bf6567210cc"),
    "08032B44_primary_command_predispatch": (0x08032B44, 0x08032C24, "a34efd43eb2c122377ccf087f201a272d538ae69a6a470187b28541f2775162b"),
    "08032C24_primary_command_availability": (0x08032C24, 0x08032EF0, "1d076d5453886edc1086ed18c506e23f704b59443da4a394033a35c81b078497"),
    "08032EF0_primary_command_dispatcher": (0x08032EF0, 0x08033038, "82ecb3d6d8e5228e6a4dc7e30698c495ed1e5a143f8891b337f8d9fd71e743fc"),
    "0803C514_selected_overlay_target_accept": (0x0803C514, 0x0803C5CC, "307302e7343e1bf2acb04d6d5e9e0108a8387819aa59e08dd587a989b6d3adab"),
    "0803C5CC_selected_overlay_builder": (0x0803C5CC, 0x0803CA2A, "a00012dfb4b21afda02cf6d2c7d6051c3773e0481f1ef4c3699b638a0bf81eb0"),
    "0804BBF0_selected_overlay_rebuild": (0x0804BBF0, 0x0804BC0C, "53285d0568b72bc83177b7e7bf1a50e16d7011a8e9222f63d44304ea99a780bd"),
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

GBA_BATTLE_DUEL_RESULT_BRIDGE_BL_CALLS = (
    (0x0802B302, 0x08046C14),
    (0x0802B320, 0x0805BC24),
    (0x0802B360, 0x08007C64),
    (0x0802B37A, 0x0805FB58),
    (0x0802B38C, 0x0805F198),
    (0x0802B3A8, 0x0805E788),
)

GBA_BATTLE_DUEL_CATEGORY7_BL_CALLS = (
    (0x0805EEF4, 0x0805FB58),
    (0x0805EEFE, 0x0805CF0C),
    (0x0805EF0A, 0x08007210),
    (0x0805EF36, 0x0805BC24),
    (0x0805EF44, 0x0805BC24),
    (0x0805EF54, 0x0805DBA4),
    (0x0805EF5E, 0x080402A0),
    (0x0805EF72, 0x08060FC8),
    (0x0805EF7C, 0x0805AB40),
    (0x0805EF8C, 0x0805EEA0),
    (0x0805EFAA, 0x0805DD80),
    (0x0805EFC4, 0x0805E2E0),
    (0x0805EFCE, 0x0805D5C8),
    (0x0805EFD8, 0x0805AA40),
    (0x0805EFE6, 0x0805EED8),
    (0x0805EFF4, 0x0805FB58),
    (0x0805EFFE, 0x0803FE9C),
    (0x0805F016, 0x08058E88),
    (0x0805F020, 0x0803FF80),
    (0x0805F02C, 0x0803EDE0),
    (0x0805F060, 0x0805EEA0),
    (0x0805F06E, 0x0805BC24),
    (0x0805F07A, 0x0805E2E0),
    (0x0805F084, 0x0805D5C8),
    (0x0805F08E, 0x0805AA40),
    (0x0805F09A, 0x0805DBFC),
    (0x0805F0C0, 0x0805EEA0),
    (0x0805F0CA, 0x0805DAC4),
    (0x0805F0DE, 0x0805DD80),
    (0x0805F104, 0x0805BC24),
    (0x0805F112, 0x08008034),
    (0x0805F11A, 0x08018EA0),
    (0x0805F124, 0x0805A708),
    (0x0805F136, 0x0805AB40),
    (0x0805F152, 0x0805F0A8),
    (0x0805F166, 0x0805F048),
    (0x0805F172, 0x0805EEA0),
    (0x0805F17C, 0x0805AC1C),
    (0x0805F18A, 0x0805EED8),
    (0x0805F1B0, 0x0805BC24),
    (0x0805F1BC, 0x0805DBA4),
    (0x0805F1C6, 0x0805BC24),
    (0x0805F1D2, 0x0805DBD0),
    (0x0805F1DC, 0x08009040),
    (0x0805F1F2, 0x0805EF18),
    (0x0805F202, 0x0805F0EC),
)

GBA_BATTLE_ENEMY_HANDLER_DIRECT_CALLERS = {
    0x0802975C: (0x0802691A,),
    0x08029BD4: (0x080269C0, 0x08026E10, 0x08026FE8),
    0x0802A538: (0x080267B6,),
    0x0802A8F0: (0x080267D2,),
    0x0802B3B8: (0x08026B82,),
    0x0802B620: (0x080266C8,),
}

GBA_BATTLE_ROOT_LADDER_ROM_BODY_SHA256 = {
    "08022FA8_root_strategy_ladder_full": (
        0x08022FA8,
        0x08023050,
        "220940a258e12a321ee866a620acc8c3bc6b94a5d370113a2deff37b022dee7f",
    ),
    "0802231C_def_top_ladder_full": (
        0x0802231C,
        0x08022570,
        "2b9a6b447b377f29e2668f6208499da7f5353c15362f5cd4526559ab7db03b47",
    ),
    "08022570_def_zako_ladder_full": (
        0x08022570,
        0x080227EC,
        "51d1e25257f7769d0668c26d7055bb4f19ec9976f6e413e9ba644fa662f866a2",
    ),
    "080227EC_off_top_ladder_full": (
        0x080227EC,
        0x080228F8,
        "39c7d1b0bd49d58925bcc6c11a0857098311049fd27fb636fcca3e65ca8d4b85",
    ),
    "080228F8_off_zako_ladder_full": (
        0x080228F8,
        0x08022A7C,
        "98063bb20346023213b41358f98d6000356a9383325b24751abde9bca901f06e",
    ),
    "08022A7C_sup_other_ladder_full": (
        0x08022A7C,
        0x08022B60,
        "a9e13759a8fad2e12191b5cdfaafded1fe53651cfaeedddbd17c1aa14636dbf9",
    ),
}

GBA_BATTLE_MOVE_CONTACT_ROM_BODY_SHA256 = {
    "08023B54_shared_candidate_argmax": (0x08023B54, 0x08023C54, "e7571158cefbd3b9c7ec7aca2314f4ea1220a614e58478c6da4cc93dd5be4b8a"),
    "08023C54_shoot_target_scorer": (0x08023C54, 0x08023CC4, "7f5c4d42b62b328574f3509533d3ad058375996934f11241f251ea9c729e6286"),
    "08023CC4_catapult_target_scorer": (0x08023CC4, 0x08023D2C, "ba16e516fb3ba5028d59331194b3a8cbdeaf47f3395a1e304e01f43c41b073c0"),
    "08023E34_weak_contact_callback": (0x08023E34, 0x08023EC4, "893add504078ff1ca0242eab9b9c4e34b0e0b588ef15a379f9495212813132e6"),
    "08023D2C_charge_target_scorer": (0x08023D2C, 0x08023E34, "75b1cdd29449d8f5d541fa42d24500b5a1b5227c512f62342336b3fb47bceade"),
    "08023EC4_duel_target_scorer": (0x08023EC4, 0x08024054, "0f25b417c4f93b44320cd7a728eb22309d577dcab343f18866f4818203946df3"),
    "08024984_duel_target_picker": (0x08024984, 0x08024A5C, "c242313578c58f7ddae69373fadfca046745776d1daeef98cca8ec541c6cdad4"),
    "08024054_strong_target_callback": (0x08024054, 0x080240C4, "3a25cd9da539355892ffbbf42d942875e202c7661ef664eb0090ce4827723ab7"),
    "080240C4_nearby_pressure_callback": (0x080240C4, 0x0802414C, "a2ac12320092f727d92f2f90c045afd09211cd847d11c4b1381ca5a0569ea5cf"),
    "0802484C_shoot_target_picker": (0x0802484C, 0x08024898, "326c77b86f92cef41a0740178d2eb69e4ea90278ef0d0dd662f40ef3c35cbfe7"),
    "08024898_catapult_target_picker": (0x08024898, 0x080248E4, "765acc5b63a63cc564d4e7c1d44f69959ec3b4e39d4686b5cddeee60f2923bdb"),
    "080248E4_weak_contact_picker": (0x080248E4, 0x08024934, "aa6ef8b795d3d3f83d26df4bb96069c8951ee8fcabc636e8d644862940df67ec"),
    "08024934_charge_target_picker": (0x08024934, 0x08024984, "2eedc7658c8d280245343ad53b33bf592fbb63cf9f02e4be37cdc7bb949b2a39"),
    "08024A5C_strong_target_picker": (0x08024A5C, 0x08024ACC, "ccc72a7cf1c79218f3e895ae0396998ff7724d9b8042ea16e2cedd459c6626b6"),
    "08024ACC_nearby_pressure_picker": (0x08024ACC, 0x08024B18, "9bc447322ab6cc96b28115189ed7ff52f11feb5f720c40459f46189337581e07"),
    "080254C4_moveforhashigo": (0x080254C4, 0x080255E8, "f196b53769b526bd75262c16d29a508684a47234c142302fbc58dbc59acf7836"),
    "080255E8_moveforhashigo2": (0x080255E8, 0x08025738, "d3243a73344b0790dacba6eb65d17cb60bb48cb0f9ae128d5980b921338d1c0e"),
    "08025738_moveforrakuseki": (0x08025738, 0x0802583C, "4d9e365a62408e3fdca5187de8aeccf0388bac78ad96614f14907df8451b6d5f"),
    "0802583C_moveformonatk": (0x0802583C, 0x08025968, "f6240efe971f158c69b58ffd7d58c3e769f3b323325b07c53a08bab11dca01f7"),
    "08025968_movefortouseki": (0x08025968, 0x080259EC, "4cddfc9bb7280e42eedd375c54d08ef4b30f70272fd80198cfcd88102610ff3f"),
    "0802CEFC_closest_cell_selector": (0x0802CEFC, 0x0802D028, "52a85166c0c49dcec37d32c453e0c8c2700931d5216d66f29f21d51ff4aee067"),
    "0802D280_mon_contact_callback": (0x0802D280, 0x0802D2E4, "a386a42aa6eaac97ac9373b4a001ff94d6a6cfd104561092105bd6cc05ef5b2d"),
    "0802D2E4_mon_contact_selector": (0x0802D2E4, 0x0802D31C, "d404cb98c2d6009f839f93289478400e31ccd3ddd53101d402049a63bbb5efe8"),
    "0802D388_hashigo_cell_callback": (0x0802D388, 0x0802D3FC, "d0752b8105abe31bd6fbd54b7a781fc3f098770a65221c5162249573e7a82dba"),
    "0802D3FC_hashigo_vertical_enemy": (0x0802D3FC, 0x0802D488, "fca12346d290f8f5e425f986f5a91ad2efbcc46d3022e6a7975181aa0c6e952a"),
    "0802D488_hashigo_selector": (0x0802D488, 0x0802D604, "b43420e30250c7866b46fc1641a25bb064e271202cdb0f169871fd228ec37a21"),
    "0802D604_hashigo2_cell_callback": (0x0802D604, 0x0802D6A0, "9420e17447e3bc56c80c501a8116b8996aff7b4392ea8ee812c9ae6ed6ddf083"),
    "0802D6A0_hashigo2_selector": (0x0802D6A0, 0x0802D6D8, "90a6517f50e74f04464909499df28ec4bd097364700c6fe2226065a101a6b2fc"),
    "0802D8A0_rakuseki_cell_collector": (0x0802D8A0, 0x0802D9BC, "6ba68796bb1c843d90b3085b43682d6c0ea8456e799994d1a87474cff05f6288"),
    "0802D9BC_touseki_distance_score": (0x0802D9BC, 0x0802DA78, "761b3762ac62a17f70f47954f8b5958a1eacec4dc087f034a5fdf67c319f0d2d"),
    "0802DA78_touseki_terrain_predicate": (0x0802DA78, 0x0802DAB4, "3a8de96a3654af3c706c5eba32419e8bb6938f71fe5bb479119a8b33ca5767d9"),
    "0802DAB4_touseki_selector": (0x0802DAB4, 0x0802DF38, "bdba2a8e67c29452c2fa7553fb1f1a34637ddf67541385b2ba2f072eb092b0f1"),
    "0803F3A0_height_delta": (0x0803F3A0, 0x0803F428, "50f08a87af556289e287e2beb382bc137cc56339ecae1ed42343823564c2aa3c"),
    "0805BD18_side_wrapper_family": (0x0805BD18, 0x0805BD98, "536084f67e9719195d54841f557eed1d405672a6390f109ebbd3c0d68c12b4f7"),
    "080259EC_escape_step_cost": (0x080259EC, 0x08025BC0, "21ebb7ff0fe3d7977829b8ea7cdee599922e89b2a8108f216a34622529248fb8"),
    "08025BC0_move_to_contact_selector": (0x08025BC0, 0x08025F30, "6eb89b746a881ccd8cb910f28197bd876c3f2dabeecb21f092a7ce1a6a1fb59e"),
    "08025F30_move_to_escape_full": (0x08025F30, 0x080260CC, "f8737562c7bb5ba63b7ac052509427384b242deacdcd3825bf7bb0edcdd3317b"),
    "080260CC_relocation_selector_apply": (0x080260CC, 0x08026294, "74ed2ef6c8575010a7b2bfe2aaaf07db36073bc2e7a9ac3ec057727bf23d8c6c"),
    "08026294_gate_assault_wrapper": (0x08026294, 0x0802646C, "5718eab1aad2050b2ffae02cc10fe6f4933225851b85a469fbbdfc7ace20f232"),
    "08026638_catapult_wrapper": (0x08026638, 0x080266E8, "8b785f54b163101987366b9b7271f4cb9c03135fbe06a827b85793612a78d685"),
    "080266E8_ranged_wrapper": (0x080266E8, 0x080267EC, "e8aa41b10ac1a6b096ee8c948d89405dda469a6db790181d66b2d4aed70bf95d"),
    "080267EC_shared_auto_charge_wrapper": (0x080267EC, 0x08026944, "a69092a65d2beee8247025d5d4f681443fed75608b852c35b05bff1eff6df906"),
    "08026944_shared_attack_wrapper": (0x08026944, 0x08026A84, "6c8e7c25d4cd950e487b784771b17052b13819a499c7c127a9eba9d470585815"),
    "08026A84_shared_auto_duel_wrapper": (0x08026A84, 0x08026BA0, "c93fa601c6acf2d3a7dac27733e42545716776190f61e907db64267479795a8d"),
    "08026BA0_move_and_contact_wrapper": (0x08026BA0, 0x08026EC4, "0d1f9a2293504696633aba89e5efe1bd1e1f44039a2e3d5d9b5006ae48ebf942"),
    "08026EC4_friend_mirrored_wrapper": (0x08026EC4, 0x0802709C, "4585080e2edfebbbd2791df3d2195b4d045af99b48a3bb5483fe9d692c3afd97"),
    "0802AA98_duel_score_helper": (0x0802AA98, 0x0802AB38, "9c7acb25e90ff8ecce5bfac9673665b33c08eb21f22d20a652179f97f6d245fe"),
    "0803F428_ranged_bitset_clear": (0x0803F428, 0x0803F478, "9999eb6efa5f0f47e0072b41c1a240704c0014f06cf88380ea9cf82d5c4bd92c"),
    "0803F478_ranged_bitset_read": (0x0803F478, 0x0803F500, "5cb1cb2532aa5649b445d5badfd194be1f8f54aa37b4b801a4e3370ac7e94a02"),
    "0803F500_ranged_bitset_write_raw": (0x0803F500, 0x0803F560, "db36d82d1911beeb4466b1b78b1e969fd81145037efd061b14f007415a94eed1"),
    "0803F560_ranged_bitset_test": (0x0803F560, 0x0803F5A4, "656dbbbcd8409172ee4e82b4c0c563a9bcb3635450ecd5dcb1b96535d45c1ed7"),
    "0803F5A4_ranged_bitset_set": (0x0803F5A4, 0x0803F660, "d5b02ba12262c830b6b0fb2d6de2a937f91f636a9384bf690079cb0d3ac25ab0"),
    "0804E00C_ranged_cell_predicate": (0x0804E00C, 0x0804E200, "a36044853ce208ce05afc3e87b997906ed5bc722b3feb6f70e4747a5697a9f52"),
    "0804E200_ranged_cell_prepass": (0x0804E200, 0x0804E304, "8e98c72bc3d1554626d7c51df4a758eb215d378113683bc4285e346fd2993113"),
    "08024264_targeted_defection_score": (0x08024264, 0x080243C8, "58b4fc386eb807abce04cbde50721a6c82ebf33980877513f8b6da94f699ab59"),
    "080243C8_targeted_defection_score_callback": (0x080243C8, 0x08024454, "fe3063986043d494358fca83bff7c1b91e5f38e61cdce45a608ed106ef719394"),
    "08024D68_targeted_defection_picker_c": (0x08024D68, 0x08024EC8, "64713c90123a8cac1ebc27f4119b2c28bed5ab6ecd55e8d53c552b411a191e7e"),
    "0805C598_main_class_predicate": (0x0805C598, 0x0805C5DC, "5c15dc5b7902d0d3361414093ee6188d6e1af30a8d4d36f5e2eaa26e05301073"),
}

GBA_BATTLE_MOVE_CONTACT_BL_CALLS = {
    0x08023B54: ((0x08023B98, 0x080CBB38), (0x08023BAC, 0x08071148), (0x08023C12, 0x08000ECC)),
    0x08023C54: (
        (0x08023C64, 0x0805A738), (0x08023C72, 0x0805A75C),
        (0x08023C7C, 0x0803F560), (0x08023C96, 0x0805ACF8),
    ),
    0x08023CC4: (
        (0x08023CD4, 0x0805A738), (0x08023CE2, 0x0805A75C),
        (0x08023CEC, 0x0803F560), (0x08023D06, 0x0805ACF8),
    ),
    0x0802484C: ((0x0802486E, 0x0804E200), (0x08024876, 0x08023B54)),
    0x08024898: ((0x080248BA, 0x0804E200), (0x080248C2, 0x08023B54)),
    0x080248E4: ((0x080248FC, 0x0805ACF8), (0x0802490E, 0x08023B54)),
    0x08023D2C: (
        (0x08023D40, 0x0802CB60), (0x08023D6E, 0x0802C028),
        (0x08023D94, 0x080284DC), (0x08023DA0, 0x080288D4),
        (0x08023DB8, 0x080284DC), (0x08023DC4, 0x080288D4),
        (0x08023DD8, 0x08071278), (0x08023DEA, 0x0805BEA8),
    ),
    0x08024934: ((0x0802494C, 0x0805ACF8), (0x0802495E, 0x08023B54)),
    0x08023EC4: (
        (0x08023EDA, 0x0802CB60), (0x08023EEE, 0x0802C500),
        (0x08023F0C, 0x08040BC0), (0x08023F1A, 0x0805BEA8),
        (0x08023F2C, 0x0805A6B8), (0x08023F36, 0x0805C0DC),
        (0x08023F5A, 0x08071468), (0x08023F70, 0x0805A6B8),
        (0x08023F7A, 0x0805ACF8), (0x08023F9A, 0x0805B380),
        (0x08023FA8, 0x0805B420), (0x08023FB0, 0x08071500),
        (0x08023FD6, 0x0802AA98),
    ),
    0x08024984: (
        (0x0802499C, 0x08006AF4), (0x080249D2, 0x0805B4A4),
        (0x08024A02, 0x0805B180), (0x08024A20, 0x08023B54),
        (0x08024A36, 0x0805A6B8),
    ),
    0x08024A5C: ((0x08024A86, 0x0803FF80), (0x08024AB4, 0x08023B54)),
    0x08024ACC: ((0x08024AF0, 0x08023B54),),
    0x080254C4: (
        (0x080254D4, 0x0805C470), (0x080254E8, 0x0805A780),
        (0x0802550E, 0x0803F7F0), (0x0802551E, 0x0803F050),
        (0x08025534, 0x0803F7F0), (0x0802553C, 0x0803F000),
        (0x0802554E, 0x0805C6D0), (0x08025586, 0x0805A738),
        (0x08025594, 0x0805A75C), (0x080255A6, 0x0802D488),
        (0x080255BC, 0x08070924), (0x080255CE, 0x08030F44),
    ),
    0x080255E8: (
        (0x08025602, 0x0805A780), (0x08025624, 0x0805C470),
        (0x08025640, 0x0803F7F0), (0x08025660, 0x0803F050),
        (0x08025676, 0x0803F7F0), (0x08025686, 0x0803F000),
        (0x08025698, 0x0805BD48), (0x080256D8, 0x0805A738),
        (0x080256E8, 0x0805A75C), (0x080256F6, 0x0802D6A0),
        (0x0802570A, 0x08070924), (0x08025718, 0x08030F44),
    ),
    0x08025738: (
        (0x08025748, 0x0805C470), (0x08025758, 0x0805A780),
        (0x0802575C, 0x0803F000), (0x0802576E, 0x0805BD48),
        (0x08025784, 0x0803DF44), (0x080257A6, 0x0804DB74),
        (0x080257BE, 0x0802D8A0), (0x080257DA, 0x08071500),
        (0x08025814, 0x08070924), (0x08025822, 0x08030F44),
    ),
    0x0802583C: (
        (0x0802584C, 0x0805C470), (0x08025854, 0x0803EEA8),
        (0x08025866, 0x0805BD6C), (0x08025878, 0x0803F000),
        (0x0802588A, 0x0805BA64), (0x0802589C, 0x0805BB14),
        (0x080258B2, 0x0805A738), (0x080258C2, 0x0805A75C),
        (0x080258DC, 0x0802D2E4), (0x080258F2, 0x0805BB14),
        (0x08025906, 0x0803F050), (0x0802591C, 0x0803F7F0),
        (0x0802592E, 0x0803DEA8), (0x08025942, 0x08070924),
        (0x08025950, 0x08030F44),
    ),
    0x08025968: (
        (0x08025986, 0x0802DAB4), (0x0802599A, 0x0803F050),
        (0x080259B0, 0x0803F7B8), (0x080259C4, 0x08070924),
        (0x080259D2, 0x08030F44),
    ),
    0x080259EC: (
        (0x08025A32, 0x0803F7B8), (0x08025A4A, 0x0805A738),
        (0x08025A62, 0x0805A75C), (0x08025A86, 0x0803E8EC),
        (0x08025AA0, 0x0803DF98), (0x08025ABE, 0x0805C68C),
        (0x08025AEC, 0x0803EC88), (0x08025B06, 0x0805BA64),
        (0x08025B2C, 0x0805C6D0), (0x08025B4A, 0x0802E2A4),
        (0x08025B98, 0x0804D5F8),
    ),
    0x08025BC0: (
        (0x08025BD8, 0x0805C470), (0x08025C00, 0x0805C4A4),
        (0x08025C20, 0x0804D5A8), (0x08025C4A, 0x0803F8D0),
        (0x08025C7C, 0x0805B044), (0x08025CA8, 0x0805A780),
        (0x08025CB4, 0x0803F7B8), (0x08025CD2, 0x0803E8EC),
        (0x08025CEA, 0x0803E028), (0x08025D02, 0x0803EC88),
        (0x08025D1C, 0x0805BA64), (0x08025D40, 0x0805C6D0),
        (0x08025D62, 0x0802E2A4), (0x08025D80, 0x0804D5F8),
        (0x08025DE4, 0x0802E2A4), (0x08025E18, 0x0803EDA0),
        (0x08025E74, 0x0804D55C), (0x08025EA0, 0x08071468),
        (0x08025EE8, 0x0805A780), (0x08025EF6, 0x0803F7B8),
        (0x08025F04, 0x08030F44), (0x08025F14, 0x08070924),
    ),
    0x08025F30: (
        (0x08025F36, 0x0803EF78), (0x08025F48, 0x0805C614),
        (0x08025F5C, 0x08023A4C), (0x08025F68, 0x0805A780),
        (0x08025F7C, 0x0805B044), (0x08025FE4, 0x080259EC),
        (0x08026002, 0x0803F7B8), (0x0802600E, 0x08071194),
        (0x0802606C, 0x0805A738), (0x08026084, 0x0805A75C),
        (0x080260A0, 0x08070924), (0x080260AE, 0x08030F44),
    ),
    0x080260CC: (
        (0x080260DA, 0x08023A4C), (0x0802611A, 0x0805B044),
        (0x08026148, 0x0805A780), (0x08026154, 0x0803F7B8),
        (0x08026172, 0x0803E8EC), (0x0802618A, 0x0803E028),
        (0x080261A4, 0x0803EC88), (0x080261BA, 0x0805BA64),
        (0x080261DA, 0x0805C6D0), (0x080261F6, 0x0802E2A4),
        (0x0802624C, 0x0805A780), (0x0802625A, 0x0803F7B8),
        (0x08026268, 0x08030F44), (0x08026276, 0x08026944),
    ),
    0x08026638: (
        (0x08026644, 0x0805BB40), (0x08026658, 0x0803EEA8),
        (0x08026664, 0x08026294), (0x0802667A, 0x08024898),
        (0x0802669C, 0x0802CB60), (0x080266AA, 0x0802C560),
        (0x080266BA, 0x08070924), (0x080266C8, 0x0802B620),
    ),
    0x080266E8: (
        (0x080266F4, 0x0805BB40), (0x08026700, 0x08026638),
        (0x08026716, 0x0805BA90), (0x08026728, 0x0805BABC),
        (0x0802673A, 0x0805BAE8), (0x08026756, 0x0805C470),
        (0x08026764, 0x08071468), (0x08026782, 0x0802484C),
        (0x08026796, 0x08070924), (0x080267A0, 0x0802C31C),
        (0x080267B6, 0x0802A538), (0x080267D2, 0x0802A8F0),
    ),
    0x080267EC: (
        (0x0802680E, 0x08024934), (0x0802683C, 0x0804D658),
        (0x08026866, 0x0805B4A4), (0x0802687E, 0x08071468),
        (0x080268B2, 0x0805C614), (0x080268EA, 0x080CBB6C),
        (0x0802690C, 0x08070924), (0x0802691A, 0x0802975C),
    ),
    0x08026944: (
        (0x08026954, 0x080248E4), (0x08026978, 0x0803F000),
        (0x0802698A, 0x0805B670), (0x080269A2, 0x08029784),
        (0x080269B2, 0x08070924), (0x080269C0, 0x08029BD4),
        (0x080269DA, 0x0803FF80), (0x080269F0, 0x080408F4),
        (0x080269FA, 0x0805BB6C), (0x08026A0E, 0x0804D658),
        (0x08026A20, 0x08025BC0), (0x08026A42, 0x0805BB6C),
        (0x08026A5C, 0x08070924), (0x08026A6A, 0x08028CF0),
    ),
    0x08026BA0: (
        (0x08026BAA, 0x080266E8), (0x08026BC0, 0x0805BB40), (0x08026BD6, 0x08025968),
        (0x08026BF2, 0x0805BB6C), (0x08026BFE, 0x0803F000), (0x08026C10, 0x0805BC24),
        (0x08026C22, 0x0805BEA8), (0x08026C34, 0x0805C470), (0x08026C4E, 0x0805C470),
        (0x08026C72, 0x0805A738), (0x08026C80, 0x0805A75C), (0x08026C8A, 0x08030F44),
        (0x08026C9A, 0x08070924), (0x08026CAE, 0x0805BB6C), (0x08026CC4, 0x0802CB60),
        (0x08026CE6, 0x080255E8), (0x08026D02, 0x08025738), (0x08026D1E, 0x080254C4),
        (0x08026D3A, 0x0802583C), (0x08026D50, 0x08026294), (0x08026D60, 0x080266E8),
        (0x08026D76, 0x080248E4), (0x08026D8A, 0x08070924), (0x08026D8E, 0x08027B3C),
        (0x08026DB0, 0x080267EC), (0x08026DC8, 0x0803F000), (0x08026DDA, 0x0805B670),
        (0x08026DF2, 0x08029784), (0x08026E02, 0x08070924), (0x08026E10, 0x08029BD4),
        (0x08026E2A, 0x0803FF80), (0x08026E40, 0x080408F4), (0x08026E4A, 0x0805BB6C),
        (0x08026E70, 0x0804D658), (0x08026E82, 0x08025BC0), (0x08026E9C, 0x08070924),
        (0x08026EAA, 0x08028CF0),
    ),
    0x08026EC4: (
        (0x08026ED4, 0x08024ACC), (0x08026EEA, 0x08026BA0),
        (0x08026F06, 0x0805A738), (0x08026F14, 0x0805A75C),
        (0x08026F1E, 0x08030F44), (0x08026F2E, 0x08070924),
        (0x08026F3C, 0x08026294), (0x08026F4C, 0x080266E8),
        (0x08026F62, 0x080248E4), (0x08026F76, 0x08070924),
        (0x08026F7A, 0x08027B3C), (0x08026F90, 0x080267EC),
        (0x08026FA0, 0x0803F000), (0x08026FB2, 0x0805B670),
        (0x08026FCA, 0x08029784), (0x08026FDA, 0x08070924),
        (0x08026FE8, 0x08029BD4), (0x08027002, 0x0803FF80),
        (0x08027018, 0x080408F4), (0x08027022, 0x0805BB6C),
        (0x0802704A, 0x0804D658), (0x0802705C, 0x08025BC0),
        (0x08027074, 0x08070924), (0x08027082, 0x08028CF0),
    ),
    0x08026A84: (
        (0x08026AA6, 0x08008F4C), (0x08026AB8, 0x08008F24),
        (0x08026AF6, 0x08024984), (0x08026B20, 0x0802CB60),
        (0x08026B34, 0x0802C500), (0x08026B4A, 0x08071468),
        (0x08026B5C, 0x0805BD48), (0x08026B74, 0x08070924),
        (0x08026B82, 0x0802B3B8),
    ),
    0x0802AA98: (
        (0x0802AAB2, 0x0805B0D8), (0x0802AAC0, 0x0805B0D8),
        (0x0802AACA, 0x08071278), (0x0802AADE, 0x0805B380),
        (0x0802AAEC, 0x0805B380), (0x0802AAF6, 0x08071278),
    ),
    0x0802CEFC: (
        (0x0802CF78, 0x080CBB38), (0x0802CF98, 0x0802CA2C),
        (0x0802CFC4, 0x08071468),
    ),
    0x0802D280: (
        (0x0802D29E, 0x0803E028), (0x0802D2B4, 0x0803E8EC),
        (0x0802D2CA, 0x0803DEA8),
    ),
    0x0802D2E4: ((0x0802D30C, 0x0802CEFC),),
    0x0802D388: ((0x0802D3B8, 0x0803EC88), (0x0802D3DE, 0x0803F7F0)),
    0x0802D3FC: ((0x0802D432, 0x0803DF98), (0x0802D44C, 0x0805C68C)),
    0x0802D488: (
        (0x0802D504, 0x0802D388), (0x0802D524, 0x0802CA2C),
        (0x0802D53C, 0x0802D3FC), (0x0802D55A, 0x0805ACF8),
        (0x0802D56A, 0x080CBFB0), (0x0802D598, 0x08071468),
    ),
    0x0802D604: (
        (0x0802D63A, 0x0803ED08), (0x0802D652, 0x0803F7F0),
        (0x0802D670, 0x0803ED08), (0x0802D682, 0x0803F7F0),
    ),
    0x0802D6A0: ((0x0802D6C8, 0x0802CEFC),),
    0x0802D8A0: (
        (0x0802D8B2, 0x0803F000), (0x0802D918, 0x0803DF44),
        (0x0802D932, 0x0803E028),
    ),
    0x0802D9BC: ((0x0802D9EE, 0x0802CA2C), (0x0802DA22, 0x0803F3A0)),
    0x0802DA78: (),
    0x0802DAB4: (
        (0x0802DAD2, 0x0805C470), (0x0802DAE8, 0x0805A780),
        (0x0802DB4C, 0x0803F050), (0x0802DBB0, 0x0803EC88),
        (0x0802DBC8, 0x0802DA78), (0x0802DC12, 0x0803E028),
        (0x0802DC2C, 0x0803E8EC), (0x0802DCAA, 0x0802D9BC),
        (0x0802DD2E, 0x0803F7B8), (0x0802DD76, 0x0803EC88),
        (0x0802DD8E, 0x0802DA78), (0x0802DDD2, 0x08071500),
    ),
    0x0803F3A0: (
        (0x0803F3EE, 0x0803EDA0), (0x0803F400, 0x0803EDA0),
        (0x0803F40A, 0x0802C9E0),
    ),
    0x0805BD18: (
        (0x0805BD28, 0x0805BC24), (0x0805BD32, 0x0803FF80),
        (0x0805BD58, 0x0805BD18), (0x0805BD7C, 0x0805BD18),
    ),
    0x0804E00C: (
        (0x0804E034, 0x0805BB40), (0x0804E04C, 0x0803EC88),
        (0x0804E086, 0x0805A738), (0x0804E094, 0x0805A75C),
        (0x0804E0A6, 0x0803F3A0), (0x0804E116, 0x0803F000),
        (0x0804E128, 0x0805C470), (0x0804E13A, 0x0803EC88),
        (0x0804E188, 0x0802C0C4), (0x0804E19A, 0x0805A738),
        (0x0804E1A8, 0x0805A75C), (0x0804E1BA, 0x0803F3A0),
        (0x0804E1D2, 0x0802C138), (0x0804E1EA, 0x0802C0C4),
    ),
    0x0804E200: (
        (0x0804E214, 0x0803F428), (0x0804E254, 0x0805A738),
        (0x0804E262, 0x0805A75C), (0x0804E274, 0x0802CA2C),
        (0x0804E2A2, 0x0804E00C), (0x0804E2BA, 0x0803F5A4),
    ),
    0x08024264: (
        (0x08024274, 0x0805C598), (0x08024286, 0x08009040),
        (0x08024298, 0x08008F24), (0x080242B0, 0x08006FC8),
        (0x080242CE, 0x08009000), (0x080242D8, 0x080090AC),
        (0x080242F0, 0x08009000), (0x080242FA, 0x080090AC),
        (0x08024320, 0x080082F4), (0x08024344, 0x08009000),
        (0x0802434E, 0x08006C64), (0x0802435A, 0x080CBFB0),
        (0x0802438C, 0x080CBB6C), (0x080243A0, 0x08071194),
    ),
    0x080243C8: (
        (0x080243DE, 0x0805A6B8), (0x080243FE, 0x08024264),
        (0x0802441C, 0x08032020), (0x08024436, 0x0805AB40),
    ),
    0x08024D68: (
        (0x08024D74, 0x08071468), (0x08024D80, 0x0803EF78),
        (0x08024D92, 0x0805C598), (0x08024D9E, 0x0803F000),
        (0x08024DB0, 0x0805BC24), (0x08024DBE, 0x08040834),
        (0x08024E06, 0x08023B54), (0x08024E42, 0x0805A6B8),
        (0x08024E62, 0x08024264), (0x08024E86, 0x08032020),
        (0x08024EAC, 0x0805AB40),
    ),
    0x0805C598: (
        (0x0805C5AC, 0x0805C558), (0x0805C5C0, 0x0805C558),
    ),
}

GBA_BATTLE_ESCAPE_DIRECT_CALLERS = {
    0x080259EC: (0x08025FE4,),
    0x08025F30: (
        0x08022360, 0x080223BE, 0x08022514,
        0x08022824, 0x08022D54, 0x08022D7A,
        0x08022DA2, 0x08022DF0, 0x08022E0A,
    ),
}

GBA_BATTLE_MOVE_SELECTOR_DIRECT_CALLERS = (
    0x08026A20,
    0x08026E82,
    0x0802705C,
)

GBA_BATTLE_PRECONTACT_DIRECT_CALLERS = {
    0x080254C4: (0x08026D1E,),
    0x080255E8: (0x08026CE6,),
    0x08025738: (0x08026D02,),
    0x0802583C: (0x08026D3A,),
    0x08025968: (0x08026BD6,),
    0x0802D2E4: (0x080258DC,),
    0x0802D488: (0x080255A6,),
    0x0802D6A0: (0x080256F6,),
    0x0802D8A0: (0x080257BE,),
    0x0802D9BC: (0x0802DCAA,),
    0x0802DAB4: (0x08025986,),
}

GBA_BATTLE_PRECONTACT_LITERAL_WORDS = (
    (0x0802CF40, 0x081E3780),
    (0x0802D318, 0x0802D281),
    (0x0802D4CC, 0x081E3780),
    (0x0802D6D4, 0x0802D605),
    (0x0802D8E0, 0x081E3780),
    (0x0802DB78, 0x081E3780),
    (0x0802DC00, 0x0200F03C),
    (0x0802DE70, 0x081E3780),
    (0x0802DF14, 0x0200F03C),
)

GBA_BATTLE_DUEL_AUTO_DIRECT_CALLERS = {
    0x08024984: (0x08026AF6,),
    0x08026A84: (0x08022666, 0x080228C2, 0x08022978, 0x08022AF2),
    0x0802AA98: (0x08023FD6,),
}

GBA_BATTLE_DUEL_AUTO_LITERAL_WORDS = (
    (0x08023F00, 0x0200EFFA),
    (0x08023F90, 0x0200EFB8),
    (0x08023FC8, 0x0200EFFA),
    (0x08023FF4, 0x0200EFFA),
    (0x08023FF8, 0x0200EFB0),
    (0x08023FFC, 0x000016A8),
    (0x08024008, 0x00001964),
    (0x08024020, 0x00000F9F),
    (0x0802403C, 0x00001193),
    (0x08024040, 0x0200EFB0),
    (0x080249B8, 0x0200EFFA),
    (0x080249BC, 0x0200EFFC),
    (0x080249C0, 0x0200EFB0),
    (0x080249C4, 0x0000FFFF),
    (0x080249F4, 0x0200EFFC),
    (0x080249F8, 0x0000FFFF),
    (0x08024A14, 0x0200EFFE),
    (0x08024A18, 0x0000FFFF),
    (0x08024A44, 0x08023EC5),
    (0x08024A48, 0x0000FFFF),
    (0x08024A50, 0x0000FFFF),
    (0x08026A98, 0x0200EFB8),
    (0x08026A9C, 0x00001D4C),
    (0x08026AC8, 0x0200FA3C),
    (0x08026AE4, 0x0200EFB0),
    (0x08026AE8, 0x0200EFBA),
    (0x08026B0C, 0x0200FA3C),
    (0x08026B10, 0x0000FFFF),
    (0x08026B6C, 0x0200FA3C),
    (0x08026B8C, 0x080D9860),
    (0x08026B90, 0x0200FA3C),
)

GBA_BATTLE_CHARGE_AUTO_DIRECT_CALLERS = {
    0x08024934: (0x0802680E,),
    0x080267EC: (
        0x08022658, 0x080226C4, 0x08022986,
        0x08022B00, 0x08026DB0, 0x08026F90,
    ),
}

GBA_BATTLE_CHARGE_AUTO_LITERAL_WORDS = (
    (0x08023D5C, 0x0200EFFA),
    (0x08023D60, 0x0200EFFE),
    (0x08023D80, 0x0200EFFA),
    (0x08023E20, 0x0200FA3C),
    (0x0802496C, 0x0200EFFA),
    (0x08024970, 0x0200EFFC),
    (0x08024974, 0x0200EFFE),
    (0x08024978, 0x08023D2D),
    (0x08026800, 0x0200EFB8),
    (0x08026804, 0x000007FF),
    (0x08026824, 0x0200FA3C),
    (0x08026828, 0x0000FFFF),
    (0x08026854, 0x0200FA3C),
    (0x08026894, 0x0200FA3C),
    (0x080268A8, 0x0200EFC8),
    (0x080268C8, 0x0200FA3C),
    (0x08026928, 0x0200EFB6),
    (0x0802692C, 0x0200EFB7),
    (0x08026930, 0x0200F450),
    (0x08026934, 0x080D97F8),
    (0x08026938, 0x0200FA3C),
)

GBA_BATTLE_REMOTE_AUTO_DIRECT_CALLERS = {
    0x0802484C: (0x08026782,),
    0x08024898: (0x0802667A,),
    0x08026638: (0x08026700,),
    0x080266E8: (
        0x080224D2, 0x08022674, 0x080228B4, 0x0802295A,
        0x08022AD4, 0x08026BAA, 0x08026D60, 0x08026F4C,
    ),
    0x0804E00C: (0x0804E2A2,),
    0x0804E200: (0x0802486E, 0x080248BA),
    0x0803F560: (0x08023C7C, 0x08023CEC, 0x08033A26),
    0x0803F5A4: (
        0x08033814, 0x080338BC, 0x08033992, 0x08033A6A, 0x0804E2BA,
    ),
}

GBA_BATTLE_REMOTE_AUTO_LITERAL_WORDS = (
    (0x08023CB8, 0x0200EFFC),
    (0x08024884, 0x0200EFFA),
    (0x08024888, 0x0200EFFC),
    (0x0802488C, 0x08023C55),
    (0x080248D0, 0x0200EFFA),
    (0x080248D4, 0x0200EFFC),
    (0x080248D8, 0x08023CC5),
    (0x080266D0, 0x0200FA3C),
    (0x080266D4, 0x0000FFFF),
    (0x080266D8, 0x080D97C8),
    (0x080267BC, 0x0200FA3C),
    (0x080267C0, 0x0000FFFF),
    (0x080267C4, 0x080D97E0),
    (0x080267DC, 0x0200FA3C),
    (0x0804E228, 0x081E3780),
)

GBA_BATTLE_MOVE_SELECTOR_COMPARATOR_HALFWORDS = (
    (0x08025D94, 0x4288),  # candidate enemy count cmp baseline
    (0x08025D96, 0xD900),  # candidate <= baseline continues
    (0x08025D98, 0xE08F),  # candidate > baseline rejects
    (0x08025DA6, 0x4288),
    (0x08025DA8, 0xD20C),  # candidate >= baseline enters equal-score path
    (0x08025E8A, 0x4288),  # candidate friend count cmp baseline
    (0x08025E8C, 0xD30F),  # candidate < baseline selects
    (0x08025E9A, 0x4288),
    (0x08025E9C, 0xD10D),  # unequal non-lower candidate rejects
)

GBA_BATTLE_ESCAPE_LITERAL_WORDS = (
    (0x08025F58, 0x0200FA3C),
    (0x08025FB8, 0x0200FA3C),
    (0x08025FBC, 0x0200EFD0),
    (0x08026098, 0x0200FA3C),
    (0x080260BC, 0x080D9714),
)

GBA_BATTLE_RELOCATION_DIRECT_CALLERS = {
    0x080260CC: (0x08022EAE,),
    0x08026944: (0x0802254A, 0x08022684, 0x08022B10, 0x08026276),
}

GBA_BATTLE_RELOCATION_LITERAL_WORDS = (
    (0x080260E4, 0x0200F450),
    (0x080260E8, 0x0200EFD0),
    (0x08026134, 0x0200F450),
    (0x08026138, 0x0200EFD6),
    (0x0802613C, 0x0200FA3C),
    (0x08026164, 0x0200FA3C),
    (0x080261C8, 0x0200FA3C),
    (0x080261E8, 0x0200FA3C),
    (0x08026288, 0x0200FA3C),
    (0x08026968, 0x0200FA3C),
    (0x0802696C, 0x0000FFFF),
    (0x080269C8, 0x0200FA3C),
    (0x080269CC, 0x080D9824),
    (0x08026A30, 0x0200F450),
    (0x08026A34, 0x020106A8),
    (0x08026A38, 0x0200FA3C),
    (0x08026A54, 0x0200FA3C),
    (0x08026A74, 0x080D9838),
    (0x08026A78, 0x0200FA3C),
)

GBA_BATTLE_FRIEND_MIRRORED_DIRECT_CALLERS = (
    0x080225DC,
    0x08022708,
    0x0802275C,
    0x080227C2,
    0x08022928,
    0x08022AB4,
)

GBA_BATTLE_FRIEND_MIRRORED_EFBC_LITERALS = (
    (0x080225DC, 0x080225F4),
    (0x08022708, 0x08022720),
    (0x0802275C, 0x0802276C),
    (0x080227C2, 0x080227D0),
    (0x08022928, 0x08022948),
    (0x08022AB4, 0x08022AD0),
)

GBA_BATTLE_ROOT_LADDER_BL_CALLS = {
    0x08022FA8: (
        (0x08022FAC, 0x08022B60),
        (0x08022FBA, 0x08022E78),
        (0x08022FC8, 0x08022EE4),
        (0x08022FDC, 0x0805C598),
        (0x08022FE8, 0x08022A7C),
        (0x08022FFA, 0x0803FF80),
        (0x08023012, 0x08022570),
        (0x08023024, 0x0802231C),
        (0x08023036, 0x080228F8),
        (0x08023044, 0x080227EC),
    ),
    0x0802231C: (
        (0x08022328, 0x0803FF80),
        (0x08022330, 0x0803F000),
        (0x0802233E, 0x0803EFBC),
        (0x08022360, 0x08025F30),
        (0x0802236C, 0x08027B3C),
        (0x0802237C, 0x08027960),
        (0x08022392, 0x0805B4A4),
        (0x080223B2, 0x08071468),
        (0x080223BE, 0x08025F30),
        (0x080223DC, 0x08026BA0),
        (0x080223F2, 0x0802709C),
        (0x08022402, 0x080277E4),
        (0x08022418, 0x08026590),
        (0x0802244A, 0x0802CB60),
        (0x0802245C, 0x08026BA0),
        (0x0802247C, 0x0803EEA8),
        (0x0802248A, 0x08071468),
        (0x0802249C, 0x0802542C),
        (0x080224A8, 0x080323C4),
        (0x080224B4, 0x08027960),
        (0x080224C4, 0x0802709C),
        (0x080224D2, 0x080266E8),
        (0x080224E8, 0x0805B4A4),
        (0x08022508, 0x08071468),
        (0x08022514, 0x08025F30),
        (0x08022534, 0x08026BA0),
        (0x0802254A, 0x08026944),
        (0x0802255C, 0x08070924),
        (0x08022560, 0x08027B3C),
    ),
    0x08022570: (
        (0x0802257C, 0x0803FF80),
        (0x08022584, 0x0803EEA8),
        (0x08022592, 0x08071468),
        (0x080225A4, 0x0802542C),
        (0x080225B0, 0x080323C4),
        (0x080225DC, 0x08026EC4),
        (0x080225E8, 0x08027B3C),
        (0x080225F8, 0x08027960),
        (0x0802260C, 0x080248E4),
        (0x08022622, 0x0805ACF8),
        (0x08022658, 0x080267EC),
        (0x08022666, 0x08026A84),
        (0x08022674, 0x080266E8),
        (0x08022684, 0x08026944),
        (0x080226A4, 0x08026BA0),
        (0x080226C4, 0x080267EC),
        (0x080226DE, 0x08026BA0),
        (0x08022708, 0x08026EC4),
        (0x0802272A, 0x0805B4A4),
        (0x0802273C, 0x08026BA0),
        (0x0802275C, 0x08026EC4),
        (0x08022778, 0x0805B4A4),
        (0x0802278A, 0x08026BA0),
        (0x080227A2, 0x0803F000),
        (0x080227B0, 0x08071468),
        (0x080227C2, 0x08026EC4),
        (0x080227D8, 0x08070924),
        (0x080227DC, 0x08027B3C),
    ),
    0x080227EC: (
        (0x080227FA, 0x0803FF80),
        (0x08022818, 0x08040674),
        (0x08022824, 0x08025F30),
        (0x08022830, 0x08027B3C),
        (0x08022846, 0x0802709C),
        (0x08022854, 0x08027960),
        (0x08022880, 0x080CBB6C),
        (0x0802289A, 0x08026BA0),
        (0x080228B4, 0x080266E8),
        (0x080228C2, 0x08026A84),
        (0x080228D2, 0x0802709C),
        (0x080228E4, 0x08070924),
        (0x080228E8, 0x08027B3C),
    ),
    0x080228F8: (
        (0x08022906, 0x0803FF80),
        (0x08022928, 0x08026EC4),
        (0x08022934, 0x08027B3C),
        (0x0802294C, 0x08027960),
        (0x0802295A, 0x080266E8),
        (0x0802296A, 0x0802709C),
        (0x08022978, 0x08026A84),
        (0x08022986, 0x080267EC),
        (0x08022994, 0x0803F000),
        (0x080229A6, 0x08026BA0),
        (0x080229C0, 0x0805B4A4),
        (0x080229D2, 0x08024A5C),
        (0x080229EC, 0x0802CB60),
        (0x080229FC, 0x0802CB60),
        (0x08022A1A, 0x08026BA0),
        (0x08022A42, 0x08026BA0),
        (0x08022A56, 0x0802709C),
        (0x08022A68, 0x08070924),
        (0x08022A6C, 0x08027B3C),
    ),
    0x08022A7C: (
        (0x08022A88, 0x0803FF80),
        (0x08022AB4, 0x08026EC4),
        (0x08022AD4, 0x080266E8),
        (0x08022AE4, 0x0802709C),
        (0x08022AF2, 0x08026A84),
        (0x08022B00, 0x080267EC),
        (0x08022B10, 0x08026944),
        (0x08022B24, 0x08026BA0),
        (0x08022B3A, 0x0802709C),
        (0x08022B4C, 0x08070924),
        (0x08022B50, 0x08027B3C),
    ),
}

GBA_BATTLE_ROOT_LADDER_DIRECT_CALLERS = {
    0x08022FA8: (0x08023536,),
    0x0802231C: (0x08023024,),
    0x08022570: (0x08023012,),
    0x080227EC: (0x08023044,),
    0x080228F8: (0x08023036,),
    0x08022A7C: (0x08022FE8,),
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
    "0805D264_troop_merge_type_test": (0x0805D264, 0x0805D2B4, "697b0c885e04254ecb04e59343ac6f9695056b68d006c34ef033d0cba45c251c"),
    "0805D330_troop_merge_helper": (0x0805D330, 0x0805D36C, "811bcb81648b1a454cd032b6a2d8655947c80856165a317c53df19ea204b8f82"),
    "0805D36C_troop_transfer": (0x0805D36C, 0x0805D5C8, "2fe870028244ad86d135ae0f3b4b8a5d9318a549cd611b19e997accd3d8eabf3"),
    "0805D5C8_troop_merge": (0x0805D5C8, 0x0805D770, "2f1245e6ac1b296973df3910cd28defa793e57b740bcbfb8b2e01ac7d227401f"),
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
    "0802AFBC_duel_challenge_and_result_apply": (0x0802AFBC, 0x0802B3B8, "d420184f4e7088f72b9f568364b84463dc48151ad54b0cdbe2e04e83871d71b0"),
    "0802B360_duel_category_test_and_apply_tail": (0x0802B360, 0x0802B3B8, "f015bd88ec06ee045b34db0949c85479d83551bc2fdedb6d9577ce9e7e0faa6b"),
    "08046C14_duel_high_level_wrapper_body": (0x08046C14, 0x08046C5C, "c294ddbcaf93b17a4514c0852ff5b29e37149b6d96a6300e7a9c72423a9bd101"),
    "08007C64_category7_predicate": (0x08007C64, 0x08007C90, "a214902d6a3a59c1df59523f80db9e73583c8ab82490878be7facc0c8040afb9"),
    "0805FB58_all_item_transfer": (0x0805FB58, 0x0805FBB8, "f615b33147212f086244902dace445f5b1bdd331b9d27445b228964c029ca16b"),
    "0805EED8_category7_finalize": (0x0805EED8, 0x0805EF18, "2a345b932e6a82bcfd2c02f30ca843635784782520ec526b5215105f0fd345d0"),
    "0805EF18_category7_force_head": (0x0805EF18, 0x0805F048, "98150d89bc9e8c2d9dfe36ebe59a5c2dd66aa01e15d22e9116167b216d07939c"),
    "0805F048_category7_root_without_linked": (0x0805F048, 0x0805F0A8, "1b84e3e0f273452b259131fc8ac8cc65316f7eab2fdbcc28ff5df4ae5595131b"),
    "0805F0A8_category7_root_with_linked": (0x0805F0A8, 0x0805F0EC, "dc7290d2e69f8a2ae3610891760b2cd1ad5997ed53bb48827db5913f69f4f292"),
    "0805F0EC_category7_ordinary_dispatch": (0x0805F0EC, 0x0805F198, "68d1ded4216ba64a22323061c98029e4ea772dc27f6cce576087b44651cd7a28"),
    "0805F198_category7_dispatch": (0x0805F198, 0x0805F20E, "2af3c6df3cc9ac73e8f865cff8b9259cd1de9b41b6660b64e97e67500fbad673"),
    "080B7FAC_battle_packet_materializer": (0x080B7FAC, 0x080B822C, "8fc66eefa798e6ac1b85de1c7cc66da7023afaf4eb761fa88907a699a991cc55"),
}

GBA_BATTLE_FDD8_LITERAL_REFS = (
    (0x0805E050, 0x0805E07C),
    (0x0805E41E, 0x0805E47C),
    (0x0805E594, 0x0805E5A8),
    (0x0805EF2A, 0x0805EFB0),
    (0x0805F030, 0x0805F044),
)

GBA_BATTLE_FDD8_CONTROL_WINDOWS = {
    0x0805E050: bytes.fromhex("0a480188002906d1391c0888391d0a88111cfff7cbfd03b0"),
    0x0805E41E: bytes.fromhex("1748012101803c1c"),
    0x0805E594: bytes.fromhex("044800210180"),
    0x0805EF2A: bytes.fromhex("214801210180b81c"),
    0x0805F030: bytes.fromhex("044800210180"),
}

GBA_BATTLE_FDD8_SCOPE_DIRECT_CALLERS = {
    0x0805E3FC: (0x0805E7F6,),
    0x0805EF18: (0x0805F1F2,),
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
    0x0805E2E0: (
        (0x0805E2FC, 0x0805C0DC), (0x0805E318, 0x0805BC24),
        (0x0805E324, 0x0805DBA4), (0x0805E330, 0x0805DBD0),
        (0x0805E33A, 0x0805BD18), (0x0805E348, 0x0803DA04),
        (0x0805E366, 0x0803DAB0), (0x0805E382, 0x0803DA58),
        (0x0805E38C, 0x0805C5DC), (0x0805E39E, 0x080401F4),
        (0x0805E3B4, 0x080406C4), (0x0805E3BC, 0x0807F5B0),
        (0x0805E3DE, 0x080406C4), (0x0805E3E6, 0x0807F5B0),
        (0x0805E3EA, 0x080B1590),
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
    0x0805E2E0: (
        0x0805E4B0, 0x0805E4F0, 0x0805E60C,
        0x0805E698, 0x0805EFC4, 0x0805F07A,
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
    (1 << 16) | (1 << 17) | (1 << 18) | (1 << 19) | (1 << 20) |
    (1 << 21) | (1 << 22) | (1 << 24) | (1 << 25) | (1 << 26)
)


def build_scenario(scenario_id: int):
    """A new game with the memory the runs of the ROM were recorded with: the message speed 0x02013504, by which the wait 0x0807F768 draws, is 0,
    bit 0 of 0x02013500 is clear and the packet 0x020220E8 is empty."""
    state = scenario_data_module.build_scenario(scenario_id)
    raw = bytearray(state.gba_global_02013500_raw)
    raw[0], raw[4] = raw[0] & 0xFE, 0
    state.gba_global_02013500_raw = bytes(raw)
    state.runtime_flags_02013500 = int.from_bytes(raw[:4], "little")
    state.gba_war_packet_020220e8_raw = bytes(len(state.gba_war_packet_020220e8_raw))
    return state


def _thumb_bl_target(rom: bytes, call_site: int) -> int | None:
    offset = call_site - GBA_ROM_BASE
    if offset < 0 or offset + 4 > len(rom):
        return None
    hi = int.from_bytes(rom[offset:offset + 2], 'little')
    lo = int.from_bytes(rom[offset + 2:offset + 4], 'little')
    if hi & 0xF800 != 0xF000 or lo & 0xF800 != 0xF800:
        return None
    displacement = ((hi & 0x07FF) << 12) | ((lo & 0x07FF) << 1)
    if displacement & (1 << 22):
        displacement -= 1 << 23
    return (call_site + 4 + displacement) & 0xFFFFFFFF


def _thumb_bl_calls_in_range(rom: bytes, start_addr: int, end_addr: int) -> tuple[tuple[int, int], ...]:
    calls: list[tuple[int, int]] = []
    for call_site in range(start_addr, end_addr - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target is not None:
            calls.append((call_site, target))
    return tuple(calls)


def audit_battle_com_rom_function_anchors() -> None:
    if not GBA_ROM_PATH.is_file():
        raise AssertionError(f"ROM fixture missing: {GBA_ROM_PATH}")
    rom = GBA_ROM_PATH.read_bytes()
    for name, (addr, expected_sha) in GBA_BATTLE_COM_ROM_ANCHOR_SHA256.items():
        code_addr = addr & ~1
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
        **GBA_BATTLE_EVERYTURN_ROM_BODY_SHA256,
        **GBA_BATTLE_DECISIVE_PREFIX_ROM_BODY_SHA256,
        **GBA_BATTLE_DUEL_ROM_BODY_SHA256,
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
        **GBA_BATTLE_ROOT_LADDER_ROM_BODY_SHA256,
        **GBA_BATTLE_MOVE_CONTACT_ROM_BODY_SHA256,
        **GBA_BATTLE_PLAYER_MOVE_ROM_BODY_SHA256,
        **GBA_BATTLE_PLAYER_APPLY_ROM_BODY_SHA256,
        **GBA_BATTLE_IMMEDIATE_RETREAT_ROM_BODY_SHA256,
        **GBA_BATTLE_GROUP_EXIT_ROM_BODY_SHA256,
    }
    for name, (start_addr, end_addr, expected_sha) in body_ranges.items():
        start = (start_addr & ~1) - GBA_ROM_BASE
        end = (end_addr & ~1) - GBA_ROM_BASE
        blob = rom[start:end]
        if len(blob) != end - start:
            raise AssertionError(f"{name}: truncated ROM body at 0x{start_addr:08X}")
        actual = hashlib.sha256(blob).hexdigest()
        if actual != expected_sha:
            raise AssertionError(f"{name}: ROM body mismatch {actual} != {expected_sha}")
    root_ladder_ends = {
        0x08022FA8: 0x08023050,
        0x0802231C: 0x08022570,
        0x08022570: 0x080227EC,
        0x080227EC: 0x080228F8,
        0x080228F8: 0x08022A7C,
        0x08022A7C: 0x08022B60,
    }
    for start_addr, expected_calls in GBA_BATTLE_ROOT_LADDER_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            start_addr,
            root_ladder_ends[start_addr],
        )
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} root/strategy ladder BL order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    move_contact_ends = {
        0x08023B54: 0x08023C54,
        0x08023C54: 0x08023CC4,
        0x08023CC4: 0x08023D2C,
        0x08023D2C: 0x08023E34,
        0x08023EC4: 0x08024054,
        0x0802484C: 0x08024898,
        0x08024898: 0x080248E4,
        0x080248E4: 0x08024934,
        0x08024934: 0x08024984,
        0x08024984: 0x08024A5C,
        0x08024A5C: 0x08024ACC,
        0x08024ACC: 0x08024B18,
        0x080254C4: 0x080255E8,
        0x080255E8: 0x08025738,
        0x08025738: 0x0802583C,
        0x0802583C: 0x08025968,
        0x08025968: 0x080259EC,
        0x080259EC: 0x08025BC0,
        0x08025BC0: 0x08025F30,
        0x08025F30: 0x080260CC,
        0x080260CC: 0x08026294,
        0x08026638: 0x080266E8,
        0x080266E8: 0x080267EC,
        0x080267EC: 0x08026944,
        0x08026944: 0x08026A84,
        0x08026A84: 0x08026BA0,
        0x08026BA0: 0x08026EC4,
        0x08026EC4: 0x0802709C,
        0x0802AA98: 0x0802AB38,
        0x0802CEFC: 0x0802D028,
        0x0802D280: 0x0802D2E4,
        0x0802D2E4: 0x0802D31C,
        0x0802D388: 0x0802D3FC,
        0x0802D3FC: 0x0802D488,
        0x0802D488: 0x0802D604,
        0x0802D604: 0x0802D6A0,
        0x0802D6A0: 0x0802D6D8,
        0x0802D8A0: 0x0802D9BC,
        0x0802D9BC: 0x0802DA78,
        0x0802DA78: 0x0802DAB4,
        0x0802DAB4: 0x0802DF38,
        0x0803F3A0: 0x0803F428,
        0x0805BD18: 0x0805BD98,
        0x0804E00C: 0x0804E200,
        0x0804E200: 0x0804E304,
        0x08024264: 0x080243C8,
        0x080243C8: 0x08024454,
        0x08024D68: 0x08024EC8,
        0x0805C598: 0x0805C5DC,
    }
    for start_addr, expected_calls in GBA_BATTLE_MOVE_CONTACT_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(rom, start_addr, move_contact_ends[start_addr])
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} move/contact BL order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    move_selector_callers: list[int] = []
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        if _thumb_bl_target(rom, call_site) == 0x08025BC0:
            move_selector_callers.append(call_site)
    if tuple(move_selector_callers) != GBA_BATTLE_MOVE_SELECTOR_DIRECT_CALLERS:
        raise AssertionError(
            "0x08025BC0 move-selector direct callers mismatch: "
            f"{tuple(move_selector_callers)} != {GBA_BATTLE_MOVE_SELECTOR_DIRECT_CALLERS}"
        )
    precontact_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_PRECONTACT_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in precontact_callers:
            precontact_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_PRECONTACT_DIRECT_CALLERS.items():
        actual_callers = tuple(precontact_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} precontact direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    for literal_addr, expected_value in GBA_BATTLE_PRECONTACT_LITERAL_WORDS:
        offset = literal_addr - GBA_ROM_BASE
        actual_value = int.from_bytes(rom[offset:offset + 4], 'little')
        if actual_value != expected_value:
            raise AssertionError(
                f"0x{literal_addr:08X} precontact literal mismatch: "
                f"0x{actual_value:08X} != 0x{expected_value:08X}"
            )
    duel_auto_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_DUEL_AUTO_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in duel_auto_callers:
            duel_auto_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_DUEL_AUTO_DIRECT_CALLERS.items():
        actual_callers = tuple(duel_auto_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} auto-duel direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    duel_scorer_bl_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x08023EC4
    )
    if duel_scorer_bl_callers:
        raise AssertionError(
            f"0x08023EC4 must be callback-only, found BL callers {duel_scorer_bl_callers}"
        )
    for literal_addr, expected_value in GBA_BATTLE_DUEL_AUTO_LITERAL_WORDS:
        offset = literal_addr - GBA_ROM_BASE
        actual_value = int.from_bytes(rom[offset:offset + 4], 'little')
        if actual_value != expected_value:
            raise AssertionError(
                f"0x{literal_addr:08X} auto-duel literal mismatch: "
                f"0x{actual_value:08X} != 0x{expected_value:08X}"
            )
    charge_auto_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_CHARGE_AUTO_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in charge_auto_callers:
            charge_auto_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_CHARGE_AUTO_DIRECT_CALLERS.items():
        actual_callers = tuple(charge_auto_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} auto-charge direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    charge_scorer_bl_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x08023D2C
    )
    if charge_scorer_bl_callers:
        raise AssertionError(
            f"0x08023D2C must be callback-only, found BL callers {charge_scorer_bl_callers}"
        )
    for literal_addr, expected_value in GBA_BATTLE_CHARGE_AUTO_LITERAL_WORDS:
        offset = literal_addr - GBA_ROM_BASE
        actual_value = int.from_bytes(rom[offset:offset + 4], 'little')
        if actual_value != expected_value:
            raise AssertionError(
                f"0x{literal_addr:08X} auto-charge literal mismatch: "
                f"0x{actual_value:08X} != 0x{expected_value:08X}"
            )
    remote_auto_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_REMOTE_AUTO_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in remote_auto_callers:
            remote_auto_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_REMOTE_AUTO_DIRECT_CALLERS.items():
        actual_callers = tuple(remote_auto_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} ranged/catapult direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    for callback_addr in (0x08023C54, 0x08023CC4):
        callback_bl_callers = tuple(
            call_site
            for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
            if _thumb_bl_target(rom, call_site) == callback_addr
        )
        if callback_bl_callers:
            raise AssertionError(
                f"0x{callback_addr:08X} must be callback-only, "
                f"found BL callers {callback_bl_callers}"
            )
    for literal_addr, expected_value in GBA_BATTLE_REMOTE_AUTO_LITERAL_WORDS:
        offset = literal_addr - GBA_ROM_BASE
        actual_value = int.from_bytes(rom[offset:offset + 4], 'little')
        if actual_value != expected_value:
            raise AssertionError(
                f"0x{literal_addr:08X} ranged/catapult literal mismatch: "
                f"0x{actual_value:08X} != 0x{expected_value:08X}"
            )
    for addr, expected_halfword in GBA_BATTLE_MOVE_SELECTOR_COMPARATOR_HALFWORDS:
        offset = addr - GBA_ROM_BASE
        actual_halfword = int.from_bytes(rom[offset:offset + 2], 'little')
        if actual_halfword != expected_halfword:
            raise AssertionError(
                f"0x{addr:08X} move-selector comparator mismatch: "
                f"0x{actual_halfword:04X} != 0x{expected_halfword:04X}"
            )
    escape_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_ESCAPE_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in escape_callers:
            escape_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_ESCAPE_DIRECT_CALLERS.items():
        actual_callers = tuple(escape_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} escape direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    for literal_addr, expected_value in GBA_BATTLE_ESCAPE_LITERAL_WORDS:
        offset = literal_addr - GBA_ROM_BASE
        actual_value = int.from_bytes(rom[offset:offset + 4], 'little')
        if actual_value != expected_value:
            raise AssertionError(
                f"0x{literal_addr:08X} escape literal mismatch: "
                f"0x{actual_value:08X} != 0x{expected_value:08X}"
            )
    relocation_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_RELOCATION_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in relocation_callers:
            relocation_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_RELOCATION_DIRECT_CALLERS.items():
        actual_callers = tuple(relocation_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} relocation/flag-0 direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    for literal_addr, expected_value in GBA_BATTLE_RELOCATION_LITERAL_WORDS:
        offset = literal_addr - GBA_ROM_BASE
        actual_value = int.from_bytes(rom[offset:offset + 4], 'little')
        if actual_value != expected_value:
            raise AssertionError(
                f"0x{literal_addr:08X} relocation literal mismatch: "
                f"0x{actual_value:08X} != 0x{expected_value:08X}"
            )
    root_ladder_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_ROOT_LADDER_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in root_ladder_callers:
            root_ladder_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_ROOT_LADDER_DIRECT_CALLERS.items():
        actual_callers = tuple(root_ladder_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} root/strategy ladder direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    friend_mirrored_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x08026EC4
    )
    if friend_mirrored_callers != GBA_BATTLE_FRIEND_MIRRORED_DIRECT_CALLERS:
        raise AssertionError(
            "0x08026EC4 direct callers mismatch: "
            f"{friend_mirrored_callers} != {GBA_BATTLE_FRIEND_MIRRORED_DIRECT_CALLERS}"
        )
    for call_site, literal_addr in GBA_BATTLE_FRIEND_MIRRORED_EFBC_LITERALS:
        start = literal_addr - GBA_ROM_BASE
        literal = int.from_bytes(rom[start:start + 4], "little")
        if literal != 0x0200EFBC:
            raise AssertionError(
                f"0x{call_site:08X} argument literal mismatch at 0x{literal_addr:08X}: "
                f"0x{literal:08X} != 0x0200EFBC"
            )
    duel_bridge_calls = _thumb_bl_calls_in_range(rom, 0x0802B300, 0x0802B3B8)
    if duel_bridge_calls != GBA_BATTLE_DUEL_RESULT_BRIDGE_BL_CALLS:
        raise AssertionError(
            f"0x0802B300 duel-result bridge BL order mismatch: "
            f"{duel_bridge_calls} != {GBA_BATTLE_DUEL_RESULT_BRIDGE_BL_CALLS}"
        )
    duel_category7_calls = _thumb_bl_calls_in_range(rom, 0x0805EED8, 0x0805F20E)
    if duel_category7_calls != GBA_BATTLE_DUEL_CATEGORY7_BL_CALLS:
        raise AssertionError(
            f"0x0805EED8 category-7 chain BL order mismatch: "
            f"{duel_category7_calls} != {GBA_BATTLE_DUEL_CATEGORY7_BL_CALLS}"
        )
    for target, expected_callers in (
        (0x08046C14, (0x0802B302,)),
        (0x08007C64, (0x0800A594, 0x0802B360, 0x08064818)),
        (0x0805F198, (0x0802B38C,)),
    ):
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
    deploy_wrapper_calls = _thumb_bl_calls_in_range(rom, 0x08047FCC, 0x0804802C)
    if deploy_wrapper_calls != GBA_BATTLE_DEPLOY_WRAPPER_08047FCC_BL_CALLS:
        raise AssertionError(
            f"0x08047FCC deploy wrapper BL order mismatch: "
            f"{deploy_wrapper_calls} != {GBA_BATTLE_DEPLOY_WRAPPER_08047FCC_BL_CALLS}"
        )
    deploy_wrapper_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x08047FCC
    )
    if deploy_wrapper_callers != GBA_BATTLE_DEPLOY_WRAPPER_08047FCC_DIRECT_CALLERS:
        raise AssertionError(
            f"0x08047FCC direct callers mismatch: {deploy_wrapper_callers} != "
            f"{GBA_BATTLE_DEPLOY_WRAPPER_08047FCC_DIRECT_CALLERS}"
        )
    direct_head_bit_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x0805BF08
    )
    if direct_head_bit_callers != GBA_BATTLE_DIRECT_HEAD_BIT_WRITE_0805BF08_DIRECT_CALLERS:
        raise AssertionError(
            f"0x0805BF08 direct callers mismatch: {direct_head_bit_callers} != "
            f"{GBA_BATTLE_DIRECT_HEAD_BIT_WRITE_0805BF08_DIRECT_CALLERS}"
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
            enemy_direct_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_ENEMY_HANDLER_DIRECT_CALLERS.items():
        actual_callers = tuple(enemy_direct_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} enemy-handler direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    primary_handler_ends = {
        start: end
        for start, end, _sha in GBA_BATTLE_PRIMARY_HANDLER_ROM_BODY_SHA256.values()
    }
    for start_addr, expected_calls in GBA_BATTLE_PRIMARY_HANDLER_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            start_addr,
            primary_handler_ends[start_addr],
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
            primary_direct_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_PRIMARY_HANDLER_DIRECT_CALLERS.items():
        actual_callers = tuple(primary_direct_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} primary-handler direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    lightning_ends = {
        start: end
        for start, end, _sha in GBA_BATTLE_LIGHTNING_ROM_BODY_SHA256.values()
    }
    for start_addr, expected_calls in GBA_BATTLE_LIGHTNING_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            start_addr,
            lightning_ends[start_addr],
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
            lightning_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_LIGHTNING_DIRECT_CALLERS.items():
        actual_callers = tuple(lightning_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} lightning direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    negotiation_ends = {
        start: end
        for start, end, _sha in GBA_BATTLE_CEASEFIRE_NEGOTIATION_ROM_BODY_SHA256.values()
    }
    for start_addr, expected_calls in GBA_BATTLE_CEASEFIRE_NEGOTIATION_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            start_addr,
            negotiation_ends[start_addr],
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
            negotiation_callers[target].append(call_site)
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
            start_addr,
            immediate_retreat_ends[start_addr],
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
        offset = epilogue_addr - GBA_ROM_BASE
        actual = rom[offset:offset + len(expected_bytes)]
        if actual != expected_bytes:
            raise AssertionError(
                f"0x{epilogue_addr:08X} immediate-retreat saved-LR epilogue mismatch: "
                f"{actual.hex()} != {expected_bytes.hex()}"
            )
    group_exit_ends = {
        start: end
        for start, end, _sha in GBA_BATTLE_GROUP_EXIT_ROM_BODY_SHA256.values()
    }
    for start_addr, expected_calls in GBA_BATTLE_GROUP_EXIT_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            start_addr,
            group_exit_ends[start_addr],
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
    fdd8_literal_refs: list[tuple[int, int]] = []
    for instruction_addr in range(0x0805D000, 0x0805F300, 2):
        instruction_offset = instruction_addr - GBA_ROM_BASE
        instruction = int.from_bytes(
            rom[instruction_offset:instruction_offset + 2],
            "little",
        )
        if instruction & 0xF800 != 0x4800:
            continue
        literal_addr = (
            ((instruction_addr + 4) & ~3)
            + ((instruction & 0x00FF) << 2)
        )
        literal_offset = literal_addr - GBA_ROM_BASE
        if not 0 <= literal_offset <= len(rom) - 4:
            continue
        if int.from_bytes(rom[literal_offset:literal_offset + 4], "little") == 0x0200FDD8:
            fdd8_literal_refs.append((instruction_addr, literal_addr))
    if tuple(fdd8_literal_refs) != GBA_BATTLE_FDD8_LITERAL_REFS:
        raise AssertionError(
            "0x0200FDD8 Thumb literal refs mismatch: "
            f"{tuple(fdd8_literal_refs)} != {GBA_BATTLE_FDD8_LITERAL_REFS}"
        )
    for instruction_addr, expected_bytes in GBA_BATTLE_FDD8_CONTROL_WINDOWS.items():
        instruction_offset = instruction_addr - GBA_ROM_BASE
        actual_bytes = rom[
            instruction_offset:instruction_offset + len(expected_bytes)
        ]
        if actual_bytes != expected_bytes:
            raise AssertionError(
                f"0x{instruction_addr:08X} FDD8 control window mismatch: "
                f"{actual_bytes.hex()} != {expected_bytes.hex()}"
            )
    for target, expected_callers in GBA_BATTLE_FDD8_SCOPE_DIRECT_CALLERS.items():
        actual_callers = tuple(
            call_site
            for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
            if _thumb_bl_target(rom, call_site) == target
        )
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} FDD8 scope direct callers mismatch: "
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
        offset = literal_addr - GBA_ROM_BASE
        actual_value = int.from_bytes(rom[offset:offset + 4], "little")
        if actual_value != expected_value:
            raise AssertionError(
                f"0x{literal_addr:08X} normal-retreat literal mismatch: "
                f"0x{actual_value:08X} != 0x{expected_value:08X}"
            )

    init_work_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_INIT_WORK_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in init_work_callers:
            init_work_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_INIT_WORK_DIRECT_CALLERS.items():
        actual_callers = tuple(init_work_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} init-work direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    for epilogue_addr, expected_bytes in GBA_BATTLE_GROUP_EXIT_SAVED_LR_EPILOGUES:
        offset = epilogue_addr - GBA_ROM_BASE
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
    route_outer_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_ROUTE_AND_OUTER_TAIL_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in route_outer_callers:
            route_outer_callers[target].append(call_site)
    for target, expected_callers in GBA_BATTLE_ROUTE_AND_OUTER_TAIL_DIRECT_CALLERS.items():
        actual_callers = tuple(route_outer_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} direct BL callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    gate_table_addr, expected_gate_table, expected_gate_table_sha = GBA_BATTLE_GATE_CAP_TABLE_ROM
    gate_table_start = gate_table_addr - GBA_ROM_BASE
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
    if actual_gate_table != battle_contact_module.GBA_BATTLE_GATE_CAP_TABLE:
        raise AssertionError("battle_contact gate-cap table diverges from 0x081E3938")
    taiki_targets = {0x0804C990, 0x0804CA38, 0x0804CA7C, 0x0804CB40, 0x0805B23C}
    taiki_callers: dict[int, list[int]] = {target: [] for target in taiki_targets}
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in taiki_callers:
            taiki_callers[target].append(call_site)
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
    table_start = table_addr - GBA_ROM_BASE
    actual_table = rom[table_start:table_start + len(expected_table)]
    if actual_table != expected_table:
        raise AssertionError(f"0x{table_addr:08X}: turn table bytes mismatch {tuple(actual_table)} != {tuple(expected_table)}")
    actual_table_sha = hashlib.sha256(actual_table).hexdigest()
    if actual_table_sha != expected_table_sha:
        raise AssertionError(f"0x{table_addr:08X}: turn table hash mismatch {actual_table_sha} != {expected_table_sha}")
    for table_addr, expected_bytes, expected_sha in GBA_BATTLE_PLAYER_ENTRY_REASON_TABLES:
        table_start = table_addr - GBA_ROM_BASE
        actual = rom[table_start:table_start + len(expected_bytes)]
        if actual != expected_bytes:
            raise AssertionError(f"0x{table_addr:08X}: player-entry reason table mismatch {actual.hex()} != {expected_bytes.hex()}")
        actual_sha = hashlib.sha256(actual).hexdigest()
        if actual_sha != expected_sha:
            raise AssertionError(f"0x{table_addr:08X}: player-entry reason table hash mismatch {actual_sha} != {expected_sha}")
    primary_tables: list[bytes] = []
    for table_addr, expected_bytes, expected_sha in GBA_BATTLE_PLAYER_PRIMARY_COMMAND_TABLES:
        table_start = table_addr - GBA_ROM_BASE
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
        table_start = table_addr - GBA_ROM_BASE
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
    thunk_start = thunk_addr - GBA_ROM_BASE
    actual_thunk = rom[thunk_start:thunk_start + len(expected_thunk)]
    if actual_thunk != expected_thunk:
        raise AssertionError(f"0x{thunk_addr:08X}: primary nested thunk mismatch")
    if hashlib.sha256(actual_thunk).hexdigest() != expected_thunk_sha:
        raise AssertionError(f"0x{thunk_addr:08X}: primary nested thunk hash mismatch")
    enemy_tables: list[bytes] = []
    for table_addr, expected_bytes, expected_sha in GBA_BATTLE_PLAYER_ENEMY_TARGET_TABLES:
        table_start = table_addr - GBA_ROM_BASE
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
    thunk_start = thunk_addr - GBA_ROM_BASE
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


def _byte_of_unit(at: int) -> property:
    return property(lambda self: battle_records.byte(self.state, self.officer_id, at))


class Unit:
    """The unit an officer leads, as its record ``0x0805A68C`` stands in the table at this moment; nobody can write to it."""

    def __init__(self, state: Any, officer_id: int) -> None:
        self.state, self.officer_id = state, officer_id

    x, y = _byte_of_unit(0x0A), _byte_of_unit(0x0B)
    training, morale = _byte_of_unit(0x14), _byte_of_unit(0x15)
    soldiers = property(lambda self: battle_records.men_0805acf8(self.state, self.officer_id))

    def __setattr__(self, name: str, value: Any) -> None:
        if name not in ("state", "officer_id"):
            raise AttributeError(f"a unit is what the table 0x0805A68C holds: {name} = {value}")
        object.__setattr__(self, name, value)


def _units(state: Any) -> list[Unit]:
    """The leaders of all units in the six rings of ``0x0200F3EC``."""
    return [Unit(state, root) for mode in range(6) for root in commands_module._gba_battle_ring(state, mode)]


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
    for _ in range(calls):
        seed = (1103515245 * seed + 12345) & 0xFFFFFFFF
    return seed


class _SeqRng:
    """Given numbers one after the other instead of the generator."""

    def __init__(self, values: Sequence[int]) -> None:
        self._values = tuple(values)
        self._index = 0
        self.uppers: list[int] = []

    def rand(self, upper: int) -> int:
        if upper & 0xFFFF == 0:
            return 0
        if self._index >= len(self._values):
            raise AssertionError("deterministic RNG exhausted")
        value = self._values[self._index]
        self._index += 1
        self.uppers.append(upper)
        if not 0 <= value < upper:
            raise AssertionError(f"deterministic RNG value out of range: {value} >= {upper}")
        return value


# The blocks whose places have a name in the expected changes: name, address, bytes of a record, number of the first one, how many.
_NAMED_BLOCKS = (
    ("a", 0x02013A88, 0x14, 1, 400), ("b", 0x020159C8, 0x1C, 1, 400), ("city", 0x02018588, 0x5C, 0, 43), ("force", 0x020194FC, 0x38, 0, 25),
    ("city_work", 0x0200F3EC, 0x64, None, 1), ("battle_work", 0x0200F450, 0x1F8, None, 1), ("low", 0x0200F648, 0xDC, None, 1),
    ("high", 0x0200F884, 0xDC, None, 1), ("raw", 0x0200F960, 0xDC, None, 1), ("turn", 0x0200F724, 7, None, 1), ("selected", 0x0200FA3C, 2, None, 1),
    ("global", 0x02013500, 0x588, None, 1), ("seed", 0x020111BC, 4, None, 1),
)


def _place_name(address: int) -> tuple[int, str, int]:
    """The order of the block, the name of the place and the bytes to the end of its record; a place in no block is named by its address."""
    for order, (name, first, size, number, count) in enumerate(_NAMED_BLOCKS):
        row, at = divmod(address - first, size)
        if 0 <= row < count:
            return order, f"{name}{'' if number is None else row + number}+{at:02X}", size - at
    return len(_NAMED_BLOCKS), f"{address:08X}", 1 << 20


def _refuses_a_short_block(holder: Any, name: str) -> None:
    """A place of the memory takes its own number of bytes and no other."""
    held = getattr(holder, name)
    try:
        setattr(holder, name, held[:-1])
    except ValueError:
        if getattr(holder, name) != held:
            raise AssertionError(f"{name} was changed by a block that is too short") from None
    else:
        raise AssertionError(f"{name} took a block that is too short")


def _unchanged(what: str, before: bytes, state: Any) -> None:
    """Not a byte of the memory is another one than ``before``."""
    changes = _kept_changes(before, bytes(state.memory))
    if changes:
        raise AssertionError(f"{what} changed {changes}")


def _city_of(state: Any, officer: int) -> int:
    """The city in whose list the officer stands, 0xFF for none."""
    return next((city.id for city in state.cities if officer in city.stationed_officers), 0xFF)


def _raw_memory(state: Any) -> dict[str, bytes]:
    """The 13 blocks of a battle that the strings of the cases name byte by byte; ``ROM_RESTS`` holds the rest of the memory."""
    return {name: state.read(address, size) for name, address, size in (
        ("a", 0x02013A88, 400 * 0x14), ("b", 0x020159C8, 400 * 0x1C), ("city", 0x02018588, 43 * 0x5C), ("force", 0x020194FC, 25 * 0x38),
        ("city_work", 0x0200F3EC, 0x64), ("battle_work", 0x0200F450, 0x1F8), ("low", 0x0200F648, 0xDC), ("high", 0x0200F884, 0xDC), ("raw", 0x0200F960, 0xDC),
        ("turn", 0x0200F724, 7), ("selected", 0x0200FA3C, 2), ("global", 0x02013500, 0x588), ("seed", 0x020111BC, 4))}


_RAW_RECORDS = {"a": (0x14, 1), "b": (0x1C, 1), "city": (0x5C, 0), "force": (0x38, 0)}


def _memory_changes(before: dict[str, bytes], after: dict[str, bytes]) -> str:
    """The bytes of such blocks that are different now: ``<block><record>+<offset>=<bytes>``; city +0x59 belongs to the map picture."""
    rows: list[str] = []
    for name, old in before.items():
        new = after[name]
        size, first = _RAW_RECORDS.get(name, (0, 0))
        last = None
        for at in range(min(len(old), len(new))):
            if old[at] == new[at] or (name == "city" and at % size == 0x59):
                continue
            if last == at - 1 and not (size and at % size == 0):
                rows[-1] += f"{new[at]:02X}"
            elif size:
                rows.append(f"{name}{at // size + first}+{at % size:02X}={new[at]:02X}")
            else:
                rows.append(f"{name}+{at:02X}={new[at]:02X}")
            last = at
    return " ".join(rows)


def _kept_changes(before: bytes, after: bytes) -> str:
    """The bytes of the work memory that are different now, without ``console_memory.LEFT_OUT``: ``<block><record>+<offset>=<bytes>``.

    A place in no block has its address for a name; more than 16 bytes in a row are given as their number and CRC-32.
    """
    rows: list[tuple[int, int, str]] = []
    for address, data in console_memory.changed(console_memory.blocks(before), console_memory.blocks(after)):
        while data:
            order, name, room = _place_name(address)
            part = data[:room]
            rows.append((order, address, f"{name}={len(part)}*{zlib.crc32(part):08X}" if len(part) > 16 else f"{name}={part.hex().upper()}"))
            address, data = address + len(part), data[len(part):]
    return " ".join(row for _order, _address, row in sorted(rows))


def _same_as_rom(address: int, changes: str, function: Callable[..., Any], state: Any, *args: Any) -> Any:
    """Run ``function`` and compare every byte it changes with ``changes``.

    They were written down from the ROM: its function at ``address`` ran in an emulated machine on the same memory with the same words.
    """
    before = bytes(state.memory)
    result = function(state, *args)
    mine = _kept_changes(before, bytes(state.memory))
    if mine != changes:
        left, right = set(changes.split()), set(mine.split())
        raise AssertionError(f"0x{address:08X}: only the ROM writes {sorted(left - right)}, only Python {sorted(right - left)}")
    return result


def _draw_from(sequence: Any | None) -> None:
    """Every module of the battle draws from ``sequence``; ``None`` gives the ROM's generator back."""
    for name in ("rand", "chance"):
        rng.__dict__.pop(name, None)
    if sequence is not None:
        rng.rand, rng.chance = sequence.rand, lambda percent: sequence.rand(100) < percent & 0xFFFF


def _dealt(sequence: Any, function: Callable[..., Any], *args: Any) -> Any:
    """``function(*args)`` with the draws of ``sequence``."""
    _draw_from(sequence)
    try:
        return function(*args)
    finally:
        _draw_from(None)


def _with_player(answers: Sequence[int], function: Callable[..., Any], *args: Any) -> tuple[Any, list[dict[str, Any]]]:
    """Run ``function`` while a player gives ``answers`` one after the other; also the questions he was asked."""
    asked: list[dict[str, Any]] = []

    def player(detail: dict[str, Any]) -> int:
        asked.append(detail)
        return answers[len(asked) - 1]

    token = commands_module._GBA_PLAYER_CONSOLE.set(player)
    try:
        return function(*args), asked
    finally:
        commands_module._GBA_PLAYER_CONSOLE.reset(token)


def _estimated(fx: BattleFixture, officer: Any, enemies: Sequence[int] | None = None, **words: int) -> Any:
    """``0x08023050`` looks at the battle for the officer; then the ``words`` of ``0x0200EFB0`` and the list ``0x020106A8`` are put in."""
    state = fx.state
    battle_loop_module.look_at_the_battle_08023050(state, officer.id)
    estimate = state.battle.estimate_0200efb0
    for name, value in words.items():
        setattr(estimate, name, value)
    if enemies is not None:
        commands_module._gba_write_candidate_ids_020106a8(state, enemies)
    return estimate


def _entered(function: Callable[..., Any], *args: Any) -> tuple[Any, list[int]]:
    """``function(*args)``, and the ROM addresses of the functions that were entered on the way, one after the other."""
    seen: list[int] = []

    def note(frame: Any, event: str, _arg: Any) -> None:
        found = re.search(r"_(080[0-9a-f]{5})$", frame.f_code.co_name) if event == "call" else None
        if found:
            seen.append(int(found[1], 16))

    sys.setprofile(note)
    try:
        return function(*args), seen
    finally:
        sys.setprofile(None)


@contextmanager
def _instead(module: Any, **functions: Any) -> Iterator[None]:
    """Other functions stand in the module for a while; a name that is not there stops."""
    before = {name: getattr(module, name) for name in functions}
    try:
        for name, function in functions.items():
            setattr(module, name, function)
        yield
    finally:
        for name, function in before.items():
            setattr(module, name, function)


def _saying(asked: list[Any], name: Any, answer: Any) -> Callable[..., Any]:
    """A function that writes its name down and gives the answer."""
    def said(*_args: Any) -> Any:
        asked.append(name)
        return answer

    return said


def _join_army(
    state: Any,
    source_id: int,
    target_id: int,
    mode: int,
    count: int | tuple[int, ...],
    troops_100: int,
    *,
    gold: int = 0,
    food: int = 0,
) -> list[int]:
    """``0x080971F4`` makes the packet, its rows are filled as ``0x080B8E10`` leaves them, ``0x080969F0`` marches.

    ``count`` units of one officer, or the size of each unit; foot soldiers only, whoever holds the city stays at home.
    """
    packet = bytearray(commands_module.gba_war_packet_build_080971f4(state, source_id, mode, 10, 5))
    governor = commands_module._gba_governor_080a827c(state, source_id)
    sizes = count if isinstance(count, tuple) else (1,) * count
    officers = [oid for oid in commands_module._gba_candidates_020106a8(state) if target_id != source_id or oid != governor][:sum(sizes)]
    if len(officers) != sum(sizes):
        raise AssertionError(f"city {source_id} has not enough officers for the battle audit")
    packet[0x04:0x22] = b"\xff" * 0x1E
    for row, size in enumerate(sizes):
        for place, officer in enumerate(officers[sum(sizes[:row]):sum(sizes[:row]) + size]):
            packet[0x04 + row * 6 + place * 2:0x06 + row * 6 + place * 2] = officer.to_bytes(2, "little")
        packet[0x28 + row * 2:0x2A + row * 2] = troops_100.to_bytes(2, "little")
    left = int.from_bytes(packet[0x32:0x34], "little") - len(sizes) * troops_100
    if left < 0:
        raise AssertionError(f"city {source_id} has not enough soldiers for the battle audit")
    packet[0x32:0x34] = left.to_bytes(2, "little")
    commands_module._gba_march_080969f0(state, source_id, target_id, bytes(packet), officers[0], gold, food)
    state.gba_war_packet_020220e8_raw = bytes(packet)
    return officers


def _launched_battle(
    garrison: int | tuple[int, ...],
    army: int | tuple[int, ...],
    *,
    sortie: bool,
    garrison_troops_100: int,
    army_troops_100: int,
    city_soldiers_100: int,
    opened: bool = True,
) -> tuple[Any, list[int], list[int]]:
    """Force 7 of city 23 attacks city 22 of force 1; both sides are played by the computer.

    ``0x08093388`` marches, ``0x08098880`` (0x0809893E: the sortie) forms up the city's side, ``0x0803FB38`` finds the map,
    ``0x08093288`` announces, ``0x0804D1D4`` opens the battle up to the first turn; without ``opened`` that is still to come.
    """
    state = build_scenario(2)
    set_language("chs")
    state.gba_rng_seed_word_020111bc = 0x13579BDF
    for city_id in (22, 23):
        commands_module._gba_set_city_field(state, city_id, 0x16, city_soldiers_100)
    commands_module._gba_break_by_attack_08096678(state, 7, 1)
    attackers = _join_army(state, 23, 22, 3, army, army_troops_100, gold=1000, food=1000)
    battle_records.put_city(state, 0x10, bytes((sortie,)))
    residents = _join_army(state, 22, 22, 0, garrison, garrison_troops_100)
    commands_module.gba_war_city_work_lane_0803fb38(state, 22, 23)
    commands_module._gba_defence_opens_08093288(state, 1)
    rng._state = state  # 0x020111BC is the one seed, as battle_scene_0804d1d4 has it with rng.follow(state)
    battle_scene_module.open_battle(state)
    if opened:
        battle_opening_module.enter_0804aa38(state)
    return state, residents, attackers


def _new_fixture(
    attacker_count: int = 1,
    defender_count: int = 1,
    *,
    troops_100: int = 7,
    source_soldiers_100: int = 0,
    target_defender_soldiers: int = 700,
    shape_basic_positions: bool = True,
    castle: bool = False,
) -> BattleFixture:
    """A battle of the game right behind its opening.

    The engine calls the side of the city (mode 0) the attackers and the army that marched (mode 3) the defenders.
    """
    set_language("chs")
    army_troops_100 = max(1, target_defender_soldiers // 100)
    state, garrison, army = _launched_battle(
        attacker_count,
        defender_count,
        sortie=not castle,
        garrison_troops_100=troops_100,
        army_troops_100=army_troops_100,
        city_soldiers_100=max(80, source_soldiers_100, attacker_count * troops_100, defender_count * army_troops_100),
    )
    attackers, defenders = ([(state.get_officer(oid), Unit(state, oid)) for oid in side] for side in (garrison, army))

    # Most command checks begin behind the readiness prefix of 0x0804C818: every ready unit goes through 0x080BB660.
    for officer, _unit in attackers + defenders:
        if battle_records.readiness_0805b044(state, officer.id) != 0:
            battle_init_module.light_080bb660(state, officer.id)
    battle_init_module.sum_lights_080bb7c8(state)

    if shape_basic_positions:
        _shape_basic_positions(state, attackers, defenders)
    # The command checks start from their own seed.
    _reset_rng()
    return BattleFixture(state, attackers, defenders)


def _force_of(state: GameState, side: int) -> int:
    """The force of the main army of a side: 0 the city's, 1 the one that marched."""
    return state.get_officer(commands_module._gba_battle_head_0803fe9c(state, 3 * side)).force_id


def _set_city_work_mode_flag(fx: BattleFixture, value: int) -> None:
    """``0x0200F3EC`` +0x10: 0 a castle, 1 the field."""
    battle_records.put_city(fx.state, 0x10, bytes((value,)))


def _own_profile(officer: Any) -> int:
    """The address of a profile of his own: a free record of ``0x02019A74`` takes the bytes of his, and runtime-A +0x12 names it."""
    state = officer.state
    number = officer.gba_profile_index
    if number < FIRST_CUSTOM_PROFILE:
        taken = {other.gba_profile_index for other in state.officers}
        number = next(free for free in range(FIRST_CUSTOM_PROFILE, LAST_PROFILE + 1) if free not in taken)
        profile = officer.gba_profile_raw_record
        state.write(CUSTOM_PROFILES_02019A74 + (number - FIRST_CUSTOM_PROFILE) * PROFILE_SIZE, profile)
        officer.gba_profile_index = number
    return CUSTOM_PROFILES_02019A74 + (number - FIRST_CUSTOM_PROFILE) * PROFILE_SIZE


def _set_ability(officer: Any, **values: int) -> None:
    """Other abilities of an officer, the bytes +0x1E to +0x22 of his profile."""
    first = _own_profile(officer) + 0x1E
    for name, value in values.items():
        at = ("leadership", "martial", "intelligence", "politics", "charm").index(name)
        officer.state.write(first + at, bytes((value,)))


def _store_profile(officer: Any, profile: bytes) -> None:
    """The whole profile of an officer."""
    officer.state.write(_own_profile(officer), profile)


def _set_gate_state(fx: BattleFixture, value: int) -> None:
    """The points the gate has left, ``0x0200F3EC`` +0x11."""
    battle_records.put_city(fx.state, 0x11, bytes((value,)))


def _set_battle_result_work_bytes(
    fx: BattleFixture,
    *,
    winner: int = 0xFF,
    selector: int = 0xFF,
    ruler_bits: int = 0,
    mode_flag: int | None = None,
    gate_state: int | None = None,
) -> None:
    """``0x0200F450`` +5, +6 and +8: who has won, why, which ruler is beaten; ``0x0200F3EC`` +0x10 and +0x11."""
    commands_module._gba_battle_put_0200f450(fx.state, 5, bytes((winner, selector)))
    commands_module._gba_battle_put_0200f450(fx.state, 8, bytes((ruler_bits,)))
    if mode_flag is not None:
        _set_city_work_mode_flag(fx, mode_flag)
    if gate_state is not None:
        _set_gate_state(fx, gate_state)


def audit_battle_result_conversion_0804ae20() -> None:
    # Fresh launch reaches 0x0804AA38 -> 0x08047578 before the first result
    # check.  0x0804A894 is a later stage transition and must not be used as a
    # launch-time producer.
    fx = _new_fixture(castle=True)
    battle_raw = fx.battle.gba_current_battle_work_raw
    city_raw = fx.battle.gba_current_city_work_raw
    if (
        battle_raw[5:7] != b"\xFF\xFF"
        or city_raw[0x11] != commands_module.GBA_BATTLE_GATE_CAP_TABLE[fx.battle.current_battle_city_id]
        or any(fx.battle.gba_route_work_raw[2 * 220:])  # the grid before it holds the scores of 0x08047A58
    ):
        raise AssertionError(
            f"fresh battle result/gate initialization mismatch: {battle_raw[:9].hex()} {city_raw[:0x14].hex()}"
        )

    # 0x0804AE20: a beaten ruler, the result that stands already, an army without a unit on the map, the gate of a castle.
    for tag, attackers, defenders, winner, reason, rulers, mode_flag, gate, value, changes in (
        ("ruler_1", True, True, 0xFF, 0xFF, 2, 0, 1, 1, "battle_work+05=0000"), ("ruler_0", True, True, 0xFF, 0xFF, 1, 0, 1, 1, "battle_work+05=0100"),
        ("rulers", True, True, 0xFF, 0xFF, 3, 0, 1, 1, "battle_work+05=0000"), ("stands", True, True, 0, 2, 0, 0, 1, 1, ""),
        ("no_defender", True, False, 0xFF, 0xFF, 0, 0, 1, 1, "battle_work+05=0001"), ("no_attacker", False, True, 0xFF, 0xFF, 0, 0, 1, 1, "battle_work+05=0101"),
        ("nobody", False, False, 0xFF, 0xFF, 0, 0, 1, 1, "battle_work+05=0001"), ("gate", True, True, 0xFF, 0xFF, 0, 0, 0, 1, "battle_work+05=0104"),
        ("goes_on", True, True, 0xFF, 0xFF, 0, 0, 7, 0, ""), ("field", True, True, 0xFF, 0xFF, 0, 1, 0, 0, ""),
    ):
        case_fx = _new_fixture()
        _link_mode_rings(case_fx, {0: (case_fx.actor.id,) if attackers else (), 3: (case_fx.target.id,) if defenders else ()})
        _set_battle_result_work_bytes(case_fx, winner=winner, selector=reason, ruler_bits=rulers, mode_flag=mode_flag, gate_state=gate)
        case_fx.battle.gba_route_work_raw = bytes(at * 7 & 0xFF for at in range(0x3B0))
        given = _same_as_rom(0x0804AE20, changes, battle_loop_module.gba_battle_result_conversion_0804ae20, case_fx.state)
        if given != value:
            raise AssertionError(f"0x0804AE20 {tag}: {given}")

    # Both works are places of the memory: nothing can take them away or put a second value beside them.
    fx = _new_fixture(castle=True)
    for work in ("gba_current_battle_work_raw", "gba_current_city_work_raw"):
        _refuses_a_short_block(fx.battle, work)

    # 0x08023562 hands its answer on, and 0x0804CE30 ends the rounds with it.
    with _instead(battle_loop_module, decides_08022fa8=lambda _state, _officer: False):
        fx = _new_fixture()
        _set_battle_result_work_bytes(fx, winner=0, selector=0)
        if battle_loop_module.unit_acts_08023354(fx.state, fx.actor.id) != 1:
            raise AssertionError("0x08023354 did not hand on that the battle is over")
        fx = _new_fixture()
        _set_battle_result_work_bytes(fx, winner=0, selector=0)
        if battle_loop_module.gba_battle_hcom_turn_order_loop_0804cd3c(fx.state) != 1 or fx.battle.turn_number != 1:
            raise AssertionError("0x0804CD3C went on after the battle was over")


def _shape_basic_positions(state: Any, attackers: list[Any], defenders: list[Any]) -> None:
    base_target_x, base_target_y = 6, 5
    target_cells = _neighbor_cells(state.battle, base_target_x, base_target_y)
    if len(target_cells) < len(attackers):
        raise AssertionError("not enough valid neighbor cells")

    for idx, (officer, _unit) in enumerate(attackers):
        x, y = target_cells[idx]
        _place_unit(state, officer, x, y, troops=700, unit_type=2)
    for idx, (officer, _unit) in enumerate(defenders):
        _place_unit(state, officer, base_target_x + idx, base_target_y, troops=700, unit_type=1)


def _neighbor_cells(battle: Any, x: int, y: int) -> list[tuple[int, int]]:
    """The cells around a cell, in the order of the directions."""
    low = battle.terrain_low_layer
    return [cell for way in range(1, 7) if (cell := gba_battle_project_neighbor(low, x, y, way, mode=1))]


def _cell_beside(battle: Any, x: int, y: int, direction: int) -> tuple[int, int]:
    """The neighbour of a cell in the direction (``0x0803F660`` with 1); a cell without one stops."""
    cell = gba_battle_project_neighbor(battle.terrain_low_layer, x, y, direction, mode=1)
    if cell is None:
        raise AssertionError(f"the cell {x}, {y} has no neighbour in direction {direction}")
    return cell


def _free_cell_beside(fx: BattleFixture, unit: Unit) -> tuple[int, int]:
    """The first cell beside a unit where nobody stands and no bridge is let down by the walk (``0x0F``, or ``0x0C`` above it)."""
    for cell in _neighbor_cells(fx.battle, unit.x, unit.y):
        if (battle_records.occupant_0803df98(fx.state, *cell) == 0xFFFF and gba_battle_low_code_at(fx.battle.terrain_low_layer, *cell) != 0x0F
                and battle_records.look_0803f7f0(fx.state, *cell, 1)[2] != 0x0C):
            return cell
    raise AssertionError(f"every cell beside {unit.x}, {unit.y} is taken")


def _set_low_tag(battle: Any, x: int, y: int, tag: int) -> None:
    """The code of the ground of a cell, the low four bits in ``0x0200F648``."""
    at = 0x0200F648 + gba_battle_cell_index(x, y)
    battle.state.write(at, bytes((battle.state.read(at, 1)[0] & 0xF0 | tag & 0x0F,)))


def _clear_occupancy_grid(battle: Any) -> None:
    """Nobody stands on the map, ``0x0803E028``."""
    battle.state.write(0x0200F466, b"\xff" * (2 * GBA_BATTLE_CELL_COUNT))


def _set_occupancy_officer_cells(battle: Any, officer_id: int, cells: Sequence[tuple[int, int]]) -> None:
    """The officer stands on these cells of the grid ``0x0200F466`` and on no other."""
    state, first = battle.state, 0x0200F466
    for cell in range(GBA_BATTLE_CELL_COUNT):
        if state.read(first + 2 * cell, 2) == officer_id.to_bytes(2, "little"):
            state.write(first + 2 * cell, b"\xff\xff")
    for x, y in cells:
        if not (0 <= x < GBA_BATTLE_WIDTH and 0 <= y < GBA_BATTLE_HEIGHT):
            raise AssertionError(f"no cell {(x, y)}")
        state.write(first + 2 * (x + GBA_BATTLE_WIDTH * y), officer_id.to_bytes(2, "little"))


def _set_raw_tag(battle: Any, x: int, y: int, tag: int) -> None:
    battle.state.write(0x0200F960 + gba_battle_cell_index(x, y), bytes((tag,)))


def _set_high_metric(battle: Any, x: int, y: int, value: int) -> None:
    at = 0x0200F884 + gba_battle_cell_index(x, y)
    battle.state.write(at, bytes((battle.state.read(at, 1)[0] & 0xF0 | value & 0x0F,)))


def _set_city_owner_runtime_080a8960(state: Any, city_id: int, owner: int) -> None:
    commands_module._gba_set_city_field(state, city_id, 0x18, owner)


def _place_unit(state: Any, officer: Any, x: int, y: int, *, troops: int, unit_type: int) -> None:
    """The unit of an officer stands fresh on a cell and can do everything: runtime-B +0x0A to +0x1A, its cell in the grid, runtime-A +0x0C."""
    number = officer.id
    put = battle_records.put
    put(state, number, 0x0A, x, 1)
    put(state, number, 0x0B, y, 1)
    put(state, number, 0x12, troops)
    for at, value in ((0x14, 100), (0x15, 100), (0x16, 8), (0x17, 100), (0x18, 3)):
        put(state, number, at, value, 1)
    put(state, number, 0x1A, battle_records.half(state, number, 0x1A) & 0xFFF8 | unit_type)
    commands_module._gba_a_put(state, number, 0x0C, CAPABILITY_FLAGS, 4)
    put(state, number, 0x07, 0, 1)
    _set_ability(officer, leadership=max(95, officer.leadership), intelligence=max(95, officer.intelligence))
    on_the_map = 0 <= x < GBA_BATTLE_WIDTH and 0 <= y < GBA_BATTLE_HEIGHT
    _set_occupancy_officer_cells(state.battle, number, ((x, y),) if on_the_map else ())


def _pin_contact_selector_enemy_count_split_atlas(battle: Any, actor_xy: tuple[int, int], enemy_xy: tuple[int, int]) -> tuple[int, int]:
    """The rows of ``0x0200F42C`` begin with a direction to nowhere, then one away from the enemy and one to a cell beside him; these two."""
    away, near = [], []
    for way in range(1, 7):
        cell = gba_battle_project_neighbor(battle.terrain_low_layer, *actor_xy, way)
        if cell and cell != enemy_xy:
            (near if enemy_xy in _neighbor_cells(battle, *cell) else away).append(way)
    if not away or not near:
        raise AssertionError(f"0x08025BC0 finds away {away} and near {near} around {actor_xy}, the enemy on {enemy_xy}")
    others = [way for way in range(1, 7) if way not in (away[0], near[0])]
    battle.direction_priority_atlas = ((others[0], away[0], near[0], *others[1:]),) * 7
    return away[0], near[0]


def _set_profile_half_1c(state: Any, officer: Any, mask: int, bits: int) -> None:
    """Write bits of the profile halfword +0x1C, which 0x0800842C (0x0038) and 0x080084B0 (0x01C0) read."""
    at = _own_profile(officer) + 0x1C
    state.write(at, (int.from_bytes(state.read(at, 2), "little") & ~mask | bits).to_bytes(2, "little"))


def _set_auto_trick_intelligence(state: Any, officer: Any, value: int) -> None:
    _set_ability(officer, intelligence=value)
    _set_profile_half_1c(state, officer, 0x0038, 0)


def _cost(officer: Any) -> int:
    """The effort in runtime-B +0x07."""
    return officer.gba_runtime_b_raw_record[0x07]


def _troops(unit: Unit) -> int:
    return unit.soldiers


def _assert_cost_increased(name: str, officer: Any, before: int) -> None:
    after = _cost(officer)
    if after <= before:
        raise AssertionError(f"{name} did not write action cost: {before}->{after}")


def _assert_target_lost_troops(name: str, unit: Any, before: int) -> None:
    after = _troops(unit)
    if after >= before:
        raise AssertionError(f"{name} did not damage target troops: {before}->{after}")


def _prepare_waiting_resident(fx: BattleFixture, city: int, *, force_id: int, soldiers: int = 1200) -> Any:
    """The first officer who leads no unit: he serves the force (``0x08006F7C``), lives in the city (``0x080097AC``, ``0x08009924``) and waits there with men."""
    state = fx.state
    busy = {unit.officer_id for unit in _units(state)}
    resident = next(officer for officer in state.officers if officer.is_alive and officer.id not in busy)
    if resident.force_id != force_id:
        commands_module._gba_set_owner_08006f7c(state, resident.id, force_id)
    home = _city_of(state, resident.id)
    if home != city:
        if home != 0xFF:
            commands_module._gba_leave_posts_080097ac(state, home, resident.id)
        commands_module._gba_enter_city_08009924(state, city, resident.id)
    if _city_of(state, resident.id) != city or resident.city_id != city:
        raise AssertionError(f"officer {resident.id} did not come into the city {city}")
    resident.battle_runtime_b12 = soldiers
    resident.loyalty = 100
    resident.item_flags &= ~0x80
    resident.runtime_flags &= ~7
    resident.linked_root_officer_id = resident.id
    resident.linked_next_officer_id = resident.battle_runtime_mode_next_officer_id = 0xFFFF
    resident.battle_runtime_x = resident.battle_runtime_y = 0xFF
    return resident


def _force_battle_work_context(fx: BattleFixture, *, city_id: int, mode: int, mode_flag: int = 0) -> None:
    """``0x0200F450`` +2 and +7: the mode whose turn it is and the city; ``0x0200F3EC`` +0x10: castle or field."""
    _set_mode_byte(fx.state, mode)
    commands_module._gba_battle_put_0200f450(fx.state, 7, bytes((city_id,)))
    _set_city_work_mode_flag(fx, mode_flag)


def _castle_battle(*args: Any, **kwargs: Any) -> BattleFixture:
    """Force 1 of city 22 is the attacker (mode 0) at city 23 of force 7."""
    fx = _new_fixture(*args, castle=True, **kwargs)
    _force_battle_work_context(fx, city_id=23, mode=0)
    fx.state.runtime_flags_02013500 |= 0x00020000
    return fx


def _insert_unit_pictures(fx: BattleFixture) -> None:
    """``0x08047770`` -> ``0x080BB178`` enters every placed unit in ``0x020221FC``, the list of the unit pictures; all of them are lit."""
    battle_init_module.clear_pictures_080bae44(fx.state)
    for officer, _unit in fx.attackers + fx.defenders:
        battle_init_module.enter_picture_080bb178(fx.state, officer.id)
        battle_init_module.light_080bb660(fx.state, officer.id)


def _link_mode_rings(fx: BattleFixture, rings: dict[int, Sequence[int]]) -> None:
    """The six ring heads at ``0x0200F3EC``, the next unit at runtime-B +0x0C, the leader +0x10 and the mode bits of +0x1A."""
    for mode in range(6):
        ids = [*rings.get(mode, ()), 0xFFFF]
        battle_records.put_city(fx.state, 2 * mode, ids[0].to_bytes(2, "little"))
        for oid, after in zip(ids, ids[1:]):
            battle_records.put(fx.state, oid, 0x0C, after)
            battle_records.put(fx.state, oid, 0x10, oid)
            _set_unit_mode(fx.state, oid, mode)


def _set_round(state: Any, value: int) -> None:
    """The halfword 0x0200F450."""
    commands_module._gba_battle_put_0200f450(state, 0, value.to_bytes(2, "little"))


def _set_mode_byte(state: Any, mode: int) -> None:
    """The byte 0x0200F452: the mode whose turn it is."""
    commands_module._gba_battle_put_0200f450(state, 2, bytes([mode]))


def _set_unit_mode(state: Any, officer: int, mode: int) -> None:
    """The mode of the unit in bits 8 to 10 of runtime-B +0x1A (``0x0805BC24``), without touching the rings."""
    battle_records.put(state, officer, 0x1A, battle_records.half(state, officer, 0x1A) & ~0x700 | mode + 1 << 8)


def audit_battle_mode_dispatch_order_0804cbd4_08023780() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=2)
    rows = fx.attackers + fx.defenders
    modes = (0, 1, 3, 4)
    _link_mode_rings(fx, {mode: (officer.id,) for (officer, _unit), mode in zip(rows, modes)})
    for officer, unit in rows:
        officer.battle_runtime_b16 = 0

    # 0x0804CBD4 and 0x0804CD76: the modes by side, their end mark, and the steps of every unit in them.
    _same_as_rom(0x0804CBD4, "b16+16=0F b30+16=0C b37+16=0C b187+16=0F turn+01=010304FF", battle_loop_module.gba_battle_set_turn_table_0804cbd4, fx.state)
    if fx.state.gba_work_0200f724_raw[:5] != bytes(modes) + b"\xFF":
        raise AssertionError(f"0x0804CBD4 wrote {fx.state.gba_work_0200f724_raw.hex()}")
    for officer, _unit in rows:
        if battle_records.byte(fx.state, officer.id, 0x16) != battle_records.pace_0805b6f8(fx.state, officer.id):
            raise AssertionError(f"0x0804CBD4 gave {officer.id} other steps than 0x0805B6F8")

    actor = fx.attackers[0][0]
    beside = battle_records.enemies_0804d658(fx.state, actor.id, True)
    power = {number: gba_battle_combat_power_core(fx.state, number, 0) // 10 for number in (actor.id, *beside)}
    wanted = max(0, sum(power[number] for number in beside) - power[actor.id]) + 50 * battle_records.best_wits_0805bf44(fx.state, actor.id)
    if not beside or battle_loop_module.order_score_08023594(fx.state, actor.id) != wanted & 0xFFFF:
        raise AssertionError(f"0x08023594 beside {beside} is not {wanted}")

    _place_unit(fx.state, actor, 1, 1, troops=700, unit_type=2)
    _place_unit(fx.state, fx.target, 15, 8, troops=700, unit_type=1)
    if battle_loop_module.order_score_08023594(fx.state, actor.id) != gba_battle_combat_power_core(fx.state, actor.id, 0) // 10:
        raise AssertionError("0x08023594 without an enemy beside the unit is its own power")

    first = fx.attackers[0][0]
    second = fx.attackers[1][0]
    for officer, unit in fx.attackers:
        officer.linked_root_officer_id = officer.id
    first.battle_runtime_mode_next_officer_id = second.id
    second.battle_runtime_mode_next_officer_id = -1
    units = battle_records.units_08040834(fx.state, 0, False)
    scores = {unit: battle_loop_module.order_score_08023594(fx.state, unit) for unit in units}
    if len(units) != 2 or battle_loop_module._units_in_order(fx.state, 0) != sorted(units, key=lambda unit: -scores[unit]):
        raise AssertionError(f"0x0800BEF4 does not put the greatest of {scores} first")

    # The test of 0x08023780: steps left, on the map, neither confused nor in chains, and of a player's units those handed over.
    number, other = first.id, second.id
    may_act = battle_loop_module._may_act
    for steps, flags, by_player, wanted in (
        (0, 0x0108, False, False), (8, 0x0108, False, True), (8, 0x0100, False, False), (8, 0x2108, False, False), (8, 0x0908, False, False),
        (8, 0x1108, False, True), (8, 0x0108, True, False), (8, 0x0118, True, True),
    ):
        battle_records.put(fx.state, number, 0x16, steps, 1)
        battle_records.put(fx.state, number, 0x1A, flags)
        if may_act(fx.state, number, by_player) is not wanted:
            raise AssertionError(f"0x08023780 with {steps} steps, marks {flags:04X}, player {by_player}: not {wanted}")
    battle_records.put(fx.state, number, 0x1A, 0x0100)
    battle_records.put(fx.state, number, 0x16, 0, 1)
    battle_records.put(fx.state, number, 0x10, other)
    battle_records.put(fx.state, other, 0x16, 8, 1)
    battle_records.put(fx.state, other, 0x1A, 0x0108)
    if not may_act(fx.state, number, False):
        raise AssertionError("0x0805BD98 and 0x0805B044 read the record of the leader")
    battle_records.put(fx.state, number, 0x10, number)

    # 0x08023780 with a unit in chains and one without steps: nobody acts.
    battle_records.put(fx.state, number, 0x1A, 0x2108)
    battle_records.put(fx.state, other, 0x16, 0, 1)
    _set_mode_byte(fx.state, 0)
    over, entered = _entered(_same_as_rom, 0x08023780, "seed+00=4BA4D68D", battle_loop_module.computer_moves_08023780, fx.state)
    if over or 0x08023354 in entered:
        raise AssertionError(f"0x08023780 moved a unit that cannot act: {[hex(at) for at in entered]}")
    battle_records.put(fx.state, number, 0x10, 0x7FFF)
    try:
        battle_records.readiness_0805b044(fx.state, number)
    except ValueError:
        pass
    else:
        raise AssertionError("a leader who does not exist was replaced by somebody")


def audit_battle_taiki_kaifuku_fire_0804c990_0804cb40() -> None:
    fx = _new_fixture()
    root, root_unit = fx.attackers[0]
    root_id = root.id
    helper = _prepare_waiting_resident(
        fx,
        fx.battle.current_battle_city_id,
        force_id=_force_of(fx.state, 0),
        soldiers=500,
    )
    battle_records.put(fx.state, root_id, 0x08, battle_records.half(fx.state, root_id, 0x08) & ~7 | 2)
    battle_records.put(fx.state, root_id, 0x10, root_id)
    battle_records.put(fx.state, root_id, 0x0E, helper.id)
    battle_records.put(fx.state, helper.id, 0x10, root_id)
    battle_records.put(fx.state, helper.id, 0x0E, 0xFFFF)
    battle_records.put(fx.state, root_id, 0x0C, 0xFFFF)
    _set_mode_byte(fx.state, 0)

    def runs(address: int, function: Callable[[Any], None], changes: str) -> None:
        _same_as_rom(address, changes, function, fx.state)

    # 0x0804C990: 5 for the leader and 5 for his officer, no more than the wound (2 here) leaves, nothing for a unit that has acted.
    rests = battle_loop_module.gba_battle_taiki_kaifuku_0804c990
    for stamina, flags, left, changes in ((60, 0x0108, 70, "b30+17=46"), (88, 0x0108, 90, "b30+17=5A"), (77, 0x0188, 77, "")):
        battle_records.put(fx.state, root_id, 0x17, stamina, 1)
        battle_records.put(fx.state, root_id, 0x1A, flags)
        runs(0x0804C990, rests, changes)
        if battle_records.byte(fx.state, root_id, 0x17) != left:
            raise AssertionError(f"0x0804C990 from {stamina}: {battle_records.byte(fx.state, root_id, 0x17)}")
    battle_records.put(fx.state, root_id, 0x0E, 0x7FFF)
    try:
        rests(fx.state)
    except ValueError:
        pass
    else:
        raise AssertionError("0x0804C990 passed over an officer who does not exist")
    battle_records.put(fx.state, root_id, 0x0E, helper.id)

    # 0x0804CB40: 500 men and 35 of a hundred; with the supplies (mark 0x40) 30 of a hundred of the food burn as well, in the castle that of the city.
    burns = battle_loop_module.gba_battle_taiki_fire_0804cb40
    battle_records.burn_0803e968(fx.state, root_unit.x, root_unit.y, True)
    for mode_flag, men, flags, left, changes in (
        (1, 1000, 0x0148, 150, "b30+12=9600 city_work+2E=BC02"), (0, 1000, 0x0148, 150, "b30+12=9600 city22+14=BC02 city_work+2E=BC02"), (1, 800, 0x0148, 0, "b30+12=00000000 city_work+2E=0000"),
        (1, 1000, 0x0108, 150, "b30+12=9600"), (1, 1000, 0x0188, 1000, ""),
    ):
        battle_records.put_city(fx.state, 0x10, bytes((mode_flag,)))
        commands_module._gba_battle_supply_put_0803d800(fx.state, 0, 0x2E, 1000)
        battle_records.put(fx.state, root_id, 0x12, men)
        battle_records.put(fx.state, root_id, 0x14, 90 << 8 | 80)
        battle_records.put(fx.state, root_id, 0x1A, flags)
        runs(0x0804CB40, burns, changes)
        if battle_records.men_0805acf8(fx.state, root_id) != left:
            raise AssertionError(f"0x0804CB40 leaves {battle_records.men_0805acf8(fx.state, root_id)} of {men}")
    battle_records.put(fx.state, root_id, 0x1A, 0x0148)
    battle_records.burn_0803e968(fx.state, root_unit.x, root_unit.y, False)
    runs(0x0804CB40, burns, "")

    # A mode without a unit.
    _set_mode_byte(fx.state, 2)
    runs(0x0804C990, rests, "")
    runs(0x0804CB40, burns, "")


def audit_battle_init_work_provenance_080474bc_080bae44_080bb178() -> None:
    state = build_scenario(2)
    if any(battle_init_module.pictures(state)):
        raise AssertionError("fresh scenario did not replay the 0x0800020C power-on EWRAM clear")
    if any(type(state)().memory):
        raise AssertionError("a new state is not the memory that 0x0800020C has cleared")
    _refuses_a_short_block(battle_scene_module.open_battle(state), "battle_template_init_block")

    # 0x080BAE44: the header is 0, every entry keeps its anchor and +0x0E; the mark +0x0C goes only while a battle draws (0x0201CE70).
    pattern = bytes(((index * 73) + 0x31) & 0xFF for index in range(0x280))
    for draws in (0, 1):
        state.gba_battle_scene_mode_0201ce70 = draws
        state.battle.battle_template_init_block = pattern
        battle_init_module.clear_pictures_080bae44(state)
        cleared = state.battle.battle_template_init_block
        if cleared[:0x10] != bytes(0x10):
            raise AssertionError("0x080BAE44 did not clear the eight halfwords of the header")
        for at in range(0x10, 0x170, 0x10):
            wanted = pattern[at:at + 2] + bytes(10) + (bytes(2) if draws else pattern[at + 0x0C:at + 0x0E]) + pattern[at + 0x0E:at + 0x10]
            if cleared[at:at + 0x10] != wanted:
                raise AssertionError(f"0x080BAE44 with 0x0201CE70 = {draws} leaves {cleared[at:at + 0x10].hex()} at +0x{at:03X}")
        if cleared[0x170:0x178] + cleared[0x17A:] != pattern[0x170:0x178] + pattern[0x17A:] or cleared[0x178:0x17A] != bytes(2):
            raise AssertionError("0x080BAE44 changed something behind the entries")


def audit_battle_current_work_provenance_080969f0_08047578() -> None:
    rom = GBA_ROM_PATH.read_bytes()
    if _thumb_bl_target(rom, 0x08093456) != 0x080969F0:
        raise AssertionError("war wrapper 0x08093456 no longer calls 0x080969F0")

    state = build_scenario(2)
    if any(battle_records.battle_work(state)):
        raise AssertionError("fresh scenario did not obtain 0x0200F450 from power-on clear")
    commands_module._gba_march_080969f0(state, 22, 23, bytes(4) + b"\xff" * 0x1E + bytes(0x20))  # nobody marches
    target_after = battle_records.battle_work(state)
    changed = tuple(i for i, after in enumerate(target_after) if after)
    if changed != (0x07,) or target_after[0x07] != 23:
        raise AssertionError(f"0x08096B5A changed {changed} of 0x0200F450, city {target_after[0x07]}")

    fx = _new_fixture(shape_basic_positions=False)
    battle_raw = fx.battle.gba_current_battle_work_raw
    if (
        int.from_bytes(battle_raw[0:2], "little") != 1
        or battle_raw[0x02] != 0
        or not 0 <= battle_raw[0x03] < 6
        or not 0 <= battle_raw[0x04] < 3
        or battle_raw[0x05:0x07] != b"\xFF\xFF"
        or battle_raw[0x07] != fx.battle.current_battle_city_id
        or battle_raw[0x08] != 0
        or battle_raw[0x1D0:0x1D6] != bytes(6)
        or battle_raw[0x1CE:0x1D0] != bytes(2)
        or battle_raw[0x1D8:0x1DA] != b"\xFF\xFF"
        or battle_raw[0x1DA:0x1F6] != bytes(0x1C)
    ):
        raise AssertionError(f"0x08047578 fixed/current-result writes mismatch: {battle_raw.hex()}")
    for mode in range(6):
        cached = int.from_bytes(battle_raw[0x0A + mode * 2:0x0C + mode * 2], "little")
        if mode in (0, 3) and cached == 0xFFFF:
            raise AssertionError(f"0x080410C0 omitted primary mode {mode} force-head cache")
    # 0x0804822C -> 0x08047770 -> 0x0803E078 writes every unit on its cell of the grid, and nobody else is there.
    expected_occupants = {
        0x16 + (unit.y * 20 + unit.x) * 2: unit.officer_id for unit in _units(fx.state)
    }
    occupants = {
        offset: int.from_bytes(battle_raw[offset:offset + 2], "little")
        for offset in range(0x16, 0x1CE, 2)
        if battle_raw[offset:offset + 2] != b"\xFF\xFF"
    }
    if occupants != expected_occupants or sorted(occupants.values()) != [30, 187]:
        raise AssertionError(f"0x08047770 occupancy mismatch: {occupants} != {expected_occupants}")

    # 0x08047578: a battle that begins, and one carried over whose units are on the map already.
    for tag, flags, pattern, changes in (
        ("begins", 0, b"", "battle_work+03=0101 battle_work+EA=FFFFFFFF battle_work+15C=FFFF seed+00=D2D5BECB"), ("over_old_values", 0, b"\xA5" * 0x1F8, (
            "battle_work+00=0100000101FFFF battle_work+08=00 battle_work+0A=460*43A0FF3C battle_work+1D8=30*A267C979 seed+00=D2D5BECB"
        )),
        ("carried_0100", 0x0100, b"\xA5" * 0x1F8, (
            "battle_work+00=0100000101FFFF battle_work+08=00 battle_work+0A=460*D6EA15D6 battle_work+1D8=30*A267C979 seed+00=D2D5BECB"
        )), ("carried_0200", 0x0200, b"\x00" * 0x1F8, (
            "battle_work+00=01 battle_work+03=0101FFFF battle_work+0A=BA battle_work+0C=FFFFFFFFBB battle_work+12=217*FCD127A7 battle_work+EC=10 "
            "battle_work+EE=109*629F32ED battle_work+15C=1E battle_work+15E=112*BDC64068 battle_work+1D8=FFFF seed+00=D2D5BECB"
        )),
    ):
        fx = _new_fixture(attacker_count=2, defender_count=2)
        state, city = fx.state, fx.battle.current_battle_city_id
        state.get_city(city).merchant_bits = flags
        engine, late = (row[0].id for row in fx.attackers)
        _place_unit(state, fx.attackers[0][0], 3, 8, troops=1000, unit_type=battle_records.CATAPULT)
        battle_records.occupy_0803e078(state, late, False)
        battle_records.put(state, late, 0x0A, 0xFFFF)
        if pattern:
            commands_module._gba_battle_put_0200f450(state, 0, pattern[:7])
            commands_module._gba_battle_put_0200f450(state, 8, pattern[8:])
        rng.set_seed32(0x1234)
        _same_as_rom(0x08047578, changes, battle_opening_module.new_work_08047578, state)
        places = {at for at in range(220) if battle_records.battle_work(state)[0x16 + at * 2:0x18 + at * 2] != b"\xFF\xFF"}
        if len(places) != (4 if flags else 0) or late in {battle_records.occupant_0803df98(state, at % 20, at // 20) for at in places}:
            raise AssertionError(f"0x08040C7C {tag}: {engine} and the others stand on {places}")

    _refuses_a_short_block(state, "gba_current_battle_work_raw")


def audit_battle_side_local_resource_helpers_0803d79c_0803dafc() -> None:
    rom = GBA_ROM_PATH.read_bytes()
    for name, (start, end, expected) in GBA_BATTLE_SIDE_LOCAL_RESOURCE_ROM_BODY_SHA256.items():
        actual = hashlib.sha256(rom[start - GBA_ROM_BASE:end - GBA_ROM_BASE]).hexdigest()
        if actual != expected:
            raise AssertionError(f"{name} ROM body hash mismatch: {actual} != {expected}")

    fx = _new_fixture()
    _set_city_work_mode_flag(fx, 1)
    put, get = commands_module._gba_battle_supply_put_0803d800, commands_module._gba_battle_supply
    put(fx.state, 0, 0x2A, 12000)
    gold_set = get(fx.state, 0, 0x2A)
    battle_records.pay_0803d900(fx.state, 0, 250)
    put(fx.state, 0, 0x2E, 20000)
    food_set = get(fx.state, 0, 0x2E)
    battle_records.eat_0803dab0(fx.state, 0, 300)
    # 0x0803D816 / 0x0803D9C6: 0x080AAD4C(0x10) and (0x11) are 50000, the most a side can hold.
    for at in (0x2A, 0x2E):
        for given, held in ((50000, 50000), (50001, 50000), (60000, 50000)):
            put(fx.state, 1, at, given)
            if get(fx.state, 1, at) != held:
                raise AssertionError(f"0x080AAD4C cap mismatch: {given} -> {get(fx.state, 1, at)}")
    raw_after = battle_records.city_work(fx.state)
    if (
        (gold_set, get(fx.state, 0, 0x2A)) != (12000, 11750)
        or (food_set, get(fx.state, 0, 0x2E)) != (20000, 19700)
        or int.from_bytes(raw_after[0x2A:0x2C], "little") != 11750
        or int.from_bytes(raw_after[0x2E:0x30], "little") != 19700
    ):
        raise AssertionError(
            f"side-local resource helper mismatch: gold {gold_set} -> {get(fx.state, 0, 0x2A)}, food {food_set} -> {get(fx.state, 0, 0x2E)}"
        )


def audit_battle_stage_transition_and_outer_dispatch_0804a894_0804d1d4() -> None:
    rom = GBA_ROM_PATH.read_bytes()
    for name in (
        "0804D0BC_stage_ai_decision",
        "0804D124_stage_decision",
        "0804A894_stage_transition",
        "0804D1D4_scene_outer_dispatch",
    ):
        start, end, expected = GBA_BATTLE_STAGE_OUTER_ROM_BODY_SHA256[name]
        actual = hashlib.sha256(rom[start - GBA_ROM_BASE:end - GBA_ROM_BASE]).hexdigest()
        if actual != expected:
            raise AssertionError(f"{name} ROM body hash mismatch: {actual} != {expected}")
    a894_targets = tuple(
        target
        for _site, target in _thumb_bl_calls_in_range(
            rom,
            0x0804A894,
            0x0804AA34,
        )
    )
    if a894_targets != (
        0x080BBECC, 0x080406C4, 0x0807F5B0, 0x080B1590,
        0x0805CEEC, 0x0803D854, 0x080A85C4, 0x0803DA04,
        0x080A86A4, 0x0803D800, 0x0803D9B0, 0x0803EEC4,
        0x0803D800, 0x0803D9B0, 0x08040DE8, 0x0803F160,
        0x0803F1B0, 0x08052BAC, 0x080BDC34, 0x08049C88,
        0x0804A844, 0x0804754C, 0x080BDB2C, 0x0803D2E8,
        0x0803D228, 0x0802E094, 0x0802E094, 0x080B6044,
        0x0802EBCC, 0x0802EC30, 0x0802ECD4, 0x08052B7C,
        0x0804822C, 0x0804822C, 0x08034604,
    ):
        raise AssertionError(f"0x0804A894 BL target order mismatch: {a894_targets}")
    d1d4_calls = _thumb_bl_calls_in_range(rom, 0x0804D1D4, 0x0804D2F0)
    if (
        tuple(target for _site, target in d1d4_calls)
        != (
            0x0804D17C, 0x08022290, 0x08023C08, 0x0803C4F4,
            0x0804AA38, 0x0804CD3C, 0x0803FE9C, 0x080D058C,
            0x0804D124, 0x0803FE9C, 0x08058BAC, 0x0804CE8C,
            0x0804CEB4, 0x0804A894, 0x0804CD3C, 0x080506E4,
            0x0804CE8C, 0x0804CEB4, 0x0804E354, 0x080506E4,
            0x0804CE8C, 0x0804CEB4, 0x0804E354, 0x0804D1B4,
        )
        or _thumb_bl_target(rom, 0x0804D206) != 0x0804CD3C
        or _thumb_bl_target(rom, 0x0804D29A) != 0x0804A894
        or _thumb_bl_target(rom, 0x0804D2E6) != 0x0804D1B4
    ):
        raise AssertionError(f"0x0804D1D4 BL call order mismatch: {d1d4_calls}")

    m = battle_loop_module
    fx = _new_fixture()
    state = fx.state
    battle = fx.battle
    city = state.get_city(battle_records.city_0200f457(state))
    city_gold_before, city_food_before = city.gold, city.food
    current_city = battle_records.city_work(state)
    current_city[0x0C] = 0x2E
    current_city[0x10] = 1
    current_city[0x11] = 7
    current_city[0x32:0x46] = bytes(range(0x14))
    current_city[0x46:0x62] = bytes([0xA5]) * 0x1C
    commands_module._gba_battle_supply_put_0803d800(state, 0, 0x2A, 1234)
    commands_module._gba_battle_supply_put_0803d800(state, 0, 0x2E, 2345)
    _set_battle_result_work_bytes(fx, winner=1, selector=2)
    for mode in range(6):
        for root in commands_module._gba_battle_ring(state, mode):
            # 0x0805BE58, 0x0805C08C, 0x0805C21C, 0x0805C2CC, 0x0805C37C
            battle_records.mark(state, root, 0x0010 | 0x0040 | 0x0800 | 0x1000 | 0x2000, True)
    battle.gba_route_work_raw = route_before = bytes(at * 7 & 0xFF for at in range(0x3B0))
    _reset_rng()
    battle_opening_module.castle_0804a894(state)
    stage_seed = rng.get_seed32()
    city_after = battle.gba_current_city_work_raw
    battle_after = battle.gba_current_battle_work_raw
    roots = [root for mode in range(6) for root in commands_module._gba_battle_ring(state, mode)]
    if (
        city_after[0x0C] != battle.current_battle_city_id
        or city_after[0x10] != 0
        or city_after[0x11] != commands_module.GBA_BATTLE_GATE_CAP_TABLE[battle.current_battle_city_id]
        or city_after[0x32:0x46] != bytes([0xFF]) * 0x14
        or city_after[0x46:0x62] != bytes(0x1C)
        or battle_after[5:7] != b"\xFF\xFF"
        # 0x0804A982 -> 0x08049C88: the officers still in the city form up too; ring, cells and seed are the ROM's.
        or roots != [186, 30, 111, 187]
        or [(unit.officer_id, unit.x, unit.y, unit.soldiers) for unit in _units(state)]
        != [(186, 15, 6, 4300), (30, 14, 7, 700), (111, 13, 7, 3000), (187, 18, 7, 700)]
        or stage_seed != 0xD8C82548
        or (city.gold, city.food) != (city_gold_before + 1234, city_food_before + 2345)
        or zlib.crc32(battle.gba_route_work_raw[:0x1B8]) != 0x17D08890  # the scores of the deployment, 0x0200F03C
        or battle.gba_route_work_raw[0x1B8:] != route_before[0x1B8:]
        or battle.current_selected_officer_id != 0xFFFF
    ):
        raise AssertionError(f"0x0804A894 state rebuild mismatch: {roots} {stage_seed:08X}")
    for officer_id in roots:
        flags = battle_records.marks(state, officer_id)
        x, y = battle_records.cell_0805a780(state, officer_id)
        offset = 0x16 + (y * 20 + x) * 2
        if (
            flags & 0x3850
            or not (flags & 0x0008)
            or not (0 <= x < 20 and 0 <= y < 11)
            or int.from_bytes(battle_after[offset:offset + 2], "little") != officer_id
        ):
            raise AssertionError(f"0x0805CEEC/0x0804822C root mismatch: {officer_id} {flags:04X} {x},{y}")

    # 0x0804D222 and 0x0804D2EA: a player who loads another game leaves the battle at once.
    abort_fx = _new_fixture()
    abort_state = abort_fx.state
    abort_state.runtime_flags_02013500 |= 4
    before = bytes(abort_state.memory)
    with _instead(m, gba_battle_hcom_turn_order_loop_0804cd3c=lambda _state: 1):
        m.gba_battle_scene_outer_dispatch_0804d1d4(abort_state)
    _unchanged("0x0804D222 with the flag 4", before, abort_state)
    if (abort_state.gba_scene_word_02010bd2, abort_state.gba_scene_word_02010bd4) != (1, 8):
        raise AssertionError("0x0804D222 with the flag 4 does not lead back to the choice of a game")


def audit_battle_blocked_city_restore_080aa790_080414ec() -> None:
    direct_fx = _new_fixture()
    for flags, expected in ((0x0000, 0), (0x0100, 1), (0x0200, 1), (0x0300, 1), (0x0400, 0)):
        commands_module._gba_city_put(direct_fx.state, 7, 0x56, flags, 2)
        if commands_module._gba_city_blocked_080aa790(direct_fx.state, 7) != expected:
            raise AssertionError(f"0x080AA790 with the city flags 0x{flags:04X} is not {expected}")
    if commands_module._gba_city_blocked_080aa790(direct_fx.state, 0xFF) != 1:
        raise AssertionError("0x080AA790 of the city 0xFF is not 1")

    direct_state = direct_fx.state
    direct_battle = direct_fx.battle
    city_id = direct_battle.current_battle_city_id
    direct_battle.gba_current_city_work_raw = bytes([0xA5]) * 0x64
    saved_row = bytearray(((index * 37) + 7) & 0xFF for index in range(0x64))
    saved_row[0x0C] = 0x16
    saved_row[0x0D] = 4
    saved_row[0x0E] = 5
    saved_row[0x0F] = 6
    saved_row[0x10] = 1
    saved_row[0x11] = 0x77
    saved_row[0x12:0x14] = (0x00C0).to_bytes(2, "little")
    saved_row = bytes(saved_row)
    direct_state.write(0x0201A9A4 + 0x64 * city_id, saved_row)

    before = bytes(direct_state.memory)
    commands_module._gba_restore_city_work_080414ec(direct_state, city_id)
    if battle_records.city_work(direct_state) != saved_row:
        raise AssertionError(f"0x080414EC: {direct_battle.gba_current_city_work_raw.hex()}")
    changed = {at for at, pair in enumerate(zip(before, direct_state.memory)) if pair[0] != pair[1]}
    first = 0x0200F3EC - console_memory.EWRAM
    if not changed <= set(range(first, first + 0x64)):
        raise AssertionError("0x080414EC changed state outside the current-city work block")
    _refuses_a_short_block(direct_state, "gba_last_per_city_work_table_raw")

    for blocked_flags in (0x0100, 0x0200, 0x0300):
        fx = _new_fixture()
        battle = fx.battle
        state = fx.state
        city_id = battle.current_battle_city_id
        commands_module._gba_city_put(state, city_id, 0x56, blocked_flags, 2)
        state.runtime_flags_02013500 &= ~0x20
        heads = battle.gba_current_city_work_raw[:0x0C]
        current_before = bytes([0xA5]) * 0x64
        battle.gba_current_city_work_raw = current_before
        saved = bytearray(((index * 11) + blocked_flags // 0x100) & 0xFF for index in range(0x64))
        saved[:0x0C] = heads
        saved[0x0C] = 0x16
        saved[0x0D] = 3
        saved[0x0E] = 2
        saved[0x0F] = 1
        saved[0x10] = 1
        saved[0x11] = 0x66
        saved[0x12:0x14] = (0x0040).to_bytes(2, "little")
        saved = bytes(saved)
        state.write(0x0201A9A4 + 0x64 * city_id, saved)
        table_before = state.gba_last_per_city_work_table_raw
        route_before = battle.route_score_grid
        seq = _SeqRng((4, 2))
        _dealt(seq, battle_opening_module.enter_0804aa38, state)
        if (
            seq._index != 2
            or battle.gba_current_city_work_raw != saved
            or battle.gba_current_battle_work_raw[3:8] != bytes((4, 2, 0xFF, 0xFF, city_id))
            or battle_records.occupant_0803df98(state, fx.actor_unit.x, fx.actor_unit.y) != fx.actor.id
            or state.gba_last_per_city_work_table_raw != table_before
            or battle.route_score_grid != route_before
        ):
            raise AssertionError(
                f"0x0804AA38 with the city flags 0x{blocked_flags:04X}: {battle.gba_current_city_work_raw.hex()} "
                f"{battle.gba_current_battle_work_raw[:9].hex()} {seq._index}")

    # A battle that begins draws the weather before the wind (0x0804AAA8, 0x0804759E, 0x080475B8); a saved one draws nothing.
    ordinary = _new_fixture()
    commands_module._gba_city_put(ordinary.state, ordinary.battle.current_battle_city_id, 0x56, 0, 2)
    ordinary.state.runtime_flags_02013500 &= ~0x20
    ordinary_seq = _SeqRng((4, 2, 1))
    _dealt(ordinary_seq, battle_opening_module._weather_and_gate_0804aa94, ordinary.state, ordinary.battle.current_battle_city_id)
    _dealt(ordinary_seq, battle_opening_module.new_work_08047578, ordinary.state)
    if ordinary_seq._index != 3 or battle_records.city_work(ordinary.state)[0x0D] != 4 or battle_records.battle_work(ordinary.state)[3:5] != b"\2\1":
        raise AssertionError("0x0804AAA8 is not the weather and the wind in this order")

    resume = _new_fixture()
    commands_module._gba_city_put(resume.state, resume.battle.current_battle_city_id, 0x56, 0x0300, 2)
    resume.state.runtime_flags_02013500 |= 0x20
    commands_module._gba_battle_put_0200f450(resume.state, 0x1D6, b"\0\0")
    resume_before = bytes(resume.state.memory)
    battle_opening_module.enter_0804aa38(resume.state)
    changed = {row.split("+")[0] for row in _kept_changes(resume_before, bytes(resume.state.memory)).split()}
    first = 0x0200F450 - console_memory.EWRAM
    if changed - {"battle_work"} or resume.battle.gba_current_battle_work_raw[:0x1D6] != resume_before[first:first + 0x1D6]:
        raise AssertionError(f"0x0804AA38 with the flag 0x20 changed {changed}")


def audit_battle_init_active_writeback_080bb660_080bb7c8() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=2)
    state, someone = fx.state, fx.actor.id

    def picture_of(kind: int, mode: int, side: int, in_the_field: int, gate_0200fd20: int) -> int:
        _set_unit_mode(state, someone, mode)
        battle_records.put(state, someone, 0x1A, battle_records.half(state, someone, 0x1A) & ~7 | kind)
        _set_city_work_mode_flag(fx, in_the_field)
        fx.battle.battle_action_gate_0200fd20 = gate_0200fd20
        raw = bytearray(0x280)
        raw[0x18:0x1A] = someone.to_bytes(2, "little")
        battle_init_module._build_080ba194(state, raw, 0x10, side)
        return int.from_bytes(raw[0x12:0x14], "little")

    for given, wanted in (
        ((0, 3, 0, 1, 0), 0x0A80), ((0, 3, 1, 1, 0), 0x0E80), ((0, 0, 0, 0, 0), 0x1AB0), ((0, 0, 1, 0, 0), 0x1EB0),
        ((0, 0, 0, 1, 0), 0x1A80), ((0, 0, 0, 1, 1), 0x1AB0), ((5, 3, 0, 1, 0), 0x4AE0), ((5, 3, 1, 1, 0), 0x4EE0),
    ):
        if picture_of(*given) != wanted:
            raise AssertionError(f"0x080BA194 with {given} is not 0x{wanted:04X}")

    # 0x080BB040 -> 0x080BA2F4: a confused unit; the rows are 0x02 of its entry after the ROM ran.
    for mode, first in enumerate((0x1AA8, 0x1AA8, 0x3AA8, 0x0AA8, 0x0AA8, 0x2AA8)):
        for kind in range(6):
            picture_of(kind, mode, 0, 1, 0)
            raw = bytearray(0x280)
            raw[0x18:0x1A] = someone.to_bytes(2, "little")
            raw[0x1A] = 1
            fx.battle.battle_template_init_block = raw
            battle_init_module.status_080bb040(state, someone)
            shown = battle_init_module.pictures(state)[0x12:0x1C]
            if (int.from_bytes(shown[:2], "little"), shown[8]) != (first + 4 * kind, 0):
                raise AssertionError(f"0x080BB040 with kind {kind} and mode {mode} shows {shown.hex()}")

    def halves(first: int, count: int) -> tuple[int, ...]:
        raw = battle_init_module.pictures(state)
        return tuple(int.from_bytes(raw[at:at + 2], "little") for at in range(first, first + 2 * count, 2))

    # 0x080BB178 takes the first free entry.
    picture_of(0, 3, 0, 1, 0)
    raw = bytearray(0x280)
    raw[0x18], raw[0x1A] = 99, 1
    fx.battle.battle_template_init_block = raw
    battle_init_module.enter_picture_080bb178(state, someone)
    if halves(0x22, 4) != (0x0A80, 0, 0, someone) or battle_init_module.lit_080bb5f4(state, someone) != 0:
        raise AssertionError(f"0x080BB178 enters {halves(0x20, 8)}")

    # 0x080BB7C8: the light of each of the 22 entries in the nine bytes from +0x05 on.
    one_hot = (
        (0xC000, 0x0000, 0x0000, 0x000C, 0x0000), (0x3000, 0x0000, 0x0000, 0x0003, 0x0000), (0x0C00, 0x0000, 0x0000, 0xC000, 0x0000),
        (0x0300, 0x0000, 0x0000, 0x3000, 0x0000), (0x0000, 0x00C0, 0x0000, 0x0C00, 0x0000), (0x0000, 0x0030, 0x0000, 0x0300, 0x0000),
        (0x0000, 0x000C, 0x0000, 0x0000, 0x00C0), (0x0000, 0x0003, 0x0000, 0x0000, 0x0030), (0x0000, 0xC000, 0x0000, 0x0000, 0x000C),
        (0x0000, 0x3000, 0x0000, 0x0000, 0x0003), (0x0000, 0x0C00, 0x0000, 0x0000, 0xC000), (0x0000, 0x0300, 0x0000, 0x0000, 0x3000),
        (0x0000, 0x0000, 0x00C0, 0x0000, 0x0C00), (0x0000, 0x0000, 0x0030, 0x0000, 0x0300), (0x0000, 0x0000, 0x000C, 0x0000, 0x0000),
        (0x0000, 0x0000, 0x0003, 0x0000, 0x0000), (0x0000, 0x0000, 0xC000, 0x0000, 0x0000), (0x0000, 0x0000, 0x3000, 0x0000, 0x0000),
        (0x0000, 0x0000, 0x0C00, 0x0000, 0x0000), (0x0000, 0x0000, 0x0300, 0x0000, 0x0000), (0x0000, 0x0000, 0x0000, 0x00C0, 0x0000),
        (0x0000, 0x0000, 0x0000, 0x0030, 0x0000),
    )
    for entry, wanted in enumerate(one_hot):
        raw = bytearray(0x280)
        raw[0x1A + 0x10 * entry] = 1
        fx.battle.battle_template_init_block = raw
        battle_init_module.sum_lights_080bb7c8(state)
        if halves(4, 5) != wanted:
            raise AssertionError(f"0x080BB7C8 of entry {entry}: {halves(4, 5)}")
    raw = bytearray(0x280)
    raw[0x04:0x0E] = bytes.fromhex("a5a55a5a3412dcfeefbe")
    raw[0x1A:0x170:0x10] = bytes([1] * 22)
    fx.battle.battle_template_init_block = raw
    battle_init_module.sum_lights_080bb7c8(state)
    if halves(4, 5) != (0xFFA5, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF):
        raise AssertionError(f"0x080BB7C8 of all entries, the byte +0x04 stays: {halves(4, 5)}")
    _refuses_a_short_block(fx.battle, "battle_template_init_block")

    fx = _new_fixture(attacker_count=2, defender_count=2)
    state = fx.state
    first, second = (officer.id for officer, _unit in fx.attackers)
    _insert_unit_pictures(fx)
    lit = battle_init_module.lit_080bb5f4
    if battle_init_module.darken_080bb714(state, first) is not True or lit(state, first) != 0 or lit(state, second) != 1:
        raise AssertionError("0x080BB714 did not put out the light of the unit alone")
    # 0x080BA424: a confused (0x0800) or chained (0x2000) unit stays dark.
    for mark, wanted in ((0x0800, 0), (0x2000, 0), (0, 1)):
        battle_records.put(state, first, 0x1A, 0x0108 | mark)
        battle_init_module.light_080bb660(state, first)
        if lit(state, first) != wanted:
            raise AssertionError(f"0x080BB660 of a unit with the mark 0x{mark:04X}: {lit(state, first)}")
    # 0x080BAF1C writes the wanted number behind the last entry; somebody without an entry is found there and nothing happens.
    before = fx.battle.battle_template_init_block
    if battle_init_module.darken_080bb714(state, 0xFFFE) is not False or halves(0x178, 1) != (0xFFFE,):
        raise AssertionError("0x080BB714 found an entry for the number 0xFFFE")
    after = fx.battle.battle_template_init_block
    if after[:0x178] + after[0x17A:] != before[:0x178] + before[0x17A:]:
        raise AssertionError("0x080BB714 changed the picture of somebody else")

    _link_mode_rings(fx, {0: (first, second), 3: tuple(officer.id for officer, _unit in fx.defenders)})
    for officer, steps in ((first, 8), (second, 0)):
        battle_records.put(state, officer, 0x16, steps, 1)
        battle_init_module.darken_080bb714(state, officer)
    _set_mode_byte(state, 0)
    battle_loop_module._mode_lights_up_0804c818(state)
    if (lit(state, first), lit(state, second)) != (1, 0):
        raise AssertionError("0x0804C818 lights up the units that have steps left")
    battle_loop_module.unit_acts_08023354(state, first)
    if lit(state, first) != 0:
        raise AssertionError("0x080BB714 at the end of 0x08023354 did not put the light out")


def audit_battle_linked_root_delegated_and_human_force_0805be58_0805c5dc() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1)
    first = fx.attackers[0][0]
    second = fx.attackers[1][0]
    for officer, _unit in fx.attackers:
        officer.linked_root_officer_id = officer.id
        officer.battle_runtime_b16 = 8
    first.battle_runtime_mode_next_officer_id = second.id
    second.battle_runtime_mode_next_officer_id = -1

    def align_flags(officer: Any, value: int) -> None:
        battle_records.put(fx.state, officer.id, 0x1A, value)

    # 0x0805BE58(member, 0) must resolve member -> linked root and touch only
    # root runtime-B +0x1A.  This mirrors the Unicorn before/after probe.
    first_flags = 0x1250
    member_flags = 0x7777
    align_flags(first, first_flags)
    align_flags(second, member_flags)
    battle_records.put(fx.state, second.id, 0x10, first.id)
    table_before = fx.state.gba_officer_runtime_b_table_raw
    member_record_before = second.gba_runtime_b_raw_record
    battle_records.mark(fx.state, second.id, 0x10, False)
    if battle_records.root_0805a6b8(fx.state, second.id) != first.id:
        raise AssertionError("0x0805A6B8 did not resolve the linked root")
    if first.battle_runtime_flags1a != 0x1240 or battle_records.delegated_0805be20(fx.state, second.id):
        raise AssertionError(f"0x0805BE58 clear result mismatch: {first.battle_runtime_flags1a:04X}")
    if second.battle_runtime_flags1a != member_flags:
        raise AssertionError(f"0x0805BE58 modified member runtime-B instead of root: {second.battle_runtime_flags1a:04X}")
    if second.gba_runtime_b_raw_record != member_record_before:
        raise AssertionError("0x0805BE58 modified member runtime-B raw record")
    table_after = fx.state.gba_officer_runtime_b_table_raw
    changed = tuple(index for index, pair in enumerate(zip(table_before, table_after)) if pair[0] != pair[1])
    expected_changed = ((first.id - 1) * 0x1C + 0x1A,)
    if changed != expected_changed:
        raise AssertionError(f"0x0805BE58 runtime-B table diff mismatch: {changed} != {expected_changed}")
    battle_records.mark(fx.state, second.id, 0x10, True)
    if first.battle_runtime_flags1a != 0x1250 or not battle_records.delegated_0805be20(fx.state, second.id):
        raise AssertionError(f"0x0805BE58 set result mismatch: {first.battle_runtime_flags1a:04X}")

    battle_records.put(fx.state, second.id, 0x10, second.id)
    align_flags(first, 0x0118)
    align_flags(second, 0x0218)

    # 0x0805C5DC -> 0x080615D0: the byte 0x0201351D of the force that holds the officer, not the force whose turn it is.
    attacker_force = _force_of(fx.state, 0)
    for human in (0, 1):
        global_raw = bytearray(fx.state.gba_global_02013500_raw)
        global_raw[0x1D + attacker_force] = human
        fx.state.gba_global_02013500_raw = bytes(global_raw)
        if battle_records.human_0805c5dc(fx.state, first.id) != bool(human):
            raise AssertionError(f"0x0805C5DC did not read 0x0201351D+{attacker_force} = {human}")


def audit_battle_player_entry_selection_end_all_08040340_0804af68() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1)
    first, first_unit = fx.attackers[0]
    second, second_unit = fx.attackers[1]
    roots = ((first, first_unit), (second, second_unit))

    for officer, _unit in roots:
        officer.linked_root_officer_id = officer.id
    first.battle_runtime_mode_next_officer_id = second.id
    second.battle_runtime_mode_next_officer_id = -1
    _set_mode_byte(fx.state, 0)


    def align_runtime(officer: Any, *, readiness: int, flags: int) -> None:
        battle_records.put(fx.state, officer.id, 0x16, readiness, 1)
        battle_records.put(fx.state, officer.id, 0x1A, flags)

    # 0x08040340: 1 when no unit of the mode can act; one that is handed over counts for the argument 1 only.
    nobody = battle_loop_module.gba_battle_current_mode_no_eligible_08040340
    for first_steps, first_flags, second_steps, second_flags, answers in (
        (8, 0x0108, 9, 0x0108, (0, 0)), (8, 0x0118, 9, 0x0108, (0, 0)), (8, 0x0118, 9, 0x0118, (1, 0)), (0, 0x0108, 0, 0x0108, (1, 1)),
        (8, 0x0908, 9, 0x2108, (1, 1)), (8, 0x0100, 9, 0x0108, (0, 0)), (8, 0x0100, 9, 0x0100, (1, 1)),
    ):
        align_runtime(first, readiness=first_steps, flags=first_flags)
        align_runtime(second, readiness=second_steps, flags=second_flags)
        given = tuple(nobody(fx.state, 0, scan) for scan in (0, 1))
        if given != answers:
            raise AssertionError(f"0x08040340 with {first_steps}/{first_flags:04X} and {second_steps}/{second_flags:04X}: {given}")
    align_runtime(first, readiness=0, flags=0x0108)
    align_runtime(second, readiness=9, flags=0x0108)
    battle_records.put(fx.state, second.id, 0x10, first.id)
    if nobody(fx.state, 0, 1) != 1:
        raise AssertionError("0x08040340 reads the steps of the leader")
    battle_records.put(fx.state, second.id, 0x10, second.id)
    if nobody(fx.state, 2, 0) != 1:
        raise AssertionError("0x08040340 found a unit in an empty mode")

    # 0x0804C088: a unit of another mode, one without readiness and a delegated one are refused; a confused (0x0800) or chained
    # (0x2000) unit answers with a sentence of 0x081E4790 and has acted, one in the fire with one of 0x081E4794 and is chosen.
    fx.battle.current_selected_officer_id = 0xFFFF
    root_start = (first.id - 1) * 0x1C

    def choose(readiness: int, flags: int) -> tuple[int, tuple[int, ...], tuple[str, ...]]:
        align_runtime(first, readiness=readiness, flags=flags)
        fx.state.gba_month_lines_08062ea0 = ()
        before = fx.state.gba_officer_runtime_b_table_raw
        with rng.follow(fx.state):
            answer = battle_player_module._activate_0804c088(fx.state, first.id)
        after = fx.state.gba_officer_runtime_b_table_raw
        return answer, tuple(index - root_start for index, pair in enumerate(zip(before, after)) if pair[0] != pair[1]), fx.state.gba_month_lines_08062ea0

    for readiness, flags, answer, changed, lines in (
        (8, 0x0208, 0, (), ()), (0, 0x0108, 0, (), ()), (8, 0x0118, 0, (), ('そのユニットは委任中です',)),
        (8, 0x0908, 0, (0x16, 0x1A), ('ええい、落ち着け！\n駄目だ、収拾がつかぬ', 'ちっ、兵が混乱して\n動きがとれぬわ')),
        (8, 0x2108, 0, (0x16, 0x1A), ('船が動かぬ…\n図られたか', 'むう…\n鎖で動きがとれぬ')),
    ):
        given = choose(readiness, flags)
        if given[:2] != (answer, changed) or len(given[2]) != bool(lines) or any(text.split('：')[-1] not in lines for text in given[2]):
            raise AssertionError(f"0x0804C088 with {readiness}/{flags:04X}: {given}")
        if fx.battle.current_selected_officer_id != 0xFFFF:
            raise AssertionError(f"0x0804C088 with {readiness}/{flags:04X} chose the unit")
    battle_records.burn_0803e968(fx.state, first_unit.x, first_unit.y, True)
    for flags, lines in (
        (0x0128, ('火の回りが早い\nなんとかせねば', 'このままでは皆\n焼け死んでしまうぞ')), (0x0108, ('兵士が動揺して\nおりますぞ、なんとか\nせねばなりますまい',)),
    ):
        fx.battle.current_selected_officer_id = 0xFFFF
        given = choose(8, flags)
        if given[:2] != (1, ()) or len(given[2]) != 1 or given[2][0].split('：')[-1] not in lines or fx.battle.current_selected_officer_id != first.id:
            raise AssertionError(f"0x0804C088 in the fire with {flags:04X}: {given}")
    battle_records.burn_0803e968(fx.state, first_unit.x, first_unit.y, False)

    # 0x0804AF68: a no changes nothing; a yes takes the readiness and the light of every unit that is not delegated.
    align_runtime(first, readiness=8, flags=0x0108)
    align_runtime(second, readiness=9, flags=0x0118)
    _insert_unit_pictures(fx)
    init_before = fx.battle.battle_template_init_block
    runtime_before = fx.state.gba_officer_runtime_b_table_raw
    with commands_module.gba_player_console(lambda question: 0):
        refused = battle_player_module.end_turn_0804af68(fx.state)
    if refused != 0 or fx.battle.battle_template_init_block != init_before or fx.state.gba_officer_runtime_b_table_raw != runtime_before:
        raise AssertionError("0x0804AF68 changed the battle after a no")
    with commands_module.gba_player_console(lambda question: 1):
        ended = battle_player_module.end_turn_0804af68(fx.state)
    if ended != 1 or battle_records.byte(fx.state, first.id, 0x16) != 0 or battle_records.byte(fx.state, second.id, 0x16) != 9:
        raise AssertionError("0x0804AF68 left the readiness")
    active_by_id = {
        officer.id: battle_init_module.lit_080bb5f4(fx.state, officer.id)
        for officer in (first, second)
    }
    if active_by_id != {first.id: 0, second.id: 1}:
        raise AssertionError(f"0x0804AF68 lights {active_by_id}")
    changed = tuple(index for index, pair in enumerate(zip(runtime_before, fx.state.gba_officer_runtime_b_table_raw)) if pair[0] != pair[1])
    if changed != (root_start + 0x16,):
        raise AssertionError(f"0x0804AF68 changed {changed} of runtime-B")


def audit_battle_selected_unit_overlay_0804bc0c_0804bbf0() -> None:
    """The marks of the chosen unit; ``0x0804BD8C`` around them runs beside the ROM in ``battle_rom_cases_audit``."""
    fx = _new_fixture(attacker_count=2, defender_count=1)
    fx.battle.current_selected_officer_id = fx.actor.id
    fx.battle.selected_unit_overlay_latch_0200fb0c = 1
    fx.battle.selected_unit_overlay_latch_0200fb0e = 1
    battle_loop_module.gba_battle_clear_selected_unit_overlay_0804bc0c(fx.battle)
    if (fx.battle.selected_unit_overlay_latch_0200fb0c, fx.battle.selected_unit_overlay_latch_0200fb0e) != (0, 0):
        raise AssertionError("0x0804BC0C left a mark")
    # A mode-zero call with cleared latches restores only the presenter
    # latches.  It must leave route work and RNG untouched.
    fx.battle.route_score_grid = tuple([0x1234] * GBA_BATTLE_CELL_COUNT)
    seed = rng.get_seed32()
    battle_loop_module.gba_battle_rebuild_selected_unit_overlay_0804bbf0(fx.state, 0)
    if (
        rng.get_seed32() != seed
        or fx.battle.route_score_grid != tuple([0x1234] * GBA_BATTLE_CELL_COUNT)
        or (fx.battle.selected_unit_overlay_latch_0200fb0c, fx.battle.selected_unit_overlay_latch_0200fb0e) != (1, 1)
    ):
        raise AssertionError("0x0804BBF0(0) worked the ways out")


def audit_battle_selected_overlay_builder_0803c514_0803c5cc() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1)
    _set_mode_byte(fx.state, 0)
    fx.battle.selected_unit_overlay_latch_0200fb0c = 0
    fx.battle.selected_unit_overlay_latch_0200fb0e = 0
    fx.battle.current_selected_officer_id = fx.actor.id
    for officer, _unit in fx.attackers:
        officer.linked_root_officer_id = officer.id
        officer.battle_runtime_b16 = 8
    before_seed = rng.get_seed32()
    battle_loop_module.gba_battle_rebuild_selected_unit_overlay_0804bbf0(fx.state, 1)
    target_index = gba_battle_cell_index(fx.target_unit.x, fx.target_unit.y)
    friendly_unit = fx.attackers[1][1]
    friendly_index = gba_battle_cell_index(friendly_unit.x, friendly_unit.y)
    selected_index = gba_battle_cell_index(fx.actor_unit.x, fx.actor_unit.y)
    if (
        rng.get_seed32() != before_seed
        or (fx.battle.selected_unit_overlay_latch_0200fb0c, fx.battle.selected_unit_overlay_latch_0200fb0e) != (1, 1)
        or battle_move_module.walk_word(fx.state, battle_move_module.PACE) != 12
        or not any(battle_loop_module.enemy_orders_0802c658(fx.state, fx.actor.id, fx.target.id))
        or target_index not in battle_player_module._order_cells(fx.state)
        or fx.battle.route_score_grid[friendly_index] != 0xFFFE
        or fx.battle.route_score_grid[selected_index] != 0
    ):
        raise AssertionError("0x0803C514/0x0803C5CC: the cells of the units around the chosen one")

    # The step over a wall 0x0802FFD0 leads to a cell whose way is 0xFFFE.
    special = _new_fixture(attacker_count=2, defender_count=1)
    city_work = bytearray(special.battle.gba_current_city_work_raw)
    city_work[0x0C], city_work[0x10] = 0x16, 1  # 0x0803EFBC: a map class 0x16..0x1C in front of the walls
    special.battle.gba_current_city_work_raw = bytes(city_work)
    special.battle.selected_unit_overlay_latch_0200fb0c = 0
    special.battle.selected_unit_overlay_latch_0200fb0e = 0
    special.battle.current_selected_officer_id = special.actor.id
    special.actor.linked_root_officer_id = special.actor.id
    special.actor.battle_runtime_b16 = 8
    special.actor.battle_runtime_flags1a = special.actor.battle_runtime_flags1a & ~7 | 5
    # 0x0802FFD0: from the top of the wall (layer 5) down to the foot (1), both cells beside a wall cell 0x0D.
    here = special.actor_unit.x, special.actor_unit.y
    direct_xy = next(
        far for near in _neighbor_cells(special.battle, *here) for far in _neighbor_cells(special.battle, *near)
        if far != here and here not in _neighbor_cells(special.battle, *far)
    )
    for cell in _neighbor_cells(special.battle, *direct_xy):
        _set_low_tag(special.battle, *cell, 0x0D)
    _set_low_tag(special.battle, *direct_xy, 1)
    _set_high_metric(special.battle, *here, 5)
    _set_high_metric(special.battle, *direct_xy, 1)
    second_before_seed = rng.get_seed32()
    battle_loop_module.gba_battle_rebuild_selected_unit_overlay_0804bbf0(special.state, 1)
    direct_index = gba_battle_cell_index(*direct_xy)
    if (
        direct_index not in battle_player_module._order_cells(special.state)
        or special.battle.route_score_grid[direct_index] != 0xFFFE
        or rng.get_seed32() != second_before_seed
    ):
        raise AssertionError(f"0x0802FFD0: no step over the wall to {direct_xy}")


def audit_battle_route_next_direction_0802fc28_0802ff9c() -> None:
    fx = _new_fixture()
    here = fx.actor_unit.x, fx.actor_unit.y
    low = fx.battle.terrain_low_layer
    occupied, free = [cell for way in range(1, 7) if (cell := gba_battle_project_neighbor(low, *here, way))][:2]
    _place_unit(fx.state, fx.target, *occupied, troops=5000, unit_type=0)
    grid = [0xFFFE] * GBA_BATTLE_CELL_COUNT
    grid[gba_battle_cell_index(*here)] = 5
    grid[gba_battle_cell_index(*occupied)] = grid[gba_battle_cell_index(*free)] = 4
    fx.battle.route_score_grid = tuple(grid)
    seed = rng.get_seed32()
    chosen = battle_move_module.next_step_0802fc28(fx.state, fx.actor.id, *here)
    if gba_battle_project_neighbor(low, *here, chosen) != free or rng.get_seed32() != _rng_seed_after_calls(seed, 20):
        raise AssertionError(f"0x0802FC28 score/cost/occupancy tie mismatch: {chosen}")

    grid[gba_battle_cell_index(*here)] = 0
    fx.battle.route_score_grid = tuple(grid)
    seed = rng.get_seed32()
    at_origin = battle_move_module.next_step_0802fc28(fx.state, fx.actor.id, *here)
    if at_origin != 0xFF or rng.get_seed32() != seed:
        raise AssertionError(f"0x0802FC28 score-zero early return mismatch: {at_origin}")


def audit_battle_auto_route_build_consume_08030f44_08030218() -> None:
    fx = _new_fixture()
    _place_unit(fx.state, fx.target, 15, 8, troops=5000, unit_type=1)
    low = fx.battle.terrain_low_layer
    target_xy = next(
        cell for way in range(1, 7) if (cell := gba_battle_project_neighbor(low, fx.actor_unit.x, fx.actor_unit.y, way))
        and battle_records.occupant_0803df98(fx.state, *cell) == 0xFFFF)
    fx.state.write(0x0200F3C4, b"\xa5" * 20)  # the steps back 0x0802F9A4 belong to the walk of a player
    before_seed = rng.get_seed32()
    built = battle_move_module.build_route_0802e7e4(  # as 0x08030F44 calls it
        fx.state, fx.actor.id, *target_xy, 1, battle_records.readiness_0805b044(fx.state, fx.actor.id))
    after_build_seed = rng.get_seed32()
    moved = battle_move_module.walk_08030218(fx.state, fx.actor.id)
    if (
        built != 1
        or fx.battle.route_score_grid[gba_battle_cell_index(*target_xy)] != 0
        or after_build_seed != before_seed
        or moved != 1
        or (fx.actor_unit.x, fx.actor_unit.y) != target_xy
        or rng.get_seed32() != _rng_seed_after_calls(after_build_seed, 60)
        or fx.state.read(0x0200F3C4, 20) != b"\xa5" * 20
        or fx.actor.battle_runtime_b16 != 0
        or not fx.actor.battle_runtime_flags1a & 0x80
    ):
        raise AssertionError(f"0x08030F44 -> 0x08030218 route ownership/RNG mismatch: {built} / {moved}")

    occupied_fx = _new_fixture()
    _place_unit(occupied_fx.state, occupied_fx.target, 15, 8, troops=5000, unit_type=1)
    _moved, entered = _entered(battle_loop_module.walks_08030f44, occupied_fx.state, occupied_fx.actor.id, 15, 8)
    if 0x0802E7E4 not in entered or battle_records.pass_0803efbc(occupied_fx.state):
        raise AssertionError(f"0x08030F44 towards an enemy without a wall between them (0x0805CC10) builds the way: {[hex(at) for at in entered]}")

    fx = _new_fixture()
    _place_unit(fx.state, fx.actor, 2, 5, troops=700, unit_type=6)
    second = next(cell for way in range(1, 7) if (cell := gba_battle_project_neighbor(fx.battle.terrain_low_layer, 2, 5, way)))
    _set_occupancy_officer_cells(fx.battle, fx.actor.id, ((2, 5), second))
    seed = rng.get_seed32()
    moved, entered = _entered(battle_loop_module.walks_08030f44, fx.state, fx.actor.id, *second)
    if moved != 0 or rng.get_seed32() != seed or 0x0802E7E4 in entered or 0x08030218 in entered:
        raise AssertionError(f"0x08030F44 to the second cell of the unit itself goes nowhere: {moved} {[hex(at) for at in entered]}")


def _open_field() -> BattleFixture:
    """A field of plains: the chosen unit (side 0, whose turn it is) at (9, 5), an enemy at (15, 8), nobody else."""
    fx = _new_fixture()
    _set_mode_byte(fx.state, 0)
    fx.battle.terrain_low_layer = bytes([0x01]) * GBA_BATTLE_CELL_COUNT
    _clear_occupancy_grid(fx.battle)
    _place_unit(fx.state, fx.actor, 9, 5, troops=2000, unit_type=0)
    _place_unit(fx.state, fx.target, 15, 8, troops=2000, unit_type=0)
    return fx


def audit_battle_route_score_terrain_gate_0802e420() -> None:
    fx = _open_field()
    state, chosen, move = fx.state, fx.actor.id, battle_move_module
    fx.battle.terrain_low_layer = bytes([0x05]) + fx.battle.terrain_low_layer[1:]
    for engine, horsemen, pace, price in ((0, 0, 8, 5), (0, 1, 8, move.NO_WAY), (1, 0, 8, move.NO_WAY), (0, 0, 4, move.NO_WAY)):
        move.put_walk_words(state, move.ENGINE, engine, 1, 1, pace, horsemen, 0, 0, 0)
        found = move.price_0802e420(state, chosen, 0, 0)
        if found != price:
            raise AssertionError(f"0x0802E420 on the ground 5 with engine {engine}, horsemen {horsemen}, pace {pace}: 0x{found:X}, not 0x{price:X}")


def audit_battle_route_siege_step_0802e19c_0802e7e4() -> None:
    fx = _open_field()
    state, chosen, move = fx.state, fx.actor.id, battle_move_module
    for engine in (0, 1):  # the second cell of the engine, direction 6, is beside the map: it is the first one then
        move.put_walk_words(state, move.ENGINE, engine, 1, 1, 8, 0, 0, 0, 0)
        if move.way_step_0802e250(state, 0, 0, 3) != (1, 0):
            raise AssertionError(f"0x0802E250 with engine {engine} does not come to (1, 0)")
    if move.second_price_0802e6d0(state, chosen, 0, 0) != 3:
        raise AssertionError("0x0802E6D0 takes the cell itself where the map ends")
    _set_low_tag(fx.battle, 0, 1, 0x0C)
    if move.engine_step_0802e19c(state, 0, 0, 4) is not None:
        raise AssertionError("0x0802E19C went onto a raised bridge")
    _set_low_tag(fx.battle, 11, 6, 0x0C)  # the second cell of an engine on (12, 5) would come there
    if battle_records.second_cell(state, 12, 5)[:2] != (11, 4) or move.engine_step_0802e19c(state, 12, 5, 4) != (12, 6):
        raise AssertionError("0x0802E19C: an engine on (12, 5) goes down to (12, 6)")
    _set_low_tag(fx.battle, 11, 5, 0x0C)
    if move.engine_step_0802e19c(state, 12, 5, 4) is not None:
        raise AssertionError("0x0802E19C: the second cell of the engine stands before a raised bridge")
    # From an aim the grid of an engine begins on the cell of 0x0803F7F0 in direction 3, not on the aim.
    fx = _open_field()
    _place_unit(fx.state, fx.actor, 3, 8, troops=2000, unit_type=5)
    begin = battle_records.look_0803f7f0(fx.state, 10, 6, 3)[:2]
    met = move.build_route_0802e7e4(fx.state, fx.actor.id, 10, 6, 1, 6)
    grid = fx.battle.route_score_grid
    if met != 1 or begin == (10, 6) or grid[gba_battle_cell_index(*begin)] != 0 or grid[gba_battle_cell_index(10, 6)] == 0:
        raise AssertionError(f"0x0802E7E4 for a siege engine begins at {begin}: {met}")


def audit_battle_route_mode1_seed_contact_0802e7e4() -> None:
    fx = _open_field()
    state, chosen, move = fx.state, fx.actor.id, battle_move_module

    def built(x: int, y: int, mode: int, budget: int) -> tuple[int, ...]:
        """The answer, and the mark of an enemy on the aim with the last such aim."""
        return (move.build_route_0802e7e4(state, chosen, x, y, mode, budget),
                *(move.walk_word(state, word) for word in (move.ENEMY_AT_THE_AIM, move.AIM_X, move.AIM_Y)))

    move.put_walk_words(state, move.SIDE, 0)
    if built(15, 8, 1, 6) != (1, 1, 15, 8):
        raise AssertionError("0x0802E7E4 must write 0x0200F202 and 0x0200F206/0x0200F208 for an enemy on the aim")
    if built(3, 3, 1, 6) != (1, 0, 15, 8):
        raise AssertionError("0x0802E7E4 towards a free cell clears 0x0200F202 and keeps 0x0200F206/0x0200F208")
    grid = state.battle.route_score_grid
    if move.walk_word(state, move.SPENT) != min(grid[gba_battle_cell_index(*cell)] for cell in _neighbor_cells(fx.battle, 9, 5)):
        raise AssertionError("0x0200F204 keeps the price of the cell from which the unit was met")
    move.put_walk_words(state, move.SIDE, 1)
    if built(15, 8, 1, 6) != (1, 0, 15, 8) or move.walk_word(state, move.SIDE) != 0:
        raise AssertionError("0x0802E8BC compares with the side of the unit that walked before; 0x0802E948 writes the new one afterwards")

    # The cells reached stand in the order of their price; what a longer way has left behind them stays.
    old = [0xA000 + index for index in range(241)]
    move.put_walk_words(state, move.REACHED, *old)
    if built(9, 5, 2, 7)[0] != 1:
        raise AssertionError("0x0802E9DA answers 1 when the budget is spent")
    grid = state.battle.route_score_grid
    reached = sorted(price for price in grid if price < 0xFFF0)
    words = [move.walk_word(state, move.REACHED + 2 * index) for index in range(241)]
    if [grid[cell] for cell in words[:len(reached)]] != reached or words[len(reached):] != old[len(reached):] or len(reached) < 7:
        raise AssertionError(f"0x0200F20A after a way of the unit itself: {words}")

    # An enemy with a morale up to 30 does not make the cells around him dearer, and does not end a way.
    for morale, from_the_aim, itself, counted in ((0x1E, 3, 3, 0), (0x1F, 5, move.WAY_ENDS, 1)):
        battle_records.put(state, fx.target.id, 0x15, morale, 1)
        beside = _neighbor_cells(fx.battle, 15, 8)[0]
        move.put_walk_words(state, move.ENGINE, 0, 1, 1, 8, 0, 0, 0, 0)
        if move.price_0802e420(state, chosen, *beside) != from_the_aim:
            raise AssertionError(f"0x0802E420 beside an enemy with the morale {morale}, from the aim")
        move.put_walk_words(state, move.FROM_THE_AIM, 0)
        if move.price_0802e420(state, chosen, *beside) != itself or move.way_ends_0802e2e4(state, *beside) != bool(counted):
            raise AssertionError(f"0x0802E420 / 0x0802E2E4 beside an enemy with the morale {morale}, the way of the unit itself")
        if (len(battle_records.enemies_beside_0804d6bc(state, *beside)), len(battle_records.around_0804d368(state, *beside, 1, False, False))) != (counted, 1):
            raise AssertionError(f"0x0804D6BC / 0x0804D368 beside an enemy with the morale {morale}")

    siege_fx = _new_fixture(castle=True)  # 0x0803F000: only a map with a gate
    wall = bytearray([0x01] * GBA_BATTLE_CELL_COUNT)
    wall[9 + 5 * 20] = 0x0C
    before_wall = bytes(wall)
    siege_fx.battle.terrain_low_layer = before_wall
    siege_id = siege_fx.actor.id
    _place_unit(siege_fx.state, siege_fx.actor, 9, 6, troops=2000, unit_type=5)
    if battle_move_module.stands_before_bridge_0802ee18(siege_fx.state, siege_id):
        raise AssertionError("0x0802EE18 must skip 0x0C clear when 0x0805BB6C(selected)!=0")
    battle_move_module.end_walk(siege_fx.state, siege_id)
    if siege_fx.battle.terrain_low_layer != before_wall:
        raise AssertionError("the end of a walk let a bridge down for a siege engine")
    inf_fx = _new_fixture(castle=True)
    inf_low = bytearray([0x01] * GBA_BATTLE_CELL_COUNT)
    inf_low[7 + 4 * 20] = 0x0C
    inf_low[7 + 5 * 20] = 0x01
    inf_fx.battle.terrain_low_layer = bytes(inf_low)
    _place_unit(inf_fx.state, inf_fx.actor, 7, 5, troops=2000, unit_type=0)
    battle_move_module.end_walk(inf_fx.state, inf_fx.actor.id)
    after_low = inf_fx.battle.terrain_low_layer
    if (
        after_low[7 + 4 * 20] != 0x0F
        or after_low[7 + 5 * 20] != 0x01
    ):
        raise AssertionError(
            f"0x0802EE9C must start at (x, y-1) and leave the unit cell: "
            f"wall={after_low[7 + 4 * 20]:02X} foot={after_low[7 + 5 * 20]:02X}"
        )
    scan_fx = _new_fixture()
    scan_low = bytearray([0x01] * GBA_BATTLE_CELL_COUNT)
    scan_low[7 + 4 * 20] = 0x0C
    scan_low[7 + 5 * 20] = 0x01
    scan_fx.battle.terrain_low_layer = bytes(scan_low)
    scan_high = bytearray(scan_fx.battle.terrain_high_layer)
    scan_high[7 + 4 * 20] = 4  # the bridges of the castles have the heights 0, 3, 4 and 5
    scan_fx.battle.terrain_high_layer = bytes(scan_high)
    battle_init_module.show_map(scan_fx.state, 1)
    redraws: list[tuple[int, int]] = []
    draw_cell = battle_init_module.draw_cell_08035e50

    def _capture_35e50(state: Any, x: int, y: int) -> None:
        redraws.append((x, y))
        draw_cell(state, x, y)

    battle_init_module.draw_cell_08035e50 = _capture_35e50
    try:
        battle_move_module._lower_row_08040e20(scan_fx.state, 7, 4, True)
    finally:
        battle_init_module.draw_cell_08035e50 = draw_cell
    after_scan = scan_fx.battle.terrain_low_layer
    if (
        after_scan[7 + 4 * 20] != 0x0F
        or after_scan[7 + 5 * 20] != 0x01
        or not redraws
        or redraws[-1] != (7, 5)
        or (7, 4) not in redraws
    ):
        raise AssertionError(
            "0x08040E20 dir4 0x0803F7F0 must leave the non-0x0C neighbor for the final "
            f"0x08035E50: redraws={redraws} wall={after_scan[7 + 4 * 20]:02X} "
            f"foot={after_scan[7 + 5 * 20]:02X}"
        )
    chain_fx = _new_fixture(castle=True)  # 0x0805C6DA: only a map with a gate
    chain_low = bytearray([0x01] * GBA_BATTLE_CELL_COUNT)
    chain_low[7 + 4 * 20] = 0x0F
    chain_low[7 + 5 * 20] = 0x0F
    chain_fx.battle.terrain_low_layer = bytes(chain_low)
    _clear_occupancy_grid(chain_fx.battle)
    _set_occupancy_officer_cells(chain_fx.battle, chain_fx.target.id, ((7, 5),))
    if battle_move_module.bridge_free_0802f06c(chain_fx.state, 7, 4):
        raise AssertionError("0x0802F06C must reject when a dir-4 0x0F cell is occupied")
    _clear_occupancy_grid(chain_fx.battle)
    if not battle_move_module.bridge_free_0802f06c(chain_fx.state, 7, 4):
        raise AssertionError("0x0802F06C empty 0x0F chain must pass")
    _set_occupancy_officer_cells(chain_fx.battle, chain_fx.target.id, ((7, 4),))
    if battle_move_module.bridge_free_0802f06c(chain_fx.state, 7, 5):
        raise AssertionError("0x0802F06C must reject when the 0x0F dir-1 chain is occupied")
    _clear_occupancy_grid(chain_fx.battle)
    _place_unit(chain_fx.state, chain_fx.actor, 5, 4, troops=2000, unit_type=0)
    battle_move_module.end_walk(chain_fx.state, chain_fx.actor.id)
    if chain_fx.battle.terrain_low_layer != bytes(chain_low):
        raise AssertionError("the end of a walk raised a bridge, 0x0802EF64 belongs to the single step")
    foot_low = bytearray([0x01] * GBA_BATTLE_CELL_COUNT)
    foot_low[7 + 4 * 20] = 0x0F
    chain_fx.battle.terrain_low_layer = bytes(foot_low)
    _set_occupancy_officer_cells(chain_fx.battle, chain_fx.actor.id, ((7, 5),))
    battle_records.put(chain_fx.state, chain_fx.actor.id, 0x0A, 7, 1)
    battle_records.put(chain_fx.state, chain_fx.actor.id, 0x0B, 5, 1)
    battle_move_module.leave_bridge_0802f318(chain_fx.state, 7, 5, 6, 5)
    if chain_fx.battle.terrain_low_layer != bytes(foot_low):
        raise AssertionError("0x0802F318 must reject while the mover still occupies the wall-foot cell")
    _clear_occupancy_grid(chain_fx.battle)
    init_raw = battle_init_module.pictures(chain_fx.state)
    for at, value in ((battle_init_module.MAP_SHOWN, 1), (battle_init_module.MAP_MOVES, 1), (battle_init_module.MAP_FREE, 1), (battle_init_module.MAP_Y, 2)):
        init_raw[at:at + 2] = value.to_bytes(2, "little")
    chain_fx.state.battle.battle_template_init_block = init_raw
    battle_move_module.leave_bridge_0802f318(chain_fx.state, 7, 5, 6, 5)
    if chain_fx.battle.terrain_low_layer[7 + 4 * 20] != 0x0C:
        raise AssertionError("0x0802F318 must rewrite on a single empty-foot step whose upper cell is 0x0F")
    if battle_init_module.pictures(chain_fx.state)[battle_init_module.MAP_Y] != 2:
        raise AssertionError("0x080BDEBC did not hold the map while 0x0802F1A4 draws the bridge")

    paint_fx = _new_fixture()
    _insert_unit_pictures(paint_fx)
    high = bytearray(paint_fx.battle.terrain_high_layer)
    high[7 + 4 * 20] = 3
    high[7 + 5 * 20] = 2
    paint_fx.battle.terrain_high_layer = bytes(high)
    battle_records.put_city(paint_fx.state, 0x0C, bytes((17,)))
    _set_city_work_mode_flag(paint_fx, 0)
    empty_grid = bytes(battle_init_module.TILE_MAP_SIZE)
    paint_fx.state.gba_tile_map_02039bc0_raw = empty_grid
    ox, oy = battle_init_module.screen_cell_08036444(7, 4)
    battle_init_module.draw_bridge_08034f94(paint_fx.state, 7, 4)
    grid = paint_fx.state.gba_tile_map_02039bc0_raw
    paint_off = battle_init_module.tile_08034ddc(0, ox + 1, oy + 2)
    if (
        int.from_bytes(grid[paint_off:paint_off + 2], "little") != 0x465D
        or (ox + 1, oy + 2) != (15, 11)
        or paint_fx.battle.battle_template_init_block[0x204:0x20C]
        != bytes.fromhex("5a4659465c465b46")
    ):
        raise AssertionError("0x08034F94 hi==3 side1 paint mismatch")
    battle_init_module._take_tiles_08034e98(paint_fx.state, 7, 5)
    if battle_init_module.pictures(paint_fx.state)[0x206:0x208] != (0x465D).to_bytes(2, "little"):
        raise AssertionError("0x08034E98 of (7, 5) does not see the tile 0x08034F94 put there from (7, 4)")
    # 0x08034F94 in the ROM: height, map and row of the bridge, the two tiles there; the four tiles of the picture and the one below it.
    for height, castle, y, left, right, wanted, below in (
            (3, 0, 4, 0x4101, 0x4102, (0x465A, 0x4659, 0x465C, 0x465B), 0x465D),
            (3, 0, 4, 0x4236, 0x4102, (0x4660, 0x4659, 0x4661, 0x465F), 0),
            (3, 0, 4, 0x4101, 0x0236, (0x4660, 0x4659, 0x4661, 0x465F), 0),
            (3, 0, 10, 0x4101, 0x4102, (0x465A, 0x4659, 0x465C, 0x465B), 0),
            (4, 0, 4, 0x4101, 0x4102, (0x465A, 0x4659, 0x465A, 0x4659), 0),
            (5, 0, 4, 0x4101, 0x4102, (0x4658, 0x4657, 0x465A, 0x4659), 0),
            (5, 0, 4, 0x423F, 0x4102, (0x423F, 0x4102, 0x4658, 0x4657), 0),
            (5, 0, 4, 0x4101, 0x423F, (0x4658, 0x465E, 0x465A, 0x4659), 0),
            (0, 0, 4, 0x4101, 0x4102, (0x2622, 0x259B, 0xFFFF, 0xFC53), 0),
            (3, 2, 4, 0x4101, 0x4102, (0x4259, 0x425A, 0x425B, 0x425C), 0x425D),
            (3, 2, 4, 0x4236, 0x4102, (0x4259, 0x4260, 0x425F, 0x4261), 0),
            (3, 2, 4, 0x4101, 0x0236, (0x4259, 0x4260, 0x425F, 0x4261), 0),
            (3, 2, 10, 0x4101, 0x4102, (0x4259, 0x425A, 0x425B, 0x425C), 0),
            (4, 2, 4, 0x4101, 0x4102, (0x4259, 0x425A, 0x4259, 0x425A), 0),
            (5, 2, 4, 0x4101, 0x4102, (0x4257, 0x4258, 0x4259, 0x425A), 0),
            (5, 2, 4, 0x423F, 0x4102, (0x425E, 0x4258, 0x4259, 0x425A), 0),
            (5, 2, 4, 0x4101, 0x423F, (0x4101, 0x423F, 0x4257, 0x4258), 0),
            (0, 2, 4, 0x4101, 0x4102, (0x259B, 0x2222, 0xFC53, 0xFFFF), 0)):
        bridge_fx = _new_fixture()
        _insert_unit_pictures(bridge_fx)
        battle_records.put_city(bridge_fx.state, 0x0C, bytes((castle,)))
        battle_records.put_city(bridge_fx.state, 0x10, bytes(1))
        layer, tiles = bytearray(bridge_fx.battle.terrain_high_layer), bytearray(empty_grid)
        layer[7 + 20 * y] = height
        bridge_fx.battle.terrain_high_layer = bytes(layer)
        at = battle_init_module.tile_08034ddc(0, *battle_init_module.screen_cell_08036444(7, y))
        tiles[at:at + 4] = left.to_bytes(2, "little") + right.to_bytes(2, "little")
        bridge_fx.state.gba_tile_map_02039bc0_raw = tiles
        battle_init_module.draw_bridge_08034f94(bridge_fx.state, 7, y)
        if below:
            under = at + 2 * 80 + 2 * battle_records.mirrored_0803f050(bridge_fx.state)
            tiles[under:under + 2] = below.to_bytes(2, "little")
        drawn = bridge_fx.battle.battle_template_init_block[0x204:0x20C]
        if drawn != b"".join(tile.to_bytes(2, "little") for tile in wanted) or bridge_fx.state.gba_tile_map_02039bc0_raw != bytes(tiles):
            raise AssertionError(f"0x08034F94 height {height} map {castle} row {y}: {drawn.hex()}")
    occ_low = bytearray(paint_fx.battle.terrain_low_layer)
    occ_low[7 + 4 * 20] = 0x0F
    paint_fx.battle.terrain_low_layer = bytes(occ_low)
    occ_work = bytearray(paint_fx.battle.gba_current_battle_work_raw)
    occ_off = battle_init_module.GBA_BATTLE_CURRENT_WORK_OCCUPANCY_OFFSET + 2 * (7 + 20 * 4)
    occ_work[occ_off:occ_off + 2] = paint_fx.actor.id.to_bytes(2, "little")
    paint_fx.battle.gba_current_battle_work_raw = bytes(occ_work)
    for at, value in ((0x0A, 7), (0x0B, 4)):
        battle_records.put(paint_fx.state, paint_fx.actor.id, at, value, 1)
    battle_records.put(paint_fx.state, paint_fx.actor.id, 0x1A, 0x0418)

    def picture() -> tuple[int, int]:
        """The picture and the mirror of the unit's entry."""
        raw = battle_init_module.pictures(paint_fx.state)
        entry = battle_init_module._entry_080baf1c(raw, paint_fx.actor.id)
        return int.from_bytes(raw[entry + 2:entry + 4], "little"), int.from_bytes(raw[entry + 4:entry + 8], "little")

    def plain_picture() -> None:
        raw = battle_init_module.pictures(paint_fx.state)
        entry = battle_init_module._entry_080baf1c(raw, paint_fx.actor.id)
        raw[entry + 2:entry + 8] = (0x0A80).to_bytes(6, "little")
        paint_fx.state.battle.battle_template_init_block = raw

    plain_picture()
    battle_init_module.show_map(paint_fx.state, 1)
    battle_init_module.draw_cell_08035e50(paint_fx.state, 7, 4)
    if picture() != (0x0AA8, 0x10000000):
        raise AssertionError(f"0x080BA394: the picture of a unit on a bridge is {picture()}")
    plain_picture()
    occ_work = bytearray(paint_fx.battle.gba_current_battle_work_raw)
    occ_work[occ_off:occ_off + 2] = (0xFFFF).to_bytes(2, "little")
    paint_fx.battle.gba_current_battle_work_raw = bytes(occ_work)
    battle_move_module.show_landing_08035fcc(paint_fx.state, paint_fx.actor.id)
    if picture() != (0x0AA8, 0x10000000) or battle_records.occupant_0803df98(paint_fx.state, 7, 4) != 0xFFFF:
        raise AssertionError(f"0x08035FCC on a bridge: {picture()}")
    occ_low[7 + 4 * 20] = 0x0A
    paint_fx.battle.terrain_low_layer = bytes(occ_low)
    occ_work = bytearray(paint_fx.battle.gba_current_battle_work_raw)
    occ_work[occ_off:occ_off + 2] = paint_fx.actor.id.to_bytes(2, "little")
    paint_fx.battle.gba_current_battle_work_raw = bytes(occ_work)
    battle_init_module.draw_cell_08035e50(paint_fx.state, 7, 4)
    if picture() != (0x0A80, 0):
        raise AssertionError(f"0x080BA36C -> 0x080BA194: the picture beside the bridge is {picture()}")


def audit_battle_auto_move_presenter_reset_080bf204_080bc254() -> None:
    """``0x080BC254`` on the helper ``0x0202237C`` in the block: +0x28 goes, +0x2A only when it is 1; ``0x08030218`` does it behind every walk."""
    fx = _new_fixture()
    for given, wanted in (((1, 2), (0, 2)), ((0, 1), (0, 0)), ((5, 1), (0, 0))):
        raw = bytearray(((index * 73) + 0x31) & 0xFF for index in range(0x280))
        raw[0x1A8:0x1AC] = b"".join(value.to_bytes(2, "little") for value in given)
        fx.state.battle.battle_template_init_block = raw
        battle_init_module.close_helper_080bf204(fx.state)
        raw[0x1A8:0x1AC] = b"".join(value.to_bytes(2, "little") for value in wanted)
        if fx.state.battle.battle_template_init_block != bytes(raw):
            raise AssertionError(f"0x080BF204 of {given}: {fx.state.battle.battle_template_init_block[0x1A8:0x1AC].hex()}")

    fx = _new_fixture()
    target = _free_cell_beside(fx, fx.actor_unit)
    battle_init_module.pictures(fx.state)[0x1A8] = 1
    battle_move_module.build_route_0802e7e4(  # as 0x08030F44 calls it
        fx.state, fx.actor.id, *target, 1, battle_records.readiness_0805b044(fx.state, fx.actor.id))
    if battle_move_module.walk_08030218(fx.state, fx.actor.id) != 1 or battle_init_module.pictures(fx.state)[0x1A8] != 0:
        raise AssertionError("0x08030218 did not close the helper 0x080BF204")


def audit_battle_auto_move_cursor_overlay_08035e50_08034e98() -> None:
    from rotk_game.data.battle_data import decompress_gba_battle_visual_resource

    def halves(state: Any, first: int, count: int) -> tuple[int, ...]:
        raw = battle_init_module.pictures(state)
        return tuple(int.from_bytes(raw[at:at + 2], "little") for at in range(first, first + 2 * count, 2))

    if [battle_init_module.screen_cell_08036444(*cell) for cell in ((10, 3), (11, 3))] != [(20, 6), (22, 7)]:
        raise AssertionError("0x08036444: two tiles a column, the odd columns stand one tile lower")
    if [battle_init_module.tile_08034ddc(layer, 20, 6) for layer in (0, 1)] != [520, 1760 + 520]:
        raise AssertionError("0x08034DDC: 40 tiles a row, the second layer 1760 bytes behind")

    fx = _new_fixture()
    state = fx.state
    tiles = decompress_gba_battle_visual_resource(map_class=37, mode_flag=1)
    if len(tiles) != 0xDC0:
        raise AssertionError(f"Xuzhou visual copy size mismatch: 0x{len(tiles):X}")
    state.gba_tile_map_02039bc0_raw = tiles
    raw = bytearray(0x280)
    raw[0x204:0x214] = bytes.fromhex("ff01ff01ff01ff011d411d411d411d41")
    state.battle.battle_template_init_block = raw
    battle_init_module._take_tiles_08034e98(state, 10, 3)
    raw[0x204:0x214] = bytes.fromhex("044205420e420f421341124112411341")
    if state.battle.battle_template_init_block != bytes(raw):
        raise AssertionError(f"0x08034E98 of the cell (10, 3) of Xuzhou: {state.battle.battle_template_init_block[0x204:0x214].hex()}")

    # 0x08035E50 draws nothing while the map is not shown (0x080D0B78).
    raw = bytearray(0x280)
    raw[0x204:0x206] = b"\xFF\x01"
    state.battle.battle_template_init_block = raw
    battle_init_module.draw_cell_08035e50(state, 10, 3)
    if state.battle.battle_template_init_block != bytes(raw):
        raise AssertionError("0x08035E50 draws although the map is not shown")

    # 0x080BE790 in the ROM: the place on the screen before, the cell, and place, place before the last step (x and y) after it.
    raw = bytearray(0x280)
    raw[0x1F4], raw[0x200], raw[0x202] = 1, 1, 1
    for x, y, cell_x, cell_y, after in (
            (10, 4, 13, 2, (10, 9, 2, 3)), (5, 3, 7, 6, (5, 9, 3, 3)), (10, 1, 5, 3, (8, 9, 1, 3)), (6, 2, 0, 5, (0, 1, 2, 3)),
            (10, 0, 19, 6, (10, 9, 0, 3)), (1, 2, 17, 8, (8, 7, 2, 3)), (0, 1, 19, 3, (10, 9, 1, 3)), (10, 1, 8, 0, (10, 9, 0, 1)),
            (2, 0, 8, 8, (2, 9, 2, 1)), (0, 2, 4, 9, (0, 9, 4, 3)), (10, 3, 3, 2, (4, 5, 2, 3)), (2, 1, 0, 0, (0, 1, 0, 1)),
            (5, 0, 0, 10, (0, 1, 4, 3)), (6, 4, 17, 0, (8, 7, 0, 1)), (3, 2, 16, 9, (6, 5, 4, 3)), (9, 0, 19, 10, (10, 9, 4, 3))):
        raw[0x1F6:0x1FE] = b"".join(value.to_bytes(2, "little") for value in (x, 9, y, 3))
        state.battle.battle_template_init_block = raw
        battle_init_module.move_map_080be790(state, cell_x * 2, cell_y * 2)
        moved = state.battle.battle_template_init_block
        if halves(state, 0x1F6, 4) != after or moved[:0x1F6] + moved[0x1FE:] != bytes(raw[:0x1F6] + raw[0x1FE:]):
            raise AssertionError(f"0x080BE790 from {(x, y)} to {(cell_x, cell_y)}: {halves(state, 0x1F6, 4)}")
    raw[0x200] = 0
    state.battle.battle_template_init_block = raw
    battle_init_module.move_map_080be790(state, 0, 0)
    if state.battle.battle_template_init_block != bytes(raw):
        raise AssertionError("0x080BE790 moves although +0x24 is 0")

    # A walk ends with the tiles of the last cell.
    target = _free_cell_beside(fx, fx.actor_unit)
    battle_records.put_city(state, 0x0C, bytes((37,)))
    _set_city_work_mode_flag(fx, 1)
    battle_init_module.show_map(state, 1)
    battle_move_module.build_route_0802e7e4(  # as 0x08030F44 calls it
        state, fx.actor.id, *target, 1, battle_records.readiness_0805b044(state, fx.actor.id))
    walked = battle_move_module.walk_08030218(state, fx.actor.id)
    shown = halves(state, 0x204, 8)
    battle_init_module._take_tiles_08034e98(state, *target)
    if walked != 1 or (fx.actor_unit.x, fx.actor_unit.y) != target or shown != halves(state, 0x204, 8):
        raise AssertionError(f"0x08030218 did not draw the cell {target}: {shown}")

    # 0x080BF110: the cursor stands on the cell.
    raw = bytearray(0x280)
    raw[0x204:0x214] = bytes.fromhex("ff01ff01ff01ff011d411d411d411d41")
    state.battle.battle_template_init_block = raw
    battle_init_module.cursor_follows_080bf110(state, 5, 9)
    raw[0x214], raw[0x216] = 5, 9
    if state.battle.battle_template_init_block != bytes(raw):
        raise AssertionError(f"0x080BF110 of the cell (5, 9): {halves(state, 0x214, 2)}")
    if battle_init_module.drawn_080bbe48(state, 0xFFFF) != 0:
        raise AssertionError("0x080BBE48 found a picture of nobody")
    try:
        battle_init_module.cursor_follows_080bf110(state, 0x14, 0)
    except ValueError:
        pass
    else:
        raise AssertionError("0x080C0CEC must refuse x > 0x13")


def audit_move_occupant_side_from_battle_class_0805c68c() -> None:
    fx = _new_fixture()
    target_xy = (fx.target_unit.x, fx.target_unit.y)
    # 0x0805BC24 answers 0xFF when the mode bits are clear, and 0x0803FF80 calls every mode above 2 side 1
    for mode_bits, side in ((0, 1), (1, 0), (2, 0), (3, 0), (4, 1), (5, 1), (6, 1)):
        flags = battle_records.half(fx.state, fx.target.id, 0x1A) & ~0x700 | mode_bits << 8
        battle_records.put(fx.state, fx.target.id, 0x1A, flags)
        found = battle_records.side_0805bd18(fx.state, battle_records.occupant_0803df98(fx.state, *target_xy))
        if found != side:
            raise AssertionError(f"0x0805BD18 of the mode bits {mode_bits} is side {side}: {found}")


def audit_local_target_dispatch_0802f7b4() -> None:
    def shaped_fixture(*, human: bool, actor_troops: int = 2000) -> tuple[BattleFixture, list[int]]:
        fx = _new_fixture(attacker_count=1, defender_count=2)
        cells = _neighbor_cells(fx.battle, 5, 5)
        if len(cells) < 2:
            raise AssertionError("0x0802F7B4 fixture lacks two neighbor cells")
        _place_unit(fx.state, fx.actor, 5, 5, troops=actor_troops, unit_type=2)
        for (target, _unit), cell in zip(fx.defenders, cells):
            _place_unit(fx.state, target, *cell, troops=500, unit_type=1)
        raw = bytearray(fx.state.gba_global_02013500_raw)
        raw[0x1D + fx.actor.force_id] = int(human)
        fx.state.gba_global_02013500_raw = bytes(raw)
        battle_records.mark(fx.state, fx.actor.id, 0x10, False)
        enemies = battle_records.enemies_0804d658(fx.state, fx.actor.id, True)
        if len(enemies) != 2:
            raise AssertionError(f"0x0802F7B4 fixture has not two enemies: {enemies}")
        return fx, enemies

    def struck(fx: BattleFixture, enemies: Sequence[int], answers: Sequence[int] = ()) -> tuple[list[int], int]:
        """Who loses men, and how many questions there were."""
        _none, asked = _with_player(
            answers, battle_contact_module.local_attack_0802f7b4, fx.state, fx.actor.id, enemies)
        return [enemy for enemy in enemies if battle_records.men_0805acf8(fx.state, enemy) < 500], len(asked)

    def cell(fx: BattleFixture, officer: int) -> int:
        x, y = battle_records.cell_0805a780(fx.state, officer)
        return gba_battle_cell_index(x, y)

    # The only enemy is struck without a question, whoever leads the unit.
    fx, enemies = shaped_fixture(human=True)
    if struck(fx, enemies[:1]) != (enemies[:1], 0):
        raise AssertionError("0x0802F7E0 did not strike the only enemy at once")

    # A player points at one of them; any other cell is refused, and the cancel key ends it without a trace.
    fx, enemies = shaped_fixture(human=True)
    if struck(fx, enemies, (cell(fx, enemies[1]),)) != (enemies[1:], 1):
        raise AssertionError("0x0802F8B0 did not strike the enemy the player pointed at")
    fx, enemies = shaped_fixture(human=True)
    try:
        struck(fx, enemies, (cell(fx, fx.actor.id),))
    except ValueError as error:
        if "0x0802F81E" not in str(error):
            raise
    else:
        raise AssertionError("0x0802F7B4 took a cell without an enemy")
    fx, enemies = shaped_fixture(human=True)
    # the enemies are looked up again for the marks on the map, 0x0803CAF0: twenty rand(6)
    before, seed = bytes(fx.state.memory), rng.get_seed32()
    if struck(fx, enemies, (0xFFFF,)) != ([], 1):
        raise AssertionError("0x0802F7B4 strikes after the cancel key")
    if rng.get_seed32() != _rng_seed_after_calls(seed, 20):
        raise AssertionError(f"0x0803CAF0 leaves the word {rng.get_seed32():08X}")
    rng.set_seed32(seed)
    _unchanged("0x0802F7B4 with the cancel key", before, fx.state)

    # The computer does not strike with 1500 men or less; else it takes the weakest, the later one of equals.
    fx, enemies = shaped_fixture(human=False, actor_troops=1500)
    before = bytes(fx.state.memory)
    if struck(fx, enemies) != ([], 0):
        raise AssertionError("0x0802F7B4 strikes with 0x05DC men")
    _unchanged("0x0802F7B4 with 0x05DC men", before, fx.state)
    fx, enemies = shaped_fixture(human=False, actor_troops=1501)
    if struck(fx, enemies) != (enemies[1:], 0):
        raise AssertionError("0x0802F99A did not strike the later one of two equal enemies")
    fx, enemies = shaped_fixture(human=False, actor_troops=1501)
    battle_records.put(fx.state, enemies[0], 0x12, 499)
    _none, _asked = _with_player((), battle_contact_module.local_attack_0802f7b4, fx.state, fx.actor.id, enemies)
    if battle_records.men_0805acf8(fx.state, enemies[0]) >= 499 or battle_records.men_0805acf8(fx.state, enemies[1]) != 500:
        raise AssertionError("0x0802F99A did not strike the weakest enemy")


def audit_local_enemy_list_0804d368_mode() -> None:
    fx = _new_fixture()
    _place_unit(fx.state, fx.actor, 5, 5, troops=2000, unit_type=2)
    _place_unit(fx.state, fx.target, *_neighbor_cells(fx.battle, 5, 5)[0], troops=500, unit_type=1)
    lists = {}
    for morale in (0x1E, 0x1F):
        fx.target.battle_runtime_b15 = morale
        for steady, function in ((0, battle_records.enemies_0804d658), (1, battle_records.steady_enemies_0804d724)):
            for listed in (False, True):
                seed = rng.get_seed32()
                lists[morale, steady, listed] = function(fx.state, fx.actor.id, listed)
                if rng.get_seed32() != _rng_seed_after_calls(seed, 20 if listed else 0):
                    raise AssertionError("0x0804D368 shuffles exactly when its caller hands in a list")
    wanted = {key: [] if key[:2] == (0x1E, 1) else [fx.target.id] for key in lists}
    if lists != wanted:
        raise AssertionError(f"0x0804D724 must skip 0x0805AF48<=0x1E and only those: {lists}")

    # The list goes by the grid 0x0200F466 (0x0803DF98), not by the cell in the record of the unit.
    extra = _new_fixture()
    _place_unit(extra.state, extra.actor, 5, 5, troops=2000, unit_type=2)
    _place_unit(extra.state, extra.target, 8, 8, troops=500, unit_type=6)
    _set_occupancy_officer_cells(extra.battle, extra.target.id, _neighbor_cells(extra.battle, 5, 5)[:1])
    found = battle_records.enemies_0804d658(extra.state, extra.actor.id, True)
    if found != [extra.target.id]:
        raise AssertionError(f"0x0804D368 looks at the cells of the records: {found}")

    occ = _new_fixture()
    _place_unit(occ.state, occ.actor, 7, 6, troops=700, unit_type=6)
    second = _cell_beside(occ.battle, 7, 6, battle_records.engine_way(occ.state))
    battle_records.occupy_0803e078(occ.state, occ.actor.id, True)
    held = {cell for cell in range(220) if battle_records.occupant_0803df98(occ.state, cell % 20, cell // 20) == occ.actor.id}
    if held != {gba_battle_cell_index(7, 6), gba_battle_cell_index(*second)}:
        raise AssertionError(f"0x0803E078 puts a siege engine on two cells: {sorted(held)}")


def audit_cell_position_base_0802876c_weather() -> None:
    fx = _new_fixture()
    x, y = fx.actor_unit.x, fx.actor_unit.y
    _set_low_tag(fx.battle, x, y, 1)
    battle_records.burn_0803e968(fx.state, x, y, False)
    battle_records.put_city(fx.state, 0x0D, b"\x03")
    _set_city_work_mode_flag(fx, 1)
    land_rain = gba_battle_cell_position_base(fx.state, x, y)
    _set_city_work_mode_flag(fx, 0)
    water_rain = gba_battle_cell_position_base(fx.state, x, y)
    battle_records.put_city(fx.state, 0x0D, b"\x04")
    _set_city_work_mode_flag(fx, 1)
    land_storm = gba_battle_cell_position_base(fx.state, x, y)
    _set_city_work_mode_flag(fx, 0)
    water_storm = gba_battle_cell_position_base(fx.state, x, y)
    if (land_rain, water_rain, land_storm, water_storm) != (4, 5, 2, 4):
        raise AssertionError(f"0x0802876C on plain ground, 6: in a field and a castle {land_rain, water_rain} in the rain, {land_storm, water_storm} in the snow")


def audit_combat_power_extra_term_080284dc_mode() -> None:
    fx = _new_fixture()
    _place_unit(fx.state, fx.actor, fx.actor_unit.x, fx.actor_unit.y, troops=2000, unit_type=0)
    fx.actor.gba_runtime_a_capability_flags |= 1 << 12
    powers = tuple(gba_battle_combat_power_core(fx.state, fx.actor.id, mode) for mode in (0, 1))
    if powers != (2250, 1500):
        raise AssertionError(f"0x080284DC of a leader of foot soldiers, with his skill (mode 0) and without it: {powers}")


def audit_lightning_08055cbc_08056340() -> None:
    def new_lightning_fixture() -> BattleFixture:
        fx = _new_fixture(attacker_count=2, defender_count=1)
        battle_records.put_city(fx.state, 0x0D, b"\x04")
        _set_city_work_mode_flag(fx, 1)
        fx.battle.current_selected_officer_id = fx.actor.id
        fx.actor.gba_runtime_a_capability_flags |= 1 << 23
        for side in (0, 1):
            commands_module._gba_battle_supply_put_0803d800(fx.state, side, 0x2E, 1000)
        return fx

    # 0x08055CBC: in the field, in a thunderstorm, and somebody of the unit knows bit 23 of runtime-A +0x0C.
    def allowed(fx: BattleFixture) -> bool:
        return battle_orders_module.thunder_08055cbc(fx.state, fx.actor.id)

    if not allowed(new_lightning_fixture()):
        raise AssertionError("0x08055CBC refuses thunder in a thunderstorm")
    for at, value in ((0x0D, 3), (0x10, 0)):
        fx = new_lightning_fixture()
        battle_records.put_city(fx.state, at, bytes((value,)))
        if allowed(fx):
            raise AssertionError(f"0x08055CBC allows thunder with 0x0200F3EC+0x{at:02X} = {value}")
    fx = new_lightning_fixture()
    fx.actor.gba_runtime_a_capability_flags &= ~(1 << 23)
    if allowed(fx):
        raise AssertionError("0x0804DD68 allows thunder without the skill")

    # 0x08055E4C: a first roll below 10 strikes the caster, below 30 one of his side, else an enemy.  The caster's
    # stamina becomes 50, whoever is struck keeps a tenth of the troops, is wounded and loses 35 stamina; the food of
    # the unit that carries it is halved.
    for seed, changes in (
        (2, "b30+07=0587 b30+12=4600 b30+15=550010 b30+1A=EA city_work+2E=F401 seed+00=6F27EDE4"),
        (6, (
            "b30+07=05 b30+15=5F0032 b30+1A=EA b37+08=87 b37+12=4600 b37+15=5A b37+17=42 seed+00=63487293 020106A8=1E 020106AA=25"
        )),
        (3, (
            "b30+07=0A b30+16=0032 b30+1A=EA b187+08=87 b187+12=4600 b187+15=5A b187+17=42 city_work+30=F401 seed+00=7524B43D 020106A8=BB"
        )),
    ):
        fx = new_lightning_fixture()
        rng.set_seed32(seed)
        _same_as_rom(0x080562D4, changes, battle_orders_module.thunder_080562d4, fx.state, fx.actor.id)

    # 0x08027960: one time in twenty it does nothing; 18000 men against a weaker enemy do not bother; else thunder comes first.
    for strength, men, draw, strikes in ((100, 700, 4, False), (50, 0x4651, 5, False), (50, 0x4650, 5, False), (0x46, 700, 5, False), (0x47, 700, 5, True), (100, 0x4651, 5, True)):
        fx = new_lightning_fixture()
        _estimated(fx, fx.actor, strength=strength, men=men)
        asked: list[Any] = []
        sequence = _SeqRng((draw,))
        with _instead(battle_orders_module, thunder_080562d4=lambda _state, *given: asked.append((sequence._index, *given))), \
                _instead(battle_loop_module, whom_to_send_home_080251fc=_saying(asked, "a report", 0xFFFF), whom_to_set_at_odds_08025028=lambda *_args: 0xFFFF,
                         where_a_rock_falls_08025340=lambda *_args: None, whom_to_confuse_080250c4=lambda *_args: 0xFFFF,
                         whom_to_chain_08025160=lambda *_args: 0xFFFF, whom_to_insult_0802528c=lambda *_args: 0xFFFF):
            answer = _dealt(sequence, battle_loop_module.tries_a_trick_08027960, fx.state, fx.actor.id)
        stops = draw < 5 or strength <= 0x63 and men > 0x4650
        wanted = [(1, fx.actor.id)] if strikes else [] if stops else ["a report"]
        if answer is not strikes or asked != wanted or sequence._index != 1:
            raise AssertionError(f"0x08027960 with the strength {strength}, {men} men and the draw {draw}: {answer} {asked}")
    set_language("chs")


def audit_battle_ai_fire_and_enemy_trick_group_08024ec8_08027960() -> None:
    m, orders = battle_loop_module, battle_orders_module
    rom = GBA_ROM_PATH.read_bytes()
    for start, end, expected in (
        (0x08024454, 0x08024550, "38eb547a350b394e6a2b66e01fe1dedb137d2ec4b047513234bc2637bbe53740"),
        (0x08024550, 0x080245E0, "b7efae9a3ac90907e55a5b20e9ad943baeef04c630c46ca98582e7c266147076"),
        (0x080245E0, 0x08024640, "fcffd8cae4145d85213aae27bade81335c5e48881df7d32934e0efb2898a4a2b"),
        (0x08024640, 0x080246A0, "dd50c515438c00877fb228b32512c0671d5d770acf4e7744e77f6ff267e37769"),
        (0x080246A0, 0x08024728, "f8f872106a4816a946c3cb93bdf30381cbefab850971f983e6097a294f8465ce"),
        (0x08024728, 0x080247B8, "05ebe2158d80c7d590e3901022f49035faf5280bdc805c82a12f583a2951853c"),
        (0x080247B8, 0x0802484C, "5bd7e897bae472fc321f28741d711531da0bade957166d0d7d349b0e17a43536"),
        (0x08024EC8, 0x08024F18, "368aa417b559082ce9edfe5620a0d04ea031e1629555618ba00405f4f7f562a5"),
        (0x08024F18, 0x08024F50, "71a0e96b6e708b3e0ae1233105dc528d768fa70f5d47de51eaff7114d2d874bf"),
        (0x08024F50, 0x08025028, "8a8a2ccb9bb1f077871010d928faec0e5b08d9b3d85fc1329f1c42525ee403de"),
        (0x08025028, 0x080250C4, "3649f53746bbe781e3da303f190ddc430ee5d2ee9f53c6172efbd5e153dd4291"),
        (0x080250C4, 0x08025160, "8f8eb44e6c0ef962c91cc5216d69288767ded4980c13f9645d865eba55cbce98"),
        (0x08025160, 0x080251FC, "250d62379cf019f6619a465acd20dac6162bf409f15f39e872084c584ac45486"),
        (0x080251FC, 0x0802528C, "4e60cc38f7274defa4e513871ebc0fd3ebea13f8890eb6ac633995bc151c6189"),
        (0x0802528C, 0x08025340, "edb849e5d3812b59380ead3bd91d7a3a8e77a58e1a7d94becd16d227c37c7d8f"),
        (0x08025340, 0x0802542C, "3c99f4dce55cd4371edd5d8cc936823e00269bfca43f64fcb7b7ea231282717e"),
        (0x0802709C, 0x080273A8, "a03f07048adfa65bcda083ce46faff56b220d11027b7efa860088fdf3eb21145"),
        (0x08027960, 0x08027B3C, "54f76fec7404aa1aacc87da2c01ecff85c9ce45b4b65268ced43a239626245ac"),
        (0x0804D5A8, 0x0804D658, "2c85bd226beb5c5146c62830bfc68b0efe003ff1b4286db422bfd6e293e36b35"),
        (0x0804DEC8, 0x0804DF90, "035c48204d3757e8fe00965d00cf23430068d86f8106e379011381227db6a044"),
        (0x08052D90, 0x08052E68, "3d73a14825fa2c4df80738a943282d1604b1093a098e340a8764c60e50a19f8b"),
        (0x08053224, 0x08053334, "202916934517681e762c060e0fe6342dc96f1bbf7b9bdcdd58d7148e13f9cb3b"),
        (0x08054530, 0x08054614, "04f37ef602dd48c0bb2f978c02bea31969b8ace95a8b8cfd652365c9a6b2a119"),
        (0x08054614, 0x080546A4, "76341662958ee0f0329cd2f18f43405a6ebd5b4f65ace7b0f746b15f2e0ca9b4"),
        (0x08056388, 0x080564B0, "079108ed29ca485b0bfa67d179b4fb0fbd0b5cae948640f4cac388fe71ce20b4"),
        (0x080564B0, 0x08056554, "9c7d2e068d9108e1082f45bc5325b89b36f4c8a1450e6c8a452f3721fbda87fb"),
        (0x0805CB4C, 0x0805CBD8, "b1a5b7c1a777a988016d43219f7c59c99bdbec0d26c242e0121cb29d9721b2c8"),
        (0x0802E0D4, 0x0802E11C, "92b665106c7bf6204a34a905567ebeafe0df741461a0fbd577bcfaf1298a5cf4"),
    ):
        actual = hashlib.sha256(rom[start - 0x08000000:end - 0x08000000]).hexdigest()
        if actual != expected:
            raise AssertionError(f"battle COM fire/trick ROM body drift 0x{start:08X}..0x{end:08X}: {actual}")

    # 0x08023B54 goes through the list 0x020106A8 in its order, only a greater worth replaces the first one, and nobody is worth 0.
    fx = _new_fixture(defender_count=2)
    first, second = (officer.id for officer, _unit in fx.defenders)
    commands_module._gba_write_candidate_ids_020106a8(fx.state, [first, second])
    for worth, wanted in (
        (lambda _enemy: 10, (first, 10, 20)), (lambda _enemy: 0, (0xFFFF, 0, 0)), (lambda enemy: 1 + (enemy == second), (second, 2, 3)),
        (lambda _enemy: 40000, (first, 40000, 60000)), (lambda _enemy: 0x10000, (0xFFFF, 0, 0)),
    ):
        if m.best_enemy_08023b54(fx.state, worth) != wanted:
            raise AssertionError(f"0x08023B54 answers {m.best_enemy_08023b54(fx.state, worth)}, not {wanted}")

    def set_map_mode(case_fx: BattleFixture, mode_flag: int, map_class: int) -> None:
        battle_records.put_city(case_fx.state, 0x0C, bytes((map_class,)))
        _set_city_work_mode_flag(case_fx, mode_flag)

    def pick(case_fx: BattleFixture, picker: Callable[[Any, int], int], values: Sequence[int]) -> tuple[int, int]:
        """Whom the unit takes, and how many of the draws were used."""
        sequence = _SeqRng(tuple(values))
        return _dealt(sequence, picker, case_fx.state, case_fx.actor.id), sequence._index

    # 0x080251FC: a helper on the map whose city is his own believes a report; the temper and the rounds are drawn.
    false_fx = _new_fixture()
    target = false_fx.target.id
    _link_mode_rings(false_fx, {0: (false_fx.actor.id,), 4: (target,)})
    _set_city_owner_runtime_080a8960(false_fx.state, 22, false_fx.target.force_id)
    set_map_mode(false_fx, 0, 3)
    _estimated(false_fx, false_fx.actor, (target,), strength=250)
    if pick(false_fx, m.whom_to_send_home_080251fc, (99, 0)) != (target, 2):
        raise AssertionError("0x080251FC does not send the helper home")
    # one of the heads of modes 1 and 5 on the map and the other one at home is enough, in either order
    for on_map, at_home, wanted in ((4, 5, True), (5, 4, True), (4, 4, True), (4, None, False), (None, 4, False)):
        pair_fx = _new_fixture(defender_count=2)
        heads = {4: pair_fx.defenders[0][0].id, 5: pair_fx.defenders[1][0].id}
        _link_mode_rings(pair_fx, {0: (pair_fx.actor.id,), **{mode: (unit,) for mode, unit in heads.items()}})
        set_map_mode(pair_fx, 0, 3)
        for mode, unit in heads.items():
            battle_records.mark(pair_fx.state, unit, 0x08, mode == on_map)
            officer, home = pair_fx.state.get_officer(unit), 30 + mode
            officer.city_id = home  # 0x08006DC8: runtime-A +0x09
            _set_city_owner_runtime_080a8960(pair_fx.state, home, officer.force_id if mode == at_home else 0xFF)
        allowed = orders.false_report_08056388(pair_fx.state, pair_fx.actor.id)
        if allowed != wanted:
            raise AssertionError(f"0x08056388 with mode {on_map} on the map and mode {at_home} at home: {allowed}")

    # Strife and chains list the enemies beside the unit first (0x0804D658: 20 rand(6)), and the friends of each of them
    # (0x0804D5A8: 20 more), before the two draws of the temper.
    for picker, targets_of, mode_flag, map_class in (
        (m.whom_to_set_at_odds_08025028, orders.strife_targets_08053454, 0, 3), (m.whom_to_chain_08025160, orders.chain_targets_080558fc, 1, 0x13),
    ):
        case_fx = _new_fixture(defender_count=2)
        near, far = (officer for officer, _unit in case_fx.defenders)
        _place_unit(case_fx.state, far, 7, 5, troops=700, unit_type=1)
        _set_auto_trick_intelligence(case_fx.state, near, 0)
        near.battle_runtime_b14 = near.battle_runtime_b15 = 0
        set_map_mode(case_fx, mode_flag, map_class)
        _estimated(case_fx, case_fx.actor, (near.id, far.id), strength=250, chief=case_fx.actor.id)
        picked = pick(case_fx, picker, (0,) * 41 + (99,))
        if picked != (near.id, 42) or targets_of(case_fx.state, case_fx.actor.id) != [near.id]:
            raise AssertionError(f"{picker.__name__} takes {picked}")

    # 0x08052D90 lists the enemies beside the unit with one shuffle (0x0802E0D4), then the temper is drawn twice.
    confusion_fx = _new_fixture()
    target = confusion_fx.target.id
    _set_auto_trick_intelligence(confusion_fx.state, confusion_fx.target, 0)
    confusion_fx.target.battle_runtime_b14 = confusion_fx.target.battle_runtime_b15 = 0
    set_map_mode(confusion_fx, 1, 3)
    _estimated(confusion_fx, confusion_fx.actor, (target,), strength=250)
    if pick(confusion_fx, m.whom_to_confuse_080250c4, (0,) * 21 + (99,)) != (target, 22):
        raise AssertionError("0x080250C4 does not confuse the enemy beside the unit")
    for mode_flag, map_class in ((0, 3), (1, 0x13)):  # 0x0803F000 and 0x0803EF78: not in a castle, not on the ships
        set_map_mode(confusion_fx, mode_flag, map_class)
        if pick(confusion_fx, m.whom_to_confuse_080250c4, ()) != (0xFFFF, 0):
            raise AssertionError(f"0x08052D90 confuses on map class 0x{map_class:02X}, flag {mode_flag}")

    # 0x0802528C: 0x08024F50 has written the wits over the side in 0x0200EFFC, so 0x080247B8 leaves out no comrade in the list.
    taunt_fx = _new_fixture()
    set_map_mode(taunt_fx, 0, 3)
    _set_round(taunt_fx.state, 100)
    for listed in (taunt_fx.target.id, taunt_fx.actor.id):
        _estimated(taunt_fx, taunt_fx.actor, (listed,), strength=250)
        if pick(taunt_fx, m.whom_to_insult_0802528c, (99, 0)) != (listed, 2):
            raise AssertionError(f"0x0802528C does not insult {listed}")
    _estimated(taunt_fx, taunt_fx.actor, (), strength=250)
    if pick(taunt_fx, m.whom_to_insult_0802528c, (99, 0)) != (0xFFFF, 2):
        raise AssertionError("0x0802528C without an enemy in the list found one")

    # 0x0802709C(0) in the first round: 69 are wits enough to look for an enemy (0x08024EC8), 68 are not.
    for intelligence, looks in ((69, True), (68, False)):
        threshold_fx = _new_fixture()
        _set_auto_trick_intelligence(threshold_fx.state, threshold_fx.actor, intelligence)
        _estimated(threshold_fx, threshold_fx.actor, (), men=300, strength=0)
        lit, entered = _entered(m.sets_fire_0802709c, threshold_fx.state, threshold_fx.actor.id, 0)
        if lit or (0x08024EC8 in entered) is not looks:
            raise AssertionError(f"0x0802709C with the wits {intelligence}: {lit}, {[hex(at) for at in entered]}")

    # The enemy beside the unit, before the wind: his cell burns, no other one is looked for.
    fire_fx = _new_fixture()
    x, y = fire_fx.target_unit.x, fire_fx.target_unit.y
    _set_low_tag(fire_fx.battle, x, y, 2)
    _set_auto_trick_intelligence(fire_fx.state, fire_fx.target, 0)
    fire_fx.target.battle_runtime_b14 = fire_fx.target.battle_runtime_b15 = 0
    _estimated(fire_fx, fire_fx.actor, (fire_fx.target.id,), men=300, strength=250)
    if m.whom_to_burn_08024ec8(fire_fx.state, fire_fx.actor.id) != fire_fx.target.id:
        raise AssertionError("0x08024EC8 does not take the enemy beside the unit")
    lit = []
    rng.set_seed32(0)
    with _instead(orders, set_fire_08054f10=lambda _state, *given: lit.append(given)):
        if not m.sets_fire_0802709c(fire_fx.state, fire_fx.actor.id, 0) or lit != [(fire_fx.actor.id, x, y)]:
            raise AssertionError(f"0x0802709C sets fire to {lit}, not to {x}, {y}")

    # The rock: the picker and each list of the ways down draw ten pairs of rand(6).  0x08054530 takes the raw steps, so it
    # goes over a wall 0x0C and hits the enemy below it.
    rock_fx = _new_fixture(castle=True)
    rock_fx.actor.battle_runtime_b12 = 1600
    here = rock_fx.actor_unit.x, rock_fx.actor_unit.y
    _set_low_tag(rock_fx.battle, *here, 0x0A)
    wall = _cell_beside(rock_fx.battle, *here, 4)
    below = _cell_beside(rock_fx.battle, *wall, 4)
    _place_unit(rock_fx.state, rock_fx.target, *below, troops=700, unit_type=1)
    _set_low_tag(rock_fx.battle, *wall, 0x0C)
    if pick(rock_fx, m.where_a_rock_falls_08025340, (0,) * 20) != ((4, 1), 20):  # straight down, over the wall
        raise AssertionError("0x08025340 does not throw the rock over the wall")

    # The second cell of an engine is hit as well (0x0803DF98).
    ram_fx = _new_fixture(castle=True)
    ram_fx.actor.battle_runtime_b12 = 1600
    here = ram_fx.actor_unit.x, ram_fx.actor_unit.y
    _set_low_tag(ram_fx.battle, *here, 0x0A)
    wall = _cell_beside(ram_fx.battle, *here, 4)
    below = _cell_beside(ram_fx.battle, *wall, 4)
    stands = gba_battle_project_neighbor(ram_fx.battle.terrain_low_layer, *below, 6, mode=1) or _cell_beside(ram_fx.battle, *below, 2)
    if len({here, wall, below, stands}) != 4:
        raise AssertionError(f"the ram has no cell of its own: {here} {wall} {below} {stands}")
    _place_unit(ram_fx.state, ram_fx.target, *stands, troops=700, unit_type=5)
    _set_occupancy_officer_cells(ram_fx.battle, ram_fx.target.id, (stands, below))
    _set_low_tag(ram_fx.battle, *wall, 0x0C)
    _set_low_tag(ram_fx.battle, *below, 1)
    if pick(ram_fx, m.where_a_rock_falls_08025340, (0,) * 20) != ((4, 1), 20):
        raise AssertionError("0x08054530 misses the second cell of a ram")

    # 0x0804DD94: the stamina 80 and the skill in bit 17 of runtime-A +0x0C, before anything is drawn.
    for stamina, skill, wanted in ((0x50, 1, ((4, 1), 20)), (0x4F, 1, (None, 0)), (0x50, 0, (None, 0))):
        rock_fx.actor.gba_runtime_a_capability_flags = CAPABILITY_FLAGS & ~(1 << 17) | skill << 17
        battle_records.put(rock_fx.state, rock_fx.actor.id, 0x17, stamina, 1)
        if pick(rock_fx, m.where_a_rock_falls_08025340, (0,) * 20) != wanted:
            raise AssertionError(f"0x0804DD94 with stamina 0x{stamina:02X} and skill bit {skill} is not {wanted}")

    downhill_fx = _new_fixture()
    x, y = downhill_fx.actor_unit.x, downhill_fx.actor_unit.y
    lower = _cell_beside(downhill_fx.battle, x, y, 1)
    _set_low_tag(downhill_fx.battle, *lower, 1)
    _set_high_metric(downhill_fx.battle, x, y, 3)
    _set_high_metric(downhill_fx.battle, *lower, 2)
    downhill_rng = _SeqRng((0,) * 20)
    downhill = _dealt(downhill_rng, orders.ways_down_0804dec8, downhill_fx.state, x, y)
    if downhill_rng._index != 20 or downhill[:1] != [lower]:
        raise AssertionError(f"0x0804DEC8 lists {downhill} after {downhill_rng._index} draws")

    # 0x08054614 lists the ways down 0x0804DEC8 at every cell it comes to; past free cells it goes on, only an enemy ends it with 1.
    def slope(case_fx: BattleFixture, source: tuple[int, int], down: tuple[int, int], height: int, lower: int, *keep: tuple[int, int]) -> None:
        """The cell ``source`` with one lower cell beside it; the cells of ``keep`` stay as they are."""
        for cell, value in ((source, height), *((cell, lower if cell == down else height) for cell in _neighbor_cells(case_fx.battle, *source))):
            if cell not in keep:
                _set_high_metric(case_fx.battle, *cell, value)
                _set_low_tag(case_fx.battle, *cell, 3)

    for enemy_below in (True, False):
        slope_fx = _new_fixture()
        _set_city_work_mode_flag(slope_fx, 1)
        first = _cell_beside(slope_fx.battle, slope_fx.actor_unit.x, slope_fx.actor_unit.y, 4)
        middle = _cell_beside(slope_fx.battle, *first, 4)
        slope(slope_fx, first, middle, 6, 4)
        above = (first, *(cell for cell in _neighbor_cells(slope_fx.battle, *first) if cell != middle))
        if enemy_below:
            last = _cell_beside(slope_fx.battle, *middle, 4)
            slope(slope_fx, middle, last, 4, 2, *above)
            _place_unit(slope_fx.state, slope_fx.target, *last, troops=700, unit_type=1)
        else:  # everything around the middle is as high as itself
            slope(slope_fx, middle, middle, 4, 4, *above)
        slope_rng = _SeqRng((0,) * 80)
        hit = _dealt(slope_rng, m._stone_on_slope_hits_enemy_08054614, slope_fx.state, slope_fx.actor.id, 4)
        if hit is not enemy_below or slope_rng._index != 40:
            raise AssertionError(f"0x08054614 with an enemy below {enemy_below}: {hit} after {slope_rng._index} draws")

    # 0x08027960: after thunder a false report, strife, a rock, confusion, chains, an insult; the first who finds somebody acts.
    choices = (
        ("whom_to_send_home_080251fc", "false_report_08056858"), ("whom_to_set_at_odds_08025028", "friendly_fire_08053610"),
        ("where_a_rock_falls_08025340", "rockfall_080549a0"), ("whom_to_confuse_080250c4", "confuse_08053094"),
        ("whom_to_chain_08025160", "chain_08055b3c"), ("whom_to_insult_0802528c", "insult_08032a54"),
    )
    for wanted, (chosen, order) in enumerate(choices):
        root_fx = _new_fixture()
        _estimated(root_fx, root_fx.actor, strength=100, men=700)
        actor, target = root_fx.actor.id, root_fx.target.id
        asked, given = [], []
        rock = order == "rockfall_080549a0"

        def finds(name: str) -> Callable[..., Any]:
            nobody, somebody = (None, (4, 1)) if name == "where_a_rock_falls_08025340" else (0xFFFF, target)
            return _saying(asked, name, somebody if name == chosen else nobody)

        def acts(name: str) -> Callable[..., Any]:
            return lambda _state, *args: given.append((name, *args))

        with _instead(orders, thunder_08055cbc=lambda _state, _officer: False, **{name: acts(name) for _finder, name in choices}), \
                _instead(m, **{name: finds(name) for name, _order in choices}):
            sequence = _SeqRng((5,))
            tried = _dealt(sequence, m.tries_a_trick_08027960, root_fx.state, actor)
        if (
            not tried or sequence._index != 1 or asked != [name for name, _order in choices[:wanted + 1]]
            or given != [(order, actor, *((4, 1) if rock else (target,)))]
        ):
            raise AssertionError(f"0x08027960 with somebody for {chosen}: {asked} {given}")


def audit_normal_attack() -> None:
    fx = _new_fixture()
    before_troops = _troops(fx.target_unit)
    before_cost = _cost(fx.actor)
    battle_contact_module.local_attack_0802f7b4(fx.state, fx.actor.id, [fx.target.id])
    _assert_target_lost_troops("normal attack", fx.target_unit, before_troops)
    _assert_cost_increased("normal attack", fx.actor, before_cost)

    # 0x0802F7B4: of several enemies the computer takes the weakest, the last of equals, if it has more than 1500 men itself
    for men, enemies, struck in ((1501, (700, 700), 1), (1501, (600, 700), 0), (1500, (600, 700), None)):
        fx = _new_fixture(defender_count=2)
        _place_unit(fx.state, fx.defenders[1][0], 7, 5, troops=700, unit_type=1)
        battle_records.mark(fx.state, fx.actor.id, 0x10, True)  # 0x0805BE58: the computer leads the unit
        battle_records.put(fx.state, fx.actor.id, 0x12, men)
        for (officer, _unit), left in zip(fx.defenders, enemies):
            battle_records.put(fx.state, officer.id, 0x12, left)
        ids = [officer.id for officer, _unit in fx.defenders]
        rng.set_seed32(1)
        battle_contact_module.local_attack_0802f7b4(fx.state, fx.actor.id, ids)
        hit = [index for index, officer in enumerate(ids) if battle_records.men_0805acf8(fx.state, officer) < enemies[index]]
        if hit != ([] if struck is None else [struck]):
            raise AssertionError(f"0x0802F7B4 with {men} men against {enemies} strikes {hit}")

    cases = (
        ("both_alive", 700, 700, "", "b30+07=0B b30+12=A1 b30+16=00 b30+1A=EA b187+12=93 seed+00=7EBC54BF"),
        ("target_zero", 700, 1, "target", (
            "b30+07=0B b30+12=BA b30+15=5D00 b30+1A=EA b187+0A=FFFF b187+12=00 b187+14=000000 b187+1A=80 "
            "city_work+06=FFFF city_work+1E=BB00 city_work+2E=E8030000 battle_work+08=02 battle_work+EA=FFFF "
            "seed+00=2C32BD0A"
        )),
        ("actor_zero", 1, 700, "actor", (
            "b30+07=0B b30+0A=FFFF b30+12=00 b30+14=000000 b30+1A=80 b187+12=B3 b187+15=5D city_work+00=FFFF "
            "city_work+24=1E00 battle_work+C2=FFFF seed+00=DFD5F60F"
        )),
        ("both_zero", 1, 1, "target", (
            "b30+07=0B b30+12=00 b30+14=000000 b30+1A=EA b187+0A=FFFF b187+12=00 b187+14=000000 b187+1A=80 "
            "city_work+06=FFFF city_work+1E=BB00 city_work+2E=E8030000 battle_work+08=02 battle_work+EA=FFFF "
            "seed+00=2C32BD0A"
        )),
    )
    for label, actor_troops, target_troops, defeat_subject, changes in cases:
        fx = _new_fixture()
        for officer, troops in ((fx.actor, actor_troops), (fx.target, target_troops)):
            officer.battle_runtime_b12 = troops
            officer.battle_runtime_b14 = 80
            officer.battle_runtime_b15 = 90
            officer.battle_runtime_b16 = 8
            officer.battle_side_cost_byte = 10
            officer.battle_runtime_flags1a &= ~0x80
        rng.set_seed32(1)
        _same_as_rom(0x08028CF0, changes, battle_contact_module.gba_battle_attack_apply_normal, fx.state, fx.actor.id, fx.target.id)
        if (
            battle_records.readiness_0805b044(fx.state, fx.actor.id) != 0
            or (defeat_subject != "actor" and not battle_records.ended_0805c15c(fx.state, fx.actor.id))
        ):
            raise AssertionError(f"0x08028CF0 {label}: the turn of the attacker goes on")
        if defeat_subject:
            beaten = fx.target if defeat_subject == "target" else fx.actor  # when both are beaten only the target is taken
            # 0x0805CF0C takes the beaten unit off the map: runtime-B +0x0A and +0x0B become 0xFF.
            if (
                (beaten.battle_runtime_x, beaten.battle_runtime_y) != (0xFF, 0xFF)
                or any(unit.officer_id == beaten.id for unit in _units(fx.state))
            ):
                raise AssertionError(f"0x08028CF0 {label} left the beaten unit on the map")


def audit_cooperative_attack() -> None:
    fx = _new_fixture(attacker_count=3)
    _set_city_work_mode_flag(fx, 1)
    before_troops = _troops(fx.target_unit)
    before_costs = {officer.id: _cost(officer) for officer, _unit in fx.attackers}
    if len(battle_contact_module.gba_battle_cooperative_helper_list(fx.state, fx.actor.id, fx.target.id)) <= 1:
        raise AssertionError("0x080295F0 found no second unit that strikes together with the first")
    _same_as_rom(0x08029BD4, (
        "b30+07=03 b30+12=A7 b30+16=00 b30+1A=EA b37+07=02 b37+12=97 b37+16=00 b37+1A=8A b38+07=01 b38+12=8C b38+16=00 b38+1A=8A b187+12=9101 seed+00=9FBF7BE5 "
        "0200F038=2B01"
    ), battle_contact_module.gba_battle_cooperative_handler_08029bd4, fx.state, fx.actor.id, fx.target.id)
    _assert_target_lost_troops("cooperative attack", fx.target_unit, before_troops)
    changed = [
        officer for officer, _unit in fx.attackers
        if _cost(officer) > before_costs[officer.id]
    ]
    if len(changed) < 2:
        raise AssertionError("cooperative attack did not write helper action costs")
    if any(
        battle_records.readiness_0805b044(fx.state, officer.id) != 0
        or not battle_records.ended_0805c15c(fx.state, officer.id)
        for officer in changed
    ):
        raise AssertionError("cooperative attack did not end each helper action")

    rng_fx = _new_fixture(attacker_count=3)
    _set_city_work_mode_flag(rng_fx, 1)
    sequence = _SeqRng((0,) * 8)
    _dealt(
        sequence, battle_contact_module.gba_battle_cooperative_helper_damage_core, rng_fx.state, rng_fx.actor.id, rng_fx.target.id,
        sum(_troops(unit) for _officer, unit in rng_fx.attackers), len(rng_fx.attackers))
    if tuple(sequence.uppers) != (0x29, 0x32, 10, 0x29, 0x32, 15):
        raise AssertionError(f"0x08029880 RNG order mismatch: {sequence.uppers}")


def audit_assault() -> None:
    fx = _new_fixture()
    before_troops = _troops(fx.target_unit)
    before_cost = _cost(fx.actor)
    pair = fx.actor.id, fx.target.id
    own_troops, blows, shown = _troops(fx.actor_unit), [], []
    resolver, numbers = battle_contact_module.gba_battle_mutual_damage_resolver, battle_contact_module.battle_numbers_080375e4

    def blow(*args: Any) -> tuple[int, int]:
        blows.append(resolver(*args))
        return blows[-1]

    with _instead(battle_contact_module, gba_battle_mutual_damage_resolver=blow,
                  battle_numbers_080375e4=lambda state, rows, **kind: shown.append(rows) or numbers(state, rows, **kind)):
        _same_as_rom(0x08029354, "b30+07=03 b30+12=3901 b30+16=00 b30+1A=EA b187+12=D300 seed+00=4A67DED8", gba_battle_apply_direct_assault, fx.state, *pair)
    _assert_target_lost_troops("assault", fx.target_unit, before_troops)
    _assert_cost_increased("assault", fx.actor, before_cost)
    lost = before_troops - _troops(fx.target_unit), own_troops - _troops(fx.actor_unit)
    if not blows or tuple(map(sum, zip(*blows))) != lost or shown != [
            ((pair[1], lost[0]), (pair[0], lost[1])), ((pair[1], _troops(fx.target_unit)), (pair[0], _troops(fx.actor_unit)))]:
        raise AssertionError(f"0x08029354 does not add up its blows {blows}: {shown}")
    if battle_records.readiness_0805b044(fx.state, pair[0]) != 0 or not battle_records.ended_0805c15c(fx.state, pair[0]):
        raise AssertionError("0x08029354 did not end the turn of the unit (0x0805C194)")

    # rand(5) + the average of 0x080084B0 + 1 blows follow the first one, as long as both stand
    fx = _new_fixture(troops_100=100, target_defender_soldiers=10000)
    crew = battle_records.crew_of(fx.state, fx.actor.id)
    trait = sum(commands_module.gba_profile_table_value_080084b0(fx.state, member) for member in crew) // len(crew)
    blows.clear()
    with _instead(battle_contact_module, gba_battle_mutual_damage_resolver=blow):
        _dealt(_SeqRng((3, 0) + (0,) * 400), gba_battle_apply_direct_assault, fx.state, fx.actor.id, fx.target.id)
    if len(blows) != 3 + trait + 2:
        raise AssertionError(f"0x08029354 strikes {len(blows)} times, trait {trait}")


def audit_ranged() -> None:
    isqrt_cases = {0: 0, 1: 1, 2: 1, 3: 1, 4: 2, 0xFFFF: 0xFF}
    actual_isqrt = {
        value: commands_module.gba_isqrt_08070fb0(value)
        for value in isqrt_cases
    }
    if actual_isqrt != isqrt_cases:
        raise AssertionError(f"0x08070FB0 u16 isqrt mismatch: {actual_isqrt}")
    if (
        commands_module.gba_mul_div_floor_0807104c(7, 8, 5) != 11
        or commands_module.gba_mul_div_floor_0807104c(7, 8, 0) != 0xFFFF
    ):
        raise AssertionError("0x0807104C u16 multiply/divide edge mismatch")
    fx = _new_fixture()
    rng.set_seed32(2)
    before_troops = _troops(fx.target_unit)
    before_cost = _cost(fx.actor)
    _same_as_rom(0x0802A538, "b30+07=02 b30+16=00 b30+1A=EA b187+12=B0 seed+00=6F27EDE4", gba_battle_apply_ranged_attack, fx.state, fx.actor.id, fx.target.id)
    _assert_target_lost_troops("ranged attack", fx.target_unit, before_troops)
    _assert_cost_increased("ranged attack", fx.actor, before_cost)
    if battle_records.readiness_0805b044(fx.state, fx.actor.id) != 0 or not battle_records.ended_0805c15c(fx.state, fx.actor.id):
        raise AssertionError("0x0802A538 did not end the turn of the unit (0x0805C194)")

    skip_fx = _new_fixture()
    skip_fx.target.battle_runtime_b15 = 40
    skip_fx.target.battle_runtime_b17 = 80
    skip_fx.actor.battle_runtime_b15 = 40
    rng.set_seed32(2)
    _same_as_rom(0x0802A2D0, "seed+00=13CD8C83", gba_battle_ranged_after_hit_tail_0802a2d0, skip_fx.state, skip_fx.actor.id, skip_fx.target.id, 0, 0)
    if battle_records.byte(skip_fx.state, skip_fx.target.id, 0x15) != 40:
        raise AssertionError("0x0802A2D0 changes the morale without a wound")

    miss_fx = _new_fixture()
    miss_fx.target.battle_runtime_b15 = 40
    miss_fx.target.battle_runtime_b17 = 80
    miss_fx.actor.battle_runtime_b15 = 40
    battle_records.put(miss_fx.state, miss_fx.target.id, 0x08, 1)  # 0x08007D5C: he already has a wound
    miss_seed = 15  # its first rand(100) is 98, no chance(0x61)
    rng.set_seed32(miss_seed)
    _same_as_rom(0x0802A2D0, "seed+00=9CC89EDA", gba_battle_ranged_after_hit_tail_0802a2d0, miss_fx.state, miss_fx.actor.id, miss_fx.target.id, 0, 0)
    if (
        battle_records.byte(miss_fx.state, miss_fx.actor.id, 0x15) != 40
        or battle_records.byte(miss_fx.state, miss_fx.target.id, 0x15) != 40
        or battle_records.byte(miss_fx.state, miss_fx.target.id, 0x17) != 80
    ):
        raise AssertionError("0x0802A2D0 wounds somebody although every officer of the unit has a wound")

    # 0x08028DC8: the low three bits of runtime-B +0x08 are the wound; the item mark 0x80 beside them is none
    unit_fx = _new_fixture(defender_count=2)
    unit_root, unit_member = unit_fx.target.id, unit_fx.defenders[1][0].id
    battle_records.put(unit_fx.state, unit_root, 0x0E, unit_member)
    battle_records.put(unit_fx.state, unit_member, 0x10, unit_root)
    battle_records.put(unit_fx.state, unit_member, 0x0E, 0xFFFF)
    battle_records.put(unit_fx.state, unit_root, 0x08, 0x82)
    battle_records.put(unit_fx.state, unit_member, 0x08, 0x80)
    if battle_contact_module._whom_it_wounds_08028dc8(unit_fx.state, unit_root) != unit_member:
        raise AssertionError("0x08028DC8 must leave out the officer with a wound")
    battle_records.put(unit_fx.state, unit_member, 0x08, 0x82)
    if battle_contact_module._whom_it_wounds_08028dc8(unit_fx.state, unit_root) != 0xFFFF:
        raise AssertionError("0x08028DC8 must return 0xFFFF when every officer of the unit has a wound")

    hit_fx = _new_fixture()
    hit_fx.target.battle_runtime_b15 = 40
    hit_fx.target.battle_runtime_b17 = 80
    hit_fx.actor.battle_runtime_b15 = 40
    battle_records.put(hit_fx.state, hit_fx.target.id, 0x08, 0x80)
    rng.set_seed32(miss_seed)
    _same_as_rom(0x0802A2D0, "b30+15=2B b187+08=81 b187+15=25 b187+17=4B seed+00=7A36622E", gba_battle_ranged_after_hit_tail_0802a2d0, hit_fx.state, hit_fx.actor.id, hit_fx.target.id, 0, 0)
    word = battle_records.half(hit_fx.state, hit_fx.target.id, 0x08)
    if (
        not word & 7
        or word != 0x80 | word & 7
        or battle_records.byte(hit_fx.state, hit_fx.actor.id, 0x15) != 43
        or battle_records.byte(hit_fx.state, hit_fx.target.id, 0x15) != 37
        or battle_records.byte(hit_fx.state, hit_fx.target.id, 0x17) != 80 - 5 * (word & 7)
    ):
        raise AssertionError(f"0x0802A2D0 leaves the word 0x{word:04X} of the wound")


def audit_catapult() -> None:
    fx = _new_fixture(castle=True)
    rng.set_seed32(2)
    _place_unit(fx.state, fx.actor, 3, 5, troops=700, unit_type=6)
    _place_unit(fx.state, fx.target, 7, 5, troops=700, unit_type=1)
    before_troops = _troops(fx.target_unit)
    before_cost = _cost(fx.actor)
    _same_as_rom(0x0802B620, "b30+07=01 b30+16=00 b30+1A=AE b187+12=E401 seed+00=05091875", gba_battle_apply_catapult_bombard, fx.state, fx.actor.id, fx.target.id)
    _assert_target_lost_troops("catapult", fx.target_unit, before_troops)
    _assert_cost_increased("catapult", fx.actor, before_cost)
    if battle_records.readiness_0805b044(fx.state, fx.actor.id) != 0 or not battle_records.ended_0805c15c(fx.state, fx.actor.id):
        raise AssertionError("0x0802B620 did not end the turn of the unit (0x0805C194)")

    close_fx = _new_fixture(castle=True)
    rng.set_seed32(2)
    _place_unit(close_fx.state, close_fx.actor, 3, 5, troops=700, unit_type=6)
    _place_unit(close_fx.state, close_fx.target, 6, 5, troops=700, unit_type=1)
    close_rel = battle_records.distance_0802cb60(close_fx.state, close_fx.actor.id, close_fx.target.id)
    close_allowed = battle_contact_module.may_bombard_0802c560(close_fx.state, close_fx.actor.id, close_fx.target.id, close_rel)
    base = gba_battle_hex_distance(3, 5, 6, 5)
    if base != 3 or close_rel != 3 or not close_allowed:
        raise AssertionError(f"0x0802CB60 of a catapult 3 cells away: {close_rel} {close_allowed}")
    _place_unit(close_fx.state, close_fx.target, 5, 5, troops=700, unit_type=1)
    if battle_contact_module.may_bombard_0802c560(close_fx.state, close_fx.actor.id, close_fx.target.id, 2):
        raise AssertionError("0x0802C560: the catapult reaches a unit 2 cells away")


def audit_fire_arrow() -> None:
    fx = _new_fixture()
    battle_records.put_city(fx.state, 0x0D, b"\0")
    _set_city_work_mode_flag(fx, 1)
    # rand(40) damage, two rand(1) of the pictures, rand(100) fire, rand(3), the six directions, rand(100), rand(3) effort.
    rng.set_seed32(2)
    before_cost = _cost(fx.actor)
    before_troops = _troops(fx.target_unit)
    arrows = battle_records.fire_arrows_0805b820(fx.state, fx.actor.id)
    cell = battle_records.cell_0805a780(fx.state, fx.target.id)
    _same_as_rom(0x0802A8F0, (
        "b30+07=02 b30+16=00 b30+18=02 b30+1A=EA b187+12=87 b187+15=61 city_work+30=AC city_work+53=20 "
        "seed+00=5A8DD96C"
    ), gba_battle_apply_fire_arrow, fx.state, fx.actor.id, fx.target.id)
    if not battle_records.fire_0803e8ec(fx.state, *cell):
        raise AssertionError("fire arrow did not set a fire cell")
    if battle_records.fire_arrows_0805b820(fx.state, fx.actor.id) != arrows - 1:
        raise AssertionError("0x0805B84C did not take an arrow from runtime-B +0x18 of the leader")
    if battle_records.readiness_0805b044(fx.state, fx.actor.id) != 0 or not battle_records.ended_0805c15c(fx.state, fx.actor.id):
        raise AssertionError("0x0802A8F0 did not end the turn of the unit (0x0805C194)")
    _assert_target_lost_troops("fire arrow", fx.target_unit, before_troops)
    _assert_cost_increased("fire arrow", fx.actor, before_cost)

    if not may_use_fire_0802c31c(fx.state, fx.actor.id):
        raise AssertionError("no fire arrows in a field in dry weather")
    battle_records.put_city(fx.state, 0x0D, bytes((3,)))
    if may_use_fire_0802c31c(fx.state, fx.actor.id):
        raise AssertionError("fire arrows in the rain")
    battle_records.put_city(fx.state, 0x0D, bytes((0,)))
    _set_city_work_mode_flag(fx, 0)
    if may_use_fire_0802c31c(fx.state, fx.actor.id):
        raise AssertionError("fire arrows in a castle")

    # Weather 3/4 returns from 0x0802A764 without its probability call or fire
    # write, while the outer handler still performs damage, action-end and the
    # final rand(3)+1 cost call.  This fixture's 700-troop target survives, so
    # 0x0802A2D0 consumes 0x08071468(0x61) between presenters and cost.
    weather_fx = _new_fixture()
    battle_records.put_city(weather_fx.state, 0x0D, b"\x03")
    weather_sequence = _SeqRng((0, 0, 0, 0, 0))
    before_troops = _troops(weather_fx.target_unit)
    _dealt(weather_sequence, gba_battle_apply_fire_arrow, weather_fx.state, weather_fx.actor.id, weather_fx.target.id)
    if (
        tuple(weather_sequence.uppers) != (40, 1, 1, 100, 3)
        or any(battle_records.fire_0803e8ec(weather_fx.state, cell % 20, cell // 20) for cell in range(220))
        or battle_records.readiness_0805b044(weather_fx.state, weather_fx.actor.id) != 0
    ):
        raise AssertionError(f"0x0802A764 in the rain draws {weather_sequence.uppers}")
    _assert_target_lost_troops("fire arrow in the rain", weather_fx.target_unit, before_troops)

    # When the exact +0x32/+0x33 marker is adjacent, 0x0803E518 forces chance
    # 100.  Success runs 0x0802A6D0 over directions 0..6 and 0x0803E5D0 clears
    # both the marker and current-city-work +0x13 bit 0.
    marker_fx = _new_fixture(target_defender_soldiers=5000)
    marker_raw = bytearray(marker_fx.battle.gba_current_city_work_raw)
    marker_raw[0x0C] = 3
    marker_raw[0x0D] = 0
    marker_raw[0x10] = 1
    marker_raw[0x13] |= 1
    marker_raw[0x32] = marker_fx.target_unit.x
    marker_raw[0x33] = marker_fx.target_unit.y
    marker_fx.battle.gba_current_city_work_raw = bytes(marker_raw)
    marker_sequence = _SeqRng((0, 0, 0, 99, 0, 0))
    marker = battle_records.cell_0805a780(marker_fx.state, marker_fx.target.id)
    around = {step[:2] for direction in range(7) if (step := battle_records.step_0803f7b8(marker_fx.state, *marker, direction))[2]}
    _dealt(marker_sequence, gba_battle_apply_fire_arrow, marker_fx.state, marker_fx.actor.id, marker_fx.target.id)
    marker_after = marker_fx.battle.gba_current_city_work_raw
    burning = {(cell % 20, cell // 20) for cell in range(220) if battle_records.fire_0803e8ec(marker_fx.state, cell % 20, cell // 20)}
    if (
        tuple(marker_sequence.uppers) != (40, 1, 1, 100, 100, 3)
        or marker not in burning
        or len(burning) < 2
        or not burning <= around
        or tuple(marker_after[0x32:0x34]) != (0xFF, 0xFF)
        or marker_after[0x13] & 1
    ):
        raise AssertionError(f"0x0802A764 beside the brushwood {marker}: draws {marker_sequence.uppers}, fires {sorted(burning)}")


def audit_taunt() -> None:
    """``0x08032A54``: 0x080327DC lets the wisest of both units answer each other; the loser's side loses courage."""
    for seed, changes in ((1, "b30+07=05 b30+16=00 b30+1A=AA b187+15=61 seed+00=2C32BD0A"), (13, "b30+07=05 b30+16=00 b30+1A=AA b187+15=60 seed+00=281EDD4C")):
        fx = _new_fixture(castle=True)
        fx.actor.battle_runtime_b14 = fx.target.battle_runtime_b14 = 70
        rng.set_seed32(seed)
        _same_as_rom(0x08032A54, changes, battle_orders_module.insult_08032a54, fx.state, fx.actor.id, fx.target.id)
    # 0x08032A94: the player points at the enemy; without an answer nobody is insulted
    for cell in (fx.target_unit.x + 20 * fx.target_unit.y, 0xFFFF):
        fx = _new_fixture(castle=True)
        fx.battle.current_selected_officer_id = fx.actor.id
        before_cost = _cost(fx.actor)
        returned, asked = _with_player((cell,), battle_orders_module.taunt_08032a94, fx.state)
        if returned != 0 or len(asked) != 1 or (_cost(fx.actor) > before_cost) != (cell != 0xFFFF):
            raise AssertionError(f"0x08032A94 with the cell {cell}: {returned}, effort {before_cost} -> {_cost(fx.actor)}, {asked}")


def audit_taunt_0803f000_gate() -> None:
    """``0x0803F000``: insults are for a castle only, in the menu ``0x08032C24`` of the player as with the computer (``0x0802528C``)."""
    fx = _new_fixture()
    target = fx.target.id
    for mode_flag in (0, 1):
        _set_city_work_mode_flag(fx, mode_flag)
        _estimated(fx, fx.actor, (target,), strength=250)
        _set_round(fx.state, 100)
        picked = _dealt(_SeqRng((99, 0)), battle_loop_module.whom_to_insult_0802528c, fx.state, fx.actor.id)
        shown = 6 in battle_player_module.own_orders_08032c24(fx.state, fx.actor.id)
        if shown != (mode_flag == 0) or picked != (target if mode_flag == 0 else 0xFFFF):
            raise AssertionError(f"0x0803F000 with the flag {mode_flag}: the order is shown {shown}, the computer picks {picked}")


def _defection_case(*, loyalty: int, word08: int = 0, promised: bool = False) -> tuple[BattleFixture, Any]:
    """An enemy officer who is not the ruler; ``word08`` is runtime-B +0x08: 8 planted, 0x100 has promised to come over."""
    fx = _new_fixture(defender_count=2)
    officer, _unit = fx.defenders[1]
    officer.loyalty = loyalty
    commands_module._gba_b_put(fx.state, officer.id, 0x01, fx.actor.force_id if promised else 0xFF)
    officer.runtime_flags = word08
    return fx, officer


def audit_defection() -> None:
    """``0x08031268`` 1 planted, 2 keeps his promise, 3 talked round; then ``0x08031B1C`` moves him over."""
    for seed, given, changes in (
        (0, {"loyalty": 95, "word08": 0x08, "promised": True}, (
            "a16+08=641601 a16+10=44 b16+00=FFFF b16+08=00 b16+16=00 b16+1A=8901 b30+07=03 b30+0C=1000 b30+16=00 b30+1A=EA b187+0C=FFFF force1+0C=5D "
            "city_work+2E=E8030000 seed+00=3930 0200FE9C=01 0200FEA8=5D"
        )),
        (0, {"loyalty": 95, "word08": 0x100, "promised": True}, (
            "a16+08=621601 a16+10=44 b16+01=FF b16+09=00 b16+16=00 b16+1A=8901 b30+07=03 b30+0C=1000 b30+16=00 b30+1A=EA b187+0C=FFFF force1+0C=5D "
            "city_work+2E=E8030000 seed+00=DF2704A7 0200FE9C=01 0200FEA8=5D"
        )),
        (0, {"loyalty": 30}, (
            "a16+08=5D1601 a16+10=44 b16+16=00 b16+1A=8901 b30+07=03 b30+0C=1000 b30+16=00 b30+1A=EA b187+0C=FFFF force1+0C=5D city_work+2E=E8030000 "
            "seed+00=DF2704A7 0200FE9C=01 0200FEA8=5D"
        )),
    ):
        fx, officer = _defection_case(**given)
        rng.set_seed32(seed)
        came = _same_as_rom(
            0x08031CA8, changes, battle_orders_module.persuade_08031ca8, fx.state, fx.actor.id, officer.id,
        )
        if came != 1 or officer.force_id != fx.actor.force_id or officer.id not in commands_module._gba_battle_ring(fx.state, 0):
            raise AssertionError(f"0x08031B1C left {officer.id} with force {officer.force_id}")

    # A unit of one officer whose ruler he is cannot be persuaded: 0x08031F3C gives 2 and nothing is drawn, only the turn ends.
    fx = _new_fixture()
    if battle_orders_module.no_persuasion_08031f3c(fx.state, fx.target.id) != 2:
        raise AssertionError("0x08031F3C lets the ruler alone in his unit be persuaded")
    if _same_as_rom(0x08031CA8, "b30+07=01 b30+16=00 b30+1A=EA", battle_orders_module.persuade_08031ca8, fx.state, fx.actor.id, fx.target.id) != 0:
        raise AssertionError("0x08031CA8 persuaded a ruler")


def audit_defection_promise_broken() -> None:
    """``0x080313B0``: three of four promises are kept; ``0x08031D1A`` forgets the others: +0x01, +0x08 bits 0x170."""
    fx, officer = _defection_case(loyalty=95, word08=0x0170, promised=True)
    force = officer.force_id
    rng.set_seed32(11)
    came = _same_as_rom(
        0x08031CA8, "b16+01=FF b16+08=0000 b30+07=01 b30+16=00 b30+1A=EA seed+00=E88E85D3", battle_orders_module.persuade_08031ca8, fx.state, fx.actor.id, officer.id,
    )
    if came != 0 or officer.force_id != force:
        raise AssertionError(f"0x08031CA8 lost {officer.id} to force {officer.force_id}")
    raw = officer.gba_runtime_b_raw_record
    if raw[1] != 0xFF or raw[8:10] != bytes(2):
        raise AssertionError(f"0x08031D1A left {raw.hex()}")


def audit_auto_targeted_defection_promise_broken_08031ca8() -> None:
    """``0x08022EE4`` picks the officer with the promise (``0x08024C40``) and ``0x08031CA8`` finds it forgotten."""
    m = battle_loop_module
    fx, officer = _defection_case(loyalty=95, word08=0x0170, promised=True)
    state, actor, force = fx.state, fx.actor.id, officer.force_id
    _estimated(fx, fx.actor)
    planted, promised = m._our_man(state, actor, m.mole_08008f24), m._our_man(state, actor, m.promised_08008f4c)
    if (planted, promised) != (0xFFFF, officer.id):
        raise AssertionError(f"0x08024C40 did not find the promise: {planted} {promised}")
    asked, persuade = [], battle_orders_module.persuade_08031ca8
    rng.set_seed32(11)
    with _instead(battle_orders_module, persuade_08031ca8=lambda state, *given: asked.append(given) or persuade(state, *given)):
        if not m.persuades_08022ee4(state, actor) or asked != [(actor, officer.id)] or officer.force_id != force:
            raise AssertionError(f"0x08031CA8 forgotten promise: {asked}, force {officer.force_id}")


def audit_false_report() -> None:
    fx = _new_fixture()
    before_cost = _cost(fx.actor)
    battle_orders_module.false_report_08056858(fx.state, fx.actor.id, fx.target.id)
    _assert_cost_increased("false report", fx.actor, before_cost)


def audit_friendly_fire() -> None:
    def _prepare() -> BattleFixture:
        fx = _new_fixture(defender_count=2)
        _place_unit(fx.state, fx.defenders[1][0], 7, 5, troops=700, unit_type=1)
        for defender, _unit in fx.defenders:
            _set_ability(defender, intelligence=0)
            defender.battle_runtime_b14 = 0
            defender.battle_runtime_b15 = 0
        # 0x080534B0 uses max 0x08006BAC on the 0x0804DBA0 capable list, then +50.
        # Zero actor-side intelligence so chance_base stays 50 against zeroed defenders.
        for member in battle_records.crew(fx.state, fx.actor.id):
            _set_ability(fx.state.get_officer(member), intelligence=0)
        return fx

    # 0x080534B0 gives 50 for both; the roll 0 sets them against each other (0x0804D5A8), the roll 81 only costs effort.
    for seed, changes in ((0, "b16+12=CC01 b30+07=03 b30+16=00 b30+1A=EA b187+12=DF01 seed+00=BCC4CCB2"), (11, "b30+07=01 b30+16=00 b30+1A=EA seed+00=01B9D830")):
        fx = _prepare()
        rng.set_seed32(seed)
        _same_as_rom(
            0x08053610, changes, battle_orders_module.friendly_fire_08053610, fx.state,
            fx.actor.id, fx.defenders[1][0].id,
        )
    fx = _prepare()
    before_cost = _cost(fx.actor)
    battle_orders_module.friendly_fire_08053610(fx.state, fx.actor.id, fx.defenders[1][0].id)
    _assert_cost_increased("friendly fire", fx.actor, before_cost)

    # 0x080534B0: the wits 82 of the knowing against the wits 67, the training 55 and the courage 45 of the target; difficulty 3.
    fx = _prepare()
    knowing, target = fx.actor, fx.defenders[1][0]
    knowing.gba_runtime_a_capability_flags = 1 << 18
    _set_ability(knowing, intelligence=82)
    _set_ability(target, intelligence=67)
    target.battle_runtime_b14 = 55
    target.battle_runtime_b15 = 45
    fx.state.write(0x02013502, bytes((fx.state.read(0x02013502, 1)[0] & ~0x60 | 3 << 5,)))  # 0x08070CE4: the difficulty
    rng.set_seed32(3)
    _same_as_rom(0x08053610, "b30+07=01 b30+16=00 b30+1A=EA seed+00=B9E5C31B", battle_orders_module.friendly_fire_08053610, fx.state, knowing.id, target.id)


def audit_friendly_fire_propagated_list() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=3)
    center_x, center_y = 10, 5
    around = _neighbor_cells(fx.battle, center_x, center_y)
    for cell in ((center_x, center_y), *around):
        _set_low_tag(fx.battle, *cell, 1)

    target_off = fx.defenders[0][0]
    victim_a_off = fx.defenders[1][0]
    victim_b_off = fx.defenders[2][0]
    enemy_off = fx.attackers[1][0]
    _place_unit(fx.state, target_off, center_x, center_y, troops=700, unit_type=1)
    _place_unit(fx.state, victim_a_off, *around[0], troops=700, unit_type=1)
    _place_unit(fx.state, victim_b_off, *around[3], troops=0, unit_type=1)
    _place_unit(fx.state, enemy_off, *around[1], troops=700, unit_type=1)

    rng.set_seed32(0)
    expected_order = gba_battle_route_direction_order(rng)
    if expected_order != (5, 4, 3, 1, 2, 6):
        raise AssertionError(f"propagated-list exact direction stream mismatch: {expected_order}")
    expected_ids_by_direction = {
        1: victim_a_off.id,
        4: victim_b_off.id,
    }
    expected_ids = tuple(
        expected_ids_by_direction[direction]
        for direction in expected_order
        if direction in expected_ids_by_direction
    )
    if expected_ids != (victim_b_off.id, victim_a_off.id):
        raise AssertionError(f"propagated-list audit seed does not invert victim order: {expected_order}")

    rng.set_seed32(0)
    listed = battle_records.friends_0804d5a8(fx.state, target_off.id, True)
    if listed != list(expected_ids):
        raise AssertionError(f"0x0804D5A8 lists {listed}, the directions {expected_order} give {expected_ids}")


def audit_confusion() -> None:
    fx = _new_fixture()
    _set_auto_trick_intelligence(fx.state, fx.target, 0)
    before_cost = _cost(fx.actor)
    battle_orders_module.confuse_08053094(fx.state, fx.actor.id, fx.target.id)
    _assert_cost_increased("confusion", fx.actor, before_cost)


def _two_beside(map_class: int) -> BattleFixture:
    """In the field two enemies stand beside the unit, the first dull and without courage, the second not."""
    fx = _new_fixture(defender_count=2)
    (dull, _unit), (bright, _other) = fx.defenders
    around = _neighbor_cells(fx.battle, fx.target_unit.x, fx.target_unit.y)
    beside = next(cell for cell in _neighbor_cells(fx.battle, fx.actor_unit.x, fx.actor_unit.y) if cell in around)
    _place_unit(fx.state, bright, *beside, troops=700, unit_type=1)
    for officer, wits in ((dull, 0), (bright, 100)):
        _set_auto_trick_intelligence(fx.state, officer, wits)
        officer.battle_runtime_b14 = officer.battle_runtime_b15 = wits
    _set_city_work_mode_flag(fx, 1)
    battle_records.put_city(fx.state, 0x0C, bytes((map_class,)))
    _set_mode_byte(fx.state, 0)
    fx.battle.current_selected_officer_id = fx.actor.id
    _estimated(fx, fx.actor)
    return fx


def _takes_the_duller(fx: BattleFixture, address: int, seed: int, changes: str, picker: Callable[..., int], targets_of: Callable[..., list[int]]) -> None:
    actor, enemies = fx.actor.id, [officer.id for officer, _unit in fx.defenders]
    rng.set_seed32(seed)
    picked = _same_as_rom(address, changes, picker, fx.state, actor)
    if picked != enemies[0] or sorted(targets_of(fx.state, actor)) != sorted(enemies):
        raise AssertionError(f"0x{address:08X} did not take the duller enemy: {picked} of {targets_of(fx.state, actor)}")


def audit_confusion_auto_picker_callback() -> None:
    _takes_the_duller(
        _two_beside(0x03), 0x080250C4, 8, "seed+00=02FE953B 0200EFC8=1E 0200EFFA=1E005F 0200FA42=1E", battle_loop_module.whom_to_confuse_080250c4,
        battle_orders_module.confusion_targets_08052d90)


def audit_chain() -> None:
    fx = _new_fixture()
    _set_auto_trick_intelligence(fx.state, fx.target, 0)
    before_cost = _cost(fx.actor)
    battle_orders_module.chain_08055b3c(fx.state, fx.actor.id, fx.target.id)
    _assert_cost_increased("chain", fx.actor, before_cost)


def audit_chain_auto_picker_callback() -> None:
    _takes_the_duller(
        _two_beside(0x13), 0x08025160, 0, "seed+00=F2C73C09 0200EFC8=1E 0200EFFA=1E005F 0200FA42=1E", battle_loop_module.whom_to_chain_08025160, battle_orders_module.chain_targets_080558fc)


def audit_fire_clear() -> None:
    """``0x080311A4``: a quarter of the unit's best leadership and intelligence, training and courage, against rand(100)."""
    for seed, changes in ((0, "b30+16=00 b30+1A=EA city_work+50=00 seed+00=3930"), (15, "b30+16=00 b30+1A=EA seed+00=9CC89EDA")):
        fx = _new_fixture()
        fx.actor.battle_runtime_b14 = fx.actor.battle_runtime_b15 = 90
        fx.battle.current_selected_officer_id = fx.actor.id
        battle_records.burn_0803e968(fx.state, fx.actor_unit.x, fx.actor_unit.y, True)
        rng.set_seed32(seed)
        _same_as_rom(0x080311A4, changes, battle_orders_module.put_out_fire_080311a4, fx.state)
    fx = _new_fixture()
    battle_records.burn_0803e968(fx.state, fx.actor_unit.x, fx.actor_unit.y, True)
    fx.battle.current_selected_officer_id = fx.actor.id
    battle_orders_module.put_out_fire_080311a4(fx.state)
    if battle_records.readiness_0805b044(fx.state, fx.actor.id) != 0:
        raise AssertionError("0x080311A4 costs the whole turn")


def _other_side_acts(fx: BattleFixture) -> tuple[int, list[int]]:
    """The rest of one round as ``0x0804CD3C`` runs it: the modes of the side that marched act, then ``0x08034D8C``.

    Whether the battle is over, and the addresses of the functions the acting modes entered.
    """
    state, entered = fx.state, []
    battle_loop_module.gba_battle_set_turn_table_0804cbd4(state)
    for mode in state.gba_work_0200f724_raw.split(b"\xFF")[0]:
        _set_mode_byte(state, mode)
        if mode > 2:
            battle_loop_module._mode_lights_up_0804c818(state)
            over, seen = _entered(battle_loop_module.computer_moves_08023780, state)
            entered += seen
            if over:
                return 1, entered
        battle_loop_module.gba_battle_taiki_kaifuku_0804c990(state)
        battle_loop_module.gba_battle_taiki_fire_0804cb40(state)
        if battle_loop_module.gba_battle_result_conversion_0804ae20(state):
            return 1, entered
    battle_loop_module.gba_battle_everyturn2_round_tail_08034d8c(state)
    return 0, entered


def audit_root_precheck_self_preservation_escape() -> None:
    """A weak unit goes out of the way: ``0x08022B60``, ``0x08025F30`` and ``0x08030F44``, and no enemy stands beside it then."""
    fx = _new_fixture()
    target = fx.target.id
    _set_round(fx.state, 4)
    _place_unit(fx.state, fx.target, fx.target_unit.x, fx.target_unit.y, troops=100, unit_type=1)
    here = battle_records.cell_0805a780(fx.state, target)
    _over, entered = _other_side_acts(fx)
    if [at for at in entered if at in (0x08022B60, 0x08025F30, 0x08030F44, 0x0802646C)] != [0x08022B60, 0x08025F30, 0x08030F44]:
        raise AssertionError(f"0x08022B60 did not lead to 0x08025F30: {[hex(at) for at in entered]}")
    if (
        battle_records.cell_0805a780(fx.state, target) == here or battle_records.enemies_0804d658(fx.state, target, False)
        or sorted(fx.battle.direction_priority_atlas[0]) != [1, 2, 3, 4, 5, 6]
    ):
        raise AssertionError(f"0x08025F30 went from {here} to {battle_records.cell_0805a780(fx.state, target)}")


def audit_battle_ai_precontact_movement_group_080254c4_0802dab4() -> None:
    m = battle_loop_module
    map_cells = m.GBA_BATTLE_MAP_CELLS

    def set_template(cells: tuple[tuple[int, int], ...]) -> None:
        m.GBA_BATTLE_MAP_CELLS = battle_records.GBA_BATTLE_MAP_CELLS = cells  # in the ROM the zeros of the table 0x081E3780

    def flat_castle(*units: tuple[str, int, int, int, int]) -> BattleFixture:
        """The castle of a class 3 with a gate of 1 on flat ground; the units as (side, x, y, men, kind)."""
        fx = _new_fixture()
        battle_records.put_city(fx.state, 0x0C, bytes((3,)))
        _set_city_work_mode_flag(fx, 0)
        _set_gate_state(fx, 1)
        fx.battle.terrain_low_layer = bytes([1] * GBA_BATTLE_CELL_COUNT)
        fx.battle.terrain_high_layer = fx.battle.terrain_raw_layer = bytes(GBA_BATTLE_CELL_COUNT)
        for name, x, y, men, kind in units:
            _place_unit(fx.state, getattr(fx, name), x, y, troops=men, unit_type=kind)
        return fx

    def cell_with_a_step(
        fx: BattleFixture, direction: int, taken: set[tuple[int, int]], *, min_y: int = 0, apart: tuple[int, int, int] | None = None,
    ) -> tuple[tuple[int, int], tuple[int, int]]:
        """The first free cell of the map with a neighbour in the direction, and that; ``apart``: so far from the cell x, y."""
        low = fx.battle.terrain_low_layer
        for y in range(min_y, GBA_BATTLE_HEIGHT):
            for x in range(GBA_BATTLE_WIDTH):
                if (x, y) in taken or not battle_route_module.gba_battle_route_valid_cell(x, y) or apart and gba_battle_hex_distance(x, y, *apart[:2]) != apart[2]:
                    continue
                step = gba_battle_project_neighbor(low, x, y, direction)
                if step and step not in taken:
                    return (x, y), step
        raise AssertionError(f"no free cell with a step in direction {direction}")

    # 0x0802CEFC goes through the zeros of the table 0x081E3780 row by row and draws chance(50) only between equally near cells.
    try:
        tie_fx = flat_castle()
        origin = (8, 5)
        cells = tuple(sorted(_neighbor_cells(tie_fx.battle, *origin)[:2], key=lambda cell: (cell[1], cell[0])))
        for listed, values, wanted in ((cells, (49,), cells[1]), (cells, (50,), cells[0]), ((), (), (0xFF, 0xFF))):
            set_template(listed)
            sequence = _SeqRng(values)
            found = _dealt(sequence, battle_records.nearest_cell_0802cefc, tie_fx.state, *origin, lambda _x, _y: True)
            if found != wanted or sequence._index != len(values):
                raise AssertionError(f"0x0802CEFC among {listed} with the draw {values}: {found}")

        walked: list[tuple[int, int, int]] = []
        answer = [1]

        def walks(_state: Any, officer: int, x: int, y: int) -> int:
            walked.append((officer, x, y))
            return answer[0]

        def goes(fx: BattleFixture, name: str, order: Callable[..., bool], *args: int) -> tuple[bool, list[tuple[int, int]]]:
            """Whether the unit goes, and where ``0x08030F44`` was told to go."""
            officer = getattr(fx, name).id
            walked.clear()
            went = order(fx.state, officer, *args)
            if any(who != officer for who, _x, _y in walked):
                raise AssertionError(f"{order.__name__} moves {walked}, not {officer}")
            return went, [(x, y) for _who, x, y in walked]

        with _instead(m, walks_08030f44=walks):
            # 0x080254C4 -> 0x0802D488: the nearest cell below a wall 0x0C; the men of the enemy above it count a hundredth more.
            under = flat_castle(("actor", 2, 5, 700, 0))
            cell, wall = cell_with_a_step(under, 1, {(2, 5)}, min_y=4)
            _place_unit(under.state, under.target, cell[0], max(1, cell[1] - 2), troops=700, unit_type=1)
            _set_low_tag(under.battle, *wall, 0x0C)
            far = gba_battle_hex_distance(2, 5, *cell)
            other = next(
                (x, y) for y in range(4, GBA_BATTLE_HEIGHT) for x in range(cell[0] + 1, GBA_BATTLE_WIDTH)
                if battle_route_module.gba_battle_route_valid_cell(x, y) and gba_battle_hex_distance(2, 5, x, y) == far + 5 and (x, y - 1) != wall)
            _set_low_tag(under.battle, *_cell_beside(under.battle, *other, 1), 0x0C)
            for listed, men, answer[0], wanted in (
                ((cell,), 700, 1, (True, [cell])), ((cell,), 700, 0, (False, [cell])), ((), 700, 1, (False, [])),
                ((cell, other), 700, 1, (True, [other])), ((cell, other), 400, 1, (True, [cell])),
            ):
                set_template(listed)
                battle_records.put(under.state, under.target.id, 0x12, men)
                if goes(under, "actor", m.goes_under_the_wall_080254c4) != wanted:
                    raise AssertionError(f"0x080254C4 among {listed} with {men} men above the first one is not {wanted}")
            answer[0] = 1

            # 0x080255E8 -> 0x0802D6A0: one of the garrison on the wall 0x0A; on the upper edge a bridge cell 0x0F itself will do.
            bridge = flat_castle(("actor", 5, 5, 700, 0))
            _set_low_tag(bridge.battle, 5, 5, 0x0A)
            _set_low_tag(bridge.battle, 10, 0, 0x0F)
            set_template(((10, 0),))
            if goes(bridge, "actor", m.goes_to_a_bridge_080255e8) != (True, [(10, 0)]):
                raise AssertionError(f"0x080255E8 goes to {walked}, not to the bridge at the edge")

            # 0x08025738 -> 0x0802D8A0: one who can throw rocks goes to one of the free cells 0x0B of the raw layer, rand(count).
            rocks = flat_castle(("actor", 4, 5, 700, 0))
            _set_low_tag(rocks.battle, 4, 5, 0x0A)
            rocks.actor.gba_runtime_a_capability_flags = 1 << 17
            _set_raw_tag(rocks.battle, 12, 4, 0x0B)
            set_template(((12, 4),))
            sequence = _SeqRng((0,))
            if _dealt(sequence, goes, rocks, "actor", m.goes_to_the_rocks_08025738) != (True, [(12, 4)]) or sequence._index != 1:
                raise AssertionError(f"0x08025738 goes to {walked} after {sequence._index} draws")

            # 0x0802583C: only the attackers; a ram looks from its second cell, but is told to go to the cell of 0x0802D2E4 itself.
            gate = flat_castle(("actor", 3, 5, 700, 5), ("target", 15, 5, 700, 5))
            way = battle_records.engine_way(gate.state)
            cell, step = cell_with_a_step(gate, way, {(3, 5), (15, 5)})
            _set_low_tag(gate.battle, *cell, 0x0A)
            _set_raw_tag(gate.battle, *cell, 0x0A)
            _set_low_tag(gate.battle, *step, 1)
            set_template((cell,))
            for name, wanted in (("actor", (False, [])), ("target", (True, [cell]))):
                if goes(gate, name, m.goes_to_the_gate_0802583c) != wanted:
                    raise AssertionError(f"0x0802583C of the {name} is not {wanted}: {walked}")
            edge = flat_castle(("actor", 3, 5, 700, 1), ("target", 0, 8, 8000, 5))
            _set_low_tag(edge.battle, 8, 0, 0x0A)
            _set_raw_tag(edge.battle, 8, 0, 0x0A)
            set_template(((8, 0),))
            if gba_battle_project_neighbor(edge.battle.terrain_low_layer, 8, 0, way, mode=1):
                raise AssertionError("the cell 8, 0 has a neighbour for the second cell of the ram")
            if goes(edge, "target", m.goes_to_the_gate_0802583c) != (True, [(8, 0)]):
                raise AssertionError(f"0x0802583C goes to {walked}, not to the cell without a neighbour")
            layers = flat_castle()  # 0x0803DEA8 reads the raw layer 0x0200F960, not the low one
            _set_low_tag(layers.battle, 4, 4, 0x0A)
            _set_raw_tag(layers.battle, 5, 5, 0x0A)
            if (m.beside_the_gate_0803dea8(layers.state, 4, 4), m.beside_the_gate_0803dea8(layers.state, 5, 5)) != (False, True):
                raise AssertionError("0x0803DEA8 does not read the raw layer")

            # 0x08025968 -> 0x0802DAB4: twice the distance and rand(3) into the grid 0x0200F03C, 0 for a cell where somebody stands;
            # against a target on a wall 0x0A it is the square of the distance and of the height.
            def catapult(*cells_of_the_actor: tuple[int, int]) -> tuple[BattleFixture, tuple[int, int], tuple[int, int]]:
                fx = flat_castle(("actor", 2, 5, 700, 6), ("target", 8, 5, 700, 1))
                _set_low_tag(fx.battle, 8, 5, 0x0A)
                cell, step = cell_with_a_step(fx, battle_records.engine_way(fx.state), {(2, 5), (8, 5)}, apart=(8, 5, 3))
                _set_high_metric(fx.battle, *cell, 1)
                fx.battle.route_score_grid = (0x1234,) * GBA_BATTLE_CELL_COUNT
                return fx, cell, step

            stones, cell, step = catapult()
            _set_occupancy_officer_cells(stones.battle, stones.actor.id, ((2, 5),))
            set_template(((2, 5), cell))
            before = bytes(stones.state.memory)
            sequence = _SeqRng((2,))
            went = _dealt(sequence, goes, stones, "actor", m.goes_to_shoot_08025968, stones.target.id)
            grid = [0x1234] * GBA_BATTLE_CELL_COUNT
            grid[gba_battle_cell_index(2, 5)], grid[gba_battle_cell_index(*cell)] = 0, 2 * (3 * 3 + 1) + 2
            if went != (True, [step]) or sequence._index != 1 or list(stones.battle.route_score_grid) != grid:
                raise AssertionError(f"0x08025968 goes to {walked}, not to {step}")
            stones.battle.route_score_grid = (0x1234,) * GBA_BATTLE_CELL_COUNT
            _unchanged("0x0802DAB4 outside the grid", before, stones.state)

            behind, cell, _step = catapult()  # the second cell of the catapult is taken too
            _set_occupancy_officer_cells(behind.battle, behind.actor.id, ((2, 5), cell))
            set_template((cell,))
            found = _dealt(_SeqRng(()), m.cell_to_shoot_from_0802dab4, behind.state, behind.target.id)
            if found != (0xFF, 0xFF) or behind.battle.route_score_grid[gba_battle_cell_index(*cell)] != 0:
                raise AssertionError(f"0x0802DAB4 takes the cell {found} where the catapult itself stands")
    finally:
        set_template(map_cells)


def audit_battle_ai_escape_step_cost_and_route_080259ec_08025f30() -> None:
    m = battle_loop_module
    left_up = (5, 3)  # the neighbour of (6, 4) in direction 6

    def beside(**kwargs: Any) -> BattleFixture:
        fx = _new_fixture(**kwargs)
        _set_mode_byte(fx.state, 0)
        _clear_occupancy_grid(fx.battle)
        if _cell_beside(fx.battle, 6, 4, 6) != left_up:
            raise AssertionError("the direction 6 leads somewhere else")
        return fx

    def cost(fx: BattleFixture, way: int = 6, steps: int = 8) -> int:
        return m.step_away_080259ec(fx.state, fx.actor.id, 6, 4, way, steps)

    # 0x080259EC: 3 for the free cell; 0xFF for the unit's own cell, for too few steps, for fire and for an enemy there or beside it.
    fx = beside()
    if (cost(fx), cost(fx, steps=3), cost(fx, steps=2), cost(fx, way=0)) != (3, 3, 0xFF, 0xFF):
        raise AssertionError(f"0x080259EC of a free cell: {cost(fx)} {cost(fx, steps=3)} {cost(fx, steps=2)} {cost(fx, way=0)}")
    battle_records.burn_0803e968(fx.state, *left_up, True)
    if cost(fx) != 0xFF:
        raise AssertionError("0x080259EC goes into the fire")
    fx = beside()
    there = _cell_beside(fx.battle, 6, 4, 4)
    before = cost(fx, way=4)
    _set_occupancy_officer_cells(fx.battle, fx.target.id, (there,))
    if before == 0xFF or cost(fx, way=4) != 0xFF:
        raise AssertionError(f"0x080259EC goes where an enemy stands, {before} before")
    fx = beside()
    landing = _cell_beside(fx.battle, 6, 4, 3)
    before = cost(fx, way=3)
    _place_unit(fx.state, fx.target, *_cell_beside(fx.battle, *landing, 4), troops=700, unit_type=0)
    if before == 0xFF or cost(fx, way=3) != 0xFF:
        raise AssertionError(f"0x080259EC goes where an enemy stands beside the cell, {before} before")

    # One more past a comrade, and past the second cell of the unit itself.
    fx = beside(attacker_count=2)
    _place_unit(fx.state, fx.attackers[1][0], *left_up, troops=700, unit_type=0)
    if cost(fx) != 4:
        raise AssertionError(f"0x080259EC past a comrade costs {cost(fx)}")
    fx = beside()
    _place_unit(fx.state, fx.actor, 6, 4, troops=700, unit_type=6)
    _set_occupancy_officer_cells(fx.battle, fx.actor.id, ((6, 4), left_up))
    if cost(fx) != 4 or battle_records.cell_0805a780(fx.state, fx.actor.id) != (6, 4):
        raise AssertionError(f"0x080259EC past its own second cell costs {cost(fx)}")

    # Brushwood 5 stops horsemen only, a bridge 0x0F those who cannot open a gate, 0x0E everybody (0x0802E2A4: 0xFF).
    for ground, kind, in_the_field, steps, passes in (
        (5, 1, 0, 8, False), (5, 0, 0, 8, True), (0x0F, 0, 1, 8, False), (0x0E, 0, 0, 8, False), (0x0E, 0, 0, 0xFF, False),
    ):
        fx = beside()
        _place_unit(fx.state, fx.actor, 6, 4, troops=700, unit_type=kind)
        _set_city_work_mode_flag(fx, in_the_field)
        _set_low_tag(fx.battle, *left_up, ground)
        if (cost(fx, steps=steps) != 0xFF) is not passes:
            raise AssertionError(f"0x080259EC of kind {kind} onto the ground {ground:X}: {cost(fx, steps=steps)}")

    # 0x08025F30: a unit in the fire on a lake stays before anything is drawn.
    early = _new_fixture()
    _set_mode_byte(early.state, 0)
    battle_records.put_city(early.state, 0x0C, bytes((0x13,)))
    _set_city_work_mode_flag(early, 1)
    battle_records.burn_0803e968(early.state, early.actor_unit.x, early.actor_unit.y, True)
    ways, sequence = early.battle.direction_priority_atlas, _SeqRng((0, 1, 2, 3, 4, 5))
    if _dealt(sequence, m.moves_away_08025f30, early.state, early.actor.id) or sequence._index or early.battle.direction_priority_atlas != ways:
        raise AssertionError(f"0x08025F30 in the fire on a lake drew {sequence._index} times")

    def open_field() -> BattleFixture:
        fx = _new_fixture()
        _set_mode_byte(fx.state, 0)
        fx.battle.terrain_low_layer = bytes([1] * GBA_BATTLE_CELL_COUNT)
        _place_unit(fx.state, fx.actor, 5, 5, troops=700, unit_type=0)
        _place_unit(fx.state, fx.target, 15, 5, troops=700, unit_type=0)
        fx.battle.current_selected_officer_id = fx.actor.id
        return fx

    # The first step takes the directions as they were drawn, the later ones the row of the first direction taken.
    route = open_field()
    step, taken = m.step_away_080259ec, []

    def told(state: Any, officer: int, x: int, y: int, way: int, steps: int) -> int:
        answer = step(state, officer, x, y, way, steps)
        if answer != 0xFF:
            taken.append((x, y, way, steps, answer))
        return answer

    with _instead(m, step_away_080259ec=told):
        went = _dealt(
            _SeqRng((5, 4, 3, 2, 1, 0) + (0, 1, 2, 3, 4, 5) * 60), _same_as_rom, 0x08025F30, "b30+0A=0304 b30+16=00 b30+1A=E8 battle_work+BC=1E00 battle_work+E8=FFFF 0200EFD0=060504030201 0200F03C=87*0C2943C8 0200F094=37*8A14B3FB 0200F0BA=03 "
                "0200F0BC=06 0200F0BE=06 0200F0C0=33*309382D1 0200F0E4=03 0200F0E6=06 0200F0E8=33*309382D1 0200F10A=03 0200F10C=03 0200F10E=230*860582E5 0200F1F8=01 "
                "0200F1FA=01 0200F1FC=0C 0200F204=03 0200F20A=53 0200F20C=3F 0200F20E=54 0200F210=68 0200F212=67 0200F214=66 0200F216=52 0200F218=2B 0200F21A=40 "
                "0200F21C=3E 0200F21E=41 0200F220=55", m.moves_away_08025f30, route.state, route.actor.id)
    if (
        not went or route.battle.direction_priority_atlas[0] != (6, 5, 4, 3, 2, 1) or [row[2:] for row in taken] != [(6, 8, 3), (6, 5, 3)]
        or battle_records.cell_0805a780(route.state, route.actor.id) != (3, 4)
    ):
        raise AssertionError(f"0x08025F30 went {taken}")

    # Without a step only the directions are drawn and 0x08030F44 is not asked; when that answers 0, so does 0x08025F30.
    closed, walked = _new_fixture(), []
    _set_mode_byte(closed.state, 0)
    low = bytearray([0x0E] * GBA_BATTLE_CELL_COUNT)
    low[gba_battle_cell_index(closed.actor_unit.x, closed.actor_unit.y)] = 1
    closed.battle.terrain_low_layer = bytes(low)
    for fx, asked in ((closed, 0), (open_field(), 1)):
        walked.clear()
        sequence = _SeqRng((0, 1, 2, 3, 4, 5))
        with _instead(m, walks_08030f44=_saying(walked, "0x08030F44", 0)):
            if _dealt(sequence, m.moves_away_08025f30, fx.state, fx.actor.id) or len(walked) != asked or sequence._index != 6:
                raise AssertionError(f"0x08025F30 asked 0x08030F44 {len(walked)} times instead of {asked}")


def audit_battle_ai_relocation_selector_apply_080260cc() -> None:
    m = battle_loop_module
    forwards = (1, 2, 3, 4, 5, 6)

    def burning(wind: int, strength: int, *, row: tuple[int, ...] = forwards, ready: int = 8, ground: int = 1) -> BattleFixture:
        """The unit stands on (5, 5) of a level map, the enemy far away; the wind of ``0x0200F450`` +3 and +4, all rows of the directions alike."""
        fx = _new_fixture()
        commands_module._gba_battle_put_0200f450(fx.state, 3, bytes((wind, strength)))
        fx.battle.direction_priority_atlas = (row,) * 7
        fx.battle.terrain_low_layer = bytes([ground] * GBA_BATTLE_CELL_COUNT)
        battle_records.put_city(fx.state, 0x46, bytes(0x1C))
        _place_unit(fx.state, fx.actor, 5, 5, troops=700, unit_type=0)
        _place_unit(fx.state, fx.target, 15, 5, troops=700, unit_type=0)
        battle_records.put(fx.state, fx.actor.id, 0x16, ready, 1)
        fx.battle.current_selected_officer_id = fx.actor.id
        return fx

    def leaves(fx: BattleFixture, sequence: Any = None, walks: int = 1) -> tuple[int, list[tuple[int, int]], list[int]]:
        """What ``0x080260CC`` answers, where ``0x08030F44`` was to go, and the arguments of the blow ``0x08026944``."""
        walked, struck = [], []
        with _instead(m, walks_08030f44=lambda _state, _officer, x, y: walked.append((x, y)) or walks,
                      strikes_beside_08026944=lambda _state, _officer, moves: struck.append(moves)):
            answer = _dealt(sequence or _SeqRng(()), m.leaves_the_fire_080260cc, fx.state, fx.actor.id)
        return answer, walked, struck

    def neighbour(fx: BattleFixture, way: int) -> tuple[int, int]:
        return _cell_beside(fx.battle, 5, 5, way)

    # The wind chooses the row without a draw, a wind that turns (2) draws the first row anew.
    wind = burning(2, 0)
    wind.battle.direction_priority_atlas = tuple(forwards[row - 1:] + forwards[:row - 1] if row else forwards for row in range(7))
    if leaves(wind) != (0, [neighbour(wind, 3)], []):
        raise AssertionError("0x080260CC does not take the row of the wind 2")
    turning, sequence = burning(5, 2), _SeqRng((5, 4, 3, 2, 1, 0))
    if (
        leaves(turning, sequence) != (0, [neighbour(turning, 6)], []) or sequence._index != 6
        or turning.battle.direction_priority_atlas != ((6, 5, 4, 3, 2, 1), *(forwards,) * 6)
    ):
        raise AssertionError(f"0x080260CC with a turning wind: {turning.battle.direction_priority_atlas[0]}")

    # Fire, somebody there, brushwood for a horseman, a bridge, a cell that costs more than the readiness: the sixth direction is left.
    gates = burning(0, 0, ready=3)
    _place_unit(gates.state, gates.actor, 5, 5, troops=700, unit_type=1)
    battle_records.put(gates.state, gates.actor.id, 0x16, 3, 1)
    _set_city_work_mode_flag(gates, 1)
    cells = {way: neighbour(gates, way) for way in forwards}
    battle_records.burn_0803e968(gates.state, *cells[1], True)
    _place_unit(gates.state, gates.target, *cells[2], troops=700, unit_type=0)
    for way, ground in ((3, 5), (4, 0x0F), (5, 4)):
        _set_low_tag(gates.battle, *cells[way], ground)
    for way in (6, 5, 4, 3, 2, 1):  # each obstacle taken away lets the unit go there instead
        if leaves(gates) != (0, [cells[way]], []):
            raise AssertionError(f"0x080260CC does not go to the direction {way}")
        if way == 3:
            _place_unit(gates.state, gates.target, 15, 5, troops=700, unit_type=0)
        elif way == 2:
            battle_records.burn_0803e968(gates.state, *cells[1], False)
        elif way > 3:
            _set_low_tag(gates.battle, *cells[way - 1], 1)

    # A cost of 0xFF is not more than a readiness of 0xFF.
    if leaves(burning(0, 0, ready=0xFF, ground=0x0E))[1] != [neighbour(burning(0, 0), 1)]:
        raise AssertionError("0x080260CC refuses a cost of 0xFF with a readiness of 0xFF")

    # Without a cell it answers the readiness, and only 0xFF lets 0x08022E78 go on.
    for ready in (7, 0xFF):
        nowhere = burning(0, 0, ready=ready)
        for way in forwards:
            battle_records.burn_0803e968(nowhere.state, *neighbour(nowhere, way), True)
        if leaves(nowhere) != (ready, [], []):
            raise AssertionError(f"0x080260CC without a cell and with the readiness {ready}: {leaves(nowhere)}")
        battle_records.burn_0803e968(nowhere.state, 5, 5, True)
        _estimated(nowhere, nowhere.actor)
        if m.out_of_the_fire_08022e78(nowhere.state, nowhere.actor.id) is not (ready == 7):
            raise AssertionError(f"0x08022E78 after the readiness {ready}")

    # A unit that cannot walk strikes with the argument 0, and the answer is 0 all the same.
    if leaves(burning(0, 0), walks=0) != (0, [neighbour(burning(0, 0), 1)], [0]):
        raise AssertionError("0x080260CC does not strike when the unit cannot walk")

    applied = burning(0, 0, row=(3, 1, 2, 4, 5, 6))
    answer = _same_as_rom(0x080260CC, "b30+0A=0606 b30+16=00 b30+1A=E8 battle_work+E8=FFFF battle_work+112=1E00 seed+00=4342913E 0200F03C=213*ED9B894E 0200F112=03 0200F114=35*6D7D7875 "
        "0200F13A=03 0200F13C=37*FA7E4774 0200F162=146*988376B8 0200F1F8=01 0200F1FA=01 0200F1FC=0C 0200F20A=7E 0200F20C=6A 0200F20E=6B 0200F210=7F 0200F212=92 "
        "0200F214=7D", m.leaves_the_fire_080260cc, applied.state, applied.actor.id)
    if answer != 0:
        raise AssertionError(f"0x080260CC answers {answer} after the way")


def audit_battle_ai_shared_attack_wrapper_08026944() -> None:
    m = battle_loop_module

    def strikes(fx: BattleFixture, moves: int = 1) -> bool:
        return m.strikes_beside_08026944(fx.state, fx.actor.id, moves)

    def ready_to_strike(**kwargs: Any) -> BattleFixture:
        fx = _new_fixture(**kwargs)
        _set_mode_byte(fx.state, 0)
        fx.battle.current_selected_officer_id = fx.actor.id
        return fx

    # The steps with their answers put in: the common attack asks for a field, a leadership above 0x45 and two units, a list of
    # enemies made anew only when the units were counted; an engine never strikes by itself.
    for name, moves, found, castle, leadership, helpers, better, engine, wanted, calls in (
        ("nobody there", 1, False, 1, 0x45, 0, False, False, False, "weakest"),
        ("without moving", 0, True, 1, 0x45, 0, False, False, True, "weakest plain"),
        ("in a castle", 1, True, 1, 0x45, 0, False, False, True, "weakest castle around better plain"),
        ("leadership 0x45", 1, True, 0, 0x45, 0, False, False, True, "weakest castle leadership around better plain"),
        ("one unit", 1, True, 0, 0x46, 1, False, False, True, "weakest castle leadership units list around better plain"),
        ("two units", 1, True, 0, 0x46, 2, False, False, True, "weakest castle leadership units together"),
        ("a better cell", 1, True, 1, 0x45, 0, True, False, True, "weakest castle around better"),
        ("an engine", 1, True, 1, 0x45, 0, False, True, False, "weakest castle"),
        ("an engine without moving", 0, True, 1, 0x45, 0, False, True, False, "weakest"),
    ):
        fx = ready_to_strike()
        actor, target = fx.actor.id, fx.target.id
        if engine:
            _place_unit(fx.state, fx.actor, fx.actor_unit.x, fx.actor_unit.y, troops=700, unit_type=battle_records.RAM)
        said, blows = [], []
        before = bytes(fx.state.memory)
        with _instead(m, weakest_beside_080248e4=_saying(said, "weakest", target if found else 0xFFFF),
                      gba_battle_cooperative_helper_list=_saying(said, "units", [actor, target][:helpers]),
                      _list_the_enemies=_saying(said, "list", None), takes_a_better_cell_08025bc0=_saying(said, "better", better),
                      gba_battle_attack_apply_normal=lambda _state, *given: said.append("plain") or blows.append(given),
                      gba_battle_cooperative_handler_08029bd4=lambda _state, *given: said.append("together") or blows.append(given)), \
                _instead(battle_records, castle_0803f000=_saying(said, "castle", castle), enemies_0804d658=_saying(said, "around", [1, 2, 3])), \
                _instead(commands_module, gba_officer_chain_max_effective_leadership_0805b670=_saying(said, "leadership", leadership)):
            struck = strikes(fx, moves)
        if struck is not wanted or " ".join(said) != calls or bytes(fx.state.memory) != before or any(blow != (actor, target) for blow in blows):
            raise AssertionError(f"0x08026944 {name}: {struck} {said} {blows}")

    # Without an enemy in the list, and as an engine, nothing is drawn and only the words of the look 0x080248E4 are written.
    nobody = ready_to_strike()
    _estimated(nobody, nobody.actor, ())
    engine = ready_to_strike(castle=True)
    _place_unit(engine.state, engine.actor, engine.actor_unit.x, engine.actor_unit.y, troops=700, unit_type=battle_records.RAM)
    _estimated(engine, engine.actor)
    for fx, changes in ((nobody, "0200EFFA=1E00BC0201"), (engine, "0200EFC8=2701 0200EFFA=1E00BC0201 0200FA42=2701")):
        if _same_as_rom(0x08026944, changes, m.strikes_beside_08026944, fx.state, fx.actor.id, 1):
            raise AssertionError("0x08026944 strikes without an enemy or with an engine")

    # The way to a better cell is all of it; the blow does not follow.
    moved = ready_to_strike()
    _set_city_work_mode_flag(moved, 0)
    _estimated(moved, moved.actor)
    _pin_contact_selector_enemy_count_split_atlas(
        moved.battle, (moved.actor_unit.x, moved.actor_unit.y), (moved.target_unit.x, moved.target_unit.y))
    if not _same_as_rom(0x08026944, "b30+0B=03 b30+16=00 b30+1A=EA battle_work+9A=1E00 battle_work+C2=FFFF seed+00=4342913E 0200EFC8=2701 0200EFFA=1E00BC0201 0200F03C=93*A829C39E "
        "0200F09A=03 0200F09C=36*7E10673B 0200F0C2=03 0200F0C4=304*0CD7B389 0200F1F8=01 0200F1FA=06 0200F1FC=0C 0200F20A=42 0200F20C=2E 0200F20E=2F 0200F210=43 "
        "0200FA42=2701", m.strikes_beside_08026944, moved.state, moved.actor.id, 1):
        raise AssertionError("0x08026944 answers 0 after the way to a better cell")

    # Without a better cell the blow 0x08028CF0; nobody goes onto the ground 0x0E.
    normal = ready_to_strike()
    actor = normal.actor.id
    _place_unit(normal.state, normal.actor, 5, 5, troops=10000, unit_type=0)
    _place_unit(normal.state, normal.target, 6, 5, troops=10000, unit_type=1)
    for cell in _neighbor_cells(normal.battle, 5, 5):
        if cell != (6, 5):
            _set_low_tag(normal.battle, *cell, 0x0E)
    _estimated(normal, normal.actor)
    struck, entered = _entered(_same_as_rom, 0x08026944, "b30+07=03 b30+12=B725 b30+16=00 b30+1A=E8 b187+12=D825 seed+00=60A2EF46 0200EFC8=CD 0200EFFA=1E00102701 0200FA42=CD", m.strikes_beside_08026944, normal.state, actor, 1)
    if (
        not struck or 0x08025BC0 not in entered or battle_records.cell_0805a780(normal.state, actor) != (5, 5)
        or battle_records.readiness_0805b044(normal.state, actor) != 0 or not battle_records.ended_0805c15c(normal.state, actor)
    ):
        raise AssertionError(f"0x08026944 without a better cell: {struck} {[hex(at) for at in entered]}")
    at_once = ready_to_strike()
    _estimated(at_once, at_once.actor)
    if not _same_as_rom(0x08026944, "b30+07=01 b30+12=8B b30+16=00 b30+1A=EA b187+12=97 seed+00=C4A8B515 0200EFC8=2701 0200EFFA=1E00BC0201 0200FA42=2701", m.strikes_beside_08026944, at_once.state, at_once.actor.id, 0):
        raise AssertionError("0x08026944 with the argument 0 did not attack")

    # Two units in the field attack together, 0x08029BD4, and both have acted then.
    together = ready_to_strike(attacker_count=2, defender_count=1, troops_100=30, source_soldiers_100=6000, target_defender_soldiers=3000)
    _set_city_work_mode_flag(together, 1)
    for helper, unit in together.attackers:
        _place_unit(together.state, helper, unit.x, unit.y, troops=10000, unit_type=0)
    _place_unit(together.state, together.target, together.target_unit.x, together.target_unit.y, troops=10000, unit_type=1)
    _estimated(together, together.actor)
    struck = _same_as_rom(0x08026944, "b30+07=01 b30+12=6426 b30+16=00 b30+1A=E8 b37+07=02 b37+12=5126 b37+16=00 b37+1A=88 b187+12=2824 seed+00=54D3FA57 0200EFC8=CD 0200EFFA=1E00102701 "
        "0200F038=E802 0200FA42=CD", m.strikes_beside_08026944, together.state, together.actor.id, 1)
    if not struck or not all(battle_records.ended_0805c15c(together.state, helper.id) for helper, _unit in together.attackers):
        raise AssertionError("0x08026944 did not let both units attack together")


def audit_root_precheck_self_preservation_run_away() -> None:
    """``0x08022B60`` ends in ``0x0802646C``: for a weak unit without a way out, and for one that is hungry and without courage."""
    fx = _new_fixture()
    target = fx.target.id
    _set_round(fx.state, 4)
    _place_unit(fx.state, fx.target, fx.target_unit.x, fx.target_unit.y, troops=100, unit_type=1)
    here, threat = (fx.target_unit.x, fx.target_unit.y), (fx.actor_unit.x, fx.actor_unit.y)
    farther = [cell for cell in _neighbor_cells(fx.battle, *here) if gba_battle_hex_distance(*cell, *threat) > gba_battle_hex_distance(*here, *threat)]
    if not farther:
        raise AssertionError("the unit has no cell to go to that could be closed")
    for cell in farther:
        _set_low_tag(fx.battle, *cell, 0)
    _over, entered = _other_side_acts(fx)
    if [at for at in entered if at in (0x08022B60, 0x08030F44, 0x0802646C)] != [0x08022B60, 0x0802646C]:
        raise AssertionError(f"0x08022B60 did not lead to 0x0802646C: {[hex(at) for at in entered]}")
    if (
        battle_records.men_0805acf8(fx.state, target) != 0 or battle_records.cell_0805a780(fx.state, target) != (0xFF, 0xFF)
        or battle_records.readiness_0805b044(fx.state, target) != 0 or not battle_records.ended_0805c15c(fx.state, target)
        or battle_records.side_units_080408f4(fx.state, 1, False)
    ):
        raise AssertionError(f"0x0802646C left the unit in the battle: {fx.target.gba_runtime_b_raw_record.hex()}")

    for morale, leaves in ((0x1D, True), (0x1E, False)):  # more than 4000 men: nothing else drives this unit away
        food_fx = _new_fixture()
        _set_round(food_fx.state, 4)
        _place_unit(food_fx.state, food_fx.target, food_fx.target_unit.x, food_fx.target_unit.y, troops=9000, unit_type=1)
        food_fx.target.battle_runtime_b15 = morale
        commands_module._gba_battle_supply_put_0803d800(food_fx.state, 1, 0x2E, 0)
        _over, entered = _other_side_acts(food_fx)
        if 0x08022B60 not in entered or (0x0802646C in entered) is not leaves or (0x08024ACC in entered and leaves):
            raise AssertionError(f"0x08022B60 without food and with the morale {morale}: {[hex(at) for at in entered]}")


def audit_root_precheck_self_preservation_side1_26ba0() -> None:
    """``0x08022D92``: with at most half of its side's men a unit of side 1 goes for the first commander of the enemy when ``0x08025F30`` fails."""
    fx = _new_fixture()
    unit, enemy = fx.target.id, fx.actor.id
    _set_round(fx.state, 4)
    _set_mode_byte(fx.state, 3)
    for share, wanted in ((0x32, ["0x08025F30", (unit, enemy, *battle_records.cell_0805a780(fx.state, enemy))]), (0x33, [])):
        _estimated(fx, fx.target, men=600, share=share, strength=0, hungry=0xFFFF, chief=unit, enemy_chief=enemy)
        calls: list[Any] = []
        with _instead(commands_module, _gba_city_blocked_080aa790=lambda *_args: 0, _gba_battle_supply=lambda *_args: 100,
                      _gba_is_ruler_08009040=lambda *_args: 0), \
                _instead(battle_records, side_soldiers_0802e014=lambda *_args: 1000), \
                _instead(battle_loop_module, enemies_near_08024acc=lambda *_args: (enemy, 10), moves_away_08025f30=_saying(calls, "0x08025F30", False),
                         goes_for_08026ba0=lambda _state, *given: calls.append(given) or True, runs_away_0802646c=_saying(calls, "0x0802646C", True)):
            answer = battle_loop_module.saves_itself_08022b60(fx.state, unit)
        if answer is not bool(wanted) or calls != wanted:
            raise AssertionError(f"0x08022B60 of side 1 with the share {share}: {answer} {calls}")


def audit_root_precheck_fire_clear() -> None:
    """``0x08022E78``: on a lake the unit puts out the fire under it, ``0x080311A4``."""
    fx = _new_fixture()
    _set_ability(fx.target, leadership=100, intelligence=100)
    fx.target.battle_runtime_b14 = fx.target.battle_runtime_b15 = 100
    battle_records.put_city(fx.state, 0x0C, bytes((0x13,)))
    battle_records.put_city(fx.state, 0x10, bytes((1,)))
    battle_records.put_city(fx.state, 0x46, bytes(0x1C))
    cell = fx.target_unit.x, fx.target_unit.y
    battle_records.burn_0803e968(fx.state, *cell, True)
    _over, entered = _other_side_acts(fx)
    if [at for at in entered if at in (0x08022E78, 0x080311A4, 0x080260CC)] != [0x08022E78, 0x080311A4]:
        raise AssertionError(f"0x08022E78 did not lead to 0x080311A4: {[hex(at) for at in entered]}")
    if battle_records.fire_0803e8ec(fx.state, *cell) or battle_records.cell_0805a780(fx.state, fx.target.id) != cell:
        raise AssertionError("0x080311A4 left the cell burning")


def audit_root_precheck_relocation_selector() -> None:
    """``0x08022E78``: elsewhere the unit leaves the fire, ``0x080260CC`` and ``0x08030F44``."""
    fx = _new_fixture()
    cell = fx.target_unit.x, fx.target_unit.y
    for x, y in (cell, *_neighbor_cells(fx.battle, *cell)):
        _set_low_tag(fx.battle, x, y, 1)
    battle_records.burn_0803e968(fx.state, *cell, True)
    fx.battle.direction_priority_atlas = ((2, 3, 4, 5, 6, 1),) * 7
    commands_module._gba_battle_put_0200f450(fx.state, 3, bytes(2))
    _over, entered = _other_side_acts(fx)
    if [at for at in entered if at in (0x08022E78, 0x080260CC, 0x08030F44)] != [0x08022E78, 0x080260CC, 0x08030F44]:
        raise AssertionError(f"0x08022E78 did not lead to 0x080260CC: {[hex(at) for at in entered]}")
    if battle_records.cell_0805a780(fx.state, fx.target.id) == cell:
        raise AssertionError("0x080260CC did not move the unit")


def audit_root_precheck_current_cell_run_away_tail() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1, troops_100=60, source_soldiers_100=120)
    primary, _primary_unit = fx.attackers[0]
    actor, actor_unit = fx.attackers[1]
    number = actor.id
    _place_unit(fx.state, primary, 2, 2, troops=5000, unit_type=0)
    _place_unit(fx.state, actor, actor_unit.x, actor_unit.y, troops=5000, unit_type=1)
    ax, ay = actor_unit.x, actor_unit.y
    for x, y in [(ax, ay)] + _neighbor_cells(fx.battle, ax, ay):
        battle_records.burn_0803e968(fx.state, x, y, True)
        _set_low_tag(fx.battle, x, y, 1)
    _set_city_work_mode_flag(fx, 0)
    _set_mode_byte(fx.state, 0)
    fx.battle.current_selected_officer_id = number
    _estimated(fx, actor)

    # Fire all around: 0x080260CC finds no cell and returns the readiness, 8 ends the turn where he stands.
    # With 0xFF 0x08022EC4 lets only a unit without men (0x0200EFB8 <= 1) run away, this one gets the other orders.
    for readiness, consumed in ((8, True), (0xFF, False)):
        battle_records.put(fx.state, number, 0x16, readiness, 1)
        answer, entered = _entered(_same_as_rom, 0x08022E78, "", battle_loop_module.out_of_the_fire_08022e78, fx.state, number)
        if answer is not consumed or 0x0802646C in entered:
            raise AssertionError(f"0x08022E78 with readiness {readiness}: {answer} {[hex(at) for at in entered]}")

    # 0x0802646C itself: not the first of his side, so 0x0805815C alone.
    answer, entered = _entered(_same_as_rom, 0x0802646C, "a37+09=18 a37+11=41 b30+0C=FFFF b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 city22+00=18 city24+02=2500 city24+16=32 city24+18=01 "
        "city24+1F=6464 city24+26=35 force1+0C=96 battle_work+C4=FFFF global+23A=05 seed+00=F52AAD17 0200FE9E=01 0200FEA4=32 0200FEA8=96 02010BEE=01 02010BF1=01 "
        "02010BF3=01 02010C2D=01 02010C57=01", battle_loop_module.runs_away_0802646c, fx.state, number)
    if not answer or 0x0805815C not in entered or 0x08058E88 in entered:
        raise AssertionError(f"0x0802646C did not go through 0x0805815C: {answer} {[hex(at) for at in entered]}")
    if (actor_unit.x, actor_unit.y, actor_unit.soldiers) != (0xFF, 0xFF, 0):
        raise AssertionError("0x0802646C left the unit on the map")


def audit_root_precheck_primary_dispatch_shared_retreat_tail() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1, troops_100=60, source_soldiers_100=60)
    actor, actor_unit = fx.attackers[0]
    support, _support_unit = fx.attackers[1]
    number = actor.id
    _link_mode_rings(fx, {0: (number,), 1: (support.id,), 3: (fx.target.id,)})
    ax, ay = actor_unit.x, actor_unit.y
    for x, y in [(ax, ay)] + _neighbor_cells(fx.battle, ax, ay):
        battle_records.burn_0803e968(fx.state, x, y, True)
        _set_low_tag(fx.battle, x, y, 1)
    _set_city_work_mode_flag(fx, 0)
    _set_mode_byte(fx.state, 0)
    fx.battle.current_selected_officer_id = number
    if _estimated(fx, actor).chief != number:
        raise AssertionError("0x08040110 does not name the unit as the first of its side")

    # 0x08058E88: the first of the side takes the helpers of mode 1 with him.
    answer, entered = _entered(_same_as_rom, 0x0802646C, "a30+00=2500 a30+09=18 a30+11=40 a37+09=18 a37+11=40 a38+00=6F a38+09=18 a70+00=FFFF a102+00=FFFF a111+09=18 a123+09=18 a153+00=1E a153+09=18 a186+09=18 "
        "b30+0A=FFFF b30+12=0000000000 b30+18=00 b30+1A=8000 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 b38+10=2600 b38+1A=80 b70+0C=6600 b70+10=4600 "
        "b70+1A=8001 b102+0C=9A00 b102+10=6600 b102+1A=8001 b111+10=6F00 b111+1A=80 b123+10=7B00 b123+1A=80 b153+10=9900 b153+1A=80 b154+10=9A00 b154+1A=8001 "
        "b186+10=BA00 b186+1A=80 city22+00=18 city22+02=FFFF city22+12=00000000 city24+02=BA00 city24+12=AC0D30110E city24+18=01 city24+1F=6464 city24+22=0E "
        "force1+0C=72 city_work+00=FFFFFFFF city_work+24=4600 battle_work+05=0102 battle_work+C2=FFFFFFFF global+23A=05 seed+00=3AC079E4 0200FE9E=01 0200FEA4=0E "
        "0200FEA8=72 020106A8=FFFF260046 020106AE=66 020106B0=6F 020106B2=7B 020106B4=99 020106B6=9A 020106B8=FFFF 02010BEE=01 02010BF1=01 02010BF3=01 "
        "02010C2D=01 02010C57=01", battle_loop_module.runs_away_0802646c, fx.state, number)
    if not answer or 0x08058E88 not in entered:
        raise AssertionError(f"0x0802646C did not go through 0x08058E88: {answer} {[hex(at) for at in entered]}")


def audit_run_away_decision_reject_0802646c() -> None:
    def prepare(*, mode: int, martial: int, units: int) -> tuple[BattleFixture, int]:
        """The last unit of the city's side with the martial, and no city it could go to."""
        fx = _new_fixture(attacker_count=units)
        actor = fx.attackers[-1][0]
        number = actor.id
        commands_module._gba_a_put(fx.state, number, 0x04, 0, 4)  # 0x08006AF4 adds what his things give
        _set_ability(actor, martial=martial, intelligence=40)
        got = commands_module.gba_officer_effective_martial_08006af4(fx.state, number)
        if got != martial:
            raise AssertionError(f"0x08006AF4 gives {got}, not {martial}")
        for near in tuple(fx.state.get_city(fx.battle.current_battle_city_id).connected_cities):  # 0x0805CAA8: no city to go to
            _set_city_owner_runtime_080a8960(fx.state, near, fx.target.force_id)
        _set_mode_byte(fx.state, mode)
        _set_city_work_mode_flag(fx, 0)
        fx.battle.current_selected_officer_id = number
        _estimated(fx, actor)
        return fx, number

    # No city to go to: the first of his side and a helper stay without a draw, the others draw once, 0 or 10 of a hundred here.
    for mode, martial, units, changes in (
        (0, 0x64, 1, ""), (3, 0x64, 2, ""), (0, 0x5A, 2, "seed+00=5DC8CB4D"), (0, 0x64, 2, "seed+00=5DC8CB4D"),
    ):
        fx, number = prepare(mode=mode, martial=martial, units=units)
        rng.set_seed32(0x1234)
        if _same_as_rom(0x0802646C, changes, battle_loop_module.runs_away_0802646c, fx.state, number):
            raise AssertionError(f"0x0802646C let the unit of mode {mode} with the martial {martial} go")

    fx, number = prepare(mode=0, martial=0x64, units=2)
    rng.set_seed32(0)  # its first rand(100) is 0
    answer, entered = _entered(_same_as_rom, 0x0802646C, "a37+11=40 a154+00=2500 b30+0C=FFFF b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 city22+16=49 city22+1F=4A3C city22+22=2F force1+0C=49 "
        "battle_work+C4=FFFF seed+00=7E16DCD3 0200FEA4=49 0200FEA8=49", battle_loop_module.runs_away_0802646c, fx.state, number)
    if not answer or 0x0805ECA4 not in entered:
        raise AssertionError(f"0x0802646C did not go through 0x0805ECA4: {answer} {[hex(at) for at in entered]}")


def audit_root_precheck_targeted_defection() -> None:
    """``0x08022EE4``: the first choice ``0x08024B18`` is an officer planted by the force of the unit, and ``0x08031CA8`` brings him over."""
    fx = _new_fixture()
    for force_id in (fx.actor.force_id, fx.target.force_id):
        fx.state.get_force(force_id).head_officer_id = 0xFFFF
    fx.actor.loyalty = 0
    commands_module._gba_b_put(fx.state, fx.actor.id, 0x01, fx.target.force_id)
    fx.actor.runtime_flags |= 0x0008
    before_force = fx.actor.force_id
    _over, entered = _other_side_acts(fx)
    if 0x08022EE4 not in entered or 0x08031CA8 not in entered:
        raise AssertionError(f"0x08022EE4 did not lead to 0x08031CA8: {[hex(at) for at in entered]}")
    choice = entered[entered.index(0x08022EE4):entered.index(0x08031CA8)]
    if 0x08008F24 not in choice or 0x08008F4C in choice or 0x08024D68 in choice:
        raise AssertionError(f"0x08022EE4 did not take the planted officer first: {[hex(at) for at in choice]}")
    if fx.actor.force_id == before_force:
        raise AssertionError("0x08031CA8 left the planted officer with his force")


def audit_targeted_defection_picker_c_08024d68_08024264() -> None:
    m = battle_loop_module
    fx = _new_fixture()
    actor, member = fx.target.id, fx.actor.id
    _set_mode_byte(fx.state, 3)
    commands_module._gba_battle_supply_put_0803d800(fx.state, 1, 0x2A, 0xC8)

    def prepare(loyalty: int, mode: int, own_mode: int) -> None:
        fx.actor.loyalty = loyalty
        _set_unit_mode(fx.state, member, mode)
        _set_unit_mode(fx.state, actor, own_mode)
        _estimated(fx, fx.target)

    # 0x08024264: nobody whose loyalty is above 0x59, and only a unit of the main army.
    for loyalty, mode, open_to_it in ((0x59, 0, True), (0x5A, 0, False), (0x40, 0, True), (0x40, 1, False), (0x40, 2, False), (0x40, 3, True)):
        prepare(loyalty, mode, 0)
        with _instead(commands_module, gba_officer_profile_distance_080090ac=lambda *_args: 0, gba_profile_table_value_080082f4=lambda *_args: 0,
                      gba_officer_metric_08006c64=lambda *_args: 300):  # 180 + 25 less the loyalty
            score = m.persuasion_score_08024264(fx.state, actor, member, 0x32)
        if score != (205 - loyalty if open_to_it else 0):
            raise AssertionError(f"0x08024264 with the loyalty {loyalty:#x} and the mode {mode}: {score}")

    # 0x08022EE4 after a draw of 88 against 0x42: 0x08024D68 asks 0x08023B54, nobody is worth anything; a helper is not asked at all.
    for own_mode, looks in ((0, True), (1, False)):
        prepare(0x5A, 0, own_mode)
        sequence = _SeqRng((88,))
        answer, entered = _dealt(sequence, _entered, m.persuades_08022ee4, fx.state, actor)
        third = entered[entered.index(0x08024D68):] if 0x08024D68 in entered else []
        if answer or sequence._index != 1 or not third or (0x08023B54 in third) is not looks or 0x08031CA8 in entered:
            raise AssertionError(f"0x08022EE4 of a unit of mode {own_mode}: {answer} {[hex(at) for at in entered]}")

    # The least score 0x0200EFFC: 0x32, and 0x28 when the enemy has more than half as many men again.
    prepare(0x40, 0, 0)
    for strength, wanted in ((0x96, 0x32), (0x97, 0x28)):
        _estimated(fx, fx.target, (member,), strength=strength)
        given: list[int] = []
        with _instead(m, persuasion_score_08024264=lambda _state, _officer, _member, least: given.append(least) or 0,
                      open_to_persuasion_08032020=lambda _state, _officer: True):
            if m.whom_to_persuade_08024d68(fx.state, actor) != 0xFFFF or set(given) != {wanted}:
                raise AssertionError(f"0x08024D68 with the strength {strength:#x} of the enemy asks for {given}")


def audit_strategy_scratch_refresh() -> None:
    """``0x08023050``: the words ``0x0200EFB0`` and the list ``0x020106A8`` follow the rings and the records."""
    fx = _new_fixture()
    state = fx.state
    _over, entered = _other_side_acts(fx)
    if entered.count(0x08023050) != entered.count(0x08023354) or 0x08023050 not in entered:
        raise AssertionError(f"0x08023354 did not look at the battle: {[hex(at) for at in entered]}")
    seen = _estimated(fx, fx.target)  # the mode that acted last is on side 1
    own, other = (battle_records.side_units_080408f4(state, side, False) for side in (1, 0))
    own_men, other_men = (battle_records.side_soldiers_0802e014(state, side, False) for side in (1, 0))
    men = battle_records.men_0805acf8(state, fx.target.id) + 1
    if (
        list(commands_module._gba_candidates_020106a8(state)) != other
        or min(own_men, other_men) <= 0
        or (seen.units, seen.enemies, seen.chief, seen.enemy_chief)
        != (len(own), len(other), battle_records.primary_08040110(state, 1), battle_records.primary_08040110(state, 0))
        or (seen.strength, seen.men, seen.share) != (other_men * 100 // (own_men + 1), men, min(100, men * 100 // (own_men + 1)))
        or (seen.food, seen.enemy_food) != tuple(battle_loop_module.rounds_of_food_08023ab8(state, side) for side in (1, 0))
    ):
        raise AssertionError(f"0x08023050 does not follow the rings {own} {other} and the men {own_men} {other_men}: {seen}")


def audit_battle_ai_candidate_argmax_08023b54_080248e4_08024a5c_08024acc() -> None:
    m = battle_loop_module
    fx = _new_fixture(defender_count=2)
    _set_mode_byte(fx.state, 0)
    _place_unit(fx.state, fx.actor, 5, 5, troops=1000, unit_type=0)
    (one, _one_unit), (two, _two_unit) = fx.defenders
    for officer, cell in ((one, (6, 5)), (two, (5, 4))):
        _place_unit(fx.state, officer, *cell, troops=1000, unit_type=0)
        battle_records.mark(fx.state, officer.id, 0x20, False)
    actor = fx.actor.id
    # Two enemies alike: the first one of the list 0x020106A8, and 0x0200FA42 is the sum of both.
    for listed in ((two.id, one.id), (one.id, two.id)):
        _estimated(fx, fx.actor, listed, men=100)
        got = m.weakest_beside_080248e4(fx.state, actor), m.strongest_near_08024a5c(fx.state, actor), m.enemies_near_08024acc(fx.state, actor)
        if got != (listed[0], listed[0], (listed[0], 2 * (100 + (1000 >> 3)))):
            raise AssertionError(f"0x08023B54 in the order {listed}: {got}")
    # 0x08024A5C wants three times the men of 0x0200EFB8.
    for men, wanted in ((333, one.id), (334, 0xFFFF)):
        _estimated(fx, fx.actor, listed, men=men)
        if m.strongest_near_08024a5c(fx.state, actor) != wanted:
            raise AssertionError(f"0x08024A5C against 1000 men with {men} is not {wanted}")


def audit_battle_ai_remote_ranged_0802484c_08024898_080266e8() -> None:
    m = battle_loop_module

    def shooter(kind: int, x: int, y: int, men: int, *enemies: tuple[int, int, int], **kwargs: Any) -> tuple[BattleFixture, list[int]]:
        """The unit of the kind on x, y; the enemies (x, y, men) stand in the list in the opposite order."""
        fx = _new_fixture(defender_count=len(enemies), **kwargs)
        _place_unit(fx.state, fx.actor, x, y, troops=men, unit_type=kind)
        for (officer, _unit), (enemy_x, enemy_y, enemy_men) in zip(fx.defenders, enemies):
            _place_unit(fx.state, officer, enemy_x, enemy_y, troops=enemy_men, unit_type=1)
        numbers = [officer.id for officer, _unit in fx.defenders]
        _set_mode_byte(fx.state, 0)
        fx.battle.current_selected_officer_id = fx.actor.id
        _estimated(fx, fx.actor, numbers[::-1])
        return fx, numbers

    def shoots(fx: BattleFixture, changes: str, *values: int) -> tuple[bool, list[int], list[int]]:
        """The answer of ``0x080266E8``, the bounds of its draws and the functions it entered."""
        sequence = _SeqRng(values)
        answer, entered = _dealt(sequence, _entered, _same_as_rom, 0x080266E8, changes, m.shoots_080266e8, fx.state, fx.actor.id)
        if sequence._index != len(values):
            raise AssertionError(f"0x080266E8 used {sequence._index} of the draws {values}")
        return answer, sequence.uppers, entered

    # Crossbows draw chance(30) before anything else, and then do nothing at all.
    fx, _numbers = shooter(2, 5, 5, 1500, (6, 5, 1500))
    answer, uppers, entered = shoots(fx, "", 0)
    if answer or uppers != [100] or 0x0802484C in entered:
        raise AssertionError(f"0x080266E8 did not stop after chance(30): {uppers} {[hex(at) for at in entered]}")

    # 0x0802484C: the first of the strongest in the list, and nobody who does not stand in it.
    fx, (first, second, _third) = shooter(2, 5, 5, 1500, (6, 5, 1200), (4, 5, 1200), (5, 4, 5000))
    _estimated(fx, fx.actor, (second, first))
    if (
        _dealt(_SeqRng(()), m.whom_to_shoot_0802484c, fx.state, fx.actor.id) != second
        or not m._spark_0803f560(fx.state, 6, 5) or m._spark_0803f560(fx.state, 15, 5)
    ):
        raise AssertionError("0x0802484C does not take the first of two enemies alike")

    # 0x08023C54: 500 men or more, within the cells 0x0804E200 has marked, which are cells of the map 0x081E3780 only.
    for x, y, men, (enemy_x, enemy_y), marked, shot in (
        (5, 5, 499, (6, 5), True, False), (5, 5, 500, (6, 5), True, True), (1, 7, 5000, (1, 10), False, False),
    ):
        fx, (enemy,) = shooter(2, x, y, 1500, (enemy_x, enemy_y, men))
        picked = m.whom_to_shoot_0802484c(fx.state, fx.actor.id)
        if m._spark_0803f560(fx.state, enemy_x, enemy_y) is not marked or picked != (enemy if shot else 0xFFFF):
            raise AssertionError(f"0x0802484C against {men} men on {enemy_x}, {enemy_y}: {picked}")

    # Without an enemy only the marks of 0x0804E200 (0x0200F450 +0x1DA) are written, and the readiness stays.
    fx, _numbers = shooter(2, 5, 5, 1500, (6, 5, 499))
    answer, uppers, _entered_there = shoots(fx, "battle_work+1DF=04 battle_work+1E1=01F0 battle_work+1E4=3F8003F8 battle_work+1E9=3F8003F8 battle_work+1EE=0E 0200EFFA=1E00F401", 99)
    if answer or uppers != [100]:
        raise AssertionError(f"0x080266E8 without an enemy: {answer} {uppers}")

    # The shot: chance(30), rand(40) for the damage, rand(1) twice in the picture 0x08037880, chance(0x61) of 0x0802A2D0, rand(3) for the stamina.
    fx, _numbers = shooter(2, 5, 5, 3000, (6, 5, 8000))
    _set_city_work_mode_flag(fx, 0)
    actor = fx.actor.id
    answer, uppers, _entered_there = shoots(fx, "b30+07=01 b30+16=00 b30+1A=EA b187+12=17 battle_work+1DF=04 battle_work+1E1=01F0 battle_work+1E4=3F8003F8 battle_work+1E9=3F8003F8 battle_work+1EE=0E "
        "0200EFC8=401F 0200EFFA=1E00F401 0200FA42=401F", 99, 0, 0, 0, 0, 0)
    if (
        not answer or uppers != [100, 40, 1, 1, 100, 3] or fx.target_unit.soldiers >= 8000
        or battle_records.readiness_0805b044(fx.state, actor) != 0 or not battle_records.ended_0805c15c(fx.state, actor)
    ):
        raise AssertionError(f"0x080266E8 of crossbows: {answer} {uppers} {fx.target_unit.soldiers}")

    # With fire (0x0802C31C) another chance stands between the picture and the end.
    fx, _numbers = shooter(2, 5, 5, 3000, (6, 5, 8000))
    battle_records.put_city(fx.state, 0x0D, bytes((0,)))
    _set_city_work_mode_flag(fx, 1)
    answer, uppers, _entered_there = shoots(fx, "b30+07=01 b30+16=00 b30+18=02 b30+1A=EA b187+12=FF1E battle_work+1DF=04 battle_work+1E1=01F0 battle_work+1E4=3F8003F8 battle_work+1E9=3F8003F8 "
        "battle_work+1EE=0E 0200EFC8=401F 0200EFFA=1E00F401 0200FA42=401F", 99, 0, 0, 0, 99, 0, 0)
    if (
        not answer or uppers != [100, 40, 1, 1, 100, 100, 3] or not may_use_fire_0802c31c(fx.state, fx.actor.id)
        or battle_records.readiness_0805b044(fx.state, fx.actor.id) != 0
    ):
        raise AssertionError(f"0x080266E8 with fire arrows: {answer} {uppers}")

    # Catapults do not hesitate: rand(40), rand(16) twice for the stones 0x0803B4AC, then as above; the first of two alike is hit.
    fx, (first, second) = shooter(6, 3, 5, 3000, (6, 5, 8000), (7, 5, 8000), castle=True)
    _set_battle_result_work_bytes(fx, gate_state=0x40)
    answer, uppers, _entered_there = shoots(fx, "b16+12=231E b30+07=01 b30+16=00 b30+1A=AE battle_work+1DA=7C battle_work+1DC=0FF0 battle_work+1DF=FFC00FFE battle_work+1E4=BFC00E3C "
        "battle_work+1E9=FBC00E7C battle_work+1EE=FFC00FF8 battle_work+1F3=AA 0200EFC8=4A1F 0200EFFA=1E00F401 0200FA42=943E", 0, 0, 0, 0, 0, 0, 0)
    if (
        not answer or uppers != [40, 16, 16, 1, 1, 100, 3] or battle_records.readiness_0805b044(fx.state, fx.actor.id) != 0
        or battle_records.men_0805acf8(fx.state, second) >= 8000 or battle_records.men_0805acf8(fx.state, first) != 8000
    ):
        raise AssertionError(f"0x08026638: {answer} {uppers}")

    # In the field 0x0802C560 forbids it, and only the look at the enemies and the marks of 0x0804E200 are written.
    fx, (enemy,) = shooter(6, 3, 5, 3000, (6, 5, 8000))
    _set_battle_result_work_bytes(fx, mode_flag=1, gate_state=0x40)
    answer, uppers, entered = shoots(fx, "battle_work+1DA=7C battle_work+1DC=0FF0 battle_work+1DF=FFC00EFC battle_work+1E4=83C0083C battle_work+1E9=83C00C7C battle_work+1EE=FFC00FF8 "
        "battle_work+1F3=AA 0200EFC8=4A1F 0200EFFA=1E00F401 0200FA42=4A1F")
    if (
        answer or uppers or 0x0802C560 not in entered or battle_records.castle_0803f000(fx.state)
        or battle_records.readiness_0805b044(fx.state, fx.actor.id) != 8 or battle_records.men_0805acf8(fx.state, enemy) != 8000
    ):
        raise AssertionError(f"0x08026638 in the field: {answer} {uppers} {[hex(at) for at in entered]}")

    # A gate of 30 or less comes first, 0x08026294, and an enemy only when that does nothing: the gate in the column 7 is too near, 4 * 4 <= 0x18.
    for gate, column, order, changes in (
        (0x1E, 8, [0x08026294, 0x0802BB14, 0x0802B464], "b187+07=03 b187+16=00 b187+1A=AE city_work+11=18 seed+00=5984258D"), (0x1E, 7, [0x08026294, 0x08024898, 0x0802B464], "b30+12=371E b187+07=01 b187+16=00 b187+1A=AE battle_work+1DA=7C battle_work+1DC=0FF0 battle_work+1DF=FFC00EFC battle_work+1E4=83C0083C "
            "battle_work+1E9=83C00C7C battle_work+1EE=FFC00FF8 battle_work+1F3=AA seed+00=1EA8227D 0200EFC8=4A1F 0200EFFA=BB00F401 0200FA42=4A1F"), (0x1F, 8, [0x08024898, 0x0802B464], "b30+12=371E b187+07=01 b187+16=00 b187+1A=AE battle_work+1DA=7C battle_work+1DC=0FF0 battle_work+1DF=FFC00EFC battle_work+1E4=83C0083C "
            "battle_work+1E9=83C00C7C battle_work+1EE=FFC00FF8 battle_work+1F3=AA seed+00=1EA8227D 0200EFC8=4A1F 0200EFFA=BB00F401 0200FA42=4A1F"),
    ):
        fx = _new_fixture(castle=True)
        catapult, enemy = fx.target, fx.actor
        fx.battle.terrain_low_layer = bytes([1] * GBA_BATTLE_CELL_COUNT)
        fx.battle.terrain_high_layer = bytes(GBA_BATTLE_CELL_COUNT)
        _set_low_tag(fx.battle, column, 5, 0x0D)
        _place_unit(fx.state, catapult, 3, 5, troops=3000, unit_type=6)
        _place_unit(fx.state, enemy, 6, 5, troops=8000, unit_type=1)
        _set_gate_state(fx, gate)
        _set_mode_byte(fx.state, 3)
        fx.battle.current_selected_officer_id = catapult.id
        _estimated(fx, catapult, (enemy.id,))
        rng.set_seed32(7)
        answer, entered = _entered(_same_as_rom, 0x080266E8, changes, m.shoots_080266e8, fx.state, catapult.id)
        if not answer or [at for at in entered if at in (0x08026294, 0x0802BB14, 0x08024898, 0x0802B464)] != order:
            raise AssertionError(f"0x08026638 with the gate {gate} in the column {column}: {answer} {[hex(at) for at in entered]}")

    # A shot refused is not the end of 0x08026BA0: the unit goes to the enemy.
    fx, (enemy,) = shooter(2, 5, 5, 1500, (7, 5, 1500))
    walked: list[tuple[int, ...]] = []
    sequence = _SeqRng((0,))
    with _instead(m, walks_08030f44=lambda _state, *given: walked.append(given) or 1):
        if not _dealt(sequence, m.goes_for_08026ba0, fx.state, fx.actor.id, enemy, 7, 5):
            raise AssertionError("0x08026BA0 did nothing after a refused shot")
    if sequence.uppers != [100] or walked != [(fx.actor.id, 7, 5)]:
        raise AssertionError(f"0x08026BA0 after a refused shot: {sequence.uppers} {walked}")


def audit_battle_ai_contact_relation_and_move_selector_0802cb60_08025bc0() -> None:
    m = battle_loop_module
    relation_fx = _new_fixture()
    _place_unit(relation_fx.state, relation_fx.actor, 5, 5, troops=1000, unit_type=6)
    second = _cell_beside(relation_fx.battle, 5, 5, battle_records.engine_way(relation_fx.state))
    _place_unit(relation_fx.state, relation_fx.target, *second, troops=1000, unit_type=0)
    relation = battle_records.distance_0802cb60(relation_fx.state, relation_fx.actor.id, relation_fx.target.id)
    if gba_battle_hex_distance(5, 5, *second) != 1 or relation != 0:
        raise AssertionError(f"0x0802CB60 leaves out the second cell of an engine: {relation}")

    pair_fx = _new_fixture()
    _place_unit(pair_fx.state, pair_fx.actor, 3, 5, troops=1000, unit_type=6)
    _place_unit(pair_fx.state, pair_fx.target, 7, 5, troops=1000, unit_type=5)
    pair_relation = battle_records.distance_0802cb60(pair_fx.state, pair_fx.actor.id, pair_fx.target.id)
    one, two = (battle_records.cells(pair_fx.state, officer.id) for officer in (pair_fx.actor, pair_fx.target))
    four = sorted(gba_battle_hex_distance(*a, *b) for a in one for b in two)
    if len(four) != 4 or four[0] == four[-1] or pair_relation != four[0]:
        raise AssertionError(f"0x0802CB60 gives {pair_relation} for the four distances {four} of two engines")

    # 0x08025BC0: brushwood 5 all around stops horsemen, foot soldiers go.
    for kind, goes in ((1, False), (0, True)):
        fx = _new_fixture()
        _set_mode_byte(fx.state, 0)
        low = bytearray([5] * GBA_BATTLE_CELL_COUNT)
        low[gba_battle_cell_index(5, 5)] = 1
        fx.battle.terrain_low_layer = bytes(low)
        _place_unit(fx.state, fx.actor, 5, 5, troops=1000, unit_type=kind)
        _place_unit(fx.state, fx.target, *_cell_beside(fx.battle, 5, 5, 1), troops=1000, unit_type=0)
        walked: list[str] = []
        with _instead(m, walks_08030f44=_saying(walked, "0x08030F44", 1)):
            if m.takes_a_better_cell_08025bc0(fx.state, fx.actor.id, fx.target.id, 6) is not goes or len(walked) != goes:
                raise AssertionError(f"0x08025BC0 of kind {kind} in the brushwood: {walked}")

    zero_fx = _new_fixture()
    _set_mode_byte(zero_fx.state, 0)
    _place_unit(zero_fx.state, zero_fx.actor, 5, 5, troops=1000, unit_type=0)
    zero_fx.actor.battle_runtime_b16 = 0
    zero_fx.battle.current_selected_officer_id = zero_fx.actor.id
    # 0x08030218 finds nothing to walk with and ends the turn at 0x080307EA; the answer is 1 all the same
    empty = _cell_beside(zero_fx.battle, 5, 5, 1)
    moved = _same_as_rom(0x08030F44, "b30+1A=E8 0200F03C=131*BF623A0C 0200F0C0=38*09805492 0200F0E8=05 0200F0EA=39*CB6759A8 0200F112=226*7C2945C8 0200F1F8=01 0200F1FA=06 0200F1FC=0C "
        "0200F20A=55 0200F20C=41 0200F20E=6A 0200F210=56", m.walks_08030f44, zero_fx.state, zero_fx.actor.id, *empty)
    if moved != 1:
        raise AssertionError(f"0x08030F44 without readiness returns {moved}")

    apply_fx = _new_fixture()
    _set_mode_byte(apply_fx.state, 0)
    apply_fx.battle.terrain_low_layer = bytes([1] * GBA_BATTLE_CELL_COUNT)
    _place_unit(apply_fx.state, apply_fx.actor, 5, 5, troops=1000, unit_type=0)
    _place_unit(apply_fx.state, apply_fx.target, *_cell_beside(apply_fx.battle, 5, 5, 1), troops=1000, unit_type=0)
    apply_fx.battle.current_selected_officer_id = apply_fx.actor.id
    applied = _same_as_rom(
        0x08025BC0, "b30+07=03 b30+0A=04 b30+12=B8 b30+16=00 b30+1A=E8 b187+12=90 battle_work+E6=1E00FFFF seed+00=D8F70A02 0200F03C=169*EB95BDD5 0200F0E6=05 "
            "0200F0E8=36*7E10673B 0200F10E=230*860582E5 0200F1F8=01 0200F1FA=01 0200F1FC=0C 0200F20A=68 0200F20C=54 0200F20E=55",
        m.takes_a_better_cell_08025bc0, apply_fx.state, apply_fx.actor.id, apply_fx.target.id, 6)
    if not applied:
        raise AssertionError("0x08025BC0 answers that the unit did not go")

    # 0x08030810 -> 0x08030836: a unit without readiness stays where it is, and its turn ends all the same.
    tired = _new_fixture()
    _place_unit(tired.state, tired.actor, 5, 5, troops=1000, unit_type=0)
    battle_records.put(tired.state, tired.actor.id, 0x16, 0, 1)
    ended = m.walks_08030f44(tired.state, tired.actor.id, 8, 5)
    if ended != 1 or battle_records.cell_0805a780(tired.state, tired.actor.id) != (5, 5):
        raise AssertionError(f"0x08030F44 without readiness answers {ended}")


def audit_battle_ai_move_selector_enemy_count_minimization_08025bc0() -> None:
    """``0x08025BC0`` looks at two cells beside the way to the enemy and keeps the one with fewer enemies around it."""
    m = battle_loop_module
    fx = _new_fixture()
    actor, target = fx.actor.id, fx.target.id
    _set_mode_byte(fx.state, 0)
    fx.battle.terrain_low_layer = bytes([1] * GBA_BATTLE_CELL_COUNT)
    _place_unit(fx.state, fx.actor, 5, 5, troops=1000, unit_type=0)
    there = _cell_beside(fx.battle, 5, 5, 1)
    _place_unit(fx.state, fx.target, *there, troops=1000, unit_type=0)
    _pin_contact_selector_enemy_count_split_atlas(fx.battle, (5, 5), there)
    around, counted = battle_records.around_0804d368, []

    def counts(state: Any, x: int, y: int, side: int, *given: Any) -> list[int]:
        found = around(state, x, y, side, *given)
        if side == 1:
            counted.append(((x, y), len(found)))
        return found

    rng.set_seed32(0x25BC0)
    walked: list[tuple[int, int, int]] = []
    with _instead(battle_records, around_0804d368=counts), _instead(m, walks_08030f44=lambda _state, *given: walked.append(given) or 1):
        taken = m.takes_a_better_cell_08025bc0(fx.state, actor, target, 1)
    if not taken or [count for _cell, count in counted] != [0, 1] or walked != [(actor, *counted[0][0])]:
        raise AssertionError(f"0x08025BC0 counted {counted} and went to {walked}")
    if not m.takes_a_better_cell_08025bc0(fx.state, actor, target, 1) or battle_records.cell_0805a780(fx.state, actor) != counted[0][0]:
        raise AssertionError(f"0x08025BC0 did not go to {counted[0][0]}")


def audit_battle_ai_auto_duel_08026a84() -> None:
    m, contact = battle_loop_module, battle_contact_module
    fx = _new_fixture()
    _set_mode_byte(fx.state, 0)
    actor, target = fx.actor.id, fx.target.id

    # 0x08023EC4 with the answers of its functions put in; every case differs from the first one, which is a good duel after rand(10).
    good = {"may": True, "officers": 2, "commander": False, "supplies": False, "men": 2000, "his": 50, "mine": 60, "score": 0x1300}
    for changed, strength, draws, wanted in (
        ({}, 0x78, (0,), 0x1300), ({"may": False}, 0x78, (), 0), ({"officers": 1, "commander": True}, 0x78, (), 0),
        ({"officers": 1, "supplies": True}, 0x78, (), 0), ({"officers": 1}, 0x78, (0,), 0), ({"officers": 1}, 0x78, (0x46, 0), 0x1300),
        ({"men": 999}, 0x78, (), 0), ({"men": 1000}, 0x78, (0,), 0x1300), ({"his": 61}, 0x78, (0,), 0), ({"his": 61}, 0x78, (1,), 0x1300),
        ({"score": 0x1193}, 0x77, (0,), 0), ({"score": 0x16A8}, 0x77, (0,), 0x16A8), ({"score": 0x16A9}, 0x77, (0,), 0),
        ({"score": 0x1964}, 0x78, (0,), 0x1964), ({"score": 0x1965}, 0x78, (0,), 0), ({"score": 0x0FA0}, 0x95, (0,), 0),
        ({"score": 0x0F9F}, 0x96, (0,), 0), ({"score": 0x0FA0}, 0x96, (0,), 0x0FA0),
    ):
        now, sequence = {**good, **changed}, _SeqRng(draws)
        with _instead(contact, may_duel_0802c500=lambda *_args: now["may"], _unit_officer_count=lambda *_args: now["officers"],
                      _duel_linked_martial_average_0805b380=lambda *_args: now["his"], _duel_linked_martial_max_0805b420=lambda *_args: now["mine"],
                      _duel_score_helper_0802aa98=lambda *_args: now["score"]), \
                _instead(battle_records, root_0805a6b8=lambda _state, officer: officer, commander_0805bea8=lambda *_args: now["commander"],
                         supplies_0805c0dc=lambda *_args: now["supplies"], men_0805acf8=lambda *_args: now["men"]):
            score = _dealt(sequence, contact.duel_score_08023ec4, fx.state, actor, target, strength, 1000)
        if score != wanted or sequence._index != len(draws):
            raise AssertionError(f"0x08023EC4 with {changed} and the strength {strength:#x}: {score} after {sequence._index} draws")

    # 0x08024984: the martial, the courage and the stamina before anybody is looked at; the answer is the leader of the unit.
    leader = fx.attackers[0][0].id
    for strength, martial, hardest, freshest, found, asked_for, wanted in (
        (0x77, 0x4F, 7, 100, target, "martial", 0xFFFF), (0x78, 79, 0, 100, target, "martial hardest", 0xFFFF),
        (0x78, 80, 0, 0x55, target, "martial hardest freshest", 0xFFFF), (0x78, 80, 0, 0x56, 0xFFFF, "martial hardest freshest best", 0xFFFF),
        (0x78, 80, 0, 0x56, target, "martial hardest freshest best root", leader), (0x77, 0x50, 0, 0x56, target, "martial hardest freshest best root", leader),
        (0x78, 24, 7, 0x56, target, "martial hardest freshest best root", leader), (0x78, 23, 7, 0x56, target, "martial hardest", 0xFFFF),
    ):
        _estimated(fx, fx.actor, (target,), strength=strength, men=701)
        asked: list[str] = []
        with _instead(commands_module, gba_officer_effective_martial_08006af4=_saying(asked, "martial", martial)), \
                _instead(battle_records, hardest_0805b4a4=_saying(asked, "hardest", hardest), freshest_0805b180=_saying(asked, "freshest", freshest),
                         root_0805a6b8=_saying(asked, "root", leader)), \
                _instead(m, best_enemy_08023b54=_saying(asked, "best", (found, 1, 1))):
            picked = m.whom_to_challenge_08024984(fx.state, actor)
        if picked != wanted or " ".join(asked) != asked_for:
            raise AssertionError(f"0x08024984 with {strength:#x} {martial} {hardest} {freshest:#x}: {picked} after {asked}")

    # 0x08026A84: from afar the attackers draw chance(0x41), the garrison's side does not mind the answer.
    before_the_choice, asked_all = "promised mole", "promised mole whom apart may"
    for changed, asked_for, wanted in (
        ({"men": 0x1D4D}, "", False), ({"promised": True}, "promised", False), ({"mole": True}, before_the_choice, False),
        ({"strength": 0x63}, before_the_choice, False), ({"share": 0x33}, before_the_choice, False), ({"whom": 0xFFFF}, before_the_choice + " whom", False),
        ({"may": False}, asked_all, False), ({}, asked_all + " duel", True), ({"apart": 2, "draws": (0x40,), "side": 1}, asked_all + " side", False),
        ({"apart": 2, "draws": (0x41,), "side": 1}, asked_all + " duel", True), ({"apart": 2, "draws": (0x40,)}, asked_all + " side duel", True),
    ):
        now = {"men": 701, "strength": 100, "share": 50, "promised": False, "mole": False, "whom": target, "apart": 1, "may": True, "side": 0, "draws": (), **changed}
        _estimated(fx, fx.actor, (target,), men=now["men"], strength=now["strength"], share=now["share"])
        asked, sequence, before = [], _SeqRng(now["draws"]), bytes(fx.state.memory)
        with _instead(m, promised_08008f4c=_saying(asked, "promised", now["promised"]), mole_08008f24=_saying(asked, "mole", now["mole"]),
                      whom_to_challenge_08024984=_saying(asked, "whom", now["whom"]), may_duel_0802c500=_saying(asked, "may", now["may"])), \
                _instead(battle_records, distance_0802cb60=_saying(asked, "apart", now["apart"]), side_0805bd18=_saying(asked, "side", now["side"])), \
                _instead(battle_orders_module, duel_0802b3b8=lambda _state, *given: asked.append("duel" if given == (actor, target) else given)):
            answer = _dealt(sequence, m.duels_08026a84, fx.state, actor)
        if answer is not wanted or " ".join(map(str, asked)) != asked_for or sequence._index != len(now["draws"]) or bytes(fx.state.memory) != before:
            raise AssertionError(f"0x08026A84 with {changed}: {answer} after {asked}")

    # The whole of 0x08026A84 beside the ROM: listing the targets draws nothing, the scorer 0x08023EC4 draws
    # chance(0x46) for a target alone in its unit, then 0x0802B3B8 runs; the weaker officer refuses (0x0802B2F8).
    for seed, challenged, changes in ((1, False, "seed+00=A67EC641 0200EFFA=1E0068 0200EFFE=64"), (9, True, "seed+00=3CCA6F2B 0200EFC8=C413 0200EFFA=1E0068 0200EFFE=64 0200FA42=C413")):
        fx = _new_fixture(attacker_count=2, defender_count=3)
        third, carrier, weak = (officer for officer, _unit in fx.defenders)
        cells = [(unit.x, unit.y) for _officer, unit in fx.defenders]
        for officer, cell, troops in (
            (weak, cells[0], 1000), (carrier, cells[1], 300), (third, cells[2], 300),
            *((officer, (unit.x, unit.y), troops) for (officer, unit), troops in zip(fx.attackers, (700, 800))),
        ):
            _place_unit(fx.state, officer, *cell, troops=troops, unit_type=0)
        _set_ability(fx.actor, martial=98)
        _set_ability(weak, martial=20)
        _estimated(fx, fx.actor)
        fx.battle.current_selected_officer_id = fx.actor.id
        rng.set_seed32(seed)
        answer, entered = _entered(_same_as_rom, 0x08026A84, changes, m.duels_08026a84, fx.state, fx.actor.id)
        if answer is not challenged or (0x0802B3B8 in entered) is not challenged:
            raise AssertionError(f"0x08026A84 seed {seed}: {answer} {[hex(at) for at in entered]}")


def audit_battle_ai_auto_charge_080267ec() -> None:
    m, contact = battle_loop_module, battle_contact_module

    # 0x08023D2C: beside the enemy, 0x0802C028, and more than 0x31 per cent of the power, half as much again against a commander.
    for apart, may, own, other, commander, wanted, powers in (
        (2, True, 50, 50, False, 0, 0), (1, False, 50, 50, False, 0, 0), (0, True, 50, 50, False, 50, 2), (1, True, 49, 51, False, 0, 2),
        (1, True, 50, 50, False, 50, 2), (1, True, 34, 66, True, 51, 2), (1, True, 33, 67, True, 0, 2),
    ):
        asked: list[tuple[int, ...]] = []
        with _instead(contact, may_charge_0802c028=lambda _state, *pair: pair == (1, 2) and may,
                      gba_battle_combat_power_core=lambda _state, officer, mode: asked.append((officer, mode)) or officer,
                      gba_battle_position_adjusted_power=lambda _state, one, two, _base: own if (one, two) == (1, 2) else other), \
                _instead(battle_records, distance_0802cb60=lambda *_args: apart, commander_0805bea8=lambda *_args: commander):
            score = contact.charge_score_08023d2c(object(), 1, 2)
        if score != wanted or asked != [(1, 0), (2, 0)][:powers]:
            raise AssertionError(f"0x08023D2C {apart} apart, {own} against {other}: {score} {asked}")
    ratio = commands_module._gba_banner_ratio_08071278
    if (ratio(0, 100), ratio(100, 0), ratio(0, 0)) != (1, 99, 50):
        raise AssertionError("0x08071278 leaves the bounds 1 and 99")

    # 0x08024934: the first of two enemies alike; nobody when no charge is worth anything.
    fx = _new_fixture(defender_count=2)
    enemies = [officer.id for officer, _unit in fx.defenders]
    for score, wanted in ((0x46, [(fx.actor.id, enemies[0])]), (0, [])):
        _estimated(fx, fx.actor, enemies, men=0x800)
        struck: list[tuple[int, ...]] = []
        with _instead(m, charge_score_08023d2c=lambda *_args: score, gba_battle_apply_direct_assault=lambda _state, *pair: struck.append(pair)):
            if m.charges_080267ec(fx.state, fx.actor.id) is not bool(wanted) or struck != wanted:
                raise AssertionError(f"0x08024934 with the score {score} twice: {struck}")

    # 0x080267EC: surrounded, a chance of twelve times the courage with three enemies around, a good one, in the fire, or short of food.
    for name, changed, calls, chances, wanted in (
        ("too few men", {"men": 0x7FF}, "", [], False), ("nobody", {"found": False}, "best", [], False),
        ("five around", {"around": 5}, "best around charge", [], True), ("three around", {"around": 3, "passes": True}, "best around hardest charge", [84], True),
        ("no courage", {"around": 3, "hardest": 0, "worth": 0x46}, "best around hardest charge", [0], True),
        ("a good one", {"worth": 0x46}, "best around charge", [], True), ("in the fire", {"burns": True}, "best around burns charge", [], True),
        ("nothing", {}, "best around burns", [], False), ("food for 20 rounds", {"enemy_food": 21}, "best around burns", [], False),
        ("food for 19 rounds", {"food": 19}, "best around burns charge", [], True),
    ):
        now = {"men": 0x800, "found": True, "around": 0, "hardest": 7, "passes": False, "worth": 0x45, "burns": False, "food": 20, "enemy_food": 20, **changed}
        fx = _new_fixture()
        actor, target = fx.actor.id, fx.target.id
        _set_round(fx.state, 0)
        _estimated(fx, fx.actor, (target,), men=now["men"], food=now["food"], enemy_food=now["enemy_food"])
        asked, drawn = [], []
        if now["men"] > 0x7FF:  # 0x08024934 notes who looks for an enemy
            m._who_looks(fx.state, actor, battle_records.men_0805acf8(fx.state, actor), 1)
        before = bytes(fx.state.memory)
        try:
            with _instead(m, best_enemy_08023b54=_saying(asked, "best", (target if now["found"] else 0xFFFF, now["worth"], now["worth"])),
                          gba_battle_apply_direct_assault=lambda _state, *pair: asked.append("charge" if pair == (actor, target) else pair)), \
                    _instead(battle_records, enemies_0804d658=_saying(asked, "around", list(range(now["around"]))),
                             hardest_0805b4a4=_saying(asked, "hardest", now["hardest"]), burning_0805c614=_saying(asked, "burns", now["burns"])), \
                    _instead(rng, chance=lambda percent: drawn.append(percent) or now["passes"]):
                answer = m.charges_080267ec(fx.state, actor)
        finally:
            _draw_from(None)
        if answer is not wanted or " ".join(map(str, asked)) != calls or drawn != chances or bytes(fx.state.memory) != before:
            raise AssertionError(f"0x080267EC {name}: {answer} {asked} {drawn}")

    # The whole of 0x080267EC: 3000 men beside 300.
    live = _new_fixture()
    actor, target = live.actor.id, live.target.id
    live.battle.current_selected_officer_id = actor
    battle_records.put(live.state, actor, 0x12, 3000)
    battle_records.put(live.state, target, 0x12, 300)
    _estimated(live, live.actor)
    charged, entered = _entered(_same_as_rom, 0x080267EC, "b30+07=02 b30+0B=05 b30+12=91 b30+16=00 b30+1A=EA b187+0A=FFFF b187+12=0000000000 b187+1A=80 city_work+06=FFFF city_work+1E=BB00 city_work+2E=E8030000 "
        "battle_work+08=02 battle_work+C2=FFFF battle_work+EA=1E seed+00=3AC079E4 0200EFC8=70 0200EFFA=1E00B80B01 0200FA42=70", m.charges_080267ec, live.state, actor)
    if (
        not charged or 0x08023B54 not in entered or _troops(live.target_unit) >= 300
        or battle_records.readiness_0805b044(live.state, actor) != 0 or not battle_records.ended_0805c15c(live.state, actor)
    ):
        raise AssertionError(f"0x080267EC with ten times the men: {charged}, {_troops(live.target_unit)} of 300 are left")


def audit_battle_ai_root_target_0200efbe_no_nearest_fallback() -> None:
    """The enemy of ``0x08026BA0`` is the first commander of the other side, ``0x0200EFBE``, however far away he is."""
    m = battle_loop_module
    fx = _new_fixture(defender_count=2)
    _set_mode_byte(fx.state, 0)
    chief = _estimated(fx, fx.actor).enemy_chief
    primary = next(officer for officer, _unit in fx.defenders if officer.id == chief)
    other = next(officer for officer, _unit in fx.defenders if officer.id != chief)
    _place_unit(fx.state, primary, 12, 5, troops=1000, unit_type=0)
    _place_unit(fx.state, other, 6, 5, troops=1000, unit_type=0)
    went: list[tuple[int, ...]] = []
    with _instead(m, decides_08022fa8=lambda state, officer: m._goes_for_the_chief(state, officer),
                  goes_for_08026ba0=lambda _state, *given: went.append(given) or True):
        m.unit_acts_08023354(fx.state, fx.actor.id)
    if went != [(fx.actor.id, chief, 12, 5)]:
        raise AssertionError(f"0x08026BA0 does not go for 0x0200EFBE {chief}: {went}")


def audit_enemy_trick_prefilter_08024f50() -> None:
    """``0x08024F50``: enough wits need no draw; a weak enemy ends it, then the temper draws."""
    fx = _new_fixture()
    actor = fx.actor.id
    _set_profile_half_1c(fx.state, fx.actor, 0x01F8, 7 << 3)
    _set_auto_trick_intelligence(fx.state, fx.actor, 0x46)
    chance = 7 * (battle_records.hardest_0805b4a4(fx.state, actor) - battle_records.softest_0805bfe8(fx.state, actor) + 7) // 2
    for strength, draws, wanted in ((0x77, (), False), (0x78, (chance - 1,), False), (0x78, (chance,), True)):
        _estimated(fx, fx.actor, strength=strength)
        sequence = _SeqRng(draws)
        if _dealt(sequence, battle_loop_module.may_try_a_trick_08024f50, fx.state, actor, 0x78) is not wanted or sequence._index != len(draws):
            raise AssertionError(f"0x08024F50 with the strength {strength:#x} against 0x78 is not {wanted}, {sequence._index} draws")
    _set_auto_trick_intelligence(fx.state, fx.actor, 0x45)
    _estimated(fx, fx.actor, strength=0x78)
    left = 100 - (0x45 + 4 * battle_records.softest_0805bfe8(fx.state, actor))
    for draw, wanted in ((left - 1, False), (left, True)):
        if _dealt(_SeqRng((draw, chance)), battle_loop_module.may_try_a_trick_08024f50, fx.state, actor, 0x78) is not wanted:
            raise AssertionError(f"0x08024F50 with the wits 0x45 and the draw {draw} is not {wanted}")


def audit_battle_ai_current_mode_no_side_fallback() -> None:
    """``0x0803FF80`` of the byte ``0x0200F452``: the modes 0..2 are side 0, 3..5 side 1, whoever acts."""
    fx = _new_fixture()
    for mode in range(6):
        _set_mode_byte(fx.state, mode)
        if (
            battle_records.side_on_turn(fx.state) != int(mode >= 3)
            or battle_records.battle_work(fx.state)[2] != mode
        ):
            raise AssertionError(f"current mode {mode} does not decode to its side")


def audit_battle_ai_ladder_side_mapping_0802231c() -> None:
    """``0x08022FA8``: the class of the unit, its side and whether it is the first commander ``0x0200EFBC`` choose the function."""
    m = battle_loop_module
    fx = _new_fixture(attacker_count=2, defender_count=2)
    (first, _a), (second, _b) = fx.attackers
    (off_first, _c), (off_second, _d) = fx.defenders
    names = {
        0x0802231C: "commander_defends_0802231c", 0x08022570: "defends_08022570", 0x080227EC: "commander_attacks_080227ec",
        0x080228F8: "attacks_080228f8", 0x08022A7C: "helper_acts_08022a7c",
    }
    for officer, unit_class, mode, chief, wanted in (
        (first, 0, 0, first, 0x0802231C), (second, 0, 0, first, 0x08022570), (off_first, 3, 3, off_first, 0x080227EC),
        (off_second, 3, 3, off_first, 0x080228F8), *((second, unit_class, 0, second, 0x08022A7C) for unit_class in (1, 2, 4, 5)),
    ):
        commands_module._gba_put_unit_mode_0805bc70(fx.state, officer.id, unit_class)
        _set_mode_byte(fx.state, mode)
        _estimated(fx, officer, chief=chief.id)
        asked: list[int] = []
        with _instead(m, saves_itself_08022b60=lambda *_args: False, out_of_the_fire_08022e78=lambda *_args: False,
                      persuades_08022ee4=lambda *_args: False, **{name: _saying(asked, at, True) for at, name in names.items()}):
            if not m.decides_08022fa8(fx.state, officer.id) or asked != [wanted]:
                raise AssertionError(f"0x08022FA8 with class {unit_class} in mode {mode}: {[hex(at) for at in asked]}, not 0x{wanted:08X}")


def audit_battle_ai_root_precheck_order_08022fa8() -> None:
    """``0x08022FA8``: ``0x08022B60``, ``0x08022E78``, ``0x08022EE4``, and only then the orders of the unit."""
    m = battle_loop_module
    fx = _new_fixture(attacker_count=2, defender_count=2)
    _set_mode_byte(fx.state, 0)
    _estimated(fx, fx.actor, chief=fx.actor.id)
    steps = ("saves_itself_08022b60", "out_of_the_fire_08022e78", "persuades_08022ee4", "commander_defends_0802231c")
    for last in range(len(steps)):
        asked: list[str] = []
        with _instead(m, **{name: _saying(asked, name, place == last) for place, name in enumerate(steps)}):
            if not m.decides_08022fa8(fx.state, fx.actor.id) or asked != list(steps[:last + 1]):
                raise AssertionError(f"0x08022FA8 does not stop after {steps[last]}: {asked}")


def audit_battle_ai_strict_failure_and_no_target_action_end() -> None:
    m = battle_loop_module

    def failing(error: Exception) -> Callable[..., Any]:
        def step(*_args: Any) -> Any:
            raise error
        return step

    def passes_on(error: Exception, function: Callable[..., Any], fx: BattleFixture) -> None:
        """The exception comes out as it is, and nothing in the memory has changed."""
        before = bytes(fx.state.memory)
        try:
            function(fx.state, fx.actor.id)
        except type(error) as exc:
            if exc is not error:
                raise
        else:
            raise AssertionError(f"{function.__name__} turned an exception into an answer")
        _unchanged(f"{function.__name__} before the exception", before, fx.state)

    fx = _new_fixture()
    _place_unit(fx.state, fx.actor, fx.actor_unit.x, fx.actor_unit.y, troops=700, unit_type=6)
    chooser, shot = ValueError("0x08024898"), RuntimeError("0x0802975C")
    with _instead(battle_records, gate_0803eea8=lambda _state: 0x64):
        with _instead(m, whom_to_bombard_08024898=failing(chooser)):
            passes_on(chooser, m.shoots_080266e8, fx)
        with _instead(m, whom_to_bombard_08024898=lambda *_args: fx.target.id, may_bombard_0802c560=lambda *_args: True,
                      gba_battle_apply_catapult_bombard=failing(shot)):
            passes_on(shot, m.shoots_080266e8, fx)

    for decided in (LookupError("0x08022FA8"), None):
        fx = _new_fixture()
        _set_mode_byte(fx.state, 0)
        fx.battle.current_selected_officer_id = fx.actor.id
        if decided is not None:
            m.look_at_the_battle_08023050(fx.state, fx.actor.id)
            with _instead(m, decides_08022fa8=failing(decided)):
                passes_on(decided, m.unit_acts_08023354, fx)
            continue
        # A commander 401: 0x0805A68C answers 0x02018588 for him, the record of city 0, and the way goes to the cell of its bytes +0x0A and +0x0B.
        _place_unit(fx.state, fx.actor, fx.actor_unit.x, fx.actor_unit.y, troops=700, unit_type=0)
        _estimated(fx, fx.actor, (), enemy_chief=401)
        before = bytes(fx.state.memory)
        went: list[tuple[int, ...]] = []
        with _instead(m, goes_for_08026ba0=lambda _state, *given: went.append(given) or True):
            m._goes_for_the_chief(fx.state, fx.actor.id)
        if went != [(fx.actor.id, 401, *fx.state.get_city(0).gba_runtime_raw_record[0x0A:0x0C])]:
            raise AssertionError(f"0x08026BA0 for the commander 401: {went}")
        _unchanged("the commander 401", before, fx.state)


def audit_battle_ai_wait_tail_08027b3c() -> None:
    """``0x08027B3C``: only the readiness goes; when ``0x0802542C`` says so the unit mends the gate first, ``0x080323C4``."""
    m = battle_loop_module
    for mends in (False, True):
        fx = _new_fixture()
        fx.battle.current_selected_officer_id = fx.actor.id
        _estimated(fx, fx.actor)
        mended: list[str] = []
        before = bytes(fx.state.memory)
        with _instead(battle_orders_module, repair_gate_080323c4=_saying(mended, "0x080323C4", None)):
            if mends:
                with _instead(m, mends_the_gate_0802542c=lambda *_args: True):
                    answer = m.waits_08027b3c(fx.state, fx.actor.id)
                if _kept_changes(before, bytes(fx.state.memory)) != "b30+16=00":
                    raise AssertionError(f"0x08027B3C changed {_kept_changes(before, bytes(fx.state.memory))}")
            else:
                answer = _same_as_rom(0x08027B3C, "b30+16=00", m.waits_08027b3c, fx.state, fx.actor.id)
        if not answer or len(mended) != mends:
            raise AssertionError(f"0x08027B3C, mending {mends}: {answer} {mended}")

    seed = 0x2542C
    rng.set_seed32(seed)
    if (rng.chance(0), rng.chance(100)) != (False, True) or rng.get_seed32() != _rng_seed_after_calls(seed, 2):
        raise AssertionError("0x08071468 draws once for 0, which is never true, and once for 100, which always is")
    if (rng.chance(101), rng.chance(0xFFFF)) != (True, True) or rng.get_seed32() != _rng_seed_after_calls(seed, 4):
        raise AssertionError("0x08071468 draws once for each number above 100 too, and is true")


def _ring_of_the_city(fx: BattleFixture) -> list[int]:
    """The leaders of the units of mode 0, on the map or not, in the order of their ring."""
    return battle_records.units_08040834(fx.state, 0, True)


def audit_battle_ai_appear_bushou_080277e4() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    city_id = fx.battle.current_battle_city_id
    city = fx.state.get_city(city_id)
    _force_battle_work_context(fx, city_id=city_id, mode=0)
    waiting = _prepare_waiting_resident(fx, city_id, force_id=fx.actor.force_id, soldiers=1600).id

    def residents() -> tuple[int, ...]:
        return tuple(commands_module._gba_season_chain(fx.state, city_id))

    if waiting not in residents():
        raise AssertionError("0x080273A8: the officer is not in the city before")
    _estimated(fx, fx.actor, strength=0, food=0)
    fx.battle.current_selected_officer_id = fx.actor.id
    units = _ring_of_the_city(fx)
    # 0x080273A8 takes the men and one stock of the city, joins up to three officers and gives them a cell.
    called, entered = _entered(_same_as_rom, 0x080277E4, "a37+00=FFFF a37+11=48 a102+00=99 a111+00=FFFF a111+11=48 a123+00=FFFF a123+11=48 a186+00=26 b30+0C=6F00 b37+08=8004 b37+10=6F00 b37+17=64 b37+1B=01 "
        "b111+08=80 b111+0A=0900 b111+0E=7B006F0030753848 b111+17=64 b111+1A=8801 b123+08=8004 b123+0E=25006F00 b123+17=64 b123+1B=01 city22+16=B400 "
        "force1+0C=C800 battle_work+28=6F00 seed+00=56BB1751 0200F03C=FFFFFFFFFFFFFFFFFFFFFFFF1B 0200F04A=19 0200F04C=18 0200F04E=16 0200F050=1C "
        "0200F052=380*07DE3C99 0200F1D0=FFFF 0200F1D4=FFFF 0200F1D8=FFFF 0200F1DC=FFFF 0200F1E0=FFFF 0200F1E4=FFFF 0200F1E8=FFFF 0200F1EC=FFFF 0200F1F0=FFFF "
        "0200FEA4=B400 0200FEA8=C800 020106A8=6F 020106AA=7B00 020106AE=46 020106B0=9A 020106B2=01 020106B4=26 020106B6=99 020106B8=66 020106BA=FFFF", battle_loop_module.calls_officers_080277e4, fx.state, fx.actor.id)
    if not called or 0x080273A8 not in entered or _ring_of_the_city(fx) != [*units, 111] or 111 in units:
        raise AssertionError(f"0x080277E4 did not bring the officer 111: {called} {units} -> {_ring_of_the_city(fx)}")
    if 111 in residents() or 111 in city.stationed_officers:
        raise AssertionError(f"0x080097AC left the officer 111 in the city: {residents()}")


def audit_battle_ai_appear_bushou_mode_ring_link_0805a924() -> None:
    # 0x0805A924 puts the root of an appearing unit behind the others of its ring (runtime-B +0x0C).
    fx = _new_fixture(attacker_count=3, defender_count=1, troops_100=20, source_soldiers_100=500)
    city_id = fx.battle.current_battle_city_id
    expected = _ring_of_the_city(fx)
    if len(expected) != 3:
        raise AssertionError(f"0x0805A924 fixture ring: {expected}")
    _force_battle_work_context(fx, city_id=city_id, mode=0)
    for leader, changes in ((111, (
        "a70+00=FFFF a70+11=48 a102+00=99 a111+00=FFFF a111+11=48 a123+00=FFFF a123+11=48 a186+00=66 b38+0C=6F00 b70+08=8004 b70+10=6F00 b70+17=64 b70+1B=01 "
        "b111+08=80 b111+0A=0900 b111+0E=7B006F0030753848 b111+17=64 b111+1A=8801 b123+08=8004 b123+0E=46006F00 b123+17=64 b123+1B=01 city22+16=8C00 "
        "force1+0C=8C00 battle_work+28=6F00 seed+00=56BB1751 0200F03C=FFFFFFFFFFFFFFFFFFFFFFFF1B 0200F04A=19 0200F04C=18 0200F04E=16 0200F050=1C "
        "0200F052=380*07DE3C99 0200F1D0=FFFF 0200F1D4=FFFF 0200F1D8=FFFF 0200F1DC=FFFF 0200F1E0=FFFF 0200F1E4=FFFF 0200F1E8=FFFF 0200F1EC=FFFF 0200F1F0=FFFF "
        "0200FEA4=8C00 0200FEA8=8C00 020106A8=6F 020106AA=7B 020106AC=46 020106AE=9A 020106B0=99 020106B4=FFFFFFFF"
    )), (154, (
        "a102+00=FFFF a102+11=48 a153+00=FFFF a153+11=48 a154+11=48 a186+00=FFFF b102+08=8004 b102+10=9A00 b102+17=64 b102+1B=01 b111+0C=9A00 b153+08=8004 "
        "b153+0E=66009A00 b153+17=64 b153+1B=01 b154+08=80 b154+0A=0800 b154+0E=99009A00B0363848 b154+17=64 b154+1A=8801 city22+16=00 city22+1F=0000 "
        "force1+0C=00 battle_work+26=9A00 seed+00=308DC692 0200F048=1D 0200F04A=1A 0200F04C=19 0200F04E=FFFF19 0200FEA4=00 0200FEA8=00 020106A8=9A 020106AA=99 "
        "020106AC=66 020106AE=FFFFFFFF"
    ))):
        _same_as_rom(0x080273A8, changes, battle_loop_module.officers_join_080273a8, fx.state, 0)
        expected.append(leader)
        if _ring_of_the_city(fx) != expected:
            raise AssertionError(f"0x0805A924 chain {_ring_of_the_city(fx)} != {expected}")


def audit_battle_ai_appear_bushou_troop_gauge_0805ad1c() -> None:
    # 0x080273A8 writes the troops (0x0805AD1C at 0x08027724) and the city's quality (0x0805AF0C, 0x0805AF6C at 0x08027746..0x0802777E).
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=800)
    city_id = fx.battle.current_battle_city_id
    city = fx.state.get_city(city_id)
    _force_battle_work_context(fx, city_id=city_id, mode=0)
    units = _ring_of_the_city(fx)
    battle_loop_module.officers_join_080273a8(fx.state, 0)
    leader = _ring_of_the_city(fx)[-1]
    if leader in units or battle_records.men_0805acf8(fx.state, leader) != 30000:
        raise AssertionError(f"0x080273A8 gives the unit {leader} 300 hundreds of men, not {battle_records.men_0805acf8(fx.state, leader)}")
    unit, record = Unit(fx.state, leader), city.gba_runtime_raw_record
    if (unit.training, unit.morale) != (record[0x20], record[0x1F]):
        raise AssertionError(f"0x08027746: the unit has {(unit.training, unit.morale)}, the city {(record[0x20], record[0x1F])}")


def audit_battle_materialize_root_troop_gauge_080b7fac_0805ad1c() -> None:
    # 0x080B7FAC writes the men (0x080B81A6: 0x0805AD1C) and, at 0x080B81C2, the quality +0x20 and +0x1F of the city each side comes from;
    # the pursuit 0x080571C8 reads the men of a unit that was never hurt too.
    fx = _new_fixture(
        attacker_count=1, defender_count=1, troops_100=13, source_soldiers_100=800, target_defender_soldiers=1291, shape_basic_positions=False)
    table = fx.state.gba_city_runtime_table_raw
    for (officer, unit), city_id in ((fx.attackers[0], fx.battle.current_battle_city_id), (fx.defenders[0], 23)):
        record = table[city_id * 0x5C:][:0x5C]
        if (unit.training, unit.morale) != (record[0x20], record[0x1F]) or unit.soldiers <= 0:
            raise AssertionError(f"0x080B81C2 officer {officer.id}: {(unit.training, unit.morale)}, {unit.soldiers} men, city {record.hex()}")


def audit_battle_ai_retreat_waiting_officer_apply_080588ec() -> None:
    # 0x08058BAC sends each waiting officer (0x0800A9E4 with 0x10) away through 0x080588EC; 0x0805CD38 takes his men
    # (0x0805CD8E) before the pursuit 0x0805746C, so nobody is lost on the way; 0x0805BC70(officer, 0) sets +0x1A = 0x0100.
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=800)
    city_id = fx.battle.current_battle_city_id
    _force_battle_work_context(fx, city_id=city_id, mode=0)
    resident = _prepare_waiting_resident(fx, city_id, force_id=fx.actor.force_id, soldiers=2233)
    number = resident.id

    # The men of an officer stand at +0x12 of his record alone, in the battle and outside of it.
    if battle_records.men_0805acf8(fx.state, number) != 2233:
        raise AssertionError(f"0x0805ACF8 reads {battle_records.men_0805acf8(fx.state, number)} of 2233 men")
    _same_as_rom(0x0805CD38, "b1+12=0000", commands_module._gba_reset_runtime_b_0805cd38, fx.state, number)
    row = resident.gba_runtime_b_raw_record
    if row[0x0A:0x17] != b"\xFF" * 6 + number.to_bytes(2, "little") + bytes(5) or row[0x18] != 0 or row[0x1A:] != bytes(2):
        raise AssertionError(f"0x0805CD38 leaves {row.hex()}")
    if battle_records.men_0805acf8(fx.state, number) != 0:
        raise AssertionError("0x0805CD8E left men to the reserve")
    _same_as_rom(0x0805BC70, "b1+1B=01", commands_module._gba_put_unit_mode_0805bc70, fx.state, number, 0)
    if resident.battle_runtime_flags1a != 0x0100:
        raise AssertionError(f"0x0805BC70(0) must set +0x1A = 0x0100, not {resident.battle_runtime_flags1a:#06x}")


def audit_battle_occupancy_deployed_units_only_0802f7b4() -> None:
    """Who is on the map stands in the grid ``0x0200F466``: an officer with the cell and the men of an old battle in his record is not."""
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    state = fx.state
    units = {unit.officer_id for unit in _units(state)}
    reserve = next(officer.id for officer in state.officers if officer.id not in units)
    free = next(cell for cell in _neighbor_cells(fx.battle, *battle_records.cell_0805a780(state, fx.actor.id))
                if battle_records.occupant_0803df98(state, *cell) == 0xFFFF)
    for at, value, size in ((0x0A, free[0], 1), (0x0B, free[1], 1), (0x12, 2400, 2), (0x15, 100, 1)):
        battle_records.put(state, reserve, at, value, size)
    held = {battle_records.occupant_0803df98(state, x, y) for x in range(20) for y in range(11)} - {0xFFFF}
    if held != units or reserve in battle_records.steady_enemies_0804d724(state, fx.actor.id, False):
        raise AssertionError(f"0x0200F466 holds {sorted(held)}, in the battle are {sorted(units)}")


def audit_battle_ai_make_away_08026590() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    state, city_id = fx.state, fx.battle.current_battle_city_id
    around = state.get_city(city_id).connected_cities
    for number in around:
        _set_city_owner_runtime_080a8960(state, number, -1)
    _force_battle_work_context(fx, city_id=city_id, mode=0)
    _prepare_waiting_resident(fx, city_id, force_id=fx.actor.force_id, soldiers=1600)
    fx.battle.current_selected_officer_id = fx.actor.id
    _estimated(fx, fx.actor)
    residents = tuple(commands_module._gba_season_chain(state, city_id))
    # All the officers of the city go to the city 0x08058948 draws: 0x080265EA..0x08026626 runs as long as one is left.
    sent = _same_as_rom(0x08026590, (
        "a1+09=17 a37+00=6F a37+09=17 a38+00=FFFF a70+00=FFFF a102+00=FFFF a111+09=17 a123+00=01 a123+09=17 a153+00=FFFF a154+00=FFFF a179+11=00 a182+00=2500 "
        "a186+00=B3 a186+09=17 b1+12=0000 b1+1A=80 b37+10=2500 b37+1A=80 b38+0C=4600 b38+10=2600 b38+1A=8001 b70+0C=6600 b70+10=4600 b70+1A=8001 b102+0C=9900 "
        "b102+10=6600 b102+1A=8001 b111+10=6F00 b111+1A=80 b123+10=7B00 b123+1A=80 b153+0C=9A00 b153+10=9900 b153+1A=8001 b154+10=9A00 b154+1A=8001 b186+10=BA00 "
        "b186+1A=80 city22+02=FFFF city23+02=BA city_work+24=2600 seed+00=EBB444C7"
    ), battle_loop_module.sends_officers_away_08026590, state, fx.actor.id)
    # Whoever fails the draw of 0x080588EC is taken: +0x1A = 0x0180, on the ring of the prisoners at 0x0200F3EC +0x24.
    taken = {number for number in residents if battle_records.half(state, number, 0x1A) == 0x0180}
    if (
        not sent or len(residents) < 2 or tuple(commands_module._gba_season_chain(state, city_id)) or 23 not in around
        or taken != {38, 70, 102, 153, 154} or any(state.get_officer(number).city_id != 23 for number in residents if number not in taken)
    ):
        raise AssertionError(f"0x08026590 left somebody of {residents} in the city, taken {taken}")


def audit_battle_ai_friend_mirrored_08026ec4() -> None:
    m = battle_loop_module
    fx = _new_fixture(attacker_count=2, defender_count=1, troops_100=20, source_soldiers_100=500)
    (friend_officer, _friend_unit), (actor_officer, _actor_unit) = fx.attackers
    friend, actor, enemy = friend_officer.id, actor_officer.id, fx.target.id
    _set_mode_byte(fx.state, 0)
    for officer, x, y in ((friend_officer, 5, 5), (actor_officer, 4, 5), (fx.target, 15, 9)):
        _place_unit(fx.state, officer, x, y, troops=2000, unit_type=0)
    _clear_occupancy_grid(fx.battle)
    for number, cell in ((friend, (5, 5)), (actor, (4, 5)), (enemy, (15, 9))):
        _set_occupancy_officer_cells(fx.battle, number, (cell,))

    # The steps with their answers put in, each with the numbers it must be asked for.
    walk = "press walk"
    beside = walk + " gate shoot weakest"
    blow = beside + " charge castle"
    for changed, calls, wanted in (
        ({"press": enemy, "goes": True}, "press goes", True), ({"press": enemy}, "press goes", False), ({"walk": 1}, walk, True),
        ({"gate": True}, walk + " gate", True), ({"shoot": True}, walk + " gate shoot", True), ({"weakest": 0xFFFF}, beside + " wait", True),
        ({"charge": True}, beside + " charge", True), ({"castle": 0}, blow + " leadership units together", True),
        ({"better": True}, blow + " list engine around better", True), ({}, blow + " list engine around better plain", True),
        ({"engine": True}, blow + " list engine", False),
    ):
        now = {"press": 0xFFFF, "goes": False, "walk": 0, "gate": False, "shoot": False, "weakest": enemy, "wait": True, "charge": False, "castle": 1,
               "leadership": 90, "units": [actor, friend], "together": None, "list": None, "engine": False, "around": [], "better": False, "plain": None, **changed}
        asked: list[str] = []

        def step(name: str, *numbers: int) -> Callable[..., Any]:
            def answer(_state: Any, *given: Any) -> Any:
                asked.append(name if given[:len(numbers)] == numbers else f"{name}{given}")
                return (now[name], 0) if name == "press" else now[name]
            return answer

        _estimated(fx, actor_officer, (enemy,), chief=friend)
        with _instead(m, enemies_near_08024acc=step("press", friend), goes_for_08026ba0=step("goes", actor, enemy, 15, 9),
                      walks_08030f44=step("walk", actor, 5, 5), strikes_the_gate_08026294=step("gate", actor), shoots_080266e8=step("shoot", actor),
                      weakest_beside_080248e4=step("weakest", actor), waits_08027b3c=step("wait", actor), charges_080267ec=step("charge", actor),
                      gba_battle_cooperative_helper_list=step("units", actor, enemy), gba_battle_cooperative_handler_08029bd4=step("together", actor, enemy),
                      _list_the_enemies=step("list"), takes_a_better_cell_08025bc0=step("better", actor, enemy, 0),
                      gba_battle_attack_apply_normal=step("plain", actor, enemy)), \
                _instead(battle_records, castle_0803f000=step("castle"), siege_0805bb6c=step("engine", actor), enemies_0804d658=step("around", actor)), \
                _instead(commands_module, gba_officer_chain_max_effective_leadership_0805b670=step("leadership", actor)):
            answer = m.helps_08026ec4(fx.state, actor)
        if answer is not wanted or " ".join(asked) != calls:
            raise AssertionError(f"0x08026EC4 with {changed}: {answer} {asked}")

    # The chief 0x0200EFBC need not be an officer: 0x0805A68C reads what lies at 0x020159C8 + (number - 1) * 0x1C.
    kept = bytes(fx.state.memory)
    for number, changes in ((500, "b37+0B=03 b37+16=00 b37+1A=88 battle_work+96=2500 battle_work+E6=FFFF seed+00=49FC31FD 0200EFFA=F401D10704 0200F03E=04 0200F040=07 0200F042=0A "
        "0200F044=0D 0200F046=10 0200F048=13 0200F04A=16 0200F04C=25*79F2669C 0200F066=08 0200F068=08 0200F06A=0B 0200F06C=0D 0200F06E=10 0200F070=13 "
        "0200F072=16 0200F074=25*70442AB7 0200F08E=0C 0200F090=0C 0200F092=0F 0200F094=0E 0200F096=11 0200F098=13 0200F09A=16 0200F09C=25*7729EEAE 0200F0B6=10 "
        "0200F0B8=10 0200F0BA=12 0200F0BC=11 0200F0BE=14 0200F0C0=14 0200F0C2=17 0200F0C4=25*6328B2E1 0200F0DE=14 0200F0E0=14 0200F0E2=16 0200F0E4=14 "
        "0200F0E6=17 0200F0E8=17 0200F0EA=27*0951B57F 0200F106=18 0200F108=18 0200F10A=35*E718B199 0200F12E=198*E67CD34E 0200F1F8=01 0200F1FA=02 0200F1FC=0C "
        "0200F204=14 0200F20C=01 0200F20E=14 0200F210=02 0200F212=16 0200F214=15 0200F216=28 0200F218=03 0200F21A=17 0200F21C=2A 0200F21E=29 0200F220=3C "
        "0200F222=04 0200F224=18 0200F226=2C 0200F228=2B 0200F22A=3E 0200F22C=3D 0200F22E=50 0200F230=05 0200F232=19 0200F234=2D 0200F236=40 0200F238=3F "
        "0200F23A=06 0200F23C=1A 0200F23E=2E 0200F240=52 0200F242=51 0200F244=64 0200F246=42 0200F248=41 0200F24A=54 0200F24C=53 0200F24E=07 0200F250=1B "
        "0200F252=2F 0200F254=43 0200F256=56 0200F258=55 0200F25A=66 0200F25C=65 0200F25E=78"), (401, "b37+0A=0606 b37+16=00 b37+1A=88 battle_work+E6=FFFF battle_work+112=2500 seed+00=75085CE6 0200EFFA=9101D10704 0200F03C=171*3829B23F 0200F0E8=14 "
        "0200F0EA=14 0200F0EC=35*07CD5887 0200F110=11 0200F112=11 0200F114=13 0200F116=13 0200F118=27*973520DC 0200F134=13 0200F136=0F 0200F138=0E 0200F13A=0E "
        "0200F13C=10 0200F13E=10 0200F140=13 0200F142=13 0200F144=19*F0332FF2 0200F158=14 0200F15A=10 0200F15C=0F 0200F15E=0B 0200F160=0B 0200F162=0B "
        "0200F164=0D 0200F166=0D 0200F168=10 0200F16A=10 0200F16C=13 0200F16E=17*9A6E3BD2 0200F180=10 0200F182=0C 0200F184=0C 0200F186=08 0200F188=08 "
        "0200F18A=08 0200F18C=0A 0200F18E=0A 0200F190=0D 0200F192=10 0200F194=13 0200F196=17*9A6E3BD2 0200F1A8=10 0200F1AA=0C 0200F1AC=08 0200F1AE=04 "
        "0200F1B0=04 0200F1B2=04 0200F1B4=07 0200F1B6=0A 0200F1B8=0D 0200F1BA=10 0200F1BC=13 0200F1BE=19*693A7E48 0200F1D2=FEFF08 0200F1D6=FEFF 0200F1DA=FEFF08 "
        "0200F1DE=FEFF0D 0200F1E2=FEFF13 0200F1E6=FEFFFEFFFEFFFEFFFEFFFEFFFEFF 0200F1F8=01 0200F1FA=02 0200F1FC=0C 0200F204=12 0200F20A=CE 0200F20C=BA "
        "0200F20E=BB 0200F210=B9 0200F212=BC 0200F214=A6 0200F216=A7 0200F218=A5 0200F21A=D0 0200F21C=CC 0200F21E=B8 0200F220=A8 0200F222=A9 0200F224=BD "
        "0200F226=92 0200F228=93 0200F22A=91 0200F22C=A4 0200F22E=B7 0200F230=A3 0200F232=94 0200F234=95 0200F236=AA 0200F238=BE 0200F23A=D2 0200F23C=7E "
        "0200F23E=7F 0200F240=7D 0200F242=90 0200F244=8F 0200F246=CA 0200F248=B6 0200F24A=A2 0200F24C=80 0200F24E=81 0200F250=96 0200F252=97 0200F254=AB "
        "0200F256=BF 0200F258=6A 0200F25A=6B 0200F25C=69 0200F25E=7C 0200F260=7B 0200F262=8D 0200F264=6C 0200F266=6D 0200F268=82 0200F26A=83 0200F26C=98 "
        "0200F26E=AC 0200F270=C0 0200F272=D4 0200F274=8E 0200F276=B5 0200F278=A1 0200F27A=56 0200F27C=57 0200F27E=55"), (12, "b37+16=00 0200EFFA=2500D00701 0200F03C=440*E742BFE7 0200F1F8=01 0200F1FA=02 0200F1FC=0C 0200F20A=EB14"), (0xFFFF, "b37+0B=03 b37+16=00 b37+1A=88 battle_work+96=2500 battle_work+E6=FFFF seed+00=49FC31FD 0200EFFC=D10704 0200F03E=04 0200F040=07 0200F042=0A 0200F044=0D "
        "0200F046=10 0200F048=13 0200F04A=16 0200F04C=25*79F2669C 0200F066=08 0200F068=08 0200F06A=0B 0200F06C=0D 0200F06E=10 0200F070=13 0200F072=16 "
        "0200F074=25*70442AB7 0200F08E=0C 0200F090=0C 0200F092=0F 0200F094=0E 0200F096=11 0200F098=13 0200F09A=16 0200F09C=25*7729EEAE 0200F0B6=10 0200F0B8=10 "
        "0200F0BA=12 0200F0BC=11 0200F0BE=14 0200F0C0=14 0200F0C2=17 0200F0C4=25*6328B2E1 0200F0DE=14 0200F0E0=14 0200F0E2=16 0200F0E4=14 0200F0E6=17 "
        "0200F0E8=17 0200F0EA=27*0951B57F 0200F106=18 0200F108=18 0200F10A=35*E718B199 0200F12E=198*E67CD34E 0200F1F8=01 0200F1FA=02 0200F1FC=0C 0200F204=14 "
        "0200F20C=01 0200F20E=14 0200F210=02 0200F212=16 0200F214=15 0200F216=28 0200F218=03 0200F21A=17 0200F21C=2A 0200F21E=29 0200F220=3C 0200F222=04 "
        "0200F224=18 0200F226=2C 0200F228=2B 0200F22A=3E 0200F22C=3D 0200F22E=50 0200F230=05 0200F232=19 0200F234=2D 0200F236=40 0200F238=3F 0200F23A=06 "
        "0200F23C=1A 0200F23E=2E 0200F240=52 0200F242=51 0200F244=64 0200F246=42 0200F248=41 0200F24A=54 0200F24C=53 0200F24E=07 0200F250=1B 0200F252=2F "
        "0200F254=43 0200F256=56 0200F258=55 0200F25A=66 0200F25C=65 0200F25E=78"), (1000, "b37+0B=03 b37+16=00 b37+1A=88 battle_work+96=2500 battle_work+E6=FFFF seed+00=49FC31FD 0200EFFA=E803D10704 0200F03E=04 0200F040=07 0200F042=0A "
        "0200F044=0D 0200F046=10 0200F048=13 0200F04A=16 0200F04C=25*79F2669C 0200F066=08 0200F068=08 0200F06A=0B 0200F06C=0D 0200F06E=10 0200F070=13 "
        "0200F072=16 0200F074=25*70442AB7 0200F08E=0C 0200F090=0C 0200F092=0F 0200F094=0E 0200F096=11 0200F098=13 0200F09A=16 0200F09C=25*7729EEAE 0200F0B6=10 "
        "0200F0B8=10 0200F0BA=12 0200F0BC=11 0200F0BE=14 0200F0C0=14 0200F0C2=17 0200F0C4=25*6328B2E1 0200F0DE=14 0200F0E0=14 0200F0E2=16 0200F0E4=14 "
        "0200F0E6=17 0200F0E8=17 0200F0EA=27*0951B57F 0200F106=18 0200F108=18 0200F10A=35*E718B199 0200F12E=198*E67CD34E 0200F1F8=01 0200F1FA=02 0200F1FC=0C "
        "0200F204=14 0200F20C=01 0200F20E=14 0200F210=02 0200F212=16 0200F214=15 0200F216=28 0200F218=03 0200F21A=17 0200F21C=2A 0200F21E=29 0200F220=3C "
        "0200F222=04 0200F224=18 0200F226=2C 0200F228=2B 0200F22A=3E 0200F22C=3D 0200F22E=50 0200F230=05 0200F232=19 0200F234=2D 0200F236=40 0200F238=3F "
        "0200F23A=06 0200F23C=1A 0200F23E=2E 0200F240=52 0200F242=51 0200F244=64 0200F246=42 0200F248=41 0200F24A=54 0200F24C=53 0200F24E=07 0200F250=1B "
        "0200F252=2F 0200F254=43 0200F256=56 0200F258=55 0200F25A=66 0200F25C=65 0200F25E=78")):
        _estimated(fx, actor_officer, (), chief=number)
        fx.battle.current_selected_officer_id = actor
        rng.set_seed32(1)
        if not _same_as_rom(0x08026EC4, changes, m.helps_08026ec4, fx.state, actor):
            raise AssertionError(f"0x08026EC4 for the chief {number} answers 0")
        fx.state.view[:] = kept

    # Nobody near: from the friend's side to the wait, which only takes the readiness; the ruler (0x08009040) counts in 0x08022B60 alone.
    _estimated(fx, actor_officer, (), chief=friend)
    root = battle_records.root_0805a6b8(fx.state, actor)
    battle_records.put(fx.state, root, 0x16, 7, 1)
    fx.battle.current_selected_officer_id = actor
    answer, entered = _entered(_same_as_rom, 0x08026EC4, "b37+16=00 0200EFFA=2500D00701", m.helps_08026ec4, fx.state, actor)
    steps = [0x08024ACC, 0x08030F44, 0x08026294, 0x080266E8, 0x080248E4, 0x08027B3C]
    if not answer or [at for at in entered if at in steps] != steps or 0x08009040 in entered:
        raise AssertionError(f"0x08026EC4 with nobody near: {[hex(at) for at in entered]}")


def _hungry_enemy(mode: int, step: str) -> tuple[bool, list[str]]:
    """The unit of the mode when the other side goes hungry, the ``step`` that comes first refused, and what is asked."""
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    _force_battle_work_context(fx, city_id=fx.battle.current_battle_city_id, mode=mode)
    officer = fx.actor if mode == 0 else fx.target
    _estimated(fx, officer, hungry=1 if mode == 0 else 0, besieged=0)
    ladder = {
        (0, "helps_08026ec4"): battle_loop_module.defends_08022570, (3, "helps_08026ec4"): battle_loop_module.attacks_080228f8,
        (3, "moves_away_08025f30"): battle_loop_module.commander_attacks_080227ec,
    }[mode, step]
    asked: list[str] = []
    with _instead(battle_loop_module, **{step: _saying(asked, step, False)}, waits_08027b3c=_saying(asked, "waits_08027b3c", True)):
        return ladder(fx.state, officer.id), asked


def audit_battle_ai_off_zako_forced_friend_mirror_order_080228f8() -> None:
    if _hungry_enemy(3, "helps_08026ec4") != (True, ["helps_08026ec4", "waits_08027b3c"]):
        raise AssertionError("0x080228F8 against a hungry enemy: 0x08026EC4, then 0x08027B3C")


def audit_battle_ai_def_zako_forced_friend_mirror_order_08022570() -> None:
    if _hungry_enemy(0, "helps_08026ec4") != (True, ["helps_08026ec4", "waits_08027b3c"]):
        raise AssertionError("0x08022570 against a hungry enemy: 0x08026EC4, then 0x08027B3C")


def audit_battle_ai_off_top_forced_escape_order_080227ec() -> None:
    if _hungry_enemy(3, "moves_away_08025f30") != (True, ["moves_away_08025f30", "waits_08027b3c"]):
        raise AssertionError("0x080227EC against a hungry enemy: 0x08025F30, then 0x08027B3C")


def audit_gate_assault_0802bf6c() -> None:
    def set_city_work(fx: BattleFixture, *, map_class: int = 0, mode_flag: int = 0, gate_state: int = 20) -> None:
        for at, value in ((0x0C, map_class), (0x10, mode_flag), (0x11, gate_state)):
            battle_records.put_city(fx.state, at, bytes((value,)))

    def sync_b15(fx: BattleFixture, officer: Any, value: int) -> None:
        battle_records.put(fx.state, officer.id, 0x15, value, 1)

    def strikes(fx: BattleFixture, officer: Any, gx: int, gy: int, changes: str, expected: int = 1) -> None:
        fx.battle.current_selected_officer_id = officer.id
        returned = _same_as_rom(0x0802BF6C, changes, battle_contact_module.gba_battle_gate_cell_assault_0802bf6c, fx.state, gx, gy)
        if returned != expected:
            raise AssertionError(f"0x0802BF6C({gx}, {gy}) of {officer.id} returned {returned}")

    # 0x0805AFA8 subtracts to zero, 0x0805AFEC adds only for units with men and caps at 100.
    fx = _new_fixture()
    sync_b15(fx, fx.actor, 9)
    battle_records.dishearten_0805afa8(fx.state, fx.actor.id, 15)
    if battle_records.byte(fx.state, fx.actor.id, 0x15) != 0:
        raise AssertionError("0x0805AFA8 goes below 0")
    sync_b15(fx, fx.actor, 93)
    battle_records.cheer_0805afec(fx.state, fx.actor.id, 15)
    if battle_records.byte(fx.state, fx.actor.id, 0x15) != 100:
        raise AssertionError("0x0805AFEC capped add mismatch")
    _place_unit(fx.state, fx.actor, fx.actor_unit.x, fx.actor_unit.y, troops=0, unit_type=2)
    sync_b15(fx, fx.actor, 70)
    battle_records.cheer_0805afec(fx.state, fx.actor.id, 15)
    if battle_records.byte(fx.state, fx.actor.id, 0x15) != 70:
        raise AssertionError("0x0805AFEC zero-troop gate mismatch")

    # Side 0 and gate-state zero reject before RNG or any runtime/global/route write.
    for _label, actor_side_one, gate_state in (
        ("side0", False, 20),
        ("gate_zero", True, 0),
    ):
        fx = _new_fixture()
        actor = fx.target if actor_side_one else fx.actor
        _place_unit(fx.state, actor, 5, 5, troops=700, unit_type=0)
        gx, gy = _cell_beside(fx.battle, 5, 5, 1)
        _set_low_tag(fx.battle, gx, gy, 0x0D)
        set_city_work(fx, gate_state=gate_state)
        strikes(fx, actor, gx, gy, "", 0)  # neither side 0 nor a broken gate

    # A foot unit draws rand(3), rand(3): power / 3000 + roll + 1 off the gate, and the unit has acted.
    fx = _new_fixture()
    actor = fx.target
    _place_unit(fx.state, actor, 5, 5, troops=700, unit_type=0)
    gx, gy = _cell_beside(fx.battle, 5, 5, 1)
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    set_city_work(fx, gate_state=20)
    strikes(fx, actor, gx, gy, "b187+07=01 b187+16=00 b187+1A=E8 city_work+11=13 seed+00=FB16C48E")

    # The city-work 0x10 flag plus map class 0x16..0x1C switches only the
    # ordinary-unit divisor/base pair: power/2000 + rand(3) + 2.
    fx = _new_fixture()
    actor = fx.target
    _place_unit(fx.state, actor, 5, 5, troops=700, unit_type=0)
    gx, gy = _cell_beside(fx.battle, 5, 5, 1)
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    set_city_work(fx, map_class=0x16, mode_flag=1, gate_state=20)
    strikes(fx, actor, gx, gy, "b187+07=02 b187+16=00 b187+1A=E8 city_work+11=11 seed+00=1873A009")

    # A one-point gate reaches the exact B8C4 -> message -> B800 -> B858 tail:
    # mode 3 linked roots gain 15 capped at 100; mode 0 roots lose floor(b15/2).
    fx = _new_fixture()
    actor = fx.target
    _place_unit(fx.state, actor, 5, 5, troops=700, unit_type=0)
    sync_b15(fx, fx.actor, 81)
    sync_b15(fx, actor, 70)
    gx, gy = _cell_beside(fx.battle, 5, 5, 1)
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    set_city_work(fx, gate_state=1)
    strikes(fx, actor, gx, gy, "b30+15=29 b187+07=01 b187+15=5500 b187+1A=E8 city_work+11=00 seed+00=1873A009")
    if (battle_records.byte(fx.state, actor.id, 0x15), battle_records.byte(fx.state, fx.actor.id, 0x15)) != (85, 41):
        raise AssertionError("the open gate gives 0x0802B858 half off and 0x0802B800 15 more")

    # The second cell of a ram counts (0x0803F050 -> 0x0803F7F0); a catapult needs 0x18 < d^2+h^2 <= 0x34.
    fx = _new_fixture()
    actor = fx.target
    _place_unit(fx.state, actor, 5, 5, troops=700, unit_type=5)
    set_city_work(fx, map_class=0, mode_flag=0, gate_state=20)
    gx, gy = _cell_beside(fx.battle, *_cell_beside(fx.battle, 5, 5, 2), 1)
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    if not battle_contact_module.may_strike_gate_0802bdb4(fx.state, actor.id, gx, gy) or gba_battle_hex_distance(5, 5, gx, gy) == 1:
        raise AssertionError(f"0x0802BDB4: the second cell of the ram does not count at {(gx, gy)}")
    strikes(fx, actor, gx, gy, "b187+07=01 b187+16=00 b187+1A=ED city_work+11=08 seed+00=FB16C48E")

    fx = _new_fixture()
    actor = fx.target
    _place_unit(fx.state, actor, 2, 5, troops=700, unit_type=6)
    set_city_work(fx, gate_state=20)
    gx, gy = next(
        (x, y) for y in range(11) for x in range(20)
        if battle_route_module.gba_battle_route_valid_cell(x, y) and 0x18 < gba_battle_hex_distance(2, 5, x, y) ** 2 <= 0x34
        and (x, y) != (fx.actor_unit.x, fx.actor_unit.y))
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    _set_high_metric(fx.battle, 2, 5, 0)
    _set_high_metric(fx.battle, gx, gy, 0)
    if not battle_contact_module.may_strike_gate_0802bdb4(fx.state, actor.id, gx, gy):
        raise AssertionError(f"0x0802BDB4: the catapult does not reach {(gx, gy)}")
    strikes(fx, actor, gx, gy, "b187+07=03 b187+16=00 b187+1A=EE city_work+11=0C seed+00=7181F218")


def audit_gate_repair() -> None:
    # 0x080323C4 asks for the fifth of the unit's cells (0x0803F050); the gate gets rand(100) < chance, then rand(3) + 1.
    for seed, state_before, changes in ((0, 1, "b30+07=03 b30+16=00 b30+1A=A8 city_work+11=02 seed+00=F596AA0D"), (15, 1, "b30+07=01 b30+16=00 b30+1A=A8 seed+00=A522633B")):
        fx = _new_fixture(castle=True)
        _place_unit(fx.state, fx.actor, 5, 5, troops=700, unit_type=0)
        _set_low_tag(fx.battle, 5, 5, 0x0A)
        _set_gate_state(fx, state_before)
        fx.battle.current_selected_officer_id = fx.actor.id
        rng.set_seed32(seed)
        _same_as_rom(0x080323C4, changes, battle_orders_module.repair_gate_080323c4, fx.state)
    # 0x08032334: foot soldiers (kind 0) of the city's own army (mode bits 1) on the wall over a damaged gate.
    for mode_bits, kind, points, mends in ((1, 0, 1, True), (0, 0, 1, False), (4, 0, 1, False), (1, 1, 1, False), (1, 0, 0xFF, False)):
        fx = _new_fixture(castle=True)
        _place_unit(fx.state, fx.actor, 5, 5, troops=700, unit_type=0)
        _set_low_tag(fx.battle, 5, 5, 0x0A)
        _set_gate_state(fx, points)
        flags = battle_records.half(fx.state, fx.actor.id, 0x1A) & ~0x707
        battle_records.put(fx.state, fx.actor.id, 0x1A, flags | mode_bits << 8 | kind)
        answer = battle_orders_module.mends_gate_08032334(fx.state, fx.actor.id)
        if answer is not mends:
            raise AssertionError(f"0x08032334 mode bits {mode_bits}, kind {kind}, gate {points}: {answer}")
    # 0x0802542C: 100 - gate of a hundred; with one enemy unit left on the map only while it stands in the gate (raw layer 0x0A).
    for seed, enemies, gate, in_the_gate, mends, changes in (
        (0, 2, 40, False, True, "seed+00=3930"), (15, 2, 40, False, False, "seed+00=9CC89EDA"), (0, 1, 40, True, True, "seed+00=3930"),
        (0, 1, 40, False, False, ""), (0, 2, 0x65, False, False, ""),
    ):
        fx = _new_fixture(defender_count=enemies, castle=True)
        _place_unit(fx.state, fx.actor, 5, 5, troops=700, unit_type=0)
        _set_low_tag(fx.battle, 5, 5, 0x0A)
        _set_gate_state(fx, gate)
        _set_raw_tag(fx.battle, fx.target_unit.x, fx.target_unit.y, 0x0A if in_the_gate else 1)
        fx.battle.current_selected_officer_id = fx.actor.id
        _estimated(fx, fx.actor)
        rng.set_seed32(seed)
        answer = _same_as_rom(0x0802542C, changes, battle_loop_module.mends_the_gate_0802542c, fx.state, fx.actor.id)
        if answer is not mends:
            raise AssertionError(f"0x0802542C with {enemies} enemies, gate {gate}, in the gate {in_the_gate}: {answer}")


def audit_fire_stratagem() -> None:
    def beside_the_enemy() -> tuple[BattleFixture, int, int]:
        fx = _new_fixture()
        _set_ability(fx.target, intelligence=0)
        fx.target.battle_runtime_b14 = 0
        fx.target.battle_runtime_b15 = 0
        _set_low_tag(fx.battle, fx.target_unit.x, fx.target_unit.y, 2)
        return fx, fx.target_unit.x, fx.target_unit.y

    # 0x08054F10 on an enemy: ten times the ground's fifth byte (0x081E3AE2) less a third of his wits, courage and training.
    for seed, changes in ((0, "b30+07=02 b30+16=00 b30+1A=EA b187+12=A0 city_work+30=B6 city_work+53=20 seed+00=C4C4AC69"), (15, "b30+07=02 b30+16=00 b30+1A=EA b187+12=92 city_work+30=DE city_work+53=20 seed+00=A397AC24")):
        fx, x, y = beside_the_enemy()
        rng.set_seed32(seed)
        _same_as_rom(0x08054F10, changes, battle_orders_module.set_fire_08054f10, fx.state, fx.actor.id, x, y)
    fx, x, y = beside_the_enemy()
    if x + 20 * y not in battle_orders_module.fire_cells_08054b10(fx.state, fx.actor.id):
        raise AssertionError("0x08054B10 does not offer the cell of the enemy beside the unit")

    lit = _new_fixture()
    lit_x = lit.target_unit.x
    lit_y = lit.target_unit.y
    _set_low_tag(lit.battle, lit_x, lit_y, 2)
    battle_records.burn_0803e968(lit.state, lit_x, lit_y, True)
    battle_records.put_city(lit.state, 0x32, b"\xFF\xFF")  # no brushwood
    rng.set_seed32(0)
    _same_as_rom(
        0x08054F10, "b30+07=02 b30+16=00 b30+1A=EA b187+12=A0 b187+15=61 city_work+30=B6 seed+00=C4C4AC69", battle_orders_module.set_fire_08054f10, lit.state, lit.actor.id, lit_x, lit_y,
    )

    fire_overlay = _new_fixture()
    battle_init_module.show_map(fire_overlay.state, 1)
    battle_records.burn_0803e968(fire_overlay.state, 5, 5, True)
    for in_the_field, flames in ((0, "5cf35df35ef35ff3"), (1, "5cd35dd35ed35fd3")):
        _set_city_work_mode_flag(fire_overlay, in_the_field)
        battle_init_module.draw_cell_08035e50(fire_overlay.state, 5, 5)
        drawn = battle_init_module.pictures(fire_overlay.state)[0x204:0x20C]
        if drawn != bytes.fromhex(flames):
            raise AssertionError(f"0x08035468 with 0x0200F3EC+0x10 = {in_the_field}: {drawn.hex()}")

    # 0x08030AF0: a fire on the ships of the lake maps goes along with the unit (0x0803EF78), on another map it stays.
    for map_class, mode_flag, changes in ((0x11, 0, "b30+0B=04 b30+16=00 b30+1A=E8 battle_work+C0=1E00 battle_work+E8=FFFF seed+00=451A9987 0200F03C=131*BF623A0C 0200F0C0=38*09805492 0200F0E8=03 "
        "0200F0EA=39*5503CC0B 0200F112=226*7C2945C8 0200F1F8=01 0200F1FA=01 0200F1FC=0C 0200F20A=55 0200F20C=41 0200F20E=56 0200F210=6A"), (0x13, 1, (
        "b30+0B=04 b30+16=00 b30+1A=E8 city_work+50=04 city_work+53=00 battle_work+C0=1E00 battle_work+E8=FFFF seed+00=451A9987 0200F03C=131*BF623A0C "
        "0200F0C0=38*09805492 0200F0E8=03 0200F0EA=39*5503CC0B 0200F112=226*7C2945C8 0200F1F8=01 0200F1FA=01 0200F1FC=0C 0200F20A=55 0200F20C=41 0200F20E=56 "
        "0200F210=6A"
    ))):
        carry = _new_fixture()
        _place_unit(carry.state, carry.actor, 5, 5, troops=700, unit_type=0)
        _place_unit(carry.state, carry.target, 15, 8, troops=700, unit_type=0)
        battle_records.put_city(carry.state, 0x0C, bytes((map_class,)))
        battle_records.put_city(carry.state, 0x10, bytes((mode_flag,)))
        carry.battle.terrain_low_layer = bytes([1] * GBA_BATTLE_CELL_COUNT)
        battle_records.burn_0803e968(carry.state, 5, 5, True)
        _set_mode_byte(carry.state, 0)
        carry.battle.current_selected_officer_id = carry.actor.id
        rng.set_seed32(1)
        _same_as_rom(0x08030F44, changes, battle_loop_module.walks_08030f44, carry.state, carry.actor.id, 5, 4)
        if (battle_records.fire_0803e8ec(carry.state, 5, 5), battle_records.fire_0803e8ec(carry.state, 5, 4)) != (not mode_flag, bool(mode_flag)):
            raise AssertionError(f"the fire on map {map_class:#x} is at the wrong place")


def audit_rockfall() -> None:
    # Over the wall 0x0C straight down on the enemy below it.
    fx = _new_fixture(castle=True)
    fx.actor.battle_runtime_b12 = 1600
    here = fx.actor_unit.x, fx.actor_unit.y
    _set_low_tag(fx.battle, *here, 0x0A)
    wall = _cell_beside(fx.battle, *here, 4)
    _place_unit(fx.state, fx.target, *_cell_beside(fx.battle, *wall, 4), troops=700, unit_type=1)
    _set_low_tag(fx.battle, *wall, 0x0C)
    stones = battle_orders_module.stone_cells_08053e04(fx.state, fx.actor.id)
    if stones.get(gba_battle_cell_index(*wall)) != (4, 1):
        raise AssertionError(f"0x08053E04 does not offer the wall in the direction 4: {stones}")
    _same_as_rom(
        0x080549A0, "b30+07=03 b30+16=0032 b30+1A=AA b187+12=EF01 b187+15=5F seed+00=FB16C48E", battle_orders_module.rockfall_080549a0, fx.state, fx.actor.id, 4, 1,
    )

    # Down a slope in the field.
    slope = _new_fixture()
    _set_city_work_mode_flag(slope, 1)
    slope.actor.battle_runtime_b12 = 1600
    here = slope.actor_unit.x, slope.actor_unit.y
    first = _cell_beside(slope.battle, *here, 4)
    second = _cell_beside(slope.battle, *first, 4)
    _place_unit(slope.state, slope.target, *second, troops=700, unit_type=1)
    for cell, height in ((here, 3), (first, 2), (second, 1)):
        _set_low_tag(slope.battle, *cell, 3)
        _set_high_metric(slope.battle, *cell, height)
    stones = battle_orders_module.stone_cells_08053e04(slope.state, slope.actor.id)
    if stones.get(gba_battle_cell_index(*first)) != (4, 2):
        raise AssertionError(f"0x08053E04 does not offer the slope in the direction 4: {stones}")
    _same_as_rom(
        0x080549A0, "b30+07=05 b30+16=0032 b30+1A=EA b187+12=B001 b187+15=5A seed+00=C7B437DF", battle_orders_module.rockfall_080549a0, slope.state, slope.actor.id, 4, 2,
    )

    few = _new_fixture()
    few.actor.battle_runtime_b12 = 999
    _set_city_work_mode_flag(few, 1)
    _set_low_tag(few.battle, few.actor_unit.x, few.actor_unit.y, 3)
    stones = battle_orders_module.stone_cells_08053e04(few.state, few.actor.id)
    if stones:
        raise AssertionError(f"0x08053E04 lets 999 men push a stone: {stones}")


def audit_duel_fsm_08046ad8() -> None:
    fx = _new_fixture()
    first, second = battle_contact_module._duel_build_fighters_08045cec(fx.state, fx.actor.id, fx.target.id, context_mode_0200fccc=0)
    lives = tuple(
        commands_module.gba_ratio100_080710a0(battle_records.stamina_0805b0b4(fx.state, officer.id), 0xDC) for officer in (fx.actor, fx.target))
    if (
        (first["officer_id"], second["officer_id"]) != (fx.actor.id, fx.target.id)
        or (first["position"], second["position"]) != (0x021F, 0xFFB1)
        or (first["hp"], second["hp"]) != lives
    ):
        raise AssertionError(f"0x08045CEC fighter mapping mismatch: {first}, {second}")
    # The states between, their steps, sentences and draws: whole duels beside the ROM in battle_rom_cases_audit (duel_*).
    rng.set_seed32(1)
    winner = _same_as_rom(0x08046C14, "b30+07=05 b187+07=05 b187+17=01 seed+00=A441F996 0200FA3E=1E 0200FA40=BB", battle_contact_module.gba_battle_duel_resolve_08046c14, fx.state, fx.actor.id, fx.target.id)
    if winner not in (fx.actor.id, fx.target.id):
        raise AssertionError(f"0x08046C14 returned {winner}")

    # 0x08046C5C, a duel of the tournament: the life comes from the wound (0x08007E10) and no record changes.
    fx = _new_fixture()
    rng.set_seed32(1)
    winner = _same_as_rom(0x08046C5C, "b30+07=05 b187+07=05 b187+17=01 seed+00=D0B74DCC 0200FA3E=1E 0200FA40=BB", battle_contact_module.gba_battle_duel_resolve_08046c5c, fx.state, fx.actor.id, fx.target.id, 1)
    if winner not in (fx.actor.id, fx.target.id):
        raise AssertionError(f"0x08046C5C returned {winner}")


def audit_natural_weather_wind_drift() -> None:
    # 0x08033100 and 0x080331C0: the marks 0x40 and 0x80 of 0x0200F3EC+0x12 hold what an officer called, +0x0E and +0x0F count up (0x08033038).
    fx = _new_fixture()
    for seed, weather, held, count, changes in (
        (1, 0, False, 0, "city_work+0D=01 seed+00=A67EC641"), (1, 2, True, 0, "city_work+0E=01 seed+00=A67EC641"), (4, 0, True, 99, "city_work+0D=0100 city_work+12=00 seed+00=E9B72FBC"), (3, 4, True, 0xFF, "city_work+0E=00 seed+00=801B53C5"),
    ):
        battle_records.put_city(fx.state, 0x0D, bytes((weather, count, 0)))
        battle_records.put_city(fx.state, 0x12, bytes((0x40 if held else 0, 0)))
        rng.set_seed32(seed)
        _same_as_rom(0x08033100, changes, battle_loop_module.change_of_weather_08033100, fx.state)
    battle_records.put_city(fx.state, 0x0D, bytes(3))
    for seed, way, strength, held, count, changes in (
        (5, 0, 2, False, 0, "battle_work+03=0500 seed+00=8B1A09A1"), (1, 3, 1, True, 0, "city_work+0F=01 seed+00=A67EC641"), (4, 5, 0, True, 99, "city_work+0F=00 city_work+12=00 battle_work+04=01 seed+00=6E7C9011"), (2, 4, 1, False, 0, "battle_work+03=05 seed+00=504B2159"),
    ):
        battle_records.put_city(fx.state, 0x0F, bytes((count,)))
        battle_records.put_city(fx.state, 0x12, bytes((0x80 if held else 0, 0)))
        commands_module._gba_battle_put_0200f450(fx.state, 3, bytes((way, strength)))
        rng.set_seed32(seed)
        _same_as_rom(0x080331C0, changes, battle_loop_module.change_of_wind_080331c0, fx.state)


def audit_end_round_status_decay() -> None:
    """``0x08034270``: a confused unit loses a point of morale or comes to its senses, by ``0x08034028``."""
    for seed, wits, changes in ((1, 0, "b187+15=00 seed+00=A67EC641"), (17, 100, "b187+1B=04 seed+00=E4AF5D2F")):
        fx = _new_fixture()
        _set_auto_trick_intelligence(fx.state, fx.target, wits)
        battle_records.mark(fx.state, fx.target.id, GBA_BATTLE_CONFUSION_STATUS_BIT, True)
        battle_records.put(fx.state, fx.target.id, 0x14, wits, 1)
        battle_records.put(fx.state, fx.target.id, 0x15, max(1, wits), 1)
        rng.set_seed32(seed)
        _same_as_rom(0x08034270, changes, battle_loop_module.gba_battle_persistent_status_decay_runner_08034270, fx.state)


def audit_end_round_enemy_action_log() -> None:
    """In the rest of the round the side of the attackers acts: its commander, against the unit of the city."""
    fx = _new_fixture(castle=True)
    actor, target = fx.actor.id, fx.target.id
    before = bytes(fx.state.memory)
    over, entered = _other_side_acts(fx)
    seen = fx.battle.estimate_0200efb0
    if over or 0x08023354 not in entered or 0x080227EC not in entered or (seen.chief, seen.enemy_chief) != (target, actor):
        raise AssertionError(f"0x08023780 did not let the attackers act: {over} {[hex(at) for at in entered]} {seen}")
    changes = _kept_changes(before, bytes(fx.state.memory)).split(" ")
    if battle_records.readiness_0805b044(fx.state, target) != 0 or not any(row.startswith(f"b{target}+") for row in changes):
        raise AssertionError(f"0x08023354 left the unit {target} as it was: {changes}")


def audit_retreat_pursuit_post_message() -> None:
    """``0x0805746C``: the besieging commander with the food flees to a city of his force, an enemy stands beside him.

    With wits of 100 he gets away; ``0x08057130`` takes the food along and ``0x080571C8`` costs him men.  With wits of 40 he is caught.
    """
    for wits, away, changes in ((100, True, "a53+11=00 a187+00=3500 a187+09=19 a187+11=41 b187+0A=FFFF b187+12=0000 b187+16=00 b187+18=00 b187+1A=8000 city25+02=BB city25+12=CC10911568 "
        "city25+1F=3127 force7+0C=EF city_work+06=FFFF city_work+2C=0000 city_work+30=0000 battle_work+E8=FFFF seed+00=68D77829 0200FF04=EF 0200FF08=EF"), (40, False, "b187+0A=FFFF b187+12=0000 b187+16=00 b187+1A=80 city23+14=5128 city_work+06=FFFF city_work+1E=BB00 city_work+2E=51280000 battle_work+08=02 "
        "battle_work+E8=FFFF seed+00=68D77829")):
        fx = _castle_battle(troops_100=20, source_soldiers_100=500)
        state, fleeing = fx.state, fx.defenders[0][0]
        _place_unit(state, fleeing, 5, 5, troops=2000, unit_type=0)
        _place_unit(state, fx.actor, 6, 5, troops=2000, unit_type=0)
        _set_ability(fleeing, martial=wits, intelligence=wits)
        fleeing.battle_runtime_b14 = fleeing.battle_runtime_b15 = 0
        fleeing.battle_runtime_flags1a |= 0x0060  # 0x0805BEA8 the commander, 0x0805C0DC with the food
        commands_module._gba_battle_supply_put_0803d800(state, 1, 0x2E, 321)
        city = next(city for city in state.get_city(23).connected_cities if state.get_city(city).force_id == fleeing.force_id)
        food, soldiers = state.get_city(city).food, commands_module._gba_city_half(state, city, 0x16)
        rng.set_seed32(5)
        _none, entered = _entered(_same_as_rom, 0x0805746C, changes, battle_ending_module._flee_0805746c, state, fleeing.id, city, False)
        if (0x080571C8 in entered, 0x08057130 in entered, _city_of(state, fleeing.id) == city) != (away, away, away):
            raise AssertionError(f"0x0805746C with wits of {wits}: officer {fleeing.id} is in the city {_city_of(state, fleeing.id)}, {[hex(at) for at in entered]}")
        brought = commands_module._gba_city_half(state, city, 0x16) - soldiers
        if state.get_city(city).food != food + 321 * away or not (0 < brought < 20 if away else brought == 0):
            raise AssertionError(f"0x0805746C with wits of {wits}: {state.get_city(city).food - food} of 321 food and {brought} of 20 hundreds of men come to city {city}")


def audit_deployment_special_probe_0804db74() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1)
    root = fx.attackers[0][0]
    helper = fx.attackers[1][0]
    root.linked_next_officer_id = helper.id
    root.linked_root_officer_id = root.id
    helper.linked_root_officer_id = root.id
    helper.linked_next_officer_id = 0xFFFF

    root.gba_runtime_a_capability_flags = 0
    helper.gba_runtime_a_capability_flags = 0
    probe = battle_records.capable_0804d9ec(fx.state, root.id, 4)
    if probe:
        raise AssertionError(f"0x0804DB74 probe accepted without bit17 or force gate: {probe}")

    helper.gba_runtime_a_capability_flags = 1 << GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_BIT
    probe = battle_records.capable_0804d9ec(fx.state, root.id, 4)
    if probe != [helper.id]:
        raise AssertionError(f"0x0804DB74 probe did not select linked helper bit17: {probe}")

    helper.gba_runtime_a_capability_flags = 0
    fx.state.gba_half_0200fd60 = 1
    probe = battle_records.capable_0804d9ec(fx.state, root.id, 4)
    if probe != [root.id, helper.id]:
        raise AssertionError(f"0x0804DB74 probe did not honor 0x0200FD60 force gate: {probe}")


def audit_linked_root_triplet_materialization() -> None:
    state, ids, _army = _launched_battle(
        (3,), 1, sortie=False, garrison_troops_100=20, army_troops_100=7, city_soldiers_100=90,
    )
    root, *members = (state.get_officer(oid) for oid in ids)
    for officer in (root, *members):
        officer.gba_runtime_a_capability_flags = 1 << 25 if officer.id == ids[1] else 0
    if battle_records.side_units_080408f4(state, 0, False) != [root.id] or battle_records.crew(state, root.id) != ids:
        raise AssertionError(f"0x080B81A6 made of the row {ids} the units {battle_records.side_units_080408f4(state, 0, False)}")
    links = [(officer.linked_root_officer_id, officer.linked_next_officer_id) for officer in (root, *members)]
    if links != [(ids[0], ids[1]), (ids[0], ids[2]), (ids[0], -1)]:
        raise AssertionError(f"0x080B81A6: the officers {ids} are linked {links}")
    if not root.battle_runtime_flags1a & 0x0008 or any(member.battle_runtime_flags1a & 0x0008 for member in members):
        raise AssertionError("0x08047770 sets the bit 8 of the leader alone")
    # 0x080B81A6 and 0x080B81C2: the men, the training and the morale of the packet +0x3F and +0x3E go to the leader alone.
    packet = state.gba_war_packet_020220e8_raw
    quality = [(officer.battle_runtime_b12, officer.battle_runtime_b14, officer.battle_runtime_b15) for officer in (root, *members)]
    if quality != [(2000, packet[0x3F], packet[0x3E]), (0, 0, 0), (0, 0, 0)]:
        raise AssertionError(f"0x080B81C2: men, training and morale of {ids} are {quality}, the packet has {packet[0x3E:0x40].hex()}")
    if not all(commands_module._gba_on_map_0805bd98(state, oid) for oid in ids):
        raise AssertionError("0x0805BD98 of a member is that of his leader")
    if battle_contact_module._unit_officer_count(state, root.id) != 3:
        raise AssertionError(f"0x0805B580 does not count all members of the unit: {battle_records.crew(state, root.id)}")
    speakers = battle_records.capable_0804d9ec(state, root.id, battle_orders_module.TAUNT)
    if speakers != [ids[1]]:
        raise AssertionError(f"0x0804D9EC finds {speakers}, only {ids[1]} has the skill")


def audit_ordinary_root_terminal_exit_0805e788() -> None:
    def alone(*, supplies: bool = False) -> tuple[BattleFixture, Any]:
        """A unit of 3000 men on (7, 6) that is the only one in the rings, mode 4; the other officer of its side is the ruler."""
        fx = _new_fixture(attacker_count=1, defender_count=2, troops_100=7)
        state, root = fx.state, fx.defenders[1][0]
        state.get_force(root.force_id).head_officer_id = fx.defenders[0][0].id
        root.battle_runtime_x, root.battle_runtime_y = 7, 6
        root.battle_runtime_mode_next_officer_id = root.linked_next_officer_id = 0xFFFF
        root.linked_root_officer_id = root.id
        root.battle_runtime_b12 = 3000
        root.battle_runtime_b14, root.battle_runtime_b15 = 0x31, 0x41
        root.battle_runtime_b16, root.battle_runtime_b17, root.battle_runtime_b18 = 7, 9, 0x37
        root.battle_runtime_flags1a = 0x0508 | (0x0040 if supplies else 0)
        battle_records.put_city(state, 0x00, b"\xFF" * 12)
        battle_records.put_city(state, 0x1E, b"\xFF" * 12)
        battle_records.put_city(state, 2 * 4, root.id.to_bytes(2, "little"))
        _set_occupancy_officer_cells(fx.battle, root.id, ((7, 6),))
        return fx, root

    def apply(fx: BattleFixture, root: Any, morale: int, share: int, changes: str) -> None:
        _same_as_rom(0x0805E788, changes, battle_units_module.taken_0805e788, fx.state, root.id, 0, morale, share)

    # 0x0805E7B4: the third argument costs the unit's side morale; the unit with the food (+0x1A bit 0x40) costs more.
    fx, root = alone()
    apply(fx, root, 1, 0, (
        "b16+0A=FFFF b16+12=0000000000 b16+1A=80 city_work+08=FFFF city_work+1E=1000 battle_work+114=FFFF "
        "seed+00=2C80451B"
    ))
    fx, root = alone(supplies=True)
    apply(fx, root, 1, 0, (
        "b16+0A=FFFF b16+12=0000000000 b16+1A=80 city_work+08=FFFF city_work+1E=1000 city_work+2E=E8030000 "
        "battle_work+114=FFFF seed+00=F52AAD17"
    ))
    fx, root = alone(supplies=True)
    apply(fx, root, 0, 0, (
        "b16+0A=FFFF b16+12=0000000000 b16+1A=80 city_work+08=FFFF city_work+1E=1000 city_work+2E=E8030000 "
        "battle_work+114=FFFF seed+00=F52AAD17"
    ))

    # Another unit of the side stands before the lost one in the ring 0x0200F3EC; the fourth argument shares the troops out.
    def behind_another() -> tuple[BattleFixture, Any]:
        fx, root = alone()
        head = fx.defenders[0][0]
        _place_unit(fx.state, head, 9, 6, troops=2000, unit_type=0)
        _link_mode_rings(fx, {4: (head.id, root.id)})
        return fx, root

    fx, root = behind_another()
    apply(fx, root, 1, 0, (
        "b16+0A=FFFF b16+12=0000000000 b16+1A=80 b187+0C=FFFF b187+15=61 city_work+1E=1000 "
        "battle_work+114=FFFF seed+00=2C80451B"
    ))
    fx, root = behind_another()
    apply(fx, root, 1, 1, (
        "b16+0A=FFFF b16+12=0000000000 b16+1A=80 b187+0C=FFFF b187+12=8813454C city_work+1E=1000 battle_work+114=FFFF seed+00=F52AAD17 020106A8=BB 020106AA=10 "
        "020106AC=FFFF"
    ))


def audit_same_side_non_primary_retreat_08057f54_strict() -> None:
    """``0x08057F54``: the reinforcements of the side go home one unit after the other; the main army and the other side stay."""
    for tag, side, open_cities, soldiers, changes in (
        ("home", 0, True, (900, 1200), (
            "a37+00=2600 a37+09=17 a37+11=40 a38+09=17 a38+11=40 a182+00=2500 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 b38+0A=FFFF b38+12=0000000000 "
            "b38+18=00 b38+1A=8000 city23+16=5E city23+1F=3234 city23+22=47 force1+0C=5E city_work+02=FFFFFFFF battle_work+C4=FFFF battle_work+EC=FFFF "
            "seed+00=132D6A7B 0200FEA4=5E 0200FEA8=5E"
        )), ("nowhere", 0, False, (900, 1200), (
            "b37+0A=FFFF2600 b37+12=0000000000 b37+1A=80 b38+0A=FFFF b38+12=0000000000 b38+1A=80 "
            "city_work+02=FFFFFFFF city_work+24=2500 battle_work+C4=FFFF battle_work+EC=FFFF seed+00=4DDD714D"
        )),
        ("without_men", 0, True, (0, 1200), (
            "a37+00=2600 a37+09=17 a37+11=40 a38+09=17 a38+11=40 a182+00=2500 b37+0A=FFFF b37+14=000000 b37+18=00 b37+1A=8000 b38+0A=FFFF b38+12=0000000000 "
            "b38+18=00 b38+1A=8000 city23+16=55 city23+1F=2D2F city23+22=3E force1+0C=55 city_work+02=FFFFFFFF battle_work+C4=FFFF battle_work+EC=FFFF "
            "seed+00=132D6A7B 0200FEA4=55 0200FEA8=55"
        )), ("other_side", 1, True, (900, 1200), ""), ("nobody_won", 0xFE, True, (900, 1200), ""),
    ):
        fx = _new_fixture(attacker_count=3, defender_count=1)
        state = fx.state
        stays, *helpers = (row[0].id for row in fx.attackers)
        _link_mode_rings(fx, {0: (stays,), 1: helpers[:1], 2: helpers[1:], 3: (fx.target.id,)})
        for unit, men in zip(helpers, soldiers):
            battle_records.put(state, unit, 0x12, men)
            battle_records.mark(state, unit, 0x10, True)
        for city in battle_ending_module._neighbours(state, 0x80):
            _set_city_owner_runtime_080a8960(state, city, fx.attackers[0][0].force_id if open_cities else fx.target.force_id)
        rng.set_seed32(0x77)
        _same_as_rom(0x08057F54, changes, battle_ending_module._helpers_leave_08057f54, state, side)
        left = [unit for unit in (stays, *helpers, fx.target.id) if commands_module._gba_on_map_0805bd98(state, unit)]
        if left != ([stays, fx.target.id] if changes else [stays, *helpers, fx.target.id]):
            raise AssertionError(f"0x08057F54 {tag}: {left} are still on the map")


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

    The state is therefore a native error, not a defined branch.  Python goes
    on like the ROM: ``battle_records.unit_place`` gives 0xFFFF the same bytes in
    front of the table, and nobody else is chosen.
    """
    if not GBA_ROM_PATH.is_file():
        raise AssertionError(f"ROM fixture missing: {GBA_ROM_PATH}")
    rom = GBA_ROM_PATH.read_bytes()

    def u16(addr: int) -> int:
        off = addr - GBA_ROM_BASE
        return int.from_bytes(rom[off:off + 2], "little")

    def u32(addr: int) -> int:
        off = addr - GBA_ROM_BASE
        return int.from_bytes(rom[off:off + 4], "little")

    # 1) 0x0805A68C record resolver = base + officer_id * 0x1C, no bound check:
    #    lsls r1,r2,#3 ; subs r1,r1,r0 ; lsls r0,r1,#2 ; ldr r2,=base ; adds r1,r0,r2
    if (u16(0x0805A69C), u16(0x0805A69E), u16(0x0805A6A0)) != (0x00D1, 0x1A09, 0x0088):
        raise AssertionError("0x0805A68C officer*0x1C stride pattern mismatch")
    runtime_b_base = u32(0x0805A6AC)
    if runtime_b_base != 0x020159AC:
        raise AssertionError(f"0x0805A68C runtime-B base mismatch: 0x{runtime_b_base:08X}")
    stride = battle_loop_module.GBA_BATTLE_RUNTIME_B_RECORD_STRIDE
    ewram_base = 0x02000000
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


def audit_battle_nonhead_direct_bit20_unreachable_080b7fac_08047770() -> None:
    """Pin the producer/caller invariant for an ordinary self-root owning bit 0x20.

    The ROM has a transient packet-materialization window where 0x080B7FAC marks
    ``primary_active`` before all row roots have been inserted.  A later force
    head can therefore temporarily sit before that marked ordinary root.  This
    is not an action-loop state: both initial and later deployment walkers visit
    the mode ring before 0x0804CD3C, and 0x08047770 transfers the mark to a
    deployed force head.  Stable ordinary marks created by 0x0805DBFC or
    0x08065278 are reinserted at the head through 0x0805A924.

    Minimal Unicorn probes used during the closure fixed these call traces:
    ``B7FAC: BF08(20,1), A924(10), A924(20)`` with root 10 at zero troops;
    ``49100: 47FCC(10), 47FCC(20)`` with both troop gauges zero; and
    ``47770(force_head=10): BDD0(10,1), BF08(20,0), BF08(10,1), 3E078(10,1)``.
    This source audit rechecks the ROM control-flow bytes and all direct writers;
    the behavioral rejection is covered by ``audit_ordinary_root_terminal_exit_0805e788``.
    """
    if not GBA_ROM_PATH.is_file():
        raise AssertionError(f"ROM fixture missing: {GBA_ROM_PATH}")
    rom = GBA_ROM_PATH.read_bytes()

    def blob(start: int, end: int) -> bytes:
        return rom[start - GBA_ROM_BASE:end - GBA_ROM_BASE]

    # class 0/3 and packet flags bit 1 are the complete B7FAC mark gate.  The
    # call is before the second row loop and its 0x0805A924 insertion calls.
    expected_mark_gate = bytes.fromhex(
        "78 1c 01 78 03 29 04 d0 78 1c 01 78 00 29 10 d1 ff e7 "
        "0c 48 01 78 02 22 08 1c 10 40 02 1c 11 06 08 0e 00 28 "
        "05 d1 b8 1c 01 88 08 1c 01 21 a3 f7 f1 fe"
    )
    if blob(0x080B80F4, 0x080B8126) != expected_mark_gate:
        raise AssertionError("0x080B7FAC primary bit-0x20 mark gate changed")
    if _thumb_bl_target(rom, 0x080B8122) != 0x0805BF08:
        raise AssertionError("0x080B8122 no longer marks primary_active through 0x0805BF08")
    if _thumb_bl_target(rom, 0x080B8204) != 0x0805A924:
        raise AssertionError("0x080B8204 no longer inserts each row root through 0x0805A924")

    critical_calls = {
        0x0804824E: 0x0803FE9C,
        0x080483E6: 0x0805A890,
        0x08048434: 0x08047FCC,
        0x08049122: 0x0803FE9C,
        0x080492AA: 0x0805A890,
        0x080492BA: 0x0805BD98,
        0x08049320: 0x08047FCC,
        0x08049376: 0x08049100,
        0x0804937C: 0x08049100,
        0x0804AC50: 0x0804822C,
        0x0804AC5E: 0x0804822C,
        0x0804AC7C: 0x08049370,
        0x0804D202: 0x0804AA38,
        0x0804D206: 0x0804CD3C,
    }
    for call_site, expected_target in critical_calls.items():
        actual_target = _thumb_bl_target(rom, call_site)
        if actual_target != expected_target:
            raise AssertionError(
                f"0x{call_site:08X} target 0x{int(actual_target or 0):08X} != "
                f"0x{expected_target:08X}"
            )

    # Neither deployment walker asks for 0x0805ACF8.  Zero-troop row roots are
    # still walked; only the later-deploy walker skips roots already owning the
    # linked-root active bit returned by 0x0805BD98.
    for start, end in ((0x0804822C, 0x080484F8), (0x08049100, 0x0804936C)):
        targets = tuple(target for _site, target in _thumb_bl_calls_in_range(rom, start, end))
        if 0x0805ACF8 in targets:
            raise AssertionError(f"0x{start:08X} deployment walker unexpectedly reads troop gauge")

    # The force-head deployment tail must clear the old direct owner before
    # setting the newly deployed force head.  The exact full call order is also
    # pinned by GBA_BATTLE_DEPLOY_XY_08047770_BL_CALLS.
    if (
        _thumb_bl_target(rom, 0x0804781C) != 0x08009040
        or _thumb_bl_target(rom, 0x0804782E) != 0x0805BED8
        or _thumb_bl_target(rom, 0x08047854) != 0x0805BF08
        or _thumb_bl_target(rom, 0x08047860) != 0x0805BF08
    ):
        raise AssertionError("0x08047770 force-head bit-0x20 transfer chain changed")
    if blob(0x08047850, 0x08047864) != bytes.fromhex(
        "08 1c 00 21 14 f0 58 fb b8 1c 01 88 08 1c 01 21 14 f0 52 fb"
    ):
        raise AssertionError("0x08047770 old-clear/new-set arguments changed")


def audit_war_launch_march_080969f0() -> None:
    """``0x080969F0``: 60 hundreds of soldiers (0x08096A74), 1000 of gold (0x08096B02) and 1000 of food (0x08096B10) leave the city 23."""
    city = build_scenario(2).get_city(23)
    gold, food = city.gold, city.food
    state, _residents, army = _launched_battle(
        1, 2, sortie=True, garrison_troops_100=7, army_troops_100=30, city_soldiers_100=100)
    city = state.get_city(23)
    left = city.gold, city.food, commands_module._gba_city_half(state, 23, 0x16)
    if len(army) != 2 or left != (gold - 1000, food - 1000, 100 - 2 * 30):
        raise AssertionError(f"0x080969F0 of {army} left city 23 with {left} instead of {gold - 1000, food - 1000, 40}")


def audit_battle_everyturn_projection_fire_and_unit_updates_08034cf8() -> None:
    m = battle_loop_module
    # The tables 0x081E3EA8, 0x081E3EF2 (even columns) and 0x081E3F3C (odd ones).
    expected_x = (
        0, 0, 1, 1, 0, -1, -1, 0, 1, 2, 2, 2, 1, 0, -1, -2, -2,
        -2, -1, 0, 1, 2, 3, 3, 3, 3, 2, 1, 0, -1, -2, -3, -3,
        -3, -3, -2, -1,
    )
    expected_even_y = (
        0, -1, -1, 0, 1, 0, -1, -2, -2, -1, 0, 1, 1, 2, 1, 1, 0,
        -1, -2, -3, -3, -2, -2, -1, 0, 1, 2, 2, 3, 2, 2, 1, 0,
        -1, -2, -2, -3,
    )
    expected_odd_y = (
        0, -1, 0, 1, 1, 1, 0, -2, -1, -1, 0, 1, 2, 2, 2, 1, 0,
        -1, -1, -3, -2, -2, -1, 0, 1, 2, 2, 3, 3, 3, 2, 2, 1, 0,
        -1, -2, -2,
    )
    fx = _new_fixture()
    low = battle_records.low_codes(fx.state)
    for origin_x, expected_y in ((10, expected_even_y), (11, expected_odd_y)):
        projected = [gba_battle_project_neighbor(low, origin_x, 5, direction, mode=1) for direction in range(37)]
        if projected != [(origin_x + dx, 5 + dy) for dx, dy in zip(expected_x, expected_y)]:
            raise AssertionError(f"0x0803F660 of the 37 directions around {origin_x}, 5: {projected}")

    for direction in (6, 1, 2):
        _set_low_tag(fx.battle, *_cell_beside(fx.battle, 10, 5, direction), 1)
    commands_module._gba_battle_put_0200f450(fx.state, 3, bytes((0, 1)))
    deal = _SeqRng([1, 50, 1])
    spread = _dealt(deal, _same_as_rom, 0x0803369C, "battle_work+1E5=50", m._battle_everyturn_fire_spread_0803369c, fx.state, 10, 5, False)
    sparks = [cell for cell in m.GBA_BATTLE_MAP_CELLS if m._spark_0803f560(fx.state, *cell)]
    if deal._index != 3 or not spread or sorted(sparks) != sorted(_cell_beside(fx.battle, 10, 5, direction) for direction in (6, 2)):
        raise AssertionError(f"0x0803369C with a wind of strength 1 goes to the directions 6, 1 and 2: {sparks}")

    # Each part of 0x08034CF8 beside the ROM.
    fx = _new_fixture()
    state = fx.state
    officer, foe = fx.actor.id, fx.target.id
    x, y = battle_records.cell_0805a780(state, officer)
    foe_x, foe_y = battle_records.cell_0805a780(state, foe)

    def runs(address: int, seed: int, changes: str, function: Callable[..., Any], *args: Any) -> Any:
        rng.set_seed32(seed)
        return _same_as_rom(address, changes, function, state, *args)

    # 0x0803486C: the effort 200 to 235 leads to the skills 12 to 15 or 16 to 26, 236 to 249 to the second list alone, 250 always to it.
    for effort, skills, seed, changes in (
        (199, 0, 1, ""), (201, 0, 1, ""), (200, 0, 1, "seed+00=A67EC641"),
        (200, 0, 11, "a30+0D=80 b30+07=00 seed+00=A6436B2C"), (200, 0xF000, 11, "seed+00=01B9D830"),
        (235, 0, 9, "a30+0E=80 b30+07=00 seed+00=C5939F34"), (240, 0x07FF0000, 11, "a30+0D=80 b30+07=00 seed+00=A6436B2C"),
        (250, 0x07FE0000, 9, "a30+0E=FF b30+07=00 seed+00=E634253F"), (250, 0x07FFF000, 9, "seed+00=0EF2F84F"),
    ):
        fx.actor.gba_runtime_a_capability_flags = skills
        battle_records.put(state, officer, 0x07, effort, 1)
        runs(0x0803486C, seed, changes, m._battle_everyturn_learning_unit_0803486c, officer)
    battle_records.put(state, officer, 0x07, 0, 1)

    # 0x08033CF4: units without morale and with 1000 men or more.
    for morale, men, seed, changes in ((0, 999, 1, ""), (1, 1200, 1, ""), (0, 1200, 5, "b30+12=13 seed+00=8197857C"), (0, 1200, 1, "seed+00=A67EC641")):
        battle_records.put(state, officer, 0x12, men)
        battle_records.put(state, officer, 0x15, morale, 1)
        gone = runs(0x08033CF4, seed, changes, m._battle_everyturn_zero_morale_unit_08033cf4, officer)
        if gone is not (seed == 5 and morale == 0):
            raise AssertionError(f"0x08033CF4 with morale {morale}, {men} men, seed {seed}: {gone}")

    # The first roll: below 70 nobody learns (0x080348A6), below 50 all stay (0x08033D38).
    for address, function, offset, value, rolls, changes in (
        (0x0803486C, m._battle_everyturn_learning_unit_0803486c, 0x07, 200, (69,), ""),
        (0x0803486C, m._battle_everyturn_learning_unit_0803486c, 0x07, 200, (70, 1, 2), "a30+0D=20 b30+07=00"),
        (0x08033CF4, m._battle_everyturn_zero_morale_unit_08033cf4, 0x15, 0, (49,), ""),
        (0x08033CF4, m._battle_everyturn_zero_morale_unit_08033cf4, 0x15, 0, (50, 399, 0, 0), "b30+12=BD02"),
    ):
        fx.actor.gba_runtime_a_capability_flags = 0
        battle_records.put(state, officer, 0x12, 1200)
        battle_records.put(state, officer, offset, value, 1)
        deal = _SeqRng(rolls)
        _dealt(deal, _same_as_rom, address, changes, function, state, officer)
        if deal._index != len(rolls):
            raise AssertionError(f"0x{address:08X} drew {deal._index} of the rolls {rolls}")
    battle_records.put(state, officer, 0x07, 0, 1)

    # 0x08033CA8: a side without food loses morale; 0x08033E50: the round begins anew.
    battle_records.put(state, officer, 0x15, 100, 1)
    commands_module._gba_battle_supply_put_0803d800(state, 0, 0x2E, 0)
    runs(0x08033CA8, 1, "b30+15=61 seed+00=A67EC641", m.gba_battle_everyturn_starvation_runner_08033ca8)
    battle_records.mark(state, officer, 0x80, True)
    battle_records.put(state, officer, 0x17, 90, 1)
    runs(0x08033E50, 1, "b30+17=5F b30+1A=6A", m.gba_battle_everyturn_root_refresh_08033e50)

    # 0x0803353C: 4 to 6 parts in 100 of the men and 1 to 6 of the food, 30 beside the brushwood; nobody on the cell, nothing happens.
    commands_module._gba_battle_supply_put_0803d800(state, 0, 0x2E, 1000)
    empty = next(cell for cell in m.GBA_BATTLE_MAP_CELLS if battle_records.occupant_0803df98(state, *cell) == battle_records.NOBODY)
    if runs(0x0803353C, 1, "", m._battle_everyturn_fire_damage_0803353c, *empty):
        raise AssertionError("0x0803353C hurts somebody on an empty cell")
    runs(0x0803353C, 1, "b30+12=93 b30+15=5E city_work+2E=B6 seed+00=E7B07E96", m._battle_everyturn_fire_damage_0803353c, x, y)
    runs(0x0803353C, 1, "b187+12=92 b187+15=61 city_work+30=B6 seed+00=E7B07E96", m._battle_everyturn_fire_damage_0803353c, foe_x, foe_y)
    _set_city_work_mode_flag(fx, 1)
    battle_records.lay_brushwood_0803e5d0(state, x, y, True)
    runs(0x0803353C, 1, "b30+12=CE01 b30+15=5B city_work+2E=9902", m._battle_everyturn_fire_damage_0803353c, x, y)

    # 0x080338FC: calm, a strong wind, a weak wind with rain, snow; the brushwood goes up when the fire reaches it.
    for weather, wind, seed, changes in (
        (0, 2, 1, "city_work+46=00 city_work+50=00 city_work+53=00 seed+00=94E48127"), (0, 0, 2, (
            "b30+12=44 b30+15=58 b187+12=CD01 b187+15=5E city_work+13=00 city_work+2E=D2019902FFFF city_work+46=00 city_work+4E=70 city_work+50=07 seed+00=81309565"
        )), (3, 1, 3, (
            "b30+12=31 b30+15=55 b187+12=B2 b187+15=5B city_work+2E=CE city_work+30=86 city_work+4B=02 city_work+4E=20 city_work+50=0380 seed+00=6B6A78C1"
        )), (4, 1, 4, (
            "city_work+46=00 city_work+4B=00 city_work+4E=00 city_work+50=0000 city_work+53=00 seed+00=0FAF82AB"
        )),
    ):
        battle_records.put_city(state, 0x0D, bytes((weather,)))
        commands_module._gba_battle_put_0200f450(state, 3, bytes((0, wind)))
        for cell in ((x, y), empty, (foe_x, foe_y)):
            battle_records.burn_0803e968(state, *cell, True)
        runs(0x080338FC, seed, changes, m.gba_battle_everyturn_fire_step_080338fc)

    # 0x0803369C for the fire of an order: half the chance, and the cell burns at once.
    battle_records.put_city(state, 0x0D, b"\0")
    commands_module._gba_battle_put_0200f450(state, 3, bytes((2, 0)))
    battle_records.lay_brushwood_0803e5d0(state, *empty, True)
    runs(0x0803369C, 5, "b187+12=98 b187+15=58 city_work+30=60 city_work+53=20 seed+00=B2F83CFF", m._battle_everyturn_fire_spread_0803369c, x, y, True)


def audit_battle_everyturn_arrival_and_outer_loop_080344f4_0804cd3c() -> None:
    m = battle_loop_module
    fx = _new_fixture(shape_basic_positions=False)
    state, officer = fx.state, fx.actor
    _set_unit_mode(state, officer.id, 1)
    battle_records.put_city(state, 0x00, b"\xFF\xFF" + officer.id.to_bytes(2, "little"))
    battle_records.mark(state, officer.id, 0x08, False)
    _set_round(state, 3)
    if _dealt(_SeqRng([1]), _same_as_rom, 0x080344F4, "city_work+12=01", m.gba_battle_everyturn_arrival_activate_080344f4, state) != 1 or not m.arrived_0803fc94(state, 1):
        raise AssertionError("0x080344F4 did not let the army of mode 1 come in the third round")

    marks = battle_records.half(state, officer.id, 0x08)
    if not _dealt(_SeqRng([0]), _same_as_rom, 0x0803441C, "b30+0A=0000 b30+1A=68 battle_work+16=1E00", m.gba_battle_everyturn_arrival_place_0803441c, state, 1):
        raise AssertionError("0x0803441C did not place the unit that waits outside")
    if battle_records.half(state, officer.id, 0x08) != marks | 0x80:
        raise AssertionError("0x08047808 -> 0x08007AF4 did not set the bit 0x80 of runtime-B +0x08")
    if battle_records.occupant_0803df98(state, *battle_records.cell_0805a780(state, officer.id)) != officer.id:
        raise AssertionError("0x0803E078 occupancy write mismatch")

    # 0x0804CD3C without a result: the round 30 is the last one; the table and the place in it stay as the round leaves them.
    loop_fx = _new_fixture()
    state = loop_fx.state
    battle = state.battle
    commands_module._gba_battle_put_0200f450(state, 0, (30).to_bytes(2, "little"))
    modes_run: list[int] = []
    with _instead(m, computer_moves_08023780=lambda state: modes_run.append(battle_records.battle_work(state)[2]) or 0):
        ended = m.gba_battle_hcom_turn_order_loop_0804cd3c(state)
    if ended != 0 or modes_run != [0, 3] or battle_records.battle_work(state)[:8].hex() != "1f0003" + battle_records.battle_work(state)[3:5].hex() + "ffff" + f"{battle.current_battle_city_id:02x}":
        raise AssertionError(f"0x0804CD3C in its last round: {ended} {modes_run} {battle_records.battle_work(state)[:8].hex()}")
    if (state.gba_work_0200f724_raw[:3], battle.current_mode_order_index) != (b"\0\3\xFF", 2):
        raise AssertionError(f"0x0200F724 is {state.gba_work_0200f724_raw.hex()}, 0x0200F72B {battle.current_mode_order_index}")
    if _same_as_rom(0x0804CD3C, "", m.gba_battle_hcom_turn_order_loop_0804cd3c, state) != 0:
        raise AssertionError("0x0804CD3C fought after the round 30")

    # 0x0804E354 when the rounds are over: the work of the battle goes into the row of the city.
    fx = _new_fixture()
    state, city_id = fx.state, fx.battle.current_battle_city_id
    battle_records.put_city(state, 0x0D, b"\x5A")
    _set_round(state, 31)
    commands_module._gba_battle_put_0200f450(state, 6, b"\4")
    commands_module._gba_city_put(state, city_id, 0x56, 0, 2)
    marks_at = 0x0201C44C + 0x10 * city_id
    state.write(marks_at, b"\xFF\xFF")
    work = battle_records.city_work(state)
    expected_summary_row = b"".join(  # 0x08041268: the first commander of each main army, and the owners of the first units of four modes
        battle_records.primary_08040110(state, side).to_bytes(2, "little") for side in (0, 1)
    ) + bytes(
        commands_module._gba_officer_owner_force_08006f48(state, commands_module._gba_battle_head_0803fe9c(state, mode)) for mode in (0, 2, 3, 5)
    )
    m.gba_battle_scene_outer_dispatch_0804d1d4(state)
    marks = int.from_bytes(state.read(marks_at, 2), "little")
    if (
        battle_records.battle_work(state)[6] != 0xFF
        or state.read(0x0201A9A4 + 0x64 * city_id, 0x64) != work
        or state.read(0x0200F72C + 8 * city_id, 8) != expected_summary_row
        or not commands_module._gba_city_half(state, city_id, 0x56) & 0x0100
        or marks & 0x0021
        or (state.gba_scene_word_02010bd2, state.gba_scene_word_02010bd4) != (5, 9)
    ):
        raise AssertionError(f"0x0804E354 round-overflow finalizer mismatch: {battle_records.battle_work(state)[:9].hex()} {marks:04X}")


AUDITS: tuple[tuple[str, Callable[[], None]], ...] = (
    ("battle_com_rom_function_anchors", audit_battle_com_rom_function_anchors),
    ("battle_result_conversion_0804ae20", audit_battle_result_conversion_0804ae20),
    ("battle_mode_dispatch_order_0804cbd4_08023780", audit_battle_mode_dispatch_order_0804cbd4_08023780),
    (
        "battle_everyturn_projection_fire_and_unit_updates_08034cf8",
        audit_battle_everyturn_projection_fire_and_unit_updates_08034cf8,
    ),
    (
        "battle_everyturn_arrival_and_outer_loop_080344f4_0804cd3c",
        audit_battle_everyturn_arrival_and_outer_loop_080344f4_0804cd3c,
    ),
    ("battle_taiki_kaifuku_fire_0804c990_0804cb40", audit_battle_taiki_kaifuku_fire_0804c990_0804cb40),
    ("battle_init_work_provenance_080474bc_080bae44_080bb178", audit_battle_init_work_provenance_080474bc_080bae44_080bb178),
    ("battle_current_work_provenance_080969f0_08047578", audit_battle_current_work_provenance_080969f0_08047578),
    ("battle_side_local_resource_helpers_0803d79c_0803dafc", audit_battle_side_local_resource_helpers_0803d79c_0803dafc),
    (
        "battle_stage_transition_and_outer_dispatch_0804a894_0804d1d4",
        audit_battle_stage_transition_and_outer_dispatch_0804a894_0804d1d4,
    ),
    ("battle_blocked_city_restore_080aa790_080414ec", audit_battle_blocked_city_restore_080aa790_080414ec),
    ("battle_init_active_writeback_080bb660_080bb7c8", audit_battle_init_active_writeback_080bb660_080bb7c8),
    ("battle_linked_root_delegated_and_human_force_0805be58_0805c5dc", audit_battle_linked_root_delegated_and_human_force_0805be58_0805c5dc),
    ("battle_player_entry_selection_end_all_08040340_0804af68", audit_battle_player_entry_selection_end_all_08040340_0804af68),
    ("battle_selected_unit_overlay_0804bc0c_0804bbf0", audit_battle_selected_unit_overlay_0804bc0c_0804bbf0),
    ("battle_selected_overlay_builder_0803c514_0803c5cc", audit_battle_selected_overlay_builder_0803c514_0803c5cc),
    ("battle_route_next_direction_0802fc28_0802ff9c", audit_battle_route_next_direction_0802fc28_0802ff9c),
    ("battle_auto_route_build_consume_08030f44_08030218", audit_battle_auto_route_build_consume_08030f44_08030218),
    ("battle_route_score_terrain_gate_0802e420", audit_battle_route_score_terrain_gate_0802e420),
    ("battle_route_siege_step_0802e19c_0802e7e4", audit_battle_route_siege_step_0802e19c_0802e7e4),
    ("battle_route_mode1_seed_contact_0802e7e4", audit_battle_route_mode1_seed_contact_0802e7e4),
    ("battle_auto_move_presenter_reset_080bf204_080bc254", audit_battle_auto_move_presenter_reset_080bf204_080bc254),
    ("battle_auto_move_cursor_overlay_08035e50_08034e98", audit_battle_auto_move_cursor_overlay_08035e50_08034e98),
    ("deployment_special_probe_0804db74", audit_deployment_special_probe_0804db74),
    ("linked_root_triplet_materialization", audit_linked_root_triplet_materialization),
    ("ordinary_root_terminal_exit_0805e788", audit_ordinary_root_terminal_exit_0805e788),
    ("same_side_non_primary_retreat_08057f54_strict", audit_same_side_non_primary_retreat_08057f54_strict),
    (
        "battle_nonhead_direct_bit20_unreachable_080b7fac_08047770",
        audit_battle_nonhead_direct_bit20_unreachable_080b7fac_08047770,
    ),
    ("battle_ordinary_root_zero_active_native_oob_0805dbfc", audit_battle_ordinary_root_zero_active_native_oob_0805dbfc),
    ("war_launch_march_080969f0", audit_war_launch_march_080969f0),
    ("battle_ai_appear_bushou_troop_gauge_0805ad1c", audit_battle_ai_appear_bushou_troop_gauge_0805ad1c),
    (
        "battle_materialize_root_troop_gauge_080b7fac_0805ad1c",
        audit_battle_materialize_root_troop_gauge_080b7fac_0805ad1c,
    ),
    ("battle_ai_retreat_waiting_officer_apply_080588ec", audit_battle_ai_retreat_waiting_officer_apply_080588ec),
    ("move_occupant_side_from_battle_class_0805c68c", audit_move_occupant_side_from_battle_class_0805c68c),
    ("local_target_dispatch_0802f7b4", audit_local_target_dispatch_0802f7b4),
    ("local_enemy_list_0804d368_mode", audit_local_enemy_list_0804d368_mode),
    ("cell_position_base_0802876c_weather", audit_cell_position_base_0802876c_weather),
    ("combat_power_extra_term_080284dc_mode", audit_combat_power_extra_term_080284dc_mode),
    ("battle_occupancy_deployed_units_only_0802f7b4", audit_battle_occupancy_deployed_units_only_0802f7b4),
    ("lightning_08055cbc_08056340", audit_lightning_08055cbc_08056340),
    (
        "battle_ai_fire_and_enemy_trick_group_08024ec8_08027960",
        audit_battle_ai_fire_and_enemy_trick_group_08024ec8_08027960,
    ),
    ("normal_attack", audit_normal_attack),
    ("cooperative_attack", audit_cooperative_attack),
    ("assault", audit_assault),
    ("ranged", audit_ranged),
    ("catapult", audit_catapult),
    ("fire_arrow", audit_fire_arrow),
    ("taunt", audit_taunt),
    ("taunt_0803f000_gate", audit_taunt_0803f000_gate),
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
    ("root_precheck_self_preservation_side1_26ba0", audit_root_precheck_self_preservation_side1_26ba0),
    ("root_precheck_fire_clear", audit_root_precheck_fire_clear),
    ("root_precheck_relocation_selector", audit_root_precheck_relocation_selector),
    ("root_precheck_current_cell_run_away_tail", audit_root_precheck_current_cell_run_away_tail),
    ("root_precheck_primary_dispatch_shared_retreat_tail", audit_root_precheck_primary_dispatch_shared_retreat_tail),
    ("run_away_decision_reject_0802646c", audit_run_away_decision_reject_0802646c),
    ("root_precheck_targeted_defection", audit_root_precheck_targeted_defection),
    ("targeted_defection_picker_c_08024d68_08024264", audit_targeted_defection_picker_c_08024d68_08024264),
    ("strategy_scratch_refresh", audit_strategy_scratch_refresh),
    (
        "battle_ai_candidate_argmax_08023b54_080248e4_08024a5c_08024acc",
        audit_battle_ai_candidate_argmax_08023b54_080248e4_08024a5c_08024acc,
    ),
    (
        "battle_ai_remote_ranged_0802484c_08024898_080266e8",
        audit_battle_ai_remote_ranged_0802484c_08024898_080266e8,
    ),
    (
        "battle_ai_contact_relation_and_move_selector_0802cb60_08025bc0",
        audit_battle_ai_contact_relation_and_move_selector_0802cb60_08025bc0,
    ),
    (
        "battle_ai_move_selector_enemy_count_minimization_08025bc0",
        audit_battle_ai_move_selector_enemy_count_minimization_08025bc0,
    ),
    (
        "battle_ai_precontact_movement_group_080254c4_0802dab4",
        audit_battle_ai_precontact_movement_group_080254c4_0802dab4,
    ),
    (
        "battle_ai_escape_step_cost_and_route_080259ec_08025f30",
        audit_battle_ai_escape_step_cost_and_route_080259ec_08025f30,
    ),
    (
        "battle_ai_relocation_selector_apply_080260cc",
        audit_battle_ai_relocation_selector_apply_080260cc,
    ),
    (
        "battle_ai_shared_attack_wrapper_08026944",
        audit_battle_ai_shared_attack_wrapper_08026944,
    ),
    (
        "battle_ai_auto_duel_08026a84",
        audit_battle_ai_auto_duel_08026a84,
    ),
    (
        "battle_ai_auto_charge_080267ec",
        audit_battle_ai_auto_charge_080267ec,
    ),
    (
        "battle_ai_root_target_0200efbe_no_nearest_fallback",
        audit_battle_ai_root_target_0200efbe_no_nearest_fallback,
    ),
    ("enemy_trick_prefilter_08024f50", audit_enemy_trick_prefilter_08024f50),
    ("battle_ai_current_mode_no_side_fallback", audit_battle_ai_current_mode_no_side_fallback),
    ("battle_ai_ladder_side_mapping_0802231c", audit_battle_ai_ladder_side_mapping_0802231c),
    ("battle_ai_root_precheck_order_08022fa8", audit_battle_ai_root_precheck_order_08022fa8),
    ("battle_ai_strict_failure_and_no_target_action_end", audit_battle_ai_strict_failure_and_no_target_action_end),
    ("battle_ai_wait_tail_08027b3c", audit_battle_ai_wait_tail_08027b3c),
    ("battle_ai_appear_bushou_080277e4", audit_battle_ai_appear_bushou_080277e4),
    ("battle_ai_appear_bushou_mode_ring_link_0805a924", audit_battle_ai_appear_bushou_mode_ring_link_0805a924),
    ("battle_ai_make_away_08026590", audit_battle_ai_make_away_08026590),
    ("battle_ai_friend_mirrored_08026ec4", audit_battle_ai_friend_mirrored_08026ec4),
    ("battle_ai_off_zako_forced_friend_mirror_order_080228f8", audit_battle_ai_off_zako_forced_friend_mirror_order_080228f8),
    ("battle_ai_def_zako_forced_friend_mirror_order_08022570", audit_battle_ai_def_zako_forced_friend_mirror_order_08022570),
    ("battle_ai_off_top_forced_escape_order_080227ec", audit_battle_ai_off_top_forced_escape_order_080227ec),
    ("gate_assault_0802bf6c", audit_gate_assault_0802bf6c),
    ("gate_repair", audit_gate_repair),
    ("fire_stratagem", audit_fire_stratagem),
    ("rockfall", audit_rockfall),
    ("duel_fsm_08046ad8", audit_duel_fsm_08046ad8),
    ("natural_weather_wind_drift", audit_natural_weather_wind_drift),
    ("end_round_status_decay", audit_end_round_status_decay),
    ("end_round_enemy_action_log", audit_end_round_enemy_action_log),
    ("retreat_pursuit_post_message", audit_retreat_pursuit_post_message),
)


def main() -> int:
    return audit_result.parts("battle_gameplay_audit", AUDITS)


if __name__ == "__main__":
    raise SystemExit(main())
