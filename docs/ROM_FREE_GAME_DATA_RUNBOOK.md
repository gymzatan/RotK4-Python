# 三国志命令行版本与 CSV 数据包说明

游戏的剧本、城市、武将、规则表、战场地图和文本全部来自 `rom_free_csv_runtime/game_data/` 里的 CSV。运行游戏需要：

- Python 源码文件
- `rom_free_csv_runtime/game_data/`

不需要：

- `Sangokushi (Japan).gba`
- BizHawk、mGBA 或其他模拟器
- `gba_extracted_assets/`
- `.bin` 运行表
- PNG/BMP/PGM 图像
- MID/MIDI/WAV/M4A 音频

## 运行游戏

在仓库根目录或 `rom_free_csv_runtime/` 里运行都可以；根目录的 `run_game.py` 转到运行包：

```powershell
python -S run_game.py
```

数据包在别的位置时用 `--asset-dir` 指明：

```powershell
python -S run_game.py --asset-dir D:\Somewhere\game_data
```

语言、存档、开新游戏的提问、战争和战场的操作、策略比较和运行包的审计写在
[`rom_free_csv_runtime/docs/RUNNING.md`](../rom_free_csv_runtime/docs/RUNNING.md)。

启动器会检查 `manifest.json`，只接受：

```text
asset_format = sangokushi_csv_game_data
```

指到别的目录，例如素材包 `gba_extracted_assets/`，会拒绝启动。

## CSV 数据包

当前 CSV 包位置：

```text
rom_free_csv_runtime/game_data/
```

`manifest.json` 登记其余全部 52 个文件的大小和 SHA-256。目录里只有 CSV、TXT 和 JSON 文本，没有 `.bin`、`.gba`、图像或音频文件。

除译文和 `expansion/` 外，每个数和每段日文都是 ROM 的原值，由仓库根目录的 `gba_export_rom_tables.py` 写出：

| 文件 | ROM 出处 | 我们自己的列 |
|---|---|---|
| `scenarios.csv` | 剧本头，指针表 `0x081F7F48` 指向 `0x0821C34C + 0xA4 * 剧本`，6 条 | 无 |
| `scenarios/scenario_0_cities.csv` 至 `scenario_5_cities.csv` | 指针表 `0x080F9CC0`，43 条，每条 `0x5C` 字节 | 无 |
| `scenarios/scenario_0_forces.csv` 至 `scenario_5_forces.csv` | 指针表 `0x081E5E2C`，25 条，每条 `0x38` 字节 | 无 |
| `scenarios/scenario_0_officers.csv` 至 `scenario_5_officers.csv` | 指针表 `0x081E1914`，每条 `0x14` 字节，条数是剧本头 `+6` 的半字 | 无 |
| `profiles.csv` | `0x082095C0`，462 条，每条 `0x24` 字节 | `name_chs`、`name_cht`、`name_en` |
| `static_cities.csv` | `0x0821C724`，43 条，每条 `0x20` 字节 | `name_chs`、`name_cht`、`name_en` |
| `battle_terrain_layers.csv` | `0x08047140` 展开的三层：`mode_flag` 为 0 的 43 张攻城图、为 1 的 45 张野战图 | 无 |
| `game_text.csv` | 每行 `address` 处的句子，1322 条 | `text_chs`、`text_cht`、`text_en` |
| `rom_tables/strings.csv`、`text_pointers.csv` | 每行 `address` 处的句子和指针 | 无 |
| `rom_tables/tables.csv`、`table_rows.csv` | `tables.csv` 列出的每张表 | 表名和含义 |
| `rom_tables/messages.csv` | `0x0820606C`（bank 0–18）与 `0x082095A4`（bank 19–25）指向的 26 个消息 bank | 无 |
| `rom_tables/field_tiles.csv` | `0x084A2442` 的资源 `0xB0 + map_class`，偏移表 `0x0827E1D8` | 无 |
| `rom_tables/brushwood.csv` | `0x08048B24` 逐轮读取的 `0x081E3780` 起的半字 | 无 |
| `ui_text.csv` | 无 | 全部 |
| `event_texts.csv`、`event_messages.csv` | `address` 列；消息编号 | 事件族、角色和结果，由 `gba_build_event_text_table.py` 写出 |
| `README.txt` | 无 | 全部，说明各文件的 ROM 地址 |
| `expansion/`，18 个文件 | 无；来自 DOS 版，由 `dos_export_expansion.py` 写出，见「增强版的数据」 | 日文、英文和简体译文，事件族 |

## CSV 字段说明

### 记录文件

`scenarios.csv`、`scenarios/`、`profiles.csv` 和 `static_cities.csv` 一行是一条 ROM 记录，`address` 是它的地址。表头里的 `名字:写法` 是记录的一个字段，
各字段按次序连起来就是这条记录的全部字节，没有省略。写法与下面 `rom_tables/tables.csv` 的 `layout` 相同，例如 `population:u16`、`items:u16*64`、
`name_ja:text9`。含义未定的字节以偏移命名，如 `byte_0b:x8`。

开局时 `0x08086D6C` 把这些记录原样复制进内存，之后只改势力兵力 `0x08061AC8`、君主标志 `0x08060FFE` 和 `0x080079C2`、全局块 `0x080C15AE`。
`scenario_data.build_scenario()` 从同样的记录建立状态；城市、势力和武将的四语名字从 `static_cities.csv` 与 `profiles.csv` 取得，剧本标题取自 ROM 指针表
`0x081F7F24`。年月在 `scenarios.csv` 里是 ROM 的写法，月份从 0 起数。

### `battle_terrain_layers.csv`

88 行保存 `0x08047140` 按 `map_class` 与 `mode_flag` 展开的三层各 220 格：`raw_hex`、`low_hex`、`high_hex`。
`mode_flag` 1 的 0..44 是野战，编号取自 `0x081E39E0` 里两座邻城之间的那一格；`mode_flag` 0 的 0..42 是攻城，编号就是城号。ROM 的 `0x0803FB38` 和 `0x0804A974` 给不出别的编号，
所以别的编号不在文件里；读取时抛出 `RomDataMissing`，地址是指针表 `0x0827E1D8` 的那一项。

### `rom_tables/`

`rom_tables/` 保存规则按 ROM 地址读取的其余数据：

- `strings.csv`：以 NUL 结尾的句子、词和名字，列为 `address`、`text`。
- `text_pointers.csv`：指向这些句子的指针，列为 `address`、`text_address`。
- `tables.csv`：每张数值表的名字、地址、行的写法 `layout`、行数和含义。`layout` 里 `u8`、`u16`、`u32`、`s8`、`s16`、`s32` 是十进制数，
  `x8`、`x16`、`x32` 是十六进制数，`text8` 是 8 字节的文字，`sjis` 是一个双字节字，`*6` 是重复次数。
- `table_rows.csv`：这些表的每一行：表名、行号、地址和用空格分开的值。
- `messages.csv`：`0x0820606C` 与 `0x082095A4` 起共 26 个消息 bank 的全部句子，`message_id` 除以 1000 是 bank，余数是号，`offset` 是它在 bank 里的位置。
- `field_tiles.csv`：88 张战场背景的格子编号，每层 22 行、每行 40 格，十六进制，`1FF*3` 是连续三格。这里只有编号，没有图块的点阵和调色板。
- `brushwood.csv`：`0x08048B24` 选柴草格子时每一轮可取的格子。ROM 从 `0x081E3780` 起每轮读 220 个半字，第一轮之后读到表外，只有值为 0 的格子可取；
  这里只列攻方正面（raw 层地形 7）的格子，共 500 轮，任何地图用完全部轮次仍没有选中的概率低于 1e-20。

句子按原文书写；不属于文字的字节写成 `<1b>`，换行是 `<0a>`；`table_rows.csv` 的文字里空格写成 `<20>`。

`rom_free_csv_runtime/rom_tables.py` 是全部 ROM 数据的唯一读取者：记录文件、地形和 `rom_tables/` 都以 ROM 地址访问。没有任何表覆盖的地址抛出
`RomDataMissing` 并给出该地址，不改读 ROM，也不用常量代替；问过而没有的地址留在 `rom_tables.MISSING`。

### 文本

`ui_text.csv` 是我们自己的文字，列为 `key`、`chs`、`cht`、`ja`、`en`。它是这些文字的唯一来源，代码里没有第二份。`localization.t()` 遇到没有的键或语言时抛出异常。
键为 `native.编号` 的行按 `ja` 列的日文找译文，用来显示 ROM 消息的中文和英文，`%s` 是消息里填入的词；除填空外只有一个助词的行（如 `%sを%s`）不当作句式，用它拼成的话要有自己的一行。`localization.rom_text()` 找不到整句译文时抛出 `LookupError` 并给出原文，
不显示一半日文一半译文的句子。一个框里有几个句子时逐句找译文；ROM 自己留空名字的句子，译文里也留空；玩家给登録武将起的名字和存档文件写不成时系统给出的说明在 `RomText` 里标为 `typed`，照原样显示。
`：` 前面的说话人（姓名，或官职、`使者:` 后面的姓名）单独译出，`%s` 里没有 `：`；句尾是另一段文字的句子有自己的一行：`0x081E1A78` 至 `0x081E1B04` 的句尾（`ありません`、`しますか？` 等）本身不是一句话，也不填进译文的 `%s`，缺少整句的那一行时以原文停止。`gba_export_rom_tables.py` 数出这些日文里有多少在 ROM 的句子里、多少由 ROM 的句子和我们的词拼成；
在 ROM 里找不到的行没有画面需要，填好词的句子用的是带 `%s` 的那一行；它列出这些键并以退出码 1 结束，`--check` 也一样。

`profiles.csv`、`static_cities.csv`、`game_text.csv` 和 `ui_text.csv` 里的字就是玩家看到的字，运行时不再替换：`name_chs`、`text_chs` 和 `chs` 只用简体字，
`name_cht`、`text_cht` 和 `cht` 只用繁体字，全角字后面的标点是全角。

中文译文以 DOS 繁体中文版《三國志 IV》威力加强版的译法为准：

- 两版的消息编号和分段条件相同的句子，用 DOS 版同一段的译文；菜单、报告、宝物、战场和人名用 DOS 版的用词：軍糧、士兵、弓兵、弓箭、強弓、連弓、攻城車、投石車、統御、寶物、首都、屬地、主管、錄用、搜尋、運送、賞賜、免職、生產、臥底、反間、煽動、造謠、雷擊、內鬨、謊報、叫罵、臉譜。新增或修改译文时沿用这些词。
- DOS 版第 10 组的 10035 号是「她／他」，所以 GBA 的 10035 至 10044 号对应 DOS 版的下一号；GBA 的 10045 至 10047 号、第 24 组的说明和各组多出来的提示 DOS 版没有，译文是我们自己的，用词相同。
- DOS 版有一百多句的译文与 ROM 的句子意思相反或说成另一件事，这些句子按 ROM 重写，用词仍取自 DOS 版，例如「今天就先饒了你」「笨蛋！果然上當了！」「不能出兵去那塊土地」。地名「潼關」同样以 ROM 为准，DOS 版写作「函谷關」。
- 句尾的句号不写；句子中间的「．」写作「。」，表示疑问的「那」写作「哪」。
- 简体列由繁体列逐字转换而来，两列用词相同；只有「進度檔案」「磁片」「西元」在简体列写作「进度文件」「磁盘」「公元」。
- 名字的写法 Big5 没有时保留能写的写法：「關彝」在 DOS 版里是「關彞」。

DOS 版的文件不在仓库里，`.gitignore` 排除了放它的目录 `三国志4/`；游戏和运行包的检查都不读取它，只有仓库根目录的 `dos_export_expansion.py` 读取它。

`game_text.csv` 是规则代码按编号引用的 ROM 句子和译文，列为 `string_id`、`address`、`text_ja`、`text_chs`、`text_cht`、`text_en`。换行写成 `\n`，颜色符写成 `\x1B`。
译文必须保留与日文相同的 `%s`、`%u`、`%d` 和控制码。译文直接在这个文件里修改；重新导出时按编号照抄。

`event_texts.csv` 与 `event_messages.csv` 说明每个 ROM 文字和每条消息在玩家日志里属于哪一类事件，列为 `string_id`、`address`、`family`、`roles`、`result` 和
`first`、`last`、`family`、`roles`、`result`。`roles` 按顺序说明句子各处填的是谁或什么数量，取自填写这些格式的 ROM 函数。仓库根目录的
`gba_build_event_text_table.py` 写出两张表，每个文字和每条消息恰有一行；`game_text.csv` 或 `rom_tables/` 增加句子后，先在其中登记，再运行它和 `gba_export_rom_tables.py`。

### 增强版的数据

`game_data/expansion/` 供增强版模式使用，各文件的内容和出处见 [`EXPANSION.md`](EXPANSION.md)「数据和内存」。在仓库根目录写出和核对：

```powershell
python -S dos_export_expansion.py
python -S dos_export_expansion.py --check
```

两条命令都需要目录 `三国志4/`（别的位置用 `--folder`）和认识 EUC-TW 的 `iconv`。剧本、城市、势力和武将的记录写成卡带的记录格式，表头写法与上面相同；
日文、英文和事件族是我们自己的，重新导出时照抄。改过 `game_data/` 里任何文件之后，第一条命令同时重写 `manifest.json`。

## 验证 CSV 包

运行：

```powershell
Set-Location .\rom_free_csv_runtime
python -S csv_game_data_audit.py
```

CSV 审计的输出形式如下；日期是开局的第一个月，剧本头里存的是它的前一个月：

```text
asset_dir=<repository-root>\rom_free_csv_runtime\game_data
entries=<条目数> manifest_sha256=<随内容变化>
reference_texts=<文字数>
scenario=0 date=189/12 cities=43 active_forces=18 officers=182
scenario=1 date=194/11 cities=43 active_forces=16 officers=222
scenario=2 date=201/10 cities=43 active_forces=8 officers=222
scenario=3 date=208/9 cities=43 active_forces=10 officers=235
scenario=4 date=221/4 cities=43 active_forces=3 officers=208
scenario=5 date=235/2 cities=43 active_forces=3 officers=181
csv_game_data_audit: checked: <条目数> files of game_data, <文字数> texts, 6 scenarios
csv_game_data_audit: OK
```

`officers` 是剧本头的武将数，包括在野和未被发现的武将。

玩家文本源审计命令：

```powershell
Set-Location .\rom_free_csv_runtime
python -S player_text_source_audit.py
```

它从全部游戏模块的源码里找出每一个文本键，包括放在变量、表和参数里再交给 `t()` 的键：代码要求而文件里没有的键、文件里有而没有代码要求的键、用变量拼出来的键都报错。
它还检查 `game_data/ui_text.csv` 的 `chs`、`cht`、`ja`、`en` 四列：不能有空格子，四种语言的 `{名字}` 相同，译文的 `%s`、`%d` 都在日文里；`ui_text.csv`、`game_text.csv`、`profiles.csv` 和 `static_cities.csv` 的译文里没有假名，英文里没有汉字，简体和繁体里没有 GB2312 或 Big5 以外的字（人名里的少数字列在 `RARE`）。显示文本不得包含 `GBA`、`ROM`、地址、`pending`、`modeled`、`native`、`runtime`、`raw`、`packet` 等内部词。

`csv_game_data_audit.py` 检查：

- manifest 是否存在。
- 数据格式是否是 `sangokushi_csv_game_data`。
- 是否声明不包含二进制运行表。
- 是否声明不包含媒体导出。
- 是否声明不包含 ROM。
- manifest 中的文件是否都存在，大小和 SHA-256 是否相符。
- 磁盘上是否有 manifest 未登记的额外文件。
- 是否混入 `.bin`、`.gba`、图像或音频。
- 记录文件的编号是否连续，地址是否与 ROM 指针表一致，条数是否与剧本头一致。
- 6 个剧本是否都能直接从 CSV 构建 `GameState`，有城的势力数是否等于剧本头的势力数。
- `game_text.csv` 是否有 1322 条并四语齐全，译文的格式参数和控制码是否与日文相同，代码按编号引用的句子是否都在。
- `ui_text.csv` 的键是否唯一、四语齐全。
- `profiles.csv`、`static_cities.csv`、`game_text.csv` 和 `ui_text.csv` 的简体列有没有繁体字，繁体列有没有简体字，全角字后面有没有半角标点，英文列有没有汉字或假名。
- `battle_terrain_layers.csv` 是否恰好是 45 张野战图和 43 张攻城图。
- `rom_tables/` 的全部表、26 个消息 bank、88 张背景和柴草格子能否读出。
- 审计期间是否有模块打开 ROM。

`rom_free_audit.py` 证明游戏不需要 ROM：

- 除 `run_game.py` 的禁读钩子外，没有一个游戏模块写有 ROM 文件名、`gba_extracted_assets` 或 ROM loader。
- 每个模块只用 `run_game.module_name` 给出的那一个名字引入别的模块，要的名字都在那个模块里，没有放在 `try` 里试着引入的写法。
- 随机玩家从标题开局，六个剧本各玩四个月，剧本 0 再玩满一年，含玩家指挥的战场。每局是单独的进程，打开的数据文件只能在 `game_data/` 里，
  `rom_tables.MISSING` 必须为空。君主灭亡就重新开局，直到一局玩满月数。
- `python -S rom_free_audit.py --game 剧本 种子 月数` 只玩一局并输出 JSON。

## 重新生成数据包

正常玩游戏不需要重新生成。代码写到新的 ROM 地址，或改动了译文、`ui_text.csv`、`README.txt` 之后，在仓库根目录运行：

```powershell
python -S gba_export_rom_tables.py
python -S gba_export_rom_tables.py --check
```

第一条命令用本机 ROM 重写 `game_data/` 的全部文件和 manifest。数和日文每次都从 ROM 取得；译文、`ui_text.csv`、两张事件表和 `README.txt` 从仓库现有文件照抄。
同一份 ROM 和译文每次写出的字节都相同，`--output` 可以指向空目录。`--check` 只比较，不写文件：任何文件不同就以
`differs: 文件: 行, 列` 指出第一处不同，退出码为 1。

命令还读取 runtime 全部源码里 `0x080D1E78` 以上的整数常量，确认每个地址都有数据，再像游戏一样读回，逐字节与 ROM 比较。
句子会自动收入；数值表要在 `TABLES` 里加一行，写明名字、地址、写法、行数和含义。
仍没有数据的地址以 `not covered: 地址 文件:行 ROM 的 16 个字节` 列出，退出码为 1；按下标读的表（`地址 + 4 * 下标`）连第二项一起检查。
屏幕、声音和函数表在 `NOT_DATA` 里说明，不导出。
`--rom` 指定 ROM，`--runtime` 指定源码目录，`--output` 指定数据目录。

## 本地素材包 `gba_extracted_assets/`

素材包只供根目录的取证审计使用，不属于仓库，也不是游戏的数据。一条命令从本机 ROM 生成审计需要的全部文件，视机器负载需要六到二十多分钟：

```powershell
python -S gba_extract_assets.py --common-formats
```

它写出 `gba_extracted_assets/`，包括 `data/battle_terrain_resources/resource_02D.bin` 和 `text/windows/confirm_yes_no_prompt.bin`。`--rom` 指定 ROM，`--out` 指定目录；
素材包在别处时，用环境变量 `GBA_SANGOKUSHI_ASSET_DIR` 指明，读取它的程序都照此查找。`gba_asset_full_audit.py`、`gba_asset_common_format_audit.py`、
`gba_asset_source_coverage_audit.py` 和 `gba_asset_unclassified_scan.py` 还接受参数 `--asset-dir`，它优先于环境变量。

`gba_strict_verify.py` 自己在临时目录里提取一份。提取按族进行（`--no-…` 参数去掉一族），`README.txt` 说明每一族；少了一族或一个文件的素材包是不完整的，
读取它的程序检查在场的文件，把缺少的部分列出，并以退出码 `3` 结束（见 `TESTING.md`「本地文件与退出码」）。

## 常见问题

### 启动时报 expected 'sangokushi_csv_game_data'

说明 `--asset-dir` 或 `ROTK4_ASSET_DIR` 指到了别的目录。当前运行入口只接受 `rom_free_csv_runtime/game_data/` 这种独立运行包数据。

直接运行：

```powershell
python -S run_game.py --asset-dir .\rom_free_csv_runtime\game_data
```

### 启动时报 binary/media/ROM file is listed

说明 CSV 包里混入了不该出现的文件，或者 manifest 记录了不该出现的文件。移走该文件后审计：

```powershell
python -S gba_export_rom_tables.py
cd rom_free_csv_runtime
python -S csv_game_data_audit.py
```

### 中文显示异常

可以先切换 PowerShell 代码页：

```powershell
chcp 65001
python -S run_game.py
```

### 非交互运行直接退出

如果通过非交互管道运行，输入流结束时程序显示一行提示并正常退出。请在普通 PowerShell 窗口直接运行。

## 验证范围

干净克隆不含 ROM，游戏和不比较 ROM 的审计都能运行：

```powershell
Set-Location .\rom_free_csv_runtime
python -S csv_game_data_audit.py
python -S rom_free_audit.py
```

`game_data/` 与 ROM 相同要用本机 ROM 证明：仓库根目录的 `gba_export_rom_tables.py --check` 和 `gba_static_data_regression.py`。
