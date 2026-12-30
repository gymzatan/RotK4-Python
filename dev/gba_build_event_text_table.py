"""Write ``event_texts.csv`` and ``event_messages.csv``: which event a text of the ROM tells, and who stands in its places.

    python dev/gba_build_event_text_table.py            write both files
    python dev/gba_build_event_text_table.py --check    compare them, write nothing

The texts are those of ``game_data/rom_tables/strings.csv``, the messages those of ``messages.csv`` beside it; the families, roles and
results below were read from the functions that show the texts and fill their places. Every text and every message has
exactly one row.

A role says for whom a name stands in a sentence; the word itself says whether it is a force, an officer or a city:
``actor`` acts, ``target`` is the one it happens to, ``other`` a third one, ``to`` the one who is spoken to; ``city`` and
``target_city`` are the place and the goal. ``amount.gold`` is a number, ``amount.men*100`` one in hundreds. ``-`` is a
word of the sentence or a value of a window. A role behind ``^`` belongs to the names that stand before the text.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
from bisect import bisect_right
from pathlib import Path
from typing import Any

import gba_local_files

import game_data_ready  # the folder of the game on the path, and its data there

GAME = gba_local_files.REPOSITORY / "game"
TEXTS_PATH, MESSAGES_PATH = "texts/event_texts.csv", "texts/event_messages.csv"
SLOT = re.compile(r"%%|%[-+ 0-9]*l?[a-z]")

FAMILIES = {
    "council": "the council of the month",
    "works": "works, funds, training, manufacture, spies, merchants, pay",
    "disaster": "revolts, floods, epidemics, locusts, storms, harvests",
    "special": "sages and visits",
    "diplomacy": "alliances, joint wars, presents, surrender, prisoners, tribes",
    "counsel": "the adviser's word on a command",
    "force": "forces that rise, change their ruler, end or unite the country",
    "wandering": "forces without a city",
    "officer": "officers found, employed, rewarded, appointed, ill, dead",
    "scheme": "moles, rumours, arson, secrets",
    "city": "governors, delegation, moves, transports, empty cities",
    "war": "a war begins: who marches where, allies, armies",
    "tribe": "a tribe attacks",
    "battle": "the battlefield",
    "aftermath": "victory, prisoners, treasures, thanks to allies",
    "general": "words that many functions use",
    "system": "menus, settings, saved games, registration, commands that are refused",
    "label": "words and values of windows",
    "name": "names of people, rivers and battlefields",
    "internal": "names of the program that no player sees",
}
RESULTS = ("success", "failure", "accepted", "refused", "died", "wounded", "captured", "released", "left", "founded",
           "independent", "unified", "destroyed", "victory", "defeat", "undecided", "lost", "broken")

# The texts lie in the order of the functions that use them: from each address on the family holds until the next one.
TEXT_FAMILIES = """
080D2170 tribe      080D3508 diplomacy  080D4F1C war        080D4FB4 city       080D6130 label      080D68D8 system
080D6904 label      080D694C system     080D6984 label      080D6994 system     080D711C label      080D712C system
080D716C general    080D718C officer    080D71DC works      080D72DC system     080D731C label      080D7354 officer
080D73CC label      080D7454 counsel    080D7500 label      080D7508 counsel    080D754C officer    080D757C general
080D8DD0 internal   080D8F6C battle     080D9654 internal   080DA54C battle     080DB9F8 name       080DC000 internal
080DC00C label      080DC02C battle     080DC04C label      080DC068 battle     080DC0B8 label      080DC174 battle
080DC1C8 internal   080DCE58 label      080DEA20 battle     080DF3DC label      080DF41C internal   080DF444 battle
080DF4C4 internal   080DF52C battle     080DF600 label      080DFBE0 battle     080E00E0 label      080E0190 battle
080E019C label      080E0244 battle     080E032C label      080E0850 wandering  080E08A8 label      080E08D4 wandering
080E0924 label      080E0938 wandering  080E0978 label      080E0990 wandering  080E1758 battle     080E17F4 label
080E1810 battle     080E1820 label      080E1850 battle     080E1908 label      080E1920 battle     080E206C label
080E2090 battle     080E2174 label      080E2720 battle     080E274C label      080E27A0 battle     080E3450 label
080E346C battle     080E3ABC label      080E59B4 scheme     080E59F0 label      080E5A04 scheme     080E5FF4 force
080E6028 label      080E6070 force      080E6654 city       080E6690 label      080E66C8 force      080E678C disaster
080E68D8 name       080E6978 works      080E6F58 name       080E7CA4 label      080E8A18 general
080E9E30 label      080E9E7C city       080E9F04 label      080E9F48 city       080E9F84 label      080E9FB0 officer
080EA12C label      080EA148 scheme     080EA188 officer    080EA2D0 wandering  080EA9E0 system     080EAAE0 force
080EAAF4 system     080EB51C label      080EBA68 works      080EBAA8 label      080EBAE0 works      080ECA50 force
080ED4B4 name       080EDED4 battle     080EECD0 system     080F12F0 aftermath  080F14A0 label      080F14D8 aftermath
080F1500 aftermath  080F1C40 label      080F1C7C council    080F2424 label      080F2470 system     080F2FD0 special
080F3590 label      080F3B10 works      080F3B70 officer    080F3BA4 city       080F3D6C label      080F3D88 war
080F3E2C label      080F3EC0 war        080F4118 label      080F4130 war        080F41BC works      080F41E0 label
080F41FC works      080F4A68 general    080F4ACC city       080F4AF0 war        080F4B04 label      080F4B60 war
080F4F4C works      080F55A8 label      080F55B8 officer    080F57C0 works      080F5EE0 label      080F5F00 officer
080F6648 diplomacy  080F72C4 label      080F7350 diplomacy  080F7A68 system     080F8048 label      080F8088 works
080F8A24 scheme     080F8D28 label      080F8D78 scheme     080F94A0 special    080F9684 counsel
080FA318 label      080FA83C system     080FAEEC label      080FB998 internal   080FB9E4 general    080FC588 internal   080FCB48 label
080FCBD0 diplomacy  080FCBF0 label      080FCC58 diplomacy  080FCC8C label      080FDD24 war        080FDF00 label
080FDF10 war        080FE018 label      080FE020 war        080FEB6C label      080FEC88 battle     080FF250 label
080FF350 internal   080FF358 label      080FF5E8 system     081E1A64 general    081E1B14 officer    081E3558 battle     081E5E5C officer    081E5E74 scheme
081E5E88 diplomacy  081F6804 city       081F681C officer    081F6858 city       081F6890 force
081F6924 disaster   081F694C officer    081F6984 disaster   081F6CA0 works      081F6CC8 officer    081F71E0 label
081F7C04 system     081F82B4 war        081F84D0 diplomacy  081F8604 scheme     081F9224 war        081F96B0 label
"""

# The places of a text from the left, as the functions fill them; a text that is not named here has only words and values.
TEXT_ROLES = """
080D2178 actor -
080D21D4 target target_city actor
080D21F8 actor target_city
080D2220 actor target_city
080D2258 actor -
080D2294 target actor
080D2324 actor
080D2354 target -
080D2368 actor target
080D3508 actor target
080D4F1C actor target
080D4F3C actor target_city
080D4F60 actor city target_city
080D4FB4 actor city target_city
080D7368 ^other
080D748C ^other
080D7508 actor
080D754C actor -
080D8F6C actor
080DA54C target -
080DA55C target -
080DA564 target -
080DA610 actor -
080DB208 to target -
080DB294 target -
080DB2A8 target -
080DB2B8 target -
080DB2E8 target
080DB314 target
080DB328 target
080DB418 target
080DB438 target
080DC068 actor -
080DC0A4 actor - -
080DC174 actor -
080DC18C actor -
080DEA20 actor -
080DEB44 to -
080DEB84 actor
080DF364 actor -
080DF36C to actor -
080DF378 ^actor
080DF444 actor -
080DF494 actor -
080DF52C ^actor
080DF5E4 to
080E0300 to
080E0850 city
080E0898 target - -
080E08D4 target
080E0938 to -
080E0958 to -
080E0A7C to target
080E0ABC to target actor
080E0B14 target_city -
080E0B3C target
080E0BD0 target
080E0C08 actor city -
080E0C2C other -
080E0C48 city -
080E178C target -
080E179C target -
080E1920 target -
080E1F00 actor -
080E1F18 to -
080E1F50 target amount.men
080E1F7C target amount.men
080E1FB0 to -
080E1FE0 actor -
080E2148 target_city
080E2720 to -
080E346C target
080E3488 actor
080E34B4 actor -
080E34E0 target -
080E59B4 ^actor
080E59D0 ^actor
080E5A04 to city actor
080E5A28 city
080E600C actor - -
080E6070 target
080E6094 target
080E6654 city
080E666C target
080E66C8 target actor city -
080E66EC target actor city -
080E6860 to
080E6894 to
080E6978 to city
080E8A18 ^to
080E9E7C city - -
080E9FE0 target - - -
080EA080 target - -
080EA098 target - -
080EA148 city actor
080EA1E0 target - - - -
080EA20C target
080EA268 actor -
080EA314 actor
080EAB5C target
080EBB10 - amount.gold
080EBB24 - amount.gold
080ECA50 actor -
080EDED4 city
080F02D8 target
080F030C target
080F03A8 city
080F0D80 city
080F131C ^actor
080F1350 target
080F13F0 target -
080F140C target
080F1470 target
080F1488 actor
080F1500 - amount.goods -
080F1558 target
080F1574 amount.gold amount.food
080F1594 actor
080F15B0 amount.gold amount.food
080F15D0 target
080F1604 amount.percent -
080F1624 actor
080F1C7C target -
080F1D6C ^target
080F1D84 ^target
080F2FD0 city - -
080F3604 amount.gold
080F3B70 target -
080F3D88 actor -
080F3DA4 - actor
080F3DC8 ^actor
080F3EC0 to
080F3EE8 to actor
080F3F10 actor other target_city -
080F3F38 target_city other -
080F3F60 target_city -
080F3F84 target_city - -
080F3FA0 target_city -
080F3FC4 actor - target_city
080F3FE8 actor
080F40F4 target_city -
080F41BC city amount.soldiers*100 -
080F4288 amount.gold amount.months
080F4ACC city
080F4BB4 actor target_city
080F4CAC city target_city
080F4CFC target actor city target_city
080F4D70 city
080F4D94 actor
080F4DD4 city -
080F4DF8 city - -
080F4E58 amount.enemy_soldiers*100 - -
080F4ECC target_city actor
080F4F04 target_city city actor
080F561C target
080F5670 target amount.loyalty -
080F5800 city amount.people_loyalty -
080F5F3C to target other
080F5F60 city target -
080F6820 target target_city -
080F69B0 target - -
080F69F8 target
080F6A1C other
080F723C actor
080F73C8 - amount.goods
080F8198 amount.gold amount.food -
080F82B4 - amount.weapons -
080F8348 amount.horses -
080F8A8C target other -
080F8AA0 target -
080F8AFC actor target_city
080F8B5C target_city -
080F8B70 target_city target -
080F8BD0 target_city -
080F8BE4 target_city
080F8C3C target_city -
080F8C5C city amount.gain -
080F8C74 target_city -
080F8C94 city amount.gain -
080F8CAC target_city -
080F8CCC city amount.gain -
080F8CE4 target_city -
080F8D04 city amount.gain -
080F8D78 target_city -
080F8D8C target_city -
080F8DA4 city
080F8DC0 city -
080F94A0 actor -
080F94CC target - -
080F94FC target -
080F9528 target
080F9548 city
080FA864 city
080FCBD0 target_city
080FCC58 amount.gold amount.food
080FDEBC amount.officers
081E1B14 actor -
081E3558 ^target
081E3578 target - - -
081E359C actor target
081E35C4 actor
081E35E4 ^actor
081E36A4 target -
081E36F0 amount.gate -
081E3724 to -
081E4730 actor -
081E4754 actor -
081E4798 to - -
081E4868 to -
081E4880 to
081E49C8 target -
081E4A54 actor -
081E4AD4 target -
081E4B1C target_city
081E4B78 ^target
081E4B88 ^target
081E5E5C to -
081E5E74 to actor
081E5E88 to target
081F6804 city -
081F681C to -
081F6838 city - target
081F6858 city actor
081F6890 city actor -
081F68A8 city
081F68C4 actor -
081F68E0 target city actor -
081F6904 target actor city -
081F6924 to city -
081F694C to target
081F696C target
081F6984 to city -
081F6A04 city
081F6A30 to city -
081F6AAC city
081F6C38 to city amount.men*100
081F6C68 actor city
081F6CA0 to city -
081F6CC8 to other actor
081F6CEC actor city
081F82B4 actor - - target_city
081F8604 target_city city - amount.gain -
"""

TEXT_RESULTS = """
success 080D2354 080D2368 080D3508 080DB294 080DB2A8 080DB2B8 080DB418 080F8BE4 080F8C5C 080F8C94 080F8CCC 080F8D04
success 080F3C60 081E3694 081E36A4 081E36F0 081F8604 080F94A0 080F94CC 080F94D8 080F94FC 080F9528 080F9548
failure 080DB2E8 080DB314 080DB328 080DB438 080F56A4 080F8A70 080F8A8C 080F8AA0 080F8DA4 080F8DC0 081E3704 081F68C4
accepted 080D4F60 080F3D88 080F4D94 080F4DD4
refused 080D4F3C 080F3DA4 080F4DF8
died 080E08A8 080E34E0 080E6070 081F6838
wounded 080DA54C 080DA5A4 080DA5AC 080DB208 080E08B0 080E178C 080E179C 081E3558 081E49C8
captured 080E08D4 080E0A7C 080E0ABC 081E4B78 081E4B88
released 080F13F0 080F140C 080F5F60
left 080EA268 080F3B70 080F5F3C 081E1B14
founded 080E0C08
independent 080E66C8 080E66EC 081F68E0 081F6904
unified 080ECA50
destroyed 080E6094
victory 080F1300
defeat 080F130C
undecided 080DFBE0
lost 080F3C74 080F3C88 080F3CA8
broken 080F69B0 080F723C
"""

# Texts without a row in game_text.csv: blanks and line ends that stand between words.
WITHOUT_ROW = """
080DC00C 080E190C 080E3454 080E3ADC 080E59F0 080EBA50 080EED1C 080EEEBC 080F0410 080FCC2C 081E1B10
"""

# A thousand messages have one subject; these numbers stand for another one.
CHAPTERS = {
    0: "general", 1: "counsel", 2: "works", 3: "works", 4: "officer", 5: "scheme", 6: "system", 7: "aftermath", 8: "battle", 9: "battle",
    10: "council", 11: "diplomacy", 12: "council", 13: "works", 14: "counsel", 15: "battle", 16: "special", 17: "force",
    18: "diplomacy", 19: "diplomacy", 20: "diplomacy", 21: "diplomacy", 22: "diplomacy", 23: "diplomacy", 24: "system", 25: "force",
}
MESSAGE_FAMILIES = ((0x005E, 0x006C, "diplomacy"), (0x2724, 0x273F, "special"), (0x2AF8, 0x2AF8, "wandering"), (0x2B01, 0x2B0C, "special"))

# In the language of the messages the first officer is the speaker, the second the one who listens, the third the one they
# speak of; the fourth and the sixth are further ones, the fifth a prisoner. Where a function gives them otherwise:
MESSAGE_ROLES = "a1=actor a2=to a3=target a4=other a5=target a6=other c1=city a1.city=city a2.city=city"
OTHER_ROLES = (
    (0x004A, 0x004A, "a3=to"),
    (0x005E, 0x005E, "a3=other"),
    (0x0FA2, 0x0FCA, "a2=target a3=other"),
    (0x138C, 0x138C, "a1=to a2=actor"),
    (0x1391, 0x1392, "a1=target a2=other"),
    (0x1396, 0x1397, "a2=target"),
    (0x13A2, 0x13A2, "a1=other"),
    (0x13A3, 0x13A4, "a2=target"),
    (0x13A5, 0x13A5, "a2=target a2.city=target_city"),
    (0x13A6, 0x13A6, "a2=target"),
    (0x13AC, 0x13AE, "a1=target a2=other"),
    (0x13B1, 0x13B5, "a1=to"),
    (0x13B7, 0x13B7, "a2=target"),
    (0x1B58, 0x1B58, "a1=target"),
    (0x2710, 0x2712, "a2=target"),
    (0x271E, 0x271E, "c1=target_city"),
    (0x272E, 0x272E, "a1=target"),
    (0x2736, 0x2738, "a1=target"),
    (0x2B01, 0x2B05, "a2=other"),
    (0x2EE0, 0x2EE1, "a2=actor a4=to"),
    (0x2EE3, 0x2EE3, "c1=target_city"),
    (0x2EE5, 0x2EE6, "a4=to"),
    (0x2EF0, 0x2EF8, "c1=target_city"),
    (0x426A, 0x426A, "a1=to"),
    (0x4A38, 0x4A54, "c1=target_city"),
    (0x59D8, 0x59E4, "c1=target_city"),
)

MESSAGE_RESULTS = (
    ("success", "0800 0BCC-0BCD 0FA2 0FC3-0FC4 138E 13A3 13A5 13A7-13A9 466C-466D 4A50-4A51 4E31-4E32 5216-5218 55FF-5600 59E0-59E1"),
    ("failure", "0FC5-0FC6 0FCA 138D 139C-139D 13A2 13A4 13A6 13AA 466E-4670 4A52-4A54 4E33-4E35 5219-521B 5601-5603 59E2-59E4"),
    ("accepted", "0FC0 0FC7 2AFB-2AFC 4652-4657 4666-4669 4A3A-4A3C 4A4A-4A4D 4E24-4E26 520B 5211-5212 55F5-55F6 55F9-55FA 59DA 59DC-59DD"),
    ("refused", "0FA3 0FC1-0FC2 0FC8 2AFD 4658-4660 466A-466B 4A3D-4A44 4A4E-4A4F 4E27-4E2A 4E2F-4E30 520C-5210 5213-5215 55F7-55F8 55FB-55FE 59DB 59DE-59DF"),
)


def _rows(relative: str) -> list[dict[str, str]]:
    with (GAME / relative).open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def text_rows() -> list[dict[str, Any]]:
    """One row for each text of the ROM: number in ``game_text.csv``, address, family, roles, result."""
    words = TEXT_FAMILIES.split()
    starts, families = [int(word, 16) for word in words[::2]], words[1::2]
    if starts != sorted(set(starts)):
        raise ValueError("the ranges of the families are not in order")
    roles = {int(line.split()[0], 16): line.split()[1:] for line in TEXT_ROLES.strip().splitlines()}
    if len(roles) != len(TEXT_ROLES.strip().splitlines()):
        raise ValueError("two rows name the places of one text")
    results: dict[int, str] = {}
    for line in TEXT_RESULTS.strip().splitlines():
        code, *addresses = line.split()
        for address in addresses:
            if results.setdefault(int(address, 16), code) != code or code not in RESULTS:
                raise ValueError(f"0x{address} has no clear result")
    numbers = {int(row["address"], 16): row["string_id"] for row in _rows("texts/game_text.csv")}
    without = {int(word, 16) for word in WITHOUT_ROW.split()}
    used, out = set(), []
    for row in _rows("game_data/rom_tables/strings.csv"):
        address = int(row["address"], 16)
        place = bisect_right(starts, address) - 1
        if place < 0:
            raise ValueError(f"no family holds the text 0x{address:08X}")
        used.add(place)
        family = families[place]
        if family not in FAMILIES:
            raise ValueError(f"{family} is no family")
        if address not in numbers and address not in without and family != "internal":
            raise ValueError(f"0x{address:08X} {row['text']!r} has no row in game_text.csv")
        if address in numbers and address in without:
            raise ValueError(f"0x{address:08X} has a row in game_text.csv")
        count = sum(slot != "%%" for slot in SLOT.findall(row["text"]))
        named = roles.pop(address, ["-"] * count)
        if sum(not role.startswith("^") for role in named) != count:
            raise ValueError(f"0x{address:08X} {row['text']!r} has {count} places, not {' '.join(named)!r}")
        out.append({"string_id": numbers.get(address, ""), "address": f"0x{address:08X}", "family": family, "roles": " ".join(named), "result": results.pop(address, "")})
    if roles or results or len(used) != len(starts):
        left = [f"0x{address:08X}" for address in (*roles, *results)] + [f"0x{starts[place]:08X}" for place in range(len(starts)) if place not in used]
        raise ValueError(f"no text stands at {' '.join(left)}")
    for role in sorted({role for row in out for role in row["roles"].split()}):
        if not re.fullmatch(r"-|\^?(?:actor|target|other|to)|city|target_city|amount\.[a-z_]+(?:\*100)?", role):
            raise ValueError(f"{role} is no role")
    return out


def _message_result() -> dict[int, str]:
    results: dict[int, str] = {}
    for code, numbers in MESSAGE_RESULTS:
        for word in numbers.split():
            first, _dash, last = word.partition("-")
            for number in range(int(first, 16), int(last or first, 16) + 1):
                if number in results:
                    raise ValueError(f"message 0x{number:04X} has two results")
                results[number] = code
    return results


def message_rows() -> list[dict[str, Any]]:
    """One row for each run of messages with the same family, roles and result."""
    results, out = _message_result(), []
    for row in _rows("game_data/rom_tables/messages.csv"):
        number = int(row["message_id"])
        family = next((name for first, last, name in MESSAGE_FAMILIES if first <= number <= last), CHAPTERS[number // 1000])
        roles = dict(word.split("=") for word in MESSAGE_ROLES.split())
        for first, last, words in OTHER_ROLES:
            if first <= number <= last:
                roles.update(word.split("=") for word in words.split())
        made = {"family": family, "roles": " ".join(f"{place}={role}" for place, role in roles.items()), "result": results.pop(number, "")}
        if out and out[-1]["last"] == number - 1 and all(out[-1][name] == made[name] for name in made):
            out[-1]["last"] = number
        else:
            out.append({"first": number, "last": number, **made})
    if results:
        raise ValueError(f"no message has the number {' '.join(f'0x{number:04X}' for number in results)}")
    return out


def _csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode("utf-8-sig")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="compare the files, write nothing")
    args = parser.parse_args(argv)
    texts, messages = text_rows(), message_rows()
    wrong = []
    for relative, rows in ((TEXTS_PATH, texts), (MESSAGES_PATH, messages)):
        path, data = GAME / relative, _csv_bytes(rows)
        if not args.check:
            path.write_bytes(data)
        elif not path.is_file() or path.read_bytes() != data:
            wrong.append(relative)
    count = sum(row["last"] - row["first"] + 1 for row in messages)
    return gba_local_files.finish(
        "gba_build_event_text_table",
        f"{len(texts)} texts, {sum(' ' in row['roles'] for row in texts)} of them with several places; {count} messages in {len(messages)} rows",
        (), [f"{relative} differs" for relative in wrong])


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_build_event_text_table", main))
