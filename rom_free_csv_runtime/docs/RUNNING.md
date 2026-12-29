# 三国志 IV 命令行运行包

运行游戏只需要本目录里的 Python 文件和 `game_data/`。剧本、城市、武将、规则表、战场地图和文本都来自 `game_data/`。
不需要 ROM、模拟器、素材提取目录、图片、音频或二进制运行表；`run_game.py` 启动后，游戏模块打开 `.gba` 文件或提取素材会以 `FileNotFoundError` 中断。

运行包内没有 `gba_` 前缀脚本。默认数据目录只有 `game_data/`。

一局只有一个随机数种子，即 ROM 的 `0x020111BC`，战略和战斗共用。

## 存档

`機能` 菜单的 `セーブ` 和战斗中选部队时输入 `1` 打开的菜单都写同一份存档 `saves/sangokushi4.sav`。它是一块 64 KiB 的 flash 映像，与原卡带的存档逐字节同格式，
模拟器导出的存档可以直接放在这里读出，反过来也一样。原作只有一份存档，再存会覆盖，存之前会显示现有存档的年月、城市和君主并询问。
`ロード` 在标题、`機能` 菜单和战斗中都有。随机数种子不在存档里，与原作相同：开机后读档，种子由标题画面停留的情形决定。

## 运行

在 PowerShell 里进入本目录：

```powershell
Set-Location .\rom_free_csv_runtime
```

启动游戏：

```powershell
python -S run_game.py
```

指定语言：

```powershell
python -S run_game.py --lang chs
python -S run_game.py --lang cht
python -S run_game.py --language ja
python -S run_game.py --language en
```

把玩过的一局记成日志：

```powershell
python -S run_game.py --play-log my_game.jsonl
```

文件每行一个 JSON 对象：显示过的每一句、每个问题和它的回答，以及战略地图上城市归属的变化；文件已存在时接着写。日志不改变游戏。字段见仓库的 `docs/LOGGING_REQUIREMENTS.md`。

不指定语言时默认简体中文。主菜单有原作标题的三项（开始新游戏、载入进度文件、登录新武将）、单挑决战、语言和退出。语言可以在简体中文、繁體中文、日本語、English 之间切换。语言选择页固定使用多语言标题和提示，选项使用各自语言名称显示：`简体中文`、`繁體中文`、`日本語`、`English`。

开新游戏时先问是否开启增强版模式。选 `否`（默认的第一项）是原来的内容和规则；选 `是` 加上 DOS 威力加强版独有的内容：三个假想剧本、历史事件、继承人之争、
水浒武将、武将列传、宝物说明和 `機能` 里的 `修改档案`。一局开始后不能改变，读档后照旧。全部内容和条件见仓库的 `docs/EXPANSION.md`。

然后选剧本，再选由玩家操作的君主（可以选多位，`*` 标记已选，再选一次取消，选 `决定` 结束），然后依次回答：是否观看别国之间的战争、
史实或假想模式、登录武将是否登场、难度，最后确认。君主列表最后三行是新君主：从登录的新君主里选一位，给他一座空白城，再从登录武将里选至多 5 名配下；
他满 15 岁的子女自动加入。登录武将登场时，没有被带走的人从下一个一月起，满 15 岁的登场。

标题的 `登录新武将` 打开登录画面，可以新建或修改 8 名新君主和 100 名新武将：名字（1 到 4 个字，直接输入，只接受原作键盘上有的字，汉字用日文字形）、
读音（假名，最多 10 个）、年龄、性别、能力、头像（用编号选择）和血缘。离开时询问是否保存；不保存的改动留在内存里，下一局仍可使用，但一局结束回到标题时会重新读卡带上保存过的登录武将，没有保存的随之消失（卡带上从未保存过登录武将时不读，它们仍然保留）。
原作没有删除一人的功能；选 `按住 L＋R 打开` 可以清除全部登录武将。

标题的 `单挑决战` 不开新局：从 400 名武将里选人单挑，有个人战、十六人淘汰赛和八队的团体战；缺的人由抽签补足。进入时询问是否使用水浒武将，
不用时登录武将也在名册里。它与增强版模式无关，也不影响存档。

选武将的名单可以重新排序：输入 `s`，再从菜单里选一列。可选的列与原作相同，每张名单不一样；没有可选列的名单不显示 `s`。
多选时已做的标记随武将移动，命令按名单最后的顺序逐人执行。

输入流结束时程序显示一行提示并正常退出。

## 战争和战场

从标题开的新游戏按原作的命令循环进行。`戦争` 逐步提问：攻打哪座城、目标已开战时是否派应援部队、武将的进言、编成（先选各队大将和副将，
再定兵数和兵科）、衝車和発石車、金、兵糧、最后确认；确认后立即进入地图战斗。派往已开战城的应援部队不立即战斗，在月末参战。
敌军来攻玩家直辖的城时，同样询问迎撃或籠城、是否求援和守军编成。

战斗里每逢属于玩家的一方行动，画面列出 20x11 战场格和部队表（敌方等在地图外的部队不写；付侦察费之前，敌方的武将和数字写作 `?`），再询问：选哪支部队，移动到哪一格，或执行哪条命令
（`計略`、`退却`、`停戦`、`消火`、`寝返`、`修復`、`罵声`、`情報`、`委任`、`罠`、`出陣`，以及对相邻敌军的攻击菜单）。选格子时输入 `x,y`；
可以离开的问题接受 `取消` 或返回项，不能离开的问题不提供返回。委任的部队由电脑指挥。打满 30 回合仍没有结果的战斗在之后的月末继续。

主菜单的 `地図` 列出 43 座城，每行写城名和君主（`洛阳：曹操`），没有君主的写 `空白地`；选一座城就打开它的情报页。

选部队时输入 `1` 打开 `セーブ`、`ロード`。

## 機能

玩家回合的 `機能` 有五项：`セーブ`、`ロード`、`ウェイト`（消息等待的长短，1 到 5）、`戦争`（是否观看别国之间的战争）、`終了`（这位君主改由电脑操作，
再问是否回到标题；还有别的玩家时可以继续）。增强版模式多一项 `修改档案`：修改任何武将的能力、特技、忠诚等，或任何城市的数值，不用掉回合。

所有玩家都离开之后可以继续看电脑之间的天下：程序在电脑的回合之后询问，看到下一位君主、一个月、一年，或者选一位君主接着玩。

## 数据

数据目录默认是本目录的 `game_data/`，也可以显式指定：

```powershell
python -S run_game.py --asset-dir .\game_data
```

`game_data/` 是可读 CSV 数据包，格式标识是：

```text
asset_format = sangokushi_csv_game_data
```

运行文本在：

```text
game_data/game_text.csv
```

每行是规则代码按编号引用的一句：`string_id`、ROM 地址 `address`、ROM 原文 `text_ja`，以及我们的译文 `text_chs`、`text_cht`、`text_en`。

界面文字在 `game_data/ui_text.csv`，它是这些文字的唯一来源。

`game_data/event_texts.csv` 和 `game_data/event_messages.csv` 说明每个句子和消息在玩家日志里属于哪一类事件，以及句子里填入的是谁。

`game_data/rom_tables/` 保存规则按 ROM 地址读取的句子、指针、数值表、消息 bank 和战场背景的格子编号。`rom_tables.py` 是唯一的读取者；
没有表覆盖的地址抛出 `RomDataMissing` 并给出该地址。各文件的写法和重新生成的方法见仓库的 `docs/ROM_FREE_GAME_DATA_RUNBOOK.md`。

`game_data/battle_terrain_layers.csv` 保存 88 张战场地图（野战 45 张、攻城 43 张）的三层地形。

`game_data/scenarios.csv` 是六个剧本头，`game_data/scenarios/` 是每个剧本开局时的城市、势力和武将记录，`game_data/profiles.csv` 是 462 份武将资料，
`game_data/static_cities.csv` 是 43 城的名字、相邻城和坐标。`game_data/expansion/` 是增强版模式的剧本、人物和句子，来自 DOS 版。这些文件一行是一条 ROM 记录，表头的 `名字:写法` 依次给出它的全部字节；
`name_chs`、`name_cht`、`name_en` 是我们的译名。史实和假想模式都从这些记录开局。

`0x02013500` 全局块的初始模板 `0x08219238` 是 `rom_tables/table_rows.csv` 里的 `global_template`。

## 策略比较

`strategy_comparison.py` 按真实剧本和初始主角比较外部自动玩家策略与没有玩家的电脑世界；两者玩的都是 `run_game.py` 的新游戏，战斗在地图上打完。
每局在自己的进程里以最低优先级运行，输出一个 JSON；每个主角的结局恰为一类：本主角统一、他人统一、失去全部城池、月数用尽、程序停止。
summary.md 与 summary.json 按策略、剧本、难度和模式汇总，并列出全部未由本主角统一的结局及其原因和 seed。

全部主角、两种难度、两种模式，最多 600 个月：

```powershell
python -S strategy_comparison.py --out-dir strategy_reports --difficulty both --history-mode both
```

`--workers N` 是同时进行的局数，默认是逻辑处理器的一半。中断后用同一条命令继续；`--months` 改大时，月数用尽的局从保存处接着玩，结果与一次玩完相同。
程序或 `game_data` 有任何改动，已玩的局都从头再玩。分类、文件和字段见 `docs/STRATEGY_COMPARISON.md`。

## 审计

运行：

```powershell
python -S csv_game_data_audit.py
python -S rom_free_audit.py
python -S player_text_source_audit.py
python -S war_flow_ui_audit.py
python -S war_launch_matrix_audit.py
python -S battle_rom_cases_audit.py
python -S rule_sweep_audit.py
python -S rule_numbers_audit.py
python -S life_cases_audit.py
python -S player_months_audit.py
python -S real_machine_audit.py
python -S branch_cases_audit.py
python -S battle_gameplay_audit.py
python -S strategic_ai_audit.py
python -S level_pairs_audit.py
python -S key_waits_audit.py
python -S panel_text_audit.py
python -S new_game_audit.py
python -S play_log_audit.py
python -S long_game_audit.py --jobs 4
python -S recorded_games_audit.py
python -S scenario_reach_audit.py
python -S memory_audit.py
python -S open_surface_audit.py
python -S expansion_audit.py
python -S strategy_comparison_audit.py
python -S auto_player_audit.py
```

`csv_game_data_audit.py` 与 `rom_free_audit.py` 不需要 ROM，并且把打开 ROM 视为错误；`battle_gameplay_audit.py` 与 `strategic_ai_audit.py`
校验 ROM 函数整段哈希，在仓库目录和它的上一级目录查找协作者自备并由 Git 忽略的 `Sangokushi (Japan).gba`。其余审计只读 `game_data/`。
最后一行是 `名字: OK`、`名字: FAILED …` 或 `名字: LEFT OUT …`；退出码是 `0`、`1`，缺少 ROM 而没有检查的部分是 `3`。

各审计的覆盖范围见仓库的 `docs/TESTING.md`，实际结果见 `TASKS.md`，CSV 审计的输出形式见 `docs/ROM_FREE_GAME_DATA_RUNBOOK.md`「验证 CSV 包」。
