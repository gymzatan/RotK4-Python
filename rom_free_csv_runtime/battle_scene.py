"""One map battle seen from the strategic game: ``0x0807F1A4`` and ``0x0807F038``.

The war stands in the memory: the city work ``0x0200F3EC``, the battle work ``0x0200F450`` and the tables of the officers, cities and
forces.  ``open_battle`` gives them the names of the battle, the battle runs, and ``0x0808DB50`` reads what it leaves.
"""
from __future__ import annotations

from ..game import commands
from . import battle_init, battle_loop, battle_records
from .rom_rng import rng
from .structures import BattleState, GameState

NONE = 0xFFFF


def open_battle(state: GameState) -> BattleState:
    """The map battle for the city ``0x0200F450+7`` begins: ``0x0804D1D4`` before it calls ``0x0804AA38``."""
    battle = state.battle = BattleState(state)
    state.gba_battle_scene_mode_0201ce70 = 1  # 0x0804D1AA
    # 0x08022290: nobody has looked at this battle yet, no chief on either side and no side whose food ends
    state.write(0x0200EFB0, bytes(12) + b'\xff' * 4 + bytes(4) + b'\xff' * 2)
    battle.direction_priority_atlas = commands.gba_battle_direction_priority_atlas()  # 0x08023C08
    battle.ai_best_score_0200efc8, battle.ai_word_0200effa = 0, NONE
    battle.ai_word_0200effc, battle.ai_byte_0200effe = 0, 0
    battle.selected_unit_overlay_latch_0200fb0c = battle.selected_unit_overlay_latch_0200fb0e = 0  # 0x0803C4F4
    # 0x020221FC only draws the unit pictures.
    battle_init.pictures(state)[:] = bytes(0x280)
    battle_init.show_map(state, 1)  # 0x0804AA38
    return battle


def close_battle(state: GameState) -> None:
    """The battle is over; ``0x0808DB50`` finds what it left in the memory."""
    state.battle = None
    state.gba_battle_scene_mode_0201ce70 = 0  # 0x0806E390 draws the map again


def battle_scene_0804d1d4(state: GameState) -> None:
    """``0x0804D1D4``: the whole battle, from the opening to the sentence of the result."""
    from . import battle_opening
    if not state.runtime_flags_02013500 & 0x20:
        city = battle_records.city_0200f457(state)
        battle_records.city_work(state)[0x0D] = 0
        if commands._gba_city_blocked_080aa790(state, city):  # 0x0804AB58, here already because the units are read from it
            commands._gba_restore_city_work_080414ec(state, city)
    with rng.follow(state):
        open_battle(state)
        try:
            battle_opening.enter_0804aa38(state)
            battle_loop.gba_battle_scene_outer_dispatch_0804d1d4(state)
        finally:
            close_battle(state)


def battle_0807f1a4(state: GameState, word: int) -> None:
    """``0x0807F1A4``: fight on the map, then settle; the word names the phase in ``*0x020106A4``. ``0x7000`` is ``0x0807F0A4``."""
    if word != 0x7000:
        commands._gba_ui_flag_0806dc00(state)
    state.gba_word_020106a4 = word
    battle_scene_0804d1d4(state)
    state.gba_word_020106a4 = 0x4000
    if not state.runtime_flags_02013500 & 4:
        commands._gba_after_battle_0808db50(state)


def battle_month_0807f038(state: GameState, city: int) -> None:
    """``0x0807F038``: at a month end the undecided battle for a city goes on; flag bit 5 resumes a save made inside it."""
    if not state.runtime_flags_02013500 & 0x20:
        commands._gba_ui_flag_0806dc00(state)
        text = commands._gba_ruler_text(0x080EDED4) % commands._gba_city_name_shift_jis_080aa960(city)
        commands._gba_keep_lines(state, (text.replace('\x1bC7', ''),))
        commands._gba_result_delay_0807f768(state, 2)
        commands._gba_battle_put_0200f450(state, 7, bytes((city,)))
    battle_0807f1a4(state, 0x7000)
