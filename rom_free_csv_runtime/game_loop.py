"""
Main game loop - the playable CLI Sangokushi IV.

Implements CE:HUCOM_MAIN flow:
  1. Scenario select
  2. Force select (player picks which force to play)
  3. Main turn loop: each season, process all forces
  4. Within a force's turn: iterate cities, execute commands
  5. Victory check
"""

import sys
import unicodedata
from ..data.rom_rng import rng
from typing import Optional

from ..data.structures import (
    GameState, Force, City, Officer,
    MANUFACTURE_CHOICE_XBOW,
    MANUFACTURE_CHOICE_STRONG_XBOW,
    MANUFACTURE_CHOICE_AUTO_XBOW,
    MANUFACTURE_CHOICE_RAM,
    MANUFACTURE_CHOICE_CATAPULT,
)
from ..data.scenario_data import (
    SCENARIOS,
    build_scenario,
    configure_gba_scenario_history_mode_0808937c,
)
from ..data.localization import (
    t, set_language, get_language, date_label, scenario_title,
    apply_language_to_state, language_options, translate_output,
)
from ..data.cpu_math import clamp
from ..data.rom_caps import (
    FORCE_TURN_DAYS_MAX,
    CITY_CROSSBOWS_MAX,
    CITY_STRONG_CROSSBOWS_MAX,
    CITY_AUTO_CROSSBOWS_MAX,
    CITY_RAM_MAX,
    CITY_CATAPULT_MAX,
)
from ..ui.display import (
    clear_screen, print_header, print_separator, display_menu,
    display_city_info, display_officer_detail, display_force_overview,
    display_strategic_map, display_message, wait_for_key,
    display_season_header, display_officer_select, display_city_select,
    display_battle_grid, display_battle_status,
    confirm, format_number, print_box,
)
from .commands import (
    cmd_build_xbow, cmd_build_auto_xbow, cmd_build_strong_xbow, cmd_fortify, cmd_build_catapult,
    get_domestic_effectiveness, get_domestic_effect_amount, get_domestic_cost, get_domestic_base,
    cmd_recruit, gba_recruit_local_candidates, gba_recruit_cross_owner_candidates, cmd_gba_recruit_cross_owner, cmd_reward, cmd_train, cmd_banish,
    gba_city_role_snapshot, gba_appointable_city_officers,
    cmd_gba_appoint_advisor, cmd_gba_appoint_chamberlain, cmd_gba_appoint_governor,
    cmd_gba_clear_city_cache_role, cmd_gba_clear_governor, cmd_gba_set_city_delegation,
    cmd_gba_set_all_subject_delegation, cmd_gba_wander_preview, cmd_gba_wander_apply, cmd_gba_wander_flag_raise_apply,
    gba_disposal_candidates, gba_disposal_snapshot,
    cmd_gba_dispose_resign_office, cmd_gba_dispose_dismiss, cmd_gba_dispose_confiscate_item,
    GBA_RULER_OFFICE_CODE_ADVISOR, GBA_RULER_OFFICE_CODE_CHAMBERLAIN,
    cmd_conscript, cmd_move_officer, cmd_gba_move, cmd_gba_transport,
    gba_transfer_packet_max, cmd_gba_secret_agent, gba_secret_agent_available_areas,
    cmd_distribute_troops,
    gba_war_target_candidates, gba_war_candidate_officers,
    gba_war_available_stock, gba_war_unit_resource_cost,
    _gba_war_default_unit_type,
    GBA_WAR_UNIT_INFANTRY, GBA_WAR_UNIT_CAVALRY, GBA_WAR_UNIT_XBOW,
    GBA_WAR_UNIT_STRONG_XBOW, GBA_WAR_UNIT_AUTO_XBOW, GBA_WAR_UNIT_RAM,
    GBA_WAR_UNIT_CATAPULT,
    gba_war_launch_apply, format_gba_war_launch_result,
    cmd_gba_battle_selected_move, cmd_gba_battle_local_attack, cmd_gba_battle_cooperative_assault, cmd_gba_battle_engineering_hazard, cmd_gba_battle_ranged_attack, cmd_gba_battle_catapult_bombard, cmd_gba_battle_direct_assault, cmd_gba_battle_fire_arrow, cmd_gba_battle_taunt, cmd_gba_battle_defection, cmd_gba_battle_false_report, cmd_gba_battle_friendly_fire, cmd_gba_battle_confusion, cmd_gba_battle_chain, cmd_gba_battle_fire_clear, cmd_gba_battle_gate_repair, cmd_gba_battle_fire_stratagem, cmd_gba_battle_rockfall, cmd_gba_battle_duel, cmd_gba_battle_weather_change, cmd_gba_battle_wind_change, cmd_gba_battle_retreat, cmd_gba_battle_end_round, cmd_gba_battle_settle_if_decided,
    cmd_alliance, cmd_break_alliance, cmd_gba_joint_operation, cmd_gba_cancel_joint_operation,
    gba_force_target_descriptor_active, gba_joint_operation_snapshot, gba_joint_operation_possible_target_cities,
    gba_prisoner_candidate_forces, gba_prisoners_held_by_force, gba_prisoner_exchange_candidates,
    cmd_gba_prisoner_return,
    gba_present_candidate_forces, gba_present_available_payloads, cmd_gba_present,
    gba_request_available_tribes, gba_request_target_cities, cmd_gba_request_tribe_invasion,
    cmd_trade, cmd_threaten, cmd_gba_recommend_surrender, cmd_peace, cmd_gift_officer,
    cmd_spy, cmd_incite, cmd_sabotage, cmd_gba_ambush, gba_strategy_ambush_candidates, cmd_gba_betray, cmd_gba_tiger, cmd_gba_rumor, cmd_gba_arson, cmd_scout, cmd_search_area, cmd_give_food,
    cmd_sell_rice, cmd_buy_rice, cmd_buy_crossbows, cmd_buy_horses, get_merchant_constraints,
    gba_reward_max_gold_each,
    MERCHANT_SELL_RICE, MERCHANT_BUY_RICE, MERCHANT_BUY_XBOW, MERCHANT_BUY_STRONG_XBOW, MERCHANT_BUY_HORSE,
    cmd_manufacture, get_manufacture_constraints, get_manufacture_months,
    get_manufacture_submit_preview, get_manufacture_runtime_snapshot,
    audit_gba_manufacture_runtime_state, build_gba_manufacture_runtime_audit_report_lines,
    repair_gba_manufacture_runtime_state, describe_gba_manufacture_runtime_repair,
    build_gba_manufacture_runtime_health_summary, describe_gba_manufacture_runtime_health_summary,
    cmd_city_policy_set_officers, cmd_city_policy_set_investment,
    gba_conscript_max_amount, ROM_TRAINING_MONTH_OPTIONS,
    gba_info_menu_surface, gba_info_land_entries, gba_info_city_condition_snapshot, gba_info_officer_dossier_entries, gba_info_land_viewer_state_machine,
    cmd_gba_info_report, cmd_gba_info_event_overlay,
    cmd_gba_advice, gba_visit_modes, cmd_gba_visit_preview,
    GBA_INFO_HANDLER_OFFICER_DOSSIER_ADDR, GBA_INFO_HANDLER_DOSSIER_SUBPAGE_CHOOSER_ADDR,
    GBA_INFO_HANDLER_LAND_ADDR, GBA_INFO_HANDLER_CITY_ADDR, GBA_INFO_HANDLER_EVENT_ADDR, GBA_INFO_HANDLER_REPORT_ADDR,
    GBA_INTELLIGENCE_CATEGORY_DEVELOPMENT, GBA_INTELLIGENCE_CATEGORY_FLOOD,
    GBA_INTELLIGENCE_CATEGORY_COMMERCE, GBA_INTELLIGENCE_CATEGORY_TECH,
    GBA_INTELLIGENCE_CATEGORY_NAMES, GBA_INTELLIGENCE_CATEGORY_ATTRS,
    GBA_RUMOR_CATEGORY_CITY, GBA_RUMOR_CATEGORY_RULER_OR_OFFICER, GBA_RUMOR_CATEGORY_NAMES,
)
from .turn_manager import TurnManager
from .save_load import save_game, load_game, list_saves
from ..data.battle_contact import (
    gba_battle_assault_targets,
    gba_battle_chain_targets,
    gba_battle_confusion_targets,
    gba_battle_cooperative_targets,
    gba_battle_defection_member_candidates,
    gba_battle_defection_targets,
    gba_battle_duel_targets,
    gba_battle_false_report_targets,
    gba_battle_fire_arrow_targets,
    gba_battle_fire_stratagem_targets,
    gba_battle_friendly_fire_targets,
    gba_battle_local_enemy_list,
    gba_battle_ranged_targets,
    gba_battle_rockfall_targets,
    gba_battle_taunt_targets,
)
from ..data.battle_move import gba_battle_move_target_candidates


def _display_width(text: object) -> int:
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1
    return width


def _pad_display(text: object, width: int) -> str:
    value = str(text)
    return value + " " * max(0, int(width) - _display_width(value))


def _rpad_display(text: object, width: int) -> str:
    value = str(text)
    return " " * max(0, int(width) - _display_width(value)) + value


def _wrap_display_items(
    items: list[str],
    *,
    prefix: str,
    continuation_prefix: str | None = None,
    width: int = 72,
) -> list[str]:
    lines: list[str] = []
    current = str(prefix)
    cont = continuation_prefix if continuation_prefix is not None else prefix
    for item in items:
        item_text = str(item)
        sep = "" if current == prefix else "、"
        candidate = f"{current}{sep}{item_text}"
        if _display_width(candidate) > width and current != prefix:
            lines.append(current)
            current = f"{cont}{item_text}"
        else:
            current = candidate
    lines.append(current)
    return lines


class SangokushiGame:
    """Main game class - manages the complete game flow."""

    def __init__(self):
        self.state: Optional[GameState] = None
        self.player_force_ids: list[int] = []  # Human-controlled forces
        self.running = True
        self.turn_manager: Optional[TurnManager] = None
        self.auto_diplomacy_input_provider = None

    def run(self):
        """Main entry point."""
        try:
            self._title_screen()
            if not self.running:
                return

            while self.running:
                self._main_turn_loop()
                if self.state is not None and bool(
                    getattr(self.state, "gba_strategic_com_paused_for_input", False)
                ):
                    return

        except KeyboardInterrupt:
            print(f"\n\n  {t('message.interrupted')}")
        except EOFError:
            print(f"\n\n  {t('message.input_ended')}")

    # ================================================================
    # Title Screen & Setup
    # ================================================================

    def _title_screen(self):
        """Display title screen and setup game."""
        while self.running and self.state is None:
            clear_screen()
            print()
            print("  " + "=" * 50)
            print("  " + t("title.name").center(50))
            print("  " + t("title.subtitle").center(50))
            print("  " + "=" * 50)
            print()
            print("  " + t("title.copyright").center(50))
            print("  " + t("title.disclaimer").center(50))
            print()

            saves = list_saves()
            options = [('new', t('menu.new_game'))]
            if saves:
                options.append(('load', t('menu.load_game')))
            options.append(('language', f"{t('menu.language_multilingual')} ({t(f'language.{get_language()}')})"))
            options.append(('quit', t('menu.quit')))

            choice = display_menu(t("menu.main"), options, show_back=False)

            if choice == 'quit':
                self.running = False
                return
            if choice == 'language':
                self._language_screen()
                continue
            if choice == 'load':
                self._load_screen()
                continue
            self._scenario_select()

    def _language_screen(self):
        """Language selection screen."""
        title = t("menu.select_language")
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
                set_language(options[index][0])
                if self.state is not None:
                    apply_language_to_state(self.state)
                display_message(t("message.language_changed"))
                wait_for_key()
                return
            print(f"  {t('menu.invalid_choice')}")
            wait_for_key()

    def _scenario_select(self):
        """Scenario selection screen."""
        clear_screen()
        print_header(t("scenario.select_header"))

        options = []
        for sid in sorted(SCENARIOS.keys()):
            sc = SCENARIOS[sid]
            options.append((str(sid), f"{date_label(sc['year'], sc['month'])} - {scenario_title(sc)}"))

        choice = display_menu(t("scenario.menu_title"), options, show_back=False)
        scenario_id = int(choice)

        # Build game state
        self.state = build_scenario(scenario_id)
        apply_language_to_state(self.state)
        if hasattr(self.state, "set_merchant_first_month_normal_latch"):
            self.state.set_merchant_first_month_normal_latch(True)
        else:
            self.state.runtime_flags_02013500 = int(getattr(self.state, "runtime_flags_02013500", 0)) | 0x40
            if hasattr(self.state, "sync_runtime_flags_02013500_raw"):
                self.state.sync_runtime_flags_02013500_raw()

        self._game_options_select()

        sc = SCENARIOS[scenario_id]
        self._select_player_forces(scenario_id, sc)
        self.turn_manager = TurnManager(
            self.state,
            self.player_force_ids,
            notify_fn=self._notify_player,
            successor_choice_provider=self._quarterly_successor_choice,
            governor_choice_provider=self._quarterly_governor_choice,
            monthly_special_choice_provider=self._monthly_special_choice,
        )

    def _game_options_select(self):
        """Opening toggles: difficulty (普通/上级) and history mode (史实/假想).

        Difficulty maps to gba_snapshot_summary_difficulty (0 normal, 2 advanced)
        and biases annual economic/training settlement. History mode maps to
        gba_scenario_history_mode (0 史实, 1 假想). The history-mode setter also
        maps 假想 to 0x02013500 bit 0x10 and runs the GBA 0x0808937C scenario
        random setup; annual processing uses the same mode to toggle the
        scheduled-death gate when explicit lifespan data exists.
        """
        diff_options = [
            ('0', t('setup.difficulty_normal')),
            ('2', t('setup.difficulty_advanced')),
        ]
        diff_choice = display_menu(t('setup.difficulty_title'), diff_options, show_back=False)
        self.state.gba_snapshot_summary_difficulty = int(diff_choice)

        hist_options = [
            ('0', t('setup.history_shijitsu')),
            ('1', t('setup.history_kasou')),
        ]
        hist_choice = display_menu(t('setup.history_title'), hist_options, show_back=False)
        configure_gba_scenario_history_mode_0808937c(self.state, int(hist_choice))

    def _load_screen(self):
        """Load game screen."""
        saves = list_saves()
        if not saves:
            display_message(t("save.no_saves"))
            wait_for_key()
            return

        print_header(t("save.load_header"))
        options = [(str(slot), desc) for slot, desc in saves]
        choice = display_menu(t("save.load_menu"), options)
        if choice == 'back':
            return

        result = load_game(int(choice))
        if result:
            self.state, self.player_force_ids = result
            apply_language_to_state(self.state)
            self.turn_manager = TurnManager(
                self.state,
                self.player_force_ids,
                notify_fn=self._notify_player,
                successor_choice_provider=self._quarterly_successor_choice,
                governor_choice_provider=self._quarterly_governor_choice,
                monthly_special_choice_provider=self._monthly_special_choice,
            )
            display_message(t("save.load_success"))
            wait_for_key()
        else:
            display_message(t("save.load_failed"))
            wait_for_key()

    def _notify_player(self, message: str):
        """Display a notification to the player (callback for TurnManager)."""
        display_message(message)
        wait_for_key()

    def _quarterly_successor_choice(self, state: GameState, force_id: int, candidate_ids: tuple[int, ...]) -> int:
        del force_id
        officers = [state.get_officer(officer_id) for officer_id in candidate_ids]
        selected = display_officer_select(
            [officer for officer in officers if officer is not None],
            '请选择继承人',
        )
        if selected is None:
            raise ValueError('GBA ruler succession selection cannot be cancelled')
        return int(selected)

    def _quarterly_governor_choice(self, state: GameState, city_id: int, candidate_ids: tuple[int, ...]) -> int:
        city = state.get_city(city_id)
        officers = [state.get_officer(officer_id) for officer_id in candidate_ids]
        selected = display_officer_select(
            [officer for officer in officers if officer is not None],
            f'请选择{getattr(city, "name", city_id)}太守',
        )
        if selected is None:
            raise ValueError('GBA governor replacement selection cannot be cancelled')
        return int(selected)

    def _monthly_special_choice(self, state: GameState, event_kind: str, prompt_key: str, context: dict) -> bool:
        del state, event_kind, context
        prompts = {
            'cao_plan_0807b0e4': '是否推进徐庶相关计策？',
            'liu_release_0807b74c': '是否同意徐庶离开？',
            'first_visit_0807b984': '是否前往拜访诸葛亮？',
            'first_visit_retry_0807bb48': '是否再次尝试拜访诸葛亮？',
            'second_visit_0807bd48': '是否进行第二次拜访？',
            'third_visit_0807bfa4': '是否进行第三次拜访？',
            'march_choice_0807cd44': '是否按当前选择继续连环计事件？',
            'claim_emperor_0807d71c': '是否称帝？',
        }
        if prompt_key not in prompts:
            raise ValueError(f'unknown monthly special choice prompt: {prompt_key}')
        return bool(confirm(prompts[prompt_key]))

    def _get_season(self) -> str:
        """Get current season name."""
        m = self.state.current_month
        if m in (1, 2, 3):
            return t('date.season.spring')
        elif m in (4, 5, 6):
            return t('date.season.summer')
        elif m in (7, 8, 9):
            return t('date.season.autumn')
        else:
            return t('date.season.winter')

    def _save_screen(self):
        """Save game screen."""
        print_header(t("turn.save"))
        try:
            slot = int(input(f"  {t('save.slot_prompt')}> "))
            if 0 <= slot <= 9:
                path = save_game(self.state, self.player_force_ids, slot)
                display_message(t("save.success_path", path=path))
            else:
                display_message(t("save.invalid_slot"))
        except (ValueError, EOFError):
            display_message(t("save.cancelled"))
        wait_for_key()

    def _select_player_forces(self, scenario_id: int, scenario_meta: dict):
        """Let player choose which force(s) to control."""
        available = [force for force in self.state.forces if force.is_alive]

        while True:
            clear_screen()
            title = scenario_title(scenario_meta)
            print_header(t("scenario.header", scenario_id=scenario_id, title=title))
            print(f"\n  {date_label(scenario_meta['year'], scenario_meta['month'])}")
            print(f"  {title}")
            print()
            print(f"  [{t('scenario.appearing_forces')} / {t('force.select_header')}]")
            print(f"  {t('force.select_instruction')}")
            if self.player_force_ids:
                names = "、".join(self.state.get_force(f).name for f in self.player_force_ids)
                print(f"  {t('force.selected', names=names)}")
            print()

            for index, force in enumerate(available, 1):
                force_name = str(force.name)
                if int(force.id) in self.player_force_ids:
                    force_name = f"{force_name} *"
                ruler = self.state.get_officer(force.ruler_id)
                ruler_name = ruler.name if ruler else '???'
                print("    " + t(
                    "scenario.force_line",
                    force_id=index,
                    force_name=force_name,
                    ruler_name=ruler_name,
                    city_count=len(force.cities),
                    officer_count=len(force.officers),
                ))
            print(f"     0. {t('force.confirm_selection')}")

            try:
                choice = input(f"\n  {t('menu.choice_prompt')}> ").strip()
                if choice == '0':
                    if self.player_force_ids:
                        break
                    print(f"  {t('force.must_select')}")
                    continue
                idx = int(choice) - 1
                if 0 <= idx < len(available):
                    fid = int(available[idx].id)
                    if fid in self.player_force_ids:
                        self.player_force_ids.remove(fid)
                    else:
                        self.player_force_ids.append(fid)
            except (ValueError, EOFError):
                pass

    # ================================================================
    # Main Turn Loop
    # ================================================================

    def _main_turn_loop(self):
        """One complete turn (one season = 3 months in original)."""
        if self.state is None:
            self.running = False
            return

        if self._handle_victory_if_any():
            return

        continuation_raw = getattr(self.state, "gba_game_loop_turn_continuation", None)
        continuation = dict(continuation_raw) if isinstance(continuation_raw, dict) else None
        if continuation is None:
            if self.turn_manager is not None:
                self.turn_manager.seed_monthly_merchants()

            clear_screen()
            display_season_header(self.state.current_year, self.state.current_month)

            # Generate force turn order
            force_order = self._generate_force_order()
            force_index = 0
        else:
            if (
                int(continuation.get("year", -1)) != int(self.state.current_year)
                or int(continuation.get("month", -1)) != int(self.state.current_month)
            ):
                raise ValueError("game-loop strategic continuation month does not match current state")
            force_order = [int(force_id) for force_id in tuple(continuation.get("force_order", ()))]
            force_index = int(continuation.get("force_index", -1))
            if not (0 <= force_index < len(force_order)):
                raise ValueError("game-loop strategic continuation force index is invalid")

        # Process each force
        while force_index < len(force_order):
            force_id = int(force_order[force_index])
            force = self.state.get_force(force_id)
            if force is None or not force.is_alive:
                force_index += 1
                continue

            self.state.active_force_id = force_id

            if force_id in self.player_force_ids:
                self._human_turn(force)
            else:
                history = self._com_turn(force)
                if any(bool(dict(row).get("paused_for_input", False)) for row in list(history or [])):
                    self.state.gba_game_loop_turn_continuation = {
                        "phase": "com_wait_auto_diplomacy",
                        "year": int(self.state.current_year),
                        "month": int(self.state.current_month),
                        "force_order": tuple(int(fid) for fid in force_order),
                        "force_index": int(force_index),
                        "force_id": int(force_id),
                    }
                    return

            if not self.running:
                return
            if self._handle_victory_if_any():
                return
            force_index += 1

        self.state.gba_game_loop_turn_continuation = None

        # GBA 0x08062EA0 advances the date before its month/quarter tail.
        self.state.advance_month()

        # End of turn processing
        self._end_of_turn()

        if self._handle_victory_if_any():
            return

    def _generate_force_order(self) -> list[int]:
        """Generate force action order (ROM: CE:SET_TURNTBL).

        Delegate to TurnManager's ROM-traced ordering to avoid diverging logic.
        """
        if self.turn_manager is not None:
            return self.turn_manager._generate_force_order()

        # Fallback: should not happen in normal flow, but keep the game loop alive.
        alive = [f.id for f in self.state.forces if f.is_alive]
        alive.sort()
        return alive

    # ================================================================
    # Human Player Turn
    # ================================================================

    def _human_turn(self, force: Force):
        """Process a human player's turn."""
        while True:
            if not self.running or self._handle_victory_if_any():
                return

            clear_screen()
            display_season_header(self.state.current_year, self.state.current_month)
            print(f"  {t('turn.current_force', force_name=force.name)}")
            print(f"  {t('turn.city_officer_count', city_count=len(force.cities), officer_count=len(force.officers))}")
            remaining_days = max(0, 30 - getattr(force, 'turn_days_used', 0))
            print(f"  {t('turn.remaining_time', remaining_days=remaining_days)}")

            choice = display_menu(t("turn.main_menu", force_name=force.name), [
                ('map', t('turn.map')),
                ('city', t('turn.city')),
                ('info', t('turn.info')),
                ('save', t('turn.save')),
                ('end', t('turn.end')),
            ])

            if choice == 'back' or choice == 'end':
                if confirm(t("confirm.end_turn")):
                    break
            elif choice == 'map':
                self._show_map()
            elif choice == 'city':
                self._city_management(force)
            elif choice == 'info':
                self._info_screen(force)
            elif choice == 'save':
                self._save_screen()

            if not self.running or self._handle_victory_if_any():
                return

    def _show_map(self):
        """Display strategic map."""
        clear_screen()
        display_strategic_map(self.state.cities, self.state.forces)
        wait_for_key()

    def _city_management(self, force: Force):
        """City selection and command execution."""
        while True:
            if not self.running or self._handle_victory_if_any():
                return

            force_cities = [self.state.get_city(cid) for cid in force.cities]
            force_cities = [c for c in force_cities if c is not None]

            if not force_cities:
                display_message(t("message.no_manageable_cities"))
                return

            city_id = display_city_select(force_cities, t("select.manage_city"), self.state)
            if city_id is None:
                return

            self._manage_city(force, city_id)
            if not self.running or self._handle_victory_if_any():
                return

    def _manage_city(self, force: Force, city_id: int):
        """Manage a single city - execute commands."""
        city = self.state.get_city(city_id)
        if city is None:
            return

        while True:
            if not self.running or self._handle_victory_if_any():
                return

            clear_screen()
            officers = self.state.get_city_officers(city_id)
            remaining_days = max(0, 30 - getattr(force, 'turn_days_used', 0))
            display_city_info(city, officers, force.name, force_remaining_days=remaining_days)

            choice = display_menu(t("city.command_title", city_name=city.name), [
                ('domestic', t('menu.domestic')),
                ('personnel', t('menu.personnel')),
                ('military', t('menu.military')),
                ('diplomacy', t('menu.diplomacy')),
                ('strategy', t('menu.strategy')),
                ('advice_visit', t('menu.advice_visit')),
                ('ruler', t('menu.ruler')),
            ])

            if choice == 'back':
                return
            elif choice == 'domestic':
                self._domestic_commands(force, city, officers)
            elif choice == 'personnel':
                self._personnel_commands(force, city, officers)
            elif choice == 'military':
                self._military_commands(force, city, officers)
            elif choice == 'diplomacy':
                self._diplomacy_commands(force, city, officers)
            elif choice == 'strategy':
                self._strategy_commands(force, city, officers)
            elif choice == 'advice_visit':
                self._advice_visit_commands(force, city, officers)
            elif choice == 'ruler':
                self._ruler_commands(force, city, officers)

            if not self.running or self._handle_victory_if_any():
                return

    # --- Advice / Visit ---
    def _localized_advice_message(self, result: dict, city: City) -> str:
        reasons = tuple(result.get("observed_reasons", ()) or ())
        reason = str(reasons[0]) if reasons else ""
        city_name = str(getattr(city, "name", ""))
        if reason and reason != "fallback":
            return t(f"advice.{reason}", city_name=city_name)
        selected = int(result.get("selected_message_index_shell", 0) or 0)
        primary_count = int(result.get("primary_count", 9) or 9)
        fallback_index = max(0, selected - primary_count) % 7
        return t(f"advice.fallback.{fallback_index}", city_name=city_name)

    def _visit_mode_label(self, mode: int) -> str:
        return t(f"visit.mode.{int(mode)}")

    def _visit_npc_name(self, mode: int) -> str:
        return t(f"visit.npc.{int(mode)}")

    def _visit_item_name(self, mode: int) -> str:
        key = f"visit.item.{int(mode)}"
        value = t(key)
        return value if value != key else t("visit.item.generic")

    def _localized_visit_message(self, result: dict, city: City) -> str:
        mode = int(result.get("mode", -1))
        if mode < 0 or mode > 7:
            return t("visit.invalid_target")
        if not bool(result.get("success", False)):
            if bool(result.get("native_visit_monthly_gate_pending", True)) is False:
                return t("visit.already_done")
            return t("message.no_visit_result")

        apply_result = result.get("apply_result", {})
        if not isinstance(apply_result, dict):
            apply_result = {}
        before = apply_result.get("before", {})
        after = apply_result.get("after", {})
        if not isinstance(before, dict):
            before = {}
        if not isinstance(after, dict):
            after = {}

        visitor = self._visit_npc_name(mode)
        target = str(apply_result.get("target_officer_name", "") or t("label.officers"))
        effect = str(apply_result.get("effect", ""))
        if effect == "item_reward":
            return t("visit.item_reward", visitor=visitor, target=target, item=self._visit_item_name(mode))
        if effect == "item_already_owned":
            return t("visit.item_already_owned", visitor=visitor, item=self._visit_item_name(mode))
        if effect == "ability_grant":
            message = t("visit.ability_grant", visitor=visitor, target=target)
            attr = next((name for name in ("leadership", "martial", "intelligence", "politics", "charm") if name in before), "")
            if attr:
                label_key = {
                    "leadership": "label.leadership",
                    "martial": "label.martial",
                    "intelligence": "label.intelligence",
                    "politics": "label.politics",
                    "charm": "label.charm",
                }[attr]
                message += " " + t("visit.ability_detail", attr=t(label_key), before=before.get(attr), after=after.get(attr))
            return message
        if effect == "longevity":
            message = t("visit.longevity", visitor=visitor, target=target)
            if "death_year" in before:
                message += " " + t("visit.death_year_detail", before=before.get("death_year"), after=after.get("death_year"))
            return message
        if effect == "technology_boost":
            message = t("visit.technology_boost", visitor=visitor, city_name=city.name)
            if "tech" in before:
                message += " " + t("visit.tech_detail", before=before.get("tech"), after=after.get("tech"))
            return message
        return t("visit.generic", visitor=visitor)

    def _advice_visit_commands(self, force: Force, city: City, officers: list):
        """GBA 助言 / 訪問 surface."""
        choice = display_menu(t("advice_visit.title", city_name=city.name), [
            ('advice', t('advice.title')),
            ('visit', t('visit.title')),
        ])
        if choice == 'back':
            return
        clear_screen()
        if choice == 'advice':
            print_header(t('advice.title'))
            result = cmd_gba_advice(self.state, force, city)
            message = self._localized_advice_message(result, city) if isinstance(result, dict) else t("message.no_advice")
            speaker_name = str(result.get('speaker_name', '') or '')
            if speaker_name:
                message = f"{speaker_name}: {message}"
            display_message(message)
        elif choice == 'visit':
            modes = gba_visit_modes()
            mode_choice = display_menu(t('visit.select_target'), [(str(m['mode']), self._visit_mode_label(int(m['mode']))) for m in modes])
            if mode_choice == 'back':
                return
            result = cmd_gba_visit_preview(self.state, force, city, int(mode_choice))
            display_message(self._localized_visit_message(result, city) if isinstance(result, dict) else t("message.no_visit_result"))
        wait_for_key()

    # --- Ruler / appointment ---
    def _ruler_commands(self, force: Force, city: City, officers: list):
        """GBA 君主 command surface: 任命 city-cache shell and 本国 / 属領 guard."""
        snap = gba_city_role_snapshot(self.state, force, city)
        unassigned = f"({t('label.unassigned')})"
        advisor = str(snap.get('advisor_name') or unassigned)
        chamberlain = str(snap.get('chamberlain_name') or unassigned)
        governor = str(snap.get('governor_name') or unassigned)
        for old in ('(未任命)', '未任命'):
            advisor = advisor.replace(old, unassigned)
            chamberlain = chamberlain.replace(old, unassigned)
            governor = governor.replace(old, unassigned)
        ruler_tag = t('label.home_city') if bool(snap.get('is_force_head_officer_city', False)) else t('label.subject_city')
        delegate_name = t('label.delegated') if int(snap.get('delegate_type', 0) or 0) else t('label.direct')

        choice = display_menu(t("ruler.title", city_name=city.name, scope=ruler_tag, delegate=delegate_name), [
            ('advisor', t('ruler.appoint_advisor', name=advisor)),
            ('chamberlain', t('ruler.appoint_chamberlain', name=chamberlain)),
            ('governor', t('ruler.appoint_governor', name=governor)),
            ('clear_advisor', t('ruler.clear_advisor')),
            ('clear_chamberlain', t('ruler.clear_chamberlain')),
            ('clear_governor', t('ruler.clear_governor')),
            ('dispose_resign', t('ruler.dispose_resign')),
            ('dispose_dismiss', t('ruler.dispose_dismiss')),
            ('dispose_confiscate', t('ruler.dispose_confiscate')),
            ('delegate_on', t('ruler.delegate_on')),
            ('delegate_off', t('ruler.delegate_off')),
            ('delegate_all_on', t('ruler.delegate_all_on')),
            ('delegate_all_off', t('ruler.delegate_all_off')),
            ('wander_diag', t('ruler.wander_preview')),
            ('wander_apply', t('ruler.wander_apply')),
            ('wander_flag_raise', t('ruler.flag_raise')),
        ])
        if choice == 'back':
            return

        if choice == 'diag':
            clear_screen()
            print_header(t('ruler.diagnosis'))
            for key in ('city_name', 'advisor_id', 'advisor_name', 'chamberlain_id', 'chamberlain_name', 'governor_id', 'governor_name', 'valid_head_officer_city_id', 'is_force_head_officer_city', 'delegate_type', 'delegate_name'):
                print(f"  {key}: {snap.get(key)}")
            wait_for_key()
            return

        if choice == 'wander_diag':
            display_message(cmd_gba_wander_preview(self.state, force))
            wait_for_key()
            return
        if choice == 'wander_apply':
            if confirm(t('confirm.wander')):
                result = cmd_gba_wander_apply(self.state, force)
                display_message(str(result.get('message', t('message.wander_done'))))
            wait_for_key()
            return
        if choice == 'wander_flag_raise':
            result = cmd_gba_wander_flag_raise_apply(self.state, force)
            display_message(str(result.get('message', t('message.flag_raise_done'))))
            wait_for_key()
            return
        if choice == 'delegate_on':
            display_message(cmd_gba_set_city_delegation(self.state, force, city, 1))
            wait_for_key()
            return
        if choice == 'delegate_off':
            display_message(cmd_gba_set_city_delegation(self.state, force, city, 0))
            wait_for_key()
            return
        if choice == 'delegate_all_on':
            display_message(cmd_gba_set_all_subject_delegation(self.state, force, 1))
            wait_for_key()
            return
        if choice == 'delegate_all_off':
            display_message(cmd_gba_set_all_subject_delegation(self.state, force, 0))
            wait_for_key()
            return
        if choice == 'clear_advisor':
            display_message(cmd_gba_clear_city_cache_role(self.state, city, GBA_RULER_OFFICE_CODE_ADVISOR))
            wait_for_key()
            return
        if choice == 'clear_chamberlain':
            display_message(cmd_gba_clear_city_cache_role(self.state, city, GBA_RULER_OFFICE_CODE_CHAMBERLAIN))
            wait_for_key()
            return
        if choice == 'clear_governor':
            display_message(cmd_gba_clear_governor(self.state, city))
            wait_for_key()
            return

        if choice in ('dispose_resign', 'dispose_dismiss', 'dispose_confiscate'):
            require_item = choice == 'dispose_confiscate'
            targets = gba_disposal_candidates(self.state, force, city, require_item=require_item)
            if not targets:
                display_message(t('message.no_dispose_targets') if not require_item else t('message.no_confiscate_targets'))
                wait_for_key()
                return
            tid = display_officer_select(targets, t('select.dispose_target'))
            if tid is None:
                return
            target = self.state.get_officer(tid)
            if target is None:
                return
            if choice == 'dispose_resign':
                msg = cmd_gba_dispose_resign_office(self.state, force, city, target)
            elif choice == 'dispose_dismiss':
                if not confirm(t('confirm.dismiss_officer', officer_name=target.name)):
                    return
                msg = cmd_gba_dispose_dismiss(self.state, force, city, target)
            else:
                msg = cmd_gba_dispose_confiscate_item(self.state, force, city, target)
            display_message(msg)
            wait_for_key()
            return

        candidates = gba_appointable_city_officers(self.state, force, city)
        if not candidates:
            display_message(t('message.no_appoint_targets'))
            wait_for_key()
            return
        oid = display_officer_select(candidates, t('select.appoint_target'))
        if oid is None:
            return
        officer = self.state.get_officer(oid)
        if officer is None:
            return

        if choice == 'advisor':
            msg = cmd_gba_appoint_advisor(self.state, force, city, officer)
        elif choice == 'chamberlain':
            msg = cmd_gba_appoint_chamberlain(self.state, force, city, officer)
        elif choice == 'governor':
            msg = cmd_gba_appoint_governor(self.state, force, city, officer)
        else:
            return
        display_message(msg)
        wait_for_key()

    # --- Domestic ---

    def _prompt_domestic_param(self, force: Force, city: City, officer: Officer, cmd_type: int) -> Optional[int]:
        """Prompt quantity for BUILD weapons (弩/强弩/连弩).

        Must mirror constraints used inside the xbow manufacture commands:
        - 上限由：效率(eff)、剩余天数(至少留 1 天)、预算(城金/2)、库存剩余容量(room) 共同决定。
        - 默认值来自城市 work +$47（无效时回落到 20）。

        NOTE: 弩类库存按“百”为单位。
        """
        if cmd_type not in (0, 1, 2):
            return None

        name_map = {0: t("label.crossbow"), 1: t("label.strong_crossbow"), 2: t("label.auto_crossbow")}
        cur_map = {0: int(city.crossbows), 1: int(city.strong_crossbows), 2: int(city.auto_crossbows)}
        cap_map = {0: CITY_CROSSBOWS_MAX, 1: CITY_STRONG_CROSSBOWS_MAX, 2: CITY_AUTO_CROSSBOWS_MAX}

        item_name = name_map[cmd_type]
        cur = cur_map[cmd_type]
        cap = cap_map[cmd_type]

        eff = get_domestic_effectiveness(city, cmd_type)
        base = get_domestic_base(city)
        pol = int(getattr(officer, 'politics', 0))
        if eff <= 0:
            print(f"  {t('domestic.tech_too_low', base=base)}")
            return None

        remaining = max(0, FORCE_TURN_DAYS_MAX - getattr(force, 'turn_days_used', 0))
        max_param_time = max(0, remaining - 1)
        if max_param_time <= 0:
            return None

        unit_cost = get_domestic_effect_amount(city, officer, cmd_type)
        budget = city.gold // 2
        if unit_cost <= 0:
            max_param_cost = eff
        else:
            max_param_cost = budget // unit_cost

        room = max(0, cap - cur)
        max_param_inv = room

        max_param = min(eff, max_param_time, max_param_cost, max_param_inv)
        if max_param <= 0:
            return None

        cache = int(getattr(city, "domestic_param_cache", 20) or 20)
        if cache <= 0:
            cache = 20
        default_param = min(clamp(cache, 1, max_param), max_param)

        print(f"  {t('domestic.factor_line', base=base, politics=pol)}")
        print(f"  {t('domestic.target_build', item=item_name, current=cur, cap=cap)}")
        print(f"  {t('domestic.eff_limit', value=eff)}")
        print(f"  {t('domestic.time_limit', limit=max_param_time, remaining=remaining)}")
        if unit_cost <= 0:
            print(f"  {t('domestic.budget_unlimited', unit_cost=unit_cost, budget=budget)}")
        else:
            print(f"  {t('domestic.budget_limit', limit=max_param_cost, budget=budget, unit_cost=unit_cost)}")
        print(f"  {t('domestic.stock_limit', limit=max_param_inv, room=room)}")
        print(f"  {t('domestic.final_limit', value=max_param)}")
        print(f"  {t('domestic.param_help')}")

        while True:
            raw = input(f"  {t('prompt.range_default_cancel', label=t('label.quantity'), max=max_param, default=default_param)}> ").strip()
            if raw == "":
                return default_param
            try:
                val = int(raw)
            except ValueError:
                print(f"  {t('message.enter_number')}")
                continue
            if val == 0:
                return None
            if 1 <= val <= max_param:
                return val
            print(f"  {t('message.range_or_cancel', max=max_param)}")


    def _prompt_merchant_qty(self, city: City, kind: int) -> Optional[int]:
        """Prompt quantity for one GBA merchant command using the exact constraint shell."""
        cons = get_merchant_constraints(city, kind)
        if not bool(cons.get('available', False)):
            return None
        max_qty = int(cons.get('max_qty', 0) or 0)
        if max_qty <= 0:
            return None

        if kind == MERCHANT_SELL_RICE:
            title = t('label.sell_rice')
            extra = t('merchant.extra.sell_rice', rate=int(cons['rate']), food=city.food, quota=int(cons['quota']))
        elif kind == MERCHANT_BUY_RICE:
            title = t('label.buy_rice')
            extra = t('merchant.extra.buy_rice', rate=int(cons['rate']), gold=city.gold, quota=int(cons['quota']))
        elif kind == MERCHANT_BUY_XBOW:
            title = t('label.crossbow')
            extra = t('merchant.extra.buy_item', price=int(cons['price']), stock=f"{city.crossbows}/{CITY_CROSSBOWS_MAX}", quota=int(cons['quota']))
        elif kind == MERCHANT_BUY_STRONG_XBOW:
            title = t('label.strong_crossbow')
            extra = t('merchant.extra.buy_item', price=int(cons['price']), stock=f"{city.strong_crossbows}/{CITY_STRONG_CROSSBOWS_MAX}", quota=int(cons['quota']))
        else:
            title = t('label.war_horses')
            extra = t('merchant.extra.buy_item', price=int(cons['price']), stock=city.horses, quota=int(cons['quota']))

        print(f"  {title}: {extra}")
        if bool(cons.get('unlimited', False)):
            print(f"  {t('merchant.unlimited_quota')}")
        print(f"  {t('label.max_input')}: {max_qty}")
        default_qty = min(max_qty, max(1, min(100, max_qty)))
        while True:
            raw = input(f"  {t('prompt.range_default_cancel', label=t('label.quantity'), max=max_qty, default=default_qty)}> ").strip()
            if raw == '':
                return default_qty
            try:
                val = int(raw)
            except ValueError:
                print(f"  {t('message.enter_number')}")
                continue
            if val == 0:
                return None
            if 1 <= val <= max_qty:
                return val
            print(f"  {t('message.range_or_cancel', max=max_qty)}")


    def _prompt_gba_transfer_payload(self, src_city: City, dst_city: City) -> dict:
        """Prompt the modeled GBA 0x0200EA94 transfer packet fields."""
        max_packet = gba_transfer_packet_max(self.state, src_city, dst_city)
        src_name = self._battle_display_name(getattr(src_city, 'name', ''), unknown_key="label.unknown_city")
        dst_name = self._battle_display_name(getattr(dst_city, 'name', ''), unknown_key="label.unknown_city")
        print(f"  [{t('transfer.title')}]")
        print(f"  {src_name} -> {dst_name}")
        print(f"  {t('transfer.note')}")
        fields = (
            ('gold', t('label.gold')), ('food', t('label.food')), ('soldiers', t('transfer.soldiers_hundred')),
            ('crossbow', t('label.crossbow')), ('strong', t('label.strong_crossbow')), ('horse', t('label.war_horses')),
            ('repeat', t('label.auto_crossbow')), ('catapult', t('label.catapult')), ('ram', t('label.ram')),
        )
        payload = {}
        for key, label in fields:
            max_v = max(0, int(max_packet.get(key, 0) or 0))
            if max_v <= 0:
                payload[key] = 0
                continue
            while True:
                raw = input(f"  {t('prompt.zero_to_max', label=label, max=max_v)}> " ).strip()
                if raw == '':
                    payload[key] = 0
                    break
                try:
                    val = int(raw)
                except ValueError:
                    print(f"  {t('message.enter_number')}")
                    continue
                if 0 <= val <= max_v:
                    payload[key] = val
                    break
                print(f"  {t('message.zero_to_max', max=max_v)}")
        payload['byte10'] = int(max_packet.get('byte10', 0) or 0)
        payload['byte11'] = int(max_packet.get('byte11', 0) or 0)
        return payload


    def _prompt_manufacture_qty(self, city: City, officer: Officer, choice: int) -> Optional[int]:
        """Prompt quantity for one GBA 製造 command using the traced constraint shell."""
        cons = get_manufacture_constraints(city, choice, officer)
        if not bool(cons.get('available', False)):
            return None
        choice_name = str(cons.get('choice_name', '?'))
        if bool(cons.get('is_fixed_qty', False)):
            months = int(cons.get('months', 0) or 0)
            total_cost = int(cons.get('total_gold_cost', 0) or 0)
            print(f"  {t('manufacture.fixed_qty', item=choice_name, cost=total_cost, months=months)}")
            return 1

        max_qty = int(cons.get('max_qty', 0) or 0)
        if max_qty <= 0:
            return None
        unit_cost = int(cons.get('unit_cost', 0) or 0)
        cap = int(cons.get('capacity_per_month', 0) or 0)
        room = int(cons.get('stock_room', 0) or 0)
        default_qty = int(cons.get('default_qty', 0) or 0)
        default_months = get_manufacture_months(city, choice, default_qty) if default_qty > 0 else 0
        print(f"  {t('manufacture.capacity_line', item=choice_name, capacity=cap, cost=unit_cost, room=room, max=max_qty)}")
        if default_qty > 0:
            print(f"  {t('manufacture.default_line', qty=default_qty, months=default_months)}")
        while True:
            raw = input(f"  {t('prompt.range_default_cancel', label=t('label.quantity'), max=max_qty, default=default_qty)}> " ).strip()
            if raw == '':
                return default_qty if default_qty > 0 else None
            try:
                qty = int(raw)
            except ValueError:
                print(f"  {t('message.enter_number')}")
                continue
            if qty == 0:
                return None
            if 1 <= qty <= max_qty:
                return qty
            print(f"  {t('message.range_or_cancel', max=max_qty)}")


    def _merchant_commands(self, force: Force, city: City, officers: list):
        choice = display_menu(t('menu.market'), [
            ('sell_rice', t('merchant.sell_rice_option', rate=getattr(city, "rice_sell_rate", 0), quota=getattr(city, "rice_sell_quota", 0))),
            ('buy_rice', t('merchant.buy_rice_option', rate=getattr(city, "rice_buy_rate", 0), quota=getattr(city, "rice_buy_quota", 0))),
            ('buy_xbow', t('merchant.buy_item_option', item=t('label.crossbow'), price=getattr(city, "xbow_price", 0), quota=getattr(city, "xbow_quota", 0))),
            ('buy_sxbow', t('merchant.buy_item_option', item=t('label.strong_crossbow'), price=getattr(city, "strong_xbow_price", 0), quota=getattr(city, "strong_xbow_quota", 0))),
            ('buy_horse', t('merchant.buy_item_option', item=t('label.war_horses'), price=getattr(city, "horse_price", 0), quota=getattr(city, "horse_quota", 0))),
        ])

        if choice == 'back':
            return

        available = [o for o in officers if not getattr(o, 'has_acted', False)]
        if not available:
            display_message(t('message.no_available_officers'))
            wait_for_key()
            return
        oid = display_officer_select(available, t('select.execute_officer'))
        if oid is None:
            return
        officer = self.state.get_officer(oid)

        qty = None
        msg = ''
        if choice == 'sell_rice':
            qty = self._prompt_merchant_qty(city, MERCHANT_SELL_RICE)
            if qty is None:
                display_message(t('message.cancelled'))
                wait_for_key()
                return
            msg = cmd_sell_rice(self.state, city, officer, qty)
        elif choice == 'buy_rice':
            qty = self._prompt_merchant_qty(city, MERCHANT_BUY_RICE)
            if qty is None:
                display_message(t('message.cancelled'))
                wait_for_key()
                return
            msg = cmd_buy_rice(self.state, city, officer, qty)
        elif choice == 'buy_xbow':
            qty = self._prompt_merchant_qty(city, MERCHANT_BUY_XBOW)
            if qty is None:
                display_message(t('message.cancelled'))
                wait_for_key()
                return
            msg = cmd_buy_crossbows(self.state, city, officer, qty, strong=False)
        elif choice == 'buy_sxbow':
            qty = self._prompt_merchant_qty(city, MERCHANT_BUY_STRONG_XBOW)
            if qty is None:
                display_message(t('message.cancelled'))
                wait_for_key()
                return
            msg = cmd_buy_crossbows(self.state, city, officer, qty, strong=True)
        elif choice == 'buy_horse':
            qty = self._prompt_merchant_qty(city, MERCHANT_BUY_HORSE)
            if qty is None:
                display_message(t('message.cancelled'))
                wait_for_key()
                return
            msg = cmd_buy_horses(self.state, city, officer, qty)
        else:
            return

        display_message(msg)
        wait_for_key()

    def _domestic_commands(self, force: Force, city: City, officers: list):
        # BUILD weapons (manual: Staff -> Build). For now we surface it here.
        choice = display_menu(t("menu.domestic"), [
            ('city', t('menu.city_policy')),
            ('market', f"{t('menu.market')} ({t('label.sell_rice')}/{t('label.buy_rice')}/{t('label.crossbow')}/{t('label.strong_crossbow')}/{t('label.war_horses')})"),
            ('xbow', f"{t('menu.manufacture')} {t('label.crossbow')} ({city.crossbows}/{CITY_CROSSBOWS_MAX})"),
            ('sxbow', f"{t('menu.manufacture')} {t('label.strong_crossbow')} ({city.strong_crossbows}/{CITY_STRONG_CROSSBOWS_MAX})"),
            ('abow', f"{t('menu.manufacture')} {t('label.auto_crossbow')} ({city.auto_crossbows}/{CITY_AUTO_CROSSBOWS_MAX})"),
            ('ram', f"{t('menu.manufacture')} {t('label.ram')} ({city.battering_rams}/{CITY_RAM_MAX})"),
            ('catapult', f"{t('menu.manufacture')} {t('label.catapult')} ({city.catapults}/{CITY_CATAPULT_MAX})"),
            ('give', f"{t('menu.relief')} ({t('label.loyalty')} 80 max, {t('label.current')} {city.loyalty_people}/80)"),
        ])

        if choice == 'back':
            return
        if choice == 'city':
            self._city_policy_menu(force, city)
            return
        if choice == 'market':
            self._merchant_commands(force, city, officers)
            return

        # Select officer
        available = [o for o in officers if not getattr(o, 'has_acted', False)]
        if not available:
            display_message(t("message.no_available_officers"))
            wait_for_key()
            return

        oid = display_officer_select(available, t("select.execute_officer"))
        if oid is None:
            return
        officer = self.state.get_officer(oid)

        if choice == 'xbow':
            param = None
            eff = get_domestic_effectiveness(city, 0)
            remaining = max(0, FORCE_TURN_DAYS_MAX - getattr(force, 'turn_days_used', 0))
            if eff > 0 and remaining > 1:
                param = self._prompt_domestic_param(force, city, officer, cmd_type=0)
                if param is None:
                    display_message(t("message.cancelled"))
                    wait_for_key()
                    return
            msg = cmd_build_xbow(self.state, city, officer, param=param)
        elif choice == 'sxbow':
            param = None
            eff = get_domestic_effectiveness(city, 1)
            remaining = max(0, FORCE_TURN_DAYS_MAX - getattr(force, 'turn_days_used', 0))
            if eff > 0 and remaining > 1:
                param = self._prompt_domestic_param(force, city, officer, cmd_type=1)
                if param is None:
                    display_message(t("message.cancelled"))
                    wait_for_key()
                    return
            msg = cmd_build_strong_xbow(self.state, city, officer, param=param)
        elif choice == 'abow':
            param = None
            eff = get_domestic_effectiveness(city, 2)
            remaining = max(0, FORCE_TURN_DAYS_MAX - getattr(force, 'turn_days_used', 0))
            if eff > 0 and remaining > 1:
                param = self._prompt_domestic_param(force, city, officer, cmd_type=2)
                if param is None:
                    display_message(t("message.cancelled"))
                    wait_for_key()
                    return
            msg = cmd_build_auto_xbow(self.state, city, officer, param=param)
        elif choice == 'ram':
            msg = cmd_fortify(self.state, city, officer)
        elif choice == 'catapult':
            msg = cmd_build_catapult(self.state, city, officer)
        elif choice == 'give':
            max_amt = min(max(0, int(getattr(city, 'food', 0))), 1000)
            if max_amt <= 0:
                display_message(t("message.food_insufficient_relief"))
                wait_for_key()
                return
            default_amt = min(max_amt, 100)
            while True:
                raw = input(f"  {t('prompt.range_default_cancel', label=t('menu.relief'), max=max_amt, default=default_amt)}> ").strip()
                if raw == '':
                    amt = default_amt
                    break
                try:
                    amt = int(raw)
                except ValueError:
                    print(f"  {t('message.enter_number')}")
                    continue
                if amt == 0:
                    return
                if 1 <= amt <= max_amt:
                    break
                print(f"  {t('message.range_or_cancel', max=max_amt)}")
            msg = cmd_give_food(self.state, city, officer, amt)
        else:
            return

        display_message(msg)
        wait_for_key()

    # --- Personnel ---

    def _city_policy_menu(self, force: Force, city: City) -> None:
        """CITY command: configure persistent city tasks (开发/治水/商业/技术)."""
        from ..data.structures import (
            CityPolicyTask,
            CITY_POLICY_FARM,
            CITY_POLICY_DAM,
            CITY_POLICY_ECON,
            CITY_POLICY_TECH,
        )

        # Ensure strict four-slot policy table exists.
        if not hasattr(city, 'policy_tasks') or getattr(city, 'policy_tasks', None) is None:
            city.policy_tasks = []

        # Ensure all four kinds exist
        existing = {int(getattr(pt, 'kind', -1)) for pt in (city.policy_tasks or [])}
        for kind in (CITY_POLICY_FARM, CITY_POLICY_DAM, CITY_POLICY_ECON, CITY_POLICY_TECH):
            if int(kind) not in existing:
                city.policy_tasks.append(CityPolicyTask(kind=int(kind)))
        city.policy_tasks.sort(key=lambda pt: int(getattr(pt, 'kind', 0)))

        kind_names = {
            CITY_POLICY_FARM: t("label.development"),
            CITY_POLICY_DAM: t("label.flood"),
            CITY_POLICY_ECON: t("label.commerce"),
            CITY_POLICY_TECH: t("label.tech"),
        }

        while True:
            options = []
            for kind in (CITY_POLICY_FARM, CITY_POLICY_DAM, CITY_POLICY_ECON, CITY_POLICY_TECH):
                pt = next((x for x in city.policy_tasks if int(getattr(x, 'kind', -1)) == int(kind)), None)
                if pt is None:
                    pt = CityPolicyTask(kind=int(kind))
                    city.policy_tasks.append(pt)

                inv = int(getattr(pt, 'investment', 0))
                oids = []
                try:
                    oids = pt.officer_ids()
                except Exception:
                    oids = [int(getattr(pt, 'officer1_id', -1)), int(getattr(pt, 'officer2_id', -1))]
                    oids = [x for x in oids if x >= 0]

                off_names = []
                for oid in oids:
                    off = self.state.get_officer(int(oid))
                    if off is not None:
                        off_names.append(off.name)
                off_str = "/".join(off_names) if off_names else t("label.none")

                label = t("policy.option", kind=kind_names.get(kind, str(kind)), officers=off_str, investment=inv)
                options.append((str(int(kind)), label))

            choice = display_menu(t("policy.title", city_name=city.name, gold=city.gold), options)
            if choice == 'back':
                return

            try:
                kind = int(choice)
            except ValueError:
                continue

            pt = next((x for x in city.policy_tasks if int(getattr(x, 'kind', -1)) == kind), None)
            if pt is None:
                continue

            while True:
                inv = int(getattr(pt, 'investment', 0))
                sub = [
                    ("off", t("policy.assign_officers")),
                    ("inv", t("policy.set_investment")),
                    ("clr", t("policy.clear_officers")),
                    ("wd",  t("policy.withdraw_investment")),
                ]
                sub_choice = display_menu(
                    t("policy.sub_title", kind=kind_names.get(kind, str(kind)), investment=inv, gold=city.gold),
                    sub,
                )
                if sub_choice == 'back':
                    break

                if sub_choice == 'clr':
                    msg = cmd_city_policy_set_officers(self.state, city, kind, [])
                    print(f"  {translate_output(msg)}")
                    continue

                if sub_choice == 'wd':
                    msg = cmd_city_policy_set_investment(city, kind, 0)
                    print(f"  {translate_output(msg)}")
                    continue

                if sub_choice == 'inv':
                    max_inv = int(city.gold) + int(inv)
                    try:
                        raw = input(f"  {t('policy.prompt_investment', max=max_inv)}> ").strip()
                        new_inv = int(raw)
                    except (ValueError, EOFError):
                        print(f"  {t('message.invalid_input')}")
                        continue
                    if not (0 <= new_inv <= max_inv):
                        print(f"  {t('message.out_of_range')}")
                        continue
                    msg = cmd_city_policy_set_investment(city, kind, new_inv)
                    print(f"  {translate_output(msg)}")
                    continue

                if sub_choice == 'off':
                    stationed = [
                        o for o in self.state.officers
                        if o.is_alive and o.force_id == force.id and o.city_id == city.id
                    ]
                    # Officers assigned to other CITY tasks cannot be selected
                    assigned_elsewhere = set()
                    for other in city.policy_tasks:
                        if int(getattr(other, 'kind', -1)) == kind:
                            continue
                        try:
                            assigned_elsewhere.update(other.officer_ids())
                        except Exception:
                            pass

                    eligible = [o for o in stationed if o.id not in assigned_elsewhere]
                    oid1 = display_officer_select(eligible, prompt=t("policy.select_first"))
                    if oid1 is None:
                        continue
                    eligible2 = [o for o in eligible if o.id != oid1]
                    oid2 = display_officer_select(eligible2, prompt=t("policy.select_second"))
                    ids = [oid1] + ([oid2] if oid2 is not None else [])
                    msg = cmd_city_policy_set_officers(self.state, city, kind, ids)
                    print(f"  {translate_output(msg)}")
                    continue


    def _personnel_commands(self, force: Force, city: City, officers: list):
        choice = display_menu(t("menu.personnel"), [
            ('recruit', t('menu.recruit_local')),
            ('recruit_cross', t('menu.recruit_cross')),
            ('reward', t('menu.reward')),
            ('search', t('menu.search')),
            ('view', t('menu.view_officer')),
            ('banish', t('menu.dismiss')),
        ])

        if choice == 'back':
            return

        if choice == 'view':
            oid = display_officer_select(officers, t("select.view_officer"))
            if oid:
                officer = self.state.get_officer(oid)
                if officer:
                    clear_screen()
                    display_officer_detail(officer)
                    wait_for_key()
            return

        available = [o for o in officers if not getattr(o, 'has_acted', False)]

        if choice == 'recruit':
            if not available:
                display_message(t("message.no_available_officers"))
                wait_for_key()
                return
            targets = gba_recruit_local_candidates(self.state, city)
            if not targets:
                display_message(t("message.no_local_recruit_candidates"))
                wait_for_key()
                return
            tid = display_officer_select(targets, t("select.recruit_target_local"))
            if tid is None:
                return
            target = self.state.get_officer(tid)
            oid = display_officer_select(available, t("select.recruit_officer"))
            if oid is None:
                return
            officer = self.state.get_officer(oid)
            result = cmd_recruit(self.state, city, officer, target=target)
            if result:
                display_message(result[0])
                if result[1]:
                    display_officer_detail(result[1])
            wait_for_key()

        elif choice == 'recruit_cross':
            if not available:
                display_message(t("message.no_available_officers"))
                wait_for_key()
                return
            target_cities = []
            for c in list(self.state.cities):
                if c is None or int(getattr(c, 'force_id', -1)) == int(getattr(force, 'id', -2)) or int(getattr(c, 'force_id', -1)) < 0:
                    continue
                if gba_recruit_cross_owner_candidates(self.state, force, c):
                    target_cities.append(c)
            if not target_cities:
                display_message(t("message.no_cross_recruit_cities"))
                wait_for_key()
                return
            tcid = display_city_select(target_cities, t("select.recruit_target_city"), self.state)
            if tcid is None:
                return
            target_city = self.state.get_city(tcid)
            targets = gba_recruit_cross_owner_candidates(self.state, force, target_city)
            tid = display_officer_select(targets, t("select.recruit_target_cross"))
            if tid is None:
                return
            target = self.state.get_officer(tid)
            oid = display_officer_select(available, t("select.recruit_officer"))
            if oid is None:
                return
            officer = self.state.get_officer(oid)
            carry_gold = 0
            if int(getattr(city, 'gold', 0)) > 0 and confirm(t("confirm.carry_gold")):
                max_carry = min(1000, int(city.gold))
                try:
                    carry_gold = max(0, min(int(input(f"  {t('prompt.carry_gold', max_gold=max_carry)}> ").strip()), max_carry))
                except Exception:
                    carry_gold = 0
            result = cmd_gba_recruit_cross_owner(self.state, city, target_city, officer, target, carry_gold=carry_gold)
            display_message(str(result.get('message', result)))
            wait_for_key()

        elif choice == 'search':
            if not available:
                display_message(t("message.no_available_officers"))
                wait_for_key()
                return
            oid = display_officer_select(available, t("select.search_officer"))
            if oid is None:
                return
            officer = self.state.get_officer(oid)
            msg = cmd_search_area(self.state, city, officer)
            display_message(msg)
            wait_for_key()

        elif choice == 'reward':
            # GBA target-side 0x2000 marker prevents repeated rewards in one month.
            targets = [
                o for o in officers
                if o.id != force.ruler_id
                and int(getattr(o, 'loyalty', 0)) < 100
                and not (int(getattr(o, 'item_flags', 0)) & 0x2000)
            ]
            if not targets:
                display_message(t("message.no_reward_targets"))
                wait_for_key()
                return
            oid = display_officer_select(targets, t("select.reward_target"))
            if oid is None:
                return
            target = self.state.get_officer(oid)
            ruler = self.state.get_officer(force.ruler_id) or officers[0]
            max_gold_each = gba_reward_max_gold_each(city, 1)
            if max_gold_each <= 0:
                display_message(t("message.gold_insufficient"))
                wait_for_key()
                return
            default_gold = min(max_gold_each, 10)
            while True:
                raw = input(f"  {t('prompt.reward_gold', max_gold=max_gold_each, default_gold=default_gold)}> ").strip()
                if raw == '':
                    gold = default_gold
                    break
                try:
                    gold = int(raw)
                except ValueError:
                    print(f"  {t('message.enter_number')}")
                    continue
                if gold == 0:
                    return
                if 1 <= gold <= max_gold_each:
                    break
                print(f"  {t('message.range_or_cancel', max=max_gold_each)}")
            msg = cmd_reward(self.state, ruler, target, gold, city=city)
            display_message(msg)
            wait_for_key()

        elif choice == 'banish':
            targets = gba_disposal_candidates(self.state, force, city)
            oid = display_officer_select(targets, t("select.dismiss_target"))
            if oid is None:
                return
            target = self.state.get_officer(oid)
            if confirm(t("confirm.dismiss_officer", officer_name=target.name)):
                msg = cmd_gba_dispose_dismiss(self.state, force, city, target)
                display_message(msg)
            wait_for_key()

    # --- Military ---
    def _military_commands(self, force: Force, city: City, officers: list):
        manufacture_items = "/".join((
            t("label.crossbow"),
            t("label.strong_crossbow"),
            t("label.auto_crossbow"),
            t("label.ram"),
            t("label.catapult"),
        ))
        manufacture_label = f"{t('menu.manufacture')} ({manufacture_items})"
        try:
            _manu_snapshot = get_manufacture_runtime_snapshot(city, officers)
        except Exception:
            _manu_snapshot = None
        if isinstance(_manu_snapshot, dict) and bool(_manu_snapshot.get('active', False)):
            manufacture_label = f"{t('menu.manufacture')} ({t('label.manufacturing')}: {_manu_snapshot.get('choice_name', '(' + t('label.none') + ')')} x{int(_manu_snapshot.get('qty', 0) or 0)})"
        elif bool(getattr(city, 'manufacture_active', False)):
            manufacture_label = f"{t('menu.manufacture')} ({t('label.manufacturing')}: {city.manufacture_choice_name} x{int(getattr(city, 'manufacture_count', 0))})"

        military_options = [
            ('conscript', f"{t('menu.conscript')} ({t('label.max_this_time')} {gba_conscript_max_amount(self.state, city)} {t('label.hundred_men')}, {t('label.gold')}:{city.gold}, {t('label.food')}:{city.food})"),
            ('train', t('menu.train')),
            ('manufacture', manufacture_label),
            ('move', t('menu.move')),
            ('transport', t('menu.transport')),
            ('secret_agent', t('menu.secret_agent')),
            ('distribute', t('menu.distribute_troops')),
            ('attack', t('menu.attack')),
        ]
        if getattr(self.state, 'battle', None) is not None:
            military_options.append(('battlefield', t('battle.title')))
        choice = display_menu(t("menu.military"), military_options)

        if choice == 'back':
            return

        if choice == 'conscript':
            oid = display_officer_select(officers, t("select.conscript_officer"))
            if oid is None:
                return
            officer = self.state.get_officer(oid)
            max_amt = gba_conscript_max_amount(self.state, city)
            try:
                hundreds = int(input(f"  {t('prompt.conscript_amount', max_amt=max_amt)}> "))
            except (ValueError, EOFError):
                return
            if hundreds < 0:
                return
            msg = cmd_conscript(self.state, city, officer, hundreds)
            display_message(msg)
            wait_for_key()

        elif choice == 'train':
            if bool(getattr(city, 'runtime58_training_pending', getattr(city, 'flags55_training_pending', False))):
                display_message(t("message.training_already_active", city_name=city.name))
                wait_for_key()
                return

            eligible = [
                o for o in officers
                if bool(getattr(o, 'is_alive', True))
                and int(getattr(o, 'city_id', -1)) == int(city.id)
                and int(getattr(o, 'force_id', -1)) == int(city.force_id)
                and not bool(getattr(o, 'has_acted', False))
                and bool(getattr(o, 'status_b03_is_idle', True))
            ]
            if not eligible:
                display_message(t("message.no_training_officers"))
                wait_for_key()
                return

            chosen = []
            remaining = list(eligible)
            while len(chosen) < 8 and remaining:
                oid = display_officer_select(remaining, t("select.actor_number", number=len(chosen) + 1))
                if oid is None:
                    break
                off = self.state.get_officer(oid)
                if off is None:
                    break
                chosen.append(off)
                remaining = [x for x in remaining if x.id != off.id]
                if len(chosen) >= 8 or not remaining:
                    break
                if not confirm(t("confirm.add_officer")):
                    break

            if not chosen:
                return

            month_options = [(str(m), f"{m} {t('label.months')}") for m in ROM_TRAINING_MONTH_OPTIONS]
            m_choice = display_menu(t("menu.train"), month_options)
            if m_choice == 'back':
                return
            months = int(m_choice)

            names = "/".join(o.name for o in chosen)
            if confirm(t("confirm.train_task", names=names, months=months)):
                msg = cmd_train(self.state, city, chosen, months)
                display_message(msg)
                wait_for_key()

        elif choice == 'manufacture':
            if bool(getattr(city, 'manufacture_active', False)):
                display_message(t("message.manufacture_already_active", city_name=city.name))
                wait_for_key()
                return

            eligible = [
                o for o in officers
                if bool(getattr(o, 'is_alive', True))
                and int(getattr(o, 'city_id', -1)) == int(city.id)
                and int(getattr(o, 'force_id', -1)) == int(city.force_id)
                and not bool(getattr(o, 'has_acted', False))
            ]
            if not eligible:
                display_message(t("message.no_manufacture_officers"))
                wait_for_key()
                return

            oid = display_officer_select(eligible, t("select.manufacture_officer"))
            if oid is None:
                return
            officer = self.state.get_officer(oid)
            manufacture_options = [
                (str(MANUFACTURE_CHOICE_XBOW), t("label.crossbow")),
                (str(MANUFACTURE_CHOICE_STRONG_XBOW), t("label.strong_crossbow")),
                (str(MANUFACTURE_CHOICE_AUTO_XBOW), t("label.auto_crossbow")),
                (str(MANUFACTURE_CHOICE_RAM), t("label.ram")),
                (str(MANUFACTURE_CHOICE_CATAPULT), t("label.catapult")),
            ]
            picked = display_menu(t("menu.manufacture"), manufacture_options)
            if picked == 'back':
                return
            m_choice = int(picked)
            qty = self._prompt_manufacture_qty(city, officer, m_choice)
            if qty is None:
                return
            cons = get_manufacture_constraints(city, m_choice, officer)
            choice_name = dict(manufacture_options).get(str(m_choice), str(cons.get('choice_name', '?')))
            months = get_manufacture_months(city, m_choice, qty)
            total_cost = int(cons.get('unit_cost', 0) or 0) * int(qty)
            if not confirm(t("confirm.manufacture_task", officer_name=officer.name, item_name=choice_name, qty=qty, cost=total_cost, months=months)):
                return
            msg = cmd_manufacture(self.state, city, officer, m_choice, qty)
            display_message(msg)
            wait_for_key()

        elif choice == 'move':
            # Show connected cities
            adj_cities = [self.state.get_city(cid) for cid in city.connected_cities]
            adj_cities = [c for c in adj_cities if c and (c.force_id == force.id or c.force_id < 0)]

            if not adj_cities:
                display_message(t("message.no_move_targets"))
                wait_for_key()
                return

            target_id = display_city_select(adj_cities, t("select.move_target_city"), self.state)
            if target_id is None:
                return
            target_city = self.state.get_city(target_id)
            eligible = [
                o for o in officers
                if bool(getattr(o, 'is_alive', True))
                and not bool(getattr(o, 'is_captured', False))
                and not bool(getattr(o, 'has_acted', False))
                and int(getattr(o, 'city_id', -1)) == int(city.id)
                and int(getattr(o, 'force_id', -1)) == int(force.id)
            ]
            moved_ids = []
            remaining = list(eligible)
            if remaining and confirm(t("confirm.move_officers")):
                while remaining:
                    oid = display_officer_select(remaining, t("select.move_officer_number", number=len(moved_ids)+1))
                    if oid is None:
                        break
                    moved_ids.append(int(oid))
                    remaining = [o for o in remaining if int(o.id) != int(oid)]
                    if not remaining or not confirm(t("confirm.add_officer")):
                        break
            payload = {}
            if confirm(t("confirm.move_payload")):
                payload = self._prompt_gba_transfer_payload(city, target_city)
            if not moved_ids and not any(int(payload.get(k, 0) or 0) > 0 for k in ('gold','food','soldiers','crossbow','strong','horse','repeat','catapult','ram')):
                display_message(t("message.no_selection"))
                wait_for_key()
                return
            msg = cmd_gba_move(self.state, city, target_city, moved_ids, payload)
            display_message(msg)
            wait_for_key()

        elif choice == 'transport':
            targets = [self.state.get_city(cid) for cid in force.cities if int(cid) != int(city.id)]
            targets = [c for c in targets if c is not None and int(getattr(c, 'force_id', -1)) == int(force.id)]
            if not targets:
                display_message(t("message.no_transport_targets"))
                wait_for_key()
                return
            oid = display_officer_select([o for o in officers if not bool(getattr(o, 'has_acted', False))], t("select.transport_officer"))
            if oid is None:
                return
            officer = self.state.get_officer(oid)
            target_id = display_city_select(targets, t("select.transport_target_city"), self.state)
            if target_id is None:
                return
            target_city = self.state.get_city(target_id)
            payload = self._prompt_gba_transfer_payload(city, target_city)
            if not any(int(payload.get(k, 0) or 0) > 0 for k in ('gold','food','soldiers','crossbow','strong','horse','repeat','catapult','ram')):
                display_message(t("message.no_transport_payload"))
                wait_for_key()
                return
            officer_name = self._battle_display_name(getattr(officer, 'name', ''))
            target_city_name = self._battle_display_name(getattr(target_city, 'name', ''), unknown_key="label.unknown_city")
            if confirm(t("confirm.transport_task", officer_name=officer_name, city_name=target_city_name)):
                msg = cmd_gba_transport(self.state, city, target_city, officer, payload)
                display_message(msg)
                wait_for_key()

        elif choice == 'secret_agent':
            eligible = [
                o for o in officers
                if bool(getattr(o, 'is_alive', True))
                and not bool(getattr(o, 'is_captured', False))
                and not bool(getattr(o, 'has_acted', False))
                and bool(getattr(o, 'status_b03_is_idle', True))
            ]
            if not eligible:
                display_message(t("message.no_secret_agent_officers"))
                wait_for_key()
                return
            areas = gba_secret_agent_available_areas(self.state, int(force.id))
            if not areas:
                display_message(t("message.no_secret_agent_areas"))
                wait_for_key()
                return
            oid = display_officer_select(eligible, t("select.secret_agent_officer"))
            if oid is None:
                return
            officer = self.state.get_officer(oid)
            area_choice = display_menu(t("select.secret_agent_area"), [(str(a), f"{a}") for a in areas])
            if area_choice == 'back':
                return
            try:
                months = int(input(f"  {t('prompt.secret_agent_months')}> " ).strip() or "3")
            except (ValueError, EOFError):
                months = 3
            msg = cmd_gba_secret_agent(self.state, city, officer, int(area_choice), months)
            display_message(msg)
            wait_for_key()

        elif choice == 'distribute':
            if len(officers) < 2:
                display_message(t("message.need_two_officers"))
                wait_for_key()
                return
            from_id = display_officer_select(officers, t("select.source_officer"))
            if from_id is None:
                return
            to_id = display_officer_select([o for o in officers if o.id != from_id], t("select.target_officer"))
            if to_id is None:
                return
            from_off = self.state.get_officer(from_id)
            to_off = self.state.get_officer(to_id)
            try:
                amt = int(input(f"  {t('prompt.distribute_amount', officer_name=from_off.name, soldiers=from_off.unit_soldiers)}> "))
            except (ValueError, EOFError):
                return
            msg = cmd_distribute_troops(self.state, from_off, to_off, amt)
            display_message(msg)
            wait_for_key()

        elif choice == 'attack':
            self._initiate_attack(force, city, officers)

        elif choice == 'battlefield':
            self._battle_command_loop()


    def _gba_battle_weather_wind_eligible(self, *, wind: bool = False) -> list[Officer]:
        """CLI-facing candidate list for GBA 天候変化 / 風向き変化."""
        out = []
        bit = 20 if wind else 19
        skill = 'skill_wind' if wind else 'skill_weather'
        high_alias = 'battle_wind_change_capable' if wind else 'battle_weather_change_capable'
        for off in self._gba_battle_runtime_officers(require_action=True):
            flags = int(getattr(off, 'gba_runtime_a_capability_flags', 0))
            if (flags & (1 << bit)) or bool(getattr(off, skill, False)) or bool(getattr(off, high_alias, False)):
                out.append(off)
        return out

    def _battle_action_label(self, action_key: str) -> str:
        return t(f"battle.action.{action_key}")

    def _show_no_active_battle(self) -> None:
        display_message(t("battle.no_active"))
        wait_for_key()

    def _show_no_battle_units(self, action_key: str, *, officers: bool = False) -> None:
        key = "battle.no_officers_action" if officers else "battle.no_units_action"
        if getattr(self.state, 'battle', None) is not None:
            self._show_battlefield()
        display_message(t(key, action=self._battle_action_label(action_key)))
        wait_for_key()

    def _display_battle_command_message(self, msg: str) -> None:
        settlement_msg = cmd_gba_battle_settle_if_decided(self.state)
        if settlement_msg:
            display_message("\n".join((str(msg), settlement_msg)) if msg else settlement_msg)
        else:
            display_message(msg)

    def _battle_unit_side_indexes(self) -> dict[int, int]:
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            return {}
        attacker_id = int(getattr(battle, 'attacker_force_id', -1))
        defender_id = int(getattr(battle, 'defender_force_id', -1))
        attacker_no = 0
        defender_no = 0
        out: dict[int, int] = {}
        for unit in list(getattr(battle, 'units', []) or []):
            if not bool(getattr(unit, 'is_alive', False)):
                continue
            uid = int(getattr(unit, 'id', -1))
            if int(getattr(unit, 'force_id', -1)) == attacker_id:
                attacker_no += 1
                out[uid] = attacker_no
            elif int(getattr(unit, 'force_id', -1)) == defender_id:
                defender_no += 1
                out[uid] = defender_no
        return out

    def _battle_unit_marker(self, unit) -> str:
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None or unit is None:
            return "-"
        indexes = self._battle_unit_side_indexes()
        idx = int(indexes.get(int(getattr(unit, 'id', -1)), 0))
        if idx <= 0:
            return "-"
        if str(get_language()).lower() == "en":
            prefix = "A" if int(getattr(unit, 'force_id', -1)) == int(getattr(battle, 'attacker_force_id', -2)) else "D"
        else:
            prefix = "攻" if int(getattr(unit, 'force_id', -1)) == int(getattr(battle, 'attacker_force_id', -2)) else "守"
        return f"{prefix}{idx}"

    def _battle_officer_xy(self, officer: Officer, unit) -> tuple[int, int]:
        for obj in (unit, officer):
            if obj is None:
                continue
            try:
                x = int(getattr(obj, 'x', getattr(obj, 'battle_runtime_x', -1)))
                y = int(getattr(obj, 'y', getattr(obj, 'battle_runtime_y', -1)))
            except Exception:
                continue
            if x >= 0 and y >= 0:
                return x, y
        return -1, -1

    def _battle_officer_troops(self, officer: Officer, unit) -> int:
        for obj, attrs in (
            (unit, ('soldiers', 'troop_count')),
            (officer, ('battle_runtime_b12', 'unit_soldiers')),
        ):
            if obj is None:
                continue
            for attr in attrs:
                try:
                    value = int(getattr(obj, attr))
                except Exception:
                    continue
                if value >= 0:
                    return value
        return 0

    def _battle_unit_can_act(self, unit) -> bool:
        return unit is None or bool(getattr(unit, 'can_act', True))

    def _battle_unit_can_move(self, unit) -> bool:
        return unit is None or bool(getattr(unit, 'can_move', True))

    def _consume_battle_unit_turn_flag(self, officer_id: int, *, action: bool = False, move: bool = False) -> None:
        unit = self._battle_unit_for_officer(int(officer_id))
        if unit is None:
            return
        if action and hasattr(unit, 'can_act'):
            unit.can_act = False
        if move and hasattr(unit, 'can_move'):
            unit.can_move = False

    def _ensure_manual_battle_round(self) -> None:
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            return
        if int(getattr(battle, 'turn_number', 0) or 0) <= 0:
            battle.turn_number = 1

    def _select_battle_officer(self, eligible: list[Officer], action_key: str) -> Optional[int]:
        if not eligible:
            print(f"  {t('select.no_officers')}")
            return None
        cell_marks: dict[tuple[int, int], str] = {}
        for i, officer in enumerate(eligible, 1):
            unit = self._battle_unit_for_officer(int(getattr(officer, 'id', -1)))
            x, y = self._battle_officer_xy(officer, unit)
            if x >= 0 and y >= 0:
                cell_marks[(x, y)] = str(i)
        self._show_battlefield(cell_marks=cell_marks)
        prompt = t("battle.select_officer", action=self._battle_action_label(action_key))
        print(f"\n  [{prompt}]")
        header = (
            f"{_rpad_display('#', 3)} {_pad_display(t('label.map_marker'), 6)} "
            f"{_pad_display(t('label.name'), 10)} "
            f"{_rpad_display(t('label.position_short'), 8)} "
            f"{_pad_display(t('label.unit_type'), 8)} "
            f"{_rpad_display(t('label.troops'), 7)} "
            f"{_rpad_display(t('label.morale_short'), 4)} "
            f"{_rpad_display(t('label.training_short'), 4)} "
            f"{_rpad_display(t('label.action_power'), 6)} "
            f"{_rpad_display(t('label.action_available'), 4)} "
            f"{_rpad_display(t('label.move_available'), 5)} "
            f"{_pad_display(t('label.status'), 10)}"
        )
        print(f"    {header}")
        print("    " + "-" * _display_width(header))
        for i, officer in enumerate(eligible, 1):
            unit = self._battle_unit_for_officer(int(getattr(officer, 'id', -1)))
            x, y = self._battle_officer_xy(officer, unit)
            xy = f"({x},{y})" if x >= 0 and y >= 0 else "-"
            print(
                f"    {_rpad_display(i, 3)} {_pad_display(self._battle_unit_marker(unit), 6)} "
                f"{_pad_display(self._battle_display_name(getattr(officer, 'name', '')), 10)} "
                f"{_rpad_display(xy, 8)} "
                f"{_pad_display(self._battle_unit_type_label(unit), 8)} "
                f"{self._battle_officer_troops(officer, unit):7d} "
                f"{int(getattr(unit, 'morale', getattr(officer, 'morale', 0)) or 0):4d} "
                f"{int(getattr(unit, 'training', getattr(officer, 'training', 0)) or 0):4d} "
                f"{self._battle_readiness_for_officer(officer, unit):6d} "
                f"{_rpad_display(t('label.yes_short') if self._battle_unit_can_act(unit) else t('label.no_short'), 4)} "
                f"{_rpad_display(t('label.yes_short') if self._battle_unit_can_move(unit) else t('label.no_short'), 5)} "
                f"{_pad_display(self._battle_unit_status_text(unit), 10)}"
            )
        print(f"    0   {t('menu.back')}")
        print()
        while True:
            try:
                choice = input(f"  {t('menu.choice_prompt')}> ").strip()
                if choice == '0':
                    return None
                idx = int(choice) - 1
                if 0 <= idx < len(eligible):
                    return int(getattr(eligible[idx], 'id'))
            except (ValueError, EOFError):
                return None
            print(f"  {t('menu.invalid_choice')}")

    def _battle_candidate_troops(self, cand: dict) -> int:
        for key in ("runtime_b12_troops", "target_troops_before", "target_troops_after", "troops"):
            try:
                value = int(cand.get(key, 0) or 0)
            except Exception:
                value = 0
            if value > 0:
                return value
        return 0

    def _battle_candidate_officer_id(self, cand: dict) -> int:
        for key in ("officer_id", "target_officer_id", "occupant_id"):
            try:
                oid = int(cand.get(key, -1))
            except Exception:
                oid = -1
            if oid >= 0:
                return oid
        return -1

    def _battle_candidate_metric(self, cand: dict) -> str:
        if "chance" in cand:
            return f"{int(cand.get('chance', 0) or 0)}%"
        if "helper_count" in cand:
            return t("battle.target_metric.helpers", count=int(cand.get("helper_count", 0) or 0))
        if "strength" in cand:
            return str(int(cand.get("strength", 0) or 0))
        return "-"

    def _battle_display_name(self, value, *, unknown_key: str = "label.unknown_officer") -> str:
        if value in ("", None, -1, "?"):
            return t(unknown_key)
        if isinstance(value, int):
            return t(unknown_key)
        if isinstance(value, str) and value.strip().isdigit():
            return t(unknown_key)
        return str(value)

    def _battle_officer_name_by_id(self, officer_id: int) -> str:
        try:
            oid = int(officer_id)
        except Exception:
            oid = -1
        if oid >= 0 and self.state is not None:
            officer = self.state.get_officer(oid)
            if officer is not None and getattr(officer, "name", ""):
                return str(getattr(officer, "name"))
        return t("label.unknown_officer")

    def _battle_candidate_display_name(self, cand: dict) -> str:
        for key in ("name", "target_name"):
            value = cand.get(key)
            if value not in ("", None, -1, "?") and not (isinstance(value, int) or (isinstance(value, str) and value.strip().isdigit())):
                return str(value)
        for key in ("officer_id", "target_officer_id", "occupant_id"):
            try:
                oid = int(cand.get(key, -1))
            except Exception:
                oid = -1
            if oid >= 0:
                return self._battle_officer_name_by_id(oid)
        return t("label.unknown_officer")

    def _battle_cell_target_display_name(self, cand: dict) -> str:
        for key in ("target_name", "name"):
            value = cand.get(key)
            if value not in ("", None, -1, "?"):
                return self._battle_display_name(value)
        for key in ("target_officer_id", "officer_id", "occupant_id"):
            try:
                oid = int(cand.get(key, -1))
            except Exception:
                oid = -1
            if oid >= 0:
                return self._battle_officer_name_by_id(oid)
        return t("label.empty")

    def _select_battle_officer_target(
        self,
        actor_id: int,
        action_key: str,
        listing_func,
        *,
        no_target_key: str = "battle.no_targets_action",
        **listing_kwargs,
    ) -> Optional[int]:
        listing = listing_func(self.state, int(actor_id), **listing_kwargs)
        candidates = [dict(v) for v in tuple(listing.get('candidates', ()) or ())]
        actor = self.state.get_officer(int(actor_id)) if self.state is not None else None
        unit = self._battle_unit_for_officer(int(actor_id))
        print()
        print("  " + t(
            "battle.action_actor",
            action=self._battle_action_label(action_key),
            name=self._battle_display_name(getattr(actor, 'name', '')),
        ))
        if not candidates:
            self._show_battlefield(highlight_unit_id=int(getattr(unit, 'id', -1)))
            display_message(t(no_target_key, action=self._battle_action_label(action_key)))
            wait_for_key()
            return None
        cell_marks = {
            (
                int(cand.get('x', -1)),
                int(cand.get('y', -1)),
            ): str(i)
            for i, cand in enumerate(candidates, 1)
        }
        self._show_battlefield(highlight_unit_id=int(getattr(unit, 'id', -1)), cell_marks=cell_marks)
        header = (
            f"{_rpad_display('#', 3)} {_pad_display(t('label.map_marker'), 6)} "
            f"{_pad_display(t('label.name'), 10)} "
            f"{_rpad_display(t('label.position_short'), 8)} "
            f"{_rpad_display(t('label.troops'), 6)} "
            f"{_rpad_display(t('battle.target_metric'), 8)}"
        )
        print(f"  [{t('battle.select_target', action=self._battle_action_label(action_key))}]")
        print(f"    {header}")
        print("    " + "-" * _display_width(header))
        for i, cand in enumerate(candidates, 1):
            xy = f"({int(cand.get('x', -1))},{int(cand.get('y', -1))})"
            name = self._battle_candidate_display_name(cand)
            target_unit = self._battle_unit_for_officer(self._battle_candidate_officer_id(cand))
            print(
                f"    {_rpad_display(i, 3)} {_pad_display(self._battle_unit_marker(target_unit), 6)} "
                f"{_pad_display(name, 10)} "
                f"{_rpad_display(xy, 8)} "
                f"{self._battle_candidate_troops(cand):6d} "
                f"{_rpad_display(self._battle_candidate_metric(cand), 8)}"
            )
        print(f"    0   {t('menu.back')}")
        while True:
            try:
                choice = input(f"  {t('menu.choice_prompt')}> ").strip()
                if choice == '0':
                    return None
                idx = int(choice) - 1
                if 0 <= idx < len(candidates):
                    return self._battle_candidate_officer_id(candidates[idx])
            except (ValueError, EOFError):
                return None
            print(f"  {t('menu.invalid_choice')}")

    def _select_battle_defection_member(self, actor_id: int, target_unit_officer_id: int) -> Optional[int]:
        listing = gba_battle_defection_member_candidates(self.state, int(actor_id), int(target_unit_officer_id))
        candidates = [dict(v) for v in tuple(listing.get('candidates', ()) or ())]
        actor = self.state.get_officer(int(actor_id)) if self.state is not None else None
        target = self.state.get_officer(int(target_unit_officer_id)) if self.state is not None else None
        target_unit = self._battle_unit_for_officer(int(target_unit_officer_id))
        print()
        print("  " + t(
            "battle.action_actor",
            action=self._battle_action_label("defection"),
            name=self._battle_display_name(getattr(actor, 'name', '')),
        ))
        self._show_battlefield(highlight_unit_id=int(getattr(target_unit, 'id', -1)))
        if not candidates:
            display_message(t("battle.no_targets_action", action=self._battle_action_label("defection")))
            wait_for_key()
            return None
        print(f"  [{t('battle.select_defection_member', target=self._battle_display_name(getattr(target, 'name', '')))}]")
        header = (
            f"{_rpad_display('#', 3)} "
            f"{_pad_display(t('label.name'), 10)} "
            f"{_rpad_display(t('label.troops'), 7)} "
            f"{_rpad_display(t('label.loyalty_short'), 6)} "
            f"{_rpad_display(t('label.chance'), 8)}"
        )
        print(f"    {header}")
        print("    " + "-" * _display_width(header))
        for i, cand in enumerate(candidates, 1):
            print(
                f"    {_rpad_display(i, 3)} "
                f"{_pad_display(self._battle_candidate_display_name(cand), 10)} "
                f"{self._battle_candidate_troops(cand):7d} "
                f"{int(cand.get('loyalty', 0) or 0):6d} "
                f"{_rpad_display(self._battle_candidate_metric(cand), 8)}"
            )
        print(f"    0   {t('menu.back')}")
        while True:
            try:
                choice = input(f"  {t('menu.choice_prompt')}> ").strip()
                if choice == '0':
                    return None
                idx = int(choice) - 1
                if 0 <= idx < len(candidates):
                    return self._battle_candidate_officer_id(candidates[idx])
            except (ValueError, EOFError):
                return None
            print(f"  {t('menu.invalid_choice')}")

    def _select_battle_cell_target(self, actor_id: int, action_key: str, listing_func) -> tuple[Optional[int], Optional[int]]:
        listing = listing_func(self.state, int(actor_id))
        candidates = [dict(v) for v in tuple(listing.get('candidates', ()) or ())]
        actor = self.state.get_officer(int(actor_id)) if self.state is not None else None
        unit = self._battle_unit_for_officer(int(actor_id))
        print()
        print("  " + t(
            "battle.action_actor",
            action=self._battle_action_label(action_key),
            name=self._battle_display_name(getattr(actor, 'name', '')),
        ))
        if not candidates:
            self._show_battlefield(highlight_unit_id=int(getattr(unit, 'id', -1)))
            display_message(t("battle.no_targets_action", action=self._battle_action_label(action_key)))
            wait_for_key()
            return None, None
        cell_marks = {
            (
                int(cand.get('x', -1)),
                int(cand.get('y', -1)),
            ): str(i)
            for i, cand in enumerate(candidates, 1)
        }
        self._show_battlefield(highlight_unit_id=int(getattr(unit, 'id', -1)), cell_marks=cell_marks)
        header = (
            f"{_rpad_display('#', 3)} {_pad_display(t('label.map_marker'), 6)} "
            f"{_rpad_display(t('label.position_short'), 8)} "
            f"{_pad_display(t('label.terrain'), 8)} "
            f"{_pad_display(t('label.target'), 10)} "
            f"{_rpad_display(t('battle.target_metric'), 8)}"
        )
        print(f"  [{t('battle.select_target', action=self._battle_action_label(action_key))}]")
        print(f"    {header}")
        print("    " + "-" * _display_width(header))
        for i, cand in enumerate(candidates, 1):
            xy = f"({int(cand.get('x', -1))},{int(cand.get('y', -1))})"
            target = self._battle_cell_target_display_name(cand)
            print(
                f"    {_rpad_display(i, 3)} {_pad_display(str(i), 6)} "
                f"{_rpad_display(xy, 8)} "
                f"{_pad_display(self._battle_terrain_label(int(cand.get('terrain_lo', 0))), 8)} "
                f"{_pad_display(target, 10)} "
                f"{_rpad_display(self._battle_candidate_metric(cand), 8)}"
            )
        print(f"    0   {t('menu.back')}")
        while True:
            try:
                choice = input(f"  {t('menu.choice_prompt')}> ").strip()
                if choice == '0':
                    return None, None
                idx = int(choice) - 1
                if 0 <= idx < len(candidates):
                    cand = candidates[idx]
                    return int(cand.get('x', -1)), int(cand.get('y', -1))
            except (ValueError, EOFError):
                return None, None
            print(f"  {t('menu.invalid_choice')}")

    def _prompt_zero_to_max_default_zero(self, label: str, max_value: int) -> int:
        try:
            prompt = t("prompt.zero_to_max", label=label, max=max_value)
            raw = input(f"  {prompt} {t('label.default')}=0> ").strip()
            return max(0, min(int(max_value), int(raw or "0")))
        except (ValueError, EOFError):
            return 0

    def _battle_terrain_label(self, terrain_lo: int) -> str:
        keys = {
            0: "terrain.blocked",
            1: "terrain.plains",
            2: "terrain.forest",
            3: "terrain.mountain",
            4: "terrain.river",
            5: "terrain.castle",
            6: "terrain.bridge",
            7: "terrain.gate",
            8: "terrain.marsh",
            9: "terrain.road",
            10: "terrain.hill",
            11: "terrain.sea",
            12: "terrain.blocked",
            13: "terrain.blocked",
            14: "terrain.blocked",
            15: "terrain.special",
        }
        return t(keys.get(int(terrain_lo), "terrain.unknown"))

    def _select_battle_move_target(self, actor_id: int) -> tuple[Optional[int], Optional[int]]:
        listing = gba_battle_move_target_candidates(self.state, int(actor_id))
        candidates = [dict(v) for v in tuple(listing.get('candidates', ()) or ())]
        unit = self._battle_unit_for_officer(int(actor_id))
        if not candidates:
            self._show_battlefield(highlight_unit_id=int(getattr(unit, 'id', -1)))
            display_message(t("battle.move.no_targets"))
            wait_for_key()
            return None, None
        cell_marks = {
            (
                int(cand.get('x', -1)),
                int(cand.get('y', -1)),
            ): str(i)
            for i, cand in enumerate(candidates, 1)
        }
        self._show_battlefield(highlight_unit_id=int(getattr(unit, 'id', -1)), cell_marks=cell_marks)
        header = (
            f"{_rpad_display('#', 3)} {_pad_display(t('label.map_marker'), 6)} "
            f"{_rpad_display(t('label.position_short'), 8)} "
            f"{_rpad_display(t('label.cost'), 6)} "
            f"{_pad_display(t('label.terrain'), 8)} "
            f"{_pad_display(t('label.target'), 10)}"
        )
        print(f"  [{t('battle.move.select_target')}]")
        print(f"    {header}")
        print("    " + "-" * _display_width(header))
        for i, cand in enumerate(candidates, 1):
            xy = f"({int(cand.get('x', -1))},{int(cand.get('y', -1))})"
            occupant = self._battle_cell_target_display_name(cand)
            print(
                f"    {_rpad_display(i, 3)} {_pad_display(str(i), 6)} "
                f"{_rpad_display(xy, 8)} "
                f"{int(cand.get('cost', 0)):6d} "
                f"{_pad_display(self._battle_terrain_label(int(cand.get('terrain_lo', 0))), 8)} "
                f"{_pad_display(occupant, 10)}"
            )
        print(f"    0   {t('menu.back')}")
        while True:
            try:
                choice = input(f"  {t('menu.choice_prompt')}> ").strip()
                if choice == '0':
                    return None, None
                idx = int(choice) - 1
                if 0 <= idx < len(candidates):
                    cand = candidates[idx]
                    return int(cand.get('x', -1)), int(cand.get('y', -1))
            except (ValueError, EOFError):
                return None, None
            print(f"  {t('menu.invalid_choice')}")

    def _handle_gba_battle_weather_change_shell(self):
        """GBA 0x080554F8 / 0x08055464 天候変化 selector/apply shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_weather_wind_eligible(wind=False)
        if not eligible:
            self._show_no_battle_units("weather_change")
            return
        oid = self._select_battle_officer(eligible, "weather_change")
        if oid is None:
            return
        weather_options = [
            ('0', t('weather.clear')),
            ('1', t('weather.cloudy')),
            ('2', t('weather.rain_clouds')),
            ('3', t('weather.rain')),
            ('4', t('weather.storm')),
        ]
        picked = display_menu(t('battle.select_weather'), weather_options)
        if picked == 'back':
            return
        msg = cmd_gba_battle_weather_change(self.state, int(oid), int(picked))
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()

    def _handle_gba_battle_wind_change_shell(self):
        """GBA 0x0805582C / 0x08055798 風向き変化 selector/apply shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_weather_wind_eligible(wind=True)
        if not eligible:
            self._show_no_battle_units("wind_change")
            return
        oid = self._select_battle_officer(eligible, "wind_change")
        if oid is None:
            return
        wind_options = [
            ('0', t('wind.up')),
            ('1', t('wind.up_right')),
            ('2', t('wind.down_right')),
            ('3', t('wind.down')),
            ('4', t('wind.down_left')),
            ('5', t('wind.up_left')),
            ('6', t('wind.none')),
        ]
        picked = display_menu(t('battle.select_wind'), wind_options)
        if picked == 'back':
            return
        msg = cmd_gba_battle_wind_change(self.state, int(oid), int(picked))
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()

    def _handle_battle_move_shell(self):
        """GBA 0x0803090C selected-unit move diagnostic/execute shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_runtime_officers(require_move=True)
        if not eligible:
            self._show_no_battle_units("move", officers=True)
            return
        oid = self._select_battle_officer(eligible, "move")
        if oid is None:
            return
        officer = self.state.get_officer(int(oid)) if self.state is not None else None
        unit = self._battle_unit_for_officer(int(oid))
        x = int(getattr(unit, 'x', getattr(officer, 'battle_runtime_x', -1)))
        y = int(getattr(unit, 'y', getattr(officer, 'battle_runtime_y', -1)))
        readiness = self._battle_readiness_for_officer(officer, unit)
        print()
        print("  " + t(
            "battle.move.selected",
            name=self._battle_display_name(getattr(officer, 'name', '')),
            x=x,
            y=y,
            action=readiness,
        ))
        self._show_battlefield(highlight_unit_id=int(getattr(unit, 'id', -1)))
        target_x, target_y = self._select_battle_move_target(int(oid))
        if target_x is None or target_y is None:
            return

        def decide_optional_attack(_prompt):
            if not confirm(t("battle.move.attack_confirm")):
                return {'confirm_result_080b0108': 0}
            target_id = self._select_battle_officer_target(
                int(oid),
                "normal_attack",
                gba_battle_local_enemy_list,
                no_target_key="battle.attack.no_local_targets",
            )
            if target_id is None:
                return {
                    'confirm_result_080b0108': 1,
                    'chooser_steps_080bcc28': ({'return_value': 1},),
                }
            return {
                'confirm_result_080b0108': 1,
                'manual_target_id': int(target_id),
            }

        msg = cmd_gba_battle_selected_move(
            self.state,
            int(oid),
            target_x,
            target_y,
            post_step_contact_decision_0803090c=decide_optional_attack,
        )
        self._consume_battle_unit_turn_flag(int(oid), move=True)
        self._display_battle_command_message(msg)
        wait_for_key()

    def _gba_battle_runtime_officers(self, *, require_action: bool = False, require_move: bool = False) -> list[Officer]:
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            return []
        out = []
        commandable_force_ids = self._commandable_battle_force_ids()
        for off in list(getattr(self.state, 'officers', []) or []):
            if commandable_force_ids and int(getattr(off, 'force_id', -1)) not in commandable_force_ids:
                continue
            unit = self._battle_unit_for_officer(int(getattr(off, 'id', -1)))
            x, y = self._battle_officer_xy(off, unit)
            troops = self._battle_officer_troops(off, unit)
            if require_action and not self._battle_unit_can_act(unit):
                continue
            if require_move and not self._battle_unit_can_move(unit):
                continue
            if 0 <= x < 20 and 0 <= y < 11 and troops > 0:
                out.append(off)
        return out

    def _gba_battle_local_attack_officers(self, *, require_action: bool = True) -> list[Officer]:
        out = []
        for off in self._gba_battle_runtime_officers(require_action=bool(require_action)):
            listing = gba_battle_local_enemy_list(self.state, int(getattr(off, 'id', -1)))
            if tuple(listing.get('candidates', ()) or ()):
                out.append(off)
        return out

    def _gba_battle_defection_officers(self, *, require_action: bool = True) -> list[Officer]:
        out = []
        for off in self._gba_battle_runtime_officers(require_action=bool(require_action)):
            listing = gba_battle_defection_targets(self.state, int(getattr(off, 'id', -1)))
            if tuple(listing.get('candidates', ()) or ()):
                out.append(off)
        return out

    def _handle_battle_contact_shell(self):
        """GBA 0x0802F754 / 0x0802F7B4 / 0x08028CF0 contact and normal-attack damage shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_local_attack_officers()
        if not eligible:
            if self._gba_battle_local_attack_officers(require_action=False):
                self._show_no_battle_units("normal_attack", officers=True)
            else:
                self._show_battlefield()
                display_message(t("battle.attack.no_local_targets"))
                wait_for_key()
            return
        oid = self._select_battle_officer(eligible, "normal_attack")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(
            int(oid),
            "normal_attack",
            gba_battle_local_enemy_list,
            no_target_key="battle.attack.no_local_targets",
        )
        if target_id is None:
            return
        msg = cmd_gba_battle_local_attack(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()

    def _handle_gba_battle_cooperative_shell(self):
        """GBA 0x08029BD5 / 0x08029880 一斉 cooperative-assault damage shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_runtime_officers(require_action=True)
        if not eligible:
            self._show_no_battle_units("cooperative_attack", officers=True)
            return
        oid = self._select_battle_officer(eligible, "cooperative_attack")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(int(oid), "cooperative_attack", gba_battle_cooperative_targets)
        if target_id is None:
            return
        msg = cmd_gba_battle_cooperative_assault(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()


    def _handle_gba_battle_assault_shell(self):
        """GBA 0x0802975D / 0x08029354 突撃 first-hit damage shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_runtime_officers(require_action=True)
        if not eligible:
            self._show_no_battle_units("assault", officers=True)
            return
        oid = self._select_battle_officer(eligible, "assault")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(int(oid), "assault", gba_battle_assault_targets)
        if target_id is None:
            return
        msg = cmd_gba_battle_direct_assault(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()



    def _handle_gba_battle_fire_arrow_shell(self):
        """GBA 0x0802A8F1 火矢 fire-bit writeback shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = [off for off in self._gba_battle_runtime_officers(require_action=True) if int(getattr(off, 'battle_runtime_b18', getattr(off, 'fire_arrow_uses_byte', 0)) or 0) > 0]
        if not eligible:
            self._show_no_battle_units("fire_arrow")
            return
        oid = self._select_battle_officer(eligible, "fire_arrow")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(int(oid), "fire_arrow", gba_battle_fire_arrow_targets)
        if target_id is None:
            return
        msg = cmd_gba_battle_fire_arrow(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()




    def _handle_gba_battle_taunt_shell(self):
        """GBA 0x08032A94 / 0x08032588 罵声 morale-branch shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = []
        for off in self._gba_battle_runtime_officers(require_action=True):
            flags = int(getattr(off, 'gba_runtime_a_capability_flags', 0))
            if (flags & (1 << 25)) or bool(getattr(off, 'skill_taunt', False)) or bool(getattr(off, 'battle_taunt_capable', False)) or bool(getattr(off, 'battle_bassei_capable', False)):
                eligible.append(off)
        if not eligible:
            self._show_no_battle_units("taunt")
            return
        oid = self._select_battle_officer(eligible, "taunt")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(int(oid), "taunt", gba_battle_taunt_targets)
        if target_id is None:
            return
        msg = cmd_gba_battle_taunt(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()



    def _handle_gba_battle_defection_shell(self):
        """GBA 0x08032238 寝返 target-unit/member shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_defection_officers()
        if not eligible:
            if self._gba_battle_defection_officers(require_action=False):
                self._show_no_battle_units("defection", officers=True)
            else:
                self._show_battlefield()
                display_message(t("battle.no_targets_action", action=self._battle_action_label("defection")))
                wait_for_key()
            return
        oid = self._select_battle_officer(eligible, "defection")
        if oid is None:
            return
        target_unit_id = self._select_battle_officer_target(int(oid), "defection", gba_battle_defection_targets)
        if target_unit_id is None:
            return
        target_member_id = self._select_battle_defection_member(int(oid), int(target_unit_id))
        if target_member_id is None:
            return
        msg = cmd_gba_battle_defection(self.state, int(oid), int(target_unit_id), int(target_member_id))
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()


    def _handle_gba_battle_false_report_shell(self):
        """GBA 0x08056BE4 / 0x08056858 虚報 misinformation shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = []
        for off in self._gba_battle_runtime_officers(require_action=True):
            flags = int(getattr(off, 'gba_runtime_a_capability_flags', 0))
            if (flags & (1 << 26)) or bool(getattr(off, 'skill_false_report', False)) or bool(getattr(off, 'battle_false_report_capable', False)) or bool(getattr(off, 'battle_kyohou_capable', False)):
                eligible.append(off)
        if not eligible:
            self._show_no_battle_units("false_report")
            return
        oid = self._select_battle_officer(eligible, "false_report")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(int(oid), "false_report", gba_battle_false_report_targets)
        if target_id is None:
            return
        msg = cmd_gba_battle_false_report(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()


    def _handle_gba_battle_friendly_fire_shell(self):
        """GBA 0x080538C0 / 0x08053610 同士討ち damage shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = []
        for off in self._gba_battle_runtime_officers(require_action=True):
            flags = int(getattr(off, 'gba_runtime_a_capability_flags', 0))
            if (flags & (1 << 18)) or bool(getattr(off, 'skill_infighting', False)) or bool(getattr(off, 'battle_friendly_fire_capable', False)) or bool(getattr(off, 'battle_doushiuchi_capable', False)):
                eligible.append(off)
        if not eligible:
            self._show_no_battle_units("friendly_fire")
            return
        oid = self._select_battle_officer(eligible, "friendly_fire")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(int(oid), "friendly_fire", gba_battle_friendly_fire_targets)
        if target_id is None:
            return
        msg = cmd_gba_battle_friendly_fire(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()




    def _handle_gba_battle_confusion_shell(self):
        """GBA 0x08053170 / 0x08053094 混乱 persistent-status shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = []
        for off in self._gba_battle_runtime_officers(require_action=True):
            flags = int(getattr(off, 'gba_runtime_a_capability_flags', 0))
            if (flags & (1 << 21)) or bool(getattr(off, 'skill_confusion', False)) or bool(getattr(off, 'battle_confusion_capable', False)) or bool(getattr(off, 'battle_konran_capable', False)):
                eligible.append(off)
        if not eligible:
            self._show_no_battle_units("confusion")
            return
        oid = self._select_battle_officer(eligible, "confusion")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(int(oid), "confusion", gba_battle_confusion_targets)
        if target_id is None:
            return
        msg = cmd_gba_battle_confusion(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()



    def _handle_gba_battle_chain_shell(self):
        """GBA 0x08055C30 / 0x08055B3C 連環 persistent-status shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = []
        for off in self._gba_battle_runtime_officers(require_action=True):
            flags = int(getattr(off, 'gba_runtime_a_capability_flags', 0))
            if (flags & (1 << 22)) or bool(getattr(off, 'skill_chain', False)) or bool(getattr(off, 'battle_chain_capable', False)) or bool(getattr(off, 'battle_renkan_capable', False)):
                eligible.append(off)
        if not eligible:
            self._show_no_battle_units("chain")
            return
        oid = self._select_battle_officer(eligible, "chain")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(int(oid), "chain", gba_battle_chain_targets)
        if target_id is None:
            return
        msg = cmd_gba_battle_chain(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()



    def _handle_gba_battle_fire_clear_shell(self):
        """GBA 0x080311A4 消火 fire-bit clear shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_runtime_officers(require_action=True)
        if not eligible:
            self._show_no_battle_units("fire_clear", officers=True)
            return
        oid = self._select_battle_officer(eligible, "fire_clear")
        if oid is None:
            return
        msg = cmd_gba_battle_fire_clear(self.state, int(oid))
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()


    def _handle_gba_battle_gate_repair_shell(self):
        """GBA 0x080323C4 門の修復 gate-state shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = []
        for off in self._gba_battle_runtime_officers(require_action=True):
            flags = int(getattr(off, 'gba_runtime_a_capability_flags', 0))
            if (flags & (1 << 24)) or bool(getattr(off, 'skill_repair', False)) or bool(getattr(off, 'battle_repair_capable', False)) or bool(getattr(off, 'battle_gate_repair_capable', False)):
                eligible.append(off)
        if not eligible:
            self._show_no_battle_units("gate_repair")
            return
        oid = self._select_battle_officer(eligible, "gate_repair")
        if oid is None:
            return
        msg = cmd_gba_battle_gate_repair(self.state, int(oid))
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()


    def _handle_gba_battle_fire_stratagem_shell(self):
        """GBA 0x08055084 火計 map-target chance/fire-bit shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = []
        for off in self._gba_battle_runtime_officers(require_action=True):
            flags = int(getattr(off, 'gba_runtime_a_capability_flags', 0))
            if (flags & (1 << 16)) or bool(getattr(off, 'skill_fire', False)) or bool(getattr(off, 'battle_fire_stratagem_capable', False)):
                eligible.append(off)
        if not eligible:
            self._show_no_battle_units("fire_stratagem")
            return
        oid = self._select_battle_officer(eligible, "fire_stratagem")
        if oid is None:
            return
        target_x, target_y = self._select_battle_cell_target(int(oid), "fire_stratagem", gba_battle_fire_stratagem_targets)
        if target_x is None or target_y is None:
            return
        msg = cmd_gba_battle_fire_stratagem(self.state, int(oid), target_x, target_y)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()


    def _handle_gba_battle_rockfall_shell(self):
        """GBA 0x08054A48 落石 map-target damage shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = []
        for off in self._gba_battle_runtime_officers(require_action=True):
            if bool(getattr(off, 'skill_rockfall', False)) or bool(getattr(off, 'battle_rockfall_capable', False)) or int(getattr(off, 'battle_rockfall_capability_mask', 0)):
                eligible.append(off)
        if not eligible:
            self._show_no_battle_units("rockfall")
            return
        oid = self._select_battle_officer(eligible, "rockfall")
        if oid is None:
            return
        target_x, target_y = self._select_battle_cell_target(int(oid), "rockfall", gba_battle_rockfall_targets)
        if target_x is None or target_y is None:
            return
        msg = cmd_gba_battle_rockfall(self.state, int(oid), target_x, target_y)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()


    def _handle_gba_battle_duel_shell(self):
        """GBA 0x0802B3B9 -> 0x0802AFBC -> 0x08046C14 一騎討ち入口。"""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_runtime_officers(require_action=True)
        if not eligible:
            self._show_no_battle_units("duel", officers=True)
            return
        oid = self._select_battle_officer(eligible, "duel")
        if oid is None:
            return
        target_id = self._select_battle_officer_target(int(oid), "duel", gba_battle_duel_targets)
        if target_id is None:
            return
        msg = cmd_gba_battle_duel(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()


    def _handle_gba_battle_ranged_shell(self, *, catapult: bool = False):
        """GBA 0x0802A539 / 0x0802B621 ranged and bombard damage shells."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        base_eligible = self._gba_battle_runtime_officers(require_action=True)
        def _unit_code(off):
            try:
                code = int(getattr(off, 'battle_runtime_unit_type_code', -1))
            except Exception:
                code = -1
            if code < 0:
                try:
                    flags = int(getattr(off, 'battle_runtime_flags1a', -1))
                    code = flags & 0x07 if flags >= 0 else -1
                except Exception:
                    code = -1
            return code
        if catapult:
            eligible = [off for off in base_eligible if _unit_code(off) == 6]
            action_key = "catapult"
        else:
            eligible = [off for off in base_eligible if _unit_code(off) in (2, 3, 4)]
            action_key = "ranged"
        if not eligible:
            self._show_no_battle_units(action_key)
            return
        oid = self._select_battle_officer(eligible, action_key)
        if oid is None:
            return
        target_id = self._select_battle_officer_target(
            int(oid),
            action_key,
            gba_battle_ranged_targets,
            catapult=bool(catapult),
        )
        if target_id is None:
            return
        if catapult:
            msg = cmd_gba_battle_catapult_bombard(self.state, int(oid), target_id)
        else:
            msg = cmd_gba_battle_ranged_attack(self.state, int(oid), target_id)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()

    def _handle_gba_battle_hazard_shell(self):
        """GBA 0x0802F690 engineering-hazard damage/wound shell."""
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        eligible = self._gba_battle_runtime_officers(require_action=True)
        if not eligible:
            self._show_no_battle_units("hazard", officers=True)
            return
        oid = self._select_battle_officer(eligible, "hazard")
        if oid is None:
            return
        msg = cmd_gba_battle_engineering_hazard(self.state, int(oid), force_trigger=False)
        self._consume_battle_unit_turn_flag(int(oid), action=True)
        self._display_battle_command_message(msg)
        wait_for_key()

    def _handle_gba_battle_end_round_shell(self):
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        self._show_battlefield()
        if not confirm(t("battle.end_round.confirm")):
            return
        msg = cmd_gba_battle_end_round(self.state, sorted(self._commandable_battle_force_ids()))
        self._display_battle_command_message(msg)
        wait_for_key()

    def _battle_retreat_force_name(self, force_id: int) -> str:
        force = self.state.get_force(int(force_id)) if self.state is not None and int(force_id) >= 0 else None
        return str(getattr(force, 'name', '') or t("label.unknown_force"))

    def _select_battle_retreat_force_id(self) -> Optional[int]:
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            return None
        self._show_battlefield()
        attacker_id = int(getattr(battle, 'attacker_force_id', -1))
        defender_id = int(getattr(battle, 'defender_force_id', -1))
        commandable = self._commandable_battle_force_ids()
        rows: list[tuple[int, str]] = []
        if attacker_id in commandable:
            rows.append((attacker_id, t("battle.attacker")))
        if defender_id in commandable:
            rows.append((defender_id, t("battle.defender")))
        if not rows:
            return None
        if len(rows) == 1:
            return int(rows[0][0])
        options = [
            (
                str(force_id),
                t("battle.retreat.side_option", side=side, force=self._battle_retreat_force_name(force_id)),
            )
            for force_id, side in rows
        ]
        choice = display_menu(t("battle.retreat.select_side"), options)
        if choice == 'back':
            return None
        return int(choice)

    def _handle_gba_battle_retreat_shell(self):
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        force_id = self._select_battle_retreat_force_id()
        if force_id is None:
            return
        force_name = self._battle_retreat_force_name(int(force_id))
        if not confirm(t("battle.retreat.confirm", force=force_name)):
            return
        msg = cmd_gba_battle_retreat(self.state, int(force_id))
        self._display_battle_command_message(msg)
        wait_for_key()

    def _battle_officer_map(self) -> dict[int, Officer]:
        return {int(o.id): o for o in list(getattr(self.state, 'officers', []) or [])} if self.state is not None else {}

    def _show_battlefield(
        self,
        *,
        highlight_unit_id: int = -1,
        cell_marks: dict[tuple[int, int], str] | None = None,
    ) -> None:
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        self._ensure_manual_battle_round()
        officer_map = self._battle_officer_map()
        display_battle_grid(battle, officer_map, highlight_unit_id=highlight_unit_id, cell_marks=cell_marks)
        display_battle_status(battle, officer_map)

    def _battle_unit_for_officer(self, officer_id: int):
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            return None
        for unit in list(getattr(battle, 'units', []) or []):
            if int(getattr(unit, 'officer_id', -1)) == int(officer_id):
                return unit
        return None

    def _battle_readiness_for_officer(self, officer: Officer | None, unit) -> int:
        for obj in (officer, unit):
            if obj is None:
                continue
            for attr in ('battle_runtime_b16', 'runtime_readiness_byte', 'readiness'):
                try:
                    value = int(getattr(obj, attr))
                except Exception:
                    continue
                return max(0, min(255, value))
        for obj in (officer, unit):
            if obj is None:
                continue
            for attr in ('movement', 'mobility'):
                try:
                    value = int(getattr(obj, attr))
                except Exception:
                    continue
                return max(0, min(255, value))
        return 6

    def _battle_unit_type_label(self, unit) -> str:
        if unit is None:
            return t("label.none")
        try:
            return self._war_unit_type_label(int(getattr(unit, "unit_type", 0)))
        except Exception:
            return t("unit.infantry")

    def _battle_side_label(self, unit) -> str:
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None or unit is None:
            return t("label.none")
        force_id = int(getattr(unit, "force_id", -1))
        if force_id == int(getattr(battle, "attacker_force_id", -2)):
            return t("battle.info.side.attacker")
        if force_id == int(getattr(battle, "defender_force_id", -2)):
            return t("battle.info.side.defender")
        return t("label.none")

    def _battle_force_name(self, force_id: int) -> str:
        force = self.state.get_force(int(force_id)) if self.state is not None else None
        return self._battle_display_name(getattr(force, "name", ""), unknown_key="label.force_fallback")

    def _battle_unit_status_text(self, unit) -> str:
        if unit is None:
            return t("battle.info.status.normal")
        labels: list[str] = []
        if bool(getattr(unit, "is_confused", False)):
            labels.append(t("battle.info.status.confused"))
        if bool(getattr(unit, "is_paralyzed", False)):
            labels.append(t("battle.info.status.chained"))
        if bool(getattr(unit, "is_stunned", False)):
            labels.append(t("battle.info.status.stunned"))
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        fire_cells = set(tuple(v) for v in tuple(getattr(battle, "fire_cells", ()) or ())) if battle is not None else set()
        if (int(getattr(unit, "x", -1)), int(getattr(unit, "y", -1))) in fire_cells:
            labels.append(t("battle.info.status.fire"))
        return " / ".join(labels) if labels else t("battle.info.status.normal")

    def _battle_unit_member_names(self, unit, commander: Officer | None = None) -> str:
        ids: list[int] = []

        def add_id(value) -> None:
            try:
                oid = int(value)
            except Exception:
                return
            if oid >= 0 and oid not in ids:
                ids.append(oid)

        add_id(getattr(unit, "officer_id", -1))
        add_id(getattr(unit, "linked_root_officer_id", -1))
        for raw in list(getattr(unit, "linked_member_officer_ids", []) or []):
            add_id(raw)
        if commander is not None:
            add_id(getattr(commander, "id", -1))
            for raw in list(getattr(commander, "linked_member_officer_ids", []) or []):
                add_id(raw)

        names: list[str] = []
        if self.state is not None:
            for oid in ids:
                officer = self.state.get_officer(oid)
                if officer is not None and getattr(officer, "name", ""):
                    names.append(self._battle_display_name(getattr(officer, "name", "")))
        if not names and commander is not None:
            names.append(self._battle_display_name(getattr(commander, "name", "")))
        return t("list.separator").join(names) if names else t("label.none")

    def _battle_info_rows(self) -> list[tuple[Officer, object]]:
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None or self.state is None:
            return []
        attacker_id = int(getattr(battle, "attacker_force_id", -1))
        defender_id = int(getattr(battle, "defender_force_id", -1))

        def sort_key(unit) -> tuple[int, int]:
            force_id = int(getattr(unit, "force_id", -1))
            side = 0 if force_id == attacker_id else 1 if force_id == defender_id else 2
            return side, int(getattr(unit, "id", 0))

        rows: list[tuple[Officer, object]] = []
        for unit in sorted(list(getattr(battle, "units", []) or []), key=sort_key):
            if not bool(getattr(unit, "is_alive", True)):
                continue
            if int(getattr(unit, "soldiers", 0) or 0) <= 0:
                continue
            officer = self.state.get_officer(int(getattr(unit, "officer_id", -1)))
            if officer is not None:
                rows.append((officer, unit))
        return rows

    def _handle_gba_battle_info_shell(self) -> None:
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        if battle is None:
            self._show_no_active_battle()
            return
        rows = self._battle_info_rows()
        if not rows:
            self._show_battlefield()
            display_message(t("battle.no_units_action", action=self._battle_action_label("info")))
            wait_for_key()
            return
        self._show_battlefield()
        header = (
            f"{_rpad_display('#', 3)} {_pad_display(t('label.map_marker'), 6)} "
            f"{_pad_display(t('label.side'), 6)} "
            f"{_pad_display(t('label.force'), 10)} "
            f"{_pad_display(t('label.name'), 10)} "
            f"{_rpad_display(t('label.position_short'), 8)} "
            f"{_pad_display(t('label.unit_type'), 8)} "
            f"{_rpad_display(t('label.troops'), 6)} "
            f"{_rpad_display(t('label.morale_short'), 4)} "
            f"{_rpad_display(t('label.training_short'), 4)} "
            f"{_pad_display(t('label.status'), 10)}"
        )
        print(f"  [{t('battle.info.select_unit')}]")
        print("    " + header)
        print("    " + "-" * _display_width(header))
        for i, (officer, unit) in enumerate(rows, 1):
            xy = f"({int(getattr(unit, 'x', -1))},{int(getattr(unit, 'y', -1))})"
            print(
                "    "
                f"{_rpad_display(i, 3)} {_pad_display(self._battle_unit_marker(unit), 6)} "
                f"{_pad_display(self._battle_side_label(unit), 6)} "
                f"{_pad_display(self._battle_force_name(int(getattr(unit, 'force_id', -1))), 10)} "
                f"{_pad_display(self._battle_display_name(getattr(officer, 'name', '')), 10)} "
                f"{_rpad_display(xy, 8)} "
                f"{_pad_display(self._battle_unit_type_label(unit), 8)} "
                f"{int(getattr(unit, 'soldiers', 0) or 0):6d} "
                f"{int(getattr(unit, 'morale', getattr(officer, 'morale', 0)) or 0):4d} "
                f"{int(getattr(unit, 'training', getattr(officer, 'training', 0)) or 0):4d} "
                f"{_pad_display(self._battle_unit_status_text(unit), 10)}"
            )
        print(f"    0   {t('menu.back')}")
        print()
        while True:
            try:
                choice = input(f"  {t('menu.choice_prompt')}> ").strip()
                if choice == '0':
                    return
                idx = int(choice) - 1
                if 0 <= idx < len(rows):
                    officer, unit = rows[idx]
                    break
            except (ValueError, EOFError):
                return
            print(f"  {t('menu.invalid_choice')}")
        title = t("battle.info.detail_title", name=self._battle_display_name(getattr(officer, 'name', '')))
        print()
        print(f"  [{title}]")
        print(f"    {t('label.force')}: {self._battle_force_name(int(getattr(unit, 'force_id', -1)))}")
        print(f"    {t('label.side')}: {self._battle_side_label(unit)}")
        print(f"    {t('label.position_short')}: ({int(getattr(unit, 'x', -1))},{int(getattr(unit, 'y', -1))})")
        print(f"    {t('label.unit_type')}: {self._battle_unit_type_label(unit)}")
        print(f"    {t('label.unit_members')}: {self._battle_unit_member_names(unit, officer)}")
        print(f"    {t('label.troops')}: {int(getattr(unit, 'soldiers', 0) or 0)} / {int(getattr(unit, 'max_soldiers', 0) or 0)}")
        print(f"    {t('label.action_power')}: {self._battle_readiness_for_officer(officer, unit)}")
        print(f"    {t('label.action_available')}: {t('label.yes_short') if self._battle_unit_can_act(unit) else t('label.no_short')}")
        print(f"    {t('label.move_available')}: {t('label.yes_short') if self._battle_unit_can_move(unit) else t('label.no_short')}")
        print(
            f"    {t('label.leadership')}: {int(getattr(officer, 'leadership', 0))}  "
            f"{t('label.martial')}: {int(getattr(officer, 'martial', 0))}  "
            f"{t('label.intelligence')}: {int(getattr(officer, 'intelligence', 0))}  "
            f"{t('label.politics')}: {int(getattr(officer, 'politics', 0))}  "
            f"{t('label.charm')}: {int(getattr(officer, 'charm', 0))}"
        )
        print(f"    {t('label.morale_short')}: {int(getattr(unit, 'morale', getattr(officer, 'morale', 0)) or 0)}")
        print(f"    {t('label.training')}: {int(getattr(unit, 'training', getattr(officer, 'training', 0)) or 0)}")
        print(f"    {t('label.status')}: {self._battle_unit_status_text(unit)}")
        wait_for_key()

    def _commandable_battle_force_ids(self) -> set[int]:
        ids = {int(fid) for fid in list(getattr(self, 'player_force_ids', []) or []) if int(fid) >= 0}
        if ids:
            return ids
        battle = getattr(self.state, 'battle', None) if self.state is not None else None
        attacker_id = int(getattr(battle, 'attacker_force_id', -1)) if battle is not None else -1
        return {attacker_id} if attacker_id >= 0 else set()

    def _settle_battle_if_decided(self) -> bool:
        msg = cmd_gba_battle_settle_if_decided(self.state)
        if not msg:
            return False
        display_message(msg)
        wait_for_key()
        return True

    def _battle_command_loop(self) -> None:
        if getattr(self.state, 'battle', None) is None:
            self._show_no_active_battle()
            return
        self._ensure_manual_battle_round()
        handlers = {
            'weather_change': self._handle_gba_battle_weather_change_shell,
            'wind_change': self._handle_gba_battle_wind_change_shell,
            'move': self._handle_battle_move_shell,
            'normal_attack': self._handle_battle_contact_shell,
            'cooperative_attack': self._handle_gba_battle_cooperative_shell,
            'assault': self._handle_gba_battle_assault_shell,
            'fire_arrow': self._handle_gba_battle_fire_arrow_shell,
            'taunt': self._handle_gba_battle_taunt_shell,
            'defection': self._handle_gba_battle_defection_shell,
            'false_report': self._handle_gba_battle_false_report_shell,
            'friendly_fire': self._handle_gba_battle_friendly_fire_shell,
            'confusion': self._handle_gba_battle_confusion_shell,
            'chain': self._handle_gba_battle_chain_shell,
            'fire_clear': self._handle_gba_battle_fire_clear_shell,
            'gate_repair': self._handle_gba_battle_gate_repair_shell,
            'fire_stratagem': self._handle_gba_battle_fire_stratagem_shell,
            'rockfall': self._handle_gba_battle_rockfall_shell,
            'duel': self._handle_gba_battle_duel_shell,
            'ranged': self._handle_gba_battle_ranged_shell,
            'catapult': lambda: self._handle_gba_battle_ranged_shell(catapult=True),
            'hazard': self._handle_gba_battle_hazard_shell,
            'info': self._handle_gba_battle_info_shell,
            'end_round': self._handle_gba_battle_end_round_shell,
            'retreat': self._handle_gba_battle_retreat_shell,
        }
        options = [('status', t('battle.show_status'))]
        options.append(('move', self._battle_action_label('move')))
        options.append(('attack_group', t('battle.group.attack')))
        options.append(('strategy_group', t('battle.group.strategy')))
        options.append(('support_group', t('battle.group.support')))
        options.append(('info', self._battle_action_label('info')))
        options.append(('end_round', t('battle.action.end_round')))
        options.append(('retreat', self._battle_action_label('retreat')))
        grouped_commands = {
            'attack_group': (
                'normal_attack',
                'cooperative_attack',
                'assault',
                'fire_arrow',
                'duel',
                'ranged',
                'catapult',
            ),
            'strategy_group': (
                'taunt',
                'defection',
                'false_report',
                'friendly_fire',
                'confusion',
                'chain',
                'fire_stratagem',
                'rockfall',
            ),
            'support_group': (
                'fire_clear',
                'gate_repair',
                'hazard',
                'weather_change',
                'wind_change',
            ),
        }
        show_battlefield = True
        while getattr(self.state, 'battle', None) is not None:
            if show_battlefield:
                self._show_battlefield()
                show_battlefield = False
            choice = display_menu(t("battle.title"), options)
            if choice == 'back':
                if confirm(t("battle.leave_unresolved.confirm")):
                    display_message(t("battle.leave_unresolved.message"))
                    wait_for_key()
                    return
                show_battlefield = True
                continue
            if choice == 'status':
                self._show_battlefield()
                wait_for_key()
                show_battlefield = False
                continue
            handler = handlers.get(choice)
            if choice in grouped_commands:
                sub_options = [
                    (key, self._battle_action_label(key))
                    for key in grouped_commands[choice]
                ]
                sub_choice = display_menu(t(f"battle.group.{choice.split('_', 1)[0]}"), sub_options)
                handler = handlers.get(sub_choice)
            if handler is not None:
                handler()
                if self._settle_battle_if_decided():
                    return
                show_battlefield = True

    def _war_unit_type_label(self, unit_type: int) -> str:
        return {
            GBA_WAR_UNIT_INFANTRY: t("unit.infantry"),
            GBA_WAR_UNIT_CAVALRY: t("unit.cavalry"),
            GBA_WAR_UNIT_XBOW: t("unit.crossbow"),
            GBA_WAR_UNIT_STRONG_XBOW: t("unit.strong_crossbow"),
            GBA_WAR_UNIT_AUTO_XBOW: t("unit.auto_crossbow"),
            GBA_WAR_UNIT_RAM: t("unit.ram"),
            GBA_WAR_UNIT_CATAPULT: t("unit.catapult"),
        }[int(unit_type)]

    def _print_sortie_candidates(self, officers: list[Officer], city: City) -> None:
        header = (
            f"{_rpad_display('#', 3)} {_pad_display(t('label.name'), 10)} "
            f"{_rpad_display(t('label.troops'), 6)} "
            f"{_rpad_display(t('label.leadership'), 4)} {_rpad_display(t('label.martial'), 4)} "
            f"{_rpad_display(t('label.intelligence'), 4)} {_rpad_display(t('label.politics'), 4)} "
            f"{_rpad_display(t('label.charm'), 4)} {_rpad_display(t('label.loyalty_short'), 4)} "
            f"{_rpad_display(t('label.morale_short'), 4)} {_rpad_display(t('label.training_short'), 4)} "
            f"{_rpad_display(t('label.infantry_short'), 4)} {_rpad_display(t('label.archers_short'), 4)} "
            f"{_rpad_display(t('label.cavalry_short'), 4)} {_rpad_display(t('label.naval_short'), 4)} "
            f"{_pad_display(t('label.default_unit'), 12)}"
        )
        print("    " + header)
        print("    " + "-" * _display_width(header))
        for i, officer in enumerate(officers, 1):
            default_type = self._war_unit_type_label(_gba_war_default_unit_type(officer, city))
            line = (
                f"{_rpad_display(i, 3)} {_pad_display(self._battle_display_name(getattr(officer, 'name', '')), 10)} "
                f"{int(officer.unit_soldiers):6d} "
                f"{int(officer.leadership):4d} {int(officer.martial):4d} "
                f"{int(officer.intelligence):4d} {int(officer.politics):4d} "
                f"{int(officer.charm):4d} {int(officer.loyalty):4d} "
                f"{int(officer.morale):4d} {int(officer.training):4d} "
                f"{int(officer.infantry):4d} {int(officer.archers):4d} "
                f"{int(officer.cavalry):4d} {int(officer.naval):4d} "
                f"{_pad_display(default_type, 12)}"
            )
            print("    " + line)

    def _war_unit_max_100(self, officer: Officer, unit_type: int, stock: dict[str, int]) -> int:
        officer_max = max(0, int(getattr(officer, 'unit_soldiers', 0)) // 100)
        if officer_max <= 0:
            return 0
        cost_one = gba_war_unit_resource_cost(int(unit_type), 1)
        limits = [officer_max]
        for key, value in dict(cost_one).items():
            value_i = int(value)
            if value_i > 0:
                limits.append(max(0, int(stock.get(key, 0))) // value_i)
        return max(0, min(limits))

    def _war_unit_type_rows(self, officer: Officer, stock: dict[str, int]) -> list[tuple[int, int]]:
        rows: list[tuple[int, int]] = []
        for unit_type in (
            GBA_WAR_UNIT_INFANTRY,
            GBA_WAR_UNIT_CAVALRY,
            GBA_WAR_UNIT_XBOW,
            GBA_WAR_UNIT_STRONG_XBOW,
            GBA_WAR_UNIT_AUTO_XBOW,
            GBA_WAR_UNIT_RAM,
            GBA_WAR_UNIT_CATAPULT,
        ):
            max_100 = self._war_unit_max_100(officer, unit_type, stock)
            if max_100 > 0:
                rows.append((unit_type, max_100))
        return rows

    def _war_unit_cost_summary(self, unit_type: int) -> str:
        per_100 = [(t('label.hundred_men'), 1)]
        equipment: list[tuple[str, int]] = []
        if int(unit_type) == GBA_WAR_UNIT_CAVALRY:
            per_100.append((t('label.horses'), 1))
        elif int(unit_type) == GBA_WAR_UNIT_XBOW:
            per_100.append((t('label.crossbow'), 1))
        elif int(unit_type) == GBA_WAR_UNIT_STRONG_XBOW:
            per_100.append((t('label.strong_crossbow'), 1))
        elif int(unit_type) == GBA_WAR_UNIT_AUTO_XBOW:
            per_100.append((t('label.auto_crossbow'), 1))
        elif int(unit_type) == GBA_WAR_UNIT_RAM:
            equipment.append((t('label.ram'), 1))
        elif int(unit_type) == GBA_WAR_UNIT_CATAPULT:
            equipment.append((t('label.catapult'), 1))

        per_100_text = t(
            'battle.unit_cost_per_100',
            cost=' '.join(f'{label}{qty}' for label, qty in per_100),
        )
        if not equipment:
            return per_100_text
        equipment_text = t(
            'battle.unit_cost_equipment',
            cost=' '.join(f'{label}{qty}' for label, qty in equipment),
        )
        return f"{per_100_text} / {equipment_text}"

    def _prompt_sortie_unit(self, officer: Officer, city: City, stock: dict[str, int]) -> Optional[dict]:
        rows = self._war_unit_type_rows(officer, stock)
        officer_name = self._battle_display_name(getattr(officer, 'name', ''))
        if not rows:
            display_message(t("battle.no_unit_stock", name=officer_name))
            wait_for_key()
            return None
        default_type = _gba_war_default_unit_type(officer, city)
        rows.sort(key=lambda row: (0 if int(row[0]) == int(default_type) else 1, int(row[0])))
        print()
        print("  " + t("battle.configure_unit", name=officer_name))
        stock_line = t(
            "battle.stock_line",
            soldiers=int(stock.get('soldiers', 0)),
            horse=int(stock.get('horse', 0)),
            crossbow=int(stock.get('crossbow', 0)),
            strong=int(stock.get('strong', 0)),
            repeat=int(stock.get('repeat', 0)),
            ram=int(stock.get('ram', 0)),
            catapult=int(stock.get('catapult', 0)),
        )
        print(f"  {stock_line}")
        options = [
            (
                str(unit_type),
                t(
                    "battle.unit_type_option",
                    unit=self._war_unit_type_label(unit_type),
                    max=max_100,
                    cost=self._war_unit_cost_summary(unit_type),
                ),
            )
            for unit_type, max_100 in rows
        ]
        picked = display_menu(t("battle.select_unit_type"), options)
        if picked == 'back':
            return None
        unit_type = int(picked)
        max_100 = self._war_unit_max_100(officer, unit_type, stock)
        if max_100 <= 0:
            display_message(t("battle.no_unit_stock", name=officer_name))
            wait_for_key()
            return None
        while True:
            try:
                raw = input(f"  {t('battle.prompt_troops_100', max=max_100)}> ").strip()
                troops_100 = int(raw or str(max_100))
                if 1 <= troops_100 <= max_100:
                    break
            except (ValueError, EOFError):
                return None
            print(f"  {t('menu.invalid_choice')}")
        return {'officer_ids': [int(officer.id)], 'unit_type': int(unit_type), 'troops_100': int(troops_100)}

    def _apply_sortie_unit_cost(self, stock: dict[str, int], unit: dict) -> None:
        cost = gba_war_unit_resource_cost(int(unit.get('unit_type', 0)), int(unit.get('troops_100', 0)))
        for key, value in dict(cost).items():
            stock[key] = max(0, int(stock.get(key, 0)) - int(value))

    def _sortie_unit_summary(self, officer: Officer, unit: dict) -> str:
        return t(
            "battle.selected_unit_summary",
            name=self._battle_display_name(getattr(officer, 'name', '')),
            unit=self._war_unit_type_label(int(unit.get('unit_type', 0))),
            troops=int(unit.get('troops_100', 0)),
        )

    def _initiate_attack(self, force: Force, city: City, officers: list):
        """Initiate a GBA 戦争 prelaunch shell and modeled battle-scene handoff."""
        enemy_cities = gba_war_target_candidates(self.state, force, city)
        if not enemy_cities:
            display_message(t("battle.no_adjacent_war_target"))
            wait_for_key()
            return

        target_id = display_city_select(enemy_cities, t("battle.select_war_target"), self.state)
        if target_id is None:
            return
        target_city = self.state.get_city(target_id)
        if target_city is None:
            return

        candidates = gba_war_candidate_officers(self.state, city, force)
        if not candidates:
            display_message(t("battle.no_attackers"))
            wait_for_key()
            return

        attackers = []
        sortie_units: list[dict] = []
        formation_stock = gba_war_available_stock(city)
        print(f"\n  {t('battle.select_attackers_header')}")
        remaining = list(candidates)
        while len(attackers) < 5 and remaining:
            if attackers:
                print(f"  {t('force.selected', names=' / '.join(self._sortie_unit_summary(o, sortie_units[i]) for i, o in enumerate(attackers)))}")
            self._print_sortie_candidates(remaining, city)
            print(f"    0. {t('battle.confirm_attackers')}")
            try:
                ch = input(f"  {t('menu.choice_prompt')}> ").strip()
                if ch == '0':
                    break
                idx = int(ch) - 1
                if 0 <= idx < len(remaining):
                    officer = remaining.pop(idx)
                    unit = self._prompt_sortie_unit(officer, city, formation_stock)
                    if unit is None:
                        remaining.insert(idx, officer)
                        continue
                    attackers.append(officer)
                    sortie_units.append(unit)
                    self._apply_sortie_unit_cost(formation_stock, unit)
            except (ValueError, EOFError):
                break

        if not attackers:
            return

        print(f"\n  [{t('battle.carried_resources')}]")

        carried_gold = self._prompt_zero_to_max_default_zero(t("battle.carry_gold"), int(city.gold))
        carried_food = self._prompt_zero_to_max_default_zero(t("battle.carry_food"), int(city.food))
        carried_catapults = self._prompt_zero_to_max_default_zero(t("battle.carry_catapults"), int(formation_stock.get('catapult', 0)))
        carried_rams = self._prompt_zero_to_max_default_zero(t("battle.carry_rams"), int(formation_stock.get('ram', 0)))

        target_city_name = self._battle_display_name(getattr(target_city, 'name', ''), unknown_key="label.unknown_city")
        if not confirm(t("battle.confirm_sortie", city_name=target_city_name, count=len(attackers))):
            return

        # 已停止旧 BattleEngine 回退路径；手动出征以 GBA launch/handoff 结果为准。
        result = gba_war_launch_apply(
            self.state,
            force,
            city,
            target_city,
            [int(o.id) for o in attackers],
            unit_rows=sortie_units,
            carried_gold=carried_gold,
            carried_food=carried_food,
            carried_catapults=carried_catapults,
            carried_rams=carried_rams,
            reinforcement=False,
        )
        display_message(format_gba_war_launch_result(result, self.state))
        wait_for_key()
        if not bool(result.get('ok', False)):
            return

        if self._handle_victory_if_any():
            return

        battle_scene = result.get('battle_scene_loop', {})
        if (
            isinstance(battle_scene, dict)
            and bool(result.get('battle_scene_main_loop_modeled', False))
            and str(battle_scene.get('resolution', ''))
        ):
            return

        if bool(result.get('battle_scene_ready', False)):
            self._battle_command_loop()
            if self._handle_victory_if_any():
                return
            return

        if self._handle_victory_if_any():
            return
        return

    # --- Diplomacy ---
    def _diplomacy_commands(self, force: Force, city: City, officers: list):
        # Find other forces
        others = [f for f in self.state.forces if f.is_alive and f.id != force.id]
        if not others:
            display_message(t("message.no_other_forces"))
            wait_for_key()
            return

        # Show war/alliance status
        at_war = [f for f in others if f.id in force.at_war_with]
        allied = [f for f in others if f.id in force.allied_with]
        captive_forces = gba_prisoner_candidate_forces(self.state, force)
        captive_count = sum(len(gba_prisoners_held_by_force(self.state, f, force)) for f in captive_forces)
        request_tribes = gba_request_available_tribes(self.state, force)
        request_target_count = sum(int(t.get('target_count', 0) or 0) for t in request_tribes)
        present_forces = gba_present_candidate_forces(self.state, force)
        present_payloads = gba_present_available_payloads(self.state, force)
        joint_snap = gba_joint_operation_snapshot(self.state, force)
        if bool(joint_snap.get('active', False)):
            joint_status = f"{joint_snap.get('partner_force_name', joint_snap.get('partner_force_id'))}->{joint_snap.get('target_city_name', joint_snap.get('target_city_id'))}"
        else:
            joint_status = t('diplomacy.none')

        choice = display_menu(t("menu.diplomacy"), [
            ('alliance', t('diplomacy.alliance')),
            ('break_alliance', t('diplomacy.break_alliance', count=len(allied))),
            ('joint', t('diplomacy.joint')),
            ('joint_cancel', t('diplomacy.joint_cancel', status=joint_status)),
            ('peace', t('diplomacy.peace', count=len(at_war))),
            ('trade', t('diplomacy.trade')),
            ('recommend', t('diplomacy.recommend')),
            ('prisoner', t('diplomacy.prisoner', count=captive_count)),
            ('request_tribe', t('diplomacy.request_tribe', tribes=len(request_tribes), cities=request_target_count)),
            ('present', t('diplomacy.present', count=len(present_payloads))),
        ])

        if choice == 'back':
            return

        if choice == 'joint_cancel':
            if not gba_force_target_descriptor_active(force):
                display_message(t('message.no_joint_plan'))
                wait_for_key()
                return
            oid = display_officer_select(officers, t('select.cancel_joint_diplomat'))
            if oid is None:
                return
            diplomat = self.state.get_officer(oid)
            msg = cmd_gba_cancel_joint_operation(self.state, force, diplomat)
            display_message(msg)
            wait_for_key()
            return

        if choice == 'request_tribe':
            if not request_tribes:
                display_message(t('message.no_tribes'))
                wait_for_key()
                return
            oid = display_officer_select(officers, t('select.request_envoy'))
            if oid is None:
                return
            diplomat = self.state.get_officer(oid)
            print(f"\n  {t('select.request_tribe')}:")
            for i, info in enumerate(request_tribes, 1):
                anchor = info.get('anchor_city_name') or info.get('anchor_city_id')
                print("    " + t(
                    "diplomacy.request_tribe_line",
                    index=i,
                    tribe_name=info.get('tribe_name'),
                    anchor=anchor,
                    target_count=info.get('target_count'),
                ))
            print(f"    0. {t('menu.back')}")
            try:
                tribe_idx = int(input(f"  {t('menu.choice_prompt')}> "))
            except (ValueError, EOFError):
                return
            if not (1 <= tribe_idx <= len(request_tribes)):
                return
            tribe_info = request_tribes[tribe_idx - 1]
            tribe_code = int(tribe_info.get('tribe_code'))
            candidate_targets = gba_request_target_cities(self.state, force, tribe_code)
            if not candidate_targets:
                display_message(t('message.no_request_targets'))
                wait_for_key()
                return
            target_city_id = display_city_select(candidate_targets, t('select.request_target_city'), self.state)
            if target_city_id is None:
                return
            target_city = self.state.get_city(target_city_id)
            if target_city is None:
                return
            msg = cmd_gba_request_tribe_invasion(self.state, force, city, diplomat, tribe_code, target_city)
            display_message(msg)
            wait_for_key()
            return

        # Select target force
        if choice == 'peace':
            if not at_war:
                display_message(t('message.no_war_forces'))
                wait_for_key()
                return
            target_list = at_war
        elif choice == 'break_alliance':
            if not allied:
                display_message(t('message.no_allied_forces'))
                wait_for_key()
                return
            target_list = allied
        elif choice == 'joint':
            target_list = others
        elif choice == 'present':
            if not present_payloads:
                display_message(t('message.no_present_items'))
                wait_for_key()
                return
            if not present_forces:
                display_message(t('message.no_present_targets'))
                wait_for_key()
                return
            target_list = present_forces
        elif choice == 'prisoner':
            if not captive_forces:
                display_message(t('message.no_prisoners_return'))
                wait_for_key()
                return
            target_list = captive_forces
        else:
            target_list = others

        print(f"\n  {t('select.target_force')}:")
        for i, f in enumerate(target_list, 1):
            t1 = force.diplomacy_tier1.get(f.id, 2)
            t2 = force.diplomacy_tier2.get(f.id, 0)
            tier_names = [
                t('diplomacy.relation.hostile'),
                t('diplomacy.relation.alert'),
                t('diplomacy.relation.neutral'),
                t('diplomacy.relation.friendly'),
                t('diplomacy.relation.close'),
            ]
            tier_name = tier_names[min(4, t1)]
            status = ''
            if f.id in force.at_war_with:
                status = f" [{t('diplomacy.status.war')}]"
            elif f.id in force.allied_with:
                status = f" [{t('diplomacy.status.alliance')}]"
            elif f.id in force.trade_partners:
                status = f" [{t('diplomacy.status.trade')}]"
            print("    " + t("diplomacy.target_force_line", index=i, name=f.name, relation=tier_name, short=t2, status=status))
        print(f"    0. {t('menu.back')}")

        try:
            idx = int(input(f"  {t('menu.choice_prompt')}> ")) - 1
            if idx < 0 or idx >= len(target_list):
                return
        except (ValueError, EOFError):
            return

        target_force = target_list[idx]

        # Select diplomat
        oid = display_officer_select(officers, t('select.diplomat'))
        if oid is None:
            return
        diplomat = self.state.get_officer(oid)

        if choice == 'alliance':
            try:
                raw_years = input(f"  {t('prompt.alliance_years')}> ").strip()
                years = 1 if raw_years == '' else int(raw_years)
            except (ValueError, EOFError):
                return
            if not (1 <= years <= 5):
                display_message(t("message.alliance_years_invalid"))
                wait_for_key()
                return
            msg = cmd_alliance(self.state, force, target_force, diplomat, years=years)
        elif choice == 'peace':
            msg = cmd_peace(self.state, force, target_force, diplomat)
        elif choice == 'break_alliance':
            msg = cmd_break_alliance(self.state, force, target_force, diplomat)
        elif choice == 'joint':
            candidate_targets = gba_joint_operation_possible_target_cities(self.state, force, target_force)
            if not candidate_targets:
                display_message(t("message.no_joint_targets"))
                wait_for_key()
                return
            target_city_id = display_city_select(candidate_targets, t("select.joint_target"), self.state)
            if target_city_id is None:
                return
            target_city = self.state.get_city(target_city_id)
            if target_city is None:
                return
            msg = cmd_gba_joint_operation(self.state, force, target_force, target_city, diplomat)
        elif choice == 'trade':
            try:
                gold = int(input(f"  {t('prompt.trade_gold', gold=city.gold)}> ") or "0")
                food = int(input(f"  {t('prompt.trade_food', food=city.food)}> ") or "0")
            except (ValueError, EOFError):
                return
            msg = cmd_trade(self.state, city, self.state.get_city(target_force.cities[0]) if target_force.cities else city, gold, food)
        elif choice == 'recommend':
            msg = cmd_gba_recommend_surrender(self.state, force, target_force, diplomat)
        elif choice == 'prisoner':
            prisoners = gba_prisoners_held_by_force(self.state, target_force, force)
            if not prisoners:
                display_message(t("message.no_held_prisoners"))
                wait_for_key()
                return
            prisoner_id = display_officer_select(prisoners, t("select.prisoner_return"))
            if prisoner_id is None:
                return
            prisoner = self.state.get_officer(prisoner_id)
            exchange_candidates = gba_prisoner_exchange_candidates(self.state, force, target_force)
            exchange_officer = None
            payment = 0
            if exchange_candidates:
                print(f"\n  {t('prisoner.exchange_header')}")
                for i, ex in enumerate(exchange_candidates, 1):
                    holder_city = self.state.get_city(ex.city_id)
                    holder = holder_city.name if holder_city else ex.city_id
                    print("    " + t("prisoner.exchange_line", index=i, name=ex.name, holder=holder))
                print(f"    0. {t('prisoner.no_exchange_ransom')}")
                try:
                    ex_idx = int(input(f"  {t('prisoner.select_exchange')}> "))
                except (ValueError, EOFError):
                    return
                if 1 <= ex_idx <= len(exchange_candidates):
                    exchange_officer = exchange_candidates[ex_idx - 1]
                elif ex_idx != 0:
                    return
            if exchange_officer is None:
                if city.gold <= 0:
                    display_message(t("message.no_ransom_gold"))
                    wait_for_key()
                    return
                try:
                    payment = int(input(f"  {t('prompt.ransom_amount', gold=city.gold)}> ") or "0")
                except (ValueError, EOFError):
                    return
                if not (1 <= payment <= city.gold):
                    display_message(t("message.invalid_ransom"))
                    wait_for_key()
                    return
            msg = cmd_gba_prisoner_return(
                self.state, force, target_force, city, diplomat, prisoner,
                exchange_officer=exchange_officer, payment=payment,
            )
        elif choice == 'present':
            payloads = gba_present_available_payloads(self.state, force)
            if not payloads:
                display_message(t('message.no_present_items'))
                wait_for_key()
                return
            print(f"\n  {t('select.present')}:")
            for i, payload in enumerate(payloads, 1):
                print("    " + t("present.line", index=i, item_name=payload.get('item_name'), holder_name=payload.get('holder_name')))
            print(f"    0. {t('menu.back')}")
            try:
                pidx = int(input(f"  {t('menu.choice_prompt')}> "))
            except (ValueError, EOFError):
                return
            if not (1 <= pidx <= len(payloads)):
                return
            payload = payloads[pidx - 1]
            msg = cmd_gba_present(
                self.state, force, target_force, city, diplomat,
                int(payload.get('item_code', -1)),
                holder_id=int(payload.get('holder_id', -1)),
            )
        else:
            return

        display_message(msg)
        wait_for_key()

    # --- Strategy ---
    def _strategy_commands(self, force: Force, city: City, officers: list):
        # Find enemy adjacent cities
        enemy_adj = []
        for cid in city.connected_cities:
            c = self.state.get_city(cid)
            if c and c.force_id >= 0 and c.force_id != force.id:
                enemy_adj.append(c)

        choice = display_menu(t("menu.strategy"), [
            ('ambush', t('strategy.ambush')),
            ('spy', t('strategy.spy')),
            ('betray', t('strategy.betray')),
            ('tiger', t('strategy.tiger')),
            ('incite', t('strategy.incite')),
            ('sabotage', t('strategy.sabotage')),
        ])

        if choice == 'back':
            return

        if not enemy_adj:
            display_message(t('message.no_adjacent_enemy_strategy'))
            wait_for_key()
            return

        target_id = display_city_select(enemy_adj, t('select.target_city'), self.state)
        if target_id is None:
            return
        target_city = self.state.get_city(target_id)

        if choice == 'ambush':
            candidates = gba_strategy_ambush_candidates(self.state, force, city, target_city)
            if not candidates:
                display_message(t('message.no_ambush_candidates'))
                wait_for_key()
                return
            oid = display_officer_select(candidates, t('select.ambush_officer'))
        else:
            oid = display_officer_select(officers, t('select.execute_officer'))
        if oid is None:
            return
        officer = self.state.get_officer(oid)

        if choice == 'ambush':
            result = cmd_gba_ambush(self.state, city, target_city, officer)
            display_message(result['message'])
        elif choice == 'spy':
            category_options = [
                (str(GBA_INTELLIGENCE_CATEGORY_DEVELOPMENT), t('label.development')),
                (str(GBA_INTELLIGENCE_CATEGORY_FLOOD), t('label.flood')),
                (str(GBA_INTELLIGENCE_CATEGORY_COMMERCE), t('label.commerce')),
                (str(GBA_INTELLIGENCE_CATEGORY_TECH), t('label.tech')),
            ]
            cat_choice = display_menu(t('select.spy_category'), category_options)
            if cat_choice == 'back':
                return
            category = int(cat_choice)
            result = cmd_spy(self.state, city, target_city, officer, category=category)
            display_message(result['message'])
        elif choice == 'betray':
            target_officers = [
                o for o in self.state.get_city_officers(target_city.id)
                if o is not None and o.force_id == target_city.force_id and o.is_alive
            ]
            if not target_officers:
                display_message(t('message.no_betray_targets'))
                wait_for_key()
                return
            target_oid = display_officer_select(target_officers, t('select.betray_target'))
            if target_oid is None:
                return
            target_officer = self.state.get_officer(target_oid)
            result = cmd_gba_betray(self.state, city, target_city, officer, target_officer)
            display_message(result['message'])
        elif choice == 'tiger':
            result = cmd_gba_tiger(self.state, city, target_city, officer)
            display_message(result['message'])
        elif choice == 'incite':
            rumor_options = [
                (str(GBA_RUMOR_CATEGORY_RULER_OR_OFFICER), f"{t('label.ruler')}/{t('label.officers')}"),
                (str(GBA_RUMOR_CATEGORY_CITY), t('info.city')),
            ]
            rumor_choice = display_menu(t('select.rumor_target'), rumor_options)
            if rumor_choice == 'back':
                return
            result = cmd_gba_rumor(self.state, city, target_city, officer, int(rumor_choice))
            display_message(result['message'])
        elif choice == 'sabotage':
            result = cmd_gba_arson(self.state, city, target_city, officer)
            display_message(result['message'])

        wait_for_key()

    # --- Info ---
    def _info_screen(self, force: Force):
        """GBA 情報 viewing screen."""
        choice = display_menu(t("info.menu"), [
            ('officers', t('info.officers')),
            ('land', t('info.land')),
            ('city', t('info.city')),
            ('event', t('info.event')),
            ('report', t('info.report')),
        ])

        if choice == 'back':
            return

        if choice == 'officers':
            clear_screen()
            entries = gba_info_officer_dossier_entries(self.state, force, sort_key='total', descending=True)
            print_header(t('info.officer_header'))
            header = (
                f"{_pad_display(t('label.name'), 10)} {_rpad_display(t('label.leadership'), 4)} {_rpad_display(t('label.martial'), 4)} "
                f"{_rpad_display(t('label.intelligence'), 4)} {_rpad_display(t('label.politics'), 4)} {_rpad_display(t('label.charm'), 4)} "
                f"{_rpad_display(t('label.troops'), 6)} {_rpad_display(t('label.officer_loyalty'), 4)}"
            )
            print(f"  {header}")
            print("  " + "-" * _display_width(header))
            for e in entries:
                basic = e.get('subpages', {}).get('basic', {}) if isinstance(e.get('subpages', {}), dict) else {}
                battle = e.get('subpages', {}).get('battle', {}) if isinstance(e.get('subpages', {}), dict) else {}
                status = e.get('subpages', {}).get('status', {}) if isinstance(e.get('subpages', {}), dict) else {}
                loyalty = int(status.get('忠诚', status.get('忠誠', 0)) or 0)
                loyalty_str = t('label.ruler') if int(e.get('officer_id', -1)) == force.ruler_id else f'{loyalty:4d}'
                print(f"  {_pad_display(str(e.get('name','')), 10)} {int(basic.get('統率',0)):4d} {int(basic.get('武力',0)):4d} "
                      f"{int(basic.get('知力',0)):4d} {int(basic.get('政治',0)):4d} {int(basic.get('魅力',0)):4d} "
                      f"{int(battle.get('兵士',0)):>6d} {loyalty_str}")
            wait_for_key()

        elif choice == 'land':
            clear_screen()
            print_header(t('info.land_header'))
            land_surface = gba_info_land_viewer_state_machine(self.state, force, sort_key='id')
            entries = land_surface.get('entries', ()) or ()
            for e in entries:
                names = [str(name) for name in tuple(e.get('officer_names', ()) or ())]
                prefix = f"  {_pad_display(e['city_name'], 8)} {t('label.officers')}:{int(e['officer_count'])}: "
                continuation = " " * _display_width(prefix)
                for line in _wrap_display_items(names, prefix=prefix, continuation_prefix=continuation, width=76):
                    print(line)
            wait_for_key()

        elif choice == 'city':
            cities = [c for c in self.state.cities if c is not None]
            city_id = display_city_select(cities, t('select.city'), self.state)
            if city_id is None:
                return
            city = self.state.get_city(city_id)
            if city is None:
                return
            clear_screen()
            display_city_info(city, self.state.get_city_officers(city.id), self.state.get_force(city.force_id).name if self.state.get_force(city.force_id) else '')
            wait_for_key()

        elif choice == 'event':
            clear_screen()
            print_header(t('info.event_header'))
            result = cmd_gba_info_event_overlay(self.state, force)
            entries = result.get('entries', ()) or ()
            if not entries:
                print(f"  {t('message.no_visible_events')}")
            else:
                for e in entries:
                    print(f"  {e.get('city_name')}: {t('message.event_record')}")
            wait_for_key()

        elif choice == 'report':
            clear_screen()
            print_header(t('info.report_header'))
            result = cmd_gba_info_report(self.state, force)
            entries = result.get('entries', ()) or ()
            if not entries:
                print(f"  {t('message.no_visible_reports')}")
            else:
                for e in entries:
                    print(
                        f"  {e.get('city_name'):8s} {t('label.owner')}:{e.get('owner_force_name')}"
                    )
            wait_for_key()

        elif choice == 'manufacture_audit':
            clear_screen()
            print_header(t('info.manufacture_audit'))
            audit = audit_gba_manufacture_runtime_state(self.state)
            health = build_gba_manufacture_runtime_health_summary(self.state)
            print('  ' + translate_output(describe_gba_manufacture_runtime_health_summary(health)))
            for line in build_gba_manufacture_runtime_audit_report_lines(audit):
                print('  ' + translate_output(line))
            wait_for_key()

        elif choice == 'manufacture_repair':
            clear_screen()
            print_header(t('info.manufacture_repair'))
            repair = repair_gba_manufacture_runtime_state(self.state)
            print('  ' + translate_output(describe_gba_manufacture_runtime_repair(repair)))
            wait_for_key()

    # ================================================================
    # COM AI Turn
    # ================================================================

    def _com_turn(self, force: Force):
        """Process a COM force turn through the reconstructed command surface."""
        try:
            from ..data.strategic_ai import execute_strategic_com_turn
        except Exception:
            from strategic_ai import execute_strategic_com_turn  # type: ignore
        history = execute_strategic_com_turn(
            self.state,
            force,
            rng,
            allow_war=True,
            auto_diplomacy_input_provider=self.auto_diplomacy_input_provider,
        )
        try:
            self.state.gba_last_strategic_com_history = history
        except Exception:
            pass
        return history

    # ================================================================
    # End of Turn Processing
    # ================================================================

    def _end_of_turn(self):
        """Process end-of-turn events using ROM-traced TurnManager.

        ROM flow per turn:
          1. CE:TAIKI_KAIFUKU - Standby recovery (morale +5 per turn)
          2. D0:EVERYTURN - Annual economy (CE:853E, month 1 only) + aging/death
          3. D0:EVERYTURN2 - Random events (D0:52B4) + loyalty/desertion

        Economy is ANNUAL (CE:853E), NOT per-turn. No seasonal income modifiers
        exist in ROM - all income comes from the once-per-year CE:853E processing.
        """
        # Phase 1: CE:TAIKI_KAIFUKU - officer morale recovery (+5/turn)
        self.turn_manager.standby_recovery()

        # GBA captive overlay (`city +0x08`) has no automatic escape here.
        # Captives remain in the holder city until 外交「捕虏」returns/exchanges
        # them or another traced apply path mutates the overlay.

        self.turn_manager._reset_monthly_command_state()

        # Phase 2: D0:EVERYTURN - annual economy + aging/death
        # (internally checks month==1 for annual processing)
        self.turn_manager.everyturn()

        # Phase 3: D0:EVERYTURN2 - random events + loyalty
        self.turn_manager.everyturn2()
        # ROM D0:52B4: ALL 6 events are negative stat decay (no positive events).
        # Good omen / trade boom were non-ROM additions; removed for accuracy.

    def _check_victory(self) -> Optional[int]:
        """Check if any force has won (controls all cities)."""
        alive_forces = [f for f in self.state.forces if f.is_alive]
        if len(alive_forces) == 1:
            return alive_forces[0].id
        return None

    def _handle_victory_if_any(self) -> bool:
        """Stop the playable loop as soon as a unified state is visible."""
        if not self.running:
            return True
        winner = self._check_victory()
        if winner is None:
            return False
        self._victory_screen(winner)
        self.running = False
        return True

    def _victory_screen(self, force_id: int):
        """Display victory screen."""
        force = self.state.get_force(force_id)
        clear_screen()
        print()
        print("  " + "=" * 50)
        print("  " + t("victory.title").center(50))
        print("  " + "=" * 50)
        print()
        if force:
            ruler = self.state.get_officer(force.ruler_id)
            print(f"  {t('victory.force_unified', force_name=force.name)}")
            if ruler:
                print(f"  {t('victory.ruler', ruler_name=ruler.name)}")
        print(f"\n  {date_label(self.state.current_year, self.state.current_month)}")
        print(f"  {t('victory.turns', turns=self.state.current_turn)}")
        print()

        if force_id in self.player_force_ids:
            print(f"  {t('victory.congrats')}")
        else:
            print(f"  {t('victory.game_over')}")
        print()


# ---------------------------------------------------------------------------
# Round 44 live method patches for GBA 製造 CLI surfaces
# ---------------------------------------------------------------------------
def _round40_prompt_manufacture_qty(self, city: City, officer: Officer, choice: int) -> Optional[int]:
    preview0 = get_manufacture_submit_preview(city, officer, choice, None)
    if not bool(preview0.get('available', False)):
        return None
    choice_name = str(preview0.get('choice_name', '?'))
    if bool(preview0.get('is_fixed_qty', False)):
        months = int(preview0.get('submit_months', preview0.get('months', 0)) or 0)
        total_cost = int(preview0.get('submit_total_gold_cost', preview0.get('total_gold_cost', 0)) or 0)
        print(f"  {t('manufacture.fixed_qty', item=choice_name, cost=total_cost, months=months)}")
        return 1
    max_qty = int(preview0.get('max_qty', 0) or 0)
    if max_qty <= 0:
        return None
    default_qty = int(preview0.get('submit_qty', preview0.get('default_qty', 0)) or 0)
    unit_cost = int(preview0.get('unit_cost', 0) or 0)
    cap = int(preview0.get('capacity_per_month', 0) or 0)
    room = int(preview0.get('stock_room', 0) or 0)
    default_preview = get_manufacture_submit_preview(city, officer, choice, default_qty)
    print(f"  {t('manufacture.capacity_line', item=choice_name, capacity=cap, cost=unit_cost, room=room, max=max_qty)}")
    if default_qty > 0:
        print(f"  {t('manufacture.default_cost_line', qty=default_qty, months=int(default_preview.get('submit_months', 0) or 0), cost=int(default_preview.get('submit_total_gold_cost', 0) or 0))}")
    while True:
        raw = input(f"  {t('prompt.range_default_cancel', label=t('label.quantity'), max=max_qty, default=default_qty)}> " ).strip()
        if raw == '':
            return default_qty if default_qty > 0 else None
        try:
            qty = int(raw)
        except ValueError:
            print(f"  {t('message.enter_number')}")
            continue
        if qty == 0:
            return None
        preview = get_manufacture_submit_preview(city, officer, choice, qty)
        if bool(preview.get('ok', False)):
            print(f"  {t('manufacture.preview_line', item=choice_name, qty=qty, months=int(preview.get('submit_months', 0) or 0), cost=int(preview.get('submit_total_gold_cost', 0) or 0))}")
            return qty
        print(str(preview.get('reason') or t('message.range_or_cancel', max=max_qty)))


SangokushiGame._prompt_manufacture_qty = _round40_prompt_manufacture_qty

# Static diagnostic label for manufacture snapshot warnings:
# 检测到重复 manufacture task
