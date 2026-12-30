The game: its modules (*.py) and three folders of CSV text.

texts/       the words on the screen and every translation; written by hand, part of the repository
expansion/   what only the Power-Up Kit has, for the optional expansion; part of the repository
game_data/   the data of the cartridge; made by rom_import.py from the player's own GBA file, not part of the repository

Every number and every Japanese text of game_data/ is the cartridge's own and stands at the address that the row or the list
below names. dev/gba_export_rom_tables.py --check compares each byte with the cartridge.

game_data/scenarios.csv                  headers 0x0821C34C + 0xA4 * scenario, by the pointers at 0x081F7F48
game_data/scenarios/scenario_N_cities    43 records of 0x5C bytes, by the pointers at 0x080F9CC0
game_data/scenarios/scenario_N_forces    25 records of 0x38 bytes, by the pointers at 0x081E5E2C
game_data/scenarios/scenario_N_officers  records of 0x14 bytes, by the pointers at 0x081E1914, as many as header +6 says
game_data/profiles.csv                   0x082095C0, 462 records of 0x24 bytes
game_data/static_cities.csv              0x0821C724, 43 records of 0x20 bytes
game_data/battle_terrain_layers.csv      the layers that 0x08047140 unpacks: 43 cities (mode_flag 0) and 45 roads (mode_flag 1)
game_data/rom_tables/tables.csv          the tables with address, layout and meaning
game_data/rom_tables/table_rows.csv      their rows
game_data/rom_tables/strings.csv         texts by address
game_data/rom_tables/text_pointers.csv   pointers to those texts
game_data/rom_tables/messages.csv        the message banks 0x0820606C (0-18) and 0x082095A4 (19-25)
game_data/rom_tables/field_tiles.csv     resources 0xB0 + map_class of 0x084A2442, by the offsets at 0x0827E1D8
game_data/rom_tables/brushwood.csv       the rounds of 0x08048B24 through the halfwords at 0x081E3780
game_data/manifest.json                  size and sha256 of each file as it was made; the game does not compare them, the player may change the files

texts/people_names.csv    the names of the 462 profiles in Chinese and English, by the number of the profile
texts/city_names.csv      the names of the 43 cities, by the number of the city
texts/game_text.csv       translations of the texts that the rules name, by number and address
texts/ui_text.csv         our own texts; rows native.* translate a Japanese text of the cartridge
texts/event_texts.csv     which event each text of strings.csv tells and who stands in its places
texts/event_messages.csv  the same for the messages of messages.csv
texts/no_python.txt       what play.bat shows when there is no Python

The English of texts/ is our own work; the Chinese wording follows the Power-Up Kit in its DOS edition; the Japanese of the rows
native.* is that of the cartridge, by which the translation of a sentence is found, and the other Japanese is our own.

dev/dos_export_expansion.py writes expansion/ from the DOS files of the Power-Up Kit and, with --check, compares it. The numbers and
the text_cht and name_cht columns are that version's own; the text_ja and text_en columns, the event families and the
simplified letters are our own work.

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

NOTICE: game_data/, expansion/ and the Chinese wording of texts/ are derived from the original game and remain the
intellectual property of Koei Tecmo Games Co., Ltd. This is an unofficial, non-commercial fan reimplementation and is not
affiliated with or endorsed by Koei Tecmo. See DISCLAIMER.md for full terms.
