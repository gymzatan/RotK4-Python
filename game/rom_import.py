"""Makes ``game_data`` out of the player's own GBA file: every number and every Japanese text that the game reads by its address.

``run_game.py`` calls ``read_rom`` and ``make_game_data`` before the game starts, when a GBA file is named; the game itself never opens one.
What the repository brings is not made here: ``texts`` (our translations and our own words) and ``expansion`` (the DOS version).
``gba_export_rom_tables.py`` of the developers compares the files with the ROM and finds the addresses that no table here covers.
"""

from __future__ import annotations

import csv
import io
import json
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Sequence

from . import assets as _assets
from . import rom_tables as _rom_tables

GAME_CODE, GAME_CODE_AT = b"ASXJ", 0xAC  # the Japanese cartridge; the header of every GBA file has its code there
ROM_SHA256 = "6cbbb79a51d6b886c353da0a6562be9b5bacb05d4d212c1f3325a0dc35959af7"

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
# End of each kind of distance code, how far it is shifted, what is taken off.
PACKED_DISTANCES = (
    (0x0800, 9, 0), (0x0C00, 8, 0x4), (0x1800, 7, 0x10), (0x3000, 6, 0x40), (0x4000, 5, 0x100), (0x5000, 4, 0x300), (0x6000, 3, 0x800),
    (0x7000, 2, 0x1400), (0x8000, 1, 0x3000),
)
TERRAIN_CELLS, TERRAIN_RESOURCES = 220, ((0x2D, 0x85), (0x00, 0x58))  # the two maps of a city (mode 0) and of a field
FIELD_TILE_RESOURCE, FIELD_TILE_CLASSES, FIELD_TILE_BYTES, FIELD_TILE_COLUMNS = 0xB0, 88, 0x0DC0, 40

# What the rules name and never read: screen, loudspeaker and lists of functions.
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

# The texts that the rules or ``texts/game_text.csv`` name and that look like numbers or stand between the tables.
NAMED_TEXTS: tuple[int, ...] = (
    0x080DCE6C, 0x080DCEDC, 0x080DE02C, 0x080DF474, 0x080E0208, 0x080E020C, 0x080E190C, 0x080E3454, 0x080E59F0, 0x080E83A8, 0x080EACE0, 0x080EBA4C,
    0x080ECA30, 0x080EECEC, 0x080EECFC, 0x080F0278, 0x080F0D80, 0x080F3B58, 0x080F3B5C, 0x080F5010, 0x080F573C, 0x080F5740, 0x080F5F94, 0x080F66E4,
    0x080F66E8, 0x080F80C0, 0x080F80C4, 0x080FAF1C, 0x080FAF20, 0x080FCBF0, 0x080FCBF4, 0x080FCC9C, 0x080FDDA0, 0x080FDE5C, 0x080FE028, 0x080FE050,
    0x080FEBA4, 0x080FEBA8, 0x080FEC78, 0x080FF28C, 0x080FF360, 0x080FF364, 0x080FF390, 0x080FF51C, 0x080FF528, 0x081E1718, 0x081E1A64, 0x081E1A78,
    0x081E1A88, 0x081E1A94, 0x081E1AA0, 0x081E1AAC, 0x081E1AB8, 0x081E1AC4, 0x081E1AD4, 0x081E1AE0, 0x081E1AEC, 0x081E1AF8, 0x081E1B04, 0x081E1B10,
    0x081E1B14, 0x081E1B2C, 0x081E3558, 0x081E3578, 0x081E359C, 0x081E35C4, 0x081E35E4, 0x081E3678, 0x081E368C, 0x081E3694, 0x081E36A4, 0x081E36DC,
    0x081E36F0, 0x081E3704, 0x081E3724, 0x081E46B4, 0x081E46DC, 0x081E46F8, 0x081E4730, 0x081E4754, 0x081E476C, 0x081E4798, 0x081E4868, 0x081E4880,
    0x081E48C8, 0x081E4934, 0x081E4958, 0x081E4968, 0x081E49C8, 0x081E49E4, 0x081E4A54, 0x081E4AAC, 0x081E4AD4, 0x081E4AE8, 0x081E4B1C, 0x081E4B68,
    0x081E4B78, 0x081E4B88, 0x081E5E5C, 0x081E5E74, 0x081E5E88, 0x081F67E8, 0x081F6804, 0x081F681C, 0x081F6838, 0x081F6858, 0x081F6890, 0x081F68A8,
    0x081F68C4, 0x081F68E0, 0x081F6904, 0x081F6924, 0x081F694C, 0x081F696C, 0x081F6984, 0x081F699C, 0x081F69BC, 0x081F69E0, 0x081F6A04, 0x081F6A30,
    0x081F6A50, 0x081F6A74, 0x081F6AAC, 0x081F6AE0, 0x081F6B14, 0x081F6BAC, 0x081F6BDC, 0x081F6C0C, 0x081F6C38, 0x081F6C68, 0x081F6CA0, 0x081F6CC8,
    0x081F6CEC, 0x081F71E0, 0x081F7574, 0x081F757C, 0x081F7588, 0x081F758C, 0x081F7590, 0x081F7598, 0x081F7C04, 0x081F82B4, 0x081F83A8, 0x081F84D0,
    0x081F84E0, 0x081F8604, 0x081F9224, 0x081F96B0,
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

    def resource(self, number: int) -> bytes:
        """A map of the battles, by its number in the list of offsets."""
        return self.unpacked(RESOURCES_084A2442 + self.number(RESOURCE_OFFSETS_0827E1D8 + 4 * number))

    def unpacked(self, address: int) -> bytes:
        """What ``0x080059F8`` unpacks: behind a byte of eight flags come signs, and pieces of what is already there by length and distance.

        The codes of the pieces stand in halfwords between the signs. ``0x0800538C`` always holds 16 bits of them and reads on
        when a code takes more than are left behind these, so the place of the next sign depends on it.
        """
        at, out = address - BASE + 2, bytearray()
        bits, count = self.number(address, 2), 16

        def used(number: int) -> int:
            """Drops bits; the 16 that come next."""
            nonlocal at, bits, count
            if count - 16 < number:
                bits, count, at = bits << 16 | int.from_bytes(self.data[at:at + 2], "little"), count + 16, at + 2
            count -= number
            bits &= (1 << count) - 1
            return bits >> count - 16

        code = bits
        while True:
            flags = self.data[at]
            at += 1
            for place in range(7, -1, -1):
                if flags >> place & 1:
                    out.append(self.data[at])
                    at += 1
                    continue
                zeros = 16 - code.bit_length()
                length, taken = (code >> 15 - 2 * zeros, 2 * zeros) if zeros < 7 else ((code >> 2) + 0x80, 13)
                if length == 0xFF:
                    return bytes(out)
                code = used(taken) & 0x7FFF
                shift, less = next((shift, less) for end, shift, less in PACKED_DISTANCES if code < end)
                start = len(out) - (code >> shift) + less - 1
                if start < 0:
                    raise ValueError(f"the packed data at 0x{address:08X} reaches back before its beginning")
                for index in range(length + 1):  # a piece may run into itself
                    out.append(out[start + index])
                code = used(16 - shift)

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


def record_files(rom: Rom) -> Iterable[tuple[str, str, int, int, int, str]]:
    """File, column of the number, first number, first address, number of records, fields."""
    for scenario, (_records, _years, count) in enumerate(APPEARANCES):
        if rom.number(0x0821C34C + 0xA4 * scenario + 8, 2) != count:
            raise ValueError(f"scenario {scenario} has another number of officers who appear later")
    yield _rom_tables.SCENARIOS_PATH, "scenario_id", 0, rom.number(0x081F7F48), _rom_tables.SCENARIO_COUNT, HEADER_FIELDS
    yield _rom_tables.PROFILES_PATH, "profile_id", 0, 0x082095C0, 462, PROFILE_FIELDS
    yield _rom_tables.STATIC_CITIES_PATH, "city_id", 0, 0x0821C724, 43, STATIC_CITY_FIELDS
    for scenario in range(_rom_tables.SCENARIO_COUNT):
        officers = rom.number(rom.number(0x081F7F48 + 4 * scenario) + 6, 2)
        yield _rom_tables.CITIES_PATHS[scenario], "city_id", 0, rom.number(0x080F9CC0 + 4 * scenario), 43, CITY_FIELDS
        yield _rom_tables.FORCES_PATHS[scenario], "force_id", 0, rom.number(0x081E5E2C + 4 * scenario), 25, FORCE_FIELDS
        yield _rom_tables.OFFICERS_PATHS[scenario], "officer_id", 1, rom.number(0x081E1914 + 4 * scenario), officers, OFFICER_FIELDS


def records(rom: Rom) -> dict[str, tuple[tuple[str, ...], list[dict[str, Any]]]]:
    out = {}
    for relative, number, first, address, count, spec in record_files(rom):
        names = spec.split()
        layouts = [_rom_tables.parse_layout(name.partition(":")[2]) for name in names]
        widths = [sum(width * times for _kind, width, times in layout) for layout in layouts]
        rows = []
        for index in range(count):
            at = address + index * sum(widths)
            row: dict[str, Any] = {number: first + index, "address": f"0x{at:08X}"}
            for name, layout, width in zip(names, layouts, widths):
                row[name] = _row_values(layout, rom.read(at, width))
                at += width
            rows.append(row)
        columns = (number, "address", *names)
        whole = [(int(row["address"], 16), rom.read(int(row["address"], 16), sum(widths))) for row in rows]
        if _rom_tables.record_parts(list(columns), [[str(row[name]) for name in columns] for row in rows]) != whole:
            raise ValueError(f"{relative} does not return from its notation")
        out[relative] = columns, rows
    return out


def _in_table(ranges: Sequence[tuple[int, int]], address: int) -> bool:
    return any(low <= address < high for low, high in ranges)


def texts_and_pointers(rom: Rom, rows: Sequence[dict[str, Any]], named: Iterable[int] = NAMED_TEXTS) -> tuple[dict[int, bytes], dict[int, int]]:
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
    rows = []
    for bank, pointer in enumerate(MESSAGE_BANK_POINTERS):
        source = rom.number(pointer)
        if bank == 0:
            data = rom.data[source - BASE:rom.number(MESSAGE_BANK_POINTERS[1]) - BASE]  # not packed, the next bank follows
            if data[-3:] != b"\x05\x05\x05":
                raise ValueError("message bank 0 does not end with the end of a message")
        else:
            data = rom.unpacked(source)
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
    rows = []
    for map_class in range(FIELD_TILE_CLASSES):
        data = rom.resource(FIELD_TILE_RESOURCE + map_class)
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
    ``0x08046F24`` takes the first resource as it is and halves each byte of the second; two maps are mended behind it,
    at ``0x080470A8`` a field and at ``0x08047118`` a city.
    """
    cities = range(43)
    roads = {rom.number(ROADS_081E39E0 + 6 * city + slot, 1) for city in cities for slot in range(6)
             if rom.number(STATIC_CITIES_0821C724 + 0x20 * city + 0x0C + slot, 1) != 0xFF}
    rows = []
    for mode_flag, classes in enumerate((cities, sorted(roads))):
        first_raw, first_packed = TERRAIN_RESOURCES[mode_flag]
        for map_class in classes:
            raw, packed = (bytearray(rom.resource(first + map_class)[:TERRAIN_CELLS]) for first in (first_raw, first_packed))
            low, high = bytearray(byte & 0x0F for byte in packed), bytearray(byte >> 4 for byte in packed)
            if (mode_flag, map_class) == (1, 0x1A):
                low[0xC2:0xC4], high[0xC2:0xC4] = b"\x03\x03", b"\x04\x04"
            if (mode_flag, map_class) == (0, 0x1A):
                raw[0x64] = 0xFF
            if len(raw) != TERRAIN_CELLS or len(packed) != TERRAIN_CELLS:
                raise ValueError(f"the terrain of map {map_class}, mode {mode_flag}, is too short")
            rows.append({"map_class": map_class, "mode_flag": mode_flag, "raw_hex": raw.hex().upper(), "low_hex": low.hex().upper(), "high_hex": high.hex().upper()})
    return rows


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
}


def build(rom: Rom) -> dict[str, tuple[tuple[str, ...], list[dict[str, Any]]]]:
    """The columns and the rows of every file."""
    index, rows = table_rows(rom)
    texts, pointers = texts_and_pointers(rom, rows)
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
    }


def csv_bytes(names: Sequence[str], rows: Sequence[dict[str, Any]]) -> bytes:
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=names, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode("utf-8-sig")


def made_by() -> str:
    """The hash of this module: files that another wording of it has made are made anew."""
    return sha256(Path(__file__).read_bytes().replace(b"\r", b"")).hexdigest()


def manifest_bytes(files: dict[str, bytes]) -> bytes:
    entries = [{"kind": KINDS[relative], "path": relative, "sha256": sha256(files[relative]).hexdigest(), "size": len(files[relative])}
               for relative in sorted(KINDS)]
    manifest = {"asset_format": _assets.GBA_CSV_GAME_DATA_FORMAT_ID, "entries": entries, "made_by": made_by()}
    return (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


class WrongFile(ValueError):
    """The file is not the GBA file that the game is made from; ``key`` is the text that says what it is instead."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


def read_rom(path: Path) -> Rom:
    data = path.read_bytes()
    if sha256(data).hexdigest() == ROM_SHA256:
        return Rom(data)
    if data[:2] == b"PK" or data[:4] == b"Rar!" or data[:2] == b"7z":
        raise WrongFile("import.archive")
    raise WrongFile("import.changed" if data[GAME_CODE_AT:GAME_CODE_AT + len(GAME_CODE)] == GAME_CODE else "import.other")


def make_game_data(rom: Rom, folder: Path) -> None:
    """Writes ``folder``.  The manifest comes last: a folder without it is not whole."""
    files = {relative: csv_bytes(names, rows) for relative, (names, rows) in build(rom).items()}
    manifest = folder / "manifest.json"
    manifest.unlink(missing_ok=True)
    for relative, content in files.items():
        place = folder / relative
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_bytes(content)
    manifest.write_bytes(manifest_bytes(files))
