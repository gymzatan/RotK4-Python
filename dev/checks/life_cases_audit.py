"""The lives of forces, officers, tasks and markets beside the ROM: whole months, each on purpose.

A case is a recipe in words: a new game (scenario, players, mode, random word), steps that prepare it (``STEPS``) and the
random word at its start.  It runs the main loop ``0x0807F46E`` for whole months, from ``0x0807F4AC`` (the month begins)
or from ``0x0807F504`` (the turns begin), and answers every question of the players with the recorded answer.

``ROM_RUNS`` holds what the ROM did: its own main loop ran in an emulated ARM7 (Unicorn) on the memory of the same recipe
with the same answers.  Compared are, at every turn, end of the turns and end of a month, the number and the bounds of the
random draws, the CRC-32 of the memory of the realm and, in ``ROM_RESTS``, the check sum of everything the case has changed
in the whole work memory outside of ``console_memory.LEFT_OUT``; the questions one by one, with the words and limits that
``question_words.csv`` holds; the sentences, in the scenes with their speakers; and in clear the fields the case is about
(``shows``).  No ROM code runs here: neither the cartridge file nor Unicorn is needed.  Every question and every sentence is shown in
the other languages too (``panel_text_audit.unshown``, ``untold``).

``python life_cases_audit.py [WORD ...]`` runs the cases whose names contain one of the words, all without words.
"""
from __future__ import annotations

import csv
import functools
import os
import pickle
import re
import struct
import sys
import zlib
from pathlib import Path
from typing import Any, Callable, Iterable, NamedTuple

import game_data_ready  # the folder of the game on the path, and its data there
import assets
import audit_result
import console_memory
import run_game as runner

ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(assets.default_asset_dir())

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from rotk_game.data import cartridge_save, scenario_data  # noqa: E402
from rotk_game.data.rom_rng import rng  # noqa: E402
from rotk_game.game import commands, game_loop, month_events, new_game as opening  # noqa: E402
import panel_text_audit as panels  # noqa: E402

NONE = 0xFFFF
PICTURE = ((0x02013502, 0x02013503),)  # the bit 0x00100000 says here that the last picture stands; the ROM waits in 0x08074F3C for ever
CITY, OFFICER_A, OFFICER_B, FORCE, REALM, HEADER = 0x02018588, 0x02013A88, 0x020159C8, 0x020194FC, 0x02013500, 0x0201345C


class Case(NamedTuple):
    """``new`` = scenario, players, mode (0 history, 1 fiction), random word of the new game; ``steps`` = words of ``STEPS``;
    ``seed`` = the random word at the start; ``first`` = "month" or "turns"; ``shows`` = fields named as in ``field``."""

    new: tuple[int, tuple[int, ...], int, int]
    steps: str
    seed: int
    first: str
    months: int
    shows: str


class Run(NamedTuple):
    """What the ROM did.  ``marks``: letter, draws so far, CRC-32 of their bounds, CRC-32 of the memory; ``asked``: address of the
    question : answer; ``shown``: the fields before and after; ``told``: length and CRC-32 (UTF-16)
    of every sentence of the ROM without blanks; ``memory``: CRC-32 of each part at the end."""

    marks: str
    asked: str
    shown: str
    told: str
    memory: str


# ---- the state of a recipe ------------------------------------------------------------------------------------------
_GAMES: dict[tuple[Any, ...], bytes] = {}


def new_game(scenario: int, players: Iterable[int], mode: int, seed: int) -> Any:
    """The state behind ``0x080899B4``, made by the menus of a new game: wars of others not shown, no registered officers, 通常."""
    key = scenario, tuple(players), mode, seed
    if key not in _GAMES:
        _GAMES[key] = pickle.dumps(_new_game(*key), protocol=pickle.HIGHEST_PROTOCOL)
    return pickle.loads(_GAMES[key])


def _new_game(scenario: int, players: tuple[int, ...], mode: int, seed: int) -> Any:
    state = cartridge_save.boot_state()
    scenario_data.load_scenario_08086d6c(state, scenario)
    state.gba_rng_seed_word_020111bc = seed
    rulers, cells = list(players), [1, mode, 1, 0]

    def answer(detail: dict[str, Any]) -> int:
        branch = detail["branch"]
        if branch == "player_rulers_08088698":
            return rulers.pop(0) if rulers else len(detail["rulers_08088698"])
        if branch == "player_menu_080c6478":
            return cells.pop(0)
        if branch == "player_agrees_080b00d8":
            return 1
        raise RuntimeError(f"0x{int(detail['stop_addr']):08X} asked {branch}")

    with commands.gba_player_console(answer):
        if not opening.set_up_080898a2(state):
            raise RuntimeError("0x080898A2 went back to the title")
    # 0x08089C9C lays the table of the wild tribes when the menus are over
    state.gba_present_shared_record_table_0200e278_raw = scenario_data.GBA_SPECIAL_FORCE_RECORD_TABLE_081E1B2C
    commands._gba_special_window_0806357c(state)
    return state


def done(detail: Any) -> Any:
    if isinstance(detail, dict) and int(detail.get("stop_addr", 0) or 0) != 0:
        raise AssertionError(f"a step stops: {detail}")
    return detail


def ruler(state: Any, force: int) -> int:
    return commands.gba_force_valid_word_080609b0(state, force)


def rulers(state: Any) -> dict[int, int]:
    return {force: ruler(state, force) for force in range(21) if ruler(state, force) != NONE}


def owner(state: Any, city: int) -> int:
    return commands.gba_city_owner_force_080a8960(state, city)


def cities(state: Any, force: int) -> list[int]:
    return [city for city in range(43) if owner(state, city) == force]


def chain(state: Any, city: int, at: int = 2) -> list[int]:
    """The officers of a city: +2 in office, +4 free, +6 hidden, +8 captive."""
    out, officer = [], commands._gba_city_half(state, city, at)
    while officer != NONE:
        out.append(officer)
        officer = commands._gba_next_08006880(state, officer)
    return out


def city_of(state: Any, officer: int) -> int:
    return commands._gba_officer_city_byte_08006dc8(state, officer)


def lord_of(state: Any, officer: int) -> int:
    return commands._gba_officer_owner_force_08006f48(state, officer)


def who(state: Any, word: str) -> int:
    """An officer: a number, ``r3`` the ruler of force 3, ``c12.1`` the second man in office in city 12, ``k3B`` the key of a profile."""
    if word[0] == "r":
        return ruler(state, int(word[1:]))
    if word[0] == "c":
        city, place = word[1:].split(".")
        return chain(state, int(city))[int(place)]
    if word[0] == "k":
        return commands._gba_find_profile_key_0800a500(state, int(word[1:], 16))
    return int(word)


def _flags(state: Any, clear: int = 0, put: int = 0) -> None:
    state.runtime_flags_02013500 = state.runtime_flags_02013500 & ~clear | put


def _realm_byte(state: Any, at: int, number: int) -> None:
    state.write(REALM + at, bytes((number,)))


def step_month(state: Any, year: str, month: str) -> None:
    """The next month of the main loop is this one."""
    before = (int(month) - 2) % 12 + 1
    state.write(HEADER, struct.pack("<HBB", int(year) - (before == 12), before, (before - 1) // 3))


def step_settled(state: Any) -> None:
    """The first month is over: the market bit 0x40 of ``0x02013500`` is clear."""
    _flags(state, clear=0x40)


def step_level(state: Any, level: str) -> None:
    _flags(state, clear=0x600000, put=int(level) << 21)


def step_player(state: Any, force: str, on: str = "1") -> None:
    _realm_byte(state, 0x1D + int(force), int(on))


def step_frail(state: Any, *words: str) -> None:
    """These officers have the shortest life (+0x10 & 0x70 = 0), all others the longest: ``0x08065C78``."""
    chosen = {who(state, word) for word in words}
    for officer in range(1, 401):
        if commands._gba_a_byte(state, officer, 0x10) & 0x0F == 7:
            continue
        (commands._gba_clear_status_08007a70 if officer in chosen else commands._gba_set_officer_bits_08007a0c)(state, officer, 0x70)
    for officer in chosen:
        if commands._gba_age_08008a30(state, officer) < 55:
            raise AssertionError(f"officer {officer} is {commands._gba_age_08008a30(state, officer)} years old and may live")


def step_leave(state: Any, *words: str) -> None:
    """Officers leave their lord and stay in the city as free men: ``0x08009640``, ``0x080092FC``."""
    for officer in [who(state, word) for word in words]:
        city = city_of(state, officer)
        _no_office(state, officer, city)
        commands._gba_leave_city_08009640(state, city, officer)
        commands._gba_set_officer_city_08006dfc(state, officer, city)
        commands._gba_link_080092fc(state, commands._gba_free_place_080a82e8(city), officer)
        commands._gba_set_role_08007210(state, officer, 5)
        commands._gba_set_owner_08006f7c(state, officer, 0xFF)


def step_only(state: Any, force: str, count: str = "0", away: str = "") -> None:
    """The ruler keeps so many officers in his city, everybody else leaves him, for the city ``away`` if it is given; his other cities are empty."""
    force = int(force)
    head = ruler(state, force)
    seat = city_of(state, head)
    for city in cities(state, force):
        men = [man for man in chain(state, city) if man != head]
        for man in reversed(men[int(count):] if city == seat else men):
            step_leave(state, str(man)) if not away else commands._gba_officer_goes_free_08009e44(state, man, int(away))
        if city != seat:
            commands._gba_transfer_city_080ac004(state, city, 0xFF)


def step_goes(state: Any, city: str, force: str) -> None:
    """The city and its officers change to another force (255: the officers leave).  A ruler there moves to another city of his first;
    without one his force ends and he serves the new lord."""
    city, force = int(city), int(force)
    was = owner(state, city)
    if was in rulers(state) and ruler(state, was) in chain(state, city):
        others = [other for other in cities(state, was) if other != city]
        if others:
            commands._gba_move_officer_08009d94(state, ruler(state, was), others[0])
        else:
            commands._gba_set_role_08007210(state, ruler(state, was), 4)
            commands._gba_force_ends_080658d4(state, was)
    men = chain(state, city)
    if force == 0xFF:
        for man in reversed(men):
            step_leave(state, str(man))
    for man in men if force != 0xFF else ():
        commands._gba_set_owner_08006f7c(state, man, force)
    commands._gba_transfer_city_080ac004(state, city, force)


def step_gathers(state: Any, force: str, city: str) -> None:
    """The force holds this city alone: everybody comes, its other cities are nobody's."""
    force, city = int(force), int(city)
    if owner(state, city) != force:
        step_goes(state, str(city), str(force))
    for other in cities(state, force):
        if other != city:
            for man in chain(state, other):
                commands._gba_move_officer_08009d94(state, man, city)
            commands._gba_transfer_city_080ac004(state, other, 0xFF)


def step_moves(state: Any, word: str, city: str) -> None:
    officer = who(state, word)
    if city_of(state, officer) != int(city):
        commands._gba_move_officer_08009d94(state, officer, int(city))


def _no_office(state: Any, officer: int, city: int) -> None:
    for half in (0x0C, 0x0E):
        if commands._gba_city_half(state, city, half) == officer:
            commands._gba_set_city_field(state, city, half, NONE)


def step_office(state: Any, word: str, role: str) -> None:
    """1 将軍, 2 軍師, 3 侍中, 4 一般."""
    officer, role = who(state, word), int(role)
    city = city_of(state, officer)
    _no_office(state, officer, city)
    at = {2: 0x0C, 3: 0x0E}.get(role)
    if at:
        before = commands._gba_city_half(state, city, at)
        if before not in (NONE, officer):
            commands._gba_set_role_08007210(state, before, 4)
        commands._gba_set_city_field(state, city, at, officer)
    commands._gba_set_role_08007210(state, officer, role)


def step_loyalty(state: Any, word: str, number: str) -> None:
    """``force4`` instead of an officer: everybody who serves this ruler."""
    men = [who(state, word)] if not word.startswith("force") else [
        man for city in cities(state, int(word[5:])) for man in chain(state, city) if man != ruler(state, int(word[5:]))]
    for man in men:
        commands._gba_set_loyalty_08006fec(state, man, int(number))


def step_faithful(state: Any) -> None:
    """Everybody loves his lord."""
    for officer in range(1, 401):
        if lord_of(state, officer) != 0xFF and officer not in rulers(state).values():
            commands._gba_set_loyalty_08006fec(state, officer, 100)


def step_plots(state: Any, *words: str) -> None:
    """Status 0x0400: won over, the officer will rebel at the next season (``0x08066944``, ``0x08067474``)."""
    for word in words:
        commands._gba_set_officer_bits_08007a0c(state, who(state, word), 0x0400)


def step_mole(state: Any, word: str, city: str) -> None:
    """The officer serves in a foreign city, his true lord in runtime-B +1: ``0x080A2EC8``."""
    officer = who(state, word)
    home = lord_of(state, officer)
    served = commands._gba_b_byte(state, officer, 0)
    commands._gba_b_put(state, officer, 1, home)
    commands._gba_b_put(state, officer, 2, served)
    commands._gba_set_unit_bits_08007af4(state, officer, 0x0008)
    commands._gba_set_waiting_months_08007d24(state, officer, 0)
    commands._gba_change_master_0800a0bc(state, officer, owner(state, int(city)), int(city), 0)


def step_captive(state: Any, word: str, city: str) -> None:
    """The officer sits in the prison of a foreign city: ``0x08009640``, ``0x08009C44``."""
    officer = who(state, word)
    home = city_of(state, officer)
    _no_office(state, officer, home)
    commands._gba_set_role_08007210(state, officer, 4)
    commands._gba_leave_city_08009640(state, home, officer)
    commands._gba_enter_prison_08009c44(state, int(city), officer)


CITY_WORDS = {
    "people": 0x10, "gold": 0x12, "food": 0x14, "men": 0x16, "dev": 0x19, "flood": 0x1A, "trade": 0x1B, "tech": 0x1C, "love": 0x1E, "spirit": 0x1F,
    "drill": 0x20, "bows": 0x22, "strong": 0x24, "horses": 0x26, "repeat": 0x28, "stones": 0x2A, "rams": 0x2B, "marks": 0x56,
}
SMALL = {0x19, 0x1A, 0x1B, 0x1C, 0x1E, 0x1F, 0x20, 0x2A, 0x2B}


def step_store(state: Any, where: str, *words: str) -> None:
    """``store 12 gold=900 men=50``; ``store force3 ..`` every city of the force, ``store all ..`` every city."""
    chosen = range(43) if where == "all" else cities(state, int(where[5:])) if where.startswith("force") else [int(where)]
    for city in chosen:
        for word in words:
            name, _, number = word.partition("=")
            at = CITY_WORDS[name]
            commands._gba_set_city_field(state, city, at, int(number, 0))


def step_roves(state: Any, force: str) -> None:
    """The ruler leaves his cities: ``0x08074A48``."""
    kept = state.gba_strategic_com_current_force_byte_0201069c
    state.gba_strategic_com_current_force_byte_0201069c = int(force)
    commands._gba_wander_apply_08074a48(state)
    state.gba_strategic_com_current_force_byte_0201069c = kept


def step_purse(state: Any, force: str, city: str, *words: str) -> None:
    """What a wandering force has with it (+0x2A..+0x34), and where it is; its first month on the road (+4 bit 0x20) is over."""
    names = {"gold": 0x2C, "food": 0x2E, "men": 0x30, "drill": 0x32, "spirit": 0x34}

    for word in words:
        name, _, number = word.partition("=")
        commands._gba_force_put(state, int(force), names[name], int(number), 2)
    commands._gba_set_wandering_city_0806113c(state, int(force), int(city))
    commands._gba_force_flags_08060fc8(state, int(force), 0x20, clear=True)
    officer = ruler(state, int(force))
    while officer != NONE:
        commands._gba_set_officer_city_08006dfc(state, officer, int(city))
        officer = commands._gba_next_08006880(state, officer)


def step_ends(state: Any, *forces: str) -> None:
    """These forces are gone: ``0x080658D4``."""
    for force in map(int, forces):
        commands._gba_force_ends_080658d4(state, force)


def step_founds(state: Any, force: str, city: str) -> None:
    """The governor of the city becomes the ruler of a new force: ``0x0800A468``, ``0x080AC004``."""
    force, city = int(force), int(city)
    head, *others = chain(state, city)
    commands._gba_found_force_0800a468(state, force, head)
    for man in others:
        commands._gba_set_owner_08006f7c(state, man, force)
    commands._gba_transfer_city_080ac004(state, city, force)


def step_full(state: Any) -> None:
    """Every number 0..20 has a ruler: governors of the largest forces become rulers of their own."""
    for force in range(21):
        if ruler(state, force) != NONE:
            continue
        held = {one: cities(state, one) for one in rulers(state)}
        rich = max(held, key=lambda one: (len(held[one]), -one))
        city = next(city for city in reversed(held[rich]) if ruler(state, rich) not in chain(state, city) and chain(state, city))
        step_founds(state, str(force), str(city))


def step_unites(state: Any, force: str, *others: str) -> None:
    """The force holds every city but the seats of the rulers of ``others``; every other force is gone, and every city has a governor."""
    force, kept = int(force), [int(other) for other in others]
    seats = {city_of(state, ruler(state, other)) for other in kept}
    for city in range(43):
        if city not in seats and owner(state, city) != force:
            men = chain(state, city)
            for man in men:
                commands._gba_set_owner_08006f7c(state, man, force)
            commands._gba_transfer_city_080ac004(state, city, force)
    for other in [one for one in rulers(state) if one != force and one not in kept]:
        commands._gba_force_ends_080658d4(state, other)
    head = ruler(state, force)
    people = {city: [man for man in chain(state, city) if man != head] for city in range(43) if city not in seats}
    for city in people:
        while len(people[city]) < 2:
            full = max(people, key=lambda one: len(people[one]))
            if len(people[full]) < 2 + len(people[city]):
                break
            commands._gba_move_officer_08009d94(state, people[full][-1], city)
            people[city].append(people[full].pop())
    _flags(state, clear=0x140000)


def step_task(state: Any, word: str, kind: str, months: str, area: str = "") -> None:
    """``0x0801C87C``: 4 訓練, 5 製造, 6 諜報, 7 捜索; the last two in one of the eight areas (``0x08006EFC``)."""
    officer = who(state, word)
    commands._gba_timed_task_0801c87c(state, officer, int(kind), int(months))
    if area:
        commands._gba_set_search_area_08006efc(state, officer, int(area))


def step_paid(state: Any, *words: str) -> None:
    """Runtime-B +8 bit 0x0200: the searcher or the spy got money with him."""
    for word in words:
        commands._gba_set_unit_bits_08007af4(state, who(state, word), 0x0200)


def step_bits(state: Any, word: str, bits: str) -> None:
    """More bits of runtime-B +8: 0x0007 a wound, 0x0070 the months of a mole, a prisoner or a promise."""
    commands._gba_set_unit_bits_08007af4(state, who(state, word), int(bits, 0))


def step_promise(state: Any, word: str, force: str) -> None:
    """敵中作敵: the officer will change sides in a battle against this force, as ``0x080A396C`` writes it."""
    officer = who(state, word)
    commands._gba_set_unit_bits_08007af4(state, officer, 0x0100)
    commands._gba_b_put(state, officer, 1, int(force))


def step_makes(state: Any, city: str, choice: str, count: str) -> None:
    """What the city's workshop makes (+0x58 bits 8..10, +0x4A): 0 弩, 1 強弩, 2 連弩, 3 衝車, 4 発石車."""
    commands._gba_manufacture_write_choice_080aa828(state, int(city), int(choice))
    commands._gba_manufacture_write_count_080aa890(state, int(city), int(count))


def step_invests(state: Any, city: str, domain: str, gold: str, *words: str) -> None:
    """内政: 0 開発, 1 治水, 2 商業, 3 技術 with money (+0x32 + 2 * domain) and one or two officers (``0x080A9FDC``)."""
    commands._gba_set_city_field(state, int(city), 0x32 + 2 * int(domain), int(gold))
    for place, word in enumerate(words):
        commands._gba_set_policy_officer_080a9fdc(state, int(city), int(domain), place, who(state, word))


def step_pact(state: Any, one: str, two: str, months: str, formal: str = "0") -> None:
    commands._gba_set_alliance_08061f64(state, int(one), int(two), int(months), int(formal))


def step_relation(state: Any, one: str, two: str, number: str) -> None:
    commands._gba_store_relation_08060bfc(state, int(one), int(two), int(number))
    commands._gba_store_relation_08060bfc(state, int(two), int(one), int(number))


def step_foe(state: Any, one: str, two: str) -> None:
    """Whom a ruler wants to attack (+9): ``0x08010100``."""
    commands._gba_force_put(state, int(one), 0x09, int(two))


def step_joint(state: Any, one: str, two: str, months: str) -> None:
    """共同作戦 against a force (+0x23) for so many months (+4 & 7), counted down by ``0x08064D34``."""
    commands._gba_force_put(state, int(one), 0x23, int(two))
    commands._gba_force_put(state, int(one), 0x04, commands._gba_force_byte(state, int(one), 0x04) & ~7 | int(months))


def step_charge(state: Any, city: str, mode: str) -> None:
    """委任: ``0x080727C8``."""
    commands._gba_delegate_apply_080727c8(state, int(city), 1, int(mode))


def step_war(state: Any, src: str, dst: str) -> None:
    """A computer ruler attacks and fights for one month: ``0x08014EC8``, ``0x08019FE4``.  Players come back to their places behind it."""
    src, dst = int(src), int(dst)
    players = [force for force in range(21) if commands.gba_force_human_by_id_080615d0(state, force)]
    for player in players:
        step_player(state, str(player), "0")
    force = owner(state, src)
    state.gba_strategic_com_current_force_byte_0201069c = force
    state.gba_global_0201069e = ruler(state, force)
    commands._gba_store_current_city_020101b8(state, 0xFF)
    commands._gba_planner_0800ff0c(state)
    commands._gba_store_current_city_020101b8(state, src)
    state.gba_byte_0200e26c = dst
    if not commands._gba_launch_08014ec8(state, dst, src, 0):
        raise AssertionError(f"no army goes from {src} to {dst}")
    if state.runtime_flags_02013500 & 0x20000:
        commands._gba_com_battle_08019fe4(state)
    for player in players:
        step_player(state, str(player))


def step_rand(state: Any, seed: str) -> None:
    """The random word for the steps that draw."""
    state.gba_rng_seed_word_020111bc = int(seed)


def step_hides(state: Any, word: str, city: str) -> None:
    """Nobody has found the officer yet: ``0x08009BBC``."""
    officer = who(state, word)
    _no_office(state, officer, city_of(state, officer))
    commands._gba_leave_city_08009640(state, city_of(state, officer), officer)
    commands._gba_set_officer_city_08006dfc(state, officer, int(city))
    commands._gba_link_080092fc(state, commands._gba_hidden_place_080a8378(int(city)), officer)
    commands._gba_set_role_08007210(state, officer, 6)
    commands._gba_set_owner_08006f7c(state, officer, 0xFF)


def step_employs(state: Any, word: str, city: str, role: str) -> None:
    """The officer serves the lord of this city in this office: ``0x0800A0BC``."""
    officer = who(state, word)
    _no_office(state, officer, city_of(state, officer))
    free = commands._gba_role_080071e0(state, officer) == 5
    if lord_of(state, officer) != owner(state, int(city)) or free:
        commands._gba_change_master_0800a0bc(state, officer, owner(state, int(city)), int(city), int(free))
    step_moves(state, str(officer), city)
    step_office(state, str(officer), role)


def step_item(state: Any, item: str, word: str) -> None:
    commands._gba_item_transfer_0805faf8(state, int(item), who(state, word))


def step_hired(state: Any, tribe: str, employer: str, city: str) -> None:
    """A tribe will raid the city for its employer: ``0x080A0798``."""
    commands._gba_joint_apply_descriptor_080a0798(state, int(tribe), int(employer), int(city), 0)


def step_promised(state: Any, one: str, two: str, city: str, home: str = "255", kind: str = "255", amount: str = "0") -> None:
    """共同: two forces will attack this city together; ``home`` pays the price (+0x36, +0x26, +0x28)."""
    commands._gba_joint_apply_descriptor_080a0798(state, int(one), int(two), int(city), 1)
    commands._gba_force_put(state, int(one), 0x36, int(home))
    commands._gba_force_put(state, int(one), 0x26, int(kind))
    commands._gba_force_put(state, int(one), 0x28, int(amount), 2)


def step_resents(state: Any, tribe: str, force: str, number: str) -> None:
    """What the first force thinks of the second: ``0x08060BFC``."""
    commands._gba_store_relation_08060bfc(state, int(tribe), int(force), int(number))


def step_serves(state: Any, word: str, city: str) -> None:
    """An officer leaves his lord and enters the service of the city's owner: ``0x080093C8``, ``0x08009B28``, ``0x0800A2AC``."""
    officer = who(state, word)
    if lord_of(state, officer) != 0xFF:
        step_leave(state, str(officer))
    place = commands._gba_hidden_place_080a8378 if commands._gba_role_080071e0(state, officer) == 6 else commands._gba_free_place_080a82e8
    commands._gba_unlink_080093c8(state, place(city_of(state, officer)), officer)
    commands._gba_enter_free_list_08009b28(state, int(city), officer)
    commands._gba_serve_in_city_0800a2ac(state, officer, int(city), 1)


def step_born(state: Any, year: str) -> None:
    """The officers of ``0x0806A790`` appear, January by January, until this year."""
    kept = state.read(HEADER, 4)
    for one in range(int.from_bytes(kept[:2], "little") + 1, int(year) + 1):
        state.write(HEADER, one.to_bytes(2, "little") + b"\x01\x00")
        for part in (commands._gba_january_gate_0806a790, commands._gba_january_service_loyalty_0806a920, commands._gba_january_loyalty_0806a9d4):
            part(state)
    state.write(HEADER, kept)


def step_dies(state: Any, *words: str) -> None:
    """These officers are dead: ``0x0800A2F0``."""
    for officer in [who(state, word) for word in words]:
        commands._gba_remove_officer_0800a2f0(state, officer)


def step_progress(state: Any, bits: str) -> None:
    """``0x02013A82``: 1 Liu Bei may visit Zhuge Liang, 2 Diao Chan is in Dong Zhuo's house."""
    state.write(REALM + 0x582, int(bits).to_bytes(2, "little"))


def step_emperor(state: Any, force: str) -> None:
    """The ruler is the emperor or his hand: bit 0x40 of the force (+4), bit 28 of his word +0x0C."""
    commands._gba_force_flags_08060fc8(state, int(force), 0x0040)
    chief = ruler(state, int(force))
    commands._gba_add_skills_080079a4(state, chief, 0x10000000)


def step_xp(state: Any, word: str, number: str) -> None:
    """The experience of an officer, runtime-B +6; from 250 on he learns something (``0x0801EF64``)."""
    commands._gba_b_put(state, who(state, word), 6, int(number))


STEPS: dict[str, Callable[..., None]] = {name[5:]: step for name, step in list(globals().items()) if name.startswith("step_")}


def lay(case: Case) -> Any:
    """The state of a recipe."""
    state = new_game(*case.new)
    for line in filter(None, (part.strip() for part in case.steps.split(";"))):
        verb, *words = line.split()
        STEPS[verb](state, *words)
    state.gba_rng_seed_word_020111bc = case.seed
    state.gba_month_lines_08062ea0 = ()
    return state


# ---- what is compared -----------------------------------------------------------------------------------------------
def blocks(state: Any) -> dict[str, tuple[tuple[int, bytes], ...]]:
    """The parts of the ROM's memory that hold the realm, by address."""
    return {
        "city": ((CITY, state.read(CITY, 43 * 0x5C)),),
        "a": ((OFFICER_A, state.read(OFFICER_A, 400 * 0x14)),),
        "b": ((OFFICER_B, state.read(OFFICER_B, 400 * 0x1C)),),
        "force": ((FORCE, state.read(FORCE, 25 * 0x38)),),
        "realm": ((REALM, state.read(REALM, 0x580)), (REALM + 0x582, state.read(REALM + 0x582, 6))),  # the marks count 0x02013A80 with the rest
        "rest": tuple((address, state.read(address, size)) for address, size in (
            (HEADER, 0xA4), (0x02013468, 0x80), (0x02013A80, 2), (0x0200E278, 0x60), (0x02010BD8, 21 * 21), (0x020111BC, 4))),
    }


class Memory:
    """Reads by address in the parts of ``blocks``."""

    def __init__(self, parts: dict[str, tuple[tuple[int, bytes], ...]]) -> None:
        self.pieces = [piece for rows in parts.values() for piece in rows]

    def read(self, address: int, size: int) -> bytes:
        for start, raw in self.pieces:
            if start <= address and address + size <= start + len(raw):
                return raw[address - start:address - start + size]
        raise KeyError(f"0x{address:08X}")


FIELDS: dict[str, dict[str, tuple[int, int]]] = {
    "city": {"first": (0x00, 2), "owner": (0x18, 1), "governor": (0x02, 2), "free": (0x04, 2), "hidden": (0x06, 2), "captive": (0x08, 2), "adviser": (0x0C, 2), "chamberlain": (0x0E, 2),
             **{name: (at, 1 if at in SMALL else 2) for name, at in CITY_WORDS.items()},
             "sells": (0x2C, 1), "buys": (0x2D, 1), "bow_price": (0x2E, 1), "strong_price": (0x2F, 1), "horse_price": (0x30, 1),
             "rice_out": (0x4C, 2), "rice_in": (0x4E, 2), "horse_left": (0x50, 2), "bow_left": (0x52, 2), "strong_left": (0x54, 2),
             **{f"fund{domain}": (0x32 + 2 * domain, 2) for domain in range(4)}, **{f"work{domain}": (0x3A + 4 * domain, 4) for domain in range(4)},
             "makes": (0x59, 1), "count": (0x4A, 2)},
    "off": {"lord": (0x0A, 1), "city": (0x09, 1), "loyalty": (0x08, 1), "status": (0x10, 2), "next": (0x00, 2), "items": (0x04, 4)},
    "man": {"served": (0x00, 1), "home": (0x01, 1), "task": (0x03, 1), "months": (0x04, 1), "area": (0x05, 1), "word": (0x08, 2)},
    "force": {"ruler": (0x00, 2), "first": (0x02, 1), "flags": (0x04, 2), "foe": (0x09, 1), "joint": (0x23, 1), "at": (0x2A, 1), "gold": (0x2C, 2), "food": (0x2E, 2), "men": (0x30, 2)},
    "realm": {"flags": (0x00, 4), "progress": (0x582, 2), **{f"pact{one}_{two}": (0x36 + one * 0x15 + two, 1) for one in range(21) for two in range(21)}},
}
PLACES = {"city": (CITY, 0x5C, 0), "off": (OFFICER_A, 0x14, 1), "man": (OFFICER_B, 0x1C, 1), "force": (FORCE, 0x38, 0), "realm": (REALM, 1, 0)}


def field(memory: Any, name: str) -> int:
    """``city12.owner``, ``off30.status`` (runtime-A), ``man30.task`` (runtime-B), ``force3.ruler``, ``realm.flags``, ``year``, ``month``, ``forces``."""
    if name in ("year", "month", "forces"):
        at, size = {"year": (0, 2), "month": (2, 1), "forces": (4, 1)}[name]
        return int.from_bytes(memory.read(HEADER + at, size), "little")
    kind, number, part = re.fullmatch(r"(city|off|man|force|realm)(\d*)\.(\w+)", name).groups()
    start, size, first = PLACES[kind]
    at, width = FIELDS[kind][part]
    return int.from_bytes(memory.read(start + size * (int(number or first) - first) + at, width), "little")


def shown(case_shows: str, before: Any, after: Any) -> str:
    rows = []
    for name in case_shows.split():
        old, new = field(before, name), field(after, name)
        width = "%X" if name.partition(".")[2] in ("status", "flags", "word", "marks", "makes", "task", "months") or ".work" in name else "%d"
        rows.append(f"{name}={width % old}" + (f">{width % new}" if old != new else ""))
    return " ".join(rows)


def crc(parts: Iterable[tuple[int, bytes]]) -> int:
    out = 0
    for _start, raw in parts:
        out = zlib.crc32(raw, out)
    return out


def whole(parts: dict[str, tuple[tuple[int, bytes], ...]]) -> int:
    return crc(piece for rows in parts.values() for piece in rows)


def bounds(draws: Iterable[int], start: int = 0) -> int:
    return zlib.crc32(b"".join((count & NONE).to_bytes(2, "little") for count in draws), start)


def plain(text: Any) -> str:
    return re.sub(r"[\s\u3000\x00-\x1f]", "", re.sub("\x1b.\\d?", "", str(text)))


# ---- the main loop with recorded answers ----------------------------------------------------------------------------
ANSWERS = {
    "choice_080c6478": "gba_menu_choice_080c609c",
    "submenu_080c6478": "gba_submenu_choice_080c609c",
    "city_080190dc": "gba_map_city_choice_080190dc",
    "diplomacy_condition_accept_080b00d8": "gba_diplomacy_condition_confirm_080b00d8",
    "diplomacy_offer_080b0138": "gba_diplomacy_offer_confirm_080b0138",
    "diplomacy_propose_080b00d8": "gba_diplomacy_propose_confirm_080b00d8",
    "diplomacy_quit_080a128c": "gba_diplomacy_quit_confirm_080a128c",
    "diplomacy_condition_menu_080c6478": "gba_diplomacy_condition_choice_080c6478",
    "diplomacy_condition_amount_080b1064": "gba_diplomacy_condition_amount_080b1064",
    "diplomacy_condition_item_0801c5a4": "gba_diplomacy_condition_item_0801c5a4",
    "info_dossier_080010cc": "gba_info_dossier_choice_080010cc",
    "info_cityinfo_080010cc": "gba_info_cityinfo_choice_080010cc",
    "info_war_0807f5f0": "gba_info_cityinfo_choice_080010cc",
    "month_choice_080b00d8": "gba_month_choice_080b00d8",
    **{branch: row[4] for branch, row in game_loop._COMMAND_LISTS_08019658.items()},
    **{branch: row[2] for branch, row in game_loop._COMMAND_MENUS_08019658.items()},
    **{branch: row[2] for branch, row in game_loop._COMMAND_MARKS_080AF768.items()},
    **{branch: row[1] for branch, row in game_loop._COMMAND_CONFIRMS_080B00D8.items()},
    **{branch: row[3] for branch, row in game_loop._COMMAND_AMOUNTS_080B1064.items()},
}
BY_FIELD = {branch for branch in ANSWERS if branch.startswith("diplomacy_condition") or branch in (
    "diplomacy_offer_080b0138", "diplomacy_propose_080b00d8", "diplomacy_quit_080a128c")}  # the talk reads these answers from the state
MARKS = {"_gba_open_actor_0801a11c": "t", "_gba_post_turn_0807f508": "o", "_gba_special_window_0806357c": "m"}
KNOWN: set[str] = set()  # the texts that were shown in every language


class Over(Exception):
    """The months of the case are played."""


class Loop:
    """The main loop of the runtime for some months; every draw, question and sentence is kept."""

    def __init__(self, state: Any, months: int, answer: Callable[[dict[str, Any]], Any], console: bool = True) -> None:
        """Without a console every question leaves the main loop, which goes on from there with the answer."""
        self.state, self.months, self.answer, self.asks_here = state, months, answer, console
        self.count, self.bounds, self.marks, self.text, self.asked, self.parts, self.speakers = 0, 0, [], [], [], {}, []
        self.unshown: list[str] = []  # what the command line cannot show in another language
        self.menu = True  # the question is a stop of the main loop, none in the middle of a turn

    def draw(self, count: int) -> None:
        count = count & NONE
        if count:
            self.count += 1
            self.bounds = bounds((count,), self.bounds)

    def hear(self, detail: dict[str, Any]) -> None:
        self.text += [str(line) for line in (*(detail.get("cli_lines_08062ea0") or ()), *commands._gba_take_month_lines(self.state))]
        for key in ("cli_0809d490", "cli_lines_080b1540"):
            self.text += [str(line) for line in detail.get(key) or ()]
        for key in ("cli_080b1540",):
            if detail.get(key):
                self.text.append(str(detail[key]))
        if detail.get("branch") == "recruit_mode_080c6478":  # 0x0809A752 shows the question as a sentence before the menu
            self.text.append(str(detail["cli_080c6478"]))

    def mark(self, letter: str) -> None:
        self.parts = blocks(self.state)
        self.marks.append((letter, self.count, self.bounds, whole(self.parts)))
        self.reached(letter)
        if letter == "m":
            self.months -= 1
            if self.months == 0:
                raise Over

    def reached(self, letter: str) -> None:
        """A place for the bench."""

    def ask(self, detail: dict[str, Any]) -> Any:
        self.unshown += panels.unshown(self.state, detail, self.menu, KNOWN)
        self.hear(detail)
        given = self.answer(detail)
        self.asked.append((detail["stop_addr"], given))
        return given

    def console(self, detail: dict[str, Any]) -> Any:
        self.menu = False
        given = self.ask(detail)
        self.menu = True
        if str(detail["branch"]) not in BY_FIELD:
            return given
        setattr(self.state, ANSWERS[str(detail["branch"])], given)
        return 1

    def run(self, first: str) -> None:
        begin = {"month": commands._gba_loop_head_0807f4ac, "turns": commands._gba_after_fill_0807f4d8}[first]
        plain_rand, plain_advance = type(rng).rand, commands._gba_rng_advance_08071500
        kept = {name: getattr(commands, name) for name in MARKS}
        started = first == "turns"

        def rand(generator: Any, count: int) -> int:
            self.draw(count)
            return plain_rand(generator, count)

        def advance(state: Any, count: int) -> Any:
            self.draw(count)
            return plain_advance(state, count)

        def marked(name: str, letter: str) -> Callable[..., Any]:
            def wrapped(state: Any, *args: Any, **more: Any) -> Any:
                nonlocal started
                if letter != "m" or started:
                    self.mark(letter)
                started = True
                return kept[name](state, *args, **more)
            return wrapped

        plain_scene, plain_lines = month_events._play, commands._gba_keep_lines

        def scene(state: Any, *args: Any) -> None:
            def lines(state: Any, words: tuple[str, ...]) -> Any:
                self.speakers += [plain(line.partition("：")[0]) for line in words if "：" in line]  # the narrator has no name
                return plain_lines(state, words)

            commands._gba_keep_lines = lines
            try:
                plain_scene(state, *args)
            finally:
                commands._gba_keep_lines = plain_lines

        type(rng).rand, commands._gba_rng_advance_08071500, month_events._play = rand, advance, scene
        for name, letter in MARKS.items():
            setattr(commands, name, marked(name, letter))
        try:
            with commands.gba_player_console(self.console if self.asks_here else None):
                detail = begin(self.state)
                if first == "month":
                    detail = commands._gba_loop_goes_on_0807f4d8(self.state, detail)
                while True:
                    if str(detail.get("branch")) == "redraw_0807f47e":  # the last picture: the game is over
                        self.hear(detail)
                        self.mark("e")
                        break
                    setattr(self.state, ANSWERS[str(detail["branch"])], self.ask(detail))
                    detail = commands.gba_player_command_menu_resume(self.state)
        except Over:
            self.hear({})
        finally:
            type(rng).rand, commands._gba_rng_advance_08071500, month_events._play = plain_rand, plain_advance, plain_scene
            for name, function in kept.items():
                setattr(commands, name, function)

    # ---- the rows of ROM_RUNS
    def told(self) -> str:
        return "".join(plain(line) for line in self.text)


# ``question_words.csv``: the questions of a run whose words or limits the ROM showed, in its order: address, length and CRC-32 (UTF-16)
# of the words without blanks and, for an amount, its lowest and highest number; the same question again at once stands once.  ``lists``
# is ``lists_text`` of all lists of officers and cities that the ROM showed in the run.
QUESTIONS: dict[str, tuple[tuple[str, ...], str]] = {
    row["run"]: (tuple(row["questions"].split()), row["lists"]) for row in csv.DictReader((ROOT / "question_words.csv").open(encoding="utf-8", newline=""))
}


def offered(state: Any, detail: dict[str, Any]) -> tuple[int, ...] | None:
    """What the player may choose from: the call of the open officer list and its officers as they stand on the screen, or the cities."""
    listed = state.gba_officer_list_080af594
    if listed is not None and listed["open"]:
        return (listed["call"], *(listed["officers"][row] for row in listed["order"]))
    if str(detail["branch"]).endswith("_city_0801bbbc"):
        return (0x0801BBBC, *(row["city"] for row in detail["picker_rows_0801bbbc"]))
    return None


def lists_text(lists: Iterable[tuple[int, ...]]) -> str:
    """The number of these lists and the CRC-32 of their numbers."""
    rows = [struct.pack(f"<{len(one) + 1}I", len(one), *one) for one in lists]
    return f"{len(rows)}:{zlib.crc32(b"".join(rows)):08X}"


def holds(shown: str, length: int, wanted: int) -> bool:
    """These words, known by their length and CRC-32, stand in ``shown``."""
    data, size = shown.encode("utf-16-le"), 2 * length
    return any(zlib.crc32(data[at:at + size]) == wanted for at in range(0, len(data) - size + 1, 2))


def limits(detail: dict[str, Any]) -> tuple[int, int] | None:
    """The lowest and the highest number the player may give, where he is asked for one."""
    if detail["branch"] == "diplomacy_condition_amount_080b1064":
        return 1, max(1, detail["max_080b1064"])
    if "high_080b1064" in detail:
        return detail["low_080b1064"], detail["high_080b1064"]
    amount = game_loop._COMMAND_AMOUNTS_080B1064.get(str(detail["branch"]))
    if amount is None:
        return None
    _prompt, low, high, _attr = amount
    return low, max(low, detail[high] if isinstance(high, str) else high)


def answer_value(word: str) -> Any:
    """A number, or the marks of a list; a list without a mark is the empty word."""
    return tuple(int(one) for one in word.split(",") if one) if "," in word or not word else int(word)


def pack(rows: Iterable[str]) -> str:
    """Equal words that follow each other are written once, with their number."""
    out: list[list[Any]] = []
    for row in rows:
        if out and out[-1][0] == row:
            out[-1][1] += 1
        else:
            out.append([row, 1])
    return " ".join(row if times == 1 else f"{row}*{times}" for row, times in out)


def unpack(text: str) -> list[str]:
    out = []
    for word in text.split():
        row, _, times = word.partition("*")
        out += [row] * int(times or 1)
    return out


def marks_text(marks: Iterable[tuple[str, int, int, int]]) -> str:
    return " ".join("%s:%d:%08X:%08X" % mark for mark in marks)


def parts_text(parts: dict[str, tuple[tuple[int, bytes], ...]]) -> str:
    return " ".join(f"{name}={crc(rows):08X}" for name, rows in parts.items())


# ---- the cases ------------------------------------------------------------------------------------------------------
CASES: dict[str, Case] = {
    "lonely ruler dies, computer": Case(
        (3, (1,), 0, 1),
        "settled; month 209 1; only 9 0 0; frail r9",
        2575126328, "month", 1,
        "force9.ruler force9.first city30.owner city30.governor off200.status off200.lord forces",
    ),
    "lonely ruler dies, one of two players": Case(
        (3, (1, 9), 0, 1),
        "settled; month 209 4; only 9 0 0; frail r9",
        4052308882, "month", 1,
        "force9.ruler force9.first city30.owner off200.status forces realm.flags",
    ),
    "lonely ruler dies, the last player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 7; only 9 0 0; frail r9",
        2914319132, "month", 1,
        "force9.ruler force9.first city30.owner off200.status forces realm.flags",
    ),
    "lonely ruler dies in a city with a free man": Case(
        (3, (1,), 0, 1),
        "settled; month 209 10; only 3; frail r3",
        600634524, "month", 1,
        "force3.ruler city28.owner city28.governor city28.free forces",
    ),
    "lonely ruler with prisoners dies": Case(
        (3, (1,), 0, 1),
        "settled; month 209 10; only 9 0 0; captive c28.1 30; captive c40.4 30; frail r9",
        671176362, "month", 1,
        "force9.ruler city30.owner city30.captive city30.free forces",
    ),
    "ruler dies, a computer heir follows": Case(
        (3, (1,), 0, 1),
        "settled; month 209 4; frail r3",
        4009198729, "month", 1,
        "force3.ruler off29.status city28.governor city28.owner forces",
    ),
    "ruler dies, the player picks the heir": Case(
        (3, (3,), 0, 1),
        "settled; month 209 4; frail r3",
        1934145535, "month", 1,
        "force3.ruler off29.status city28.governor city28.owner forces",
    ),
    "ruler of many cities dies, a computer heir follows": Case(
        (4, (0,), 0, 1),
        "settled; month 222 4; frail r1",
        675934131, "month", 1,
        "force1.ruler force1.first off166.status city40.governor forces",
    ),
    "ruler of many cities dies, the player picks the heir": Case(
        (4, (1,), 0, 1),
        "settled; month 222 1; frail r1",
        2183598192, "month", 1,
        "force1.ruler force1.first off166.status city40.governor forces",
    ),
    "ruler dies, men without any loyalty stay with the heir, player": Case(
        (3, (4,), 0, 1),
        "settled; month 224 4; frail r4; loyalty force4 0",
        1929850896, "month", 1,
        "force4.ruler force4.first off55.lord off55.loyalty off147.lord off147.loyalty off41.lord off41.loyalty",
    ),
    "two rulers die in the same month": Case(
        (3, (3, 9), 0, 1),
        "settled; month 209 7; frail r3 r9",
        3012269967, "month", 1,
        "force3.ruler force9.ruler forces",
    ),
    "emperor dies, his heir is emperor": Case(
        (4, (1,), 0, 1),
        "settled; month 222 7; frail r1; loyalty c40.3 40",
        3497720596, "month", 1,
        "force1.ruler off166.status city40.free forces",
    ),
    "ruler dies and the heir sits in another city": Case(
        (3, (1,), 0, 1),
        "settled; month 209 4; goes 26 3; moves c28.1 26; moves c28.1 26; frail r3",
        2226489477, "month", 1,
        "force3.ruler force3.first city28.owner city28.governor city26.governor forces",
    ),
    "ruler dies and a mole follows him": Case(
        (3, (1,), 0, 1),
        "settled; month 209 4; mole c25.4 28; mole c25.3 28; frail r3",
        4232418270, "month", 1,
        "force3.ruler city28.governor city28.free forces",
    ),
    "task bows, the city falls before it is finished, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 3; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=40 drill=40 spirit=40 dev=50 flood=40 trade=50 tech=90 love=80 people=2000; makes 30 0 400; task 45 5 1",
        4110450214, "month", 1,
        "man45.task man45.months off45.lord off45.status city30.owner city30.men city30.makes city30.count city30.bows",
    ),
    "wandering ruler dies, a companion follows, computer": Case(
        (3, (1,), 0, 1),
        "settled; month 209 4; roves 3; frail r3",
        2310384758, "month", 1,
        "force3.ruler force3.at off29.status forces",
    ),
    "wandering ruler dies, a companion follows, player": Case(
        (3, (3,), 0, 1),
        "settled; month 209 4; roves 3; frail r3",
        3524178590, "month", 1,
        "force3.ruler force3.at off29.status forces",
    ),
    "wandering ruler dies alone, the last player": Case(
        (3, (3,), 0, 1),
        "settled; month 209 1; only 3 0 0; roves 3; frail r3",
        1514551216, "month", 1,
        "force3.ruler force3.at off29.status forces realm.flags",
    ),
    "wandering ruler raises his flag again, computer": Case(
        (3, (1,), 0, 1),
        "settled; month 209 2; roves 9; goes 24 255; purse 9 24 gold=900 food=9000 men=300 drill=60 spirit=60",
        3272984214, "month", 1,
        "force9.at force9.first force9.men city24.owner city24.governor city24.men off200.status",
    ),
    "wandering ruler raises his flag again, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; roves 9; goes 24 255; purse 9 24 gold=900 food=9000 men=300 drill=60 spirit=60",
        2164528814, "month", 1,
        "force9.at force9.first force9.men city24.owner city24.governor city24.men off200.status",
    ),
    "wandering ruler goes on, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; roves 9; goes 26 255; purse 9 30 gold=10 food=10 men=5",
        988806434, "month", 1,
        "force9.at force9.gold force9.food force9.men off200.city",
    ),
    "wandering ruler wins a man, computer": Case(
        (3, (1,), 0, 1),
        "settled; month 209 2; leave 196 45; roves 9; purse 9 30 gold=100 food=100 men=10",
        89713293, "month", 1,
        "force9.at force9.men off200.next off196.lord off196.status off45.lord off45.status",
    ),
    "wandering ruler wins a man, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; leave 196 45; roves 9; purse 9 30 gold=100 food=100 men=10",
        3428634729, "month", 1,
        "force9.at force9.men off200.next off196.lord off196.status off45.lord off45.status",
    ),
    "wandering ruler asks a player for help": Case(
        (3, (1,), 0, 1),
        "settled; month 209 2; roves 9; purse 9 25 gold=100 food=100 men=60; store 25 gold=5000 food=20000; relation 1 9 90",
        1550156485, "month", 1,
        "force9.at force9.gold force9.food city25.gold city25.food",
    ),
    "wandering player asks for help": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; roves 9; purse 9 25 gold=100 food=100 men=60; store 25 gold=5000 food=20000; relation 1 9 90",
        1664640829, "month", 1,
        "force9.at force9.gold force9.food city25.gold city25.food",
    ),
    "three wandering rulers": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; roves 9; roves 8; roves 3; purse 9 30 gold=500 food=2000 men=80 drill=40 spirit=40; purse 8 30 gold=300 food=900 men=40; purse 3 30 gold=100 "
        "food=100 men=0",
        755152422, "month", 2,
        "force9.at force8.at force3.at force9.gold force8.gold force3.gold",
    ),
    "governor makes himself independent, his men were won over and his lord has allies, player": Case(
        (3, (4,), 0, 1),
        "settled; month 209 1; plots c39.0 c39.1 c39.2 c39.3; pact 4 3 12; pact 4 0 12 1",
        3125729606, "month", 1,
        "city39.owner city39.governor off36.lord off36.loyalty off42.lord off42.loyalty force10.ruler force10.first forces",
    ),
    "governor makes himself independent, player": Case(
        (3, (4,), 0, 1),
        "settled; month 209 4; plots c39.0",
        3062967172, "month", 1,
        "city39.owner city39.governor force10.ruler force10.first forces",
    ),
    "officer rebels and wins, computer": Case(
        (3, (1,), 0, 1),
        "settled; month 209 1; plots c41.1 c41.2 c41.3; loyalty c41.0 90",
        2382598185, "month", 1,
        "city41.owner city41.governor city41.men city41.love forces",
    ),
    "officer rebels and wins, player": Case(
        (3, (4,), 0, 1),
        "settled; month 209 7; plots c41.1 c41.2 c41.3; loyalty c41.0 90",
        997837937, "month", 1,
        "city41.owner city41.governor city41.men city41.love forces",
    ),
    "an officer rebels in a city that the player has put in charge": Case(
        (3, (4,), 0, 1),
        "settled; month 209 7; plots c41.1 c41.2 c41.3; loyalty c41.0 90; charge 41 0",
        3433488484, "month", 1,
        "city41.owner city41.governor city41.marks city41.love forces",
    ),
    "the governor of a city in charge makes himself independent, player": Case(
        (3, (4,), 0, 1),
        "settled; month 209 4; plots c39.0; charge 39 0",
        1679894202, "month", 1,
        "city39.owner city39.governor city39.marks force10.ruler force10.first forces",
    ),
    "officer rebels and loses, computer": Case(
        (3, (1,), 0, 1),
        "settled; month 209 10; loyalty force4 90; plots 163",
        3087350966, "month", 1,
        "city41.owner city41.governor city41.men city41.love off163.lord off163.city forces",
    ),
    "officer rebels and loses, player": Case(
        (3, (4,), 0, 1),
        "settled; month 209 4; loyalty force4 90; plots 163",
        1851217312, "month", 1,
        "city41.owner city41.governor city41.men city41.love off163.lord off163.city forces",
    ),
    "no number is free for a rebel": Case(
        (0, (2,), 0, 1),
        "settled; month 190 4; goes 24 3; moves c10.1 24; goes 41 11; moves c40.1 41; goes 13 14; moves c15.1 13; full; faithful; plots c42.0 c11.1; loyalty c42.0 0",
        2837271164, "month", 1,
        "city42.owner city11.owner force18.ruler force19.ruler force20.ruler forces",
    ),
    "a number is free for a rebel": Case(
        (0, (2,), 0, 1),
        "settled; month 190 4; goes 24 3; moves c10.1 24; goes 41 11; moves c40.1 41; goes 13 14; moves c15.1 13; full; ends 20; faithful; plots c42.0 c11.1; loyalty c42.0 0",
        1183654389, "month", 1,
        "city42.owner city11.owner force20.ruler forces",
    ),
    "the last city falls, computer against computer": Case(
        (3, (4,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=90 gold=500 food=9000 drill=50 spirit=50",
        714739843, "month", 1,
        "city30.owner city30.captive city30.marks force9.ruler force9.first force9.at off200.lord off200.status off200.city realm.flags",
    ),
    "the last city falls, computer against player": Case(
        (3, (9, 4), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=60 gold=500 food=9000 drill=50 spirit=50",
        2332828002, "month", 1,
        "city30.owner city30.captive city30.marks force9.ruler force9.first force9.at off200.lord off200.status off200.city realm.flags",
    ),
    "the last city falls to a player's officers": Case(
        (3, (1,), 0, 1),
        "settled; month 209 4; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=60 gold=500 food=9000 drill=80 spirit=80",
        2910975479, "month", 1,
        "city30.owner city30.captive city30.marks force9.ruler force9.first force9.at off200.lord off200.status off200.city realm.flags",
    ),
    "the last city falls and the ruler is dead": Case(
        (3, (4,), 0, 1),
        "settled; month 209 6; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=40 gold=500 food=9000 drill=30 spirit=30",
        1723082371, "month", 1,
        "city30.owner city30.captive city30.marks force9.ruler force9.first force9.at off200.lord off200.status off200.city realm.flags",
    ),
    "the last city of the last player falls and he wanders": Case(
        (3, (9,), 0, 1),
        "settled; month 209 3; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=20 gold=500 food=9000 drill=80 spirit=80",
        1001674827, "month", 1,
        "city30.owner city30.captive city30.marks force9.ruler force9.first force9.at off200.lord off200.status off200.city realm.flags",
    ),
    "the last city of the last player falls and the game is over": Case(
        (3, (9,), 0, 1),
        "settled; month 209 5; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=20 gold=500 food=9000 drill=50 spirit=50",
        1990110226, "month", 1,
        "city30.owner city30.captive city30.marks force9.ruler force9.first force9.at off200.lord off200.status off200.city realm.flags",
    ),
    "the attack on the last city fails": Case(
        (3, (4,), 0, 1),
        "settled; month 209 9; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=900 gold=500 food=9000 drill=90 spirit=90",
        2346702046, "month", 1,
        "city30.owner city30.captive city30.marks force9.ruler force9.first force9.at off200.lord off200.status off200.city realm.flags city30.men",
    ),
    "a ruler dies after his war, computer": Case(
        (3, (4,), 0, 1),
        "settled; month 216 3; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=60 gold=500 food=9000 drill=80 spirit=80; frail 202",
        2324331521, "month", 2,
        "force1.ruler force1.first force9.ruler city28.governor city25.governor city30.owner city30.marks off202.status off202.lord off202.city",
    ),
    "a ruler does not die while his army fights, player": Case(
        (3, (1,), 0, 1),
        "settled; month 216 3; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=60 gold=500 food=9000 drill=80 spirit=80; frail 202",
        3496432599, "month", 2,
        "force1.ruler force1.first force9.ruler city28.governor city25.governor city30.owner city30.marks off202.status off202.lord off202.city",
    ),
    "the last city falls, the ruler is let go and dies on the road, the game is over": Case(
        (3, (9,), 0, 1),
        "settled; month 209 3; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=60 gold=500 food=9000 drill=50 spirit=50; frail 200",
        372664199, "month", 2,
        "city30.owner city30.captive city30.marks force9.ruler force9.first force9.at off200.lord off200.status off200.city realm.flags",
    ),
    "the last two rulers die in the same month, nobody plays": Case(
        (3, (4,), 0, 1),
        "settled; month 217 7; unites 1 9; faithful; only 9 0 0; only 1 0 0; frail r1 r9; player 4 0",
        3303660387, "month", 1,
        "force9.ruler force1.ruler city30.owner forces realm.flags",
    ),
    "a joint attack against a ruler who dies alone": Case(
        (3, (1,), 0, 1),
        "settled; month 209 1; only 9 0 0; frail r9; joint 7 9 5; joint 8 9 3; joint 4 6 1",
        3980288279, "month", 1,
        "force9.ruler force7.joint force8.joint force4.joint forces",
    ),
    "the country is united by a computer, the player loses": Case(
        (3, (9,), 0, 1),
        "settled; month 210 2; unites 1 9; faithful; store all men=100 gold=500 food=3000; store force1 men=900 food=9000 gold=2000 drill=90 spirit=90; store 30 men=90 gold=500 "
        "food=9000 drill=50 spirit=50; relation 1 9 0; foe 1 9",
        2596919041, "month", 1,
        "city30.owner city30.marks force9.ruler force1.ruler force9.at realm.flags",
    ),
    "the country is united by a player's officers": Case(
        (3, (1,), 0, 1),
        "settled; month 210 3; unites 1 9; faithful; store all men=100 gold=500 food=3000; store force1 men=900 food=9000 gold=2000 drill=90 spirit=90; store 30 men=90 gold=500 "
        "food=9000 drill=30 spirit=30; relation 1 9 0; foe 1 9",
        75618511, "month", 1,
        "city30.owner city30.marks force9.ruler force1.ruler force9.at realm.flags",
    ),
    "the last other ruler dies, his empty city is taken and the country is united": Case(
        (3, (4,), 0, 1),
        "settled; month 210 7; unites 1 9; faithful; only 9 0 0; frail 200; player 4 0",
        354235893, "month", 3,
        "force9.ruler force1.ruler city30.owner forces realm.flags",
    ),
    "the last other ruler dies and his empty city keeps the country from being united": Case(
        (3, (1,), 0, 1),
        "settled; month 210 7; unites 1 9; faithful; only 9 0 0; frail 200",
        2510492372, "month", 1,
        "force9.ruler force1.ruler city30.owner forces realm.flags",
    ),
    "task drill ends, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 152 4 1",
        345373339, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner city41.drill city41.spirit",
    ),
    "task bows ends, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; makes 41 0 400; task 152 5 "
        "1",
        2810361207, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner city41.makes city41.count city41.bows",
    ),
    "task strong ends, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; makes 41 1 200; task 152 5 "
        "1",
        536421965, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner city41.makes city41.count city41.strong",
    ),
    "a handful of bows ends before its months, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 5; store 41 gold=9000 food=20000 men=300 drill=20 spirit=20 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; makes 41 0 17; task 152 5 "
        "3",
        1690309369, "month", 1,
        "man152.task man152.months man163.task off152.status city41.bows city41.makes city41.count",
    ),
    "task rams ends, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; makes 41 3 1; task 152 5 1",
        2278245859, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner city41.makes city41.count city41.rams",
    ),
    "task stones ends, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; makes 41 4 1; task 152 5 1",
        670568206, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner city41.makes city41.count city41.stones",
    ),
    "task spies ends, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 152 6 1 2; paid 152",
        1897742296, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner man152.area",
    ),
    "task search ends, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 152 7 1 5; paid 152",
        1760874820, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner man152.area city41.free",
    ),
    "investment dev in a poor city, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=20 spirit=20 dev=4 flood=4 trade=4 tech=4 love=80 people=2000; invests 41 0 900 152 163",
        3800144741, "month", 1,
        "city41.dev city41.fund0 city41.work0 man152.task",
    ),
    "investment flood in a poor city, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=20 spirit=20 dev=4 flood=4 trade=4 tech=4 love=80 people=2000; invests 41 1 900 152 163",
        575519777, "month", 1,
        "city41.flood city41.fund1 city41.work1 man152.task",
    ),
    "investment trade in a poor city, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=20 spirit=20 dev=4 flood=4 trade=4 tech=4 love=80 people=2000; invests 41 2 900 152 163",
        1102953994, "month", 1,
        "city41.trade city41.fund2 city41.work2 man152.task",
    ),
    "investment tech in a poor city, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=20 spirit=20 dev=4 flood=4 trade=4 tech=4 love=80 people=2000; invests 41 3 900 152 163",
        3135252160, "month", 1,
        "city41.tech city41.fund3 city41.work3 man152.task",
    ),
    "task trade goes on, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 5; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; invests 41 2 800 152 163",
        1726577754, "month", 2,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner city41.trade city41.fund2 city41.work2",
    ),
    "task drill, the man dies, player": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 4; store 28 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 54 4 4; frail 54",
        2313617010, "month", 1,
        "man54.task man54.months off54.status off54.city off54.lord city28.owner city28.drill city28.spirit",
    ),
    "a small garrison is drilled for four months, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 8; store 41 gold=9000 food=20000 men=30 drill=20 spirit=20 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 152 4 4; task 163 4 4",
        3702359390, "month", 1,
        "man152.task man152.months man163.task off152.status city41.drill city41.spirit",
    ),
    "task bows, the ruler dies, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 4; store 28 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; makes 28 0 400; task 54 5 "
        "4; frail 29",
        1880054131, "month", 1,
        "man54.task man54.months off54.status off54.city off54.lord city28.owner force3.ruler city28.governor city28.makes city28.count city28.bows",
    ),
    "task spies, the ruler dies, player": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 4; store 28 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 54 6 4 2; paid 54; "
        "frail 29",
        2607217913, "month", 1,
        "man54.task man54.months off54.status off54.city off54.lord city28.owner force3.ruler city28.governor man54.area",
    ),
    "task rams, the city falls, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=30 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; makes 30 3 1; task 45 5 4",
        1434011833, "month", 1,
        "man45.task man45.months off45.status off45.city off45.lord city30.owner city30.makes city30.count city30.rams",
    ),
    "task search, the city falls, computer": Case(
        (3, (4,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=30 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 45 7 4 5; paid 45",
        2775377861, "month", 1,
        "man45.task man45.months off45.status off45.city off45.lord city30.owner man45.area city30.free",
    ),
    "task spies, the governor makes himself independent, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 7; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 152 6 4 2; paid 152; "
        "plots 46",
        2254154663, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner man152.area",
    ),
    "task dev, the governor makes himself independent, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 7; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; invests 41 0 800 152 163; "
        "plots 46",
        3185597103, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner city41.dev city41.fund0 city41.work0",
    ),
    "task search, an officer rebels, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 10; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 152 7 4 5; paid 152; "
        "plots 163 172; loyalty 152 40",
        3763446094, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner man152.area city41.free",
    ),
    "task tech, an officer rebels, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 10; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; invests 41 3 800 152 163; "
        "plots 163 172; loyalty 152 40",
        1698168018, "month", 1,
        "man152.task man152.months off152.status off152.city off152.lord city41.owner city41.tech city41.fund3 city41.work3",
    ),
    "task dev, the man leaves for want of pay, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 1; store 28 gold=0 food=20000 men=900 drill=40 spirit=40 dev=90 flood=40 trade=0 tech=150 love=80 people=30; invests 28 0 800 54 38; loyalty "
        "54 0; loyalty 38 0",
        4223632564, "month", 1,
        "man54.task man54.months off54.status off54.city off54.lord city28.owner city28.dev city28.fund0 city28.work0",
    ),
    "task drill, the man leaves for want of pay, player": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 1; store 28 gold=0 food=20000 men=900 drill=40 spirit=40 dev=90 flood=40 trade=0 tech=150 love=80 people=30; task 54 4 4; loyalty 54 0; "
        "loyalty 38 0",
        2036442267, "month", 1,
        "man54.task man54.months off54.status off54.city off54.lord city28.owner city28.drill city28.spirit",
    ),
    "task tech is finished in the month of a siege that fails, computer": Case(
        (3, (4,), 0, 1),
        "settled; month 209 3; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=2500 drill=100 spirit=100 dev=50 flood=40 trade=50 tech=90 love=80 people=2000; invests 30 3 200 45 196",
        4160803921, "month", 1,
        "man45.task man45.months off45.lord off45.status city30.owner city30.men city30.tech city30.fund3 city30.work3",
    ),
    "task bows is finished in the month of a siege that fails, computer": Case(
        (3, (4,), 0, 1),
        "settled; month 209 3; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=2500 drill=100 spirit=100 dev=50 flood=40 trade=50 tech=90 love=80 people=2000; makes 30 0 400; task 45 5 1",
        2687956853, "month", 1,
        "man45.task man45.months off45.lord off45.status city30.owner city30.men city30.makes city30.count city30.bows",
    ),
    "task drill, the man is won over": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 6; store 28 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; task 54 4 4; store 25 "
        "gold=9000; loyalty 54 0; loyalty 38 90",
        1361261274, "month", 1,
        "man54.task man54.months off54.status off54.city off54.lord city28.owner city25.gold city28.drill city28.spirit",
    ),
    "investment dev, the money runs out, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; invests 41 0 30 152 163",
        1719599934, "month", 1,
        "city41.dev city41.fund0 city41.work0 man152.task",
    ),
    "investment tech, the money runs out, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 2; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; invests 41 3 30 152 163",
        1329041649, "month", 1,
        "city41.tech city41.fund3 city41.work3 man152.task",
    ),
    "investment tech, one man and enough money, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 5; store 41 gold=9000 food=20000 men=300 drill=40 spirit=40 dev=90 flood=40 trade=90 tech=150 love=80 people=2000; invests 41 3 9000 152",
        747817390, "month", 2,
        "city41.tech city41.fund3 city41.work3 man152.task",
    ),
    "task bows is broken off by a siege that fails, computer": Case(
        (3, (4,), 0, 1),
        "settled; month 209 3; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=2500 drill=100 spirit=100 dev=50 flood=40 trade=50 tech=90 love=80 people=2000; makes 30 0 400; task 45 5 1",
        1759886218, "month", 1,
        "man45.task man45.months off45.lord off45.status city30.owner city30.men city30.makes city30.count city30.bows",
    ),
    "a player orders drill": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store force4 gold=9000 food=30000 men=400 tech=150 drill=30 spirit=30",
        3591236503, "month", 2,
        "city39.gold city40.gold city41.gold city42.gold city41.men city41.drill man152.task man152.months",
    ),
    "a player orders workshop": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store force4 gold=9000 food=30000 men=400 tech=150 drill=30 spirit=30",
        2176905454, "month", 2,
        "city39.gold city40.gold city41.gold city42.gold city41.men city41.drill man152.task man152.months",
    ),
    "a player orders spies": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store force4 gold=9000 food=30000 men=400 tech=150 drill=30 spirit=30",
        1456907555, "month", 2,
        "city39.gold city40.gold city41.gold city42.gold city41.men city41.drill man152.task man152.months",
    ),
    "a player orders search": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store force4 gold=9000 food=30000 men=400 tech=150 drill=30 spirit=30",
        954406054, "month", 2,
        "city39.gold city40.gold city41.gold city42.gold city41.men city41.drill man152.task man152.months",
    ),
    "a player orders transport": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store force4 gold=9000 food=30000 men=400 tech=150 drill=30 spirit=30",
        3246683152, "month", 2,
        "city39.gold city40.gold city41.gold city42.gold city41.men city41.drill man152.task man152.months",
    ),
    "merchants come in spring": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 3; store 28 marks=0 trade=60",
        1646195582, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left",
    ),
    "merchants come in autumn": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 8; store 28 marks=0 trade=60",
        390522505, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left",
    ),
    "merchants stay in spring": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 3; store 28 marks=0xF000 trade=0",
        2837587711, "month", 3,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left",
    ),
    "market of month 1": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 1; store all trade=200",
        1208641761, "month", 2,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left",
    ),
    "market of the first month of a game": Case(
        (3, (3,), 0, 1),
        "faithful; month 209 2",
        1550333908, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left realm.flags",
    ),
    "market without trade": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 6; store all trade=0 marks=0",
        3405018375, "month", 2,
        "city28.marks city28.sells city28.buys city41.marks city41.sells city41.buys",
    ),
    "player sells rice until nothing is left": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 2; store 28 marks=0xF000 gold=40000 food=40000 bows=100 strong=100 horses=100",
        1714318701, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left city28.gold city28.food city28.bows city28.strong city28.horses",
    ),
    "player buys rice until nothing is left": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 3; store 28 marks=0xF000 gold=40000 food=0 bows=100 strong=100 horses=100",
        2567888787, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left city28.gold city28.food city28.bows city28.strong city28.horses",
    ),
    "player buys crossbows until nothing is left": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 4; store 28 marks=0xF000 gold=40000 food=40000 bows=100 strong=100 horses=100",
        389301321, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left city28.gold city28.food city28.bows city28.strong city28.horses",
    ),
    "player buys strong crossbows until nothing is left": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 5; store 28 marks=0xF000 gold=40000 food=40000 bows=100 strong=100 horses=100",
        4023973352, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left city28.gold city28.food city28.bows city28.strong city28.horses",
    ),
    "player buys horses until nothing is left": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 6; store 28 marks=0xF000 gold=40000 food=40000 bows=100 strong=100 horses=100",
        623132890, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left city28.gold city28.food city28.bows city28.strong city28.horses",
    ),
    "player without gold at the market": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 9; store 28 marks=0xF000 gold=0 food=0",
        3992506906, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left city28.gold city28.food",
    ),
    "market of a city that makes itself independent": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 10; store 41 marks=0xF000; plots c41.0",
        415698013, "month", 1,
        "city41.owner city41.marks city41.sells city41.buys city41.rice_out",
    ),
    "market of a city that falls": Case(
        (3, (4,), 0, 1),
        "settled; month 209 5; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=30 gold=500 food=9000 drill=40 spirit=40 marks=0xF000",
        4006204866, "month", 2,
        "city30.owner city30.marks city30.sells city30.buys city30.bow_price city30.strong_price city30.horse_price city30.rice_out city30.rice_in city30.horse_left "
        "city30.bow_left city30.strong_left",
    ),
    "market of a player's city that falls": Case(
        (3, (9, 4), 0, 1),
        "settled; month 209 11; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=30 gold=500 food=9000 drill=40 spirit=40 marks=0x5000",
        676474018, "month", 2,
        "city30.owner city30.marks city30.sells city30.buys city30.bow_price city30.strong_price city30.horse_price city30.rice_out city30.rice_in city30.horse_left "
        "city30.bow_left city30.strong_left",
    ),
    "market of a city that nobody owns": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 12; goes 26 255; store 26 marks=0xF000",
        3481390115, "month", 2,
        "city26.owner city26.marks city26.sells city26.buys",
    ),
    "alliance, the other player agrees": Case(
        (4, (1, 2), 0, 1),
        "faithful; settled; month 223 3; relation 1 2 90; store force1 gold=9000 food=20000; store force2 gold=9000 food=20000; captive c26.1 41; captive c41.1 26; ",
        1082302201, "month", 1,
        "city37.gold city38.gold city39.gold city40.gold city41.gold city42.gold city25.gold city26.gold city33.gold city41.captive city26.captive",
    ),
    "alliance, the other player refuses": Case(
        (4, (1, 2), 0, 1),
        "faithful; settled; month 223 3; relation 1 2 90; store force1 gold=9000 food=20000; store force2 gold=9000 food=20000; captive c26.1 41; captive c41.1 26; ",
        3593569737, "month", 1,
        "city37.gold city38.gold city39.gold city40.gold city41.gold city42.gold city25.gold city26.gold city33.gold city41.captive city26.captive",
    ),
    "joint attack, the other player agrees": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 4; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; pact 1 3 12; ",
        2560817843, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "joint attack, the other player refuses": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 4; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; pact 1 3 12; ",
        3733409780, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "gift, the other player agrees": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 5; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; ",
        3310545160, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "gift, the other player refuses": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 5; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; ",
        1823330519, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "advice to submit, the other player agrees": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 6; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; ",
        2912597729, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "advice to submit, the other player refuses": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 6; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; ",
        1729245309, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "prisoners, the other player agrees": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 8; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; ",
        383335142, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "prisoners, refused twice in one month": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 8; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; ",
        1436613610, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "player fills his store with rice, 29903": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 3; store 28 marks=0xF000 gold=40000 food=29903 bows=100 strong=100 horses=100",
        967326006, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left city28.gold city28.food",
    ),
    "player fills his store with rice, 49873": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 3; store 28 marks=0xF000 gold=40000 food=49873 bows=100 strong=100 horses=100",
        2196033106, "month", 1,
        "city28.marks city28.sells city28.buys city28.bow_price city28.strong_price city28.horse_price city28.rice_out city28.rice_in city28.horse_left city28.bow_left "
        "city28.strong_left city28.gold city28.food",
    ),
    "a player marches against the first city": Case(
        (3, (7,), 0, 1),
        "settled; faithful; month 209 5; goes 1 7; gathers 7 1; gathers 9 0; store 1 men=900 gold=3000 food=20000 drill=90 spirit=90; store 0 men=300 food=9000 gold=700 drill=90 "
        "spirit=80",
        493864581, "month", 1,
        "city0.owner city0.men city0.gold city0.food city0.trade city0.love city1.owner city1.men forces",
    ),
    "prisoners, the asked player looks at a ransom": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 8; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c25.3 28; ",
        2561852883, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "prisoners, the other player refuses": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 8; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; ",
        1279000650, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "a player breaks his pact with another": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 8; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c28.1 25; captive c25.3 28; pact 1 3 12",
        1242551590, "month", 1,
        "force1.ruler force3.ruler city25.gold city25.food city28.gold city28.food off38.lord off38.status city25.captive city28.captive",
    ),
    "a joint attack behind a ransom": Case(
        (3, (1, 3), 0, 1),
        "faithful; settled; month 209 10; relation 1 3 90; store force1 gold=9000 food=20000; store force3 gold=9000 food=20000; captive c25.3 28; pact 1 3 12",
        1572985171, "month", 1,
        "city25.gold city25.food city28.gold city28.food city28.captive",
    ),
    "an officer with treasures dies, his lord takes them, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 225 4; item 5 152; item 9 152; frail 152",
        1646960914, "month", 1,
        "off152.status off152.lord off152.city off152.next off152.items off197.items city41.governor",
    ),
    "a governor dies and another officer follows him, player": Case(
        (3, (4,), 0, 1),
        "settled; month 226 4; loyalty force4 60; frail c39.0",
        399807613, "month", 1,
        "city39.governor city39.owner city39.marks off47.status forces",
    ),
    "a book heals the wounded of its city, player": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 5; item 4 163; bits 152 5",
        2757862161, "month", 1,
        "man152.word off163.items off163.city off152.city",
    ),
    "an officer is taken prisoner while he has the task bows, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=20 gold=500 food=9000 drill=50 spirit=50; makes 30 0 400; task 45 5 6",
        473269075, "month", 1,
        "man45.task man45.months off45.status off45.lord off45.city city30.owner city30.captive city30.makes city30.count city30.bows",
    ),
    "an officer is taken prisoner while he has the task search, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=20 gold=500 food=9000 drill=50 spirit=50; task 45 7 6 5; paid 45",
        3610284844, "month", 1,
        "man45.task man45.months off45.status off45.lord off45.city city30.owner city30.captive man45.area city30.free",
    ),
    "an officer is taken prisoner while he has the task drill, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=20 gold=500 food=9000 drill=50 spirit=50; task 45 4 6",
        506890544, "month", 1,
        "man45.task man45.months off45.status off45.lord off45.city city30.owner city30.captive city30.drill city30.spirit",
    ),
    "an officer is taken prisoner while he has the task dev, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=20 gold=500 food=9000 drill=30 spirit=30; invests 30 0 1200 45",
        111100857, "month", 1,
        "man45.task man45.months off45.status off45.lord off45.city city30.owner city30.captive city30.dev city30.fund0 city30.work0",
    ),
    "an officer with treasures dies, his lord takes them, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 225 4; item 5 152; item 9 152; frail 152",
        1990307507, "month", 1,
        "off152.status off152.lord off152.city off152.next off152.items off197.items city41.governor",
    ),
    "a governor dies and another officer follows him, computer": Case(
        (3, (1,), 0, 1),
        "settled; month 226 4; loyalty force4 60; frail c39.0",
        1382469605, "month", 1,
        "city39.governor city39.owner city39.marks off47.status forces",
    ),
    "a mole goes home in the seventh month, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 5; mole 152 28; bits 152 0x60",
        928611573, "month", 1,
        "man152.word man152.home off152.status off152.lord off152.city",
    ),
    "a wound heals, computer": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 5; bits 152 5; bits 163 3",
        706672231, "month", 1,
        "man152.word man163.word",
    ),
    "an officer is taken prisoner while he has the task dev, computer": Case(
        (3, (4,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=20 gold=500 food=9000 drill=50 spirit=50; invests 30 0 1200 45",
        3757186719, "month", 1,
        "man45.task man45.months off45.status off45.lord off45.city city30.owner city30.captive city30.dev city30.fund0 city30.work0",
    ),
    "a free man with a treasure dies": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 225 7; leave 152; item 5 152; frail 152",
        1755069606, "month", 1,
        "off152.status off152.lord off152.city off152.next off152.items off197.items",
    ),
    "a prisoner dies": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 225 4; captive 152 28; bits 152 0x20; frail 152",
        765911759, "month", 1,
        "man152.word man152.home off152.status off152.lord off152.city city28.captive",
    ),
    "a prisoner forgets his lord in the sixth month": Case(
        (3, (3,), 0, 1),
        "faithful; settled; month 209 5; captive 152 28; bits 152 0x40",
        447921905, "month", 2,
        "man152.word man152.home off152.status off152.lord off152.city city28.captive",
    ),
    "a promise to change sides ends in the fourth month": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 209 5; promise 152 3; bits 152 0x30",
        148891612, "month", 1,
        "man152.word man152.home off152.status off152.lord off152.city",
    ),
    "a governor alone in a city in charge dies and the city is nobody's": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 226 4; goes 39 255; goes 39 4; moves 152 39; charge 39 0; frail 152",
        3059682864, "month", 1,
        "city39.owner city39.governor city39.marks forces",
    ),
    "January in cities that love their lord": Case(
        (3, (1,), 0, 1),
        "faithful; settled; month 210 1; store all love=99 gold=9000",
        3854990940, "month", 1,
        "city41.love city28.love city30.love city41.gold",
    ),
    "a searcher finds a man": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 5; task 152 7 1 5; paid 152",
        3883805296, "month", 1,
        "man152.task off152.status city41.free city41.hidden",
    ),
    "food for a city without a soul, the gain is cut to a byte": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 2; store force4 food=3000 love=30 people=0",
        3607096686, "month", 1,
        "city40.love city40.food forces",
    ),
    "a man found in a search follows the searcher": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 5; task 152 7 1 5; paid 152",
        516875334, "month", 1,
        "man152.task off152.status forces",
    ),
    "two makers in one workshop, the second takes a 連弩 away": Case(
        (3, (4,), 0, 1),
        "faithful; settled; month 209 5; store 41 tech=150 repeat=5; makes 41 2 2; task 152 5 1; task 163 5 1",
        167779951, "month", 2,
        "city41.repeat man152.task man163.task",
    ),
    "the captured ruler loses his head, a computer heir follows, computer": Case(
        (3, (4,), 0, 1),
        "settled; month 209 2; goes 24 9; moves 196 24; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves "
        "c25.3 28; store 27 men=900 food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 "
        "spirit=90; foe 1 9; relation 1 9 0; store 30 men=20 gold=500 food=9000 drill=80 spirit=80",
        3867482127, "month", 1,
        "force9.ruler force9.first force9.at off200.status off200.lord off200.city city30.owner city30.captive city24.owner city24.governor forces realm.flags",
    ),
    "the captured ruler loses his head, the player picks the heir": Case(
        (3, (9,), 0, 1),
        "settled; month 209 5; goes 24 9; moves 196 24; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves "
        "c25.3 28; store 27 men=900 food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 "
        "spirit=90; foe 1 9; relation 1 9 60; store 30 men=90 gold=500 food=9000 drill=50 spirit=50",
        828724966, "month", 1,
        "force9.ruler force9.first force9.at off200.status off200.lord off200.city city30.owner city30.captive city24.owner city24.governor forces realm.flags",
    ),
    "the player's officers capture a ruler with the seal": Case(
        (3, (1,), 0, 1),
        "settled; month 209 4; goes 24 9; moves 196 24; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves "
        "c25.3 28; store 27 men=900 food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 "
        "spirit=90; foe 1 9; relation 1 9 100; store 30 men=20 gold=500 food=9000 drill=30 spirit=30; item 23 r9",
        2318228210, "month", 1,
        "force9.ruler force9.first force9.at off200.status off200.lord off200.city city30.owner city30.captive city24.owner city24.governor forces realm.flags off200.items",
    ),
    "the player's ruler attacks alone and is captured": Case(
        (3, (3, 4), 0, 1),
        "settled; month 209 6; faithful; store all men=100 gold=500 food=3000; store 25 men=2500 drill=90 spirit=90; only 3 0; store 28 men=900 food=9000 gold=2000 drill=90 "
        "spirit=90; foe 3 9; relation 3 9 0; relation 9 3 100; store 30 men=1500 food=20000 gold=3000 drill=100 spirit=100",
        2975546529, "month", 1,
        "force3.ruler force3.first force3.at off29.status off29.lord off29.city city27.owner city28.owner city28.governor city30.owner city30.captive forces realm.flags",
    ),
    "the last player's ruler attacks alone and is captured": Case(
        (3, (3,), 0, 1),
        "settled; month 209 9; faithful; store all men=100 gold=500 food=3000; store 25 men=2500 drill=90 spirit=90; only 3 0; store 28 men=1300 food=9000 gold=2000 drill=90 "
        "spirit=90; foe 3 9; relation 3 9 0; relation 9 3 0; store 30 men=900 food=20000 gold=3000 drill=100 spirit=100",
        509223769, "month", 1,
        "force3.ruler force3.first force3.at off29.status off29.lord off29.city city27.owner city28.owner city28.governor city30.owner city30.captive forces realm.flags",
    ),
    "the ruler falls at home while his army is away, player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 100; store 30 men=700 gold=3000 food=9000 drill=90 spirit=90",
        2193612714, "month", 2,
        "force9.ruler force9.first force9.at off200.status off200.lord off200.city city30.owner city29.owner city28.owner city27.owner forces realm.flags",
    ),
    "the player helps in an attack and is paid": Case(
        (3, (7,), 0, 1),
        "settled; month 209 8; faithful; store all men=100 gold=500 food=3000; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; moves c25.3 29; moves c25.3 "
        "29; pact 1 7 24 1; pact 1 9 0; pact 7 9 0; relation 1 7 0; relation 1 9 0; relation 7 9 0; foe 1 9; faithful; promised 1 7 30 28 4 10; store 28 men=900 food=9000 "
        "gold=3000 drill=90 spirit=90 bows=300 strong=200 horses=50 repeat=20 rams=3 stones=2; store 27 men=700 food=9000 gold=900 drill=90 spirit=90; store 30 men=60 food=9000 "
        "gold=700 drill=60 spirit=60",
        3865213612, "month", 1,
        "city27.gold city27.food city30.gold city30.food city28.gold city28.food city30.owner city30.captive city27.bows city28.bows force1.ruler force7.ruler force9.ruler",
    ),
    "talk, way closed, the defender plays, talks": Case(
        (3, (9,), 0, 1),
        "settled; month 209 11; faithful; store all men=100 gold=500 food=3000; goes 28 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; moves c25.3 28; goes 27 1; goes 29 1; "
        "store 27 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; store 28 men=2500 food=9000 gold=2000 drill=90 spirit=90 "
        "rams=2 stones=2; foe 1 9; relation 1 9 100; relation 9 1 100; item 0 196; serves c23.4 30; serves c23.4 30; serves c23.4 30; captive c41.1 30; store 30 men=200 gold=500 "
        "food=9000 drill=40 spirit=40",
        1244303237, "month", 1,
        "city30.owner city30.captive city30.food city27.food city29.food force9.ruler force9.at force1.ruler off45.lord off45.status off196.status forces",
    ),
    "the city of the player is held and task strong ends": Case(
        (3, (9,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=900 gold=2000 drill=90 spirit=90; store 28 men=900 food=900 gold=2000 drill=90 spirit=90; store 29 men=900 food=900 gold=2000 drill=90 spirit=90; foe 1 9; relation 1 "
        "9 0; store 30 gold=9000 food=20000 men=1500 drill=100 spirit=100 dev=50 flood=40 trade=50 tech=150 love=80 people=2000; makes 30 1 200; task 45 5 1",
        861316135, "month", 1,
        "man45.task man45.months off45.lord off45.status off196.status city30.owner city30.men city30.makes city30.count city30.strong ",
    ),
    "the city of the player is held and task drill ends": Case(
        (3, (9,), 0, 1),
        "settled; month 209 12; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=700 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=700 food=9000 gold=2000 drill=90 spirit=90; store 29 men=700 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=1500 drill=100 spirit=100 dev=50 flood=40 trade=50 tech=150 love=80 people=2000; task 45 4 1",
        787053390, "month", 1,
        "man45.task man45.months off45.lord off45.status off196.status city30.owner city30.men city30.drill city30.spirit ",
    ),
    "the city of the player is held and task spies ends": Case(
        (3, (9,), 0, 1),
        "settled; month 209 5; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=700 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=700 food=9000 gold=2000 drill=90 spirit=90; store 29 men=700 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=1500 drill=100 spirit=100 dev=50 flood=40 trade=50 tech=150 love=80 people=2000; task 45 6 1 2; paid 45",
        725169503, "month", 1,
        "man45.task man45.months off45.lord off45.status off196.status city30.owner city30.men ",
    ),
    "the city of the player is held and task search ends": Case(
        (3, (9,), 0, 1),
        "settled; month 209 5; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=1200 drill=100 spirit=100 dev=50 flood=40 trade=50 tech=150 love=80 people=2000; task 45 7 1 5; paid 45",
        897884344, "month", 1,
        "man45.task man45.months off45.lord off45.status off196.status city30.owner city30.men city30.free ",
    ),
    "the player himself holds the city and task repeat ends": Case(
        (3, (9,), 0, 1),
        "settled; month 209 11; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=700 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=700 food=9000 gold=2000 drill=90 spirit=90; store 29 men=700 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 gold=9000 food=20000 men=1200 drill=100 spirit=100 dev=50 flood=40 trade=50 tech=150 love=80 people=2000; makes 30 2 90; task 45 5 1",
        145962568, "month", 1,
        "man45.task man45.months off45.lord off45.status off196.status city30.owner city30.men city30.makes city30.count city30.repeat ",
    ),
    "two players fight for a city, task flood ends": Case(
        (3, (1, 9), 0, 1),
        "settled; month 209 3; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=300 "
        "food=900 gold=2000 drill=90 spirit=90; store 28 men=300 food=900 gold=2000 drill=90 spirit=90; store 29 men=300 food=900 gold=2000 drill=90 spirit=90; foe 1 9; relation 1 "
        "9 0; store 30 gold=9000 food=20000 men=900 drill=100 spirit=100 dev=50 flood=40 trade=50 tech=150 love=80 people=2000; invests 30 1 200 45 196",
        987006214, "month", 2,
        "man45.task man45.months off45.lord off45.status off196.status city30.owner city30.men city30.flood city30.fund1 city30.work1 ",
    ),
    "two players fight for a city, task trade ends": Case(
        (3, (1, 9), 0, 1),
        "settled; month 209 5; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=900 gold=2000 drill=90 spirit=90; store 28 men=900 food=900 gold=2000 drill=90 spirit=90; store 29 men=900 food=900 gold=2000 drill=90 spirit=90; foe 1 9; relation 1 "
        "9 0; store 30 gold=9000 food=20000 men=2500 drill=80 spirit=80 dev=50 flood=40 trade=50 tech=150 love=80 people=2000; invests 30 2 200 45 196",
        2249259581, "month", 2,
        "man45.task man45.months off45.lord off45.status off196.status city30.owner city30.men city30.trade city30.fund2 city30.work2 ",
    ),
    "the attacker's men have work, every kind, a player": Case(
        (3, (1,), 0, 1),
        "settled; month 209 12; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; task c28.1 4 1; "
        "task c28.2 6 1 3; task c28.3 7 1 2; invests 27 3 200 c27.1; task c27.0 6 1 4; task c29.0 7 1 1; store 27 men=900 food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; relation 1 9 0; store 30 gold=9000 food=20000 men=90 drill=90 "
        "spirit=90 dev=50 flood=40 trade=50 tech=150 love=80 people=2000",
        1049493811, "month", 1,
        "city30.owner city28.governor city28.drill city28.bows city28.count city28.free city28.dev",
    ),
    "the attacker's men have work, every kind, against a player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 6; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; task c28.1 4 1; "
        "task c28.2 6 1 3; task c28.3 7 1 2; invests 27 3 200 c27.1; task c27.0 6 1 4; task c29.0 7 1 1; store 27 men=900 food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; relation 1 9 0; store 30 gold=9000 food=20000 men=90 drill=40 "
        "spirit=40 dev=50 flood=40 trade=50 tech=150 love=80 people=2000",
        319356923, "month", 1,
        "city30.owner city28.governor city28.drill city28.bows city28.count city28.free city28.dev",
    ),
    "the attacker's men have work, arms, computers": Case(
        (3, (4,), 0, 1),
        "settled; month 209 5; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; makes 28 0 400; "
        "task c28.1 5 1; store 27 men=900 food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 "
        "drill=90 spirit=90; foe 1 9; relation 1 9 0; store 30 gold=9000 food=20000 men=90 drill=40 spirit=40 dev=50 flood=40 trade=50 tech=150 love=80 people=2000",
        2289893011, "month", 1,
        "city30.owner city28.governor city28.drill city28.bows city28.count city28.free city28.dev",
    ),
    "途中登用, the chief of the bandits joins": Case(
        (0, (2,), 0, 1),
        "settled; month 200 2; faithful; goes 1 255; goes 5 255; goes 6 255; goes 7 255; goes 8 255; goes 9 255; goes 16 255; goes 17 255; frail; roves 2; purse 2 4 gold=49900 "
        "food=500 men=5 drill=40 spirit=40",
        2949622882, "month", 6,
        "force2.at force2.gold force2.food force2.men force2.first force2.ruler off158.lord off158.status off158.city",
    ),
    "途中登用, the player refuses the chief of the bandits": Case(
        (0, (2,), 0, 1),
        "settled; month 200 2; faithful; goes 1 255; goes 5 255; goes 6 255; goes 7 255; goes 8 255; goes 9 255; goes 16 255; goes 17 255; frail; roves 2; purse 2 4 gold=3000 "
        "food=9000 men=40 drill=0 spirit=0",
        3639707783, "month", 6,
        "force2.at force2.gold force2.food force2.men force2.first force2.ruler off158.lord off158.status off158.city",
    ),
    "登用 of a wandering player": Case(
        (3, (1,), 0, 1),
        "settled; month 209 5; faithful; roves 1; leave 140 85 104; purse 1 26 gold=49900 food=0 men=300 drill=100 spirit=100",
        2118273903, "month", 2,
        "city26.free city26.first off202.next force1.at force1.gold force1.food city26.gold city26.food city26.owner",
    ),
    "援助 for a wandering player from a player": Case(
        (3, (1, 0), 0, 1),
        "settled; month 209 11; faithful; roves 1; relation 1 0 85; purse 1 26 gold=3000 food=9000 men=5 drill=40 spirit=40",
        5961278, "month", 1,
        "city26.free city26.first off202.next force1.at force1.gold force1.food city26.gold city26.food city26.owner",
    ),
    "援助 for a wandering computer from its ally": Case(
        (3, (4,), 0, 1),
        "settled; month 209 2; faithful; roves 1; pact 1 0 24 1; relation 1 0 90; store 26 gold=6000 food=9000; purse 1 26 gold=900 food=0 men=300 drill=40 spirit=40",
        1669745159, "month", 1,
        "city26.free city26.first off202.next force1.at force1.gold force1.food city26.gold city26.food city26.owner",
    ),
    "旗揚 of a wandering player": Case(
        (3, (1,), 0, 1),
        "settled; month 209 8; faithful; roves 1; purse 1 24 gold=90 food=500 men=5 drill=100 spirit=100",
        1696439444, "month", 1,
        "force1.at force1.gold force1.food force1.men force1.first force1.ruler city24.owner city24.men city24.drill city24.governor city24.adviser city24.chamberlain",
    ),
    "the guards of a computer catch a man of a wandering computer": Case(
        (3, (4,), 0, 1),
        "settled; month 209 8; faithful; loyalty force1 0; item 1 28; item 3 127; item 5 83; roves 1; purse 1 26 gold=90 food=9000 men=0 drill=0 spirit=0",
        1764625632, "month", 1,
        "city26.captive city26.first city26.governor force1.at force1.first off202.next off202.items off98.items",
    ),
    "the guards of a player catch a man of a wandering player": Case(
        (3, (0, 1), 0, 1),
        "settled; month 209 5; faithful; loyalty force1 85; item 1 28; item 3 127; item 5 83; roves 1; purse 1 26 gold=3000 food=500 men=40 drill=100 spirit=100",
        3380064026, "month", 1,
        "city26.captive city26.first city26.governor force1.at force1.first off202.next off202.items off98.items",
    ),
    "a wanderer whose only way is besieged": Case(
        (3, (1,), 0, 1),
        "settled; month 209 11; goes 13 0; goes 38 0; moves c23.3 13; moves c23.3 13; moves c23.3 13; moves c23.3 38; moves c23.3 38; moves r5 14; faithful; goes 15 255; roves 9; "
        "purse 9 15 gold=300 food=3000 men=10 drill=40 spirit=40; store all men=300 food=9000 gold=900; store 13 men=1500 food=20000 gold=3000 drill=90 spirit=90; store 38 "
        "men=1500 food=20000 gold=3000 drill=90 spirit=90; store 14 men=900 food=20000 gold=900 drill=100 spirit=100; foe 0 5; relation 0 5 0; relation 5 0 0",
        3311621606, "month", 3,
        "force9.at city14.marks city14.owner city15.owner",
    ),
    "a hired tribe comes, the employer is a player": Case(
        (3, (1,), 0, 1),
        "settled; month 209 10; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=9000; hired 21 1 30; resents 21 9 30; store 30 men=90 gold=5000 food=9000 drill=60 "
        "spirit=60 dev=60 flood=60 trade=60 tech=60 love=60 people=5000",
        1248722123, "month", 1,
        "city30.men city30.gold city30.food city30.dev city30.people city30.owner force21.joint off222.status",
    ),
    "a hired tribe plunders, the owner is a player": Case(
        (3, (9,), 0, 1),
        "settled; month 209 5; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=9000; hired 21 1 30; resents 21 9 0; store 30 men=40 gold=5000 food=9000 drill=100 "
        "spirit=100 dev=60 flood=60 trade=60 tech=60 love=60 people=5000",
        1125624175, "month", 1,
        "city30.men city30.gold city30.food city30.dev city30.people city30.owner force21.joint off222.status",
    ),
    "a hired tribe without men stays at home": Case(
        (3, (4,), 0, 1),
        "settled; month 209 8; dies 221 222 223 224 225; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=9000; hired 21 1 30; resents 21 9 30; store 30 men=1500 "
        "gold=5000 food=9000 drill=60 spirit=60 dev=60 flood=60 trade=60 tech=60 love=60 people=5000",
        2051282110, "month", 1,
        "city30.men city30.gold city30.food city30.dev city30.people city30.owner force21.joint off222.status",
    ),
    "men of the tribe 21 are taken in 222, the owner is a player": Case(
        (4, (1,), 0, 1),
        "settled; month 222 11; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=9000; hired 21 2 41; resents 21 1 0; store 41 men=2000 drill=100 spirit=100 "
        "gold=5000 food=9000",
        3199036279, "month", 1,
        "city41.men city41.captive city41.free force21.joint",
    ),
    "the tribe finds the city under siege, the owner is a computer": Case(
        (3, (1,), 0, 1),
        "settled; month 209 2; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; store 30 men=60 gold=500 food=9000 drill=30 spirit=30; store 30 men=2500 gold=2000 food=20000 drill=90 spirit=90; store all food=20000 gold=9000; hired 21 "
        "4 30; resents 21 9 0",
        3705419534, "month", 2,
        "city30.men city30.gold city30.food city30.dev city30.people city30.owner force21.joint off222.status",
    ),
    "the league against Dong Zhuo": Case(
        (0, (6,), 0, 1),
        "settled; month 190 2; goes 18 6; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=3000",
        4233874987, "month", 1,
        "force6.ruler force3.ruler realm.pact6_2 realm.pact6_1 realm.pact6_3 realm.pact2_1",
    ),
    "the banquet of Wang Yun": Case(
        (0, (3,), 0, 1),
        "settled; month 192 1; moves r3 12; moves 144 12; moves 10 12; moves 160 12; moves 145 12; moves 18 12; moves 99 12; moves 127 12; moves 123 12; faithful; store all "
        "men=2000 drill=90 spirit=90 food=20000 gold=3000; store 12 love=5",
        1445252459, "month", 1,
        "force3.ruler force3.first off122.status off144.status off123.status off160.status off10.status off143.city city12.governor city10.governor realm.progress",
    ),
    "Lu Bu in the garden": Case(
        (0, (3,), 0, 1),
        "settled; month 192 3; moves r3 12; moves 144 12; moves 10 12; moves 160 12; moves 145 12; moves 18 12; moves 99 12; moves 127 12; moves 123 12; progress 2; faithful; "
        "store all men=2000 drill=90 spirit=90 food=20000 gold=3000",
        4286604174, "month", 1,
        "force3.ruler force3.first off122.status off144.status off123.status off160.status off10.status off143.city city12.governor city10.governor realm.progress",
    ),
    "Dong Zhuo is killed, prisoners and tasks at his court": Case(
        (0, (3, 6), 0, 1),
        "settled; month 192 4; moves r3 12; moves 144 12; moves 10 12; moves 160 12; moves 145 12; moves 18 12; moves 99 12; moves 127 12; moves 123 12; progress 2; faithful; "
        "store all men=2000 drill=90 spirit=90 food=20000 gold=3000; task 144 4 3; task 18 6 2 3; captive c9.2 12; item 5 122; item 9 144; pact 3 6 12 1",
        2832790065, "month", 1,
        "force3.ruler force3.first off122.status off144.status off123.status off160.status off10.status off143.city city12.governor city10.governor realm.progress off160.items "
        "man18.task city12.captive",
    ),
    "the emperor stays": Case(
        (3, (0,), 0, 1),
        "settled; month 209 2; goes 13 0; goes 16 0; goes 17 0; goes 19 0; goes 20 0; goes 24 0; moves r0 10; item 23 r0; office c10.1 3; faithful; store all men=2000 drill=90 "
        "spirit=90 food=20000 gold=3000; pact 0 1 12; pact 0 2 12 1; pact 0 3 5; pact 0 4 8; relation 0 1 90; relation 0 2 10; loyalty force0 70",
        1953999550, "month", 1,
        "force0.ruler force0.flags off98.items off98.status force1.flags",
    ),
    "the emperor leaves with the seal": Case(
        (3, (0, 1), 0, 1),
        "settled; month 220 2; goes 13 0; goes 16 0; goes 17 0; goes 19 0; goes 20 0; goes 24 0; moves r0 10; item 23 r0; office c10.1 3; faithful; store all men=2000 drill=90 "
        "spirit=90 food=20000 gold=3000; pact 0 1 12; pact 0 2 12 1; pact 0 3 5; pact 0 4 8; relation 0 1 90; relation 0 2 10; loyalty force0 70",
        378628794, "month", 1,
        "force0.ruler force0.flags off98.items off98.status force1.flags",
    ),
    "Xu Shu goes, Liu Bei is a player": Case(
        (2, (1,), 0, 1),
        "settled; month 207 12; moves 133 18; serves 88 22; office 88 2; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=3000",
        2116109294, "month", 1,
        "off88.lord off88.city off88.loyalty off88.status city22.adviser",
    ),
    "Xu Shu stays, computers": Case(
        (2, (4,), 0, 1),
        "settled; month 207 12; moves 133 18; serves 88 22; office 88 2; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=3000",
        1714422443, "month", 1,
        "off88.lord off88.city off88.loyalty off88.status city22.adviser",
    ),
    "three visits to Zhuge Liang": Case(
        (2, (1,), 0, 1),
        "settled; born 207; month 208 1; progress 1; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=3000",
        173878445, "month", 3,
        "realm.progress city22.free city22.hidden city22.governor city22.adviser city22.first",
    ),
    "the third visit is refused, people of 208": Case(
        (2, (1,), 0, 1),
        "settled; born 208; month 208 3; progress 1; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=3000",
        881267354, "month", 1,
        "realm.progress city22.free city22.hidden city22.governor city22.adviser city22.first",
    ),
    "visit to Zhuge Liang in month 1, a computer": Case(
        (2, (0,), 0, 1),
        "settled; born 207; month 208 1; progress 1; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=3000",
        3887945085, "month", 1,
        "realm.progress city22.free city22.hidden city22.governor city22.adviser city22.first",
    ),
    "the son appears and his father is a mole": Case(
        (3, (1, 6), 0, 1),
        "settled; month 209 1; faithful; mole 28 37; store all men=2000 drill=90 spirit=90 food=20000 gold=9000",
        4011761546, "month", 1,
        "off28.lord off28.status off236.lord off236.city off236.status off237.lord off237.city off238.lord off239.lord off240.lord off241.lord",
    ),
    "the son appears and his father is a captive of a wanderer": Case(
        (3, (1, 6), 0, 1),
        "settled; month 209 1; faithful; captive 28 37; goes 37 255; store all men=2000 drill=90 spirit=90 food=20000 gold=9000",
        1458824274, "month", 1,
        "off28.lord off28.status off236.lord off236.city off236.status off237.lord off237.city off238.lord off239.lord off240.lord off241.lord",
    ),
    "the son appears and his father is besieged": Case(
        (3, (1,), 0, 1),
        "settled; month 208 12; faithful; store all men=100 gold=500 food=9000; goes 28 1; goes 27 0; goes 26 0; moves c23.3 26; moves c23.3 26; store 26 men=1500 food=20000 "
        "gold=3000 drill=90 spirit=90; store 23 men=1500 food=20000 gold=3000 drill=90 spirit=90; foe 0 1; relation 0 1 0; store 25 men=900 food=20000 drill=100 spirit=100",
        178500615, "month", 2,
        "off28.lord off28.status off236.lord off236.city off236.status off237.lord off237.city off238.lord off239.lord off240.lord off241.lord city25.owner city25.marks",
    ),
    "no gold in January, computers": Case(
        (3, (4,), 0, 1),
        "settled; month 210 1; loyalty force1 40; loyalty force9 0; loyalty force0 20; store all food=0 gold=0 men=3000 trade=1 people=500",
        376206681, "month", 1,
        "city25.men off45.lord off196.lord city25.free city23.free",
    ),
    "no food in autumn, a player": Case(
        (3, (1, 0, 9), 0, 1),
        "settled; month 209 7; loyalty force1 0; loyalty force9 0; loyalty force0 20; store all food=0 gold=0 men=9000 people=500 dev=1",
        1890976168, "month", 1,
        "city25.men off45.lord off196.lord city25.free city23.free",
    ),
    "volunteers come to a player": Case(
        (3, (1, 0, 2), 0, 1),
        "settled; month 209 7; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=9000; store all love=60; store 25 love=95; store 23 love=95; store 32 love=95",
        648612555, "month", 1,
        "city25.men city25.drill city25.spirit",
    ),
    "rulers fall ill": Case(
        (3, (0, 1, 2, 3, 4, 5, 6, 7, 8, 9), 0, 1),
        "settled; month 209 10; moves r0 23; moves r2 32; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=9000",
        1513207514, "month", 1,
        "off98.status off202.status off105.status off29.status off197.status",
    ),
    "a mole after 5 months comes home to a computer": Case(
        (3, (4,), 0, 1),
        "settled; month 209 2; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=9000; mole 45 25; bits 45 0x50",
        2345598355, "month", 2,
        "man45.word off45.lord off45.status off45.city man45.home",
    ),
    "a mole after 5 months serves a wanderer": Case(
        (3, (1, 9), 0, 1),
        "settled; month 209 2; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=9000; mole 45 25; bits 45 0x50; only 1; roves 1",
        231192949, "month", 2,
        "man45.word off45.lord off45.status off45.city man45.home",
    ),
    "experienced officers learn, players": Case(
        (3, (1, 0, 2), 0, 1),
        "settled; month 209 2; faithful; store all men=2000 drill=90 spirit=90 food=20000 gold=9000; xp 1 250; xp 2 250; xp 3 250; xp 4 250; xp 5 250; xp 6 250; xp 7 250; xp 8 "
        "250; xp 9 250; xp 10 250; xp 11 250; xp 12 250; xp 13 250; xp 14 250; xp 15 250; xp 16 250; xp 17 250; xp 18 250; xp 19 250; xp 20 250; xp 21 250; xp 22 250; xp 23 250; "
        "xp 24 250; xp 25 250; xp 26 250; xp 27 250; xp 28 250; xp 29 250; xp 30 250; xp 31 250; xp 32 250; xp 33 250; xp 34 250; xp 35 250; xp 36 250; xp 37 250; xp 38 250; xp 39 "
        "250; xp 40 250; xp 41 250; xp 42 250; xp 43 250; xp 44 250; xp 45 250; xp 46 250; xp 47 250; xp 48 250; xp 49 250; xp 50 250; xp 51 250; xp 52 250; xp 53 250; xp 54 250; "
        "xp 55 250; xp 56 250; xp 57 250; xp 58 250; xp 59 250; xp 60 250; xp 61 250; xp 62 250; xp 63 250; xp 64 250; xp 65 250; xp 66 250; xp 67 250; xp 68 250; xp 69 250; xp 70 "
        "250; xp 71 250; xp 72 250; xp 73 250; xp 74 250; xp 75 250; xp 76 250; xp 77 250; xp 78 250; xp 79 250; xp 80 250; xp 81 250; xp 82 250; xp 83 250; xp 84 250; xp 85 250; "
        "xp 86 250; xp 87 250; xp 88 250; xp 89 250; xp 90 250; xp 91 250; xp 92 250; xp 93 250; xp 94 250; xp 95 250; xp 96 250; xp 97 250; xp 98 250; xp 99 250; xp 100 250; xp "
        "101 250; xp 102 250; xp 103 250; xp 104 250; xp 105 250; xp 106 250; xp 107 250; xp 108 250; xp 109 250; xp 110 250; xp 111 250; xp 112 250; xp 113 250; xp 114 250; xp "
        "115 250; xp 116 250; xp 117 250; xp 118 250; xp 119 250; xp 120 250; xp 121 250; xp 122 250; xp 123 250; xp 124 250; xp 125 250; xp 126 250; xp 127 250; xp 128 250; xp "
        "129 250; xp 130 250; xp 131 250; xp 132 250; xp 133 250; xp 134 250; xp 135 250; xp 136 250; xp 137 250; xp 138 250; xp 139 250; xp 140 250; xp 141 250; xp 142 250; xp "
        "143 250; xp 144 250; xp 145 250; xp 146 250; xp 147 250; xp 148 250; xp 149 250; xp 150 250; xp 151 250; xp 152 250; xp 153 250; xp 154 250; xp 155 250; xp 156 250; xp "
        "157 250; xp 158 250; xp 159 250; xp 160 250; xp 161 250; xp 162 250; xp 163 250; xp 164 250; xp 165 250; xp 166 250; xp 167 250; xp 168 250; xp 169 250; xp 170 250; xp "
        "171 250; xp 172 250; xp 173 250; xp 174 250; xp 175 250; xp 176 250; xp 177 250; xp 178 250; xp 179 250; xp 180 250; xp 181 250; xp 182 250; xp 183 250; xp 184 250; xp "
        "185 250; xp 186 250; xp 187 250; xp 188 250; xp 189 250; xp 190 250; xp 191 250; xp 192 250; xp 193 250; xp 194 250; xp 195 250; xp 196 250; xp 197 250; xp 198 250; xp "
        "199 250; xp 200 250; xp 201 250; xp 202 250; xp 203 250; xp 204 250; xp 205 250; xp 206 250; xp 207 250; xp 208 250; xp 209 250; xp 210 250; xp 211 250; xp 212 250; xp "
        "213 250; xp 214 250; xp 215 250; xp 216 250; xp 217 250; xp 218 250; xp 219 250; xp 220 250; xp 221 250; xp 222 250; xp 223 250; xp 224 250; xp 225 250; xp 226 250; xp "
        "227 250; xp 228 250; xp 229 250; xp 230 250; xp 231 250; xp 232 250; xp 233 250; xp 234 250; xp 235 250",
        3042248447, "month", 1,
        "off45.items off202.status",
    ),
    "pacts run out, alliance": Case(
        (3, (1, 7), 0, 1),
        "settled; month 209 2; faithful; pact 1 7 1 1; pact 1 9 1 1; pact 0 2 1 1; pact 2 4 2 0; promised 1 7 30; promised 0 2 25; store all men=2000 drill=90 spirit=90 food=20000 "
        "gold=9000",
        3179216420, "month", 1,
        "force1.joint force0.joint",
    ),
    "epilogue of scenario 5 force 0 as emperor": Case(
        (5, (0,), 0, 1),
        "settled; month 236 6; unites 0 2; faithful; store all men=100 gold=500 food=3000; store force0 men=900 food=9000 gold=2000 drill=90 spirit=90; emperor 0; store 32 men=20 "
        "gold=500 food=9000 drill=30 spirit=30; relation 0 2 0; foe 0 2",
        988565383, "month", 2,
        "forces realm.flags",
    ),
    "an officer dies on the road, three months of wandering computers": Case(
        (0, (3,), 0, 1),
        "settled; month 190 9; faithful; roves 2; purse 2 4 gold=90 food=500 men=0 drill=40 spirit=0; roves 12; purse 12 1 gold=0 food=9000 men=5 drill=40 spirit=30; roves 11; "
        "purse 11 40 gold=0 food=0 men=20 drill=40 spirit=30; roves 1; purse 1 21 gold=900 food=500 men=20 drill=0 spirit=90; roves 9; purse 9 6 gold=90 food=500 men=5 drill=0 "
        "spirit=0; roves 5; purse 5 23 gold=0 food=9000 men=20 drill=40 spirit=30; roves 8; purse 8 28 gold=900 food=0 men=20 drill=40 spirit=90",
        605994652, "month", 3,
        "force1.ruler force1.at force1.men force2.ruler force2.at force2.men force5.ruler force5.at force5.men force8.ruler force8.at force8.men force12.ruler force12.at "
        "force12.men force13.ruler force13.at force13.men forces",
    ),
    "a weak ruler dies on the road and has an heir, computers": Case(
        (0, (3,), 0, 1),
        "settled; month 190 3; faithful; roves 0; purse 0 31 gold=900 food=9000 men=5 drill=40 spirit=0; roves 4; purse 4 34 gold=90 food=0 men=20 drill=0 spirit=30; roves 11; "
        "purse 11 40 gold=0 food=500 men=5 drill=100 spirit=0; roves 17; purse 17 17 gold=90 food=500 men=5 drill=0 spirit=0",
        1521459425, "month", 3,
        "force0.ruler force0.at force4.ruler force4.at force11.ruler force11.at force17.ruler force17.at off154.status off13.status off147.status off119.status forces",
    ),
    "a weak ruler dies alone on the road, computers": Case(
        (0, (3,), 0, 1),
        "settled; month 200 11; faithful; only 0 0; only 4 0; only 11 0; only 17 0; roves 0; purse 0 31 gold=0 food=500 men=20 drill=40 spirit=30; roves 4; purse 4 34 gold=0 "
        "food=9000 men=5 drill=100 spirit=90; roves 11; purse 11 40 gold=900 food=500 men=0 drill=40 spirit=90; roves 17; purse 17 17 gold=0 food=9000 men=0 drill=100 spirit=90",
        1254801452, "month", 3,
        "force0.ruler force0.at force4.ruler force4.at force11.ruler force11.at force17.ruler force17.at off154.status off13.status off147.status off119.status forces",
    ),
    "the guards jail a man from the road who has given a promise": Case(
        (3, (4,), 0, 1),
        "settled; month 209 5; faithful; loyalty force1 100; item 28 28; bits 28 1; promise 28 0; item 1 36; bits 36 5; promise 36 0; item 3 56; bits 56 2; promise 56 0; item 25 "
        "127; bits 127 4; promise 127 0; item 12 83; bits 83 4; promise 83 0; item 23 37; bits 37 4; promise 37 0; item 20 10; bits 10 5; promise 10 0; roves 1; purse 1 26 "
        "gold=3000 food=9000 men=0 drill=0 spirit=10",
        3236876544, "month", 1,
        "city26.captive city26.first city26.free force1.at force1.first off202.next off202.items off98.items man28.word man127.word off28.items off127.items off83.items",
    ),
    "the guards of a computer catch a man with a treasure": Case(
        (3, (4,), 0, 1),
        "settled; month 209 2; faithful; loyalty force1 0; item 10 36; bits 36 2; item 25 37; bits 37 2; item 12 30; bits 30 5; item 5 10; bits 10 2; item 1 3; bits 3 3; item 28 "
        "28; bits 28 5; item 3 83; bits 83 3; roves 1; purse 1 26 gold=90 food=9000 men=40 drill=0 spirit=50",
        3730521613, "month", 1,
        "city26.captive city26.first city26.free force1.at force1.first off202.next off202.items off98.items man28.word man127.word off28.items off127.items off83.items",
    ),
    "a wanderer settles with men better drilled than ordered": Case(
        (3, (1,), 0, 1),
        "settled; month 209 8; faithful; roves 9; goes 24 255; purse 9 24 gold=900 food=9000 men=300 drill=90 spirit=20",
        525181122, "month", 1,
        "force9.at force9.men city24.owner city24.men city24.drill city24.spirit off200.status",
    ),
    "loyal kin of a ruler are captured, computers": Case(
        (3, (4,), 0, 1),
        "settled; month 209 6; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; goes 30 "
        "2; moves 103 30; moves 107 30; moves 108 30; moves 110 30; foe 1 2; relation 1 2 0; loyalty 103 61; loyalty 107 56; loyalty 108 82; loyalty 110 79; store 30 men=20 "
        "gold=500 food=9000 drill=50 spirit=90",
        839588658, "month", 1,
        "city30.owner city30.captive city30.first city28.captive city28.first off103.lord off103.status off103.loyalty off107.lord off107.status off107.loyalty off108.lord "
        "off108.status off108.loyalty off110.lord off110.status off110.loyalty",
    ),
    "a mole is captured with the city he serves, computers": Case(
        (3, (4,), 0, 1),
        "settled; month 209 6; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; "
        "relation 1 9 0; mole c23.4 30; mole c23.4 30; mole c32.3 30; mole c40.3 30; store 30 men=60 gold=500 food=9000 drill=50 spirit=40; loyalty force9 90",
        3436275321, "month", 1,
        "city30.owner city30.captive city30.first city28.captive city28.first man77.word man77.home off77.lord man99.word man99.home off99.lord",
    ),
    "the ruler of a new force with the stores of a dead wanderer is let go": Case(
        (3, (4,), 0, 1),
        "settled; month 209 5; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; roves "
        "9; purse 9 24 gold=900 food=8000 men=300 drill=60 spirit=35; ends 9; goes 30 1; moves c23.4 30; moves c23.4 30; founds 9 30; relation 1 9 60; foe 1 9; store 30 men=40 "
        "gold=500 food=9000 drill=50 spirit=90",
        1673770990, "month", 1,
        "city30.owner city30.captive city30.first city28.captive city28.first force9.ruler force9.at force9.gold force9.food force9.men",
    ),
    "a captured emperor serves the player": Case(
        (3, (1,), 0, 1),
        "settled; month 209 6; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 "
        "food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; relation 1 9 "
        "100; store 30 men=60 gold=500 food=9000 drill=30 spirit=30; emperor 9",
        690820533, "month", 2,
        "force9.ruler off200.lord off200.status off200.items city30.owner forces realm.flags",
    ),
    "the heir of a beheaded ruler is besieged by the player": Case(
        (3, (0,), 0, 1),
        "settled; month 209 5; goes 24 9; moves 196 24; moves 45 24; serves c18.1 24; serves c21.1 24; faithful; store all men=100 gold=500 food=3000; goes 27 1; goes 28 1; goes "
        "29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; moves c25.3 28; store 27 men=900 food=9000 gold=2000 drill=90 spirit=90; store 28 men=900 food=9000 gold=2000 "
        "drill=90 spirit=90; store 29 men=900 food=9000 gold=2000 drill=90 spirit=90; foe 1 9; relation 1 9 0; store 30 men=90 gold=500 food=9000 drill=50 spirit=50; store 23 "
        "men=1500 food=20000 gold=3000 drill=90 spirit=90; store 24 men=1500 food=20000 gold=900 drill=90 spirit=90; relation 0 9 0",
        1518258149, "month", 2,
        "force9.ruler force9.first off200.status city30.owner city24.owner forces",
    ),
    "a helper's last city falls while his men are besieged, players": Case(
        (3, (0, 9), 0, 1),
        "settled; month 209 11; faithful; store all men=100 gold=500 food=3000; serves c0.1 27; serves c2.1 27; serves c5.1 27; serves c6.1 30; serves c7.1 30; goes 41 0; gathers "
        "0 41; goes 24 255; goes 26 255; goes 42 0; goes 28 1; goes 29 1; moves c25.3 28; moves c25.3 28; moves c25.3 28; moves c25.3 28; moves c25.3 29; moves c25.3 29; pact 0 9 "
        "0; pact 0 1 24 1; pact 1 7 0; pact 0 7 0; pact 7 9 24 1; pact 1 9 0; relation 0 9 50; relation 0 1 100; relation 1 7 100; relation 0 7 0; relation 7 9 100; relation 1 9 "
        "0; foe 0 7; foe 1 9; faithful; store 41 men=700 food=20000 gold=3000 drill=90 spirit=90; store 27 men=700 food=20000 gold=900 drill=90 spirit=90; store 30 men=500 "
        "food=9000 gold=900 drill=80 spirit=80; store 28 men=1500 food=9000 gold=2000 drill=90 spirit=90; store 29 men=1500 food=9000 gold=2000 drill=90 spirit=90",
        379603607, "month", 2,
        "force9.ruler force9.at off200.status off200.lord city30.owner city27.owner city30.captive city27.captive forces realm.flags",
    ),
    "the worst raid leaves 500 units of people": Case(
        (3, (4,), 0, 1),
        "settled; month 209 6; faithful; store all gold=9000 food=20000 men=2000 drill=90 spirit=90; hired 21 1 30; resents 21 9 100; store 30 men=0 gold=0 food=9000 drill=90 "
        "spirit=40 dev=60 flood=60 trade=60 tech=60 love=60 people=560",
        1085618909, "month", 1,
        "city30.people city30.men city30.dev city30.flood city30.trade city30.tech city30.love city30.food city30.gold city30.owner",
    ),
    "a tribe that resents the owner a little": Case(
        (3, (4,), 0, 1),
        "settled; month 209 6; faithful; store all gold=9000 food=20000 men=2000 drill=90 spirit=90; hired 21 1 30; resents 21 9 58; store 30 men=0 gold=0 food=9000 drill=90 "
        "spirit=40 dev=60 flood=60 trade=60 tech=60 love=60 people=5000",
        2072690081, "month", 1,
        "city30.people city30.men city30.dev city30.flood city30.trade city30.tech city30.love city30.food city30.gold city30.owner",
    ),
    "a city with fifty units of soldiers resists a tribe": Case(
        (3, (4,), 0, 1),
        "settled; month 209 2; faithful; store all gold=9000 food=20000 men=2000 drill=90 spirit=90; hired 21 1 30; resents 21 9 90; store 30 men=50 gold=0 food=9000 drill=90 "
        "spirit=40 dev=60 flood=60 trade=60 tech=60 love=60 people=5000",
        2121517114, "month", 1,
        "city30.people city30.men city30.dev city30.flood city30.trade city30.tech city30.love city30.food city30.gold city30.owner",
    ),
    "a month of drill, just above the limit": Case(
        (3, (4,), 0, 1),
        "settled; month 209 9; faithful; store 41 men=7 gold=0 food=9000 drill=40 spirit=20; task 163 4 1; task 46 4 1; task 172 4 1",
        2618395044, "month", 1,
        "city41.men city41.drill city41.spirit man46.months man152.months man163.months man172.months",
    ),
    "the guards catch a man with a loyalty between 80 and 89": Case(
        (3, (4,), 0, 1),
        "settled; month 209 2; faithful; loyalty force1 81; item 28 83; bits 83 3; promise 83 0; item 3 37; bits 37 5; promise 37 0; item 25 10; bits 10 5; promise 10 0; item 20 "
        "36; bits 36 2; promise 36 0; item 1 56; bits 56 5; promise 56 0; item 5 18; bits 18 5; promise 18 0; item 10 28; bits 28 4; promise 28 0; roves 1; purse 1 26 gold=90 "
        "food=9000 men=40 drill=0 spirit=50",
        521910697, "month", 1,
        "city26.captive city26.first city26.free force1.at force1.first off202.next off202.items off98.items man28.word man127.word off28.items off127.items off83.items",
    ),
    "a man of a tribe is caught in the raid and goes home, player": Case(
        (5, (2,), 1, 61),
        "settled; month 230 5; faithful; hired 22 0 35; resents 22 2 90; store 35 men=400 gold=900 food=9000 drill=90 spirit=90",
        1414086871, "month", 1,
        "city35.men city35.captive man151.home man152.home man153.home man157.home man158.home off151.status off152.status off153.status off157.status off158.status",
    ),
    "scene, a computer Liu Bei lets Xu Shu go": Case(
        (3, (0,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; employs k26 22 2; moves k3B 18; moves k69 18; month 207 12",
        617155717, "month", 1,
        "off85.lord off85.city off85.status off85.loyalty city22.adviser realm.progress",
    ),
    "scene, Cao Cao and Liu Bei let Xu Shu go": Case(
        (3, (0, 1), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; employs k26 22 2; moves k3B 18; moves k69 18; month 207 12",
        612411047, "month", 1,
        "off85.lord off85.city off85.status off85.loyalty city22.adviser realm.progress",
    ),
    "scene, Cao Cao does not want the plan": Case(
        (3, (0,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; employs k26 22 2; moves k3B 18; moves k69 18; month 207 12",
        1997013687, "month", 1,
        "off85.lord off85.city off85.status off85.loyalty city22.adviser realm.progress",
    ),
    "scene, Cao Cao leads the league": Case(
        (0, (6,), 0, 1),
        "settled; faithful; goes 18 6; moves r6 9; moves r3 10; month 190 2",
        1666733697, "month", 1,
        "force2.ruler force3.ruler force6.ruler forces",
    ),
    "scene, Dong Zhuo gives the girl to Lu Bu, she refuses": Case(
        (0, (3,), 0, 1),
        "settled; faithful; moves k43 12; moves k76 12; moves kAA 12; moves k02 12; moves kFDDA 12; moves k44 12; moves kEB 12; moves kF8CD 12; moves kE107 12; moves k29 12; moves "
        "kF905 12; store 12 love=5; progress 2; month 192 3",
        3805993585, "month", 1,
        "force3.ruler off122.status off144.status off160.lord off160.status off10.status off145.city city15.owner realm.progress",
    ),
    "scene, Dong Zhuo keeps the girl": Case(
        (0, (3,), 0, 1),
        "settled; faithful; moves k43 12; moves k76 12; moves kAA 12; moves k02 12; moves kFDDA 12; moves k44 12; moves kEB 12; moves kF8CD 12; moves kE107 12; moves k29 12; moves "
        "kF905 12; store 12 love=5; progress 2; month 192 3",
        3047076320, "month", 1,
        "force3.ruler off122.status off144.status off160.lord off160.status off10.status off145.city city15.owner realm.progress",
    ),
    "scene, Liu Bei keeps Xu Shu": Case(
        (3, (1,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; employs k26 22 2; moves k3B 18; moves k69 18; month 207 12",
        1065872478, "month", 1,
        "off85.lord off85.city off85.status off85.loyalty city22.adviser realm.progress",
    ),
    "scene, Liu Bei keeps Xu Shu and Cao Cao hears of it": Case(
        (3, (0, 1), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; employs k26 22 2; moves k3B 18; moves k69 18; month 207 12",
        3558038796, "month", 1,
        "off85.lord off85.city off85.status off85.loyalty city22.adviser realm.progress",
    ),
    "scene, Liu Bei lets Xu Shu go to a computer": Case(
        (3, (1,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; employs k26 22 2; moves k3B 18; moves k69 18; month 207 12",
        1869064036, "month", 1,
        "off85.lord off85.city off85.status off85.loyalty city22.adviser realm.progress",
    ),
    "scene, Lu Bu and Wang Yun wait for another day": Case(
        (0, (3,), 0, 1),
        "settled; faithful; moves k43 12; moves k76 12; moves kAA 12; moves k02 12; moves kFDDA 12; moves k44 12; moves kEB 12; moves kF8CD 12; moves kE107 12; moves k29 12; moves "
        "kF905 12; store 12 love=5; progress 2; month 192 5",
        3446528900, "month", 1,
        "force3.ruler off122.status off144.status off160.lord off160.status off10.status off145.city city15.owner realm.progress",
    ),
    "scene, Lu Bu kills Dong Zhuo": Case(
        (0, (3,), 0, 1),
        "settled; faithful; moves k43 12; moves k76 12; moves kAA 12; moves k02 12; moves kFDDA 12; moves k44 12; moves kEB 12; moves kF8CD 12; moves kE107 12; moves k29 12; moves "
        "kF905 12; store 12 love=5; progress 2; month 192 4",
        1907373749, "month", 1,
        "force3.ruler off122.status off144.status off160.lord off160.status off10.status off145.city city15.owner realm.progress",
    ),
    "scene, no first visit": Case(
        (3, (1,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; progress 1; month 208 1",
        1595457340, "month", 1,
        "off83.lord off83.city off83.status city22.adviser city23.hidden realm.progress",
    ),
    "scene, no second visit": Case(
        (3, (1,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; progress 1; month 208 2",
        3819591273, "month", 1,
        "off83.lord off83.city off83.status city22.adviser city23.hidden realm.progress",
    ),
    "scene, no third visit": Case(
        (3, (1,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; progress 1; month 208 3",
        1900814825, "month", 1,
        "off83.lord off83.city off83.status city22.adviser city23.hidden realm.progress",
    ),
    "scene, the banquet of Wang Yun": Case(
        (0, (3,), 0, 1),
        "settled; faithful; moves k43 12; moves k76 12; moves kAA 12; moves k02 12; moves kFDDA 12; moves k44 12; moves kEB 12; moves kF8CD 12; moves kE107 12; moves k29 12; moves "
        "kF905 12; store 12 love=5; month 192 1",
        1954028757, "month", 1,
        "force3.ruler off122.status off144.status off160.lord off160.status off10.status off145.city city15.owner realm.progress",
    ),
    "scene, the brothers urge Liu Bei to the first visit": Case(
        (3, (1,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; progress 1; month 208 1",
        2772912663, "month", 1,
        "off83.lord off83.city off83.status city22.adviser city23.hidden realm.progress",
    ),
    "scene, the emperor goes and the seal with him": Case(
        (0, (6,), 0, 1),
        "settled; faithful; unites 6 9 13; moves r6 10; office c10.1 3; item 23 r6; month 200 5",
        610239654, "month", 1,
        "force6.ruler off87.status off87.items off10.loyalty forces",
    ),
    "scene, the emperor stays": Case(
        (0, (6,), 0, 1),
        "settled; faithful; unites 6 9 13; moves r6 10; office c10.1 3; item 23 r6; month 200 5",
        3214892983, "month", 1,
        "force6.ruler off87.status off87.items off10.loyalty forces",
    ),
    "scene, the first visit": Case(
        (3, (1,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; progress 1; month 208 1",
        3442266467, "month", 1,
        "off83.lord off83.city off83.status city22.adviser city23.hidden realm.progress",
    ),
    "scene, the people love Dong Zhuo, no banquet": Case(
        (0, (3,), 0, 1),
        "settled; faithful; moves k43 12; moves k76 12; moves kAA 12; moves k02 12; moves kFDDA 12; moves k44 12; moves kEB 12; moves kF8CD 12; moves kE107 12; moves k29 12; moves "
        "kF905 12; store 12 love=60; month 192 1",
        1116115268, "month", 1,
        "force3.ruler off122.status off144.status off160.lord off160.status off10.status off145.city city15.owner realm.progress city12.love",
    ),
    "scene, the second visit": Case(
        (3, (1,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; progress 1; month 208 2",
        2501469828, "month", 1,
        "off83.lord off83.city off83.status city22.adviser city23.hidden realm.progress",
    ),
    "scene, the third visit, Zhuge Liang joins": Case(
        (3, (1,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; progress 1; month 208 3",
        2848589738, "month", 1,
        "off83.lord off83.city off83.status city22.adviser city23.hidden realm.progress",
    ),
    "scene, Yuan Shao leads the league": Case(
        (0, (6,), 0, 1),
        "settled; faithful; goes 18 6; moves r6 9; moves r3 10; month 190 2",
        3001907538, "month", 1,
        "force2.ruler force3.ruler force6.ruler forces",
    ),
    "scene, Zhuge Liang joins a computer Liu Bei": Case(
        (3, (0,), 0, 1),
        "settled; faithful; gathers 1 22; hides k2C 23; progress 1; month 208 1",
        1990316183, "month", 1,
        "off83.lord off83.city off83.status city22.adviser city23.hidden realm.progress",
    ),
}
ROM_RUNS: dict[str, Run] = {
    "lonely ruler dies, computer": Run(
        "t:3380:722C0A6A:824AD085 o:19971:FB4BB5D7:E9EE8CCD m:19971:FB4BB5D7:E9EE8CCD",
        "080B00D8:1 0809893E:1 080B8874:3 080B8640:5 080B8874:0 080B8640:0 080B8874:3 080B8874:15 080B8C98:0 080B7326:89 080B8C98:0 080B7326:113 080B8C98:9 080B8C98:65535 "
        "080B8C98:10 080B8C98:14 080B8DE8:0 080B8874:9 080B8640:0 080B8640:5 080B8874:0*2 080B8640:1 080B8874:2 080B8874:12 080B8640:5*2 080B8640:0 080B8874:12 080B8874:11 "
        "080B8874:65535 080B8874:9*2 080B8640:4 080B8874:12 080B8640:3 080B8874:6 080B8640:3 080B8640:1*2 080B8640:3 080B8640:5 080B8874:3 080B8640:3*2 080B8640:2 080B8874:12 "
        "080B8874:7 080B8640:0 080B8874:9 080B8874:0 080B8874:65535 080B8874:9 080B8640:4 080B8874:15 080B8C98:5 080B8DE8:1 080B837C:0 0801AD14:5674 0801AD14:3000 080478D0:90 "
        "080478D0:36 080478D0:109 0804807C:36 08048C10:1 08048A56:128 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080B8874:15 080B8C98:2 080B8DE8:1 080478D0:55 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "force9.ruler=200>65535 force9.first=30>255 city30.owner=9>255 city30.governor=200>65535 off200.status=100>D4 off200.lord=9>22 forces=10>9",
        "18:C79137E7 19:C15FBF48 19:DC2F3017 18:C3E89778 14:BC9015B4 22:32989773 12:65D63E16 20:71F8A6D0 9:6A5ADFFD 10:693C4DF0 9:23324064 14:3CA7E3F6 20:1AFDA8A5 "
        "9:12D00C0D 13:7A1DEC99 9:03F986F5 18:D23D226A 16:CDE977C5 16:CC51F8AB",
        "city=DD3079B9 a=A0386AB9 b=03B53A1D force=31C0F968 realm=6D8296E6 rest=DA2E4589",
    ),
    "lonely ruler dies, one of two players": Run(
        "t:4218:FAA6EB8C:88EF149B o:6004:87E53FE7:403C93B6 m:6004:87E53FE7:403C93B6",
        "080196F8:65535 080ACD10:1",
        "force9.ruler=200>65535 force9.first=30>255 city30.owner=9>255 off200.status=100>7 forces=10>9 realm.flags=1",
        "18:C79137E7 16:5E83EAC0 18:B7F6C095 18:C3E89778 16:CDE977C5 17:1543A747",
        "city=2FAC7058 a=825A2273 b=ECAAA697 force=3D20A4E0 realm=00362958 rest=349C9E65",
    ),
    "lonely ruler dies, the last player": Run(
        "e:1651:7E0A6532:D48DF45D",
        "",
        "force9.ruler=200>65535 force9.first=30>255 city30.owner=9>255 off200.status=100>0 forces=10>9 realm.flags=1>100001",
        "18:C79137E7",
        "city=9A49ECD3 a=2B11D8D1 b=68FD112E force=9FD74436 realm=87A02490 rest=33EE2A02",
    ),
    "lonely ruler dies in a city with a free man": Run(
        "t:2237:E3F974B8:AEE652FE o:4914:2EA7642B:66158347 m:4914:2EA7642B:66158347",
        "080196F8:65535 080ACD10:1",
        "force3.ruler=29>65535 city28.owner=3>255 city28.governor=29>65535 city28.free=54 forces=10>9",
        "18:CE887779 16:50F89BB4 16:8EA0CA7C 16:46B8A2D7 18:2ABFB5C1 17:1543A747",
        "city=474BC6EF a=A605A6A5 b=54F5125D force=2778A78D realm=DA1B7CCB rest=3CDAE1DC",
    ),
    "lonely ruler with prisoners dies": Run(
        "t:3179:0C1B7749:77E97D80 o:6386:762DB35F:CC920A42 m:6386:762DB35F:CC920A42",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "force9.ruler=200>65535 city30.owner=9>255 city30.captive=38>65535 city30.free=65535 forces=10>9",
        "18:C79137E7 16:532374D3 16:50F89BB4 16:43553D3A 17:1543A747 18:2ABFB5C1 16:46B8A2D7",
        "city=C880627F a=525E947B b=E55D97C9 force=604EB887 realm=F4B25769 rest=2DBAF7C3",
    ),
    "ruler dies, a computer heir follows": Run(
        "t:3210:00880AA8:106F3A81 o:4690:840447FE:CF1E688A m:4690:840447FE:CF1E688A",
        "080B00D8:0 080196F8:65535 080ACD10:1",
        "force3.ruler=29>54 off29.status=100>7 city28.governor=29>54 city28.owner=3 forces=10",
        "19:052865DF 16:BEF321C7 17:1543A747 18:C3E89778",
        "city=A67A1CCF a=0CEE42D1 b=57FB383A force=559ED372 realm=AAF951BF rest=4C1DF351",
    ),
    "ruler dies, the player picks the heir": Run(
        "t:5944:557562E4:C2854BF8 o:8182:6A24E375:15410BC7 m:8182:6A24E375:15410BC7",
        "080AF800:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "force3.ruler=29>38 off29.status=100>7 city28.governor=29>38 city28.owner=3 forces=10",
        "19:5BDDD449 20:58E3107E 16:F14FB49E 16:4CEFC63E 17:1543A747 18:2ABFB5C1 16:E251BCEE",
        "city=15125876 a=0898B0D0 b=21036CAA force=45F95AAE realm=F3A6BB84 rest=EA0D7C78",
    ),
    "ruler of many cities dies, a computer heir follows": Run(
        "t:4274:D5C76B7B:CE3FA3FA o:4938:4E23F1A6:0D038B04 m:4938:4E23F1A6:0D038B04",
        "080196F8:65535 080ACD10:1",
        "force1.ruler=166>163 force1.first=37 off166.status=100>7 city40.governor=166>163 forces=3",
        "17:7794D342 17:8C2611E6 19:F1511D7C 20:47AA72F1 20:AFE6D7E2 16:2BC391F9",
        "city=B27CC002 a=F2755FAF b=0317300C force=2A061488 realm=CF289890 rest=3CA27ED0",
    ),
    "ruler of many cities dies, the player picks the heir": Run(
        "t:3502:3CC3286C:78A30066 o:4313:B48BBD2C:72E024BC m:4313:B48BBD2C:72E024BC",
        "080AF800:6 080AF800:11 080196F8:65535 080ACD10:1",
        "force1.ruler=166>134 force1.first=37 off166.status=100>4134 city40.governor=166>163 forces=3",
        "19:4E90CC12 15:E551CC9B 20:1A0DCBCD 18:46E5B798",
        "city=3C9113C2 a=C1A303E6 b=0528ED3D force=E2085BAA realm=D7BA9C09 rest=31B91EC8",
    ),
    "ruler dies, men without any loyalty stay with the heir, player": Run(
        "t:6072:68BCE5C1:29A08FC8 o:11819:A6F4CEDB:1012298A m:11819:A6F4CEDB:1012298A",
        "080B00D8:1 080AF800:4*2 080AF800:0 0809CB5E:4 0809CB5E:2 080A027E:8 080A027E:7 080A027E:6 080A027E:3 0801ACC6:2 080A04FA:1 080196F8:65535 080ACD10:1",
        "force4.ruler=197>190 force4.first=39 off55.lord=4 off55.loyalty=0>46 off147.lord=4 off147.loyalty=0>46 off41.lord=4 off41.loyalty=0>49",
        "19:5A3CD446 19:5E268CF6 15:E551CC9B 17:9A0A278A 17:E127EECF 15:08897ED6 26:ECB8D770 16:43553D3A 17:1543A747 16:E251BCEE 16:768CE94F 18:2ABFB5C1 17:F4D9BEFB "
        "17:F4D9BEFB 17:F4D9BEFB",
        "city=BBA421D1 a=FEFD2905 b=FD3BC3F7 force=1A5F3E0B realm=2B89A5E8 rest=BBB5915D",
    ),
    "two rulers die in the same month": Run(
        "t:4172:7E0D032C:2655262A o:6854:67CC802B:7AD666EB m:6854:67CC802B:7AD666EB",
        "080AF800:0 080AF800:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force3.ruler=29>54 force9.ruler=200>45 forces=10",
        "19:052865DF 20:BC76D7F2 16:E251BCEE 18:2ABFB5C1 16:AE280B34 17:1543A747 16:11B73232",
        "city=747D930A a=F8A7D950 b=0122FE1C force=2D7DB82A realm=5F39ADDE rest=E44E7233",
    ),
    "emperor dies, his heir is emperor": Run(
        "t:2405:5CFEFFE1:FCE24620 o:4921:392BE12B:D9DA1996 m:4921:392BE12B:D9DA1996",
        "080AF800:3 0809CB5E:4 0809CB5E:0 080196F8:65535 080ACD10:1",
        "force1.ruler=166>51 off166.status=100>7 city40.free=65535 forces=3",
        "19:B9327FC6 18:46E5B798",
        "city=2EE345EF a=D9F5D2B3 b=A901884D force=6E7BDEA3 realm=5EF10EDC rest=A75BCB2E",
    ),
    "ruler dies and the heir sits in another city": Run(
        "t:2300:DB607E39:568E1D23 o:4517:A19726C7:3A9191E0 m:4517:A19726C7:3A9191E0",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "force3.ruler=29>130 force3.first=28>26 city28.owner=3>255 city28.governor=29>65535 city26.governor=130 forces=10",
        "19:1E453D9A 16:D1B7E0FE 17:1543A747 16:39D0B095 18:2ABFB5C1",
        "city=A78EAD03 a=9F0DBDA9 b=5A26F230 force=D1EB3814 realm=78C25456 rest=1FCBAAC7",
    ),
    "ruler dies and a mole follows him": Run(
        "t:2245:CC1BA767:9BC27074 o:5330:6EDFF15A:59C1618B m:5330:6EDFF15A:59C1618B",
        "0809CB5E:0 080196F8:65535 080ACD10:1",
        "force3.ruler=29>28 city28.governor=29>28 city28.free=65535 forces=10",
        "19:83A182F7 17:1543A747 16:46B8A2D7 18:C3E89778",
        "city=B7A5E3D6 a=6CF3C1BB b=3B2E0AD0 force=C4E259F1 realm=342B470C rest=210DDC9F",
    ),
    "task bows, the city falls before it is finished, player": Run(
        "t:1046:4E77ED40:93D7AC5E e:6615:3CC442C4:2C1F8588",
        "0809893E:1 080B8874:14 080B8874:1 080B8874:8 080B8874:9 080B8640:2 080B8874:3 080B8640:0 080B8874:5*2 080B8874:9 080B8874:6 080B8640:2 080B8874:15 080B8C98:0 080B8C98:3 "
        "080B7326:1 080B8C98:13 080B8C98:6 080B7326:19 080B8C98:10 080B8C98:4 080B8C98:5 080B8DE8:1 0801AD14:4500 0801AD14:12184 080478D0:55 080478D0:54 0804807C:55 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1",
        "man45.task=F1>FF man45.months=11>0 off45.lord=9>1 off45.status=5054>4054 city30.owner=9>1 city30.men=40>757 city30.makes=0 city30.count=400 city30.bows=30",
        "14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 14:A87CC9B0 9:805136A1 10:E30610F4 13:F5C6574B 9:9178BC59 18:C79137E7",
        "city=ED4277E6 a=5B224808 b=6CD80698 force=CB1CCBF6 realm=D0BF2ECF rest=1A1854F9",
    ),
    "wandering ruler dies, a companion follows, computer": Run(
        "t:2305:1000F461:D04154F3 o:4966:DF9B7AB5:A01C681C m:4966:DF9B7AB5:A01C681C",
        "080B00D8:0 080196F8:65535 080ACD10:1",
        "force3.ruler=29>54 force3.at=28 off29.status=0>7 forces=10",
        "19:052865DF 18:C3E89778 16:50F89BB4 18:2ABFB5C1 16:4CEFC63E 17:1543A747",
        "city=8CD2E8F6 a=7F8BA709 b=32BD6C57 force=6AB35413 realm=EA998EEC rest=B06E54B3",
    ),
    "wandering ruler dies, a companion follows, player": Run(
        "t:2238:EEF1CDAB:2A01887F o:5309:A48B0413:DCF35F1B m:5309:A48B0413:DCF35F1B",
        "080AF800:1",
        "force3.ruler=29>38 force3.at=28 off29.status=0>7 forces=10",
        "19:5BDDD449 16:E251BCEE 16:AE280B34 16:11B73232 18:2ABFB5C1 16:8EA0CA7C 17:1543A747",
        "city=8D3809CC a=B37BC43E b=29FD8C9B force=314D8321 realm=9066135D rest=4C282AF3",
    ),
    "wandering ruler dies alone, the last player": Run(
        "e:1777:124CFB87:426A2835",
        "",
        "force3.ruler=29>65535 force3.at=28>255 off29.status=0 forces=10>9 realm.flags=1>100001",
        "18:CE887779",
        "city=D4CB2963 a=8F6AB3DF b=0E03689C force=9BDEC7AD realm=049661A1 rest=B30018E0",
    ),
    "wandering ruler raises his flag again, computer": Run(
        "t:1047:2A837F9F:1A1E1B9F o:3033:5D86DCCA:C97E486D m:3033:5D86DCCA:C97E486D",
        "080196F8:65535 080ACD10:1",
        "force9.at=24>255 force9.first=255>24 force9.men=300>0 city24.owner=255>9 city24.governor=65535>200 city24.men=0>300 off200.status=60>160",
        "18:2ABFB5C1 17:1543A747 16:50F89BB4",
        "city=7A8431FE a=1F521393 b=5DF88F8D force=CD7AE354 realm=8FF1FFFF rest=06AF365B",
    ),
    "wandering ruler raises his flag again, player": Run(
        "t:1048:A74DAE14:4989F09A o:3929:428AAC16:978E4192 m:3929:428AAC16:978E4192",
        "080199F8:3 080521D0:1",
        "force9.at=24>255 force9.first=255>24 force9.men=300>0 city24.owner=255>9 city24.governor=65535>200 city24.men=0>300 off200.status=60>160",
        "16:83629185 18:2ABFB5C1 16:F7CA6AEA 16:E251BCEE 17:1543A747",
        "city=6707A5DE a=EADF6B5F b=1DCB41F9 force=02922995 realm=07430014 rest=C1D89543",
    ),
    "wandering ruler goes on, player": Run(
        "t:1058:D2DE45DF:2A535C21 o:4080:17CE9834:BC2C269A m:4080:17CE9834:BC2C269A",
        "080199F8:0 08051BF0:27 08051C82:1",
        "force9.at=30>27 force9.gold=10 force9.food=10 force9.men=5 off200.city=30>27",
        "16:E251BCEE 18:C3E89778 16:B9418CAA 16:768CE94F 18:2ABFB5C1 17:1543A747",
        "city=1F9DE5F4 a=FA5092A5 b=7C18DE99 force=489F30BD realm=C0C84A68 rest=7DF41D59",
    ),
    "wandering ruler wins a man, computer": Run(
        "t:1113:E8B791E2:74F42853 o:3807:6B447589:E2A062EC m:3807:6B447589:E2A062EC",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "force9.at=30>28 force9.men=10 off200.next=65535>196 off196.lord=255>9 off196.status=75>74 off45.lord=255>9 off45.status=55>54",
        "16:CDE977C5 17:1543A747 16:532374D3 16:33C89DB3 18:2ABFB5C1",
        "city=93631047 a=86D20F99 b=BB3C51C3 force=9C8010B7 realm=48BAFD55 rest=AEA61F42",
    ),
    "wandering ruler wins a man, player": Run(
        "t:1109:0C027A0C:94C94B43 o:3827:EA185D90:0104B68F m:3827:EA185D90:0104B68F",
        "080B00D8:1 080199F8:0 08051BF0:29 08051C82:1",
        "force9.at=30>29 force9.men=10 off200.next=65535>196 off196.lord=255>9 off196.status=75>74 off45.lord=255 off45.status=55",
        "16:768CE94F 18:2ABFB5C1 17:1543A747 18:C3E89778 16:CDE977C5",
        "city=4ACF6282 a=6E2DEB5A b=AF0FE871 force=121A914A realm=181B2C2C rest=6A5CDA68",
    ),
    "wandering ruler asks a player for help": Run(
        "t:1105:6258FC22:4B3BE7FE o:5461:308CE0E3:A13C996B m:5461:308CE0E3:A13C996B",
        "080B00D8:1 080196F8:65535 080ACD10:1 0809CB5E:0",
        "force9.at=25 force9.gold=100>444 force9.food=100>1317 city25.gold=5000>4656 city25.food=20000>18783",
        "18:2ABFB5C1 16:46B8A2D7 17:1543A747 16:CC51F8AB 16:532374D3",
        "city=1A1FE6FD a=756D01F1 b=D77C24B7 force=902121B8 realm=125B074B rest=DF4206FA",
    ),
    "wandering player asks for help": Run(
        "t:1050:0B1C5F7E:B5E866F2 o:4207:4EEC2CAE:0E874DA8 m:4207:4EEC2CAE:0E874DA8",
        "080199F8:0 08051BF0:28 08051C82:0 080199F8:2 08051F50:1",
        "force9.at=25 force9.gold=100>116 force9.food=100>120 city25.gold=5000>4931 city25.food=20000>8099",
        "17:1543A747 16:444AF34D",
        "city=34B92ED1 a=1BF93273 b=979AEC86 force=56EF6550 realm=77F5E9D3 rest=D12B103F",
    ),
    "three wandering rulers": Run(
        "t:1050:C729FE48:9E179ACE o:3262:85C408D3:3E99408F m:3262:85C408D3:3E99408F t:4309:5703A937:7AB299FF o:6368:C6F62803:39084C4E m:6368:C6F62803:39084C4E",
        "080199F8:0 08051BF0:29 08051C82:1 080199F8:3 080521D0:1",
        "force9.at=30>255 force8.at=30 force3.at=30>28 force9.gold=500>0 force8.gold=300>225 force3.gold=100>65",
        "18:2ABFB5C1 17:1543A747 16:444AF34D 18:C3E89778 16:AE280B34 18:60EA19ED 16:CDE977C5",
        "city=D4253033 a=8863BA3C b=DD9A2924 force=52CB918C realm=EE6CA3BA rest=12CCA12F",
    ),
    "governor makes himself independent, his men were won over and his lord has allies, player": Run(
        "t:2103:CD3B85B6:C96E3178 o:3928:06219F4C:CCBC585B m:3928:06219F4C:CCBC585B",
        "080196F8:65535 080ACD10:1",
        "city39.owner=4>10 city39.governor=47 off36.lord=1 off36.loyalty=91 off42.lord=0 off42.loyalty=89 force10.ruler=65535>47 force10.first=255>39 forces=10",
        "16:E251BCEE 16:21134E26 18:2ABFB5C1",
        "city=9EA264E9 a=CDFD7444 b=6171D893 force=D07BEDB2 realm=A73A917C rest=0D347E19",
    ),
    "governor makes himself independent, player": Run(
        "t:2159:E94C1CF1:54AB02D2 o:3955:E710BCFC:9705C642 m:3955:E710BCFC:9705C642",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city39.owner=4>10 city39.governor=47 force10.ruler=65535>47 force10.first=255>39 forces=10",
        "17:1543A747 18:2ABFB5C1 16:33C89DB3",
        "city=B609ED82 a=B0CCCC32 b=72F071CE force=101DD7DE realm=70160FD1 rest=68E97AF8",
    ),
    "officer rebels and wins, computer": Run(
        "t:5261:114A59AA:6CF25775 o:6305:148A67B6:8AEC5F2C m:6305:148A67B6:8AEC5F2C",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city41.owner=4>10 city41.governor=46>152 city41.men=107 city41.love=58>45 forces=10",
        "21:1A32407F 19:C15FBF48 19:DC2F3017 16:CDE977C5",
        "city=9B964944 a=96EA9245 b=34AA37C5 force=60C07DB3 realm=24F3FA02 rest=DB614B83",
    ),
    "officer rebels and wins, player": Run(
        "t:4751:AD0C7CEB:06A374D0 o:7087:0FEBA1DC:670CA0BC m:7087:0FEBA1DC:670CA0BC",
        "080196F8:65535 080ACD10:1",
        "city41.owner=4>10 city41.governor=46>163 city41.men=107 city41.love=58>42 forces=10",
        "23:1DB748F2 16:E194AC2E 17:1543A747 16:444AF34D 16:45ED859B",
        "city=3ADDF9E8 a=39A52AF8 b=783C912B force=3F940A0B realm=FD815A92 rest=A161B654",
    ),
    "an officer rebels in a city that the player has put in charge": Run(
        "t:5022:6E97DA23:1787A7FB o:7272:80066576:6C28C45B m:7272:80066576:6C28C45B",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city41.owner=4>10 city41.governor=46>163 city41.marks=800>8000 city41.love=58>49 forces=10",
        "23:1DB748F2 16:444AF34D 18:C3E89778 17:1543A747 16:E194AC2E",
        "city=F9B2FF0F a=6E2BB5A0 b=81FF282E force=8D68E9A3 realm=BBB0B7AD rest=B01A0F15",
    ),
    "the governor of a city in charge makes himself independent, player": Run(
        "t:2655:A2DE833C:30FCABE5 o:5364:0F9FECC4:90FD0789 m:5364:0F9FECC4:90FD0789",
        "080B00D8:0 080196F8:65535 080ACD10:1",
        "city39.owner=4>10 city39.governor=47 city39.marks=800>5000 force10.ruler=65535>47 force10.first=255>39 forces=10",
        "20:A43F20E4 16:444AF34D 17:1543A747 16:33C89DB3 16:45ED859B 18:C3E89778",
        "city=989427B7 a=46B30A7F b=DEC7BC50 force=5C776CC9 realm=FAB91F17 rest=F574AC12",
    ),
    "officer rebels and loses, computer": Run(
        "t:1748:3E8A3F92:1F9762EC o:5784:2FE4696D:FE8E969E m:5784:2FE4696D:FE8E969E",
        "080B00D8:1 080196F8:65535 080ACD10:1 0809CB5E:3 0809CB5E:2 080A027E:1 0801ACC6:7700 080A04FA:1",
        "city41.owner=4 city41.governor=46 city41.men=107>76 city41.love=58>59 off163.lord=4>255 off163.city=41>27 forces=10",
        "16:CDE977C5 17:1543A747 18:4108F950 18:2ABFB5C1",
        "city=7D676A60 a=64D0FA21 b=F5BB9251 force=B87CA8E9 realm=AFF4ABE3 rest=B7937C0A",
    ),
    "officer rebels and loses, player": Run(
        "t:4306:C8B1762E:C29B292C o:6478:799D92CE:2C80ABEC m:6478:799D92CE:2C80ABEC",
        "080196F8:65535 080ACD10:1",
        "city41.owner=4 city41.governor=46 city41.men=107>76 city41.love=58>49 off163.lord=4>255 off163.city=41>26 forces=10",
        "17:35F8F696 16:43553D3A 17:1543A747 16:444AF34D 18:2ABFB5C1",
        "city=2E73E7EB a=2A02940D b=D61DB2D6 force=8E725C2B realm=4828A123 rest=6E121183",
    ),
    "no number is free for a rebel": Run(
        "t:4008:233ACA7D:23C1EFDF o:6883:37DA359F:14826433 m:6883:37DA359F:14826433",
        "080B00D8:1*2 080196F8:65535 080ACD10:1",
        "city42.owner=19 city11.owner=3 force18.ruler=10 force19.ruler=43 force20.ruler=143 forces=18",
        "18:27218EDE 19:0AC15C87 16:7D5609F1 16:9654CF1D 16:444AF34D",
        "city=434A963B a=25BD8CDE b=7407FF5F force=B5C61764 realm=8BEECD13 rest=04210118",
    ),
    "a number is free for a rebel": Run(
        "t:4199:22BA3020:BB305ABD o:5269:F026BC80:91E23E8C m:5269:F026BC80:91E23E8C",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city42.owner=19 city11.owner=3>20 force20.ruler=65535>59 forces=17",
        "22:DD017EFF 16:017EAB5F",
        "city=B61A7B19 a=676E0636 b=074226C5 force=03B75CA1 realm=AB7C64EC rest=62196BF9",
    ),
    "the last city falls, computer against computer": Run(
        "t:1109:424760B7:7218D5A9 o:4183:8C44369C:92300C8D m:4183:8C44369C:92300C8D",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city30.owner=9>1 city30.captive=65535 city30.marks=0>3000 force9.ruler=200 force9.first=30>255 force9.at=255>29 off200.lord=9 off200.status=160>4060 off200.city=30>29 "
        "realm.flags=1",
        "14:C4956C3D 20:269C5272 13:2F8F57A6 8:87A47A88 18:66C1D30F 16:768CE94F",
        "city=1615897F a=D9DD983B b=62AC829A force=7C0BF1EE realm=E03436B1 rest=6E2858F7",
    ),
    "the last city falls, computer against player": Run(
        "t:1109:EA9C7F38:2D5EABA2 o:10999:C07D018F:85623417 m:10999:C07D018F:85623417",
        "080B00D8:1 0809893E:1 080B8874:9 080B8640:1 080B8874:6 080B8640:0 080B8874:15 080B8C98:13 080B8C98:3 080B8C98:0 080B8C98:1 080B8C98:65535 080B8C98:0 080B8C98:9 "
        "080B7326:60 080B8C98:11 080B8DE8:1 0801AD14:500 0801AD14:9000 080478D0:127 080478D0:72 0804807C:72 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 080196F8:65535 080ACD10:1",
        "city30.owner=9>1 city30.captive=65535>196 city30.marks=0>1000 force9.ruler=200>65535 force9.first=30>255 force9.at=255 off200.lord=9 off200.status=160>4867 "
        "off200.city=30>255 realm.flags=1",
        "18:63771DE9 16:EF3DD298 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 14:6BD05198 9:805136A1 9:128629C4 14:A87CC9B0 13:F5C6574B 9:9178BC59 18:C79137E7 "
        "16:11B73232 16:E251BCEE 16:768CE94F",
        "city=49FB6B53 a=90E8A6F3 b=8706B371 force=99F368CB realm=3E68E553 rest=477EF15B",
    ),
    "the last city falls to a player's officers": Run(
        "t:1774:B0962875:FF632C1C o:17903:50E35D73:8BEEC565 m:17903:50E35D73:8BEEC565",
        "080B00D8:1 080196F8:9 08019142:28 080196F8:0 080198AC:2 08093CC4:26 0809366A:1 08093872:1 08093B54:6 08093BE2:1 080196F8:0 080198AC:2 08093CC4:30 080B8874:0 080B8640:2 "
        "080B8874:3 080B8640:1 080B8874:6 080B8640:2*2 080B8640:4 080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 080B8C98:2 080B8DE8:1 "
        "080B837C:2 080940CC:2000 08094164:9000 0801F278:1 08097CE0:0 080478D0:166 080478D0:187 080478D0:167 0804C264:166 0804BE5C:166 08032F54:6 0804B586:166 0804B4BC:1 "
        "0804C8F2:0*6 0808C234:1 0808C234:2 0808CBE2:2 080196F8:0 080198AC:2 08093CC4:26 0809366A:1 08093872:1 0809DB26:1 080A027E:2 0801ACC6:50 080A04FA:1 080B8874:0 080B8640:4 "
        "080B8874:3 080B8640:2 080B8874:6 080B8640:0 080B8874:15 080B8C98:0 080B7326:100 080B8C98:3 080B8C98:6 080B8C98:2*4 080B8C98:65535 080B8D22:1 080196F8:65535 080ACD10:1 "
        "0809CB5E:4 0809CB5E:3 0809CB5E:4*2 0809CB5E:0",
        "city30.owner=9>1 city30.captive=65535>196 city30.marks=0>8000 force9.ruler=200>65535 force9.first=30>255 force9.at=255 off200.lord=9 off200.status=160>4867 "
        "off200.city=30>255 realm.flags=1",
        "16:CDE977C5 16:11B73232 19:DAB3F6A6 14:C4956C3D 13:2F8F57A6 16:3E204587 12:40CEB062 8:87A47A88 18:C79137E7",
        "city=20CF0445 a=B8414D43 b=234DFAAF force=C294C300 realm=7AAA98D7 rest=EEFAADB7",
    ),
    "the last city falls and the ruler is dead": Run(
        "t:1112:86164291:6E7FC6C3 o:4572:16374D4B:1B676314 m:4572:16374D4B:1B676314",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city30.owner=9>1 city30.captive=65535 city30.marks=0>5000 force9.ruler=200>65535 force9.first=30>255 force9.at=255 off200.lord=9 off200.status=160>4867 off200.city=30>255 "
        "realm.flags=1",
        "16:E251BCEE 14:C4956C3D 20:269C5272 13:2F8F57A6 8:87A47A88 18:C79137E7",
        "city=47729087 a=1B94FA81 b=783D34CD force=01C6A25C realm=5B32B1C0 rest=CD750E08",
    ),
    "the last city of the last player falls and he wanders": Run(
        "t:1043:0C0D42ED:4A3C2F31 o:9786:339B6912:5DED7B5A m:9786:339B6912:5DED7B5A",
        "0809893E:1 080B8874:1 080B8874:0 080B8640:0 080B8874:15 080B8C98:65535 080B8C98:0 080B7326:1 080B8C98:13 080B8C98:7 080B8C98:12*2 080B8C98:6 080B8C98:12*2 080B8C98:9 "
        "080B8C98:5 080B8DE8:1 0801AD14:250 0801AD14:9000 080965B4:0 080478D0:127 0804C264:127 0804BE5C:127 08032F54:3 0804B35A:99 0804B09A:1 080BD67A:65535 0804B1D0:65535 "
        "0804BE5C:65535 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "city30.owner=9>1 city30.captive=65535>45 city30.marks=0>7000 force9.ruler=200 force9.first=30>255 force9.at=255>27 off200.lord=9 off200.status=160>4060 off200.city=30>27 "
        "realm.flags=1",
        "16:AE280B34 18:63771DE9 16:EF3DD298 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 14:A87CC9B0 9:805136A1 13:F5C6574B 9:9178BC59 18:66C1D30F 16:CDE977C5",
        "city=10CF7993 a=4207F454 b=41D29E96 force=8EB87165 realm=4F31675A rest=0E36FCAF",
    ),
    "the last city of the last player falls and the game is over": Run(
        "t:1052:C8692D32:B23B73E0 e:10336:28F42C3B:BDD14CF3",
        "0809893E:1 080B8874:0 080B8640:1 080B8874:3 080B8640:1 080B8640:2 080B8874:6 080B8640:1 080B8640:0 080B8874:9 080B8640:65535 080B8874:9 080B8640:1 080B8640:0 080B8640:1 "
        "080B8640:0 080B8640:1 080B8640:0 080B8640:1 080B8640:0 080B8640:1 080B8640:2 080B8640:0 080B8640:2*2 080B8640:65535 080B8874:0 080B8874:5 080B8874:15 080B8C98:5 "
        "080B8DE8:1 0801AD14:500 0801AD14:2 080478D0:2 080478D0:149 0804807C:2 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "city30.owner=9>1 city30.captive=65535 city30.marks=0>4000 force9.ruler=200>65535 force9.first=30>255 force9.at=255 off200.lord=9 off200.status=160>4867 off200.city=30>255 "
        "realm.flags=1>120001",
        "16:768CE94F 16:AE280B34 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 14:6BD05198 9:805136A1 10:E30610F4 13:F5C6574B 9:9178BC59 18:C79137E7",
        "city=9F481422 a=43C71291 b=297E5C96 force=CB5B4EEF realm=9FE32770 rest=E57CDFEC",
    ),
    "the attack on the last city fails": Run(
        "t:1054:80D16E3B:79723C62 o:4387:BDEBC24E:FCF2B988 m:4387:BDEBC24E:FCF2B988",
        "080196F8:65535 080ACD10:1",
        "city30.owner=9 city30.captive=65535>54 city30.marks=0>8000 force9.ruler=200 force9.first=30 force9.at=255 off200.lord=9 off200.status=160>4160 off200.city=30 "
        "realm.flags=1 city30.men=900>489",
        "16:444AF34D 14:C4956C3D 20:269C5272 13:2F8F57A6 9:03F986F5 16:4CEFC63E",
        "city=9E8F28FF a=14E30DC8 b=35E5D547 force=AB9C4306 realm=44840E1B rest=A9221985",
    ),
    "a ruler dies after his war, computer": Run(
        "t:1054:53AB55CC:D6EC1299 o:7559:3C774FC8:AD247892 m:7559:3C774FC8:AD247892 t:10541:4C8735FF:2EE33B39 o:16112:F2960102:EEEE67CF m:16112:F2960102:EEEE67CF",
        "0809CB5E:3 0809CB5E:2 080A027E:65535 0809CB5E:1 0809CB5E:4 0809CB5E:1*2 080196F8:65535 080ACD10:1 080B00D8:0 0809CB5E:0 080196F8:65535 080ACD10:1",
        "force1.ruler=202>203 force1.first=25 force9.ruler=200>65535 city28.governor=29>54 city25.governor=202>83 city30.owner=9>1 city30.marks=0>1000 off202.status=100>7 "
        "off202.lord=1 off202.city=25>28",
        "16:E251BCEE 16:768CE94F 16:4CEFC63E 17:1543A747 16:8EA0CA7C 19:CA2498EA 20:A43F20E4 14:BE9D0BB2 20:269C5272 13:2F8F57A6 8:CB860ECB 18:C79137E7 16:2EA9B522 "
        "16:45ED859B",
        "city=EBB98E4D a=FB69164F b=AC3DC7DC force=E8E7360F realm=06F88AB0 rest=1E735460",
    ),
    "a ruler does not die while his army fights, player": Run(
        "t:1110:19B701A1:7A4E21AA o:28434:FFFD3382:6F062C4A m:28434:FFFD3382:FBF99A0B t:30100:C58C0930:F8207E8F o:33075:80265770:205A6970 m:41427:BB6C59E1:53847605",
        "080B00D8:1 080196F8:9 08019142:28 080196F8:0 080198AC:2 08093CC4:255 080196F8:0 080198AC:2 08093CC4:26 080B8874:12 080B8640:2 080B8874:15 080B8C98:12 080B7326:300 "
        "080B8C98:6 080B8C98:9*2 080B8C98:0*2 080B8C98:9 080B8C98:3 080B8C98:0*2 080B8C98:4 080B8C98:6 080B8C98:12 080B7326:1 080B8C98:9 080B8C98:7 080B8C98:3 080B8C98:7 "
        "080B8C98:12 080B7326:1 080B8C98:3 080B8C98:9 080B8C98:8 080B8DE8:1 080940CC:1000 08094164:1 0801F278:1 08097CE0:1 08097D20:27 080B8874:8 080B8874:9*2 080B8874:3 "
        "080B8640:0 080B8874:15 080B8C98:9 080B8C98:11 080B8C98:14 080B8C98:5 080B8C98:8 080B8C98:5 080B8C98:8*3 080B8C98:6 080B8C98:13 080B8C98:8 080B8C98:0 080B8C98:12 "
        "080B8C98:7 080B8C98:8 080B8C98:9 080B8C98:2 080B8C98:3 080B7326:120 080B8C98:4 080B8C98:6 080B8C98:2 080B8DE8:1 08097E38:1 080478D0:212 0804C264:212 0804BE5C:212 "
        "08032F54:3 0804B35A:212 080BD67A:65535 0804B1D0:65535 0804BE5C:65535 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 080196F8:0 080198AC:2 08093CC4:26 08093D78:1 080B8874:6 080B8640:2 080B8874:15 080B8C98:11 080B8C98:14 080B8C98:0 080B8C98:11 080B8C98:4 080B8C98:14 080B8C98:3 "
        "080B8C98:2 080B8C98:3 080B8C98:12 080B8C98:9*2 080B8C98:2 080B8C98:12 080B8C98:65535 080B8D22:1 080196F8:65535 080ACD10:1 0809CB5E:1*2 0809CB5E:3*2 0809CB5E:4 0809CB5E:2 "
        "0809CB5E:0 0809CB5E:2 080A027E:5 0801ACC6:2 080A04FA:1 0809CB5E:0 080196F8:65535 080ACD10:1 0804C264:212 0804BE5C:65535 0804C264:212 0804BE5C:65535 0804C264:212 "
        "0804BE5C:65535 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 08049CEE:1 080B8C98:2 080B8DE8:1 080478D0:177 08057D02:0",
        "force1.ruler=202 force1.first=25 force9.ruler=200 city28.governor=29 city25.governor=202 city30.owner=9 city30.marks=0>7000 off202.status=100 off202.lord=1 off202.city=25",
        "16:8EA0CA7C 16:4CEFC63E 16:CDE977C5 14:D2EEF3FC 20:30E7CDB3 12:30B1A7AA 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 14:6BD05198 18:6052EA84 18:6052EA84 "
        "18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 "
        "18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 18:6052EA84 16:7139AF64 16:45ED859B 18:B46458F5 "
        "18:6052EA84 18:B46458F5 18:6052EA84 18:B46458F5 18:6052EA84 18:B46458F5 18:6052EA84 18:B46458F5 18:6052EA84 16:CE22B697 20:91180A6A 9:7FB10B91 9:BF940EC3 "
        "10:A3292CD6 9:03F986F5",
        "city=5F6A05AC a=780F4E90 b=AA8C1ACC force=42B515B2 realm=BB9ADC0A rest=B6573DA2",
    ),
    "the last city falls, the ruler is let go and dies on the road, the game is over": Run(
        "t:1049:05C6AEB0:07B05397 o:24727:33F1526C:99D867AC m:24727:33F1526C:99D867AC e:26369:B6CCF786:158F85DA",
        "080196F8:65535 080ACD10:1 0809893E:1 080B8874:13 080B8874:0 080B8640:1 080B8874:10 080B8874:3 080B8640:65535 080B8874:12 080B8640:1 080B8640:2 080B8874:11 080B8874:15 "
        "080B8C98:0 080B7326:1 080B8C98:4 080B8C98:12 080B7326:1 080B8C98:9 080B8C98:10 080B8C98:3 080B8C98:6 080B8C98:3 080B8C98:1 080B8C98:0 080B7326:59 080B8C98:7 080B8C98:9 "
        "080B8C98:1 080B8C98:2 080B8DE8:1 080B837C:1 0801AD14:392 0801AD14:1 080478D0:127 080478D0:72 0804807C:72 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "080B8C98:2 080B8DE8:1 080478D0:78 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "city30.owner=9>1 city30.captive=65535>45 city30.marks=0>5000 force9.ruler=200>65535 force9.first=30>255 force9.at=255 off200.lord=9 off200.status=100>0 off200.city=30 "
        "realm.flags=1>100001",
        "16:46B8A2D7 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 14:6BD05198 18:B46458F5 18:B46458F5 "
        "18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 9:128629C4 18:B46458F5 10:E30610F4 20:D6066F57 9:805136A1 13:F5C6574B 9:9178BC59 "
        "18:66C1D30F 18:C79137E7",
        "city=A9CD8740 a=D801DA89 b=2B0C6938 force=47973FE6 realm=50D19EBB rest=F3FBD81B",
    ),
    "the last two rulers die in the same month, nobody plays": Run(
        "e:2683:58C35A9A:2D964A41",
        "",
        "force9.ruler=200>65535 force1.ruler=202>65535 city30.owner=9>255 forces=2>0 realm.flags=1>100001",
        "18:736DC682 18:C79137E7",
        "city=3109D433 a=D0A610DE b=EE41964F force=C6C6901E realm=AC7089FB rest=9B525200",
    ),
    "a joint attack against a ruler who dies alone": Run(
        "t:3375:635DF082:7E58C326 o:12182:0280C4FE:BA4709B6 m:12182:0280C4FE:BA4709B6",
        "080B00D8:0 080196F8:65535 080ACD10:1 0809893E:0 080B8874:11 080B8874:15 080B8C98:12 080B8C98:13 080B8C98:14 080B8DE8:1 080478D0:78 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:0 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1",
        "force9.ruler=200>65535 force7.joint=9>255 force8.joint=9>255 force4.joint=6>255 forces=10>9",
        "18:C79137E7 19:C15FBF48 19:DC2F3017 14:BC9015B4 22:32989773 13:A054EC74 9:12D00C0D 13:7A1DEC99 9:03F986F5 18:D23D226A",
        "city=F73D6053 a=E235FD76 b=C1D88AD8 force=AC9539B6 realm=8F4BFB3A rest=27B9C3E5",
    ),
    "the country is united by a computer, the player loses": Run(
        "t:1044:5E7EA8CA:12565B17 o:14547:50967A5E:C5F35656 e:14980:7FE73DCB:67EA082A",
        "080196F8:65535 080ACD10:1 0809CB5E:3*2 0809CB5E:0 0809893E:1 080B8874:9 080B8640:1 080B8874:5 080B8874:3 080B8640:1*2 080B8640:2 080B8874:12 080B8640:2*2 080B8640:0 "
        "080B8874:12 080B8874:9 080B8874:7 080B8874:15 080B8C98:65535 080B8C98:6 080B8C98:3 080B7326:1 080B8C98:6 080B8C98:65535 080B8C98:9 080B8C98:6 080B8C98:3 080B7326:32 "
        "080B8C98:6 080B8C98:4 080B8C98:10 080B8C98:4 080B8C98:12 080B8C98:6 080B8C98:3 080B7326:45 080B8C98:9 080B8C98:0 080B8C98:10 080B8C98:3 080B7326:0 080B8C98:5 080B8DE8:1 "
        "0801AD14:500 0801AD14:9000 080478D0:20 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:0 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:0 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080B8874:15 080B8C98:2 080B8DE8:1 080478D0:51 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "city30.owner=9>1 city30.marks=0>6000 force9.ruler=200 force1.ruler=202 force9.at=255>30 realm.flags=1>100001",
        "19:E40D7973 21:0351E2A0 18:63771DE9 17:EC8DA6A7 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 14:6BD05198 10:E30610F4 14:A87CC9B0 20:D6066F57 9:805136A1 "
        "13:F5C6574B 9:9178BC59 18:66C1D30F",
        "city=B5C0CC81 a=3297429F b=543FE183 force=E47E18B7 realm=0AA826C6 rest=C7051CBF",
    ),
    "the country is united by a player's officers": Run(
        "t:1418:40EC5329:64B46DBB o:23696:501A4F4A:FC0CE2C0 e:31723:DEE65913:1A8CE97E",
        "080B00D8:1*6 080196F8:9 08019142:28 080196F8:0 080198AC:2 08093CC4:30 080B8874:0 080B8640:2 080B8874:3 080B8640:0 080B8874:6 080B8640:0 080B8640:2 080B8640:0 080B8640:1 "
        "080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 080B8C98:2 080B8DE8:1 080940CC:2000 08094164:9000 0801F278:1 08097CE0:0 080478D0:187 "
        "080478D0:164 080478D0:189 0804C264:187 0804BE5C:187 08032F54:5 0804B586:187 0804B4BC:1 0804C8F2:0*4 0808CBE2:1 080196F8:0 080198AC:2 08093CC4:28 0809366A:1 08093872:1 "
        "0809DB26:1 080A027E:5 0801ACC6:50 080A04FA:1 080B8874:0 080B8640:1 080B8874:3 080B8640:5 080B8874:6 080B8640:0 080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B7326:300 "
        "080B8C98:6 080B7326:300 080B8C98:2 080B8DE8:1 080940CC:2000 08094164:9000 0801F278:1 080965B4:5 08097CE0:0 080478D0:196 080478D0:195 080478D0:193 0804C264:196 "
        "0804BE5C:196 08032F54:6 0804B586:196 0804B4BC:1 0804C8F2:0*5 0808C234:0 0808C234:2 0808CBE2:1 080196F8:0 080198AC:2 080196F8:65535 080ACD10:1",
        "city30.owner=9>1 city30.marks=0>4000 force9.ruler=200>196 force1.ruler=202 force9.at=255>27 realm.flags=1>100001",
        "14:C4956C3D 13:2F8F57A6 10:092E2FE3 9:F8AE16D3 9:25A190F4 23:460BF07E 12:40CEB062 8:87A47A88 19:5A3CD446 14:D0181CE7 13:82EF4DB9 18:B46458F5 18:B46458F5 "
        "18:B46458F5 18:B46458F5 18:B46458F5 13:F99FF473 12:BF53C366 8:87A47A88 18:7F1DD390 13:7EC4D5D7",
        "city=BD806AE7 a=AB0E15BA b=B3F47251 force=DE3D8FE2 realm=BE44C433 rest=5027E03A",
    ),
    "the last other ruler dies, his empty city is taken and the country is united": Run(
        "t:2679:2882A717:BD16A85C o:3064:7E7944C7:05D5A933 m:3064:7E7944C7:05D5A933 t:4098:FB1E99AC:C7204377 o:5166:6993B2FD:A14FD488 e:5599:0BD030B3:14733452",
        "",
        "force9.ruler=200>65535 force1.ruler=202 city30.owner=9>1 forces=2>1 realm.flags=1>100001",
        "18:C79137E7 18:2D17D7D8",
        "city=51ABCBA1 a=8247D428 b=D07C965C force=6ECC98E0 realm=DEAD5CD8 rest=E4D70196",
    ),
    "the last other ruler dies and his empty city keeps the country from being united": Run(
        "t:9705:6B5A02D6:5F682D92 o:9708:242E2023:E950A2BD m:9708:242E2023:E950A2BD",
        "080B00D8:0 080B00D8:1*4 080B00D8:0 080B00D8:1*3 080196F8:65535 080ACD10:1",
        "force9.ruler=200>65535 force1.ruler=202 city30.owner=9>255 forces=2>1 realm.flags=1",
        "18:C79137E7 20:BCA33120 20:7BC6C1C9 20:1A4BAA66 20:87E7B5C5 19:3595D454 16:C54F9F14 16:2A76AF4E 18:B7F6C095 15:4E717B2D 18:B7F6C095 16:3D833A40 18:B7F6C095",
        "city=099C248B a=F3C01231 b=0D839E99 force=10B89F69 realm=001D7B7F rest=EEF7DCD5",
    ),
    "task drill ends, player": Run(
        "t:1052:6C424EA0:6985BDAC o:2862:714101A7:F195B899 m:2862:714101A7:F195B899",
        "080196F8:65535 080ACD10:1",
        "man152.task=F0>FF man152.months=11>0 off152.status=5074>74 off152.city=41 off152.lord=4 city41.owner=4 city41.drill=40>41 city41.spirit=40>41",
        "17:1543A747 19:467ADBB3 16:33C89DB3 18:2ABFB5C1",
        "city=7127D4D2 a=CAD02FC8 b=EB2B9068 force=DB8897D4 realm=0BA44FD6 rest=733D1EF5",
    ),
    "task bows ends, computer": Run(
        "t:1112:4DB964E5:10D79B62 o:2930:6513203B:CDBD5160 m:2930:6513203B:CDBD5160",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man152.task=F1>FF man152.months=11>0 off152.status=5074>4074 off152.city=41 off152.lord=4 city41.owner=4 city41.makes=0>FF city41.count=400>0 city41.bows=60>0",
        "18:2ABFB5C1 16:43553D3A 17:1543A747",
        "city=4782ABCC a=D24EAA9F b=C731CE3B force=89FECFB3 realm=9AAACA19 rest=FDD220C9",
    ),
    "task strong ends, player": Run(
        "t:1045:37602F6A:915792EF o:4175:23E6586D:C943AF58 m:4175:23E6586D:C943AF58",
        "080196F8:65535 080ACD10:1",
        "man152.task=F1>FF man152.months=11>0 off152.status=5074>74 off152.city=41 off152.lord=4 city41.owner=4 city41.makes=1>FF city41.count=200>0 city41.strong=10>35",
        "16:951264D0 16:768CE94F 18:2ABFB5C1 17:1543A747 16:CC51F8AB 16:8EA0CA7C 16:444AF34D",
        "city=6AAF0CE8 a=37EB1BB6 b=39B9F6B0 force=4936E8D5 realm=6CFCA08D rest=0A04F4B6",
    ),
    "a handful of bows ends before its months, player": Run(
        "t:1112:CA29D27F:59EC945C o:2066:2B30860E:0723583D m:2066:2B30860E:0723583D",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man152.task=F1>FF man152.months=33>0 man163.task=FF off152.status=5074>74 city41.bows=60>77 city41.makes=0>FF city41.count=17>0",
        "17:1543A747 15:136720EA",
        "city=BB1AAD41 a=FA3840F9 b=9FB30403 force=695E66C3 realm=6B917900 rest=67D0071D",
    ),
    "task rams ends, player": Run(
        "t:1051:201C3086:35DAF0E2 o:2889:C7C270C3:ACEB54CB m:2889:C7C270C3:ACEB54CB",
        "080196F8:65535 080ACD10:1",
        "man152.task=F1>FF man152.months=11>0 off152.status=5074>74 off152.city=41 off152.lord=4 city41.owner=4 city41.makes=3>FF city41.count=1>0 city41.rams=0>1",
        "16:768CE94F 18:2ABFB5C1 16:85C439C5 17:1543A747",
        "city=FF7CB785 a=4042FB8D b=DEC18EA8 force=01F27D86 realm=2704A767 rest=F9360201",
    ),
    "task stones ends, player": Run(
        "t:1047:7FCE3FF3:9F8794EA o:2790:2F1B4B25:D8BC88D6 m:2790:2F1B4B25:D8BC88D6",
        "080196F8:65535 080ACD10:1",
        "man152.task=F1>FF man152.months=11>0 off152.status=5074>74 off152.city=41 off152.lord=4 city41.owner=4 city41.makes=4>FF city41.count=1>0 city41.stones=0>1",
        "18:2ABFB5C1 16:E251BCEE 17:1543A747 17:5808D344",
        "city=265C3DA3 a=BD0855BB b=2828F447 force=1ABC65A3 realm=2165199E rest=FED1C931",
    ),
    "task spies ends, player": Run(
        "t:1110:F154984C:F29CED00 o:4198:8B3E4B7E:1FFBC96B m:4198:8B3E4B7E:1FFBC96B",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man152.task=F2>FF man152.months=11>0 off152.status=D074>8074 off152.city=41 off152.lord=4 city41.owner=4 man152.area=2",
        "16:444AF34D 16:43553D3A 17:1543A747 16:45ED859B 16:768CE94F 18:2ABFB5C1 16:E6C38FEC",
        "city=FBADA65C a=522E2E71 b=06529EF1 force=90FC5650 realm=F5815795 rest=8AE86C7B",
    ),
    "task search ends, player": Run(
        "t:1052:0B58F4A1:D4D7B3A2 o:3316:EBCAD65B:AB806398 m:3316:EBCAD65B:AB806398",
        "080196F8:65535 080ACD10:1",
        "man152.task=F3>FF man152.months=11>0 off152.status=D074>8074 off152.city=41 off152.lord=4 city41.owner=4 man152.area=5 city41.free=65535>210",
        "17:1543A747 18:2ABFB5C1 18:C3E89778 16:E194AC2E 17:C993E716",
        "city=8FC04800 a=41ACDBCC b=29C0E9FD force=4967BE66 realm=B142E65B rest=88671DFD",
    ),
    "investment dev in a poor city, player": Run(
        "t:1108:BCEEDF94:8A9B103B o:3787:EF23ECB7:A745AEE6 m:3787:EF23ECB7:A745AEE6",
        "080B00D8:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "city41.dev=4>16 city41.fund0=900>808 city41.work0=A30098 man152.task=F",
        "16:E251BCEE 18:C3E89778 17:1543A747 16:AD7D2C78 18:2ABFB5C1",
        "city=0032EA94 a=D1B35ED5 b=F7069A8E force=1920D267 realm=2CF56417 rest=09228E99",
    ),
    "investment flood in a poor city, computer": Run(
        "t:1050:BC16B0EF:0B970922 o:3438:F9FCE623:9D2196ED m:3438:F9FCE623:9D2196ED",
        "080196F8:65535 080ACD10:1",
        "city41.flood=4>16 city41.fund1=900>489 city41.work1=A30098>2E00A3 man152.task=1F>F",
        "18:2ABFB5C1 16:46B8A2D7 18:C3E89778 17:1543A747",
        "city=BECC260E a=BBEB0AB5 b=5036EE49 force=D3E142BD realm=686A1DDD rest=49CAAA2C",
    ),
    "investment trade in a poor city, player": Run(
        "t:1110:A7CDEF89:C17E6C4A o:3025:9F547C19:EB73641B m:3025:9F547C19:EB73641B",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city41.trade=4>16 city41.fund2=900>808 city41.work2=A30098 man152.task=2F",
        "17:1543A747 16:21134E26 18:2ABFB5C1",
        "city=CDDF2FE5 a=E9683358 b=EF0F3BF9 force=52006E64 realm=757D7D47 rest=0CB523AD",
    ),
    "investment tech in a poor city, computer": Run(
        "t:1049:4F6ADEE0:084313A4 o:2542:3E9A58F7:425D35F6 m:2542:3E9A58F7:425D35F6",
        "080196F8:65535 080ACD10:1",
        "city41.tech=4>16 city41.fund3=900>0 city41.work3=A30098>FFFFFFFF man152.task=3F>0",
        "17:1543A747 18:2ABFB5C1",
        "city=6A44E670 a=452A423B b=9EC23DBC force=E4E5D84B realm=20739F85 rest=49538866",
    ),
    "task trade goes on, player": Run(
        "t:1048:530A3508:FBE3C940 o:3814:61303C3D:9CE8B4CB m:3814:61303C3D:9CE8B4CB t:4866:A53592D2:23819CC7 o:6398:6915B7B9:DBD5CF12 m:6398:6915B7B9:DBD5CF12",
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "man152.task=2F man152.months=0 off152.status=74 off152.city=41 off152.lord=4 city41.owner=4 city41.trade=90>94 city41.fund2=800>573 city41.work2=A30098",
        "17:1543A747 16:50F89BB4 16:444AF34D 18:2ABFB5C1 16:45ED859B 16:E194AC2E 16:21134E26",
        "city=29695F3E a=CB3FC069 b=F145D64E force=0FFFB9B8 realm=33ED094D rest=23BA23DF",
    ),
    "task drill, the man dies, player": Run(
        "t:4783:A5E1FB88:46B0F217 o:9215:542590BD:DAAC3037 m:9215:542590BD:DAAC3037",
        "080196F8:65535 080ACD10:1",
        "man54.task=F0>FF man54.months=44>0 off54.status=5001>4007 off54.city=28 off54.lord=3 city28.owner=3 city28.drill=40 city28.spirit=40",
        "17:099FDF05 17:60157D52 18:2695D1CC 16:1D34E1DA 16:768CE94F 18:2ABFB5C1 16:83629185 18:C3E89778 17:1543A747 16:11B73232 16:444AF34D",
        "city=0885DE33 a=9ADC88F5 b=B57A7584 force=4A75E9BC realm=EBCE0FD5 rest=4502E4B9",
    ),
    "a small garrison is drilled for four months, computer": Run(
        "t:1049:9F41AAE2:33C237EC o:3056:B4E66AFF:84E9982A m:3056:B4E66AFF:84E9982A",
        "080196F8:65535 080ACD10:1",
        "man152.task=F0>10 man152.months=44>43 man163.task=F0>10 off152.status=5074 city41.drill=20>24 city41.spirit=20>23",
        "17:1543A747 18:2ABFB5C1 16:46B8A2D7",
        "city=6079219C a=0E029F34 b=F0834F73 force=B24E9318 realm=1E899A91 rest=1B1DF466",
    ),
    "task bows, the ruler dies, computer": Run(
        "t:3797:37D1409F:D1106741 o:5184:7231B9B5:627C9A39 m:5184:7231B9B5:627C9A39",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man54.task=F1>2F man54.months=44>0 off54.status=5071>4170 off54.city=28 off54.lord=3 city28.owner=3 force3.ruler=29>54 city28.governor=29>54 city28.makes=0 "
        "city28.count=400 city28.bows=30",
        "19:052865DF 17:1543A747 18:2ABFB5C1",
        "city=AF194048 a=19FF240C b=18961FDD force=0E3BB38D realm=572CD81E rest=152DCD8C",
    ),
    "task spies, the ruler dies, player": Run(
        "t:2967:52816045:BD254A73 o:4900:B7FEF86F:3CEC73F5 m:4900:B7FEF86F:3CEC73F5",
        "080AF800:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "man54.task=F2>FF man54.months=44>0 off54.status=D071>C170 off54.city=28 off54.lord=3 city28.owner=3 force3.ruler=29>54 city28.governor=29>54 man54.area=2",
        "19:052865DF 16:4CEFC63E 17:1543A747 18:2ABFB5C1",
        "city=7E471FAB a=D9BB1FF6 b=89F7968E force=BDE1C59E realm=67B7DC72 rest=2AAEA294",
    ),
    "task rams, the city falls, player": Run(
        "t:1051:7D9812EC:CFB44D53 o:9545:D73340E2:50ED7FB8 m:9545:D73340E2:50ED7FB8",
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 0809893E:1 080B8874:11 080B8874:0 080B8640:2 080B8874:7 080B8874:1 080B8640:1 080B8874:6 080B8640:1 080B8640:0 "
        "080B8874:11 080B8874:15 080B8C98:9 080B8C98:3 080B8C98:9 080B8C98:4 080B8C98:3 080B8C98:10 080B8C98:9*2 080B8C98:1 080B8C98:9 080B8C98:14 080B8DE8:1 0801AD14:4500 "
        "0801AD14:1 080478D0:54 080478D0:126 0804807C:54 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "man45.task=F1>FF man45.months=44>0 off45.status=5054>4254 off45.city=30 off45.lord=9 city30.owner=9>1 city30.makes=3 city30.count=1 city30.rams=0",
        "16:768CE94F 16:46B8A2D7 16:AE280B34 18:63771DE9 19:0AC15C87 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 9:805136A1 9:128629C4 10:E30610F4 13:F5C6574B "
        "9:9178BC59 18:66C1D30F 16:11B73232",
        "city=E841C17D a=C44B1D46 b=9BB06B2B force=BD1B6A33 realm=C8DECD51 rest=CDDA029A",
    ),
    "task search, the city falls, computer": Run(
        "t:1113:F4D48802:F4527857 o:4280:84EB0466:30BF9021 m:4280:84EB0466:30BF9021",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man45.task=F3>FF man45.months=44>0 off45.status=D054>C857 off45.city=30 off45.lord=9 city30.owner=9>1 man45.area=5 city30.free=65535",
        "16:E251BCEE 14:C4956C3D 20:269C5272 13:2F8F57A6 8:87A47A88 18:66C1D30F",
        "city=6082BF2A a=8CA1D6CD b=F0314101 force=7D08C65F realm=38F5D12B rest=3A3F3B73",
    ),
    "task spies, the governor makes himself independent, computer": Run(
        "t:1959:2A651311:C22B868C o:4300:93907B35:F1DE83B8 m:4300:93907B35:F1DE83B8",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man152.task=F2>2F man152.months=44>0 off152.status=D074>C074 off152.city=41 off152.lord=4>10 city41.owner=4>10 man152.area=2",
        "18:2ABFB5C1 17:1543A747 16:E194AC2E 18:C3E89778",
        "city=3C0337FF a=667A7DDF b=23FB2EDA force=43A57747 realm=108C1165 rest=C07A2AB1",
    ),
    "task dev, the governor makes himself independent, player": Run(
        "t:2535:BAD83694:702CF6AF o:4867:D6913071:D0196CAF m:4867:D6913071:D0196CAF",
        "080196F8:65535 080ACD10:1",
        "man152.task=F>FF man152.months=0 off152.status=74>75 off152.city=41 off152.lord=4>255 city41.owner=4>10 city41.dev=90 city41.fund0=800>0 city41.work0=A30098>FFFFFFFF",
        "16:E251BCEE 16:E194AC2E 16:9502A876 17:1543A747",
        "city=6C306BAE a=15A1E7EF b=5CC92B1E force=6750C610 realm=1BB19D4B rest=2C2ECB9C",
    ),
    "task search, an officer rebels, player": Run(
        "t:2326:A8671A2D:C1BCB6D7 o:5433:4EE863DC:6E6FB455 m:5433:4EE863DC:6E6FB455",
        "080196F8:65535 080ACD10:1",
        "man152.task=F3>FF man152.months=44>0 off152.status=D074>C074 off152.city=41 off152.lord=4>10 city41.owner=4>10 man152.area=5 city41.free=65535",
        "23:1DB748F2 16:3B1774D5 16:43553D3A 17:1543A747 16:76F36CA5 16:E194AC2E 16:E251BCEE",
        "city=EFF58D24 a=C6B9E30A b=638775E2 force=270E12F4 realm=A33BBB7B rest=AAD3A369",
    ),
    "task tech, an officer rebels, computer": Run(
        "t:2192:175B4137:77D16FC8 o:5393:6AF19BF7:2F7F64FD m:5393:6AF19BF7:2F7F64FD",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man152.task=3F>2F man152.months=0 off152.status=74>4074 off152.city=41 off152.lord=4>10 city41.owner=4>10 city41.tech=150 city41.fund3=800>0 city41.work3=A30098>FFFFFFFF",
        "21:B69A082B 18:C3E89778 16:21134E26 18:2ABFB5C1 16:8EA0CA7C 16:E194AC2E 17:1543A747",
        "city=F8BB7259 a=3463983B b=F32F6457 force=7D364047 realm=1473B51E rest=AA638B29",
    ),
    "task dev, the man leaves for want of pay, computer": Run(
        "t:3424:9DD5486D:2BC731C1 o:19059:66A2899B:EFE67460 m:19059:66A2899B:EFE67460",
        "0808EF3E:1 0808EC88:1 080196F8:65535 080ACD10:1 0809893E:1 080B8874:1 080B8874:14 080B8874:3 080B8640:5 080B8874:7 080B8874:6 080B8640:5 080B8640:1 080B8874:5 080B8874:12 "
        "080B8640:1 080B8640:4 080B8874:15 080B8C98:3 080B7326:0 080B8C98:5 080B8DE8:1 080B837C:1 0801AD14:0 0801AD14:3000 080478D0:114 080478D0:109 080478D0:36 0804807C:36 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 080B8874:15 080B8C98:2 080B8DE8:1 080478D0:87 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "man54.task=F>FF man54.months=0 off54.status=71>75 off54.city=28 off54.lord=3>255 city28.owner=3 city28.dev=90 city28.fund0=800>653 city28.work0=260036>FFFF0026",
        "19:C15FBF48 19:DC2F3017 16:CDE977C5 16:E194AC2E 23:F70FB4B8 18:A3201DBC 19:0AC15C87 14:BC9015B4 22:32989773 12:65D63E16 9:23324064 9:9EECE9CC 9:6A5ADFFD "
        "14:3CA7E3F6 20:1AFDA8A5 9:12D00C0D 13:7A1DEC99 9:03F986F5 18:D23D226A",
        "city=2AB4671E a=BFEDA5CD b=64F52824 force=D9470A59 realm=A18DE266 rest=E0E1CCDE",
    ),
    "task drill, the man leaves for want of pay, player": Run(
        "t:2536:A6CD0C15:3FFDE144 o:4866:CD1C53B7:11C23E12 m:4866:CD1C53B7:11C23E12",
        "080196F8:65535 080ACD10:1",
        "man54.task=F0>FF man54.months=44>0 off54.status=5071>4075 off54.city=28 off54.lord=3>255 city28.owner=3 city28.drill=40 city28.spirit=40",
        "25:5CA78AA4 17:78D7D190 16:11B73232 16:E251BCEE 18:2ABFB5C1 17:1543A747",
        "city=AE558F01 a=E21CFD31 b=12BDD3E0 force=BCFE57D9 realm=46FACD75 rest=5C7BD1D7",
    ),
    "task tech is finished in the month of a siege that fails, computer": Run(
        "t:1105:652B0DCC:05BBAE2C o:3910:2FBED9A8:CA557118 m:3910:2FBED9A8:CA557118",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man45.task=3F>FF man45.months=0 off45.lord=9 off45.status=54>4054 city30.owner=9 city30.men=2500>1929 city30.tech=90>91 city30.fund3=200>0 city30.work3=C4002D>FFFFFFFF",
        "16:444AF34D 14:C4956C3D 20:269C5272 12:4BEBF264 9:03F986F5",
        "city=A11AA213 a=E980CAD0 b=14FC1248 force=CA4ABF5C realm=B1ABAE33 rest=A339B7FE",
    ),
    "task bows is finished in the month of a siege that fails, computer": Run(
        "t:1109:79CB138E:D360ECF8 o:3430:E4C611A5:AB2FFAC2 m:3430:E4C611A5:AB2FFAC2",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man45.task=F1>FF man45.months=11>0 off45.lord=9 off45.status=5054>4054 city30.owner=9 city30.men=2500>1977 city30.makes=0>FF city30.count=400>0 city30.bows=30>48",
        "14:C4956C3D 20:269C5272 12:4BEBF264 9:03F986F5",
        "city=02E24DE4 a=F110E433 b=BD20B2E4 force=7237FDE2 realm=C5CB30DF rest=3C357559",
    ),
    "task drill, the man is won over": Run(
        "t:1111:5E278893:838AABB5 o:10661:D71D27C4:A05F0E63 m:10661:D71D27C4:A05F0E63",
        "080B00D8:1 080196F8:1 080198AC:1 080990C8:28 080991C2:1 08099208:1 0809927E:8 0809B092:1 0809B0CC:500 0809B184:1 080196F8:1 080198AC:1 080990C8:23 080991C2:2 08099208:1 "
        "0809927E:8 0809B092:1 0809B0CC:1 0809B184:1 080196F8:1 080198AC:1 080990C8:26 080991C2:4 08099208:1 0809927E:3 0809B092:1 0809B0CC:1000 0809B184:1 080196F8:1 080198AC:1 "
        "080990C8:35 080991C2:0 08099208:1 0809927E:4 0809B092:1 0809B0CC:1000 0809B184:1 080196F8:1 080198AC:1 080990C8:23 080991C2:3 08099208:1 0809927E:4 0809B092:1 "
        "0809B0CC:140 0809B184:0 080196F8:1 080198AC:1 080990C8:26 080991C2:3 08099208:1 0809927E:1 0809B092:1 0809B0CC:2 0809B184:1 080196F8:65535 080ACD10:1",
        "man54.task=F0>FF man54.months=44>0 off54.status=5071>4074 off54.city=28>25 off54.lord=3>1 city28.owner=3 city25.gold=9000>8500 city28.drill=40 city28.spirit=40",
        "18:2ABFB5C1 16:33C89DB3 17:1543A747 16:46B8A2D7 18:4108F950",
        "city=BDF76BBE a=FABC4567 b=043EB4D0 force=03A97C9B realm=7C55CADD rest=63E9E1BC",
    ),
    "investment dev, the money runs out, player": Run(
        "t:1047:C7E74157:40D40395 o:3399:BC72E184:82188E9A m:3399:BC72E184:82188E9A",
        "080196F8:65535 080ACD10:1",
        "city41.dev=90 city41.fund0=30>0 city41.work0=A30098 man152.task=F",
        "16:444AF34D 18:2ABFB5C1 21:26278D79 18:C3E89778 17:1543A747",
        "city=5EA3C1FF a=CBFC4C21 b=633DD6FC force=A38A3701 realm=CB307853 rest=182B4083",
    ),
    "investment tech, the money runs out, computer": Run(
        "t:1046:94305721:9B60740C o:3264:FF05D30C:3A4619AC m:3264:FF05D30C:3A4619AC",
        "080196F8:65535 080ACD10:1",
        "city41.tech=150 city41.fund3=30>0 city41.work3=A30098>FFFFFFFF man152.task=3F>1F",
        "17:1543A747 18:C3E89778 16:50F89BB4 16:E194AC2E",
        "city=E1321405 a=DE08C170 b=355586B6 force=A42D68F2 realm=58CBE07B rest=709D29BA",
    ),
    "investment tech, one man and enough money, player": Run(
        "t:1046:DA392061:BACD9880 o:3361:DAD7D324:69860EF0 m:3361:DAD7D324:69860EF0 t:4412:0DC7F99C:0B5B5255 o:6247:68725F76:2055B2EC m:6247:68725F76:2055B2EC",
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city41.tech=150 city41.fund3=9000>8746 city41.work3=FFFF0098 man152.task=3F",
        "18:2ABFB5C1 16:E194AC2E 16:E251BCEE 17:1543A747 16:AD7D2C78 18:94A674AC 18:C3E89778",
        "city=9FC2AF07 a=4D11157C b=97F4065E force=E2F1BF25 realm=11B1B03E rest=512CE7A4",
    ),
    "task bows is broken off by a siege that fails, computer": Run(
        "t:1109:9926C4F5:A11908CD o:4304:B28FB0DF:487DFB1B m:4304:B28FB0DF:487DFB1B",
        "080B00D8:0 080196F8:65535 080ACD10:1",
        "man45.task=F1>FF man45.months=11>0 off45.lord=9 off45.status=5054>4054 city30.owner=9 city30.men=2500>1927 city30.makes=0 city30.count=400 city30.bows=30",
        "16:768CE94F 14:C4956C3D 20:269C5272 12:4BEBF264 9:03F986F5 16:11B73232",
        "city=E6E47908 a=6D4A5BF5 b=95C54F79 force=D22EC74F realm=5BD20E96 rest=6D1E8EE0",
    ),
    "a player orders drill": Run(
        "t:1054:052120AC:0130C3C4 o:4046:68980764:8B78FABF m:4046:68980764:8B78FABF t:5099:8B2DB33E:55F67A65 o:6490:C60BC35A:BB7D0309 m:6490:C60BC35A:BB7D0309",
        "080196F8:0 080198AC:4 080949D2:1,2,4 08094A2C:11 08094A72:1 080196F8:0 080198AC:4 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city39.gold=9000 city40.gold=9000 city41.gold=9000 city42.gold=9000 city41.men=400 city41.drill=30 man152.task=FF man152.months=0",
        "10:1C329624 16:444AF34D 16:21134E26 18:2ABFB5C1 17:1543A747 18:60EA19ED 16:45ED859B",
        "city=712907BA a=C9C08840 b=D5496DBB force=3E156C82 realm=6D9E9AF6 rest=FE0B4D85",
    ),
    "a player orders workshop": Run(
        "t:1102:51949F06:9048253C o:3724:5254A42D:B40F110F m:3724:5254A42D:B40F110F t:4773:B3189667:1FAAF13A o:7199:2CD1039D:A01ED8D9 m:7199:2CD1039D:A01ED8D9",
        "080B00D8:1 080196F8:0 080198AC:5 08094FC6:1 08095070:4 08094AEE:1 080196F8:0 080198AC:5 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 08005A7A:1",
        "city39.gold=9000 city40.gold=9000>6692 city41.gold=9000 city42.gold=9000 city41.men=400>298 city41.drill=30 man152.task=FF man152.months=0",
        "18:2ABFB5C1 16:444AF34D 16:E194AC2E 17:1543A747 12:9CD88DBB 16:11B73232 16:76F36CA5 19:FA89965A 12:F6BD6DAB",
        "city=60341C38 a=F8A954B0 b=A1ECC6CD force=FA673CE8 realm=1DA732C9 rest=D0EFD968",
    ),
    "a player orders spies": Run(
        "t:1107:CC4756E3:9D49664F o:4093:5E041E61:E538AE7B m:4093:5E041E61:E538AE7B t:5136:010748EC:8B6B132A o:6616:42AC8DE9:18EB605B m:6616:42AC8DE9:18EB605B",
        "080B00D8:1 080196F8:0 080198AC:6 080954C2:0 0801B7F8:38 0801B8EA:1 080953EC:3 08095418:1 080196F8:0 080198AC:6 0801EBCE:1 0801B7F8:14 0801B8EA:1 080953EC:1 08095418:1 "
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city39.gold=9000 city40.gold=9000 city41.gold=9000 city42.gold=9000 city41.men=400 city41.drill=30 man152.task=FF man152.months=0",
        "17:1543A747 18:2ABFB5C1 19:DAB3F6A6 19:DAB3F6A6 16:33C89DB3 18:BA2875F0 16:8EA0CA7C",
        "city=C1505233 a=E49BD6C6 b=95394141 force=C3084932 realm=DC05283B rest=91E44927",
    ),
    "a player orders search": Run(
        "t:1111:23E688E6:D8A2717A o:4193:7F97E0C7:7C9E4CCC m:4193:7F97E0C7:7C9E4CCC t:5239:2EE2A678:EBCE029E o:6560:7822ACF1:9B8D519A m:6560:7822ACF1:9B8D519A",
        "080B00D8:1 080196F8:1 080198AC:0 08098F3A:1 0801B7F8:41 0801B8EA:1 08098E78:1 080196F8:1 080198AC:0 08098F3A:0 0801B7F8:65535 080196F8:65535 080ACD10:1 080196F8:65535 "
        "080ACD10:1",
        "city39.gold=9000 city40.gold=9000 city41.gold=9000 city42.gold=9000 city41.men=400 city41.drill=30 man152.task=FF man152.months=0",
        "16:768CE94F 18:2ABFB5C1 16:444AF34D 17:1543A747 16:E194AC2E 16:76F36CA5 18:60EA19ED",
        "city=175F466F a=9AEDEC79 b=0C02574D force=0F7697CF realm=F68DCE16 rest=D400ED73",
    ),
    "a player orders transport": Run(
        "t:1051:C8FC97E2:95CE88DC o:6428:A9AD111C:08F8DC2D m:6428:A9AD111C:08F8DC2D t:7475:C7C5F905:A530D154 o:9266:B0F35490:EF4FF9ED m:9266:B0F35490:EF4FF9ED",
        "080196F8:0 080198AC:1 08092ECA:42 0801EBCE:1 08095D1C:4500 08095D1C:20000 08095D1C:200 08095D1C:50 08095D1C:1 08095D1C:40 0809301A:1 080196F8:0 080198AC:1 08092ECA:39 "
        "08092F3E:3 08095D1C:4500 08095D1C:6084 08095D1C:52 08095D1C:50 08095D1C:39 08095D1C:0 0809301A:1 080196F8:0 080198AC:1 08092ECA:39 08092F3E:3 08095D1C:2070 08095D1C:1 "
        "08095D1C:40 0809301A:1 080196F8:0 080198AC:1 08092ECA:42 08092F3E:2 08095D1C:147 0809301A:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city39.gold=9000>13500 city40.gold=9000>0 city41.gold=9000 city42.gold=9000>13500 city41.men=400 city41.drill=30 man152.task=FF man152.months=0",
        "16:768CE94F 18:2ABFB5C1 17:1543A747 8:EE864A1D 8:EE864A1D 8:EE864A1D 8:EE864A1D 18:60EA19ED 16:E251BCEE 16:E194AC2E",
        "city=DDEAE0B5 a=37CD491A b=20106AD5 force=A6B05937 realm=4D4B9ECD rest=B54B6CDA",
    ),
    "merchants come in spring": Run(
        "t:1047:78BB4B63:28F69656 o:4405:59BDF143:F1C657E8 m:4405:59BDF143:F1C657E8",
        "080196F8:65535 080ACD10:1 08005A7A:1",
        "city28.marks=0>6000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0>21488 "
        "city28.rice_in=0>13435 city28.horse_left=0>333 city28.bow_left=0>250 city28.strong_left=0>276",
        "16:4CEFC63E 17:1543A747 18:2ABFB5C1 16:83629185 19:76CDBD8B 12:8ECAB398",
        "city=BECDE82C a=A34FB90F b=B6607BB2 force=18A55DD2 realm=F5FED5A5 rest=19A3E5EA",
    ),
    "merchants come in autumn": Run(
        "t:1048:71838012:F203CA89 o:3925:3E783723:9631E68B m:3925:3E783723:9631E68B",
        "080196F8:65535 080ACD10:1",
        "city28.marks=0>3000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0>21777 "
        "city28.rice_in=0>13368 city28.horse_left=0>323 city28.bow_left=0>239 city28.strong_left=0>264",
        "16:E251BCEE 16:AD7D2C78 18:2ABFB5C1 16:4CEFC63E 17:1543A747",
        "city=BC7A0E97 a=AB1AF72F b=8A769AAE force=1603C515 realm=5FC40467 rest=983B0F05",
    ),
    "merchants stay in spring": Run(
        "t:1046:38A0ADA4:8D2B9840 o:3400:B60079FC:BA7999DA m:3400:B60079FC:BA7999DA t:4846:A1186A2D:9C647FA0 e:19927:A3D4A3CF:238B2569",
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 0809893E:1 080B8874:6 080B8640:65535 080B8874:0 080B8640:0 080B8874:15 080B8C98:65535 080B8C98:0 080B7326:178 "
        "080B8C98:6 080B8C98:0 080B7326:178 080B8C98:9 080B8C98:1 080B8C98:6 080B8C98:3 080B8C98:2 080B8DE8:1 0801AD14:0 0801AD14:4754 080965B4:0 080478D0:91 0804C264:65535 "
        "0804AF7C:1 0804C264:91 0804BE5C:91 08032F54:0 08056EE8:0 080550A4:65535 0804BE5C:131 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "city28.marks=F000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>26 city28.rice_out=0>21485 "
        "city28.rice_in=0>13156 city28.horse_left=0>299 city28.bow_left=0>264 city28.strong_left=0>291",
        "18:2ABFB5C1 17:1543A747 18:4108F950 16:E194AC2E 18:60EA19ED 14:25069DF5 22:3034CEA0 12:65D63E16 18:B53FBE74 14:560D6C02 14:560D6C02 18:B53FBE74 14:A5316BB7 "
        "9:12D00C0D 13:7A1DEC99 9:03F986F5 18:736DC682",
        "city=776D6907 a=CCC7CA6E b=6AE9718F force=9ADB0CC8 realm=57241C7B rest=6CC55E3C",
    ),
    "market of month 1": Run(
        "t:1650:C475241E:4131FE24 o:3110:838ECEA1:F5234A6D m:3110:838ECEA1:F5234A6D t:4137:44449683:E7F05A7B o:6467:4170EDDB:87CA6C91 m:6467:4170EDDB:87CA6C91",
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city28.marks=0>F000 city28.sells=255>14 city28.buys=255>6 city28.bow_price=255>24 city28.strong_price=255>35 city28.horse_price=255>20 city28.rice_out=0>18407 "
        "city28.rice_in=0>16334 city28.horse_left=0>233 city28.bow_left=0>230 city28.strong_left=0>221",
        "17:1543A747 18:C3E89778 18:2ABFB5C1 18:2695D1CC 19:0AC15C87 16:11B73232",
        "city=379E1860 a=01326CDE b=42250166 force=C97885B7 realm=B4D00A33 rest=A2259CE8",
    ),
    "market of the first month of a game": Run(
        "t:1048:14BA344D:B201131D o:2494:E919D618:2DDC9C08 m:2494:E919D618:2DDC9C08",
        "080196F8:65535 080ACD10:1",
        "city28.marks=0>9000 city28.sells=255>11 city28.buys=255>7 city28.bow_price=255>23 city28.strong_price=255>32 city28.horse_price=255>13 city28.rice_out=0>15767 "
        "city28.rice_in=0>15177 city28.horse_left=0>173 city28.bow_left=0>192 city28.strong_left=0>138 realm.flags=41>1",
        "17:1543A747 18:2ABFB5C1",
        "city=EFB90BDC a=67F1E216 b=FFFD5213 force=1C0D26BF realm=BD4E320F rest=CC812DAA",
    ),
    "market without trade": Run(
        "t:1110:A0763119:8DBED71E o:2932:3DE7B416:66989107 m:2932:3DE7B416:66989107 t:6389:6F31582B:D82AF05B o:14255:873368D1:A76A246A m:14255:873368D1:A76A246A",
        "080B00D8:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 0809893E:1 080B8874:1 080B8874:14 080B8874:3 080B8640:4 080B8874:0 080B8640:0 080B8874:3 080B8874:15 "
        "080B8C98:4 080B8C98:3 080B8C98:14 080B8DE8:1 0801AD14:851 0801AD14:2302 080965B4:11 080478D0:110 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1",
        "city28.marks=0>5000 city28.sells=255>15 city28.buys=255>9 city41.marks=0>3000 city41.sells=255>17 city41.buys=255>9",
        "18:2ABFB5C1 17:1543A747 16:CDE977C5 16:E194AC2E 18:A3201DBC 16:52DB53F6 14:BC9015B4 22:32989773 12:65D63E16 14:3CA7E3F6 9:12D00C0D 13:7A1DEC99 9:03F986F5 "
        "18:D23D226A 16:8EA0CA7C 16:45ED859B",
        "city=0B7C81C8 a=72D86075 b=76EC5EF2 force=216A9628 realm=4F2D30C8 rest=A6587F86",
    ),
    "player sells rice until nothing is left": Run(
        "t:1055:7F5BEBB1:A523474F o:6025:6062C475:DD15CC2B m:6025:6062C475:DD15CC2B",
        "080196F8:3 080198AC:0 080A1CD4:1 080A1B76:2 080A1D8C:1 080196F8:3 080198AC:0 080A1CD4:0 080A1B76:2 080A1D8C:1 080196F8:3 080198AC:0 080A1CD4:0 080A1B76:21690 080A1D8C:1 "
        "080196F8:3 080198AC:0 080196F8:3 080198AC:0 080196F8:3 080198AC:0 080196F8:65535 080ACD10:1",
        "city28.marks=F000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0 "
        "city28.rice_in=0>13488 city28.horse_left=0>337 city28.bow_left=0>292 city28.strong_left=0>211 city28.gold=40000>41275 city28.food=40000>18306 city28.bows=100 "
        "city28.strong=100 city28.horses=100",
        "16:768CE94F 18:2ABFB5C1 20:5CD1D58B 20:974A800B 20:BA81B2D8 13:7EC4D5D7 13:7EC4D5D7 13:7EC4D5D7 17:1543A747 16:444AF34D",
        "city=E88ABD3F a=470C9AD7 b=B9364E3E force=85029641 realm=0E2808D2 rest=5E8EBBF5",
    ),
    "player buys rice until nothing is left": Run(
        "t:1050:37B0B0C4:C6A33F8F o:7627:B1376AFF:D9916AAF m:7627:B1376AFF:D9916AAF",
        "080196F8:3 080198AC:1 080A1F90:2 080A1B76:2 080A20A0:1 080196F8:3 080198AC:1 080A1F90:1 080A1B76:13486 080A20A0:1 080196F8:3 080198AC:1 080196F8:3 080198AC:1 080196F8:3 "
        "080198AC:1 080196F8:3 080198AC:1 080196F8:3 080198AC:1 080196F8:3 080198AC:1 080196F8:3 080198AC:1 080196F8:3 080198AC:1 080196F8:3 080198AC:1 080196F8:3 080198AC:1 "
        "080196F8:65535 080ACD10:1",
        "city28.marks=F000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0>21754 "
        "city28.rice_in=0 city28.horse_left=0>305 city28.bow_left=0>262 city28.strong_left=0>299 city28.gold=40000>38502 city28.food=0>13488 city28.bows=100 city28.strong=100 "
        "city28.horses=100",
        "16:77D9ADCD 20:D0E57DB3 24:CEB5B7E9 24:CEB5B7E9 24:CEB5B7E9 24:CEB5B7E9 24:CEB5B7E9 24:CEB5B7E9 24:CEB5B7E9 24:CEB5B7E9 24:CEB5B7E9 24:CEB5B7E9 18:2ABFB5C1 "
        "17:1543A747",
        "city=FFB9CAB9 a=F4B093BA b=B5D0BBF8 force=FE7A10E4 realm=55C14F25 rest=09A381FC",
    ),
    "player buys crossbows until nothing is left": Run(
        "t:1721:9782102E:2B6ABBC1 o:6563:CDCDA6CE:92F478E0 m:6563:CDCDA6CE:92F478E0",
        "080196F8:3 080198AC:2 080A2338:1 080A1B76:261 080A240C:1 080196F8:3 080198AC:2 080196F8:3 080198AC:2 080196F8:3 080198AC:2 080196F8:3 080198AC:2 080196F8:3 080198AC:2 "
        "080196F8:65535 080ACD10:1",
        "city28.marks=F000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0>21525 "
        "city28.rice_in=0>13065 city28.horse_left=0>311 city28.bow_left=0 city28.strong_left=0>207 city28.gold=40000>32170 city28.food=40000 city28.bows=100>361 city28.strong=100 "
        "city28.horses=100",
        "16:83629185 17:1543A747 18:2ABFB5C1 13:FB525E4A 23:056E192F 23:056E192F 23:056E192F 23:056E192F 23:056E192F 16:11B73232",
        "city=6180A1BA a=06D2E582 b=F89D86B5 force=0E7EA234 realm=2428BC7E rest=2B3AB0E4",
    ),
    "player buys strong crossbows until nothing is left": Run(
        "t:1050:603C88DC:F15065BF o:6193:10B7890F:FD73F5B9 m:6193:10B7890F:FD73F5B9",
        "080196F8:3 080198AC:3 080A2338:1 080A1B76:74 080A240C:1 080196F8:3 080198AC:3 080A2338:0 080A1B76:1 080A240C:1 080196F8:3 080198AC:3 080A2338:0 080A1B76:188 080A240C:1 "
        "080196F8:3 080198AC:3 080196F8:3 080198AC:3 080196F8:3 080198AC:3 080196F8:65535 080ACD10:1 08005A7A:1",
        "city28.marks=F000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0>21414 "
        "city28.rice_in=0>13586 city28.horse_left=0>353 city28.bow_left=0>204 city28.strong_left=0 city28.gold=40000>29480 city28.food=40000 city28.bows=100 city28.strong=100>327 "
        "city28.horses=100",
        "18:2ABFB5C1 17:1543A747 14:3EB81281 14:A3B7F3F7 14:F0C94253 13:7EC4D5D7 13:7EC4D5D7 13:7EC4D5D7 19:76CDBD8B 12:8ECAB398",
        "city=98CD6997 a=772D01A7 b=B869A25B force=803D27CD realm=EF1DCD75 rest=5710758E",
    ),
    "player buys horses until nothing is left": Run(
        "t:1048:49033007:BF4691B2 o:7712:AB9B54E4:F66F6C2D m:7712:AB9B54E4:F66F6C2D",
        "080196F8:3 080198AC:4 080A2698:1 080A1B76:299 080A2764:1 080196F8:3 080198AC:4 080196F8:3 080198AC:4 080196F8:3 080198AC:4 080196F8:3 080198AC:4 080196F8:3 080198AC:4 "
        "080196F8:65535 080ACD10:1",
        "city28.marks=F000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0>21354 "
        "city28.rice_in=0>13692 city28.horse_left=0 city28.bow_left=0>227 city28.strong_left=0>242 city28.gold=40000>31030 city28.food=40000>35200 city28.bows=100>88 "
        "city28.strong=100>89 city28.horses=100>399",
        "16:E251BCEE 16:11B73232 16:4DAAE600 16:22301E2B 14:D64C2358 24:5D1376B0 24:5D1376B0 24:5D1376B0 24:5D1376B0 24:5D1376B0 17:1543A747 16:76F36CA5 18:2ABFB5C1 "
        "16:83629185",
        "city=738593A3 a=FD9FD6DD b=AC897C0C force=E1CE63DA realm=6D52D4DD rest=A529782C",
    ),
    "player without gold at the market": Run(
        "t:1049:3EA0FF92:1C796073 o:5547:BDD07E89:D3F3F756 m:5547:BDD07E89:D3F3F756",
        "080196F8:3 080198AC:0 080196F8:3 080198AC:1 080196F8:3 080198AC:2 080196F8:3 080198AC:3 080196F8:3 080198AC:4 080196F8:65535 080ACD10:1",
        "city28.marks=F000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0>21076 "
        "city28.rice_in=0>13606 city28.horse_left=0>285 city28.bow_left=0>216 city28.strong_left=0>240 city28.gold=0 city28.food=0",
        "8:65501F8A 7:70ACECF8 7:70ACECF8 7:70ACECF8 7:70ACECF8 16:E251BCEE 16:11B73232 18:2ABFB5C1 17:1543A747",
        "city=DDFDF406 a=3FB1A8B8 b=02A19A70 force=79E9C408 realm=EEE216C0 rest=47781286",
    ),
    "market of a city that makes itself independent": Run(
        "t:1943:959A8D43:401F7DEE o:5532:A69156FC:FEE07C4B m:5532:A69156FC:FEE07C4B",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city41.owner=4>10 city41.marks=F000 city41.sells=255>17 city41.buys=255>9 city41.rice_out=0>21416",
        "16:768CE94F 18:5AA7100C 16:68871FBA 17:1543A747 16:E251BCEE 18:C3E89778 16:5F4F7CCF",
        "city=D71741B7 a=F3CBD6DE b=14320DA8 force=C91A35EF realm=4633AC65 rest=96EB0ED3",
    ),
    "market of a city that falls": Run(
        "t:1111:0D7402E7:FDB335DD o:1866:E9A74712:97727B46 m:1866:E9A74712:97727B46 t:2918:198A854F:30A40FC8 o:5503:2D2D0A76:650671CC m:5503:2D2D0A76:650671CC",
        "080B00D8:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city30.owner=9>1 city30.marks=F000 city30.sells=255>17 city30.buys=255>9 city30.bow_price=255>30 city30.strong_price=255>40 city30.horse_price=255>26 "
        "city30.rice_out=0>21270 city30.rice_in=0>13298 city30.horse_left=0>306 city30.bow_left=0>200 city30.strong_left=0>201",
        "16:E251BCEE 14:C4956C3D 20:269C5272 13:2F8F57A6 8:87A47A88 18:66C1D30F",
        "city=BE20C4B1 a=4B3E180D b=DAE85936 force=BC836C6D realm=2CD5E56B rest=35EBDEE4",
    ),
    "market of a player's city that falls": Run(
        "t:1105:BCCE5539:99229FB2 o:8944:E139EFA8:52D810FB m:8944:E139EFA8:52D810FB t:9993:BE65BD2C:AA8BC607 o:16920:9D1D5D97:C8F64A4C m:16920:9D1D5D97:C8F64A4C",
        "080B00D8:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 0809893E:1 080B8874:6 "
        "080B8640:0 080B8874:6*2 080B8640:1 080B8874:2 080B8874:3 080B8640:0 080B8874:2 080B8874:10 080B8874:12 080B8640:0*4 080B8640:2 080B8874:12 080B8874:14 080B8874:0 "
        "080B8640:0*2 080B8640:2 080B8874:9 080B8640:0 080B8640:2 080B8640:0 080B8640:2*4 080B8640:0 080B8640:65535 080B8874:8 080B8874:11 080B8874:15 080B8C98:65535 080B8C98:3 "
        "080B7326:30 080B8C98:4 080B8C98:10 080B8C98:12 080B8C98:9 080B8C98:2 080B8DE8:1 0801AD14:250 0801AD14:4500 080478D0:55 080478D0:54 080478D0:149 0804807C:149 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0809CB5E:3 0809CB5E:4 0809CB5E:2 080A027E:1 0801ACC6:3000 080A04FA:1 0809CB5E:2 080A027E:2 "
        "0801ACC6:50 080A04FA:1 080196F8:65535 080ACD10:1 0809CB5E:2 080A027E:0 0801ACC6:2 080A04FA:1 0809CB5E:0",
        "city30.owner=9>1 city30.marks=5000>F000 city30.sells=255>15 city30.buys=255>9 city30.bow_price=255>27 city30.strong_price=255>36 city30.horse_price=255>30 "
        "city30.rice_out=0>19795 city30.rice_in=0>13594 city30.horse_left=0>306 city30.bow_left=0>251 city30.strong_left=0>254",
        "16:11B73232 16:444AF34D 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 9:805136A1 10:E30610F4 9:128629C4 14:A87CC9B0 13:F5C6574B 9:9178BC59 18:C79137E7 "
        "16:768CE94F 16:B60B0B47 16:45ED859B",
        "city=5AD492C6 a=7457A310 b=1659DA04 force=43448C01 realm=3DA4B3E3 rest=84EECC48",
    ),
    "market of a city that nobody owns": Run(
        "t:1063:E5AE8B9D:703F292E o:6426:4152B1AF:67A3BFC1 m:6426:4152B1AF:67A3BFC1 t:11009:55D20B6E:82E72656 o:29182:5EA41AF2:D8E8A1B9 m:29182:5EA41AF2:D8E8A1B9",
        "0809CB5E:1*2 0809CB5E:2*2 0809CB5E:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 080B00D8:1 0809CB5E:4 0809CB5E:2 080A027E:1 0801ACC6:1141 080A04FA:1 "
        "080196F8:65535 080ACD10:1 0809893E:1 080B8874:2 080B8874:11 080B8874:0 080B8640:1 080B8874:4 080B8874:10 080B8874:3 080B8640:4 080B8874:12 080B8640:0 080B8874:2 "
        "080B8874:9 080B8640:2 080B8874:3*2 080B8640:2 080B8640:1 080B8640:4 080B8874:0 080B8874:11 080B8874:3*2 080B8640:5 080B8874:15 080B8C98:11 080B8DE8:1 0801AD14:6411 "
        "0801AD14:7141 080965B4:0 080478D0:150 080478D0:149 080478D0:53 0804807C:150 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 08058582:0 08057D02:0*2",
        "city26.owner=255>1 city26.marks=F000 city26.sells=255>13 city26.buys=255>8",
        "16:CDE977C5 16:4CEFC63E 17:1543A747 18:2ABFB5C1 19:C15FBF48 19:DC2F3017 17:D3286084 16:2EA9B522 14:25069DF5 22:3034CEA0 12:65D63E16 14:A5316BB7 9:12D00C0D "
        "9:C90B937B 9:C52EAC41 9:B54B410D 9:8072E0EA 9:E31BCDF0 9:E34DE839 9:23C5ED0B 9:BE2A5999 9:43E4CF48 9:0E46D2BE 9:255E92B8 9:7A067F2B 9:F2C0F103 9:6CBFD0A0 "
        "9:D94EA7CA 9:74C4D6DB 9:CCDB33EC 9:345FCCFB 9:1CC4E52B 9:C91A7F73 10:831472E7 13:7A1DEC99 9:03F986F5 10:AE002AFE",
        "city=2D6478FA a=B7996164 b=CF956F81 force=B0F93482 realm=4A93A5FB rest=CA542B60",
    ),
    "alliance, the other player agrees": Run(
        "t:1008:8382DAC4:66EC27C4 o:13107:B23D6778:38E5983A m:13107:B23D6778:38E5983A",
        "080196F8:5 080198AC:0 080AFB44:1 0809DF96:5 080A0C60:1 0809DB26:1 080A027E:5 080A027E:1 0801ACC6:1 080A04FA:1 0801F278:1 0809CB5E:4*3 0809CB5E:0 080196F8:5 080198AC:0 "
        "080AFB44:0 0809DF96:3 080A0C60:2 0809DB26:1 080A027E:2 0801ACC6:39 080A04FA:1 0801F278:1 080A1352:1 080A027E:6 080A027E:5 080A027E:6 080A027E:2 0801ACC6:40 080A04FA:1 "
        "080A1352:1 080A027E:2 0801ACC6:40 080A04FA:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 0809CB5E:3*3 0809CB5E:0",
        "city37.gold=9000 city38.gold=9000 city39.gold=9000 city40.gold=9000 city41.gold=9000 city42.gold=9000 city25.gold=9000 city26.gold=9000 city33.gold=9000 city41.captive=32 "
        "city26.captive=20",
        "17:F4D9BEFB 17:F4D9BEFB 17:F4D9BEFB 17:F4D9BEFB",
        "city=383B7F60 a=A3A9AD91 b=D5346F9C force=1E4F9265 realm=8F8B41EC rest=E0195B0E",
    ),
    "alliance, the other player refuses": Run(
        "t:1012:8FB87B90:3DDD4EA3 o:8300:3BC30394:83ECCF72 m:8300:3BC30394:83ECCF72",
        "0809CB5E:1 0809CB5E:3 0809CB5E:4*2 0809CB5E:1*2 080196F8:5 080198AC:0 080AFB44:1 0809DF96:5 080A0C60:3 0809DB26:1 080A027E:6 080A027E:5 0801ACC6:2 080A04FA:1 0801F278:1 "
        "0809CB5E:2 080A027E:1 0801ACC6:10000 080A04FA:1 080A1302:1 080196F8:5 080198AC:0 080AFB44:0 0809DF96:5 080A0C60:0 0809DB26:1 080A027E:3 0801ACC6:37 080A04FA:1 0801F278:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city37.gold=9000 city38.gold=9000 city39.gold=9000 city40.gold=9000 city41.gold=9000 city42.gold=9000 city25.gold=9000 city26.gold=9000 city33.gold=9000 city41.captive=32 "
        "city26.captive=20",
        "17:F4D9BEFB",
        "city=92CA6F37 a=39A7B7F4 b=30E489E8 force=0B30FCE1 realm=149FFA81 rest=A1E49D10",
    ),
    "joint attack, the other player agrees": Run(
        "t:1980:7E3D0C2F:A3026675 o:10914:91883056:A08CDB8E m:10914:91883056:A08CDB8E",
        "080B00D8:1 080196F8:5 080198AC:1 0809E46C:23 0809E46C:36 080AFB44:0 080A0C60:3 0809DB26:1 080A027E:6 080A027E:8 080A00F2:0 080A04FA:1 0801F278:1 0809CB5E:1 080A1352:1 "
        "080A027E:3 0801ACC6:50 080A04FA:1 0809CB5E:3 0809CB5E:0 080196F8:5 080198AC:1 0809E158:1 0809E46C:36 080AFB44:0 080A0C60:1 0809DB26:1 080A027E:65535 0809DB26:1 080A027E:6 "
        "080A027E:4 080A027E:65535 0809DB26:1 080A027E:8 080A00F2:1 080A04FA:1 0801F278:1 0809CB5E:0 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3 off38.status=264 city25.captive=38 city28.captive=18",
        "15:1217C13A 17:F4D9BEFB 17:F4D9BEFB 17:F4D9BEFB 17:1543A747 18:2ABFB5C1",
        "city=4F523B4E a=21FD05B7 b=6F0717AB force=E9B64E31 realm=66207067 rest=2AC9D55B",
    ),
    "joint attack, the other player refuses": Run(
        "t:1723:1445ABC8:03392F76 o:14479:3EDFE390:5033E3A0 m:14479:3EDFE390:5033E3A0",
        "080196F8:5 080198AC:1 0809E46C:35 0809E46C:23*3 0809E46C:35 0809E46C:28 0809E46C:35 0809E46C:28*3 0809E46C:35 0809E46C:36 080AFB44:0 080A0C60:2 0809DB26:1 080A027E:0 "
        "0801ACC6:4218 080A04FA:0 0809DB26:0 0801F278:1 0809CB5E:4 0809CB5E:0 080196F8:5 080198AC:1 0809E158:1 0809E46C:26 080AFB44:0 080A0C60:1 0809DB26:0 0801F278:1 0809CB5E:1 "
        "080A1352:1 080A027E:4*2 080A027E:65535 080A1296:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3 off38.status=264 city25.captive=38 city28.captive=18",
        "18:2ABFB5C1 17:1543A747 16:11B73232 15:1217C13A 15:1217C13A 15:1217C13A 15:1217C13A 15:1217C13A 15:1217C13A 15:1217C13A 15:1217C13A 15:1217C13A 15:1217C13A "
        "15:1217C13A 17:F4D9BEFB 17:F4D9BEFB 18:C3E89778",
        "city=E124A386 a=B1FA74A1 b=DE92397F force=E726095C realm=EE844F31 rest=D4A0D609",
    ),
    "gift, the other player agrees": Run(
        "t:1110:EC5F5199:520FEFEA o:8290:6D72EFE9:3AFC0681 m:8290:6D72EFE9:3AFC0681",
        "080B00D8:1 080196F8:5 080198AC:2 080AFB44:5 080A0C60:4 080A027E:6 080A027E:4 080A027E:0 0801ACC6:1 080A04FA:1 0801F278:1 080196F8:5 080198AC:2 080AFB44:2 080A0C60:1 "
        "080A027E:5 0801ACC6:25 080A04FA:1 0801F278:1 0809CB5E:3*2 0809CB5E:0 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3 off38.status=264 city25.captive=38 city28.captive=18",
        "16:11B73232 17:1543A747 17:F4D9BEFB 17:F4D9BEFB",
        "city=78ACAF1D a=BFD0736D b=C737EDEF force=10DBB7A6 realm=1FC59FBC rest=8AFB5D96",
    ),
    "gift, the other player refuses": Run(
        "t:1106:D8D13F55:B1765186 o:6996:FEFF22F9:EA6C9C8D m:6996:FEFF22F9:EA6C9C8D",
        "080B00D8:1 080196F8:5 080198AC:2 080AFB44:0 080A0C60:0 080A027E:6 080A027E:0 0801ACC6:4500 080A04FA:1 0801F278:0 080196F8:5 080198AC:2 080AFB44:2 080A0C60:1 "
        "080A027E:65535 080A027E:0 0801ACC6:2 080A04FA:1 0801F278:1 0809CB5E:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 080196F8:65535 "
        "080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3 off38.status=264 city25.captive=38 city28.captive=18",
        "17:1543A747 16:11B73232 18:2ABFB5C1 17:F4D9BEFB 16:8EA0CA7C 16:46B8A2D7",
        "city=2DC5CD87 a=178C8EF8 b=EB950C76 force=325A9FF6 realm=9FE83BA0 rest=4879CA21",
    ),
    "advice to submit, the other player agrees": Run(
        "t:1108:A5EFA197:46AE9003 o:8271:AA732687:4939622C m:8271:AA732687:4939622C",
        "080B00D8:1 080196F8:5 080198AC:3 080AFB44:2 080A0C60:6 0801F278:1 0809CB5E:1 080196F8:5 080198AC:3 080AFB44:2 080A0C60:0 0801F278:1 0809CB5E:3*2 0809CB5E:2 0809CB5E:0 "
        "080196F8:65535 080ACD10:1",
        "force1.ruler=202 force3.ruler=29>65535 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3>255 off38.status=264 city25.captive=38 "
        "city28.captive=18>65535",
        "17:1543A747 16:CDE977C5 18:2ABFB5C1 16:50F89BB4 16:11B73232",
        "city=B6216697 a=FF840776 b=A425A2C5 force=86866FB2 realm=5EEFD4E6 rest=3FC361DA",
    ),
    "advice to submit, the other player refuses": Run(
        "t:1050:5C1FC1F5:52AF30A3 o:5773:6543EBE1:29584F41 m:5773:6543EBE1:29584F41",
        "080196F8:5 080198AC:3 080AFB44:2 080A0C60:2 0801F278:1 0809CB5E:2*2 0809CB5E:1 080196F8:5 080198AC:3 080AFB44:255 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3 off38.status=264 city25.captive=38 city28.captive=18",
        "18:2ABFB5C1 16:46B8A2D7 16:11B73232 17:1543A747",
        "city=B55FF74E a=6748882C b=BDB30E0B force=73E75954 realm=9F52C09B rest=1DAD631F",
    ),
    "prisoners, the other player agrees": Run(
        "t:1107:9EE8B869:20DAE9F9 o:5821:10F25F5B:E18E3453 m:5821:10F25F5B:E18E3453",
        "080B00D8:1 080196F8:5 080198AC:5 080AFB44:0 080B00D8:1 080B0138:1 080A0C60:4 0801F278:1 0809CB5E:0 080196F8:5 080198AC:5 080196F8:65535 080ACD10:1 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3 off38.status=264>64 city25.captive=38>65535 "
        "city28.captive=18>65535",
        "15:DAE9FA63 16:11B73232 18:C3E89778 17:1543A747",
        "city=CACC080A a=CE2C3A7C b=B7542BA8 force=F5BD76F9 realm=FAEBBED2 rest=7631552B",
    ),
    "prisoners, refused twice in one month": Run(
        "t:1110:07997A10:351C0E12 o:7012:8546945E:68DE5D3A m:7012:8546945E:68DE5D3A",
        "080B00D8:1 080196F8:5 080198AC:5 080AFB44:0 080B00D8:0 080196F8:5 080198AC:5 080AFB44:0 080B00D8:1 080B0138:1 080A0C60:1 0801F278:1 0809CB5E:1 080196F8:5 080198AC:5 "
        "080AFB44:0 080B00D8:1 080B0138:1 080A0C60:4 0801F278:1 0809CB5E:1 080196F8:5 080198AC:5 080AFB44:255 080196F8:5 080198AC:5 080AFB44:0 080B00D8:1 080B0138:0 080196F8:65535 "
        "080ACD10:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3 off38.status=264 city25.captive=38 city28.captive=18",
        "17:1543A747",
        "city=EF9F9E84 a=3896CA43 b=7E3ABBC1 force=5135A9F6 realm=3A735342 rest=3DE3566A",
    ),
    "player fills his store with rice, 29903": Run(
        "t:1050:56D0A7D2:21A0DD80 o:4186:4AA7EDA0:27B5EBD0 m:4186:4AA7EDA0:27B5EBD0",
        "080196F8:3 080198AC:1 080A1F90:1 080A1B76:2 080A20A0:1 080196F8:3 080198AC:1 080A1F90:1 080A1B76:1 080A20A0:1 080196F8:3 080198AC:1 080A1F90:0 080A1B76:13432 080A20A0:1 "
        "080196F8:65535 080ACD10:1",
        "city28.marks=F000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0>21738 "
        "city28.rice_in=0 city28.horse_left=0>332 city28.bow_left=0>272 city28.strong_left=0>295 city28.gold=40000>38508 city28.food=29903>43338",
        "16:E251BCEE 18:C3E89778 17:1543A747 20:2178CFCE 20:5D19EA15 20:602E73BB",
        "city=EDD4020A a=B99899FC b=6651917C force=B4F65455 realm=64EDB412 rest=505C1A51",
    ),
    "player fills his store with rice, 49873": Run(
        "t:1045:B1F3794B:3C3F518B o:5996:91381EDE:C95EBAD4 m:5996:91381EDE:C95EBAD4",
        "080196F8:3 080198AC:1 080A1F90:1 080A1B76:127 080A20A0:1 080196F8:3 080198AC:1 080196F8:3 080198AC:1 080196F8:65535 080ACD10:1",
        "city28.marks=F000 city28.sells=255>17 city28.buys=255>9 city28.bow_price=255>30 city28.strong_price=255>40 city28.horse_price=255>30 city28.rice_out=0>21153 "
        "city28.rice_in=0>13400 city28.horse_left=0>344 city28.bow_left=0>266 city28.strong_left=0>270 city28.gold=40000>39986 city28.food=49873>50000",
        "16:768CE94F 18:2ABFB5C1 16:83629185 16:4CEFC63E 17:1543A747 18:2695D1CC 16:1D34E1DA 20:828252CE 12:AF66C476 12:AF66C476",
        "city=ADAC3E1C a=BDC6B2C5 b=7ABE929C force=7BD200FD realm=28DF4342 rest=19354FEB",
    ),
    "a player marches against the first city": Run(
        "t:1112:C67E49D2:13506477 o:24867:F3A29D16:919C9FE3 m:24867:F3A29D16:DD8AD272",
        "080B00D8:1 080196F8:0 080198AC:2 08093CC4:0 080B8874:0 080B8640:0 080B8874:3 080B8640:1 080B8874:6 080B8640:65535 080B8874:6 080B8640:0 080B8640:3 080B8874:15 080B8C98:0 "
        "080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 080B8C98:2 080B8DE8:0 080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 "
        "080B8C98:2 080B8DE8:1 080940CC:3000 08094164:20000 0801F278:1 080965B4:1 080478D0:164 080478D0:167 080478D0:144 0804C264:164 0804BE5C:164 08032F54:5 0804B586:164 "
        "0804B4BC:1 0804C8F2:0*29 080196F8:0 080198AC:2 08093CC4:0 08093D78:1 080B8874:0 080B8640:0 080B8874:3 080B8640:0*3 080B8640:65535 080B8874:15 080B8C98:0 080B7326:24 "
        "080B8C98:2 080B8DE8:1 0801F278:1 080196F8:65535 080ACD10:1",
        "city0.owner=9 city0.men=300>0 city0.gold=700 city0.food=9000>6586 city0.trade=25>0 city0.love=48>41 city1.owner=7 city1.men=900>0 forces=10",
        "17:1543A747 14:F9A83DC6 13:2F8F57A6 10:8ADD5F89 19:B437B2C7 16:444AF34D 16:46B8A2D7",
        "city=A16D28BB a=85449F1D b=F7BE9F2E force=FEB7ED39 realm=8A6C82BB rest=3CA092CF",
    ),
    "prisoners, the asked player looks at a ransom": Run(
        "t:1109:D400B99B:64D54CD2 o:12961:6C8613D6:4F596BA9 m:12961:6C8613D6:4F596BA9",
        "080B00D8:0 080196F8:5 080198AC:5 080AFB44:0 080B00D8:1 0801AD30:9000 080A0C60:5 0801F278:1 0809CB5E:1 080196F8:5 080198AC:5 080AFB44:0 080B00D8:1 0801AD30:9000 080A0C60:1 "
        "0801F278:1 0809CB5E:2 0809CB5E:3 0809CB5E:1 080196F8:5 080198AC:5 080AFB44:0 080B00D8:1 0801AD30:9000 080A0C60:2 0801F278:1 0809CB5E:1 080196F8:5 080198AC:5 080AFB44:0 "
        "080B00D8:0 080196F8:5 080198AC:5 080AFB44:0 080B00D8:1 0801AD30:9000 080A0C60:0 0801F278:1 0809CB5E:0 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000>0 city25.food=20000 city28.gold=9000>18000 city28.food=20000 off38.lord=3 off38.status=61 city25.captive=65535 "
        "city28.captive=18>65535",
        "16:46B8A2D7 18:2ABFB5C1 16:4CEFC63E 17:1543A747",
        "city=8D32246A a=D378B66B b=48DE6D7A force=F6048669 realm=31046A51 rest=F58AEB90",
    ),
    "prisoners, the other player refuses": Run(
        "t:1109:6F1570AB:5F6BDBAD o:5089:FE5CACF1:26C0BFC4 m:5089:FE5CACF1:26C0BFC4",
        "080B00D8:1 080196F8:5 080198AC:5 080AFB44:255 080196F8:5 080198AC:5 080AFB44:0 080B00D8:1 080B0138:1 080A0C60:0 0801F278:1 0809CB5E:1 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3 off38.status=264 city25.captive=38 city28.captive=18",
        "16:4CEFC63E 17:1543A747 18:2ABFB5C1",
        "city=8A2E25D9 a=5296478A b=16B6B188 force=D92A4180 realm=662A9F1A rest=49EE6868",
    ),
    "a player breaks his pact with another": Run(
        "t:1050:897ED21E:E9B1290E o:5038:F71D7B00:164C1902 m:5038:F71D7B00:164C1902",
        "080196F8:5 080198AC:4 080AFB44:0 0801F278:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force1.ruler=202 force3.ruler=29 city25.gold=9000 city25.food=20000 city28.gold=9000 city28.food=20000 off38.lord=3 off38.status=264 city25.captive=38 city28.captive=18",
        "16:46B8A2D7 13:AEBC722A 19:AFF23109 21:0351E2A0 16:4CEFC63E 17:1543A747 16:76F36CA5 18:2ABFB5C1",
        "city=A1BA669D a=8FFC7A93 b=507F200F force=C8AD88B8 realm=9E094FF4 rest=303ED425",
    ),
    "a joint attack behind a ransom": Run(
        "t:1512:A2B9B056:8D0752DF o:13328:77F1F3B1:8EC92223 m:13328:77F1F3B1:8EC92223",
        "080B00D8:1 080196F8:5 080198AC:5 080AFB44:0 080B00D8:1 0801AD30:9000 080A0C60:4 0801F278:1 0809CB5E:0 080196F8:5 080198AC:5 080196F8:5 080198AC:1 0809E46C:36 080AFB44:0 "
        "080A0C60:2 0809DB26:1 080A027E:65535 0809DB26:1 080A027E:2 0801ACC6:1 080A04FA:1 0801F278:1 0809CB5E:3 0809CB5E:4*3 0809CB5E:0 080196F8:5 080198AC:1 0809E158:1 "
        "0809E46C:28 0809E46C:35*2 0809E46C:23 0809E46C:36 080AFB44:0 080A0C60:2 0809DB26:1 080A027E:3 0801ACC6:25 080A04FA:1 0801F278:1 0809CB5E:0 080196F8:65535 080ACD10:1 "
        "080196F8:65535 080ACD10:1",
        "city25.gold=9000>0 city25.food=20000 city28.gold=9000>18000 city28.food=20000 city28.captive=18>65535",
        "15:DAE9FA63 15:1217C13A 15:1217C13A 15:1217C13A 15:1217C13A 16:11B73232 18:C3E89778 16:B9418CAA 17:1543A747",
        "city=C0711CAB a=38A0C472 b=26EAC142 force=FACC5229 realm=53F5EB3A rest=D5167E24",
    ),
    "an officer with treasures dies, his lord takes them, player": Run(
        "t:5744:93C6077E:50B7A512 o:9209:8271E3E5:3E3B93EA m:9209:8271E3E5:3E3B93EA",
        "080196F8:65535 080ACD10:1",
        "off152.status=4>7 off152.lord=4 off152.city=41 off152.next=163>65535 off152.items=544>0 off197.items=0>544 city41.governor=46",
        "17:3BBBE2E1 17:92066FD1 20:A43F20E4 16:F225E27C 17:1543A747 16:E194AC2E 16:444AF34D 16:45ED859B 18:C3E89778 16:21134E26 18:2ABFB5C1",
        "city=7E004EED a=E469F304 b=5FCF7562 force=2BCEB67E realm=5C4C7743 rest=6D9E9D54",
    ),
    "a governor dies and another officer follows him, player": Run(
        "t:5495:B8F2527C:AA89AB70 o:11665:44E805D0:8371D63D m:11665:44E805D0:8371D63D",
        "080B00D8:0 080AF800:2 080AF800:0 080196F8:65535 080ACD10:1 0809CB5E:3 0809CB5E:0",
        "city39.governor=47>180 city39.owner=4 city39.marks=0>4000 off47.status=101>7 forces=10",
        "19:052865DF 17:3BBBE2E1 17:DA01C763 15:EDB497EB 17:3BBBE2E1 17:E127EECF 15:08897ED6 16:E251BCEE 18:C3E89778 16:9031AAAE 16:8EA0CA7C 16:11B73232 16:768CE94F "
        "18:2ABFB5C1 17:1543A747",
        "city=DAE1FFD2 a=EA8A279F b=2483ED75 force=2BB8D087 realm=36A52C09 rest=200B9E00",
    ),
    "a book heals the wounded of its city, player": Run(
        "t:1112:8C5E2D6E:680FCF8C o:3731:CFA24029:EE94C15B m:3731:CFA24029:EE94C15B",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man152.word=5>0 off163.items=16 off163.city=41 off152.city=41",
        "17:1543A747 16:444AF34D 18:2ABFB5C1 18:C3E89778 16:CC51F8AB",
        "city=DAC41A4F a=E44CF086 b=9BB1277D force=3CD2D518 realm=52C1CD90 rest=20AEA9B3",
    ),
    "an officer is taken prisoner while he has the task bows, player": Run(
        "t:1046:D3A06EE8:49FBB61F o:10405:0605EAAF:73A46F35 m:10405:0605EAAF:73A46F35",
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 0809893E:1 080B8874:10*2 080B8874:2 080B8874:4 080B8874:0 080B8640:2 080B8874:0 080B8874:6 080B8640:1 080B8874:11 "
        "080B8874:12 080B8640:1*2 080B8640:0 080B8874:0 080B8640:1 080B8640:65535 080B8874:12*2 080B8640:0 080B8874:3 080B8640:0 080B8640:2 080B8874:13 080B8640:2*3 080B8640:1 "
        "080B8640:0 080B8640:2 080B8640:65535 080B8874:6 080B8874:65535 080B8874:9 080B8640:2 080B8640:0 080B8640:2 080B8640:0 080B8640:1 080B8874:3 080B8874:12 080B8874:8 "
        "080B8874:14 080B8874:15 080B8C98:13 080B8C98:3 080B8C98:6 080B8C98:8 080B8DE8:1 0801AD14:500 0801AD14:2 080478D0:198 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "080B8874:15 080B8C98:2 080B8DE8:1 080478D0:54 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "man45.task=F1>FF man45.months=66>0 off45.status=5054>4254 off45.lord=9 off45.city=30 city30.owner=9>1 city30.captive=65535>196 city30.makes=0 city30.count=400>393 "
        "city30.bows=30>37",
        "16:4CEFC63E 16:AE280B34 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 9:128629C4 14:A87CC9B0 20:D6066F57 9:805136A1 13:F5C6574B 9:9178BC59 18:66C1D30F "
        "16:E251BCEE",
        "city=7C36BA4A a=B3E8B22D b=A6F6E3AB force=5DB2FEAE realm=F7D3E48B rest=C8086982",
    ),
    "an officer is taken prisoner while he has the task search, player": Run(
        "t:1045:13BF8946:8512E14A o:12793:9E9770A1:FF20D479 m:12793:9E9770A1:FF20D479",
        "0809893E:1 080B8874:14 080B8874:3 080B8640:0 080B8874:65535 080B8874:3 080B8874:4 080B8874:3 080B8640:1 080B8874:15 080B8C98:0 080B8C98:12 080B8C98:9 080B8C98:6 "
        "080B8C98:12 080B8C98:6 080B8C98:2 080B8DE8:1 0801AD14:1 0801AD14:4551 080478D0:20 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080B8874:15 080B8C98:2 080B8DE8:1 080478D0:11 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "man45.task=F3>FF man45.months=66>0 off45.status=D054>C254 off45.lord=9 off45.city=30 city30.owner=9>1 city30.captive=65535>196 man45.area=5 city30.free=65535",
        "14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 14:6BD05198 9:128629C4 14:A87CC9B0 20:D6066F57 9:805136A1 13:F5C6574B 9:9178BC59 18:66C1D30F",
        "city=D21A85B1 a=D6D129D0 b=6DE83654 force=3FA047BE realm=C5619A00 rest=B3E59F8C",
    ),
    "an officer is taken prisoner while he has the task drill, player": Run(
        "t:1052:55A4AFCA:CE2845EF o:8518:995DC07B:F10E05D2 m:8518:995DC07B:F10E05D2",
        "0809893E:1 080B8874:7 080B8874:6 080B8640:2 080B8874:3 080B8640:1 080B8874:0 080B8640:1 080B8640:2 080B8640:1*2 080B8640:0 080B8874:5 080B8874:15 080B8C98:3 080B7326:0 "
        "080B8C98:6 080B7326:0 080B8C98:0 080B7326:1 080B8C98:9 080B8C98:6 080B7326:19 080B8C98:1 080B8C98:9 080B8C98:65535 080B8C98:12 080B8C98:13 080B8C98:3*2 080B8C98:0 "
        "080B7326:1 080B8C98:6 080B7326:19 080B8C98:12*2 080B8C98:13 080B8C98:3 080B8C98:12 080B8C98:13 080B8C98:65535 080B8C98:9 080B8C98:4 080B8C98:2 080B8DE8:1 0801AD14:1 "
        "0801AD14:9000 080478D0:55 080478D0:127 080478D0:126 0804807C:126 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "man45.task=F0>FF man45.months=66>0 off45.status=5054>4254 off45.lord=9 off45.city=30 city30.owner=9>1 city30.captive=65535>196 city30.drill=50>90 city30.spirit=50>92",
        "18:63771DE9 16:1D34E1DA 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 9:805136A1 9:128629C4 10:E30610F4 14:A87CC9B0 13:F5C6574B 9:9178BC59 18:66C1D30F "
        "16:11B73232",
        "city=2A5E8E70 a=2963C3E3 b=5E4914C6 force=A2D552B3 realm=788A95D9 rest=D96EF959",
    ),
    "an officer is taken prisoner while he has the task dev, player": Run(
        "t:1051:A923611A:E1C8C4CF o:6964:D627106D:C5EA4B79 m:6964:D627106D:C5EA4B79",
        "0809893E:1 080B8874:10 080B8874:12 080B8640:2 080B8874:12 080B8874:9 080B8640:65535 080B8874:12 080B8640:0 080B8874:15 080B8C98:9 080B8C98:12 080B7326:0 080B8C98:3 "
        "080B8C98:11 080B8DE8:1 0801AD14:500 0801AD14:9000 080965B4:0 080478D0:55 0804C264:65535 0804AF7C:1",
        "man45.task=F>FF man45.months=0 off45.status=54>254 off45.lord=9 off45.city=30 city30.owner=9>1 city30.captive=65535>45 city30.dev=47 city30.fund0=1200>0 "
        "city30.work0=FFFF002D>FFFFFFFF",
        "18:63771DE9 19:0AC15C87 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 14:A87CC9B0 9:805136A1 13:F5C6574B 9:9178BC59 18:66C1D30F",
        "city=38DB5D92 a=0F0276B8 b=2F1653CD force=9981122F realm=2783A80C rest=9BCC77F5",
    ),
    "an officer with treasures dies, his lord takes them, computer": Run(
        "t:3193:DEEE4F93:7F796322 o:6810:A210031C:525AB447 m:6810:A210031C:525AB447",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "off152.status=4>7 off152.lord=4 off152.city=41 off152.next=163>65535 off152.items=544>0 off197.items=0>544 city41.governor=46>172",
        "19:052865DF 19:5A3CD446 16:DEBA4CEE 16:11B73232 17:1543A747 16:76F36CA5 18:2ABFB5C1 16:BCF6CC21 16:CDE977C5",
        "city=F136C9BA a=11661859 b=0A56D89E force=F88D8C67 realm=CB07A112 rest=6041A202",
    ),
    "a governor dies and another officer follows him, computer": Run(
        "t:2348:1BD5366B:235D1CA5 o:5091:C6EB0636:2C8A7385 m:5091:C6EB0636:2C8A7385",
        "080196F8:65535 080ACD10:1",
        "city39.governor=47>55 city39.owner=4 city39.marks=0>1000 off47.status=101>7 forces=10",
        "19:052865DF 17:1543A747 16:81082720 16:8EA0CA7C 16:11B73232 16:46B8A2D7",
        "city=1A0090FF a=31B6531D b=8CC87035 force=3D0BFAB4 realm=87AC9751 rest=3AAB7423",
    ),
    "a mole goes home in the seventh month, computer": Run(
        "t:1103:9436E21E:435DEC5D o:5502:43940F40:45C8757E m:5502:43940F40:45C8757E",
        "080B00D8:1 080196F8:65535 080ACD10:1 0809CB5E:3 0809CB5E:0",
        "man152.word=68>0 man152.home=4 off152.status=74>4074 off152.lord=3>4 off152.city=28>40",
        "16:76F36CA5 18:2ABFB5C1 16:46B8A2D7 17:1543A747",
        "city=EF0E19C3 a=483813A0 b=DE02F4F5 force=389B5646 realm=B859F71A rest=D5A7A770",
    ),
    "a wound heals, computer": Run(
        "t:1047:AB70B304:F8B5A55B o:2473:E0FE5378:E9E1183C m:2473:E0FE5378:E9E1183C",
        "080196F8:65535 080ACD10:1",
        "man152.word=5>4 man163.word=3>2",
        "17:1543A747 18:2ABFB5C1",
        "city=15080F47 a=A2A6A068 b=C636575D force=1F4CEDDD realm=39293785 rest=B710ADF7",
    ),
    "an officer is taken prisoner while he has the task dev, computer": Run(
        "t:1105:17307207:06FE9626 o:4097:C9BBC922:37B93A24 m:4097:C9BBC922:37B93A24",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man45.task=F>FF man45.months=0 off45.status=54>4254 off45.lord=9 off45.city=30 city30.owner=9>1 city30.captive=65535>45 city30.dev=47 city30.fund0=1200>0 "
        "city30.work0=FFFF002D>FFFFFFFF",
        "14:C4956C3D 20:269C5272 13:2F8F57A6 8:87A47A88 18:66C1D30F 16:4CEFC63E",
        "city=DDFE063F a=F51F3235 b=4A226950 force=23D04A67 realm=C1E7C31A rest=F335CF3C",
    ),
    "a free man with a treasure dies": Run(
        "t:3242:70708AA8:35D37502 o:5539:83D31D19:B694E067 m:5539:83D31D19:B694E067",
        "080B00D8:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "off152.status=5>7 off152.lord=255 off152.city=41>26 off152.next=65535 off152.items=32>0 off197.items=0",
        "19:052865DF 16:4CEFC63E 17:1543A747 16:46B8A2D7 16:34D8B497",
        "city=BE3DFAD7 a=32915463 b=400CDA55 force=C7A6E6E1 realm=9F20B7FF rest=708007CC",
    ),
    "a prisoner dies": Run(
        "t:2606:F4B6241C:BC34FA72 o:6590:AB93B2BB:12AFBFB9 m:6590:AB93B2BB:12AFBFB9",
        "080196F8:65535 080ACD10:1",
        "man152.word=20>400 man152.home=255 off152.status=204>7 off152.lord=4 off152.city=28 city28.captive=152>65535",
        "19:5A3CD446 16:4CEFC63E 17:1543A747 16:83629185 16:444AF34D 18:2695D1CC 16:64468D62 16:46B8A2D7 18:2ABFB5C1",
        "city=EEFFCEE8 a=202D3C9C b=124C08B0 force=E9EDCD92 realm=38C60B8B rest=BF45A716",
    ),
    "a prisoner forgets his lord in the sixth month": Run(
        "t:1050:4B88321C:B289714D o:5219:E46038F9:83EB8258 m:5219:E46038F9:83EB8258 t:6263:D4A19B2D:DE14E9DF o:7686:7639D793:2B30FCA4 m:7686:7639D793:2B30FCA4",
        "080196F8:65535 080ACD10:1 08005A7A:1 080196F8:65535 080ACD10:1",
        "man152.word=40>0 man152.home=255 off152.status=274 off152.lord=4>255 off152.city=28 city28.captive=152",
        "16:8EA0CA7C 16:11B73232 16:AE280B34 18:2ABFB5C1 17:1543A747 16:E251BCEE 19:76CDBD8B 12:8ECAB398 16:AD7D2C78 18:60EA19ED",
        "city=A4614962 a=58DC96A1 b=69FDBF33 force=012B9D19 realm=E90C7AAE rest=68CB4826",
    ),
    "a promise to change sides ends in the fourth month": Run(
        "t:1114:8B42368C:7FBF0FF1 o:3002:9A5FE8CA:700324DB m:3002:9A5FE8CA:700324DB",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man152.word=130>0 man152.home=3>255 off152.status=74>5074 off152.lord=4 off152.city=41",
        "18:2ABFB5C1 17:1543A747 18:C3E89778",
        "city=B2355D51 a=92968159 b=C041DF23 force=D6D28D32 realm=B9176092 rest=51432663",
    ),
    "a governor alone in a city in charge dies and the city is nobody's": Run(
        "t:3797:C67913F9:FF1C971C o:6964:EA5A9CB0:FDEAB310 m:6964:EA5A9CB0:FDEAB310",
        "080B00D8:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "city39.owner=4>255 city39.governor=152>65535 city39.marks=800>2000 forces=10",
        "17:3BBBE2E1 17:231CAEC8 20:A43F20E4 16:444AF34D 16:21134E26 16:E194AC2E 16:45ED859B 18:C3E89778 17:1543A747",
        "city=E5B5C1BD a=6972920B b=331ABF8F force=6257702C realm=E280721D rest=589BE73C",
    ),
    "January in cities that love their lord": Run(
        "t:2474:DF6B0B03:90C7F1C5 o:19289:A5109985:04CE22B1 m:19289:A5109985:B35DAF9F",
        "080B00D8:1 080196F8:65535 080ACD10:1 0809893E:0 080B8874:15 080B8C98:9 080B8C98:0 080B7326:178 080B8C98:0 080B7326:178 080B8C98:14 080B8DE8:1 080478D0:12 0804C264:12 "
        "0804BE5C:12 08032F54:2 0805A5B4:0 08059E7E:0 08059ED0:6000 0805927C:0 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "city41.love=99>100 city28.love=99>100 city30.love=99>100 city41.gold=9000>9500",
        "19:C15FBF48 19:DC2F3017 18:A3201DBC 19:0AC15C87 14:BC9015B4 22:32989773 13:A054EC74 16:76F36CA5 18:2ABFB5C1",
        "city=A5E28D8C a=AF0E373E b=5DB2EA4F force=91C86D30 realm=C6DB23EB rest=90567E56",
    ),
    "a searcher finds a man": Run(
        "t:1110:BA3C7844:5BC6D7C1 o:3371:1C9DDE57:61DBF230 m:3371:1C9DDE57:61DBF230",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "man152.task=F3>FF off152.status=D074>8074 city41.free=65535>171 city41.hidden=57",
        "16:E251BCEE 18:C3E89778 17:1543A747 17:C993E716 18:2ABFB5C1",
        "city=0A197688 a=9D64551A b=7BBCEA41 force=67370FE3 realm=297E5B45 rest=5230B033",
    ),
    "food for a city without a soul, the gain is cut to a byte": Run(
        "t:1054:94B5193D:EBC332DE o:4935:57C89AC8:BA74479A m:4935:57C89AC8:BA74479A",
        "080196F8:1 080198AC:3 0801EB54:1 08099C8A:1000 08099DFA:1 080196F8:65535 080ACD10:1",
        "city40.love=30>66 city40.food=3000>2000 forces=10",
        "16:CC51F8AB 16:9F8FBDC4 16:E251BCEE 18:C3E89778 17:1543A747",
        "city=2B3D3183 a=BBF058C5 b=E6CFD697 force=B40DC914 realm=1BF84C87 rest=99B03BEC",
    ),
    "a man found in a search follows the searcher": Run(
        "t:1046:C4F1DF25:C5EB0230 o:3718:972A8BEA:58C14657 m:3718:972A8BEA:58C14657",
        "080196F8:65535 080ACD10:1",
        "man152.task=F3>FF off152.status=D074>8074 forces=10",
        "16:768CE94F 18:2ABFB5C1 16:E251BCEE 28:A7C9AC66 17:C993E716 16:43553D3A 17:1543A747",
        "city=04C7A592 a=5AACA7AB b=BB2B5FE0 force=501B406F realm=9B09913C rest=3009BEFA",
    ),
    "two makers in one workshop, the second takes a 連弩 away": Run(
        "t:1107:0D7A6F32:00B332C3 o:3797:F4E6E308:7EEA3D41 m:3797:F4E6E308:7EEA3D41 t:4847:A871D426:DE259790 o:7570:33AF5B74:5A7A41C4 m:7570:33AF5B74:5A7A41C4",
        "080B00D8:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city41.repeat=5>6 man152.task=F1>FF man163.task=F1>FF",
        "18:C3E89778 16:444AF34D 17:1543A747 16:21134E26 18:2ABFB5C1 16:91517207 16:B9418CAA 16:8EA0CA7C 16:AD7D2C78 16:20942998 18:60EA19ED 16:45ED859B",
        "city=AC10FF0B a=B0D02931 b=E666DF70 force=C96959E2 realm=AA893F9F rest=F0F193A5",
    ),
    "the captured ruler loses his head, a computer heir follows, computer": Run(
        "t:1052:8B4BFF61:60800BA7 o:4476:5FF1F7B0:1608BD59 m:4476:5FF1F7B0:1608BD59",
        "080196F8:65535 080ACD10:1",
        "force9.ruler=200>196 force9.first=30>24 force9.at=255 off200.status=160>4867 off200.lord=9 off200.city=30>255 city30.owner=9>1 city30.captive=65535 city24.owner=9 "
        "city24.governor=196 forces=7 realm.flags=1",
        "14:C4956C3D 20:269C5272 13:2F8F57A6 8:87A47A88 19:5A3CD446 16:436FA939",
        "city=06D86104 a=4B48232E b=8E550BD1 force=0A846AE1 realm=2DEE9466 rest=468E2C4A",
    ),
    "the captured ruler loses his head, the player picks the heir": Run(
        "t:1052:BFC6FA16:2A3EC8B6 o:7916:3A257290:E0A06E8E m:7916:3A257290:E0A06E8E",
        "080196F8:65535 080ACD10:1 0809893E:1 080B8874:6 080B8640:1 080B8874:7 080B8640:0 080B8874:3 080B8640:0 080B8874:15 080B8C98:12 080B8C98:65535 080B8C98:13 080B8C98:65535 "
        "080B8C98:0 080B8C98:6 080B7326:90 080B8C98:10 080B8C98:0 080B8C98:65535 080B8C98:1*2 080B8C98:65535 080B8C98:1 080B8C98:0*2 080B8C98:1 080B8C98:9 080B8C98:7 080B8C98:6 "
        "080B7326:1 080B8C98:10 080B8C98:5 080B8DE8:1 0801AD14:500 0801AD14:4500 080478D0:177 080478D0:2 0804807C:2 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080AF800:0",
        "force9.ruler=200>196 force9.first=30>24 force9.at=255 off200.status=160>4867 off200.lord=9 off200.city=30>255 city30.owner=9>1 city30.captive=65535 city24.owner=9 "
        "city24.governor=196 forces=7 realm.flags=1",
        "18:63771DE9 16:1D34E1DA 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 9:805136A1 10:E30610F4 14:A87CC9B0 13:F5C6574B 9:9178BC59 19:5A3CD446",
        "city=5224884F a=40A76846 b=C474E1A3 force=84350816 realm=45EF4843 rest=F78B2C0D",
    ),
    "the player's officers capture a ruler with the seal": Run(
        "t:1971:0AA5F260:6E9B01D7 o:13406:39EA43AE:999FFEE9 m:13406:39EA43AE:999FFEE9",
        "080B00D8:1 0809CB5E:4*2 0809CB5E:3 0809CB5E:0 080196F8:9 08019142:28 080196F8:0 080198AC:2 08093CC4:36 0809366A:1 08093872:1 08093B54:6 08093BE2:1 080196F8:0 080198AC:2 "
        "08093CC4:30 080B8874:0 080B8640:2 080B8874:3 080B8640:3 080B8874:6 080B8640:4 080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 "
        "080B8C98:2 080B8DE8:1 080B837C:2 080940CC:2000 08094164:9000 0801F278:1 08097CE0:0 080478D0:145 080478D0:188 080478D0:187 0804C264:145 0804BE5C:145 08032F54:6 "
        "0804B586:145 0804B4BC:1 0804C8F2:0*2 0808C234:0 0808C234:3 0808CBE2:0 080196F8:0 080198AC:2 08093CC4:255 080196F8:65535 080ACD10:1",
        "force9.ruler=200>196 force9.first=30>24 force9.at=255 off200.status=160>4867 off200.lord=9 off200.city=30>255 city30.owner=9>1 city30.captive=65535 city24.owner=9 "
        "city24.governor=196 forces=7 realm.flags=1 off200.items=8388608>0",
        "16:39D0B095 16:46B8A2D7 19:DAB3F6A6 14:C4956C3D 13:2F8F57A6 13:54FFEE6C 12:40CEB062 8:87A47A88 16:5A3A5EC5 19:5A3CD446 18:A3201DBC 16:1D34E1DA",
        "city=97ADCFF1 a=FF9D86A9 b=CF90C7CB force=8D4461AB realm=F7BE2CFA rest=7328562B",
    ),
    "the player's ruler attacks alone and is captured": Run(
        "t:1054:D281D0AD:B048310F o:14938:619EBA94:84BECC5F m:14938:619EBA94:84BECC5F",
        "080196F8:9 08019142:28 080C20BC:1 080196F8:0 080198AC:2 08093CC4:25 080B8874:0 080B8640:0 080B8874:3 080B8640:0*12 080B8640:65535 080B8874:3 080B8640:0*339 080B8640:65535 "
        "080B8874:3 080B8640:0*33 080B8640:65535 080B8874:3 080B8640:0*199 080B8640:65535 080B8874:3 080B8640:0*83 080B8640:65535 080B8874:3 080B8640:0*48 080B8640:65535 "
        "080B8874:3 080B8640:0*30 080B8640:65535 080B8874:15 080B8C98:0 080B7326:300 080B8C98:2 080B8DE8:1 080940CC:2000 08094164:9000 0801F278:1 080478D0:161 0804C264:161 "
        "0804BE5C:161 08032F54:5 0804B586:161 0804B4BC:1 0804C8F2:0*6 080196F8:0 080198AC:2 080196F8:0 080198AC:2 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "force3.ruler=29>65535 force3.first=28>255 force3.at=255 off29.status=150>4857 off29.lord=3 off29.city=28>255 city27.owner=7 city28.owner=3>255 city28.governor=29>65535 "
        "city30.owner=9 city30.captive=65535 forces=10>9 realm.flags=1",
        "14:D4C68EC8 13:A054EC74 18:B46458F5 18:B46458F5 18:B46458F5 9:F1CA8F4A 13:2D824BF0 9:E0E305B2 18:CE887779 16:11B73232 16:E251BCEE 16:8EA0CA7C 13:D0A78F57 13:D0A78F57 "
        "14:D81CA27B 13:61F77347 8:87A47A88",
        "city=761E610B a=B78BF8B8 b=2C33F054 force=2E86CD86 realm=019F5065 rest=96912B9D",
    ),
    "the last player's ruler attacks alone and is captured": Run(
        "t:1053:4F0636C6:85BCD0D7 e:9798:7F935CF6:9294BC48",
        "080196F8:9 08019142:28 080C20BC:1 080196F8:0 080198AC:2 08093CC4:25 080B8874:0 080B8640:0 080B8874:3 080B8640:0*250 080B8640:65535 080B8874:3 080B8640:0*265 "
        "080B8640:65535 080B8874:3 080B8640:0*234 080B8640:65535 080B8874:3 080B8640:0*37 080B8640:65535 080B8874:3 080B8640:0*439 080B8640:65535 080B8874:3 080B8640:0*115 "
        "080B8640:65535 080B8874:3 080B8640:0*443 080B8640:65535 080B8874:15 080B8C98:0 080B7326:300 080B8C98:2 080B8DE8:1 080940CC:2000 08094164:9000 0801F278:1 080478D0:141 "
        "0804C264:141 0804BE5C:141 08032F54:5 0804B586:141 0804B4BC:1 0804C8F2:0*5",
        "force3.ruler=29>65535 force3.first=28>255 force3.at=255 off29.status=150>4857 off29.lord=3 off29.city=28>255 city27.owner=7 city28.owner=3>255 city28.governor=29>65535 "
        "city30.owner=9 city30.captive=65535 forces=10>9 realm.flags=1>120001",
        "14:D4C68EC8 13:A054EC74 18:B46458F5 18:B46458F5 9:F1CA8F4A 13:2D824BF0 9:E0E305B2 18:CE887779",
        "city=70132392 a=6250321B b=6AAF8F0E force=54FE38CC realm=4A1DDAA5 rest=E06D2B33",
    ),
    "the ruler falls at home while his army is away, player": Run(
        "t:1049:C2C116DF:9019EA61 e:7268:C886EA5C:DD26F98B",
        "0809893E:1 080B8874:7 080B8874:0 080B8640:0 080B8874:0*2 080B8640:0 080B8874:12 080B8640:1 080B8874:12 080B8874:8 080B8874:13 080B8874:14 080B8874:15 080B8C98:1 "
        "080B8C98:9 080B8C98:12 080B8C98:9 080B8C98:7 080B8C98:12 080B8C98:9 080B8C98:6 080B8C98:3 080B8C98:7 080B8C98:1 080B8C98:10 080B8C98:2 080B8DE8:1 0801AD14:3000 "
        "0801AD14:9000 080965B4:1 080478D0:177 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "force9.ruler=200>65535 force9.first=30>255 force9.at=255 off200.status=160>4867 off200.lord=9 off200.city=30>255 city30.owner=9>1 city29.owner=1 city28.owner=1 "
        "city27.owner=1 forces=7>6 realm.flags=1>120001",
        "18:63771DE9 19:0AC15C87 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 14:A87CC9B0 9:805136A1 13:F5C6574B 9:9178BC59 18:C79137E7",
        "city=90485CE1 a=AAB039E3 b=34D845E9 force=EE9F7D9A realm=300045C6 rest=9C3EE195",
    ),
    "the player helps in an attack and is paid": Run(
        "t:1054:AC46ECF1:0F7A5A0A o:10374:823E73BF:EA13F43A m:10374:823E73BF:EA13F43A",
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 0809CB5E:0 08097B7E:1 08097912:27 080B8874:0 080B8640:0 080B8874:0 080B8874:12 080B8874:6 080B8640:0 080B8874:15 "
        "080B8C98:3 080B8C98:9 080B8C98:12*3 080B8C98:9 080B8C98:10 080B8C98:0 080B8C98:13 080B8C98:6 080B7326:1 080B8C98:6 080B7326:92 080B8C98:5 080B8DE8:1 08097A4C:1",
        "city27.gold=900 city27.food=9000 city30.gold=700 city30.food=9000>15153 city28.gold=3000>2289 city28.food=9000>1737 city30.owner=9>1 city30.captive=65535>196 "
        "city27.bows=30>55 city28.bows=300>25 force1.ruler=202 force7.ruler=43 force9.ruler=200>65535",
        "16:46B8A2D7 14:C4956C3D 22:F6290E7D 18:CDBA5A83 13:2F8F57A6 14:52933D2E 7:3BD7E7F4 12:5A4F2634 9:6CFB7C22 16:0EA5C854 13:0A5F1F8F 18:C79137E7 21:89A67C3B 17:1543A747",
        "city=7FA160F5 a=242F9D8C b=72D3C8AC force=C00F51E7 realm=81045474 rest=B7E93662",
    ),
    "talk, way closed, the defender plays, talks": Run(
        "t:1050:509EF689:E390E573 e:7768:E794FCFA:15FF506C",
        "080196F8:65535 080ACD10:1 0809893E:0 080B8874:0 080B8874:13 080B8874:15 080B8C98:3 080B8C98:65535 080B8C98:5 080B8DE8:1 080478D0:6 0804C264:65535 0804AF7C:0 "
        "0804C264:65535 0804AF7C:1",
        "city30.owner=9>1 city30.captive=152>45 city30.food=9000>17100 city27.food=9000 city29.food=9000 force9.ruler=200>65535 force9.at=255 force1.ruler=202 off45.lord=9>255 "
        "off45.status=54>254 off196.status=74>274 forces=7>6",
        "16:4CEFC63E 16:E251BCEE 16:AE280B34 18:63771DE9 16:E852FE80 14:C4956C3D 20:269C5272 22:6E33100C 13:2F8F57A6 9:805136A1 13:F5C6574B 9:9178BC59 18:C79137E7",
        "city=A2F4B136 a=DE080C00 b=4DA7EE59 force=F05784ED realm=372FD871 rest=9C1E2EF1",
    ),
    "the city of the player is held and task strong ends": Run(
        "t:1053:7006C50B:0E00024A o:12909:2992CC12:2A4FDD3B m:12909:2992CC12:2A4FDD3B",
        "080196F8:65535 080ACD10:1 0809893E:0 080B8874:3 080B8640:1 080B8874:6 080B8640:1 080B8640:0 080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 "
        "080B7326:300 080B8C98:2 080B8DE8:1 080478D0:8 080478D0:105 080478D0:12 0804C264:8 0804BE5C:8 08032F54:5 0804B586:8 0804B4BC:1 0804C8F2:0*4 0808C234:0 0808C234:2*2",
        "man45.task=F1>FF man45.months=11>0 off45.lord=9 off45.status=5054>4054 off196.status=74>4074 city30.owner=9 city30.men=1500>1257 city30.makes=1>FF city30.count=200>0 "
        "city30.strong=60>85",
        "16:4CEFC63E 16:F97507AD 16:AE280B34 14:C4956C3D 20:269C5272 22:6E33100C 13:2F8F57A6 24:0F3F3733 17:A30EBE09 9:3EC6C177 9:8072E0EA 9:ACC354B2 9:95993486 9:543A291F "
        "10:E21F5F11 8:8000867A 16:768CE94F",
        "city=F0B4E38F a=7D33141C b=7F533189 force=42957C66 realm=220163E6 rest=9122ED70",
    ),
    "the city of the player is held and task drill ends": Run(
        "t:1044:D3D05370:F917B939 o:31041:8AA8BE5C:9F73C434 m:31041:8AA8BE5C:D0FA3EDC",
        "080196F8:65535 080ACD10:1 0809893E:0 080B8874:3 080B8640:1 080B8874:6 080B8640:0 080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 "
        "080B8C98:2 080B8DE8:1 080478D0:29 080478D0:33 080478D0:74 0804C264:29 0804BE5C:29 08032F54:5 0804B586:29 0804B4BC:1 0804C8F2:0*29",
        "man45.task=F0>FF man45.months=11>0 off45.lord=9 off45.status=5054>4854 off196.status=74>4874 city30.owner=9 city30.men=1500>600 city30.drill=100 city30.spirit=100",
        "16:83629185 23:1FBC563A 16:768CE94F 16:46B8A2D7 16:11B73232 16:444AF34D 18:63771DE9 17:EC8DA6A7 14:C4956C3D 20:269C5272 22:6E33100C 13:2F8F57A6 14:6BD05198 24:0F3F3733 "
        "23:F79A3F0A 24:0F3F3733 17:A30EBE09 9:BF940EC3 9:3EC6C177 9:8072E0EA",
        "city=BDE2C862 a=5F24FF33 b=9618A72D force=2D83F792 realm=A2CD2902 rest=3FC095FD",
    ),
    "the city of the player is held and task spies ends": Run(
        "t:1052:0497DFD1:B88C0B34 o:37057:50D25733:D7742810 m:37057:50D25733:98FDD2F8",
        "0809893E:1 080B8874:0 080B8640:2 080B8874:3 080B8640:0 080B8874:6 080B8640:0*2 080B8640:1 080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 "
        "080B7326:300 080B8C98:2 080B8DE8:1 0801AD14:9000 0801AD14:20000 080478D0:22 080478D0:56 080478D0:55 0804807C:56 0804C264:22 0804BE5C:22 08032F54:4 0804B586:22 0804B4BC:1 "
        "0804C8F2:0*29",
        "man45.task=F2>FF man45.months=11>0 off45.lord=9 off45.status=D054>C854 off196.status=74>4874 city30.owner=9 city30.men=1500>600",
        "16:AE280B34 18:63771DE9 16:EF3DD298 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 24:0F3F3733 17:A30EBE09 12:3D88E49C 24:0F3F3733 17:A30EBE09 12:3D88E49C 12:3D88E49C "
        "14:6BD05198 16:CDE977C5 16:11B73232",
        "city=74AB3DBA a=91B769D6 b=C77F1714 force=1BDB7C57 realm=D5268670 rest=851AFAB4",
    ),
    "the city of the player is held and task search ends": Run(
        "t:1048:1470B090:B63DBC2E o:41710:7D0011CA:641A3A68 m:41710:7D0011CA:2B93C080",
        "080196F8:65535 080ACD10:1 0809893E:1 080B8874:0 080B8640:0 080B8874:3 080B8640:1 080B8874:6 080B8640:0 080B8640:1*2 080B8640:2 080B8874:15 080B8C98:0 080B7326:300 "
        "080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 080B8C98:2 080B8DE8:1 0801AD14:9000 0801AD14:20000 080478D0:146 080478D0:72 080478D0:149 0804807C:72 0804C264:146 "
        "0804BE5C:146 08032F54:4 0804B586:146 0804B4BC:1 0804C8F2:0*29",
        "man45.task=F3>FF man45.months=11>0 off45.lord=9 off45.status=D054>C854 off196.status=74>4874 city30.owner=9 city30.men=1200>300 city30.free=65535",
        "16:E251BCEE 16:83629185 17:C993E716 16:AD7D2C78 18:63771DE9 16:1D34E1DA 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 12:3D88E49C 14:6BD05198 9:95993486",
        "city=471EED66 a=D43F1747 b=DA9FDD99 force=E439D0B4 realm=BF786C05 rest=1A981490",
    ),
    "the player himself holds the city and task repeat ends": Run(
        "t:1047:1F5672D1:2EA4FC63 o:9247:7CB08A17:F49740BE m:9247:7CB08A17:F49740BE",
        "0809893E:0 080B8874:11 080B8874:13 080B8874:8 080B8874:12 080B8640:0 080B8874:9 080B8640:0 080B8640:65535 080B8874:10 080B8874:6 080B8640:0 080B8640:1 080B8874:15 "
        "080B8C98:13 080B8C98:12 080B7326:191 080B8C98:10 080B8C98:0 080B7326:150 080B8C98:0 080B7326:300 080B8C98:9 080B8C98:10*2 080B8C98:6 080B7326:300 080B8C98:12 080B7326:0 "
        "080B8C98:3 080B8C98:6 080B7326:150 080B8C98:8 080B8DE8:1 080478D0:77 080478D0:32 080478D0:98 0804C264:32 0804BE5C:13 0804C264:77 0804BE5C:65535 0804C264:65535 0804AF7C:1 "
        "0804C264:77 0804BE5C:98*2 08032F54:3 0804B35A:65535 0804BE5C:98 08032F54:5 0804BE5C:77 0804BE5C:34 0804C264:13 0804BE5C:13 08032F54:0 0804BE5C:65535 0804C264:13 "
        "0804BE5C:53 0804C264:65535 0804AF7C:1 0804C264:53 0804BE5C:34*2 08032F54:2 0805A5B4:0 08059E7E:4500 08059ED0:9599 0805927C:0 080196F8:65535 080ACD10:1",
        "man45.task=F1>FF man45.months=11>0 off45.lord=9 off45.status=5054>4054 off196.status=74>4074 city30.owner=9 city30.men=1200 city30.makes=2 city30.count=90 city30.repeat=0",
        "16:11B73232 18:63771DE9 19:0AC15C87 14:C4956C3D 20:269C5272 22:6E33100C 13:2F8F57A6 12:13906AC1 15:2C341A31 10:E21F5F11 8:8000867A 16:E251BCEE",
        "city=524D458E a=ADF65DDB b=7150A920 force=3B704C50 realm=F181E96F rest=AC1C58A2",
    ),
    "two players fight for a city, task flood ends": Run(
        "t:1103:4AA03BC2:77F23FE9 o:54110:103F114C:988445B6 m:54110:103F114C:45F086E1 t:55594:A0B311DB:6176E3D4 o:55949:782548FE:F5D1F6B7 m:58029:EB3EF4BF:E0657425",
        "080B00D8:1 0809CB5E:3*2 0809CB5E:4*2 0809CB5E:3 0809CB5E:2 080A027E:6 080A027E:0 0801ACC6:500 080A04FA:1 0809CB5E:2 080A027E:7 080A027E:3 0801ACC6:80 080A04FA:0 "
        "0809CB5E:2 080A027E:3 0801ACC6:80 080A04FA:1 080196F8:9 08019142:30 080C20BC:1 080196F8:0 080198AC:2 08093CC4:28 0809366A:1 08093872:1 08093BE2:1 080196F8:0 080198AC:2 "
        "08093CC4:27 0809366A:1 08093872:1 08093BE2:1 080196F8:0 080198AC:2 08093CC4:28 080B8874:0 080B8640:0 080B8874:3 080B8640:0*9 080B8640:65535 080B8874:3 080B8640:0 "
        "080B8640:65535 080B8874:3 080B8640:0*35 080B8640:65535 080B8874:3 080B8640:0*42 080B8640:65535 080B8874:3 080B8640:0*30 080B8640:65535 080B8874:3 080B8640:0*12 "
        "080B8640:65535 080B8874:3 080B8640:0*2 080B8640:65535 080B8874:15 080B8C98:0 080B7326:300 080B8C98:2 080B8DE8:1 080940CC:9054 08094164:20000 0801F278:1 0809893E:1 "
        "080B8874:0 080B8640:0 080B8874:3 080B8640:0 080B8640:1 080B8874:6 080B8640:4 080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B8C98:6 080B8C98:2 080B8DE8:1 0801AD14:2000 "
        "0801AD14:900 080965B4:1 08098822:1 080985BA:27 080B8874:0 080B8640:0 080B8874:3 080B8640:0*13 080B8640:65535 080B8874:3 080B8640:0*45 080B8640:65535 080B8874:3 "
        "080B8640:0*4 080B8640:65535 080B8874:15 080B8C98:0 080B7326:300 080B8C98:2 080B8DE8:1 080986FC:1 080478D0:115 080478D0:158 080478D0:218 0804807C:115 080478D0:206 "
        "0804C264:115 0804BE5C:115 08032F54:4 0804B586:115 0804B4BC:1 0804C264:206 0804BE5C:206 08032F54:4 0804B586:206 0804B4BC:1 0804C8F2:0*7 0804C264:160 0804BE5C:160 "
        "08032F54:3 0804B586:160 0804B50A:1 0804C8F2:0*68 0804D080:0 080B8874:15 080B8C98:2 080B8DE8:1 08049CEE:1 080B8C98:2 080B8DE8:1 080478D0:11 080478D0:197 0804C264:65535 "
        "0804AF7C:1 0804C264:98 0804BE5C:98 08032F54:3 0804B586:98 0804B50A:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 080196F8:65535 080ACD10:1 080B00D8:1 080196F8:65535 080ACD10:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "man45.task=1F>FF man45.months=0 off45.lord=9>255 off45.status=54>55 off196.status=74 city30.owner=9>255 city30.men=900>600 city30.flood=40>42 city30.fund1=200>0 "
        "city30.work1=C4002D>FFFFFFFF",
        "17:F4D9BEFB 17:F4D9BEFB 18:A3201DBC 19:0AC15C87 16:C01058E5 16:C01058E5 14:3FA55EA5 22:5858D61C 19:03C98F87 12:65D63E16 14:CBB75417 18:B46458F5 16:71C8DC8A 16:4DD2B756 "
        "18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 "
        "18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 16:A3C31E61 20:1AFDA8A5 18:B46458F5 9:BF940EC3 18:A3201DBC 21:6AE279B4",
        "city=0E404E3A a=7DFA8DC1 b=FCE46C27 force=75E48CCD realm=976CBC5B rest=91935522",
    ),
    "two players fight for a city, task trade ends": Run(
        "t:1110:D2EA8726:2E5A8EA7 o:27387:8D802CA7:7D2DF8B9 m:27387:8D802CA7:7D2DF8B9 t:28435:2E64AD46:34EEFA78 o:33229:CE6B06CA:E029C985 m:33229:CE6B06CA:E029C985",
        "080B00D8:1 080196F8:9 08019142:30 080C20BC:1 080196F8:0 080198AC:2 08093CC4:29 0809366A:1 08093872:1 08093BE2:1 080196F8:0 080198AC:2 08093CC4:29 0809366A:1 08093872:1 "
        "08093BE2:1 080196F8:0 080198AC:2 08093CC4:28 080B8874:0 080B8640:0 080B8874:3 080B8640:0*25 080B8640:65535 080B8874:3 080B8640:0*28 080B8640:65535 080B8874:3 080B8640:0*3 "
        "080B8640:65535 080B8874:3 080B8640:0*33 080B8640:65535 080B8874:3 080B8640:0*20 080B8640:65535 080B8874:3 080B8640:0*2 080B8640:65535 080B8874:3 080B8640:65535 "
        "080B8874:15 080B8C98:0 080B7326:300 080B8C98:2 080B8DE8:1 080940CC:9052 08094164:20000 0801F278:1 0809893E:1 080B8874:0 080B8640:1 080B8874:3 080B8640:2 080B8874:6 "
        "080B8640:0 080B8874:15 080B8C98:0 080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 080B8C98:2 080B8DE8:1 0801AD14:2000 0801AD14:900 080965B4:2 08098822:1 "
        "080985BA:29 080B8874:0 080B8640:0 080B8874:3 080B8640:65535 080B8874:3 080B8640:0*8 080B8640:65535 080B8874:3 080B8640:0*42 080B8640:65535 080B8874:15 080B8C98:0 "
        "080B7326:300 080B8C98:2 080B8DE8:1 080986FC:1 080478D0:134 080478D0:156 080478D0:197 0804807C:156 080478D0:206 0804C264:134 0804BE5C:134 08032F54:4 0804B586:134 "
        "0804B4BC:1 0804C264:206 0804BE5C:206 08032F54:4 0804B586:206 0804B4BC:1 0804C8F2:0*5 0804C264:210 0804BE5C:210 08032F54:3 0804B586:210 0804B50A:1 0804C8F2:0*18 0808CBE2:1 "
        "080196F8:65535 080ACD10:1 0809CB5E:1 0809CB5E:4 0809CB5E:2 080A027E:5 0801ACC6:200 080A04FA:1 080196F8:65535 080ACD10:1 0809CB5E:1 0809CB5E:4 0809CB5E:3*2 0809CB5E:1*2",
        "man45.task=2F>FF man45.months=0 off45.lord=9>255 off45.status=54>55 off196.status=74>75 city30.owner=9>255 city30.men=2500>2200 city30.trade=50>53 city30.fund2=200>0 "
        "city30.work2=C4002D>FFFFFFFF",
        "16:11B73232 16:CDE977C5 16:C01058E5 16:C01058E5 14:3FA55EA5 22:5858D61C 19:03C98F87 12:65D63E16 18:B46458F5 14:CBB75417 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 "
        "18:B46458F5 18:B46458F5 14:A87CC9B0 9:805136A1 12:40CEB062 9:9178BC59 18:C79137E7",
        "city=46FB07B1 a=A896492F b=B010873F force=AEBFE7BE realm=B4557B56 rest=C1B4E13E",
    ),
    "the attacker's men have work, every kind, a player": Run(
        "t:1049:B18B2CAC:D8E826EA o:9889:E85541F6:1A905D92 m:9889:E85541F6:1A905D92",
        "080196F8:9 08019142:28 080196F8:0 080198AC:2 08093CC4:30 0809366A:1 08093872:1 08093B54:2 08093BE2:1 080196F8:0 080198AC:2 08093CC4:36 080B8874:3 080B8640:2 080B8874:6 "
        "080B8640:0 080B8874:8 080B8874:6 080B8874:3*2 080B8640:4 080B8874:1 080B8874:12 080B8640:4*2 080B8640:3 080B8874:12 080B8874:15 080B8C98:12 080B8C98:8 080B8C98:13 "
        "080B8C98:6 080B8C98:1 080B8C98:3 080B7326:0 080B8C98:65535 080B8D22:1 080196F8:0 080198AC:2 08093CC4:36 080B8874:4 080B8874:6 080B8640:0 080B8874:14 080B8874:15 "
        "080B8C98:6 080B7326:300 080B8C98:6 080B7326:1 080B8C98:0 080B8C98:12 080B8C98:10 080B8C98:4 080B8C98:10 080B8C98:9 080B8C98:11 080B8DE8:1 080940CC:1000 08094164:3694 "
        "0801F278:1 080965B4:0 08097CE0:1 08097D20:25 080B8874:8 080B8874:3 080B8640:5 080B8874:15 080B8C98:5 080B8C98:4*2 080B8C98:14 080B8C98:12 080B8C98:65535 080B8D22:1 "
        "08097DFE:1 080478D0:181 0804C264:181 0804BE5C:161 0804C264:161 0804BE5C:122 080196F8:65535 080ACD10:1 0809CB5E:2 080A027E:7 080A027E:3 0801ACC6:27 080A04FA:1",
        "city30.owner=9 city28.governor=29>38 city28.drill=90>91 city28.bows=30 city28.count=0 city28.free=65535 city28.dev=55",
        "16:4CEFC63E 16:CDE977C5 18:BA2875F0 19:F96728D8 14:FF08953C 17:290D8A25 17:FC383DAA 19:DAB3F6A6 14:F29471B4 12:C10B0C3C 9:F1CA8F4A 14:A5316BB7 10:A3292CD6 9:03F986F5 "
        "17:F4D9BEFB",
        "city=1A1C6373 a=133527D2 b=230F4181 force=994A65B6 realm=C522022F rest=C58CE169",
    ),
    "the attacker's men have work, every kind, against a player": Run(
        "t:1052:707C40E1:FDDAC0B4 e:8610:B05057C2:EFDB1C1D",
        "080196F8:65535 080ACD10:1 0809893E:1 080B8874:0 080B8640:2 080B8874:3 080B8640:0 080B8874:6 080B8640:1 080B8874:15 080B8C98:0 080B7326:90 080B8C98:3 080B8C98:6 080B8C98:2 "
        "080B8DE8:1 0801AD14:9000 0801AD14:20000 080478D0:177 080478D0:148 080478D0:127 0804807C:177 0804C264:148 0804BE5C:148 08032F54:4 0804B586:177 0804B4BC:1",
        "city30.owner=9>1 city28.governor=29>18 city28.drill=90>91 city28.bows=30 city28.count=0 city28.free=65535>45 city28.dev=55",
        "16:AE280B34 18:63771DE9 16:EF3DD298 14:C4956C3D 20:269C5272 22:6E33100C 12:4BEBF264 14:A87CC9B0 9:805136A1 10:E30610F4 9:128629C4 13:F5C6574B 9:9178BC59 18:C79137E7",
        "city=DAAB69E8 a=CF592F27 b=DF479889 force=B10F490F realm=D93EDABB rest=DE2556D9",
    ),
    "the attacker's men have work, arms, computers": Run(
        "t:1048:37285285:DA6F89BD o:5037:D61D0841:96A89F55 m:5037:D61D0841:96A89F55",
        "080196F8:65535 080ACD10:1",
        "city30.owner=9>1 city28.governor=29>202 city28.drill=90 city28.bows=30>46 city28.count=400>0 city28.free=65535 city28.dev=55",
        "16:444AF34D 14:C4956C3D 20:269C5272 13:2F8F57A6 8:87A47A88 18:66C1D30F 16:768CE94F 16:45ED859B",
        "city=0392A1A2 a=F2C9E0C8 b=B226F0AF force=9FBDB5AC realm=53CDA734 rest=F427864F",
    ),
    "途中登用, the chief of the bandits joins": Run(
        "t:1159:56E84293:349C6E35 o:2454:62574B59:1871B5A6 m:2454:62574B59:1871B5A6 t:3560:9E1676D9:AA1C65AA o:4897:AA827793:0E873F8E m:4897:AA827793:0E873F8E "
        "t:6681:1C71BFE5:251F0D95 o:7680:E306D51D:E1D5189D m:7680:E306D51D:E1D5189D t:8775:BE5566FF:2054F670 o:9222:5988E8B6:EACF615C m:9222:5988E8B6:EACF615C "
        "t:10312:9DC35EC8:51BAAB22 o:10750:045FF938:1DC3F8E4 m:10750:045FF938:1DC3F8E4 t:12428:93F8E804:E6E7E786 o:14193:87B9FC30:A42798B5 m:14193:87B9FC30:A42798B5",
        "080B00D8:1 080199F8:0 08051BF0:5 08051C82:1 080199F8:0 08051BF0:8 08051C82:1 080199F8:0 08051BF0:255 080199F8:0 08051BF0:5 08051C82:1 080199F8:0 08051BF0:255 080199F8:0 "
        "08051BF0:4 08051C82:1 080199F8:0 08051BF0:5 08051C82:1 080199F8:0 08051BF0:7 08051C82:1 08050F02:1",
        "force2.at=4>7 force2.gold=49900>37868 force2.food=500>3320 force2.men=5>32 force2.first=255 force2.ruler=7 off158.lord=255>2 off158.status=76>74 off158.city=4>7",
        "18:862BA71A 16:9A210577 17:B3713C93 16:512E03A4 21:B73AC769 23:7E46B7CE 17:754BA4A4 25:92453D58 19:0782AAE6",
        "city=0239E9F7 a=8D795F62 b=A05627B7 force=8178319B realm=02BB9E3E rest=E5572597",
    ),
    "途中登用, the player refuses the chief of the bandits": Run(
        "t:1164:FCFFA18C:F2B304DA o:2619:C26F072D:FD43F6C5 m:2619:C26F072D:FD43F6C5 t:3714:FE2D5ED2:721A012B o:5004:8ECAB0F5:8102A40F m:5004:8ECAB0F5:8102A40F "
        "t:6160:6DB88F5F:BBC71A0B o:7040:B62C77A7:645C6196 m:7040:B62C77A7:645C6196 t:8146:74EE1F58:4B6953FD o:9409:0B882575:46569D92 m:9409:0B882575:46569D92 "
        "t:10505:1F4BCB4F:E89429BA o:11965:F8AB105C:41C6EDDC m:11965:F8AB105C:41C6EDDC t:13894:367A0E93:689850F3 o:15619:B611584F:6F9E8857 m:15619:B611584F:6F9E8857",
        "080B00D8:1 080199F8:0 08051BF0:1 08051C82:1 080199F8:0 08051BF0:4 08051C82:0 080199F8:0 08051BF0:0 08051C82:0 080199F8:0 08051BF0:2 08051C82:0 080199F8:0 08051BF0:2 "
        "08051C82:1 080199F8:0 08051BF0:1 08051C82:0 080199F8:0 08051BF0:1 08051C82:1 080199F8:0 08051BF0:0 08051C82:0 080199F8:0 08051BF0:4 08051C82:1 080199F8:0 08051BF0:5 "
        "08051C82:0 080199F8:0 08051BF0:7 08051C82:1 080199F8:0 08051BF0:5 08051C82:1 08050F02:0",
        "force2.at=4>5 force2.gold=3000>2827 force2.food=9000>11421 force2.men=40>53 force2.first=255 force2.ruler=7 off158.lord=255 off158.status=76>75 off158.city=4",
        "16:9654CF1D 21:B73AC769 25:25D7EEFF 17:B3713C93 16:512E03A4 17:FDA17962 17:9D93EFA1 16:CC95E5A6 18:C467CE3F 17:754BA4A4 23:7E46B7CE 17:754BA4A4 25:92453D58 19:0782AAE6",
        "city=5BE39646 a=8113DA8E b=1CEDDC3A force=D8A3BB21 realm=CA6CBE4C rest=FA0363F8",
    ),
    "登用 of a wandering player": Run(
        "t:1054:D627706E:CC55E9A3 o:84856:98F053AB:E5862ACF m:84856:98F053AB:E5862ACF t:86038:BAE28A2E:8C991B27 o:90586:83BD5561:3A51AE5E m:90586:83BD5561:3A51AE5E",
        "080199F8:1*280 080199F8:0 08051BF0:25 08051C82:1 080B00D8:1*2 080199F8:1 08051D66:1 08051DBA:1 0809B4B8:1",
        "city26.free=65535 city26.first=255>19 off202.next=3 force1.at=26>25 force1.gold=49900>50000 force1.food=0>2460 city26.gold=6000>4913 city26.food=7800>6050 city26.owner=0",
        "16:76F36CA5 16:E194AC2E 16:46B8A2D7 17:1543A747 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E "
        "13:DEAD530E 13:DEAD530E 13:DEAD530E 13:DEAD530E 17:6E7233A1 25:92453D58 18:2ABFB5C1 18:94A674AC 16:53ADBCF8 16:532374D3 16:8EA0CA7C 16:11B73232 16:45ED859B",
        "city=3070CFCD a=EBC4FC97 b=1CA1E3F8 force=4F2F1D90 realm=8E6CC23C rest=26677AF1",
    ),
    "援助 for a wandering player from a player": Run(
        "t:1057:6AC2C19A:F4F5C2F8 o:6054:64C03A60:5436C92B m:6054:64C03A60:5436C92B",
        "080196F8:65535 080ACD10:1 080199F8:3 080199F8:2 08051F50:1 0809CB5E:2 0809CB5E:3 0809CB5E:2 0809CB5E:3 0809CB5E:0",
        "city26.free=65535 city26.first=255 off202.next=3 force1.at=26 force1.gold=3000>3457 force1.food=9000>10428 city26.gold=6000>5543 city26.food=7800>6372 city26.owner=0",
        "16:532374D3 16:8EA0CA7C 18:5AA7100C 16:46B8A2D7 18:9D0F3E52",
        "city=6F2B7DBF a=51714029 b=6921801A force=FA60F241 realm=C6A79F0A rest=3D278963",
    ),
    "援助 for a wandering computer from its ally": Run(
        "t:1116:DEC8B8DA:5A7D2FD2 o:2091:86D1F4D9:9FFA976B m:2091:86D1F4D9:9FFA976B",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city26.free=65535 city26.first=255>19 off202.next=3 force1.at=26 force1.gold=900>1374 force1.food=0>1396 city26.gold=6000>3987 city26.food=9000 city26.owner=0",
        "17:1543A747",
        "city=DE380D25 a=69D292D6 b=6AB5F6FC force=E652D772 realm=6322272F rest=1226272E",
    ),
    "旗揚 of a wandering player": Run(
        "t:1055:C2271A37:BE30A962 o:3178:85EB7E40:735012DF m:3178:85EB7E40:735012DF",
        "080199F8:3 080521D0:1",
        "force1.at=24>255 force1.gold=90>0 force1.food=500>0 force1.men=5>0 force1.first=255>24 force1.ruler=202 city24.owner=255>1 city24.men=0>5 city24.drill=0>100 "
        "city24.governor=65535>202 city24.adviser=65535>83 city24.chamberlain=65535>3",
        "16:532374D3 17:1543A747 16:50F89BB4",
        "city=10799DA8 a=9AEC4CE9 b=6BF2E964 force=F2C5C812 realm=CBDE1167 rest=5486E05F",
    ),
    "the guards of a computer catch a man of a wandering computer": Run(
        "t:1056:37F77038:81E0BB49 o:3725:BC186B09:37CF0E91 m:3725:BC186B09:37CF0E91",
        "080196F8:65535 080ACD10:1",
        "city26.captive=65535>195 city26.first=255>19 city26.governor=130 force1.at=26>25 force1.first=255 off202.next=3 off202.items=2228224 off98.items=12583040",
        "16:8EA0CA7C 18:5AA7100C 16:43553D3A 17:1543A747 16:50F89BB4",
        "city=A5A3DA94 a=50F66AAB b=75D7F781 force=853DD41C realm=A628336C rest=A4753C72",
    ),
    "the guards of a player catch a man of a wandering player": Run(
        "t:1055:31189C19:9173C3AC o:5568:964511B0:9F895BAB m:5568:964511B0:9F895BAB",
        "080196F8:65535 080ACD10:1 080199F8:0 08051BF0:28 08051C82:1 0805169A:0*3 0805169A:2",
        "city26.captive=65535>115 city26.first=255 city26.governor=130 force1.at=26>28 force1.first=255 off202.next=3 off202.items=2228224 off98.items=12583040>12583104",
        "16:CDE977C5 16:45ED859B 18:2ABFB5C1 20:10226129 17:DA060C93 16:4B1CE875 19:5D7BC73A",
        "city=F2EC3B1D a=9E4B8603 b=F48425DC force=40CB84F4 realm=C7660207 rest=AC7320DE",
    ),
    "a wanderer whose only way is besieged": Run(
        "t:1060:45197E53:D6CA7FC8 o:6475:77D8C219:D5D56AB5 m:6475:77D8C219:D5D56AB5 t:7524:6EC552F6:47A0E693 o:11693:ECE9AEA2:8672EDFF m:11693:ECE9AEA2:8672EDFF "
        "t:14286:1C2D4141:886BAE8A o:22218:A9165AF4:B7885114 m:22218:A9165AF4:B7885114",
        "080196F8:65535 080ACD10:1 0809CB5E:2 080A027E:7 080A027E:0 0801ACC6:900 080A04FA:1 080196F8:65535 080ACD10:1 080B00D8:1 0809CB5E:0 0808EF3E:1 0808EC88:2 0808EB1E:3 "
        "0808EBDC:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "force9.at=15>12 city14.marks=0>B000 city14.owner=5 city15.owner=255>5",
        "16:E194AC2E 16:50F89BB4 17:F4D9BEFB 18:9EEB0000 16:CC51F8AB 17:1543A747 16:B9418CAA 16:11B73232 16:532374D3 17:77E92231 16:CDE977C5 14:64412217 12:30B1A7AA 9:9DCF8BA3 "
        "16:53ADBCF8 19:C15FBF48 19:DC2F3017 16:CF04DFE7 18:A3201DBC 19:0AC15C87 17:D3286084 16:B9CF4481 23:62F13ECB 23:585F3BFB 16:12E2157E 16:F7B5EF00",
        "city=CB85CCF8 a=9489C4FB b=C05DA22B force=55F9EACE realm=541FDB6E rest=5F4C668F",
    ),
    "a hired tribe comes, the employer is a player": Run(
        "t:1714:4C86E69A:0AEDE183 o:6717:77541912:50E62ED1 m:6717:77541912:50E62ED1",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city30.men=90>61 city30.gold=5000 city30.food=9000 city30.dev=60 city30.people=5000 city30.owner=9 force21.joint=1>255 off222.status=F4>40F4",
        "16:CDE977C5 16:45ED859B 18:C3E89778 17:1543A747 18:2ABFB5C1 16:E194AC2E 16:8EA0CA7C 20:BA2FAA4D 10:1AFAE63F 18:CE9C1AFD",
        "city=07122F3D a=8696BAA8 b=2E34E69B force=2A575489 realm=6006D57C rest=66F84339",
    ),
    "a hired tribe plunders, the owner is a player": Run(
        "t:1047:28893EC4:3913E1DF o:4630:ED19F0E6:7BD906E2 m:4630:ED19F0E6:7BD906E2",
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 08005A7A:0",
        "city30.men=40 city30.gold=5000>4900 city30.food=9000>8730 city30.dev=60 city30.people=5000 city30.owner=9 force21.joint=1>255 off222.status=F4",
        "16:444AF34D 18:C3E89778 17:1543A747 18:2ABFB5C1 19:749B7826 17:03142349 16:8799BA30",
        "city=B12C7CED a=F0EE8947 b=9C50BB9C force=2F2EFF9F realm=5664725F rest=B767EA5D",
    ),
    "a hired tribe without men stays at home": Run(
        "t:1057:6F7EF492:4718C8CB o:3774:5BF029DB:2479B92A m:3774:5BF029DB:2479B92A",
        "080196F8:65535 080ACD10:1",
        "city30.men=1500 city30.gold=5000 city30.food=9000 city30.dev=60 city30.people=5000 city30.owner=9 force21.joint=1>255 off222.status=F7",
        "16:E251BCEE 16:76F36CA5 18:2ABFB5C1 16:B376A326 17:1543A747",
        "city=DF5CA08D a=669A18AE b=54CF836D force=B5C293FC realm=C9E61291 rest=36DB7810",
    ),
    "men of the tribe 21 are taken in 222, the owner is a player": Run(
        "t:1011:A13D7982:AB4B3D95 o:5355:225FF853:66BD55CA m:5355:225FF853:66BD55CA",
        "080196F8:65535 080ACD10:1 0809CB5E:4*2 0809CB5E:0 08005A7A:1 0808C234:2",
        "city41.men=2000>1956 city41.captive=65535>187 city41.free=65535 force21.joint=2>255",
        "18:46E5B798 18:D083AF7D 19:FD368059 12:F6BD6DAB",
        "city=5AB5B8CD a=E97E77C5 b=CC362E57 force=A7A42306 realm=53F61B01 rest=2C887847",
    ),
    "the tribe finds the city under siege, the owner is a computer": Run(
        "t:1111:99BA99A0:9D67B880 o:9724:5479590A:D9AFA639 m:9724:5479590A:96265CD1 t:10762:D591BBCF:1EB7904F o:12634:02401AFD:81C628E8 m:14812:EE542FB5:7CA8834A",
        "080B00D8:1 080196F8:9 08019142:28 080196F8:0 080198AC:2 08093CC4:255 080196F8:0 080198AC:2 08093CC4:26 080B8874:3 080B8640:2 080B8874:2 080B8874:9 080B8640:1 080B8874:12 "
        "080B8640:0 080B8874:65535 080B8902:1 080196F8:0 080198AC:2 08093CC4:30 080B8874:0 080B8640:2 080B8874:3 080B8640:2 080B8640:1 080B8874:0 080B8874:9 080B8640:0 080B8874:12 "
        "080B8640:65535 080B8874:10 080B8640:4 080B8874:6 080B8640:1 080B8640:2 080B8874:9 080B8640:4 080B8640:2 080B8640:1 080B8640:0 080B8874:6 080B8874:15 080B8C98:4 080B8C98:7 "
        "080B8C98:2 080B8C98:9 080B7326:300 080B8C98:7 080B8C98:0 080B8C98:3 080B7326:150 080B8C98:9 080B7326:0 080B8C98:6 080B8C98:1 080B8C98:7 080B8C98:8 080B8C98:0 080B8C98:9 "
        "080B7326:1 080B8C98:0 080B8C98:9 080B7326:300 080B8C98:5 080B8DE8:1 080940CC:8901 08094164:20000 0801F278:1 080965B4:1 08097CE0:1 08097D20:27 080B8874:12 080B8874:65535 "
        "080B8902:1 08097DFE:1 080478D0:118 080478D0:79 0804807C:79 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city30.men=2500>2054 city30.gold=9000>17901 city30.food=20000>30813 city30.dev=47 city30.people=3330 city30.owner=9 force21.joint=4>255 off222.status=F4",
        "14:C4956C3D 12:4BEBF264 12:ED985E73 16:CDE977C5 18:9B706037 16:1D34E1DA 9:6A5ADFFD 14:47C18BF2 10:A3292CD6 9:03F986F5",
        "city=B85B0DF7 a=957FE470 b=B97953F7 force=BF42EA94 realm=5278B60B rest=1D1BC879",
    ),
    "the league against Dong Zhuo": Run(
        "t:12375:254E4C13:D3B81F21 o:13792:990FC78C:0D14D474 m:13792:990FC78C:0D14D474",
        "080B00D8:1*3 080196F8:65535 080ACD10:1",
        "force6.ruler=87 force3.ruler=122 realm.pact6_2=0 realm.pact6_1=0>140 realm.pact6_3=0 realm.pact2_1=0",
        "30:8F882061 18:B8C4CED6 7:4D6E0EC5 19:A8249236 17:67644D01 17:81C4CBE6 21:45C4E942 28:9E202CE0 28:3FA177AA 31:0BF5F4F8 21:02623487 21:C4E71BE6 27:80E98326 29:8B106594 "
        "20:1D433158 18:66B7F8D8 18:862BA71A",
        "city=4220F28A a=442E16F9 b=BBF34A74 force=469E37FC realm=5B990B2E rest=1272A5AB",
    ),
    "the banquet of Wang Yun": Run(
        "t:17179:98022294:6CAB9584 o:21610:00AE5E4A:6C58E580 m:21610:00AE5E4A:6C58E580",
        "080196F8:65535 080ACD10:1",
        "force3.ruler=122 force3.first=10 off122.status=140 off144.status=22 off123.status=34 off160.status=71 off10.status=54 off143.city=12 city12.governor=122 "
        "city10.governor=64 realm.progress=0>2",
        "16:B6113E0B 25:BCB58506 25:EE36B59E 17:A9244C23 31:D53F0E4E 20:67D0677E 15:9147931D 31:F79996BA 2:A60A958A 16:FD199926 12:8877B148 21:44138FE5 11:B385E41C 8:74604BAF "
        "25:C618FFCC 14:F05E632D 2:64E0CAF2 6:9EC8BC26 13:EE79FC91 21:CC6CF229 29:C8286CE0 25:47751B70 13:E3A68720 33:0047C3EA 30:D5C12B8A 26:90870011 16:87890F96 16:7D5609F1 "
        "18:66B7F8D8 16:E251BCEE 18:862BA71A 16:DB03EF0D 16:79D5A767 16:9654CF1D 16:6FB93002",
        "city=FFBBDA1F a=AD0D118F b=ACA0B6B2 force=1C0B6B17 realm=99A69329 rest=D741E260",
    ),
    "Lu Bu in the garden": Run(
        "t:13898:DB45C64E:4C198DED o:17927:373A41F9:1F6188B8 m:17927:373A41F9:1F6188B8",
        "080B00D8:0 080196F8:65535 080ACD10:1",
        "force3.ruler=122 force3.first=10 off122.status=140 off144.status=22 off123.status=34 off160.status=71 off10.status=54 off143.city=12 city12.governor=122 "
        "city10.governor=64 realm.progress=2",
        "5:2E8181C2 14:63DCC219 4:6586B537 33:7CCE67BE 25:E8A6AD6A 15:8B9CE211 19:094B4BC0 2:64E0CAF2 11:F02C5EB9 5:9BF8D32E 22:80B7B144 2:64E0CAF2 14:C6DCD7F9 18:0F7CCACC "
        "2:64E0CAF2 30:E9D6A570 31:3872394D 33:730E1AB3 22:8B49C1BF 33:95D588BC 20:61AAB7EF 16:9A210577 16:DB03EF0D 16:DD321160 18:3A14D206 16:017EAB5F 18:66B7F8D8 17:4E3850C0 "
        "18:862BA71A",
        "city=77A93B26 a=B0F8ACEF b=CDB84B16 force=EAA46E41 realm=1A0861DF rest=DF0A83DE",
    ),
    "Dong Zhuo is killed, prisoners and tasks at his court": Run(
        "t:15041:6EC1F9B4:F5584A6D o:19943:F835CD57:130B621F m:19943:F835CD57:130B621F",
        "080B00D8:1*2 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force3.ruler=122>160 force3.first=10 off122.status=140>47 off144.status=5022>4027 off123.status=34>37 off160.status=71>170 off10.status=54 off143.city=12>15 "
        "city12.governor=122>160 city10.governor=64 realm.progress=2>0 off160.items=1050624>1051424 man18.task=F2>FF city12.captive=22",
        "12:4733E339 31:0667B2BD 21:DF23FA57 25:DD3195A6 31:FC76CD7D 3:5414D0E4 27:C7BD6E52 17:D56141B5 26:CCC1AAEB 21:0AF5FF9E 17:17B81738 14:CF8C4953 13:BD60F4A9 9:F7BF177D "
        "26:8924EA2A 16:192169F7 3:5414D0E4 13:117D64B6 13:ACB6359E 14:7456C419 20:C1482003 19:272AD5B9 17:B3713C93 16:79D5A767 16:6FB93002 18:952A9538 16:0A361981 16:8030BD6B "
        "18:66B7F8D8 16:9654CF1D 18:7AAAE0DA 16:87890F96",
        "city=2AA0E451 a=29DBF9A1 b=77016078 force=28B88D8E realm=4C74AFF1 rest=E892C925",
    ),
    "the emperor stays": Run(
        "t:8424:1121ECB3:FAD16BC5 o:9228:CF90CE78:AF91294A m:9228:CF90CE78:AF91294A",
        "080B00D8:1*2 080196F8:65535 080ACD10:1",
        "force0.ruler=98 force0.flags=0>40 off98.items=12583042 off98.status=160 force1.flags=0",
        "19:A56DF0C6 32:0CC05BCC 17:3A38704D 30:723FC180 25:B357C82F 29:A3125C8C 31:CCB5DBCA 17:DFD89F2A 22:C052724C 20:945B6788 18:2ABFB5C1",
        "city=A24443D9 a=BEE8F988 b=5E85AC1B force=F71C16CA realm=553DC022 rest=2CF49639",
    ),
    "the emperor leaves with the seal": Run(
        "t:6304:C7A93DD6:A3152757 o:8342:33327280:537D612C m:8342:33327280:537D612C",
        "080B00D8:0*2 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "force0.ruler=98 force0.flags=0 off98.items=12583042>4194434 off98.status=160 force1.flags=0",
        "17:3A38704D 30:723FC180 25:B357C82F 29:A3125C8C 27:A886618A 17:F7CB73E9 12:8DFAACE6 26:748EB2EB 15:AFB18622 18:2ABFB5C1 16:CDE977C5 18:C3E89778 16:33C89DB3",
        "city=F362144E a=4EEB579E b=FE979A5E force=F16F2752 realm=3B710E97 rest=851C9CD9",
    ),
    "Xu Shu goes, Liu Bei is a player": Run(
        "t:10724:E432BAEE:22AFF736 o:16966:01B4E1A7:A85F5C80 m:16966:01B4E1A7:A85F5C80",
        "080B00D8:1*4 080196F8:65535 080ACD10:1",
        "off88.lord=1>0 off88.city=22>6 off88.loyalty=100>60 off88.status=62>4062 city22.adviser=88>65535",
        "18:D06997C2 31:A9098BF5 19:597FBB4E 13:B6174697 22:E83428CB 15:FD77A351 22:C4320CF5 22:13060CEF 29:23D9A421 11:6079E0A4 12:091590AE 21:C7335568 21:4BA441D5 18:771A1D30 "
        "15:77EE141E 27:1CE23209 11:6079E0A4 13:C214EA59 19:48570DF9 12:ADB347FC 8:E77ECE1C 16:E70A9400 16:FBC4F3D4 16:AEF662EF 16:46B8A2D7 16:11B73232 14:5555C723 12:30B1A7AA "
        "8:1A9D6F55",
        "city=21686DCC a=CA2AB39A b=349608AD force=B26D64F4 realm=334698BA rest=883A0CA7",
    ),
    "Xu Shu stays, computers": Run(
        "t:1076:C46F9617:08F80BF5 o:8922:0F79AF50:770EAEAF m:8922:0F79AF50:770EAEAF",
        "080196F8:65535 080ACD10:1",
        "off88.lord=1 off88.city=22>21 off88.loyalty=100 off88.status=62>4062 city22.adviser=88>65535",
        "16:FBC4F3D4 14:25069DF5 20:97D46C9E 13:C43CE9F1 9:287633AA 16:70A29FD6 13:C214EA59 19:48570DF9 12:ADB347FC 8:E77ECE1C 16:6EA91088 17:955182C7 16:11B73232 16:E07D84AF "
        "18:C3E89778",
        "city=49070AE4 a=505C9478 b=4976880A force=36918827 realm=F6771ACA rest=E2DBE1F1",
    ),
    "three visits to Zhuge Liang": Run(
        "t:17111:FC9B1E4E:78A79F83 o:22688:5FE7ED6A:83953FEC m:22688:5FE7ED6A:83953FEC t:29585:0F17529E:14EC5A2D o:34370:CDD241AF:5B357898 m:34370:CDD241AF:5B357898 "
        "t:51161:BFC405EE:9F05917D o:54097:07B1DAE4:9A35B35D m:54097:07B1DAE4:9A35B35D",
        "080B00D8:1*2 080196F8:65535 080ACD10:1 080B00D8:1*2 080196F8:65535 080ACD10:1 080B00D8:1 080196F8:65535 080ACD10:1 0809CB5E:4 0809CB5E:0",
        "realm.progress=1>0 city22.free=1>39 city22.hidden=84 city22.governor=186 city22.adviser=65535>6 city22.first=255",
        "19:91421D67 25:A4D11762 19:2DF6A0D5 19:0C5F3590 23:BF1F07FB 17:A343DAD0 17:AEC80833 19:392A67A7 12:B0C3B1DB 21:7D81B2DF 25:FEE09265 21:F59150F5 17:04DFAAE9 10:A9A077CE "
        "29:C0C61C82 3:82C738CE 3:DF9C4456 13:15FE4999 28:43B3D3AA 12:B3FADA27 15:DCDAAD17 29:15BC640C 17:EA904762 19:164D2FC5 9:BF8BAEA8 12:96A44F74 14:F680ABBB 16:77A89474 "
        "16:70A29FD6 13:C214EA59 19:FCB35D6A 12:3A59B918 8:E77ECE1C 16:A0E31421 16:0F0ED86C 18:C3E89778 16:99F9BD3F 18:2ABFB5C1 17:13A3AA38 15:0728FCBF 18:58879C6E 15:DCDAAD17 "
        "25:2DD6953C 17:CE585EEA 26:F470F64B 12:FE3E683B 19:87F66493 14:F680ABBB 14:86CC567B 20:16A5170A 13:4D0B88F6 8:E77ECE1C 14:25069DF5 20:582BEF60 13:C43CE9F1 8:064908A8 "
        "17:13A3AA38 32:EBE9344C 31:595452F3 31:1E0FA1CF 11:0BCC9D25 15:E3AA165D 23:1AA8AB93 15:DCDAAD17 18:98886A59 17:C9EF3D17 17:2B70D116 8:71F94A22 13:B1F21B4C 11:F141D3ED "
        "22:6DA6BA49 29:1F6A7FFB 26:CBC84343 31:74E1C51A 27:60EE84CC 20:713DE284 30:05E82DE0 18:6C3144A2 26:05B0693D 15:90A6CF92 18:4108F950 16:42C10EB6",
        "city=EC35C8D8 a=6F479A01 b=DF7ABC8C force=09683156 realm=701E17DA rest=7F5AEC25",
    ),
    "the third visit is refused, people of 208": Run(
        "t:5762:773F33BD:0445C108 o:11398:1310920A:C4D33662 m:11398:1310920A:C4D33662",
        "080B00D8:0*2 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "realm.progress=1>0 city22.free=1 city22.hidden=84 city22.governor=186 city22.adviser=65535 city22.first=255",
        "17:13A3AA38 32:EBE9344C 31:595452F3 33:CA3D5AB8 15:A0478D5E 18:E345E5CB 2:64E0CAF2 12:A8FD19D2 18:C3E89778 13:C214EA59 19:48570DF9 13:2D1CF6EF 8:E77ECE1C 16:E70A9400 "
        "16:FBC4F3D4 14:ABEE5C18 21:0D899707 12:30B1A7AA 8:064908A8",
        "city=269217BD a=3302B6AC b=D0F56BA0 force=3D27E3BA realm=1680AAE1 rest=65134D2C",
    ),
    "visit to Zhuge Liang in month 1, a computer": Run(
        "t:6276:1CE1534C:F38BBE49 o:20957:9AC6A14C:E2059D7E m:20957:9AC6A14C:E2059D7E",
        "080196F8:65535 080ACD10:1 0809CB5E:2 080A027E:2 0801ACC6:1 080A04FA:1 0809893E:1 080B8874:6 080B8640:0 080B8874:0 080B8640:1 080B8874:6 080B8874:10 080B8874:3 080B8640:3 "
        "080B8874:15 080B8C98:9 080B8C98:11 080B8DE8:0 080B8874:0 080B8874:15 080B8C98:4 080B8C98:2 080B8DE8:1 0801AD14:170 0801AD14:8500 08098822:1 080985BA:255 080985DA:1 "
        "080478D0:87 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:0 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804D080:1",
        "realm.progress=1>0 city22.free=1>65535 city22.hidden=84 city22.governor=186 city22.adviser=65535 city22.first=255>24",
        "17:7B0BCE58 17:FD3D0FDE 20:FCD7F351 16:F14FB49E 25:86992726 25:2F8827FB 16:6EA91088 18:B8AAD969 16:47C1BDDA 14:C974D9FC 18:256F175A 22:CDBFC1FB 19:32653740 12:30B1A7AA "
        "9:BBB79DE4 14:C7ABEE53 9:6931FB0B 9:89209901 9:9C826194 9:B895D0BA 10:65394024 9:DAD8DEA4 16:E70A9400 18:C3E89778 18:1B5B832A 14:25069DF5 20:97D46C9E 12:7E712B94 "
        "8:064908A8",
        "city=92002B8C a=941AE5D5 b=3F4D4902 force=63EDC9BA realm=F7A2925C rest=CB5DA1AD",
    ),
    "the son appears and his father is a mole": Run(
        "t:2583:5C60FE69:DC1CE059 o:4302:E5457806:9970203D m:4302:E5457806:9970203D",
        "080B00D8:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "off28.lord=6 off28.status=64 off236.lord=255>22 off236.city=255>15 off236.status=7>D4 off237.lord=255>0 off237.city=255>26 off238.lord=255>0 off239.lord=255>1 "
        "off240.lord=255 off241.lord=255",
        "19:C15FBF48 19:DC2F3017 16:46B8A2D7 18:C3E89778 18:5AA7100C",
        "city=8447046D a=F0BAAAAE b=A721D9BA force=8ABC9D6B realm=832B224A rest=2A0EB275",
    ),
    "the son appears and his father is a captive of a wanderer": Run(
        "t:2583:07E3B882:4954BE05 o:4687:EF27318C:B265853D m:4687:EF27318C:B265853D",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "off28.lord=1 off28.status=264 off236.lord=255>0 off236.city=255>26 off236.status=7>4014 off237.lord=255>1 off237.city=255>25 off238.lord=255 off239.lord=255 "
        "off240.lord=255 off241.lord=255",
        "19:C15FBF48 19:DC2F3017 18:C3E89778 18:40DF44F8 16:50F89BB4 16:38070F0F",
        "city=E791BA8F a=2F664294 b=2301D87A force=D4D93AEF realm=DA02ED7B rest=DB49BE16",
    ),
    "the son appears and his father is besieged": Run(
        "t:1113:6427B36B:97BF6BBE o:1980:EE19E874:F763DBA9 m:1980:EE19E874:F763DBA9 t:4928:000012AB:C7E95488 o:8753:E2EDBB6D:D261005E m:8753:E2EDBB6D:D261005E",
        "080B00D8:0 080196F8:65535 080ACD10:1 0809CB5E:3*2 0809CB5E:0 080196F8:65535 080ACD10:1",
        "off28.lord=1 off28.status=61 off236.lord=255>0 off236.city=255>23 off236.status=7>4014 off237.lord=255>1 off237.city=255>25 off238.lord=255 off239.lord=255 "
        "off240.lord=255 off241.lord=255 city25.owner=1 city25.marks=0>D000",
        "16:8EA0CA7C 25:DB6E838F 19:C15FBF48 19:DC2F3017 16:39D0B095 18:94A674AC",
        "city=15973063 a=8A2FBEF0 b=B6BE8194 force=4D5809C8 realm=1BCA2C3F rest=CAB3A1FC",
    ),
    "no gold in January, computers": Run(
        "t:7253:70308ACF:ED1D3444 o:10361:CEA2E6C3:26D30C75 m:10361:CEA2E6C3:26D30C75",
        "080B00D8:1 0809CB5E:2 080A027E:3 0801ACC6:26 080A04FA:1 080196F8:65535 080ACD10:1",
        "city25.men=3000>2085 off45.lord=9 off196.lord=9 city25.free=2>10 city23.free=136>131",
        "20:AEC6400B 16:F14FB49E 20:7D40B964 16:F14FB49E 25:731110B4 25:66D7AF0D 25:48437750 25:E45B5E58 16:E194AC2E 16:768CE94F 16:444AF34D",
        "city=8078A4E2 a=75FC56C9 b=961D500C force=42449533 realm=A3B9E38C rest=698DE56A",
    ),
    "no food in autumn, a player": Run(
        "t:13923:8E12A901:593762DC o:15544:6C75515C:F63FF51B m:15544:6C75515C:F63FF51B",
        "080B00D8:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "city25.men=9000>5033 off45.lord=9 off196.lord=9>255 city25.free=2>10 city23.free=136>14",
        "20:91AE08A9 25:D8C8F370 25:4BF8B45D 25:C8BEF128 25:B4740978 25:09136D10 24:B0EDD2F0 25:8F095D6E 25:FA42F9BC 25:CF15D83B 25:59601650 25:CE3E761A 25:9CBD4682 25:758AFAFD "
        "24:C4372561 25:EEB12C15 25:77AB6E2D 17:8E8ACB19 25:93C9D2B3 17:6C1F1267 17:5783ED01 17:27733638 17:F8F62EFE 17:C194B863 25:6EA8BBCD 25:D92BE8B0 17:EE8441F8 17:97843C34 "
        "17:CA6B32F4 17:4CB6FB2F",
        "city=838459EF a=5D0F7547 b=C1E8C812 force=F6F5395E realm=C80B74E3 rest=7CE22CE8",
    ),
    "volunteers come to a player": Run(
        "t:2275:FB460A51:4B3387C4 o:3378:D5B11325:A4A29581 m:3378:D5B11325:A4A29581",
        "080B00D8:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "city25.men=2000>2007 city25.drill=90>86 city25.spirit=90>97",
        "26:C534DBF1 16:E194AC2E 18:C3E89778",
        "city=5283EC46 a=43001279 b=9D8CA98C force=687B8754 realm=A4FFF7B9 rest=4B7EB5FE",
    ),
    "rulers fall ill": Run(
        "t:3877:84DD21F9:803F1DF2 o:3936:CC63D7C0:844B9D43 m:3936:CC63D7C0:844B9D43",
        "080B00D8:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 "
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "off98.status=160 off202.status=150 off105.status=170 off29.status=150 off197.status=140",
        "20:A43F20E4 20:0C02170A 20:D2DA32D1 16:40941D0D 16:477F1865",
        "city=C62CE811 a=687CE17E b=4E703946 force=7BB0EDF6 realm=9B87BB18 rest=2043457A",
    ),
    "a mole after 5 months comes home to a computer": Run(
        "t:1108:03B1491B:887FE1BC o:3375:19BCB7B8:8A31402B m:3375:19BCB7B8:8A31402B t:4415:F743EC25:8DE92800 o:7067:4F652B50:6872290E m:7067:4F652B50:6872290E",
        "080B00D8:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "man45.word=58>0 off45.lord=1>9 off45.status=54>4054 off45.city=25>30 man45.home=9",
        "16:43553D3A 17:1543A747 18:C3E89778 16:444AF34D 16:38070F0F 18:2ABFB5C1 18:94A674AC 16:50F89BB4 18:4108F950",
        "city=F6D87021 a=487B8D66 b=458C7C05 force=2A9D9D1F realm=556E9C74 rest=E0A71FD4",
    ),
    "a mole after 5 months serves a wanderer": Run(
        "t:1081:D294B54D:BC683176 o:3261:359655C8:00A303F7 m:3261:359655C8:00A303F7 t:4406:7522AE27:E5B17523 o:6139:E28A5BA8:66E6716F m:6139:E28A5BA8:66E6716F",
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 080B00D8:1 080196F8:65535 080ACD10:1 080199F8:65535 080ACD10:1",
        "man45.word=58>78 off45.lord=255 off45.status=55 off45.city=25 man45.home=9",
        "18:C3E89778 18:2ABFB5C1 16:AA4E5EED 17:1543A747 18:60EA19ED 18:1A1147B3 18:4108F950",
        "city=9F2447B6 a=6BBDE9C8 b=16A3670E force=B8EB039E realm=ECAC6113 rest=BB476D1C",
    ),
    "experienced officers learn, players": Run(
        "t:19107:8030CE98:F439D965 o:19348:7E40AB9E:47C1E003 m:19348:7E40AB9E:47C1E003",
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "off45.items=0 off202.status=150",
        "14:F8DB96BD 14:8BC9764D 14:25E7C328 14:96ACCFC2 14:2846E163 15:F2D06D80 14:11911AA3 15:920F432B 14:3EC49C6A 14:F63CDABF 14:17FE4738 14:5629C7EF 14:96532BA7 14:5ABB913C "
        "14:C0BF2108 14:4D6793CC 14:B74A4705 14:C694ABCC 14:9E52EE29 14:0A1424F2 14:4E14F06E 14:D2303A3E 14:FFCDBB73 14:5FA3A401 14:F11C5537 14:2A99284C 14:930D1FD9 14:596F9E19 "
        "14:BA9EB6E0 14:EA485BBE 14:B9DF62DC 14:9FA688CF 14:5A2339C8 14:BFF446E6 14:9A91D97E 14:F05C2FCB 14:CEACA164 14:1554D3F1 14:F7CB81EE 14:DD876C16 14:C14485FD",
        "city=D0254D51 a=51A50FED b=26A05FA7 force=32F1D565 realm=5CE1DBC0 rest=2318F432",
    ),
    "pacts run out, alliance": Run(
        "t:2407:F9162AA2:088F9768 o:13053:033EFF76:C9B29FA8 m:13053:033EFF76:C9B29FA8",
        "080B00D8:1 080196F8:65535 080ACD10:1 0809893E:0 080B8874:15 080B8C98:4 080B8C98:2 080B8DE8:1 080478D0:39 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:1",
        "force1.joint=7>255 force0.joint=2>255",
        "19:DE68EC72 19:8BA55D3D 19:726E13FA 16:CDE977C5 14:BC9015B4 20:EBE32458 22:32989773 13:A054EC74 9:12D00C0D 13:7A1DEC99 9:03F986F5 18:736DC682 16:33C89DB3",
        "city=49056B28 a=24C69698 b=5D895D48 force=E955E3E5 realm=2099FA3D rest=7E33C40E",
    ),
    "epilogue of scenario 5 force 0 as emperor": Run(
        "t:1067:43733D4D:4A94178D o:10365:E6E65E76:490B5FA9 e:19353:37563390:431C6777",
        "080B00D8:1 080196F8:9 08019142:16 080196F8:0 080198AC:2 08093CC4:32 080B8874:0 080B8640:1 080B8874:3 080B8640:3 080B8874:6 080B8640:1*2 080B8640:0 080B8874:15 080B8C98:0 "
        "080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 080B8C98:2 080B8DE8:1 080940CC:2000 08094164:9000 0801F278:1 08097CE0:0 080478D0:216 080478D0:198 "
        "080478D0:157 0804C264:216 0804BE5C:216 08032F54:6 0804B586:216 0804B4BC:1 0808C234:1 0808C234:3 0808C234:2*2 0808C234:3 0808C234:0 0808C234:2 0808CBE2:2 080196F8:0 "
        "080198AC:2 080196F8:0 080198AC:2 080196F8:65535 080ACD10:1",
        "forces=2>1 realm.flags=1>100001",
        "14:AA8908FE 13:07E8D501 12:D842517F 16:D7818060 9:B326AF4E 9:10ED6273 12:CA2E4E3A 8:7AE5CC9E 16:05AA4483 18:E2CAD0DF 13:D0A78F57 13:D0A78F57",
        "city=6964CF47 a=C0C76260 b=3835EAC2 force=B4C4AF99 realm=2A6C3209 rest=8986D312",
    ),
    "an officer dies on the road, three months of wandering computers": Run(
        "t:1085:368C8013:D97C93E6 o:2756:EB12583E:F0C81148 m:2756:EB12583E:F0C81148 t:5083:849ABD50:B582C2E4 o:5879:E42B6E8E:5396F711 m:5879:E42B6E8E:5396F711 "
        "t:6966:8C900AF6:C494E382 o:7339:DA3B483C:5E6FE19F m:7339:DA3B483C:5E6FE19F",
        "080196F8:65535 080ACD10:1 080B00D8:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force1.ruler=5 force1.at=21>23 force1.men=20 force2.ruler=7 force2.at=4>0 force2.men=0 force5.ruler=153 force5.at=23>36 force5.men=20>13 force8.ruler=92 force8.at=28>35 "
        "force8.men=20 force12.ruler=54 force12.at=1>4 force12.men=5>12 force13.ruler=45 force13.at=255 force13.men=0 forces=18",
        "16:E251BCEE 18:862BA71A 17:B3713C93 18:3CB55D41 28:840BD0A1 11:66EAF69B 16:7D5609F1",
        "city=E6FC2E27 a=50ADB6CB b=C52D427A force=B7E90692 realm=20A193E6 rest=4AB7B580",
    ),
    "a weak ruler dies on the road and has an heir, computers": Run(
        "t:1073:79D63596:E613CA8C o:1933:11D549CE:7C2ECDD1 m:1933:11D549CE:7C2ECDD1 t:6221:16C261D9:E8A552D4 o:7458:15B71471:1F07AAC5 m:7458:15B71471:1F07AAC5 "
        "t:8515:EEC2D748:1C0FA74D o:10834:0C112A32:FBD85222 m:10834:0C112A32:FBD85222",
        "080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force0.ruler=154 force0.at=31>35 force4.ruler=13 force4.at=34>33 force11.ruler=147>149 force11.at=40 force17.ruler=119 force17.at=17>16 off154.status=30 off13.status=70 "
        "off147.status=40>47 off119.status=50 forces=18",
        "18:862BA71A 11:66EAF69B 21:491B1BCC 20:F3463FD2 16:F14FB49E 18:769F91D4 19:796AA4D8 14:6CE5246C 14:B4506F07 8:E9E330E9 16:B13A8019",
        "city=28D1E8B6 a=B4C21BA0 b=19A25E51 force=E2B1AA62 realm=50706D22 rest=C8C20194",
    ),
    "a weak ruler dies alone on the road, computers": Run(
        "t:1969:052CE823:2AC261E7 o:5056:1196A491:5B25A08E m:5056:1196A491:5B25A08E t:6996:62754517:E5F3EF96 o:8685:8F95A897:230D6481 m:8685:8F95A897:230D6481 "
        "t:16436:A26403D5:A800C764 o:19584:093C0784:7AAFEBC4 m:19584:093C0784:7AAFEBC4",
        "080B00D8:1 080196F8:65535 080ACD10:1 080B00D8:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "force0.ruler=154 force0.at=31 force4.ruler=13>65535 force4.at=34>255 force11.ruler=147>43 force11.at=40>24 force17.ruler=119>129 force17.at=17>31 off154.status=30 "
        "off13.status=70>66 off147.status=40>66 off119.status=50>26 forces=18>16",
        "19:CCDE0EC1 32:FA31C392 18:862BA71A 16:DB03EF0D 16:3D1BDA55 16:EC1DB87C 16:FCB33C35 16:DD321160 18:3CB55D41 23:68694416 17:E57C3CDB 18:E9AE9A7C 18:31C9A4E5 18:E8FD8E9A "
        "18:CD169CAC 18:69DF1FBC 19:E5D78627 18:769F91D4 19:39B69CE8 18:03EF3B6A 19:5513D01B 16:3CC2EB59 20:8299E50B 16:60EAE630 16:C6E1915B 19:EFBB18DD 19:993DD6DE 16:E251BCEE "
        "13:F309ABC6 13:2B143E5E 8:E77ECE1C 10:430E1C01 16:6FB93002",
        "city=313A46CF a=3B11C4A0 b=391DC64C force=70589BE5 realm=E177944B rest=6BFA794A",
    ),
    "the guards jail a man from the road who has given a promise": Run(
        "t:1117:1E566A7C:C30FD6EF o:3728:E9B6A410:43697E52 m:3728:E9B6A410:43697E52",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city26.captive=65535>127 city26.first=255>19 city26.free=65535>136 force1.at=26>25 force1.first=255 off202.next=3 off202.items=2228224 off98.items=4194432 "
        "man28.word=101>110 man127.word=104>103 off28.items=268435968 off127.items=33555456 off83.items=4096",
        "30:E70B0197 18:2ABFB5C1 16:50F89BB4 16:E194AC2E 16:B9418CAA 17:1543A747",
        "city=BCA2527F a=E6607FCF b=C57E0389 force=6689877D realm=4EA0A2E0 rest=7F5F4C4C",
    ),
    "the guards of a computer catch a man with a treasure": Run(
        "t:1055:646B7336:7129DF06 o:2355:C7CB4F85:54B11218 m:2355:C7CB4F85:54B11218",
        "080196F8:65535 080ACD10:1",
        "city26.captive=65535>83 city26.first=255>19 city26.free=65535 force1.at=26>25 force1.first=255 off202.next=3 off202.items=2228224 off98.items=12583040 man28.word=5>4 "
        "man127.word=0 off28.items=269484544 off127.items=0 off83.items=8",
        "18:2ABFB5C1 17:1543A747",
        "city=07510CCD a=E040AE90 b=FF48FBCD force=016F7EAD realm=2B169A13 rest=08141333",
    ),
    "a wanderer settles with men better drilled than ordered": Run(
        "t:1108:B2816359:EDAF7A24 o:3112:2E69921E:7047F9BB m:3112:2E69921E:7047F9BB",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "force9.at=24>255 force9.men=300>0 city24.owner=255>9 city24.men=0>300 city24.drill=0>90 city24.spirit=0>20 off200.status=60>160",
        "23:C6AF8CEB 17:1543A747 16:33C89DB3 18:2ABFB5C1 13:520D63B9",
        "city=02B64B5A a=DA406FF3 b=E6BBD158 force=73C4FEB3 realm=2F401690 rest=ACF9FA76",
    ),
    "loyal kin of a ruler are captured, computers": Run(
        "t:1053:71EB7BE8:91A62DD5 o:3232:452E45BA:5F41B2BD m:3232:452E45BA:5F41B2BD",
        "080196F8:65535 080ACD10:1",
        "city30.owner=2>1 city30.captive=65535>45 city30.first=255 city28.captive=65535 city28.first=29 off103.lord=2 off103.status=44>4847 off103.loyalty=61 off107.lord=2>1 "
        "off107.status=74>4074 off107.loyalty=56>91 off108.lord=2 off108.status=44>4244 off108.loyalty=82 off110.lord=2 off110.status=44>4847 off110.loyalty=79",
        "14:C4956C3D 20:269C5272 13:07E8D501 8:87A47A88",
        "city=5B18494D a=922196FC b=4AA95B21 force=5BEB11AB realm=2DF56855 rest=3F16B95C",
    ),
    "a mole is captured with the city he serves, computers": Run(
        "t:1053:EBF76403:F36423C7 o:4621:C772B0CE:9CAE4237 m:4621:C772B0CE:9CAE4237",
        "080196F8:65535 080ACD10:1",
        "city30.owner=9>1 city30.captive=65535>58 city30.first=255 city28.captive=65535 city28.first=29 man77.word=8>41D man77.home=0 off77.lord=9 man99.word=0 man99.home=255 "
        "off99.lord=0",
        "14:C4956C3D 20:269C5272 13:2F8F57A6 8:87A47A88 18:66C1D30F 16:11B73232 16:E251BCEE",
        "city=5634D268 a=E7FB352E b=650EE532 force=352DCCA4 realm=AB90180C rest=BA1E4926",
    ),
    "the ruler of a new force with the stores of a dead wanderer is let go": Run(
        "t:1110:BE890F12:448227F0 o:3693:D3327161:540B2E9F m:3693:D3327161:540B2E9F",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "city30.owner=9>1 city30.captive=65535 city30.first=255 city28.captive=65535 city28.first=29 force9.ruler=75 force9.at=255>28 force9.gold=900>0 force9.food=8000>0 "
        "force9.men=300>0",
        "30:E70B0197 14:C4956C3D 20:269C5272 13:C5167AF5 8:87A47A88 18:D043DD33",
        "city=E59312BA a=B6204B28 b=7F0E9D66 force=D3A4A3B2 realm=29ED2024 rest=47932106",
    ),
    "a captured emperor serves the player": Run(
        "t:1117:9CB5BFE3:C1A46419 o:12316:D352CA7D:66493000 m:12316:D352CA7D:66493000 t:13754:EA2A9AF0:6480BD19 o:18027:BCF4C0EE:63558D49 m:18027:BCF4C0EE:63558D49",
        "080B00D8:0 0809CB5E:0 080196F8:9 08019142:28 080196F8:0 080198AC:2 08093CC4:30 080B8874:0 080B8640:4 080B8874:3 080B8640:2 080B8874:6 080B8640:3 080B8874:15 080B8C98:0 "
        "080B7326:300 080B8C98:3 080B7326:300 080B8C98:6 080B7326:300 080B8C98:2 080B8DE8:1 080B837C:2 080940CC:2000 08094164:9000 0801F278:1 08097CE0:0 080478D0:187 080478D0:167 "
        "080478D0:164 0804C264:187 0804BE5C:187 08032F54:6 0804B586:187 0804B4BC:1 0804C8F2:0*5 0808C234:0*2 0808C234:1 0808CBE2:0 080196F8:0 080198AC:2 08093CC4:35 0809366A:1 "
        "08093872:1 08093B54:6 08093BE2:1 080196F8:0 080198AC:2 08093CC4:26 080B8874:0 080B8640:2 080B8874:3 080B8640:0 080B8874:6 080B8640:5 080B8874:15 080B8C98:0 080B7326:100 "
        "080B8C98:3 080B8C98:6 080B8C98:2*4 080B8C98:65535 080B8D22:1 080196F8:65535 080ACD10:1 0809CB5E:1 0809CB5E:4*2 0809CB5E:0 080196F8:65535 080ACD10:1",
        "force9.ruler=200>65535 off200.lord=9>1 off200.status=160>64 off200.items=0 city30.owner=9>1 forces=7>6 realm.flags=1",
        "23:C6AF8CEB 16:CDE977C5 18:1C3AB139 14:C4956C3D 13:2F8F57A6 16:3E204587 12:40CEB062 8:87A47A88 14:AFEAE6B4 13:0B47396E 13:CF586859 19:3187B8FF 19:744C665B 19:2988A885 "
        "19:DAB3F6A6 16:3CC2EB59 18:5AA7100C 18:A3201DBC 16:1D34E1DA 20:81C5C036 17:A6C6892E 18:4108F950",
        "city=4D635D04 a=786B52FD b=9D1BEF9E force=838E49C6 realm=C7D6C407 rest=9AF259AA",
    ),
    "the heir of a beheaded ruler is besieged by the player": Run(
        "t:1052:EC53AA32:B3635B44 o:35453:B6872481:0FF5B47D m:35453:B6872481:1CD2DAED t:36501:9FA85024:979BC808 o:48584:00AE3484:BAD0CBC6 m:55805:C74E6A11:EF8943E3",
        "080196F8:9 08019142:23 080C20BC:0 080C585E:7 080C2BEA:0 080C585E:65535 080196F8:0 080198AC:2 08093CC4:24 080B8874:9 080B8640:0 080B8874:3 080B8640:4 080B8874:15 "
        "080B8C98:6 080B8C98:10 080B8C98:3 080B7326:150 080B8C98:3 080B7326:0 080B8C98:1 080B8C98:6 080B8C98:9 080B7326:150 080B8C98:12 080B8C98:3 080B7326:95 080B8C98:8 "
        "080B8DE8:1 080940CC:0 08094164:1 0801F278:1 080965B4:2 08097CE0:1 08097D20:22 080B8874:6 080B8640:2 080B8874:0 080B8640:0 080B8874:2 080B8874:0 080B8874:6 080B8874:9 "
        "080B8874:3 080B8640:65535 080B8874:3 080B8640:3 080B8874:0 080B8640:65535 080B8874:0 080B8640:3 080B8640:2 080B8874:65535 080B8902:1 08097DFE:1 080478D0:194 080478D0:216 "
        "0804807C:194 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080196F8:0 080198AC:2 08093CC4:24 08093D78:1 080B8874:6 "
        "080B8640:2 080B8874:6 080B8874:10 080B8874:2 080B8874:65535 080B8902:0 080B8874:9 080B8874:14 080B8874:12*2 080B8874:0 080B8640:4 080B8874:15 080B8C98:14 080B8C98:13 "
        "080B8C98:3 080B8C98:7 080B8C98:8 080B8C98:3 080B8C98:5 080B8C98:2 080B8C98:14 080B8C98:11 080B8C98:12 080B8C98:9 080B8C98:14*2 080B8C98:0 080B7326:0 080B8C98:8 080B8C98:2 "
        "080B8C98:14 080B8C98:8 080B8C98:12 080B8C98:0 080B7326:0 080B8C98:1 080B8C98:12 080B8C98:11 080B8C98:12 080B8C98:9 080B8C98:0 080B7326:224 080B8C98:3 080B8C98:6 "
        "080B8C98:7 080B8C98:13 080B8C98:2 080B8DE8:1 080940CC:3000 08094164:19999 0801F278:1 080196F8:0 080198AC:2 08093CC4:24 08093D78:1 080B8874:6 080B8874:3 080B8640:0 "
        "080B8874:12 080B8874:6 080B8874:9 080B8874:15 080B8C98:9 080B8C98:1 080B8C98:4 080B8C98:65535 080B8D22:1 080196F8:65535 080ACD10:1 0809893E:1 080B8874:10 080B8874:14*2 "
        "080B8874:9 080B8640:1 080B8874:9 080B8874:14 080B8874:3 080B8640:4 080B8874:15 080B8C98:1 080B8C98:65535 080B8C98:9 080B8C98:12 080B8C98:8 080B8DE8:1 0801AD14:500 "
        "0801AD14:3000 08098822:1 080985BA:23 080B8874:9 080B8874:12 080B8874:0 080B8640:4 080B8874:6 080B8640:1 080B8874:15 080B8C98:2 080B8DE8:1 080986FC:1 080478D0:46 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804D080:1 08057D02:0*2 080196F8:65535 080ACD10:1 080478D0:195 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 08057D02:1*2",
        "force9.ruler=200>196 force9.first=30>24 off200.status=160>4867 city30.owner=9>1 city24.owner=9 forces=7",
        "16:8EA0CA7C 16:768CE94F 32:825C17D4 14:0C26CAFB 12:4BEBF264 18:6052EA84 32:15BDE1ED 19:8BFCE8F4 16:AE280B34 14:C4956C3D 20:269C5272 13:2F8F57A6 8:87A47A88 18:B6AAF06E "
        "19:5A3CD446 18:2E02F254 16:F27B4EE4 14:D2EEF3FC 20:30E7CDB3 21:AA49B4DA 22:2DA4050E 19:7D253C8B 12:30B1A7AA 14:5F6C7E51 14:6BD05198 9:9F55B58B 14:A87CC9B0 9:B0A8DD08 "
        "9:30A73171 9:F660D430 9:298369AF 9:C05A0F43 9:0E68575E 9:AA5D3885 10:1E09FCC0 10:65394024 9:DAD8DEA4 18:B46458F5 14:77F9D176 9:CBF1545C 9:E7F5BDA0 9:D5D64EF5 13:BBBE73AA "
        "9:DAD8DEA4 10:6810460C",
        "city=63AA9BFF a=434B4155 b=32F53692 force=13E5A8D1 realm=A8D9FA36 rest=B2095294",
    ),
    "a helper's last city falls while his men are besieged, players": Run(
        "t:1045:1008FA1F:23F09422 o:35684:07E1934D:B66140F3 m:35684:07E1934D:496AA4ED t:36733:AC541D17:079A2116 o:37516:2AA940E4:AF72BE32 m:45267:B39ADFB5:0A10AF65",
        "080196F8:0 080198AC:2 08093CC4:27 080B8874:13 080B8874:6 080B8640:4 080B8874:3 080B8640:3 080B8874:12 080B8640:3 080B8640:65535 080B8874:9 080B8640:0 080B8874:3 "
        "080B8874:0 080B8640:3 080B8874:12 080B8640:65535 080B8874:2 080B8874:12 080B8640:65535 080B8874:3 080B8640:2 080B8874:6 080B8874:12 080B8640:65535 080B8874:9 080B8874:5*2 "
        "080B8874:1 080B8640:2 080B8640:0 080B8874:4 080B8640:1 080B8874:12 080B8640:4 080B8874:12 080B8874:6 080B8640:3 080B8640:2 080B8640:4 080B8874:3 080B8640:1 080B8640:0 "
        "080B8874:3 080B8640:3*2 080B8640:5 080B8874:0 080B8874:6 080B8874:4 080B8874:12 080B8640:3 080B8874:10 080B8874:6 080B8640:2 080B8874:15 080B8C98:5 080B8C98:6 "
        "080B7326:300 080B8C98:5 080B8C98:6 080B7326:184 080B8C98:2 080B8C98:12 080B7326:0 080B8C98:5 080B8C98:2*2 080B8C98:9 080B8C98:11 080B8C98:12 080B7326:1 080B8C98:8 "
        "080B8C98:7 080B8C98:2 080B8C98:6 080B7326:300 080B8C98:4 080B8C98:5 080B8C98:12 080B7326:236 080B8C98:9 080B8C98:5 080B8C98:6 080B7326:0 080B8C98:8 080B8C98:0 080B8C98:12 "
        "080B7326:300 080B8C98:14 080B8C98:3 080B7326:1 080B8C98:0 080B8C98:2 080B8C98:14 080B8C98:6 080B7326:1 080B8C98:10 080B8C98:65535 080B8D22:1 080196F8:0 080198AC:2 "
        "08093CC4:27 080B8874:0 080B8640:0 080B8874:3 080B8640:5 080B8874:12 080B8640:3 080B8874:3*2 080B8640:5 080B8874:8 080B8874:15 080B8C98:12 080B7326:150 080B8C98:0 "
        "080B7326:0 080B8C98:6 080B8C98:4*2 080B8C98:12 080B7326:4 080B8C98:3 080B7326:150 080B8C98:7 080B8C98:0 080B7326:0 080B8C98:3 080B7326:1 080B8C98:9 080B8C98:7 080B8C98:9 "
        "080B8C98:3 080B7326:16 080B8C98:10 080B8C98:0 080B7326:1 080B8C98:6 080B8C98:12 080B7326:300 080B8C98:1 080B8C98:2 080B8DE8:1 080940CC:1500 08094164:2 0801F278:1 "
        "080965B4:47 08098050:1 080B8874:14 080B8874:0 080B8640:2 080B8874:15 080B8C98:14 080B8DE8:1 08098128:1 080478D0:1 080478D0:0 080478D0:40 0804807C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080196F8:0 080198AC:2 "
        "08093CC4:27 08093D78:1 080B8874:0 080B8640:2 080B8874:15 080B8C98:3 080B8C98:12 080B8C98:11 080B8C98:0 080B7326:300 080B8C98:6 080B8C98:14 080B8DE8:1 080940CC:750 "
        "08094164:1 0801F278:1 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 0809893E:1 080B8874:10 080B8874:7 080B8874:65535 080B8874:6 080B8640:1 080B8874:15 080B8C98:9 "
        "080B8C98:1 080B8C98:12 080B8C98:0 080B8C98:5 080B8DE8:1 0801AD14:0 0801AD14:2335 080478D0:198 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080B8874:15 080B8C98:2 "
        "080B8DE8:1 080478D0:105 0804C264:65535 0804AF7C:1 080196F8:65535 080ACD10:1 080478D0:20 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 08057D02:0 08057D02:1*2",
        "force9.ruler=200>65535 force9.at=255 off200.status=160>4867 off200.lord=9 city30.owner=9>1 city27.owner=7 city30.captive=65535>145 city27.captive=65535 forces=8>7 "
        "realm.flags=1",
        "31:F51E6031 14:0E8D442B 16:F1AD1295 24:F5ED197E 19:FB431FB7 12:8A31855A 18:6052EA84 14:240A1655 18:6052EA84 32:825C17D4 19:89576624 18:63771DE9 16:2D328E97 14:C4956C3D "
        "20:A058F67D 22:6E33100C 12:4BEBF264 9:128629C4 14:A87CC9B0 20:D6066F57 9:805136A1 13:F5C6574B 9:9178BC59 18:B6AAF06E 18:C79137E7 16:768CE94F 16:E251BCEE 18:6052EA84 "
        "15:E561B2B6 18:6052EA84 15:E561B2B6 18:6052EA84 9:CBF1545C 9:94B12AEF 9:4840D0CF 9:4B019251 13:BBBE73AA 9:DAD8DEA4 10:6810460C",
        "city=F8BBF7F3 a=BEC5A4DA b=14A9BDA2 force=364845F3 realm=AD1859B3 rest=E1DA7740",
    ),
    "the worst raid leaves 500 units of people": Run(
        "t:1042:C866054C:9A062578 o:5522:D5BACA76:67FE86DC m:5522:D5BACA76:67FE86DC",
        "080196F8:65535 080ACD10:1",
        "city30.people=560>500 city30.men=0 city30.dev=60>48 city30.flood=60>48 city30.trade=60>48 city30.tech=60>47 city30.love=60>47 city30.food=9000>7110 city30.gold=0 "
        "city30.owner=9",
        "17:1543A747 16:444AF34D 16:768CE94F 18:2ABFB5C1 16:45ED859B 16:F6FED1C5 16:45818B59 23:E86B0B2E 21:7E5EA298",
        "city=FDD2C2EC a=4AB77960 b=98DFBD51 force=5170D9D7 realm=0C6B1E74 rest=C953A288",
    ),
    "a tribe that resents the owner a little": Run(
        "t:1043:8902F536:1E558CFF o:5132:CE746286:0C7A0F85 m:5132:CE746286:0C7A0F85",
        "080196F8:65535 080ACD10:1",
        "city30.people=5000>4906 city30.men=0 city30.dev=60>48 city30.flood=60>47 city30.trade=60>48 city30.tech=60>48 city30.love=60>48 city30.food=9000>7110 city30.gold=0 "
        "city30.owner=9",
        "16:444AF34D 17:1543A747 18:2ABFB5C1 18:C3E89778 16:F6FED1C5 16:45818B59 23:E86B0B2E 21:7E5EA298",
        "city=66F3260F a=2CEDCE44 b=81B4D54A force=AFAA5507 realm=02026F0E rest=9613C786",
    ),
    "a city with fifty units of soldiers resists a tribe": Run(
        "t:1045:30A60AAC:E1E9E65F o:3773:C70B9BEF:B94FC29B m:3773:C70B9BEF:B94FC29B",
        "080196F8:65535 080ACD10:1",
        "city30.people=5000 city30.men=50>44 city30.dev=60 city30.flood=60 city30.trade=60 city30.tech=60 city30.love=60 city30.food=9000 city30.gold=0 city30.owner=9",
        "17:1543A747 18:5AA7100C 16:F6FED1C5 10:1AFAE63F 18:CE9C1AFD",
        "city=74CF2EBD a=EE98E72E b=D519D320 force=82020741 realm=244A56E9 rest=0A9590CB",
    ),
    "a month of drill, just above the limit": Run(
        "t:1046:ACEDE51D:DF3EB70E o:2513:A1A265AB:F3297B0C m:2513:A1A265AB:F3297B0C",
        "080196F8:65535 080ACD10:1",
        "city41.men=7 city41.drill=40>55 city41.spirit=20>28 man46.months=11>0 man152.months=0 man163.months=11>0 man172.months=11>0",
        "19:467ADBB3 17:1543A747 16:E251BCEE",
        "city=30FEBF84 a=1E4C0A1E b=5762534D force=3A180013 realm=6B9E253B rest=A4ABD69C",
    ),
    "the guards catch a man with a loyalty between 80 and 89": Run(
        "t:1050:650468EF:C424F864 o:3701:4F468893:E062B216 m:3701:4F468893:E062B216",
        "080196F8:65535 080ACD10:1",
        "city26.captive=65535 city26.first=255>19 city26.free=65535 force1.at=26>25 force1.first=255 off202.next=3 off202.items=2228224 off98.items=12583040 man28.word=104>113 "
        "man127.word=0 off28.items=1536 off127.items=0 off83.items=268435456",
        "18:2ABFB5C1 16:8EA0CA7C 16:50F89BB4 16:45ED859B 17:1543A747",
        "city=AC3543DA a=AEDD6FEF b=0200430B force=AD4376CD realm=4F10E71E rest=235EAD86",
    ),
    "a man of a tribe is caught in the raid and goes home, player": Run(
        "t:1006:43784B56:782B9170 o:4871:E68B8B1F:365040CB m:4871:E68B8B1F:365040CB",
        "0809CB5E:0 080196F8:65535 080ACD10:1 08005A7A:1 0808C234:1",
        "city35.men=400>350 city35.captive=65535 man151.home=255 man152.home=255 man153.home=255 man157.home=255 man158.home=255 off151.status=F4>40F4 off152.status=E4>40E4 "
        "off153.status=B4>40B4 off157.status=C4>40C4 off158.status=C4>40C4",
        "19:34F676F1 18:82392524 18:6582E5E2 13:CF586859 11:2B7017DF",
        "city=C971AAE5 a=2052756D b=FF3F0807 force=D7A7B09F realm=9CD620CA rest=0A5012AB",
    ),
    "scene, a computer Liu Bei lets Xu Shu go": Run(
        "t:9764:78433C88:D3A1AB49 o:11938:034CAF97:016DF31A m:11938:034CAF97:016DF31A",
        "080B00D8:1*2 080196F8:65535 080ACD10:1",
        "off85.lord=1>0 off85.city=22>18 off85.status=62>64 off85.loyalty=65>15 city22.adviser=85>74 realm.progress=0>1",
        "29:5544E624 19:4B1D9778 26:3EE4679C 22:0F01CAAB 24:9927E858 21:BDB0D3C4 13:8AA9B92B 8:557CF254 8:16373D38 22:A648368D 20:28C1EE5D 21:6AFA70B9 17:3D27F7C6 17:7D88C509 "
        "13:6F4745FC 16:83629185 16:444AF34D 16:46B8A2D7 18:5AA7100C",
        "city=13647443 a=AFB1F378 b=5B4F1FD2 force=C5742E32 realm=D7CC29CA rest=CE5E2409",
    ),
    "scene, Cao Cao and Liu Bei let Xu Shu go": Run(
        "t:19231:D1A3F5B4:147A094B o:21296:49C40B7D:7F92F42F m:21296:49C40B7D:7F92F42F",
        "080B00D8:1*3 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1",
        "off85.lord=1>0 off85.city=22>18 off85.status=62>64 off85.loyalty=65>15 city22.adviser=85>65535 realm.progress=0>1",
        "18:D06997C2 31:67C8622B 29:5544E624 19:4B1D9778 26:3EE4679C 22:0F01CAAB 24:9927E858 21:BDB0D3C4 13:8AA9B92B 8:557CF254 19:597FBB4E 13:B6174697 22:E83428CB 15:FD77A351 "
        "22:C4320CF5 22:13060CEF 29:23D9A421 11:6079E0A4 12:091590AE 21:C7335568 21:4BA441D5 18:771A1D30 15:77EE141E 27:1CE23209 11:6079E0A4 8:16373D38 22:A648368D 20:28C1EE5D "
        "21:6AFA70B9 17:3D27F7C6 17:7D88C509 13:6F4745FC 18:5AA7100C 16:E194AC2E 16:CC51F8AB 16:CDE977C5",
        "city=B1DB616A a=83DA1AD9 b=D809F1C4 force=18487D55 realm=6B3FC46D rest=7383EF5C",
    ),
    "scene, Cao Cao does not want the plan": Run(
        "t:6824:5EC088B3:312825A9 o:9463:82F39A57:BD581429 m:9463:82F39A57:BD581429",
        "080B00D8:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:1",
        "off85.lord=1 off85.city=22 off85.status=62>4062 off85.loyalty=65 city22.adviser=85 realm.progress=0",
        "29:5544E624 19:4B1D9778 26:3EE4679C 22:0F01CAAB 24:9927E858 21:BDB0D3C4 21:D5FFF10F 17:FCD900C4 15:7487CB41 8:557CF254 18:5AA7100C 16:CC51F8AB 16:444AF34D 16:E194AC2E "
        "16:46B8A2D7",
        "city=427CE5F9 a=B77D7DEE b=104E30A3 force=B081BCC8 realm=E3492D9B rest=A90F4D0D",
    ),
    "scene, Cao Cao leads the league": Run(
        "t:12358:73CF105C:7249626B o:17125:86544C03:33585A00 m:17125:86544C03:33585A00",
        "080B00D8:1*3 080196F8:65535 080ACD10:1",
        "force2.ruler=7 force3.ruler=122 force6.ruler=87 forces=18",
        "30:8F882061 18:5F8F6D9B 7:4D6E0EC5 19:A8249236 17:67644D01 13:0BE50924 21:45C4E942 28:9E202CE0 28:3FA177AA 31:0BF5F4F8 21:02623487 21:C4E71BE6 27:80E98326 29:8B106594 "
        "20:1D433158 16:6FB93002 16:9A210577 13:B9D7A061 19:01D9AB77 13:68C6E852 9:983E2699 10:B19E367A 17:4E3850C0 18:862BA71A",
        "city=A81E60EB a=0AA93079 b=6C27CADC force=EE043392 realm=F11184A2 rest=8362B650",
    ),
    "scene, Dong Zhuo gives the girl to Lu Bu, she refuses": Run(
        "t:16197:7234B1B3:9DE98F15 o:19517:E082EC50:A73B4F70 m:19517:E082EC50:A73B4F70",
        "080B00D8:1 080196F8:65535 080ACD10:1",
        "force3.ruler=122 off122.status=140 off144.status=22 off160.lord=3 off160.status=71 off10.status=54 off145.city=12 city15.owner=14 realm.progress=2",
        "5:2E8181C2 14:63DCC219 4:6586B537 33:7CCE67BE 25:E8A6AD6A 15:8B9CE211 19:094B4BC0 2:64E0CAF2 11:F02C5EB9 5:9BF8D32E 22:80B7B144 2:64E0CAF2 14:C6DCD7F9 18:0F7CCACC "
        "2:64E0CAF2 30:E9D6A570 12:4D309F68 20:4790A86C 32:5AC5E710 11:48743A67 25:34D08B0F 24:542BEE43 20:E3AEB446 18:FF6FA7F1 20:61AAB7EF 16:DB03EF0D 16:9A210577 16:7D5609F1 "
        "14:6CE5246C 14:B4506F07 8:E9E330E9",
        "city=4771F53F a=0D905285 b=B3474B7C force=EAB08EF2 realm=57AEA819 rest=86A802C5",
    ),
    "scene, Dong Zhuo keeps the girl": Run(
        "t:13900:6CC67C75:52C8B0A4 o:17056:3B21DCE1:3F848D50 m:17056:3B21DCE1:3F848D50",
        "080B00D8:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:1",
        "force3.ruler=122 off122.status=140 off144.status=22 off160.lord=3 off160.status=71 off10.status=54 off145.city=12 city15.owner=14 realm.progress=2",
        "5:2E8181C2 14:63DCC219 4:6586B537 33:7CCE67BE 25:E8A6AD6A 15:8B9CE211 19:094B4BC0 2:64E0CAF2 11:F02C5EB9 5:9BF8D32E 22:80B7B144 2:64E0CAF2 14:C6DCD7F9 18:0F7CCACC "
        "2:64E0CAF2 30:E9D6A570 31:3872394D 33:730E1AB3 22:8B49C1BF 33:95D588BC 20:61AAB7EF 16:9A210577 16:7D5609F1 16:E251BCEE 16:B13A8019 17:B3713C93 16:3D1BDA55",
        "city=CC16FB41 a=E6F76FF4 b=345C2E2B force=A935C995 realm=890FD20F rest=E285CA3D",
    ),
    "scene, Liu Bei keeps Xu Shu": Run(
        "t:6821:99DC0275:3A2295DD o:20394:F55DEEA0:513FCDF9 m:20394:F55DEEA0:513FCDF9",
        "080B00D8:0 0809893E:1 080B8874:7 080B8874:3 080B8640:1 080B8874:15 080B8C98:8 080B8DE8:1 0801AD14:2800 0801AD14:6100 080478D0:87 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:0 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804D080:0 080B8874:7 080B8874:10 080B8874:4 080B8874:15 080B8C98:2 080B8DE8:1 080478D0:160 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080AF800:1 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "off85.lord=1 off85.city=22 off85.status=62>262 off85.loyalty=65>60 city22.adviser=85>65535 realm.progress=0",
        "19:597FBB4E 13:B6174697 22:E83428CB 15:FD77A351 19:653DB4AF 21:929E7534 23:A4CFDAF4 7:B6EBCD9F 20:68E52470 13:6F4745FC 14:A0D789FB 19:8AE7D539 22:D7D582B3 12:65D63E16 "
        "9:9EECE9CC 14:3CA7E3F6 20:1AFDA8A5 14:FF0B7BDE 9:12D00C0D 13:7A1DEC99 9:03F986F5 19:7D7B9B4E 18:4108F950 18:AE9CB3FA 21:6AE279B4 18:5AA7100C",
        "city=73D7C18B a=FC55C7E4 b=E80DF62C force=939DBE4A realm=D40C98D4 rest=BA2032BB",
    ),
    "scene, Liu Bei keeps Xu Shu and Cao Cao hears of it": Run(
        "t:13085:96237101:E719A082 o:18629:393EC2AD:E7188EEE m:18629:393EC2AD:E7188EEE",
        "080B00D8:1 080B00D8:0 080B00D8:1 080B00D8:0 080196F8:65535 080ACD10:1 080196F8:65535 080ACD10:1 0809CB5E:2 080A027E:6 080A027E:4 080A027E:6 080A027E:7 080A027E:2 "
        "0801ACC6:50 080A04FA:1",
        "off85.lord=1 off85.city=22 off85.status=62 off85.loyalty=65>60 city22.adviser=85 realm.progress=0",
        "18:D06997C2 29:5544E624 19:4B1D9778 26:3EE4679C 22:0F01CAAB 24:9927E858 21:BDB0D3C4 13:8AA9B92B 8:557CF254 19:597FBB4E 13:B6174697 22:E83428CB 15:FD77A351 19:653DB4AF "
        "21:929E7534 23:A4CFDAF4 7:B6EBCD9F 20:68E52470 13:6F4745FC 11:2863B4F2 12:E6E57FFF 16:46B8A2D7 16:E194AC2E 16:76F36CA5 18:5AA7100C 17:F4D9BEFB 17:F4D9BEFB 17:F4D9BEFB "
        "17:F4D9BEFB",
        "city=F17803B3 a=06465BF1 b=717BCE3A force=3D66791B realm=89BEECBC rest=E1FC2C84",
    ),
    "scene, Liu Bei lets Xu Shu go to a computer": Run(
        "t:10573:F34186AB:BBF5519B o:28291:B124F174:CA37B7C4 m:28291:B124F174:CA37B7C4",
        "080B00D8:1*2 0809893E:1 080B8874:9 080B8640:0 080B8874:9 080B8874:1 080B8874:9 080B8640:5 080B8874:14 080B8874:9 080B8874:6 080B8640:4 080B8874:6 080B8874:9 "
        "080B8640:65535 080B8874:14*2 080B8874:3 080B8640:4 080B8874:65535 080B8874:15 080B8C98:5 080B8DE8:1 0801AD14:0 0801AD14:1 080478D0:83 0804C264:65535 0804AF7C:0 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804D080:1 080196F8:65535 080ACD10:1",
        "off85.lord=1>0 off85.city=22>10 off85.status=62>4064 off85.loyalty=65>15 city22.adviser=85>65535 realm.progress=0>1",
        "18:D06997C2 23:F406C585 19:597FBB4E 13:B6174697 22:E83428CB 15:FD77A351 22:C4320CF5 22:13060CEF 29:23D9A421 11:6079E0A4 12:091590AE 21:C7335568 21:4BA441D5 18:771A1D30 "
        "15:77EE141E 27:1CE23209 11:6079E0A4 18:C3E89778 16:43553D3A 18:CCB891E2 19:0AC15C87 14:A0D789FB 19:8AE7D539 22:D7D582B3 12:65D63E16 9:23324064 9:F8F8331A 9:1A347F65 "
        "9:0F925B2F 9:12A2B49C 9:94B12AEF 9:797B14F8 9:C90B937B 9:2F069356 9:5F637E1A 9:8072E0EA 9:E31BCDF0 9:E34DE839 9:C9EDD21C 9:BE2A5999 9:43E4CF48 9:0E46D2BE 9:255E92B8 "
        "9:902E403C 9:F2C0F103 9:8697EFB7 9:336698DD 9:74C4D6DB 9:CCDB33EC 10:A3292CD6 9:03F986F5 16:CDE977C5",
        "city=C62D4C15 a=D543F64E b=F8056030 force=5EE644DA realm=DE7D4DDB rest=EF442415",
    ),
    "scene, Lu Bu and Wang Yun wait for another day": Run(
        "t:1061:B112F834:EDCBB3E0 o:3864:068142C9:494369B0 m:3864:068142C9:494369B0",
        "080196F8:65535 080ACD10:1",
        "force3.ruler=122 off122.status=140 off144.status=22 off160.lord=3 off160.status=71>471 off10.status=54>454 off145.city=12 city15.owner=14 realm.progress=2>0",
        "16:E251BCEE 18:862BA71A 17:B3713C93 16:9654CF1D 16:DB03EF0D",
        "city=4C43B6ED a=4919C5CA b=B6796571 force=3F65BE1A realm=33B124EE rest=DDC13F77",
    ),
    "scene, Lu Bu kills Dong Zhuo": Run(
        "t:15669:5348FD91:8B2A9F9A o:21212:79ECDA62:10AC85F2 m:21212:79ECDA62:10AC85F2",
        "080196F8:65535 080ACD10:1",
        "force3.ruler=122>160 off122.status=140>47 off144.status=22>27 off160.lord=3 off160.status=71>170 off10.status=54 off145.city=12 city15.owner=14 realm.progress=2>0",
        "20:4A81A862 12:4733E339 31:0667B2BD 21:DF23FA57 25:DD3195A6 31:FC76CD7D 3:5414D0E4 27:C7BD6E52 17:D56141B5 26:CCC1AAEB 21:0AF5FF9E 17:17B81738 14:CF8C4953 13:BD60F4A9 "
        "9:F7BF177D 26:8924EA2A 16:192169F7 3:5414D0E4 13:117D64B6 13:ACB6359E 14:7456C419 20:C1482003 19:272AD5B9 16:DB03EF0D 16:79D5A767 14:6CE5246C 14:B4506F07 8:E9E330E9 "
        "16:E251BCEE 18:862BA71A 16:3D1BDA55 18:44E1FCAE 16:22301E2B 16:9A210577",
        "city=0DF3E94E a=C4D00F62 b=90126957 force=B72B75F1 realm=8120B712 rest=D3E1B467",
    ),
    "scene, no first visit": Run(
        "t:14260:435BF7D5:ED64E568 o:37163:46E7F403:97D58FA9 m:37163:46E7F403:8E948D9D",
        "080B00D8:0*3 0809893E:0 080B8874:0*2 080B8874:10 080B8874:9 080B8640:3 080B8874:3 080B8640:1 080B8874:15 080B8C98:3 080B7326:1 080B8C98:6 080B8C98:65535 080B8C98:14 "
        "080B8DE8:0 080B8874:0*3 080B8874:12 080B8640:5 080B8874:0 080B8874:12 080B8874:10 080B8640:5 080B8874:12 080B8640:5 080B8640:4 080B8874:12 080B8874:13 080B8874:3 "
        "080B8874:2 080B8874:7 080B8874:9 080B8640:1 080B8874:6 080B8640:0 080B8874:15 080B8C98:0 080B7326:29 080B8C98:0 080B7326:72 080B8C98:3 080B8C98:11 080B8DE8:0 080B8874:15 "
        "080B8C98:11 080B8DE8:0 080B8874:3 080B8640:0*2 080B8640:1 080B8640:4 080B8874:6 080B8874:15 080B8C98:6 080B8C98:14 080B8DE8:0 080B8874:8 080B8874:15 080B8C98:14 "
        "080B8DE8:0 080B8874:15 080B8C98:6 080B8C98:4 080B8C98:3 080B7326:0 080B8C98:11 080B8DE8:0 080B8874:15 080B8C98:10 080B8C98:4 080B8C98:9 080B7326:162 080B8C98:2 080B8DE8:0 "
        "080B8874:15 080B8C98:9 080B7326:162 080B8C98:11 080B8DE8:0 080B8874:15 080B8C98:5 080B8DE8:0 080B8874:1 080B8640:1 080B8640:2 080B8874:15 080B8C98:2 080B8DE8:0 "
        "080B8874:15 080B8C98:2 080B8DE8:0 080B8874:5 080B8874:0 080B8874:4 080B8640:0 080B8874:10 080B8874:9 080B8874:6 080B8640:4 080B8640:1 080B8874:13 080B8874:9 080B8640:1 "
        "080B8640:65535 080B8874:3 080B8640:4 080B8874:11 080B8874:6 080B8874:9 080B8640:0*2 080B8640:2 080B8640:0 080B8640:3 080B8874:13 080B8874:7 080B8874:12 080B8640:3 "
        "080B8640:1 080B8874:65535 080B8874:11 080B8874:13 080B8640:2 080B8640:5 080B8874:12 080B8640:2 080B8640:3 080B8640:0 080B8640:1 080B8874:15 080B8C98:0 080B7326:211 "
        "080B8C98:9 080B7326:23 080B8C98:10 080B8C98:3 080B8C98:7 080B8C98:3*2 080B8C98:0 080B7326:105 080B8C98:11 080B8DE8:0 080B8874:15 080B8C98:3 080B7326:48 080B8C98:5 "
        "080B8DE8:0 080B8874:10 080B8640:5*2 080B8640:65535 080B8874:6 080B8640:2*3 080B8640:1 080B8640:5 080B8640:4 080B8640:1 080B8640:0 080B8640:5 080B8640:2 080B8640:3 "
        "080B8640:0 080B8640:1*2 080B8640:3 080B8640:5 080B8640:0 080B8640:65535 080B8874:15 080B8C98:14 080B8DE8:0 080B8874:15 080B8C98:8 080B8DE8:0 080B8874:15 080B8C98:12 "
        "080B7326:29 080B8C98:11 080B8DE8:0 080B8874:15 080B8C98:3 080B7326:38 080B8C98:3 080B7326:77 080B8C98:11 080B8DE8:0 080B8874:15 080B8C98:0 080B7326:52 080B8C98:11 "
        "080B8DE8:0 080B8874:15 080B8C98:9 080B7326:38 080B8C98:14 080B8DE8:0 080B8874:15 080B8C98:1 080B8C98:2 080B8DE8:0 080B8874:15 080B8C98:6 080B8C98:2 080B8DE8:0 080B8874:15 "
        "080B8C98:0 080B7326:0 080B8C98:0 080B7326:45 080B8C98:12 080B7326:74 080B8C98:8 080B8DE8:0 080B8874:65535 080B8874:0 080B8874:3 080B8640:4 080B8874:13 080B8874:9 "
        "080B8874:6 080B8640:3 080B8874:3 080B8640:5 080B8874:14 080B8874:6 080B8874:10 080B8874:9 080B8640:0 080B8640:1 080B8640:0 080B8640:5*2 080B8640:0 080B8640:65535 "
        "080B8874:2 080B8640:3 080B8874:12 080B8874:3 080B8640:2 080B8640:1 080B8874:12 080B8640:4 080B8874:15 080B8C98:13 080B8C98:7 080B8C98:2 080B8DE8:0 080B8874:4 080B8874:8 "
        "080B8874:2 080B8874:3 080B8874:15 080B8C98:6 080B8C98:3 080B8C98:9 080B8C98:0 080B7326:234 080B8C98:9 080B8C98:8 080B8DE8:0 080B8874:3 080B8640:3 080B8874:15 080B8C98:5 "
        "080B8DE8:0 080B8874:15 080B8C98:14 080B8DE8:0 080B8874:6 080B8640:0 080B8874:15 080B8C98:14 080B8DE8:0 080B8874:3 080B8874:15 080B8C98:2 080B8DE8:0 080B8874:15 080B8C98:9 "
        "080B8C98:2 080B8DE8:0 080B8874:15 080B8C98:7 080B8C98:4 080B8C98:7 080B8C98:2 080B8DE8:0 080B8874:8 080B8874:15 080B8C98:11 080B8DE8:0 080B8874:15 080B8C98:2 080B8DE8:1 "
        "080478D0:100 080478D0:85 080478D0:153 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "off83.lord=255 off83.city=23 off83.status=36 city22.adviser=74 city23.hidden=155 realm.progress=1>0",
        "18:D06997C2 20:5522476E 23:BF1F07FB 17:A343DAD0 17:AEC80833 19:392A67A7 12:B0C3B1DB 21:7D81B2DF 25:FEE09265 21:F59150F5 17:04DFAAE9 10:A9A077CE 29:C0C61C82 3:82C738CE "
        "3:DF9C4456 13:15FE4999 28:43B3D3AA 12:B3FADA27 19:F55635ED 22:0935611B 15:B6591837 8:557CF254 16:43553D3A 14:A0D789FB 19:8AE7D539 22:D7D582B3 13:A054EC74 9:23324064 "
        "14:FF0B7BDE 9:9EECE9CC 9:44FF25D7 9:4D78BF99 18:6052EA84 9:79AA5976 9:AF540249 16:E194AC2E 16:46B8A2D7 18:2ABFB5C1",
        "city=220313D9 a=56FCD87B b=80CA5061 force=365BAECB realm=7C6E2351 rest=AF8FA3D8",
    ),
    "scene, no second visit": Run(
        "t:4515:450452EE:36389F7C o:20503:3D1AA28F:D502475E m:20503:3D1AA28F:D502475E",
        "080B00D8:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 0809893E:1 080B8874:3 080B8640:3 080B8874:15 080B8C98:10 080B8C98:1 080B8C98:12 "
        "080B8C98:6 080B8C98:9 080B8C98:10 080B8C98:3 080B7326:130 080B8C98:12*2 080B8C98:2 080B8DE8:1 0801AD14:1 0801AD14:4599 080478D0:96 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804D080:0 080B8874:15 080B8C98:2 080B8DE8:1 "
        "080478D0:69 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 080AF800:3 0809CB5E:3*2 0809CB5E:0",
        "off83.lord=255 off83.city=23 off83.status=36 city22.adviser=74>140 city23.hidden=155 realm.progress=1>0",
        "17:13A3AA38 15:0728FCBF 18:58879C6E 21:219866D7 5:5EDF98D7 13:8EEB7742 16:E194AC2E 16:CDE977C5 14:A0D789FB 19:8AE7D539 22:D7D582B3 12:65D63E16 14:FF0B7BDE 14:560D6C02 "
        "9:CF76ADAF 14:3CA7E3F6 20:1AFDA8A5 9:12D00C0D 13:7A1DEC99 9:03F986F5 19:1C6CAAC7 18:2ABFB5C1",
        "city=B03756ED a=F904812A b=0B43B07E force=599B0866 realm=227A8BD7 rest=FE9EB478",
    ),
    "scene, no third visit": Run(
        "t:6544:7065399D:96FA56AE o:27765:7AEFAB67:DD4B4C38 m:27765:7AEFAB67:DD4B4C38",
        "080B00D8:1 080B00D8:0 080196F8:65535 080ACD10:1 0809CB5E:4*2 0809CB5E:2 080A027E:7 080A027E:5 0801ACC6:80 080A04FA:1 0809893E:0 080B8874:12 080B8640:0 080B8874:12 "
        "080B8874:0 080B8874:15 080B8C98:9 080B8C98:10 080B8C98:13 080B8C98:12 080B8C98:8 080B8DE8:0 080B8874:9 080B8640:5 080B8874:14 080B8874:6 080B8640:2 080B8874:7 080B8640:4 "
        "080B8874:10 080B8640:1 080B8874:3 080B8640:0 080B8874:14 080B8874:9 080B8640:1 080B8640:4 080B8640:2*2 080B8640:1 080B8640:4 080B8640:0 080B8640:5 080B8874:0 080B8874:15 "
        "080B8C98:6 080B7326:0 080B8C98:3 080B7326:104 080B8C98:12 080B8C98:5 080B8DE8:1 080478D0:32 080478D0:120 080478D0:121 080478D0:87 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 08058582:0 08057D02:0*3",
        "off83.lord=255 off83.city=23 off83.status=36 city22.adviser=74>140 city23.hidden=155 realm.progress=1>0",
        "18:D06997C2 32:89B63194 17:13A3AA38 32:EBE9344C 31:595452F3 33:CA3D5AB8 15:A0478D5E 18:E345E5CB 2:64E0CAF2 12:A8FD19D2 16:E194AC2E 18:2ABFB5C1 16:46B8A2D7 18:C3E89778 "
        "17:F4D9BEFB 14:A0D789FB 19:8AE7D539 22:D7D582B3 13:A054EC74 14:FF0B7BDE 9:12D00C0D 9:F01C4072 9:0F925B2F 9:F88A8B8B 9:797B14F8 9:C90B937B 9:C52EAC41 9:B54B410D 9:8072E0EA "
        "9:E31BCDF0 9:E34DE839 9:23C5ED0B 9:BE2A5999 9:43E4CF48 9:0E46D2BE 9:F2C0F103 9:8697EFB7 9:D94EA7CA 9:CCDB33EC 9:74C4D6DB 9:C91A7F73 9:255E92B8 9:94B12AEF 9:902E403C "
        "13:7A1DEC99 9:03F986F5 10:AE002AFE",
        "city=B26D3E37 a=1C4FBDE7 b=7E901DD5 force=0F45DE04 realm=8ADECC94 rest=A4C9A217",
    ),
    "scene, the banquet of Wang Yun": Run(
        "t:16751:AA4327EC:6FD04C66 o:21460:15EC6D12:2E86533E m:21460:15EC6D12:2E86533E",
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "force3.ruler=122 off122.status=140 off144.status=22 off160.lord=3 off160.status=71 off10.status=54 off145.city=12 city15.owner=14 realm.progress=0>2",
        "20:4A81A862 17:B02EB7DB 17:A9244C23 31:D53F0E4E 20:67D0677E 15:9147931D 31:F79996BA 2:A60A958A 16:FD199926 12:8877B148 21:44138FE5 11:B385E41C 8:74604BAF 25:C618FFCC "
        "14:F05E632D 2:64E0CAF2 6:9EC8BC26 13:EE79FC91 21:CC6CF229 29:C8286CE0 25:47751B70 13:E3A68720 33:0047C3EA 30:D5C12B8A 26:90870011 16:E251BCEE 16:6FB93002 16:9A210577 "
        "16:79D5A767 14:6CE5246C 14:B4506F07 8:E9E330E9 16:DB03EF0D 17:B3713C93",
        "city=8E2C25A0 a=17AC597F b=F32C503F force=6E114CF0 realm=DAE09E10 rest=76D216F9",
    ),
    "scene, the brothers urge Liu Bei to the first visit": Run(
        "t:16945:DAB3E640:BC2D501A o:46787:C3C524A3:651A9476 m:46787:C3C524A3:651A9476",
        "080B00D8:1 080B00D8:0 080B00D8:1 0808EF3E:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1 0809CB5E:3 0809CB5E:4 0809CB5E:2 080A027E:1 "
        "0801ACC6:2696 080A04FA:0 0809CB5E:4 0809CB5E:2 080A027E:1 0801ACC6:2601 080A04FA:0 0809CB5E:2 080A027E:7 080A027E:1 0801ACC6:2743 080A04FA:0 0809CB5E:4 0809CB5E:3*2 "
        "0809CB5E:1 0809CB5E:2 080A027E:1 0801ACC6:5088 080A04FA:0 0809CB5E:1 0809CB5E:0 0809893E:1 080B8874:0 080B8640:1 080B8874:3 080B8640:5 080B8874:0 080B8874:3 080B8874:6 "
        "080B8640:3 080B8874:3 080B8640:65535 080B8874:3 080B8640:5 080B8874:6 080B8874:9 080B8640:1 080B8874:6 080B8640:5 080B8640:0 080B8874:2 080B8874:3 080B8874:15 080B8C98:4 "
        "080B8C98:9 080B7326:260 080B8C98:0 080B8C98:9 080B7326:0 080B8C98:6 080B7326:260 080B8C98:12 080B8C98:3*2 080B8C98:12 080B8C98:3 080B8C98:65535 080B8C98:4 080B8C98:7 "
        "080B8C98:6 080B7326:130 080B8C98:7 080B8C98:9 080B7326:1 080B8C98:8 080B8DE8:0 080B8874:15 080B8C98:3*2 080B8C98:5 080B8DE8:0 080B8874:15 080B8C98:8 080B8DE8:0 "
        "080B8874:15 080B8C98:0 080B8C98:14 080B8DE8:1 0801AD14:1 0801AD14:2 080965B4:2 080478D0:87 080478D0:130 0804807C:130 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1",
        "off83.lord=255 off83.city=23 off83.status=36 city22.adviser=74>140 city23.hidden=155 realm.progress=1",
        "18:D06997C2 30:D89AAB12 23:BF1F07FB 17:A343DAD0 17:AEC80833 19:392A67A7 12:B0C3B1DB 21:7D81B2DF 25:FEE09265 21:F59150F5 17:04DFAAE9 10:A9A077CE 29:C0C61C82 3:82C738CE "
        "3:DF9C4456 13:15FE4999 28:43B3D3AA 12:B3FADA27 19:F55635ED 22:0935611B 15:DCDAAD17 29:15BC640C 17:EA904762 19:164D2FC5 9:BF8BAEA8 12:96A44F74 14:F680ABBB 23:4A441353 "
        "16:46B8A2D7 18:C3E89778 18:2ABFB5C1 17:F4D9BEFB 16:E194AC2E 18:CCB891E2 16:F5E7025E 14:A0D789FB 19:8AE7D539 22:D7D582B3 12:65D63E16 18:B46458F5 18:B46458F5 14:FF0B7BDE "
        "18:B46458F5 9:9EECE9CC 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 18:B46458F5 "
        "18:B46458F5 9:12D00C0D 13:7A1DEC99 9:03F986F5 10:AE002AFE",
        "city=295F9C35 a=B823571B b=3447446B force=BBD1B096 realm=95741BD2 rest=9A4F6FA6",
    ),
    "scene, the emperor goes and the seal with him": Run(
        "t:7258:AB0F7F15:30720277 o:7745:358BD9B3:27191CD5 m:7745:358BD9B3:27191CD5",
        "080B00D8:0*11 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 "
        "080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 "
        "080ACD10:0 080196F8:65535 080ACD10:0 080196F8:65535 080ACD10:1",
        "force6.ruler=87 off87.status=160 off87.items=12583106>4194498 off10.loyalty=100 forces=3",
        "19:A56DF0C6 17:CBD2CF36 30:723FC180 25:B357C82F 29:A3125C8C 27:A886618A 17:F7CB73E9 12:8DFAACE6 26:748EB2EB 15:AFB18622 17:B922AB04",
        "city=E0E3A18F a=2BC291C0 b=03B361C9 force=CE2D1A43 realm=B7928CF5 rest=8F60CC43",
    ),
    "scene, the emperor stays": Run(
        "t:7985:8ABD3103:6746E4FB o:8479:C098A1B4:092A8F63 m:8479:C098A1B4:092A8F63",
        "080B00D8:1*8 080196F8:65535 080ACD10:1",
        "force6.ruler=87 off87.status=160 off87.items=12583106 off10.loyalty=100 forces=3",
        "17:CBD2CF36 30:723FC180 25:B357C82F 29:A3125C8C 31:CCB5DBCA 17:DFD89F2A 22:C052724C 20:945B6788 17:B922AB04",
        "city=3E16AD45 a=32C5E5EB b=AFD68FB0 force=A5EA1995 realm=6353A1B4 rest=AAE4C3D4",
    ),
    "scene, the first visit": Run(
        "t:16916:A64CF235:55EEB956 o:34911:B850E304:AD76B441 m:34911:B850E304:AD76B441",
        "080B00D8:1 080196F8:65535 080ACD10:1 0809893E:1 080B8874:9 080B8640:5 080B8874:10 080B8640:0 080B8874:2 080B8874:3 080B8640:3 080B8874:2 080B8874:15 080B8C98:0*2 "
        "080B8C98:8 080B8DE8:1 080B837C:0 0801AD14:4940 0801AD14:6100 080478D0:111 080478D0:101 0804807C:101 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804D080:0 080B8874:15 080B8C98:2 080B8DE8:1 080478D0:124 0804C264:65535 0804AF7C:1 0804C264:65535 "
        "0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 "
        "0804C264:65535 0804AF7C:1 080AF800:0",
        "off83.lord=255 off83.city=23 off83.status=36 city22.adviser=74>140 city23.hidden=155 realm.progress=1",
        "23:BF1F07FB 17:A343DAD0 17:AEC80833 19:392A67A7 12:B0C3B1DB 21:7D81B2DF 25:FEE09265 21:F59150F5 17:04DFAAE9 10:A9A077CE 29:C0C61C82 3:82C738CE 3:DF9C4456 13:15FE4999 "
        "28:43B3D3AA 12:B3FADA27 15:DCDAAD17 29:15BC640C 17:EA904762 19:164D2FC5 9:BF8BAEA8 12:96A44F74 14:F680ABBB 18:2ABFB5C1 16:43553D3A 14:A0D789FB 19:8AE7D539 22:D7D582B3 "
        "12:65D63E16 9:CF76ADAF 9:23324064 14:3CA7E3F6 20:1AFDA8A5 14:FF0B7BDE 9:12D00C0D 13:7A1DEC99 9:03F986F5 19:CA2498EA 16:46B8A2D7 16:50F89BB4",
        "city=E6F9EF13 a=DD5C0A43 b=1D3AC12C force=3938F923 realm=E1AD9C7D rest=46B4A7BC",
    ),
    "scene, the people love Dong Zhuo, no banquet": Run(
        "t:1375:C64ED8BA:95DD6A09 o:3268:6D270366:8705CF25 m:3268:6D270366:8705CF25",
        "080196F8:65535 080ACD10:1",
        "force3.ruler=122 off122.status=140 off144.status=22 off160.lord=3 off160.status=71 off10.status=54 off145.city=12 city15.owner=14 realm.progress=0 city12.love=60>61",
        "16:6FB93002 16:9A210577 16:DB03EF0D",
        "city=9A37977B a=30220011 b=668F0C5B force=51A3FB16 realm=B8D42589 rest=E78A8C72",
    ),
    "scene, the second visit": Run(
        "t:6820:83257FB3:8D473C35 o:25487:F4E56509:A2FA4485 m:25487:F4E56509:A2FA4485",
        "080B00D8:1 0809CB5E:2 080A027E:65535 0809CB5E:4 0809CB5E:2 080A027E:2 0801ACC6:2 080A04FA:1 0809893E:1 080B8874:9 080B8640:5 080B8874:9 080B8874:0 080B8640:2 080B8874:0 "
        "080B8874:3 080B8640:3 080B8874:6 080B8640:0 080B8874:14 080B8874:15 080B8C98:9 080B8C98:2 080B8DE8:1 0801AD14:1 0801AD14:2804 080965B4:16 080478D0:87 080478D0:106 "
        "0804807C:106 0804C264:65535 0804AF7C:1 0804C264:65535 0804AF7C:1 08058582:0 08057D02:0 080196F8:65535 080ACD10:1",
        "off83.lord=255 off83.city=23 off83.status=36 city22.adviser=74>140 city23.hidden=155 realm.progress=1",
        "17:13A3AA38 15:0728FCBF 18:58879C6E 15:DCDAAD17 25:2DD6953C 17:CE585EEA 26:F470F64B 12:FE3E683B 19:87F66493 14:F680ABBB 16:46B8A2D7 16:76F36CA5 18:2ABFB5C1 14:A0D789FB "
        "19:8AE7D539 22:D7D582B3 12:65D63E16 9:12D00C0D 9:902E403C 9:1A347F65 9:0F925B2F 9:F88A8B8B 9:94B12AEF 9:797B14F8 9:C90B937B 9:C52EAC41 9:B54B410D 9:8072E0EA 9:E31BCDF0 "
        "9:E34DE839 9:23C5ED0B 9:BE2A5999 9:43E4CF48 9:0E46D2BE 9:23324064 9:F2C0F103 9:8697EFB7 9:336698DD 9:9EECE9CC 9:26F30CFB 9:255E92B8 13:7A1DEC99 9:03F986F5 10:AE002AFE",
        "city=4520E96F a=5A967CC2 b=24403D83 force=63DDF9B4 realm=4E6FCFF6 rest=DB53C2EE",
    ),
    "scene, the third visit, Zhuge Liang joins": Run(
        "t:16769:2CE4C9BC:1545FD32 o:23914:18237A53:33CAAA15 m:23914:18237A53:33CAAA15",
        "080B00D8:1 0809893E:1 080B8874:11 080B8874:1 080B8874:9 080B8640:0 080B8874:15 080B8C98:11 080B8DE8:1 0801AD14:0 0801AD14:6100 080965B4:8 080478D0:115 0804C264:65535 "
        "0804AF7C:1 080AF800:4 080196F8:65535 080ACD10:1",
        "off83.lord=255>1 off83.city=23>22 off83.status=36>232 city22.adviser=74>140 city23.hidden=155 realm.progress=1>0",
        "17:13A3AA38 32:EBE9344C 31:595452F3 31:1E0FA1CF 11:0BCC9D25 15:E3AA165D 23:1AA8AB93 15:DCDAAD17 18:98886A59 17:C9EF3D17 17:2B70D116 8:71F94A22 13:B1F21B4C 11:F141D3ED "
        "22:6DA6BA49 29:1F6A7FFB 26:CBC84343 31:74E1C51A 27:60EE84CC 20:713DE284 30:05E82DE0 18:6C3144A2 26:05B0693D 15:90A6CF92 18:2ABFB5C1 16:CC51F8AB 16:E194AC2E 16:46B8A2D7 "
        "14:A0D789FB 19:8AE7D539 22:D7D582B3 12:65D63E16 14:3CA7E3F6 9:12D00C0D 13:7A1DEC99 9:03F986F5 19:C6AC6A5C",
        "city=849E4BAB a=F3995874 b=E58A12D9 force=2B46F863 realm=088D5C29 rest=E0625B41",
    ),
    "scene, Yuan Shao leads the league": Run(
        "t:11408:BCD92431:461F3225 o:14415:E185103A:0E0F0059 m:14415:E185103A:0E0F0059",
        "080B00D8:1*4 080196F8:65535 080ACD10:1",
        "force2.ruler=7 force3.ruler=122 force6.ruler=87 forces=18",
        "30:8F882061 18:DD6E2DEA 7:4D6E0EC5 19:A8249236 17:67644D01 13:0BE50924 16:7775186F 18:C4A550D1 28:11C8714E 31:6A5FD502 31:DEF8BE07 21:C4E71BE6 27:80E98326 18:862BA71A "
        "13:B9D7A061 19:01D9AB77 13:68C6E852 8:5978CEEA",
        "city=D6BBE20F a=C5F6C923 b=132092F2 force=1EE724B1 realm=96AB1936 rest=D09359DE",
    ),
    "scene, Zhuge Liang joins a computer Liu Bei": Run(
        "t:4453:7A9E7929:967FB838 o:6557:69C20AE4:17FCB646 m:6557:69C20AE4:17FCB646",
        "080196F8:65535 080ACD10:1",
        "off83.lord=255>1 off83.city=23>22 off83.status=36>4032 city22.adviser=74>83 city23.hidden=155 realm.progress=1>0",
        "16:5CEB65D6 16:2F3E1F38 19:DF025FCB 19:FAB5E78F 19:0E8B4453 19:F0B9495A 16:E251BCEE 16:AE280B34 16:33C89DB3 18:2ABFB5C1",
        "city=B58F8E66 a=9A1803B5 b=7C0206FC force=681BB9E4 realm=E1FC8AE2 rest=AD4172B1",
    ),
}


ROM_RESTS: dict[str, str] = {
    "lonely ruler dies, computer": "E8E51BCE 321AEED3 321AEED3",
    "lonely ruler dies in a city with a free man": "D86F6778 C08C8914 C08C8914",
    "ruler dies, the player picks the heir": "AEAA7A88 97AD119A 97AD119A",
    "ruler dies, men without any loyalty stay with the heir, player": (
        "5E548A7B 002FC04D 002FC04D"
    ),
    "ruler dies and the heir sits in another city": "44616B32 34F247D1 34F247D1",
    "wandering ruler dies, a companion follows, computer": "1247A453 F440FBAE F440FBAE",
    "wandering ruler raises his flag again, computer": "C99CEE96 6F6CFF12 6F6CFF12",
    "wandering ruler wins a man, computer": "3124B3EA F2CAFDCC F2CAFDCC",
    "wandering player asks for help": "40502AE9 3AF39725 3AF39725",
    "governor makes himself independent, player": "650FC2B0 75324A10 75324A10",
    "an officer rebels in a city that the player has put in charge": (
        "4A6E6F41 9AF40AAB 9AF40AAB"
    ),
    "officer rebels and loses, player": "3A9FDC85 2621AAF5 2621AAF5",
    "the last city falls, computer against computer": "4EB762A2 81D2F97B 81D2F97B",
    "the last city falls and the ruler is dead": "22EB59E3 CB64216A CB64216A",
    "the attack on the last city fails": "E3A8E23B 8974C9B2 8974C9B2",
    "the last city falls, the ruler is let go and dies on the road, the game is over": (
        "1D217125 F1B30FCE F1B30FCE D997569D"
    ),
    "the country is united by a computer, the player loses": "8FD9CB55 F599436E D17C892E",
    "the last other ruler dies and his empty city keeps the country from being united": (
        "DC60C875 BA371D56 BA371D56"
    ),
    "task strong ends, player": "02E99B5E 648B5809 648B5809",
    "task stones ends, player": "29EF2DCA AB83666B AB83666B",
    "investment dev in a poor city, player": "B3BEE1FE 4E5490F1 4E5490F1",
    "investment tech in a poor city, computer": "C10D57F5 BCFC5493 BCFC5493",
    "a small garrison is drilled for four months, computer": "0EDA917E D7B28B9C D7B28B9C",
    "task rams, the city falls, player": "84C2DFC1 08E12F49 08E12F49",
    "task dev, the governor makes himself independent, player": "0386198C 1DD0042F 1DD0042F",
    "task dev, the man leaves for want of pay, computer": "AF6B664C 5D364740 5D364740",
    "task bows is finished in the month of a siege that fails, computer": (
        "BE1A17F7 8131166E 8131166E"
    ),
    "investment tech, the money runs out, computer": "FB3CA029 8A2F9FC5 8A2F9FC5",
    "a player orders drill": "FD7BFCC3 020A0E75 020A0E75 39C1D4A9 E324B975 E324B975",
    "a player orders search": "3C7C2DD3 01120A2D 01120A2D 688C0B16 59179135 59179135",
    "merchants come in autumn": "5FDBB0A9 5F3F262B 5F3F262B",
    "market of the first month of a game": "72E1096A AF011C5B AF011C5B",
    "player buys rice until nothing is left": "EBC62129 2C289997 2C289997",
    "player buys horses until nothing is left": "678EB716 5765C861 5765C861",
    "market of a city that falls": "BCB4B8F2 30162E0A 30162E0A D71437B4 398BBE11 398BBE11",
    "alliance, the other player agrees": "0A1BFEBA 4F7D89FD 4F7D89FD",
    "joint attack, the other player refuses": "32D4B468 E5BFFEF9 E5BFFEF9",
    "advice to submit, the other player agrees": "4DBF2BF3 F9574473 F9574473",
    "prisoners, refused twice in one month": "171AF023 77D4C8D9 77D4C8D9",
    "a player marches against the first city": "64E2FF64 28140BB9 D1E9E931",
    "a player breaks his pact with another": "D2055CA6 7E4172E6 7E4172E6",
    "a governor dies and another officer follows him, player": "A755AD0A 874BF4A6 874BF4A6",
    "an officer is taken prisoner while he has the task search, player": (
        "F0455F23 583D390E 583D390E"
    ),
    "an officer with treasures dies, his lord takes them, computer": (
        "A6658223 9DEF5253 9DEF5253"
    ),
    "a wound heals, computer": "97788034 8A528787 8A528787",
    "a prisoner dies": "57C7AB9C 61AD1AC4 61AD1AC4",
    "a governor alone in a city in charge dies and the city is nobody's": (
        "9B68FC02 7262790A 7262790A"
    ),
    "food for a city without a soul, the gain is cut to a byte": "829378B4 CEE61441 CEE61441",
    "the captured ruler loses his head, a computer heir follows, computer": (
        "3EC29DD7 D697E0C3 D697E0C3"
    ),
    "the player's ruler attacks alone and is captured": "018F74F5 DCDDC51A DCDDC51A",
    "the player helps in an attack and is paid": "1205FC96 F3BEB067 F3BEB067",
    "the city of the player is held and task drill ends": "24E1C915 C4BFBA04 8E3B82D8",
    "the player himself holds the city and task repeat ends": "B5C8DA0B A0B53C4F A0B53C4F",
    "the attacker's men have work, every kind, a player": "691125E1 E0C85F9E E0C85F9E",
    "途中登用, the chief of the bandits joins": (
        "2D76E818 FAA52D2D FAA52D2D 1FBDE073 2CAD3B6B 2CAD3B6B B2382471 D9761389 D9761389 179E2FEB 2D8AD492 2D8AD492 2BEFB8FA F7126198 F7126198 832CD1DD "
        "3241F23B 3241F23B"
    ),
    "援助 for a wandering player from a player": "D958694C FA79BC88 FA79BC88",
    "the guards of a computer catch a man of a wandering computer": (
        "AB9B9B88 360361D2 360361D2"
    ),
    "a hired tribe comes, the employer is a player": "2793A974 D6D5E56D D6D5E56D",
    "men of the tribe 21 are taken in 222, the owner is a player": "01E596DE 5BFBA08E 5BFBA08E",
    "the banquet of Wang Yun": "CBC193F7 1897F134 1897F134",
    "the emperor stays": "B4FD12F4 C26AF719 C26AF719",
    "Xu Shu stays, computers": "C55F7F64 A23F480D A23F480D",
    "visit to Zhuge Liang in month 1, a computer": "E384129F 4CD3F40F 4CD3F40F",
    "the son appears and his father is besieged": "3B69D58D 211575B8 211575B8 253C9DBC 41868912 41868912",
    "volunteers come to a player": "28273BDD F759CEE8 F759CEE8",
    "a mole after 5 months serves a wanderer": "66755DF2 01FE9576 01FE9576 70D209D9 944FAE05 944FAE05",
    "epilogue of scenario 5 force 0 as emperor": "15B7872A 986D5434 E77CBF00",
    "a weak ruler dies alone on the road, computers": "7CCF6648 2A9E74A6 2A9E74A6 EA21BD73 119631E1 119631E1 0F649A33 30A4F2DA 30A4F2DA",
    "a wanderer settles with men better drilled than ordered": "1A8B942C 87EAE840 87EAE840",
    "the ruler of a new force with the stores of a dead wanderer is let go": (
        "81DF4194 88D1175C 88D1175C"
    ),
    "a helper's last city falls while his men are besieged, players": (
        "961F4DC3 1B0E8955 41B2DC3B 2A726859 6087709A 2EDF089D"
    ),
    "a city with fifty units of soldiers resists a tribe": "034B3E5C AFEAABEF AFEAABEF",
    "a man of a tribe is caught in the raid and goes home, player": (
        "92882F7F C0D4D50B C0D4D50B"
    ),
    "scene, Cao Cao does not want the plan": "C46FE339 F25E844E F25E844E",
    "scene, Dong Zhuo keeps the girl": "17EEC088 4D5D3820 4D5D3820",
    "scene, Liu Bei lets Xu Shu go to a computer": "F5A09255 9330D778 9330D778",
    "scene, no first visit": "25D09D3B 845D721F 051C645F",
    "scene, the banquet of Wang Yun": "22347D64 5135B9D2 5135B9D2",
    "scene, the emperor stays": "F399A53D AB2F548A AB2F548A",
    "scene, the second visit": "2B00532F 6757A6FA 6757A6FA",
    "scene, Zhuge Liang joins a computer Liu Bei": "22573499 6B23D4F3 6B23D4F3",
    "lonely ruler dies, one of two players": "5A2D9B11 AB4B7E9D AB4B7E9D",
    "lonely ruler with prisoners dies": "0EB24E4A 5DE345AE 5DE345AE",
    "ruler of many cities dies, a computer heir follows": "D2EF3BB1 3FA66B49 3FA66B49",
    "two rulers die in the same month": "B5D2105B 49E359E4 49E359E4",
    "ruler dies and a mole follows him": "2F94A37E D947DF97 D947DF97",
    "wandering ruler dies, a companion follows, player": "6EDC6DF1 0488E0A5 0488E0A5",
    "wandering ruler raises his flag again, player": "FB03C80A F308DD18 F308DD18",
    "wandering ruler wins a man, player": "3FF2EE95 BF389B42 BF389B42",
    "three wandering rulers": "04AE248F D7106D50 D7106D50 1FA92F90 219B68BD 219B68BD",
    "officer rebels and wins, computer": "69690A5B B298104B B298104B",
    "the governor of a city in charge makes himself independent, player": (
        "C1718EF8 F8385147 F8385147"
    ),
    "no number is free for a rebel": "31CDBE10 6C77072A 6C77072A",
    "the last city falls, computer against player": "21E2E13C 6FA14222 6FA14222",
    "the last city of the last player falls and he wanders": "B1EC2265 11DEF2B6 11DEF2B6",
    "a ruler dies after his war, computer": "ABB700FC DDA3D064 DDA3D064 34C260DF 2224980B 2224980B",
    "the last two rulers die in the same month, nobody plays": "525F5F30",
    "the country is united by a player's officers": "E1E2D908 072BB213 040CF47D",
    "task drill ends, player": "52967F5F B74948A6 B74948A6",
    "a handful of bows ends before its months, player": "1B7B5F49 EFDD3702 EFDD3702",
    "task spies ends, player": "C7D67507 FE1292DC FE1292DC",
    "investment flood in a poor city, computer": "D4B31CDC E2DA4024 E2DA4024",
    "task trade goes on, player": "E8451FBE DDF2E35F DDF2E35F 7CE629F3 DE889768 DE889768",
    "task bows, the ruler dies, computer": "39DBD1F7 C579A08E C579A08E",
    "task search, the city falls, computer": "A910400D 11FD92E2 11FD92E2",
    "task search, an officer rebels, player": "304FF6E3 05AE583A 05AE583A",
    "task drill, the man leaves for want of pay, player": "FB27FF04 1995F7CA 1995F7CA",
    "task drill, the man is won over": "AE1B082D 0A786273 0A786273",
    "investment tech, one man and enough money, player": "C9A2D0F5 5174F51A 5174F51A 127D1608 E4804B5E E4804B5E",
    "a player orders workshop": "05042EE1 69F13C96 69F13C96 2BFDE0B6 8DB676EE 8DB676EE",
    "a player orders transport": "E2CBFE68 EF704C20 EF704C20 82B090B8 F24A0029 F24A0029",
    "merchants stay in spring": "2BB66698 2AF70A8C 2AF70A8C 551EACCF 890B3AF1",
    "market without trade": "7A460D98 5B48F6D2 5B48F6D2 C45A2D7B 01441410 01441410",
    "player buys crossbows until nothing is left": "9C417806 4C259490 4C259490",
    "player without gold at the market": "2847885F B3D41A99 B3D41A99",
    "market of a player's city that falls": "60A8B1BB FABECC96 FABECC96 22BDB591 F68D0047 F68D0047",
    "alliance, the other player refuses": "32C1FFCD BFF98EC3 BFF98EC3",
    "gift, the other player agrees": "4D420A1E 7EAEDC3C 7EAEDC3C",
    "advice to submit, the other player refuses": "BA166AE0 DD8E596C DD8E596C",
    "player fills his store with rice, 29903": "5D6360BC 63057E9A 63057E9A",
    "prisoners, the asked player looks at a ransom": "6AF8D060 26CFD7A1 26CFD7A1",
    "a joint attack behind a ransom": "1C715362 163AEB56 163AEB56",
    "a book heals the wounded of its city, player": "DDDAD48F 42B7B34E 42B7B34E",
    "an officer is taken prisoner while he has the task drill, player": (
        "70CB8A87 AC088D03 AC088D03"
    ),
    "a governor dies and another officer follows him, computer": "F09D19C7 0B6FECC7 0B6FECC7",
    "an officer is taken prisoner while he has the task dev, computer": (
        "AA486705 8B63DFF6 8B63DFF6"
    ),
    "a prisoner forgets his lord in the sixth month": "E932D67D 432F058A 432F058A 1D602E8E 32D5A1FC 32D5A1FC",
    "January in cities that love their lord": "75BF0C13 33372FFD 7393BB58",
    "a man found in a search follows the searcher": "10901594 C157F5B0 C157F5B0",
    "the captured ruler loses his head, the player picks the heir": (
        "34AF1386 6BA3A769 6BA3A769"
    ),
    "the last player's ruler attacks alone and is captured": "183A121B E5C22999",
    "talk, way closed, the defender plays, talks": "C6617E51 667A032F",
    "the city of the player is held and task spies ends": "B488608C 3F57B90C 3D6E22D0",
    "two players fight for a city, task flood ends": "48EC1487 937CB354 878F667D 30507D4E 9E2818C0 5D4B166C",
    "the attacker's men have work, every kind, against a player": "932F47F0 A7D27415",
    "途中登用, the player refuses the chief of the bandits": (
        "0B2166D6 A1D4BC6F A1D4BC6F D76BE377 4B501014 4B501014 675435FB 32DFB11D 32DFB11D C6467F3D 2EBC42FE 2EBC42FE EC8254B8 18FDB6DA 18FDB6DA F144CFBE "
        "273117B3 273117B3"
    ),
    "援助 for a wandering computer from its ally": "CD3CDBAD E6AF1053 E6AF1053",
    "the guards of a player catch a man of a wandering player": "5E13A028 BC6F49D5 BC6F49D5",
    "a hired tribe plunders, the owner is a player": "1BAAC545 9A66C1CC 9A66C1CC",
    "the tribe finds the city under siege, the owner is a computer": (
        "6FB6A022 8781B994 A5A79B7C B86ECE17 91023AB5 6797E354"
    ),
    "Lu Bu in the garden": "9B5040EA 48BAC776 48BAC776",
    "the emperor leaves with the seal": "AC9B6EDA C31F1602 C31F1602",
    "three visits to Zhuge Liang": "DBCB8B0D BDD7E2CA BDD7E2CA 40EFB50B 208437FD 208437FD E9CE551F 487C3186 487C3186",
    "the son appears and his father is a mole": "7A0EB20E ECB44DF8 ECB44DF8",
    "no gold in January, computers": "7F999A75 9F7ABFFB 9F7ABFFB",
    "rulers fall ill": "89110B29 F98C5249 F98C5249",
    "experienced officers learn, players": "200011DF 19C6A8AF 19C6A8AF",
    "an officer dies on the road, three months of wandering computers": (
        "DA050DCE 64F77400 64F77400 2FF8BB2F 4AF5FD44 4AF5FD44 FE9A8F18 126DECE6 126DECE6"
    ),
    "the guards jail a man from the road who has given a promise": "7C082AE6 9B90DE00 9B90DE00",
    "loyal kin of a ruler are captured, computers": "5C0AE223 590B8C64 590B8C64",
    "a captured emperor serves the player": "45A212EC D6AB2AC8 D6AB2AC8 F97F49C2 885BAA9C 885BAA9C",
    "the worst raid leaves 500 units of people": "B3322DF8 AFA0D35D AFA0D35D",
    "a month of drill, just above the limit": "91AA9650 078877A4 078877A4",
    "scene, a computer Liu Bei lets Xu Shu go": "44B7CBDE CE5B8A80 CE5B8A80",
    "scene, Cao Cao leads the league": "FCC0BF33 AC51BAE8 AC51BAE8",
    "scene, Liu Bei keeps Xu Shu": "68B0F599 794C6DCB 794C6DCB",
    "scene, Lu Bu and Wang Yun wait for another day": "AAD0AF0C 65303442 65303442",
    "scene, no second visit": "6154E174 6796C098 6796C098",
    "scene, the brothers urge Liu Bei to the first visit": "4E5854CB 70D08C6F 70D08C6F",
    "scene, the first visit": "50DBBEFD B235795A B235795A",
    "scene, the third visit, Zhuge Liang joins": "09CB1A47 C52E4213 C52E4213",
    "lonely ruler dies, the last player": "86EB3AC1",
    "ruler dies, a computer heir follows": "40B449A1 D3F5F8A3 D3F5F8A3",
    "ruler of many cities dies, the player picks the heir": "CFCC0943 499F7C3C 499F7C3C",
    "emperor dies, his heir is emperor": "DFF0B57A B612C586 B612C586",
    "task bows, the city falls before it is finished, player": "D212BE64 94207DD7",
    "wandering ruler dies alone, the last player": "0A8938A2",
    "wandering ruler goes on, player": "AB9829B3 12C9F75A 12C9F75A",
    "wandering ruler asks a player for help": "016571E5 3D7DB9BF 3D7DB9BF",
    "governor makes himself independent, his men were won over and his lord has allies, player": (
        "7074257C E922EE7F E922EE7F"
    ),
    "officer rebels and wins, player": "E0EC5AF3 95606701 95606701",
    "officer rebels and loses, computer": "CD802BB3 89AACA62 89AACA62",
    "a number is free for a rebel": "E817AF85 C2360A3F C2360A3F",
    "the last city falls to a player's officers": "F7CB68A6 14B8B38D 14B8B38D",
    "the last city of the last player falls and the game is over": "758BEDBC C91C084F",
    "a ruler does not die while his army fights, player": "E3B2EE1B 54EFBDC2 E02C1B45 77DE52C8 4444C6B9 07AB9631",
    "a joint attack against a ruler who dies alone": "C63E7ECA 5F84056C 5F84056C",
    "the last other ruler dies, his empty city is taken and the country is united": (
        "2AF715A9 99FF38F0 99FF38F0 6FAD1854 8E7D718A E744CEA0"
    ),
    "task bows ends, computer": "23E36079 B1EBEA1B B1EBEA1B",
    "task rams ends, player": "C3D51D9D 46C892BA 46C892BA",
    "task search ends, player": "B2E129E0 526C7D8E 526C7D8E",
    "investment trade in a poor city, player": "318F8195 0654B2E2 0654B2E2",
    "task drill, the man dies, player": "59D4A238 5E49A19A 5E49A19A",
    "task spies, the ruler dies, player": "248D87F4 0AE8248F 0AE8248F",
    "task spies, the governor makes himself independent, computer": (
        "5F4E03D1 46F95553 46F95553"
    ),
    "task tech, an officer rebels, computer": "86FF7E5C F38A3E94 F38A3E94",
    "task tech is finished in the month of a siege that fails, computer": (
        "234E9D74 F0AC2EB9 F0AC2EB9"
    ),
    "investment dev, the money runs out, player": "5C8BE992 300B8B3E 300B8B3E",
    "task bows is broken off by a siege that fails, computer": "141FBBEA F0411C59 F0411C59",
    "a player orders spies": "10540558 9C8964DC 9C8964DC A7FC58FF F737EE8A F737EE8A",
    "merchants come in spring": "927791FF 106669DE 106669DE",
    "market of month 1": "1FAF94EB C0AFE9AF C0AFE9AF 3D7D5D56 6EF3CE13 6EF3CE13",
    "player sells rice until nothing is left": "CC168639 8E260BDA 8E260BDA",
    "player buys strong crossbows until nothing is left": "AD6B38E9 6D345E21 6D345E21",
    "market of a city that makes itself independent": "753B79FD 6AECBFCA 6AECBFCA",
    "market of a city that nobody owns": "70ACBA83 21F2A4AF 21F2A4AF 36351109 B319EC21 B319EC21",
    "joint attack, the other player agrees": "550F08DA B06EDD25 B06EDD25",
    "gift, the other player refuses": "77691271 1DB5D0C3 1DB5D0C3",
    "prisoners, the other player agrees": "AB15EC5D 2D556AF9 2D556AF9",
    "player fills his store with rice, 49873": "935D6FB4 3159D847 3159D847",
    "prisoners, the other player refuses": "89A6D831 19722EA2 19722EA2",
    "an officer with treasures dies, his lord takes them, player": "FDC88A8B AA7033ED AA7033ED",
    "an officer is taken prisoner while he has the task bows, player": (
        "F31DCD9A 989C9603 989C9603"
    ),
    "an officer is taken prisoner while he has the task dev, player": (
        "5CA4634F 6CB4FE81 6CB4FE81"
    ),
    "a mole goes home in the seventh month, computer": "E75843F8 41A8A043 41A8A043",
    "a free man with a treasure dies": "19863344 A05EF503 A05EF503",
    "a promise to change sides ends in the fourth month": "4326E9F1 B8444A59 B8444A59",
    "a searcher finds a man": "BE3B1671 F77B0E95 F77B0E95",
    "two makers in one workshop, the second takes a 連弩 away": "815E4228 E25FC9FB E25FC9FB 7EE72916 1DF6C03B 1DF6C03B",
    "the player's officers capture a ruler with the seal": "46EE4A30 FAF6E894 FAF6E894",
    "the ruler falls at home while his army is away, player": "C5BF31F0 B4A564C2",
    "the city of the player is held and task strong ends": "7C266AAA DBE4EBBD DBE4EBBD",
    "the city of the player is held and task search ends": "52CC83EA B24833D0 A3CF5150",
    "two players fight for a city, task trade ends": "7FCD3CF1 0D7DB948 0D7DB948 5A55BDA0 6A660DAF 6A660DAF",
    "the attacker's men have work, arms, computers": "8045FCDD FC281097 FC281097",
    "登用 of a wandering player": "651D678B 0B29ABA7 0B29ABA7 F4719DBE 5608C2A8 5608C2A8",
    "旗揚 of a wandering player": "E34F312A 861A9B8A 861A9B8A",
    "a wanderer whose only way is besieged": "7049685F 3AB1F284 3AB1F284 F68799D4 B1EEFA7E B1EEFA7E 34EF2102 4D3EF2F6 4D3EF2F6",
    "a hired tribe without men stays at home": "D9592CC0 E2580E11 E2580E11",
    "the league against Dong Zhuo": "03806633 EB990853 EB990853",
    "Dong Zhuo is killed, prisoners and tasks at his court": "4F25B807 00D0E862 00D0E862",
    "Xu Shu goes, Liu Bei is a player": "362B6386 A04623F2 A04623F2",
    "the third visit is refused, people of 208": "0C784D49 81C839DE 81C839DE",
    "the son appears and his father is a captive of a wanderer": "A8264321 7BB17E86 7BB17E86",
    "no food in autumn, a player": "4B0AB983 79329E6F 79329E6F",
    "a mole after 5 months comes home to a computer": "55A1D7D9 85E8CB21 85E8CB21 EAA5022C 6BE33186 6BE33186",
    "pacts run out, alliance": "7715780D 8C8BFE10 8C8BFE10",
    "a weak ruler dies on the road and has an heir, computers": "122841F6 2964E6DB 2964E6DB 7D9DC20B F8FFAC64 F8FFAC64 16D8390D 6C4D6995 6C4D6995",
    "the guards of a computer catch a man with a treasure": "9813C067 E0D27AF7 E0D27AF7",
    "a mole is captured with the city he serves, computers": "ADC08D14 C0FEE24C C0FEE24C",
    "the heir of a beheaded ruler is besieged by the player": "47818062 FEC94A6B 1D1CFADB E9F252F1 A7B1360E C5D83F0F",
    "a tribe that resents the owner a little": "0FD931F9 2DCA7E74 2DCA7E74",
    "the guards catch a man with a loyalty between 80 and 89": "C36FD8EB EF3D74D5 EF3D74D5",
    "scene, Cao Cao and Liu Bei let Xu Shu go": "E3693EFE ABFE2822 ABFE2822",
    "scene, Dong Zhuo gives the girl to Lu Bu, she refuses": "AABE59F6 9161F6B1 9161F6B1",
    "scene, Liu Bei keeps Xu Shu and Cao Cao hears of it": "7A0A1CD8 ABFD9FC1 ABFD9FC1",
    "scene, Lu Bu kills Dong Zhuo": "05B236B3 8D3AA2B8 8D3AA2B8",
    "scene, no third visit": "5D561963 32AFBDF5 32AFBDF5",
    "scene, the emperor goes and the seal with him": "F1FAC372 2069EA4F 2069EA4F",
    "scene, the people love Dong Zhuo, no banquet": "09741ADF DE9AAFA8 DE9AAFA8",
    "scene, Yuan Shao leads the league": "7DAB4475 1C611BBD 1C611BBD",
}


# The name over each sentence of the scenes: 0x0807ABA8 puts a face with its name on the side ``slot < 4`` (0x0807AB72),
# 0x0807AA40 lets the face of a side speak.
SPEAKERS: dict[str, str] = {
    "scene, a computer Liu Bei lets Xu Shu go": "密偵 曹操 程昱 曹操 程昱 程昱 曹操 程昱 程昱 曹操 徐庶 徐庶 徐庶",
    "scene, Cao Cao and Liu Bei let Xu Shu go": (
        "密偵 曹操 程昱 曹操 程昱 程昱 曹操 程昱 兵士 劉備 徐庶 徐庶 孫乾 劉備 徐庶 劉備 徐庶 徐庶 劉備 徐庶 程昱 曹操 徐庶 "
        "徐庶 徐庶"
    ),
    "scene, Cao Cao does not want the plan": "密偵 曹操 程昱 曹操 程昱 程昱 曹操 程昱 曹操 程昱",
    "scene, Cao Cao leads the league": "曹操 兵士 馬騰 馬騰 袁術 曹操 李儒 董卓 呂布 董卓 華雄 董卓",
    "scene, Dong Zhuo gives the girl to Lu Bu, she refuses": (
        "呂布 貂蝉 貂蝉 呂布 貂蝉 呂布 貂蝉 董卓 呂布 董卓 呂布 董卓 李儒 董卓 李儒 董卓 董卓 貂蝉 貂蝉 董卓 貂蝉 貂蝉 董卓 "
        "李儒"
    ),
    "scene, Dong Zhuo keeps the girl": "呂布 貂蝉 貂蝉 呂布 貂蝉 呂布 貂蝉 董卓 呂布 董卓 呂布 董卓 李儒 董卓 李儒 董卓 李儒 李儒 董卓 李儒",
    "scene, Liu Bei keeps Xu Shu": "兵士 劉備 徐庶 徐庶 劉備 徐庶 劉備 徐庶 徐庶",
    "scene, Liu Bei keeps Xu Shu and Cao Cao hears of it": "密偵 曹操 程昱 曹操 程昱 程昱 曹操 程昱 兵士 劉備 徐庶 徐庶 劉備 徐庶 劉備 徐庶 徐庶 程昱 曹操",
    "scene, Liu Bei lets Xu Shu go to a computer": "兵士 劉備 徐庶 徐庶 孫乾 劉備 徐庶 劉備 徐庶 徐庶 劉備 徐庶",
    "scene, Lu Bu and Wang Yun wait for another day": "",
    "scene, Lu Bu kills Dong Zhuo": "李粛 董卓 李粛 董卓 貂蝉 董卓 王允 董卓 呂布 董卓 呂布 李儒 呂布 貂蝉 李傕 賈詡",
    "scene, no first visit": "関羽 劉備 司馬徽 劉備 司馬徽 劉備 司馬徽 司馬徽 関羽 司馬徽 司馬徽 関羽 張飛 劉備 司馬徽 劉備 張飛 関羽 劉備 関羽",
    "scene, no second visit": "関羽 張飛 劉備 張飛 関羽",
    "scene, no third visit": "関羽 張飛 劉備 関羽 張飛 関羽 劉備",
    "scene, the banquet of Wang Yun": "王允 董卓 王允 董卓 王允 董卓 王允 董卓 貂蝉 王允 董卓 貂蝉 呂布 王允 呂布 呂布 王允 王允 呂布 王允",
    "scene, the brothers urge Liu Bei to the first visit": (
        "関羽 劉備 司馬徽 劉備 司馬徽 劉備 司馬徽 司馬徽 関羽 司馬徽 司馬徽 関羽 張飛 劉備 司馬徽 劉備 張飛 関羽 劉備 劉備 張飛 "
        "関羽"
    ),
    "scene, the emperor goes and the seal with him": "董卓 董卓 董卓 曹操 曹操 董卓 董卓 献帝",
    "scene, the emperor stays": "董卓 董卓 董卓 曹操 董卓 董卓",
    "scene, the first visit": "関羽 劉備 司馬徽 劉備 司馬徽 劉備 司馬徽 司馬徽 関羽 司馬徽 司馬徽 関羽 張飛 劉備 司馬徽 劉備 劉備 劉備 張飛 関羽",
    "scene, the people love Dong Zhuo, no banquet": "",
    "scene, the second visit": "関羽 張飛 劉備 関羽 張飛 劉備",
    "scene, the third visit, Zhuge Liang joins": (
        "関羽 張飛 劉備 劉備 関羽 張飛 劉備 童子 劉備 臥龍先生 童子 臥龍先生 諸葛亮 劉備 諸葛亮 諸葛亮 劉備 諸葛亮 劉備 諸葛亮 "
        "諸葛亮"
    ),
    "scene, Yuan Shao leads the league": "曹操 兵士 陶謙 孔融 陶謙 曹操 袁紹 李儒 董卓 呂布 董卓",
    "scene, Zhuge Liang joins a computer Liu Bei": "",
}


def check(name: str) -> None:
    play(name, CASES[name], ROM_RUNS[name], tuple(ROM_RESTS[name].split()))


def play(name: str, case: Case, run: Run, rests: tuple[str, ...] | None) -> None:
    """Play one case and compare it with the ROM's run; ``rests`` holds the word of ``ROM_RESTS`` for every mark, None for a run without them."""
    state = lay(case)
    before, start = Memory(blocks(state)), bytes(state.memory)
    replies = [word.split(":") for word in unpack(run.asked)]
    questions: list[tuple[int, tuple[int, int] | None, str]] = []
    lists: list[tuple[int, ...]] = []
    heard = 0

    def answer(detail: dict[str, Any]) -> Any:
        nonlocal heard
        choice = offered(loop.state, detail)
        if choice is not None:
            lists.append(choice)
        where = detail["stop_addr"]
        questions.append((where, limits(detail), plain("\n".join((*loop.text[heard:], *panels.texts(detail))))))
        heard = len(loop.text)
        if not replies or int(replies[0][0], 16) != where:
            raise AssertionError(f"{name}: asks at 0x{where:08X}, the ROM {['0x' + at for at, _ in replies[:1]]}")
        given, asked = answer_value(replies.pop(0)[1]), limits(detail)
        if detail["branch"] in game_loop._COMMAND_MARKS_080AF768 and isinstance(given, int):
            given = (given,)  # one mark
        if asked is not None and given != NONE and not asked[0] <= given <= asked[1]:
            raise AssertionError(f"{name}: 0x{where:08X} takes numbers from {asked[0]} to {asked[1]}, the player of the ROM gave {given}")
        return given

    loop = Loop(state, case.months, answer)
    expected = run.marks.split()

    def reached(letter: str) -> None:
        mine, theirs = marks_text(loop.marks[-1:]), expected[len(loop.marks) - 1] if len(loop.marks) <= len(expected) else "nothing more"
        if mine != theirs:
            last = len(loop.marks) == len(expected)
            parts = [f"{one} for {two}" for one, two in zip(parts_text(loop.parts).split(), run.memory.split()) if one != two] if last else []
            raise AssertionError(f"{name}: mark {len(loop.marks)} (kind : draws : bounds : memory) is {mine}, the ROM {theirs}" + (f"; apart: {parts}" if parts else ""))
        if rests is None:
            return
        rest = f"{console_memory.change_sum(start, state.memory, *(PICTURE if letter == 'e' else ())):08X}"
        if rest != rests[len(loop.marks) - 1]:
            raise AssertionError(f"{name}: at mark {len(loop.marks)} the changes of the whole work memory are {rest}, in the ROM {rests[len(loop.marks) - 1]}")

    loop.reached = reached
    loop.run(case.first)
    if len(loop.marks) != len(expected) or replies:
        raise AssertionError(f"{name}: over after {len(loop.marks)} marks, the ROM after {len(expected)}; questions left {len(replies)}")
    seen = shown(case.shows, before, Memory(loop.parts))
    if seen != run.shown:
        raise AssertionError(f"{name}: {seen}, the ROM {run.shown}")
    words, data, at = run.told.split(), loop.told().encode("utf-16-le"), 0
    for number, word in enumerate(words):  # every sentence of the ROM, in its order
        size, wanted = 2 * int(word.split(":")[0]), int(word.split(":")[1], 16)
        at = next((place + size for place in range(at, len(data) - size + 1, 2) if zlib.crc32(data[place:place + size]) == wanted), -1)
        if at < 0:
            raise AssertionError(f"{name}: sentence {number + 1} of the {len(words)} of the ROM is missing: {loop.text}")
    if name not in QUESTIONS:
        raise AssertionError(f"{name}: question_words.csv has no row for this run")
    words, wanted_lists = QUESTIONS[name]
    if lists_text(lists) != wanted_lists:
        raise AssertionError(f"{name}: the lists of officers and cities (number : CRC-32) are {lists_text(lists)}, in the ROM {wanted_lists}")
    at = 0
    for number, word in enumerate(words):  # every question of the ROM that has words or limits, in its order
        where, length, wanted, *between = word.split(":")
        place, between = int(where, 16), tuple(map(int, between)) or None
        behind = at
        at = next((index + 1 for index in range(behind, len(questions)) if questions[index][:2] == (place, between) and holds(questions[index][2], int(length), int(wanted, 16))), 0)
        if not at:
            raise AssertionError(f"{name}: question {number + 1} of the {len(words)} with words, at 0x{where} {between}, is not asked as in the ROM; asked there: {[one[1:] for one in questions[behind:] if one[0] == place][:3]}")
    if name.startswith("scene, ") and loop.speakers != SPEAKERS[name].split():
        raise AssertionError(f"{name}: {' '.join(loop.speakers)} speak, in the ROM {SPEAKERS[name]}")
    if unshown := (*dict.fromkeys(loop.unshown), *panels.untold(loop.text)):
        raise AssertionError(f"{name}: the command line cannot show it: {unshown}")


def scene_waits(name: str) -> None:
    """Without a console the month of a scene stands at its first question: the one the ROM asks first, in the same words, and with the
    draws, the memory and the sentences that a player sees there."""
    where, length, wanted = QUESTIONS[name][0][0].split(":")[:3]
    stands = []
    for console in (True, False):
        def answer(detail: dict[str, Any]) -> Any:
            stands.append((
                detail["stop_addr"], plain(detail["cli_080b00d8"]), loop.count, loop.bounds, parts_text(blocks(loop.state)), tuple(loop.speakers), loop.told(),
            ))
            raise Over

        loop = Loop(lay(CASES[name]), 1, answer, console)
        loop.run("month")
    (at, words, *seen), again = stands[0], stands[1]
    if (at, words, *seen) != again:
        raise AssertionError(f"{name}: a player is asked {stands[0]}, without a console the month stands at {again}")
    if at != int(where, 16) or not holds(seen[-1] + words, int(length), int(wanted, 16)):
        raise AssertionError(f"{name}: the first question is 0x{at:08X} {words}, in the ROM 0x{where}")


def every_case_is_recorded() -> None:
    for table in (ROM_RUNS, ROM_RESTS):
        if set(CASES) != set(table):
            raise AssertionError(f"cases and recorded runs do not match: {sorted(set(CASES) ^ set(table))}")
    if {name for name in CASES if name.startswith("scene, ")} != set(SPEAKERS):
        raise AssertionError(f"scenes and their speakers do not match: {sorted({name for name in CASES if name.startswith('scene, ')} ^ set(SPEAKERS))}")


def main(words: Iterable[str] = ()) -> int:
    words = tuple(words)
    names = [name for name in CASES if not words or any(word in name for word in words)]
    if not names:
        return audit_result.finish("life_cases_audit", "", (), (f"no case has a name with {words}",))
    rows = [(name, functools.partial(check, name)) for name in names if name in ROM_RUNS]
    rows += [(name + ", waits", functools.partial(scene_waits, name)) for name in names if name in SPEAKERS and ROM_RUNS[name].asked.startswith("080B00D8:")]
    if not words:
        rows.insert(0, ("every_case_is_recorded", every_case_is_recorded))
    names = [name for name in names if name in ROM_RUNS]
    draws = sum(int(ROM_RUNS[name].marks.split()[-1].split(":")[1]) for name in names)
    questions = sum(len(unpack(ROM_RUNS[name].asked)) for name in names)
    return audit_result.parts("life_cases_audit", rows, f"parts, {len(names)} cases of the ROM with {draws} draws and {questions} questions")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
