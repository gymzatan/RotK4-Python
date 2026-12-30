"""New rulers and registered officers beside the ROM: whole sessions at the title, question by question.

A session begins with a cartridge of made-up people (``cartridge_of``) and a seed, and goes through steps on one memory.  Python plays it at the
title of the command line (``game_loop.SangokushiGame._title_screen``); behind a game the title ``0x08089C3C`` opens in the memory the game leaves:

- ``editor``: 登録, ``0x0808458C``; ``editor L+R`` with both keys held on the way in
- ``setup``: a new game, ``0x08089820``, from the scenario to the start or back to the title; without a ``start`` behind it only the table
  ``0x0200E278`` is written as the start does (``0x0806AF2C``, ``0x0806357C``)
- ``start``: ``0x08089C9C..0x08089D3A`` behind a setup that began a game, from the sentence of the start to the main loop
- ``look``: nothing runs; the whole memory, the city list ``0x020109CA`` and the cities that the map showed since the last look
- ``january YEAR``: the last three calls of ``0x0806AA30``, ``0x0806A790``, ``0x0806A920`` and ``0x0806A9D4``, in that year
- ``save``: ``0x08075214`` writes the cartridge
- ``power SEED``: the program is closed and opened again with the same cartridge
- ``load``: the row ``0x08089CBE``; ``0x08075F0C`` shows the saved game and asks, ``0x0800085C`` reads it and ``0x080755CC`` goes on with it

Behind the word can stand bytes of the memory that are changed before the step (``changes``).

``answers`` are what the player says, a letter for the question and his answer: ``s`` scenario, ``r`` ruler list (``E`` 決定),
``y`` yes or no, ``c`` city, ``l`` one officer of a list, ``m`` several, ``t`` one of two cells, ``k`` menu of the editor, ``f`` field of the form,
``a`` number, ``n`` name, ``v`` its reading (``_`` a blank), ``p`` the five abilities, ``i`` face; ``B`` is the cancel key.

The rows were recorded: the ROM's own functions ran in an emulated ARM7 (Unicorn) with these answers.  ``marks`` has four digits for every
question: its kind, its words, rows and limits, the sentences and the bounds of the random numbers since the question before it, the seed, and the
whole work memory at that moment, without the ranges of ``console_memory.LEFT_OUT``.  ``end`` has the result, the number of draws, the seed and the CRC-32 of all sentences;
``memory`` the CRC-32 of every section of a saved game, of the registered people, of the year with the flags, of ``tables_of``, of all names and of the 64 KiB of the
cartridge; ``start`` and ``look`` add the table ``0x0200E278``.  ``KEYBOARDS`` has the signs that the two keyboards of the editor can write.
``game_loop`` asks every question again with the answer at its keys (``typed_command_line.py``): it has to give the same answer and to print the
sentences, the words, the names and the numbers of the question.
The checks need neither Unicorn nor a recording; the runtime itself reads its rule tables where it always does.
The command line has to print every question and every sentence in the other languages too, also with the names the player has written.
"""
from __future__ import annotations

import builtins
import contextlib
import importlib
import io
import os
import pickle
import re
import sys
import tempfile
import zlib
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple
from unittest import mock

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import audit_result
import console_memory
import run_game
from recorded_games import letters_of, sentence_word
from typed_command_line import CommandLine, Printed

run_game._install_package_shell()
os.environ.setdefault("ROTK4_ASSET_DIR", str(run_game._assets.default_asset_dir()))  # the folder it would find by itself for every name
cartridge_save = importlib.import_module(f"{run_game.PKG}.data.cartridge_save")
structures = importlib.import_module(f"{run_game.PKG}.data.structures")
rng = importlib.import_module(f"{run_game.PKG}.data.rom_rng").rng
localization = importlib.import_module(f"{run_game.PKG}.data.localization")
commands = importlib.import_module(f"{run_game.PKG}.game.commands")
game_loop = importlib.import_module(f"{run_game.PKG}.game.game_loop")
registered_officers = importlib.import_module(f"{run_game.PKG}.game.registered_officers")
scenario_data = importlib.import_module(f"{run_game.PKG}.data.scenario_data")
import panel_text_audit as panels  # noqa: E402

NONE = 0xFFFF
PEOPLE = range(0x125, 0x191)  # 8 new rulers and 100 new officers
RULERS, OFFICERS = 0x124, 0x12C  # before the first one of each
L_AND_R = 0x300
TITLE = "新しくゲームを始める/データをロードする/新武将を登録する"  # what 0x08089D98 draws


class Step(NamedTuple):
    what: str
    answers: str
    marks: str
    end: str
    memory: str


class Session(NamedTuple):
    people: str
    seed: int
    steps: tuple[Step, ...]


# ---- the cartridge a session begins with ------------------------------------------------------------------------------
SIGNS = "王李張趙陳林黄周呉徐孫馬朱胡郭何高梁謝宋唐許韓馮曹田董袁潘于蔡余杜葉程蘇魏呂丁任沈盧姜鍾譚陸金石廖賈夏韋付方白孟熊秦江尹薛閻段雷侯龍史陶賀顧毛万厳武戴莫孔向"
KANA = bytes(range(0xB1, 0xDE))
FACES = {(True, 0): range(250, 256), (True, 1): range(286, 292), (False, 0): range(256, 326), (False, 1): range(292, 322)}  # ruler, woman


class _Lots:
    """Random numbers of the made-up people; the game has no part in them."""

    def __init__(self, seed: int) -> None:
        self.seed = seed

    def below(self, limit: int) -> int:
        self.seed = (self.seed * 69069 + 1) & 0xFFFFFFFF
        return (self.seed >> 8) % limit

    def between(self, low: int, high: int) -> int:
        return low + self.below(high - low + 1)

    def mix(self, row: Iterable[Any]) -> list[Any]:
        rest = list(row)
        return [rest.pop(self.below(len(rest))) for _ in range(len(rest))]


def cartridge_of(people: str) -> bytes:
    """The 64 KiB with the people the text asks for: ``rulers=3 officers=40 women=12 lots=5 o3.age=15 o3.parent=r1``.

    ``women`` counts among the officers.  ``o3`` is the third officer and ``r1`` the first ruler; a parent can also be ``none`` or ``lost`` (nobody has
    that face).  Nothing at all is a cartridge that was never written; ``damaged`` spoils the checksum.
    """
    if not people:
        return b"\xff" * cartridge_save.FLASH_SIZE
    words = dict(word.partition("=")[::2] for word in people.split(" "))
    damaged = words.pop("damaged", None) is not None
    rulers, officers, women, lots = (int(words.pop(name, "0")) for name in ("rulers", "officers", "women", "lots"))
    lot = _Lots(lots)
    ladies = lot.mix([1] * women + [0] * (officers - women))
    who = [f"r{n + 1}" for n in range(rulers)] + [f"o{n + 1}" for n in range(officers)]
    faces = {kind: lot.mix(row) for kind, row in FACES.items()}
    rows: dict[str, dict[str, Any]] = {}
    for number, name in enumerate(who):
        ruler = name[0] == "r"
        woman = int(words.pop(f"{name}.woman", number % 3 == 2 if ruler else ladies[number - rulers]))
        face = faces[ruler, woman].pop()
        if not ruler and not woman and face > 0x11D:
            face += 0x190 - 0x11E
        age = int(words.pop(f"{name}.age", lot.between(20, 49) if ruler else lot.between(1, 49)))
        older = [other for other, row in rows.items() if 16 <= row["age"] - age <= 40 and sum(one["parent"] == other for one in rows.values()) < 5]
        born = older[lot.below(len(older))] if not ruler and older and lot.below(100) < 50 else "none"
        rows[name] = {"woman": woman, "face": face, "age": age, "parent": words.pop(f"{name}.parent", born)}
    if words:
        raise ValueError(f"the cartridge has nobody for {sorted(words)}")

    def family(name: str) -> int:
        parent = rows[name]["parent"]
        return family(parent) if parent in rows else 0x5A + int(name[1:]) if name[0] == "r" else 0x64 + int(name[1:])

    profiles, skills, status = bytearray(), bytearray(), bytearray()
    for name in [f"r{n}" for n in range(1, 9)] + [f"o{n}" for n in range(1, 101)]:
        row = rows.get(name)
        if row is None:
            profiles += bytes(20) + b"\xff" * 4 + bytes(12)
            skills += bytes(4)
            status += bytes(2)
            continue
        ability = [lot.between(10, 99) for _ in range(5)]
        link = rows[row["parent"]]["face"] if row["parent"] in rows else 0x1CC if row["parent"] == "lost" else NONE
        profiles += "".join(SIGNS[lot.below(len(SIGNS))] for _ in range(lot.between(1, 4))).encode("shift_jis").ljust(9, b"\0")
        profiles += bytes(KANA[lot.below(len(KANA))] for _ in range(lot.between(1, 10))).ljust(11, b"\0")
        profiles += row["face"].to_bytes(2, "little") + link.to_bytes(2, "little")
        profiles += bytes(((ability[1] + ability[2]) % 0x96 + 1, 0x59 - row["age"]))
        profiles += (family(name) | lot.below(0x100) << 8).to_bytes(2, "little")
        profiles += (lot.below(0x200) << 3 | row["woman"] << 12).to_bytes(2, "little") + bytes(ability) + b"\0"
        skills += (lot.below(0x10000) << 12 & 0x07FFF000 | lot.below(0x200)).to_bytes(4, "little")
        status += (lot.between(5, 7) << 4 | (0 if name[0] == "r" else 4)).to_bytes(2, "little")
    work = bytearray(cartridge_save._sealed(bytes(profiles + skills + status).ljust(cartridge_save.SECONDARY_BUFFER_SIZE, b"\0")))
    if damaged:
        work[0] ^= 1
    first = cartridge_save.SECONDARY_PAGES[0] * cartridge_save.PAGE_SIZE
    chip = bytearray(b"\xff" * cartridge_save.FLASH_SIZE)
    chip[first:first + len(work)] = work
    return bytes(chip)


# ---- words and numbers of both sides ----------------------------------------------------------------------------------
def crc(*parts: bytes | str) -> int:
    return zlib.crc32(b"\0".join(part.encode() if isinstance(part, str) else part for part in parts))


def plain(text: str) -> str:
    """Words without colours, blanks and line breaks."""
    return re.sub(r"[\s\x00-\x1f]", "", re.sub("\x1b.\\d?", "", text))


def mark(kind: str, shown: str, told: Iterable[str], bounds: Iterable[int], seed: int, memory: bytes) -> str:
    """The four digits of one question."""
    return f"{crc(kind, shown, plain(''.join(told)), ' '.join(map(str, bounds)), f'{seed:08X}', memory) & NONE:04X}"


def changes(text: str) -> list[tuple[str, int, int, bytes]]:
    """``a301+10=05 a1-292+10=06 header+00=C800``: block, record, offset, bytes."""
    rows = [re.fullmatch(r"([a-z_]+)(\d*)-?(\d*)\+(\w+)=(\w+)", word).groups() for word in text.split()]
    return [(block, number, int(offset, 16), bytes.fromhex(raw)) for block, first, last, offset, raw in rows
            for number in range(int(first or 0), int(last or first or 0) + 1)]


# ---- the state of Python ----------------------------------------------------------------------------------------------
def whole_memory(memory: bytes | bytearray | memoryview) -> bytes:
    """The work memory ``0x02000000..0x0203FFFF`` as far as the game uses it."""
    return b"".join(console_memory.blocks(memory).values())


def records_of(state: Any, first: int) -> bytes:
    return b"".join(bytes(officer.gba_runtime_a_raw_record)[:0x14] for officer in state.officers if officer.id >= first)


def extent(what: str, result: str) -> tuple[bool, range]:
    """Whether a game stands in memory, and the officers with a name: at a title without a saved game nobody is shown yet."""
    if what in ("editor", "setup") and result != "started":
        return False, PEOPLE
    return (False, range(0)) if result in ("nothing", "on") else (True, range(1, 0x191))


def names_of(state: Any, whole: bool, officers: range) -> str:
    """The names of the officers and, in a game, of the 21 rulers."""
    names = [commands._gba_message_officer_name_08008034(state, officer).hex() for officer in officers]
    return " ".join(names + ([commands._gba_force_name_08061ccc(state, force) for force in range(21)] if whole else []))


def people_parts(state: Any) -> list[tuple[str, bytes]]:
    """The registered people, the form of the editor, the options, the buffer of the pages 11 and 12, the year with the flags and the scenario."""
    return [
        ("profiles", bytes(state.gba_custom_profile_table_raw)), ("records", records_of(state, PEOPLE[0])),
        ("skills", bytes(state.gba_registered_words_0201bb20_raw)), ("status", bytes(state.gba_registered_halves_0201bcd0_raw)),
        ("form", bytes(state.gba_work_0201bdd0_raw)), ("options", bytes(state.gba_option_bytes_0201c190)), ("buffer", bytes(state.gba_save_work_0200b850_raw)),
        ("calendar", bytes(state.gba_scenario_header_raw)[:2] + bytes(state.gba_global_02013500_raw)[:6]),
    ]


def tables_of(state: Any) -> list[tuple[str, bytes]]:
    """What a start and a load reckon from the records: the contacts ``0x02010BD8``, the sums of the rulers ``0x0200FE8C``, the marks of the cities ``0x0201C44C``."""
    return [("contacts", bytes(state.gba_force_contact_matrix_02010bd8_raw)[:21 * 21]), ("sums", bytes(state.gba_force_summary_table_0200fe8c_raw)[:25 * 0x10]),
            ("marks", bytes(state.gba_city_report_cache_0201c44c_raw)[:43 * 0x10])]


def seen(state: Any) -> list[tuple[str, bytes]]:
    """What only ``start`` and ``look`` compare: the table ``0x0200E278``."""
    return [("events", bytes(state.gba_present_shared_record_table_0200e278_raw)[:0x60])]


def shown_cities(state: Any, coloured: Iterable[Iterable[int]]) -> list[tuple[str, bytes]]:
    """The list ``0x020109CA`` and the lists that ``0x0808A560`` gave to ``0x0801B9F8``, one for every ruler who was asked for."""
    return [("list", bytes(state.gba_sortie_target_list_020109ca_raw)[:0x2C]), ("coloured", b"\xff".join(bytes(cities) for cities in coloured))]


SECTION_NAMES = (
    "header", "cities", "forces", "officers", "seconds", "global", "profiles", "saved", "work1", "work2", "work3", "city_work", "battle_work", "terrain",
    "half1", "half2",
)


def memory_row(sections: Iterable[bytes], people: Iterable[tuple[str, bytes]], names: str, chip: bytes) -> str:
    parts = [*zip(SECTION_NAMES, sections), *people]
    return " ".join(f"{name}={crc(raw):08X}" for name, raw in {**dict(parts), "names": names.encode(), "cartridge": chip}.items())


def astray(state: Any) -> list[str]:
    """What the objects of a loaded game say otherwise than its records, which are the ROM's."""
    header, flags = bytes(state.gba_scenario_header_raw), bytes(state.gba_global_02013500_raw)
    word = lambda raw, at: int.from_bytes(raw[at:at + 2], "little")
    place = lambda byte: -1 if byte == 0xFF else byte
    wrong: list[str] = []

    def hold(what: str, have: Any, want: Any) -> None:
        if have != want:
            wrong.append(f"{what} {have}, not {want}")

    hold("calendar", (state.current_year, state.current_month, state.scenario_id), (word(header, 0), header[2], flags[5] - 1))
    hold("flags", state.runtime_flags_02013500, int.from_bytes(flags[:4], "little"))
    hold("appeared", word(state.gba_global_02013500_raw, 0x580), word(flags, 0x580))
    serving: dict[int, list[int]] = {}
    for officer in state.officers:
        first, second = bytes(officer.gba_runtime_a_raw_record), bytes(officer.gba_runtime_b_raw_record)
        role = first[0x10] & 0x0F
        if role <= 4:
            serving.setdefault(first[0x0A], []).append(officer.id)
        hold(f"officer {officer.id}", (officer.city_id, officer.force_id, officer.is_alive, officer.runtime_flags),
             (place(first[9]), place(first[0x0A]), role != 7, word(second, 8)))
    owners = [commands.gba_city_owner_force_080a8960(state, city.id) for city in state.cities[:43]]
    for city in state.cities[:43]:
        people = list(commands._gba_season_chain(state, city.id))
        hold(f"city {city.id}", (city.force_id, city.stationed_officers), (place(owners[city.id]), people))
    for force in state.forces[:21]:
        cities, head = [number for number, owner in enumerate(owners) if owner == force.id], word(bytes(force.gba_runtime_raw_record), 0)
        terms = [flags[0x36 + force.id * 21 + other] & 0x3F for other in range(21)]
        hold(f"ruler {force.id}", (force.cities, force.officers), (cities, serving.get(force.id, [])))
        hold(f"treaties of {force.id}", [commands.gba_force_alliance_term_08061da0(state, force.id, other) for other in range(21)], terms)
        if 1 <= head <= 0x190:
            hold(f"name of {force.id}", (force.ruler_id, force.name), (head, state.get_officer(head).name))
    return wrong


def end_row(result: str, draws: int, seed: int, told: Iterable[str]) -> str:
    return f"{result} draws={draws} seed={seed:08X} told={crc(plain(''.join(told))):08X}"


# ---- what the ROM's own functions did ----------------------------------------------------------------------------------
KEYBOARDS = {  # every key pressed on the ROM's own keyboards; the longest name and reading they keep
    "name": "signs=1958 crc=04309B15 longest=4",
    "reading": "keys=60 crc=EB3BC285 longest=10",
}
ROM_SESSIONS: dict[str, Session] = {
    "eight": Session(
        "rulers=1 officers=2 lots=93", 0x0000005E, (
            Step(
                "setup",
                "s0 r0 yY r1 yY r2 yY r3 yY r4 yY r5 yY r6 yY r7 yY r8 r3 r9 yY r10 r4 r5 r11 yY r12 yY r13 rE t0 t0 t0 t0 yY",
                "5CA323C1B3DD70B8AD9AEBC751BF6E97419963EB7F30D65B54A0AC72C93F64E83406A6E94D70C0977DC5F2205DFA0CF67B831694E6E7BA820569E21F751CEAD5"
                "8CB24B19C844",
                "started draws=1301 seed=67FB4E4B told=5DEF36E9",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=05C5C76E seconds=FB712353 global=EB5C12E4 profiles=56A01AF8 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=4E0E6496 skills=2FABF9C1 status=BCCBC54C form=79F2067F options=2144DF1C buffer=6D6288B4 "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=26D01C5A cartridge=0CE926DB",
            ),
        ),
    ),
    "places": Session(
        "rulers=4 officers=9 women=3 lots=94", 0x0000005F, (
            Step(
                "setup",
                "s0 r18 l293 yY c2 yY yY m302 yY r18 r18 l294 yY c29 yY yY m306+301+305 yY r19 l296 yY cB c35 yY yY m304+308 yY r18 r20 l295 yY c36 "
                "yY yY m301+303+304+308 yY r19 rE t0 t0 t0 t0 yY",
                "3A0F15DD4B3DF316C87F73CCD362538D65E1B24D1C3542D51CE47E1EE32698AE369D5037E2F2D53E59BDF7D1957968D0D8B52C0986FC3E8AF5CEC0474D7D7EB5"
                "54283604617CEE8232D1DFE323D0BC19DA7E1DD5C1D5",
                "started draws=1754 seed=162CF9DD told=E4980DDB",
                "header=EB208485 cities=96716437 forces=57AF2A4A officers=6EE49C8C seconds=1D524CC2 global=8582146A profiles=5E3CD087 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=252F3F74 skills=B270B88A status=5FA36136 form=79F2067F options=2144DF1C buffer=34FA1C76 "
                "calendar=99180C01 contacts=627C0F33 sums=2B90F003 marks=CA4D50A3 names=08B439CB cartridge=183616B9",
            ),
        ),
    ),
    "one_officer": Session(
        "rulers=2 officers=1 lots=95 o1.age=20 o1.parent=none", 0x00000060, (
            Step(
                "setup",
                "s0 r18 l294 yY c3 yY yY m301 yY r19 l293 yY c41 yY yY rE t0 t0 t0 t0 yY",
                "8588C3D6B76ECBB51646676C4029EF8B78F0913787506D0DB9D669DFA5AA61037D60E2A984CE43656751",
                "started draws=451 seed=0A08C5FF told=97F15DBD",
                "header=2E1F2DE6 cities=093E00C5 forces=06EAE484 officers=C0AD3875 seconds=DD63F65C global=4D8D7312 profiles=2F770E3C "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=8B669B8D skills=3141E99A status=94799867 form=79F2067F options=2144DF1C buffer=4BFE3E4C "
                "calendar=99180C01 contacts=C776D497 sums=E39297CD marks=CA4D50A3 names=557571F0 cartridge=3CD17371",
            ),
        ),
    ),
    "child_ages": Session(
        "rulers=1 officers=7 women=2 lots=96 r1.age=45 o1.parent=r1 o1.age=15 o2.parent=r1 o2.age=16 o3.parent=r1 o3.age=20 o4.parent=r1 o4.age=25 "
        "o5.parent=r1 o5.age=14 o6.parent=none o6.age=14 o7.parent=none o7.age=15", 0x00000061, (
            Step(
                "setup",
                "s0 r18 l293 yY cB c24 yY yY m305 yN yY m306 yN yY m307 yY rE t0 t0 t0 t0 yY",
                "BE9761BCF89B7C0FF073B7F6E1565BB1A04E7E3D338DF859873E57E2C812A57FAE41A0D03F19597E9ED5F5D6",
                "started draws=6506 seed=D7132DDF told=BF231AE1",
                "header=EB208485 cities=DB7201D3 forces=90B3FFA2 officers=8807A62B seconds=D206EC06 global=F0CF3FFE profiles=51EBCAAE "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=C3CC05D3 skills=B4EAC72F status=E37B8AE2 form=79F2067F options=2144DF1C buffer=9C2B3181 "
                "calendar=99180C01 contacts=F5DAC35E sums=E2DC8CF7 marks=CA4D50A3 names=1B6A6839 cartridge=FDD60B19",
            ),
        ),
    ),
    "bands": Session(
        "rulers=6 lots=97 r1.age=29 r2.age=30 r3.age=39 r4.age=40 r5.age=20 r6.age=49", 0x00000062, (
            Step(
                "editor",
                "k0 k1 l293 f3 p100+58+67+62+58 yY yY k0 k1 l294 f3 p60+74+90+69+67 yY yY k0 k1 l295 f3 p56+65+73+100+61 yY yY k0 k1 l296 f3 "
                "p70+76+72+100+72 yY yY k0 k1 l297 f3 p55+55+85+95+55 yY yY k0 k1 l298 f3 p95+65+65+95+65 yY yY kB yY",
                "6A41026D68A4C69143F653BBD6135F5937759E6C83ADC2739661F375D7E0BFCC84199AC3A37831AE51466043086F034E7A662DE75F8A346C66880EA454994D61"
                "0612165FCE53375A5F76C69B08C44D214AB4A816EBBC7067",
                "done draws=867 seed=3893EEC9 told=F68F5DB4",
                "profiles=E50C6547 records=1CA5E157 skills=D5235A0B status=BA3A5443 form=E2DEA40C options=2144DF1C buffer=8BCAD748 "
                "calendar=B0FFA683 names=C7A6B70D cartridge=21BFCEFB",
            ),
        ),
    ),
    "ages": Session(
        "rulers=2 lots=98", 0x00000063, (
            Step(
                "editor",
                "k0 k1 l293 f1 yY a29 p65+84+55+56+85 yY i6 yN f1 yY a30 p61+63+90+73+73 yY i4 i1 yN f1 yY a39 p70+72+62+66+90 yY i5 yN f1 yY a40 "
                "p77+73+70+100+70 yY i6 yY kB yY",
                "6A6E02424D789BE0094867E01B9F0BD21E28DD9C32E055354D9355430151127E26CE895BE6D1E96FF1C972412653DC31E9693A9677606FC6950BE766C567B437"
                "390AB78E",
                "done draws=867 seed=806BC2FE told=ADC32222",
                "profiles=E264C08F records=ED31AF26 skills=AA5ADA85 status=EC7BFC77 form=705B4819 options=2144DF1C buffer=9FB2CFF5 "
                "calendar=B0FFA683 names=014D819F cartridge=3A1D2ACE",
            ),
        ),
    ),
    "seventy_men": Session(
        "rulers=1 officers=75 women=6 lots=99", 0x00000064, (
            Step(
                "editor",
                "k1 k0 n賀 yY v yY a30 t0 yY p34+95+67+99+53 yY i49 i21 i16 i24 i1 i51 i19 i21 i25 i22 i4 i31 i58 i50 i17 i7 i32 i65 i38 i44 i68 i44 "
                "i70 i47 i62 i52 i8 i13 i39 i56 i33 i31 i56 i66 i64 i33 i19 i8 i42 i22 i7 i36 i16 i7 i29 i40 i68 i28 i46 i43 i59 i2 i15 i61 i25 i68 "
                "i16 i27 i6 i50 i14 i52 i20 i62 i70 i5 i57 i21 i7 i61 i7 i26 i32 i21 i13 i5 i18 yN yY k1 k0 n何 yY vｵﾝ yY a26 t0 yY p99+54+47+89+65 "
                "yY i17 yN yY kB yY",
                "57673F4B32A1FF3E267F88BFDA2129E76AF3AE9876754E768A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A85"
                "8A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A85"
                "8A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A858A85073FA79FA3D5CBF9678AAA157787D947"
                "0AEEEE10D9E2363482A970343798995577E6969B",
                "done draws=1385 seed=68835025 told=B06316E5",
                "profiles=30B44B51 records=9BF8F001 skills=35D51745 status=4C464BD0 form=D04C2412 options=2144DF1C buffer=180F0976 "
                "calendar=B0FFA683 names=CE7A6858 cartridge=88C20C44",
            ),
        ),
    ),
    "thirty_women": Session(
        "rulers=1 officers=40 women=29 lots=100", 0x00000065, (
            Step(
                "editor",
                "k1 k0 n魏段 yY vｾﾆﾍｵﾁｽｻｶ yY a35 t1 yY p93+78+28+79+66 yY i15 i10 i7 i4 i21 i27 i20 i22 i11 i22 i28 i29 i9 i13 i26 i13 i8 i14 i3 i13 "
                "i24 i22 i14 i1 i28 i15 i7 i18 i4 i12 i26 i1 i12 i23 i12 i1 i9 i19 i27 i5 i2 yN yY k1 k0 n呉宋韋 yY vﾈﾚﾕﾏｻﾐﾑﾄ yY a12 t1 yY "
                "p99+66+60+59+65 yY i18 yN yY kB yY",
                "E2F38ADFAF7462EBCDCB630BCE1FABA217862CCD62679E8DBBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7"
                "BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA7BBA702B749B8C751AF7DFCD0314FBA7814B876AA237344CF4325"
                "B97C5DBE3969DAAC9C808C9D",
                "done draws=1373 seed=06EA1F4E told=C5162FB9",
                "profiles=8BE9EF17 records=00A13BF6 skills=05D3ED4C status=99C4F851 form=F3309783 options=2144DF1C buffer=0A1E20A2 "
                "calendar=B0FFA683 names=A4BE3BB4 cartridge=679D94A0",
            ),
        ),
    ),
    "six_men": Session(
        "rulers=5 lots=101 r1.woman=0 r2.woman=0 r3.woman=0 r4.woman=0 r5.woman=0", 0x00000066, (
            Step(
                "editor",
                "k0 k0 n呂白厳戴 yY v yY a37 t0 p61+86+60+90+63 yY i5 i2 i6 i5 i5 i2 i4 yY k0 k0 n呉余馬姜 yY vﾝｽﾑ yY a39 t0 p58+69+88+85+55 yY i6 yY kB yY",
                "2AFA42D6480C9685FCC15201A87FC2CD2B6B7F7947153B8C3B8C3B8C3B8C3B8C3B8C433BD92AB106DDB3033A22078CC7ACAC475D571AD888202C5CE0F6622579",
                "done draws=1347 seed=AC7E2CBD told=3ADAC18D",
                "profiles=E2A5343D records=9456996C skills=012008D8 status=9E353B98 form=9CCC5F04 options=2144DF1C buffer=231B89CE "
                "calendar=B0FFA683 names=4382ED8E cartridge=71D283CC",
            ),
        ),
    ),
    "last_child": Session(
        "rulers=2 officers=3 lots=102 r1.age=45 o1.age=20 o1.parent=none o2.age=20 o2.parent=none o3.age=20 o3.parent=r1", 0x00000067, (
            Step(
                "editor",
                "k0 k1 l293 fB yY kB",
                "6C0A04264B1CDB423D975B83",
                "done draws=0 seed=00000067 told=00000000",
                "profiles=C3BE68FB records=9722631A skills=B65CAD0B status=DFC664FB form=64288337 options=2144DF1C buffer=D85E4094 "
                "calendar=B0FFA683 names=21D8CB94 cartridge=E4AA2F4A",
            ),
        ),
    ),
    "two_officers": Session(
        "rulers=1 officers=2 lots=103 o1.age=40 o1.parent=none o2.age=20 o2.parent=o1", 0x00000068, (
            Step(
                "editor",
                "k1 k1 l301 fB yY kB",
                "380A502665CE682AC7066718",
                "done draws=0 seed=00000068 told=00000000",
                "profiles=8A69DA9D records=0DB9CD03 skills=E4826AB6 status=0EC437CB form=AC5FB11C options=2144DF1C buffer=36D3181F "
                "calendar=B0FFA683 names=88549CDF cartridge=D56D9F9E",
            ),
        ),
    ),
    "form_again": Session(
        "rulers=1 officers=2 lots=104", 0x00000069, (
            Step(
                "editor",
                "k1 k0 n唐譚許 yY vｷ yY a11 t1 yY p70+52+54+94+74 yY i29 yY t0 l293 yY kB yY",
                "440C2C206643ABDC4E75E0B53AF955CBD0ABB022CA9ADC0E04639A2E6EACC6F3A6BA2F85",
                "done draws=921 seed=D2EC86F6 told=7F3E8AA1",
                "profiles=CF2BF44A records=BD899CDD skills=BAA34FB2 status=7BAF35D6 form=E1A00ACA options=2144DF1C buffer=41BE2CDA "
                "calendar=B0FFA683 names=8F917119 cartridge=C93AA858",
            ),
            Step(
                "editor",
                "kB",
                "DF1C",
                "done draws=0 seed=D2EC86F6 told=00000000",
                "profiles=CF2BF44A records=BD899CDD skills=BAA34FB2 status=7BAF35D6 form=E9A3E942 options=2144DF1C buffer=41BE2CDA "
                "calendar=B0FFA683 names=8F917119 cartridge=C93AA858",
            ),
            Step(
                "editor",
                "k0 k0 nB kB",
                "DF1CB7304E34B674",
                "done draws=6 seed=0973FBD0 told=64D0D871",
                "profiles=CF2BF44A records=BD899CDD skills=BAA34FB2 status=7BAF35D6 form=E9A3E942 options=2144DF1C buffer=41BE2CDA "
                "calendar=B0FFA683 names=8F917119 cartridge=C93AA858",
            ),
        ),
    ),
    "after_game": Session(
        "rulers=3 officers=8 women=3 lots=105 r1.age=45 r2.age=46 r3.age=47 o1.parent=r1 o1.age=20 o2.parent=r1 o2.age=21 o3.parent=none o3.age=45 "
        "o4.parent=o3 o4.age=22 o5.parent=none o5.age=30 o6.parent=r2 o6.age=25", 0x0000006A, (
            Step(
                "setup",
                "s0 r18 l295 yY c30 yY yY m305 yY rE t0 t0 t0 t0 yY",
                "C4962966EE50653C52E0045F76F6397852631DB60F4B9082F6E5314E74B0",
                "started draws=16 seed=EB51581A told=00000000",
                "header=EB208485 cities=1D8C5889 forces=CE996EF2 officers=A7A46D3C seconds=392044CB global=0299D6FE profiles=A22A4385 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EC6FCEC4 skills=48FD41E9 status=62B05388 form=79F2067F options=2144DF1C buffer=A3DB6A4A "
                "calendar=99180C01 contacts=4D7E4540 sums=2747EF0D marks=CA4D50A3 names=53C551D3 cartridge=6D1EE9B0",
            ),
            Step(
                "editor",
                "k0 k1 l293 f2 yY t0 p70+100+80+70+70 yY i4 i6 yY k1 k1 l303 f2 yY t0 i60 yY t1 l304 l308 l306 l305 l301 l308 l307 l305 l308 l305 "
                "l304 l305 l306 l308 l308 l305 l304 l308 l308 l301 l305 l306 l308 l308 l305 l302 l302 l308 l302 l304 l307 l302 l306 l308 l301 lB yN "
                "yY k1 k1 l303 f4 yY i54 yY k1 k0 n主 yY vﾃｾｹﾙｲｵﾓﾄﾛﾂ yY a22 t0 yY p85+57+69+64+85 yY i7 yN yN f2 yY t0 i60 yY t1 l302 l307 yN f2 yY "
                "t1 i13 yY t1 l301 l306 lB yY t0 lB yY t1 lB yN yY k0 k0 n鍾葉 yY vｳﾄｻﾈｺ yY a40 t1 p66+95+65+65+94 yY i1 yY kB yY",
                "DE87B6ABE5A91D57B2F8113EEBEB99860FB33B03FF59903CF81038559D30DA24A7A6B97463D2FD9FEA7134A7692CAAADA096A1D8F5744FC5C8882B466C55400D"
                "201AB18F109EFADC83B40CC5CDB7CB384D6BD26747BB342005B77F2E748BD48F2EBB1D9E1DD4230CF5ECAC763AC0A2D11A54BAE23D1B5537A578491AFCE23B75"
                "BA1F002868040B1CC6837B99D55905AA3CD440AC7A86857FC95B6A716BF726E8E0F6E2B85D29C5875BCA1AAF0E55CD622187FA70203CA4017E12E05F91CEE081"
                "4611935A0D179C45FB2F656214F3FB2F82E630D658FAC0041E8D8A9B245BBA7311EA756072F5860ECE2D1F418C27",
                "done draws=17400 seed=70C8DEC2 told=0060904D",
                "profiles=1B4D1FFE records=ABA56223 skills=31729EC9 status=0AF68F5D form=72BC0E04 options=2144DF1C buffer=B0BA994B "
                "calendar=B0FFA683 names=9C49FFEA cartridge=A526402F",
            ),
            Step(
                "setup",
                "s3 r10 l295 yY c24 yY yY m305 yY rE t0 t0 t0 t0 yY",
                "A0613AD1BAB0A8ACA79C57FAED1D5DC3CB0B2CA4BDC3220A446D83C663AC",
                "started draws=17 seed=7A5DE8C3 told=00000000",
                "header=51769F1A cities=799AA846 forces=0252FD2C officers=DF568DE4 seconds=DFACF643 global=434F8A34 profiles=1B4D1FFE "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=42C19F9D skills=31729EC9 status=0AF68F5D form=72BC0E04 options=2144DF1C buffer=B0BA994B "
                "calendar=A29C4DE4 contacts=BC39AA46 sums=882C1EDF marks=CA4D50A3 names=DCCB5E32 cartridge=A526402F",
            ),
        ),
    ),
    "face_only": Session(
        "rulers=2 officers=5 women=2 lots=106 r1.age=45 o1.parent=r1 o1.age=20 o2.parent=o3 o2.age=5 o3.parent=none o3.age=40", 0x0000006B, (
            Step(
                "editor",
                "k1 k1 l301 f4 yY i18 yY k1 k1 l303 f4 yY i14 yY k0 k1 l293 f4 yY i5 i1 yY kB yY",
                "36A45E886BBA7258E01D7E9F14F74E6E2642894E231A67396D0ECEE867740F58EFD4193B430E8E8C28B1F63DCE9C4B19",
                "done draws=867 seed=BF2A64A6 told=ADC32222",
                "profiles=7241A2F7 records=F57BA2B0 skills=1E4835C1 status=D30A42E8 form=1C11D913 options=2144DF1C buffer=1A5AA5E9 "
                "calendar=B0FFA683 names=7A4C9742 cartridge=5A595B6F",
            ),
        ),
    ),
    "name_only": Session(
        "rulers=2 officers=3 women=1 lots=107", 0x0000006C, (
            Step(
                "editor",
                "k0 k1 l294 f0 n丁 yY vｼ yY yY kB yY",
                "F39B9BB77B3BA61C801484A54317EDD7C8FBC584835B",
                "done draws=893 seed=4EBBEBF9 told=F68F5DB4",
                "profiles=E57DD32B records=5DAFAB81 skills=FB53ED36 status=99D4338F form=37AFAFB4 options=2144DF1C buffer=0521E86F "
                "calendar=B0FFA683 names=379654AE cartridge=AB566731",
            ),
        ),
    ),
    "numbers_only": Session(
        "rulers=2 officers=3 women=1 lots=108", 0x0000006D, (
            Step(
                "editor",
                "k1 k1 l303 f3 yY p71+79+74+57+48 yY yY kB yY",
                "9288FAA42F72CCBB81196B91EB2DC832BA7664D9",
                "done draws=882 seed=63C081C3 told=F68F5DB4",
                "profiles=07C180DD records=13FF0DCE skills=5B824332 status=F5D57EB7 form=9B668C16 options=2144DF1C buffer=AE6B5D2B "
                "calendar=B0FFA683 names=26EF428E cartridge=90FDB44E",
            ),
            Step(
                "editor",
                "k0 k1 l294 f3 p61+85+65+68+66 yY yY kB yN",
                "3E9C56B078629D3BAA78BA35C630DA9080DC",
                "done draws=434 seed=E2E2F049 told=08A9C33F",
                "profiles=8DD819FC records=13FF0DCE skills=5B824332 status=F5D57EB7 form=3216F6BD options=2144DF1C buffer=AE6B5D2B "
                "calendar=B0FFA683 names=26EF428E cartridge=90FDB44E",
            ),
        ),
    ),
    "parent_ages": Session(
        "rulers=4 officers=6 women=2 lots=109 r1.age=49 r2.age=48 r3.age=24 r4.age=25 o1.parent=none o1.age=49 o2.parent=none o2.age=9 "
        "o3.parent=none o3.age=8 o4.parent=none o4.age=33 o5.parent=none o5.age=20 o6.parent=none o6.age=17", 0x0000006E, (
            Step(
                "editor",
                "k1 k1 l303 f5 yY yY t0 l293 l294 yY k1 k1 l302 f5 yY yY t0 l295 l296 yY k1 k1 l302 f5 yY yY t1 l301 yY k1 k1 l305 f5 yY yY t1 l301 "
                "yY kB yY",
                "991DF131821E1091A74B57BBC9F63256E1B57D32646C0C40B0EC279764EAA98937C4FC903F4CFA1ACCD4A4F84948C0E7DC6FBA9924D4723EFE62B3DEDBF21677"
                "690DEF762F00B14DC61B314560955CB0",
                "done draws=1741 seed=CEFB9BE3 told=65B639AB",
                "profiles=9CEFB0CD records=D9CD1225 skills=F3BB6839 status=0FE418EF form=E65B382F options=2144DF1C buffer=CD136724 "
                "calendar=B0FFA683 names=8C1F1633 cartridge=C3A8C4EE",
            ),
        ),
    ),
    "five_children": Session(
        "rulers=1 officers=7 women=3 lots=110 r1.age=45 o1.parent=r1 o1.age=15 o2.parent=r1 o2.age=16 o3.parent=r1 o3.age=17 o4.parent=r1 o4.age=18 "
        "o5.parent=none o5.age=20 o6.parent=none o6.age=20 o7.parent=none o7.age=20", 0x0000006F, (
            Step(
                "editor",
                "k1 k1 l305 f5 yY yY t0 l293 yY k1 k1 l306 f5 yY yY t0 l293 lB yY tB yY k1 k1 l304 f5 yY yY t0 l293 yY kB yY",
                "1815703951067EB8D84F8D4A1307866D09F7DE25B609B74E233FC40044B5DAF82E7AAB9ACCD55298A6B5DAB8B294B3D340CDDF5D45DFDB927E0C7193CBE8693C",
                "done draws=1306 seed=ED332A2D told=B1F731F5",
                "profiles=137C8671 records=98836B9E skills=27A0F387 status=83672AAD form=FC9DD561 options=2144DF1C buffer=1786634C "
                "calendar=B0FFA683 names=22E8770A cartridge=D239C532",
            ),
        ),
    ),
    "loads": Session(
        "rulers=4 officers=30 women=10 lots=111", 0x00000070, (
            Step(
                "setup",
                "s0 r2 yY r18 l295 yY c35 yY yY m306+327 yY rE t0 t1 t0 t1 yY",
                "9FC00ABF6671BE19845D28B7D9C96608C423A7BA317B79F6C45B5B9298135FB89D37",
                "started draws=2551 seed=62EC7D3B told=5BDADF27",
                "header=EB208485 cities=8AB44884 forces=7C24E801 officers=C45A0D70 seconds=6C4F0C0F global=943EA2B2 profiles=2F88F407 "
                "saved=B2C76C9B work1=CDDDD9C4 work2=E93035F1 work3=E0860232 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=8DB0F655 skills=81EE8495 status=A48D833E form=79F2067F options=385FEE5D buffer=DA808480 "
                "calendar=01DA56A7 contacts=C571281E sums=32C1ADAF marks=CA4D50A3 names=3274C19B cartridge=A990B27B",
            ),
            Step(
                "january 191",
                "",
                "",
                "done draws=257 seed=95830F58 told=00000000",
                "header=D80A4533 cities=5547B492 forces=873126F9 officers=9174C8BC seconds=9340C0D8 global=E3C7C707 profiles=4BC51AD8 "
                "saved=B2C76C9B work1=CDDDD9C4 work2=E93035F1 work3=E0860232 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=08C5FBD5 skills=81EE8495 status=A48D833E form=79F2067F options=385FEE5D buffer=DA808480 "
                "calendar=43FF51DA contacts=C571281E sums=29C55848 marks=CA4D50A3 names=7929B0F5 cartridge=A990B27B",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=95830F58 told=00000000",
                "header=D80A4533 cities=5547B492 forces=873126F9 officers=9174C8BC seconds=9340C0D8 global=E3C7C707 profiles=4BC51AD8 "
                "saved=B2C76C9B work1=CDDDD9C4 work2=E93035F1 work3=E0860232 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=08C5FBD5 skills=81EE8495 status=A48D833E form=79F2067F options=385FEE5D buffer=DA808480 "
                "calendar=43FF51DA contacts=C571281E sums=29C55848 marks=CA4D50A3 names=7929B0F5 cartridge=022B7FB1",
            ),
            Step(
                "setup",
                "s4 r0 yY rE t1 t0 t0 t0 yY",
                "4811EC975B1CFCCA55E117C0D44113EA24EE",
                "started draws=30 seed=24307E2A told=00000000",
                "header=0F02D4EE cities=2A5185AE forces=99C628D7 officers=41DECE47 seconds=9340C0D8 global=457A42F6 profiles=DDC1D998 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=80D7A85E skills=81EE8495 status=A48D833E form=79F2067F options=2086B52B buffer=DA808480 "
                "calendar=A2CDEACE contacts=54B61C95 sums=BB05C75C marks=CA4D50A3 names=66998826 cartridge=022B7FB1",
            ),
            Step(
                "load",
                "yY",
                "C8D8",
                "loaded draws=0 seed=24307E2A told=1D07F446",
                "header=D80A4533 cities=5547B492 forces=873126F9 officers=9174C8BC seconds=9340C0D8 global=05A1865F profiles=4BC51AD8 "
                "saved=B2C76C9B work1=CDDDD9C4 work2=E93035F1 work3=E0860232 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=08C5FBD5 skills=81EE8495 status=A48D833E form=79F2067F options=2086B52B buffer=DA808480 "
                "calendar=1CA00CA5 contacts=C571281E sums=29C55848 marks=CA4D50A3 names=7929B0F5 cartridge=022B7FB1",
            ),
            Step(
                "january 205",
                "",
                "",
                "done draws=302 seed=77BF005C told=00000000",
                "header=FEA4B113 cities=595496DF forces=D10A6411 officers=59431113 seconds=AB012C35 global=9C2D7507 profiles=8DF34912 "
                "saved=B2C76C9B work1=CDDDD9C4 work2=E93035F1 work3=E0860232 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EE4CF267 skills=81EE8495 status=A48D833E form=79F2067F options=2086B52B buffer=DA808480 "
                "calendar=F2D59A48 contacts=C571281E sums=12F58991 marks=CA4D50A3 names=565C3661 cartridge=022B7FB1",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=77BF005C told=00000000",
                "header=FEA4B113 cities=595496DF forces=D10A6411 officers=59431113 seconds=AB012C35 global=53F511F5 profiles=8DF34912 "
                "saved=B2C76C9B work1=CDDDD9C4 work2=E93035F1 work3=E0860232 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EE4CF267 skills=81EE8495 status=A48D833E form=79F2067F options=2086B52B buffer=DA808480 "
                "calendar=AA26C201 contacts=C571281E sums=12F58991 marks=CA4D50A3 names=565C3661 cartridge=67CEC9A6",
            ),
            Step(
                "editor",
                "k1 k1 l301 f2 yY t0 i47 i29 yN yY kB yY",
                "D7FEBFD21A27F3DCCD20220ABA55B17BD71F0268B7E05901",
                "done draws=869 seed=AC136A81 told=ADC32222",
                "profiles=6C661824 records=B6325680 skills=81EE8495 status=CA09AD69 form=B4CB453D options=2086B52B buffer=6E4C8749 "
                "calendar=B0FFA683 names=D1A93C21 cartridge=94891716",
            ),
            Step(
                "load",
                "yY",
                "FA7F",
                "loaded draws=0 seed=AC136A81 told=34E916D7",
                "header=FEA4B113 cities=595496DF forces=D10A6411 officers=59431113 seconds=AB012C35 global=9C2D7507 profiles=8DF34912 "
                "saved=B2C76C9B work1=CDDDD9C4 work2=E93035F1 work3=E0860232 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EE4CF267 skills=81EE8495 status=CA09AD69 form=B4CB453D options=2086B52B buffer=6E4C8749 "
                "calendar=F2D59A48 contacts=C571281E sums=12F58991 marks=CA4D50A3 names=565C3661 cartridge=94891716",
            ),
            Step(
                "january 206",
                "",
                "",
                "done draws=70 seed=6F4972C3 told=00000000",
                "header=D41B107E cities=C4D25882 forces=D10A6411 officers=46DE69E8 seconds=C736B0E9 global=4FC86EB2 profiles=8DF34912 "
                "saved=B2C76C9B work1=CDDDD9C4 work2=E93035F1 work3=E0860232 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=9661F146 skills=81EE8495 status=CA09AD69 form=B4CB453D options=2086B52B buffer=6E4C8749 "
                "calendar=7C5A9DAB contacts=C571281E sums=12F58991 marks=CA4D50A3 names=47478E63 cartridge=94891716",
            ),
            Step(
                "setup",
                "s2 r8 l293 yY c3 yY yY m311+306+326+327 yY rE t0 t0 t1 t0 yY",
                "8DFFA35CB9314D4DE4680FD22897D80502FC4935AB69E9488F2F1CBE91D0",
                "started draws=442 seed=65011881 told=6918D7FD",
                "header=680AA47A cities=FB120B70 forces=9A7C0DA7 officers=310742F6 seconds=C736B0E9 global=551C96E6 profiles=6C661824 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=B87CCA9D skills=81EE8495 status=CA09AD69 form=B4CB453D options=5643EF8A buffer=6E4C8749 "
                "calendar=9AB8DAA8 contacts=E863D6CE sums=3B31590A marks=CA4D50A3 names=2D19A49C cartridge=94891716",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=65011881 told=00000000",
                "header=680AA47A cities=FB120B70 forces=9A7C0DA7 officers=310742F6 seconds=C736B0E9 global=551C96E6 profiles=6C661824 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=B87CCA9D skills=81EE8495 status=CA09AD69 form=B4CB453D options=5643EF8A buffer=6E4C8749 "
                "calendar=9AB8DAA8 contacts=E863D6CE sums=3B31590A marks=CA4D50A3 names=2D19A49C cartridge=5E401C76",
            ),
        ),
    ),
    "left_options": Session(
        "rulers=2 officers=3 lots=112", 0x00000071, (
            Step(
                "setup",
                "s2 r3 yY rE t1 t1 t1 t1 yN sB",
                "1685BF36BC47B6F5FFDDBDFC7E7DEDEC4F7F473D",
                "left draws=0 seed=00000071 told=00000000",
                "profiles=C40EA5B6 records=660B8256 skills=C92E615B status=8140E1E9 form=79F2067F options=4E9AB4FC buffer=3EDFDB9E "
                "calendar=EE290263 names=742A18A4 cartridge=668790CE",
            ),
            Step(
                "setup",
                "s2 r4 yY rE t0 t0 t0 t0 yY",
                "473DCAFCDF7907A0C8848AA54924DAB5B53B",
                "started draws=3 seed=5E8473C4 told=00000000",
                "header=8B5E9F9A cities=4CCD097A forces=A374A3C6 officers=E72EE757 seconds=EB7DB2DA global=D9449C8D profiles=C40EA5B6 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=6E556F3C skills=C92E615B status=8140E1E9 form=79F2067F options=2144DF1C buffer=3EDFDB9E "
                "calendar=5F0CF247 contacts=BD696DDA sums=39BFDE43 marks=CA4D50A3 names=97DB160E cartridge=668790CE",
            ),
        ),
    ),
    "late": Session(
        "rulers=2 officers=12 women=4 lots=113", 0x00000072, (
            Step(
                "setup",
                "s3 r10 l294 yY c24 yY yY m yY rE t0 t0 t0 t0 yY",
                "7681529257BBBD8B12BFE2D9583EC23DF4EDB42ACF1150D836BFF1142D1C",
                "started draws=21 seed=1160710F told=00000000",
                "header=51769F1A cities=50457B9C forces=C53E0EAC officers=AC0F5CE9 seconds=1C76EC68 global=434F8A34 profiles=E684F484 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=31984E90 skills=E49FCC3C status=ED586189 form=79F2067F options=2144DF1C buffer=26B9FE1B "
                "calendar=A29C4DE4 contacts=BC39AA46 sums=8FA8B063 marks=CA4D50A3 names=BD5B2D9C cartridge=CDB1A2AA",
            ),
            Step(
                "january 256",
                "",
                "",
                "done draws=199 seed=E282DD86 told=00000000",
                "header=454142B3 cities=5A88AF79 forces=E3FB4E01 officers=13785A8B seconds=2BCA4115 global=660A37DC profiles=E684F484 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=23076507 skills=E49FCC3C status=ED586189 form=79F2067F options=2144DF1C buffer=26B9FE1B "
                "calendar=02F6304C contacts=BC39AA46 sums=A8DE4A69 marks=CA4D50A3 names=C1AEDDD8 cartridge=CDB1A2AA",
            ),
            Step(
                "january 257",
                "",
                "",
                "done draws=36 seed=E91E3B72 told=00000000",
                "header=5CD42268 cities=D87B0468 forces=E3FB4E01 officers=13785A8B seconds=2BCA4115 global=660A37DC profiles=E684F484 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=23076507 skills=E49FCC3C status=ED586189 form=79F2067F options=2144DF1C buffer=26B9FE1B "
                "calendar=CE5C30D2 contacts=BC39AA46 sums=A8DE4A69 marks=CA4D50A3 names=C1AEDDD8 cartridge=CDB1A2AA",
            ),
            Step(
                "january 300",
                "",
                "",
                "done draws=37 seed=44C54AFF told=00000000",
                "header=6BF1D0E5 cities=B3933895 forces=E3FB4E01 officers=AF7C1B2C seconds=0B5E5893 global=BF2A2570 profiles=E684F484 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=9F0324A0 skills=E49FCC3C status=ED586189 form=79F2067F options=2144DF1C buffer=26B9FE1B "
                "calendar=AC2F4755 contacts=BC39AA46 sums=A8DE4A69 marks=CA4D50A3 names=7141A7CA cartridge=CDB1A2AA",
            ),
        ),
    ),
    "wandering": Session(
        "rulers=3 officers=60 women=20 lots=114", 0x00000073, (
            Step(
                "setup",
                "s0 r2 yY rE t0 t0 t0 t0 yY",
                "28B83AE5562B8E43D6E4492D2F4AE8E17282",
                "started draws=60 seed=5EE03997 told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=336F307A seconds=415174BA global=6EB888D5 profiles=CCECB2F6 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=78A49382 skills=FDE8EA7B status=C0457FE6 form=79F2067F options=2144DF1C buffer=64FABFBE "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=78D79554 cartridge=188659AC",
            ),
            Step(
                "january 216 a293+09=03FF a293+10=4600 b293+08=0000 a294+09=07FF a294+10=4600 b294+08=0000 a295+09=03FF a295+10=4600 b295+08=0000 "
                "a302+09=07FF a302+10=4600 b302+08=0000 a304+09=03FF a304+10=4600 b304+08=0000 a306+09=07FF a306+10=4600 b306+08=0000 a315+09=03FF "
                "a315+10=4600 b315+08=0000 a316+09=07FF a316+10=4600 b316+08=0000 a331+09=03FF a331+10=4600 b331+08=0000 a334+09=07FF a334+10=4600 "
                "b334+08=0000 a341+09=03FF a341+10=4600 b341+08=0000 a344+09=07FF a344+10=4600 b344+08=0000 a350+09=03FF a350+10=4600 b350+08=0000 "
                "c7+56=0003 c3+56=0000",
                "",
                "",
                "done draws=231 seed=0389C58E told=00000000",
                "header=201762B5 cities=D02952CB forces=57893719 officers=FFC05AEA seconds=9FC4D153 global=1C522072 profiles=CCECB2F6 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=C887FB28 skills=FDE8EA7B status=C0457FE6 form=79F2067F options=2144DF1C buffer=64FABFBE "
                "calendar=0113A2DE contacts=3DE8A227 sums=1592ABD7 marks=CA4D50A3 names=265C563C cartridge=188659AC",
            ),
        ),
    ),
    "one_record": Session(
        "rulers=2 officers=12 women=4 lots=115", 0x00000074, (
            Step(
                "setup",
                "s0 r2 yY rE t0 t0 t0 t0 yY",
                "4118BDDAD114097C51DBCE12A8756FDEF5BD",
                "started draws=12 seed=20DE9AF8 told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=A5630F97 seconds=D0287739 global=6EB888D5 profiles=753FA53E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EEA8AC6F skills=AE228E49 status=FD63948C form=79F2067F options=2144DF1C buffer=D3D740E2 "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=FC64C207 cartridge=877B1E20",
            ),
            Step(
                "january 204 a1+10=07 a2-300+10=06 a313-400+10=06",
                "",
                "",
                "done draws=39 seed=847FB5B3 told=00000000",
                "header=0465EA28 cities=46F4C54D forces=4F57F9D2 officers=129ECBF5 seconds=D0287739 global=A212884B profiles=753FA53E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=235D6761 skills=AE228E49 status=FD63948C form=79F2067F options=2144DF1C buffer=D3D740E2 "
                "calendar=F9E29D0F contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=2CE9BB1D cartridge=877B1E20",
            ),
            Step(
                "january 205 a1-300+10=06 a313-399+10=06 a400+10=07",
                "",
                "",
                "done draws=27 seed=3064A8F6 told=00000000",
                "header=1DF08AF3 cities=A8F7B214 forces=4F57F9D2 officers=F53E51C9 seconds=F0BC6EBF global=2C9D8FA8 profiles=753FA53E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=8E7B70DF skills=AE228E49 status=FD63948C form=79F2067F options=2144DF1C buffer=D3D740E2 "
                "calendar=35489D91 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=3176E1A1 cartridge=877B1E20",
            ),
            Step(
                "january 206 a400+10=06",
                "",
                "",
                "done draws=26 seed=51A8572C told=00000000",
                "header=374F2B9E cities=A96223BC forces=4F57F9D2 officers=F53E51C9 seconds=F0BC6EBF global=2C9D8FA8 profiles=753FA53E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=8E7B70DF skills=AE228E49 status=FD63948C form=79F2067F options=2144DF1C buffer=D3D740E2 "
                "calendar=BBC79A72 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=3176E1A1 cartridge=877B1E20",
            ),
        ),
    ),
    "works": Session(
        "rulers=1 officers=4 women=1 lots=116", 0x00000075, (
            Step(
                "setup",
                "s0 r18 l293 yY c2 yY yY m yY rE t0 t0 t0 t0 yY",
                "0C16E181D34E761BEFFC544FF4E1988ED15EE042148A8B43ED242A8F7BCB",
                "started draws=446 seed=FA524F9F told=54E65DDF",
                "header=EB208485 cities=EC30D12A forces=6AA1EAA5 officers=9F2A1CAC seconds=6529C266 global=7A35D91B profiles=D841650A "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=D4E1BF54 skills=101FA7E2 status=227FCE15 form=79F2067F options=2144DF1C buffer=96DC8330 "
                "calendar=99180C01 contacts=406C5743 sums=407AF583 marks=CA4D50A3 names=1EB71E17 cartridge=E1CE4FFA",
            ),
            Step(
                "save f18+2A=05 city_work+00=0102 battle_work+07=05AA terrain+00=1234 half_one+00=0901 half_two+00=03 saved+10=0708",
                "",
                "",
                "done draws=0 seed=FA524F9F told=00000000",
                "header=EB208485 cities=EC30D12A forces=BF658C66 officers=9F2A1CAC seconds=6529C266 global=7A35D91B profiles=D841650A "
                "saved=0DE9ABAA work1=331C070B work2=CECEE288 work3=88AA689F city_work=DDAC0592 battle_work=4451C5DD terrain=10DE4734 "
                "half1=C3A84908 half2=4B0BBE37 records=D4E1BF54 skills=101FA7E2 status=227FCE15 form=79F2067F options=2144DF1C buffer=96DC8330 "
                "calendar=99180C01 contacts=406C5743 sums=407AF583 marks=CA4D50A3 names=1EB71E17 cartridge=6459DC70",
            ),
            Step(
                "setup",
                "s2 r5 yY rE t0 t0 t0 t0 yY",
                "AAA507C6295C52A1F1226EEB088CCF27763C",
                "started draws=4 seed=FB1646BB told=00000000",
                "header=8B5E9F9A cities=4CCD097A forces=A374A3C6 officers=208D4CA9 seconds=2DC44EAD global=00833A1E profiles=D841650A "
                "saved=0DE9ABAA work1=331C070B work2=CECEE288 work3=88AA689F city_work=DDAC0592 battle_work=4451C5DD terrain=10DE4734 "
                "half1=C3A84908 half2=4B0BBE37 records=A9F6C4C2 skills=101FA7E2 status=227FCE15 form=79F2067F options=2144DF1C buffer=96DC8330 "
                "calendar=5F0CF247 contacts=BD696DDA sums=39BFDE43 marks=CA4D50A3 names=50782B82 cartridge=6459DC70",
            ),
            Step(
                "load terrain+00=0000 half_one+00=0000 half_two+00=00 city_work+00=0000 battle_work+07=0000 saved+10=0000",
                "yY",
                "3B7B",
                "loaded draws=0 seed=FB1646BB told=64543FEA",
                "header=EB208485 cities=EC30D12A forces=BF658C66 officers=9F2A1CAC seconds=6529C266 global=9E102927 profiles=D841650A "
                "saved=0DE9ABAA work1=331C070B work2=CECEE288 work3=88AA689F city_work=DDAC0592 battle_work=4451C5DD terrain=10DE4734 "
                "half1=C3A84908 half2=4B0BBE37 records=D4E1BF54 skills=101FA7E2 status=227FCE15 form=79F2067F options=2144DF1C buffer=96DC8330 "
                "calendar=D8F745A6 contacts=406C5743 sums=407AF583 marks=CA4D50A3 names=1EB71E17 cartridge=6459DC70",
            ),
            Step(
                "setup",
                "s5 r1 yY rE t0 t0 t0 t0 yY",
                "A50C014308F91C5B54A6CB6FAD086AA3DEE3",
                "started draws=4 seed=12589397 told=00000000",
                "header=E84237F5 cities=98ED02A0 forces=01EA065D officers=12CC97C0 seconds=6529C266 global=C0383E37 profiles=D841650A "
                "saved=0DE9ABAA work1=331C070B work2=CECEE288 work3=88AA689F city_work=DDAC0592 battle_work=4451C5DD terrain=10DE4734 "
                "half1=C3A84908 half2=4B0BBE37 records=23FBBF95 skills=101FA7E2 status=227FCE15 form=79F2067F options=2144DF1C buffer=96DC8330 "
                "calendar=943563E3 contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 names=53DB7394 cartridge=6459DC70",
            ),
        ),
    ),
    "gift_1": Session(
        "rulers=1 officers=2 lots=117", 0x51D2317F, (
            Step(
                "editor",
                "k1 k0 n主人公 yY vｱ yY a20 t0 yY p55+99+61+77+74 yY i26 yN yY kB yY",
                "238F4BA37F86B21931DD9F1DF87E14EA298CA0E354D5384FB94F079A05D98894",
                "done draws=900 seed=3E6B231B told=7F3E8AA1",
                "profiles=F0D73D3A records=32777CD0 skills=05DA7255 status=72383EEB form=9FAA3823 options=2144DF1C buffer=262D24D2 "
                "calendar=B0FFA683 names=AD14BE40 cartridge=8B085048",
            ),
        ),
    ),
    "gift_2": Session(
        "rulers=1 officers=2 lots=117", 0x80E4C4AC, (
            Step(
                "editor",
                "k1 k0 n主人公 yY vｱ yY a20 t0 yY p54+99+59+73+74 yY i21 yN yY kB yY",
                "8A17E23B54FD99620D4FA38F6DD78143EED060043E0B021403936C530ED2A20F",
                "done draws=918 seed=69570D06 told=7F3E8AA1",
                "profiles=647180F5 records=D0B829B7 skills=B4A03A63 status=72383EEB form=F38A77DA options=2144DF1C buffer=3141A20C "
                "calendar=B0FFA683 names=AD14BE40 cartridge=75838DD5",
            ),
        ),
    ),
    "gift_3": Session(
        "rulers=1 officers=2 lots=117", 0xE60EAD76, (
            Step(
                "editor",
                "k1 k0 n主人公 yY vｱ yY a20 t0 yY p45+99+83+86+58 yY i3 yN yY kB yY",
                "F4C09CECB56378FC5B6AF5AA86A46A304E4874C205EC3404E20BBD751A9E2F9B",
                "done draws=908 seed=F7E896DA told=7F3E8AA1",
                "profiles=85F892A8 records=BF1B9631 skills=84CDA041 status=BBF466CE form=3A102E32 options=2144DF1C buffer=C0AEE846 "
                "calendar=B0FFA683 names=AD14BE40 cartridge=4636503A",
            ),
        ),
    ),
    "gift_4": Session(
        "rulers=1 officers=2 lots=117", 0x7DD27692, (
            Step(
                "editor",
                "k1 k0 n主人公 yY vｱ yY a20 t0 yY p63+99+94+68+66 yY i26 yN yY kB yY",
                "E0F788DB8E6843F76170CFB047F6AB62FC6F4D23972AE9B368B32372136BC383",
                "done draws=911 seed=31D3F70D told=7F3E8AA1",
                "profiles=1C202D6F records=ABBF1635 skills=09B6A1DB status=72383EEB form=EFD95E57 options=2144DF1C buffer=0EA94FAA "
                "calendar=B0FFA683 names=AD14BE40 cartridge=AA3EF952",
            ),
        ),
    ),
    "gift_5": Session(
        "rulers=1 officers=2 lots=117", 0x4A13F5EC, (
            Step(
                "editor",
                "k1 k0 n主人公 yY vｱ yY a20 t0 yY p73+99+66+54+60 yY i3 yN yY kB yY",
                "4B9023BCCE1A0385B1141FD40DD6E1427B059878E42F684DBE42D0B8B66D01D4",
                "done draws=901 seed=D8C8A0B1 told=7F3E8AA1",
                "profiles=A484B2C9 records=1F398633 skills=97AFAAD5 status=72383EEB form=FA8E4C12 options=2144DF1C buffer=2DB5D714 "
                "calendar=B0FFA683 names=AD14BE40 cartridge=28D1505E",
            ),
        ),
    ),
    "gift_6": Session(
        "rulers=1 officers=2 lots=117", 0x76AE99B4, (
            Step(
                "editor",
                "k1 k0 n主人公 yY vｱ yY a20 t0 yY p64+99+70+79+45 yY i27 yN yY kB yY",
                "046D6C41D9C914564065EEA581756DE147D551AFC257C461B3E011473CE32D51",
                "done draws=909 seed=5886D891 told=7F3E8AA1",
                "profiles=723F533B records=6FCF935F skills=DA6B9898 status=F31DD0C5 form=910010D9 options=2144DF1C buffer=27B9E356 "
                "calendar=B0FFA683 names=AD14BE40 cartridge=1C2F3BB0",
            ),
        ),
    ),
    "gift_7": Session(
        "rulers=1 officers=2 lots=117", 0x1AC37B5B, (
            Step(
                "editor",
                "k1 k0 n主人公 yY vｱ yY a20 t0 yY p60+99+91+53+56 yY i26 yN yY kB yY",
                "C013A83F0583C81C39CC970C546FB8FBB902A30796CEFF1C7E1C1C7962F4C2D6",
                "done draws=906 seed=B3F54589 told=7F3E8AA1",
                "profiles=133CFD0D records=7B3F7300 skills=0AD2C251 status=72383EEB form=74AED25E options=2144DF1C buffer=65679557 "
                "calendar=B0FFA683 names=AD14BE40 cartridge=0E70AC06",
            ),
        ),
    ),
    "sum_250": Session(
        "rulers=1 officers=2 lots=117", 0xE0E95624, (
            Step(
                "editor",
                "k1 k0 n王 yY vｱ yY a20 t0 yY p52+99+50+71+48 yY i24 yN yY kB yY",
                "486D2041B6517BCE024DAC8D2D56C1C2D60F1BEE48B3DDF52AF3B92DB84B5354",
                "done draws=910 seed=4E323AE6 told=7F3E8AA1",
                "profiles=FDED3B21 records=4373B02A skills=A71467B1 status=BBF466CE form=220720A0 options=2144DF1C buffer=409785C0 "
                "calendar=B0FFA683 names=4A7812FD cartridge=0EE2E7A7",
            ),
        ),
    ),
    "sum_300": Session(
        "rulers=1 officers=2 lots=117", 0x5400CF89, (
            Step(
                "editor",
                "k1 k0 n王 yY vｱ yY a20 t0 yY p68+93+93+55+61 yY i24 yN yY kB yY",
                "B181D9ADEB0F2690D79579556FEF837B0804B921B7C7122BE52D7B010E963FB3",
                "done draws=903 seed=88903E28 told=7F3E8AA1",
                "profiles=AC37E87D records=3EFD8F6C skills=1FAFE6EA status=72383EEB form=6E9C9DC6 options=2144DF1C buffer=A7D906BD "
                "calendar=B0FFA683 names=4A7812FD cartridge=C7757C0D",
            ),
        ),
    ),
    "sum_301": Session(
        "rulers=1 officers=2 lots=117", 0xB30B8308, (
            Step(
                "editor",
                "k1 k0 n王 yY vｱ yY a20 t0 yY p66+60+94+70+45 yY i24 yN yY kB yY",
                "37955FB92454E9CB070FA9CF0E62E2F651D39F46C3C9D04C274AA137BE232C30",
                "done draws=902 seed=FB79D5D2 told=7F3E8AA1",
                "profiles=66AD8E2D records=4E086A9C skills=7C0D77E5 status=72383EEB form=86E4E450 options=2144DF1C buffer=B0050AC0 "
                "calendar=B0FFA683 names=4A7812FD cartridge=F1606360",
            ),
        ),
    ),
    "used": Session(
        "rulers=3 officers=14 women=5 lots=118 r1.age=45 o1.parent=r1 o1.age=17 o2.parent=r1 o2.age=9", 0x00000078, (
            Step(
                "setup a293-400+00=2B01 a293-400+04=01000000 a293-400+08=3204 a293-400+0A=02 a293-400+0F=10 a293-400+13=01 b293-400+00=00 "
                "b293-400+04=03 b293-400+08=0102 b293-400+10=05060708",
                "s0 r18 l293 yY c29 yY yY m yY rE t0 t0 t0 t0 yY",
                "E63F7B82947309792985B4BDCF35D3B308A8502119588691E0F6275D5ECE",
                "started draws=887 seed=A91071E3 told=F1BFC415",
                "header=EB208485 cities=0DBD63AB forces=E2B21D66 officers=CC72B1EC seconds=BEC7F1A3 global=63FDC55B profiles=E513680B "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=87B91214 skills=84B78F9C status=3566FA61 form=79F2067F options=2144DF1C buffer=3ADA8393 "
                "calendar=99180C01 contacts=4D7E4540 sums=012D4B8A marks=CA4D50A3 names=329F6D4D cartridge=1D86F4E7",
            ),
            Step(
                "january 190",
                "",
                "",
                "done draws=50 seed=168B52E9 told=00000000",
                "header=C19F25E8 cities=43F750FF forces=F3331D7C officers=D5479B54 seconds=213A9032 global=1F46F470 profiles=E513680B "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=7A6C8778 skills=84B78F9C status=3566FA61 form=79F2067F options=2144DF1C buffer=3ADA8393 "
                "calendar=17970BE2 contacts=4D7E4540 sums=E63C2EA4 marks=CA4D50A3 names=0B1E49A3 cartridge=1D86F4E7",
            ),
            Step(
                "editor a293-400+00=2B01 a293-400+04=01000000 a293-400+08=3204 a293-400+0A=02 a293-400+0F=10 a293-400+13=01 b293-400+00=00 "
                "b293-400+04=03 b293-400+08=0102 b293-400+10=05060708",
                "k1 k1 l302 f0 n盧石唐 yY v yY yY k0 k1 l294 f0 n丁高魏 yY vﾃｾ yY yY kB yY",
                "138E7BA206E5A27522342685865B289B33A89C47F46B8DA21600C869CCD888E026202D4081ED7900",
                "done draws=915 seed=6BB2454C told=F68F5DB4",
                "profiles=60DC39C2 records=446E03A4 skills=5BA220AA status=5C1FC8D5 form=55E16C38 options=2144DF1C buffer=9FDE9249 "
                "calendar=B0FFA683 names=985C6EF2 cartridge=9A9C2178",
            ),
            Step(
                "setup a293-400+00=2B01 a293-400+04=01000000 a293-400+08=3204 a293-400+0A=02 a293-400+0F=10 a293-400+13=01 b293-400+00=00 "
                "b293-400+04=03 b293-400+08=0102 b293-400+10=05060708",
                "s1 r16 l295 yY c14 yY yY m313 yY r17 l293 yY c19 yY yY m302+309+312 yY r18 l294 yY c30 yY yY m311 yY rE t1 t1 t1 t1 yY",
                "B3A5F38E9B2A4733EB56BFF54234C76947B5E00EEA3C2D2ADC07CAB2F157BF0962DC9C0857E0066929B2CF947E05D88E6BDDE0C03ABB789ABB1B288A91CB",
                "started draws=4834 seed=7058D04A told=F209417D",
                "header=48D80FAB cities=8C348592 forces=DA73F5CF officers=AB38337D seconds=6F1860AC global=341CFBB7 profiles=DFC85043 "
                "saved=B2C76C9B work1=118BE736 work2=88CA21D9 work3=0818E727 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=51C2FF10 skills=5BA220AA status=5C1FC8D5 form=55E16C38 options=4E9AB4FC buffer=9FDE9249 "
                "calendar=C4442EA3 contacts=E574D6FC sums=C05A8FF4 marks=CA4D50A3 names=FE57C2E6 cartridge=9A9C2178",
            ),
            Step(
                "january 196 a301-303+10=4800",
                "",
                "",
                "done draws=72 seed=38A93D62 told=00000000",
                "header=1DA74D71 cities=C7805AE2 forces=DA73F5CF officers=595FE670 seconds=643A89A2 global=48A7CA9C profiles=DFC85043 "
                "saved=B2C76C9B work1=118BE736 work2=88CA21D9 work3=0818E727 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EACF1837 skills=5BA220AA status=5C1FC8D5 form=55E16C38 options=4E9AB4FC buffer=9FDE9249 "
                "calendar=022B2724 contacts=E574D6FC sums=C05A8FF4 marks=CA4D50A3 names=F2CE3B44 cartridge=9A9C2178",
            ),
        ),
    ),
    "marching": Session(
        "rulers=3 officers=60 women=20 lots=119", 0x00000079, (
            Step(
                "setup",
                "s0 r2 yY r18 l294 yY c36 yY yY m322+350 yY r19 l293 yY c29 yY yY m335+320+302 yY rE t0 t0 t0 t0 yY",
                "54D13941558F8DE77E2A330A5BDD67CD8491C020F93B6CD6B7808B56735831BA73D71818541769F0B0752FBC49DB8E703352",
                "started draws=1373 seed=3471A592 told=94CEED24",
                "header=2E1F2DE6 cities=DCC2CD9A forces=DC24EB87 officers=D7263DEB seconds=AB8A8736 global=63070E3E profiles=646CDE51 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=9CED9E13 skills=ED459793 status=BC93D910 form=79F2067F options=2144DF1C buffer=4BA90B04 "
                "calendar=99180C01 contacts=5C7834BC sums=69953C51 marks=CA4D50A3 names=3770A054 cartridge=3157EE2D",
            ),
            Step(
                "january 195 f0-20+2A=05",
                "",
                "",
                "done draws=141 seed=7799DA37 told=00000000",
                "header=A24F5C72 cities=7A6011AC forces=6F3D6168 officers=7B881F6E seconds=DE052147 global=027AC2B7 profiles=646CDE51 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=970F4C9C skills=ED459793 status=BC93D910 form=79F2067F options=2144DF1C buffer=4BA90B04 "
                "calendar=20C28FA3 contacts=5C7834BC sums=4C1B6635 marks=CA4D50A3 names=2927D90A cartridge=3157EE2D",
            ),
            Step(
                "january 199 f0-20+2A=FF a1-120+0A=FF",
                "",
                "",
                "done draws=914 seed=DA856BFD told=A9367FAA",
                "header=C41ADF1E cities=29AE7AE7 forces=EA9E901B officers=E57016AF seconds=19049F3E global=F04EF47F profiles=646CDE51 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=55078570 skills=ED459793 status=BC93D910 form=79F2067F options=2144DF1C buffer=4BA90B04 "
                "calendar=A4888159 contacts=5C7834BC sums=F3831DC3 marks=CA4D50A3 names=5E526541 cartridge=3157EE2D",
            ),
            Step(
                "january 203",
                "",
                "",
                "done draws=57 seed=318C0F5A told=00000000",
                "header=6EE45AAA cities=6EACC83D forces=123F8A22 officers=E1A887BA seconds=B0E0A7D6 global=222CB24D profiles=646CDE51 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=37138003 skills=ED459793 status=BC93D910 form=79F2067F options=2144DF1C buffer=4BA90B04 "
                "calendar=F3279416 contacts=5C7834BC sums=50C64E5A marks=CA4D50A3 names=8DC3DDA5 cartridge=3157EE2D",
            ),
        ),
    ),
    "last_place": Session(
        "rulers=1 officers=6 women=2 lots=120 o1.age=14 o2.age=13 o3.age=12 o1.parent=none o2.parent=none o3.parent=none", 0x0000007A, (
            Step(
                "setup",
                "s0 r2 yY rE t0 t0 t0 t0 yY",
                "324D282E44E09C88C42F5BE63D81FA2A6049",
                "started draws=6 seed=B9210934 told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=A135B8D5 seconds=B31E4594 global=6EB888D5 profiles=78C1618B "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EAFE1B2D skills=C854C932 status=5E63DAC5 form=79F2067F options=2144DF1C buffer=C9F3D304 "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=032A9630 cartridge=1054618A",
            ),
            Step(
                "january 190 a1+10=07 a2-300+10=06 a304-400+10=06",
                "",
                "",
                "done draws=28 seed=80460EE8 told=00000000",
                "header=22CB1E08 cities=F19A24FA forces=4F57F9D2 officers=E6B4D480 seconds=B31E4594 global=A212884B profiles=78C1618B "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=ACFC2088 skills=C854C932 status=5E63DAC5 form=79F2067F options=2144DF1C buffer=C9F3D304 "
                "calendar=17970BE2 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=12E63454 cartridge=1054618A",
            ),
            Step(
                "january 191 a1-301+10=06 a303-399+10=06 a400+10=07 a303+10=48",
                "",
                "",
                "done draws=28 seed=7338AB5C told=00000000",
                "header=3B5E7ED3 cities=B8F2740D forces=4F57F9D2 officers=E0E33622 seconds=938A5C12 global=2C9D8FA8 profiles=78C1618B "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=6B2F3293 skills=C854C932 status=5E63DAC5 form=79F2067F options=2144DF1C buffer=C9F3D304 "
                "calendar=DB3D0B7C contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=96BD164E cartridge=1054618A",
            ),
            Step(
                "january 192 a1-302+10=06 a304-400+10=06 a303+10=48",
                "",
                "",
                "done draws=26 seed=44926542 told=00000000",
                "header=AE9B6F9C cities=EA7C293A forces=4F57F9D2 officers=CD8B7774 seconds=938A5C12 global=2C9D8FA8 profiles=78C1618B "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=464773C5 skills=C854C932 status=5E63DAC5 form=79F2067F options=2144DF1C buffer=C9F3D304 "
                "calendar=AE4D8840 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=96BD164E cartridge=1054618A",
            ),
        ),
    ),
    "apart": Session(
        "rulers=2 officers=6 women=2 lots=121", 0x0000007B, (
            Step(
                "setup",
                "s3 r10 l294 yY c13 yY yY m301 yY rE t0 t0 t0 t0 yY",
                "B99209830CAAF191BE7241039F638D62748E02F7F0D96F100977CEDC924A",
                "started draws=448 seed=B4919EBB told=93B3D66B",
                "header=51769F1A cities=AC2B50B4 forces=088D2A3B officers=CA4091B7 seconds=7F40DEC5 global=20E1DA6B profiles=CD6D8249 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=57D783CE skills=E3EA6A60 status=1E227CB4 form=79F2067F options=2144DF1C buffer=C9026801 "
                "calendar=A29C4DE4 contacts=A3E4361C sums=45555827 marks=CA4D50A3 names=0269DAA9 cartridge=B1916EE9",
            ),
            Step(
                "january 256 f0-20+2A=05 a18+09=05 a20+09=06 a28+09=07 a52+09=08 a63+09=09 a82+09=0A a105+09=0B a115+09=0C a123+09=0D a127+09=0E "
                "a134+09=0F a140+09=10 a193+09=11",
                "",
                "",
                "done draws=193 seed=9907CE18 told=00000000",
                "header=454142B3 cities=BCAC6770 forces=63B83CC9 officers=2ADE5728 seconds=F9755F46 global=05A46783 profiles=CD6D8249 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=A1F9C3B6 skills=E3EA6A60 status=1E227CB4 form=79F2067F options=2144DF1C buffer=C9026801 "
                "calendar=02F6304C contacts=A3E4361C sums=6223A22D marks=CA4D50A3 names=7B159952 cartridge=B1916EE9",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=9907CE18 told=00000000",
                "header=454142B3 cities=BCAC6770 forces=63B83CC9 officers=2ADE5728 seconds=F9755F46 global=05A46783 profiles=CD6D8249 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=A1F9C3B6 skills=E3EA6A60 status=1E227CB4 form=79F2067F options=2144DF1C buffer=C9026801 "
                "calendar=02F6304C contacts=A3E4361C sums=6223A22D marks=CA4D50A3 names=7B159952 cartridge=AF30755C",
            ),
            Step(
                "load",
                "yY",
                "E611",
                "loaded draws=0 seed=9907CE18 told=A1233EB6",
                "header=454142B3 cities=BCAC6770 forces=63B83CC9 officers=2ADE5728 seconds=F9755F46 global=93B95602 profiles=CD6D8249 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=A1F9C3B6 skills=E3EA6A60 status=1E227CB4 form=79F2067F options=2144DF1C buffer=C9026801 "
                "calendar=431979EB contacts=A3E4361C sums=6223A22D marks=CA4D50A3 names=7B159952 cartridge=AF30755C",
            ),
        ),
    ),
    "last_parent": Session(
        "rulers=1 officers=100 women=30 lots=122 o100.age=49 o100.parent=none o3.parent=o100 o3.age=13 o4.parent=o100 o4.age=12", 0x0000007C, (
            Step(
                "setup",
                "s0 r2 yY rE t0 t0 t0 t0 yY",
                "4DBBCFD6A3187B7023D7BC1EDA791DD287B1",
                "started draws=100 seed=08742F88 told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=088EFEEE seconds=A8B29D58 global=6EB888D5 profiles=20BC8E9A "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=43455D16 skills=3277AD51 status=2AB9DFA2 form=79F2067F options=2144DF1C buffer=AB548A49 "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=BF6527F7 cartridge=2A873432",
            ),
            Step(
                "january 191",
                "",
                "",
                "done draws=132 seed=D2FD7DB4 told=00000000",
                "header=3B5E7ED3 cities=C6DE1A89 forces=8D07B199 officers=09AE4BB0 seconds=57BD518F global=1941ED60 profiles=20BC8E9A "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=9725B170 skills=3277AD51 status=2AB9DFA2 form=79F2067F options=2144DF1C buffer=AB548A49 "
                "calendar=DB3D0B7C contacts=3DE8A227 sums=40E7BED6 marks=CA4D50A3 names=8A67F6C0 cartridge=2A873432",
            ),
            Step(
                "january 192",
                "",
                "",
                "done draws=41 seed=76468875 told=00000000",
                "header=AE9B6F9C cities=3430720D forces=8D07B199 officers=39C421DE seconds=9401CC0B global=0CCBFF52 profiles=20BC8E9A "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=51E30F40 skills=3277AD51 status=2AB9DFA2 form=79F2067F options=2144DF1C buffer=AB548A49 "
                "calendar=AE4D8840 contacts=3DE8A227 sums=40E7BED6 marks=CA4D50A3 names=73066C7B cartridge=2A873432",
            ),
        ),
    ),
    "gifted_hero": Session(
        "rulers=2 officers=3 women=1 lots=81", 0x28834B4D, (
            Step(
                "editor",
                "k1 k0 n主人公 yY vﾄﾏﾇﾖｾﾑｹﾃｹｷ yY a17 t0 yY p79+47+89+62+85 yY i1 yN yY kB yY",
                "A3C0CBECB9F1746ED38D7D4D4EDA642868844AC6EEDFF4ADC534C52E49339BF8",
                "done draws=919 seed=40C12D2C told=7F3E8AA1",
                "profiles=B610F946 records=79C7E2E3 skills=049DB65B status=C38A5083 form=7D00F127 options=2144DF1C buffer=4E7EE6F0 "
                "calendar=B0FFA683 names=B98BC121 cartridge=4AB5140D",
            ),
        ),
    ),
    "clear": Session(
        "rulers=4 officers=20 women=5 lots=82", 0x00000052, (
            Step(
                "editor L+R",
                "t0",
                "ECAE",
                "done draws=0 seed=00000052 told=00000000",
                "profiles=900E08F2 records=B11AF73D skills=DA1D8E4A status=8CB0A653 form=79F2067F options=2144DF1C buffer=1C696913 "
                "calendar=FD0C65F5 names=FD75D452 cartridge=B77E1280",
            ),
            Step(
                "editor",
                "k0 k1 k1 k1 kB",
                "F75B9F77FD4A23BBED1C",
                "done draws=866 seed=04426040 told=F7759739",
                "profiles=900E08F2 records=576BA16E skills=B71A2694 status=84957F6D form=79F2067F options=2144DF1C buffer=1C696913 "
                "calendar=B0FFA683 names=18C05412 cartridge=B77E1280",
            ),
        ),
    ),
    "clear_cancel": Session(
        "rulers=2 officers=9 women=5 lots=84", 0x00000054, (
            Step(
                "editor L+R",
                "tB kB",
                "00BC09DA",
                "done draws=0 seed=00000054 told=00000000",
                "profiles=1A466030 records=A9690706 skills=2515E6CE status=3D52CE2F form=79F2067F options=2144DF1C buffer=C84B6A1A "
                "calendar=B0FFA683 names=356C001B cartridge=391E3DCE",
            ),
        ),
    ),
    "spoiled": Session(
        "rulers=2 officers=5 women=1 lots=123", 0x0000007D, (
            Step(
                "setup",
                "s1 r3 yY rE t0 t0 t0 t0 yY",
                "03622246425221A9A2A23D6B5B0C9CA75E69",
                "started draws=5 seed=1B6ADCBE told=00000000",
                "header=B65545CA cities=A3C96A3F forces=93801BD7 officers=1FA4DD17 seconds=3F0D9AB6 global=44BF3B8A profiles=917721FA "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=6EA65E66 skills=C30B482F status=77C4FD48 form=79F2067F options=2144DF1C buffer=B27088F8 "
                "calendar=7561DE87 contacts=66EE71F1 sums=93155183 marks=CA4D50A3 names=C01C1439 cartridge=09A16A5E",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=1B6ADCBE told=00000000",
                "header=B65545CA cities=A3C96A3F forces=93801BD7 officers=1FA4DD17 seconds=3F0D9AB6 global=44BF3B8A profiles=917721FA "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=6EA65E66 skills=C30B482F status=77C4FD48 form=79F2067F options=2144DF1C buffer=B27088F8 "
                "calendar=7561DE87 contacts=66EE71F1 sums=93155183 marks=CA4D50A3 names=C01C1439 cartridge=AADF6717",
            ),
            Step(
                "load",
                "yN",
                "0424",
                "nothing draws=0 seed=1B6ADCBE told=57262F26",
                "profiles=917721FA records=6EA65E66 skills=C30B482F status=77C4FD48 form=79F2067F options=2144DF1C buffer=B27088F8 "
                "calendar=C58F25BF names=00000000 cartridge=AADF6717",
            ),
            Step(
                "load",
                "yY",
                "0424",
                "loaded draws=0 seed=1B6ADCBE told=57262F26",
                "header=B65545CA cities=A3C96A3F forces=93801BD7 officers=1FA4DD17 seconds=3F0D9AB6 global=A2D97AD2 profiles=917721FA "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=6EA65E66 skills=C30B482F status=77C4FD48 form=79F2067F options=2144DF1C buffer=B27088F8 "
                "calendar=2A3E83F8 contacts=66EE71F1 sums=93155183 marks=CA4D50A3 names=C01C1439 cartridge=AADF6717",
            ),
            Step(
                "load chip+2010=5A",
                "yY",
                "0424",
                "nothing draws=433 seed=7DB0A86F told=FFBDE476",
                "profiles=917721FA records=6EA65E66 skills=C30B482F status=77C4FD48 form=79F2067F options=2144DF1C buffer=B27088F8 "
                "calendar=C58F25BF names=00000000 cartridge=4C931D9F",
            ),
            Step(
                "load chip+AFF8=00000000",
                "",
                "",
                "nothing draws=433 seed=DB51128C told=A7820275",
                "profiles=917721FA records=6EA65E66 skills=C30B482F status=77C4FD48 form=79F2067F options=2144DF1C buffer=B27088F8 "
                "calendar=C58F25BF names=00000000 cartridge=765C0E15",
            ),
        ),
    ),
    "loyal": Session(
        "rulers=1 officers=5 women=1 lots=124", 0x0000007E, (
            Step(
                "setup",
                "s0 r2 yY rE t0 t0 t0 t0 yY",
                "B21B918DFD43252B7D8CE24584224389D9EA",
                "started draws=5 seed=070C24FB told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=6E57D856 seconds=77E0167D global=6EB888D5 profiles=A45AB7D0 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=259C7BAE skills=3D125B86 status=5499BCD3 form=79F2067F options=2144DF1C buffer=A6D57D2D "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=CEBBA5E0 cartridge=53B9A489",
            ),
            Step(
                "january 190 c0-42+1E=62 a22-300+08=62 b1-100+00=03 b101-150+00=04 b151-200+00=05 b201-300+00=06",
                "",
                "",
                "done draws=101 seed=7C269FE4 told=00000000",
                "header=22CB1E08 cities=B3E262E8 forces=5ED6F9C8 officers=B0BDFE9F seconds=6628ABBC global=1203B9FE profiles=A45AB7D0 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=6DB99FAD skills=3D125B86 status=5499BCD3 form=79F2067F options=2144DF1C buffer=A6D57D2D "
                "calendar=17970BE2 contacts=3DE8A227 sums=85CEDBE0 marks=CA4D50A3 names=A0EF6507 cartridge=53B9A489",
            ),
            Step(
                "january 191 c0-42+1E=63 a22-300+08=63 b1-100+00=FF b101-300+00=00",
                "",
                "",
                "done draws=151 seed=629DD8DF told=00000000",
                "header=3B5E7ED3 cities=011267C5 forces=8D07B199 officers=733D5217 seconds=172A626F global=1941ED60 profiles=A45AB7D0 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=C119406E skills=3D125B86 status=5499BCD3 form=79F2067F options=2144DF1C buffer=A6D57D2D "
                "calendar=DB3D0B7C contacts=3DE8A227 sums=40E7BED6 marks=CA4D50A3 names=4C306AA6 cartridge=53B9A489",
            ),
            Step(
                "january 192 c0-42+1E=64 a22-300+08=64 a100-110+10=05 a111-120+10=04 a121-130+11=02 a131-140+10=01 a141-150+10=00 a151-160+10=07 "
                "a400+10=04 b400+00=03",
                "",
                "",
                "done draws=130 seed=42104375 told=00000000",
                "header=AE9B6F9C cities=DFA41CD7 forces=8D07B199 officers=09311469 seconds=1CBA3A95 global=0CCBFF52 profiles=A45AB7D0 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=73797FE2 skills=3D125B86 status=5499BCD3 form=79F2067F options=2144DF1C buffer=A6D57D2D "
                "calendar=AE4D8840 contacts=3DE8A227 sums=40E7BED6 marks=CA4D50A3 names=1E915B09 cartridge=53B9A489",
            ),
        ),
    ),
    "loyal_late": Session(
        "rulers=1 officers=5 women=1 lots=125", 0x0000007F, (
            Step(
                "setup",
                "s5 r1 yY rE t0 t1 t1 t0 yY",
                "4EBAD59918530CF1440CDBC518448BD5C02E",
                "started draws=1455 seed=486D642E told=00000000",
                "header=E84237F5 cities=832B5D7A forces=AF754879 officers=23BB44D0 seconds=6E7C7D8D global=43DDC334 profiles=41A028BC "
                "saved=B2C76C9B work1=C4A72567 work2=A647EC33 work3=0C79ADA9 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=1D538D89 skills=DF49890D status=94D21205 form=79F2067F options=4F58DECB buffer=14CD4763 "
                "calendar=52574997 contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 names=C57C2E83 cartridge=0961E74D",
            ),
            Step(
                "january 235 c0-42+1E=61 a22-300+08=61 b1-300+00=09 a200-210+10=05 a211-220+11=02",
                "",
                "",
                "done draws=218 seed=C0ACD864 told=00000000",
                "header=E84237F5 cities=6E6CDBA4 forces=AF754879 officers=6C89166A seconds=F4D20203 global=8F77C3AA profiles=41A028BC "
                "saved=B2C76C9B work1=C4A72567 work2=A647EC33 work3=0C79ADA9 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=CB087DC7 skills=DF49890D status=94D21205 form=79F2067F options=4F58DECB buffer=14CD4763 "
                "calendar=52574997 contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 names=BF2FF88F cartridge=0961E74D",
            ),
        ),
    ),
    "brother": Session(
        "rulers=1 officers=4 women=1 lots=126", 0x00000080, (
            Step(
                "setup",
                "s0 r8 yY rE t0 t0 t0 t0 yY",
                "75A469CF316D62EBBCCF2306456182CAB30A",
                "started draws=4 seed=D9A4A4AC told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=94CE0813 seconds=8152103A global=4150B863 profiles=70274710 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=DF05ABEB skills=563148FD status=F2EBEDA3 form=79F2067F options=2144DF1C buffer=279400FA "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=4A36141B cartridge=4D0CBF57",
            ),
            Step(
                "january 200 a92+12=3E00",
                "",
                "",
                "done draws=1854 seed=1ABD92BE told=0A650851",
                "header=62306944 cities=11705BF1 forces=F3D8D9BC officers=5B0A5D21 seconds=E1D4E902 global=43D95EEA profiles=70274710 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=D7F1DFAA skills=563148FD status=F2EBEDA3 form=79F2067F options=2144DF1C buffer=279400FA "
                "calendar=7DA893F5 contacts=3DE8A227 sums=B7805A36 marks=CA4D50A3 names=0ACAF138 cartridge=4D0CBF57",
            ),
        ),
    ),
    "brother_free": Session(
        "rulers=1 officers=4 women=1 lots=127", 0x00000081, (
            Step(
                "setup",
                "s1 r6 yY rE t0 t1 t0 t0 yY",
                "42C10708DE6CBC159C4C0385C00407AF04C1",
                "started draws=2080 seed=9E368B61 told=00000000",
                "header=B65545CA cities=11951832 forces=753122C0 officers=FDC82B17 seconds=C9BF9CF1 global=26285B29 profiles=242E8FC8 "
                "saved=B2C76C9B work1=CE6A4E3E work2=664A3CCA work3=6E4AABFB city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=510F031E skills=B08345E2 status=13826907 form=79F2067F options=385FEE5D buffer=E9335845 "
                "calendar=76B7DC1C contacts=66EE71F1 sums=93155183 marks=CA4D50A3 names=49976097 cartridge=5C0A30D5",
            ),
            Step(
                "january 200",
                "",
                "",
                "done draws=151 seed=F04BA990 told=00000000",
                "header=49D482A4 cities=716328E8 forces=753122C0 officers=7F8494FD seconds=6F5EBC0B global=83B378AE profiles=79596023 "
                "saved=B2C76C9B work1=CE6A4E3E work2=664A3CCA work3=6E4AABFB city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=F1CC3889 skills=B08345E2 status=13826907 form=79F2067F options=385FEE5D buffer=E9335845 "
                "calendar=E777C0D4 contacts=66EE71F1 sums=93155183 marks=CA4D50A3 names=5C93B4BE cartridge=5C0A30D5",
            ),
        ),
    ),
    "power": Session(
        "rulers=3 officers=9 women=3 lots=128", 0x00000082, (
            Step(
                "setup",
                "s0 r2 yY r18 l293 yY c41 yY yY m302+306+308 yY rE t0 t0 t0 t0 yY",
                "1E6331E25D2C8544DB617AF552D88AB1D397D7BBC063347809F89631F05637FD1B6D",
                "started draws=15 seed=6A6AA63D told=00000000",
                "header=EB208485 cities=F51ED3E7 forces=3F8676E3 officers=3CFF0D15 seconds=8768E4D2 global=C6F7DE42 profiles=AD29F5BB "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=7734AEED skills=CD1F6C38 status=E27BA668 form=79F2067F options=2144DF1C buffer=C9CB836A "
                "calendar=99180C01 contacts=C57AB2D2 sums=17288A44 marks=CA4D50A3 names=DE9C1CD7 cartridge=02139102",
            ),
            Step(
                "save global+65=0C global+A1=0C global+40=4A global+59=7F global+36=80 global+1EE=01 global+1EF=80 global+1F6=05 "
                "global+1F7=01020304 global+254=03 global+57D=02",
                "",
                "",
                "done draws=0 seed=6A6AA63D told=00000000",
                "header=EB208485 cities=F51ED3E7 forces=3F8676E3 officers=3CFF0D15 seconds=8768E4D2 global=BB68170C profiles=AD29F5BB "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=7734AEED skills=CD1F6C38 status=E27BA668 form=79F2067F options=2144DF1C buffer=C9CB836A "
                "calendar=99180C01 contacts=C57AB2D2 sums=17288A44 marks=CA4D50A3 names=DE9C1CD7 cartridge=36D462D6",
            ),
            Step(
                "power 1234ABCD",
                "",
                "",
                "on draws=0 seed=1234ABCD told=00000000",
                "profiles=AD29F5BB records=38966A2C skills=CD1F6C38 status=E27BA668 form=79F2067F options=2144DF1C buffer=C9CB836A "
                "calendar=FD0C65F5 names=00000000 cartridge=36D462D6",
            ),
            Step(
                "load",
                "yY",
                "9DFA",
                "loaded draws=0 seed=1234ABCD told=EAD03FF7",
                "header=EB208485 cities=F51ED3E7 forces=3F8676E3 officers=3CFF0D15 seconds=8768E4D2 global=B551A3FA profiles=AD29F5BB "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=7734AEED skills=CD1F6C38 status=E27BA668 form=79F2067F options=2144DF1C buffer=C9CB836A "
                "calendar=C647517E contacts=C57AB2D2 sums=17288A44 marks=CA4D50A3 names=DE9C1CD7 cartridge=36D462D6",
            ),
            Step(
                "january 191",
                "",
                "",
                "done draws=934 seed=F693584F told=123D68D5",
                "header=D80A4533 cities=32EE3BF9 forces=648FC4DF officers=85E8D73B seconds=78672805 global=C2A8C64F profiles=AD29F5BB "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=427D30C8 skills=CD1F6C38 status=E27BA668 form=79F2067F options=2144DF1C buffer=C9CB836A "
                "calendar=84625603 contacts=C57AB2D2 sums=27C2EEE8 marks=CA4D50A3 names=1044F51E cartridge=36D462D6",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=F693584F told=00000000",
                "header=D80A4533 cities=32EE3BF9 forces=648FC4DF officers=85E8D73B seconds=78672805 global=0D70A2BD profiles=AD29F5BB "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=427D30C8 skills=CD1F6C38 status=E27BA668 form=79F2067F options=2144DF1C buffer=C9CB836A "
                "calendar=DC910E4A contacts=C57AB2D2 sums=27C2EEE8 marks=CA4D50A3 names=1044F51E cartridge=A61837AE",
            ),
            Step(
                "power 00000007",
                "",
                "",
                "on draws=0 seed=00000007 told=00000000",
                "profiles=AD29F5BB records=38966A2C skills=CD1F6C38 status=E27BA668 form=79F2067F options=2144DF1C buffer=C9CB836A "
                "calendar=FD0C65F5 names=00000000 cartridge=A61837AE",
            ),
            Step(
                "editor",
                "k1 k0 n潘鍾陶 yY vｷﾔﾜﾚｾﾇｲﾋ yY aB a10 t1 yY p66+62+59+77+59 yY i26 yN yY kB yY",
                "F7A99F85BE6273FD6381CD417DDFC9447DFF4DE6F61D6345D171D618A2D05EB9F368",
                "done draws=956 seed=1F30386B told=7F3E8AA1",
                "profiles=E9F4DC3F records=5712B15D skills=72C53115 status=52D6039D form=C84852F6 options=2144DF1C buffer=D561E881 "
                "calendar=B0FFA683 names=C3105A98 cartridge=72816B15",
            ),
            Step(
                "power FFFFFFFF",
                "",
                "",
                "on draws=0 seed=FFFFFFFF told=00000000",
                "profiles=E9F4DC3F records=38966A2C skills=72C53115 status=52D6039D form=79F2067F options=2144DF1C buffer=D561E881 "
                "calendar=FD0C65F5 names=00000000 cartridge=72816B15",
            ),
            Step(
                "load",
                "yN",
                "65AA",
                "nothing draws=0 seed=FFFFFFFF told=1A8099C6",
                "profiles=E9F4DC3F records=38966A2C skills=72C53115 status=52D6039D form=79F2067F options=2144DF1C buffer=D561E881 "
                "calendar=FD0C65F5 names=00000000 cartridge=72816B15",
            ),
            Step(
                "setup",
                "s3 r10 l295 yY c16 yY yY mB308 yY rE t0 t1 t0 t1 yY",
                "A0D3F623FD52D64B5E17615A07E7D6F57F4B6D27CE0F51C6924755EC8903",
                "started draws=2074 seed=9E8E073D told=00000000",
                "header=51769F1A cities=0F9D1F09 forces=04F79BB6 officers=6005B183 seconds=22215D66 global=DBEDE5EA profiles=C82B3A4B "
                "saved=B2C76C9B work1=90EECB70 work2=4623EB19 work3=E02163BF city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=7D201F4F skills=72C53115 status=52D6039D form=79F2067F options=385FEE5D buffer=D561E881 "
                "calendar=3A5E1742 contacts=160AA46C sums=8A2F7E76 marks=CA4D50A3 names=2093F8B8 cartridge=72816B15",
            ),
            Step(
                "load f0-20+2A=05",
                "yY",
                "78AA",
                "loaded draws=0 seed=9E8E073D told=1A8099C6",
                "header=D80A4533 cities=32EE3BF9 forces=648FC4DF officers=85E8D73B seconds=78672805 global=C2A8C64F profiles=AD29F5BB "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=427D30C8 skills=72C53115 status=52D6039D form=79F2067F options=385FEE5D buffer=D561E881 "
                "calendar=84625603 contacts=C57AB2D2 sums=27C2EEE8 marks=CA4D50A3 names=1044F51E cartridge=72816B15",
            ),
        ),
    ),
    "power_only": Session(
        "", 0x00000083, (
            Step(
                "power 00000001",
                "",
                "",
                "on draws=0 seed=00000001 told=00000000",
                "profiles=900E08F2 records=38966A2C skills=B71A2694 status=84957F6D form=79F2067F options=2144DF1C buffer=D8F49994 "
                "calendar=FD0C65F5 names=00000000 cartridge=DEAB7E4E",
            ),
            Step(
                "load",
                "",
                "",
                "nothing draws=433 seed=8A8BEF36 told=A7820275",
                "profiles=900E08F2 records=38966A2C skills=B71A2694 status=84957F6D form=79F2067F options=2144DF1C buffer=D8F49994 "
                "calendar=FD0C65F5 names=00000000 cartridge=DEAB7E4E",
            ),
            Step(
                "editor",
                "k0 k0 n譚 yY vﾗｷｻｿﾝ yY a41 t1 p87+96+65+69+68 yY i3 yY kB yY",
                "CD1AA536B4EB6A6257E1F921872D29FD4D774AE28F718DE25DE2B938",
                "done draws=889 seed=2E6D7ABF told=F5958641",
                "profiles=5AFF4AE6 records=98CB3FAA skills=7D100C4D status=73FFDB61 form=C16166DB options=2144DF1C buffer=EB1209F9 "
                "calendar=B0FFA683 names=7CFC9A52 cartridge=15826D1D",
            ),
            Step(
                "power 80000000",
                "",
                "",
                "on draws=0 seed=80000000 told=00000000",
                "profiles=5AFF4AE6 records=38966A2C skills=7D100C4D status=73FFDB61 form=79F2067F options=2144DF1C buffer=EB1209F9 "
                "calendar=FD0C65F5 names=00000000 cartridge=15826D1D",
            ),
            Step(
                "editor",
                "k0 k1 f0 n譚 yY v yY yY kB yY",
                "FFA89784B05B6D0869B96536CBF6CC38CC7F0BB7",
                "done draws=891 seed=1C04E767 told=F68F5DB4",
                "profiles=363EF714 records=5B35866B skills=3238BFFB status=7973C212 form=D1E6DC90 options=2144DF1C buffer=9A36318B "
                "calendar=B0FFA683 names=7CFC9A52 cartridge=559EBBDB",
            ),
        ),
    ),
    "editor_95": Session(
        "rulers=3 officers=17 women=6 lots=95", 0x9DE1CC73, (
            Step(
                "editor",
                "k0 k0 n呉林 yN n戴向熊 yY vﾛﾃｱﾘﾂﾂﾋﾝ yY a21 t1 p53+56+100+74+57 yB p50+54+76+80+80 yY i2 i5 yN f2 t1 p70+67+55+53+95 yY i2 i3 yN f4 i6 "
                "yY kB yY",
                "02426A6E31B3EF3AE5E0EF3AEF8841489A7174C9A8EF17D6A8EF17D6EAF6BDEAF0AD2FF3B31ECBC874F1740D23119A346A1BD2CC6CB52335AC1D",
                "done draws=889 seed=D46F6F98 told=A458BD2C",
                "profiles=D8728657 records=1379B13E skills=2C62864B status=354633B0 form=4C979DCA options=2144DF1C buffer=325A49CF "
                "calendar=B0FFA683 names=9704C1D3 cartridge=AF0C26B2",
            ),
        ),
    ),
    "editor_390": Session(
        "", 0x36ADA4BD, (
            Step(
                "editor",
                "k1 k0 nB k1 k0 n主人公 yY vｳﾌｿｳｵ yN vｷｾｶｴｳ yY aB a44 t1 yY p30+65+83+99+91 yY i20 yY t1 yN yN f2 yN yB f4 yY i1 yN fB yY kB yN",
                "A67BCE579FC89058384E3DBBF0246D5FC39FED37C39F68F8DC6354CFB78D99D9AB913B67E83976742D8127221E0302FDDB1B1E0302FD21E531F8F4E031F8B340"
                "5DD0",
                "done draws=1004 seed=4E8C3E11 told=B14CF0E4",
                "profiles=C5023FD4 records=57D3FC8C skills=6F7EF097 status=1C160182 form=52F57677 options=2144DF1C buffer=D8F49994 "
                "calendar=B0FFA683 names=109A3729 cartridge=DEAB7E4E",
            ),
        ),
    ),
    "editor_42": Session(
        "", 0xFA25D403, (
            Step(
                "editor",
                "k1 k0 n姜周譚 yY vｺﾗﾘﾝﾂﾘﾈｽ yY a43 t0 yY p89+42+75+65+68 yY i13 yY t0 yY t1 yY t1 yY t1 yY t1 yN yB f3 yY p63+62+98+30+68 yB "
                "p48+62+74+38+99 yB p28+70+99+25+99 yY yY kB yY",
                "6127090BFA1737880BCBA50B6FD65EC2378E932BD9317965A88B36C6BAE46DFF05E7A36D9F6E39E4A5BA03307F045DCE868BAB7B35BE844535BE844535BE8445"
                "1244C2BCF9FA",
                "done draws=3124 seed=382A322F told=517C44F3",
                "profiles=5AE7B667 records=AAE14583 skills=17D281B5 status=FD7F8526 form=C33369CC options=2144DF1C buffer=20F65594 "
                "calendar=B0FFA683 names=11779A70 cartridge=11C26C41",
            ),
        ),
    ),
    "setup_114": Session(
        "rulers=2 lots=114", 0xFA548880, (
            Step(
                "setup",
                "s0 r19 lB r20 l294 yY c3 yY yY rE tB sB",
                "25E53A0BE1053A0BE105CB915D4E2C64CF19A86C6B267B93",
                "left draws=435 seed=AD6B31AF told=E342AC88",
                "profiles=2DD454DE records=C4852A23 skills=30A72E39 status=D50B45F0 form=79F2067F options=9FDCEBF1 buffer=3F310405 "
                "calendar=99180C01 names=EB296697 cartridge=7C91036C",
            ),
        ),
    ),
    "setup_224": Session(
        "rulers=0 officers=3 women=0 lots=224", 0x224C1169, (
            Step(
                "setup",
                "s2 r2 yY r5 yY r10 rB sB",
                "8813F51E8104344564EAE76FA37CE1FC",
                "left draws=433 seed=446C5E7E told=EDC9732B",
                "profiles=9E4352F7 records=0D8E161B skills=5FA7566D status=80F51A19 form=79F2067F options=2144DF1C buffer=F1B87898 "
                "calendar=76EB58C5 names=103B25B0 cartridge=EDDE956B",
            ),
        ),
    ),
    "editor_181": Session(
        "rulers=8 officers=100 women=30 lots=181", 0xB4A7B2C1, (
            Step(
                "editor",
                "k1 k1 l357 f4 yN yY k0 k0 k1 k0 kB",
                "FCC794EB0C8D8B0F14DE55B8A65DCE713BBDA346BF1E",
                "done draws=866 seed=AFDAF847 told=FF57728A",
                "profiles=F1CC7E4D records=3E6046BE skills=3F3483A4 status=62252147 form=D2C2C582 options=2144DF1C buffer=CA6ADAE1 "
                "calendar=B0FFA683 names=F0CE62FA cartridge=09AE2D40",
            ),
        ),
    ),
    "setup_96": Session(
        "rulers=2 lots=96", 0xB4AE79BE, (
            Step(
                "setup",
                "s0 r20 l293 yN l294 yY c18 yY yN r19 l293 yY cB c36 yY yN r18 rE t1 t1 t1 tB t0 t1 yY",
                "0E1A84CEF0760A17980324F476BBB231C2756C664B903AF30DFB05B49112F8CF8992A88DEB3AA91B6A9AF90B3EA0AD31B09F",
                "started draws=2369 seed=D8ADD4DF told=E3153F00",
                "header=2E1F2DE6 cities=70706352 forces=237F05F3 officers=54AE0D14 seconds=E069239F global=B19D9C3E profiles=E318342F "
                "saved=B2C76C9B work1=1CB7070E work2=CB1FDC18 work3=2B36F9FC city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=8B6A8E57 skills=F0C61EFD status=DF875C83 form=79F2067F options=399D846A buffer=88782134 "
                "calendar=ED89D4CA contacts=8611115A sums=143314E9 marks=CA4D50A3 names=E5AF595E cartridge=AE4FF91A",
            ),
        ),
    ),
    "editor_183": Session(
        "rulers=1 officers=72 women=5 lots=183", 0x1DBAE806, (
            Step(
                "editor",
                "k0 k0 n魏何 yN n夏鍾 yY vﾚｹﾇﾉｳ yN vﾘ yN vﾕﾍﾓﾝﾔ yY a41 t0 p71+75+71+100+73 yY i5 yB fB yN f5 yY k0 k1 l294 f3 p84+85+73+78+70 yY yY kB "
                "yN",
                "0EB0669C6965B7ECBD36B7ECAB4B058B2B23058B2B23058BF2FC5C2C93F5E19820F5446939F490EB39F432729E52F67E16F29FADE336915B52E544B07F2B",
                "done draws=889 seed=732A694F told=5143E329",
                "profiles=A9A4DB84 records=ACEF60B9 skills=60D99205 status=42102DC4 form=ABF90551 options=2144DF1C buffer=DF7A062E "
                "calendar=B0FFA683 names=670F1008 cartridge=EE408FAA",
            ),
        ),
    ),
    "editor_305": Session(
        "rulers=5 officers=12 women=7 lots=305", 0x1B98F920, (
            Step(
                "editor",
                "k1 k1 l305 f2 yY t1 i21 i22 yN yN fB yY k1 k0 n主人 yY vﾁｺﾂ yY a31 t0 yN yY p85+99+61+76+61 yY i20 yY t1 l302 l312 l306 l301 l302 "
                "l310 yN f0 n杜朱 yY v yY yY kB yN",
                "AF74C758825735A17EC82FD18276BFF1CE088C1052D78DD0B67ADE561616DB89521BFCDB3E3B1817F2BAC6543F67A32298C82B43B50E754CF7AA65765BB54A18"
                "DFD9153681FB13E417553C57929705EE299D4234",
                "done draws=2775 seed=CB57ABCB told=D5A5D1F3",
                "profiles=67DDB9CD records=66189B38 skills=75B4F775 status=2A1CA3AE form=9AE3AA96 options=2144DF1C buffer=6E1E65A7 "
                "calendar=B0FFA683 names=88AEC121 cartridge=44E952EB",
            ),
        ),
    ),
    "editor_138": Session(
        "rulers=3 lots=138", 0x3FA3DD8F, (
            Step(
                "editor",
                "k0 k0 n任 yY vﾍ yY a36 tB t0 p91+89+60+60+60 yY i3 yY kB yY",
                "EE36861AAA0874813C439283A4DDA17DA17D48DB1CC94FECF73C7489BB82",
                "done draws=889 seed=375C6704 told=F5958641",
                "profiles=1AC519A2 records=9DE11128 skills=3829E62B status=2CE6B1CF form=FFDA0165 options=2144DF1C buffer=02D0F2EB "
                "calendar=B0FFA683 names=557654AB cartridge=84E32C9C",
            ),
        ),
    ),
    "editor_348": Session(
        "rulers=2 lots=348", 0x60E2D08F, (
            Step(
                "editor",
                "k0 k1 lB k1 k1 k1 k1 kB",
                "EEE586C96645EEE586C90CE3A86D5E1C",
                "done draws=866 seed=25388AC5 told=5DDD9CB7",
                "profiles=1B6C5F24 records=D98D028D skills=214525EE status=52B9301F form=79F2067F options=2144DF1C buffer=0148C8D1 "
                "calendar=B0FFA683 names=D40C1799 cartridge=45DB4259",
            ),
        ),
    ),
    "refused_cuts": Session(
        "rulers=2 officers=3 women=1 lots=91", 0x0000005C, (
            Step(
                "editor",
                "k1 k0 n主人公 yY vｻｵﾕ yY a22 t0 yY p99+99+56+56+58 yY i5 yN yN f1 yN yN f4 yN yN f5 yY t0 l294 yN f1 yY a10 yY t0 l293 yY kB yY",
                "000468287D59B0C65955F79585C7BDE9187341F0EC3E32CAD304835AF97187E3D546F97187E3D546F97101519F1CBDC00D7009F25377785FACDE3293104FC51F"
                "857EE848",
                "done draws=908 seed=7F5F08E0 told=7F3E8AA1",
                "profiles=0988A346 records=1CF60839 skills=6F731E9D status=F2A737C8 form=BD345033 options=2144DF1C buffer=B70195FA "
                "calendar=B0FFA683 names=50C375C4 cartridge=E6CCBA97",
            ),
        ),
    ),
    "noname_old_ruler": Session(
        "rulers=2 officers=3 women=1 lots=75", 0x0000004C, (
            Step(
                "editor",
                "k0 k1 l294 f0 nB yY k0 k0 n王 yY vﾗﾉﾀﾆﾓ yY aB a32 t0 p71+90+60+63+76 yY i4 yY kB yY",
                "2BEC43C00CFA83658BFB4CB04E31261DB3EE6D67A9D40714CF73644DDD46EA4BBE59CF77997FC6AEDFDF",
                "done draws=896 seed=29AA1ACC told=F5958641",
                "profiles=92B007E8 records=F29778C9 skills=DA8EEA81 status=D02E29A4 form=2475BEE3 options=2144DF1C buffer=CF22E2BC "
                "calendar=B0FFA683 names=9F01655C cartridge=33A41702",
            ),
        ),
    ),
    "editor_340": Session(
        "rulers=4 officers=35 women=30 lots=340", 0x91CAA926, (
            Step(
                "editor",
                "k0 k0 n蘇馬 yY vﾂｿﾛﾓﾘｵｴﾐ yY a39 t0 p90+60+60+80+70 yN p60+64+60+86+90 yY i2 yN f1 a37 p64+90+70+60+76 yY i5 i2 yY kB yY",
                "122C7A0081255FACF4105AD033968D9E6438302A6438302A4B86288D794E8B73FCB1A8A3F7892B16D028F5CEB088",
                "done draws=891 seed=33ED4585 told=4327696C",
                "profiles=42CAAD17 records=3E44EF39 skills=CACCA3BE status=3828F484 form=A806BFAD options=2144DF1C buffer=8677991E "
                "calendar=B0FFA683 names=11EAC3B9 cartridge=BF6586F7",
            ),
        ),
    ),
    "noname_old_officer": Session(
        "rulers=2 officers=3 women=1 lots=76", 0x0000004D, (
            Step(
                "editor",
                "k1 k1 l302 f0 nB yY k0 kB k0 k0 n馮姜盧何 yY vﾁﾓﾏｾｿｽｵｶｽﾝ yY a42 t0 p71+80+70+70+99 yY i5 i1 yY kB yY",
                "631C0B30A35997DF55DB952A77081F2477081F242488FA014333EDF3F0937D4A6C381E5598B3C73DC89A3223EAB9",
                "done draws=899 seed=166EFCD0 told=4327696C",
                "profiles=ABA9B319 records=A2B4FEE6 skills=08B0FF68 status=9459C712 form=9AF9D7A8 options=2144DF1C buffer=DACFD0F0 "
                "calendar=B0FFA683 names=933AF600 cartridge=32761A2B",
            ),
        ),
    ),
    "editor_396": Session(
        "rulers=1 lots=396", 0x478DAB70, (
            Step(
                "editor",
                "k0 k1 f4 yN yY k0 k1 f2 yB yY kB",
                "C313AB3F15FACD41DF747FC217EE15FACD41DF747FC2",
                "done draws=0 seed=478DAB70 told=00000000",
                "profiles=FE648886 records=1403EDBF skills=44CBAD59 status=35902064 form=F1BA327A options=2144DF1C buffer=253DC951 "
                "calendar=B0FFA683 names=11802AB3 cartridge=4C0B16DD",
            ),
        ),
    ),
    "editor_58": Session(
        "rulers=5 officers=30 women=28 lots=58", 0xC9221D4C, (
            Step(
                "editor",
                "k1 k1 l322 f1 yB yY kB",
                "14D67CFABD1F69A8C44C34E376CF",
                "done draws=0 seed=C9221D4C told=00000000",
                "profiles=B23BA492 records=7CA5E8EA skills=7FC8E72C status=142F29A5 form=EC4FD9B7 options=2144DF1C buffer=B17D7BF5 "
                "calendar=B0FFA683 names=156BFDA5 cartridge=994BCE0F",
            ),
        ),
    ),
    "editor_321": Session(
        "rulers=6 officers=71 women=5 lots=321", 0x2EB596DF, (
            Step(
                "editor",
                "k0 k0 n蔡呂郭 yN n秦薛謝 yY vｾ yY a42 t0 p81+73+70+94+72 yY i2 yB f0 n段 yN n侯高 yY vｶ yN v yY yN f3 p100+70+73+77+70 yY yY k0 k0 n孫朱顧 yY "
                "vｷｷｿﾇｶﾙﾒﾈﾃﾆ yN vﾂﾓﾌﾜﾎｳﾇﾆﾖﾄ yY a47 t1 p100+65+68+87+65 yN p98+78+69+75+65 yY i6 i3 yB f0 n毛田謝石 yY vﾌｻｿﾛﾝ yY yY kB yN",
                "61DF09F31190CF19C5C3CF19AB4105818C1BBF2370FA02978C3B94A1D188FEDCFA6DF0B7FA6DD26F7CAF52077CAF61655FD59923EB4E7B3D66B50E99D4E20A6B"
                "054AAB8A8522AB8A99E97F3BC51AC28FC51AC28FD396422D26611ECEB42EB09F5194FF54681C3336CF3D",
                "done draws=506 seed=38F9323D told=DE584721",
                "profiles=C2515C8E records=0B201438 skills=4C64EE51 status=30B07173 form=6430E613 options=2144DF1C buffer=151F6234 "
                "calendar=B0FFA683 names=E1337B01 cartridge=1342901C",
            ),
        ),
    ),
    "editor_406": Session(
        "rulers=3 officers=30 women=27 lots=406", 0xF7516058, (
            Step(
                "editor",
                "k0 k1 l293 f5 yY yB f3 p70+100+70+70+80 yY yY k0 k1 l293 f1 yB yY kB yY",
                "D8CBB0E7CB22913A7251B7BC532D5A782815C64D0BE763CB180E26EEB96454CA0BE7D2EC",
                "done draws=867 seed=A17E84B7 told=F68F5DB4",
                "profiles=1767367F records=0EAB2539 skills=F6A0464B status=6602BAE9 form=396B8C0A options=2144DF1C buffer=7768DDD8 "
                "calendar=B0FFA683 names=079038F1 cartridge=E0E59D1C",
            ),
        ),
    ),
    "setup_158": Session(
        "rulers=1 officers=1 women=0 lots=158", 0x39F80B40, (
            Step(
                "setup",
                "s2 r10 l293 yY cB c3 yN cB c3 yY yY m301 yY r3 yY r9 r9 rE t0 t0 tB t1 t1 t1 yY",
                "188E511A29DC6C57B962801552D88814B16363AE80D32F7189B81B3DE0379D46BB532103AD1732DE54B96D0EAE8F62CEA842",
                "started draws=3184 seed=A4719B90 told=EBA1DC81",
                "header=680AA47A cities=7416F9DF forces=2B088507 officers=6509B4D4 seconds=9B2E5B47 global=E4635BEE profiles=83760D30 "
                "saved=B2C76C9B work1=87E9769C work2=92379322 work3=97AFBBB3 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=9BA5D1BF skills=40F79A80 status=925F6CE1 form=79F2067F options=4F58DECB buffer=7EFD325B "
                "calendar=027A800E contacts=BAE224DC sums=F8AC1FA2 marks=CA4D50A3 names=AF66F8E9 cartridge=2B393380",
            ),
        ),
    ),
    "setup_225": Session(
        "rulers=3 officers=72 women=6 lots=225", 0x8C3DCC4A, (
            Step(
                "setup",
                "s4 r1 yY r4 l294 yY cB c15 yY yY m301+331+349+351 yN yN rE t0 t0 t0 t1 yY",
                "8ABD5026883EBEE0ED57C756AF2AB1782DEA09E0EAF4CD1BF69ED37FA03C3FF559929E399508",
                "started draws=1380 seed=05942E36 told=BD4A6426",
                "header=CA3D7D8D cities=3528C093 forces=347CEB38 officers=DC0468A3 seconds=4B612B2D global=0CCCBE44 profiles=62DCED35 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=1D0D0EBA skills=7FA0DB0D status=940B1E05 form=79F2067F options=2144DF1C buffer=C37DC7DD "
                "calendar=D58A309E contacts=DAC13341 sums=E3312C7C marks=CA4D50A3 names=F9B80058 cartridge=AA9EEBD5",
            ),
        ),
    ),
    "women": Session(
        "rulers=6 lots=71 r1.woman=1 r2.woman=1 r3.woman=1 r4.woman=1 r5.woman=1 r6.woman=1", 0x00000047, (
            Step(
                "editor",
                "k0 k0 n馬田龍 yY vﾑ yY a31 t1 p70+70+63+96+61 yY i6 yY k0 k0 n杜 yY vｲｵｷ yY a33 t0 p60+76+61+90+73 yY i3 yY kB yY",
                "C918A134D6C2084B2A7584B5E2A81342AA5372DCFC3618C7D973B15F52EE8C674EE4E0240AFF0798309564873B035ABB273361D0",
                "done draws=1346 seed=ECE4DE5D told=88FDEEA9",
                "profiles=0AEE8AB0 records=E43F40B6 skills=026D5D8A status=111B60DB form=C1FAFCC1 options=2144DF1C buffer=F88D153D "
                "calendar=B0FFA683 names=CBE81F3E cartridge=624ECBC0",
            ),
        ),
    ),
    "clear_no": Session(
        "rulers=2 officers=9 women=5 lots=83", 0x00000053, (
            Step(
                "editor L+R",
                "t1 kB",
                "4F9A46FC",
                "done draws=0 seed=00000053 told=00000000",
                "profiles=978FAA67 records=15CAB236 skills=51ED1E9F status=70A5B63A form=79F2067F options=2144DF1C buffer=9ECFD5DA "
                "calendar=B0FFA683 names=4091DDFE cartridge=39E73445",
            ),
        ),
    ),
    "setup_231": Session(
        "rulers=7 officers=69 women=3 lots=231", 0x62BD45EE, (
            Step(
                "setup",
                "s4 rE t1 t1 t0 tB t1 t0 yY",
                "B164DCB92CF76ED6AD576AFCAD573EC6DF02",
                "started draws=1646 seed=FEBE1840 told=00000000",
                "header=0F02D4EE cities=5D2E2FD5 forces=4E36D3F9 officers=5F3E6DF7 seconds=0AB8DA37 global=45FA5500 profiles=73AF65F9 "
                "saved=B2C76C9B work1=6EE6283B work2=1A8B2B2F work3=7419A309 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EE2FF1D2 skills=B3B4E143 status=35DA7528 form=79F2067F options=4E9AB4FC buffer=87229D7B "
                "calendar=64AFC0BA contacts=54B61C95 sums=BB05C75C marks=CA4D50A3 names=B2AA8F91 cartridge=52ED6E86",
            ),
        ),
    ),
    "editor_394": Session(
        "rulers=4 officers=27 women=27 lots=394", 0x9E22C19E, (
            Step(
                "editor",
                "k1 k1 l322 f5 yN yY kB",
                "CE2EA60250D322F7092A1FCABBA9",
                "done draws=0 seed=9E22C19E told=00000000",
                "profiles=3B317B05 records=C824E194 skills=FB009DE8 status=63179842 form=F694A9FB options=2144DF1C buffer=E862445A "
                "calendar=B0FFA683 names=9CF57D03 cartridge=9CDD6161",
            ),
        ),
    ),
    "editor_336": Session(
        "rulers=1 lots=336", 0x125D5A7C, (
            Step(
                "editor",
                "k1 k0 n主人 yY vﾔｵ yY a15 t0 yY p21+71+99+99+78 yY i43 yY t1 yY t1 yY t1 yY t1 yY t0 l293 l293 lB yY t1 yY t1 yY t1 yY t0 l293 l293 "
                "l293 l293 l293 l293 l293 l293 l293 l293 l293 l293 l293 l293 l293 l293 l293 lB yY t1 yY t0 l293 l293 l293 l293 l293 l293 l293 l293 "
                "l293 l293 l293 l293 l293 l293 l293 l293 l293 l293 l293 lB yY t1 yY t1 yY t1 yY t1 yY t1 yY t1 yY t1 yY t1 yY t1 yY t0 lB yY t1 yY "
                "t1 yY t0 lB yY t1 yY t1 yY t0 lB yY t1 yY t1 yY t1 yY t1 yY t0 lB yY t0 lB yY t1 yY t1 yY t0 lB yY t1 yY t1 yN yY k1 k1 f1 yY a28 "
                "yY t1 yY t0 lB yY t0 lB yY t0 lB yY t0 lB yY t0 lB yY t1 yY t0 lB yY t0 lB yY t1 yY t1 yY t1 yY t0 lB yY t1 yB yY k1 k0 n石 yY v yY "
                "a9 t1 yY p61+86+66+41+70 yY i7 yY t1 lB yY t1 lB yY t0 lB yY t0 lB yY t1 lB yY t0 lB yY t1 lB yY t1 lB yY t1 lB yY t1 lB yY t0 lB "
                "yY t1 lB yY t0 lB yY t1 lB yY t1 lB yY t1 lB yY t0 lB yY t0 lB yY t0 lB yY t0 lB yY t1 lB yY t1 lB yY t0 lB yY t0 lB yY t1 lB yY "
                "t0 lB yY t0 lB yN yY kB yY",
                "5BBD3391BF7872E729EC872C75C0AC7912FF0D20F3A7F1C5F07B6E36FDAF5B25AF7409FE5815FE9FD95E7FD48B56AB0B18393C68A2259DC73B4D6207C48D99BF"
                "3F35CBB7BB5F92950E9ABE5FA872C124483C1F9DE629BF773CF5D1A31F9B584A0D08674AFBF5DFA441E9877021FAD578922C3B5499447D2A94C64A2A4623F1B2"
                "C3EA716583E39959FCC224106B70C6BB32FB6D05DC94F8C566883311959B0FEDA9678CF02A7A2B9A8D1030AE96246A6FCCE52C118A9B31B4973E9B3F3DB5C937"
                "A3F83DB56A38CCB256B0F03A04B86E77F03A122CB4A681D4275ED3DCB913275EE47042FAF4B6523CC1C26748EE8B4801BC83D64C4801BC83D64C4801CAB16C3B"
                "9EF1387BCCF9A636387B853A23B0E2F7E288FF659749BD00FF0C8C809ECA008703A79A916E1304DC9A916E1304DC9A916E1304DC9A916E1304DC9A916E1304DC"
                "9A91D5C24CF4B876D2B94CF4B876D2B94CF436CEAFF89ADA03EC6AD6F3E007626DADF3E03C02698EB9DBD1F7938C5E1372AADC6AA75C4F9D3DCEB3C6A8875A87"
                "9D01034C5A68369BA8D65A68369BA8D65C54369BA8D65C54369BA8D65A68369BA8D65C54369BA8D65A68369BA8D65A68369BA8D65A68369BA8D65A68369BA8D6"
                "5C54369BA8D65A68369BA8D65C54369BA8D65A68369BA8D65A68369BA8D65A68369BA8D65C54369BA8D65C54369BA8D65C54369BA8D65C54369BA8D65A68369B"
                "A8D65A68369BA8D65C54369BA8D65C54369BA8D65A68369BA8D65C54369BA8D65C54369BDDE4D4A267CF",
                "done draws=32618 seed=706A7ED2 told=19F2EBC4",
                "profiles=0A1084B4 records=F005DF12 skills=A7078A40 status=62EE7382 form=C3D80B34 options=2144DF1C buffer=76CDE2D3 "
                "calendar=B0FFA683 names=5626C0E4 cartridge=426C67C0",
            ),
        ),
    ),
    "editor_337": Session(
        "rulers=8 officers=100 women=30 lots=337", 0x993B7B55, (
            Step(
                "editor",
                "k1 k1 l313 f2 yN yY kB",
                "F00498282510A6DA4D7D8474FFFE",
                "done draws=0 seed=993B7B55 told=00000000",
                "profiles=5E180C45 records=AA4D4D26 skills=3B978508 status=3F246537 form=3521F645 options=2144DF1C buffer=13FB2FDD "
                "calendar=B0FFA683 names=26E9773A cartridge=8EBDF4EA",
            ),
        ),
    ),
    "setup_13": Session(
        "rulers=8 officers=100 women=30 lots=13", 0xCE5FC431, (
            Step(
                "setup",
                "s3 r5 yY rE t0 t1 tB t1 t1 t0 yY",
                "B17DB325A451786F7C2FE3E6206719D07FB7B3F6502D",
                "started draws=1957 seed=2C47B082 told=00000000",
                "header=B222A4FA cities=C795F7B9 forces=F3405957 officers=B00A2CA4 seconds=C84C6A92 global=DF10617F profiles=EF480004 "
                "saved=B2C76C9B work1=D66BE1A8 work2=D778C551 work3=D50AA71C city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=ED783767 skills=AD0797CF status=4C006107 form=79F2067F options=4F58DECB buffer=04D1387D "
                "calendar=64FE6790 contacts=7CD6CE1A sums=62D6FA52 marks=CA4D50A3 names=1AA731DE cartridge=910C8171",
            ),
        ),
    ),
    "setup_232": Session(
        "rulers=3 officers=33 women=28 lots=232", 0x945F1FE8, (
            Step(
                "setup",
                "s4 r1 yY r0 yY r5 l293 yY cB c29 yY yY yY rE t1 t1 tB t1 t1 t0 yY",
                "69C27EABA6B3906D38410E9F5F900711CB44D516345BFDE534366ED096DDD4FC177D2ECA48AD84EC5040",
                "started draws=3869 seed=309DA465 told=0D359099",
                "header=CA3D7D8D cities=7B55FFB7 forces=B8B90B65 officers=E7AC0ADF seconds=AE4D6126 global=B6AC3C94 profiles=82DD7D45 "
                "saved=B2C76C9B work1=9565D568 work2=A85A32E9 work3=696E7F62 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=4A1CB641 skills=8F427F8C status=E9155275 form=79F2067F options=4E9AB4FC buffer=E24F6F94 "
                "calendar=64AFC0BA contacts=0C081878 sums=2318D7A2 marks=CA4D50A3 names=459335D8 cartridge=238C5D3D",
            ),
        ),
    ),
    "noname_new_ruler": Session(
        "rulers=2 lots=73", 0x0000004A, (
            Step(
                "editor",
                "k0 k0 n譚何 yY vｱｲｳ yN vｶ yN vｻｼ yY a34 t1 p55+68+84+61+87 yY i1 yN f0 nB yY k0 k0 n林張張 yY v yY a42 t0 p73+73+70+100+74 yY i2 i4 yY "
                "kB yY",
                "D335BB1994AE4A27A87406B4281C06B4281C06B4ACF2CB633AAAA87C07F08589668C9379DEA2F33B9B17E11F3F960360ADA0D6E3BD0172D800B5D4A2E880ABFF"
                "5407E027",
                "done draws=923 seed=89584E59 told=56ECDF75",
                "profiles=7025FCCE records=71593EB5 skills=1B45F236 status=8F18D68F form=7B2F7E3E options=2144DF1C buffer=3083ECE4 "
                "calendar=B0FFA683 names=B859068E cartridge=03873A38",
            ),
        ),
    ),
    "noname_new_officer": Session(
        "rulers=2 officers=3 women=1 lots=74", 0x0000004B, (
            Step(
                "editor",
                "k1 k0 n譚朱沈孫 yY vｱｲｳｴ yN v yN vｻ yY a18 t1 yY p41+67+84+60+95 yY i18 yY t1 l302 yN f0 nB yY k0 k0 n周呉周 yY vｴ yY a45 t0 "
                "p70+97+73+80+70 yY i6 yY kB yY",
                "CB14A3387688BB175966F7A6D90EF7A6D90EF7A6DBEA554F551C3FFA79235FFD16A088EDF70149413D0A57865FB678BA10968F2251AB0E57A097FF311DFAD223"
                "A04EF982386C2BF8AD33",
                "done draws=969 seed=A1DEB580 told=BEABB696",
                "profiles=1E9AA29B records=E60AC796 skills=1BF5CF2F status=4392D8AE form=A650B848 options=2144DF1C buffer=A3085B8C "
                "calendar=B0FFA683 names=B737070B cartridge=3F7EEE0F",
            ),
        ),
    ),
    "nowhere": Session(
        "rulers=3 officers=60 women=20 lots=80", 0x0000005B, (
            Step(
                "setup",
                "s5 r2 yY rE t0 t0 t0 t0 yY",
                "912F2568FD1FCF4404059BCCFDAB3A0064E1",
                "started draws=60 seed=74EC32FF told=00000000",
                "header=E84237F5 cities=98ED02A0 forces=01EA065D officers=774DF30A seconds=259FD924 global=7D9DBC7A profiles=8A4C35C9 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=467ADB5F skills=411D77A4 status=9F3A4D74 form=79F2067F options=2144DF1C buffer=9B53F704 "
                "calendar=943563E3 contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 names=5005E8CB cartridge=CDEA7ABA",
            ),
            Step(
                "january 216 a293+09=FF a293+10=4400 b293+08=0000 a294+09=FF a294+10=4400 b294+08=0000 a307+09=FF a307+10=4400 b307+08=0000 "
                "a315+09=FF a315+10=4400 b315+08=0000 a321+09=FF a321+10=4400 b321+08=0000 a322+09=FF a322+10=4400 b322+08=0000 a325+09=FF "
                "a325+10=4400 b325+08=0000 a329+09=FF a329+10=4400 b329+08=0000 a338+09=FF a338+10=4400 b338+08=0000 a342+09=FF a342+10=4400 "
                "b342+08=0000",
                "",
                "",
                "done draws=73 seed=3777E624 told=00000000",
                "header=04948A8B cities=A06EAF79 forces=01EA065D officers=E94BF1C6 seconds=259FD924 global=7D9DBC7A profiles=8A4C35C9 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=D87CD993 skills=411D77A4 status=9F3A4D74 form=79F2067F options=2144DF1C buffer=9B53F704 "
                "calendar=9F77377D contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 names=5005E8CB cartridge=CDEA7ABA",
            ),
        ),
    ),
    "editor_372": Session(
        "", 0x0B4A1210, (
            Step(
                "editor",
                "k0 k0 n陶史陳程 yN n謝 yY v yY a36 t0 p61+100+63+73+63 yN p90+60+60+63+87 yY i2 yY kB yY",
                "85DDEDF1999147184DC2471888412681496E4CCEA568F17AA568F17A26A62A7BAF438993",
                "done draws=889 seed=CFA59951 told=F5958641",
                "profiles=C884F4F7 records=54E93D30 skills=40846181 status=73FFDB61 form=FC9E6069 options=2144DF1C buffer=146302E2 "
                "calendar=B0FFA683 names=E7E7EC9A cartridge=0EE1CD15",
            ),
        ),
    ),
    "editor_15": Session(
        "rulers=8 officers=70 women=3 lots=15", 0x7691515C, (
            Step(
                "editor",
                "k0 k1 l298 f2 yY t0 p100+68+69+66+82 yY i5 yY k0 k1 l300 f2 yY t0 p70+80+70+100+70 yY i6 i4 i3 i1 i1 i5 yN f2 yY t1 "
                "p100+75+65+68+77 yY i2 yY k0 k0 kB yY",
                "03C76BEB0AE72BC500D48E0362AD2854927BF4955039381569ED66D11AEA3DF2E513977E3B84E166E166E166E166E166F839421E840908DA719A760FC9DFB623"
                "C002A82EB641147C",
                "done draws=1733 seed=0BA50521 told=721C5068",
                "profiles=25A2C1FA records=C51946B6 skills=C20927E9 status=81D502BD form=79ABEBCA options=2144DF1C buffer=0426ADCC "
                "calendar=B0FFA683 names=AA95F786 cartridge=154D4880",
            ),
        ),
    ),
    "setup_242": Session(
        "rulers=1 officers=5 women=0 lots=242", 0x350750BE, (
            Step(
                "setup",
                "s2 r8 l293 yN l293 yY c38 yY yY m304 yN yY m301 yY r5 yN r8 r3 yN r8 l293 yY c38 yY yY m302 yY r9 rE t1 t0 t0 t0 yY",
                "072357E1CC50F95697CAF956E16E5F7821FE3CD13058F28696BBA88DD7B8043C90578879A737AEA338D365A08CFA32EC4C6A0B4453D3E4D90CA64EF10CD06AB7"
                "AD1C6B10",
                "started draws=2612 seed=77433BDA told=FAD7BB8E",
                "header=680AA47A cities=F57F9E2E forces=9A7100FA officers=BA0F911C seconds=DB7648EA global=1F1E217D profiles=F99D6AF1 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=33741977 skills=F47AB9FA status=D9DA7C3E form=79F2067F options=2086B52B buffer=B3E59185 "
                "calendar=B35F702A contacts=B415E6B5 sums=435E7269 marks=CA4D50A3 names=580B8FE3 cartridge=3FA906B1",
            ),
        ),
    ),
    "editor_93": Session(
        "rulers=1 officers=67 women=1 lots=93", 0xC605C1EF, (
            Step(
                "editor",
                "k1 k1 l305 f3 yY p70+67+90+53+67 yY yY k0 k0 n秦謝 yY vｵｺﾝﾚﾅﾎﾁﾍ yY a42 t0 p70+70+100+80+70 yY i2 yY kB yY",
                "17E47FC8576414AF9BCFAAA26E33CB0298F0F0DCB1A16F282C2082E09A258FBC9ECEECA3224B4114F11F8689",
                "done draws=926 seed=A95B4F29 told=F5958641",
                "profiles=D5480BFF records=FFCC089F skills=09A32C72 status=138B5B53 form=ADBE44CD options=2144DF1C buffer=D61C9BCF "
                "calendar=B0FFA683 names=54E2548F cartridge=FCE560E8",
            ),
        ),
    ),
    "setup_119": Session(
        "rulers=6 officers=11 women=5 lots=119", 0xA12CD11E, (
            Step(
                "setup",
                "s5 r0 yY r0 r0 yY r4 l293 yY c0 yY yY m309+311+308 yY r5 l295 yY c29 yY yY m306+301+303+304+308 yY rE t1 t0 t1 t0 yY",
                "26784B5FFF8C49DE8B60FF8C49DEBFEE9E5043D7968F276E90C5CC20A2FA655E1DC49CCAD4381D86552D82C2C43C728B30AA56CDC55C80D5",
                "started draws=884 seed=788663FA told=9EB6B6A8",
                "header=CE29A576 cities=5D6E90DF forces=137B144C officers=7A3FB7CB seconds=4723B1D3 global=FE4507A8 profiles=2C7AE97A "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=4B089F9E skills=F758F97E status=BB4B9895 form=79F2067F options=578185BD buffer=798FC0F9 "
                "calendar=BDD2C961 contacts=827F37AC sums=BF52FF4F marks=CA4D50A3 names=8DFC5CDE cartridge=B65D43EF",
            ),
        ),
    ),
    "editor_377": Session(
        "rulers=2 officers=9 women=1 lots=377", 0xCD5CF464, (
            Step(
                "editor",
                "k0 k1 l294 fB yY k0 k1 l294 f5 yN yY k0 k1 l294 f2 yY t0 p56+90+58+86+55 yY i5 yY kB yY",
                "6B0D03214C1BCEFCE3973FAC5780284ECEFC8D2FE3973FAC5780284ECEFC8D2F3FC3D729C7640A5C0F8E645D7FC7",
                "done draws=867 seed=32921B33 told=F68F5DB4",
                "profiles=F58055C9 records=DDEFCC5B skills=3FD5777C status=3AEA585C form=5BB3D124 options=2144DF1C buffer=AFC50C1C "
                "calendar=B0FFA683 names=78CB315C cartridge=962458FE",
            ),
        ),
    ),
    "setup_63": Session(
        "rulers=1 officers=69 women=0 lots=63", 0xA23A0EA3, (
            Step(
                "setup",
                "s3 r10 l293 yN l293 yY c31 yB c17 yY yY m330+321+304+325 yN yY m336 yY r12 r12 r12 r11 rE t1 t0 t0 tB t0 t0 yY",
                "E6A785FAAA0EEDE5F194EDE534604B391322A6F30D38346674F236F06A9C3E8D3BC2A8D42DF642B5C194DF439D62FB053CAEFB053CAEF693",
                "started draws=3542 seed=05F97EC5 told=71CEEE8E",
                "header=51769F1A cities=6E29098D forces=C294CA48 officers=446E6B93 seconds=DDF93EEB global=A41274FF profiles=46D13FD7 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=D9F979EA skills=C471C7AE status=0FF5F547 form=79F2067F options=2086B52B buffer=6E1EACA6 "
                "calendar=4ECFCF89 contacts=8A80CA8A sums=0090CBEE marks=CA4D50A3 names=4964E956 cartridge=99472337",
            ),
        ),
    ),
    "setup_97": Session(
        "rulers=8 officers=100 women=30 lots=97", 0x5C5D8BDD, (
            Step(
                "setup",
                "s1 r1 yY r17 l299 yY c30 yY yY m340+384 yY r17 r8 yY r17 l300 yY c38 yY yY m352+351+314 yY rE t0 t1 tB t1 t1 t1 yY",
                "39558B391ED2FAB5D884A7154300BE296DAA8D2A31FFF6140CE4ADCA5287A4F5053CF38B7C9BBF43E3736B9E86E8D3754CBC8F3DB68AD0ED1CAC24BD",
                "started draws=4285 seed=C8214906 told=9F1556D6",
                "header=55017E2A cities=698371BA forces=70BA440B officers=0A742D8E seconds=2F811100 global=C0491F2C profiles=9AF370CF "
                "saved=B2C76C9B work1=A0A1ED3C work2=9075F82F work3=4C1F807A city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=3F338A08 skills=81BE26DF status=5B0DD4A0 form=79F2067F options=4F58DECB buffer=3DBA9694 "
                "calendar=2817ACCE contacts=B99E2815 sums=667AEBD6 marks=CA4D50A3 names=B3EF2197 cartridge=0CE70BA7",
            ),
        ),
    ),
    "setup_102": Session(
        "", 0x8237BC23, (
            Step(
                "setup",
                "s0 r2 yY rE t0 t0 t1 t0 yY",
                "0AAEA308CFC617AE4F09D0C0B6A725364FFD",
                "started draws=0 seed=8237BC23 told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=FF73E446 seconds=0AB2D013 global=F9826703 profiles=900E08F2 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=B4B847BE skills=B71A2694 status=84957F6D form=79F2067F options=5643EF8A buffer=D8F49994 "
                "calendar=5CAC24EE contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=3D257E2D cartridge=DEAB7E4E",
            ),
        ),
    ),
    "setup_33": Session(
        "rulers=4 officers=75 women=5 lots=33", 0x79A1BC3C, (
            Step(
                "setup",
                "s3 r12 l295 yY cB c13 yB c16 yY yY m309+310+345 yY r10 l294 yB l296 yY c31 yY yN r8 yY rE t1 t1 t1 t0 yY",
                "D4178167441756AA34F36C38CB8210CD2F8022103A57D778CFA871ECC98272A743825C9281BE08D686EDE7109FC0C1BC839D401CD38D8AB0",
                "started draws=2481 seed=CA547195 told=E85E9CFC",
                "header=94493679 cities=BBF438BE forces=8C1B87B8 officers=AC0FB727 seconds=7B49AC80 global=1DFF93D8 profiles=89E83866 "
                "saved=B2C76C9B work1=DB40B646 work2=541ADDBA work3=79093D6D city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=A0B4F7FE skills=8418E2D2 status=B507BF70 form=79F2067F options=4E9AB4FC buffer=D10EEC9B "
                "calendar=88ADE5FD contacts=5EFBF46D sums=028D750D marks=CA4D50A3 names=B07CD7F0 cartridge=1351BD24",
            ),
        ),
    ),
    "setup_257": Session(
        "rulers=3 officers=8 women=5 lots=257", 0x3163290F, (
            Step(
                "setup",
                "s5 r2 yY rE t0 t0 tB t1 t0 t0 yY",
                "261E3F1EE769D5321E7381BAE7DDDE6A1DEB8590AD72",
                "started draws=1519 seed=CE0BCBBE told=00000000",
                "header=E84237F5 cities=88E91C7D forces=43E0D3DE officers=9E585B0B seconds=23AF9319 global=6942AEAF profiles=81020CCB "
                "saved=B2C76C9B work1=968E0427 work2=90048DF2 work3=542FB6C7 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=E1712571 skills=C99A64FE status=BC3DCF16 form=79F2067F options=385FEE5D buffer=1513D2AF "
                "calendar=97E36178 contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 names=C0EB113D cartridge=CCEE71D0",
            ),
        ),
    ),
    "editor_201": Session(
        "rulers=3 officers=72 women=6 lots=201", 0x569CAEF4, (
            Step(
                "editor",
                "k1 k0 n唐呉朱 yN n龍蘇 yY vﾘｻﾂﾒﾊｵｾﾗﾖｴ yY a21 t1 yY p55+67+47+64+99 yN p60+99+54+64+55 yN p44+71+68+86+63 yY i6 yY t0 lB yB yY k0 kB k1 "
                "k0 n陸孫 yB n夏田龍江 yY v yN vｹﾚﾏ yY a13 t1 yY p66+76+13+70+96 yY i22 yY t0 l293 yY kB yY",
                "331E5B322093ED0CE7D6ED0C91243FE48AFE0978FADB52EC287252EC287252EC28725FC8F6B068FD5619F6B0F63D539C3BB0539C3BB094D2594D5397594D8D2E"
                "23EE0D4623EEFFE823184D2E74453659785EF3646D2953CD559CD9CE3728",
                "done draws=937 seed=7C1BF135 told=3400BA76",
                "profiles=05C5C508 records=FD59426F skills=1F0659E1 status=0DF7BB46 form=D9BFD250 options=2144DF1C buffer=4BDB424D "
                "calendar=B0FFA683 names=806EE1EB cartridge=D059630F",
            ),
        ),
    ),
    "setup_95": Session(
        "rulers=6 officers=15 women=7 lots=95", 0x09BD7023, (
            Step(
                "setup",
                "s5 r2 yY r4 l297 yY c29 yN c29 yY yY m yY rE t1 t1 t1 tB t1 t1 yY",
                "4D2B24DBFCACCEF7A50DD5B75123AE3C6C4C9353D13EAF9C6A326A3AE840AA6169E0FA713DDAFA710FA1",
                "started draws=1479 seed=A8F6E7EA told=00000000",
                "header=2D7D9E96 cities=2A80E819 forces=770E141B officers=2439A271 seconds=54AA5C71 global=0C336F33 profiles=59161508 "
                "saved=B2C76C9B work1=6FD9C03D work2=91A09978 work3=12659E3F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=379B68F3 skills=8A1523AB status=97A79BA2 form=79F2067F options=4E9AB4FC buffer=ADA5F13D "
                "calendar=251093C7 contacts=0A3FC51D sums=DB574E24 marks=CA4D50A3 names=3EFF8170 cartridge=E41FB3A8",
            ),
        ),
    ),
    "setup_150": Session(
        "rulers=3 lots=150", 0xAB648104, (
            Step(
                "setup",
                "s0 r19 l295 yY c36 yY yY r18 l294 yY c37 yY yY rE t1 tB t0 t0 tB t1 t0 t0 yY",
                "6B9D883665995AF0A85E944EFD93494EAA4B216C009385A647EF74D7EF0EAD2F606D224C16A02F17EC9674EDFA72",
                "started draws=2802 seed=B2CAC872 told=ED7281C0",
                "header=2E1F2DE6 cities=DF28EDD7 forces=0E2C5DDC officers=260F03AB seconds=7A538B8F global=66BD5A8E profiles=082168DD "
                "saved=B2C76C9B work1=A65A7AF4 work2=BFD56234 work3=3AF76EBE city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=382E4521 skills=EA81DB68 status=1ABB227A form=79F2067F options=385FEE5D buffer=32AFEBA2 "
                "calendar=9ACE0E9A contacts=F85EAA38 sums=21F80FF0 marks=CA4D50A3 names=A8521807 cartridge=EC0886DA",
            ),
        ),
    ),
    "january_22": Session(
        "rulers=6 officers=29 women=28 lots=22", 0x344AADEC, (
            Step(
                "setup",
                "s4 r1 yY r4 l294 yY c15 yY yY m305+319+315+308+320 yY r3 l296 yY c29 yY yB rE t1 t0 t0 t0 yY",
                "1DDBEFE337FB012569D3B47F85D60716231CE780E85B58F3C5BFE840BDCB19A4622C7398A76EE54F832844838D83",
                "started draws=910 seed=18C72D6E told=6CED2A69",
                "header=2969466D cities=66451DCD forces=33BDF52F officers=0DC95842 seconds=86F2AD9D global=C96C158A profiles=96FF073A "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=CCC03E5B skills=4B275867 status=40D8EB0A form=79F2067F options=2086B52B buffer=27D9270A "
                "calendar=A2CDEACE contacts=9348E7BA sums=1E930AA2 marks=CA4D50A3 names=3D46BE58 cartridge=2C84CC4B",
            ),
            Step(
                "january 224 a295+09=1B00 a295+10=7300 a304+09=24FF a304+10=640A a321+09=0E00 a321+10=7400 a293+09=1004 a293+10=7000",
                "",
                "",
                "done draws=2679 seed=239EAA31 told=2F0C849B",
                "header=5C6BBF11 cities=D95C4EA0 forces=86ABF23A officers=852BBA95 seconds=BA4BF6EA global=3B582342 profiles=96FF073A "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=31A73F8F skills=4B275867 status=40D8EB0A form=79F2067F options=2086B52B buffer=27D9270A "
                "calendar=BC05AC62 contacts=9348E7BA sums=665AA7C7 marks=CA4D50A3 names=E259DB78 cartridge=2C84CC4B",
            ),
            Step(
                "january 232 a304+09=2204 a304+10=6308 a293+09=1F02 a293+10=700A a313+09=1C04 a313+10=7408 a321+09=02FF a321+10=720A",
                "",
                "",
                "done draws=4403 seed=024B2614 told=643C2592",
                "header=90C0B9C9 cities=8BE0774E forces=45F73D39 officers=B110CAC3 seconds=DC0B07D0 global=E93A6570 profiles=96FF073A "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=9F6D5297 skills=4B275867 status=40D8EB0A form=79F2067F options=2086B52B buffer=27D9270A "
                "calendar=6FE0B7D7 contacts=9348E7BA sums=FAF8294A marks=CA4D50A3 names=C03592BE cartridge=2C84CC4B",
            ),
        ),
    ),
    "setup_67": Session(
        "rulers=8 officers=100 women=30 lots=67", 0x53ACA8BB, (
            Step(
                "setup",
                "s1 r17 l293 yY c24 yY yY m yY r16 lB rE t0 t0 t1 t0 yY",
                "694DBAF76C47D8116B8CD13F9293E5BAF0B01428124977DD5BD5C41CA27B31EA59FA",
                "started draws=9 seed=C8A033F0 told=00000000",
                "header=55017E2A cities=B0F42FC0 forces=FB9CD970 officers=009F4CB7 seconds=A6248E84 global=22AD710D profiles=4600E668 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=719DCFC6 skills=73640A94 status=482E7EBA form=79F2067F options=5643EF8A buffer=CCF27F0A "
                "calendar=B0D5F668 contacts=3499A805 sums=4088AC98 marks=CA4D50A3 names=DBB6B4F1 cartridge=269FEF16",
            ),
        ),
    ),
    "setup_164": Session(
        "rulers=2 officers=2 women=0 lots=164", 0x64F7BD1F, (
            Step(
                "setup",
                "s2 r9 l294 yY c29 yB c31 yY yY m301 yY r10 l293 yY c28 yN c28 yY yY m302+301 yY r8 rE t0 t0 t1 t1 yY",
                "A2E79D678155DE771A7F1DD7742B70A18439C52C4583DF7D6E67CFE71E31603FC88FB68184CEDBF3C5CF38A3B52FCD97525E3439A7A8C886",
                "started draws=1319 seed=A23A19F6 told=7BAC7675",
                "header=9687EE1B cities=1DC1F094 forces=E9DFDE93 officers=0FBF2726 seconds=644D89D7 global=D4A0907E profiles=05A6BA89 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=86C4AF4D skills=2720BFE4 status=3520D143 form=79F2067F options=5643EF8A buffer=C4B0D6D2 "
                "calendar=01AC8295 contacts=62FAB16F sums=15561A9F marks=CA4D50A3 names=433C7672 cartridge=9A1CFBA3",
            ),
        ),
    ),
    "setup_89": Session(
        "rulers=3 officers=15 women=4 lots=89", 0x20A4E54F, (
            Step(
                "setup",
                "s5 r5 l293 yY c0 yY yY m305 yY r1 yY r4 l294 yY c29 yY yN r3 l295 yY c15 yN c15 yY yY m313 yY rE t0 t1 t0 t1 yY",
                "512012E5E4D603E36254B70CEF2CFD242114E135765E67057855CB235B7A138851E5AF116AD41B8C2C10FCD25ADA8A1810EA39EB0F3C6911D8CD47048485432E"
                "4B58",
                "started draws=2083 seed=890E881A told=3244AF11",
                "header=30A4EF17 cities=C095B205 forces=939F35E6 officers=26905E5F seconds=040C06D4 global=DA55B732 profiles=F3DCF901 "
                "saved=B2C76C9B work1=1F5C0391 work2=EA0D95FA work3=D965B7B3 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=2DEA2858 skills=1D0F3CE1 status=A21184E7 form=79F2067F options=385FEE5D buffer=717ADB31 "
                "calendar=0CF73945 contacts=10017229 sums=4AE022BD marks=CA4D50A3 names=47869AFF cartridge=24D85F0D",
            ),
        ),
    ),
    "empty": Session(
        "", 0x00000056, (
            Step(
                "setup",
                "s0 r3 yY rE t0 t0 t0 t0 yY",
                "E97040D63DE488ECCC0253CB35ACF2073923",
                "started draws=0 seed=00000056 told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=FF73E446 seconds=0AB2D013 global=5DFD752A profiles=900E08F2 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=B4B847BE skills=B71A2694 status=84957F6D form=79F2067F options=2144DF1C buffer=D8F49994 "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=3D257E2D cartridge=DEAB7E4E",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=00000056 told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=FF73E446 seconds=0AB2D013 global=5DFD752A profiles=900E08F2 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=B4B847BE skills=B71A2694 status=84957F6D form=79F2067F options=2144DF1C buffer=D8F49994 "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=3D257E2D cartridge=A3EEBC71",
            ),
            Step(
                "load",
                "yY",
                "B2B6",
                "loaded draws=0 seed=00000056 told=536F7C7E",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=FF73E446 seconds=0AB2D013 global=BB9B3472 profiles=900E08F2 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=B4B847BE skills=B71A2694 status=84957F6D form=79F2067F options=2144DF1C buffer=D8F49994 "
                "calendar=C647517E contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=3D257E2D cartridge=A3EEBC71",
            ),
        ),
    ),
    "setup_20": Session(
        "rulers=2 officers=5 women=0 lots=20", 0x6188D437, (
            Step(
                "setup",
                "s2 r5 yB r5 yY r0 yY r7 yY r3 yY r4 yY r1 yY r6 yB r6 yN r2 yY r9 l294 yY c38 yY yY m305 yY r8 rE t0 t0 t0 tB t0 tB t0 t0 yY",
                "2D47941135C88EDB35C84E35459BB5997692953FAA385DFC4779A2AD720200012214A9742214A974D3CC5639220CBB2FC02E7E38BDE0954AC0D1F6A020C4C89E"
                "57573130F69B3130F69B3130F69B1BD8",
                "started draws=880 seed=6AECEFC7 told=46525841",
                "header=680AA47A cities=AECA0B10 forces=7E6ED901 officers=2CF0FD77 seconds=31ADBB66 global=5C32C127 profiles=D29FC617 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=A58B751C skills=209E9429 status=8414F218 form=79F2067F options=2144DF1C buffer=4CD2403E "
                "calendar=5F0CF247 contacts=F998DA34 sums=207441C2 marks=CA4D50A3 names=22C9AA7D cartridge=9E95A0D7",
            ),
        ),
    ),
    "only_children": Session(
        "rulers=1 officers=2 lots=92 r1.age=45 o1.parent=r1 o1.age=20 o2.parent=r1 o2.age=17", 0x0000005D, (
            Step(
                "setup",
                "s0 r18 l293 yY c13 yY yY yY rE t0 t0 t0 t0 yY",
                "144D4586474552C7506A4E589038F0C51EBB7630E9F98F9E4835735C",
                "started draws=1308 seed=F15E2901 told=D5981C37",
                "header=EB208485 cities=93A19E11 forces=42254DE8 officers=E6A88E10 seconds=1F0AF10F global=ABA13C8C profiles=58EBA075 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=AD632DE8 skills=7BB3A8BF status=80CA4068 form=79F2067F options=2144DF1C buffer=064FB54A "
                "calendar=99180C01 contacts=6CA0F778 sums=8C857868 marks=CA4D50A3 names=CE1D02F4 cartridge=39B9A720",
            ),
            Step(
                "january 195",
                "",
                "",
                "done draws=96 seed=30C531A1 told=00000000",
                "header=6770F511 cities=13460042 forces=BCCC9158 officers=8C512C1B seconds=6A85577E global=CADCF005 profiles=58EBA075 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=AD632DE8 skills=7BB3A8BF status=80CA4068 form=79F2067F options=2144DF1C buffer=064FB54A "
                "calendar=20C28FA3 contacts=6CA0F778 sums=A90B220C marks=CA4D50A3 names=74C115BA cartridge=39B9A720",
            ),
        ),
    ),
    "damaged": Session(
        "rulers=4 officers=20 women=5 lots=85 damaged", 0x00000055, (
            Step(
                "editor",
                "k0 k0 n戴潘廖 yY vﾓｿﾜﾖﾗﾕﾎﾗﾌｸ yY a33 t1 p100+61+74+59+61 yY i2 yY k0 k0 n秦胡唐周 yY vｽｼ yY a31 t0 p87+83+70+60+60 yY i6 yY kB yY",
                "2B1A4336B0CD6E44F70559C58E364DF0BC392EEF4299D45023CB4BE75AA6842F9CC932094F9F42F8AB5EFF4C560F6D8ED6C07597",
                "done draws=911 seed=9F464DBC told=0307FF70",
                "profiles=05A4CC24 records=A7459A26 skills=4B5B1B87 status=D50B45F0 form=6221C911 options=2144DF1C buffer=7170E0C1 "
                "calendar=B0FFA683 names=19DABCD0 cartridge=51B2AD23",
            ),
            Step(
                "setup",
                "s0 r2 yY r18 l294 yY c3 yY yY rE t0 t0 t0 t0 yY",
                "F3D69BCFF7012F697F14FA273EA24F8868CD767E7870E7B981DE46756554",
                "started draws=442 seed=F0215282 told=E342AC88",
                "header=EB208485 cities=2C276EBD forces=A535BCBE officers=061B1BEE seconds=0412F1C3 global=1E10919A profiles=05A4CC24 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=4DD0B816 skills=4B5B1B87 status=D50B45F0 form=6221C911 options=2144DF1C buffer=7170E0C1 "
                "calendar=99180C01 contacts=6B4B9673 sums=E438C7A4 marks=CA4D50A3 names=CA9A61F7 cartridge=51B2AD23",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=F0215282 told=00000000",
                "header=EB208485 cities=2C276EBD forces=A535BCBE officers=061B1BEE seconds=0412F1C3 global=1E10919A profiles=05A4CC24 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=4DD0B816 skills=4B5B1B87 status=D50B45F0 form=6221C911 options=2144DF1C buffer=7170E0C1 "
                "calendar=99180C01 contacts=6B4B9673 sums=E438C7A4 marks=CA4D50A3 names=CA9A61F7 cartridge=50587134",
            ),
            Step(
                "load",
                "yY",
                "6C7D",
                "loaded draws=0 seed=F0215282 told=EAD03FF7",
                "header=EB208485 cities=2C276EBD forces=A535BCBE officers=061B1BEE seconds=0412F1C3 global=F876D0C2 profiles=05A4CC24 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=4DD0B816 skills=4B5B1B87 status=D50B45F0 form=6221C911 options=2144DF1C buffer=7170E0C1 "
                "calendar=C647517E contacts=6B4B9673 sums=E438C7A4 marks=CA4D50A3 names=CA9A61F7 cartridge=50587134",
            ),
        ),
    ),
    "editor_97": Session(
        "rulers=8 officers=100 women=30 lots=97", 0x57422481, (
            Step(
                "editor",
                "k1 k1 l356 f1 yY a1 yY t0 l300 l295 yB f2 yY t1 i38 i58 i11 i33 i68 i21 i64 i47 i50 i56 i26 i54 i17 i45 i46 i19 i46 i36 i19 i58 "
                "i40 i19 i38 i22 i28 i15 i47 i15 i25 i65 i57 i4 i36 i43 i41 i51 i30 i42 i49 i67 i46 i7 i31 i55 i8 i44 i22 i47 i65 i68 i44 i69 i65 "
                "i51 i30 i22 i32 i1 i67 i38 i14 i22 i4 i8 i10 i2 i43 i33 i54 i7 i60 i20 i15 i38 i65 i29 i49 i8 i53 i55 i25 i10 i46 i30 i28 i41 i24 "
                "i3 i70 i25 i16 i6 i11 i25 i64 i44 i61 i37 i69 i4 i2 i24 i34 i10 i27 i38 i32 i46 i42 i62 i13 i36 i16 i46 i19 i59 i17 i2 i36 i69 i20 "
                "i15 i66 i64 i21 i16 i56 i54 i1 i11 i14 i34 i41 i60 i44 i13 i1 i8 i16 i2 i4 i17 i4 i54 i46 i31 i49 i18 i39 i18 i25 i25 i12 i57 i46 "
                "i1 i5 i32 i26 i58 i43 i23 i40 i7 i69 i64 i42 i8 i32 i13 i48 i28 i10 i66 i24 i8 i8 i14 i54 i68 i52 yB yY kB yY",
                "7DAB1587D6C10DFACE891168E1AD7FE042107D086E2892B3B961E487C80621F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F5"
                "21F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F5"
                "21F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F5"
                "21F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F5"
                "21F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F5"
                "21F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F521F5"
                "21F521F521F531153D2FD2F7BF1A",
                "done draws=1737 seed=DB2B693E told=73383312",
                "profiles=FE229641 records=5F6CD15A skills=81BE26DF status=2CDD9DD8 form=930B7B78 options=2144DF1C buffer=0B72015F "
                "calendar=B0FFA683 names=42990E6D cartridge=DBCD843A",
            ),
        ),
    ),
    "january_135": Session(
        "rulers=5 officers=72 women=4 lots=135", 0xD107310F, (
            Step(
                "setup",
                "s3 r11 l294 yY c38 yY yY m305+323+332 yN yY m yY r12 l297 yN l295 yY c17 yY yY m304 yY r10 l296 yY c20 yY yY m357+339 yN yY m359 "
                "yY rE t0 t0 t0 t1 yY",
                "01B73D8F942A57D1B5B17074B3AC408FC69621FE0B6ECFCB3362DCCDC17BC825AE9D9C6B7D352EC1B5AC6924FD9C67FF2C22895D299B031924A65A314CA8E823"
                "3A87FA080DAC9265F40233A9745C",
                "started draws=5290 seed=793DDABD told=6E42C397",
                "header=771D0D99 cities=76FBBDEC forces=A5E622C9 officers=E10C36F2 seconds=E36FFEB6 global=9B02BBC6 profiles=E57B0011 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=7C9B248B skills=C11156F5 status=36D2A57D form=79F2067F options=2144DF1C buffer=FCE1553C "
                "calendar=398815D9 contacts=641BDDF0 sums=B301B119 marks=CA4D50A3 names=303AB5EB cartridge=E96AF1E9",
            ),
            Step(
                "january 216 a293+09=020B a293+10=6100 b293+01=05 b293+08=0800 a294+09=1EFF a294+10=7508 a296+09=2501 a296+10=770A b296+01=05 "
                "b296+08=0800 f5+2A=05 a329+09=0F01 a329+10=6002 a306+09=0DFF a306+10=6108 f7+2A=05 a321+09=0A02 a321+10=5700 a352+09=0E01 "
                "a352+10=6508 b352+01=0A b352+08=0800",
                "",
                "",
                "done draws=114 seed=096F1B93 told=00000000",
                "header=BBB60B41 cities=7B1D737D forces=3EADC339 officers=80659421 seconds=AF98357C global=ED7C83F4 profiles=E57B0011 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=37DB05F7 skills=C11156F5 status=36D2A57D form=79F2067F options=2144DF1C buffer=FCE1553C "
                "calendar=EA6D0E6C contacts=641BDDF0 sums=D6CBC851 marks=CA4D50A3 names=0CB41A5B cartridge=E96AF1E9",
            ),
            Step(
                "january 231 a294+09=0C03 a294+10=7602 a293+09=2400 a293+10=6500 b293+01=01 b293+08=0800 a296+09=030C a296+10=750A b296+01=09 "
                "b296+08=0800 a329+09=1200 a329+10=6702 b329+01=0C b329+08=0800 b294+08=0008 a321+09=2901 a321+10=5500 b296+08=0008 f3+2A=05 "
                "a352+09=0EFF a352+10=6500 b352+01=03 b352+08=0800 b43+08=0008 a331+09=2001 a331+10=5200",
                "",
                "",
                "done draws=115 seed=35C0239E told=00000000",
                "header=FD9E338B cities=D50458C8 forces=BBC1CBE6 officers=F7DC3302 seconds=35D1464D global=5FE454C8 profiles=E57B0011 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=2C5B136E skills=C11156F5 status=36D2A57D form=79F2067F options=2144DF1C buffer=FCE1553C "
                "calendar=B6804FBD contacts=641BDDF0 sums=8CB065E9 marks=CA4D50A3 names=596B1838 cartridge=E96AF1E9",
            ),
        ),
    ),
    "captive": Session(
        "rulers=3 officers=60 women=20 lots=78", 0x0000004F, (
            Step(
                "setup",
                "s0 r2 yY rE t0 t0 t0 t0 yY",
                "33FC156379ADA1C5F96266AB00CCC7675D04",
                "started draws=60 seed=FFF22FB3 told=00000000",
                "header=0874BF65 cities=E09BB798 forces=4F57F9D2 officers=BC0E1891 seconds=415174BA global=6EB888D5 profiles=D311B4F6 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=F7C5BB69 skills=8A54068E status=0ABD1C74 form=79F2067F options=2144DF1C buffer=89EB563D "
                "calendar=99180C01 contacts=3DE8A227 sums=62DFBECE marks=CA4D50A3 names=F7453B00 cartridge=694FEA46",
            ),
            Step(
                "january 216 a293+09=0501 a293+10=4402 a294+09=0501 a294+10=4402 a302+09=0501 a302+10=4402 a303+09=0501 a303+10=4402 a306+09=0501 "
                "a306+10=4402 a310+09=0501 a310+10=4402 a312+09=0501 a312+10=4402 a313+09=0501 a313+10=4402 a315+09=0501 a315+10=4402 a316+09=0501 "
                "a316+10=4402 a318+09=0501 a318+10=4402 a319+09=0501 a319+10=4402 a327+09=0501 a327+10=4402 a331+09=0501 a331+10=4402 a334+09=0501 "
                "a334+10=4402 a342+09=0501 a342+10=4402 a343+09=0501 a343+10=4402 a5+11=08",
                "",
                "",
                "done draws=205 seed=69FAD574 told=00000000",
                "header=201762B5 cities=421B8C3A forces=57893719 officers=7851EA71 seconds=E185AB1F global=1697296B profiles=D311B4F6 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=69CF63EC skills=8A54068E status=0ABD1C74 form=79F2067F options=2144DF1C buffer=89EB563D "
                "calendar=0113A2DE contacts=3DE8A227 sums=1592ABD7 marks=CA4D50A3 names=0F7F4899 cartridge=694FEA46",
            ),
        ),
    ),
    "january_145": Session(
        "rulers=8 officers=100 women=30 lots=145", 0x1F9A7B43, (
            Step(
                "setup",
                "s1 r5 yY r18 l297 yB l297 yY c20 yY yY yY rE t0 t1 t1 t1 yN s1 r5 yY rE t0 t0 t0 t1 yY",
                "2600661AFE32DEEBCC3D7271B57D727168645B5BDECC1E43921D0CD993105091C300702A028125F8097829A1919C0E55CDD45E455E9D",
                "started draws=2267 seed=04FB3606 told=AA849D8E",
                "header=B65545CA cities=A3C96A3F forces=93801BD7 officers=9EB51AD5 seconds=E05F1193 global=74E11CD4 profiles=BC41EE10 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EFB799A4 skills=D5C9A972 status=8C67B1BE form=79F2067F options=2144DF1C buffer=0C87A31B "
                "calendar=EE7586BA contacts=66EE71F1 sums=93155183 marks=CA4D50A3 names=2360722D cartridge=9F83A32E",
            ),
            Step(
                "january 195 a297+09=03FF a297+10=5700 b15+08=0008 f3+2A=05 a303+09=0600 a303+10=7300 b64+08=0008 a300+09=2502 a300+10=7200 "
                "b64+08=0008 a336+09=2500 a336+10=5200 b64+08=0008 a316+09=0D03 a316+10=5000 b316+01=07 b316+08=0800 a324+09=130D a324+10=6600 "
                "a298+09=0600 a298+10=5402 f2+2A=05 a329+09=0A0F a329+10=5700 b329+01=05 b329+08=0800 f13+2A=05 a322+09=0E0F a322+10=640A "
                "a367+09=270E a367+10=600A b155+08=0008 a341+09=2603 a341+10=7702 a296+09=2803 a296+10=750A a368+09=0E01 a368+10=5500",
                "",
                "",
                "done draws=97 seed=C69B9E67 told=00000000",
                "header=AFC02511 cities=F09368EA forces=607CD7C5 officers=D92F30A2 seconds=6FDE7969 global=A7040761 profiles=BC41EE10 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=2C91A53B skills=D5C9A972 status=8C67B1BE form=79F2067F options=2144DF1C buffer=0C87A31B "
                "calendar=22DF8624 contacts=66EE71F1 sums=DE005C2D marks=CA4D50A3 names=38433CEB cartridge=9F83A32E",
            ),
            Step(
                "january 198 a296+09=000D a296+10=7702 b296+01=09 b296+08=0800 f8+2A=05 a300+09=1F01 a300+10=7402 a297+09=1B03 a297+10=5200 "
                "b105+08=0008 a319+09=0DFF a319+10=6300 a336+09=0D0D a336+10=5202 b183+08=0008 f15+2A=05 a316+09=0B01 a316+10=5500 a324+09=1501 "
                "a324+10=6702 f4+2A=05 a303+09=16FF a303+10=770A a329+09=160F a329+10=5408 b183+08=0008 a367+09=0B00 a367+10=620A b367+01=0D "
                "b367+08=0800",
                "",
                "",
                "done draws=911 seed=09747756 told=B4560892",
                "header=D000C6A6 cities=D8BDA6E9 forces=092154BC officers=D18A8F15 seconds=909219A3 global=8C102305 profiles=BC41EE10 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=08BB4AB0 skills=D5C9A972 status=8C67B1BE form=79F2067F options=2144DF1C buffer=0C87A31B "
                "calendar=6A3F8840 contacts=66EE71F1 sums=D09897F8 marks=CA4D50A3 names=AA372451 cartridge=9F83A32E",
            ),
        ),
    ),
    "again": Session(
        "rulers=8 officers=50 women=16 lots=88", 0x00000058, (
            Step(
                "setup",
                "s1 r3 yY r16 l298 yY c9 yY yY m329+350 yY rB sB",
                "5C2AAE2ECE3AADC1D95BE3C707B9F48666E5884FEB05D240A49D",
                "left draws=2 seed=BBC12A96 told=00000000",
                "profiles=CAF8B261 records=BBEEBF8E skills=12E84277 status=697C8A23 form=79F2067F options=2144DF1C buffer=57A64AE8 "
                "calendar=5C867405 names=89C25BDE cartridge=ED936DAE",
            ),
            Step(
                "editor",
                "k1 k1 lB kB",
                "B32BDB07B09E62A6",
                "done draws=0 seed=BBC12A96 told=00000000",
                "profiles=CAF8B261 records=3831C1FB skills=12E84277 status=24521225 form=79F2067F options=2144DF1C buffer=57A64AE8 "
                "calendar=B0FFA683 names=89C25BDE cartridge=ED936DAE",
            ),
            Step(
                "setup",
                "s4 r0 yY r3 l299 yY c15 yY yY m346+317 yY r4 lB r5 l295 yY c29 yY yY m yY rE t0 t0 t0 t1 yY",
                "4A850E57F39154475FF45045BCF23E32A4C03A7A44D9F7C6DB9B276BA44DB2890335A75A6EE460FC1DE98E99ADF13238545F93F4C223",
                "started draws=498 seed=ADB4C9D4 told=D12A4128",
                "header=2969466D cities=BEF13BF0 forces=088230A8 officers=8B392F0B seconds=74CAA1BD global=D8B7BE68 profiles=CAF8B261 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=4A304912 skills=12E84277 status=24521225 form=79F2067F options=2144DF1C buffer=57A64AE8 "
                "calendar=D58A309E contacts=D076111C sums=45D13695 marks=CA4D50A3 names=62068E08 cartridge=ED936DAE",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=ADB4C9D4 told=00000000",
                "header=2969466D cities=BEF13BF0 forces=088230A8 officers=8B392F0B seconds=74CAA1BD global=D8B7BE68 profiles=CAF8B261 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=4A304912 skills=12E84277 status=24521225 form=79F2067F options=2144DF1C buffer=57A64AE8 "
                "calendar=D58A309E contacts=D076111C sums=45D13695 marks=CA4D50A3 names=62068E08 cartridge=E5FC59EF",
            ),
            Step(
                "load",
                "yY",
                "03A7",
                "loaded draws=0 seed=ADB4C9D4 told=A15F38B6",
                "header=2969466D cities=BEF13BF0 forces=088230A8 officers=8B392F0B seconds=74CAA1BD global=3ED1FF30 profiles=CAF8B261 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=4A304912 skills=12E84277 status=697C8A23 form=79F2067F options=2144DF1C buffer=57A64AE8 "
                "calendar=8AD56DE1 contacts=D076111C sums=45D13695 marks=CA4D50A3 names=62068E08 cartridge=E5FC59EF",
            ),
        ),
    ),
    "whole": Session(
        "rulers=3 officers=30 women=8 lots=87", 0x00000057, (
            Step(
                "editor",
                "k0 k0 n何金李 yY vｶﾐﾑﾘﾝｵﾜｽﾁｼ yY a29 t1 p50+80+80+80+50 yY i5 yY k1 k0 n魏 yY vﾆｲﾙﾖﾁﾏﾗｴｴﾓ yY a4 t1 yY p56+53+84+76+61 yY i4 yY t1 l302 "
                "yY k1 k1 l327 f1 yY a3 yY t1 l319 yY k0 kB k0 k0 n石 yY v yY a30 t1 p64+100+68+68+55 yY i4 yY k0 k0 n主 yY vﾄｱｸ yY a44 t0 "
                "p70+71+74+100+75 yY i6 i1 yY k0 k0 n徐付 yY vｳｾ yY a22 t0 p55+100+55+56+79 yY i5 yY kB yY",
                "A388CBA42C05F28C7443DA834D556805B4230B1A54020FEA217E4952D7151A8A1CD3B21389A5A506408AABC987AF0C27E9D6779BAB4269E91A30721C3B281782"
                "CF599B0E7D0EE34369534BAED19EB9B2D19EB9B2D36D0DE4AA2B04EB4F81B89797F505231495568137AC5F805F0C8185A1F10F310EBCFE0631DF43B2869968C1"
                "42654F22270E470A9983451FEBDF8112BA40C912D95F6578D9BC416FDA83",
                "done draws=1024 seed=4567BC57 told=94142699",
                "profiles=264C8BCA records=2C93995E skills=BC7787E3 status=436148AF form=3B9AD973 options=2144DF1C buffer=D0D8AB95 "
                "calendar=B0FFA683 names=C4008A2C cartridge=A9019CA9",
            ),
            Step(
                "setup",
                "s0 r3 yY r18 l294 yY c3 yY yY m301 yY r19 l297 yY c38 yY yY m317 yY rE t0 t0 t0 t0 yY",
                "B695F7008A323F3A675A971A6A271B0D3C480A220F5669EF3AD3D1492DFE0118C2C03BEF937B5A5E02859D4CFB2B3C806AA6",
                "started draws=1779 seed=06FF18B2 told=6499EDB6",
                "header=2E1F2DE6 cities=07C25B5A forces=48C38B33 officers=BB70CCE4 seconds=37AF17C3 global=D6CCB0D1 profiles=264C8BCA "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=F0BB6F1C skills=BC7787E3 status=436148AF form=3B9AD973 options=2144DF1C buffer=D0D8AB95 "
                "calendar=99180C01 contacts=0B8C83B7 sums=1CE209C8 marks=CA4D50A3 names=6546ED66 cartridge=A9019CA9",
            ),
            Step(
                "january 192",
                "",
                "",
                "done draws=96 seed=4C75E6D2 told=00000000",
                "header=88F0FD1F cities=6AE7B9FE forces=8A93C378 officers=E5AB0D14 seconds=0B1C4690 global=B4BFC756 profiles=264C8BCA "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=44F2D5B0 skills=BC7787E3 status=436148AF form=3B9AD973 options=2144DF1C buffer=D0D8AB95 "
                "calendar=AE4D8840 contacts=0B8C83B7 sums=3EDA09D0 marks=CA4D50A3 names=7406F971 cartridge=A9019CA9",
            ),
            Step(
                "january 197",
                "",
                "",
                "done draws=67 seed=A7A8C019 told=00000000",
                "header=F7301EA8 cities=5AB34F52 forces=4B82A3A4 officers=1E7669A5 seconds=0CE8CDED global=4F404389 profiles=264C8BCA "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=51A253B5 skills=BC7787E3 status=436148AF form=3B9AD973 options=2144DF1C buffer=D0D8AB95 "
                "calendar=E6AD8624 contacts=0B8C83B7 sums=DBDC0395 marks=CA4D50A3 names=9EBDE378 cartridge=A9019CA9",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=A7A8C019 told=00000000",
                "header=F7301EA8 cities=5AB34F52 forces=4B82A3A4 officers=1E7669A5 seconds=0CE8CDED global=4F404389 profiles=264C8BCA "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=51A253B5 skills=BC7787E3 status=436148AF form=3B9AD973 options=2144DF1C buffer=D0D8AB95 "
                "calendar=E6AD8624 contacts=0B8C83B7 sums=DBDC0395 marks=CA4D50A3 names=9EBDE378 cartridge=5FE0FEB4",
            ),
            Step(
                "load",
                "yY",
                "5A86",
                "loaded draws=0 seed=A7A8C019 told=6AFF2DB3",
                "header=F7301EA8 cities=5AB34F52 forces=4B82A3A4 officers=1E7669A5 seconds=0CE8CDED global=A92602D1 profiles=264C8BCA "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=51A253B5 skills=BC7787E3 status=436148AF form=3B9AD973 options=2144DF1C buffer=D0D8AB95 "
                "calendar=B9F2DB5B contacts=0B8C83B7 sums=DBDC0395 marks=CA4D50A3 names=9EBDE378 cartridge=5FE0FEB4",
            ),
        ),
    ),
    "every_ruler": Session(
        "rulers=2 officers=3 lots=141", 0x0000008D, (
            Step(
                "setup",
                "s0 r0 yN r1 yN r2 yN r3 yN r4 yN r5 yN r6 yN r7 yN r8 yN r9 yN r10 yN r11 yN r12 yN r13 yN r14 yN r15 yN r16 yN r17 yN rB s1 r0 yN "
                "r1 yN r2 yN r3 yN r4 yN r5 yN r6 yN r7 yN r8 yN r9 yN r10 yN r11 yN r12 yN r13 yN r14 yN r15 yN rB s2 r0 yN r1 yN r2 yN r3 yN r4 "
                "yN r5 yN r6 yN r7 yN rB s3 r0 yN r1 yN r2 yN r3 yN r4 yN r5 yN r6 yN r7 yN r8 yN r9 yN rB s4 r0 yN r1 yN r2 yN rB s5 r0 yN r1 yN "
                "r2 yN rB sB",
                "2CBA7FB0EFAC45F23F39D96C20A141BF0282D1E0CD7BFBB50125FAD04489BD1F15C7D3B48C0F026A1DB6CAAE4B9FB7D6498F69340E4BC1599552E32C6FB8BC21"
                "9EA74090F151F52C1818F4B4E0AF41C56C5720B4BCC2BC2AAED9297A5D1379DAF6A426D752E94FA1C39218AC983341C590AE38309DAF4A526D490C4571E9DC45"
                "5D877428C69E565D3C740950A29D405DB2FB0D998EBC319C75AD8048531E235FDFC3D657C3D2E04917FBACE84FAAA0910F949CEBE07A9E864CDC6D6F2A289A2A"
                "A7B0615CE0F67535FE1D6B2B2A34278A72652BF374D2E6E429DDD2914CB9CB8B01B77E5D95E9F081116873102CC8EF1CD89DED368647F2AB0690713AEE61ED36"
                "E2B1",
                "left draws=0 seed=0000008D told=00000000",
                "profiles=41F63CF7 records=CDA402F4 skills=CD133FB6 status=442FC48A form=79F2067F options=2144DF1C buffer=60E2763B "
                "calendar=BDD2C961 names=39D3C97B cartridge=DA66A69A",
            ),
            Step(
                "look",
                "",
                "",
                "seen draws=0 seed=0000008D told=00000000",
                "header=E84237F5 cities=98ED02A0 forces=01EA065D officers=FC932AA1 seconds=C84C6A92 global=FA80BDD9 profiles=41F63CF7 "
                "saved=B2C76C9B work1=C446EAB8 work2=ECBB4B55 work3=6522DF69 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=CDA402F4 skills=CD133FB6 status=442FC48A form=79F2067F options=2144DF1C buffer=60E2763B "
                "calendar=BDD2C961 contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 events=BAF465AE list=12006016 coloured=49CE295C names=A8696D62 "
                "cartridge=DA66A69A",
            ),
        ),
    ),
    "only_chosen": Session(
        "rulers=3 officers=9 women=3 lots=142", 0x0000008E, (
            Step(
                "setup",
                "s1 rB sB",
                "3ACDA39B513D",
                "left draws=0 seed=0000008E told=00000000",
                "profiles=4993AB5E records=890595AD skills=00EE1AED status=A1BBEAB2 form=79F2067F options=2144DF1C buffer=AF2DE7CD "
                "calendar=5C867405 names=A4406C47 cartridge=84CB7956",
            ),
            Step(
                "look",
                "",
                "",
                "seen draws=0 seed=0000008E told=00000000",
                "header=B65545CA cities=A3C96A3F forces=93801BD7 officers=F80716DC seconds=425F5CD8 global=0D53E1B7 profiles=4993AB5E "
                "saved=B2C76C9B work1=C446EAB8 work2=ECBB4B55 work3=6522DF69 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=890595AD skills=00EE1AED status=A1BBEAB2 form=79F2067F options=2144DF1C buffer=AF2DE7CD "
                "calendar=5C867405 contacts=66EE71F1 sums=93155183 marks=CA4D50A3 events=BAF465AE list=8324661C coloured=00000000 names=F00251F7 "
                "cartridge=84CB7956",
            ),
            Step(
                "setup",
                "s0 r8 yY r18 l295 yY c20 yY yY m yY rE t0 t0 t0 t0 yY",
                "513D07805F220CA4EEA50D01901A08B32231DEF252FAEEEC14EB8B22ED452AEE96EE",
                "started draws=18 seed=F597CCEC told=00000000",
                "header=EB208485 cities=9F20DCAA forces=D4D34BDB officers=79D9B3F3 seconds=55BFC009 global=E8472189 profiles=4993AB5E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=3212100B skills=00EE1AED status=A1BBEAB2 form=79F2067F options=2144DF1C buffer=AF2DE7CD "
                "calendar=99180C01 contacts=C97693AB sums=4D7CA3A4 marks=CA4D50A3 names=3A0F51B8 cartridge=84CB7956",
            ),
            Step(
                "start",
                "",
                "",
                "done draws=433 seed=50176885 told=BEE4F029",
                "header=EB208485 cities=9F20DCAA forces=D4D34BDB officers=79D9B3F3 seconds=55BFC009 global=E8472189 profiles=4993AB5E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=3212100B skills=00EE1AED status=A1BBEAB2 form=79F2067F options=2144DF1C buffer=AF2DE7CD "
                "calendar=99180C01 contacts=C97693AB sums=4D7CA3A4 marks=CA4D50A3 events=709CF438 names=3A0F51B8 cartridge=84CB7956",
            ),
            Step(
                "january 190",
                "",
                "",
                "done draws=916 seed=8AB483F1 told=BE4F4BD8",
                "header=C19F25E8 cities=635B7083 forces=C5524BC1 officers=2D17F123 seconds=55BFC009 global=94FC10A2 profiles=4993AB5E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=333F4B5D skills=00EE1AED status=A1BBEAB2 form=79F2067F options=2144DF1C buffer=AF2DE7CD "
                "calendar=17970BE2 contacts=C97693AB sums=AA6DC68A marks=CA4D50A3 names=2F184963 cartridge=84CB7956",
            ),
            Step(
                "look",
                "",
                "",
                "seen draws=0 seed=8AB483F1 told=00000000",
                "header=C19F25E8 cities=635B7083 forces=C5524BC1 officers=2D17F123 seconds=55BFC009 global=CE6E9339 profiles=4993AB5E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=333F4B5D skills=00EE1AED status=A1BBEAB2 form=79F2067F options=2144DF1C buffer=AF2DE7CD "
                "calendar=3E70A160 contacts=C97693AB sums=AA6DC68A marks=CA4D50A3 events=709CF438 list=FF95CC74 coloured=C603B3C2 names=2F184963 "
                "cartridge=84CB7956",
            ),
            Step(
                "setup",
                "s4 r3 l295 yY c29 yY yY m305+303+302 yY rB sB",
                "29567C7AB01153B56D389227E9AF156C1748F950E615",
                "left draws=435 seed=51A5FC54 told=F9C9AC90",
                "profiles=4993AB5E records=890595AD skills=00EE1AED status=A1BBEAB2 form=79F2067F options=2144DF1C buffer=AF2DE7CD "
                "calendar=6779C221 names=A4406C47 cartridge=84CB7956",
            ),
            Step(
                "look",
                "",
                "",
                "seen draws=0 seed=51A5FC54 told=00000000",
                "header=0F02D4EE cities=2A5185AE forces=99C628D7 officers=480CF3B4 seconds=55BFC009 global=310C4EE1 profiles=4993AB5E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=890595AD skills=00EE1AED status=A1BBEAB2 form=79F2067F options=2144DF1C buffer=AF2DE7CD "
                "calendar=6779C221 contacts=54B61C95 sums=BB05C75C marks=CA4D50A3 events=709CF438 list=AE8C520F coloured=00000000 names=69073B93 "
                "cartridge=84CB7956",
            ),
            Step(
                "setup",
                "s2 r0 yY r5 yY r8 l293 yY c24 yY yY m yY rE t1 t1 t1 tB tB tB tB sB",
                "E6159FD9FB2AE98B7EDF9C0F5B58377504098FBC355B71F1F1DD4EDA08824AA389221AB3DD18B095D8312770",
                "left draws=2 seed=7FE31CF2 told=00000000",
                "profiles=4993AB5E records=890595AD skills=00EE1AED status=A1BBEAB2 form=79F2067F options=21FAF90E buffer=AF2DE7CD "
                "calendar=5F0CF247 names=A4406C47 cartridge=84CB7956",
            ),
            Step(
                "look",
                "",
                "",
                "seen draws=0 seed=7FE31CF2 told=00000000",
                "header=8B5E9F9A cities=4CCD097A forces=A374A3C6 officers=007E1DC6 seconds=55BFC009 global=E0F44FC1 profiles=4993AB5E "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=890595AD skills=00EE1AED status=A1BBEAB2 form=79F2067F options=21FAF90E buffer=AF2DE7CD "
                "calendar=5F0CF247 contacts=BD696DDA sums=39BFDE43 marks=CA4D50A3 events=709CF438 list=AEB9A7C2 coloured=8F36D3B0 names=C6A65F47 "
                "cartridge=84CB7956",
            ),
            Step(
                "editor",
                "k1 k0 n陳朱呂 yY vﾕ yY a39 t1 yY p99+52+67+67+53 yY i27 yN yY kB yY",
                "1958717405AEC83149F5E7357E17AD2184D6FC677644E1D5E5CFB773321E07C4",
                "done draws=1011 seed=2CD5D589 told=7F3E8AA1",
                "profiles=7CC05143 records=0A3999E1 skills=636687D1 status=A476D691 form=9E44FFC2 options=21FAF90E buffer=52B2B11E "
                "calendar=99180C01 names=217CE218 cartridge=3A0014CC",
            ),
            Step(
                "look",
                "",
                "",
                "seen draws=0 seed=2CD5D589 told=00000000",
                "header=F88F2960 cities=4CCD097A forces=A374A3C6 officers=8342118A seconds=55BFC009 global=9B1DE1F6 profiles=7CC05143 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=0A3999E1 skills=636687D1 status=A476D691 form=9E44FFC2 options=21FAF90E buffer=52B2B11E "
                "calendar=99180C01 contacts=BD696DDA sums=39BFDE43 marks=CA4D50A3 events=709CF438 list=AEB9A7C2 coloured=00000000 names=3C4BCB41 "
                "cartridge=3A0014CC",
            ),
        ),
    ),
    "signature": Session(
        "rulers=2 officers=6 women=2 lots=143", 0x0000008F, (
            Step(
                "setup",
                "s0 r1 yY r18 l293 yY c36 yY yY m304+305 yY rE t0 t1 t0 t0 yY",
                "EEBA9BB3E8E5B3C33603D1AACE2EF23E1162C5937EE9D7E9EA2C75E5B66471CFA002",
                "started draws=2795 seed=5A5D6EF2 told=320FFFBC",
                "header=EB208485 cities=3DDC8C66 forces=5C697B39 officers=FF85C0F0 seconds=576597C8 global=61E903F2 profiles=80397B32 "
                "saved=B2C76C9B work1=F7E59475 work2=04563AD3 work3=7B5C765F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=E7A3EC10 skills=8B9D6B5C status=C99F141D form=79F2067F options=385FEE5D buffer=062B0059 "
                "calendar=9ACE0E9A contacts=854C2439 sums=DD334CFC marks=CA4D50A3 names=7CCDE358 cartridge=CB212261",
            ),
            Step(
                "start",
                "",
                "",
                "done draws=433 seed=A4FF0B93 told=BEE4F029",
                "header=EB208485 cities=3DDC8C66 forces=5C697B39 officers=FF85C0F0 seconds=576597C8 global=61E903F2 profiles=80397B32 "
                "saved=B2C76C9B work1=F7E59475 work2=04563AD3 work3=7B5C765F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=E7A3EC10 skills=8B9D6B5C status=C99F141D form=79F2067F options=385FEE5D buffer=062B0059 "
                "calendar=9ACE0E9A contacts=854C2439 sums=DD334CFC marks=CA4D50A3 events=709CF438 names=7CCDE358 cartridge=CB212261",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=A4FF0B93 told=00000000",
                "header=EB208485 cities=3DDC8C66 forces=5C697B39 officers=FF85C0F0 seconds=576597C8 global=61E903F2 profiles=80397B32 "
                "saved=B2C76C9B work1=F7E59475 work2=04563AD3 work3=7B5C765F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=E7A3EC10 skills=8B9D6B5C status=C99F141D form=79F2067F options=385FEE5D buffer=062B0059 "
                "calendar=9ACE0E9A contacts=854C2439 sums=DD334CFC marks=CA4D50A3 names=7CCDE358 cartridge=F40F9C5E",
            ),
            Step(
                "january 207 chip+CFFF=77 global+00=5A",
                "",
                "",
                "done draws=426 seed=E05CB861 told=00000000",
                "header=CD8E70A5 cities=366D32FC forces=F147F729 officers=86E5E1F0 seconds=A8E40D6E global=AAF261A5 profiles=E6745CE8 "
                "saved=B2C76C9B work1=F7E59475 work2=04563AD3 work3=7B5C765F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=B09DF2B3 skills=8B9D6B5C status=C99F141D form=79F2067F options=385FEE5D buffer=062B0059 "
                "calendar=F22FEAD9 contacts=854C2439 sums=FD0768C2 marks=CA4D50A3 names=A5513187 cartridge=DD241BEF",
            ),
            Step(
                "look",
                "",
                "",
                "seen draws=0 seed=E05CB861 told=00000000",
                "header=CD8E70A5 cities=366D32FC forces=F147F729 officers=86E5E1F0 seconds=A8E40D6E global=1A23D28B profiles=392015A4 "
                "saved=B2C76C9B work1=F7E59475 work2=04563AD3 work3=7B5C765F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=B09DF2B3 skills=8B9D6B5C status=C99F141D form=79F2067F options=385FEE5D buffer=C84AE4C6 "
                "calendar=13429165 contacts=854C2439 sums=FD0768C2 marks=CA4D50A3 events=709CF438 list=FF95CC74 coloured=BFDF0B66 names=A5513187 "
                "cartridge=DD241BEF",
            ),
            Step(
                "load chip+AFFF=5A",
                "yY",
                "F13E",
                "loaded draws=0 seed=E05CB861 told=1CDC2F3F",
                "header=EB208485 cities=3DDC8C66 forces=5C697B39 officers=FF85C0F0 seconds=576597C8 global=878F42AA profiles=80397B32 "
                "saved=B2C76C9B work1=F7E59475 work2=04563AD3 work3=7B5C765F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=E7A3EC10 skills=8B9D6B5C status=C99F141D form=79F2067F options=385FEE5D buffer=C84AE4C6 "
                "calendar=C59153E5 contacts=854C2439 sums=DD334CFC marks=CA4D50A3 names=7CCDE358 cartridge=30D41331",
            ),
            Step(
                "january 208 global+00=1A",
                "",
                "",
                "done draws=466 seed=04F8FB77 told=00000000",
                "header=0FE85F8D cities=2583C6C3 forces=D63C5667 officers=531F93BE seconds=BF3BD3B2 global=4D7754B3 profiles=AB5ADADA "
                "saved=B2C76C9B work1=F7E59475 work2=04563AD3 work3=7B5C765F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=AD12C8B1 skills=8B9D6B5C status=C99F141D form=79F2067F options=385FEE5D buffer=C84AE4C6 "
                "calendar=001F9B7B contacts=854C2439 sums=9FB77F4A marks=CA4D50A3 names=FE85B612 cartridge=30D41331",
            ),
            Step(
                "look",
                "",
                "",
                "seen draws=0 seed=04F8FB77 told=00000000",
                "header=0FE85F8D cities=2583C6C3 forces=D63C5667 officers=531F93BE seconds=BF3BD3B2 global=1A23D28B profiles=392015A4 "
                "saved=B2C76C9B work1=F7E59475 work2=04563AD3 work3=7B5C765F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=AD12C8B1 skills=8B9D6B5C status=C99F141D form=79F2067F options=385FEE5D buffer=C84AE4C6 "
                "calendar=B6D9B2E2 contacts=854C2439 sums=9FB77F4A marks=CA4D50A3 events=709CF438 list=FF95CC74 coloured=00000000 names=FE85B612 "
                "cartridge=30D41331",
            ),
            Step(
                "setup",
                "s2 r4 yY rE t1 t1 t0 t1 yY",
                "5213F059CF54178DE556A777C11006BB3846",
                "started draws=1892 seed=6A0F4CB3 told=00000000",
                "header=8B5E9F9A cities=A54B3D80 forces=A28DDB27 officers=A6EC7165 seconds=BF3BD3B2 global=9CF0AE96 profiles=D246A324 "
                "saved=B2C76C9B work1=3A4D4796 work2=651C2B6B work3=C1F80033 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=FC8EE40A skills=8B9D6B5C status=C99F141D form=79F2067F options=399D846A buffer=C84AE4C6 "
                "calendar=66558B87 contacts=BD696DDA sums=39BFDE43 marks=CA4D50A3 names=EB1A8D4F cartridge=30D41331",
            ),
            Step(
                "start",
                "",
                "",
                "done draws=433 seed=8F9C6280 told=BEE4F029",
                "header=8B5E9F9A cities=A54B3D80 forces=A28DDB27 officers=A6EC7165 seconds=BF3BD3B2 global=9CF0AE96 profiles=D246A324 "
                "saved=B2C76C9B work1=3A4D4796 work2=651C2B6B work3=C1F80033 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=FC8EE40A skills=8B9D6B5C status=C99F141D form=79F2067F options=399D846A buffer=C84AE4C6 "
                "calendar=66558B87 contacts=BD696DDA sums=39BFDE43 marks=CA4D50A3 events=709CF438 names=EB1A8D4F cartridge=30D41331",
            ),
            Step(
                "january 211 global+00=48",
                "",
                "",
                "done draws=958 seed=8F9D94F2 told=77D93527",
                "header=36F85305 cities=B2AF492D forces=3E6B90D2 officers=32F63BA6 seconds=BF3BD3B2 global=D0140AE5 profiles=D246A324 "
                "saved=B2C76C9B work1=3A4D4796 work2=651C2B6B work3=C1F80033 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=1E99A693 skills=8B9D6B5C status=C99F141D form=79F2067F options=399D846A buffer=C84AE4C6 "
                "calendar=E23F543C contacts=BD696DDA sums=ED83D145 marks=CA4D50A3 names=2260B9B6 cartridge=30D41331",
            ),
            Step(
                "look",
                "",
                "",
                "seen draws=0 seed=8F9D94F2 told=00000000",
                "header=36F85305 cities=B2AF492D forces=3E6B90D2 officers=32F63BA6 seconds=BF3BD3B2 global=CE6E9339 profiles=392015A4 "
                "saved=B2C76C9B work1=3A4D4796 work2=651C2B6B work3=C1F80033 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=1E99A693 skills=8B9D6B5C status=C99F141D form=79F2067F options=399D846A buffer=C84AE4C6 "
                "calendar=759E140A contacts=BD696DDA sums=ED83D145 marks=CA4D50A3 events=709CF438 list=08092DF5 coloured=B50209FE names=2260B9B6 "
                "cartridge=30D41331",
            ),
        ),
    ),
    "begin": Session(
        "rulers=2 officers=5 women=2 lots=140", 0x0000008C, (
            Step(
                "setup",
                "s0 r2 yY r18 l294 yY c2 yY yY m305 yY rE t0 t0 t0 t0 yY",
                "87698CABE065380D68704C48C36378D0D87E0FE05D8C29B8B1972E5E48398F92FB95",
                "started draws=879 seed=6C757B4F told=5DBD0927",
                "header=EB208485 cities=93DCF0A1 forces=BDAE1679 officers=D9C16E01 seconds=794037AD global=C296AFE9 profiles=E7563C15 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=920ACDF9 skills=4DBB31C0 status=DD4F2067 form=79F2067F options=2144DF1C buffer=756D72B4 "
                "calendar=99180C01 contacts=406C5743 sums=C942C636 marks=CA4D50A3 names=2734C763 cartridge=3166FFCB",
            ),
            Step(
                "start",
                "",
                "",
                "done draws=433 seed=32B2A3EC told=BEE4F029",
                "header=EB208485 cities=93DCF0A1 forces=BDAE1679 officers=D9C16E01 seconds=794037AD global=C296AFE9 profiles=E7563C15 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=920ACDF9 skills=4DBB31C0 status=DD4F2067 form=79F2067F options=2144DF1C buffer=756D72B4 "
                "calendar=99180C01 contacts=406C5743 sums=C942C636 marks=CA4D50A3 events=709CF438 names=2734C763 cartridge=3166FFCB",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=32B2A3EC told=00000000",
                "header=EB208485 cities=93DCF0A1 forces=BDAE1679 officers=D9C16E01 seconds=794037AD global=C296AFE9 profiles=E7563C15 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=920ACDF9 skills=4DBB31C0 status=DD4F2067 form=79F2067F options=2144DF1C buffer=756D72B4 "
                "calendar=99180C01 contacts=406C5743 sums=C942C636 marks=CA4D50A3 names=2734C763 cartridge=B94390ED",
            ),
            Step(
                "january 191",
                "",
                "",
                "done draws=65 seed=CE24CD75 told=00000000",
                "header=D80A4533 cities=51BBF539 forces=7FFE5E32 officers=F39AD10F seconds=864FFB7A global=B56FCA5C profiles=E7563C15 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=0BD459FE skills=4DBB31C0 status=DD4F2067 form=79F2067F options=2144DF1C buffer=756D72B4 "
                "calendar=DB3D0B7C contacts=406C5743 sums=EB7AC62E marks=CA4D50A3 names=8ACC724A cartridge=B94390ED",
            ),
            Step(
                "power 0000BEEF",
                "",
                "",
                "on draws=0 seed=0000BEEF told=00000000",
                "profiles=E7563C15 records=38966A2C skills=4DBB31C0 status=DD4F2067 form=79F2067F options=2144DF1C buffer=756D72B4 "
                "calendar=FD0C65F5 names=00000000 cartridge=B94390ED",
            ),
            Step(
                "load",
                "yY",
                "7244",
                "loaded draws=0 seed=0000BEEF told=EAD03FF7",
                "header=EB208485 cities=93DCF0A1 forces=BDAE1679 officers=D9C16E01 seconds=794037AD global=24F0EEB1 profiles=E7563C15 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=920ACDF9 skills=4DBB31C0 status=DD4F2067 form=79F2067F options=2144DF1C buffer=756D72B4 "
                "calendar=C647517E contacts=406C5743 sums=C942C636 marks=CA4D50A3 names=2734C763 cartridge=B94390ED",
            ),
            Step(
                "setup",
                "s3 r10 lB rE t1 t0 t1 t0 yY",
                "EC690C8309AA0C83017043512536B6A7E025",
                "started draws=0 seed=0000BEEF told=00000000",
                "header=B222A4FA cities=4B2A84ED forces=A286A3BC officers=E80BDB99 seconds=BBBE8D2C global=816913EE profiles=E7563C15 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=759CC9E0 skills=4DBB31C0 status=DD4F2067 form=79F2067F options=578185BD buffer=756D72B4 "
                "calendar=8B7BE766 contacts=7CD6CE1A sums=62D6FA52 marks=CA4D50A3 names=BC4F989E cartridge=B94390ED",
            ),
            Step(
                "start global+00=39 global+04=05",
                "",
                "",
                "done draws=721 seed=1E5B5E6C told=BEE4F029",
                "header=B222A4FA cities=4B2A84ED forces=A286A3BC officers=E80BDB99 seconds=BBBE8D2C global=49E4FD79 profiles=E7563C15 "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=759CC9E0 skills=4DBB31C0 status=DD4F2067 form=79F2067F options=578185BD buffer=756D72B4 "
                "calendar=3508C520 contacts=7CD6CE1A sums=62D6FA52 marks=CA4D50A3 events=32A247A9 names=BC4F989E cartridge=B94390ED",
            ),
            Step(
                "setup",
                "s5 r1 yY rE t0 t1 t0 t1 yY",
                "3C164889854391E1B1EAF3CB304AA3DB47A0",
                "started draws=1495 seed=460B6A47 told=00000000",
                "header=E84237F5 cities=B4B6C8EF forces=4902022D officers=9E052660 seconds=BBBE8D2C global=B61647D4 profiles=7B851985 "
                "saved=B2C76C9B work1=007FE037 work2=4276E2FC work3=BEBBBBB9 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EBABED5B skills=4DBB31C0 status=DD4F2067 form=79F2067F options=385FEE5D buffer=756D72B4 "
                "calendar=0CF73945 contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 names=3FC207DA cartridge=B94390ED",
            ),
            Step(
                "start global+04=00",
                "",
                "",
                "done draws=1 seed=87281274 told=BEE4F029",
                "header=E84237F5 cities=B4B6C8EF forces=4902022D officers=9E052660 seconds=BBBE8D2C global=BF0BAE05 profiles=7B851985 "
                "saved=B2C76C9B work1=007FE037 work2=4276E2FC work3=BEBBBBB9 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EBABED5B skills=4DBB31C0 status=DD4F2067 form=79F2067F options=385FEE5D buffer=756D72B4 "
                "calendar=27DA6A86 contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 events=32A247A9 names=3FC207DA cartridge=B94390ED",
            ),
            Step(
                "save",
                "",
                "",
                "done draws=0 seed=87281274 told=00000000",
                "header=E84237F5 cities=B4B6C8EF forces=4902022D officers=9E052660 seconds=BBBE8D2C global=BF0BAE05 profiles=7B851985 "
                "saved=B2C76C9B work1=007FE037 work2=4276E2FC work3=BEBBBBB9 city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=EBABED5B skills=4DBB31C0 status=DD4F2067 form=79F2067F options=385FEE5D buffer=756D72B4 "
                "calendar=27DA6A86 contacts=54B61C95 sums=CF159BEC marks=CA4D50A3 names=3FC207DA cartridge=B65153E9",
            ),
        ),
    ),
    "let_go": Session(
        "rulers=2 officers=2 lots=144 o1.age=20 o1.parent=none o2.age=21 o2.parent=none", 0x00000090, (
            Step(
                "setup",
                "s0 r18 l293 yY c14 yY yY m301+302 yN yY m302 yY r19 l294 yY c24 yY yY m301 yY rE t0 t0 t0 t0 yY",
                "FB5350F78BF910629A8465B19870D965F7B619E6D965A162BB83A2DA590EBD3F5FB21C1EBB58F602104C8CD813117576B2DD84EC",
                "started draws=18 seed=CE24DA3E told=00000000",
                "header=2E1F2DE6 cities=87F7F8B8 forces=59A30B41 officers=43521CA7 seconds=11AAD0DF global=B3B77DE1 profiles=673FAAFB "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=0899BF5F skills=29897C32 status=4C03182C form=79F2067F options=2144DF1C buffer=C22445E7 "
                "calendar=99180C01 contacts=70392F9E sums=1FE1A2E7 marks=CA4D50A3 names=3FFEFBFC cartridge=9A317D7F",
            ),
            Step(
                "start",
                "",
                "",
                "done draws=433 seed=1B7C37EF told=BEE4F029",
                "header=2E1F2DE6 cities=87F7F8B8 forces=59A30B41 officers=43521CA7 seconds=11AAD0DF global=B3B77DE1 profiles=673FAAFB "
                "saved=B2C76C9B work1=331C070B work2=CECEE288 work3=88AA689F city_work=9988C6CA battle_work=11E9F0DF terrain=5146E6C9 "
                "half1=9D6CDF7E half2=D202EF8D records=0899BF5F skills=29897C32 status=4C03182C form=79F2067F options=2144DF1C buffer=C22445E7 "
                "calendar=99180C01 contacts=70392F9E sums=1FE1A2E7 marks=CA4D50A3 events=709CF438 names=3FFEFBFC cartridge=9A317D7F",
            ),
        ),
    ),
}


# ---- the player -------------------------------------------------------------------------------------------------------
_PICTURES = re.compile("(?:統率|武力|知力|政治|魅力|血縁) ")  # words of a page that the ROM draws as pictures


def page_text(lines: Iterable[str]) -> str:
    return plain("".join(_PICTURES.sub("", line) for line in lines))


def _rows(detail: dict[str, Any], primitive: str) -> list[int]:
    """The officers of a list in the order in which they stand on the screen."""
    rows = [row["id"] for row in detail[f"picker_rows_{primitive}"]]
    return [rows[row] for row in detail["order_080af594"]]


def _numbers(*parts: Any) -> str:
    return "/".join(" ".join(map(str, part)) if isinstance(part, (list, tuple)) else str(part) for part in parts)


def question_of(detail: dict[str, Any]) -> tuple[str, str]:
    """The letter of a question and everything it shows."""
    branch = detail["branch"]
    if branch == "player_scenario_08089f28":
        return "s", plain(detail["title_08089f28"]) + "/" + "/".join(plain(name) for name in detail["scenarios_08089f28"])
    if branch == "player_rulers_08088698":
        return "r", "/".join("*" * int(row["chosen"]) + plain(row["name"]) for row in detail["rulers_08088698"])
    if branch == "player_agrees_080b00d8":
        return "y", page_text(detail.get("page_lines", ())) + "/" + plain(detail["cli_080b00d8"])
    if branch == "player_city_0801bbbc":
        return "c", _numbers(plain(detail["cli_0801bbbc"]), [row["city"] for row in detail["picker_rows_0801bbbc"]])
    if branch == "player_officer_080af800":
        return "l", _numbers(plain(detail["cli_080af800"]), _rows(detail, "080af800"))
    if branch == "player_officers_080af768":
        return "m", _numbers(plain(detail["cli_080af768"]), detail["limit_080af768"], _rows(detail, "080af768"))
    if branch == "player_menu_080c6478":
        if "page_lines" in detail:
            return "f", page_text(detail["page_lines"])
        words = "/".join(plain(word) for word in (detail["title_080c6478"], *detail["menu_080c6478"]))
        return ("k" if detail["stop_addr"] in (0x080905A4, 0x080906CC) else "t"), words
    if branch == "player_amount_080b1064":
        return "a", _numbers(plain(detail["cli_080b1064"]), detail["low_080b1064"], detail["high_080b1064"])
    if branch == "player_name_08086480":
        return "n", plain(detail["cli_08086480"])
    if branch == "player_reading_08086898":
        return "v", plain(detail["cli_08086898"])
    if branch == "player_abilities":
        return "p", _numbers(plain(detail["cli_080eef38"]), detail["base"], detail["points"], detail["most"])
    if branch == "player_face_0808fe3c":
        return "i", _numbers(plain(detail["cli_0808fe3c"]), detail["count"], detail["taken"])
    raise AssertionError(f"the ROM has no question {branch}")


def reply_to(detail: dict[str, Any], word: str) -> Any:
    """What the console answers for one word of ``answers``."""
    kind, said = word[0], word[1:]
    if kind == "y":
        return int(said == "Y")
    if kind == "n":
        return "" if said == "B" else said.replace("_", "\u3000")
    if kind == "v":
        return said.replace("_", " ")
    if kind == "p":
        return tuple(int(value) for value in said.split("+"))
    if kind == "m":
        shown, marked = _rows(detail, "080af768"), [int(officer) for officer in said.lstrip("B").split("+") if officer]
        places = tuple(detail["order_080af594"][shown.index(officer)] for officer in marked)
        return (NONE, *places) if said[:1] == "B" else places
    if said == "B":
        return 0xFF if kind == "c" else NONE
    if kind == "r" and said == "E":
        return len(detail["rulers_08088698"])
    if kind == "l":
        return [row["id"] for row in detail["picker_rows_080af800"]].index(int(said))
    return int(said)


def keys_for(detail: dict[str, Any], word: str) -> list[int | str]:
    """What the player types at the command line for one word of ``answers``."""
    kind, said, answer = word[0], word[1:], reply_to(detail, word)
    if kind == "y":
        return ["y" if answer else "n"]
    if kind == "n":
        return [answer or "0"]
    if kind == "v":
        return [answer.replace(" ", "\u3000")]  # the command line takes the blanks of one byte off the ends
    if kind == "a":
        return ["b" if answer == NONE else str(answer)]
    if kind == "i":
        return [str(answer)]
    if kind == "m":
        return [*answer[1:], NONE] if answer[:1] in ((NONE,), ()) else [*answer, "done"]  # 決定 without a mark is the cancel key (0x080879A2)
    if kind != "p":
        return [answer]
    keys: list[int | str] = []
    for lower in (True, False):  # points have to be free before another ability can have them
        for row, (now, then) in enumerate(zip(detail["now"], answer)):
            keys += [row, str(then)] if now != then and (then < now) == lower else []
    return [*keys, "done"]


def words_shown(detail: dict[str, Any]) -> tuple[list[object], list[int]]:
    """The texts and the numbers of a question that the player has to see."""
    texts = [detail[key] for key in detail if key.startswith(("cli_", "title_")) and isinstance(detail[key], str)]
    texts += [*detail.get("scenarios_08089f28", ()), *detail.get("page_lines", ()), *detail.get("menu_080c6478", ()), *detail.get("names", ())]
    texts += [row["name"] for key in ("rulers_08088698", "picker_rows_0801bbbc", "picker_rows_080af800", "picker_rows_080af768") for row in detail.get(key, ())]
    numbers = [detail[key] for key in ("low_080b1064", "high_080b1064", "count") if key in detail] + [*detail.get("taken", ())]
    if "base" in detail:
        numbers += [*detail["now"], sum(detail["base"]) + detail["points"] - sum(detail["now"])]
    return texts, numbers


class Table(game_loop.SangokushiGame):
    """The title of the game with a session in the player's place.

    A row of the title is chosen for every step; what comes behind a start and behind a saved game, January and the saving, runs where the months of a
    game would run, and then the game is over and the title opens again.
    """

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.steps, self.seed, self.at = session.steps, session.seed, 0
        self.answered: int | None = None  # questions of the step that runs; None between two steps
        self.draws: list[int] = []
        self.games = 0  # games that go on behind the title
        self.coloured: list[tuple[int, ...]] = []  # the cities on the map, since the last look
        self.line = CommandLine()

    # -- the title --
    def display_menu(self, _title: str, options: Iterable[tuple[str, str]], **_look: Any) -> str:
        """The answer to a menu of the command line."""
        words = dict(options)
        rows = list(words)
        if "quit" in rows:
            shown = "/".join(plain(words[key]) for key in ("new", "load", "register"))
            if shown != TITLE:
                raise AssertionError(f"the title shows {shown}, the ROM {TITLE}")
            if self.answered is not None:
                if self.what == "power":
                    self.state.gba_rng_seed_word_020111bc = int(self.step.what.partition(" ")[2], 16)
                self.end({"editor": "done", "setup": "left", "power": "on"}.get(self.what, "nothing"))
            elif self.at == 0:
                self.state.gba_rng_seed_word_020111bc = self.seed
            while self.follows("look"):
                self.begin()
                self.end("seen")
            if self.at == len(self.steps):
                return "quit"
            self.begin()
            if self.what == "power":
                return "quit"
            change(self.state, " ".join(word for word in self.step.what.split(" ")[1:] if word != "L+R"))
            row = {"editor": "register", "setup": "new", "load": "load"}[self.what]
        elif rows == ["off", "on"]:
            row = "off"  # the ROM does not ask for the expansion
        else:
            row = str(L_AND_R if "L+R" in self.step.what else 0)
        if row not in rows:
            raise AssertionError(f"{self.step.what}: the menu {rows} has no row {row}")
        return row

    def follows(self, *kinds: str) -> bool:
        """Whether the next step is one of these."""
        return self.at < len(self.steps) and self.steps[self.at].what.partition(" ")[0] in kinds

    def play_on(self, result: str) -> None:
        """Behind the start of a game or a saved one: the steps up to the next row of the title."""
        self.end(result)
        while self.follows("january", "save"):
            self.begin()
            rest = self.step.what.partition(" ")[2]
            if self.what == "january":
                year, _, text = rest.partition(" ")
                change(self.state, f"header+00={int(year).to_bytes(2, 'little').hex()} {text}")
                for part in (commands._gba_january_gate_0806a790, commands._gba_january_service_loyalty_0806a920, commands._gba_january_loyalty_0806a9d4):
                    part(self.state)
            else:
                change(self.state, rest)
                self.state.gba_word_020106a4 = 0x4000
                self.state.gba_strategic_com_current_force_byte_0201069c = bytes(self.state.gba_global_02013500_raw).index(1, 0x1D) - 0x1D
                failed = cartridge_save.collect_08075214(self.state)
                if failed is not None:
                    raise failed
            self.end("done")

    def _resume_new_game_08089c9c(self) -> dict[str, Any]:
        """The game's own way to the main loop where the session has a ``start``."""
        if self.answered is not None and self.what == "setup":
            if self.at + 1 == len(self.steps) or self.steps[self.at + 1].what.partition(" ")[0] != "start":
                self.state.gba_present_shared_record_table_0200e278_raw = scenario_data.GBA_SPECIAL_FORCE_RECORD_TABLE_081E1B2C  # 0x0806AF2C
                commands._gba_special_window_0806357c(self.state)
                self.play_on("started")
                return {}
            self.end("started")
            self.begin()
            change(self.state, self.step.what.partition(" ")[2])
        return super()._resume_new_game_08089c9c()

    def main_loop_0807f4ac(self, _state: Any) -> dict[str, Any]:
        self.play_on("done")
        return {}

    def go_on_0807f4ac(self, state: Any) -> dict[str, Any]:
        cartridge_save.restore_080755cc(state)
        self.play_on("loaded")
        return {}

    def _run_command_loop_08019b4c(self, detail: dict[str, Any], resume: Any = None) -> dict[str, Any]:
        self.games += 1
        return detail

    def _show_command_lines_080b1540(self, detail: dict[str, Any]) -> None:
        self.listen()

    # -- a step --
    def begin(self) -> None:
        self.step = self.steps[self.at]
        self.what = self.step.what.partition(" ")[0]
        self.answers = self.step.answers.split(" ") if self.step.answers else []
        self.answered, self.counted, self.told = 0, 0, []
        self.draws.clear()
        self.state.gba_month_lines_08062ea0 = ()

    def listen(self) -> list[str]:
        fresh = [str(line) for line in self.state.gba_month_lines_08062ea0 or ()]
        self.state.gba_month_lines_08062ea0 = ()
        self.told += fresh
        return fresh

    def _answer_player_question(self, detail: dict[str, Any]) -> Any:
        """Gives the recorded answer and holds the question to its mark."""
        kind, shown = question_of(detail)
        at, memory = self.answered, whole_memory(self.state.memory)
        place, draws = f"{self.step.what}, question {at + 1}", len(self.draws)
        unshown = panels.unshown(self.state, detail)
        if unshown or len(self.draws) != draws:
            raise AssertionError(f"{place}: the command line cannot show it: {unshown}")
        if at >= len(self.answers) or self.answers[at][0] != kind:
            raise AssertionError(f"{place}: Python asks {kind} {shown!r}, the ROM {self.answers[at:at + 1]}")
        told = self.listen()
        have, want = mark(kind, shown, told, self.draws[self.counted:], self.state.gba_rng_seed_word_020111bc, memory), self.step.marks[at * 4:at * 4 + 4]
        if have != want:
            raise AssertionError(f"{place} ({self.answers[at]}): the ROM {want}, Python {have}: {shown!r}, told {told}, {len(self.draws) - self.counted} draws before it")
        self.coloured += [detail["cities_0801b9f8"]] if "cities_0801b9f8" in detail else []
        self.asks_again(detail, self.answers[at], told, place)
        self.counted, self.answered = len(self.draws), at + 1
        return reply_to(detail, self.answers[at])

    def asks_again(self, detail: dict[str, Any], word: str, told: list[str], place: str) -> None:
        """The command line itself with this answer at its keys."""
        self.line.game.state, before = self.state, self.state.held()
        self.state.gba_month_lines_08062ea0 = tuple(told)
        mine, text = self.line.asks(self.line.game._answer_player_question, detail, keys_for(detail, word))
        answer, paper = reply_to(detail, word), Printed(text)
        if word[0] == "m":
            answer = answer or (NONE,)
        if word[0] == "v":
            mine, answer = (registered_officers.reading_bytes_08086898(said) for said in (mine, answer))
        if mine != answer or self.state.held() != before:
            raise AssertionError(f"{place} ({word}): the command line answers {mine!r} and not {answer!r}, or changes the state")
        texts, numbers = words_shown(detail)
        missing = [paper.out_of_order(sentence_word(letters_of(line)) for line in told if letters_of(line)), *(said for said in texts if not paper.has(said))]
        missing += [number for number, times in Counter(map(str, numbers)).items() if paper.count(number) < times]
        if any(missing):
            raise AssertionError(f"{place} ({word}): the command line does not print {[said for said in missing if said]}: {text}")
        if "rulers_08088698" in detail and text.count(". * ") != sum(row["chosen"] for row in detail["rulers_08088698"]):
            raise AssertionError(f"{place}: the command line marks other rulers than the ROM: {text}")

    def end(self, result: str) -> None:
        """The row behind a step."""
        unseen, state, step = self.listen(), self.state, self.step
        if unseen and self.what in ("editor", "setup"):
            raise AssertionError(f"{step.what}: the title does not show {unseen}")
        have = end_row(result, len(self.draws), state.gba_rng_seed_word_020111bc, self.told)
        unshown = panels.untold(self.told)
        if unshown:
            raise AssertionError(f"{step.what}: {unshown}")
        if self.answered != len(self.answers) or have != step.end:
            raise AssertionError(f"{step.what}: the ROM ends with {step.end} after {len(self.answers)} questions, Python with {have} after {self.answered}: {self.told}")
        whole, officers = extent(self.what, result)
        sections = [state.read(address, size) for _offset, address, size in cartridge_save.SECTIONS] if whole else ()
        parts = people_parts(state) + (tables_of(state) if whole else []) + (seen(state) if self.what in ("start", "look") else [])
        if self.what == "look":
            parts += shown_cities(state, self.coloured)
            self.coloured = []
        row = memory_row(sections, parts, names_of(state, whole, officers), bytes(cartridge_save.inserted().pages))
        if row != step.memory:
            wrong = [f"{mine} for {theirs}" for theirs, mine in zip(step.memory.split(), row.split()) if mine != theirs]
            raise AssertionError(f"{step.what}: the memory behind it differs: {', '.join(wrong)}")
        wrong = astray(state) if result == "loaded" else []
        if wrong:
            raise AssertionError(f"{step.what}: beside the records of the saved game: {'; '.join(wrong[:3])}")
        self.answered, self.at = None, self.at + 1


@contextlib.contextmanager
def counting(draws: list[int]) -> Iterator[None]:
    """Every bound for which a random number is drawn, by the commands or by ``rng``."""
    advance, rand = commands._gba_rng_advance_08071500, rng.rand

    def noted(bound: int) -> int:
        if bound & NONE:
            draws.append(bound & NONE)
        return bound

    with mock.patch.object(commands, "_gba_rng_advance_08071500", lambda state, bound: advance(state, noted(bound))), \
            mock.patch.object(rng, "rand", lambda bound: rand(noted(bound)), create=True):
        yield


_BLOCKS = {  # the first address and the size of a record; the wars and the orders of the player stay as they are when a scenario is chosen
    "a": (0x02013A88 - 0x14, 0x14), "b": (0x020159C8 - 0x1C, 0x1C), "c": (0x02018588, 0x5C), "f": (0x020194FC, 0x38), "header": (0x0201345C, 0),
    "global": (0x02013500, 0), "saved": (0x0201A9A4, 0), "city_work": (0x0200F3EC, 0), "battle_work": (0x0200F450, 0), "terrain": (0x0200F648, 0),
    "half_one": (0x0200F724, 0), "half_two": (0x0200F72B, 0),
}


def change(state: Any, text: str) -> None:
    """Bytes of the memory before a step: ``a`` and ``b`` are the two records of an officer, ``c`` and ``f`` those
    of a city and of a ruler."""
    for block, number, offset, raw in changes(text):
        if block == "chip":
            card = cartridge_save.inserted()
            page = bytearray(card.read(offset >> 12, 0, cartridge_save.PAGE_SIZE))
            page[offset & 0xFFF:(offset & 0xFFF) + len(raw)] = raw
            card.write(offset >> 12, bytes(page))
            card.flush()
        else:
            start, size = _BLOCKS[block]
            state.write(start + number * size + offset, raw)


READING_KEYS = "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんぁぃぅぇぉゃゅょっ゛゜ー・\u3000"


def check_keyboards() -> None:
    """The signs of the two keyboards, and how long a name and a reading can be."""
    registered_officers._LETTERS.clear()
    signs = sorted(set(registered_officers.name_letters_08086128().values()))
    read = [registered_officers.reading_bytes_08086898(key) or b"?" for key in READING_KEYS]
    one = next(iter(registered_officers.name_letters_08086128()))
    row = {
        "name": f"signs={len(signs)} crc={crc(b"".join(signs)):08X} longest={_longest(one, registered_officers.name_bytes_08086480)}",
        "reading": f"keys={len(read)} crc={crc(b"".join(read)):08X} longest={_longest('あ', registered_officers.reading_bytes_08086898)}",
    }
    for kind, words in row.items():
        if words != KEYBOARDS[kind]:
            raise AssertionError(f"keyboard {kind}: {words}, the ROM {KEYBOARDS[kind]}")


def _longest(sign: str, enter: Any) -> int:
    """The most signs the keyboard keeps; one sign more must be refused."""
    count = next((count for count in range(20) if enter(sign * (count + 1)) is None), 20)
    return count if enter(sign * count) is not None else 0


def cold_start() -> bytes:
    """The memory of a cold start, from which every session takes its own."""
    localization.set_language("ja")
    return pickle.dumps(cartridge_save.boot_state())


class AtTheKeys:
    """Somebody types at the title of the command line: a text is a line, an exception is raised, a function runs before the next line."""

    def __init__(self, path: Path, cold: bytes) -> None:
        self.path, self.cold, self.keys, self.paper = path, cold, [], io.StringIO()
        self.game = game_loop.SangokushiGame()

    def typed(self, prompt: object = "") -> str:
        self.paper.write(str(prompt) + "\n")
        while True:
            if not self.keys:
                raise AssertionError(f"the command line asks once more: {self.paper.getvalue()[-300:]!r}")
            key = self.keys.pop(0)
            if isinstance(key, str):
                return key
            if isinstance(key, BaseException):
                raise key
            key()

    def runs(self, *keys: Any) -> str:
        """What the program prints from its start to its end while these keys are typed."""
        self.keys[:], self.paper = keys, io.StringIO()
        try:
            with mock.patch.object(cartridge_save, "SAVE_PATH", self.path), mock.patch.object(cartridge_save, "boot_state", lambda: pickle.loads(self.cold)), \
                    mock.patch.object(localization, "SETTINGS_PATH", self.path.with_name("settings.json")), \
                    mock.patch.object(game_loop, "clear_screen", lambda: None), mock.patch.object(builtins, "input", self.typed), contextlib.redirect_stdout(self.paper):
                self.game.run()
        finally:
            cartridge_save.insert(None)
        if self.keys:
            raise AssertionError(f"the program ends before {self.keys}")
        return self.paper.getvalue()


def _said(paper: str, words: Iterable[str]) -> None:
    """These texts stand on the paper one behind the other."""
    at = 0
    for word in words:
        found = paper.find(word, at)
        if found < 0:
            raise AssertionError(f"the command line does not say {word!r} behind {paper[max(0, at - 80):at]!r}")
        at = found + len(word)


def check_typed(cold: bytes) -> None:
    """The rows of the title that belong to the command line, wrong keys, the ways out, and a file that is no cartridge."""
    t, languages = localization.t, tuple(localization.LANGUAGE_NAMES)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "saves" / "cartridge.sav"
        for language in languages:
            before = localization.get_language()
            old = {key: t(key) for key in ("menu.invalid_choice", "register.clear", "expansion.title")}
            page = AtTheKeys(path, cold)
            row = str(languages.index(language) + 1)
            paper = page.runs("", "x", "7", "5", "x", "", "5", "", "0", "3", "0", "1", "0", "5", row, "", "2", "", "6")
            if localization.get_language() != language or page.game.running:
                raise AssertionError(f"{before} to {language}: the language is {localization.get_language()}, running {page.game.running}")
            wrong, menu = old["menu.invalid_choice"], "4. English"
            _said(paper, ("[语言 / 語言 / 言語 / Language]", "1. 简体中文", "2. 繁體中文", "3. 日本語", menu))
            _said(paper, (wrong, wrong, menu, wrong, menu, wrong, menu, old["register.clear"], old["expansion.title"], menu, t("message.language_changed"),
                          localization.rom_text(registered_officers._text(0x080F053C)), t("menu.quit")))
        localization.set_language("ja")
        for keys, words in (
            ((EOFError(),), ("message.input_ended",)), ((KeyboardInterrupt(),), ("message.interrupted",)),
            (("5", EOFError(), EOFError()), ("language.en", "menu.main", "message.input_ended")),
        ):
            _said(AtTheKeys(path, cold).runs(*keys), map(t, words))
        if path.exists():
            raise AssertionError("a title that saves nothing writes a file")
        path.write_bytes(b"\0")
        _said(AtTheKeys(path, cold).runs(), (str(path), str(cartridge_save.FLASH_SIZE)))
        if path.read_bytes() != b"\0":
            raise AssertionError("a file that is no cartridge is changed")
    check_questions(cold)


def check_language(cold: bytes) -> None:
    """The language chosen at the title is that of the next start; ``--lang`` and ``ROTK4_LANG`` count for one start and leave no trace."""
    languages, before = tuple(localization.LANGUAGE_NAMES), localization.get_language()

    def starts(asked: str | None = None, given: str | None = None) -> str:
        """The language after the start, or what the program says instead of starting."""
        localization.set_language("chs")
        if given is None:
            del os.environ["ROTK4_LANG"]
        else:
            os.environ["ROTK4_LANG"] = given
        with contextlib.redirect_stdout(io.StringIO()) as paper:
            begins = run_game._start_language(asked)
        return localization.get_language() if begins else paper.getvalue()

    def expect(what: str, found: object, wanted: object) -> None:
        if found != wanted:
            raise AssertionError(f"{what}: {found!r}, not {wanted!r}")

    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "saves" / "cartridge.sav"
            kept = path.with_name("settings.json")
            with mock.patch.object(localization, "SETTINGS_PATH", kept):
                expect("before any choice", starts(), "chs")
                expect("a start without a choice writes", path.parent.exists(), False)
                for row, language in enumerate(languages, 1):
                    paper = AtTheKeys(path, cold).runs("5", str(row), "", "6")
                    _said(paper, (localization.t("message.language_changed"),))
                    expect("the files of a choice", [one.name for one in path.parent.iterdir()], ["settings.json"])
                    expect("the next start", starts(), language)
                    for other in languages:
                        expect("--lang", (starts(other), starts(other, "ja"), starts(None, other)), (other,) * 3)
                    expect("the start behind --lang", starts(), language)
                kept.write_bytes(b"\xef\xbb\xbf" + kept.read_bytes())  # as an editor of Windows may write it
                expect("a file with a mark in front", starts(), languages[-1])
                for wrong in ("", "en", "[]", "{}", '{"language": "fr"}', '{"language": ["en"]}', "\0"):
                    kept.write_text(wrong, encoding="utf-8")
                    expect(f"the file {wrong!r}", starts(), localization.t("settings.unreadable", path=kept) + "\n")
                    expect(f"--lang beside the file {wrong!r}", starts("en"), "en")
                kept.unlink()
                kept.mkdir()  # no file can take its place
                paper = AtTheKeys(path, cold).runs("5", str(languages.index("en") + 1), "", "6")
                _said(paper, (localization.t("message.language_not_kept", error=""),))
                expect("the language of a choice that cannot be written", localization.get_language(), "en")
    finally:
        localization.set_language(before)


def check_questions(cold: bytes) -> None:
    """Questions of the command line that ask again: a cell of the field, a name, a face, and how long a world without a player is watched."""
    line, t = CommandLine(), localization.t
    cells = {
        "cells": (21, 44), "mark_cells": {"甲": 44, "A": 21}, "map_lines": (), "unit_lines": (), "cli_cell": "", "offer_lines": (), "stop_addr": 0,
        "can_leave": True, "can_start": True,
    }
    wrong = t("fieldmap.wrong_cell")
    for keys, answer, faults in (
        (["a"], 21, 0), (["甲"], 44, 0), (["1,1"], 21, 0), (["4，2"], 44, 0), (["2 2", "24,1", "1"], 0xFFFE, 2), (["x", "4", "0"], NONE, 2),
    ):
        given, paper = line.asks(line.game._pick_cell, cells, keys)
        if (given, paper.count(wrong)) != (answer, faults):
            raise AssertionError(f"the cell typed as {keys}: {given}, {paper.count(wrong)} times wrong")
    name = lambda _detail: line.game._enter_text(
        "姓", True, registered_officers.name_bytes_08086480, "register.name_limit", "register.name_wrong")
    given, paper = line.asks(name, None, ["王☃", "", "王" * 40, "王"])
    if given != "王" or line.asks(name, None, ["0"])[0] != "":
        raise AssertionError(f"the name typed is {given!r}")
    _said(paper, (t("register.not_on_the_keys", signs="☃"), t("register.name_wrong"), t("register.name_wrong")))
    face = {"count": 34, "taken": (3, 9), "cli_0808fe3c": ""}
    given, paper = line.asks(line.game._pick_face_0808fe3c, face, ["0", "35", "x", "34"])
    if given != 34 or paper.count(t("prompt.amount_range", low=1, high=34)) != 3:
        raise AssertionError(f"the face typed is {given}")
    _said(paper, (t("register.faces_taken", numbers="3 9"),))
    state = pickle.loads(cold)
    scenario_data.load_scenario_08086d6c(state, 1)
    first = 200 * 12 + 11  # November 200: a year crosses the end of two of them
    for picked, months in (("next_turn", 0), ("month", 1), ("year", 12), ("take_over", 0)):
        line.game._watch_until = None
        for month in range(months + 1):
            now = first + month
            year, number = (now - 1) // 12, (now - 1) % 12 + 1
            state.write(0x0201345C, year.to_bytes(2, "little") + bytes((number,)))
            line.game.state = state
            keys = [picked] if month == 0 else ["take_over"] if month == months else []
            given, _paper = line.asks(lambda _detail: line.game._held_keys_08018f74(state, 0x08018F88), None, keys)
            if given != (8 if "take_over" in keys else 0):
                raise AssertionError(f"{picked}, {month} months later: {given}")


def check_file(cold: bytes) -> None:
    """A cartridge that cannot be written: the player reads why, the chip holds what the file holds, and the next try writes it."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "cartridge.sav"
        chip = cartridge_save.Cartridge(path)
        chip.write(3, b"\1" * cartridge_save.PAGE_SIZE)
        chip.flush()
        held, seen = path.read_bytes(), []

        def in_the_way() -> None:
            path.unlink()
            path.mkdir()

        def out_of_the_way() -> None:
            seen.append(bytes(cartridge_save.inserted().pages) == held)
            path.rmdir()
            path.write_bytes(held)

        paper = AtTheKeys(path, cold).runs("3", in_the_way, "2", "1", out_of_the_way, "3", "2", "1", "6")
        if paper.count("cartridge.sav") != 2 or seen != [True]:  # the system names the new file and the one it shall replace
            raise AssertionError(f"what the player reads of a file that is not written, and the chip {seen}: {paper[-300:]!r}")
        chip = cartridge_save.Cartridge(path)
        if bytes(chip.pages[:0xB000]) != held[:0xB000]:
            raise AssertionError("the pages of the game are changed with those of the people")
        cartridge_save.insert(chip)
        try:
            if not cartridge_save._signed(cartridge_save.SECONDARY_PAGES):
                raise AssertionError("the people are not on the cartridge")
        finally:
            cartridge_save.insert(None)


# What ``0x0800085C`` (the game) and ``0x08000904`` (the registered people) of the ROM answer when a byte of their pages is changed: the byte counted
# from the end of the pages; 0 read, 1 no saved game, 2 another checksum, and the CRC-32 of the buffer, which was full of 0xA5 before.
ROM_DAMAGE: tuple[tuple[str, int | None, str, str], ...] = (
    ("whole", None, "0:068A97F8", "0:208678CE"),
    ("never written", None, "1:9AA0DB20", "1:B255C3E8"),
    ("the last byte before the sum", -13, "2:DB1C4E7D", "2:FD10A14B"),
    ("the sum", -12, "2:9D2FDB97", "2:BB2334A1"),
    ("the seventh byte of the signature", -2, "1:9AA0DB20", "1:B255C3E8"),
    ("the eighth byte of the signature", -1, "0:718DA76E", "0:57814858"),
)


def check_damage() -> None:
    """The answer and the buffer for each kind of damage, like ``ROM_DAMAGE``."""
    readers = (
        (cartridge_save.MAIN_PAGES, cartridge_save.read_main_0800085c, 0x02000850),
        (cartridge_save.SECONDARY_PAGES, cartridge_save.read_secondary_08000904, 0x0200B850),
    )
    for name, spoiled, *expected in ROM_DAMAGE:
        chip = bytearray(b"\xff" * cartridge_save.FLASH_SIZE)
        for numbers, _reader, _buffer in readers:
            first, size = numbers[0] * cartridge_save.PAGE_SIZE, len(numbers) * cartridge_save.PAGE_SIZE
            end = size - cartridge_save.PAGE_SIZE + 0xFF4
            work = bytearray((place * 37 + (place >> 8)) & 0xFF for place in range(end))
            work += (sum(work) & 0xFFFFFFFF).to_bytes(4, "little") + b"SAN_AGB\0"
            if spoiled is not None:
                work[spoiled] ^= 1
            if name != "never written":
                chip[first:first + size] = work
        got = []
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cartridge.sav"
            path.write_bytes(chip)
            cartridge_save.insert(cartridge_save.Cartridge(path))
            try:
                for numbers, reader, buffer in readers:
                    state, size = structures.GameState(), len(numbers) * cartridge_save.PAGE_SIZE
                    state.write(buffer, b"\xa5" * size)
                    answer = reader(state)
                    got.append(f"{answer}:{zlib.crc32(state.read(buffer, size)):08X}")
            finally:
                cartridge_save.insert(None)
        if got != expected:
            raise AssertionError(f"{name}: {got} instead of {expected}")


def check(name: str, cold: bytes) -> None:
    """Plays one session."""
    session = ROM_SESSIONS[name]
    table = Table(session)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "cartridge.sav"
        path.write_bytes(cartridge_of(session.people))
        cartridge_save.insert(cartridge_save.Cartridge(path))
        try:
            with counting(table.draws), contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(cartridge_save, "boot_state", lambda: pickle.loads(cold)), \
                    mock.patch.object(commands, "gba_loaded_game_resume_0807f4ac", table.main_loop_0807f4ac), \
                    mock.patch.multiple(game_loop, display_menu=table.display_menu, clear_screen=lambda: None, wait_for_key=lambda *_words: None,
                                        display_rom_message=lambda words, *_look: table.told.append(words),
                                        gba_loaded_game_resume_0807f4ac=table.go_on_0807f4ac):
                table._title_screen()
                while table.answered is not None:  # the power is off
                    cartridge_save.insert(cartridge_save.Cartridge(path))
                    table.state, table.running = None, True
                    table._title_screen()
            if table.at != len(session.steps):
                raise AssertionError(f"the title closes before {session.steps[table.at].what}")
            if table.running or table.games != sum(step.end.split()[0] in ("started", "loaded") for step in session.steps):
                raise AssertionError(f"behind the title {table.games} games go on")
            if path.read_bytes() != bytes(cartridge_save.inserted().pages):
                raise AssertionError("the file is not the cartridge")
        except AssertionError as error:
            raise AssertionError(f"{name}: {error}") from error
        finally:
            cartridge_save.insert(None)


def main() -> int:
    names, faults = sys.argv[1:] or list(ROM_SESSIONS), []
    cold = cold_start()
    parts = {"keyboards": check_keyboards, "typed": lambda: check_typed(cold), "language": lambda: check_language(cold), "file": lambda: check_file(cold), "damage": check_damage}
    for name in [*parts, *names]:
        try:
            parts[name]() if name in parts else check(name, cold)
        except Exception as error:  # a crash is a difference as well
            faults.append(f"{name}: {audit_result.fault_of(error)}")
    steps = [step for name in names for step in ROM_SESSIONS[name].steps]
    kinds = Counter(step.what.partition(" ")[0] for step in steps)
    return audit_result.finish("new_game_audit", f"{len(names)} sessions, {sum(len(step.answers.split()) for step in steps)} questions, "
                               f"{sum(int(step.end.split()[1].partition('=')[2]) for step in steps)} draws; steps: "
                               + ", ".join(f"{count} {kind}" for kind, count in kinds.items()), (), faults)


if __name__ == "__main__":
    raise SystemExit(audit_result.ended("new_game_audit", main))
