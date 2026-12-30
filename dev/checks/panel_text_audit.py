"""The panels, pages and lists beside the ROM: what the command line prints in its own words.

A case is a state in words (``STEPS``) and the names and numbers that the ROM's own drawing functions wrote on it, in the order
in which they were drawn (``ROM_ROWS``).  They were recorded: the functions of ``PANELS`` ran in an emulated ARM7 (Unicorn) on the
memory of the same state.  The words between the numbers are the command line's; the ROM shows pictures there (``0x0806B3FC``).
A panel has to be printed exactly as its form says with the ROM's fields in it: nothing missing, nothing else, nothing that the
ROM hides.  The checks need neither Unicorn nor the ROM file.

``docs/ROM_SCREENS.csv`` has every screen of the ROM, ``docs/ROM_SOUNDS.csv`` everything that makes a sound.  A row names the functions
of the runtime that stand for it and samples of the audits of this folder.  All of these samples run here (``screen_samples.py``): each has
to pass and to go through the row, and together they go through every function of the row and compare what the row says.

``python panel_text_audit.py [WORD ...]`` runs the panels whose names contain one of the words and leaves the two tables out; without words
all of it runs.
"""
from __future__ import annotations

import builtins
import contextlib
import csv
import io
import itertools
import pickle
import random
import re
import sys
import unicodedata
from pathlib import Path
from types import CodeType, SimpleNamespace
from typing import Any, Callable, Iterable, NamedTuple

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import game_folder
from unittest import mock

if "rotk_game" not in sys.modules:
    import os

    import assets
    import run_game

    os.environ[assets.GBA_ASSET_DIR_ENV] = str(assets.default_asset_dir())
    run_game._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
    run_game._install_package_shell()
    run_game._install_rom_forbid_hooks()

import screen_samples  # noqa: E402
from rotk_game.data import (  # noqa: E402
    battle_contact, battle_ending, battle_loop, battle_opening, battle_orders, battle_player, battle_records, battle_units, csv_game_data, localization, rom_tables,
    scenario_data, structures,
)
from rotk_game.data.battle_units import ON_MAP  # noqa: E402
from rotk_game.data.localization import get_language, localized_name, rom_line, rom_text, set_language, t  # noqa: E402
from rotk_game.data.profile_runtime import decode_gba_cp932_text  # noqa: E402
from rotk_game.data.rom_text import REGISTERED, join_texts, name_text, typed_text  # noqa: E402
from rotk_game.game import army_editor, commands, game_loop, registered_officers, system_menu  # noqa: E402
from rotk_game.game import new_game as setup_menus  # noqa: E402
from rotk_game.ui import country_map, display  # noqa: E402
from rotk_game.data import battle_scene, battle_units, cartridge_save  # noqa: E402,F401  the tables name functions of these and of the next
from rotk_game.game import month_events, registered_officers, roving, schemes, war_command  # noqa: E402,F401

NONE = 0xFFFF
CITIES, FORCES, OFFICERS = range(43), range(21), range(1, 401)
REALM = 0x02013500


# ---- the states -----------------------------------------------------------------------------------------------------
def done(detail: Any) -> Any:
    if isinstance(detail, dict) and (detail.get("stop_addr", 0) or 0) != 0:
        raise AssertionError(f"a step stops: {detail}")
    return detail


def ruler(state: Any, force: int) -> int:
    return commands.gba_force_valid_word_080609b0(state, force)


def owner(state: Any, city: int) -> int:
    return commands.gba_city_owner_force_080a8960(state, city)


def chain(state: Any, city: int, at: int = 2) -> list[int]:
    """The officers of a city: +2 in office, +4 free, +6 hidden, +8 captive."""
    out, officer = [], commands._gba_city_half(state, city, at)
    while officer != NONE:
        out.append(officer)
        officer = commands._gba_next_08006880(state, officer)
    return out


def new_game(kind: str, *words: str) -> Any:
    """The beginning of scenario ``kind``; ``sortie`` and ``castle`` with the units of the city and of the army are a battle behind its opening."""
    if not kind.isdigit():
        import battle_rom_cases_audit

        city, army = map(int, words)
        return battle_rom_cases_audit.field(city, army, castle=kind == "castle").state
    state = scenario_data.build_scenario(int(kind))
    state.gba_war_packet_020220e8_raw = b"\xff" * len(state.gba_war_packet_020220e8_raw)
    return state


def step_now(state: Any, force: str, city: str = "255") -> None:
    """Whose turn it is and in which city."""
    state.gba_strategic_com_current_force_byte_0201069c = int(force)
    state.gba_global_0201069e = ruler(state, int(force))
    commands._gba_store_current_city_020101b8(state, int(city))


def step_player(state: Any, force: str) -> None:
    state.write(REALM + 0x1D + int(force), b"\x01")


def step_date(state: Any, year: str, month: str) -> None:
    state.write(0x0201345C, int(year).to_bytes(2, "little") + bytes((int(month), (int(month) - 1) // 3)))


def step_half(state: Any, city: str, at: str, number: str) -> None:
    commands._gba_set_city_field(state, int(city), int(at, 16), int(number))


def step_byte(state: Any, city: str, at: str, number: str) -> None:
    commands._gba_set_city_field(state, int(city), int(at, 16), int(number))


def step_a(state: Any, officer: str, at: str, number: str) -> None:
    """One byte of an officer's record 0x02013A88."""
    commands._gba_a_put(state, int(officer), int(at, 16), int(number))


def step_b(state: Any, officer: str, at: str, number: str) -> None:
    """One byte of an officer's record 0x020159C8."""
    commands._gba_b_put(state, int(officer), int(at, 16), int(number))


def step_purse(state: Any, force: str, *numbers: str) -> None:
    """What a force without a city has with it (+0x2C..): gold, food, soldiers, training, spirit."""
    for at, number in enumerate(numbers):
        commands._gba_force_put(state, int(force), 0x2C + 2 * at, int(number), 2)


def step_leaves(state: Any, city: str, count: str = "99") -> None:
    """So many officers leave their lord and stay as free men (0x08009640, 0x080092FC); behind the last one the city is nobody's."""
    city, heads = int(city), {ruler(state, force) for force in FORCES}
    for officer in [one for one in reversed(chain(state, city)) if one not in heads][:int(count)]:
        for half in (0x0C, 0x0E):
            if commands._gba_city_half(state, city, half) == officer:
                commands._gba_set_city_field(state, city, half, NONE)
        commands._gba_leave_city_08009640(state, city, officer)
        commands._gba_set_officer_city_08006dfc(state, officer, city)
        commands._gba_link_080092fc(state, commands._gba_free_place_080a82e8(city), officer)
        commands._gba_set_role_08007210(state, officer, 5)
        commands._gba_set_owner_08006f7c(state, officer, 0xFF)
    if not chain(state, city):
        commands._gba_transfer_city_080ac004(state, city, 0xFF)


def step_captive(state: Any, city: str, prison: str) -> None:
    """The last officer of a city sits in the prison of another one: 0x08009640, 0x08009C44."""
    officer = chain(state, int(city))[-1]
    commands._gba_set_role_08007210(state, officer, 4)
    commands._gba_leave_city_08009640(state, int(city), officer)
    commands._gba_enter_prison_08009c44(state, int(prison), officer)


def step_roves(state: Any, force: str) -> None:
    """The ruler leaves his cities: 0x08074A48."""
    kept = state.gba_strategic_com_current_force_byte_0201069c
    state.gba_strategic_com_current_force_byte_0201069c = int(force)
    commands._gba_wander_apply_08074a48(state)
    state.gba_strategic_com_current_force_byte_0201069c = kept


def step_rested(state: Any, force: str) -> None:
    """He did not leave his last city this month (bit 0x20, 0x0801A736)."""
    commands._gba_force_flags_08060fc8(state, int(force), 0x20, clear=True)


def step_pact(state: Any, one: str, two: str, months: str) -> None:
    commands._gba_set_alliance_08061f64(state, int(one), int(two), int(months), 0)


def step_relation(state: Any, one: str, two: str, number: str) -> None:
    for left, right in ((int(one), int(two)), (int(two), int(one))):
        commands._gba_store_relation_08060bfc(state, left, right, int(number))


def step_charge(state: Any, city: str, mode: str) -> None:
    """委任: 0x080727C8."""
    commands._gba_delegate_apply_080727c8(state, int(city), 1, int(mode))


def step_works(state: Any, city: str, domain: str, *places: str) -> None:
    """One or two officers of the city work on 開発, 治水, 商業 or 技術 (0x080A9FDC)."""
    men = chain(state, int(city))
    for place, man in enumerate(places):
        commands._gba_set_policy_officer_080a9fdc(state, int(city), int(domain), place, men[int(man)])


def step_task(state: Any, city: str, man: str, kind: str, months: str, weapon: str) -> None:
    """An officer of the city trains (4) or makes weapons (5) for some months (0x0801C87C); which ones the city holds (0x080AA828)."""
    done(commands._gba_timed_task_0801c87c(state, chain(state, int(city))[int(man)], int(kind), int(months)))
    done(commands._gba_manufacture_write_choice_080aa828(state, int(city), int(weapon)))


def step_report(state: Any, force: str, city: str, level: str) -> None:
    """How much a force knows about a city: 0x02013500 + 0x1F7 + force * 43 + city."""
    state.write(REALM + 0x1F7 + int(force) * 43 + int(city), bytes((int(level),)))


def step_works_of_war(state: Any, at: str, number: str) -> None:
    """One byte of the battle's work 0x0200F450."""
    state.write(0x0200F450 + int(at, 16), bytes((int(number),)))


def step_works_of_city(state: Any, at: str, number: str) -> None:
    """One byte of the city's work of the battle 0x0200F3EC."""
    state.write(0x0200F3EC + int(at, 16), bytes((int(number),)))


def step_ground(state: Any, x: str, y: str, code: str) -> None:
    """One cell of the lower layer 0x0200F648 of the field."""
    state.write(0x0200F648 + int(x) + 20 * int(y), bytes((int(code),)))


def step_outside(state: Any, *officers: str) -> None:
    """The units of these leaders do not stand on the map yet."""
    for officer in officers:
        raw = state.get_officer(int(officer)).gba_runtime_b_raw_record
        step_b(state, officer, "1a", str(raw[0x1A] & ~ON_MAP))


def step_goes_on(state: Any, city: str) -> None:
    """The battle goes on next month: the city keeps its work in 0x0201A9A4."""
    state.write(0x0201A9A4 + int(city) * 0x64, state.read(0x0200F3EC, 0x64))


def step_flags(state: Any, number: str) -> None:
    """The first word of 0x02013500: 0x20 a save was loaded, 0x7000 the phase it was made in."""
    state.runtime_flags_02013500 = int(number, 16)


def step_first(state: Any, force: str) -> None:
    """The force that moves first this month (0x02013507)."""
    state.write(REALM + 7, bytes((int(force),)) + b"\xff" * 20)


def step_packet(state: Any, *numbers: str) -> None:
    """The army in 0x020220E8: leader, men and arms of up to five units."""
    raw = bytearray(len(state.gba_war_packet_020220e8_raw))
    raw[4:4 + 5 * 6] = b"\xff" * 5 * 6
    for row in range(len(numbers) // 3):
        leader, men, arms = map(int, numbers[row * 3:row * 3 + 3])
        raw[4 + row * 6:6 + row * 6], raw[0x28 + row * 2:0x2A + row * 2], raw[0x22 + row] = leader.to_bytes(2, "little"), men.to_bytes(2, "little"), arms
    state.gba_war_packet_020220e8_raw = bytes(raw)


def step_talk(state: Any, at: str, number: str, size: str) -> None:
    """One field of a talk between two forces in 0x0200EA94."""
    commands._gba_talk_put_0200ea94(state, int(at, 16), int(number), int(size))


def step_army(state: Any, *numbers: str) -> None:
    """The army that is put together in 0x020220E8: men and engines left in the city (+0x32), the most officers (+0x40), then the
    three officers, the men and the arms of each unit."""
    raw = bytearray(len(state.gba_war_packet_020220e8_raw))
    raw[4:0x22] = b"\xff" * 0x1E
    for at, number in enumerate(numbers[:5]):
        raw[0x32 + at * 2:0x34 + at * 2] = int(number).to_bytes(2, "little")
    raw[0x40] = int(numbers[5])
    for row in range((len(numbers) - 6) // 5):
        *officers, men, arms = map(int, numbers[6 + row * 5:11 + row * 5])
        raw[4 + row * 6:10 + row * 6] = b"".join(one.to_bytes(2, "little") for one in officers)
        raw[0x28 + row * 2:0x2A + row * 2], raw[0x22 + row] = men.to_bytes(2, "little"), arms
    state.gba_war_packet_020220e8_raw = bytes(raw)


def step_person(state: Any, officer: str, name: str, reading: str, like: str) -> None:
    """A person the player has registered (0x02019A74, from officer 0x125 on), with the numbers of a known one."""
    row = int(officer) - 0x125
    model = commands._gba_profile_08006728(state, int(like))
    state.write(0x02019A74 + row * 0x24, name.encode("shift_jis").ljust(9, b"\0") + reading.encode("shift_jis").ljust(11, b"\0") + bytes(model)[0x14:0x24])
    commands._gba_a_put(state, int(officer), 0x12, 0x1CE + row, 2)


def step_options(state: Any, *numbers: str) -> None:
    """The answers of a new game: 戦争, モード, 登録武将 (0x0201C190) and the level."""
    state.gba_option_bytes_0201c190 = bytes((0, *map(int, numbers[:3])))
    state.runtime_flags_02013500 = state.runtime_flags_02013500 & ~0x600000 | int(numbers[3]) << 22


# Registered officers with the names of people, a city, a treasure and words of the game: number, name, reading, whose numbers.
NAMESAKES = tuple(row.split() for row in (
    "293 金 ｷﾝ 197", "294 許昌 ｷｮｼｮｳ 152", "301 民 ﾀﾐ 54", "302 商人 ｼｮｳﾆﾝ 163", "303 兵糧 ﾋｮｳﾛｳ 11", "304 劉備 ﾘｭｳﾋﾞ 12", "305 玉璽 ｷﾞｮｸｼﾞ 13", "306 休養 ｷｭｳﾖｳ 14",
))
# The messages that nothing in the ROM shows and that have no translation: 0x0053 and 0x55FD are parts of others, the help 0x5DC0..0x5E68 stands
# only in the tables 0x081E1E54 and 0x081F926C, to which nothing points, and no code or table names 0x61B7..0x620A.
UNUSED = (0x53, 0x55FD, *range(0x5DC0, 0x5E69), *range(0x61B7, 0x620B))
# The strings that no player reads as they stand: 0x080DF41C is the name of a memory; 残 stands with its number in a line of its own row; the
# picture 0x080C181C and two signs of the ROM's own font; no code of the ROM shows 0x081F67E8.  Frames whose own letters are particles only get whole sentences from their callers.
UNUSED_STRINGS = (0x080DF41C, 0x080EEF48, 0x080FF2FC, 0x080FF350, 0x080FF354, 0x081F67E8)
STEPS: dict[str, Callable[..., None]] = {name[5:]: step for name, step in list(globals().items()) if name.startswith("step_")}
_GAMES: dict[str, bytes] = {}


def prepare(recipe: str, start: Callable[..., Any] = new_game) -> Any:
    """The state of a recipe: ``scenario; step; step``."""
    first, *steps = (part.split() for part in recipe.split(";"))
    key = " ".join(first)
    if key not in _GAMES:
        _GAMES[key] = pickle.dumps(start(*first), protocol=pickle.HIGHEST_PROTOCOL)
    state = pickle.loads(_GAMES[key])
    for verb, *words in filter(None, steps):
        STEPS[verb](state, *words)
    state.gba_month_lines_08062ea0 = ()
    return state


# ---- the panels -----------------------------------------------------------------------------------------------------
def plain(text: Any) -> str:
    """Without colour marks and blanks.  The ROM's font has signs of its own for 委任内政, 委任軍事 (0x080FFD04), 年 and カ月 (0x080FF368)."""
    text = re.sub("\x1bC[0-9A-F]|\\s", "", str(text)).replace("溫", "委任内政").replace("溱", "委任軍事")
    text = text.replace("[", "年").replace("_\\", "カ月").replace("\\", "月")
    return text.replace("－", "-").replace("−", "-").replace("：", ":")


class Panel(NamedTuple):
    """``show(state, *args)`` is the text of the command line; ``forms`` its words with the numbers of the ROM's fields in it, one
    form for each count of fields.  ``calls`` gives the arguments of every page of a state.  With ``cells`` the panel is a list,
    ``args`` its rows, ``columns`` the ROM's columns in the order of the command line's.  ``args`` makes the arguments of the
    ROM's function from those of ``show``, ``leaves`` are functions whose own drawing another panel holds.  A list and a ``printed``
    text have the language of the player already, all others are texts of the game.  ``drawn`` turns the text into what the ROM
    draws, where the command line says more than the picture."""

    address: int
    show: Callable[..., str]
    calls: Callable[[Any], Iterable[tuple[int, ...]]]
    forms: dict[int, str] = {}
    cells: str = ""
    columns: tuple[int, ...] = ()
    args: Callable[..., tuple[int, ...]] | None = None
    leaves: tuple[int, ...] = ()
    battle: bool = False
    printed: bool = False
    drawn: Callable[[str], str] = str


def game_of(state: Any) -> Any:
    game = game_loop.SangokushiGame.__new__(game_loop.SangokushiGame)
    game.state, game._log = state, None
    return game


def heard(call: Callable[[], Any]) -> str:
    """What is printed meanwhile, without the mark before a message."""
    with contextlib.redirect_stdout(io.StringIO()) as out:
        call()
    return out.getvalue().replace(">>>", "")


def window(state: Any, city: int, page: int) -> str:
    state.write(0x0202261C, (page - 1 or 4).to_bytes(2, "little"))
    return game_loop._city_window_080c89ec(done(commands._gba_turn_city_page_080d0730(state, city)), city, 0)  # the key R turns to the page


def date_line(state: Any, city: int) -> str:
    return game_loop._banner_080c81cc(state, city)


def city_page(state: Any, city: int, report: int, page: int) -> str:
    payload = commands._gba_info_cityinfo_payload_080c1ac8(state, city, report, page)
    return payload["cli_080c1fc8"]


def officer_page(state: Any, officer: int, report: int, page: int) -> str:
    payload = commands._gba_info_dossier_payload_080c26a0(state, officer, page, report)
    return payload["cli_080c2b40"]


def goods(state: Any, city: int) -> str:
    lines: list[str] = []
    commands._gba_city_goods_panel_0809238c(state, city, lines)
    return "\n".join(lines)


def officer_list(state: Any, *officers: int) -> list[list[str]]:
    state.gba_officer_list_080af594 = {"columns": tuple(range(13))}
    names = commands._gba_officer_rows(state, officers)
    return table(*game_of(state)._officer_table_080af594(names))


def list_of_call(state: Any, call: int, *officers: int) -> list[list[str]]:
    """The list as the caller at this address opens it: the columns of its mask (``0x080ADC04``)."""
    state.gba_officer_list_080af594 = None
    commands._gba_list_open_080af594(state, call, officers)
    return table(*game_of(state)._officer_table_080af594(commands._gba_officer_rows(state, officers)))


def ruler_list(state: Any, *forces: int) -> list[list[str]]:
    return table(*game_of(state)._ruler_table_080c33c8([{"id": force} for force in forces]))


def city_list(state: Any, *cities: int) -> list[list[str]]:
    rows = [{"city": city, "name": commands._gba_city_name_shift_jis_080aa960(city)} for city in cities]
    return table(*game_of(state)._city_table_080c3de0(rows))


def table(_heads: str, lines: list[str]) -> list[list[str]]:
    return [re.split(r"\s{2,}", line.strip()) for line in lines]


def known(state: Any) -> list[int]:
    """Everybody with a profile, dead and hidden officers too."""
    return list(OFFICERS)


def owned(state: Any) -> list[tuple[int]]:
    return [(city,) for city in CITIES if owner(state, city) != 0xFF]


HEADS = "君主 {0} 太守 {1} 軍師 {2} "
CITY_HEAD = "{0}{1}君主{2}軍師{4}太守{3}侍中{5}"
CITY_VALUES = "人口{%d}開発{%d}金{%d}治水{%d}兵糧{%d}商業{%d}民忠{%d}技術{%d}"
CITY_STORES = "兵士{%d}在野{%d}強弩{%d}訓練{%d}捕虜{%d}連弩{%d}士気{%d}軍馬{%d}衝車{%d}武将{%d}弩{%d}発石{%d}"
SKILLS = (
    "外交", "情報", "人材", "製造", "作敵", "駆虎", "流言", "焼討", "諜報", "歩兵", "騎兵", "弓兵", "海戦", "火計", "落石", "同討",
    "天変", "風変", "混乱", "連環", "落雷", "修復", "罵声", "虚報",
)
SKILL_FORM = "".join("%s{%d}" % (name, 6 + at) for at, name in enumerate(SKILLS))


NOT_FOUGHT = "{%d}:{%d}ＶＳ{%d}" * 3
FOUGHT = "{%d}:{%d}{%d}ＶＳ{%d}{%d}" * 2


def run(first: int, count: int) -> tuple[int, ...]:
    return tuple(range(first, first + count))


def _units(form: str, count: int, rest: Callable[[int], str]) -> dict[int, str]:
    """The forms of up to five units with ``count`` fields each and what stands behind them."""
    out = {}
    for units in range(6):
        behind = rest(units * count)
        out[units * count + behind.count("{")] = "".join(form % run(row * count, count) for row in range(units)) + behind
    return out


def _command(call: Callable[[Any], Any], key: str) -> Callable[..., str]:
    """What a command says before its first question; it changes the state, so it gets a copy."""
    def show(state: Any, city: int) -> str:
        state = pickle.loads(pickle.dumps(state))
        commands._gba_store_current_city_020101b8(state, city)
        commands._gba_write_candidate_ids_020106a8(state, commands._gba_city_selector_ids_0800a9e4(state, city, 0x10))
        state.gba_strategic_com_current_force_byte_0201069c = owner(state, city)
        return str(call(state)[key])
    return show


def _market(state: Any, city: int) -> str:
    state = pickle.loads(pickle.dumps(state))
    commands._gba_store_current_city_020101b8(state, city)
    commands._gba_write_candidate_ids_020106a8(state, ())
    return commands._gba_merchant_officer_picker(state, {}, 0x080A1CD4)["cli_080a1970"]


def _turn(state: Any) -> str:
    commands._gba_turn_banner_0806d138(state, state.gba_global_0201069e)
    line, state.gba_month_lines_08062ea0 = state.gba_month_lines_08062ea0[-1], ()
    return line


def _new_month(state: Any) -> str:
    """What the month step tells before the first of its phases (0x08064ECC) runs."""
    state, phases = _copy(state), commands._gba_month_run_08062f38
    commands._gba_month_run_08062f38 = lambda _state: {}
    try:
        return _kept(state, lambda: commands._gba_month_step_08062ea0(state))
    finally:
        commands._gba_month_run_08062f38 = phases


class _Enough(Exception):
    """What was to be heard has been said."""


def _council(state: Any, alliance: int, force: int, city: int) -> str:
    """The heading of ``0x0808EE58``, before the ruler speaks."""
    def enough(*_args: Any) -> None:
        raise _Enough

    council = commands._GbaCouncil0808f630(state, bool(alliance))
    council.people[2], council.places[0], council.speak = ruler(state, force), city, enough

    def debate() -> None:
        with contextlib.suppress(_Enough):
            commands._gba_council_debate_0808ee58(state, council)
    return _kept(state, debate)


def talk_of(state: Any, command: int, city: int, force: int, about: int, officer: int, years: int, envoy: int) -> Any:
    """A talk in ``0x0200EA94``: ``force`` in ``city`` is asked by ``envoy``; about a city, an officer or so many years."""
    for at, number, size in ((0, city, 1), (1, force, 1), (2, about, 1), (4, officer, 2), (6, NONE, 2), (8, envoy, 2), (0x1C, years, 1), (0x28, command, 1)):
        commands._gba_talk_put_0200ea94(state, at, number, size)
    return commands._GbaDiplomacyTalk0809d490(state, [])


def _talk(state: Any, *args: int) -> str:
    talk = talk_of(state, *args)
    talk.subject_080b550c()
    return "\n".join(talk.lines)


def _talk_args(state: Any, args: tuple[int, ...]) -> tuple[bytes]:
    talk = talk_of(state, *args)
    return (talk.envoy.to_bytes(2, "little") + talk.other.to_bytes(2, "little") + bytes(4),)


def _speaker(state: Any, adviser: bool, *args: int) -> str:
    """The name over a sentence of the other side or of its adviser; nobody speaks where there is no adviser."""
    talk = talk_of(state, *args)
    talk._say = lambda speaker, *_words: talk.lines.append(speaker)
    (talk.adviser_080b5bac if adviser else talk.target_080b59dc)(0)
    return "\n".join(talk.lines)


def _speaker_args(state: Any, args: tuple[int, ...]) -> tuple[Any, ...]:
    talk = talk_of(state, *args)
    return talk.envoy.to_bytes(2, "little") + talk.other.to_bytes(2, "little") + talk.adviser.to_bytes(2, "little") + bytes(2), 0, 0, 0


def _duel(state: Any, left: int, life: int, right: int, other: int) -> str:
    scene = battle_contact._DuelScene(state, {"officer_id": left, "hp": life, "direction": 1}, {"officer_id": right, "hp": other, "direction": 0}, 0, 0)
    text = _kept(state, lambda: [battle_contact._duel_panel_08041f74(scene, life=bars) for bars in (False, True)])
    if re.findall(r"(\d+)/220", text) != [str(life), str(other)]:
        raise ValueError("life %d and %d: %s" % (life, other, text))
    return text


def _bars(text: str) -> str:
    """The life of a duel as ``0x08041DC0`` draws it, in bars of 64 points."""
    return re.sub(r"(\d+)/220", lambda life: "%d/64" % (int(life[1]) * 64 // 220), text)


def _opened(call: Callable[..., Any]) -> Callable[..., str]:
    """The first line of a turn, up to the command loop: nothing where the ROM leaves the banner out."""
    def show(state: Any) -> str:
        state = pickle.loads(pickle.dumps(state))
        with mock.patch.object(commands, "_gba_command_loop_restart_08019bac", lambda _state: {}):
            call(state, {})
        return "\n".join(map(str, state.gba_month_lines_08062ea0[:1]))
    return show


def _reward(state: Any, city: int) -> str:
    state = pickle.loads(pickle.dumps(state))
    commands._gba_store_current_city_020101b8(state, city)
    state.gba_strategic_com_current_force_byte_0201069c = owner(state, city)
    state.gba_global_0201069e = ruler(state, owner(state, city))
    return str(commands._gba_reward_command_0809989c(state).get("cli_080997c0", ""))


def _kept(state: Any, call: Callable[[], Any]) -> str:
    """What a function of the battle lays down for the player."""
    before, state.gba_month_lines_08062ea0 = state.gba_month_lines_08062ea0, ()
    call()
    lines, state.gba_month_lines_08062ea0 = state.gba_month_lines_08062ea0, before
    return "\n".join(map(str, lines))


def _sides(state: Any) -> tuple[list[int], list[int]]:
    """The leaders of the units of the army that came and of the city's."""
    return tuple(battle_records.units_08040834(state, mode, False) for mode in (3, 0))


def _score(state: Any, fights: int, *marks: int) -> str:
    army, city = _sides(state)
    pairs = [divmod(mark, 4) for mark in marks]
    return _kept(state, lambda: battle_ending._score_board_0804f57c(state, army[:fights], city[:fights], pairs))


def _score_calls(state: Any) -> list[tuple[int, ...]]:
    """Nothing fought, some duels fought (1 beside 2, 2 beside 1, 3 beside 3) and all of them."""
    most = min(map(len, _sides(state)))
    return [(fights, *marks) for fights in (1, 3, 5) if fights <= most for marks in (
        (0,) * fights, (6, 9, 15, 6, 9)[:fights - 1] + (0,), (15, 6, 9, 9, 6)[:fights])]


def _score_args(state: Any, args: tuple[int, ...]) -> tuple[Any, ...]:
    (army, city), marks = _sides(state), [divmod(mark, 4) for mark in args[1:]]
    halves = lambda row: b"".join(one.to_bytes(2, "little") for one in row[:args[0]])
    return halves(army), halves(city), bytes(mark[0] for mark in marks), bytes(mark[1] for mark in marks), args[0]


def _reports(state: Any) -> list[tuple[int, int, int]]:
    """Every city with every report, one of them for each."""
    return [(city, (city * 7 + turn) % 6, page) for city in CITIES for turn, page in ((0, 0), (3, 1))]


class _Question(Exception):
    """What a function asks first."""


def _asked(call: Callable[[], Any], answers: Callable[[dict[str, Any]], Any] = lambda _detail: None) -> dict[str, Any]:
    """The first question to which ``answers`` has no answer."""
    def ask(detail: dict[str, Any]) -> Any:
        given = answers(detail)
        if given is None:
            raise _Question(detail)
        return given

    with commands.gba_player_console(ask):
        try:
            call()
        except _Question as question:
            return question.args[0]
    raise AssertionError("nothing was asked")


def _copy(state: Any) -> Any:
    return pickle.loads(pickle.dumps(state, protocol=pickle.HIGHEST_PROTOCOL))


def _page(state: Any, detail: dict[str, Any]) -> str:
    """What the game prints before it reads the answer, and the question."""
    def enough(_question: str) -> str:
        raise _Enough

    def shown() -> None:
        game = game_of(state)
        game._chosen_080c6478 = None
        with contextlib.suppress(_Enough):
            game._answer_player_question(detail)

    kept, builtins.input = builtins.input, enough
    try:
        return heard(shown) + "\n" + rom_text(str(detail["cli_080b00d8"]))
    finally:
        builtins.input = kept


def texts(value: Any) -> Iterable[str]:
    """Every string that a question hands to the player."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, tuple, list)):
        for one in value.values() if isinstance(value, dict) else value:
            yield from texts(one)


_JAPANESE, _CHINESE = "[\u3041-\u30fa\uff66-\uff9f]+", "[\u3400-\u9fff\uff01-\uff5e]+"
_UNREADABLE = r"%[-+0 \d$]*l?[sducx]|[{}\x1b\ufffd\U000f0000-\U0010ffff]|\\[nx]|\b0x[0-9A-Fa-f]+|\b[a-z]\w*(?:\.\w+)+|\w+_\w+"  # a place, a code, a key, a name
_GLUED = r"[A-Za-z]*[a-z][A-Z]\w*"  # two words without a blank
_MISPLACED = {language: re.compile("|".join((*signs, _UNREADABLE))) for language, signs in (("chs", (_JAPANESE,)), ("cht", (_JAPANESE,)), ("en", (_JAPANESE, _CHINESE, _GLUED)))}


def misplaced(shown: str, names: Iterable[str] = ()) -> list[str]:
    """What nobody may read in a text of the chosen language, the names aside that a player typed: Japanese letters, Chinese signs and glued words
    in English, an open place, a code, a key."""
    for name in sorted(filter(None, {*names, *localization._typed_names.values()}), key=len, reverse=True):
        shown = shown.replace(name, " ")
    return ["%r stands in: %s" % (found.group(), shown[max(0, found.start() - 40):found.end() + 40]) for found in _MISPLACED[get_language()].finditer(shown)]


def unshown(state: Any, detail: dict[str, Any], menu: bool = False, known: set[str] | None = None) -> list[str]:
    """What the command line cannot print in another language of a question and of the lines before it, and what stands on the page that nobody
    may read there; the state stays as it is.

    ``menu`` is a question of the command loop ``0x08019B4C``.  The board of a battle is built again in each language.  A question of which
    ``known`` holds the place and every text, numbers aside, is not shown again.
    """
    if known is not None and detail["branch"] != "player_cell":
        words = (*texts(detail), *(getattr(state, "gba_month_lines_08062ea0", None) or ()))
        words = {f"at {detail['stop_addr']}", *(re.sub("[0-9]+", "0", word) for word in words)}
        if words <= known:
            return []
        known |= words
    def enough(question: str = "") -> str:
        print(question)
        raise _Enough

    out, kept = [], state.gba_month_lines_08062ea0 or ()
    names = [state.get_officer(officer).own_name() for officer in REGISTERED]
    screen = {name: getattr(display, name) for name in ("display_menu", "display_rom_message", "wait_for_key")}
    try:
        for language in ("chs", "cht", "en"):
            set_language(language)
            state.gba_month_lines_08062ea0 = kept
            game = game_loop.SangokushiGame()
            game.state = state
            page = io.StringIO()
            try:
                with contextlib.redirect_stdout(page), contextlib.suppress(_Enough), mock.patch.object(builtins, "input", enough), \
                        mock.patch.multiple(game_loop, **screen):
                    asked = detail
                    if detail["branch"] == "player_cell":
                        cells = detail["listed_cells"]
                        asked = {**detail, "map_lines": battle_player.battle_map_lines(state, None, cells), "unit_lines": battle_player.unit_lines(state),
                                 "offer_lines": battle_player._offer_lines(state, battle_player._side_shown(state.battle, None), cells, detail["stop_addr"] == 0x0804BE5C)}
                    if menu:
                        game._show_command_lines_080b1540(asked)
                        game._answer_command_08019658(asked)
                    else:
                        game._answer_player_question(asked)
                    out.append(f"{language}: {detail['branch']} at {int(detail['stop_addr']):08X} asks nothing")
            except (AttributeError, LookupError, ValueError) as error:
                out.append(f"{language}: {type(error).__name__}: {error}")
            out += [f"{language}: {detail['branch']}: {fault}" for fault in misplaced(page.getvalue(), names)]
    finally:
        set_language("ja")
        state.gba_month_lines_08062ea0 = kept
    return out


def untold(lines: Iterable[str]) -> list[str]:
    """Those sentences that have no whole translation, or one with something in it that nobody may read."""
    out = []
    try:
        for language, line in itertools.product(("chs", "cht", "en"), dict.fromkeys(lines)):
            set_language(language)
            try:
                out += ["%s: %s" % (language, fault) for fault in misplaced(rom_text(line))]
            except LookupError as error:
                out.append(str(error))
    finally:
        set_language("ja")
    return out


def _menu(detail: dict[str, Any]) -> str:
    """The rows of a menu, printed one by one; who is not there is a blank in the ROM."""
    return "\n".join(map(rom_text, detail["menu_080c6478"])).replace("－－－", "")


def _seats_of_army(state: Any) -> str:
    """What the army editor writes in front of its first question when nobody can be chosen: 0x08049CB4 gives an empty list on its stack."""
    state = _copy(state)
    packet = state.gba_war_packet_020220e8_raw[:0x44] + (0x03007E00).to_bytes(4, "little")
    return rom_text(_kept(state, lambda: _asked(lambda: army_editor.edit_army_080b8e10(state, packet)))).replace("－－－", "")


def _units_of_army(state: Any) -> str:
    """The question with what is left in the city, and the men and arms of each unit."""
    menu = _asked(lambda: army_editor._pick_troop_cell(state))
    return rom_text(menu["title_080c6478"]) + "\n" + _menu({"menu_080c6478": [row for row in menu["menu_080c6478"] if row != "決定"]})


def _policy(state: Any, city: int) -> str:
    """The four lines of the policy; nobody is a blank in the ROM."""
    state = _copy(state)
    done(commands._gba_city_policy_load_0807822c(state, city))
    detail = commands._gba_city_policy_editor_0807812c(state)
    return game_loop._city_policy_0807812c(state, detail).replace("----", "")


def _works(state: Any, city: int, page: int) -> str:
    """Who works on it and how far it is; the second one is named where he speaks."""
    lines = done(commands._gba_info_city_page_08091dd8(_copy(state), city, page))["cli_08091dd8"]
    if page == 5:  # the soldiers speak
        return "\n".join(line.partition("：")[0] for line in lines)
    return "\n".join((*lines[:1], *(line.partition("：")[0] for line in lines[2:])))


def _treasure(_state: Any, slot: int) -> str:
    """The page of a treasure without the words for the ROM's pictures (0x08246C98)."""
    return "\n".join(part for part in commands._gba_item_page_08060274(slot).split(" ") if part not in commands._GBA_ITEM_WORDS_08246C98.values())


def _treasures(state: Any, officer: int) -> str:
    return "\n".join(str(row["name"]) for row in commands._gba_info_item_rows_0801c5a4(state, officer))


def _with_treasures(state: Any) -> list[tuple[int]]:
    return [(officer,) for officer in known(state) if commands._gba_info_item_rows_0801c5a4(state, officer)]


def _event(state: Any, event: int) -> str:
    return done(commands._gba_info_event_overlay_080c5174(state, event))["cli_080c5174"]


def _card(state: Any, *words: int) -> str:
    """The rows put the name of an officer where the game has the place of a battle; one has a name that nobody bears."""
    summary = b"".join(word.to_bytes(4, "little") for word in words)
    raw = summary[7:].split(b"\0", 1)[0]
    name = raw.decode("cp932")
    officer = next((one for one in OFFICERS if commands._gba_message_officer_name_08008034(state, one) == raw), None)
    return system_menu.card_08075c5c(summary, typed_text(name) if officer is None else name_text("officer", officer, name))


def _fighters(state: Any, fights: int, *officers: int) -> str:
    """The names the player has put on the places of the duels, before he is asked whether they shall stay."""
    state, given = _copy(state), iter(officers)

    def answers(detail: dict[str, Any]) -> int | None:
        if detail["branch"] != "player_officer_080af800":
            return None
        who = next(given)
        return [row["id"] for row in detail["picker_rows_080af800"]].index(who)

    _asked(lambda: battle_ending._player_fighters_0804eed8(state, 3, fights), answers)
    return "\n".join(map(str, state.gba_month_lines_08062ea0[-fights:]))


def _fighters_args(_state: Any, args: tuple[int, ...]) -> tuple[Any, ...]:
    return args[0], b"".join(officer.to_bytes(2, "little") for officer in args[1:])


def _unit_sheet(state: Any, officer: int) -> str:
    """The sheet of a unit and the names under it, who can be picked."""
    state = _copy(state)
    menu = _asked(lambda: battle_player._show_unit_080bd250(state, officer))
    return "\n".join((*map(rom_text, state.gba_month_lines_08062ea0), _menu(menu)))


def _unit_args(state: Any, args: tuple[int, ...]) -> tuple[Any, ...]:
    members = battle_records.crew(state, args[0])
    return bytes(0x60), b"".join(int(one).to_bytes(2, "little") for one in members), len(members)


def _units_of_battle(state: Any) -> list[tuple[int]]:
    return [(leader,) for side in _sides(state) for leader in side]


def _taking_back(state: Any, officer: int) -> str:
    """The question without the count of the seconds, which stand still on the command line."""
    return rom_text(_asked(lambda: battle_player._take_back_0804c594(state, officer))["cli_080b00d8"]).rstrip(" 0123456789")


def _talk_lines(state: Any, call: Callable[[Any], Any]) -> str:
    talk = commands._GbaDiplomacyTalk0809d490(_copy(state), [])
    call(talk)
    return "\n".join(map(rom_text, talk.lines))


def _setup(state: Any, *rulers: int) -> Any:
    """The new rulers of a game that is being set up: the number of each and the officers he has chosen."""
    commands.gba_count_registered_officers_080891e8(state)
    setup = setup_menus._Setup(state)
    for place, number in enumerate(rulers):
        setup.rulers[place] = number
        setup.officers[place] = [number, 0, number + 1, 0, 0] if number % 2 else [0] * 5
    return setup


def _settings(state: Any) -> str:
    state = _copy(state)
    return _page(state, _asked(lambda: setup_menus._agrees_0808a084(_setup(state, 1, 2))))


def _ruler_card(state: Any, force: int) -> str:
    state = _copy(state)
    return _page(state, _asked(lambda: setup_menus._agrees_0808a560(state, force)))


def _rulers_of_page(state: Any, page: int, *chosen: int) -> str:
    """One of the ROM's pages of eight, * before who is chosen; the command line prints all pages as one list."""
    state, given = _copy(state), iter(chosen)

    def answers(detail: dict[str, Any]) -> int | None:
        return next(given, None) if detail["branch"] == "player_rulers_08088698" else 1

    rows = _asked(lambda: setup_menus._choose_rulers_08088b0c(_setup(state)), answers)["rulers_08088698"]
    return "\n".join("*" * row["chosen"] + rom_text(row["name"]) for row in rows[page * 8:page * 8 + 8])


PANELS: dict[str, Panel] = {
    "city window 1": Panel(0x080C84D4, lambda state, city: window(state, city, 1), owned,
                           {11: HEADS + "人口{3}開発{4}金{5}治水{6}兵糧{7}商業{8}民忠{9}技術{10}"}, args=lambda _s, a: (*a, 1), leaves=(0x080C81CC,)),
    "city window 2": Panel(0x080C84D4, lambda state, city: window(state, city, 2), owned,
                           {9: HEADS + "武将{3}兵士{4}捕虜{5}訓練{6}在野{7}士気{8}"}, args=lambda _s, a: (*a, 2), leaves=(0x080C81CC,)),
    "city window 3": Panel(0x080C84D4, lambda state, city: window(state, city, 3), owned,
                           {9: HEADS + "弩{3}軍馬{4}強弩{5}衝車{6}連弩{7}発石{8}"}, args=lambda _s, a: (*a, 3), leaves=(0x080C81CC,)),
    "city window 4": Panel(0x080C84D4, lambda state, city: window(state, city, 4), owned,
                           {9: HEADS + "金{3}入{5}出{6}兵糧{4}入{7}出{8}"}, args=lambda _s, a: (*a, 4), leaves=(0x080C81CC,)),
    "date and city": Panel(0x080C81CC, date_line, owned, {3: "{0}年{1}月{2}", 4: "{0}年{1}月{2}{3}"}),
    "turn": Panel(0x0806D138, _turn, lambda _state: [()], {3: "{0}年{1}月{2}"}),
    "new month": Panel(0x08062EA0, _new_month, lambda _state: [()], {2: "{0}年{1}月"}),
    "turn of a force": Panel(0x0801A11C, _opened(lambda state, detail: commands._gba_open_actor_0801a11c(state, detail)), lambda _state: [()], {0: "", 3: "{0}年{1}月{2}"}),
    "turn of a ruler without a city": Panel(0x0801A65C, _opened(lambda state, _detail: commands._gba_force_counter_0801a65c(state)),
                                            lambda _state: [()], {0: "", 3: "{0}年{1}月{2}"}),
    "city page": Panel(
        0x080C1AC8, city_page, _reports,
        {
            16: CITY_HEAD + CITY_VALUES % run(8, 8) + "敵対{6}同盟{7}", 17: "{0}{1}{2}君主{3}軍師{5}太守{4}侍中{6}" + CITY_VALUES % run(9, 8) + "敵対{7}同盟{8}",
            18: CITY_HEAD + CITY_STORES % run(6, 12), 19: "{0}{1}{2}君主{3}軍師{5}太守{4}侍中{6}" + CITY_STORES % run(7, 12),
            11: "{0}{1}{2}" + CITY_VALUES % run(3, 8), 15: "{0}{1}{2}" + CITY_STORES % run(3, 12),
        },
        args=lambda _s, a: (a[0], a[1], 1, a[2])),
    "officer page": Panel(
        0x080C26A0, officer_page, lambda state: [(officer, officer % 6, 0) for officer in known(state)],
        {15: "{0}{1}身分{3}所在{2}行動{5}内政{6}年齢{7}統率{8}政治{9}忠誠{10}武力{11}魅力{12}仕官{14}知力{13}健康{4}"},
        args=lambda _s, a: (a[0], a[1], 0, a[2])),
    "officer page, skills": Panel(
        0x080C26A0, officer_page, lambda state: [(officer, 5, 1) for officer in known(state)],
        {30: "{0}{1}身分{3}所在{2}行動{4}内政{5}" + SKILL_FORM}, args=lambda _s, a: (a[0], a[1], 0, a[2])),
    "goods to move": Panel(0x0809238C, goods, lambda _state: [(city,) for city in CITIES], {
        9: "金{0}兵糧{1}兵士{2}弩{3}強弩{4}連弩{5}軍馬{6}衝車{7}発石車{8}", 0: ""}),
    "conscription": Panel(0x0809448C, lambda state, city: commands._gba_conscript_panel_0809448c(state, city), owned, {
        7: "人口{0}金{1}兵糧{2}兵士{3}訓練{4}士気{5}民忠{6}"}),
    "training": Panel(0x08094864, lambda state, city: commands._gba_train_panel_08094864(state, city), owned, {3: "兵士{0}訓練{1}士気{2}"}),
    "manufacture": Panel(0x08094B10, lambda state, city: commands._gba_manufacture_panel_08094b10(state, city), owned, {
        7: "金{0}技術{1}弩{2}強弩{3}連弩{4}衝車{5}発石{6}"}),
    "alms": Panel(0x08099AA4, _command(commands._gba_alms_command_08099b8c, "cli_08099aa4"), owned, {2: "兵糧{0}民忠{1}"}),
    "terms": Panel(0x0809D8F4, lambda state, city: commands._gba_diplomacy_city_resources_0809d8f4(state, city)["cli_0809d8f4"].partition("\n")[2],
                   owned, {8: "金{0}兵糧{1}軍馬{2}弩{3}強弩{4}連弩{5}衝車{6}発石車{7}"}, args=lambda _s, a: (1, *a)),
    "market": Panel(0x080A1970, _market, owned, {8: "{0}米売{1}米買{2}弩{3}強弩{4}軍馬{5}金{6}兵糧{7}"}),
    "reward": Panel(0x080997C0, _reward, lambda state: [one for one in owned(state) if _reward(state, *one)], {2: "金{0}武将{1}"}),
    "force without a city": Panel(
        0x080C860C, lambda state, city: str(commands._gba_city_mark_080c860c(state, city)["cli_080c860c"]).partition("\u3000")[2],
        lambda state: [(city,) for city in CITIES if int(commands.gba_force_status_gate_08061604(state, state.gba_strategic_com_current_force_byte_0201069c)) != 0],
        {6: "{0}放浪{1}金{2}兵糧{3}兵士{4}武将{5}", 7: "君主{0}太守{1}放浪{2}金{3}兵糧{4}兵士{5}武将{6}"}, leaves=(0x080C81CC,)),
    "heading of a council": Panel(0x0808E540, _council, lambda _state: [], {1: "{0}"}, args=lambda _s, a: (a[0].to_bytes(2, "little"),)),
    "matter of a talk": Panel(0x080B550C, _talk, lambda _state: [], {3: "{0}/{2}->{1}"}, args=_talk_args),
    "army that is ready": Panel(
        0x080B9418, lambda state, mode, city: _kept(state, lambda: commands._gba_army_panel_080b9418(state, city, mode == 3)), lambda _state: [],
        _units("{%d}{%d}{%d}", 3, lambda at: "金{%d}兵糧{%d}" % run(at, 2)) | _units(
            "{%d}{%d}{%d}", 3, lambda at: "金{%d}兵糧{%d}衝車{%d}発石車{%d}" % run(at, 4))),  # a row without a leader, 0 歩兵 in the ROM, is not told
    "duel": Panel(0x08041F74, _duel, lambda _state: [], {6: "武力{0}{1}{2}{3}体力{0}{4}/64{2}{5}/64"}, drawn=_bars),
    "frame of the map": Panel(
        0x080BDAF0, lambda state: battle_contact.battle_date_0803d138(state), lambda _state: [()], {6: "{1}年{3}月{2}日{0}天候{4}風{5}"}, battle=True),
    "army before a siege": Panel(0x080B9118, lambda state: battle_opening._army_panel_080b9118(state), lambda _state: [()],
                                 _units("{%d}{%d}", 2, lambda at: "{%d}衝車{%d}発石車{%d}" % run(at, 3)), args=lambda _s, _a: (3, 1), battle=True),
    "both armies": Panel(
        0x080B62BC, lambda state: "\n".join(battle_contact.battle_armies_080b62bc(state)), lambda _state: [()],
        {10: "攻{0}大将{1}兵士{5}兵糧{6}金{8}守{2}大将{3}兵士{4}兵糧{7}金{9}"}, args=lambda _s, _a: (0x020220BC,), battle=True),
    "score board": Panel(0x0804F57C, _score, _score_calls, {
        5: "{0}{1}{3}ＶＳ{4}", 7: "{0}{1}{3}{5}ＶＳ{6}{4}", 11: "{0}{1}" + NOT_FOUGHT % run(2, 9),
        15: "{0}{1}" + FOUGHT % (2, 3, 5, 6, 4, 7, 8, 10, 11, 9) + NOT_FOUGHT[:len(NOT_FOUGHT) // 3] % run(12, 3),
        17: "{0}{1}" + (FOUGHT + FOUGHT[:len(FOUGHT) // 2]) % (2, 3, 5, 6, 4, 7, 8, 10, 11, 9, 12, 13, 15, 16, 14),
    }, args=_score_args, battle=True),
    "battle that goes on": Panel(
        0x080C87F0, lambda state, city: str(commands._gba_blocked_panel_080c87f0(state, city)["cli_080c87f0"]), lambda _state: [(22,)],
        {12: "長期戦中守{0}大将{1}金{2}兵士{3}兵糧{4}応援{5}攻{6}大将{7}金{8}兵士{9}兵糧{10}共同{11}"}, leaves=(0x080C81CC,), battle=True),
    "battle that goes on, page": Panel(
        0x080C181C, commands._gba_info_war_page_080c181c, lambda _state: [(22,)],
        {17: "{0}守{1}対攻{2}大将{3}対{4}金{5}対{6}兵糧{7}対{8}武将{9}対{10}兵士{11}対{12}{13}{14}対{16}{15}"}, battle=True),
    "policy": Panel(0x0807822C, _policy, owned, {16: "".join(
        "%s{%d}投資{%d}担当{%d}{%d}" % (word, *run(at * 4, 4)) for at, word in enumerate(("開発", "治水", "商業", "技術")))}),
    "works of a city": Panel(0x08091DD8, _works, lambda _state: [], {0: "", 4: "{0}{1}{2}", 5: "{0}{1}{2}{3}", 8: "{0}{1}{2}{3}{6}"}),
    "treasure": Panel(0x08060274, _treasure, lambda _state: [(slot,) for slot in range(24)], {
        count: "{%d}" % (count - 1) + "".join("{%d}" % at for at in range(count - 1)) for count in range(1, 6)}, args=lambda _s, a: (bytes(4), *a, 2, 1)),
    "treasures of an officer": Panel(0x0801C5A4, _treasures, _with_treasures, {
        count: "".join("{%d}" % at for at in range(1, count)) for count in range(2, 8)}, args=lambda _s, a: (*a, 0x0201C770, 0xFF, 0)),
    "event on the map": Panel(0x080C5174, _event, lambda _state: [(event,) for event in range(1, 7)], {
        count: "".join("{%d}" % at for at in range(count)) for count in range(1, 45)}),
    "card of a saved game": Panel(0x08075C5C, _card, lambda _state: [], {7: "{0}{1}{2}{3}{4}{5}{6}"}),
    "card of a saved game on the map": Panel(0x0807584C, _card, lambda _state: [], {
        5: "セーブデータ{3}{0}年{1}月君主{4}レベル{2}", 6: "セーブデータ{3}{0}年{1}月{4}{5}レベル{2}"}),
    "terms of a talk": Panel(0x080B5E14, lambda state, own: _talk_lines(state, lambda talk: talk.terms_080b5e14(own)), lambda _state: [(0,), (1,)], {
        2: "{0}{1}"}, args=lambda _s, a: (1, *a), printed=True),
    "other side of a talk": Panel(0x080B59DC, lambda state, *args: _speaker(state, False, *args), lambda _state: [], {3: "{1}"}, args=_speaker_args),
    "adviser in a talk": Panel(0x080B5BAC, lambda state, *args: _speaker(state, True, *args), lambda _state: [], {0: "", 3: "{1}"}, args=_speaker_args),
    "aid in a talk": Panel(0x080B5D5C, lambda state, asked: _talk_lines(state, lambda talk: talk.aid_080b5d5c(bool(asked))), lambda _state: [(0,), (1,)], {
        1: "{0}", 2: "{0}{1}"}, args=lambda _s, a: (1, *a), printed=True),
    "officers of a new army": Panel(0x080B7C6C, lambda state: _menu(_asked(lambda: army_editor._pick_commander_cell(state))), lambda _state: [()], {
        15: "".join("第%d部隊大将{%d}第%d部隊副将{%d}第%d部隊副将{%d}" % (
            row + 1, row * 3, row + 1, row * 3 + 1, row + 1, row * 3 + 2) for row in range(5)) + "決定"}, args=lambda _s, _a: (0x02022130, 0), printed=True),
    "seats of an army without a list": Panel(0x080B7C6C, _seats_of_army, lambda _state: [()], {
        15: "".join("第%d部隊大将{%d}第%d部隊副将{%d}第%d部隊副将{%d}" % (
            row + 1, row * 3, row + 1, row * 3 + 1, row + 1, row * 3 + 2) for row in range(5))}, args=lambda _s, _a: (0x02022130, 0), printed=True),
    "units of a new army": Panel(0x080B7A04, _units_of_army, lambda _state: [()], {
        21: "兵数・兵科を選んで下さい残り兵士{16}騎兵{17}弩兵{18}強弩{19}連弩{20}" + "".join(
            "第%d部隊{%d}兵数{%d}第%d部隊{%d}兵科{%d}" % (row + 1, row * 3, row * 3 + 1, row + 1, row * 3, row * 3 + 2) for row in range(5))},
        args=lambda _s, _a: (0x02022130, 0), printed=True),
    "ruler of a new game": Panel(0x0808A560, _ruler_card, lambda _state: [], {
        count: "{%d}{%d}%s{%d}" % (count - 3, count - 2, "".join("{%d}" % at for at in range(count - 3)), count - 1) for count in range(4, 47)}, printed=True),
    "rulers of a new game": Panel(0x08088444, _rulers_of_page, lambda _state: [], {
        count: "".join("{%d}" % at for at in range(1, count)) for count in range(2, 10)}, args=lambda _s, _a: (0,), printed=True),
    "settings of a new game": Panel(0x0808A084, _settings, lambda _state: [()], {
        count: "".join("{%d}" % at for at in range(count)) for count in range(7, 15)}, printed=True),
    "new ruler": Panel(0x080871C8, lambda state, officer: join_texts("\n", setup_menus._page_080871c8(state, officer)), lambda _state: [], {
        9: "{0}{1}{2}{6}統率{3}武力{7}知力{4}政治{8}魅力{5}"}),
    "officers of a new ruler": Panel(0x08087B6C, lambda state, place, *rulers: _page(state, _asked(
        lambda: setup_menus._is_content_08087b6c(_setup(state, *rulers), place))).rpartition("\n")[0], lambda _state: [], {4: "{0}{1}{2}{3}", 5: "{0}{1}{2}{3}{4}"},
        args=lambda _s, a: a[:1], printed=True),
    "fighters": Panel(0x0804ED08, _fighters, lambda _state: [], {1: "{0}", 3: "{0}{1}{2}", 5: "{0}{1}{2}{3}{4}"}, args=_fighters_args, battle=True),
    "unit": Panel(0x080BD250, _unit_sheet, _units_of_battle, {
        count: "{0}{1}{6}{5}兵{2}訓練{3}士気{4}" + "配下" * (count > 8) + "".join("{%d}" % at for at in (*range(7, count - 1), *range(6, count - 1)))
        for count in range(8, 13)}, args=_unit_args, battle=True, printed=True),
    "unit that acts by itself": Panel(
        0x08023354, lambda state, officer: _kept(state, lambda: battle_loop._strategy_heading(state, officer)), _units_of_battle, {1: "{0}"},
        args=lambda _s, _a: (), battle=True),
    "taking a unit back": Panel(0x0804C594, _taking_back, _units_of_battle, {2: "{0}"}, battle=True, printed=True),
    "officers": Panel(0x080AD67C, officer_list, lambda state: [tuple(known(state)[first:first + 25]) for first in range(0, len(known(state)), 25)], cells="officers", columns=run(0, 14)),
    "officers of a caller": Panel(0x080AD67C, list_of_call, lambda _state: [], cells="officers"),
    "rulers": Panel(0x080C2EC0, ruler_list, lambda state: [tuple(force for force in range(25) if ruler(state, force) != NONE)], cells="rulers", columns=(0, 1, 2, 4)),
    "cities": Panel(0x080C3DE0, city_list, lambda _state: [tuple(CITIES)], cells="cities", columns=run(0, 16)),
}


def differences(state: Any, one: Panel, args: tuple[int, ...], fields: tuple[Any, ...]) -> list[str]:
    """What the command line prints otherwise than the ROM's fields say."""
    shown = one.show(state, *args)
    if not one.cells:
        shown = one.drawn(shown)
    if one.cells:
        mine, theirs = ([[cell for cell in map(plain, row) if cell not in ("", "----")] for row in rows] for rows in (shown, fields))
        return ["row %d: ROM %s, command line %s" % (args[at], their, my) for at, (their, my) in enumerate(zip(theirs, mine)) if their != my] + (
            [] if len(theirs) == len(mine) else ["%d rows, command line %d" % (len(theirs), len(mine))])
    if len(fields) not in one.forms:
        return ["no form for %d fields; command line %s" % (len(fields), plain(shown))]
    wanted = plain(one.forms[len(fields)].format(*fields))
    return [] if wanted == plain(shown) else ["ROM  %s" % wanted, "line %s" % plain(shown)]

# ---- the recorded rows ----------------------------------------------------------------------------------------------
# "= recipe", then "panel | arguments | fields in the order of drawing"; "." is an empty field, " / " stands between the rows of a list.
ROM_ROWS = '''
= 0; date 215 10; half 31 26 10000; half 31 12 999; half 31 22 999; half 31 16 10000; byte 31 19 1; byte 31 1f 9; byte 31 1e 99; byte 31 1a 10; now 0 31
city window 1 | 1 | 公孫瓚 公孫瓚 ---- 77000 26 2600 42 5500 24 65 21
city window 1 | 31 | 劉繇 劉繇 ---- 136000 1 999 10 5200 68 99 32
city window 2 | 1 | 公孫瓚 公孫瓚 ---- 3 120 0 60 0 40
city window 2 | 31 | 劉繇 劉繇 ---- 2 10000 0 36 1 9
city window 3 | 1 | 公孫瓚 公孫瓚 ---- 20 60 0 0 0 0
city window 3 | 31 | 劉繇 劉繇 ---- 999 10000 0 0 0 0
city window 4 | 1 | 公孫瓚 公孫瓚 ---- 2600 5500 2822 560 1170 780
city window 4 | 31 | 劉繇 劉繇 ---- 999 5200 3347 30100 12 40150
date and city | 1 | 215 10 北平
date and city | 31 | 215 10 寿春
turn |  | 215 10 劉繇
city page | 31 0 0 | ｼﾞｭｼｭﾝ 寿春 劉繇 劉繇 ---- ---- --- ------ ---- ---- ---- ---- ---- ---- ---- ----
city page | 31 1 1 | ｼﾞｭｼｭﾝ 寿春 劉繇 劉繇 ---- ---- ---- 1 ---- ---- 0 0 ---- ---- 0 2 ---- 0
city page | 1 0 0 | ﾎｸﾍｲ 北平 公孫瓚 公孫瓚 ---- ---- 15 ------ ---- ---- ---- ---- ---- ---- ---- ----
officer page | 54 0 0 | ｺｳｿﾝｻﾝ 公孫瓚 北平 君主 良好 --- --- 62 --- --- --- --- --- --- ---
officer page | 154 4 0 | ﾘｭｳﾖｳ 劉繇 寿春 君主 良好 未-- ---- 64 19 54 --- 15 23 40 ---
officer page, skills | 54 5 1 | ｺｳｿﾝｻﾝ 公孫瓚 北平 君主 未-- ---- 無 無 無 無 無 有 有 有 無 無 有 有 無 有 無 有 無 無 有 無 無 無 無 無
officer page, skills | 154 5 1 | ﾘｭｳﾖｳ 劉繇 寿春 君主 未-- ---- 無 無 無 無 無 有 無 無 無 無 無 無 無 無 有 無 無 無 無 無 無 無 有 無
goods to move | 31 | 999 5200 10000 999 0 0 10000 0 0
conscription | 31 | 136000 999 5200 10000 36 9 99
training | 31 | 10000 36 9
manufacture | 31 | 999 32 999 0 0 0 0
alms | 31 | 5200 99
terms | 31 | 999 5200 10000 999 0 0 0 0
market | 31 | 相場 255 255 255 255 255 999 5200
reward | 31 | 999 2
officers | 44 54 75 154 163 | 厳綱 一般 75 52 1 55 68 49 36 39 × × × × / 公孫瓚 君主 --- 62 --- 67 81 67 66 59 × ○ ○ × / 蒋欽 在野 --- 47 --- 70 79 68 50 67 × × ○ ○ / 劉繇 君主 --- 64 --- 19 15 40 54 23 × × × × / 張英 一般 80 61 1 59 71 47 42 55 ○ × × ×
rulers | 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 21 22 23 24 | 劉繇 --- ------ 寿春 / 袁術 10 ------ 宛 / 袁紹 10 ------ 南皮 / 董卓 25 ------ 洛陽 / 王朗 25 ------ 会稽 / 劉表 10 ------ 襄陽 / 曹操 15 ------ 陳留 / 劉備 10 ------ 平原 / 孫堅 15 ------ 長沙 / 韓馥 10 ------ 鄴 / 喬瑁 15 ------ 濮陽 / 劉焉 10 ------ 成都 / 公孫瓚 15 ------ 北平 / 厳白虎 30 ------ 呉 / 馬騰 10 ------ 西涼 / 孔伷 10 ------ 譙 / 孔融 20 ------ 北海 / 陶謙 30 ------ 徐州 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 0 1 31 | 襄平 . 100 300 63000 21 44 22 25 0 0 0 0 0 40 1 / 北平 公孫瓚 2600 5500 77000 26 42 24 21 120 60 40 3 0 65 0 / 寿春 劉繇 999 5200 136000 1 10 68 32 10000 36 9 2 0 99 1
heading of a council | 1 6 14 | 曹操との同盟
heading of a council | 0 6 14 | 天水との戦争
matter of a talk | 0 14 6 255 65535 3 154 | 同盟3年 曹操 劉繇
matter of a talk | 1 14 6 5 65535 0 154 | 要請:共同作戦 曹操 劉繇
matter of a talk | 2 14 6 255 65535 0 154 | 進物 曹操 劉繇
matter of a talk | 3 14 6 255 65535 0 154 | 要請:降伏勧告 曹操 劉繇
matter of a talk | 5 14 6 255 197 0 154 | 要請:張飛 曹操 劉繇
matter of a talk | 6 14 6 5 65535 0 154 | 要請:侵略要請 曹操 劉繇
matter of a talk | 7 14 6 255 65535 0 154 | 要請:援助 曹操 劉繇
matter of a talk | 2 255 22 255 65535 0 154 | 進物 羌王 劉繇
matter of a talk | 6 255 22 14 65535 0 154 | 要請:天水侵攻 羌王 劉繇
officers of a caller | 0x08094680 44 54 75 | 厳綱 39 / 公孫瓚 59 / 蒋欽 67
officers of a caller | 0x080949D2 44 54 75 | 厳綱 55 68 / 公孫瓚 67 81 / 蒋欽 70 79
officers of a caller | 0x080929BA 44 54 75 | 厳綱 / 公孫瓚 / 蒋欽
officers of a caller | 0x0804F0AE 44 54 75 163 | 厳綱 55 68 × × × × / 公孫瓚 67 81 × ○ ○ × / 蒋欽 70 79 × × ○ ○ / 張英 59 71 ○ × × ×
officers of a caller | 0x080965B4 44 54 75 163 | 厳綱 一般 75 / 公孫瓚 君主 --- / 蒋欽 在野 --- / 張英 一般 80
officers of a caller | 0x080A47F8 44 163 | 厳綱 49 39 / 張英 47 55
duel | 197 220 154 220 | 張飛 99 劉繇 15 64 64
duel | 154 1 197 3 | 劉繇 15 張飛 99 0 0
duel | 54 4 44 219 | 公孫瓚 81 厳綱 68 1 63
= 1; date 223 6; leaves 5; half 5 10 9; half 5 22 10; half 5 12 10000; half 5 26 9999; byte 5 1b 99; byte 5 19 50; byte 5 1c 50; byte 5 1e 1; now 4 5
city window 1 | 10 | 曹操 曹操 郭嘉 619000 55 4200 41 7900 58 55 56
city window 2 | 10 | 曹操 曹操 郭嘉 13 226 0 70 1 50
city window 3 | 10 | 曹操 曹操 郭嘉 50 50 25 0 0 0
city window 4 | 10 | 曹操 曹操 郭嘉 4200 7900 5014 2178 2934 3304
date and city | 10 | 223 6 洛陽
turn |  | 223 6 王朗
city page | 5 1 0 | ﾍｲｹﾞﾝ 平原 空白地 900 50 10000 41 7600 99 1 50
city page | 5 2 1 | ﾍｲｹﾞﾝ 平原 空白地 96 6 15 52 0 0 45 9999 0 0 10 0
city page | 10 1 0 | ﾗｸﾖｳ 洛陽 曹操 曹操 郭嘉 荀彧 20 ------ 619000 55 4200 41 7900 58 55 56
officer page | 21 3 0 | ｶｸｶ 郭嘉 洛陽 軍師 良好 未-- ---- 53 42 92 --- 27 89 99 1
officer page | 148 4 0 | ﾄｳｼｮｳ 董昭 平原 在野 良好 ---- ---- 51 49 77 --- 52 60 63 ---
officer page, skills | 21 5 1 | ｶｸｶ 郭嘉 洛陽 軍師 未-- ---- 有 有 有 有 有 有 有 無 有 無 無 無 無 無 無 有 無 無 有 有 無 有 無 有
officer page, skills | 148 5 1 | ﾄｳｼｮｳ 董昭 平原 在野 ---- ---- 無 無 有 無 無 無 有 無 有 無 無 無 無 無 無 有 無 無 無 無 無 無 無 無
goods to move | 5 | 10000 7600 96 10 15 0 9999 0 0
officers | 11 21 99 148 197 | 王粲 未発 100 46 1 29 26 82 85 69 × × × × / 郭嘉 軍師 92 53 1 42 27 99 92 89 × × × × / 曹操 君主 --- 68 --- 99 98 95 102 98 ○ × ○ × / 董昭 在野 --- 51 --- 49 52 63 77 60 × × × × / 呂翔 在野 --- 59 --- 67 77 22 17 42 × ○ × ×
cities | 1 5 10 | 北平 公孫瓚 2800 6000 85000 30 44 27 22 152 65 40 2 0 60 0 / 平原 . 10000 7600 900 50 41 99 50 96 52 45 0 0 1 6 / 洛陽 曹操 4200 7900 619000 55 41 58 56 226 70 50 13 0 55 1
heading of a council | 1 4 10 | 王朗との同盟
heading of a council | 0 255 5 | 平原との戦争
= 2; date 232 9; leaves 2 99; half 2 10 99; half 2 26 30000; half 2 22 10; half 2 12 9999; byte 2 1e 9; byte 2 20 1; byte 2 2a 1; byte 2 1c 10; now 3 2
city window 1 | 12 | 曹操 毛玠 賈詡 310000 79 8100 36 12400 77 55 75
city window 2 | 12 | 曹操 毛玠 賈詡 4 126 0 73 1 50
city window 3 | 12 | 曹操 毛玠 賈詡 50 90 30 0 0 0
city window 4 | 12 | 曹操 毛玠 賈詡 8100 12400 4573 828 3995 1204
date and city | 12 | 232 9 長安
turn |  | 232 9 袁紹
city page | 2 2 0 | ﾀﾞｲｹﾝ 代県 空白地 9900 26 9999 46 4700 25 9 10
city page | 2 3 1 | ﾀﾞｲｹﾝ 代県 空白地 70 1 0 1 0 0 33 30000 0 0 10 1
city page | 12 2 0 | ﾁｮｳｱﾝ 長安 曹操 毛玠 賈詡 ---- 75 ------ 310000 79 8100 36 12400 77 55 75
officer page | 4 4 0 | ｴﾝｷ 袁煕 代県 在野 良好 ---- ---- 65 70 64 --- 54 53 65 ---
officer page, skills | 4 5 1 | ｴﾝｷ 袁煕 代県 在野 ---- ---- 無 無 無 無 無 無 無 無 無 有 無 無 無 有 無 無 無 無 有 無 無 有 無 無
goods to move | 2 | 9999 4700 70 10 0 0 30000 0 1
officers | 4 18 166 | 袁煕 在野 --- 65 --- 70 54 65 64 53 ○ × × × / 賈逵 一般 68 58 1 59 54 64 73 69 × × × × / 毛玠 太守 75 71 1 48 63 47 78 55 × × × ○
cities | 2 12 | 代県 . 9999 4700 9900 26 46 25 10 70 1 33 0 0 9 1 / 長安 毛玠 8100 12400 310000 79 36 77 75 126 73 50 4 0 55 1
= 3; date 214 10; captive 18 28; half 28 16 10; half 28 14 30000; half 28 12 99; half 28 26 1; byte 28 20 1; byte 28 1a 10; byte 28 1e 99; byte 28 2a 10; now 3 28
city window 1 | 18 | 曹操 曹丕 司馬懿 544000 59 9100 65 11300 66 72 69
city window 1 | 28 | 韓玄 韓玄 ---- 351000 55 99 10 30000 51 99 33
city window 2 | 18 | 曹操 曹丕 司馬懿 5 342 0 79 0 56
city window 2 | 28 | 韓玄 韓玄 ---- 3 10 1 1 0 50
city window 3 | 18 | 曹操 曹丕 司馬懿 100 100 60 0 0 0
city window 3 | 28 | 韓玄 韓玄 ---- 30 1 30 0 0 10
city window 4 | 18 | 曹操 曹丕 司馬懿 9100 11300 5360 1626 4025 2318
city window 4 | 28 | 韓玄 韓玄 ---- 99 30000 3641 330 1632 540
date and city | 18 | 214 10 許昌
date and city | 28 | 214 10 長沙
turn |  | 214 10 韓玄
city page | 28 3 0 | ﾁｮｳｻ 長沙 韓玄 韓玄 ---- ---- --- ------ 351000 55 99 10 30000 51 99 33
city page | 28 4 1 | ﾁｮｳｻ 長沙 韓玄 韓玄 ---- ---- 10 0 30 1 1 0 50 1 0 3 30 10
city page | 18 3 0 | ｷｮｼｮｳ 許昌 曹操 曹丕 司馬懿 司馬朗 30 ------ 544000 59 9100 65 11300 66 72 69
officer page | 1 1 0 | ｼｮｳｻｲ 蒋済 許昌 一般 良好 --- --- 23 --- --- --- --- --- --- 1
officer page | 38 2 0 | ｷﾞｴﾝ 魏延 長沙 将軍 良好 --- --- 39 --- --- --- --- --- --- 1
officer page, skills | 1 5 1 | ｼｮｳｻｲ 蒋済 許昌 一般 未-- ---- 無 有 有 有 有 無 有 無 有 無 無 無 無 無 無 有 無 無 無 無 無 無 無 無
officer page, skills | 38 5 1 | ｷﾞｴﾝ 魏延 長沙 将軍 未-- ---- 無 無 無 無 無 無 無 有 無 無 有 有 無 有 有 無 無 無 無 無 無 無 有 無
goods to move | 28 | 99 30000 10 30 30 0 1 0 10
conscription | 28 | 351000 99 30000 10 1 50 99
training | 28 | 10 1 50
manufacture | 28 | 99 33 30 30 0 0 10
alms | 28 | 30000 99
terms | 28 | 99 30000 1 30 30 0 0 10
market | 28 | 相場 255 255 255 255 255 99 30000
reward | 28 | 99 3
officers | 1 29 38 100 151 | 蒋済 一般 76 23 1 30 26 82 70 51 × × × × / 韓玄 君主 --- 63 --- 34 52 34 30 19 ○ × × × / 魏延 将軍 68 39 1 80 94 45 35 41 × ○ ○ × / 曹丕 太守 95 27 1 76 75 64 80 77 × × ○ × / 董昭 捕虜 --- 42 --- 49 52 63 77 60 × × × ×
rulers | 0 1 2 3 4 5 6 7 8 9 21 22 23 24 | 曹操 30 ------ 襄陽 / 劉備 30 ------ 江夏 / 孫権 35 ------ 建業 / 韓玄 --- ------ 長沙 / 劉璋 25 ------ 成都 / 馬騰 35 ------ 西涼 / 張魯 30 ------ 漢中 / 金旋 30 ------ 武陵 / 趙範 30 ------ 桂陽 / 劉度 40 ------ 零陵 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 3 18 28 | 晋陽 韓遂 3700 5900 94000 24 46 30 30 81 70 52 2 0 42 1 / 許昌 曹丕 9100 11300 544000 59 65 66 69 342 79 56 5 0 72 0 / 長沙 韓玄 99 30000 351000 55 10 51 33 10 1 50 3 1 99 0
= 4; date 214 11; player 0; charge 14 1; half 14 16 100; half 14 14 1000; half 14 10 30000; half 14 24 9; byte 14 2a 50; byte 14 20 99; byte 14 1f 1; byte 14 19 9; now 0 14
city window 1 | 14 | 曹丕 曹洪 ---- 3000000 9 3700 67 1000 39 48 37
city window 1 | 23 | 曹丕 文聘 ---- 660000 72 6900 50 9400 73 65 57
city window 2 | 14 | 曹丕 曹洪 ---- 2 100 0 99 0 1
city window 2 | 23 | 曹丕 文聘 ---- 5 142 0 67 0 65
city window 3 | 14 | 曹丕 曹洪 ---- 80 60 9 0 0 50
city window 3 | 23 | 曹丕 文聘 ---- 40 100 60 0 0 0
city window 4 | 14 | 曹丕 曹洪 ---- 3700 1000 2906 600 469 900
city window 4 | 23 | 曹丕 文聘 ---- 6900 9400 5844 1026 5184 1518
date and city | 14 | 214 11 委任軍事天水
date and city | 23 | 214 11 襄陽
turn |  | 214 11 曹丕
city page | 14 4 0 | ﾃﾝｽｲ 天水 委任軍事 曹丕 曹洪 ---- ---- --- ------ 3000000 9 3700 67 1000 39 48 37
city page | 14 5 1 | ﾃﾝｽｲ 天水 委任軍事 曹丕 曹洪 ---- ---- 100 0 9 99 0 0 1 60 0 2 80 50
city page | 23 4 0 | ｼﾞｮｳﾖｳ 襄陽 曹丕 文聘 ---- 韓嵩 --- ------ 660000 72 6900 50 9400 73 65 57
officer page | 82 4 0 | ｿｳｺｳ 曹洪 天水 太守 良好 未-- ---- 45 76 42 92 75 70 45 1
officer page | 146 2 0 | ﾌﾞﾝﾍﾟｲ 文聘 襄陽 太守 良好 --- --- 36 --- --- --- --- --- --- 1
officer page, skills | 82 5 1 | ｿｳｺｳ 曹洪 天水 太守 未-- ---- 無 無 無 無 無 無 無 有 無 無 有 有 無 有 有 無 無 無 無 無 無 無 有 無
officer page, skills | 146 5 1 | ﾌﾞﾝﾍﾟｲ 文聘 襄陽 太守 未-- ---- 無 無 無 無 無 無 無 有 無 無 無 有 有 無 有 無 無 無 無 無 無 無 有 無
goods to move | 14 | 3700 1000 100 80 9 0 60 0 50
conscription | 14 | 3000000 3700 1000 100 99 1 48
training | 14 | 100 99 1
manufacture | 14 | 3700 37 80 9 0 0 50
alms | 14 | 1000 48
terms | 14 | 3700 1000 60 80 9 0 0 50
market | 14 | 相場 255 255 255 255 255 3700 1000
reward | 14 | 3700 2
officers | 13 22 38 82 146 | 蒯良 一般 82 59 1 41 31 85 82 64 × × × × / 郭淮 将軍 84 27 1 79 72 67 65 54 ○ ○ × × / 姜維 未発 100 12 1 89 91 95 86 85 ○ ○ ○ × / 曹洪 太守 92 45 1 76 75 45 42 70 × ○ ○ × / 文聘 太守 79 36 1 77 84 23 15 56 × × ○ ○
cities | 4 14 23 | 南皮 張燕 4900 8000 477000 61 48 63 55 150 60 60 1 0 65 0 / 天水 曹洪 3700 1000 3000000 9 67 39 37 100 99 1 2 0 48 0 / 襄陽 文聘 6900 9400 660000 72 50 73 57 142 67 65 5 0 65 0
turn of a ruler without a city |  |
= 5; date 194 7; player 0; charge 4 2; half 4 22 10000; half 4 16 9999; half 4 10 99; half 4 14 9999; byte 4 19 99; byte 4 1c 99; byte 4 1e 10; byte 4 1b 1; now 0 4
city window 1 | 4 | 曹叡 田疇 ---- 9900 99 5000 50 9999 1 10 99
city window 1 | 28 | 孫権 虞翻 ---- 385000 60 3200 48 6700 55 65 40
city window 2 | 4 | 曹叡 田疇 ---- 2 9999 0 70 0 50
city window 2 | 28 | 孫権 虞翻 ---- 3 85 0 61 0 62
city window 3 | 4 | 曹叡 田疇 ---- 10000 40 60 0 0 0
city window 3 | 28 | 孫権 虞翻 ---- 80 20 60 0 0 0
city window 4 | 4 | 曹叡 田疇 ---- 5000 9999 2313 30197 7080 40296
city window 4 | 28 | 孫権 虞翻 ---- 3200 6700 3920 555 2850 790
date and city | 4 | 194 7 委任内政南皮
date and city | 28 | 194 7 長沙
turn |  | 194 7 曹叡
city page | 4 5 0 | ﾅﾝﾋﾟ 南皮 委任内政 曹叡 田疇 ---- ---- --- ------ 9900 99 5000 50 9999 1 10 99
city page | 4 0 1 | ﾅﾝﾋﾟ 南皮 委任内政 曹叡 田疇 ---- ---- ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
city page | 28 5 0 | ﾁｮｳｻ 長沙 孫権 虞翻 ---- ---- 45 ------ 385000 60 3200 48 6700 55 65 40
officer page | 4 4 0 | ｲﾝﾀﾞｲﾓｸ 尹大目 南皮 一般 良好 未-- ---- 65519 50 65 77 61 40 72 1
officer page, skills | 4 5 1 | ｲﾝﾀﾞｲﾓｸ 尹大目 南皮 一般 未-- ---- 有 無 無 無 有 無 無 有 無 無 無 無 無 無 無 有 無 無 無 無 無 有 無 無
goods to move | 4 | 5000 9999 9999 10000 60 0 40 0 0
conscription | 4 | 9900 5000 9999 9999 70 50 10
training | 4 | 9999 70 50
manufacture | 4 | 5000 99 10000 60 0 0 0
alms | 4 | 9999 10
terms | 4 | 5000 9999 40 10000 60 0 0 0
market | 4 | 相場 255 255 255 255 255 5000 9999
reward | 4 | 5000 2
officers | 4 38 91 108 | 尹大目 一般 77 65519 1 50 61 72 65 40 × × × × / 虞翻 太守 81 30 1 30 44 77 81 74 × × × × / 張温 一般 77 5 1 26 20 59 69 60 × × × × / 田疇 太守 72 20 1 72 73 47 59 76 × × × ×
cities | 4 5 28 | 南皮 田疇 5000 9999 9900 99 50 1 99 9999 70 50 2 0 10 0 / 平原 王基 4600 7000 440000 60 48 62 45 91 71 51 1 0 60 0 / 長沙 虞翻 3200 6700 385000 60 48 55 40 85 61 62 3 0 65 0
= 0; date 276 3; roves 5; purse 5 1000 9 10000 50 60; half 26 26 10; half 26 24 10; half 26 10 10; half 26 16 1; byte 26 1e 1; byte 26 1b 1; byte 26 1c 99; byte 26 1a 99; now 5 26
city window 1 | 10 | 董卓 董卓 李儒 725000 76 5600 28 9700 78 50 72
city window 2 | 10 | 董卓 董卓 李儒 13 306 0 66 0 36
city window 3 | 10 | 董卓 董卓 李儒 80 80 50 0 0 0
city window 4 | 10 | 董卓 董卓 李儒 5600 9700 4299 2268 3420 3324
date and city | 10 | 276 3 洛陽
turn |  | 276 3 劉表
city page | 26 0 0 | ｺｳﾘｮｳ 江陵 空白地 ---- ---- ---- ---- ---- ---- ---- ----
city page | 26 1 1 | ｺｳﾘｮｳ 江陵 空白地 ---- 1 ---- ---- 0 0 ---- ---- 0 0 ---- 0
city page | 10 0 1 | ﾗｸﾖｳ 洛陽 董卓 董卓 李儒 ---- ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
officer page | 63 3 0 | ｻｲﾎﾞｳ 蔡瑁 江陵 在野 良好 ---- ---- 121 85 74 --- 72 55 68 ---
officer page, skills | 63 5 1 | ｻｲﾎﾞｳ 蔡瑁 江陵 在野 ---- ---- 無 有 無 無 有 無 無 無 無 有 無 無 有 有 無 無 無 無 無 無 無 無 有 有
goods to move | 26 | 3900 5600 1 30 10 0 10 0 0
force without a city | 26 | 空白地 劉表 1000 9 10000 4
officers | 10 63 122 | 王允 一般 61 139 1 57 39 69 85 67 × × × × / 蔡瑁 在野 --- 121 --- 85 72 68 74 55 ○ × × ○ / 董卓 君主 --- 137 --- 78 97 55 47 46 ○ × ○ ×
rulers | 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 21 22 23 24 | 劉繇 10 ------ 寿春 / 袁術 20 ------ 宛 / 袁紹 15 ------ 南皮 / 董卓 20 ------ 洛陽 / 王朗 25 ------ 会稽 / 劉表 --- ------ 襄陽 / 曹操 15 ------ 陳留 / 劉備 5 ------ 平原 / 孫堅 20 ------ 長沙 / 韓馥 10 ------ 鄴 / 喬瑁 20 ------ 濮陽 / 劉焉 15 ------ 成都 / 公孫瓚 15 ------ 北平 / 厳白虎 20 ------ 呉 / 馬騰 10 ------ 西涼 / 孔伷 10 ------ 譙 / 孔融 15 ------ 北海 / 陶謙 30 ------ 徐州 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 6 10 26 | 鄴 韓馥 3900 7200 188000 59 39 51 38 114 50 36 3 0 66 0 / 洛陽 董卓 5600 9700 725000 76 28 78 72 306 66 36 13 0 50 0 / 江陵 . 3900 5600 1000 60 99 1 99 1 48 26 0 0 1 1
= 1; date 204 8; pact 6 5 24; relation 6 11 50; relation 6 1 0; half 10 26 30000; half 10 22 9; half 10 14 30000; half 10 12 30000; byte 10 2a 10; byte 10 1b 9; byte 10 19 50; byte 10 1c 99; now 6 10
city window 1 | 10 | 曹操 曹操 郭嘉 619000 50 30000 41 30000 9 55 99
city window 1 | 21 | 袁術 袁術 ---- 401000 56 7200 60 8600 62 65 61
city window 2 | 10 | 曹操 曹操 郭嘉 13 226 0 70 1 50
city window 2 | 21 | 袁術 袁術 ---- 5 214 0 48 1 40
city window 3 | 10 | 曹操 曹操 郭嘉 9 30000 25 0 0 10
city window 3 | 21 | 袁術 袁術 ---- 40 60 40 0 0 0
city window 4 | 10 | 曹操 曹操 郭嘉 30000 30000 3309 2178 2700 3304
city window 4 | 21 | 袁術 袁術 ---- 7200 8600 4571 1092 3080 1556
date and city | 10 | 204 8 洛陽
date and city | 21 | 204 8 宛
turn |  | 204 8 曹操
city page | 10 1 0 | ﾗｸﾖｳ 洛陽 曹操 曹操 郭嘉 荀彧 --- ------ 619000 50 30000 41 30000 9 55 99
city page | 10 2 1 | ﾗｸﾖｳ 洛陽 曹操 曹操 郭嘉 荀彧 226 1 25 70 0 0 50 30000 0 13 9 10
city page | 21 1 1 | ｴﾝ 宛 袁術 袁術 ---- ---- ---- 1 ---- ---- 0 0 ---- ---- 0 5 ---- 0
officer page | 6 0 0 | ｴﾝｼﾞｭﾂ 袁術 宛 君主 良好 --- --- 50 --- --- --- --- --- --- ---
officer page | 21 3 0 | ｶｸｶ 郭嘉 洛陽 軍師 良好 未-- ---- 34 42 92 --- 27 89 99 1
officer page, skills | 6 5 1 | ｴﾝｼﾞｭﾂ 袁術 宛 君主 未-- ---- 無 無 無 無 無 有 無 無 無 無 無 無 無 有 無 有 無 無 無 無 無 無 無 無
officer page, skills | 21 5 1 | ｶｸｶ 郭嘉 洛陽 軍師 未-- ---- 有 有 有 有 有 有 有 無 有 無 無 無 無 無 無 有 無 無 有 有 無 有 無 有
goods to move | 10 | 30000 30000 226 9 25 0 30000 0 10
conscription | 10 | 619000 30000 30000 226 70 50 55
training | 10 | 226 70 50
manufacture | 10 | 30000 99 9 25 0 0 10
alms | 10 | 30000 55
terms | 10 | 30000 30000 30000 9 25 0 0 10
market | 10 | 相場 255 255 255 255 255 30000 30000
reward | 10 | 30000 13
officers | 4 6 21 34 71 99 | 袁胤 一般 92 41 1 27 24 60 63 65 × × × × / 袁術 君主 --- 50 --- 100 63 67 61 100 × × × × / 郭嘉 軍師 92 34 1 42 27 99 92 89 × × × × / 韓暹 在野 --- 45 --- 52 56 40 29 47 × × × × / 司馬朗 未発 100 33 1 24 38 67 86 51 × × × × / 曹操 君主 --- 49 --- 99 98 95 102 98 ○ × ○ ×
rulers | 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 21 22 23 24 | 劉繇 30 ------ 寿春 / 袁術 0 ------ 宛 / 袁紹 40 ------ 南皮 / 李傕 60 ------ 長安 / 王朗 10 ------ 会稽 / 劉表 20 2年 襄陽 / 曹操 --- ------ 洛陽 / 劉備 20 ------ 下邳 / 孫策 30 ------ 廬江 / 呂布 60 ------ 濮陽 / 張魯 25 ------ 漢中 / 劉璋 50 ------ 成都 / 公孫瓚 40 ------ 北平 / 厳白虎 30 ------ 呉 / 馬騰 20 ------ 西涼 / 孔融 10 ------ 北海 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 7 10 21 | 北海 孔融 3600 4900 92000 37 85 34 37 98 48 36 1 0 66 0 / 洛陽 曹操 30000 30000 619000 50 41 9 99 226 70 50 13 0 55 1 / 宛 袁術 7200 8600 401000 56 60 62 61 214 48 40 5 0 65 1
= 2; date 221 3; report 5 10 0; half 10 28 30000; half 10 16 99; half 10 10 99; half 10 22 1; byte 10 1c 50; byte 10 1a 50; byte 10 20 1; byte 10 2a 9; now 5 10
city window 1 | 8 | 曹操 曹洪 ---- 181000 33 4000 61 6800 36 55 33
city window 1 | 10 | 曹操 張繍 ---- 9900 69 5300 50 8600 67 60 50
city window 2 | 8 | 曹操 曹洪 ---- 4 98 0 71 0 52
city window 2 | 10 | 曹操 張繍 ---- 3 99 0 1 0 56
city window 3 | 8 | 曹操 曹洪 ---- 40 80 0 0 0 0
city window 3 | 10 | 曹操 張繍 ---- 1 100 60 0 30000 9
city window 4 | 8 | 曹操 曹洪 ---- 4000 6800 3104 744 1782 1092
city window 4 | 10 | 曹操 張繍 ---- 5300 8600 4860 647 4100 946
date and city | 8 | 221 3 濮陽
date and city | 10 | 221 3 洛陽
turn |  | 221 3 馬騰
city page | 10 2 0 | ﾗｸﾖｳ 洛陽 曹操 張繍 ---- ---- 45 ------ 9900 69 5300 50 8600 67 60 50
city page | 10 3 1 | ﾗｸﾖｳ 洛陽 曹操 張繍 ---- ---- 99 0 60 1 0 30000 56 100 0 3 1 9
city page | 8 2 1 | ﾎﾞｸﾖｳ 濮陽 曹操 曹洪 ---- ---- 98 0 0 71 0 0 52 80 0 4 40 0
officer page | 44 2 0 | ｷｮﾕｳ 許攸 濮陽 一般 良好 --- --- 66 --- --- --- --- --- --- 1
officer page | 117 3 0 | ﾁｮｳｼｭｳ 張繍 洛陽 太守 良好 未-- ---- 67 68 49 --- 76 70 58 1
officer page, skills | 44 5 1 | ｷｮﾕｳ 許攸 濮陽 一般 未-- ---- 無 有 無 無 有 無 有 無 無 有 無 無 無 無 無 無 無 無 有 無 無 無 無 無
officer page, skills | 117 5 1 | ﾁｮｳｼｭｳ 張繍 洛陽 太守 未-- ---- 無 無 有 有 有 無 無 有 無 無 有 無 無 有 無 無 無 無 無 無 無 無 無 有
goods to move | 10 | 5300 8600 99 1 60 30000 100 0 9
conscription | 10 | 9900 5300 8600 99 1 56 60
training | 10 | 99 1 56
manufacture | 10 | 5300 50 1 60 30000 0 9
alms | 10 | 8600 60
terms | 10 | 5300 8600 100 1 60 30000 0 9
market | 10 | 相場 255 255 255 255 255 5300 8600
reward | 10 | 5300 3
officers | 23 44 96 117 | 郝昭 将軍 78 49 1 87 84 83 80 84 ○ × ○ × / 許攸 一般 70 66 1 50 46 62 77 42 ○ × × × / 曹洪 太守 92 52 1 76 75 45 42 70 × ○ ○ × / 張繍 太守 83 67 1 68 76 58 49 70 × ○ × ×
cities | 8 10 | 濮陽 曹洪 4000 6800 181000 33 61 36 33 98 71 52 4 0 55 0 / 洛陽 張繍 5300 8600 9900 69 50 67 50 99 1 56 3 0 60 0
= 3; date 260 3; works 29 3 0; half 29 16 10000; half 29 10 9; half 29 24 1000; half 29 22 1; byte 29 19 9; byte 29 1e 9; byte 29 1f 10; byte 29 2a 50; now 8 29
city window 1 | 11 | 曹操 曹真 ---- 148000 63 3600 45 5600 49 65 51
city window 1 | 29 | 趙範 趙範 ---- 900 9 3300 41 5600 39 9 40
city window 2 | 11 | 曹操 曹真 ---- 3 135 0 70 0 52
city window 2 | 29 | 趙範 趙範 ---- 2 10000 0 52 0 10
city window 3 | 11 | 曹操 曹真 ---- 0 60 30 0 0 0
city window 3 | 29 | 趙範 趙範 ---- 1 30 1000 0 0 50
city window 4 | 11 | 曹操 曹真 ---- 3600 5600 2981 705 2375 990
city window 4 | 29 | 趙範 趙範 ---- 3300 5600 1384 30100 306 40150
date and city | 11 | 260 3 弘農
date and city | 29 | 260 3 桂陽
turn |  | 260 3 趙範
city page | 29 3 0 | ｹｲﾖｳ 桂陽 趙範 趙範 ---- ---- --- ------ 900 9 3300 41 5600 39 9 40
city page | 29 4 1 | ｹｲﾖｳ 桂陽 趙範 趙範 ---- ---- 10000 0 1000 52 0 0 10 30 0 2 1 50
city page | 11 3 1 | ｺｳﾉｳ 弘農 曹操 曹真 ---- ---- 135 0 30 70 0 0 52 60 0 3 0 0
officer page | 175 1 0 | ﾎｳﾘｭｳ 鮑隆 桂陽 一般 良好 --- --- 90 --- --- --- --- --- --- 1
officer page, skills | 175 5 1 | ﾎｳﾘｭｳ 鮑隆 桂陽 一般 未-- ---- 無 無 無 無 無 無 無 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無 無 無
goods to move | 29 | 3300 5600 10000 1 1000 0 30 0 50
conscription | 29 | 900 3300 5600 10000 52 10 9
training | 29 | 10000 52 10
manufacture | 29 | 3300 40 1 1000 0 0 50
alms | 29 | 5600 9
terms | 29 | 3300 5600 30 1 1000 0 0 50
market | 29 | 相場 255 255 255 255 255 3300 5600
reward | 29 | 3300 2
officers | 15 96 126 175 | 賈逵 一般 75 86 1 59 54 64 73 69 × × × × / 曹真 太守 91 75 1 79 71 61 50 72 ○ × × ○ / 趙範 君主 --- 102 --- 48 50 53 58 41 ○ × × × / 鮑隆 一般 75 90 1 61 70 39 27 45 × × ○ ×
cities | 9 11 29 | 陳留 郝昭 3100 7100 233000 60 45 48 40 102 69 56 2 0 68 0 / 弘農 曹真 3600 5600 148000 63 45 49 51 135 70 52 3 0 65 0 / 桂陽 趙範 3300 5600 900 9 41 39 40 10000 52 10 2 0 9 0
= 4; date 236 6; half 28 26 60000; half 28 24 60000; half 28 22 60000; half 28 14 60000; byte 28 1e 100; byte 28 2a 100; byte 28 20 100; byte 28 1c 100; now 2 28
city window 1 | 12 | 曹丕 曹休 ---- 331000 81 9600 36 14200 80 68 71
city window 1 | 28 | 孫権 韓当 ---- 363000 56 3100 43 60000 52 100 100
city window 2 | 12 | 曹丕 曹休 ---- 5 182 0 64 0 64
city window 2 | 28 | 孫権 韓当 ---- 3 98 0 100 0 50
city window 3 | 12 | 曹丕 曹休 ---- 80 120 80 0 0 0
city window 3 | 28 | 孫権 韓当 ---- 60000 60000 60000 0 0 100
city window 4 | 12 | 曹丕 曹休 ---- 9600 14200 5667 1096 4097 1578
city window 4 | 28 | 孫権 韓当 ---- 3100 60000 4457 594 2520 842
date and city | 12 | 236 6 長安
date and city | 28 | 236 6 長沙
turn |  | 236 6 孫権
city page | 28 4 0 | ﾁｮｳｻ 長沙 孫権 韓当 ---- ---- --- ------ 363000 56 3100 43 60000 52 100 100
city page | 28 5 1 | ﾁｮｳｻ 長沙 孫権 韓当 ---- ---- 98 0 60000 100 0 0 50 60000 0 3 60000 100
city page | 12 4 1 | ﾁｮｳｱﾝ 長安 曹丕 曹休 ---- ---- 182 0 80 64 0 0 64 120 0 5 80 0
officer page | 10 4 0 | ｵｳｿｳ 王双 長安 将軍 良好 未-- ---- 56 72 23 85 93 34 24 1
officer page | 33 3 0 | ｶﾝﾄｳ 韓当 長沙 太守 良好 未-- ---- 80 71 48 --- 69 60 65 1
officer page, skills | 10 5 1 | ｵｳｿｳ 王双 長安 将軍 未-- ---- 無 無 無 無 無 無 無 無 無 無 無 有 無 無 有 有 無 無 無 無 無 無 有 無
officer page, skills | 33 5 1 | ｶﾝﾄｳ 韓当 長沙 太守 未-- ---- 無 無 無 無 無 無 無 有 無 無 有 有 有 無 無 有 無 無 無 無 無 有 無 無
goods to move | 28 | 3100 60000 98 60000 60000 0 60000 0 100
conscription | 28 | 363000 3100 60000 98 100 50 100
training | 28 | 98 100 50
manufacture | 28 | 3100 100 60000 60000 0 0 100
alms | 28 | 60000 100
terms | 28 | 3100 60000 60000 60000 60000 0 0 100
market | 28 | 相場 255 255 255 255 255 3100 60000
reward | 28 | 3100 3
officers | 10 33 58 81 | 王双 将軍 85 56 1 72 93 24 23 34 × × ○ × / 韓当 太守 85 80 1 71 69 65 48 60 × ○ ○ ○ / 謝旌 一般 80 58 1 71 73 24 27 30 × × × × / 曹休 太守 90 46 1 74 73 65 59 74 × ○ ○ ×
cities | 10 12 28 | 洛陽 王朗 7500 10900 825000 81 50 84 81 160 60 69 2 0 70 0 / 長安 曹休 9600 14200 331000 81 36 80 71 182 64 64 5 0 68 0 / 長沙 韓当 3100 60000 363000 56 43 52 100 98 100 50 3 0 100 0
= 5; date 280 6; half 2 12 0; half 2 16 0; half 2 26 0; half 2 22 0; byte 2 1e 0; byte 2 1a 0; byte 2 1c 0; byte 2 19 0; now 0 2
city window 1 | 2 | 曹叡 辛毗 ---- 132000 0 0 0 5000 30 0 0
city window 1 | 19 | 曹叡 張虎 ---- 523000 48 2400 52 4400 57 63 62
city window 2 | 2 | 曹叡 辛毗 ---- 2 0 0 70 0 51
city window 2 | 19 | 曹叡 張虎 ---- 2 124 0 70 0 50
city window 3 | 2 | 曹叡 辛毗 ---- 0 0 20 0 0 0
city window 3 | 19 | 曹叡 張虎 ---- 60 60 60 0 0 0
city window 4 | 2 | 曹叡 辛毗 ---- 0 5000 1633 200 0 300
city window 4 | 19 | 曹叡 張虎 ---- 2400 4400 3690 572 2400 796
date and city | 2 | 280 6 代県
date and city | 19 | 280 6 譙
turn |  | 280 6 曹叡
city page | 2 5 0 | ﾀﾞｲｹﾝ 代県 曹叡 辛毗 ---- ---- --- ------ 132000 0 0 0 5000 30 0 0
city page | 2 0 1 | ﾀﾞｲｹﾝ 代県 曹叡 辛毗 ---- ---- ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
city page | 19 5 1 | ｼｮｳ 譙 曹叡 張虎 ---- ---- 124 0 60 70 0 0 50 60 0 2 60 0
officer page | 138 0 0 | ﾘﾃﾝ 李典 代県 一般 良好 --- --- 119 --- --- --- --- --- --- 1
officer page, skills | 138 5 1 | ﾘﾃﾝ 李典 代県 一般 未-- ---- 無 無 無 無 無 無 無 有 無 無 無 有 無 有 無 有 無 無 無 無 無 無 無 無
goods to move | 2 | 0 5000 0 0 20 0 0 0 0
conscription | 2 | 132000 0 5000 0 70 51 0
training | 2 | 0 70 51
manufacture | 2 | 0 0 0 20 0 0 0
alms | 2 | 5000 0
terms | 2 | 0 5000 0 0 20 0 0 0
market | 2 | 相場 255 255 255 255 255 0 5000
reward | 2 | 0 2
officers | 71 80 94 138 | 辛毗 太守 82 109 1 40 51 73 80 82 × × × × / 臧覇 一般 88 108 1 44 77 44 33 72 × ○ × × / 張虎 太守 86 85 1 60 60 57 53 63 × ○ × × / 李典 一般 81 119 1 70 72 46 38 55 × × ○ ×
cities | 2 11 19 | 代県 辛毗 0 5000 132000 0 0 30 0 0 70 51 2 0 0 0 / 弘農 董昭 4100 5500 162000 62 45 52 53 75 70 51 2 0 65 0 / 譙 張虎 2400 4400 523000 48 52 57 62 124 70 50 2 0 63 0
= 0; date 236 9; half 2 16 9999; half 2 24 10000; half 2 28 10000; half 2 26 30000; byte 2 1b 10; byte 2 1e 1; byte 2 1f 1; byte 2 2b 50; now 11 2
city window 1 | 11 | 董卓 華雄 ---- 129000 62 3000 41 6200 44 52 45
city window 2 | 11 | 董卓 華雄 ---- 3 150 0 60 1 40
city window 3 | 11 | 董卓 華雄 ---- 60 0 0 0 0 0
city window 4 | 11 | 董卓 華雄 ---- 3000 6200 2262 800 2232 1150
date and city | 11 | 236 9 弘農
turn |  | 236 9 劉焉
city page | 2 0 0 | ﾀﾞｲｹﾝ 代県 空白地 ---- ---- ---- ---- ---- ---- ---- ----
city page | 2 1 1 | ﾀﾞｲｹﾝ 代県 空白地 ---- 0 ---- ---- 0 10000 ---- ---- 50 0 ---- 0
city page | 11 0 0 | ｺｳﾉｳ 弘農 董卓 華雄 ---- ---- 25 ------ ---- ---- ---- ---- ---- ---- ---- ----
officer page | 25 1 0 | ｶﾕｳ 華雄 弘農 太守 良好 --- --- 81 --- --- --- --- --- --- 1
officer page, skills | 25 5 1 | ｶﾕｳ 華雄 弘農 太守 未-- ---- 無 無 無 無 無 無 無 有 無 有 無 有 無 有 有 無 無 無 無 無 無 無 有 無
goods to move | 2 | 100 300 9999 0 10000 10000 30000 50 0
officers | 25 59 | 華雄 太守 89 81 1 86 89 27 29 44 ○ × ○ × / 皇甫嵩 一般 67 97 1 69 69 64 75 76 × ○ × ×
cities | 2 11 12 | 代県 . 100 300 109000 24 47 10 24 9999 0 1 0 0 1 0 / 弘農 華雄 3000 6200 129000 62 41 44 45 150 60 40 3 0 52 1 / 長安 李傕 6600 10500 298000 71 21 73 71 204 62 42 7 0 60 0
= 1; date 280 6; b 51 0 1; b 51 9 196; a 51 8 95; b 52 0 1; b 52 9 113; a 52 8 37; half 33 10 100; half 33 24 9; half 33 26 1000; half 33 12 9; byte 33 1b 1; byte 33 19 50; byte 33 2a 50; byte 33 1e 50; now 13 33
city window 1 | 32 | 劉繇 太史慈 ---- 289000 46 3400 39 4900 70 55 44
city window 1 | 33 | 厳白虎 厳白虎 ---- 10000 50 9 32 4600 1 50 35
city window 2 | 32 | 劉繇 太史慈 ---- 2 92 0 36 1 40
city window 2 | 33 | 厳白虎 厳白虎 ---- 2 72 0 40 2 33
city window 3 | 32 | 劉繇 太史慈 ---- 20 50 10 0 0 0
city window 3 | 33 | 厳白虎 厳白虎 ---- 40 1000 9 0 0 50
city window 4 | 32 | 劉繇 太史慈 ---- 3400 4900 4782 526 2346 768
city window 4 | 33 | 厳白虎 厳白虎 ---- 9 4600 1992 316 2000 438
date and city | 32 | 280 6 建業
date and city | 33 | 280 6 呉
turn |  | 280 6 厳白虎
city page | 33 1 0 | ｺﾞ 呉 厳白虎 厳白虎 ---- ---- --- ------ 10000 50 9 32 4600 1 50 35
city page | 33 2 1 | ｺﾞ 呉 厳白虎 厳白虎 ---- ---- 72 2 9 40 0 0 33 1000 0 2 40 50
city page | 32 1 0 | ｹﾝｷﾞｮｳ 建業 劉繇 太史慈 ---- ---- 30 ------ 289000 46 3400 39 4900 70 55 44
officer page | 52 4 0 | ｹﾞﾝﾖ 厳輿 呉 一般 良好 未-- ---- 128 45 48 37 72 45 47 1
officer page | 180 0 0 | ﾘｸｾｷ 陸績 呉 未発 良好 --- --- 110 --- --- --- --- --- --- ---
officer page, skills | 52 5 1 | ｹﾞﾝﾖ 厳輿 呉 一般 未-- ---- 無 無 無 無 無 無 無 無 無 無 無 有 無 有 有 無 無 無 無 無 無 無 無 無
officer page, skills | 180 5 1 | ﾘｸｾｷ 陸績 呉 未発 未-- ---- 無 無 有 無 無 無 有 無 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無 無
goods to move | 33 | 9 4600 72 40 9 0 1000 0 50
conscription | 33 | 10000 9 4600 72 40 33 50
training | 33 | 72 40 33
manufacture | 33 | 9 35 40 9 0 0 50
alms | 33 | 4600 50
terms | 33 | 9 4600 1000 40 9 0 0 50
market | 33 | 相場 255 255 255 255 255 9 4600
reward | 33 | 9 2
officers | 51 52 67 107 146 180 | 厳白虎 君主 --- 130 --- 71 76 51 47 56 × × × ○ / 厳輿 一般 37 128 1 45 72 47 48 45 × × ○ × / 顧雍 在野 --- 114 --- 22 16 72 76 75 × × × × / 太史慈 太守 81 114 1 82 95 65 49 70 × ○ ○ ○ / 董襲 在野 --- 111 --- 64 70 37 36 51 × × × ○ / 陸績 未発 100 110 1 30 22 67 53 64 × × × ○
cities | 13 32 33 | 安定 . 100 300 92000 33 60 31 30 0 0 0 0 0 40 1 / 建業 太史慈 3400 4900 289000 46 39 70 44 92 36 40 2 0 55 1 / 呉 厳白虎 9 4600 10000 50 32 1 35 72 40 33 2 0 50 2
= 2; date 210 1; half 22 14 30000; half 22 26 10; half 22 22 10; half 22 12 999; byte 22 20 99; byte 22 19 50; byte 22 1a 1; byte 22 1f 1; now 1 22
city window 1 | 5 | 袁紹 張郃 ---- 386000 58 3700 44 6600 56 51 39
city window 1 | 22 | 劉備 劉備 ---- 352000 50 999 1 30000 40 56 34
city window 2 | 5 | 袁紹 張郃 ---- 3 80 0 57 0 36
city window 2 | 22 | 劉備 劉備 ---- 10 72 0 99 2 1
city window 3 | 5 | 袁紹 張郃 ---- 50 20 10 0 0 0
city window 3 | 22 | 劉備 劉備 ---- 10 10 0 0 0 0
city window 4 | 5 | 袁紹 張郃 ---- 3700 6600 3373 590 2610 870
city window 4 | 22 | 劉備 劉備 ---- 999 30000 2966 1266 1000 1938
date and city | 5 | 210 1 平原
date and city | 22 | 210 1 新野
turn |  | 210 1 劉備
city page | 22 2 0 | ｼﾝﾔ 新野 劉備 劉備 ---- ---- --- ------ 352000 50 999 1 30000 40 56 34
city page | 22 3 1 | ｼﾝﾔ 新野 劉備 劉備 ---- ---- 72 2 0 99 0 0 1 10 0 10 10 0
city page | 5 2 0 | ﾍｲｹﾞﾝ 平原 袁紹 張郃 ---- ---- 40 ------ 386000 58 3700 44 6600 56 51 39
officer page | 186 0 0 | ﾘｭｳﾋﾞ 劉備 新野 君主 良好 --- --- 49 --- --- --- --- --- --- ---
officer page | 191 5 0 | ﾘｮｳｶ 廖化 新野 在野 良好 ---- ---- 29 61 47 --- 63 65 60 ---
officer page, skills | 186 5 1 | ﾘｭｳﾋﾞ 劉備 新野 君主 未-- ---- 有 無 有 有 無 有 無 有 無 有 無 無 無 有 無 有 無 無 無 無 無 有 有 有
officer page, skills | 191 5 1 | ﾘｮｳｶ 廖化 新野 在野 ---- ---- 無 無 無 有 無 無 無 有 無 有 無 有 無 有 無 無 無 無 無 無 無 無 有 無
goods to move | 22 | 999 30000 72 10 0 0 10 0 0
conscription | 22 | 352000 999 30000 72 99 1 56
training | 22 | 72 99 1
manufacture | 22 | 999 34 10 0 0 0 0
alms | 22 | 30000 56
terms | 22 | 999 30000 10 10 0 0 0 0
market | 22 | 相場 255 255 255 255 255 999 30000
reward | 22 | 999 10
officers | 1 30 84 88 186 191 | 伊籍 在野 --- 48 --- 57 22 83 84 72 × × × × / 関羽 将軍 100 48 1 100 104 82 65 96 ○ ○ × ○ / 向寵 未発 100 34 1 82 40 84 75 79 ○ × × × / 徐庶 未発 100 37 1 87 67 96 88 84 ○ × × × / 劉備 君主 --- 49 --- 60 74 76 85 99 ○ × × × / 廖化 在野 --- 29 --- 61 63 60 47 65 ○ × ○ ×
rulers | 0 1 2 3 4 5 6 7 21 22 23 24 | 曹操 50 ------ 許昌 / 劉備 --- ------ 新野 / 孫権 40 ------ 建業 / 袁紹 40 ------ 南皮 / 劉璋 25 ------ 成都 / 馬騰 10 ------ 西涼 / 張魯 30 ------ 漢中 / 劉表 20 ------ 襄陽 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 5 14 22 | 平原 張郃 3700 6600 386000 58 44 56 39 80 57 36 3 0 51 0 / 天水 馬岱 3400 6000 129000 39 61 32 30 216 81 44 4 0 45 0 / 新野 劉備 999 30000 352000 50 1 40 34 72 99 1 10 0 56 2
= 3; date 249 11; leaves 1; half 1 12 9; half 1 24 10; half 1 10 9; half 1 26 9999; byte 1 2b 9; byte 1 1b 9; byte 1 20 1; byte 1 1e 9; now 2 1
city window 1 | 8 | 曹操 曹洪 ---- 185000 36 5500 63 7000 37 60 35
city window 2 | 8 | 曹操 曹洪 ---- 3 158 0 71 0 53
city window 3 | 8 | 曹操 曹洪 ---- 0 50 20 0 0 0
city window 4 | 8 | 曹操 曹洪 ---- 5500 7000 3225 824 1980 1182
date and city | 8 | 249 11 濮陽
turn |  | 249 11 孫権
city page | 1 3 0 | ﾎｸﾍｲ 北平 空白地 900 32 9 44 4700 9 9 25
city page | 1 4 1 | ﾎｸﾍｲ 北平 空白地 125 3 10 1 0 0 51 9999 9 0 40 0
city page | 8 3 0 | ﾎﾞｸﾖｳ 濮陽 曹操 曹洪 ---- ---- 45 ------ 185000 36 5500 63 7000 37 60 35
officer page | 205 1 0 | ﾘｭｳﾖｳ 劉曄 北平 在野 良好 --- --- 78 --- --- --- --- --- --- ---
officer page, skills | 205 5 1 | ﾘｭｳﾖｳ 劉曄 北平 在野 ---- ---- 無 有 有 有 有 有 無 無 有 無 無 無 無 無 無 無 無 無 無 有 無 有 無 無
goods to move | 1 | 9 4700 125 40 10 0 9999 9 0
officers | 12 78 94 205 | 王朗 一般 75 97 1 52 41 63 62 63 × × × × / 蒋義渠 在野 --- 90 --- 64 71 36 32 60 × ○ × × / 曹洪 太守 92 80 1 76 75 45 42 70 × ○ ○ × / 劉曄 在野 --- 78 --- 56 33 83 76 79 × × × ×
cities | 1 8 15 | 北平 . 9 4700 900 32 44 9 25 125 1 51 0 0 9 3 / 濮陽 曹洪 5500 7000 185000 36 63 37 35 158 71 53 3 0 60 0 / 西涼 馬騰 4100 7700 110000 38 70 47 37 152 80 44 7 0 45 0
= 4; date 231 12; leaves 18 99; half 18 12 30000; half 18 26 100; half 18 24 30000; half 18 10 30000; byte 18 19 9; byte 18 1c 1; byte 18 1e 10; byte 18 1a 10; now 0 18
city window 1 | 3 | 曹丕 郝昭 ---- 95000 28 4000 47 6100 35 55 32
city window 1 | 18 | 曹丕 曹丕 ---- 3000000 9 30000 10 13600 70 10 1
city window 2 | 3 | 曹丕 郝昭 ---- 2 78 0 62 0 63
city window 2 | 18 | 曹丕 曹丕 ---- 1 180 0 68 7 72
city window 3 | 3 | 曹丕 郝昭 ---- 50 50 50 0 0 0
city window 3 | 18 | 曹丕 曹丕 ---- 100 100 30000 0 0 0
city window 4 | 3 | 曹丕 郝昭 ---- 4000 6100 2640 484 1064 712
city window 4 | 18 | 曹丕 曹丕 ---- 30000 13600 4039 540 300 720
date and city | 3 | 231 12 晋陽
date and city | 18 | 231 12 許昌
turn |  | 231 12 曹丕
city page | 18 4 0 | ｷｮｼｮｳ 許昌 曹丕 曹丕 ---- ---- --- ------ 3000000 9 30000 10 13600 70 10 1
city page | 18 5 1 | ｷｮｼｮｳ 許昌 曹丕 曹丕 ---- ---- 180 7 30000 68 0 0 72 100 0 1 100 0
city page | 3 4 0 | ｼﾝﾖｳ 晋陽 曹丕 郝昭 ---- ---- --- ------ 95000 28 4000 47 6100 35 55 32
officer page | 19 1 0 | ｶｸｼｮｳ 郝昭 晋陽 太守 良好 --- --- 59 --- --- --- --- --- --- 1
officer page | 88 4 0 | ｿｳﾋ 曹丕 許昌 皇帝 良好 未-- ---- 44 100 80 --- 85 100 64 ---
officer page, skills | 19 5 1 | ｶｸｼｮｳ 郝昭 晋陽 太守 未-- ---- 無 有 無 有 有 無 無 有 無 有 無 有 無 有 有 無 無 無 有 無 無 有 有 有
officer page, skills | 88 5 1 | ｿｳﾋ 曹丕 許昌 皇帝 未-- ---- 無 有 有 有 有 無 無 無 無 無 無 有 無 無 無 有 無 無 有 無 無 有 無 有
goods to move | 18 | 30000 13600 180 100 30000 0 100 0 0
conscription | 18 | 3000000 30000 13600 180 68 72 10
training | 18 | 180 68 72
manufacture | 18 | 30000 1 100 30000 0 0 0
alms | 18 | 13600 10
terms | 18 | 30000 13600 100 100 30000 0 0 0
market | 18 | 相場 255 255 255 255 255 30000 13600
officers | 19 83 88 113 142 | 郝昭 太守 89 59 1 87 84 83 80 84 ○ × ○ × / 曹彰 在野 --- 41 --- 81 94 41 38 70 × ○ ○ × / 曹丕 皇帝 --- 44 --- 100 85 64 80 100 × × ○ × / 張魯 在野 --- 63 --- 77 69 81 67 91 × × × × / 傅幹 一般 71 58 1 40 44 65 79 60 × × × ×
cities | 3 16 18 | 晋陽 郝昭 4000 6100 95000 28 47 35 32 78 62 63 2 0 55 0 / 下邳 徐晃 3400 6200 205000 55 46 61 45 106 69 67 3 0 60 0 / 許昌 曹丕 30000 13600 3000000 9 10 70 1 180 68 72 1 0 10 7
= 5; date 263 4; captive 6 39; half 39 16 9; half 39 22 30000; half 39 28 9999; half 39 10 1; byte 39 1b 9; byte 39 20 1; byte 39 19 9; byte 39 1e 99; now 1 39
city window 1 | 8 | 曹叡 満寵 ---- 197000 40 6000 66 7100 40 60 43
city window 1 | 39 | 劉禅 許靖 ---- 100 9 3600 66 5200 9 99 52
city window 2 | 8 | 曹叡 満寵 ---- 2 114 0 70 0 54
city window 2 | 39 | 劉禅 許靖 ---- 6 9 1 1 0 73
city window 3 | 8 | 曹叡 満寵 ---- 40 60 0 0 0 0
city window 3 | 39 | 劉禅 許靖 ---- 30000 10 20 0 9999 0
city window 4 | 8 | 曹叡 満寵 ---- 6000 7100 3708 542 2300 756
city window 4 | 39 | 劉禅 許靖 ---- 3600 5200 2394 677 391 1036
date and city | 8 | 263 4 濮陽
date and city | 39 | 263 4 梓潼
turn |  | 263 4 劉禅
city page | 39 5 0 | ｼﾄﾞｳ 梓潼 劉禅 許靖 ---- ---- --- ------ 100 9 3600 66 5200 9 99 52
city page | 39 0 1 | ｼﾄﾞｳ 梓潼 劉禅 許靖 ---- ---- ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
city page | 8 5 0 | ﾎﾞｸﾖｳ 濮陽 曹叡 満寵 ---- ---- 60 ------ 197000 40 6000 66 7100 40 60 43
officer page | 63 3 0 | ｼｮｳｼｭｳ 譙周 梓潼 一般 良好 未-- ---- 70 23 63 --- 21 64 76 1
officer page | 105 3 0 | ﾃｲﾌﾞ 程武 濮陽 一般 良好 未-- ---- 62 58 66 --- 44 71 80 1
officer page, skills | 63 5 1 | ｼｮｳｼｭｳ 譙周 梓潼 一般 未-- ---- 無 有 有 有 無 無 有 無 有 無 無 無 無 無 無 無 無 無 無 無 無 有 無 無
officer page, skills | 105 5 1 | ﾃｲﾌﾞ 程武 濮陽 一般 未-- ---- 無 有 無 無 無 無 有 無 無 無 無 無 無 有 無 有 無 無 無 無 無 無 無 有
goods to move | 39 | 3600 5200 9 30000 20 9999 10 0 0
conscription | 39 | 100 3600 5200 9 1 73 99
training | 39 | 9 1 73
manufacture | 39 | 3600 52 30000 20 9999 0 0
alms | 39 | 5200 99
terms | 39 | 3600 5200 10 30000 20 9999 0 0
market | 39 | 相場 255 255 255 255 255 3600 5200
reward | 39 | 3600 6
officers | 36 58 63 105 132 | 許靖 太守 78 94 1 35 21 76 77 56 × × × × / 州泰 捕虜 --- 56 --- 58 69 61 49 58 × × × × / 譙周 一般 83 70 1 23 21 76 63 64 × × × × / 程武 一般 86 62 1 58 44 80 66 71 × × × × / 満寵 太守 77 93 1 72 37 81 69 92 × × × ×
rulers | 0 1 2 21 22 23 24 | 曹叡 60 ------ 許昌 / 劉禅 --- ------ 成都 / 孫権 30 ------ 建業 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 8 17 39 | 濮陽 満寵 6000 7100 197000 40 66 40 43 114 70 54 2 0 60 0 / 徐州 司馬師 3100 5400 209000 61 45 60 45 109 71 51 3 0 62 0 / 梓潼 許靖 3600 5200 100 9 66 9 52 9 1 73 6 1 99 0
= 0; date 252 4; player 14; charge 15 1; half 15 26 10000; half 15 12 100; half 15 28 100; half 15 16 10; byte 15 2b 99; byte 15 19 10; byte 15 1f 1; byte 15 2a 50; now 14 15
city window 1 | 15 | 馬騰 馬騰 ---- 90000 10 100 64 5900 40 58 30
city window 1 | 25 | 劉表 黄祖 ---- 136000 60 2700 32 4500 42 65 30
city window 2 | 15 | 馬騰 馬騰 ---- 4 10 0 68 0 1
city window 2 | 25 | 劉表 黄祖 ---- 2 98 0 50 0 30
city window 3 | 15 | 馬騰 馬騰 ---- 0 10000 0 99 100 50
city window 3 | 25 | 劉表 黄祖 ---- 40 0 0 0 0 0
city window 4 | 15 | 馬騰 馬騰 ---- 100 5900 4261 330 660 490
city window 4 | 25 | 劉表 黄祖 ---- 2700 4500 2301 544 1920 792
date and city | 15 | 252 4 委任軍事西涼
date and city | 25 | 252 4 江夏
turn |  | 252 4 馬騰
city page | 15 0 0 | ｾｲﾘｮｳ 西涼 委任軍事 馬騰 馬騰 ---- ---- --- ------ ---- ---- ---- ---- ---- ---- ---- ----
city page | 15 1 1 | ｾｲﾘｮｳ 西涼 委任軍事 馬騰 馬騰 ---- ---- ---- 0 ---- ---- 0 100 ---- ---- 99 4 ---- 50
city page | 25 0 1 | ｺｳｶ 江夏 劉表 黄祖 ---- 韓嵩 ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
officer page | 28 4 0 | ｶﾝｽｳ 韓嵩 江夏 侍中 良好 未-- ---- 98 28 86 78 37 55 70 1
officer page | 126 0 0 | ﾊﾞﾄｳ 馬騰 西涼 君主 良好 --- --- 96 --- --- --- --- --- --- ---
officer page, skills | 28 5 1 | ｶﾝｽｳ 韓嵩 江夏 侍中 未-- ---- 有 無 無 有 無 無 有 無 有 無 無 無 無 無 無 有 無 無 有 無 無 無 無 無
officer page, skills | 126 5 1 | ﾊﾞﾄｳ 馬騰 西涼 君主 未-- ---- 無 無 無 無 無 無 無 有 無 有 有 無 無 無 無 有 無 無 有 無 無 有 有 無
goods to move | 15 | 100 5900 10 0 0 100 10000 99 50
conscription | 15 | 90000 100 5900 10 68 1 58
training | 15 | 10 68 1
manufacture | 15 | 100 30 0 0 100 99 50
alms | 15 | 5900 58
terms | 15 | 100 5900 10000 0 0 100 99 50
market | 15 | 相場 255 255 255 255 255 100 5900
reward | 15 | 100 4
officers | 28 52 116 126 | 韓嵩 侍中 78 98 1 28 37 70 86 55 × × × × / 黄祖 太守 88 100 1 60 68 50 27 32 × × ○ × / 程銀 一般 76 79 1 63 68 35 31 45 ○ × × × / 馬騰 君主 --- 96 --- 88 93 54 46 87 ○ ○ × ×
cities | 15 18 25 | 西涼 馬騰 100 5900 90000 10 64 40 30 10 68 1 4 0 58 0 / 許昌 . 100 300 440000 48 59 59 62 0 0 0 0 0 60 2 / 江夏 黄祖 2700 4500 136000 60 32 42 30 98 50 30 2 0 65 0
= 1; date 235 11; player 0; charge 32 2; half 32 24 9999; half 32 12 10000; half 32 26 100; half 32 22 99; byte 32 1e 50; byte 32 1f 9; byte 32 2a 9; byte 32 19 1; now 0 32
city window 1 | 32 | 劉繇 太史慈 ---- 289000 1 10000 39 4900 70 50 44
city window 1 | 42 | 劉璋 厳顔 ---- 256000 23 2800 53 3800 29 63 28
city window 2 | 32 | 劉繇 太史慈 ---- 2 92 0 36 1 9
city window 2 | 42 | 劉璋 厳顔 ---- 4 72 0 52 1 40
city window 3 | 32 | 劉繇 太史慈 ---- 99 100 9999 0 0 9
city window 3 | 42 | 劉璋 厳顔 ---- 20 40 0 0 0 0
city window 4 | 32 | 劉繇 太史慈 ---- 10000 4900 5570 526 20 768
city window 4 | 42 | 劉璋 厳顔 ---- 2800 3800 2582 716 900 1088
date and city | 32 | 235 11 委任内政建業
date and city | 42 | 235 11 江州
turn |  | 235 11 劉繇
city page | 32 1 0 | ｹﾝｷﾞｮｳ 建業 委任内政 劉繇 太史慈 ---- ---- --- ------ 289000 1 10000 39 4900 70 50 44
city page | 32 2 1 | ｹﾝｷﾞｮｳ 建業 委任内政 劉繇 太史慈 ---- ---- 92 1 9999 36 0 0 9 100 0 2 99 9
city page | 42 1 1 | ｺｳｼｭｳ 江州 劉璋 厳顔 ---- ---- ---- 1 ---- ---- 0 0 ---- ---- 0 4 ---- 0
officer page | 50 2 0 | ｹﾞﾝｶﾞﾝ 厳顔 江州 太守 良好 --- --- 82 --- --- --- --- --- --- 1
officer page | 129 3 0 | ﾁﾝｵｳ 陳横 建業 一般 良好 未-- ---- 74 52 38 --- 62 55 49 1
officer page, skills | 50 5 1 | ｹﾞﾝｶﾞﾝ 厳顔 江州 太守 未-- ---- 無 有 有 無 無 無 無 有 無 有 無 有 無 無 有 有 無 無 有 無 無 有 有 無
officer page, skills | 129 5 1 | ﾁﾝｵｳ 陳横 建業 一般 未-- ---- 無 無 無 無 無 無 無 無 有 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無
goods to move | 32 | 10000 4900 92 99 9999 0 100 0 9
conscription | 32 | 289000 10000 4900 92 36 9 50
training | 32 | 92 36 9
manufacture | 32 | 10000 44 99 9999 0 0 9
alms | 32 | 4900 50
terms | 32 | 10000 4900 100 99 9999 0 0 9
market | 32 | 相場 255 255 255 255 255 10000 4900
reward | 32 | 10000 2
officers | 50 53 107 129 153 192 | 厳顔 太守 88 82 1 87 86 72 69 78 ○ × ○ × / 呉懿 将軍 86 69 1 79 76 74 79 75 ○ × × × / 太史慈 太守 81 69 1 82 95 65 49 70 × ○ ○ ○ / 陳横 一般 82 74 1 52 62 49 38 55 × × × × / 馬忠 未発 100 64 1 54 58 51 44 47 × × ○ × / 凌操 在野 --- 70 --- 72 83 23 14 50 × × × ○
cities | 19 32 42 | 譙 . 100 300 444000 41 50 50 61 0 0 0 0 0 52 1 / 建業 太史慈 10000 4900 289000 1 39 70 44 92 36 9 2 0 50 1 / 江州 厳顔 2800 3800 256000 23 53 29 28 72 52 40 4 0 63 1
= 2; date 237 6; roves 1; purse 1 1000 10 99 50 60; half 22 12 1; half 22 10 10000; half 22 26 100; half 22 16 1; byte 22 1e 9; byte 22 1c 9; byte 22 2b 9; byte 22 1f 9; now 1 22
city window 1 | 1 | 袁紹 審配 ---- 86000 31 2600 43 4900 30 52 23
city window 2 | 1 | 袁紹 審配 ---- 2 72 0 51 0 34
city window 3 | 1 | 袁紹 審配 ---- 50 20 0 0 0 0
city window 4 | 1 | 袁紹 審配 ---- 2600 4900 2986 416 1368 588
date and city | 1 | 237 6 北平
turn |  | 237 6 劉備
city page | 22 2 0 | ｼﾝﾔ 新野 空白地 1000000 68 1 36 3075 40 9 9
city page | 22 3 1 | ｼﾝﾔ 新野 空白地 1 2 0 0 0 0 9 100 9 0 40 0
city page | 1 2 1 | ﾎｸﾍｲ 北平 袁紹 審配 ---- ---- 72 0 0 51 0 0 34 20 0 2 50 0
officer page | 1 1 0 | ｲｾｷ 伊籍 新野 在野 良好 --- --- 75 --- --- --- --- --- --- ---
officer page | 88 4 0 | ｼﾞｮｼｮ 徐庶 新野 未発 良好 未-- ---- 64 87 88 --- 67 84 96 ---
officer page, skills | 1 5 1 | ｲｾｷ 伊籍 新野 在野 ---- ---- 有 有 有 有 無 無 有 無 有 無 無 無 無 無 有 無 無 無 無 有 無 有 無 無
officer page, skills | 88 5 1 | ｼﾞｮｼｮ 徐庶 新野 未発 未-- ---- 有 有 有 有 有 有 無 無 有 有 無 無 無 有 有 有 無 無 有 有 無 有 無 無
goods to move | 22 | 1 3075 1 40 0 0 100 9 0
force without a city | 22 | 空白地 劉備 1000 10 99 10
officers | 1 84 88 90 190 191 | 伊籍 在野 --- 75 --- 57 22 83 84 72 × × × × / 向寵 未発 100 61 1 82 40 84 75 79 ○ × × × / 徐庶 未発 100 64 1 87 67 96 88 84 ○ × × × / 審配 太守 77 81 1 74 70 69 84 76 ○ × × × / 呂威璜 一般 71 61 1 55 66 51 40 44 ○ × × × / 廖化 在野 --- 56 --- 61 63 60 47 65 ○ × ○ ×
rulers | 0 1 2 3 4 5 6 7 21 22 23 24 | 曹操 50 ------ 許昌 / 劉備 --- ------ 新野 / 孫権 40 ------ 建業 / 袁紹 40 ------ 南皮 / 劉璋 25 ------ 成都 / 馬騰 10 ------ 西涼 / 張魯 30 ------ 漢中 / 劉表 20 ------ 襄陽 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 1 20 22 | 北平 審配 2600 4900 86000 31 43 30 23 72 51 34 2 0 52 0 / 汝南 徐晃 3100 5200 485000 46 51 51 62 92 71 56 3 0 50 1 / 新野 . 1 3075 1000000 68 36 40 9 1 0 9 0 0 9 2
= 3; date 263 12; pact 5 9 255; relation 5 6 36; relation 5 0 0; half 15 22 30000; half 15 16 999; half 15 24 9; half 15 14 99; byte 15 2a 50; byte 15 1b 10; byte 15 1e 9; byte 15 1a 1; now 5 15
city window 1 | 3 | 曹操 韓遂 ---- 94000 24 3700 46 5900 30 42 30
city window 1 | 15 | 馬騰 馬騰 ---- 110000 38 4100 1 99 10 9 37
city window 2 | 3 | 曹操 韓遂 ---- 2 81 0 70 1 52
city window 2 | 15 | 馬騰 馬騰 ---- 7 999 0 80 0 44
city window 3 | 3 | 曹操 韓遂 ---- 20 40 0 0 0 0
city window 3 | 15 | 馬騰 馬騰 ---- 30000 200 9 0 0 50
city window 4 | 3 | 曹操 韓遂 ---- 3700 5900 2208 443 912 624
city window 4 | 15 | 馬騰 馬騰 ---- 4100 99 1873 3647 950 4996
date and city | 3 | 263 12 晋陽
date and city | 15 | 263 12 西涼
turn |  | 263 12 馬騰
city page | 15 3 0 | ｾｲﾘｮｳ 西涼 馬騰 馬騰 ---- ---- --- ------ 110000 38 4100 1 99 10 9 37
city page | 15 4 1 | ｾｲﾘｮｳ 西涼 馬騰 馬騰 ---- ---- 999 0 9 80 0 0 44 200 0 7 30000 50
city page | 3 3 1 | ｼﾝﾖｳ 晋陽 曹操 韓遂 ---- ---- 81 1 0 70 0 0 52 40 0 2 20 0
officer page | 118 4 0 | ﾁｮｳｵｳ 張横 西涼 一般 良好 未-- ---- 85 56 27 73 71 29 31 1
officer page, skills | 118 5 1 | ﾁｮｳｵｳ 張横 西涼 一般 未-- ---- 無 無 無 無 無 無 無 有 有 無 無 無 無 無 無 無 無 無 無 無 無 無 無 無
goods to move | 15 | 4100 99 999 30000 9 0 200 0 50
conscription | 15 | 110000 4100 99 999 80 44 9
training | 15 | 999 80 44
manufacture | 15 | 4100 37 30000 9 0 0 50
alms | 15 | 99 9
terms | 15 | 4100 99 200 30000 9 0 0 50
market | 15 | 相場 255 255 255 255 255 4100 99
reward | 15 | 4100 7
officers | 31 118 133 160 | 韓遂 太守 80 91 1 71 69 63 66 75 × ○ × × / 張横 一般 73 85 1 56 71 31 27 29 × × × × / 陳矯 一般 75 93 1 22 16 67 79 70 × × × × / 馬騰 君主 --- 107 --- 88 93 54 46 87 ○ ○ × ×
rulers | 0 1 2 3 4 5 6 7 8 9 21 22 23 24 | 曹操 0 ------ 襄陽 / 劉備 10 ------ 江夏 / 孫権 30 ------ 建業 / 韓玄 30 ------ 長沙 / 劉璋 25 ------ 成都 / 馬騰 --- ------ 西涼 / 張魯 36 ------ 漢中 / 金旋 30 ------ 武陵 / 趙範 25 ------ 桂陽 / 劉度 30 5年3カ月 零陵 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 3 15 21 | 晋陽 韓遂 3700 5900 94000 24 46 30 30 81 70 52 2 0 42 1 / 西涼 馬騰 4100 99 110000 38 1 10 37 999 80 44 7 0 9 0 / 宛 曹仁 3600 5500 427000 55 59 60 60 225 72 55 4 0 55 1
= 4; date 225 3; report 1 5 4; half 5 22 10000; half 5 10 1; half 5 16 1000; half 5 26 9; byte 5 1c 1; byte 5 20 50; byte 5 19 50; byte 5 1b 1; now 1 5
city window 1 | 5 | 曹丕 閻圃 ---- 100 50 4700 47 7600 1 60 1
city window 1 | 36 | 孫権 顧雍 ---- 238000 41 4800 43 6000 66 60 36
city window 2 | 5 | 曹丕 閻圃 ---- 2 1000 0 50 0 68
city window 2 | 36 | 孫権 顧雍 ---- 4 91 0 61 0 51
city window 3 | 5 | 曹丕 閻圃 ---- 10000 9 40 0 0 0
city window 3 | 36 | 孫権 顧雍 ---- 80 0 40 0 0 0
city window 4 | 5 | 曹丕 閻圃 ---- 4700 7600 2121 3200 2375 4300
city window 4 | 36 | 孫権 顧雍 ---- 4800 6000 4126 673 1818 964
date and city | 5 | 225 3 平原
date and city | 36 | 225 3 柴桑
turn |  | 225 3 劉備
city page | 5 4 0 | ﾍｲｹﾞﾝ 平原 曹丕 閻圃 ---- ---- 60 ------ 100 50 4700 47 7600 1 60 1
city page | 5 5 1 | ﾍｲｹﾞﾝ 平原 曹丕 閻圃 ---- ---- 1000 0 40 50 0 0 68 9 0 2 10000 0
city page | 36 4 1 | ｻｲｿｳ 柴桑 孫権 顧雍 ---- ---- 91 0 40 61 0 0 51 0 0 4 80 0
officer page | 7 1 0 | ｴﾝﾎ 閻圃 平原 太守 良好 --- --- 62 --- --- --- --- --- --- 1
officer page | 79 1 0 | ｾﾂｿｳ 薛綜 柴桑 一般 良好 --- --- 52 --- --- --- --- --- --- 1
officer page, skills | 7 5 1 | ｴﾝﾎ 閻圃 平原 太守 未-- ---- 無 有 有 無 有 有 無 無 有 無 無 無 無 無 有 無 無 無 無 無 無 有 無 有
officer page, skills | 79 5 1 | ｾﾂｿｳ 薛綜 柴桑 一般 未-- ---- 無 有 無 無 無 無 無 無 無 無 無 無 無 有 無 有 無 無 無 無 無 有 無 無
goods to move | 5 | 4700 7600 1000 10000 40 0 9 0 0
conscription | 5 | 100 4700 7600 1000 50 68 60
training | 5 | 1000 50 68
manufacture | 5 | 4700 1 10000 40 0 0 0
alms | 5 | 7600 60
terms | 5 | 4700 7600 9 10000 40 0 0 0
market | 5 | 相場 255 255 255 255 255 4700 7600
reward | 5 | 4700 2
officers | 7 56 79 168 | 閻圃 太守 81 62 1 33 32 80 77 55 × × × × / 顧雍 太守 86 59 1 22 16 72 76 75 × × × × / 薛綜 一般 85 52 1 30 34 63 73 66 × × × × / 呂威璜 一般 75 49 1 55 66 51 40 44 ○ × × ×
cities | 5 22 36 | 平原 閻圃 4700 7600 100 50 47 1 1 1000 50 68 2 0 60 0 / 新野 曹真 4900 7000 411000 60 29 30 31 78 65 64 2 0 48 0 / 柴桑 顧雍 4800 6000 238000 41 43 66 36 91 61 51 4 0 60 0
= 5; date 245 12; works 18 2 0; half 18 16 9; half 18 14 30000; half 18 26 100; half 18 28 10; byte 18 1a 99; byte 18 20 9; byte 18 1f 9; byte 18 2b 9; now 0 18
city window 1 | 18 | 曹叡 曹叡 司馬懿 592000 63 7800 99 30000 72 80 75
city window 1 | 41 | 劉禅 馬岱 ---- 393000 31 2700 56 4800 33 48 37
city window 2 | 18 | 曹叡 曹叡 司馬懿 11 9 0 9 1 9
city window 2 | 41 | 劉禅 馬岱 ---- 7 135 0 73 0 72
city window 3 | 18 | 曹叡 曹叡 司馬懿 120 100 80 9 10 0
city window 3 | 41 | 劉禅 馬岱 ---- 80 40 20 0 0 0
city window 4 | 18 | 曹叡 曹叡 司馬懿 7800 30000 6411 1177 5423 1836
city window 4 | 41 | 劉禅 馬岱 ---- 2700 4800 2913 1205 1596 1790
date and city | 18 | 245 12 許昌
date and city | 41 | 245 12 永安
turn |  | 245 12 曹叡
city page | 18 5 0 | ｷｮｼｮｳ 許昌 曹叡 曹叡 司馬懿 司馬昭 --- ------ 592000 63 7800 99 30000 72 80 75
city page | 18 0 1 | ｷｮｼｮｳ 許昌 曹叡 曹叡 司馬懿 司馬昭 ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
city page | 41 5 1 | ｴｲｱﾝ 永安 劉禅 馬岱 ---- 郭攸之 135 0 20 73 0 0 72 40 0 7 80 0
officer page | 1 1 0 | ｼｮｳｻｲ 蒋済 許昌 一般 良好 --- --- 54 --- --- --- --- --- --- 1
officer page | 18 0 0 | ｶｸﾕｳｼ 郭攸之 永安 侍中 良好 --- --- 65 --- --- --- --- --- --- 1
officer page, skills | 1 5 1 | ｼｮｳｻｲ 蒋済 許昌 一般 未-- ---- 無 有 有 有 有 無 有 無 有 無 無 無 無 無 無 有 無 無 無 無 無 無 無 無
officer page, skills | 18 5 1 | ｶｸﾕｳｼ 郭攸之 永安 侍中 未-- ---- 無 無 有 有 無 無 有 無 無 無 無 無 無 無 無 無 無 無 無 無 無 有 無 無
goods to move | 18 | 7800 30000 9 120 80 10 100 9 0
conscription | 18 | 592000 7800 30000 9 9 9 80
training | 18 | 9 9 9
manufacture | 18 | 7800 75 120 80 10 9 0
alms | 18 | 30000 80
terms | 18 | 7800 30000 100 120 80 10 9 0
market | 18 | 相場 255 255 255 255 255 7800 30000
reward | 18 | 7800 11
officers | 1 18 24 78 120 | 蒋済 一般 75 54 1 30 26 82 70 51 × × × × / 郭攸之 侍中 84 65 1 40 32 74 85 70 × × × × / 夏侯玄 在野 --- 36 --- 31 33 75 94 76 × × × × / 曹叡 皇帝 --- 40 --- 100 75 80 73 100 × × × × / 馬岱 太守 86 68 1 77 83 47 39 73 × ○ ○ ×
cities | 18 23 41 | 許昌 曹叡 7800 30000 592000 63 99 72 75 9 9 9 11 0 80 1 / 襄陽 夏侯恵 6100 8100 692000 71 55 74 58 115 75 53 3 0 68 0 / 永安 馬岱 2700 4800 393000 31 56 33 37 135 73 72 7 0 48 0
= 0; date 245 11; half 1 26 60000; half 1 24 60000; half 1 14 60000; half 1 12 60000; byte 1 19 100; byte 1 2a 100; byte 1 1e 100; byte 1 20 100; now 12 1
city window 1 | 1 | 公孫瓚 公孫瓚 ---- 77000 100 60000 42 60000 24 100 21
city window 1 | 33 | 厳白虎 厳白虎 ---- 220000 38 3300 31 4500 69 41 36
city window 2 | 1 | 公孫瓚 公孫瓚 ---- 3 120 0 100 0 40
city window 2 | 33 | 厳白虎 厳白虎 ---- 2 85 0 30 1 36
city window 3 | 1 | 公孫瓚 公孫瓚 ---- 20 60000 60000 0 0 100
city window 3 | 33 | 厳白虎 厳白虎 ---- 20 10 0 0 0 0
city window 4 | 1 | 公孫瓚 公孫瓚 ---- 60000 60000 3501 560 4500 780
city window 4 | 33 | 厳白虎 厳白虎 ---- 3300 4500 3317 355 1520 490
date and city | 1 | 245 11 北平
date and city | 33 | 245 11 呉
turn |  | 245 11 公孫瓚
city page | 1 0 0 | ﾎｸﾍｲ 北平 公孫瓚 公孫瓚 ---- ---- --- ------ ---- ---- ---- ---- ---- ---- ---- ----
city page | 1 1 1 | ﾎｸﾍｲ 北平 公孫瓚 公孫瓚 ---- ---- ---- 0 ---- ---- 0 0 ---- ---- 0 3 ---- 100
city page | 33 0 0 | ｺﾞ 呉 厳白虎 厳白虎 ---- ---- 20 ------ ---- ---- ---- ---- ---- ---- ---- ----
officer page | 46 4 0 | ｹﾞﾝﾖ 厳輿 呉 一般 良好 未-- ---- 93 45 48 91 72 45 47 1
officer page | 54 0 0 | ｺｳｿﾝｻﾝ 公孫瓚 北平 君主 良好 --- --- 92 --- --- --- --- --- --- ---
officer page, skills | 46 5 1 | ｹﾞﾝﾖ 厳輿 呉 一般 未-- ---- 無 無 無 無 無 無 無 無 無 無 無 有 無 有 有 無 無 無 無 無 無 無 無 無
officer page, skills | 54 5 1 | ｺｳｿﾝｻﾝ 公孫瓚 北平 君主 未-- ---- 無 無 無 無 無 有 有 有 無 無 有 有 無 有 無 有 無 無 有 無 無 無 無 無
goods to move | 1 | 60000 60000 120 20 60000 0 60000 0 100
conscription | 1 | 77000 60000 60000 120 100 40 100
training | 1 | 120 100 40
manufacture | 1 | 60000 21 20 60000 0 0 100
alms | 1 | 60000 100
terms | 1 | 60000 60000 60000 20 60000 0 0 100
market | 1 | 相場 255 255 255 255 255 60000 60000
reward | 1 | 60000 3
officers | 44 45 46 54 | 厳綱 一般 75 82 1 55 68 49 36 39 × × × × / 厳白虎 君主 --- 95 --- 71 76 51 47 56 × × × ○ / 厳輿 一般 91 93 1 45 72 47 48 45 × × ○ × / 公孫瓚 君主 --- 92 --- 67 81 67 66 59 × ○ ○ ×
cities | 1 24 33 | 北平 公孫瓚 60000 60000 77000 100 42 24 21 120 100 40 3 0 100 0 / 上庸 . 100 300 342000 61 36 40 33 0 0 0 0 0 48 0 / 呉 厳白虎 3300 4500 220000 38 31 69 36 85 30 36 2 0 41 1
= 1; date 194 12; half 32 16 0; half 32 22 0; half 32 26 0; half 32 14 0; byte 32 1a 0; byte 32 1b 0; byte 32 2b 0; byte 32 1c 0; now 0 32
city window 1 | 8 | 呂布 呂布 ---- 173000 31 3300 60 6700 34 42 32
city window 1 | 32 | 劉繇 太史慈 ---- 289000 46 3400 0 0 0 55 0
city window 2 | 8 | 呂布 呂布 ---- 9 165 0 52 0 58
city window 2 | 32 | 劉繇 太史慈 ---- 2 0 0 36 1 40
city window 3 | 8 | 呂布 呂布 ---- 20 80 0 0 0 0
city window 3 | 32 | 劉繇 太史慈 ---- 0 0 10 0 0 0
city window 4 | 8 | 呂布 呂布 ---- 3300 6700 2324 1395 1672 2060
city window 4 | 32 | 劉繇 太史慈 ---- 3400 0 2648 250 1380 400
date and city | 8 | 194 12 濮陽
date and city | 32 | 194 12 建業
turn |  | 194 12 劉繇
city page | 32 1 0 | ｹﾝｷﾞｮｳ 建業 劉繇 太史慈 ---- ---- --- ------ 289000 46 3400 0 0 0 55 0
city page | 32 2 1 | ｹﾝｷﾞｮｳ 建業 劉繇 太史慈 ---- ---- 0 1 10 36 0 0 40 0 0 2 0 0
city page | 8 1 0 | ﾎﾞｸﾖｳ 濮陽 呂布 呂布 ---- 陳宮 30 ------ 173000 31 3300 60 6700 34 42 32
officer page | 129 3 0 | ﾁﾝｵｳ 陳横 建業 一般 良好 未-- ---- 33 52 38 --- 62 55 49 1
officer page | 199 1 0 | ﾘｮﾌ 呂布 濮陽 君主 良好 --- --- 38 --- --- --- --- --- --- ---
officer page, skills | 129 5 1 | ﾁﾝｵｳ 陳横 建業 一般 未-- ---- 無 無 無 無 無 無 無 無 有 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無
officer page, skills | 199 5 1 | ﾘｮﾌ 呂布 濮陽 君主 未-- ---- 無 無 無 無 無 無 無 無 無 無 有 有 無 有 無 無 無 無 無 無 無 無 有 無
goods to move | 32 | 3400 0 0 0 10 0 0 0 0
conscription | 32 | 289000 3400 0 0 36 40 55
training | 32 | 0 36 40
manufacture | 32 | 3400 0 0 10 0 0 0
alms | 32 | 0 55
terms | 32 | 3400 0 0 0 10 0 0 0
market | 32 | 相場 255 255 255 255 255 3400 0
reward | 32 | 3400 2
officers | 40 107 129 153 192 199 | 魏続 一般 84 38 1 61 74 44 39 40 × × × × / 太史慈 太守 81 28 1 82 95 65 49 70 × ○ ○ ○ / 陳横 一般 82 33 1 52 62 49 38 55 × × × × / 馬忠 未発 100 23 1 54 58 51 44 47 × × ○ × / 凌操 在野 --- 29 --- 72 83 23 14 50 × × × ○ / 呂布 君主 --- 38 --- 78 107 30 13 40 × ○ ○ ×
cities | 8 25 32 | 濮陽 呂布 3300 6700 173000 31 60 34 32 165 52 58 9 0 42 0 / 江夏 蔡瑁 3000 4700 149000 60 35 44 31 110 35 40 4 0 65 1 / 建業 太史慈 3400 0 289000 46 0 0 0 0 36 40 2 0 55 1
= 2; date 209 10; half 13 28 999; half 13 10 100; half 13 12 1000; half 13 14 99; byte 13 20 9; byte 13 2a 10; byte 13 2b 10; byte 13 1b 50; now 6 13
city window 1 | 36 | 孫権 凌操 魯粛 227000 35 3900 39 5000 63 51 33
city window 2 | 36 | 孫権 凌操 魯粛 9 120 0 66 0 67
city window 3 | 36 | 孫権 凌操 魯粛 50 10 30 0 0 0
city window 4 | 36 | 孫権 凌操 魯粛 3900 5000 3342 1410 1462 2130
date and city | 36 | 209 10 柴桑
turn |  | 209 10 張魯
city page | 13 2 0 | ｱﾝﾃｲ 安定 空白地 10000 36 1000 58 99 50 40 35
city page | 13 3 1 | ｱﾝﾃｲ 安定 空白地 0 0 0 9 0 999 0 3 10 0 0 10
city page | 36 2 0 | ｻｲｿｳ 柴桑 孫権 凌操 魯粛 諸葛瑾 30 ------ 227000 35 3900 39 5000 63 51 33
officer page | 193 1 0 | ﾘｮｳｿｳ 凌操 柴桑 太守 良好 --- --- 44 --- --- --- --- --- --- 1
officer page, skills | 193 5 1 | ﾘｮｳｿｳ 凌操 柴桑 太守 未-- ---- 無 無 無 無 無 無 無 無 無 無 無 無 有 有 無 無 無 無 無 無 無 無 有 無
goods to move | 13 | 1000 99 0 0 0 999 3 10 10
officers | 63 193 | 顧雍 一般 75 43 1 22 16 72 76 75 × × × × / 凌操 太守 83 44 1 72 83 23 14 50 × × × ○
cities | 13 26 36 | 安定 . 1000 99 10000 36 58 50 35 0 9 0 0 0 40 0 / 江陵 蔡瑁 5000 6700 247000 63 40 55 35 145 36 37 3 0 72 0 / 柴桑 凌操 3900 5000 227000 35 39 63 33 120 66 67 9 0 51 0
= 3; date 217 6; b 200 0 200; b 200 9 152; a 200 8 88; b 45 0 40; b 45 9 44; a 45 8 72; b 196 0 200; b 196 9 36; a 196 8 69; half 30 14 1; half 30 22 1000; half 30 12 30000; half 30 28 99; byte 30 1a 99; byte 30 1e 9; byte 30 1c 1; byte 30 2a 10; now 9 30
city window 1 | 30 | 劉度 劉度 ---- 333000 47 30000 99 1 40 9 1
city window 1 | 42 | 劉璋 呉蘭 ---- 323000 29 3400 57 4100 34 60 33
city window 2 | 30 | 劉度 劉度 ---- 3 115 0 51 0 55
city window 2 | 42 | 劉璋 呉蘭 ---- 5 105 0 59 2 44
city window 3 | 30 | 劉度 劉度 ---- 1000 30 60 0 99 10
city window 3 | 42 | 劉璋 呉蘭 ---- 40 40 40 0 0 0
city window 4 | 30 | 劉度 劉度 ---- 30000 1 1709 545 2697 760
city window 4 | 42 | 劉璋 呉蘭 ---- 3400 4100 2333 965 1197 1470
date and city | 30 | 217 6 零陵
date and city | 42 | 217 6 江州
turn |  | 217 6 劉度
city page | 30 3 0 | ﾚｲﾘｮｳ 零陵 劉度 劉度 ---- ---- --- ------ 333000 47 30000 99 1 40 9 1
city page | 30 4 1 | ﾚｲﾘｮｳ 零陵 劉度 劉度 ---- ---- 115 0 60 51 0 99 55 30 0 3 1000 10
city page | 42 3 0 | ｺｳｼｭｳ 江州 劉璋 呉蘭 ---- ---- 25 ------ 323000 29 3400 57 4100 34 60 33
officer page | 45 3 0 | ｹｲﾄﾞｳｴｲ 邢道栄 零陵 一般 良好 未-- ---- 48 56 26 --- 79 53 30 40
officer page, skills | 45 5 1 | ｹｲﾄﾞｳｴｲ 邢道栄 零陵 一般 未-- ---- 無 無 無 無 無 無 無 無 無 無 無 無 無 無 無 無 無 無 無 無 無 無 有 無
goods to move | 30 | 30000 1 115 1000 60 99 30 0 10
conscription | 30 | 333000 30000 1 115 51 55 9
training | 30 | 115 51 55
manufacture | 30 | 30000 1 1000 60 99 0 10
alms | 30 | 1 9
terms | 30 | 30000 1 30 1000 60 99 0 10
market | 30 | 相場 255 255 255 255 255 30000 1
reward | 30 | 30000 3
officers | 11 45 59 200 | 王累 一般 91 44 1 25 27 82 91 77 × × × × / 邢道栄 一般 72 48 40 56 79 30 26 53 × × × × / 呉蘭 太守 88 47 1 82 88 44 43 55 × ○ × × / 劉度 君主 --- 72 --- 44 53 55 62 64 ○ × × ×
cities | 27 30 42 | 武陵 金旋 3300 5600 137000 56 44 39 34 102 50 55 2 0 60 0 / 零陵 劉度 30000 1 333000 47 99 40 1 115 51 55 3 0 9 0 / 江州 呉蘭 3400 4100 323000 29 57 34 33 105 59 44 5 0 60 2
= 4; date 269 1; half 40 16 30000; half 40 26 99; half 40 14 10; half 40 22 999; byte 40 2b 10; byte 40 1c 50; byte 40 2a 99; byte 40 1f 99; now 1 40
city window 1 | 25 | 孫権 蘇飛 ---- 159000 62 4800 41 6600 49 65 33
city window 1 | 40 | 劉備 劉備 諸葛亮 402000 60 6600 75 10 56 70 50
city window 2 | 25 | 孫権 蘇飛 ---- 4 102 0 62 0 55
city window 2 | 40 | 劉備 劉備 諸葛亮 14 30000 0 65 0 99
city window 3 | 25 | 孫権 蘇飛 ---- 100 20 40 0 0 0
city window 3 | 40 | 劉備 劉備 諸葛亮 999 99 40 10 0 99
city window 4 | 25 | 孫権 蘇飛 ---- 4800 6600 3008 706 2232 1008
city window 4 | 40 | 劉備 劉備 諸葛亮 6600 10 5394 25914 4500 50000
date and city | 25 | 269 1 江夏
date and city | 40 | 269 1 成都
turn |  | 269 1 劉備
city page | 40 4 0 | ｾｲﾄ 成都 劉備 劉備 諸葛亮 尹黙 --- ------ 402000 60 6600 75 10 56 70 50
city page | 40 5 1 | ｾｲﾄ 成都 劉備 劉備 諸葛亮 尹黙 30000 0 40 65 0 0 99 99 10 14 999 99
city page | 25 4 0 | ｺｳｶ 江夏 孫権 蘇飛 ---- ---- 30 ------ 159000 62 4800 41 6600 49 65 33
officer page | 6 0 0 | ｳｾﾝ 于詮 江夏 一般 良好 --- --- 70 --- --- --- --- --- --- 1
officer page | 166 4 0 | ﾘｭｳﾋﾞ 劉備 成都 皇帝 良好 未-- ---- 108 60 85 --- 74 99 76 ---
officer page, skills | 6 5 1 | ｳｾﾝ 于詮 江夏 一般 未-- ---- 無 無 無 無 無 無 無 有 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無 無
officer page, skills | 166 5 1 | ﾘｭｳﾋﾞ 劉備 成都 皇帝 未-- ---- 有 無 有 有 無 有 無 有 無 有 無 無 無 有 無 有 無 無 無 無 無 有 有 有
goods to move | 40 | 6600 10 30000 999 40 0 99 10 99
conscription | 40 | 402000 6600 10 30000 65 99 70
training | 40 | 30000 65 99
manufacture | 40 | 6600 50 999 40 0 10 99
alms | 40 | 10 70
terms | 40 | 6600 10 99 999 40 0 10 99
market | 40 | 相場 255 255 255 255 255 6600 10
reward | 40 | 6600 14
officers | 4 6 89 166 | 尹黙 侍中 81 104 1 23 20 72 90 36 × × × × / 于詮 一般 85 70 1 60 56 44 52 61 × × × ○ / 蘇飛 太守 79 97 1 64 68 30 16 75 × × × ○ / 劉備 皇帝 --- 108 --- 60 74 76 85 99 ○ × × ×
rulers | 0 1 2 21 22 23 24 | 曹丕 60 ------ 許昌 / 劉備 --- ------ 成都 / 孫権 30 ------ 呉 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 25 28 40 | 江夏 蘇飛 4800 6600 159000 62 41 49 33 102 62 55 4 0 65 0 / 長沙 韓当 3100 6000 363000 56 43 52 36 98 63 50 3 0 60 0 / 成都 劉備 6600 10 402000 60 75 56 50 30000 65 99 14 0 70 0
= 5; date 200 8; leaves 36; half 36 12 100; half 36 10 99; half 36 16 1000; half 36 24 100; byte 36 1e 99; byte 36 1a 9; byte 36 2a 1; byte 36 1f 50; now 0 36
city window 1 | 31 | 孫権 凌統 ---- 181000 48 3600 40 6500 72 60 41
city window 2 | 31 | 孫権 凌統 ---- 5 101 0 63 0 62
city window 3 | 31 | 孫権 凌統 ---- 60 20 0 0 0 0
city window 4 | 31 | 孫権 凌統 ---- 3600 6500 3237 853 1728 1254
date and city | 31 | 200 8 寿春
turn |  | 200 8 曹叡
city page | 36 5 0 | ｻｲｿｳ 柴桑 空白地 9900 42 100 9 6900 68 99 40
city page | 36 0 1 | ｻｲｿｳ 柴桑 空白地 ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
city page | 31 5 0 | ｼﾞｭｼｭﾝ 寿春 孫権 凌統 ---- ---- 45 ------ 181000 48 3600 40 6500 72 60 41
officer page | 73 1 0 | ｾﾂｿｳ 薛綜 柴桑 在野 良好 --- --- 27 --- --- --- --- --- --- ---
officer page, skills | 73 5 1 | ｾﾂｿｳ 薛綜 柴桑 在野 ---- ---- 無 有 無 無 無 無 無 無 無 無 無 無 無 有 無 有 無 無 無 無 無 有 無 無
goods to move | 36 | 100 6900 1000 60 100 0 0 0 1
officers | 59 73 83 148 | 周魴 一般 80 24 1 50 58 72 79 60 × × × ○ / 薛綜 在野 --- 27 --- 30 34 63 73 66 × × × × / 孫匡 在野 --- 14 --- 57 45 57 66 51 × × × × / 凌統 太守 82 11 1 70 81 58 56 62 × ○ × ○
cities | 29 31 36 | 桂陽 . 100 300 273000 58 47 43 49 0 0 0 0 0 50 0 / 寿春 凌統 3600 6500 181000 48 40 72 41 101 63 62 5 0 60 0 / 柴桑 . 100 6900 9900 42 9 68 40 1000 63 50 0 0 99 2
= 0; date 207 8; leaves 8 99; half 8 14 1; half 8 12 1; half 8 22 10; half 8 24 30000; byte 8 1a 1; byte 8 2b 10; byte 8 1c 1; byte 8 1f 9; now 10 8
city window 1 | 1 | 公孫瓚 公孫瓚 ---- 77000 26 2600 42 5500 24 65 21
city window 1 | 8 | 喬瑁 喬瑁 ---- 161000 30 1 1 1 31 60 1
city window 2 | 1 | 公孫瓚 公孫瓚 ---- 3 120 0 60 0 40
city window 2 | 8 | 喬瑁 喬瑁 ---- 1 80 0 40 1 9
city window 3 | 1 | 公孫瓚 公孫瓚 ---- 20 60 0 0 0 0
city window 3 | 8 | 喬瑁 喬瑁 ---- 10 30 30000 10 0 0
city window 4 | 1 | 公孫瓚 公孫瓚 ---- 2600 5500 2822 560 1170 780
city window 4 | 8 | 喬瑁 喬瑁 ---- 1 1 2555 240 750 320
date and city | 1 | 207 8 北平
date and city | 8 | 207 8 濮陽
turn |  | 207 8 喬瑁
city page | 8 0 0 | ﾎﾞｸﾖｳ 濮陽 喬瑁 喬瑁 ---- ---- --- ------ ---- ---- ---- ---- ---- ---- ---- ----
city page | 8 1 1 | ﾎﾞｸﾖｳ 濮陽 喬瑁 喬瑁 ---- ---- ---- 1 ---- ---- 0 0 ---- ---- 10 1 ---- 0
city page | 1 0 1 | ﾎｸﾍｲ 北平 公孫瓚 公孫瓚 ---- ---- ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
officer page | 37 1 0 | ｷｮｳﾎﾞｳ 喬瑁 濮陽 君主 良好 --- --- 57 --- --- --- --- --- --- ---
officer page | 50 2 0 | ｺｳｼﾞｭﾝ 高順 濮陽 未発 良好 --- --- 49 --- --- --- --- --- --- ---
officer page, skills | 37 5 1 | ｷｮｳﾎﾞｳ 喬瑁 濮陽 君主 未-- ---- 無 無 無 無 無 無 無 無 無 無 無 無 無 有 無 無 無 無 無 無 無 有 無 無
officer page, skills | 50 5 1 | ｺｳｼﾞｭﾝ 高順 濮陽 未発 未-- ---- 無 無 無 無 無 無 無 無 有 有 無 無 無 無 無 無 無 無 無 無 無 有 無 無
goods to move | 8 | 1 1 80 10 30000 0 30 10 0
conscription | 8 | 161000 1 1 80 40 9 60
training | 8 | 80 40 9
manufacture | 8 | 1 1 10 30000 0 10 0
alms | 8 | 1 60
terms | 8 | 1 1 30 10 30000 0 10 0
market | 8 | 相場 255 255 255 255 255 1 1
officers | 35 37 44 50 54 115 | 魏続 未発 100 51 1 61 74 44 39 40 × × × × / 喬瑁 君主 --- 57 --- 50 61 58 38 35 × × × × / 厳綱 一般 75 44 1 55 68 49 36 39 × × × × / 高順 未発 100 49 1 68 68 52 41 69 ○ × × × / 公孫瓚 君主 --- 54 --- 67 81 67 66 59 × ○ ○ × / 程昱 在野 --- 66 --- 82 25 91 80 74 × × × ×
cities | 1 8 30 | 北平 公孫瓚 2600 5500 77000 26 42 24 21 120 60 40 3 0 65 0 / 濮陽 喬瑁 1 1 161000 30 1 31 1 80 40 9 1 0 60 1 / 零陵 . 100 300 270000 50 42 36 36 0 0 0 0 0 46 2
= 1; date 259 1; captive 34 26; half 26 22 100; half 26 10 30000; half 26 16 9; half 26 12 99; byte 26 1a 9; byte 26 1f 1; byte 26 1b 50; byte 26 1e 10; now 5 26
city window 1 | 17 | 劉備 関羽 ---- 196000 57 3400 43 6000 56 72 45
city window 1 | 26 | 劉表 霍峻 ---- 3000000 62 99 9 5800 50 10 32
city window 2 | 17 | 劉備 関羽 ---- 4 96 0 52 1 70
city window 2 | 26 | 劉表 霍峻 ---- 1 9 1 32 0 1
city window 3 | 17 | 劉備 関羽 ---- 30 40 0 0 0 0
city window 3 | 26 | 劉表 霍峻 ---- 100 0 20 0 0 0
city window 4 | 17 | 劉備 関羽 ---- 3400 6000 4498 738 2538 1084
city window 4 | 26 | 劉表 霍峻 ---- 99 5800 2427 127 1705 186
date and city | 17 | 259 1 徐州
date and city | 26 | 259 1 江陵
turn |  | 259 1 劉表
city page | 26 1 0 | ｺｳﾘｮｳ 江陵 劉表 霍峻 ---- ---- --- ------ 3000000 62 99 9 5800 50 10 32
city page | 26 2 1 | ｺｳﾘｮｳ 江陵 劉表 霍峻 ---- ---- 9 0 20 32 1 0 1 0 0 1 100 0
city page | 17 1 1 | ｼﾞｮｼｭｳ 徐州 劉備 関羽 ---- ---- ---- 1 ---- ---- 0 0 ---- ---- 0 4 ---- 0
officer page | 73 1 0 | ｼｭｳｷﾝ 周昕 江陵 捕虜 良好 --- --- 100 --- --- --- --- --- --- ---
officer page, skills | 73 5 1 | ｼｭｳｷﾝ 周昕 江陵 捕虜 ---- ---- 無 無 無 無 無 無 無 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無 有 無
goods to move | 26 | 99 5800 9 100 20 0 0 0 0
conscription | 26 | 3000000 99 5800 9 32 1 10
training | 26 | 9 32 1
manufacture | 26 | 99 32 100 20 0 0 0
alms | 26 | 5800 10
terms | 26 | 99 5800 0 100 20 0 0 0
market | 26 | 相場 255 255 255 255 255 99 5800
reward | 26 | 99 1
officers | 23 30 38 73 | 霍峻 太守 82 91 1 65 67 66 53 70 × × × ○ / 関羽 太守 100 97 1 100 104 82 65 96 ○ ○ × ○ / 簡雍 一般 85 87 1 39 39 70 76 77 × × × × / 周昕 捕虜 --- 100 --- 55 73 40 29 34 × × ○ ×
rulers | 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 21 22 23 24 | 劉繇 20 ------ 寿春 / 袁術 40 ------ 宛 / 袁紹 30 ------ 南皮 / 李傕 30 ------ 長安 / 王朗 20 ------ 会稽 / 劉表 --- ------ 襄陽 / 曹操 20 ------ 洛陽 / 劉備 10 ------ 下邳 / 孫策 50 ------ 廬江 / 呂布 30 ------ 濮陽 / 張魯 25 ------ 漢中 / 劉璋 20 ------ 成都 / 公孫瓚 30 ------ 北平 / 厳白虎 40 ------ 呉 / 馬騰 20 ------ 西涼 / 孔融 30 ------ 北海 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 17 26 31 | 徐州 関羽 3400 6000 196000 57 43 56 45 96 52 70 4 0 72 1 / 江陵 霍峻 99 5800 3000000 62 9 50 32 9 32 1 1 1 10 0 / 寿春 劉繇 3700 5500 154000 45 31 68 33 106 36 20 4 0 58 0
= 2; date 217 2; player 2; charge 34 1; half 34 16 1000; half 34 12 1000; half 34 22 10000; half 34 26 100; byte 34 1f 99; byte 34 1a 99; byte 34 1e 99; byte 34 2a 1; now 2 34
city window 1 | 34 | 孫権 孫静 ---- 129000 39 1000 99 5500 64 99 37
city window 1 | 37 | 張魯 張魯 ---- 176000 51 4200 74 7800 42 62 43
city window 2 | 34 | 孫権 孫静 ---- 3 1000 0 60 1 99
city window 2 | 37 | 張魯 張魯 ---- 4 152 0 39 0 75
city window 3 | 34 | 孫権 孫静 ---- 10000 100 0 0 0 1
city window 3 | 37 | 張魯 張魯 ---- 70 0 0 0 0 0
city window 4 | 34 | 孫権 孫静 ---- 1000 5500 4634 3300 2679 4450
city window 4 | 37 | 張魯 張魯 ---- 4200 7800 3725 756 3024 1058
date and city | 34 | 217 2 委任軍事会稽
date and city | 37 | 217 2 漢中
turn |  | 217 2 孫権
city page | 34 2 0 | ｶｲｹｲ 会稽 委任軍事 孫権 孫静 ---- ---- --- ------ 129000 39 1000 99 5500 64 99 37
city page | 34 3 1 | ｶｲｹｲ 会稽 委任軍事 孫権 孫静 ---- ---- 1000 1 0 60 0 0 99 100 0 3 10000 1
city page | 37 2 1 | ｶﾝﾁｭｳ 漢中 張魯 張魯 ---- ---- 152 0 0 39 0 0 75 0 0 4 70 0
officer page | 104 2 0 | ｿﾝｾｲ 孫静 会稽 太守 良好 --- --- 62 --- --- --- --- --- --- 1
officer page | 126 0 0 | ﾁｮｳﾛ 張魯 漢中 君主 良好 --- --- 49 --- --- --- --- --- --- ---
officer page, skills | 104 5 1 | ｿﾝｾｲ 孫静 会稽 太守 未-- ---- 無 無 無 無 無 無 無 無 無 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無
officer page, skills | 126 5 1 | ﾁｮｳﾛ 張魯 漢中 君主 未-- ---- 無 無 有 無 無 無 有 無 無 無 無 無 無 無 有 無 有 無 有 無 無 有 無 有
goods to move | 34 | 1000 5500 1000 10000 0 0 100 0 1
conscription | 34 | 129000 1000 5500 1000 60 99 99
training | 34 | 1000 60 99
manufacture | 34 | 1000 37 10000 0 0 0 1
alms | 34 | 5500 99
terms | 34 | 1000 5500 100 10000 0 0 0 1
market | 34 | 相場 255 255 255 255 255 1000 5500
reward | 34 | 1000 3
officers | 8 15 104 126 141 | 閻圃 一般 88 54 1 33 32 80 77 55 × × × × / 王朗 在野 --- 65 --- 52 41 63 62 63 × × × × / 孫静 太守 93 62 1 62 61 62 59 63 × × × × / 張魯 君主 --- 49 --- 77 69 81 67 91 × × × × / 董襲 一般 69 48 1 64 70 37 36 51 × × × ○
cities | 32 34 37 | 建業 孫権 3500 5500 293000 49 39 72 48 192 61 68 8 0 60 0 / 会稽 孫静 1000 5500 129000 39 99 64 37 1000 60 99 3 0 99 1 / 漢中 張魯 4200 7800 176000 51 74 42 43 152 39 75 4 0 62 0
= 3; date 272 6; player 0; charge 0 2; half 0 16 30000; half 0 12 100; half 0 28 999; half 0 26 10000; byte 0 1b 50; byte 0 20 99; byte 0 1f 10; byte 0 1c 10; now 0 0
city window 1 | 0 | 曹操 公孫康 ---- 69000 26 100 41 5100 50 48 10
city window 1 | 37 | 張魯 張魯 ---- 179000 55 4100 78 9200 43 72 44
city window 2 | 0 | 曹操 公孫康 ---- 4 30000 0 99 0 10
city window 2 | 37 | 張魯 張魯 ---- 4 192 0 38 0 77
city window 3 | 0 | 曹操 公孫康 ---- 30 10000 0 0 999 0
city window 3 | 37 | 張魯 張魯 ---- 90 0 10 0 0 0
city window 4 | 0 | 曹操 公孫康 ---- 100 5100 3175 24864 1123 50000
city window 4 | 37 | 張魯 張魯 ---- 4100 9200 4017 876 3400 1218
date and city | 0 | 272 6 委任内政襄平
date and city | 37 | 272 6 漢中
turn |  | 272 6 曹操
city page | 0 3 0 | ｼﾞｮｳﾍｲ 襄平 委任内政 曹操 公孫康 ---- ---- --- ------ 69000 26 100 41 5100 50 48 10
city page | 0 4 1 | ｼﾞｮｳﾍｲ 襄平 委任内政 曹操 公孫康 ---- ---- 30000 0 0 99 0 999 10 10000 0 4 30 0
city page | 37 3 1 | ｶﾝﾁｭｳ 漢中 張魯 張魯 ---- ---- 192 0 10 38 0 0 77 0 0 4 90 0
officer page | 51 3 0 | ｺｳｿﾝｷｮｳ 公孫恭 襄平 一般 良好 未-- ---- 90 73 50 --- 71 73 70 1
officer page, skills | 51 5 1 | ｺｳｿﾝｷｮｳ 公孫恭 襄平 一般 未-- ---- 有 有 無 無 無 無 無 無 無 無 無 無 無 無 有 無 無 無 有 無 無 無 無 有
goods to move | 0 | 100 5100 30000 30 0 999 10000 0 0
conscription | 0 | 69000 100 5100 30000 99 10 48
training | 0 | 30000 99 10
manufacture | 0 | 100 10 30 0 999 0 0
alms | 0 | 5100 48
terms | 0 | 100 5100 10000 30 0 999 0 0
market | 0 | 相場 255 255 255 255 255 100 5100
reward | 0 | 100 4
officers | 5 51 52 132 | 閻圃 一般 88 109 1 33 32 80 77 55 × × × × / 公孫恭 一般 75 90 1 73 71 70 50 73 × × × × / 公孫康 太守 72 91 1 61 70 63 50 71 ○ × × × / 張魯 君主 --- 104 --- 77 69 81 67 91 × × × ×
cities | 0 33 37 | 襄平 公孫康 100 5100 69000 26 41 50 10 30000 99 10 4 0 48 0 / 呉 孫桓 3500 6300 255000 44 37 70 35 82 61 65 6 0 58 0 / 漢中 張魯 4100 9200 179000 55 78 43 44 192 38 77 4 0 72 0
= 4; date 240 7; roves 0; purse 0 99 10 30000 50 60; half 24 28 1000; half 24 22 99; half 24 12 1; half 24 26 99; byte 24 20 50; byte 24 2a 50; byte 24 1c 1; byte 24 1e 10; now 0 24
city window 1 | 25 | 孫権 蘇飛 ---- 159000 62 4800 41 6600 49 65 33
city window 2 | 25 | 孫権 蘇飛 ---- 4 102 0 62 0 55
city window 3 | 25 | 孫権 蘇飛 ---- 100 20 40 0 0 0
city window 4 | 25 | 孫権 蘇飛 ---- 4800 6600 3008 706 2232 1008
date and city | 25 | 240 7 江夏
turn |  | 240 7 曹丕
city page | 24 4 0 | ｼﾞｮｳﾖｳ 上庸 空白地 424000 58 1 39 5100 48 10 1
city page | 24 5 1 | ｼﾞｮｳﾖｳ 上庸 空白地 125 4 80 50 0 1000 59 99 0 0 99 50
city page | 25 4 1 | ｺｳｶ 江夏 孫権 蘇飛 ---- ---- 102 0 40 62 0 0 55 20 0 4 100 0
officer page | 6 0 0 | ｳｾﾝ 于詮 江夏 一般 良好 --- --- 41 --- --- --- --- --- --- 1
officer page | 23 5 0 | ｶｺｳｲ 夏侯威 上庸 在野 良好 ---- ---- 36 74 64 --- 79 73 71 ---
officer page, skills | 6 5 1 | ｳｾﾝ 于詮 江夏 一般 未-- ---- 無 無 無 無 無 無 無 有 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無 無
officer page, skills | 23 5 1 | ｶｺｳｲ 夏侯威 上庸 在野 ---- ---- 無 有 無 無 有 無 有 無 無 無 無 有 無 無 無 無 無 無 無 無 無 有 無 有
goods to move | 24 | 1 5100 125 99 80 1000 99 0 50
force without a city | 24 | 空白地 曹丕 99 10 30000 8
officers | 6 23 76 89 | 于詮 一般 85 41 1 60 56 44 52 61 × × × ○ / 夏侯威 在野 --- 36 --- 74 79 71 64 73 × × ○ × / 申耽 在野 --- 52 --- 60 72 55 48 60 × × × × / 蘇飛 太守 79 68 1 64 68 30 16 75 × × × ○
rulers | 0 1 2 21 22 23 24 | 曹丕 --- ------ 許昌 / 劉備 40 ------ 成都 / 孫権 50 ------ 呉 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 24 25 34 | 上庸 . 1 5100 424000 58 39 48 1 125 50 59 0 0 10 4 / 江夏 蘇飛 4800 6600 159000 62 41 49 33 102 62 55 4 0 65 0 / 会稽 甘寧 3600 5900 135000 45 42 69 41 97 66 51 3 0 68 0
= 5; date 209 11; pact 0 1 255; relation 0 2 25; relation 0 1 0; half 7 26 1; half 7 12 100; half 7 14 10; half 7 22 999; byte 7 1c 10; byte 7 2b 50; byte 7 2a 9; byte 7 1e 10; now 0 7
city window 1 | 7 | 曹叡 陳矯 ---- 100000 47 100 92 10 40 10 10
city window 1 | 22 | 曹叡 楊秋 賈充 430000 60 4800 32 5700 36 58 32
city window 2 | 7 | 曹叡 陳矯 ---- 2 101 0 73 0 51
city window 2 | 22 | 曹叡 楊秋 賈充 2 109 0 70 0 52
city window 3 | 7 | 曹叡 陳矯 ---- 999 1 40 50 0 9
city window 3 | 22 | 曹叡 楊秋 賈充 60 80 40 0 0 0
city window 4 | 7 | 曹叡 陳矯 ---- 100 10 1810 503 2604 704
city window 4 | 22 | 曹叡 楊秋 賈充 4800 5700 2100 577 1920 836
date and city | 7 | 209 11 北海
date and city | 22 | 209 11 新野
turn |  | 209 11 曹叡
city page | 7 5 0 | ﾎｯｶｲ 北海 曹叡 陳矯 ---- ---- --- ------ 100000 47 100 92 10 40 10 10
city page | 7 0 1 | ﾎｯｶｲ 北海 曹叡 陳矯 ---- ---- ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
city page | 22 5 1 | ｼﾝﾔ 新野 曹叡 楊秋 賈充 ---- 109 0 40 70 0 0 52 80 0 2 60 0
officer page | 10 4 0 | ｵｳｼｭｳ 王修 北海 一般 良好 未-- ---- 38 41 67 80 40 69 66 1
officer page, skills | 10 5 1 | ｵｳｼｭｳ 王修 北海 一般 未-- ---- 無 有 有 無 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無 有 無 有 無 無
goods to move | 7 | 100 10 101 999 40 0 1 50 9
conscription | 7 | 100000 100 10 101 73 51 10
training | 7 | 101 73 51
manufacture | 7 | 100 10 999 40 0 50 9
alms | 7 | 10 10
terms | 7 | 100 10 1 999 40 0 50 9
market | 7 | 相場 255 255 255 255 255 100 10
reward | 7 | 100 2
officers | 10 27 101 134 | 王修 一般 80 38 1 41 40 66 67 69 × × × × / 賈充 軍師 88 65528 1 53 29 90 81 61 × × × × / 陳矯 太守 75 39 1 22 16 67 79 70 × × × × / 楊秋 太守 75 35 1 58 66 17 12 34 × ○ × ×
rulers | 0 1 2 21 22 23 24 | 曹叡 --- ------ 許昌 / 劉禅 0 5年3カ月 成都 / 孫権 25 ------ 建業 / 南蛮王 40 ------ ---- / 羌王 40 ------ ---- / 烏丸王 40 ------ ---- / 山越王 40 ------ ----
cities | 7 22 35 | 北海 陳矯 100 10 100000 47 92 40 10 101 73 51 2 0 10 0 / 新野 楊秋 4800 5700 430000 60 32 36 32 109 70 52 2 0 58 0 / 廬江 孫登 4000 7800 155000 42 43 71 43 86 67 63 2 0 70 0
= 0; date 260 2; report 6 25 0; half 25 16 999; half 25 26 99; half 25 24 99; half 25 12 1000; byte 25 1b 9; byte 25 2a 99; byte 25 1a 10; byte 25 1c 1; now 6 25
city window 1 | 8 | 喬瑁 喬瑁 ---- 161000 30 3100 60 6200 31 60 32
city window 1 | 25 | 劉表 黄祖 ---- 136000 60 1000 10 4500 9 65 1
city window 2 | 8 | 喬瑁 喬瑁 ---- 1 80 0 40 1 30
city window 2 | 25 | 劉表 黄祖 ---- 2 999 0 50 0 30
city window 3 | 8 | 喬瑁 喬瑁 ---- 30 30 0 0 0 0
city window 3 | 25 | 劉表 黄祖 ---- 40 99 99 0 0 99
city window 4 | 8 | 喬瑁 喬瑁 ---- 3100 6200 2555 240 1650 320
city window 4 | 25 | 劉表 黄祖 ---- 1000 4500 1716 3247 1440 4396
date and city | 8 | 260 2 濮陽
date and city | 25 | 260 2 江夏
turn |  | 260 2 曹操
city page | 25 0 0 | ｺｳｶ 江夏 劉表 黄祖 ---- 韓嵩 15 ------ ---- ---- ---- ---- ---- ---- ---- ----
city page | 25 1 1 | ｺｳｶ 江夏 劉表 黄祖 ---- 韓嵩 ---- 0 ---- ---- 0 0 ---- ---- 0 2 ---- 99
city page | 8 0 0 | ﾎﾞｸﾖｳ 濮陽 喬瑁 喬瑁 ---- ---- 25 ------ ---- ---- ---- ---- ---- ---- ---- ----
officer page | 52 4 0 | ｺｳｿ 黄祖 江夏 太守 良好 未-- ---- 108 60 27 88 68 32 50 1
officer page, skills | 52 5 1 | ｺｳｿ 黄祖 江夏 太守 未-- ---- 無 無 無 無 有 無 無 無 無 無 無 有 無 無 無 無 無 無 無 無 無 無 有 無
goods to move | 25 | 1000 4500 999 40 99 0 99 0 99
conscription | 25 | 136000 1000 4500 999 50 30 65
training | 25 | 999 50 30
manufacture | 25 | 1000 1 40 99 0 0 99
alms | 25 | 4500 65
terms | 25 | 1000 4500 99 40 99 0 0 99
market | 25 | 相場 255 255 255 255 255 1000 4500
reward | 25 | 1000 2
officers | 28 37 52 | 韓嵩 侍中 78 106 1 28 37 70 86 55 × × × × / 喬瑁 君主 --- 110 --- 50 61 58 38 35 × × × × / 黄祖 太守 88 108 1 60 68 50 27 32 × × ○ ×
cities | 8 25 36 | 濮陽 喬瑁 3100 6200 161000 30 60 31 32 80 40 30 1 0 60 1 / 江夏 黄祖 1000 4500 136000 60 10 9 1 999 50 30 2 0 65 0 / 柴桑 . 100 300 200000 32 36 66 34 0 0 0 0 0 44 1
= 1; date 266 8; works 23 3 0; half 23 28 9; half 23 26 1000; half 23 22 30000; half 23 12 10; byte 23 1b 99; byte 23 2a 1; byte 23 1e 10; byte 23 1a 9; now 5 23
city window 1 | 23 | 劉表 劉表 ---- 585000 70 10 9 9200 99 10 55
city window 1 | 33 | 厳白虎 厳白虎 ---- 229000 37 3100 32 4600 68 44 35
city window 2 | 23 | 劉表 劉表 ---- 5 134 0 30 1 25
city window 2 | 33 | 厳白虎 厳白虎 ---- 2 72 0 40 2 33
city window 3 | 23 | 劉表 劉表 ---- 30000 1000 60 0 9 1
city window 3 | 33 | 厳白虎 厳白虎 ---- 40 20 0 0 0 0
city window 4 | 23 | 劉表 劉表 ---- 10 9200 3905 902 2310 1336
city window 4 | 33 | 厳白虎 厳白虎 ---- 3100 4600 3344 316 1456 438
date and city | 23 | 266 8 襄陽
date and city | 33 | 266 8 呉
turn |  | 266 8 劉表
city page | 23 1 0 | ｼﾞｮｳﾖｳ 襄陽 劉表 劉表 ---- 韓嵩 --- ------ 585000 70 10 9 9200 99 10 55
city page | 23 2 1 | ｼﾞｮｳﾖｳ 襄陽 劉表 劉表 ---- 韓嵩 134 1 60 30 0 9 25 1000 0 5 30000 1
city page | 33 1 0 | ｺﾞ 呉 厳白虎 厳白虎 ---- ---- 40 ------ 229000 37 3100 32 4600 68 44 35
officer page | 17 5 0 | ｶｲﾘｮｳ 蒯良 襄陽 一般 良好 未-- ---- 111 41 82 87 31 64 85 1
officer page | 52 4 0 | ｹﾞﾝﾖ 厳輿 呉 一般 良好 未-- ---- 114 45 48 91 72 45 47 1
officer page, skills | 17 5 1 | ｶｲﾘｮｳ 蒯良 襄陽 一般 未-- ---- 無 有 有 有 有 有 無 無 有 無 無 無 無 無 有 無 無 無 有 無 無 有 無 有
officer page, skills | 52 5 1 | ｹﾞﾝﾖ 厳輿 呉 一般 未-- ---- 無 無 無 無 無 無 無 無 無 無 無 有 無 有 有 無 無 無 無 無 無 無 無 無
goods to move | 23 | 10 9200 134 30000 60 9 1000 0 1
conscription | 23 | 585000 10 9200 134 30 25 10
training | 23 | 134 30 25
manufacture | 23 | 10 55 30000 60 9 0 1
alms | 23 | 9200 10
terms | 23 | 10 9200 1000 30000 60 9 0 1
market | 23 | 相場 255 255 255 255 255 10 9200
reward | 23 | 10 5
officers | 17 51 52 110 188 | 蒯良 一般 87 111 1 41 31 85 82 64 × × × × / 厳白虎 君主 --- 116 --- 71 76 51 47 56 × × × ○ / 厳輿 一般 91 114 1 45 72 47 48 45 × × ○ × / 張允 在野 --- 103 --- 50 58 60 69 45 × × ○ ○ / 劉表 君主 --- 124 --- 70 65 69 74 68 × × × ×
cities | 23 33 37 | 襄陽 劉表 10 9200 585000 70 9 99 55 134 30 25 5 0 10 1 / 呉 厳白虎 3100 4600 229000 37 32 68 35 72 40 33 2 0 44 2 / 漢中 張魯 3900 6000 170000 50 71 43 42 75 32 68 4 0 51 0
= 2; date 272 6; half 35 12 60000; half 35 14 60000; half 35 10 60000; half 35 26 60000; byte 35 2a 100; byte 35 2b 100; byte 35 1b 100; byte 35 19 100; now 2 35
city window 1 | 33 | 孫権 孫瑜 ---- 242000 39 2900 31 4800 67 48 34
city window 1 | 35 | 孫権 周泰 ---- 6000000 100 60000 33 60000 100 60 38
city window 2 | 33 | 孫権 孫瑜 ---- 2 102 0 60 0 67
city window 2 | 35 | 孫権 周泰 ---- 6 142 0 67 0 65
city window 3 | 33 | 孫権 孫瑜 ---- 50 20 0 0 0 0
city window 3 | 35 | 孫権 周泰 ---- 50 60000 20 100 0 100
city window 4 | 33 | 孫権 孫瑜 ---- 2900 4800 3747 556 1536 808
city window 4 | 35 | 孫権 周泰 ---- 60000 60000 3900 1126 3200 1668
date and city | 33 | 272 6 呉
date and city | 35 | 272 6 廬江
turn |  | 272 6 孫権
city page | 35 2 0 | ﾛｺｳ 廬江 孫権 周泰 ---- ---- --- ------ 6000000 100 60000 33 60000 100 60 38
city page | 35 3 1 | ﾛｺｳ 廬江 孫権 周泰 ---- ---- 142 0 20 67 0 0 65 60000 100 6 50 100
city page | 33 2 0 | ｺﾞ 呉 孫権 孫瑜 ---- 張紘 --- ------ 242000 39 2900 31 4800 67 48 34
officer page | 71 5 0 | ｼｭｳﾀｲ 周泰 廬江 太守 良好 未-- ---- 109 78 54 83 84 67 60 1
officer page | 105 3 0 | ｿﾝﾕ 孫瑜 呉 太守 良好 未-- ---- 95 72 55 --- 65 72 54 1
officer page, skills | 71 5 1 | ｼｭｳﾀｲ 周泰 廬江 太守 未-- ---- 無 無 無 無 無 無 無 有 無 有 無 有 有 無 無 有 無 無 有 有 無 有 有 有
officer page, skills | 105 5 1 | ｿﾝﾕ 孫瑜 呉 太守 未-- ---- 無 有 無 無 無 無 有 無 無 有 無 無 有 有 無 無 無 無 有 有 無 有 有 無
goods to move | 35 | 60000 60000 142 50 20 0 60000 100 100
conscription | 35 | 6000000 60000 60000 142 67 65 60
training | 35 | 142 67 65
manufacture | 35 | 60000 38 50 20 0 100 100
alms | 35 | 60000 60
terms | 35 | 60000 60000 60000 50 20 0 100 100
market | 35 | 相場 255 255 255 255 255 60000 60000
reward | 35 | 60000 6
officers | 34 69 71 105 116 | 闞沢 一般 85 98 1 65 44 78 83 72 × × × × / 謝旌 未発 100 94 1 71 73 24 27 30 × × × × / 周泰 太守 83 109 1 78 84 60 54 67 ○ × ○ ○ / 孫瑜 太守 91 95 1 72 65 54 55 72 ○ × × ○ / 張紘 侍中 85 122 1 27 19 87 96 84 × × × ×
cities | 33 35 38 | 呉 孫瑜 2900 4800 242000 39 31 67 34 102 60 67 2 0 48 0 / 廬江 周泰 60000 60000 6000000 100 33 100 38 142 67 65 6 0 60 0 / 下弁 . 100 300 111000 42 65 43 42 0 0 0 0 0 40 0
= 3; date 256 2; half 42 22 0; half 42 28 0; half 42 12 0; half 42 14 0; byte 42 1b 0; byte 42 19 0; byte 42 2a 0; byte 42 20 0; now 4 42
city window 1 | 32 | 孫権 孫権 ---- 298000 54 5900 42 9200 78 68 55
city window 1 | 42 | 劉璋 呉蘭 ---- 323000 0 0 57 0 0 60 33
city window 2 | 32 | 孫権 孫権 ---- 12 272 0 67 0 66
city window 2 | 42 | 劉璋 呉蘭 ---- 5 105 0 0 2 44
city window 3 | 32 | 孫権 孫権 ---- 100 40 80 0 0 0
city window 3 | 42 | 劉璋 呉蘭 ---- 0 40 40 0 0 0
city window 4 | 32 | 孫権 孫権 ---- 5900 9200 6107 2016 2916 2938
city window 4 | 42 | 劉璋 呉蘭 ---- 0 0 1697 965 0 1470
date and city | 32 | 256 2 建業
date and city | 42 | 256 2 江州
turn |  | 256 2 劉璋
city page | 42 3 0 | ｺｳｼｭｳ 江州 劉璋 呉蘭 ---- ---- --- ------ 323000 0 0 57 0 0 60 33
city page | 42 4 1 | ｺｳｼｭｳ 江州 劉璋 呉蘭 ---- ---- 105 2 40 0 0 0 44 40 0 5 0 0
city page | 32 3 0 | ｹﾝｷﾞｮｳ 建業 孫権 孫権 ---- 張昭 30 ------ 298000 54 5900 42 9200 78 68 55
officer page | 11 5 0 | ｵｳﾙｲ 王累 江州 一般 良好 未-- ---- 83 25 91 91 27 77 82 1
officer page | 181 1 0 | ﾖｳｶﾞｲ 雍闓 江州 未発 良好 --- --- 87 --- --- --- --- --- --- ---
officer page, skills | 11 5 1 | ｵｳﾙｲ 王累 江州 一般 未-- ---- 有 有 有 有 無 無 有 無 無 無 無 無 無 無 無 有 無 無 無 無 無 無 無 無
officer page, skills | 181 5 1 | ﾖｳｶﾞｲ 雍闓 江州 未発 未-- ---- 無 無 無 無 無 無 無 有 有 無 無 無 無 有 有 無 無 無 無 無 無 無 無 無
goods to move | 42 | 0 0 105 0 40 0 40 0 0
conscription | 42 | 323000 0 0 105 0 44 60
training | 42 | 105 0 44
manufacture | 42 | 0 33 0 40 0 0 0
alms | 42 | 0 60
terms | 42 | 0 0 40 0 40 0 0 0
market | 42 | 相場 255 255 255 255 255 0 0
reward | 42 | 0 5
officers | 11 59 105 171 181 210 | 王累 一般 91 83 1 25 27 82 91 77 × × × × / 呉蘭 太守 88 86 1 82 88 44 43 55 × ○ × × / 孫権 君主 --- 74 --- 89 85 87 73 97 ○ × × ○ / 龐義 在野 --- 82 --- 31 29 60 73 68 × × × × / 雍闓 未発 100 87 1 55 74 42 30 51 × × × × / 呂凱 在野 --- 82 --- 30 43 67 75 70 × × × ×
cities | 32 39 42 | 建業 孫権 5900 9200 298000 54 42 78 55 272 67 66 12 0 68 0 / 梓潼 呉懿 3500 6100 275000 50 65 42 46 110 56 42 5 0 60 3 / 江州 呉蘭 0 0 323000 0 57 0 33 105 0 44 5 0 60 2
= 4; date 279 10; half 0 14 999; half 0 28 30000; half 0 22 1000; half 0 24 1; byte 0 20 99; byte 0 19 1; byte 0 1c 50; byte 0 1e 10; now 2 0
city window 1 | 1 | 曹丕 公孫康 ---- 89000 33 2700 45 4100 31 60 28
city window 2 | 1 | 曹丕 公孫康 ---- 7 201 0 60 1 66
city window 3 | 1 | 曹丕 公孫康 ---- 30 60 0 0 0 0
city window 4 | 1 | 曹丕 公孫康 ---- 2700 4100 3072 1303 1539 1854
date and city | 1 | 279 10 北平
turn |  | 279 10 孫権
city page | 0 4 0 | ｼﾞｮｳﾍｲ 襄平 空白地 70000 1 100 41 999 26 10 50
city page | 0 5 1 | ｼﾞｮｳﾍｲ 襄平 空白地 0 0 1 99 0 30000 0 5 0 0 1000 0
city page | 1 4 0 | ﾎｸﾍｲ 北平 曹丕 公孫康 ---- ---- 40 ------ 89000 33 2700 45 4100 31 60 28
officer page | 49 1 0 | ｺｳｿﾝｺｳ 公孫康 北平 太守 良好 --- --- 98 --- --- --- --- --- --- 1
officer page, skills | 49 5 1 | ｺｳｿﾝｺｳ 公孫康 北平 太守 未-- ---- 無 無 無 無 無 無 無 無 有 有 無 無 無 無 有 無 無 無 無 無 無 有 無 無
goods to move | 0 | 100 999 0 1000 1 30000 5 0 0
officers | 27 49 | 賈範 一般 78 82 1 60 68 64 45 79 × × × × / 公孫康 太守 72 98 1 61 70 63 50 71 ○ × × ×
cities | 0 1 40 | 襄平 . 100 999 70000 1 41 26 50 0 99 0 0 0 10 0 / 北平 公孫康 2700 4100 89000 33 45 31 28 201 60 66 7 0 60 1 / 成都 劉備 6600 9300 402000 60 75 56 59 268 65 77 14 0 70 0
= 5; date 240 10; b 111 0 40; b 111 9 63; a 111 8 22; b 9 0 40; b 9 9 155; a 9 8 33; b 12 0 40; b 12 9 174; a 12 8 12; half 12 14 9999; half 12 10 99; half 12 12 1000; half 12 22 10; byte 12 20 9; byte 12 1b 10; byte 12 2b 50; byte 12 2a 10; now 0 12
city window 1 | 11 | 曹叡 董昭 ---- 162000 62 4100 45 5500 52 65 53
city window 1 | 12 | 曹叡 鄧艾 ---- 9900 81 1000 39 9999 10 70 72
city window 2 | 11 | 曹叡 董昭 ---- 2 75 0 70 0 51
city window 2 | 12 | 曹叡 鄧艾 ---- 5 136 0 9 0 57
city window 3 | 11 | 曹叡 董昭 ---- 40 40 40 0 0 0
city window 3 | 12 | 曹叡 鄧艾 ---- 10 120 80 50 0 10
city window 4 | 11 | 曹叡 董昭 ---- 4100 5500 2880 425 2356 600
city window 4 | 12 | 曹叡 鄧艾 ---- 1000 9999 3297 958 4097 1394
date and city | 11 | 240 10 弘農
date and city | 12 | 240 10 長安
turn |  | 240 10 曹叡
city page | 12 5 0 | ﾁｮｳｱﾝ 長安 曹叡 鄧艾 ---- ---- --- ------ 9900 81 1000 39 9999 10 70 72
city page | 12 0 1 | ﾁｮｳｱﾝ 長安 曹叡 鄧艾 ---- ---- ---- --- ---- ---- --- ---- ---- ---- ---- --- ---- ----
city page | 11 5 0 | ｺｳﾉｳ 弘農 曹叡 董昭 ---- ---- --- ------ 162000 62 4100 45 5500 52 65 53
officer page | 9 3 0 | ｵｳｹｲ 王経 長安 一般 良好 未-- ---- 34 60 68 --- 48 71 73 40
officer page, skills | 9 5 1 | ｵｳｹｲ 王経 長安 一般 未-- ---- 有 有 無 有 有 無 無 無 無 無 無 無 無 無 無 有 無 無 有 無 無 無 無 有
goods to move | 12 | 1000 9999 136 10 80 0 120 50 10
conscription | 12 | 9900 1000 9999 136 9 57 70
training | 12 | 136 9 57
manufacture | 12 | 1000 72 10 80 0 50 10
alms | 12 | 9999 70
terms | 12 | 1000 9999 120 10 80 0 50 10
market | 12 | 相場 255 255 255 255 255 1000 9999
reward | 12 | 1000 5
officers | 9 16 111 115 | 王経 一般 33 34 40 60 48 73 68 71 × × × × / 郭奕 一般 80 39 1 36 28 69 83 47 × × × × / 鄧艾 太守 22 43 40 93 85 93 81 75 ○ × ○ × / 董昭 太守 80 68 1 49 52 63 77 60 × × × ×
cities | 11 12 41 | 弘農 董昭 4100 5500 162000 62 45 52 53 75 70 51 2 0 65 0 / 長安 鄧艾 1000 9999 9900 81 39 10 72 136 9 57 5 0 70 0 / 永安 馬岱 2700 4800 393000 31 56 33 37 135 73 72 7 0 48 0
= sortie 3 3; works_of_war 0 29; goes_on 22
both armies |  | 劉表軍 劉表 劉備軍 関羽 2100 2100 1000 0 1000 0
score board | 1 0 | 劉表軍ＶＳ劉備軍 １番勝負 ＶＳ 劉表 関羽
score board | 1 15 | 劉表軍ＶＳ劉備軍 １番勝負 ＶＳ ▲ ▲ 劉表 関羽
score board | 3 0 0 0 | 劉表軍ＶＳ劉備軍 ３番勝負 先鋒 劉表 関羽 中堅 蒯越 関平 大将 劉琦 簡雍
score board | 3 6 9 0 | 劉表軍ＶＳ劉備軍 ３番勝負 先鋒 ○ × 劉表 関羽 中堅 × ○ 蒯越 関平 大将 劉琦 簡雍
score board | 3 15 6 9 | 劉表軍ＶＳ劉備軍 ３番勝負 先鋒 ▲ ▲ 劉表 関羽 中堅 ○ × 蒯越 関平 大将 × ○ 劉琦 簡雍
battle that goes on | 22 | 劉備軍 関羽 0 2100 0 0 劉表軍 劉表 1000 2100 1000 0
battle that goes on, page | 22 | (長期戦中) 劉備軍 劉表軍 関羽 劉表 0 1000 0 1000 3 3 2100 2100 応援 0 0 共同
frame of the map |  | 新野付近 201 29 10 曇 上
= castle 3 1; works_of_war 4 0; date 208 3; goes_on 22
both armies |  | 劉表軍 劉表 劉備軍 関羽 2100 700 1000 4100 1000 3400
score board | 1 0 | 劉表軍ＶＳ劉備軍 １番勝負 ＶＳ 劉表 関羽
score board | 1 15 | 劉表軍ＶＳ劉備軍 １番勝負 ＶＳ ▲ ▲ 劉表 関羽
battle that goes on | 22 | 劉備軍 関羽 3400 2100 4100 0 劉表軍 劉表 1000 700 1000 0
battle that goes on, page | 22 | (長期戦中) 劉備軍 劉表軍 関羽 劉表 3400 1000 4100 1000 3 1 2100 700 応援 0 0 共同
frame of the map |  | 新野 208 1 3 曇 上
= sortie 1 2; works_of_city c 28; date 189 12; goes_on 22
both armies |  | 劉表軍 劉表 劉備軍 関羽 700 1400 1000 0 1000 0
score board | 1 0 | 劉表軍ＶＳ劉備軍 １番勝負 ＶＳ 劉表 関羽
score board | 1 15 | 劉表軍ＶＳ劉備軍 １番勝負 ＶＳ ▲ ▲ 劉表 関羽
battle that goes on | 22 | 劉備軍 関羽 0 700 0 0 劉表軍 劉表 1000 1400 1000 0
battle that goes on, page | 22 | (長期戦中) 劉備軍 劉表軍 関羽 劉表 0 1000 0 1000 1 2 700 1400 応援 0 0 共同
frame of the map |  | 剣閣 189 1 12 曇 上
= castle 2 3; works_of_war 0 10; b 30 e 38; b 30 f 0; b 187 e 186; b 187 f 0; b 186 e 153; b 186 f 0; date 280 1; goes_on 22
both armies |  | 劉表軍 劉表 劉備軍 関羽 1400 2100 1000 4100 1000 3400
score board | 1 0 | 劉表軍ＶＳ劉備軍 １番勝負 ＶＳ 劉表 関羽
score board | 1 15 | 劉表軍ＶＳ劉備軍 １番勝負 ＶＳ ▲ ▲ 劉表 関羽
battle that goes on | 22 | 劉備軍 関羽 3400 1400 4100 0 劉表軍 劉表 1000 2100 1000 0
battle that goes on, page | 22 | (長期戦中) 劉備軍 劉表軍 関羽 劉表 3400 1000 4100 1000 3 5 1400 2100 応援 0 0 共同
frame of the map |  | 新野 280 10 1 曇 上
= 0; date 276 3; roves 5
matter of a talk | 7 14 6 255 65535 0 97 | 要請:援助 曹操 張勳
= 0; date 215 10; first 0; flags 0
turn of a force |  | 215 10 劉繇
= 0; date 215 10; first 0; flags 20
turn of a force |  |
= 0; date 215 10; first 0; flags 4020
turn of a force |  | 215 10 劉繇
= 0; date 215 10; first 0; flags 5020
turn of a force |  |
= 0; date 215 10; first 0; player 0; flags 0
turn of a force |  | 215 10 劉繇
= 0; date 215 10; first 0; player 0; flags 4020
turn of a force |  | 215 10 劉繇
= 0; date 215 10; first 0; player 0; flags 20
turn of a force |  |
= 0; date 276 3; roves 5; now 5 255
turn of a ruler without a city |  |
= 0; date 276 3; roves 5; now 5 255; rested 5
turn of a ruler without a city |  | 276 3 劉表
= 0; date 276 3; roves 5; now 5 255; rested 5; flags 20
turn of a ruler without a city |  | 276 3 劉表
= 0; date 276 4; roves 5; player 5; now 5 255; rested 5
turn of a ruler without a city |  | 276 4 劉表
= 0; date 276 4; roves 5; player 5; now 5 255; rested 5; flags 20
turn of a ruler without a city |  | 276 4 劉表
= 0; date 215 10; now 0 31; packet 154 700 0
army that is ready | 0 31 | 劉繇 700 歩兵 3600 5200
army that is ready | 3 31 | 劉繇 700 歩兵 3600 5200 0 0
= 0; date 215 10; now 0 31; packet 154 10000 1 163 100 2
army that is ready | 0 31 | 劉繇 10000 騎兵 張英 100 弩兵 3600 5200
army that is ready | 3 31 | 劉繇 10000 騎兵 張英 100 弩兵 3600 5200 0 0
= 0; date 215 10; now 0 31; packet 154 1 3 163 9999 4 44 200 5 54 300 6 75 400 0
army that is ready | 0 31 | 劉繇 1 強弩 張英 9999 連弩 厳綱 200 衝車 公孫瓚 300 発石車 蒋欽 400 歩兵 3600 5200
army that is ready | 3 31 | 劉繇 1 強弩 張英 9999 連弩 厳綱 200 衝車 公孫瓚 300 発石車 蒋欽 400 歩兵 3600 5200 0 0
= 0; date 215 10; now 0 31; packet
army that is ready | 3 31 | 3600 5200 0 0
= sortie 1 2; works_of_city d 0; works_of_war 3 0; works_of_war 4 1
frame of the map |  | 新野付近 201 1 10 晴 上
= sortie 1 2; works_of_city d 1; works_of_war 3 1; works_of_war 4 1
frame of the map |  | 新野付近 201 1 10 曇 右上
= sortie 1 2; works_of_city d 2; works_of_war 3 2; works_of_war 4 1
frame of the map |  | 新野付近 201 1 10 雨雲 右下
= sortie 1 2; works_of_city d 3; works_of_war 3 3; works_of_war 4 1
frame of the map |  | 新野付近 201 1 10 雨 下
= sortie 1 2; works_of_city d 4; works_of_war 3 4; works_of_war 4 1
frame of the map |  | 新野付近 201 1 10 豪雨 左下
= sortie 1 2; works_of_city d 0; works_of_war 3 5; works_of_war 4 1
frame of the map |  | 新野付近 201 1 10 晴 左上
= sortie 1 2; works_of_city d 1; works_of_war 3 0; works_of_war 4 2
frame of the map |  | 新野付近 201 1 10 曇 無風
= castle 3 1; outside 187
army before a siege |  | 劉表 7騎兵 残り 0 0
= castle 3 2; works_of_city 14 3; works_of_city 15 12; outside 187 16
army before a siege |  | 劉表 7騎兵 蒯越 7騎兵 残り 3 12
= castle 3 2; outside 16
army before a siege |  | 蒯越 7騎兵 残り 0 0
= 0; date 215 10; relation 0 1 255; relation 0 2 0; relation 0 4 100; pact 0 5 255; now 0 31
rulers | 0 1 2 3 4 5 | 劉繇 --- ------ 寿春 / 袁術 --- ------ 宛 / 袁紹 0 ------ 南皮 / 董卓 25 ------ 洛陽 / 王朗 100 ------ 会稽 / 劉表 10 5年3カ月 襄陽
= 0; date 215 10; now 0 31
treasure | 0 | ＋５ ＋８ 孫子の兵法書
treasure | 1 | ＋３ ＋５ 孟徳新書
treasure | 2 | ＋２ . 遁甲天書三巻
treasure | 3 | ＋２ . 太平要術の書
treasure | 4 | 病・ケガ の回復 太平清領道
treasure | 5 | 病・ケガ の回復 青嚢書
treasure | 6 | ＋９ . 青釭の剣
treasure | 7 | ＋10 . 倚天の剣
treasure | 8 | ＋８ . 七星の剣
treasure | 9 | ＋６ . 青龍偃月刀
treasure | 10 | ＋５ . 蛇矛
treasure | 11 | ＋７ . 方天画戟
treasure | 12 | ＋４ . 大斧
treasure | 13 | ＋３ . 古錠刀
treasure | 14 | ＋３ . 鉄脊蛇矛
treasure | 15 | ＋４ . 双鉄戟
treasure | 16 | ＋３ . 三尖刀
treasure | 17 | ＋２ . 雌雄一対の剣
treasure | 18 | ＋３ . 流星鎚
treasure | 19 | ＋３ . 鉄蒺藜骨朶
treasure | 20 | 退却確率 上昇 赤兎馬
treasure | 21 | 退却確率 上昇 的盧
treasure | 22 | 退却確率 上昇 爪黄飛電
treasure | 23 | 100 100 玉璽
treasures of an officer | 26 | 1/1 青龍偃月刀
treasures of an officer | 40 | 1/1 三尖刀
treasures of an officer | 78 | 1/1 大斧
treasures of an officer | 87 | 1/1 孟徳新書 青釭の剣 倚天の剣 爪黄飛電
treasures of an officer | 92 | 1/1 古錠刀
treasures of an officer | 104 | 1/1 蛇矛
treasures of an officer | 117 | 1/1 鉄脊蛇矛
treasures of an officer | 118 | 1/1 双鉄戟
treasures of an officer | 122 | 1/1 七星の剣
treasures of an officer | 152 | 1/1 雌雄一対の剣
treasures of an officer | 160 | 1/1 方天画戟 赤兎馬
event on the map | 1 | いなご
event on the map | 2 | 疫病
event on the map | 3 | 洪水
event on the map | 4 | 台風
event on the map | 5 | 豊作
event on the map | 6 | 凶作
card of a saved game | 655575 2432696576 8425858 0 | セーブデータ シナリオ１ 215年10月 君主 曹操 レベル 通常
card of a saved game | 3222012184 2533426432 16094379 0 | セーブデータ シナリオ５ 280年12月 野戦 劉備 レベル 上級
card of a saved game | 2147549373 2298544128 15370309 0 | セーブデータ シナリオ０ 189年1月 攻城戦 右一 レベル 上級
card of a saved game on the map | 655575 2432696576 8425858 0 | 215 10 通常 シナリオ１ 曹操
card of a saved game on the map | 3222012184 2533426432 16094379 0 | 280 12 上級 シナリオ５ 野戦 劉備
card of a saved game on the map | 2147549373 2298544128 15370309 0 | 189 1 上級 シナリオ０ 攻城戦 右一
ruler of a new game | 0 | 寿春 建業 劉繇 寿春 よろしいですか？
ruler of a new game | 3 | 洛陽 弘農 長安 董卓 洛陽 よろしいですか？
ruler of a new game | 6 | 陳留 曹操 陳留 よろしいですか？
ruler of a new game | 13 | 呉 厳白虎 呉 よろしいですか？
policy | 31 | 42 0 . . 30 0 . . 68 0 . . 32 0 . .
other side of a talk | 0 14 6 255 65535 3 154 | . 曹操 .
other side of a talk | 0 9 3 255 65535 3 154 | . 董卓 .
other side of a talk | 7 14 6 255 65535 0 154 | . 曹操 .
other side of a talk | 2 255 22 255 65535 0 154 | . 羌王 .
other side of a talk | 6 255 22 14 65535 0 154 | . 羌王 .
adviser in a talk | 0 14 6 255 65535 3 154 |
= 5; date 194 7; works 4 0 0; works 4 3 1 0; works 28 1 0 1; works 28 2 2; half 4 32 1234; half 28 34 60000; half 28 56 207; half 4 56 9; now 0 4
adviser in a talk | 0 18 0 255 65535 3 75 | . 司馬懿 .
adviser in a talk | 0 40 1 255 65535 3 75 | . 姜維 .
policy | 4 | 61 1234 田疇 . 50 0 . . 64 0 . . 55 0 尹大目 田疇
policy | 28 | 60 0 . . 48 60000 虞翻 張温 55 0 張休 . 40 0 . .
works of a city | 4 0 | 土地開発担当: 田疇 開発度61 残資金1234 .
works of a city | 4 1 |
works of a city | 4 3 | 技術開発担当: 尹大目 技術度55 残資金0 . 技術開発担当: 田疇 .
works of a city | 28 1 | 治水担当: 虞翻 治水度48 残資金60000 . 治水担当: 張温 .
works of a city | 28 2 | 商業担当: 張休 商業度55 残資金0 .
event on the map | 1 | いなご 長沙
event on the map | 2 | 疫病 南皮 長沙
event on the map | 3 | 洪水 長沙
event on the map | 4 | 台風 南皮 長沙
event on the map | 5 | 豊作 長沙
event on the map | 6 | 凶作 長沙
ruler of a new game | 0 | 北平 代県 晋陽 南皮 平原 鄴 北海 濮陽 陳留 洛陽 弘農 長安 安定 天水 下邳 徐州 許昌 譙 汝南 宛 新野 襄陽 上庸 曹叡 許昌 よろしいですか？
ruler of a new game | 1 | 漢中 下弁 梓潼 成都 永安 江州 劉禅 成都 よろしいですか？
= 5; date 194 7; task 4 0 4 3 0; task 28 1 5 2 3; now 0 4
works of a city | 4 4 | 訓練担当: 田疇 残り3カ月 .
works of a city | 4 6 |
works of a city | 28 6 | 武器製造担当: 張温 衝車製造中 .
works of a city | 28 4 |
works of a city | 4 5 | 兵士 . 兵士 .
works of a city | 28 5 |
= 3; task 28 0 5 15 4; task 28 2 4 12 4; now 0 28
works of a city | 28 6 | 武器製造担当: 韓玄 発石車製造中 .
works of a city | 28 4 | 訓練担当: 黄忠 残り12カ月 .
works of a city | 28 5 | 兵士 . 兵士 .
= 0; talk 28 0 1; talk 1d 0 1; talk 1e 8 1; talk 20 1000 2; talk 22 3 2; talk a 9999 2; talk c 10 2
terms of a talk | 0 | 返答: 太平要術の書
terms of a talk | 1 | 条件: 金1000
aid in a talk | 0 | 金:9999糧:10
aid in a talk | 1 | 金:9999糧:10 援助を行いますか？
= 0; talk 28 5 1; talk 6 197 2; talk a 0 2
terms of a talk | 1 | 条件: 張飛
= 0; talk 28 5 1; talk 6 197 2; talk a 500 2; talk c 60000 2
terms of a talk | 1 | 条件: 金500
aid in a talk | 0 | 金:500糧:60000
aid in a talk | 1 | 金:500糧:60000 援助を行いますか？
= 0; talk 28 0 1; talk 1d 1 1; talk 1e 6 1; talk 20 60000 2; talk 22 1 2
terms of a talk | 0 | 返答: 発石車1
terms of a talk | 1 | 条件: 兵糧60000
= 1; army 226 50 50 25 0 10 99 21 65535 1000 0 197 65535 65535 1 1
officers of a new army |  | 曹操 郭嘉 . 呂翔 . . . . . . . . . . .
seats of an army without a list |  | 曹操 郭嘉 . 呂翔 . . . . . . . . . . .
units of a new army |  | 曹操 1000 歩兵 呂翔 1 騎兵 . 0 歩兵 . 0 歩兵 . 0 歩兵 残り 226 50 50 25 0
= 1; army 60000 9999 100 0 7 3 99 65535 65535 0 0
officers of a new army |  | 曹操 . . . . . . . . . . . . . .
seats of an army without a list |  | 曹操 . . . . . . . . . . . . . .
units of a new army |  | 曹操 0 歩兵 . 0 歩兵 . 0 歩兵 . 0 歩兵 . 0 歩兵 残り 60000 9999 100 0 7
= 3; army 5000 400 300 200 100 15 99 100 151 100 0 1 29 38 9999 1 54 44 163 1 2 197 21 11 300 3 148 6 34 200 4
officers of a new army |  | 臧覇 曹丕 董昭 蒋済 韓玄 魏延 黄忠 虞翻 費詩 劉璋 郭攸之 王累 董衡 王粲 韓当
seats of an army without a list |  | 臧覇 曹丕 董昭 蒋済 韓玄 魏延 黄忠 虞翻 費詩 劉璋 郭攸之 王累 董衡 王粲 韓当
units of a new army |  | 臧覇 100 歩兵 蒋済 9999 騎兵 黄忠 1 弩兵 劉璋 300 強弩 董衡 200 連弩 残り 5000 400 300 200 100
= 0; options 0 0 0 0; person 293 右一 ﾐｷﾞｲﾁ 197; person 294 左二 ﾋﾀﾞﾘﾆ 152; person 301 上三 ｳｴｿﾞｳ 54; person 302 下四 ｼﾀｼ 163
settings of a new game |  | シナリオ:董卓、都洛陽を制す 選択君主: 戦争:見る モード:通常 登録武将:登場する レベル:通常 すべてよろしいですか？
new ruler | 293 | ﾐｷﾞｲﾁ 右一 21歳 79 39 39 男性 99 22
new ruler | 294 | ﾋﾀﾞﾘﾆ 左二 28歳 60 76 99 男性 72 85
officers of a new ruler | 0 1 2 | ﾐｷﾞｲﾁ 右一 選択配下 上三 下四
officers of a new ruler | 1 1 2 | ﾋﾀﾞﾘﾆ 左二 選択配下 なし
rulers of a new game | 0 | 1/3 劉繇 袁術 袁紹 董卓 王朗 劉表 曹操 劉備
rulers of a new game | 1 | 2/3 孫堅 韓馥 喬瑁 劉焉 公孫瓚 厳白虎 馬騰 孔伷
rulers of a new game | 2 | 3/3 孔融 陶謙 新君主1 新君主2 新君主3
= 4; player 0; player 2; options 1 1 1 1; person 293 右一 ﾐｷﾞｲﾁ 197; person 294 左二 ﾋﾀﾞﾘﾆ 152; person 301 上三 ｳｴｿﾞｳ 54; person 302 下四 ｼﾀｼ 163
settings of a new game |  | シナリオ:漢朝滅び三國鼎立す 選択君主: 曹丕 孫権 戦争:見ない モード:仮想 登録武将:登場しない レベル:上級 すべてよろしいですか？
rulers of a new game | 0 0 2 | 1/1 *曹丕 劉備 *孫権 新君主1 新君主2 新君主3
= castle 3 2
fighters | 1 187 | 代表劉表
unit that acts by itself | 187 | 劉表の戦略
unit that acts by itself | 16 | 蒯越の戦略
unit that acts by itself | 30 | 関羽の戦略
unit that acts by itself | 37 | 関平の戦略
unit that acts by itself | 38 | 簡雍の戦略
taking a unit back | 187 | 劉表軍の委任解除が出来ますＢボタンで受付中 5
taking a unit back | 16 | 蒯越軍の委任解除が出来ますＢボタンで受付中 5
taking a unit back | 30 | 関羽軍の委任解除が出来ますＢボタンで受付中 5
taking a unit back | 37 | 関平軍の委任解除が出来ますＢボタンで受付中 5
taking a unit back | 38 | 簡雍軍の委任解除が出来ますＢボタンで受付中 5
= castle 3 2; b 187 12 57; b 187 13 48; b 187 14 9; b 187 15 100; b 187 e 186; b 187 f 0; b 186 e 153; b 186 f 0; b 16 1a 72; b 37 1a 75; b 30 1a 76; b 30 1b 2; b 38 1b 6
unit | 187 | 劉表軍 正規部隊 12345 9 100 騎兵 劉表 劉備 糜竺 .
unit | 16 | 劉表軍 正規部隊 700 100 100 歩兵 蒯越 .
unit | 30 | 劉備軍 兵糧部隊 700 100 100 連弩 関羽 .
unit | 37 | 劉備軍 兵糧部隊 700 100 100 強弩 関平 .
unit | 38 | 劉備軍 共同部隊 700 100 100 弩兵 簡雍 .
= sortie 2 3
unit | 30 | 劉備軍 兵糧部隊 700 100 100 弩兵 関羽 .
unit | 179 | 劉表軍 正規部隊 700 100 100 騎兵 劉琦 .
fighters | 3 179 16 187 | 先鋒劉琦 中堅蒯越 大将劉表
= 2
new month |  | 201 11
= 3; date 214 12
new month |  | 215 1
= 0; byte 31 2c 11; byte 31 2d 7; byte 31 2e 23; byte 31 2f 34; byte 31 30 45
market | 31 | 相場 11 7 23 34 45 3600 5200
= 3; byte 28 2c 3; byte 28 2d 12; byte 28 2e 30; byte 28 2f 21; byte 28 30 18
market | 28 | 相場 3 12 30 21 18 3400 5200
= 0; date 215 10; now 0 31; byte 31 2b 3; byte 31 2a 12; packet 154 700 0
army that is ready | 3 31 | 劉繇 700 歩兵 3600 5200 3 12
= sortie 3 3; works_of_war 0 29; b 30 e 255; b 30 f 255; b 38 e 255; b 38 f 255; b 37 e 255; b 37 f 255; b 37 1b 2; b 38 1b 3; b 37 12 77; b 37 13 3; b 38 12 60; b 38 13 0; b 187 e 255; b 187 f 255; b 179 e 255; b 179 f 255; b 16 e 255; b 16 f 255; b 179 1b 5; b 16 1b 6; b 179 12 44; b 179 13 1; b 16 12 33; b 16 13 0; works_of_city 2c 200; works_of_city 2d 3; works_of_city 30 90; works_of_city 31 5; works_of_city 2 37; works_of_city 3 0; works_of_city 4 38; works_of_city 5 0; works_of_city 8 179; works_of_city 9 0; works_of_city a 16; works_of_city b 0; goes_on 22
both armies |  | 劉表軍 劉表 劉備軍 関羽 2570 1666 1370 0 968 0
battle that goes on | 22 | 劉備軍 関羽 0 1605 0 965 劉表軍 劉表 968 1033 1370 633
battle that goes on, page | 22 | (長期戦中) 劉備軍 劉表軍 関羽 劉表 0 968 0 1370 3 3 1605 1033 応援 965 633 共同
'''

# A battle and the picture of each unit in the object table 0x020221FC, as the ROM's 0x080BB178, 0x0805C21C (confused) and 0x0805C37C
# (chained) set it: the colour in the bits 12..15 (0x081F9260: 1, 1, 3, 0, 0, 2 for the modes 0..5) and the tile in the bits 0..9,
# 0x280 + 8 * kind, or 0x2A8 + 4 * kind with the spiral, whichever side the unit is on.  In a castle the units of the first three modes
# look the other way (0x2B0 + 8 * kind), and 0x080BA394 gives a unit on the wall (0x0F of the lower layer) the climbing soldier 0x2A8,
# whatever its kind.  0x080BA4A0 leaves at 0x080BA4CC when x is 0xFF: None, the unit is not on the map.
ROM_UNITS = (
    ("sortie 3 3; b 187 1b 12; b 179 1b 36; b 37 1b 9; b 38 1b 33",
     {187: 0x2AC, 16: 0x288, 179: 0x2AC, 30: 0x1290, 37: 0x12B0, 38: 0x12B0}),
    ("sortie 3 3; b 16 1b 5; b 30 1b 2; b 37 1b 3; b 179 1b 6",
     {187: 0x288, 16: 0x288, 179: 0x2288, 30: 0x1290, 37: 0x3290, 38: 0x1290}),
    ("sortie 3 3; b 187 1b 14; b 16 1b 13; b 30 1b 35; b 37 1b 10",
     {187: 0x22AC, 16: 0x2AC, 179: 0x288, 30: 0x32B0, 37: 0x12B0, 38: 0x1290}),
    ("sortie 3 3; b 37 a 255; b 37 b 255; b 16 a 255; b 16 b 255",
     {187: 0x288, 16: None, 179: 0x288, 30: 0x1290, 37: None, 38: 0x1290}),
    ("castle 3 3; ground 6 4 15; ground 8 5 15; b 187 a 255; b 187 b 255",
     {187: None, 16: 0x288, 179: 0x2A8, 30: 0x12A8, 37: 0x12C0, 38: 0x12C0}),
)

# A battle, its cells that burn and its cells with a unit, as 0x0803576C gives them to 0x080355B4, which draws a cell of the map.
ROM_FIELD = (
    ("sortie 3 3", (), (86, 87, 106, 107, 108)),
    ("sortie 3 3; works_of_city 46 129; works_of_city 50 6; works_of_city 53 24; works_of_city 61 32", (0, 7, 85, 86, 107, 108, 218), (86, 87, 106, 107, 108)),
)

# A state and its cities to which 0x0801B9F8 gives no colour of a ruler (0x0801BB78: word 26 of 0x081E233C) on the map of 0x0801B5DC(0): somebody
# of the player's searches their area already.
ROM_AREAS = (
    ("2; now 1 22; a 38 11 208; b 38 3 243; b 38 4 119; b 38 5 5; a 102 11 208; b 102 3 243; b 102 4 119; b 102 5 2",
     (8, 9, 18, 19, 20, 21, 22, 23, 24, 25, 26)),
)

# A state and its cities to which 0x0801B928(city, 1) gives the colour 0x1B on the map of 0x080A18CC: a work of the city has
# an officer and 99 or less money, and the player rules the city himself.
ROM_MARKS = (
    ("4; player 0; half 18 3a 172; half 18 32 0; half 24 3e 51; half 24 34 99; half 17 42 35; half 17 36 0; half 14 46 65; hal"
     "f 14 38 99; half 20 3c 199; half 20 32 98; half 22 40 6; half 22 34 99; half 5 44 190; half 5 36 99; half 9 48 180; half"
     " 9 38 0; half 16 3a 108; half 16 32 101; half 1 3e 117; half 1 34 100; half 12 42 75; half 12 36 100; half 6 46 126; hal"
     "f 6 38 100; half 8 3c 185; half 8 32 99; half 3 40 73; half 3 34 0; half 37 44 164; half 37 36 0; half 42 48 176; half 4"
     "2 38 0; half 8 56 2048; half 3 56 2048",
     (5, 9, 14, 17, 18, 20, 22, 24)),
    ("5; player 0; player 2; half 34 3a 114; half 34 32 0; half 28 3e 189; half 28 34 98; half 22 42 104; half 22 36 99; half "
     "33 46 29; half 33 38 99; half 14 3c 40; half 14 32 99; half 10 40 184; half 10 34 98; half 12 44 150; half 12 36 99; hal"
     "f 19 48 57; half 19 38 99; half 32 3a 54; half 32 32 100; half 36 3e 106; half 36 34 101; half 30 42 66; half 30 36 101;"
     " half 13 46 16; half 13 38 100; half 35 3c 93; half 35 32 98; half 26 40 142; half 26 34 99; half 15 44 181; half 15 36 "
     "98; half 41 48 115; half 41 38 99; half 35 56 2048; half 26 56 2048",
     (10, 12, 14, 19, 22, 28, 33, 34)),
)

# A state and the ruler, or 空白地, on the second line of the label 0x080190DC draws for the city under the cursor (0x0801945E -> 0x08021D08).
ROM_LABELS = (
    ("2", {"袁紹": (0, 1, 2, 4, 5, 6, 7), "空白地": (3, 13, 21, 24, 28, 29, 30, 31, 38), "曹操": (8, 9, 10, 11, 12, 16, 17, 18, 19, 20),
           "馬騰": (14, 15), "劉備": (22,), "劉表": (23, 25, 26, 27), "孫権": (32, 33, 34, 35, 36), "張魯": (37,), "劉璋": (39, 40, 41, 42)}),
)


# What stands in the pictures of the menus, read from the ROM's tiles: the menus of 0x0806C908 and 0x0808BFCC by their number in 0x081F7234
# (pictures 0x08246C08), and the menu of a battle 0x080BF360 (picture 0x0827E138 + 0x84) by its tables 0x081E373E, 0x081E4A14 and 0x081E361C.
ROM_MENUS = {
    0x00: "軍事 人事 内政 商人 計略 外交 君主 情報 助言 地図", 0x01: "移動 輸送 戦争 徴兵 訓練 製造 密偵", 0x02: "捜索 登用 褒美 施し",
    0x03: "同盟 共同 進物 勧告 破棄 捕虜 要請", 0x04: "米売 米買 弩 強弩 軍馬", 0x05: "埋伏 作敵 駆虎 流言 焼討 諜報", 0x06: "助言 訪問",
    0x07: "委任 任命 処分 放浪 本国 属領", 0x08: "セーブ ロード ウェイト 戦争 終了", 0x09: "移動 登用 援助 旗揚 噂 情報 地図",
    0x0B: "金 兵糧 弩 強弩 連弩 軍馬 発石車 衝車 アイテム", 0x0C: "承諾 拒否 条件 助言 情報", 0x0F: "武将 領地 都市 イベント 報告", 0x10: "武将 都市 イベント",
    0x13: "強硬 懇願 丁寧 魅惑", 0x14: "軍師 侍中 将軍 太守 担当", 0x15: "委任 直轄 都市", 0x17: "解任 解雇 没収", 0x18: "開発 治水 商業 技術",
    0x19: "採用 却下 評定", 0x1A: "いなご 疫病 洪水 台風 豊作 凶作", 0x1B: "武将 民衆", 0x1C: "登用 解放 捕虜 処断", 0x1D: "開発 治水 商業 技術 訓練 兵士 製造",
    0x1E: "軍師 侍中", 0x1F: "兵糧 武器 両方", 0x20: "軍事 内政", 0x22: "金 アイテム", 0x23: "弩 強弩 連弩 衝車 発石車",
}
ROM_BATTLE_MENUS = {
    0x081E373E: "計略 退却 停戦 消火 寝返 修復 罵声 情報 委任 罠 出陣", 0x081E4A14: "火計 落石 同討 天変 風変 混乱 連環 落雷 虚報",
    0x081E361C: "通常 一斉 弓矢 火矢 突撃 一騎 発石",
}


class Row(NamedTuple):
    name: str
    args: tuple[int, ...]
    fields: tuple[Any, ...]


def recorded_cases() -> list[tuple[str, list[Row]]]:
    out: list[tuple[str, list[Row]]] = []
    for line in ROM_ROWS.strip().splitlines():
        if line.startswith("= "):
            out.append((line[2:], []))
            continue
        name, args, words = (part.strip() for part in line.split("|"))
        cells = [tuple("" if word == "." else word for word in row.split()) for row in words.split(" / ")]
        out[-1][1].append(Row(name, tuple(int(word, 0) for word in args.split()), tuple(cells) if PANELS[name].cells else cells[0]))
    return out


# ---- the checks -----------------------------------------------------------------------------------------------------
def numbers(text: Any) -> list[int]:
    """All but the number in ３番勝負, a word (0x081E4848)."""
    return sorted(map(int, re.findall(r"\d+(?!\d*番勝負)", unicodedata.normalize("NFKC", str(text)))))


def name_table(state: Any) -> dict[str, list[dict[str, str]]]:
    """The names of the officers and cities in four languages, by the Japanese one."""
    people = [SimpleNamespace(**{"name_" + language: name for language, name in row.items()}) for row in csv_game_data.read_profile_display_names().values()]
    out: dict[str, list[dict[str, str]]] = {}
    for one in (*people, *state.cities):
        out.setdefault(localized_name(one, "ja"), []).append({language: localized_name(one, language) for language in ("chs", "cht", "en")})
    return out


def translated(state: Any, one: Panel, row: Row, language: str, known_names: dict[str, list[dict[str, str]]]) -> list[str]:
    """What another language says otherwise: a number, or a name or word of the ROM that is not there in its translation.

    The boards of battle_gameplay_audit give people of the cartridge records among the registered ones, for other abilities: their names stay
    those of the game.
    """
    with mock.patch.object(structures.Officer, "is_registered", property(lambda officer: officer.id in REGISTERED)):
        return _translated(state, one, row, language, known_names)


def _translated(state: Any, one: Panel, row: Row, language: str, known_names: dict[str, list[dict[str, str]]]) -> list[str]:
    japanese = one.show(state, *row.args)
    set_language(language)
    try:
        shown = one.show(state, *row.args)
        if one.cells:
            shown = "\n".join("  ".join(cells) for cells in shown)
            japanese = "\n".join("  ".join(cells) for cells in japanese)
        elif not one.printed:
            shown = rom_text(shown)
        out = [] if numbers(japanese) == numbers(shown) else ["%s: numbers %s, Japanese %s" % (language, numbers(shown), numbers(japanese))]
        for field in itertools.chain.from_iterable(row.fields) if one.cells else row.fields:
            wanted = {name[language] for name in known_names.get(field, ()) or known_names.get(field.removesuffix("軍"), ())}
            if wanted and not any(name in shown for name in wanted):
                out.append("%s: %s (%s) is not in: %s" % (language, field, "/".join(wanted), shown))
    finally:
        set_language("ja")
    return out


def marks(state: Any, cities: tuple[int, ...]) -> list[str]:
    """The list of cities says of these cities, and of no other, that a work runs out of money."""
    out, game = [], game_of(state)
    rows = [{"city": city, "name": commands._gba_city_name_shift_jis_080aa960(city), "works_short": commands._gba_city_works_short_0801b928(state, city)} for city in range(43)]
    try:
        for language in ("ja", "chs", "cht", "en"):
            set_language(language)
            texts = game._row_texts(rows)[1]
            said = tuple(city for city, text in enumerate(texts) if text.endswith("  " + t("picker.works_short")))
            if said != cities:
                out.append("%s: marked %s, the ROM %s" % (language, said, cities))
    finally:
        set_language("ja")
    return out


def areas(state: Any, closed: tuple[int, ...]) -> list[str]:
    """The list of cities puts a cross behind these cities and behind no other."""
    out, game = [], game_of(state)
    rows = commands._gba_area_picker_0801b5dc(_copy(state), 0)["picker_rows_0801b5dc"]
    try:
        for language in ("ja", "chs", "cht", "en"):
            set_language(language)
            said = tuple(row["city"] for row, text in zip(rows, game._row_texts(rows)[1], strict=True) if text.endswith("  ×"))
            if said != closed:
                out.append("%s: closed %s, the ROM %s" % (language, said, closed))
    finally:
        set_language("ja")
    return out


def labels(state: Any, rulers: dict[str, tuple[int, ...]]) -> list[str]:
    """The map of the command menu names every city with its ruler, or says that it is nobody's; in the letters of the terminal every label
    is whole, stands once and touches no other, the player's cities have a star, and the number that is typed belongs to the city."""
    out, wanted, game = [], {city: name for name, cities in rulers.items() for city in cities}, game_of(state)
    own = {city for city in range(43) if commands.gba_city_owner_force_080a8960(state, city) == state.gba_strategic_com_current_force_byte_0201069c != 0xFF}
    try:
        for language in ("ja", "chs", "cht", "en"):
            set_language(language)
            shown = {city: rom_text(text) for city, text in commands._gba_map_city_picker_080190dc(state)["cli_080190dc"]}
            for city in range(43):
                line = rom_text("%s：%s" % (commands._gba_city_name_shift_jis_080aa960(city), wanted[city]))
                if shown.get(city) != line:
                    out.append("%s: city %d: %s, the ROM %s" % (language, city, shown.get(city), line))
            *drawn, _blank, _legend = game._country_map()
            left = "\n".join(drawn)
            for city in range(43):
                name, ruler = rom_text(commands._gba_city_name_shift_jis_080aa960(city)), rom_text(wanted[city])
                label = "*" * (city in own) + ("%d %s" if ruler == rom_text("空白地") else "[%d %s: %s]") % (city + 1, name, ruler)[:2 if ruler == rom_text("空白地") else 3]
                left, times = re.subn(r"(?<!\S)" + re.escape(label) + r"(?!\S)", "", left)
                if times != 1:
                    out.append("%s: %s stands %d times on the map" % (language, label, times))
            if left.strip():
                out.append("%s: the map says more: %s" % (language, " ".join(left.split())))
            if max(map(country_map.columns, drawn)) > country_map.WIDTH:
                out.append("%s: the map is wider than %d columns" % (language, country_map.WIDTH))
    finally:
        set_language("ja")
    return out


class _Known(Exception):
    """The printer stood at this place before with the same text."""


def ways(state: Any, number: int) -> Iterable[Any]:
    """Every text that ``0x080771F0`` can make of a message with the people and cities of the state: each condition ``I`` both ways, each choice
    of ``S``, also in the messages that ``C`` and ``J`` take in."""
    condition, decoded, cursor = commands._gba_war_confirm_condition_08076dec, commands._gba_message_value_08076be0, commands._GbaWarConfirmCursor
    todo, seen = [()], set()

    def decide(cur: Any, count: int) -> int:
        here = sys._getframe(2).f_locals  # the text that the printer has so far, and the messages that wait for the end of this one
        key = cur.message_id, cur.pos, bytes(here["out"]), here["katakana"], tuple((one.message_id, one.pos) for one in here["callers"])
        if len(taken) < len(way):
            taken.append(way[len(taken)])
            return taken[-1]
        if key in seen:
            raise _Known
        seen.add(key)
        todo.extend((*taken, other) for other in range(1, count))
        taken.append(0)
        return 0

    def either(cur: Any, ctx: dict[str, Any]) -> int:
        condition(cur, ctx)
        return decide(cur, 2)

    def choice(cur: Any, ctx: dict[str, Any], out: Any = None) -> int:
        got = decoded(cur, ctx, out)
        if out is not None or sys._getframe(1).f_code is not commands._gba_message_bytes_080771f0.__code__:
            return got
        starts = (int.from_bytes(cur.bank[at:at + 2], "little") for at in range(0, int.from_bytes(cur.bank[:2], "little"), 2))
        end, look, count = min((at for at in starts if at > cur.pos), default=len(cur.bank)), cursor(cur.message_id), 0
        look.pos = cur.pos
        while look.pos < end - 1:  # the last choice ends with 05 05 05 like the message
            count += 1
            commands._gba_message_skip_08076eb8(look)
        return decide(cur, count)

    while todo:
        way, taken = todo.pop(), []
        with mock.patch.multiple(commands, _gba_war_confirm_condition_08076dec=either, _gba_message_value_08076be0=choice), contextlib.suppress(_Known):
            yield commands._gba_visit_render_0807738c(state, number)


def told(numbers: Iterable[int]) -> tuple[list[str], int]:
    """The messages of the ROM with these numbers in every language, with the names that a player typed as he typed them: ``0x080771F0`` makes each
    of them with people and cities drawn by chance, and then every text that its conditions and choices allow, with people of the game and with
    registered ones.  What is wrong, and how many texts there were."""
    import life_cases_audit

    out, state, chance = [], life_cases_audit.new_game(0, (0,), 1, 5), random.Random(1)
    for row in NAMESAKES:
        step_person(state, *row)
    typed = [int(row[0]) for row in NAMESAKES]
    state.gba_half_02010bd6 = 1234  # 0x08093C08 writes it before 0x36B5
    checked: set[tuple[Any, ...]] = set()

    def check(number: int, text: Any) -> None:
        names = sorted({str(piece.form) for piece in text.pieces if getattr(piece, "typed", False)})
        if (text, *names) in checked or text in localization._endings():  # an ending is a message that others take in
            return
        checked.add((text, *names))
        for language in ("chs", "cht", "en"):
            set_language(language)
            shown = rom_line(text)
            out.extend("message %d in %s: %s is not in: %s" % (number, language, name, shown) for name in names if name not in shown)
            out.extend("message %d in %s: %s" % (number, language, fault) for fault in misplaced(shown))

    for number, turn in itertools.product(numbers, range(6)):
        people = [chance.choice(typed if chance.random() < 0.4 else (0, NONE, 401, 1000) if turn == 5 else range(1, 0x125)) for _ in range(10)]
        commands._gba_message_arg_store_0807720c(state, people)
        commands._gba_message_city_store_08077216(state, bytes(chance.randrange(43) if turn < 5 else 0xFF for _ in range(4)))
        try:
            text = commands._gba_visit_render_0807738c(state, number).replace("%s", "弩")  # the caller of 0x07FF and 0x0800 fills it
            if turn == 5 or number in UNUSED:  # nobody is shown a sentence without its people
                continue
            check(number, text)
        except (LookupError, ValueError) as error:
            out.append("message %d with %s: %s: %s" % (number, people, type(error).__name__, error))
        finally:
            set_language("ja")
    for people in ([12, 13, 14, 15, 16, 17, 18, 19, 20, 21], [*typed, *typed[:2]]):
        commands._gba_message_arg_store_0807720c(state, people)
        commands._gba_message_city_store_08077216(state, bytes(range(1, 5)))
        for number in (number for number in numbers if number not in UNUSED):
            for text in ways(state, number):
                try:
                    check(number, text.replace("%s", "弩"))
                except LookupError as error:
                    out.append("message %d: %s" % (number, error))
                finally:
                    set_language("ja")
    return out, len(checked)


# The sentences that the ROM ends with a text of its own (ありません, しますか？, しました ...): each line has the address of the ending and those of the formats
# that the calls of 0x0807F574, 0x0807F5B0 and 0x080B4FEC put it into, with the words that a call names: - a name, + the ending where it is not the last word.
ENDED = """
081E1A64 080DF18C 080DF1BC 080E1944 080EAD9C 081E36DC 081E4754 081E476C
081E1A78 080D7268 080D7584:080F4260 080D7584:080F55A8 080D7584:080F57F8 080E1F00 080E1F18 080E1FB0 080E1FE0 080E2090 080E20CC 080E20FC 080E2720 080F3BA4
081E1A78 080F3BD8 080F3BF8 080F3D20 080F41FC 080F4244 080F4250 080F42DC 080F4C54:080F4B04 080F55B8 080F5624 080F57D4 080F6AC4
081E1A88 080D2170 080D68D8 080D7584:080F3BF0 080D7584:080F3D30 080D7584:080F5FC8 080D7584:080F6710 080D7584:080F6990 080DEB44 080DF24C 080DF494
081E1A88 080E0190:080E0104 080E0190:080E019C 080E08FC 080E0B04 080E0B7C 080E0C48 080E1810 080E1850 080E27B4 080E27F0 080E9EF0:080E9E58:080E9E60
081E1A88 080E9FD0:081F7588:081F758C:080D61B8 080E9FE0:-:081F758C:080D61B8 080EA05C:081F7588:081F758C 080EA098 080EA188:081F757C:081F758C:080EA12C
081E1A88 080EA188:081F757C:081F758C:080EA134 080EA188:081F757C:081F7590:080EA13C 080EA188:081F7588:081F758C:080EA12C 080EA188:081F7588:081F758C:080EA134
081E1A88 080EA188:081F7588:081F7590:080EA13C 080EA1E0:-:081F758C:081F7598:080EA12C 080EA1E0:-:081F758C:081F7598:080EA134 080EA1E0:-:081F7590:081F7598:080EA13C
081E1A88 080EA288 080EA304 080EAB04 080EBB24 080F3BC4 080F3C0C 080F3D0C 080F42EC 080F432C 080F4B60 080F4B80:080F4B04 080F4B80:080F4B10 080F4BFC:080F4B04
081E1A88 080F4C68 080F4D5C:080F4B10 080F4E58:080F4B10 080F4E90:080F4B10 080F5610 080F57E4 080F67CC 080F6820 080F6914 080F6A10 080F6AF4 080F72D4 080F7380
081E1A88 080F7428 080F7490:080F74AC 080F95C8:-:080F9574 080F95D4:080F9574 080F95DC 080FEC88 081E368C 081E4730 081E4798 081E4958 081E4AD4 081E4AE8 081E4B68
081E1A88 081E5E5C 081F83A8:080F4B04 081F83A8:080F4B10 081F9224
081E1A94 080DF308 080E1980 080E2034 080E9F48 080F3BB0 080F3CE4 080F3CF8 080F4068 080F4BE0 080F4DF8:-:080F4B10 080F56BC 080F56EC 080F685C 080F6904 080F6A2C
081E1A94 080F6B08 080F8A24 081E3724
081E1AA0 080DB360 080DB380 080DB398 080DB3B4 080DF2F8 080E0990 080E0B14 080E0C2C 080E27A0 080E28DC 080E9EDC:080E9E60 080EA034 080EA06C 080F4130 080F6648
081E1AA0 080F6B44 080F7298 080F80DC:-:080F8074 080F80DC:-:080F8080 080FDF10 081F6CA0
081E1AAC 080E0B68 080E0BB4 080EA048 080EA194:080EA12C 080EA194:080EA134 080EA194:080EA13C 080EBA68 080F407C 080F4B78:080F4AF0 080F4FD8 080F55D8 080F5754
081E1AAC 080F67B4:080F6754 080F67B4:080F676C 080F67B4:080F677C 080F67B4:080F6790 080F67B4:080F67A0 080F6890 080F6A70 080F813C:080F80A4:080F8074
081E1AAC 080F8274:080F80A4:080F80AC 080F8300:080F80A4:080F80AC 080F959C 080F95B0
081E1AB8 080DF31C 080E2110 080EEFD0 080EF0D0 080EF128 080EF170:080EECDC 080EF1D8:080EECD0 080EF448 080EF47C 080F81E4:080F80A4:080F8080
081E1AC4 080E1920 080EA268 080F3B70 080F3C74:080F3C54 080F3C88:080F3C54 080F3CA8:080F3C54 081E1B14
081E1AD4 080D71DC 080DEA20 080EBB10 080EEE78 080EEF38 080EEFA0 080EF260 080EF2FC 080EFBDC 080EFC3C 080FDDF0 080FDF50 081F6804
081E1AE0 080E600C:-:080E6030 080F13F0 080F41BC 080F5670 080F5800 080F8198 080F82B4 080F8348 081E36F0
081E1AEC 080D7224 080DC02C 080DC068 080EA080 080F8B70 081F681C 081F699C
081E1AF8 080E0244:080E00E0 080E0244:080E00EC 080E0244:080E00F8 080E2048 080F5FEC 081E4868 081E48C8
081E1B04 080D2178 080D2354 080DA54C 080DA610 080DB208 080DC0A4:-:080DC0B8 080E09B8:080E0924 080E09E0:080E0924:+:080E092C 080E0A08:080E0924:+:080E092C 080E0C08
081E1B04 080E178C 080E179C 080E34B4 080E34E0 080E66C8 080E66EC 080F1604 080F5F60 080F69B0:-:080F6990 080F8C3C 080F8C5C 080F8C74 080F8C94 080F8CAC 080F8CCC 080F8CE4
081E1B04 080F8D04 080F94CC:-:080F94C0 080F94D8:080F94C0 081E3578:-:080DA590:080DA5A4 081E3578:-:080DA590:080DA5AC 081E3578:-:080DA5A0:080DA5A4
081E1B04 081E3578:-:080DA5A0:080DA5AC 081E3704 081E49C8 081E4A54 081F6890 081F68C4 081F68E0 081F6904 081F6924 081F6984 081F6A30 081F8604
"""


def ended(texts: dict[int, str]) -> Iterable[tuple[str, str]]:
    """The sentences of ``ENDED`` out of the strings of the ROM."""
    for line in ENDED.strip().splitlines():
        ending, *forms = line.split()
        for form in forms:
            first, *words = form.split(":")
            places = sum(place.group(1) == "s" for place in localization._SLOT_RE.finditer(texts[int(first, 16)]))
            if "+" not in words:
                words = [*words, *["-"] * (places - 1 - len(words)), "+"]
            left = iter(texts[int(ending, 16)] if word == "+" else "劉備" if word == "-" else texts[int(word, 16)] for word in words)
            yield "%s %s" % (form, ending), localization._SLOT_RE.sub(lambda place: next(left) if place.group(1) == "s" else "12", texts[int(first, 16)])


def strings() -> tuple[list[str], int]:
    """The strings of the ROM and the sentences of ``ENDED`` in every language, with a name and a number in their places: what is wrong, and how many there are."""
    texts = {int(address, 0): re.sub("\x1bC[0-9A-F]", "", decode_gba_cp932_text(rom_tables.text_bytes(written)))
             for address, written in rom_tables.table(csv_game_data._asset_dir(None), rom_tables.STRINGS_PATH)[1]}
    shown = dict(ended(texts))
    whole = {int(name[:8], 16) for name in shown}
    for address, text in texts.items():
        own = "".join(localization._SLOT_RE.sub("", text).split())
        if address not in (*UNUSED_STRINGS, *whole) and localization._WORD_RE.search(own) and not localization._PARTICLE_RE.fullmatch(own) and own not in localization._endings():
            shown["0x%08X" % address] = localization._SLOT_RE.sub(lambda place: "劉備" if place.group(1) == "s" else "12", text)
        # the others are numbers, the names of the ROM's own memories, particles, the endings and what is shown with one
    try:
        return ["string %s: %s" % (address, fault) for address, text in shown.items() for fault in untold((text,))], len(shown)
    finally:
        set_language("ja")


def menus() -> list[str]:
    """Every menu says and offers what stands in the ROM's picture, in its order, and has a word for it in every language."""
    submenus, nested = game_loop._COMMAND_SUBMENUS_08019850, game_loop._COMMAND_MENUS_08019658
    shown = [(number, commands.GBA_MENU_WORDS_081F7234[number]) for number in ROM_MENUS if number not in (0x0B, 0x23)]
    shown += [(number, submenus[cell][1]) for cell, number in ((0, 1), (1, 2), (3, 4), (4, 5), (5, 3), (6, 7), (8, 6), (10, 8))]
    shown += [(number, [word for _cell, word in nested[name][1]]) for name, number in (
        ("ruler_delegate_080c6478", 0x15), ("ruler_type_080c6478", 0x20), ("ruler_tantou_080c6478", 0x1E),
        ("ruler_office_080c6478", 0x14), ("ruler_disposal_080c6478", 0x17))]
    shown += [(0x0B, [commands._gba_visit_text(rom_tables.u32(0x081F84F0 + 4 * row)) for row in range(9)]),
              (0x23, [commands._gba_manufacture_name(row) for row in range(5)])]
    out = ["menu %02X: %s, the ROM %s" % (number, " ".join(words), ROM_MENUS[number]) for number, words in shown if " ".join(words) != ROM_MENUS[number]]
    for number, words in ROM_MENUS.items():
        width, height = (rom_tables.u16(0x081F7234 + 16 * number + at) for at in (4, 6))
        if height == 2 and width != 3 * len(words.split()):
            out.append("menu %02X: %s, a picture of %d tiles" % (number, words, width))
    for (table, wanted), words in zip(ROM_BATTLE_MENUS.items(), (battle_player.OWN_ORDERS, battle_orders.STRATAGEMS, battle_orders.ATTACKS)):
        if " ".join(words) != wanted:
            out.append("menu 0x%08X: %s, the ROM %s" % (table, " ".join(words), wanted))
    try:
        set_language("en")
        for word in sorted({word for words in (*ROM_MENUS.values(), *ROM_BATTLE_MENUS.values()) for word in words.split()}):
            if re.search("[\u3041-\u30fa\u4e00-\u9fff]", rom_text(word)):
                out.append("en: %s reads %s" % (word, rom_text(word)))
    finally:
        set_language("ja")
    return out


def units(state: Any, tiles: dict[int, int]) -> list[str]:
    """The table beside the map says of a unit of the other side what its picture says, whether it is an ally's, its kind and one word pair for
    the two states with the spiral, and until the fee of 0x0804B01C is paid (0x0200F450 + 0x1CE) neither its leader nor a number.  A unit
    of the other side that is not on the map has no line, and one that climbs the wall hides its kind.  The marks do not say which unit is
    the commander's."""
    out, names = [], battle_units.unit_marks(state)
    castle = battle_records.castle_0803f000(state)
    for letter in "DA":
        side_names = [mark for _officer, mark in sorted(names.items()) if mark[0] == letter]
        if side_names != ["%s%d" % (letter, number) for number in range(1, len(side_names) + 1)]:
            out.append("the marks follow something else than the officer numbers: %s" % names)
    try:
        for language in ("ja", "chs", "cht", "en"):
            set_language(language)
            spiral = "/".join(map(rom_text, ("混乱", "連環")))
            for side in (0, 1):
                rows = {row[0]: row for row in (re.split(r"\s{2,}", line) for line in battle_player.unit_lines(state, side)[1:])}
                for officer, tile in tiles.items():
                    if battle_records.side_0805bd18(state, officer) == side:
                        continue
                    if tile is None:
                        if names[officer] in rows:
                            out.append("%s: unit %s of officer %d is not on the map of the ROM: %s" % (language, names[officer], officer, rows[names[officer]]))
                        continue
                    colour, tile = tile >> 12, tile & 0x3FF
                    state_shown = not castle and tile >= 0x2A8
                    kind = (tile - 0x2A8) // 4 if state_shown else (tile - (0x2B0 if tile > 0x2A8 else 0x280)) // 8
                    army = [battle_player.ruler_name_0805c8f0(state, officer) + "軍", *{3: ["応援部隊"], 2: ["共同部隊"]}.get(colour, [])]
                    mark, leader, shown_army, _place, arms, *numbers = rows[names[officer]]
                    if [leader, shown_army, arms, *numbers] != ["?", " ".join(map(rom_text, army)), "?" if castle and tile == 0x2A8 else rom_text(battle_loop.GBA_BATTLE_UNIT_NAMES[kind]), "?", "?", "?",
                                                                 *([spiral] if state_shown else [])]:
                        out.append("%s: unit %s of officer %d, colour %d, tile %X: %s" % (language, mark, officer, colour, tile, rows[names[officer]]))
    finally:
        set_language("ja")
    return out


def field(state: Any, burning: tuple[int, ...], held: tuple[int, ...]) -> list[str]:
    """The map of the command line marks the cells that burn and those with a unit, and no other."""
    lines = battle_player.battle_map_lines(state)[5:]
    cells = {x + 20 * y: "".join(lines[2 * y + (x & 1)].ljust(110)[(9 if x & 1 else 4) + 10 * (x // 2):][:5].split())
             for y in range(11) for x in range(20) if y < 10 or not x & 1}
    out = []
    for wanted, what, shown in ((burning, "burning", {cell for cell, text in cells.items() if text.startswith("*")}),
                                (held, "with a unit", {cell for cell, text in cells.items() if re.search(r"[AD]\d+$", text)})):
        if shown != set(wanted):
            out.append("%s: %s, the ROM %s" % (what, sorted(shown), sorted(wanted)))
    return out


# Sentences that the ROM puts together from several texts, with the names of people and cities in them: 0x08097EA0, 0x080981C4, 0x08098D68, 0x080A5204,
# 0x080643F0, 0x0808B864, 0x0804CEB4, 0x0805E280, 0x0802AFBC, 0x0801D37C, 0x0801E84C, 0x08095C84, 0x080912CC, 0x08050A18, 0x080934EC.
SENTENCES = (
    "曹操様、委任中の許昌が\n成都へ攻め込みました", "使者　荀彧：曹操殿は我が軍の\n要請に応え、兵を出して\nくれるそうです",
    "現在、弩を30製造中です", "現在、強弩を200製造中です", "現在、連弩を5製造中です", "現在、衝車を製造中です", "現在、発石車を製造中です",
    "調査の結果、許昌の開発技術は成都に劣ることが判明しました", "調査の結果、許昌の武具技術は成都に応用できないようです",
    "許昌の都市開発計画の文書を\n発見しました", "間者が許昌の水路図面を\n入手いたしました", "許昌の大商人の帳簿を\n極秘に入手しました",
    "許昌で一、二の腕の職工を\n招聘しました", "成都の開発度が 7上昇しました", "成都の治水度が 7上昇しました", "成都の商業値が12上昇しました",
    "成都の技術値が 3上昇しました", "許昌の街を調査してきました\n成都の技術力が 7上昇しました", "荀彧：許昌の情報を\nお送りします\nのちほどご確認ください",
    "曹操・荀彧連合軍の\n勝利です", "曹操軍の君主が倒されました", "曹操、\n荀彧を捕らえました", "曹操が勝手に\n受けました",
    "曹操様、武将のかわりに\n孟徳新書が見つかりました", "荀彧：ちょっとお待ち下さい\n曹操などより\nこの私に命じて下さい", "強弩をいくら輸送しますか？",
    "弓矢：曹操(A1) が 袁紹軍(D2) を攻撃  兵の損失 袁紹軍(D2) -300", "火矢：袁紹軍(D2) が 曹操(A1) を攻撃  兵の損失 曹操(A1) -300",
    "突撃：曹操軍(A1) 歩兵 が 袁紹軍(D2) 騎兵 を攻撃  兵の損失 袁紹軍(D2) 騎兵 -300  曹操軍(A1) 歩兵 -20",
    "発石：曹操(A1) が 荀彧(D2) を攻撃  兵の損失 荀彧(D2) -300", "一斉：曹操(A1) が 袁紹軍(D2) を攻撃  兵の損失 袁紹軍(D2) -300  曹操(A1) -20  荀彧(A3) -0",
    "残りの兵（百人） 袁紹軍(D2) 56  曹操(A1) 23", "曹操(A1) が城門を攻撃  城門の損傷 300",
    "許昌にて流言飛語を行います\nよろしいですか？", "許昌にて焼き討ちを行います\nよろしいですか？", "曹操様、許昌に\n荀彧殿が参っております",
    "製造の能力を持った武将が\nおりません", "実行可能な武将が\nおりません", "曹操様、荀彧が\n死亡してしまいました",
    "曹操様、許昌に\n華佗殿が参っております", "曹操様、荀彧が\n怪我をしてしまいました", "荀彧：許昌を攻める前に\n曹操に駆虎呑狼の計\nを仕掛けましょう",
)

# What sentences of this kind read in chs, cht and en: the ending is a text of its own, the speaker stands behind his office or behind the word for
# an envoy, or the word of the ROM does not fit the sentence of the others.
READINGS = {
    "使者:荀彧：許褚を返しては\nもらえませんでした…": ("使者：荀彧：没有要回许褚", "使者：荀彧：沒有要回許褚", "Envoy: Xun Yu: They would not give back your Xu Chu..."),
    "侍中 荀彧：それがしが必ず\n説得して参りましょう": ("侍中 荀彧：我一定说服他", "侍中 荀彧：我一定說服他", "Minister Xun Yu: I shall certainly persuade him."),
    "荀彧：帰って曹操様に\nそう伝えましょう": ("荀彧：回去报告曹操", "荀彧：回去報告曹操", "Xun Yu: I shall go home and tell Lord Cao Cao so."),
    "曹操様、許昌は資金不足で俸禄が支給できませんでした": ("曹操主公，许昌军费不足，不能发俸禄了", "曹操主公，許昌軍費不足，不能發俸祿了",
                                                 "Lord Cao Cao, Xu Chang has no gold and could not pay the stipends."),
    "血縁武将はまだ\n設定されていません": ("没有设定血缘武将", "沒有設定血緣武將", "No blood relations are set yet."),
    "曹操様、応援軍の\nどの部隊に命令を出しますか？": ("曹操主公，向援军的哪个部队下命令？", "曹操主公，向援軍的哪個部隊下命令？",
                                              "Lord Cao Cao, which unit of the reinforcements shall get orders?"),
    "連弩をいくら支払いますか？": ("支付多少连弓？", "支付多少連弓？", "What amount of Repeating crossbows do you pay?"),
    "荀彧：この荀彧が\n曹操に許昌への\n共同作戦を頼んできます": ("荀彧：我荀彧愿意去请求曹操联合攻打许昌", "荀彧：我荀彧願意去請求曹操聯合攻打許昌",
                                               "Xun Yu: I, Xun Yu, will ask Cao Cao for a joint attack on Xu Chang."),
    "共同作戦軍の曹操は\n参戦を見合わせたようです": ("联合军的曹操不参战了", "聯合軍的曹操不參戰了",
                                          "Cao Cao of the joint army seems to have stayed away."),
    "先鋒を誰にしますか？": ("让谁当先锋？", "讓誰當先鋒？", "Who shall be the Vanguard?"),
    "埋伏していた荀彧が\n寝返りました": ("埋伏的荀彧倒戈了", "埋伏的荀彧倒戈了", "Xun Yu, planted there before, changed sides."),
}
# What a system says about the file, of the game and of the registered officers: no text of the ROM, it stands there as it is.
UNWRITTEN = OSError(28, "磁盘空间不足", "D:\\存档\\游戏.sav"), OSError(13, "拒绝访问。", "D:\\存档\\游戏.sav")


def unsaved(state: Any) -> list[str]:
    """Where the command line does not say why the file of the cartridge cannot be written: 0x08075DD8 and 0x080751AC."""
    out, save = [], cartridge_save
    chip = save.Cartridge("unwritten.sav")
    try:
        for language in ("ja", "chs", "cht", "en"):
            set_language(language)
            with mock.patch.multiple(save, has_main_08000660=lambda: False, inserted=lambda: chip,
                                     collect_08075214=lambda _state: save._write(save.MAIN_PAGES, bytes(save.MAIN_BUFFER_SIZE)),
                                     write_people_080751ac=lambda _state: save._write(save.SECONDARY_PAGES, bytes(save.SECONDARY_BUFFER_SIZE))), \
                    mock.patch.object(chip, "flush", side_effect=UNWRITTEN), \
                    mock.patch.object(commands, "_gba_player_agrees_080b00d8", lambda *_args: True):
                state.gba_month_lines_08062ea0 = ()
                system_menu.save_08075dd8(state)
                said = [*state.gba_month_lines_08062ea0, registered_officers._unwritten_people(state)]
            for line, error in zip(said, UNWRITTEN):
                try:
                    shown = rom_text(line)
                except LookupError as wrong:
                    shown = wrong
                if shown != str(error):
                    out.append("%s: %r reads %r" % (language, str(error), shown))
            if len(said) != 2:
                out.append("%s: %d sentences on two files" % (language, len(said)))
    finally:
        set_language("ja")
        state.gba_month_lines_08062ea0 = ()
    return out


def untranslated() -> list[str]:
    """Those of ``SENTENCES`` that keep a Japanese letter, or a word that stands there as a sentence of its own, in another language,
    and those of ``READINGS`` that read otherwise."""
    out = []
    try:
        for language, ending in (("chs", "已完成"), ("cht", "已完成"), ("en", "completed")):
            set_language(language)
            for sentence in SENTENCES:
                shown = rom_text(sentence)
                if misplaced(shown) or shown.endswith(ending):
                    out.append("%s: %r reads %r" % (language, sentence, shown))
        for at, language in enumerate(("chs", "cht", "en")):
            set_language(language)
            out += ["%s: %r reads %r" % (language, sentence, rom_text(sentence)) for sentence, words in READINGS.items() if rom_text(sentence) != words[at]]
    finally:
        set_language("ja")
    return out


# ---- every screen of the ROM -----------------------------------------------------------------------------------------
TABLE, SOUNDS = (Path(__file__).resolve().parents[1] / "docs" / name for name in ("ROM_SCREENS.csv", "ROM_SOUNDS.csv"))
COLUMNS = ("address", "screen", "information", "choices", "python", "check", "compared", "note")
SOUND_COLUMNS = ("address", "sound", "information", "words", "python", "check", "compared", "note")
# What this file compares beside its panels: the table that holds it, and the check of one of its rows.
PICTURES: dict[str, tuple[tuple[Any, ...], Callable[..., list[str]]]] = {
    "mark of a city": (ROM_MARKS, marks), "closed areas": (ROM_AREAS, areas), "label of a city": (ROM_LABELS, labels), "units on the map": (ROM_UNITS, units), "cells of the map": (ROM_FIELD, field),
}
# The functions of the ROM that call a drawer of text, a window with a sentence, the numbers over a unit or a question: 0x08021B7C, 0x08021C00,
# 0x08021C84, 0x08037330, 0x080375E4, 0x080B0138, 0x080B0AA4, 0x080B0BC4, 0x080B0DB0, 0x080B0EA4, 0x080B0FDC, 0x080B1064, 0x080B1254, 0x080B1444,
# 0x080B1540, 0x080B156C, 0x080B1590, 0x080B15B0, 0x080B15D0, 0x080B1980, 0x080B19BC, 0x080B19F4, 0x080B1A2C, 0x080B1A68, 0x080B1F7C, 0x080B2648,
# 0x080B2B84, 0x080B2C84, 0x080B2CE0, 0x080B3104, 0x080B3220, 0x080B3498, 0x080B3578, 0x080B3ACC, 0x080B3AF4, 0x080B3B38, 0x080B3B64, 0x080B3D78,
# 0x080B45A4, 0x080B4654, 0x080B4EC8, 0x080B4FB8, 0x080B4FEC, 0x080C6478.
DRAWING = """
08005A44 08005E78 080061DC 080062C8 0800D130 08014880 08015150 08019658 0801994C 0801ABC0 0801AC80 0801ACE4 0801B084 0801B5DC 0801BBBC 0801C1E4
0801C450 0801D37C 0801EA44 0801ED4C 0801EFE4 080215EC 08021D08 08023354 08028990 080291E0 08029354 08029BD4 0802A2D0 0802A4E0 0802AFBC 0802BB14
0802F544 08031CA8 08031D80 08032064 080323C4 08032588 08032B44 08033C10 08033D98 08034604 0803486C 080377D8 08037880 080378D4 0803D138 0803D184
0803D1D0 0803D380 0803D4EC 0803D5E4 0803D674 0803D708 08041F74 0804A894 0804B01C 0804B0F4 0804BAC4 0804C088 0804C200 0804C594 0804CEB4 0804E304
0804E3C0 0804ED08 0804F57C 0804F958 0804FBF4 080504BC 08050764 08050A18 08050BE4 08050F84 0805158C 080517A0 08051B80 08051CC0 08051ED4 0805213C
08053610 08053E98 0805588C 08055F88 080560A0 08056858 08056E5C 080572A0 0805746C 08058330 0805899C 08058B30 08058D70 08059654 08059A28 08059E58
0805A528 0805E280 0805E2E0 0805ECA4 0805EEA0 08060274 08064220 080643F0 08064988 08064F0C 0806534C 08065A9C 08065D48 08066010 08066D8C 08067714
08067C40 08068048 080680C8 0806851C 08068588 08068B30 080694B4 08069644 08069AF4 08069F8C 0806D138 0806E76C 0806E940 0806EC30 0806F2CC 0806F454
0806F604 08070684 08072844 080729E8 08072A90 08072B10 08072CA4 0807313C 080735E4 08073B78 08073CC4 08073FC4 080741D8 080743D8 08074588 08074720
08074884 08074C78 08074DE4 08074E90 08074F3C 08075010 08075214 080757EC 0807584C 08075C5C 080760B4 08077598 080776F8 08077980 08077ACC 08077C38
0807812C 0807A1A0 0807A4E4 0807AEA4 0807B018 0807B2DC 0807BC3C 0807BD48 0807BE04 0807BFA4 0807C060 0807C1B0 0807C8A0 0807CAA4 0807CBB4 0807CFF0
0807D0EC 0807D1EC 0807D71C 0807D824 0807DF68 0807E174 0807E5E8 0807E694 0807F038 0807F574 0807F5B0 0807F8E8 0807F984 0807FA40 0807FE8C 0807FF58
08080278 080802F0 08080354 080803D4 08080434 0808059C 08080950 08080A64 08080B98 080813F4 08081534 08081F98 0808206C 08082388 08082814 08082928
08082A2C 08082A80 08082E94 0808397C 08083A28 08083D4C 08084318 080843BC 0808458C 08085508 08085890 08085AA0 08085B18 08086128 08086480 08086898
080871C8 080875B0 08087B6C 08087D94 08087E3C 08088444 08088698 08089C3C 08089D98 08089F28 0808A084 0808A560 0808A8A0 0808B864 0808BA3C 0808C190
0808C8B0 0808CA00 0808D2DC 0808D6B8 0808E540 0808E5C8 0808EA38 0808EC20 0808ECB8 0808EEF4 0808F630 0808F98C 0808FE3C 080904A0 080905C8 080912CC
08091DD8 08092370 0809238C 08092564 0809280C 08092C6C 08092D8C 080930C0 080932F0 08093C08 080942D4 0809448C 08094618 08094864 08094968 08094AC8
08094B10 08094E50 080953B8 08095C84 080978CC 08097AD4 08097CA0 08097EA0 08097F98 080981C4 08098568 08098764 08098880 08098B84 08098CD0 08098D68
08098F94 08098FC0 08099340 080995B4 080997C0 0809989C 08099AA4 08099B8C 0809A700 0809ACA0 0809AF78 0809B03C 0809B5D4 0809CA70 0809CB98 0809D8F4
0809DF28 0809DF74 0809E40C 0809E6D4 0809EA88 0809EDC0 0809F2A4 0809F590 0809F71C 0809F850 0809FAF4 0809FE10 080A01A0 080A12B4 080A1854 080A1970
080A1AB8 080A1B2C 080A1B9C 080A1E5C 080A2170 080A255C 080A2A30 080A2D84 080A2EC8 080A30D0 080A3594 080A3718 080A396C 080A3B0C 080A3E64 080A4620
080A49C0 080A4E4C 080A4FA4 080A5204 080A5868 080A5FE8 080A605C 080ACD00 080ACD28 080ACF70 080ADF14 080AE62C 080AEC0C 080AFDC0 080B0304 080B0514
080B0608 080B550C 080B59DC 080B5BAC 080B5D5C 080B5E14 080B6BA0 080B6C74 080B7288 080B74B4 080B7660 080B7A04 080B87DC 080B8BD4 080B8DD8 080B9118
080B9418 080B9A40 080BC004 080BC7CC 080BCA4C 080BCEB4 080BD250 080BD7C8 080BF360 080BFF08 080C07D0 080C1684 080C16E0 080C181C 080C1AC8 080C215C
080C26A0 080C33C8 080C3834 080C41C0 080C4694 080C5174 080C5390 080C5568 080C566C 080C5D38 080C7DC4 080C7E88 080C7F68 080C800C 080C80B0 080C81CC
080C860C 080C87F0
"""


# The functions of the ROM that start a song (0x080B6004) or an effect (0x080B60D0), let the song fade (0x080B6044) or stop (0x080B60F8).
SOUNDING = """
08018EE8 0801D37C 0801F750 0801FDE0 0801FFD4 0802013C 080202C8 08020484 08020864 08020B38 08020EA8 080211F8 0802A674 0802B464 0802B750 0802ECD4
080323C4 08033D98 0803486C 08034C1C 080396E4 080399C4 08039F60 0803AD9C 0803BA50 0803BC54 0803BE38 0803C3C8 0803CE98 08043284 080433AC 08043570
08043634 08044354 080449B4 08044B04 080451C4 08045378 08045484 08045708 08045B2C 080469E4 08046AD8 0804A894 0804AA38 0804B774 0804BD8C 0804C3FC
08054278 080546C0 080553BC 08055698 0805D36C 0805E280 08065A40 08065A9C 08070DA0 08071B34 08074F3C 08075DD8 08075F0C 08078FE4 08079DC8 0807A4E4
0807B7BC 0807C1B0 0807C5A0 0807C6AC 0807C7AC 0807C8A0 0807CAA4 0807CBB4 0807CD44 0807CF84 0807CFF0 0807D0EC 0807D1EC 0807D71C 0807D824 0807DF68
0807E714 0807F7EC 0807F804 0807F81C 080810E0 080843BC 08089C3C 0808B980 0808E5C8 0808FE3C 0809307C 0809A878 0809D490 080B1444 080BC2B4 080BD0F0
080BF2A0 080D0D20
"""


def defined(name: str) -> bool:
    """Whether the runtime defines ``module.function`` or ``module.Class.method``."""
    module, first, *rest = name.split(".")
    path = game_folder.source(module)
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    found = re.search(r"^(?:(?:def|class) %s\b|%s\b[^=\n]*=)" % (first, first), text, re.M)
    if found and rest:
        body = re.compile(r"^\S", re.M).search(text, found.end())
        found = re.search(r"^    def %s\b" % rest[0], text[found.end():body.start() if body else len(text)], re.M)
    return bool(found)


def read_table(path: Path, columns: tuple[str, ...]) -> tuple[list[dict[str, str]], list[str]]:
    """The rows of a table of ``docs/`` and what is wrong with its shape."""
    source = path.read_bytes()
    faults = ["the table has a carriage return or a byte order mark"] if b"\r" in source or source.startswith(b"\xef\xbb\xbf") else []
    header, *rows = csv.reader(io.StringIO(source.decode("utf-8")))
    if tuple(header) != columns:
        return [], faults + ["columns %s" % header]
    lines = [dict(zip(columns, row, strict=True)) for row in rows]
    for at, line in enumerate(lines, 2):
        words = line["address"].split()
        if not words or any(not re.fullmatch(r"[0-9A-F]{8}(\.\.[0-9A-F]{8})?", word) for word in words) or not all(line[name] for name in columns[1:4]):
            faults.append("row %d: an address or a cell is missing: %s" % (at, line))
        faults += ["row %d: the runtime has no %s" % (at, name) for name in line["python"].split() if not defined(name)]
    return lines, faults


def screen_table(rows: list[dict[str, str]]) -> list[str]:
    """Each function of ``DRAWING`` has a row and is not said to be hardware, no more than one that the runtime has, and the rows name each thing
    that this file compares."""
    held = {word for line in rows for word in line["address"].split()}
    faults = ["no row for 0x%s" % word for word in DRAWING.split() if word not in held]
    spans = [word.split("..") for word in held if ".." in word]
    faults += ["0x%s draws and stands as hardware" % word for word in DRAWING.split() if any(first <= word <= last for first, last in spans)]
    with TABLE.with_name("ROM_FUNCTION_COVERAGE.csv").open(encoding="utf-8", newline="") as text:
        done = [line["address"] for line in csv.DictReader(text) if line["class"] == "implemented"]
    hardware = [word.split("..") for line in rows if line["screen"].startswith("只属于硬件") for word in line["address"].split()]
    if not done or not hardware:
        faults.append("no function that the runtime has, or no row of hardware")
    faults += ["0x%s is done by the runtime and stands as hardware" % word for word in done if any(first <= word < last[0] if last else word == first for first, *last in hardware)]
    named = {name for line in rows for audit, name in screen_samples.named(line["check"]) if audit == Path(__file__).stem}
    return faults + ["no row for %s" % name for name in sorted({*PANELS, *PICTURES, "words of the menus"} - named)]


def sound_table(rows: list[dict[str, str]]) -> list[str]:
    """Each function of ``SOUNDING`` has one row, and no other function has one."""
    held = [word for line in rows for word in line["address"].split()]
    return (["no row for 0x%s" % word for word in SOUNDING.split() if word not in held]
            + ["0x%s makes no sound or stands twice" % word for word in sorted(held) if word not in SOUNDING.split() or held.count(word) > 1])


def names_in(code: CodeType) -> set[str]:
    """The names and the texts that a function and the functions inside it use."""
    return {*code.co_names, *(one for one in code.co_consts if isinstance(one, str))}.union(*(names_in(one) for one in code.co_consts if isinstance(one, CodeType)))


def opens_a_menu(functions: set[str]) -> bool:
    """Whether one of them reads a table that ``menus`` compares, or asks a question for which ``game_loop`` has a menu."""
    words = {"GBA_MENU_WORDS_081F7234", "_COMMAND_SUBMENUS_08019850", "_COMMAND_MENUS_08019658", "OWN_ORDERS", "STRATAGEMS", "ATTACKS", "diplomacy_condition_menu_080c6478",
             "_gba_manufacture_name_08094e50", *game_loop._COMMAND_MENUS_08019658}
    return any(names_in(code) & words for name in functions for code in screen_samples._codes(name))


def evidence(rows: list[dict[str, str]], through: dict[tuple[str, str], set[str]]) -> list[str]:
    """What the samples of the rows do not show.

    A row that stands for a function of the runtime needs samples; without one it says in ``note`` why there is nothing to compare.
    ``compared`` is what the samples compare of the row: for a whole game what its recording holds of the functions of the ROM that the row
    and the names in ``python`` give.  The words of the menus are tables: they belong to a row with a function that opens one of them.
    """
    faults = []
    games = {name for audit, name in through if audit == "recorded_games_audit"}
    held = {name: screen_samples.recorded((name,)) for name in games}
    for at, line in enumerate(rows, 2):
        samples, functions = screen_samples.named(line["check"]), {name for name in line["python"].split() if screen_samples.runs(name)}
        if not samples:
            faults += ["row %d: %s has no sample" % (at, line["address"])] if line["python"] or line["compared"] or not line["note"] else []
            continue
        faults += ["row %d: %s.py has no sample %s" % (at, *sample) for sample in samples if sample not in through]
        samples = [sample for sample in samples if sample in through]
        kinds = {"句子", "次序"} & {kind for audit, name in samples for kind in screen_samples.compared(audit, name)}
        native = {int(word, 16) for word in line["address"].split() if ".." not in word} | {int(word, 16) for word in re.findall(r"_(080[0-9A-Fa-f]{5})\b", line["python"])}
        for audit, name in samples:
            there = opens_a_menu(functions) if (audit, name) == (Path(__file__).stem, "words of the menus") else through.get((audit, name), set()) & functions
            if functions and not there:
                faults.append("row %d: %s.py：%s does not go there" % (at, audit, name))
            if audit == "recorded_games_audit":
                kinds |= set().union(*(held[name].get(place, set()) for place in native))
            else:
                kinds |= screen_samples.compared(audit, name)
        left = functions - set().union(*(through.get(sample, set()) for sample in samples))
        faults += ["row %d: no sample goes through %s" % (at, name) for name in sorted(left)]
        said = set(line["compared"].split("、"))
        if not said <= kinds or not line["compared"]:
            faults.append("row %d: the samples do not compare %s" % (at, "、".join(sorted(said - kinds)) or "anything that the row names"))
    return faults


def own_samples(words: tuple[str, ...]) -> tuple[dict[str, set[str]], int, int, list[str]]:
    """Runs what this file compares itself: the names of it with the functions of the runtime it went through, the states, the fields, the faults."""
    watch = screen_samples.Watch(name for path, columns in ((TABLE, COLUMNS), (SOUNDS, SOUND_COLUMNS)) for line in read_table(path, columns)[0]
                                 for name in line["python"].split() if defined(name)) if not words else None
    seen: dict[str, set[str]] = {}
    count, faults, states = 0, [], 0

    def held(name: str) -> bool:
        return not words or any(word in name for word in words)

    def went(name: str) -> None:
        seen.setdefault(name, set()).update(watch.taken() if watch else ())

    with watch or contextlib.nullcontext():
        for recipe, rows in recorded_cases():
            rows = [row for row in rows if held(row.name)]
            states += bool(rows)
            state = prepare(recipe) if rows else None
            set_language("ja")
            known_names = name_table(state) if rows else {}
            went("the start of a state")
            for row in rows:
                one = PANELS[row.name]
                count += sum(map(len, row.fields)) if one.cells else len(row.fields)
                try:
                    found = differences(state, one, row.args, row.fields)
                    for other in ("chs", "cht", "en"):
                        found += translated(state, one, row, other, known_names)
                except Exception as error:  # noqa: BLE001
                    found = [audit_result.fault_of(error)]
                went(row.name)
                if found:
                    faults.append("%s | %s %s: %s" % (recipe, row.name, row.args, "; ".join(found)))
        for name, (table_of, check) in PICTURES.items():
            for recipe, *wanted in table_of if held(name) else ():
                state = prepare(recipe)
                went("the start of a state")
                faults += ["%s | %s: %s" % (recipe, name, fault) for fault in check(state, *wanted)]
                went(name)
                states, count = states + 1, count + (43 if name.endswith("of a city") else 210 if name == "cells of the map" else len(wanted[0]))
        if held("words of the menus"):
            faults += ["words of the menus | %s" % fault for fault in menus()]
            went("words of the menus")
            count += sum(len(line.split()) for line in (*ROM_MENUS.values(), *ROM_BATTLE_MENUS.values()))
        if held("messages of the ROM"):
            numbers = sorted(int(row[0], 0) for row in rom_tables.table(csv_game_data._asset_dir(None), rom_tables.MESSAGES_PATH)[1])
            wrong, texts_of_all = told(numbers)
            faults += ["messages of the ROM | %s" % fault for fault in wrong]
            count += texts_of_all
        if held("strings of the ROM"):
            wrong, texts_of_all = strings()
            faults += ["strings of the ROM | %s" % fault for fault in wrong]
            count += texts_of_all
        if held("sentences of several texts"):
            faults += ["sentences of several texts | %s" % fault for fault in untranslated()]
            lengths = [commands._gba_info_pact_080c1cf4(months) for months in range(1, 0x40)]  # 0x08061DA0 keeps six bits
            faults += ["length of a pact | %s" % fault for fault in untold(lengths)]
            count += len(SENTENCES) + len(READINGS) + len(lengths)
        if held("file that cannot be written"):
            faults += ["file that cannot be written | %s" % fault for fault in unsaved(prepare(ROM_LABELS[0][0]))]
            count += 2
    return seen, states, count, faults


def tables(own: dict[str, set[str]]) -> tuple[list[str], int, int, int]:
    """The two tables: what is wrong, the rows of each and the samples that ran."""
    screens, faults = read_table(TABLE, COLUMNS)
    sounds, more = read_table(SOUNDS, SOUND_COLUMNS)
    faults = ["%s: %s" % (path.name, fault) for path, found in ((TABLE, faults + screen_table(screens)), (SOUNDS, more + sound_table(sounds))) for fault in found]
    rows = screens + sounds
    named = [sample for line in rows for sample in screen_samples.named(line["check"])]
    mine = Path(__file__).stem
    faults += ["%s.py is no audit with samples" % audit for audit in sorted({audit for audit, _name in named} - set(screen_samples.COMPARED))]
    faults += ["%s.py has no sample %s" % (mine, name) for name in sorted({name for audit, name in named if audit == mine} - set(own))]
    if faults:
        return faults, len(screens), len(sounds), 0
    through, faults = screen_samples.run((sample for sample in named if sample[0] != mine), (name for line in rows for name in line["python"].split()))
    through |= {(mine, name): hit for name, hit in own.items()}
    for path, lines in ((TABLE, screens), (SOUNDS, sounds)):
        faults += ["%s: %s" % (path.name, fault) for fault in evidence(lines, through)]
    return faults, len(screens), len(sounds), len(set(named))


def main(words: Iterable[str] = ()) -> int:
    words, language = tuple(words), get_language()
    set_language("ja")
    screens = sounds = ran = 0
    try:
        seen, states, count, faults = own_samples(words)
        missing = sorted(set(PANELS) - set(seen)) if not words else []
        faults += ["no recorded case: %s" % name for name in missing]
        if not words:
            wrong, screens, sounds, ran = tables(seen)
            faults += wrong
    finally:
        set_language(language)
    if not count:
        faults.append("nothing has a name with %s" % (words,))
    checked = "%d panels, %d states, %d fields of the ROM, 4 languages, %d screens and %d sounds with %d samples" % (
        len(set(seen) & set(PANELS)), states, count, screens, sounds, ran)
    return audit_result.finish("panel_text_audit", checked, (), faults)


if __name__ == "__main__":
    raise SystemExit(audit_result.ended("panel_text_audit", lambda: main(sys.argv[1:])))
