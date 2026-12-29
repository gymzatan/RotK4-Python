Sangokushi CSV-only gameplay data pack

The standalone runtime reads this directory directly.
All gameplay records are stored as UTF-8 CSV text.
No binary runtime tables, images, audio files, or ROM files are included.

Outside expansion/, every number and every Japanese text except the ja column of ui_text.csv is the
cartridge's own and stands at the address that the row or the list below names.
The columns name_chs, name_cht, name_en, text_chs, text_cht, text_en and the
whole of ui_text.csv, event_texts.csv and event_messages.csv are not in the cartridge: they are our own work,
but the Chinese wording follows the DOS version (see DISCLAIMER.md). gba_export_rom_tables.py of the
repository writes the pack from the cartridge and, with --check, compares it.

scenarios.csv                  headers 0x0821C34C + 0xA4 * scenario, by the pointers at 0x081F7F48
scenarios/scenario_N_cities    43 records of 0x5C bytes, by the pointers at 0x080F9CC0
scenarios/scenario_N_forces    25 records of 0x38 bytes, by the pointers at 0x081E5E2C
scenarios/scenario_N_officers  records of 0x14 bytes, by the pointers at 0x081E1914, as many as header +6 says
profiles.csv                   0x082095C0, 462 records of 0x24 bytes
static_cities.csv              0x0821C724, 43 records of 0x20 bytes
battle_terrain_layers.csv      the layers that 0x08047140 unpacks: 43 cities (mode_flag 0) and 45 roads (mode_flag 1)
game_text.csv                  texts at the address of their row
rom_tables/tables.csv          the tables with address, layout and meaning
rom_tables/table_rows.csv      their rows
rom_tables/strings.csv         texts by address
rom_tables/text_pointers.csv   pointers to those texts
rom_tables/messages.csv        the message banks 0x0820606C (0-18) and 0x082095A4 (19-25)
rom_tables/field_tiles.csv     resources 0xB0 + map_class of 0x084A2442, by the offsets at 0x0827E1D8
rom_tables/brushwood.csv       the rounds of 0x08048B24 through the halfwords at 0x081E3780
ui_text.csv                    our own texts; rows native.* translate a Japanese text of the cartridge
event_texts.csv                which event each text of strings.csv tells and who stands in its places
event_messages.csv             the same for the messages of messages.csv
manifest.json                  size and sha256 of each file

expansion/ holds what only the DOS version has. dos_export_expansion.py of the repository writes it from the files
of that version and, with --check, compares it. The numbers and the text_cht and name_cht columns are that version's own;
the text_ja and text_en columns, the event families and the simplified letters are our own work.

expansion/scenarios.csv                  the headers of the scenarios 7 to 9, from SNDATA.S4
expansion/scenario_N_cities, _forces, _officers  their records in the layout of the cartridge
expansion/scenario_N_appearances.csv     who appears later, from TAIKI.S4
expansion/water_margin.csv               117 people, from NBDATA.SUI
expansion/duelists.csv                   the 400 people of the single combats, from SNDATA.S4
expansion/biographies.csv                the lives of 454 people by the number of the profile, from MESSAGE.S4
expansion/messages.csv                   the sentences by their number, from MESSAGE.S4 and MAIN.EXE
expansion/event_messages.csv             which event each of these sentences tells and who stands in its places

A column name:layout is one field of the record; the fields of a row in order
give the record byte for byte (u8, u16, u32 decimal, x8, x16, x32 hexadecimal,
textN letters in N bytes, *N so many of them).

NOTICE: The gameplay data, scenario tables, officer/city parameters, and in-game
text in this directory are derived from the original game and remain the
intellectual property of Koei Tecmo Games Co., Ltd. This is an unofficial,
non-commercial fan reimplementation and is not affiliated with or endorsed by
Koei Tecmo. See DISCLAIMER.md in the runtime root for full terms.
