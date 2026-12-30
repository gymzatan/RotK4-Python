中文 / English / 日本語

======================================================================
中文
======================================================================

游戏本身：各个模块（*.py）和三个放 CSV 文本的文件夹。

texts/       屏幕上的文字和全部译文；人工写成，随仓库提供
expansion/   威力加强版（Power-Up Kit）独有的内容，供可选的增强版模式使用；随仓库提供
game_data/   卡带的资料；由 rom_import.py 从玩家自己的 GBA 文件生成，不在仓库里

想修改武将、城市等数值，写法见仓库根目录的 MANUAL.md「修改游戏资料」。

game_data/ 刚生成时，每个数和每句日文都与卡带相同，位于各行或下表所写的地址。
dev/gba_export_rom_tables.py --check 把每个字节与卡带比较。

game_data/scenarios.csv                  剧本头，0x0821C34C + 0xA4 * 剧本，指针在 0x081F7F48
game_data/scenarios/scenario_N_cities    43 条记录，每条 0x5C 字节，指针在 0x080F9CC0
game_data/scenarios/scenario_N_forces    25 条记录，每条 0x38 字节，指针在 0x081E5E2C
game_data/scenarios/scenario_N_officers  每条 0x14 字节，指针在 0x081E1914，条数由剧本头 +6 给出
game_data/profiles.csv                   0x082095C0，462 条记录，每条 0x24 字节
game_data/static_cities.csv              0x0821C724，43 条记录，每条 0x20 字节
game_data/battle_terrain_layers.csv      0x08047140 解开的各层：43 座城（mode_flag 0）和 45 条路（mode_flag 1）
game_data/rom_tables/tables.csv          各表的地址、格式和含义
game_data/rom_tables/table_rows.csv      各表的内容
game_data/rom_tables/strings.csv         文字，按地址
game_data/rom_tables/text_pointers.csv   指向这些文字的指针
game_data/rom_tables/messages.csv        消息库 0x0820606C（0-18）和 0x082095A4（19-25）
game_data/rom_tables/field_tiles.csv     0x084A2442 的资源 0xB0 + map_class，偏移在 0x0827E1D8
game_data/rom_tables/brushwood.csv       0x08048B24 按 0x081E3780 起的半字所走的各轮
game_data/manifest.json                  各文件生成时的大小和 sha256；游戏不比较它们，玩家可以修改文件

texts/people_names.csv    462 个档案的中文名和英文名，按档案号
texts/city_names.csv      43 座城的名字，按城号
texts/game_text.csv       规则里提到的文字的译文，按编号和地址
texts/ui_text.csv         我们自己写的文字；native.* 各行是卡带日文的译文
texts/event_texts.csv     strings.csv 的每句话说的是哪个事件，空位里填谁
texts/event_messages.csv  同上，对应 messages.csv 的消息
texts/no_python.txt       没有安装 Python 时 play.bat 显示的话

texts/ 的英文由本项目编写；中文用语依照威力加强版的 DOS 中文版；native.* 各行的日文是卡带的原文，用来找到对应的译文，
其余日文由本项目编写。

dev/dos_export_expansion.py 从威力加强版的 DOS 文件写出 expansion/，加 --check 时与它比较。数值和 text_cht、name_cht 两栏是
该版本的原文；text_ja、text_en 两栏、事件族和简体字由本项目编写。

expansion/scenarios.csv                  剧本 7 至 9 的剧本头，取自 SNDATA.S4
expansion/scenario_N_cities、_forces、_officers  它们的记录，格式与卡带相同
expansion/scenario_N_appearances.csv     以后登场的武将，取自 TAIKI.S4
expansion/water_margin.csv               117 名水浒武将，取自 NBDATA.SUI
expansion/duelists.csv                   单挑决战的 400 人，取自 SNDATA.S4
expansion/biographies.csv                454 人的列传，按档案号，取自 MESSAGE.S4
expansion/messages.csv                   句子，按编号，取自 MESSAGE.S4 和 MAIN.EXE
expansion/event_messages.csv             每句话说的是哪个事件，空位里填谁

列名写成「名字:格式」，每列是记录里的一个字段；一行的字段依次相接，就是记录的全部字节
（u8、u16、u32 为十进制，x8、x16、x32 为十六进制，textN 为 N 个字节的文字，*N 表示共 N 个）。

权利说明：game_data/、expansion/ 和 texts/ 中取自原版的用语来自原版游戏，知识产权归光荣特库摩游戏公司所有。
本项目是非官方、非商业的爱好者重写，与光荣特库摩没有关系，也未获其认可。全文见 DISCLAIMER.md。


======================================================================
English
======================================================================

The game: its modules (*.py) and three folders of CSV text.

texts/       the words on the screen and every translation; written by hand, part of the repository
expansion/   what only the Power-Up Kit has, for the optional expansion; part of the repository
game_data/   the data of the cartridge; made by rom_import.py from the player's own GBA file, not part of the repository

To change the numbers of officers, cities and so on, see "Changing the game data" in MANUAL.md at the root of the repository.

As it is made, every number and every Japanese text of game_data/ is the cartridge's own and stands at the address that the
row or the list below names. dev/gba_export_rom_tables.py --check compares each byte with the cartridge.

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

NOTICE: game_data/, expansion/ and the wording of texts/ that is taken from the original are derived from the original game and
remain the intellectual property of Koei Tecmo Games Co., Ltd. This is an unofficial, non-commercial fan reimplementation and is
not affiliated with or endorsed by Koei Tecmo. See DISCLAIMER.md for full terms.


======================================================================
日本語
======================================================================

ゲーム本体です。モジュール（*.py）と、CSV を収めた三つのフォルダがあります。

texts/       画面の文章とすべての翻訳。手作業で書いたもので、リポジトリに含まれます
expansion/   パワーアップキットだけにある内容。任意の増強版モードで使います。リポジトリに含まれます
game_data/   カートリッジのデータ。rom_import.py が利用者自身の GBA ファイルから作るもので、リポジトリには含まれません

武将や都市などの数値を変えたいときは、リポジトリの一番上にある MANUAL.md の「ゲームデータの変更」をご覧ください。

作られた時点の game_data/ は、数値も日本語の文章もすべてカートリッジと同じで、各行または次の一覧に書いたアドレスにあります。
dev/gba_export_rom_tables.py --check が一バイトずつカートリッジと比べます。

game_data/scenarios.csv                  シナリオの見出し。0x0821C34C + 0xA4 * シナリオ、ポインタは 0x081F7F48
game_data/scenarios/scenario_N_cities    0x5C バイトのレコード 43 件、ポインタは 0x080F9CC0
game_data/scenarios/scenario_N_forces    0x38 バイトのレコード 25 件、ポインタは 0x081E5E2C
game_data/scenarios/scenario_N_officers  0x14 バイトのレコード、ポインタは 0x081E1914、件数は見出しの +6
game_data/profiles.csv                   0x082095C0、0x24 バイトのレコード 462 件
game_data/static_cities.csv              0x0821C724、0x20 バイトのレコード 43 件
game_data/battle_terrain_layers.csv      0x08047140 が展開する層。都市 43（mode_flag 0）と道 45（mode_flag 1）
game_data/rom_tables/tables.csv          各表のアドレス、形式、意味
game_data/rom_tables/table_rows.csv      各表の中身
game_data/rom_tables/strings.csv         文章（アドレス順）
game_data/rom_tables/text_pointers.csv   その文章へのポインタ
game_data/rom_tables/messages.csv        メッセージ集 0x0820606C（0-18）と 0x082095A4（19-25）
game_data/rom_tables/field_tiles.csv     0x084A2442 のリソース 0xB0 + map_class、オフセットは 0x0827E1D8
game_data/rom_tables/brushwood.csv       0x08048B24 が 0x081E3780 からのハーフワードに従って進む各回
game_data/manifest.json                  作られた時点の各ファイルの大きさと sha256。ゲームは比べないので、ファイルは変更できます

texts/people_names.csv    462 件の人物データの中国語名と英語名（人物データの番号順）
texts/city_names.csv      43 都市の名前（都市の番号順）
texts/game_text.csv       ルールが使う文章の翻訳（番号とアドレス順）
texts/ui_text.csv         本プロジェクトの文章。native.* の行はカートリッジの日本語の翻訳です
texts/event_texts.csv     strings.csv の各文がどの出来事を伝え、空欄に誰が入るか
texts/event_messages.csv  messages.csv のメッセージについて同じもの
texts/no_python.txt       Python がないときに play.bat が表示する文章

texts/ の英語は本プロジェクトが書いたものです。中国語はパワーアップキットの DOS 中国語版の訳に従っています。native.* の行の日本語は
カートリッジの原文で、訳文を探すために使います。そのほかの日本語は本プロジェクトが書いたものです。

dev/dos_export_expansion.py はパワーアップキットの DOS 版ファイルから expansion/ を書き出し、--check を付けると比較します。数値と
text_cht、name_cht の列はその版のものです。text_ja と text_en の列、出来事の分類、簡体字は本プロジェクトが書いたものです。

expansion/scenarios.csv                  シナリオ 7 から 9 の見出し（SNDATA.S4）
expansion/scenario_N_cities、_forces、_officers  そのレコード。形式はカートリッジと同じです
expansion/scenario_N_appearances.csv     後から登場する武将（TAIKI.S4）
expansion/water_margin.csv               水滸伝の武将 117 人（NBDATA.SUI）
expansion/duelists.csv                   一騎討ち大会の 400 人（SNDATA.S4）
expansion/biographies.csv                454 人の列伝。人物データの番号順（MESSAGE.S4）
expansion/messages.csv                   文章。番号順（MESSAGE.S4 と MAIN.EXE）
expansion/event_messages.csv             各文がどの出来事を伝え、空欄に誰が入るか

列名は「名前:形式」で、一列がレコードの一項目です。一行の項目を順につなぐと、レコードのバイト列そのものになります
（u8、u16、u32 は十進数、x8、x16、x32 は十六進数、textN は N バイトの文字、*N は N 個）。

権利について：game_data/、expansion/、および texts/ のうち元のゲームから取った文章は、元のゲームに由来し、その知的財産権は
株式会社コーエーテクモゲームスに帰属します。本プロジェクトは非公式・非営利のファンによる再実装で、同社とは提携しておらず、
承認も受けていません。全文は DISCLAIMER.md をご覧ください。
