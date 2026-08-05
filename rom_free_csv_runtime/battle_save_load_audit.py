"""Audit save/load preservation of unresolved tactical battles."""

from __future__ import annotations

import os
from pathlib import Path

import assets
import run_game as runner


ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(ROOT / assets.GBA_CSV_ASSET_DIR_NAME)

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from battle_gameplay_audit import _new_fixture, _place_unit  # noqa: E402
from war_flow_ui_audit import _assert_clean, _capture_with_inputs, _contains_battle_grid, _contains_battlefield_title  # noqa: E402
from rotk_game.data.localization import apply_language_to_state, set_language, t  # noqa: E402
from rotk_game.game.game_loop import SangokushiGame  # noqa: E402
from rotk_game.game.save_load import SAVE_DIR, load_game, save_game  # noqa: E402


AUDIT_SAVE_SLOT = 987654


def _audit_save_load_unresolved_battle(language: str) -> None:
    fx = _new_fixture(attacker_count=3, troops_100=90, launch_unit_type=0, source_soldiers_100=500, target_defender_soldiers=100)
    set_language(language)
    apply_language_to_state(fx.state, language)
    attacker_force_id = int(fx.battle.attacker_force_id)
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))

    path = SAVE_DIR / f"save_{AUDIT_SAVE_SLOT}.json"
    if path.exists():
        raise AssertionError(f"audit save slot already exists: {path}")
    try:
        save_game(fx.state, [attacker_force_id], AUDIT_SAVE_SLOT)
        loaded = load_game(AUDIT_SAVE_SLOT)
    finally:
        if path.exists():
            path.unlink()
    if loaded is None:
        raise AssertionError(f"{language}/save_load_unresolved_battle: load_game returned None")
    loaded_state, player_force_ids = loaded
    if getattr(loaded_state, "battle", None) is None:
        raise AssertionError(f"{language}/save_load_unresolved_battle: active battle was not restored")
    if [int(v) for v in player_force_ids] != [attacker_force_id]:
        raise AssertionError(f"{language}/save_load_unresolved_battle: player force ids were not restored")

    loaded_game = SangokushiGame()
    loaded_game.state = loaded_state
    loaded_game.player_force_ids = [attacker_force_id]
    loaded_force = loaded_state.get_force(attacker_force_id)
    loaded_city = loaded_state.get_city(22)
    if loaded_force is None or loaded_city is None:
        raise AssertionError(f"{language}/save_load_unresolved_battle: source force/city missing after load")
    officers = loaded_state.get_city_officers(int(loaded_city.id))
    resume_output = _capture_with_inputs(
        lambda: loaded_game._military_commands(loaded_force, loaded_city, officers),
        ["9", "1", "", "0", "y", ""],
    )
    _assert_clean(language, "save_load_resume_battlefield", resume_output)
    if getattr(loaded_state, "battle", None) is None:
        raise AssertionError(f"{language}/save_load_resume_battlefield: unresolved battle was cleared\n{resume_output}")
    if not (_contains_battlefield_title(resume_output) or _contains_battle_grid(resume_output)):
        raise AssertionError(f"{language}/save_load_resume_battlefield: battlefield was not shown\n{resume_output}")

    battle = loaded_state.battle
    attacker_unit = next(
        (
            unit for unit in list(getattr(battle, "units", []) or [])
            if int(getattr(unit, "force_id", -1)) == attacker_force_id and bool(getattr(unit, "is_alive", True))
        ),
        None,
    )
    defender_unit = next(
        (
            unit for unit in list(getattr(battle, "units", []) or [])
            if int(getattr(unit, "force_id", -1)) != attacker_force_id and bool(getattr(unit, "is_alive", True))
        ),
        None,
    )
    if attacker_unit is None or defender_unit is None:
        raise AssertionError(f"{language}/save_load_manual_attack: restored battle units missing")
    before_defender_troops = int(getattr(defender_unit, "soldiers", 0) or 0)
    attack_output = _capture_with_inputs(lambda: loaded_game._handle_battle_contact_shell(), ["1", "1", ""])
    _assert_clean(language, "save_load_manual_attack", attack_output)
    if t("battle.scene.actions_header") in attack_output:
        raise AssertionError(f"{language}/save_load_manual_attack: direct manual attack used auto battle log header\n{attack_output}")
    after_defender_troops = int(getattr(defender_unit, "soldiers", 0) or 0)
    if after_defender_troops >= before_defender_troops:
        raise AssertionError(
            f"{language}/save_load_manual_attack: restored battle did not accept manual attack "
            f"{before_defender_troops}->{after_defender_troops}\n{attack_output}"
        )

    defender_seen = False
    for unit in list(getattr(battle, "units", []) or []):
        officer = loaded_state.get_officer(int(getattr(unit, "officer_id", -1)))
        if int(getattr(unit, "force_id", -1)) == attacker_force_id:
            _place_unit(loaded_state, officer, unit, int(unit.x), int(unit.y), troops=9000, unit_type=0)
        else:
            troops = 0 if defender_seen else 1
            defender_seen = True
            _place_unit(loaded_state, officer, unit, int(unit.x), int(unit.y), troops=troops, unit_type=1)
        unit.can_act = True
        unit.can_move = True

    def manual_decisive_attack() -> None:
        loaded_game._handle_battle_contact_shell()
        loaded_game._settle_battle_if_decided()

    resolve_output = _capture_with_inputs(manual_decisive_attack, ["1", "1", "", ""])
    _assert_clean(language, "save_load_resolve_battle", resolve_output)
    target_city = loaded_state.get_city(target_city_id)
    if loaded_state.battle is not None:
        raise AssertionError(f"{language}/save_load_resolve_battle: active battle was not cleared\n{resolve_output}")
    if target_city is None or int(target_city.force_id) != attacker_force_id:
        raise AssertionError(f"{language}/save_load_resolve_battle: target city control was not transferred\n{resolve_output}")
    print(f"{language} save_load_unresolved_battle OK")


def main() -> int:
    for language in ("chs", "cht", "ja", "en"):
        _audit_save_load_unresolved_battle(language)
    print("battle save/load audit OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
