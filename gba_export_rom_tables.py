"""Write ``rom_free_csv_runtime/game_data`` from the ROM.

    python gba_export_rom_tables.py            write the files and the manifest
    python gba_export_rom_tables.py --check    compare them with the ROM, write nothing

The ROM gives every number and every Japanese text. The translations are our own: they are taken from the files of the
repository by the number of their row and written back as they stand; so are ``ui_text.csv``, ``README.txt`` and the two
tables of ``gba_build_event_text_table.py``. The rows
``native.*`` of ``ui_text.csv`` translate texts that the ROM gives, or that the runtime puts together from them; the tool
names each row whose Japanese can be neither: no screen needs it, a sentence with filled places goes by the row with the places.
The files of ``expansion`` are no part of the ROM; ``dos_export_expansion.py`` writes them, and here they are taken along as they stand.

Both ways end with the addresses that the runtime names and no table covers; a text is taken along without a word, a
number table needs a line in ``TABLES``. The exit code is 1 while one is left, while a file differs or while such a row is there.
"""

from __future__ import annotations

import argparse
import ast
import csv
import io
import json
import re
import sys
import unicodedata
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Sequence

import gba_local_files
from gba_rom_integrity import load_gba_rom_bytes

ROOT = Path(__file__).resolve().parent
RUNTIME_DIR = ROOT / "rom_free_csv_runtime"
OWN_DIR = RUNTIME_DIR / "game_data"  # where the translations stand
GAME_TEXT_PATH, UI_TEXT_PATH, README_PATH = "game_text.csv", "ui_text.csv", "README.txt"
EVENT_PATHS = ("event_texts.csv", "event_messages.csv")  # written by gba_build_event_text_table.py

BASE = 0x08000000
CODE_END = 0x080D1E78

TEXT_SECTION = (0x080D1E78, 0x080FF700)
MIXED_SECTIONS = ((0x081E1700, 0x081E5EAC), (0x081F67E8, 0x081F96BC))
MESSAGE_BANK_POINTERS = tuple((0x0820606C + 4 * bank) if bank <= 0x12 else 0x082095A4 + 4 * (bank - 0x13) for bank in range(26))
RESOURCE_OFFSETS_0827E1D8, RESOURCES_084A2442 = 0x0827E1D8, 0x084A2442
BRUSHWOOD_ROUNDS = 500
ROADS_081E39E0, STATIC_CITIES_0821C724 = 0x081E39E0, 0x0821C724
# 0x0806A744: records and years of the officers who appear later, and the halfword +8 of the scenario's header
APPEARANCES = (
    (0x08222D68, 0x0822293C, 296), (0x08224488, 0x08222A64, 235), (0x082256E4, 0x08222B4F, 200),
    (0x08226684, 0x08222C17, 160), (0x08227304, 0x08222CB7, 114), (0x08227BEC, 0x08222D29, 60),
)
FIELD_TILE_RESOURCE, FIELD_TILE_CLASSES, FIELD_TILE_BYTES, FIELD_TILE_COLUMNS = 0xB0, 88, 0x0DC0, 40

# What the runtime names and never reads: screen, loudspeaker and lists of functions.
NOT_DATA = (
    (0x080FF700, 0x081E1700, "sound"),
    (0x081E1720, 0x081E1730, "sizes of a picture"),
    (0x081E179C, 0x081E186C, "functions that sort"),
    (0x081E192C, 0x081E194C, "functions that judge a war"),
    (0x081E2330, 0x081E2334, "tile of a mark"),
    (0x081E2374, 0x081E2394, "functions of the four city values"),
    (0x081E239C, 0x081E23BC, "functions of the four city values"),
    (0x081E2458, 0x081E3558, "small letters"),
    (0x081E362C, 0x081E3648, "functions of the battle commands"),
    (0x081E3754, 0x081E3780, "functions of the battle commands"),
    (0x081E3C60, 0x081E3C8C, "tiles of a gate"),
    (0x081E4A28, 0x081E4A4C, "functions of the battle commands"),
    (0x081E4B50, 0x081E4B5C, "functions of the battle commands"),
    (0x081E5EAC, 0x081F584C, "pictures of the letters"),
    (0x081F7230, 0x081F7234, "tile of a mark"),
    (0x081F7486, 0x081F7490, "tiles of a window"),
    (0x081F74B4, 0x081F7538, "tiles of a window"),
    (0x081F7610, 0x081F7620, "functions of the ruler"),
    (0x081F76C4, 0x081F7714, "tiles of a window"),
    (0x081F771C, 0x081F7750, "tiles of a window"),
    (0x081F78D0, 0x081F7930, "colours"),
    (0x081F84B4, 0x081F84D0, "functions of the diplomacy commands"),
    (0x081F8690, 0x081F86B0, "functions of a visit"),
    (0x081F86B4, 0x081F86C0, "functions of a visit"),
    (0x081F86C8, 0x081F8708, "functions of the adviser"),
    (0x081F8758, 0x081F87B4, "functions of the city values"),
    (0x081F9104, 0x081F9160, "tiles of a number"),
    (0x081F9172, 0x081F9198, "colours of the text"),
    (0x081F94F8, 0x081F9530, "places in a window"),
    (0x0820606C, 0x082060B8, "message banks, held by messages.csv"),
    (0x082095A4, 0x082095C0, "message banks, held by messages.csv"),
    (0x08219DDC, 0x0821A178, "picture of a face"),
    (0x0822A0B8, 0x08246C08, "tiles, tile maps, colours"),
    (0x08246C98, 0x084C687C, "tiles, tile maps, colours, faces"),
)

# name, address, one row, rows, meaning. "text5" is a text of 5 bytes, "sjis" a letter as a halfword with
# its lead byte above, "x" a number written as hex. Rows ("FF", end) cuts a run of bytes after each FF;
# rows ("songs", number) reads the rows through the pointers at the address.
TABLES: tuple[tuple[str, int, str, Any, str], ...] = (
    ("loyalty_cap", 0x080D2F5C, "u8", 1, "highest loyalty (0x08007028)"),
    ("runtime_b_template", 0x080D2F84, "u8*28", 1, "runtime-B record of an officer who appears (0x0806A744)"),
    ("force_record_caps", 0x080E4ECC, "u16*28", 1, "cap of each halfword of the force record, gold +0x2C, food +0x2E (0x08060978 callers)"),
    ("emperor_messages", 0x080ED7F0, "u16*2", 1, "message ids of the month event 0x0807D798"),
    ("option_titles", 0x080F0CD8, "x32*4", 1, "0x0808A37C: where the titles of the four questions of a new game stand"),
    ("option_first_answers", 0x080F0D0C, "x32*4", 1, "0x0808A37C: where the first answers stand"),
    ("option_second_answers", 0x080F0D4C, "x32*4", 1, "0x0808A37C: where the second answers stand"),
    ("option_defaults", 0x080F0D5C, "u16*4", 1, "0x0808A37C: the answer on which the cursor starts"),
    ("plunder_shares", 0x081E175C, "u16*3", 2, "tribe raid: percent of gold and food by strength, second row the hard level"),
    ("song_heads", 0x08107D54, "u8*4 x32*n", ("songs", 63), "0x080C9AA4: number of tracks, rank and pointers of a song; no notes"),
    ("city_init_pointers", 0x080F9CC0, "x32*6", 1, "0x080AABF8: scenario_N_cities.csv of each scenario"),
    ("officer_init_pointers", 0x081E1914, "x32*6", 1, "0x08008DDC: scenario_N_officers.csv of each scenario"),
    ("header_pointers", 0x081F7F48, "x32*6", 1, "0x08086D6C: scenarios.csv, the header of each scenario"),
    ("ability_functions", 0x081E186C, "x32*17", 1, "0x08008C9C: function that gives ability 0..16"),
    ("ability_masks", 0x081E18B0, "x32*25", 1, "0x08008C9C: flag at runtime-A +0x0C of ability 17..41"),
    ("war_advice_kinds", 0x081E194C, "u16*8", 1, "score by which each judgement of a war looks for an officer"),
    ("policy_norm_100", 0x081E195C, "u16*101", 1, "0x080D06B4: input 0..100 as a share of 65535"),
    ("policy_norm_22", 0x081E1A26, "u16*23", 1, "0x080D0680: input 0..22 as a share of 65535"),
    ("weapon_supply_weights", 0x081E1A54, "u16*3", 1, "weights of the three weapon kinds"),
    ("manufacture_weights", 0x081E1A5A, "u16*5", 1, "weights of the five things a city makes"),
    ("envoy_messages_sent", 0x081E1CF4, "u16*2", 8, "message ids of a diplomacy command when the envoy leaves"),
    ("envoy_messages_result", 0x081E1D14, "u16*3", 8, "message ids of a diplomacy command, three answers"),
    ("envoy_messages_codes", 0x081E1D44, "u16*4", 8, "message ids of a diplomacy command by result code"),
    ("envoy_messages_reasons", 0x081E1D84, "u16*3", 8, "message ids of a diplomacy command by reason"),
    ("envoy_messages_end", 0x081E1DB4, "u16*2", 8, "message ids of a diplomacy command, accepted and refused"),
    ("envoy_messages_terms", 0x081E1DD4, "u16*2", 8, "message ids of a diplomacy command, terms"),
    ("envoy_messages_payload", 0x081E1DF4, "u16*6", 8, "message ids of a diplomacy command by payment"),
    ("command_bases", 0x081E1E9C, "u16*11", 1, "0x08019706: first command code of each main command"),
    ("command_submenus", 0x081E1EB2, "u16*31", 1, "0x08019850: rows of the submenus, 65535 a missing row"),
    ("city_cells", 0x081E1EF0, "u16*16", 17, "0x0801B394: city on each cell of the strategic map, 65535 none"),
    ("area_cells", 0x081E2110, "u16*16", 17, "0x0801B84A: area on each cell of the strategic map, 65535 none"),
    ("command_stats", 0x081E23EC, "u16*12", 1, "stat that a command asks of an officer"),
    ("command_abilities", 0x081E2404, "x32*12", 1, "ability flags that a command asks of an officer"),
    ("trap_bar", 0x081E2440, "u32*6", 1, "0x0801E1E0: 1 when the officer of key 0x26 lays no trap in this scenario"),
    ("target_command_ids", 0x081E361C, "u16*7", 1, "battle commands on an enemy"),
    ("terrain_costs", 0x081E3648, "u16*16", 1, "movement cost of terrain 0..15, 255 blocked"),
    ("class_marks", 0x081E3668, "u8*9", 1, "0x0802EC30: mark at the cursor by unit class and field"),
    ("persuasion_messages", 0x081E3716, "u16*2", 1, "message ids of 流言, worked and failed"),
    ("battle_command_ids", 0x081E373E, "u16*11", 1, "battle commands of the first menu"),
    ("deployment", 0x081E3780, "u16*20", 11, "fixed places of the units on a siege map, 20 x 11 cells"),
    ("gate_caps", 0x081E3938, "u8*43", 1, "highest gate defence of each city"),
    ("fort_caps", 0x081E3963, "u8*7", 1, "highest gate defence of the seven passes"),
    ("fire_bases", 0x081E3AE2, "u8*16", 1, "base chance of a fire by terrain"),
    ("weather_steps", 0x081E3AF8, "u8*5", 5, "0x08033100: tenths up to which the next weather comes, by weather"),
    ("wind_steps", 0x081E3B11, "u8*6", 6, "0x080331C0: tenths up to which the next wind comes, by wind"),
    ("wind_strength_steps", 0x081E3B35, "u8*3", 3, "0x080331C0: tenths up to which the next strength comes, by strength"),
    ("mirror_places", 0x081E3E9C, "u16*6", 1, "mirrored places of a field battle"),
    ("step_x", 0x081E3EA8, "s16*37", 1, "0x0803F660: column step of direction 0..36"),
    ("step_y_even", 0x081E3EF2, "s16*37", 1, "0x0803F660: row step in an even column"),
    ("step_y_odd", 0x081E3F3C, "s16*37", 1, "0x0803F660: row step in an odd column"),
    ("behind_steps", 0x081E3F86, "u16", 1, "behind the step tables; 0x0803F660 reads on for a code above 36"),
    ("side_flags", 0x081E3F88, "u16*6", 1, "flag of the battle side that a lost list clears, 65535 none"),
    ("behind_steps_far", 0x081E3F94, "u16*53", 4, "behind the step tables up to code 255"),
    ("duel_steps", 0x081E43C8, "u8*n", ("FF", 0x081E4537), "0x08043464: steps and pictures of the duel, one sequence a row"),
    ("garrison_shares", 0x081E470D, "u8*5", 5, "percent of the soldiers for unit 1..5 (row) of 1..5 units"),
    ("status_reasons", 0x081E4790, "u16*2", 1, "message ids of a unit that a status holds"),
    ("cell_reasons", 0x081E4794, "u16*2", 1, "message ids of a unit that its field holds"),
    ("turn_order", 0x081E47D4, "u8*6", 2, "order of the six armies, attacker or defender first"),
    ("stratagem_ids", 0x081E4A14, "u16*9", 1, "battle commands of the 計略 menu"),
    ("linked_groups", 0x081E4A98, "u16*3", 1, "groups that a talk in battle takes along"),
    ("treaty_command_ids", 0x081E4B48, "u16*3", 1, "battle commands of the 交渉 menu"),
    ("off_map_limits", 0x081E4B5C, "u16*6", 1, "0x100 for each of the six sides of the map"),
    ("item_pages", 0x081E4CA6, "u16*2", 32, "0x08060274: abilities that an item gives, 65535 none"),
    ("sigmoid_shape", 0x081E4E28, "u16*2", 1, "0x080607BC: shift and number of entries of the next table"),
    ("sigmoid", 0x081E4E2C, "u16*16", 128, "0x080607BC, 0x0800DAE8: 1 / (1 + e^-x) as a share of 65535"),
    ("force_init_pointers", 0x081E5E2C, "x32*6", 1, "0x080616A0: scenario_N_forces.csv of each scenario"),
    ("letters", 0x081F584C, "sjis*18", 111, "0x080B20EC: letters of the large font in their order"),
    ("rebellion_relations", 0x081F6880, "u16*8", 1, "relations after a rebellion"),
    ("appearance_pointers", 0x081F6D10, "x32*6", 1, "0x0806A744: records of the officers who appear, each scenario"),
    ("appearance_year_pointers", 0x081F6D28, "x32*6", 1, "0x0806A744: their years, each scenario"),
    ("areas", 0x081F6D40, "text13 u8*7", 8, "name of an area and its cities, 255 none"),
    ("area_255", 0x081F812C, "x8*2", 1, "0x080766F0: what a sentence reads as the area of an officer who has none, 0x081F6D40 + 255 * 20"),
    ("city_places", 0x081F6EE4, "u16*2", 43, "column and row of a city on the strategic map"),
    ("city_pictures", 0x081F6F90, "u8*43", 1, "0x080701B0: picture class of each city"),
    ("menu_rows", 0x081F7234, "u16*8", 36, "0x0806C908: place, size and first tile number of a menu"),
    ("window_frames", 0x081F7474, "x16*9", 1, "0x0806CD60: tile numbers of the message window frames"),
    ("view_steps_x", 0x081F7490, "s16*9", 1, "column step of the nine directions on the strategic map"),
    ("view_steps_y", 0x081F74A2, "s16*9", 1, "row step of the nine directions on the strategic map"),
    ("level_goals", 0x081F7538, "u16*6", 1, "0x08070F40: month from which the level rises, each scenario"),
    ("office_roles", 0x081F75A0, "u16*4", 1, "0x080735E4: role that each office of the ruler menu gives, 9 the governor"),
    ("office_messages", 0x081F75BC, "u16*6", 1, "message ids of an office given and taken"),
    ("short_kana", 0x081F764C, "u8*58", 1, "second byte of the full letter of the half letter 0xA6..0xDF"),
    ("prompt_tiles", 0x081F7714, "x16*2", 1, "tile numbers of the two arrows of a prompt"),
    ("diaochan_flight_keys", 0x081F7B24, "u16*5", 1, "profile keys of the flight of 貂蟬"),
    ("diaochan_keys", 0x081F7B2E, "u16*10", 1, "profile keys of the people of the 貂蟬 event"),
    ("league_lord_keys", 0x081F7B42, "u16*10", 1, "profile keys of the lords who may lead against 董卓"),
    ("league_keys", 0x081F7B56, "u16*11", 1, "profile keys of the lords of the league"),
    ("league_need_keys", 0x081F7B6C, "u16*3", 1, "profile keys that must live for the league"),
    ("league_root_keys", 0x081F7B72, "u16*3", 1, "profile keys of 董卓, 曹操 and the third"),
    ("league_late_keys", 0x081F7B78, "u16*10", 1, "profile keys of the later lords"),
    ("ruler_abilities", 0x081F7C38, "u8*6", 1, "0x08081534: lowest ability (3) and points to spread (3) of a new ruler by band of age"),
    ("name_page_ends", 0x081F7D30, "x16*50", 1, "0x08086128: last letter of each page of the name keyboard"),
    ("name_page_starts", 0x081F7D94, "x16*50", 1, "0x08086128: first letter of each page of the name keyboard"),
    ("reading_letters", 0x081F7E5C, "sjis*60", 1, "0x08086898: signs on the keys of the reading"),
    ("reading_letters_narrow", 0x081F7ED4, "text60", 1, "0x08086898: the narrow sign that each key writes"),
    ("blank_runtime_a", 0x081F7F10, "x8*20", 1, "runtime-A record of a profile that is not in the scenario"),
    ("council_messages", 0x081F8014, "u16*6", 1, "message ids of the opinions in the council"),
    ("option_flags", 0x081F7F98, "x32*4", 1, "0x08088B7C: bit of 0x02013500 that the answer to each question sets"),
    ("face_keys", 0x081F8040, "u16*40", 1, "0x0808FE3C: profile keys of the faces 286..325 of a man"),
    ("face_first", 0x081F8090, "u16*4", 1, "0x0808FE3C: first face of a ruler, man and woman, and of an officer, man and woman"),
    ("face_last", 0x081F8098, "u16*4", 1, "0x0808FE3C: last face of the same four"),
    ("council_heads", 0x081F80B0, "u16*3", 1, "message ids that open the council"),
    ("area_none", 0x081F812C, "u8*2", 1, "0x080ACCD0: what stands as the name of area 255, of an officer without a city"),
    ("war_words", 0x081F821C, "u16*7", 5, "message ids by the manner of speech of the one who speaks"),
    ("military_functions", 0x081F8374, "x32*7", 1, "function of each military command"),
    ("military_kinds", 0x081F8390, "u8*8", 1, "precheck of each military command"),
    ("personnel_functions", 0x081F8400, "x32*4", 1, "function of each personnel command"),
    ("personnel_kinds", 0x081F8410, "u16*8", 1, "precheck of each personnel command"),
    ("window_letters", 0x081F8468, "u16*25", 1, "0x0809D8F4: letter, column and row of the signs in a window, closed by 65535"),
    ("payment_shares", 0x081F8514, "u16*6", 1, "terms of a payment between computer rulers"),
    ("payment_kinds", 0x081F8520, "u16*4", 1, "terms of a payment between computer rulers"),
    ("payment_draws", 0x081F8528, "u8*10", 1, "payment by the drawn tenth"),
    ("payment_limits", 0x081F8532, "u16*3", 1, "limits of a payment between computer rulers"),
    ("captive_messages", 0x081F85A8, "u16*2", 5, "message ids of a captive, refused and joined"),
    ("rumour_messages", 0x081F85C0, "u16*4", 1, "message ids of the 流言 command"),
    ("rumour_messages_b", 0x081F85C8, "u16*3", 1, "message ids of the 流言 command, second group"),
    ("rumour_messages_c", 0x081F85CE, "u16*3", 1, "message ids of the 流言 command, third group"),
    ("strategy_kinds", 0x081F8640, "u8*6", 1, "precheck of each 計略 command"),
    ("taught_abilities", 0x081F8664, "u16*22", 1, "abilities that a visitor teaches"),
    ("visit_messages", 0x081F86C0, "u16*4", 1, "message ids of a visit by family"),
    ("advice_messages", 0x081F8708, "u16*16", 1, "message ids of the adviser"),
    ("report_flags", 0x081F87B4, "u16*7", 1, "0x080AA710: flag at city +0x56 of the values 0x1B..0x21"),
    ("city_distance", 0x081F8876, "u8*43", 43, "0x080AAB0C: steps between two cities, 1 neighbours"),
    ("main_functions", 0x081F8FB0, "x32*6", 1, "0x08019DF4: function of each main command"),
    ("command_functions", 0x081F8FC8, "x32*7", 1, "0x080AD060: function of each group of ten commands"),
    ("placement_marks", 0x081F9260, "x16*6", 1, "0x080BA194: mark of the six armies on the map of the places"),
    ("report_columns", 0x081F92BC, "x32*2", 7, "0x080C566C: columns of the officer list of a city by the report byte 0..6, the first word of each row"),
    ("event_masks", 0x081F9650, "u16*6", 1, "0x080C5174: flag at city +0x56 of each disaster"),
    ("info_functions", 0x081F9670, "x32*5", 1, "0x080C5D38: function of each information command"),
    ("info_rows", 0x081F9684, "u16*5", 2, "0x080C5D38: function number of a menu row, own city and other"),
    ("items", 0x082197C0, "u8*4 text16", 32, "numbers and name of an item"),
    ("rank_classes", 0x08219A40, "u16*22", 21, "0x080068E0: rank class of profile 0..461"),
    ("global_template", 0x08219238, "x8*24", 59, "0x08089AD8, 0x08086D6C: what the title and a new game lay over 0x02013500"),
    ("policy_layers", 0x08228D34, "u16*4", 1, "0x080605DC: layers and width of each"),
    ("policy_weights_a", 0x08228D3C, "s32*24", 30, "0x080607BC: 23 weights and the bias of a middle value, 16.16"),
    ("policy_weights_b", 0x0822987C, "s32*31", 17, "0x080607BC: 30 weights and the bias of an output, 16.16"),
    ("city_picture_pointers", 0x0823BB00, "x32*2", 4, "0x080701B0: where the tiles and the map of a city picture stand"),
    ("menu_tile_pointers", 0x08246C08, "x32*36", 1, "0x0806C908: where the tiles of a menu stand"),
    ("text_writers", 0x084C687C, "x32*4", 2, "0x080B2C84: functions that draw a text"),
    ("text_writers_b", 0x084C68CC, "x32*4", 1, "0x080B2C84: functions that draw a text"),
    *((f"appearances_{scenario}", records, "u16 x8*2 x32 u8*3 x8 x32 x16 u16", count, "0x0806A744: officers who appear later, the fields of scenario_N_officers.csv")
      for scenario, (records, _years, count) in enumerate(APPEARANCES)),
    *((f"appearance_years_{scenario}", years, f"u8*{count}", 1, "0x0806A744: year - 100 in which each of them appears")
      for scenario, (_records, years, count) in enumerate(APPEARANCES)),
)

# The records of a scenario, the people and the cities: a column for each field in the order of the record.
HEADER_FIELDS = "year:u16 month:u8 season:u8 forces:u16 officers:u16 appearances:u16 half_0a:x16 items:u16*64 colours:u8*21 bytes_a1:x8*3"
CITY_FIELDS = (
    "next_city:u8 byte_01:x8 first_officer:u16 first_free:u16 first_hidden:u16 first_captive:u16 tribe_force:u8 byte_0b:x8 adviser:u16 "
    "chamberlain:u16 population:u16 gold:u16 food:u16 soldiers:u16 force:u8 development:u8 flood_control:u8 commerce:u8 technology:u8 "
    "city_class:u8 people_loyalty:u8 morale:u8 training:u8 byte_21:x8 crossbows:u16 strong_crossbows:u16 horses:u16 repeating_crossbows:u16 "
    "catapults:u8 battering_rams:u8 rice_sell_rate:u8 rice_buy_rate:u8 crossbow_price:u8 strong_crossbow_price:u8 horse_price:u8 byte_31:x8 "
    "invested:u16*4 policy_officers:u16*8 manufactured:u16 rice_sell_quota:u16 rice_buy_quota:u16 horse_quota:u16 crossbow_quota:u16 "
    "strong_crossbow_quota:u16 flags_56:x16 flags_58:x16 word_5a:x16"
)
FORCE_FIELDS = (
    "first_officer:u16 first_city:u8 bytes_03:x8*5 alliance_target:u8 attack_target:u8 break_alliance:u8 byte_0b:x8 strength:u16 "
    "relations:u8*21 target_force:u8 target_city:u8 bytes_25:x8*5 pending_city:u8 byte_2b:x8 pending_gold:u16 pending_food:u16 "
    "pending_soldiers:u16 pending_training:u16 pending_morale:u16 descriptor:u16"
)
OFFICER_FIELDS = "next_officer:u16 bytes_02:x8*2 items:x32 loyalty:u8 city:u8 force:u8 byte_0b:x8 abilities:x32 office:x16 profile:u16"
PROFILE_FIELDS = (
    "name_ja:text9 reading:text11 key:u16 parent:u16 compatibility:u8 birth:u8 family:u8 personality:x8 traits:x16 leadership:u8 martial:u8 "
    "intelligence:u8 politics:u8 charm:u8 byte_23:x8"
)
STATIC_CITY_FIELDS = "name_ja:text5 reading:text7 neighbours:u8*14 x:u8 y:u8 trade:x8 bytes_1d:x8*3"
NAMES = ("name_chs", "name_cht", "name_en")
TEXTS = ("text_chs", "text_cht", "text_en")

sys.path.insert(0, str(RUNTIME_DIR))
import run_game as _run_game

_run_game._install_package_shell()
from rotk_game.data import assets as _assets
from rotk_game.data import expansion_data as _expansion_data
from rotk_game.data import profile_runtime as _profile
from rotk_game.data import rom_tables as _rom_tables


# ---- the notation -------------------------------------------------------------------------------------------------
def text_notation(raw: bytes, *, plain: bool = True) -> str:
    """Letters as they read and every other byte as ``<1b>``; without ``plain`` a space is ``<20>`` too."""
    out, at = [], 0
    while at < len(raw):
        byte = raw[at]
        pair = raw[at:at + 2]
        if _is_pair(pair):
            letter = pair.decode("cp932", "replace") if byte < 0xF0 or byte >= 0xFA else ""
            shown = len(letter) == 1 and letter.encode("cp932", "replace") == pair
            out.append(letter if shown else f"<{pair[0]:02x}><{pair[1]:02x}>")
            at += 2
            continue
        if 0xA1 <= byte <= 0xDF or 0x21 <= byte <= 0x7E and byte not in b'<"' or byte == 0x20 and plain:
            out.append(raw[at:at + 1].decode("cp932"))
        else:
            out.append(f"<{byte:02x}>")
        at += 1
    text = "".join(out)
    if _rom_tables.text_bytes(text) != raw:
        raise ValueError(f"text does not return from its notation: {raw.hex()}")
    return text


def _is_pair(raw: bytes) -> bool:
    """A letter of two bytes."""
    return len(raw) == 2 and (0x81 <= raw[0] <= 0x9F or 0xE0 <= raw[0] <= 0xFC) and 0x40 <= raw[1] <= 0xFC and raw[1] != 0x7F


class Rom:
    def __init__(self, data: bytes) -> None:
        self.data = data
        name, address, layout, count, _meaning = next(table for table in TABLES if table[0] == "letters")
        size = _rom_tables.parse_layout(layout)[0][2] * count * 2
        self.letters = {self.read(at + 1, 1) + self.read(at, 1) for at in range(address, address + size, 2)}

    def read(self, address: int, length: int) -> bytes:
        return self.data[address - BASE:address - BASE + length]

    def number(self, address: int, size: int = 4, signed: bool = False) -> int:
        return int.from_bytes(self.read(address, size), "little", signed=signed)

    def text(self, address: int) -> bytes | None:
        """The text that starts here: after a NUL or on a word, and closed by a NUL."""
        off = address - BASE
        if address & 3 and self.data[off - 1] != 0:
            return None
        end = self.data.find(0, off, off + 0x400)
        raw = self.data[off:end] if end > off else b""
        return raw if raw and self.is_text(raw) else None

    def surely_text(self, address: int, raw: bytes) -> bool:
        """Among numbers, one or two signs or signs in their order are numbers too. Zeros fill a text up to its word."""
        end = address + len(raw)
        return (len(raw) > 3 or _is_pair(raw)) and any(b - a != 1 for a, b in zip(raw, raw[1:])) \
            and not any(self.read(end, 4 - end % 4))

    def is_text(self, raw: bytes) -> bool:
        """Letters of the font, letters of the player's own (0xF0..), printable signs, line ends and the colour sign."""
        at = 0
        while at < len(raw):
            byte, pair = raw[at], raw[at:at + 2]
            if _is_pair(pair):
                if pair not in self.letters and not 0xF0 <= byte <= 0xF9:
                    return False
                at += 2
            elif byte in (0x0A, 0x0C, 0x1B) or 0x20 <= byte <= 0x7E or 0xA1 <= byte <= 0xDF:
                at += 1
            else:
                return False
        return True


# ---- what the code names ------------------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def _source_trees(runtime: Path) -> tuple[tuple[str, ast.Module], ...]:
    """The sources of the game without the audits, parsed."""
    return tuple((path.name, ast.parse(path.read_text(encoding="utf-8")))
                 for path in sorted(runtime.glob("*.py")) if not path.stem.endswith("_audit"))


def named_addresses(runtime: Path = RUNTIME_DIR) -> dict[int, list[str]]:
    """Every number between the texts and the end of the ROM in the sources of the game, with its places."""
    found: dict[int, list[str]] = defaultdict(list)
    for source, tree in _source_trees(runtime):
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and type(node.value) is int and TEXT_SECTION[0] <= node.value < 0x08800000:
                found[node.value].append(f"{source}:{node.lineno}")
    return dict(found)


def _addends(node: ast.AST) -> list[ast.AST]:
    return _addends(node.left) + _addends(node.right) if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) else [node]


def _step(node: ast.AST) -> int:
    """How far apart the entries stand that an index picks."""
    if isinstance(node, ast.IfExp):
        ends = [part.value for part in (node.body, node.orelse) if isinstance(part, ast.Constant) and type(part.value) is int]
        return max(ends, default=1)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        return next((side.value for side in (node.left, node.right) if isinstance(side, ast.Constant) and type(side.value) is int), 1)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.LShift) and isinstance(node.right, ast.Constant):
        return 1 << int(node.right.value)
    return 1


def indexed_addresses(runtime: Path = RUNTIME_DIR) -> dict[int, list[str]]:
    """The second entry of every table whose address stands in a sum with something that varies."""
    found: dict[int, list[str]] = defaultdict(list)
    for source, tree in _source_trees(runtime):
        names = {node.targets[0].id: node.value.value for node in tree.body
                 if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                 and isinstance(node.value, ast.Constant) and type(node.value.value) is int}
        inner: set[int] = set()
        for node in ast.walk(tree):
            if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add)) or id(node) in inner:
                continue
            inner.update(id(part) for part in ast.walk(node) if part is not node)
            fixed, steps = 0, []
            for part in _addends(node):
                value = part.value if isinstance(part, ast.Constant) else names.get(part.id) if isinstance(part, ast.Name) else None
                if type(value) is int:
                    fixed += value
                else:
                    steps.append(_step(part))
            if steps and TEXT_SECTION[0] <= fixed < 0x08800000:
                found[fixed + min(steps)].append(f"{source}:{node.lineno} by index from 0x{fixed:08X}")
    return dict(found)


# ---- the parts ----------------------------------------------------------------------------------------------------
def table_rows(rom: Rom) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    index, rows = [], []
    for name, address, layout, count, meaning in TABLES:
        fields = _rom_tables.parse_layout(layout)
        starts = []
        if count[0] == "FF" if isinstance(count, tuple) else False:
            at = address
            while at < count[1]:
                starts.append((at, rom.data.index(0xFF, at - BASE) - (at - BASE) + 1))
                at += starts[-1][1]
        elif isinstance(count, tuple):
            songs = sorted({rom.number(address + 8 * song) for song in range(count[1])})
            starts = [(at, 8 + 4 * rom.number(at, 1)) for at in songs]
        else:
            size = sum(width * number for _kind, width, number in fields)
            starts = [(address + size * row, size) for row in range(count)]
        index.append({"name": name, "address": f"0x{address:08X}", "layout": layout, "rows": len(starts), "meaning": meaning})
        for row, (at, length) in enumerate(starts):
            raw = rom.read(at, length)
            values = _row_values(fields, raw)
            if _rom_tables.row_bytes(fields, values) != raw:
                raise ValueError(f"{name} row {row} does not return from its notation")
            rows.append({"name": name, "row": row, "address": f"0x{at:08X}", "values": values})
    return index, rows


def _row_values(fields: Sequence[tuple[str, int, int]], raw: bytes) -> str:
    words, at = [], 0
    for kind, width, count in fields:
        if kind == "text":
            words.append(text_notation(raw[at:at + width].rstrip(b"\0"), plain=False))
            at += width
            continue
        count = count or (len(raw) - at) // width
        if kind == "sjis":
            part = raw[at:at + 2 * count]
            swapped = b"".join(part[i + 1:i + 2] + part[i:i + 1] for i in range(0, len(part), 2))
            words.append(text_notation(swapped, plain=False))
        else:
            for index in range(count):
                value = int.from_bytes(raw[at + index * width:at + (index + 1) * width], "little", signed=kind == "s")
                words.append(f"0x{value:0{width * 2}X}" if kind == "x" else str(value))
        at += count * width
    return " ".join(words)


def record_files(rom: Rom) -> Iterable[tuple[str, str, int, int, int, str, tuple[str, ...]]]:
    """File, column of the number, first number, first address, number of records, fields, columns of our own."""
    for scenario, (_records, _years, count) in enumerate(APPEARANCES):
        if rom.number(0x0821C34C + 0xA4 * scenario + 8, 2) != count:
            raise ValueError(f"scenario {scenario} has another number of officers who appear later")
    yield _rom_tables.SCENARIOS_PATH, "scenario_id", 0, rom.number(0x081F7F48), _rom_tables.SCENARIO_COUNT, HEADER_FIELDS, ()
    yield _rom_tables.PROFILES_PATH, "profile_id", 0, 0x082095C0, 462, PROFILE_FIELDS, NAMES
    yield _rom_tables.STATIC_CITIES_PATH, "city_id", 0, 0x0821C724, 43, STATIC_CITY_FIELDS, NAMES
    for scenario in range(_rom_tables.SCENARIO_COUNT):
        officers = rom.number(rom.number(0x081F7F48 + 4 * scenario) + 6, 2)
        yield _rom_tables.CITIES_PATHS[scenario], "city_id", 0, rom.number(0x080F9CC0 + 4 * scenario), 43, CITY_FIELDS, ()
        yield _rom_tables.FORCES_PATHS[scenario], "force_id", 0, rom.number(0x081E5E2C + 4 * scenario), 25, FORCE_FIELDS, ()
        yield _rom_tables.OFFICERS_PATHS[scenario], "officer_id", 1, rom.number(0x081E1914 + 4 * scenario), officers, OFFICER_FIELDS, ()


def records(rom: Rom) -> dict[str, tuple[tuple[str, ...], list[dict[str, Any]]]]:
    out = {}
    for relative, number, first, address, count, spec, own in record_files(rom):
        names = spec.split()
        layouts = [_rom_tables.parse_layout(name.partition(":")[2]) for name in names]
        widths = [sum(width * times for _kind, width, times in layout) for layout in layouts]
        ours = own_rows(relative, number) if own else {}
        lost = [str(first + index) for index in range(count) if own and str(first + index) not in ours]
        if lost:
            raise ValueError(f"{relative} lacks the rows {number} {', '.join(lost)}; their translations are our own and stand nowhere else")
        rows = []
        for index in range(count):
            at = address + index * sum(widths)
            row: dict[str, Any] = {number: first + index, "address": f"0x{at:08X}"}
            for name, layout, width in zip(names, layouts, widths):
                row[name] = _row_values(layout, rom.read(at, width))
                at += width
            for name in own:
                row[name] = ours[str(first + index)][name]
            rows.append(row)
        columns = (number, "address", *names, *own)
        whole = [(int(row["address"], 16), rom.read(int(row["address"], 16), sum(widths))) for row in rows]
        if _rom_tables.record_parts(list(columns), [[str(row[name]) for name in columns] for row in rows]) != whole:
            raise ValueError(f"{relative} does not return from its notation")
        out[relative] = columns, rows
    return out


def own_rows(relative: str, number: str) -> dict[str, dict[str, str]]:
    """The rows of the repository's file, whose translations are our own, by their number."""
    with (OWN_DIR / relative).open("r", encoding="utf-8-sig", newline="") as fp:
        return {row[number]: row for row in csv.DictReader(fp)}


def game_texts(rom: Rom) -> list[dict[str, Any]]:
    """The Japanese of ``game_text.csv`` at its address; ``\\n`` is a line end, ``\\x1B`` the colour sign."""
    decode = _profile.decode_gba_cp932_text
    rows = []
    for number, row in own_rows(GAME_TEXT_PATH, "string_id").items():
        address = int(row["address"], 16)
        raw = rom.data[address - BASE:rom.data.index(0, address - BASE)]
        text = decode(raw).replace("\\", "\\\\").replace("\n", "\\n").replace("\x1b", "\\x1B")
        rows.append({"string_id": number, "address": f"0x{address:08X}", "text_ja": text, **{name: row[name] for name in TEXTS}})
    return rows


def _in_table(ranges: Sequence[tuple[int, int]], address: int) -> bool:
    return any(low <= address < high for low, high in ranges)


def texts_and_pointers(rom: Rom, rows: Sequence[dict[str, Any]], named: Iterable[int]) -> tuple[dict[int, bytes], dict[int, int]]:
    """All texts of the text section, the texts between the tables that something points at, and the pointers."""
    layouts = {name: _rom_tables.parse_layout(layout) for name, _address, layout, _count, _meaning in TABLES}
    ranges = [(int(row["address"], 16), int(row["address"], 16) + len(_rom_tables.row_bytes(layouts[row["name"]], row["values"]))) for row in rows]
    drawn = [(low, high) for low, high, _what in NOT_DATA]
    texts: dict[int, bytes] = {}
    address, end = TEXT_SECTION
    while address < end:
        raw = None if _in_table(ranges, address) else rom.text(address)
        if raw is not None and rom.surely_text(address, raw):
            texts[address] = raw
            address += len(raw) + 4 & ~3
        else:
            address += 4
    for address in named:
        if _in_table(ranges, address) or _in_table(drawn, address) or not _in_table((TEXT_SECTION, *MIXED_SECTIONS), address):
            continue
        raw = b"" if address % 4 == 0 and rom.number(address) == 0 else rom.text(address)
        if raw is not None and (_in_table((TEXT_SECTION,), address) or not raw or len(raw) > 3 or _is_pair(raw)):
            texts[address] = raw
    pointers: dict[int, int] = {}
    for low, high in MIXED_SECTIONS:
        for address in range(low, high, 4):
            if _in_table(ranges, address) or _in_table(drawn, address):
                continue
            target = rom.number(address)
            if target & 3 or _in_table(ranges, target):
                continue
            raw = None
            if _in_table((TEXT_SECTION,), target):
                raw = b"" if rom.number(target) == 0 else rom.text(target)
            elif _in_table(MIXED_SECTIONS, target):
                raw = rom.text(target)
                raw = raw if raw is not None and (len(raw) > 3 or _is_pair(raw)) else None
            if raw is not None:
                pointers[address] = target
                texts[target] = raw
    return texts, pointers


def messages(rom: Rom) -> list[dict[str, Any]]:
    decompress = lz_decoder(rom)
    rows = []
    for bank, pointer in enumerate(MESSAGE_BANK_POINTERS):
        source = rom.number(pointer)
        if bank == 0:
            data = rom.data[source - BASE:rom.number(MESSAGE_BANK_POINTERS[1]) - BASE]  # not packed, the next bank follows
            if data[-3:] != b"\x05\x05\x05":
                raise ValueError("message bank 0 does not end with the end of a message")
        else:
            data = decompress(source)
        count = int.from_bytes(data[:2], "little") // 2
        offsets = [int.from_bytes(data[2 * index:2 * index + 2], "little") for index in range(count)]
        stops = sorted({*offsets, len(data)})
        if stops[0] != 2 * count:
            raise ValueError(f"message bank {bank} has bytes between its offsets and its first text")
        for index, offset in enumerate(offsets):
            text = data[offset:stops[stops.index(offset) + 1]]
            rows.append({"message_id": bank * 1000 + index, "offset": f"0x{offset:04X}", "text": text_notation(text)})
    return rows


def field_tiles(rom: Rom) -> list[dict[str, Any]]:
    decompress = lz_decoder(rom)
    rows = []
    for map_class in range(FIELD_TILE_CLASSES):
        data = decompress(RESOURCES_084A2442 + rom.number(RESOURCE_OFFSETS_0827E1D8 + 4 * (FIELD_TILE_RESOURCE + map_class)))
        if len(data) != FIELD_TILE_BYTES:
            raise ValueError(f"field {map_class} has {len(data)} bytes")
        step = FIELD_TILE_COLUMNS * 2
        for number, at in enumerate(range(0, len(data), step)):
            words: list[list[Any]] = []
            for column in range(FIELD_TILE_COLUMNS):
                tile = int.from_bytes(data[at + 2 * column:at + 2 * column + 2], "little")
                if words and words[-1][0] == tile:
                    words[-1][1] += 1
                else:
                    words.append([tile, 1])
            rows.append({"map_class": map_class, "layer": number // 22, "row": number % 22,
                         "tiles": " ".join(f"{tile:X}" + (f"*{times}" if times > 1 else "") for tile, times in words)})
    return rows


def brushwood_rows(rom: Rom) -> list[dict[str, Any]]:
    """The rounds of ``0x08048B24`` through the halfwords at and behind ``0x081E3780``.

    It asks only for the cells in front of the attackers, terrain 7 of the raw layer, and takes each
    with chance 10. That no cell is taken in all rounds of the file has a chance below 1e-20 on every map.
    """
    front = sorted({cell for row in terrain_rows(rom) if row["mode_flag"] == 1
                    for cell, code in enumerate(bytes.fromhex(row["raw_hex"])) if code == 7})
    rows = []
    for turn in range(BRUSHWOOD_ROUNDS):
        address = _rom_tables.DEPLOYMENT_081E3780 + 440 * turn
        rows.append({"round": turn, "address": f"0x{address:08X}",
                     "cells": " ".join(str(cell) for cell in front if rom.number(address + 2 * cell, 2) == 0)})
    return rows


def terrain_rows(rom: Rom) -> list[dict[str, Any]]:
    """The three layers that ``0x08047140`` unpacks for each map a battle can have.

    Its class ``0x0200F3F8`` has two writers besides the reset to 0xFF at ``0x0803F2A4``: ``0x0804A974`` begins the siege of a
    city with the city's own number and mode 0, and ``0x0809326A`` stores what ``0x0803FB38`` finds: the city again, or in the
    open field (mode 1) the class of the road between two neighbours at ``0x081E39E0`` + 6 * city + slot.
    """
    import gba_battle_rom as battle

    cities = range(43)
    roads = {rom.number(ROADS_081E39E0 + 6 * city + slot, 1) for city in cities for slot in range(6)
             if rom.number(STATIC_CITIES_0821C724 + 0x20 * city + 0x0C + slot, 1) != 0xFF}
    rows = []
    for mode_flag, classes in enumerate((cities, sorted(roads))):
        for map_class in classes:
            layers = battle.load_gba_battle_terrain_layers(map_class=map_class, mode_flag=mode_flag, rom=rom.data)
            rows.append({"map_class": map_class, "mode_flag": mode_flag, "raw_hex": layers.raw_layer.hex().upper(),
                         "low_hex": layers.low_layer.hex().upper(), "high_hex": layers.high_layer.hex().upper()})
    return rows


def lz_decoder(rom: Rom) -> Any:
    import gba_battle_rom

    def decompress(address: int) -> bytes:
        return bytes(gba_battle_rom._decompress_gba_lz_by_offset(0, rom.data, blob_addr=address, label=f"0x{address:08X}"))

    return decompress


# ---- files --------------------------------------------------------------------------------------------------------
KINDS = {
    _rom_tables.STRINGS_PATH: "csv_rom_strings",
    _rom_tables.TEXT_POINTERS_PATH: "csv_rom_text_pointers",
    _rom_tables.TABLES_PATH: "csv_rom_table_index",
    _rom_tables.TABLE_ROWS_PATH: "csv_rom_table_rows",
    _rom_tables.MESSAGES_PATH: "csv_rom_messages",
    _rom_tables.FIELD_TILES_PATH: "csv_rom_field_tiles",
    _rom_tables.BRUSHWOOD_PATH: "csv_rom_brushwood",
    _rom_tables.TERRAIN_PATH: "csv_game_battle_terrain_layers",
    _rom_tables.SCENARIOS_PATH: "csv_scenario_index",
    _rom_tables.PROFILES_PATH: "csv_profiles",
    _rom_tables.STATIC_CITIES_PATH: "csv_static_cities",
    **dict.fromkeys(_rom_tables.CITIES_PATHS, "csv_game_cities"),
    **dict.fromkeys(_rom_tables.FORCES_PATHS, "csv_game_forces"),
    **dict.fromkeys(_rom_tables.OFFICERS_PATHS, "csv_game_officers"),
    GAME_TEXT_PATH: "csv_reference_text",
    UI_TEXT_PATH: "csv_ui_text",
    **dict.fromkeys(EVENT_PATHS, "csv_event_table"),
    **dict.fromkeys(_expansion_data.PATHS, "csv_expansion"),
    README_PATH: "csv_game_data_readme",
}


def build(rom: Rom, runtime: Path = RUNTIME_DIR) -> dict[str, tuple[tuple[str, ...], list[dict[str, Any]]]]:
    index, rows = table_rows(rom)
    texts, pointers = texts_and_pointers(rom, rows, named_addresses(runtime))
    return {
        _rom_tables.STRINGS_PATH: (("address", "text"), [
            {"address": f"0x{address:08X}", "text": text_notation(raw)} for address, raw in sorted(texts.items())]),
        _rom_tables.TEXT_POINTERS_PATH: (("address", "text_address"), [
            {"address": f"0x{address:08X}", "text_address": f"0x{target:08X}"} for address, target in sorted(pointers.items())]),
        _rom_tables.TABLES_PATH: (("name", "address", "layout", "rows", "meaning"), index),
        _rom_tables.TABLE_ROWS_PATH: (("name", "row", "address", "values"), rows),
        _rom_tables.MESSAGES_PATH: (("message_id", "offset", "text"), messages(rom)),
        _rom_tables.FIELD_TILES_PATH: (("map_class", "layer", "row", "tiles"), field_tiles(rom)),
        _rom_tables.BRUSHWOOD_PATH: (("round", "address", "cells"), brushwood_rows(rom)),
        _rom_tables.TERRAIN_PATH: (("map_class", "mode_flag", "raw_hex", "low_hex", "high_hex"), terrain_rows(rom)),
        **records(rom),
        GAME_TEXT_PATH: (("string_id", "address", "text_ja", *TEXTS), game_texts(rom)),
    }


def write_game_data(rom: Rom, output_dir: Path, runtime: Path = RUNTIME_DIR) -> None:
    files = {relative: _csv_bytes(relative, names, rows) for relative, (names, rows) in build(rom, runtime).items()}
    files.update({relative: (OWN_DIR / relative).read_bytes() for relative in (UI_TEXT_PATH, *EVENT_PATHS, *_expansion_data.PATHS, README_PATH)})
    files["manifest.json"] = manifest_bytes(files)
    for relative, data in files.items():
        path = output_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _csv_bytes(relative: str, names: Sequence[str], rows: Sequence[dict[str, Any]]) -> bytes:
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=names, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode("utf-8" if relative == _rom_tables.TERRAIN_PATH else "utf-8-sig")


def manifest_bytes(files: dict[str, bytes]) -> bytes:
    entries = [{"kind": KINDS[relative], "path": relative, "sha256": sha256(files[relative]).hexdigest(), "size": len(files[relative])}
               for relative in sorted(KINDS)]
    manifest = {"asset_format": _assets.GBA_CSV_GAME_DATA_FORMAT_ID, "binary_runtime_tables_included": False, "entries": entries,
                "entry_count": len(entries), "media_exports_included": False, "rom_file_included": False}
    compact = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest["manifest_sha256"] = sha256(compact).hexdigest()
    return (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


# ---- the Japanese of ui_text.csv ----------------------------------------------------------------------------------
_SLOT = re.compile(r"%(?:\d+\$)?-?\d*l?[sdu]|\\n|\n")


def _letters(text: str) -> str:
    """A text without blanks, colours and slots, all kana as hiragana: the messages write both kinds with the narrow kana."""
    text = _SLOT.sub("", re.sub(r"(?:\x1b|\\x1B)(?:C\d)?", "", text)).replace("%%", "%").replace("^", "・")
    text = unicodedata.normalize("NFKC", text)
    return "".join(chr(ord(sign) - 0x60) if "\u30a1" <= sign <= "\u30f6" else sign for sign in text if not sign.isspace())


class _Sayings:
    """Every text a message can give: ``0x080771F0`` with each condition both ways, each choice and each word it calls."""

    ARGUMENTS = {0x1B: 2, 0x1C: 4, 0x16: 4, 0x17: 4, 0x18: 4, 0x19: 4, 0x1D: 4, 0x1E: 4}  # bytes behind a kind, 0x080768C8

    def __init__(self, tables: Any) -> None:
        self.tables, self.known = tables, {}

    def texts(self, message: int) -> frozenset[bytes]:
        if message not in self.known:
            self.known[message] = frozenset()  # a message that calls itself adds nothing
            self.known[message] = frozenset(self._walk(message))
        return self.known[message]

    @staticmethod
    def _number(raw: bytes, at: int) -> int:
        for _digit in range(4):
            if not 0x30 <= raw[at] <= 0x39:
                break
            at += 1
        return at

    def _primary(self, raw: bytes, at: int) -> int:
        """The place behind one value of ``0x080768C8``."""
        first, at = raw[at], at + 1
        if first != 2:
            return self._number(raw, at) if 0x30 <= first <= 0x39 else at
        kind, at = raw[at], at + 1
        if kind <= 0x0A:
            return at + (2 if raw[at] == 0x30 else 1)
        if kind in (0x14, 0x15):
            return self._number(raw, at + 1) if 0x30 <= raw[at] <= 0x39 else at + 1
        return at + (1 if kind <= 0x0D else self.ARGUMENTS.get(kind, 0))

    def _value(self, raw: bytes, at: int) -> int:
        at = self._primary(raw, at)
        while raw[at] == 3:
            at = self._primary(raw, at + 2)
        return at

    def _condition(self, raw: bytes, at: int) -> int:
        while True:
            at = self._value(raw, at)
            if raw[at] == 4:
                at = self._value(raw, at + 2)
            if raw[at] != 6:
                return at
            at += 2

    def _walk(self, message: int) -> set[bytes]:
        raw = self.tables.message_bank(message // 1000)
        offsets = [int.from_bytes(raw[at:at + 2], "little") for at in range(0, int.from_bytes(raw[:2], "little"), 2)]
        if message % 1000 >= len(offsets):
            return set()
        start = offsets[message % 1000]
        end = min((at for at in offsets if at > start), default=len(raw))

        def behind(at: int) -> int:  # 0x08076EB8
            found = re.compile(b"[^\0]\5\5", re.DOTALL).search(raw, at)
            return found.end() if found else end

        out, todo, seen = set(), [(start, b"")], set()
        while todo:
            at, text = todo.pop()
            if (at, text) in seen or at >= end:
                continue
            seen.add((at, text))
            byte, at = raw[at], at + 1
            if 0xA6 <= byte <= 0xDF:  # 0x08076358
                low = self.tables.read(0x081F764C + byte - 0xA6, 1)[0]
                if raw[at] in (0xDE, 0xDF):
                    low, at = (0x94 if low == 0x45 else low + 1) if raw[at] == 0xDE else low + 2, at + 1
                todo.append((at, text + bytes((0x82, (low + (0x5E if low >= 0x80 else 0x5F)) & 0xFF))))
            elif byte > 0x1F:
                size = 2 if 0x80 <= byte <= 0x9F or 0xE0 <= byte <= 0xFC else 1
                todo.append((at + size - 1, text + raw[at - 1:at + size - 1]))
            elif byte == 1:
                letter, at = raw[at:at + 1], at + 1
                if letter == b"I":
                    at = self._condition(raw, at)
                    todo += [(at, text), (behind(at), text)]
                elif letter == b"S":
                    at = self._value(raw, at)
                    while at < end:
                        todo.append((at, text))
                        at = behind(at)
                elif letter == b"J":
                    out.update(text + word for word in self.texts(int.from_bytes(raw[at:at + 2], "little")))
                elif letter == b"C":  # a row may also leave the word open
                    todo += [(at + 2, text + word) for word in {b"%s", *self.texts(int.from_bytes(raw[at:at + 2], "little"))}]
                else:
                    todo.append((at, text))
            elif byte == 2:
                todo.append((self._value(raw, at - 1), text + b"%s"))
            elif raw[at - 1:at + 2] == b"\5\5\5":
                out.add(text)
            else:
                todo.append((at + (0 if byte != 0x1B else 2 if raw[at:at + 1] in (b"C", b"W") else 1), text))
        return out


def _own_words(runtime: Path) -> set[str]:
    """The texts in the sources of the runtime, whole and between their slots."""
    out = set()
    for _source, tree in _source_trees(runtime):
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):
                text = "".join(part.value if isinstance(part, ast.Constant) else "%s" for part in node.values)
            else:
                text = node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""
            if _SLOT.search(text) or any(sign > "\u2fff" for sign in text):
                out.update(map(_letters, (text, *_SLOT.split(text))))
    return out


def native_origins(output_dir: Path, runtime: Path = RUNTIME_DIR) -> dict[str, list[str]]:
    """The rows ``native.*``, by which the runtime finds the translation of a Japanese text, by where that text comes from.

    The rows ``native.expansion.*`` belong to the expansion, of which the ROM knows nothing.
    """
    decode = _profile.decode_gba_cp932_text
    data = _rom_tables.RomTables(output_dir)
    sayings, whole, pieces = _Sayings(data), set(), _own_words(runtime)

    def rows_of(relative: str) -> list[dict[str, str]]:
        with (output_dir / relative).open("r", encoding="utf-8-sig", newline="") as fp:
            return list(csv.DictReader(fp))

    for row in rows_of(_rom_tables.MESSAGES_PATH):
        for text in map(decode, sayings.texts(int(row["message_id"]))):
            whole.add(_letters(text))
            pieces.update(map(_letters, text.split("%s")))
    for row in rows_of(_rom_tables.STRINGS_PATH):
        text = decode(_rom_tables.text_bytes(row["text"]))
        whole.add(_letters(text))
        pieces.update(map(_letters, _SLOT.split(text)))
    layouts = {row["name"]: _rom_tables.parse_layout(row["layout"]) for row in rows_of(_rom_tables.TABLES_PATH)}
    for row in rows_of(_rom_tables.TABLE_ROWS_PATH):
        raw, at = _rom_tables.row_bytes(layouts[row["name"]], row["values"]), 0
        for kind, width, number in layouts[row["name"]]:
            for _index in range(number or (len(raw) - at) // width):
                if kind == "text":
                    whole.add(_letters(decode(raw[at:at + width])))
                at += width
    for relative in (_rom_tables.PROFILES_PATH, _rom_tables.STATIC_CITIES_PATH):
        for (_address, raw) in _rom_tables.record_parts(*_rom_tables.table(output_dir, relative)):
            whole.add(_letters(decode(raw[:9])))
    pieces |= whole
    pieces.discard("")
    texts = "\n".join(sorted(whole))
    out: dict[str, list[str]] = {"in a text of the ROM": [], "put together from texts of the ROM and our own words": [], "not found in the ROM": []}
    for row in rows_of(UI_TEXT_PATH):
        if not row["key"].startswith("native.") or row["key"].startswith("native.expansion."):
            continue
        parts = [_letters(part) for part in _SLOT.split(row["ja"])]
        if any(parts) and re.search("[^\n]*?".join(map(re.escape, parts)), texts):
            kind = "in a text of the ROM"
        elif all(_is_chain(part, pieces) for part in parts):
            kind = "put together from texts of the ROM and our own words"
        else:
            kind = "not found in the ROM"
        out[kind].append(row["key"])
    return out


def _is_chain(text: str, pieces: set[str]) -> bool:
    ends = {0}
    for at in range(len(text)):
        if at in ends:
            ends.update(stop for stop in range(at + 1, len(text) + 1) if text[at:stop] in pieces)
    return len(text) in ends


# ---- the proof ----------------------------------------------------------------------------------------------------
def differing_files(rom: Rom, output_dir: Path, runtime: Path = RUNTIME_DIR) -> list[str]:
    """Every file that is not what the ROM gives, with its first row and column that differ, and a manifest that is not theirs."""
    wrong = []
    for relative, (names, rows) in build(rom, runtime).items():
        with (output_dir / relative).open("r", encoding="utf-8-sig", newline="") as fp:
            reader = csv.reader(fp)
            have = [next(reader), *reader]
        want = [list(names), *([str(row[name]) for name in names] for row in rows)]
        if have == want:
            if (output_dir / relative).read_bytes() != _csv_bytes(relative, names, rows):
                wrong.append(f"{relative} holds the right values, but its line ends, quotes or first bytes are not those of the export")
            continue
        at = next((index for index, (left, right) in enumerate(zip(have, want)) if left != right), min(len(have), len(want)))
        if at == len(have) or at == len(want) or len(have[at]) != len(want[at]):
            wrong.append(f"{relative} line {at + 1}: {len(have)} lines and {len(want)} from the ROM")
            continue
        column = next(index for index, (left, right) in enumerate(zip(have[at], want[at])) if left != right)
        left, right = have[at][column], want[at][column]
        start = next((index for index, (one, other) in enumerate(zip(left, right)) if one != other), min(len(left), len(right)))
        shown = max(0, start - 20)
        wrong.append(f"{relative} row {at} column {names[column]} character {start}: "
                     f"{left[shown:start + 40]!r}, the ROM has {right[shown:start + 40]!r}")
    files = {relative: (output_dir / relative).read_bytes() for relative in KINDS}
    if (output_dir / "manifest.json").read_bytes() != manifest_bytes(files):
        wrong.append("manifest.json does not fit the files")
    return wrong


def compare_with_rom(rom: Rom, output_dir: Path) -> dict[str, int]:
    """Reads the files as the game does and compares every byte with the ROM."""
    check_function_lists(rom)
    data = _rom_tables.RomTables(output_dir)
    counted = {"addresses": 0, "messages": 0, "field tiles": 0, "battle terrain": 0}
    for start, part in zip(data.starts, data.parts):
        if rom.read(start, len(part)) != part:
            wrong = next(index for index, byte in enumerate(part) if rom.data[start - BASE + index] != byte)
            raise AssertionError(f"game_data differs from the ROM at 0x{start + wrong:08X}")
        counted["addresses"] += len(part)
    decompress = lz_decoder(rom)
    for bank, pointer in enumerate(MESSAGE_BANK_POINTERS):
        source, got = rom.number(pointer), data.message_bank(bank)
        if got != (rom.data[source - BASE:rom.number(MESSAGE_BANK_POINTERS[1]) - BASE] if bank == 0 else decompress(source)):
            raise AssertionError(f"message bank {bank} differs from the ROM")
        counted["messages"] += len(got)
    for map_class in range(FIELD_TILE_CLASSES):
        offset = rom.number(RESOURCE_OFFSETS_0827E1D8 + 4 * (FIELD_TILE_RESOURCE + map_class))
        if data.field_tiles(map_class) != decompress(RESOURCES_084A2442 + offset):
            raise AssertionError(f"field {map_class} differs from the ROM")
        counted["field tiles"] += FIELD_TILE_BYTES
    for row in brushwood_rows(rom):
        if " ".join(map(str, data.brushwood_cells(row["round"]))) != row["cells"]:
            raise AssertionError(f"round {row['round']} of 0x08048B24 differs from the ROM")
    for row in terrain_rows(rom):
        have = data.battle_terrain(row["map_class"], row["mode_flag"])
        if any(have[name] != str(value) for name, value in row.items()):
            raise AssertionError(f"battle terrain {row['map_class']} {row['mode_flag']} differs from the ROM")
        counted["battle terrain"] += sum(len(row[name]) // 2 for name in ("raw_hex", "low_hex", "high_hex"))
    return counted


def check_function_lists(rom: Rom) -> None:
    """A list of functions holds pointers into the code, or none, so no text and no number hides in one."""
    for low, high, what in NOT_DATA:
        if what.startswith("functions"):
            for address in range(low, high, 4):
                target = rom.number(address)
                if target and not (BASE <= target < CODE_END and target & 1):
                    raise AssertionError(f"0x{address:08X} is no function, but NOT_DATA calls it one")


def not_covered(output_dir: Path, runtime: Path = RUNTIME_DIR) -> dict[int, list[str]]:
    """The addresses the sources name that neither a table nor ``NOT_DATA`` holds."""
    data = _rom_tables.RomTables(output_dir)
    asked = {**indexed_addresses(runtime), **named_addresses(runtime)}
    return {address: places for address, places in sorted(asked.items())
            if not data.covers(address) and not any(low <= address < high for low, high, _what in NOT_DATA)}


def describe_missing(rom: Rom | None, missing: dict[int, list[str]]) -> list[str]:
    lines = []
    for address, places in missing.items():
        stands = "" if rom is None else rom.read(address, 16).hex(" ")
        lines.append(f"0x{address:08X}  {', '.join(places[:4])}  {stands}")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the CSV game data from the ROM")
    parser.add_argument("--rom", type=Path, help="the ROM; without it the places of gba_rom_integrity are searched")
    parser.add_argument("--runtime", type=Path, default=RUNTIME_DIR, help="sources whose addresses are collected")
    parser.add_argument("--output", type=Path, default=RUNTIME_DIR / "game_data")
    parser.add_argument("--check", action="store_true", help="compare the files with the ROM, write nothing")
    args = parser.parse_args(argv)
    raw = load_gba_rom_bytes(args.rom)
    if raw is None:
        what = "the files of game_data beside the ROM" if args.check else "game_data, nothing was written"
        return gba_local_files.finish("gba_export_rom_tables", "", (gba_local_files.left_out(what, gba_local_files.rom_missing(args.rom)),), ())
    rom = Rom(raw)
    if args.check:
        wrong = differing_files(rom, args.output, args.runtime)
        if wrong:
            return gba_local_files.finish("gba_export_rom_tables", "the files of game_data beside the ROM", (), [f"differs: {line}" for line in wrong])
    else:
        write_game_data(rom, args.output, args.runtime)
    counted = compare_with_rom(rom, args.output)
    print("equal to the ROM: " + ", ".join(f"{number} bytes of {name}" for name, number in counted.items()))
    origins = native_origins(args.output, args.runtime)
    print("Japanese of ui_text.csv: " + ", ".join(f"{len(keys)} rows {origin}" for origin, keys in origins.items()))
    unknown = origins["not found in the ROM"]
    if unknown:
        print("no text of the ROM reads like these rows, with its places open or put together:", *unknown)
    missing = not_covered(args.output, args.runtime)
    return gba_local_files.finish(
        "gba_export_rom_tables", f"{sum(counted.values())} bytes of game_data against the ROM, every address that the runtime names", (),
        [*(f"no table covers: {line}" for line in describe_missing(rom, missing)),
         *(f"no text of the ROM reads like the row {row} of ui_text.csv, with its places open or put together" for row in unknown)])


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_export_rom_tables", main))
