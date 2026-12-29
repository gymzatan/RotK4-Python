"""The menu 機能 ``0x080760F8``: save, load, wait, watched wars and the end; also the load of the title and ``0x08018F74``."""

from __future__ import annotations

from ..data import rom_tables
from ..data.rom_text import form_text, join_texts, name_text, panel_text, typed_text
from ..data.structures import EWRAM
from . import commands as c, expansion_editing
from .commands import GameState

NONE = 0xFFFF
_KEY_START = 8


def _text(address: int, *words: object) -> str:
    text = c._gba_visit_text(address)
    return text % words if words else text


def _force(state: GameState) -> int:
    return state.gba_strategic_com_current_force_byte_0201069c


def _say_080b156c(state: GameState, text: str) -> None:
    c._gba_month_show_080b1540(state, text, 0xFFFF)


def _rebuilds(state: GameState) -> None:
    c._gba_rebuild_force_summary_08061b4c(state)
    c.gba_selector_refresh_080c1648(state)


# ---- the cartridge ---------------------------------------------------------------------------------------------------
def _saved_card() -> str:
    """The card of the game on the cartridge.  Its 16 bytes hold a name and not whose it is: the rest of the saved game tells it.

    With a wrong checksum, or when it says somebody else, nobody can tell, and the name is shown as it was written.
    """
    cartridge = c._cartridge_module()
    summary = bytes(cartridge.summary_08000840())
    written = summary[7:].split(b'\x00', 1)[0]
    name = written.decode('cp932', errors=c.GBA_TEXT_ERRORS)
    if not summary[3] & 0x80:  # in a battle the place stands there
        ruler = cartridge.saved_ruler()
        name = name_text('officer', ruler[0], name, ruler[2]) if ruler is not None and ruler[1] == written else typed_text(name)
    return card_08075c5c(summary, name)


def card_08075c5c(summary: bytes, name: str) -> str:
    """``0x08075C5C`` draws the 16 bytes of ``0x08000840``; on the map ``0x0807584C`` draws the same."""
    kind = (0x080EAD34 if summary[3] & 0x40 else 0x080EAD3C) if summary[3] & 0x80 else 0x080EAD44
    return panel_text('saved_game', join_texts('\n', (
        _text(0x080EAD18),
        _text(0x080EACBC, _text(rom_tables.u32(0x081F6E10 + 4 * summary[5]))),
        _text(0x080EAD28, int.from_bytes(summary[:2], 'little'), summary[2]),
        form_text('%s  %s') % (_text(kind), name),
        '%s  %s' % (_text(0x080EAD4C), _text(0x080EACAC if summary[6] else 0x080EACB4)),
    )))


def save_08075dd8(state: GameState) -> int:
    """``0x08075DD8`` writes the game on the cartridge."""
    cartridge = c._cartridge_module()
    if cartridge.has_main_08000660():
        c._gba_keep_lines(state, (_saved_card(),))
        question = _text(0x080EAD9C, _text(0x081E1A64))
    else:
        question = _text(0x080EAD8C, _text(0x081E1AF8), _text(0x081E1A64))
    if not c._gba_player_agrees_080b00d8(question, 0x08075E44):
        return 0
    failed = cartridge.collect_08075214(state)  # the ROM does not look at the result of 0x080009B4
    done = _text(0x080EABBC)
    c._gba_keep_lines(state, (panel_text('cartridge_error', typed_text(str(failed))) if failed else done,))
    c._gba_show_080b1540(state, done, 0xFF, 3)
    return 0


def read_080757ec(state: GameState) -> int:
    """``0x080757EC`` reads the saved game into the work buffer; flag bit 2 then stands for a load that ``0x0807F4BA`` finishes."""
    if c._cartridge_module().read_main_0800085c(state) != 0:
        _say_080b156c(state, _text(0x080EAC7C))
        return 0
    state.runtime_flags_02013500 |= 4
    return 1


def load_08075f0c(state: GameState) -> int:
    """``0x08075F0C`` shows the saved game and reads it after a yes."""
    c._gba_keep_lines(state, (_saved_card(),))
    question = _text(0x080EADD4, _text(0x081E1AF8), _text(0x081E1A64))
    # 0x08075F7A and 0x08075F90 ask the same in two places of the screen.
    if not c._gba_player_agrees_080b00d8(question, 0x08075F0C) or not read_080757ec(state):
        return 0
    state.gba_battle_scene_mode_0201ce70 = 0
    return 1


def load_080760b4(state: GameState) -> int:
    """``0x080760B4``: 1 when a saved game waits in the work buffer."""
    if not c._cartridge_module().has_main_08000660():
        _say_080b156c(state, _text(0x080EAE00))
        return 0
    return load_08075f0c(state)


def title_rows_08089d98() -> tuple[str, ...]:
    """The three rows of the title ``0x08089D98``: a new game, the saved game, registering an officer."""
    return tuple(_text(rom_tables.u32(0x081F7FA8 + 4 * row)).strip() for row in range(3))


def title_load_08089cbe(state: GameState) -> int:
    """``0x08089CBE``, row 1 of the title: 1 when the main loop goes on with the saved game."""
    if not c._cartridge_module().has_main_08000660():
        _say_080b156c(state, _text(0x080F053C))
        return 0
    return load_08075f0c(state)


# ---- the settings ----------------------------------------------------------------------------------------------------
def wait_08074de4(state: GameState) -> int:
    """``0x08074DE4`` asks for the wait of the messages, the byte ``0x02013504`` that ``0x0807F768`` multiplies with."""
    question = _text(0x080EAA58, state.memory[0x02013504 - EWRAM]).replace('\x1bC2', '').replace('\x1bC0', '')
    value = c._gba_player_amount_080b1064(question, 1, 5, 0x08074E06)
    if value != NONE:
        state.memory[0x02013504 - EWRAM] = value & 0xFF
    return 0


def _city_at_war_08074e48(state: GameState) -> bool:
    return any(c._gba_city_blocked_080aa790(state, city) != 0 for city in range(43))


def _setting_08074d88(row: int, value: str) -> str:
    """``0x08074D88``: what a setting is now, and whether to change it."""
    return _text(0x080EAA38, _text(rom_tables.u32(0x081F7638)), _text(rom_tables.u32(0x081F7620 + 4 * row)), value, _text(rom_tables.u32(0x081F763C)))


def war_08074e90(state: GameState) -> int:
    """``0x08074E90`` turns flag bit 3: the wars between computers are fought on the map (``0x0801903C``)."""
    watched = state.runtime_flags_02013500 & 8
    if watched and _city_at_war_08074e48(state):
        c._gba_month_show_080b1540(state, _text(0x080EAA88), 0x15)
        return 0
    if c._gba_player_agrees_080b00d8(_setting_08074d88(3, _text(0x080EAAB4 if watched else 0x080EAAC0)), 0x08074EF6):
        state.runtime_flags_02013500 ^= 8
    return 0


# ---- the end ---------------------------------------------------------------------------------------------------------
def _leaves_08074f90(state: GameState, force: int) -> None:
    """``0x08074F90``: the force belongs to the computer; its cities lose the marks of delegation."""
    c._gba_write_human_byte_0201351d(state, force, 0)
    for city in c._gba_cities_of(state, _force(state)):
        c._gba_clear_city_flags56_080aa5a4(state, city, 0x0800)
        c._gba_clear_city_flags58_080aa684(state, city, 0xC000)
    _rebuilds(state)


def end_08075010(state: GameState) -> int:
    """``0x08075010``: the ruler's player leaves; the game goes back to the title (flag bit 20) or on with the others."""
    if not c._gba_player_agrees_080b00d8(_text(0x080EAB04, _text(0x081E1A88)), 0x08075024):
        return 0
    _leaves_08074f90(state, _force(state))
    if c._gba_human_force_scan_08070b9c(state):
        title = not c._gba_player_agrees_080b00d8(_text(0x080EAB14), 0x0807505C)
    else:
        title = c._gba_player_agrees_080b00d8(_text(0x080EAB34), 0x080750AC)
    if title:
        state.runtime_flags_02013500 |= 0x00100000
        return 1
    c._gba_month_show_080b1540(state, _text(0x080EAB5C, c._gba_force_name_08061ccc(state, _force(state))), 0xFFFF)  # 0x080750E4
    return 1


def rows_080eae20(state: GameState) -> tuple[str, ...]:
    """The rows of 機能; the expansion has one more."""
    rows = c.GBA_MENU_WORDS_081F7234[0x08]
    return (*rows, 'ファイル修正') if state.expansion else rows


def menu_080760f8(state: GameState, row: int) -> int:
    """``0x080760F8`` runs one row of 機能 (``0x080EAE20``); 1 ends the turn."""
    handlers = (save_08075dd8, load_080760b4, wait_08074de4, war_08074e90, end_08075010)
    if state.expansion:
        handlers += (expansion_editing.edit_o1_a3dc,)
    return handlers[row](state) if row < len(handlers) else 0


# ---- a world without a player ----------------------------------------------------------------------------------------
def takeover_08018f74(state: GameState) -> None:
    """``0x08018F74``: START after a computer's turn lets the player take over a ruler, when nobody plays."""
    if not c._gba_human_force_scan_08070b9c(state):
        return
    if not (c._gba_key_poll_0807f5f0(state, 0x08018F88) or 0) & _KEY_START:
        return
    forces = c._gba_forces_08062234(state, 0)
    if not forces:
        return
    c._gba_key_wait_0807f5f0(state, 0x08018FC2)
    row = c._gba_ask_player({
        'branch': 'player_force_080afb44', 'stop_addr': 0x08018FE0, 'next_native': 0x080AFB44,
        'cli_080afb44': _text(0x080D68D8, _text(0x081E1A88)),
        'picker_rows_080afb44': tuple({'id': force, 'name': c._gba_force_name_08061ccc(state, force)} for force in forces),
    })
    if row != NONE:
        c._gba_write_human_byte_0201351d(state, forces[row], 1)
        _rebuilds(state)
