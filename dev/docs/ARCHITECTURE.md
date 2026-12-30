# 架构说明

## 文档层级

- `GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md` 是 ROM 地址、字段、
  公式、调用链和状态机的唯一技术事实源。
- `PROJECT_STATUS.md` 记录各子系统的当前完成范围。
- `REMAINING_BOUNDARIES.md` 是游戏系统重建的唯一剩余边界总账。GBA 独有画面和音频播放不作为精确门禁。
- `COMPLETION_PLAN.md` 是从当前工作树走到游戏系统复刻完成的执行顺序，不覆盖总账勾选。
- `TASKS.md` 记录当前迭代和实际验证结果。
- 本文件只说明仓库布局和模块责任，不覆盖上述文档。

## 仓库布局

```text
.
|-- play.bat, play.sh, play.py（玩家的入口：Windows 用 play.bat，macOS 和 Linux 用 play.sh，两者都找到 Python 再交给 play.py；第一次给 GBA 文件，以后直接启动）
|-- README.md, MANUAL.md, DISCLAIMER.md（给玩家看的；这三份和 game/README.txt、dev/README.md 各有中文、英文、日文三段，内容相同，改一段就要改另外两段）
|-- game/（游戏本身）
|   |-- run_game.py
|   |-- rom_import.py（由玩家的 GBA 文件生成 game_data/）
|   |-- game_loop.py
|   |-- commands.py
|   |-- schemes.py
|   |-- new_game.py, registered_officers.py, cartridge_save.py, system_menu.py
|   |-- war_command.py, army_editor.py
|   |-- battle_scene.py, battle_opening.py, battle_player.py, battle_orders.py
|   |-- battle_units.py, battle_ending.py
|   |-- battle_loop.py, battle_records.py
|   |-- roving.py, month_events.py
|   |-- expansion_*.py（增强版模式）
|   |-- structures.py（内存和它的视图）, scenario_data.py
|   |-- rom_text.py, play_log.py, display.py, country_map.py
|   |-- texts/（界面文字、译文、译名和事件表）
|   |-- expansion/（增强版的数据，来自威力加强版）
|   `-- game_data/（本机生成，不在仓库里）
|-- saves/（玩家的存档和选定的语言，不在仓库里）
`-- dev/（下载的 ZIP 里没有）
    |-- README.md, PROJECT_STATUS.md, TASKS.md, HANDOFF.md, CONTRIBUTING.md
    |-- gba_*.py（回归、ROM 对照和数据工具）, dos_export_expansion.py（从威力加强版写出增强版的数据）
    |-- docs/
    |   |-- ARCHITECTURE.md, REMAINING_BOUNDARIES.md, COMPLETION_PLAN.md, TESTING.md
    |   |-- STRATEGY_AND_BATTLE_STATUS.md, ROM_RESEARCH_GUIDE.md, LOGGING_REQUIREMENTS.md
    |   |-- ROM_FREE_GAME_DATA_RUNBOOK.md, EXPANSION.md（增强版模式）, ROADMAP.md（后续发布）
    |   |-- TRACED_FORMULAS.md（SFC 版的公式，只供比较）
    |   |-- ROM_*.csv（函数、数据、基本块、停点、工作内存、画面、声音和剧本可达性的表）
    |   `-- GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md
    `-- checks/
        |-- *_audit.py, audit_result.py, game_folder.py, game_data_ready.py
        |-- auto_player_*.py, strategy_comparison.py, console_memory.py, recorded_games.py
        |-- *.csv, *.jsonl（ROM 的执行记录）
        `-- docs/
```

`dev/checks/game_folder.py` 把 `game/` 和 `dev/checks/` 放进 `sys.path`，并让两处的模块都属于包 `rotk_game`；`game_data_ready.py` 再确认 `game_data/` 已生成且不过期，
否则脚本以「没有检查」结束。`dev/` 的脚本经 `gba_local_files.py` 找到它们。游戏不引入 `dev/` 的任何文件。

## Runtime 启动流程

```text
play.py -> game/run_game.py
  -> game_data/ 还没有或缺少文件时：用命令行给出的或玩家拖进来的 GBA 文件生成
  -> 查看 game_data/ 的 manifest 和 required CSV file 是否都在；内容可以由玩家改过
  -> 读入各表；读不懂的一栏按文件、行、列说明后离开
  -> 安装 rotk_game package shell
  -> 以 rotk_game.data.* 导入 runtime module
  -> 创建 SangokushiGame
  -> 插入卡带（cartridge_save），标题 0x08089C3C
  -> 新游戏 new_game / ロード system_menu / 登録 registered_officers
  -> 主循环 0x0807F444：玩家命令循环、电脑回合、战斗、月末
  -> 一局结束后回到标题，内存保留
```

剧本、城市、武将、规则表、战场地图和日文都来自 `game_data/` 的 CSV，译文来自 `texts/`，增强版来自 `expansion/`；`game_data/` 生成以后游戏不读取 ROM。
按 ROM 地址取数的代码都经 `rom_tables.py`；
没有表覆盖的地址抛出 `RomDataMissing` 并给出该地址，不改读 ROM，也不用常量代替。`messages.csv` 里缺一条消息时，读它所在的一库就停止并给出缺少的编号。
`run_game._install_rom_forbid_hooks` 是整个进程的 audit hook：游戏模块打开 `.gba` 文件或 `gba_extracted_assets` 时抛出 `FileNotFoundError`，
只有各审计程序（文件名以 _audit 结尾）可以打开 ROM。`rom_free_audit.py` 用整局游戏证明这一点。

## 主要模块责任

### `game/run_game.py`

- CLI entrypoint。
- CSV data-pack 验证。
- package shell 安装：`game/` 的每个 `.py` 是内存包 `rotk_game` 的一个模块，`module_name` 给出它唯一的名字（`rotk_game.game.*`、`rotk_game.ui.display` 或 `rotk_game.data.*`）；
  `dev/` 的脚本和各审计程序也经它引入模块。引入失败就是错误，没有第二条路。
- 语言和 asset-directory 选择。
- 没有 `game_data/` 时向玩家要 GBA 文件：文件不对就说明原因并再问一次，直接按回车则退出。

### `game/rom_import.py`

- `read_rom` 只接受 SHA-1 相符的日版映像，否则说明是压缩包、改过的映像还是别的文件。
- `make_game_data` 写出 `game_data/` 的全部文件：剧本、武将、城市、地形、`TABLES` 列出的数值表、句子、指针、消息和战场背景。`manifest.json` 最后才写，没有它的目录算不完整。
- 生成以后资料归玩家，可以修改；没有「过期」的判定。再给一次 GBA 文件时全部重新写出。

### `game/rom_tables.py`

`game_data/rom_tables/`、`battle_terrain_layers.csv`、剧本记录、`profiles.csv` 和 `static_cities.csv` 按 ROM 地址的唯一读取者：字节、半字、字、NUL 结尾的句子、消息 bank、
战场背景的格子编号和地形三层。它们都由 `rom_import.py` 写出，`dev/` 的 `gba_export_rom_tables.py --check` 用另一个解码器与 ROM 逐字节比较。

### `game/scenario_data.py`

- `power_on_0800020c`：开机后的内存，全部 EWRAM 为零，再加各子系统在开机时写的值。
- `load_scenario_08086d6c`：把剧本的武将、城、势力、档案记录和剧本头逐字节复制进现有的内存，再重建势力统计；剧本写不到的字节保持原样。从菜单开的新游戏用它。
- `build_scenario`：供工具和审计使用，在开机后的内存里做同样的复制，再走 `0x08062EA0` 从剧本日期起的那一步。没有自拟的数值。
- `apply_gba_scenario_random_setup_0808937c`：假想设置的随机改写。

### `game/structures.py`

- `GameState.memory`：EWRAM `0x02000000..0x0203FFFF`，游戏的每个值只在这里。
- `Officer`、`City`、`Force`、`BattleState`：内存里记录的名字，自己不保存值。字段表见「状态」一节。
- `PROGRESS`：Python 在提问与回答之间必须记住的位置，在 ROM 里没有地址；每个名字的含义见「没有地址的名字」。没有列进任何一张表的名字不能写进状态。

### `game/game_loop.py`

- `SangokushiGame`：标题、剧本与势力选择、画面输出，并把 ROM 循环的每个提问交给玩家回答（`_answer_player_question`）。
- 它不含游戏规则；回合、战斗和月末都由 `commands.py` 的 ROM 循环执行。
- `question_of` 从停止点的 detail 取得问题、画面上可选的行和旁边的窗口；命令行界面、`NativeGame` 和玩家日志共用。

### `game/commands.py`

- 玩家战略命令和许多已解码 low-level helper surface。
- 城市 policy、人事、军事、外交、情报、请求、访问、注册、selector、formatter
  和 presenter 行为。
- 文件较大；贡献必须标明地址族，并避免宽泛 refactor。
- ROM 命令循环 `0x08019B4C` 在此实现：命令经 `0x080AD060`（表 `0x081F8FC8`）分派，情報、君主、機能、休養、本国、次の都市经 `0x080AD010`（表 `0x081F8FB0`）分派。新游戏、读出的存档和战后都由它接手。

### `game/system_menu.py`

- 機能 `0x080760F8`：セーブ、ロード、ウェイト、戦争、終了；标题的读入 `0x08089CBE`；没有人类势力时按键接管 `0x08018F74`。

### `game/schemes.py`

- 玩家的六条策略命令 `0x080A59C0`（表 `0x081F8648`）：选城、菜单、选将、拒绝、各级取消，以及只有玩家使用的諜報 `0x080A5204` 和它的命中率 `0x080A5048`。
- 由 `commands._gba_strategy_dispatch_080a59c0` 调用；其余五种计略的命中率和执行体在 `commands.py`，与电脑回合 `0x08015F74`、进言 `0x080934EC` 共用。
- 提问都经 `commands.gba_player_console`；没有控制台时抛出带地址的停点。

### 其余的小模块

- `assets.py`：`game_data/` 在哪里：环境变量 `ROTK4_ASSET_DIR` 所指的目录，没有时是 `game/` 里的那一份。
- `display.py`：终端上的标题行、菜单、是与否和消息；菜单可以由一张图代替编号清单，编号写在图里。
- `country_map.py`：主菜单「地図」`0x080190DC` 的全国地图，100 列、28 行：43 座城按 `0x0821C724` 的坐标（`+0x1A` 东西、`+0x1B` 南北）摆放，相碰的标签挪到最近的空位。
- `recorded_games.py`：整局记录的三张表 `recorded_games*.csv`；只供各审计和写表的 `gba_build_recorded_games.py` 使用。
- `strategy_comparison.py`：逐主角、逐难度、逐模式地玩完整局并比较策略；用法见 [`STRATEGY_COMPARISON.md`](../checks/docs/STRATEGY_COMPARISON.md)。
- `csv_game_data.py`：读 `texts/` 的译名、译文和事件表，与 `game_data/` 的日文合起来，交出武将、城市的名字和译文。
- `profile_runtime.py`：人物记录 `0x082095C0` 与 `0x02019A74` 的格式，以及 ROM 文字的解码 `decode_gba_cp932_text`。
- `officer_runtime.py`：武将名单的排序 `0x0800BAD0`、`0x0800BC80`。

电脑势力的城市命令、外交、目标、同盟和战争发起都在 `commands.py`，整回合由 `commands._gba_open_actor_0801a11c` 按 ROM 执行。

每个 ROM 函数在 `game/` 里只有一份函数体，参数是 state 与 ROM 的寄存器；名字以它的地址结尾，不以地址结尾的在说明里写出地址。带同一地址的几个名字是头与体、选择与执行、询问与续行，
或同一张表的名字与文本，不重复同一段计算。

### `dev/checks/auto_player_*.py`

项目自建的外部自动玩家，不是 GBA COM。它代替玩家按键，信息边界是 player-visible。

| 模块 | 责任 |
|---|---|
| `auto_player_strategy.py` | `NativeGame` 从开局菜单起玩 `run_game.py` 的新游戏，按提问口回答；`Keys` 把一条命令变成菜单行和答案；`FastUnifyPlayer` 每月执行策划模块给出的命令 |
| `auto_player_sight.py` | 唯一读取游戏状态的模块：把玩家页面上看得到的内容变成 `World` |
| `auto_player_values.py` | `World`、`City`、`Officer`、`Question` 等值，以及未知值 `UNKNOWN` |
| `auto_player_plan.py` | 每月的次序和诊断记录 |
| `auto_player_army.py` | 编成，以及命令执行中和战斗中的全部回答；自己的部队用 ROM 的委任（`0x0804B586`、`0x0804B4BC`、`0x0804B50A`）交给电脑 |
| `auto_player_route.py`、`auto_player_war.py`、`auto_player_supply.py`、`auto_player_home.py`、`auto_player_people.py`、`auto_player_talks.py` | 目标城与集结城；出兵与防御；补给与轮换；内政、徵兵、训练和兵器；人事；外交 |

### 标题与开局模块

| 模块 | ROM 入口 | 责任 | 被谁调用 |
|---|---|---|---|
| `new_game.py` | `0x08089820` | 剧本、君主与新君主（城、配下）、四个选项、确认、开局写入；`new_game_08089820(state)` 把选定的剧本写进标题背后的内存，回到标题时返回 `False` | `game_loop._new_game_08089c8e`；`auto_player_strategy.NativeGame` 只用其中的 `set_up_080898a2` |
| `registered_officers.py` | `0x0808458C` | 登録武将编辑器：新建、修改、全部清除、写第二存储区；名字和读音只接受 ROM 键盘能打出的字 | `game_loop._registered_officers_0808458c`；`new_game.py` 用它的选人、确认和档案函数 |
| `cartridge_save.py` | `0x08075214`、`0x080755CC`、`0x080751AC`、`0x08075540` | 卡带的两个存储区，标题的内存 | `game_loop`、`registered_officers.py`、`new_game.py` |
| `system_menu.py` | `0x080760F8`、`0x08089CBE`、`0x08018F74` | 機能菜单、标题的ロード、电脑回合中的接管 | `game_loop`、`commands` 的命令分派、`battle_player.py` |

提问都经 `commands.gba_player_console`。名字、读音、能力分配和头像各是一个问题，光标在等待时消耗的随机数不计。

### 月末与事件模块

从标题开的新游戏由 `commands._gba_post_turn_0807f508` 执行月末，季度根、一月根和每月固定尾都在 ROM 的位置上抽数：

| 模块 | ROM 入口 | 责任 | 被谁调用 |
|---|---|---|---|
| `month_events.py` | `0x0807EFDC` | 每月固定尾的特殊事件：日期门、人物条件、场景的句子与等待、提问和写回；入口 `special_events` | `commands` 的月末流程 |
| `roving.py` | `0x0801A508`、`0x08052618`、`0x08051AB0`、`0x08050F84`、`0x080518F8`、`0x08051F80` | 没有城市的势力：玩家的菜单、电脑的一个月、行军与途中事件、守军、旗揚げ；`COMMANDS_081F8FE4` 是菜单的命令表 | `commands._gba_force_menu_0801a508`、电脑势力的月循环 |

没有城市的势力和月末事件的规则、公式与抽数见技术事实源的对应章节。

### 增强版模块

威力加强版独有的规则不写进 ROM 函数，各在自己的模块里；`GameState.expansion` 为假时，除单挑决战外都不进入。规则、条件和与威力加强版的差别见 [`EXPANSION.md`](EXPANSION.md)。

| 模块 | 责任 | 被谁调用 |
|---|---|---|
| `expansion_data.py` | 读 `game/expansion/`；按剧本号给出的几个数（`of_scenario`） | 其余各增强版模块、`scenario_data`、`structures`、`commands` |
| `expansion_events.py` | 每月的历史事件 `month_events_o2_6812`，继承人 `new_ruler_o2_705c` | `commands` 的月末流程和继承 |
| `expansion_people.py` | 水浒武将：选新君主和配下、登场 | `new_game.py` |
| `expansion_editing.py` | `機能` 的「修改档案」 | `system_menu.py` |
| `expansion_combat.py` | 单挑时黃忠和李逵的武力，标题单挑中胜者的话 | `battle_contact.py`、`expansion_duels.py` |
| `expansion_duels.py` | 标题的单挑决战，在自己的一份内存里进行 | `game_loop.py` |

### 战斗模块

- `battle_data.py`：战场的地形三层、背景格子和固定的表。
- `battle_records.py`：部队记录 `0x0805A68C`、城工作块 `0x0200F3EC`、战斗工作块 `0x0200F450` 与地图格子的读写，各模块共用。部队就是首位武将的编号，没有另外的部队对象。
- `battle_terrain.py`：地形的移动代价和两格的距离。
- `battle_init.py`：部队图和光标的工作块 `0x020221FC`；不决定战斗中的任何事。
- `battle_route.py`：一格的六个邻格、方向和打乱的方向。
- `battle_move.py`：能走到的格子 `0x0802E7E4`、每一步、桥。
- `battle_contact.py`：各种攻击、接触、城门、落坑、修门和一騎討。
- `battle_loop.py`：战场外层循环 `0x0804CD3C`、天候与火、电脑部队的决定。

玩家战争和有人类势力参加的地图战斗由下列模块执行。它们直接读写工作块（`0x0200F3EC`、`0x0200F450`、`0x02013A88`、`0x020159C8`），
双方共用同一实现。凡是需要人类回答的地方都在 ROM 提问处经 `commands.gba_player_console` 取得答案，
没有控制台时抛出带地址的停点，不代答。

| 模块 | ROM 入口 | 责任 | 被谁调用 | 向下调用 |
|---|---|---|---|---|
| `war_command.py` | `0x08093C08`、`0x080934EC`、`0x08093388` | 玩家 `戦争` 命令、进言、发动 | `commands`（命令菜单；评定会议 `0x0808F1D8` 只用发动） | `army_editor`；`commands` 的出城、扣库存、守方编成 |
| `army_editor.py` | `0x080B8E10` | 编成 editor 的选将、兵数兵科、確認和返回值 | `war_command`；`commands`（会议、守方、四种援军）；`battle_opening`（入城与出陣编成） | `commands` 的提问函数 |
| `battle_scene.py` | `0x0807F1A4`、`0x0807F038`、`0x0804D1D4` | 写战斗开始时的工作字，跑完一场战斗，再进入战后 `0x0808DB50` | `commands`：玩家发动 `0x5000`、电脑发动 `0x6000`、月末续战 `0x7000` | `battle_opening`、`battle_loop` |
| `battle_opening.py` | `0x0804AA38`、`0x0804A894`、`0x0804BAC4` | 布阵、落穴、柴草、探索、攻城兵器、入城、出陣 | `battle_scene`；`battle_loop`（入城）；`battle_player`（出陣） | `army_editor`、`battle_player.ask_cell_080bc7cc` |
| `battle_player.py` | `0x0804C8CC`、`0x0804C3FC`、`0x0803090C` | 人类一方的回合：选部队、菜单、逐格移动、情報、委任、終了 | `battle_loop` 外层循环；返回 0 时由电脑 runner `0x08023780` 走委任的部队 | `battle_orders`、`battle_ending`、`battle_opening` |
| `battle_orders.py` | `0x0802C85C`、`0x0802B3B8`、`0x0802BF6C`、`0x08056C84` 等 | 对敌菜单、一騎、城門、消火、寝返り、説得、挑発、修理、九种计略 | `battle_player`；`battle_loop`、`battle_contact` 的电脑一方 | `battle_contact`、`battle_units`、`battle_ending` |
| `battle_units.py` | `0x0805E788`、`0x0805F198`、`0x0805DAC4` | 部队被擒或战死、兵与粮的去向、继任；部队在地图上的标记 `unit_marks` 和在战报里的称呼 `unit_name` | `battle_loop`、`battle_orders`、`commands` | `battle_ending` |
| `battle_ending.py` | `0x08058EE8`、`0x0805A528`、`0x0804D124`、`0x080506E4`、`0x0804CE8C`、`0x0804CEB4` | 退却、停戦、攻城判定、破门后的決戦与代表战、结果句、无结果 | `battle_loop`、`battle_player`、`battle_units`、`battle_orders`、`commands` | `battle_contact`、`battle_move` |

### 审计模块

`dev/checks/` 里的审计程序（文件名以 _audit 结尾）可单独运行，不被游戏导入。`battle_rom_cases_audit.py` 复用 `battle_gameplay_audit.py` 的夹具，把玩家战争路径的函数与 ROM 函数的执行记录
逐例比较；`new_game_audit.py` 在 `game_loop.SangokushiGame` 的标题上重放录下的会话，检查 `new_game.py`、`registered_officers.py`、`cartridge_save.py` 和登録武将的一月登场；`branch_cases_audit.py` 从 `branch_cases.jsonl` 的文字配方建立状态，把规则函数的各个分支与 ROM 的执行记录比较，`branch_cases_questions.csv` 给出每次提问时工作内存的校验值，`inner_calls.py` 记下用例途中的调用，与 `branch_calls.csv` 比较；`rule_sweep_audit.py` 在抽出来的国家和战场上把单个规则函数与 `rule_sweep.csv` 中 ROM 函数的记录比较；`rule_numbers_audit.py` 不执行规则，把各规则模块源码中的数与 `rom_numbers.csv` 中 ROM 函数代码里的数比较；`player_months_audit.py` 用 `life_cases_audit.play` 重玩 `player_months.csv` 中玩家下过命令的整月，两者提问的文字、数量的限和名单与 `question_words.csv` 比较；`real_machine_audit.py` 用 `real_machine_games.csv` 中的回答从标题重玩真机上玩过的整局，逐处比较抽数、种子、内存和存档；
`recorded_games_audit.py` 从标题重玩 `recorded_games.csv` 的整局。`console_memory.py` 列出工作内存里不与 ROM 比较的各段（`LEFT_OUT`，每段写明理由），
这些程序都用它比较其余的全部字节。`memory_audit.py` 证明没有哪个值存在内存之外；`open_surface_audit.py` 从源码里找出每处停止、拒绝和 `except`，与 `dev/checks/docs/` 的五张表双向比较。
`typed_command_line.py` 供其中两个程序（`new_game_audit.py`、`recorded_games_audit.py`）使用：它把录下的回答当作按键交给 `game_loop` 的提问方法，
取回印出的文字。`screen_samples.py` 按名称执行各审计的单个用例，并记下它经过的函数，`panel_text_audit.py` 用它检查 `docs/ROM_SCREENS.csv` 和 `docs/ROM_SOUNDS.csv`。
其余程序的覆盖范围和运行方法见 `TESTING.md`。每个审计经 `audit_result.py` 结束：失败与缺少本地文件是两种结果，各有退出码；游戏模块不导入它。

### Save 与 RNG

- `localization.py`：玩家在标题「语言」选定的语言由 `choose_language` 立刻写进 `saves/settings.json`，`run_game._start_language` 在启动时读它；`--lang` 和环境变量 `ROTK4_LANG` 只管这一次启动，不写文件。
  文件里没有认得的语言时，说明该怎样改正，不启动。它不是游戏状态，不影响存档。
- `cartridge_save.py`：存档。一份 64 KiB flash 映像 `saves/sangokushi4.sav`，与原卡带逐字节同格式；十六段内存的地址和长度是其中的表 `SECTIONS`。
  `collect_08075214` 收集各段并写入，`read_main_0800085c` 读入并核对校验和与签名，`restore_080755cc` 把各段写回正在运行的内存。
- 增强版的一局在存档缓冲区 `0x8A14` 起另存 `structures.CHANGED_PEOPLE`（玩家改过的武将档案，内存 `0x02030000`）；其余的一局逐字节与原卡带相同。
- `rom_rng.py`：ROM 风格 RNG provider（`rom_rng.rng`）。游戏只有一个种子 `state.gba_rng_seed_word_020111bc`：地图战斗期间 `battle_scene` 以 `rng.follow(state)` 让 provider 直接读写该字。
- 读档时存档以外的内存保持不变，`PROGRESS` 里的名字除 `cartridge_save._STAYS` 所列的一个外全部清除。随后由 `0x0807F444` 按阶段字从战略、战斗或月末接着走。
- `copy.copy`、`copy.deepcopy` 和 `pickle` 复制 `0x40000` 字节和 `PROGRESS`；记录和战斗的对象在新状态上重新建立。
- 日期只有一份：`state.gba_scenario_header_raw`（`0x0201345C`）。`state.current_year` 和 `state.current_month` 是它的只读视图。

### 文本与 localization

- `localization.py`：runtime 语言选择和玩家文本。`t()` 取我们自己的文字，`rom_text()` 把 ROM 的日文句子换成所选语言；缺少键、语言或译文时抛出异常，不改用别的语言，也不改写已经成句的文字。
  玩家起的名字不翻译：`rom_text()` 先把句中标为 `typed` 的名字各换成一个私用字符，译出句子后再放回原样，所以名字与武将、都市、宝物或游戏的词相同也不会被译成那个词。
- `reference_text.py` 与 CSV 文本：source/reference mapping。
- `rom_text.py`：`RomText` 是带来源的字符串，`RomBytes` 是带地址的字节。`rom_tables.cstring` 读出的句子、消息引擎的句子和填入的姓名都保留来源；内容与普通字符串相同，规则不读取来源。
  姓名的来源（`Piece`）用 `typed` 区分玩家起的名字与游戏里的武将：档案号（runtime-A `+0x12`）在 `0x1CE..0x23A` 的是登録武将（`Officer.is_registered`），它的名字由 `0x08086480` 作为 1 到 4 个字的一项输入，没有分开的姓和名。
  显示姓名的每一处，句子、面板、名单、提问、地图和日志，都从 `name_text` 取得带来源的名字；用 `%`、`form_text`、`panel_text` 和 `join_texts` 连接时来源保留，f 字符串和 `str.join` 会丢掉来源。
  卡带的存档卡片只有字节，由 `system_menu` 按存档里的武将号判断。
- `play_log.py`：玩家日志。`record_of` 由来源和 `event_texts.csv`、`event_messages.csv` 生成 record，`render` 从 record 生成任一语言的文字，`PlayLog` 写文件，`report` 生成可读报告；`shown_lines` 是上次提问以来显示的句子。
  `game_loop` 和 `NativeGame` 在显示句子和取得回答处各调用一次，没有日志时不做任何事。要求见 `LOGGING_REQUIREMENTS.md`。
- 内部诊断地址和 Python 字段名不得泄漏到正常玩家输出。

## 数据布局

游戏只读 `game/` 里的三个目录，都是 CSV 文本。

`game_data/`，由玩家的 GBA 文件在本机生成，不在仓库里：

- `scenarios.csv`：六个剧本头。
- `scenarios/`：逐剧本 city、force、officer 的 ROM 记录。
- `static_cities.csv`：城市的名字、相邻城和坐标；坐标也用来画全国地图。
- `profiles.csv`：462 份武将资料。
- `battle_terrain_layers.csv`：战场地图 layer。
- `rom_tables/`：规则按 ROM 地址读取的句子、指针、数值表、消息 bank 和战场背景的格子编号。
- `manifest.json`：每个文件写出时的大小和哈希。游戏不比较它们，`csv_game_data_audit.py` 比较。

`texts/`，在仓库里：

- `ui_text.csv`：项目自建界面文本，唯一来源。
- `game_text.csv`：按编号引用的 ROM 句子的译文；日文按地址从 `game_data/` 取。
- `people_names.csv`、`city_names.csv`：武将和城市的译名。
- `event_texts.csv`、`event_messages.csv`：每个 ROM 文字和消息的事件族、角色和结果，由 `gba_build_event_text_table.py` 写出。

`expansion/`，在仓库里：增强版模式的剧本、人物和句子，来自威力加强版，由 `dos_export_expansion.py` 写出。

每个文件的 ROM 地址见 `game/README.txt`。
不得用二进制 runtime table 作为捷径。

## 状态

`GameState.memory` 是 EWRAM `0x02000000..0x0203FFFF` 的 `0x40000` 字节。游戏的每个值只在这一处，没有第二份，也就没有同步步骤：

- 类的属性按偏移和宽度读写内存；`gba_…_raw` 是同一段字节的整块读写。两个名字可以指同一处，写其中一个，另一个立刻看到。
- 整块写入必须是表里的长度，否则抛出带地址的 `ValueError`，不补零。
- 「空值」一栏的哨兵读作 `-1`；写入 `-1` 时内存得到该哨兵。
- 按地址读写用 `state.read(地址, 长度)` 和 `state.write(地址, 字节)`。
- 记录和工作块总在内存里：按编号读一个字段的函数只返回值，没有“缺少该块”的停止。表外的编号照 ROM 处理：`0x080067C4`（武将 0 和 400 以上）、
  `0x08060978`（势力 24 以上）、`0x080A8188`（城 42 以上）取第一条记录；`0x0805A68C` 不检查编号，照算地址，EWRAM 每 `0x40000` 字节重复一次。
  `GameState.officer_at(编号)` 给出 ROM 在那个编号处看到的武将。
- `structures.SHOWN` 列出只由画面代码写的几段内存，命令行不画，所以里面没有 ROM 的内容。规则算出的地址落在那里时，`GameState.known(地址)` 以该地址停止。
- 规则留下的工作内存（名单、标记、分数、路线、编辑器的表单）都写在 ROM 写的地方；`console_memory.LEFT_OUT` 以外的每个字节在提问处、月末和战斗后与 ROM 相同。
- 开机时 `0x080000C0 -> 0x0807F55C -> 0x0800020C` 清零全部 EWRAM，各子系统随后写自己的初值；`scenario_data.power_on_0800020c` 执行同样的步骤。
- `state.battle` 在地图战斗进行时是 `BattleState`，否则为 `None`。它只是内存的另一组名字；工作块在战斗之前和之后都留在内存。
- 战场模板的图形资源解压到 `0x02030000`、经 `0x080BAEFC` 上传到 VRAM，不是 `0x020221FC` 的来源。

### 记录

| 类 | 记录 | 首地址 | 条数 | 每条 |
|---|---|---|---|---|
| `Officer` | runtime-A | `0x02013A88` | 400，编号 `1..400` | `0x14` |
| `Officer` | runtime-B | `0x020159C8` | 400，编号 `1..400` | `0x1C` |
| `City` | 城 | `0x02018588` | 43，编号 `0..42` | `0x5C` |
| `Force` | 势力 | `0x020194FC` | 25，编号 `0..24`，其中 `21..24` 是四个部族 | `0x38` |
| `Officer` | 新君主和登録武将的档案，编号 `0x1CE..0x23A` | `0x02019A74` | 108 | `0x24` |
| `Officer` | 卡带里的档案，编号 `0..0x1CD`，只读 | `0x082095C0` | 462 | `0x24` |
| `City` | 卡带里的城市行，只读 | `0x0821C724` | 43 | `0x20` |

### 字段总表

地址写成「首地址 +偏移」的是记录里的字段，第 `n` 条记录在首地址加 `n` 倍的每条长度处（武将用编号减一）。
这张表与 `structures.py` 的字段表逐行相同，由 `gba_strict_verify.py` 比较。
没有规则按名字读写的字节不在表里，规则按偏移读它们；记录的全部布局见技术文档。

| 类 | 字段 | 地址 | 宽度 | 空值 |
|---|---|---|---|---|
| `Officer` | `gba_runtime_a_next_officer_id` | `0x02013A88 +0x00` | 2 | `FFFF` |
| `Officer` | `item_bits_04` | `0x02013A88 +0x04` | 4 |  |
| `Officer` | `loyalty` | `0x02013A88 +0x08` | 1 |  |
| `Officer` | `city_id` | `0x02013A88 +0x09` | 1 | `FF` |
| `Officer` | `force_id` | `0x02013A88 +0x0A` | 1 | `FF` |
| `Officer` | `gba_runtime_a_capability_flags` | `0x02013A88 +0x0C` | 4 |  |
| `Officer` | `item_flags` | `0x02013A88 +0x10` | 2 |  |
| `Officer` | `gba_profile_index` | `0x02013A88 +0x12` | 2 | `FFFF` |
| `Officer` | `status_b03` | `0x020159C8 +0x03` | 1 |  |
| `Officer` | `assigned_area_id` | `0x020159C8 +0x05` | 1 | `FF` |
| `Officer` | `battle_side_cost_byte` | `0x020159C8 +0x07` | 1 |  |
| `Officer` | `runtime_flags` | `0x020159C8 +0x08` | 2 |  |
| `Officer` | `battle_runtime_x` | `0x020159C8 +0x0A` | 1 |  |
| `Officer` | `battle_runtime_y` | `0x020159C8 +0x0B` | 1 |  |
| `Officer` | `battle_runtime_mode_next_officer_id` | `0x020159C8 +0x0C` | 2 | `FFFF` |
| `Officer` | `linked_next_officer_id` | `0x020159C8 +0x0E` | 2 | `FFFF` |
| `Officer` | `battle_runtime_b12` | `0x020159C8 +0x12` | 2 | `FFFF` |
| `Officer` | `battle_runtime_b14` | `0x020159C8 +0x14` | 1 |  |
| `Officer` | `battle_runtime_b15` | `0x020159C8 +0x15` | 1 |  |
| `Officer` | `battle_runtime_b16` | `0x020159C8 +0x16` | 1 |  |
| `Officer` | `battle_runtime_b17` | `0x020159C8 +0x17` | 1 |  |
| `Officer` | `battle_runtime_b18` | `0x020159C8 +0x18` | 1 |  |
| `Officer` | `battle_runtime_flags1a` | `0x020159C8 +0x1A` | 2 |  |
| `City` | `next_owned_city_id` | `0x02018588 +0x00` | 1 | `FF` |
| `City` | `head_owned_officer_id` | `0x02018588 +0x02` | 2 | `FFFF` |
| `City` | `head_slot5_ff_officer_id` | `0x02018588 +0x04` | 2 | `FFFF` |
| `City` | `head_slot6_ff_officer_id` | `0x02018588 +0x06` | 2 | `FFFF` |
| `City` | `head_captive_officer_id` | `0x02018588 +0x08` | 2 | `FFFF` |
| `City` | `frontier_tribe_slot_link_id` | `0x02018588 +0x0A` | 2 | `FFFF` |
| `City` | `city_military_advisor_cache_id` | `0x02018588 +0x0C` | 2 | `FFFF` |
| `City` | `city_civil_officer_cache_id` | `0x02018588 +0x0E` | 2 | `FFFF` |
| `City` | `population` | `0x02018588 +0x10` | 2 |  |
| `City` | `gold` | `0x02018588 +0x12` | 2 |  |
| `City` | `food` | `0x02018588 +0x14` | 2 |  |
| `City` | `draft_pool` | `0x02018588 +0x16` | 2 |  |
| `City` | `force_id` | `0x02018588 +0x18` | 1 | `FF` |
| `City` | `development` | `0x02018588 +0x19` | 1 |  |
| `City` | `flood_control` | `0x02018588 +0x1A` | 1 |  |
| `City` | `commerce` | `0x02018588 +0x1B` | 1 |  |
| `City` | `tech` | `0x02018588 +0x1C` | 1 |  |
| `City` | `loyalty_people` | `0x02018588 +0x1E` | 1 |  |
| `City` | `toboku` | `0x02018588 +0x1F` | 1 |  |
| `City` | `sanzoku` | `0x02018588 +0x20` | 1 |  |
| `City` | `crossbows` | `0x02018588 +0x22` | 2 |  |
| `City` | `strong_crossbows` | `0x02018588 +0x24` | 2 |  |
| `City` | `horses` | `0x02018588 +0x26` | 2 |  |
| `City` | `auto_crossbows` | `0x02018588 +0x28` | 2 |  |
| `City` | `catapults` | `0x02018588 +0x2A` | 1 |  |
| `City` | `battering_rams` | `0x02018588 +0x2B` | 1 |  |
| `City` | `rice_sell_rate` | `0x02018588 +0x2C` | 1 |  |
| `City` | `manufacture_count` | `0x02018588 +0x4A` | 2 |  |
| `City` | `merchant_bits` | `0x02018588 +0x56` | 2 |  |
| `City` | `runtime_flags_58` | `0x02018588 +0x58` | 2 |  |
| `Force` | `head_officer_id` | `0x020194FC +0x00` | 2 | `FFFF` |
| `Force` | `head_city_id` | `0x020194FC +0x02` | 1 | `FF` |
| `Force` | `com_alliance_target_force_slot` | `0x020194FC +0x08` | 1 | `FF` |
| `Force` | `com_attack_target_force_slot` | `0x020194FC +0x09` | 1 | `FF` |
| `Force` | `force_composite_summary` | `0x020194FC +0x0C` | 2 |  |
| `Force` | `target_force_slot` | `0x020194FC +0x23` | 1 | `FF` |
| `Force` | `target_city_id` | `0x020194FC +0x24` | 1 | `FF` |
| `Force` | `wandering_pending_city_id` | `0x020194FC +0x2A` | 1 | `FF` |
| `GameState` | `gba_save_work_02000850_raw` | `0x02000850` | `0xB000` |  |
| `GameState` | `gba_save_work_0200b850_raw` | `0x0200B850` | `0x2000` |  |
| `GameState` | `gba_centered_name_buffer_0200df38` | `0x0200DF38` | `0x9` |  |
| `GameState` | `gba_score_work_0200df44_raw` | `0x0200DF44` | `0x324` |  |
| `GameState` | `gba_city_report_shared_gate_counter_0200e268` | `0x0200E268` | 2 |  |
| `GameState` | `gba_byte_0200e26c` | `0x0200E26C` | 1 |  |
| `GameState` | `gba_half_0200e26e` | `0x0200E26E` | 2 |  |
| `GameState` | `gba_half_0200e270` | `0x0200E270` | 2 |  |
| `GameState` | `gba_half_0200e272` | `0x0200E272` | 2 |  |
| `GameState` | `gba_half_0200e274` | `0x0200E274` | 2 |  |
| `GameState` | `gba_half_0200e276` | `0x0200E276` | 2 |  |
| `GameState` | `gba_present_shared_record_table_0200e278_raw` | `0x0200E278` | `0x60` |  |
| `GameState` | `gba_city_policy_work_0200e2d8_raw` | `0x0200E2D8` | `0x5B6` |  |
| `GameState` | `gba_city_report_value_work_0200e890_raw` | `0x0200E890` | `0x204` |  |
| `GameState` | `gba_diplomacy_scratch_0200ea94_raw` | `0x0200EA94` | `0x29` |  |
| `GameState` | `gba_menu_packet_0200eac0_raw` | `0x0200EAC0` | `0x14` |  |
| `GameState` | `gba_word_0200ead4` | `0x0200EAD4` | 4 |  |
| `GameState` | `gba_half_0200eb08` | `0x0200EB08` | 2 |  |
| `GameState` | `gba_half_0200eb10` | `0x0200EB10` | 2 |  |
| `GameState` | `gba_half_0200eb12` | `0x0200EB12` | 2 |  |
| `GameState` | `gba_busy_marks_0200eb7c_raw` | `0x0200EB7C` | `0x4` |  |
| `GameState` | `gba_current_city_work_raw` | `0x0200F3EC` | `0x64` |  |
| `GameState` | `gba_current_battle_work_raw` | `0x0200F450` | `0x1F8` |  |
| `GameState` | `gba_terrain_low_0200f648` | `0x0200F648` | `0xDC` |  |
| `GameState` | `gba_work_0200f724_raw` | `0x0200F724` | `0x7` |  |
| `GameState` | `gba_city_summary_cache_0200f72c_raw` | `0x0200F72C` | `0x158` |  |
| `GameState` | `gba_terrain_high_0200f884` | `0x0200F884` | `0xDC` |  |
| `GameState` | `gba_terrain_raw_0200f960` | `0x0200F960` | `0xDC` |  |
| `GameState` | `battle_action_gate_0200fd20` | `0x0200FD20` | 2 |  |
| `GameState` | `gba_half_0200fd28` | `0x0200FD28` | 2 |  |
| `GameState` | `gba_half_0200fd60` | `0x0200FD60` | 2 |  |
| `GameState` | `gba_policy_struct_0200fde0_raw` | `0x0200FDE0` | `0x1C` |  |
| `GameState` | `gba_policy_buffer_0200fe00_raw` | `0x0200FE00` | `0x8C` |  |
| `GameState` | `gba_force_summary_table_0200fe8c_raw` | `0x0200FE8C` | `0x190` |  |
| `GameState` | `gba_half_020101b0` | `0x020101B0` | 2 |  |
| `GameState` | `gba_half_020101b4` | `0x020101B4` | 2 |  |
| `GameState` | `gba_strategic_com_current_city_byte_020101b8` | `0x020101B8` | 1 |  |
| `GameState` | `gba_half_0201059a` | `0x0201059A` | 2 |  |
| `GameState` | `gba_text_work_0201059c_raw` | `0x0201059C` | `0x100` |  |
| `GameState` | `gba_strategic_com_current_force_byte_0201069c` | `0x0201069C` | 1 |  |
| `GameState` | `gba_global_0201069e` | `0x0201069E` | 2 |  |
| `GameState` | `gba_byte_020106a0` | `0x020106A0` | 1 |  |
| `GameState` | `gba_half_020106a2` | `0x020106A2` | 2 |  |
| `GameState` | `gba_word_020106a4` | `0x020106A4` | 4 |  |
| `GameState` | `gba_candidate_list_020106a8_raw` | `0x020106A8` | `0x322` |  |
| `GameState` | `gba_sortie_target_list_020109ca_raw` | `0x020109CA` | `0x2C` |  |
| `GameState` | `gba_selection_buffer_020109f6_raw` | `0x020109F6` | `0x1A`，从头写入 |  |
| `GameState` | `gba_marker_buffer_02010a10` | `0x02010A10` | `0x191` |  |
| `GameState` | `gba_half_02010bce` | `0x02010BCE` | 2 |  |
| `GameState` | `gba_half_02010bd0` | `0x02010BD0` | 2 |  |
| `GameState` | `gba_scene_word_02010bd2` | `0x02010BD2` | 2 |  |
| `GameState` | `gba_scene_word_02010bd4` | `0x02010BD4` | 2 |  |
| `GameState` | `gba_half_02010bd6` | `0x02010BD6` | 2 |  |
| `GameState` | `gba_force_contact_matrix_02010bd8_raw` | `0x02010BD8` | `0x1B9` |  |
| `GameState` | `gba_profile_tile_load_control_02010da4` | `0x02010DA4` | 2 |  |
| `GameState` | `gba_strategic_com_ui_flag_02010daa` | `0x02010DAA` | 2 |  |
| `GameState` | `gba_strategic_com_coord_x_020110fa` | `0x020110FA` | 2 |  |
| `GameState` | `gba_strategic_com_coord_y_020110fc` | `0x020110FC` | 2 |  |
| `GameState` | `gba_rng_seed_word_020111bc` | `0x020111BC` | 4 |  |
| `GameState` | `gba_half_02011248` | `0x02011248` | 2 |  |
| `GameState` | `gba_format_arg_block_02013370_raw` | `0x02013370` | `0x14` |  |
| `GameState` | `gba_format_city_block_02013384_raw` | `0x02013384` | `0x4` |  |
| `GameState` | `gba_city_policy_city_020133a8` | `0x020133A8` | 1 |  |
| `GameState` | `gba_city_policy_gold_020133aa` | `0x020133AA` | 2 |  |
| `GameState` | `gba_city_policy_officers_020133b0` | `0x020133B0` | 8 × 2 |  |
| `GameState` | `gba_city_policy_invest_020133c0` | `0x020133C0` | 4 × 2 |  |
| `GameState` | `gba_policy_descriptor_020133f4` | `0x020133F4` | 4 |  |
| `GameState` | `gba_text_packet_raw_020133fc` | `0x020133FC` | `0x4` |  |
| `GameState` | `gba_scenario_header_raw` | `0x0201345C` | `0xA4` |  |
| `GameState` | `gba_half_table_02013468_raw` | `0x02013468` | `0x80`，从头写入 |  |
| `GameState` | `gba_global_02013500_raw` | `0x02013500` | `0x588` |  |
| `GameState` | `runtime_flags_02013500` | `0x02013500` | 4 |  |
| `GameState` | `gba_half_02013a80` | `0x02013A80` | 2 |  |
| `GameState` | `gba_officer_runtime_a_table_raw` | `0x02013A88` | `0x1F40` |  |
| `GameState` | `gba_officer_runtime_b_table_raw` | `0x020159C8` | `0x2BC0` |  |
| `GameState` | `gba_city_runtime_table_raw` | `0x02018588` | `0xF74` |  |
| `GameState` | `gba_force_runtime_table_raw` | `0x020194FC` | `0x578` |  |
| `GameState` | `gba_custom_profile_table_raw` | `0x02019A74` | `0xF30` |  |
| `GameState` | `gba_last_per_city_work_table_raw` | `0x0201A9A4` | `0x10CC` |  |
| `GameState` | `gba_work_0201ba70_raw` | `0x0201BA70` | `0x97` |  |
| `GameState` | `gba_work_0201bb07_raw` | `0x0201BB07` | `0x10` |  |
| `GameState` | `gba_work_0201bb17_raw` | `0x0201BB17` | `0x8` |  |
| `GameState` | `gba_registered_words_0201bb20_raw` | `0x0201BB20` | `0x1B0` |  |
| `GameState` | `gba_registered_halves_0201bcd0_raw` | `0x0201BCD0` | `0xD8` |  |
| `GameState` | `gba_work_0201bdd0_raw` | `0x0201BDD0` | `0x24` |  |
| `GameState` | `gba_byte_0201c150` | `0x0201C150` | 1 |  |
| `GameState` | `gba_byte_0201c188` | `0x0201C188` | 1 |  |
| `GameState` | `gba_byte_0201c189` | `0x0201C189` | 1 |  |
| `GameState` | `gba_byte_0201c18a` | `0x0201C18A` | 1 |  |
| `GameState` | `gba_half_0201c18c` | `0x0201C18C` | 2 |  |
| `GameState` | `gba_option_bytes_0201c190` | `0x0201C190` | `0x4` |  |
| `GameState` | `gba_half_0201c1f8` | `0x0201C1F8` | 2 |  |
| `GameState` | `gba_half_0201c1fa` | `0x0201C1FA` | 2 |  |
| `GameState` | `gba_byte_0201c1fc` | `0x0201C1FC` | 1 |  |
| `GameState` | `gba_byte_0201c1fd` | `0x0201C1FD` | 1 |  |
| `GameState` | `gba_byte_0201c1fe` | `0x0201C1FE` | 1 |  |
| `GameState` | `gba_byte_0201c1ff` | `0x0201C1FF` | 1 |  |
| `GameState` | `gba_byte_0201c200` | `0x0201C200` | 1 |  |
| `GameState` | `gba_byte_0201c201` | `0x0201C201` | 1 |  |
| `GameState` | `gba_bytes_0201c202` | `0x0201C202` | `0x6` |  |
| `GameState` | `gba_half_0201c220` | `0x0201C220` | 2 |  |
| `GameState` | `gba_byte_0201c222` | `0x0201C222` | 1 |  |
| `GameState` | `gba_half_0201c224` | `0x0201C224` | 2 |  |
| `GameState` | `gba_byte_0201c246` | `0x0201C246` | 1 |  |
| `GameState` | `gba_byte_0201c247` | `0x0201C247` | 1 |  |
| `GameState` | `gba_byte_0201c248` | `0x0201C248` | 1 |  |
| `GameState` | `gba_menu_packet_0201c3e0_raw` | `0x0201C3E0` | `0x14` |  |
| `GameState` | `gba_word_0201c3f4` | `0x0201C3F4` | 4 |  |
| `GameState` | `gba_strategy_apply_packet_0201c3f8` | `0x0201C3F8` | `0x8` |  |
| `GameState` | `gba_byte_0201c448` | `0x0201C448` | 1 |  |
| `GameState` | `gba_city_report_cache_0201c44c_raw` | `0x0201C44C` | `0x2B0` |  |
| `GameState` | `gba_static_city_record_0201c708_raw` | `0x0201C708` | `0x56` |  |
| `GameState` | `gba_selector_object_0201c770_raw` | `0x0201C770` | `0x74` |  |
| `GameState` | `gba_half_0201c7e4` | `0x0201C7E4` | 2 |  |
| `GameState` | `gba_half_0201c7e6` | `0x0201C7E6` | 2 |  |
| `GameState` | `gba_half_0201c7e8` | `0x0201C7E8` | 2 |  |
| `GameState` | `gba_text_object_0201ce48_raw` | `0x0201CE48` | `0x26` |  |
| `GameState` | `gba_half_0201ce6c` | `0x0201CE6C` | 2 |  |
| `GameState` | `gba_half_0201ce6e` | `0x0201CE6E` | 2 |  |
| `GameState` | `gba_battle_scene_mode_0201ce70` | `0x0201CE70` | 2 |  |
| `GameState` | `gba_text_object_0202207c_raw` | `0x0202207C` | `0x24` |  |
| `GameState` | `gba_war_packet_020220e8_raw` | `0x020220E8` | `0x48` |  |
| `GameState` | `gba_formation_work_02022130_raw` | `0x02022130` | `0xC8` |  |
| `GameState` | `gba_selector_menu_020221c8_raw` | `0x020221C8` | `0x14` |  |
| `GameState` | `gba_word_020221dc` | `0x020221DC` | 4 |  |
| `GameState` | `gba_selector_menu_020221e0_raw` | `0x020221E0` | `0x14` |  |
| `GameState` | `gba_word_020221f4` | `0x020221F4` | 4 |  |
| `GameState` | `gba_half_020221f8` | `0x020221F8` | 2 |  |
| `GameState` | `gba_work_half_020221fa` | `0x020221FA` | 2 |  |
| `GameState` | `gba_work_object_0202261c_raw` | `0x0202261C` | `0x8` |  |
| `GameState` | `gba_half_0202263c` | `0x0202263C` | 2 |  |
| `GameState` | `gba_tile_map_02039bc0_raw` | `0x02039BC0` | `0xDC0` |  |
| `GameState` | `strength` | `0x0200EFB0` | 2 |  |
| `GameState` | `units` | `0x0200EFB2` | 2 |  |
| `GameState` | `enemies` | `0x0200EFB4` | 2 |  |
| `GameState` | `food` | `0x0200EFB6` | 1 |  |
| `GameState` | `enemy_food` | `0x0200EFB7` | 1 |  |
| `GameState` | `men` | `0x0200EFB8` | 2 |  |
| `GameState` | `share` | `0x0200EFBA` | 2 |  |
| `GameState` | `chief` | `0x0200EFBC` | 2 |  |
| `GameState` | `enemy_chief` | `0x0200EFBE` | 2 |  |
| `GameState` | `chief_rules` | `0x0200EFC0` | 2 |  |
| `GameState` | `besieged` | `0x0200EFC2` | 2 |  |
| `GameState` | `hungry` | `0x0200EFC4` | 2 |  |
| `BattleState` | `ai_best_score_0200efc8` | `0x0200EFC8` | 2 |  |
| `BattleState` | `ai_word_0200effa` | `0x0200EFFA` | 2 |  |
| `BattleState` | `ai_word_0200effc` | `0x0200EFFC` | 2 |  |
| `BattleState` | `ai_byte_0200effe` | `0x0200EFFE` | 1 |  |
| `BattleState` | `gba_route_work_raw` | `0x0200F03C` | `0x3B0` |  |
| `BattleState` | `route_score_grid` | `0x0200F03C` | 220 × 2 |  |
| `BattleState` | `route_projected_x_0200f206` | `0x0200F206` | 2 |  |
| `BattleState` | `route_projected_y_0200f208` | `0x0200F208` | 2 |  |
| `BattleState` | `gba_current_city_work_raw` | `0x0200F3EC` | `0x64` |  |
| `BattleState` | `terrain_map_class` | `0x0200F3F8` | 1 |  |
| `BattleState` | `weather` | `0x0200F3F9` | 1 |  |
| `BattleState` | `weather_lock_turns` | `0x0200F3FA` | 1 |  |
| `BattleState` | `wind_lock_turns` | `0x0200F3FB` | 1 |  |
| `BattleState` | `terrain_mode_flag` | `0x0200F3FC` | 1 |  |
| `BattleState` | `gate_state_0200f3ec11` | `0x0200F3FD` | 1 |  |
| `BattleState` | `battle_environment_flags_0200f3ec_12` | `0x0200F3FE` | 2 |  |
| `BattleState` | `battle_cell_bitmap` | `0x0200F432` | `0x1C` |  |
| `BattleState` | `gba_current_battle_work_raw` | `0x0200F450` | `0x1F8` |  |
| `BattleState` | `turn_number` | `0x0200F450` | 2 |  |
| `BattleState` | `current_mode_byte` | `0x0200F452` | 1 |  |
| `BattleState` | `wind_direction` | `0x0200F453` | 1 |  |
| `BattleState` | `wind_state` | `0x0200F454` | 1 |  |
| `BattleState` | `current_battle_city_id` | `0x0200F457` | 1 |  |
| `BattleState` | `terrain_low_layer` | `0x0200F648` | `0xDC` |  |
| `BattleState` | `gba_work_0200f724_raw` | `0x0200F724` | `0x7` |  |
| `BattleState` | `current_mode_order_index` | `0x0200F72B` | 1 |  |
| `BattleState` | `terrain_high_layer` | `0x0200F884` | `0xDC` |  |
| `BattleState` | `terrain_raw_layer` | `0x0200F960` | `0xDC` |  |
| `BattleState` | `current_selected_officer_id` | `0x0200FA3C` | 2 |  |
| `BattleState` | `duel_first_officer_0200fa3e` | `0x0200FA3E` | 2 |  |
| `BattleState` | `duel_second_officer_0200fa40` | `0x0200FA40` | 2 |  |
| `BattleState` | `ai_total_score_0200fa42` | `0x0200FA42` | 2 |  |
| `BattleState` | `selected_unit_overlay_latch_0200fb0c` | `0x0200FB0C` | 2 |  |
| `BattleState` | `selected_unit_overlay_latch_0200fb0e` | `0x0200FB0E` | 2 |  |
| `BattleState` | `battle_action_gate_0200fd20` | `0x0200FD20` | 2 |  |
| `BattleState` | `battle_template_init_block` | `0x020221FC` | `0x280` |  |

### 由内存算出的属性

| 类 | 属性 | 来自 |
|---|---|---|
| `Officer` | `gba_runtime_a_raw_record`、`gba_runtime_b_raw_record` | 该武将的整条 runtime-A、runtime-B 记录，可写 |
| `Officer` | `linked_root_officer_id` | runtime-B `+0x10`，2 字节，可写；`0` 和 `FFFF` 都读作 `-1` |
| `Officer` | `is_alive` | runtime-A `+0x10` 的位 `0..3` 不是 7 |
| `Officer` | `gba_profile_raw_record` | runtime-A `+0x12` 所指的档案，`0x24` 字节 |
| `Officer` | `is_registered` | runtime-A `+0x12` 在 `0x1CE..0x23A`：名字是玩家起的 |
| `Officer` | `profile_number`、`is_of_water_margin` | runtime-A `+0x12` 除去增强版的位 `0x800`；不小于 `0x400` 的是水浒武将 |
| `Officer` | `leadership`、`martial`、`intelligence`、`politics`、`charm` | 档案 `+0x1E..+0x22` |
| `Officer` | `name`、`name_chs`、`name_cht`、`name_ja`、`name_en` | 档案 `+0x00` 的名字；卡带人物的四种语言在 `profiles.csv` |
| `City` | `gba_runtime_raw_record` | 该城的整条记录，可写 |
| `City` | `name`、`name_chs`、`name_cht`、`name_ja`、`name_en` | 城市行 `+0x00` 的名字；译名在 `static_cities.csv` |
| `City` | `stationed_officers` | 城 `+0x02` 起沿 runtime-A `+0x00` 的链 |
| `City` | `policy_officers` | 城 `+0x3A`（8 × 2） |
| `City` | `x`、`y`、`static_neighbor_slots`、`connected_cities` | 城市行 `+0x1A`、`+0x1B`、`+0x0C`（6 字节）、`+0x0C`（14 字节里不是 `FF` 的） |
| `Force` | `gba_runtime_raw_record` | 该势力的整条记录，可写 |
| `Force` | `name`、`name_chs`、`name_cht`、`name_ja`、`name_en` | 君主的名字 |
| `Force` | `relation(对方)` | 势力 `+0x0E + 对方`，1 字节 |
| `Force` | `cities` | 势力 `+0x02` 起沿城 `+0x00` 的链 |
| `Force` | `officers` | runtime-A `+0x0A` 等于编号且 `+0x10` 的位 `0..3` 不大于 4 的武将 |
| `Force` | `ruler_id`、`is_alive` | 势力 `+0x00`（部族为 `-1`）；`+0x02` 或 `+0x2A` 不是 `FF` |
| `BattleState` | `direction_priority_atlas` | `0x0200EFD0`，7 × 6 字节，可写 |
| `GameState` | `current_year`、`current_month` | `0x0201345C`（2 字节）、`0x0201345E`（1 字节） |
| `GameState` | `scenario_id` | `0x02013505` 减一 |
| `GameState` | `expansion` | `0x02013A82` 的位 `0x8000`，可写；增强版模式 |

### 没有地址的名字

`structures.PROGRESS` 列出 Python 在提问与回答之间必须记住的位置：玩家选了什么、命令走到哪一步、哪句话已经说过。
它们在 ROM 里是栈和程序计数器，不进存档；开局和读档时 `cartridge_save.forget_progress` 清除它们，只留 `cartridge_save._STAYS` 的一个。
名字末尾是提问或命令的 ROM 地址；以工作内存地址结尾的名字不能列进来，那个位置就在 `GameState.memory` 里（`gba_strict_verify.py` 检查）。「答案」由控制台在提问时填写（`game_loop.py` 的提问表），命令读完后删去；其余名字由命令自己写。
没有问到的名字没有值。

| 命令 | 名字 | 记住什么 |
|---|---|---|
| 月循环 `0x0801A11C` | `gba_turn_resumed_0801a158` | 栈 `+0x30`：这个月是不是从存档接着走的 |
| 月循环 `0x0801A11C` | `gba_first_force_0801a17c` | 栈 `+0x34`：本月循环里还没有轮到过势力 |
| 月循环 `0x0801A11C` | `gba_turn_human_0801a21a` | 正在走的势力是不是人类势力 |
| 月循环 `0x0801A11C` | `gba_roving_open_0801994c` | 没有城市的势力正在走的菜单格子 |
| 月循环 `0x0801A11C` | `gba_start_confirm_080b156c` | 答案：新游戏的开始确认；没有问过时是 `None` |
| 主循环 `0x08019B4C` | `gba_command_loop_once_08019bdc` | 栈：循环是否已经走过第一圈 |
| 主循环 `0x08019B4C` | `gba_menu_choice_080c609c` | 答案：命令菜单的格子 |
| 主循环 `0x08019B4C` | `gba_submenu_choice_080c609c` | 答案：子菜单的格子 |
| 主循环 `0x08019B4C` | `gba_command_submenu_pending_08019850` | 哪个子菜单开着 |
| 主循环 `0x08019B4C` | `gba_map_city_picker_pending_080190dc` | 地图上的选城开着 |
| 主循环 `0x08019B4C` | `gba_map_city_choice_080190dc` | 答案：地图上选的城 |
| 主循环 `0x08019B4C` | `gba_map_city_report_080190dc` | 正在看哪座城的情报页（从地图进入） |
| 主循环 `0x08019B4C` | `gba_city_report_pending_08019d04` | 正在看哪座城的情报页（从命令菜单进入） |
| 主循环 `0x08019B4C` | `gba_council_pact_pending_0808f064` | 会议决定同盟、使者还在路上时，会议前的当前城 |
| 主循环 `0x08019B4C` | `gba_personnel_resume_code_08019e3a` | 人事命令接着走时的命令编号 |
| 主循环 `0x08019B4C` | `gba_info_resume_code_08019df4` | 情報命令接着走时的命令编号 |
| 主循环 `0x08019B4C` | `gba_ruler_resume_code_08019df4` | 君主命令接着走时的命令编号 |
| 共用的提问 | `gba_confirm_message_0801efe4` | `0x0801EFE4` 已经说出的确认句，再问时不重说也不重抽 |
| 共用的提问 | `gba_officer_picker_index_080af594` | 答案：选将表 `0x080AF594` 的行号 |
| 共用的提问 | `gba_marked_rows_080af768` | 多选表 `0x080AF768` 里各个答案名字的已选行、次序和行 |
| 共用的提问 | `gba_officer_list_080af594` | 开着的武将表的行、次序和页（`0x080AF594`） |
| 共用的提问 | `gba_transfer_input_index_08095d48` | 移動和輸送的数量页走到第几种物资 |
| 共用的提问 | `gba_area_city_choice_080c6478` | 答案：捜索和諜報的方面城 |
| 共用的提问 | `gba_area_selected_city_0801b5dc` | 选定而还没有确认的方面城 |
| 共用的提问 | `gba_area_confirm_080b00d8` | 答案：方面城的确认 |
| 进言选将 `0x0801EC94` | `gba_preselect_first_0801e28c` | 第一个进言者 |
| 进言选将 `0x0801EC94` | `gba_preselect_second_0801e5e4` | 第二个进言者 |
| 进言选将 `0x0801EC94` | `gba_preselect_payload_0801ec94` | 进言的句子和行 |
| 进言选将 `0x0801EC94` | `gba_preselect_suggest_pending_0801ec94` | 进言说出了，还没有回答 |
| 进言选将 `0x0801EC94` | `gba_preselect_suggest_confirm_0801ea44` | 答案：听不听进言、听谁的 |
| 进言选将 `0x0801EC94` | `gba_preselect_result_0801ec94` | 进言定下的武将，`FFFF` 为没有 |
| 捜索 `0x08098EE4` | `gba_search_command_pending_08098ee4` | 命令没有走完 |
| 捜索 `0x08098EE4` | `gba_search_preselect_done_0801ec94` | 进言问过了 |
| 捜索 `0x08098EE4` | `gba_search_officer_08098ee4` | 选定的武将 |
| 捜索 `0x08098EE4` | `gba_search_area_08098e2c` | 选定的方面城 |
| 捜索 `0x08098EE4` | `gba_search_confirm_080b00d8` | 答案：确认 |
| 登用 `0x08098FC0` | `gba_recruit_command_pending_08098fc0` | 命令没有走完 |
| 登用 `0x08098FC0` | `gba_recruit_run_08098fc0` | 走到哪一问，以及已定的城、对象、使者和句子 |
| 登用 `0x08098FC0` | `gba_recruit_city_choice_0801bbbc` | 答案：对象所在的城 |
| 登用 `0x08098FC0` | `gba_recruit_target_choice_080af800` | 答案：对象 |
| 登用 `0x08098FC0` | `gba_recruit_actor_choice_080af800` | 答案：使者 |
| 登用 `0x08098FC0` | `gba_recruit_mode_080c6478` | 答案：登用的方法 |
| 登用 `0x08098FC0` | `gba_recruit_gold_amount_0801ad30` | 答案：带去的金 |
| 登用 `0x08098FC0` | `gba_recruit_gold_confirm_080b00d8` | 答案：带金的确认 |
| 登用 `0x08098FC0` | `gba_recruit_confirm_080b0138` | 答案：取消时的确认 |
| 登用 `0x08098FC0` | `gba_recruit_attempt_confirm_080b00d8` | 答案：进言之后的确认 |
| 褒美 `0x0809989C` | `gba_reward_command_pending_0809989c` | 命令没有走完 |
| 褒美 `0x0809989C` | `gba_reward_picker_080af768` | 答案：受赏的武将 |
| 褒美 `0x0809989C` | `gba_reward_gift_choice_080c6478` | 答案：赏金还是赏物品 |
| 褒美 `0x0809989C` | `gba_reward_gold_080b1064` | 答案：金额 |
| 褒美 `0x0809989C` | `gba_reward_item_index_0801c518` | 答案：物品表的行号 |
| 褒美 `0x0809989C` | `gba_reward_item_slot_080995b4` | 选定的物品编号 |
| 褒美 `0x0809989C` | `gba_reward_confirm_080b00d8` | 答案：物品的确认 |
| 施し `0x08099B8C` | `gba_alms_command_pending_08099b8c` | 命令没有走完 |
| 施し `0x08099B8C` | `gba_alms_preselect_done_0801ec94` | 进言问过了 |
| 施し `0x08099B8C` | `gba_alms_officer_08099b8c` | 选定的武将 |
| 施し `0x08099B8C` | `gba_alms_amount_080b1064` | 答案：兵糧的数量 |
| 施し `0x08099B8C` | `gba_alms_confirm_080b00d8` | 答案：确认 |
| 移動 `0x0809280C` | `gba_move_command_pending_0809280c` | 命令没有走完 |
| 移動 `0x0809280C` | `gba_move_run_0809280c` | 走到哪一问，以及已定的城、武将、俘虏和 `0x0200EA94` 的数量 |
| 移動 `0x0809280C` | `gba_move_city_choice_0801bbbc` | 答案：目的城 |
| 移動 `0x0809280C` | `gba_move_officer_choice_0809280c` | 答案：武将 |
| 移動 `0x0809280C` | `gba_move_prisoner_choice_080af768` | 答案：带走的俘虏 |
| 移動 `0x0809280C` | `gba_move_prisoner_confirm_080b00d8` | 答案：要不要带俘虏 |
| 移動 `0x0809280C` | `gba_move_all_confirm_080b00d8` | 答案：是不是全部带走 |
| 移動 `0x0809280C` | `gba_move_packet_amount_080b1064` | 答案：一种物资的数量 |
| 移動 `0x0809280C` | `gba_move_final_confirm_080b00d8` | 答案：最后的确认 |
| 輸送 `0x08092D8C` | `gba_transport_command_pending_08092d8c` | 命令没有走完 |
| 輸送 `0x08092D8C` | `gba_transport_run_08092d8c` | 走到哪一问，以及已定的城、武将和数量 |
| 輸送 `0x08092D8C` | `gba_transport_city_choice_0801bbbc` | 答案：目的城 |
| 輸送 `0x08092D8C` | `gba_transport_officer_choice_080af800` | 答案：武将 |
| 輸送 `0x08092D8C` | `gba_transport_packet_amount_080b1064` | 答案：一种物资的数量 |
| 輸送 `0x08092D8C` | `gba_transport_final_confirm_080b00d8` | 答案：最后的确认 |
| 徴兵 `0x08094618` | `gba_conscript_command_pending_08094618` | 命令没有走完 |
| 徴兵 `0x08094618` | `gba_conscript_officer_choice_080af800` | 答案：武将 |
| 徴兵 `0x08094618` | `gba_conscript_officer_08094618` | 选定的武将 |
| 徴兵 `0x08094618` | `gba_conscript_amount_080b1064` | 答案：人数 |
| 訓練 `0x08094968` | `gba_train_command_pending_08094968` | 命令没有走完 |
| 訓練 `0x08094968` | `gba_train_officer_choice_080af768` | 答案：武将 |
| 訓練 `0x08094968` | `gba_train_months_080b1064` | 答案：月数 |
| 訓練 `0x08094968` | `gba_train_confirm_080b00d8` | 答案：确认 |
| 製造 `0x08094E50` | `gba_manufacture_command_pending_08094e50` | 命令没有走完 |
| 製造 `0x08094E50` | `gba_manufacture_preselect_done_0801ec94` | 进言问过了 |
| 製造 `0x08094E50` | `gba_manufacture_officer_choice_080af800` | 答案：武将 |
| 製造 `0x08094E50` | `gba_manufacture_officer_08094e50` | 选定的武将 |
| 製造 `0x08094E50` | `gba_manufacture_weapon_080c6478` | 答案：武器 |
| 製造 `0x08094E50` | `gba_manufacture_weapon_saved_08094e50` | 选定的武器 |
| 製造 `0x08094E50` | `gba_manufacture_qty_080b1064` | 答案：数量 |
| 製造 `0x08094E50` | `gba_manufacture_confirm_080b0138` | 答案：确认 |
| 諜報 `0x08095474` | `gba_spy_command_pending_08095474` | 命令没有走完 |
| 諜報 `0x08095474` | `gba_spy_preselect_done_0801ec94` | 进言问过了 |
| 諜報 `0x08095474` | `gba_spy_officer_choice_080af800` | 答案：武将 |
| 諜報 `0x08095474` | `gba_spy_officer_08095474` | 选定的武将 |
| 諜報 `0x08095474` | `gba_spy_area_saved_080953b8` | 选定的方面城 |
| 諜報 `0x08095474` | `gba_spy_months_080b1064` | 答案：月数 |
| 諜報 `0x08095474` | `gba_spy_confirm_080b0138` | 答案：确认 |
| 商人 `0x080A281C` | `gba_merchant_command_pending_080a281c` | 命令没有走完 |
| 商人 `0x080A281C` | `gba_merchant_officer_choice_080af800` | 答案：武将 |
| 商人 `0x080A281C` | `gba_merchant_officer_080a281c` | 选定的武将 |
| 商人 `0x080A281C` | `gba_merchant_qty_080b1064` | 答案：数量 |
| 商人 `0x080A281C` | `gba_merchant_confirm_080b00d8` | 答案：确认 |
| 内政 `0x080A1854` | `gba_domestic_command_pending_080a1854` | 命令没有走完 |
| 内政 `0x080A1854` | `gba_domestic_city_choice_0801bbbc` | 答案：城 |
| 内政 `0x080A1854` | `gba_domestic_city_080a1854` | 选定的城 |
| 内政 `0x080A1854` | `gba_domestic_saved_city_080a1854` | 栈：取消时要回到的当前城 |
| 内政 `0x080A1854` | `gba_city_policy_loaded_city_0807822c` | 内政页已经读进哪座城 |
| 内政 `0x080A1854` | `gba_city_policy_choice_080c6478` | 答案：内政页的格子 |
| 内政 `0x080A1854` | `gba_city_policy_invest_domain_08077c38` | 正在投资的部门 |
| 内政 `0x080A1854` | `gba_city_policy_amount_080b1064` | 答案：投资的金 |
| 内政 `0x080A1854` | `gba_city_policy_officer_cell_08077d5c` | 正在选担当的格子 |
| 内政 `0x080A1854` | `gba_city_policy_officer_index_080af594` | 答案：担当 |
| 内政 `0x080A1854` | `gba_city_policy_cancel_pending_08077acc` | 正在问是否放弃改动 |
| 内政 `0x080A1854` | `gba_city_policy_cancel_confirm_080b0138` | 答案：是否放弃改动 |
| 外交 `0x0809F71C` | `gba_diplomacy_command_pending_0809f71c` | 命令没有走完 |
| 外交 `0x0809F71C` | `gba_diplomacy_scene_done_08070298` | 外交的画面已经打开 |
| 外交 `0x0809F71C` | `gba_diplomacy_force_choice_080afb44` | 答案：对方势力 |
| 外交 `0x0809F71C` | `gba_diplomacy_force_0809e08c` | 选定的势力 |
| 外交 `0x0809F71C` | `gba_diplomacy_present_forces_0809e6d4` | 進物可以送给的势力 |
| 外交 `0x0809F71C` | `gba_diplomacy_years_choice_080b1064` | 答案：同盟的年数 |
| 外交 `0x0809F71C` | `gba_diplomacy_years_080b1064` | 选定的年数 |
| 外交 `0x0809F71C` | `gba_diplomacy_preselect_done_0801ec94` | 使者的进言问过了 |
| 外交 `0x0809F71C` | `gba_diplomacy_envoy_choice_080af800` | 答案：使者 |
| 外交 `0x0809F71C` | `gba_diplomacy_envoy_080a0c08` | 选定的使者 |
| 外交 `0x0809F71C` | `gba_diplomacy_setup_done_080a0c98` | `0x080A0C98` 的上限已经算过，不再抽数 |
| 外交 `0x0809F71C` | `gba_diplomacy_confirm_080b00d8` | 答案：要不要附条件 |
| 外交 `0x0809F71C` | `gba_diplomacy_confirm_saved_080b00d8` | 附条件的回答 |
| 外交 `0x0809F71C` | `gba_diplomacy_condition_choice_080c6478` | 答案：条件的种类 |
| 外交 `0x0809F71C` | `gba_diplomacy_condition_saved_080a01a0` | 选定的条件种类 |
| 外交 `0x0809F71C` | `gba_diplomacy_condition_amount_080b1064` | 答案：条件的数量 |
| 外交 `0x0809F71C` | `gba_diplomacy_condition_amount_saved_0809fe84` | 选定的数量或物品 |
| 外交 `0x0809F71C` | `gba_diplomacy_condition_item_0801c5a4` | 答案：作为条件的物品 |
| 外交 `0x0809F71C` | `gba_diplomacy_condition_confirm_080b00d8` | 答案：条件的确认 |
| 外交 `0x0809F71C` | `gba_diplomacy_condition_confirm_saved_080b00d8` | 条件确认的回答 |
| 外交 `0x0809F71C` | `gba_diplomacy_negotiate_confirm_080b00d8` | 答案：派不派使者 |
| 外交 `0x0809F71C` | `gba_diplomacy_check_0809c488` | `0x0809C488` 已经得出的判定，不再抽数 |
| 外交 `0x0809F71C` | `gba_diplomacy_exchange_0809d490` | 对话 `0x0809D490` 走到哪里：说过的句子、判定和抽过的数 |
| 外交 `0x0809F71C` | `gba_diplomacy_propose_confirm_080b00d8` | 答案：对话里接不接受对方的提案 |
| 外交 `0x0809F71C` | `gba_diplomacy_offer_confirm_080b0138` | 答案：对话里交不交出条件 |
| 外交 `0x0809F71C` | `gba_diplomacy_quit_confirm_080a128c` | 答案：对话里是否作罢 |
| 外交 `0x0809F71C` | `gba_request_tribes_0809f590` | 要請：能请援的部族 |
| 外交 `0x0809F71C` | `gba_request_cities_0809f36c` | 要請：该部族够得到的城 |
| 共同 `0x0809E4AC` | `gba_diplomacy_joint_stage1_done_0809e0e0` | 现有的共同作战已经处理 |
| 共同 `0x0809E4AC` | `gba_diplomacy_joint_cancel_080b00d8` | 答案：是否解除现有的共同作战 |
| 共同 `0x0809E4AC` | `gba_diplomacy_joint_partner_0809e40c` | 选定的盟友 |
| 共同 `0x0809E4AC` | `gba_diplomacy_joint_city_choice_0801bbbc` | 答案：共同攻打的城 |
| 共同 `0x0809E4AC` | `gba_diplomacy_joint_city_0809e40c` | 选定的城 |
| 捕虜 `0x0809EDC0` | `gba_prisoner_force_0809f31c` | 选定的势力 |
| 捕虜 `0x0809EDC0` | `gba_prisoner_ids_0809edc0` | 可以要回的俘虏 |
| 捕虜 `0x0809EDC0` | `gba_prisoner_officer_0809edc0` | 选定的俘虏 |
| 捕虜 `0x0809EDC0` | `gba_prisoner_exchange_ids_0809edc0` | 可以交换的俘虏 |
| 捕虜 `0x0809EDC0` | `gba_prisoner_exchange_0809edc0` | 选定的交换对象 |
| 捕虜 `0x0809EDC0` | `gba_prisoner_exchange_confirm_080b0138` | 答案：是否交换 |
| 捕虜 `0x0809EDC0` | `gba_prisoner_payment_0801ad30` | 答案：赎金；不付时为 0 |
| 捕虜 `0x0809EDC0` | `gba_prisoner_confirm_080b00d8` | 答案：确认 |
| 要請 `0x0809F590` | `gba_request_tribe_0809f6a4` | 选定的部族 |
| 要請 `0x0809F590` | `gba_request_city_choice_0801bbbc` | 答案：要攻打的城 |
| 要請 `0x0809F590` | `gba_request_city_0809f488` | 选定的城 |
| 君主 `0x08074D30` | `gba_ruler_command_pending_08074d30` | 命令没有走完 |
| 君主 `0x08074D30` | `gba_ruler_stage_08074d30` | 委任走到哪一步 |
| 君主 `0x08074D30` | `gba_ruler_nested_choice_080c6478` | 答案：全部委任、全部直轄或逐城 |
| 君主 `0x08074D30` | `gba_ruler_city_choice_0801bbbc` | 答案：城 |
| 君主 `0x08074D30` | `gba_ruler_city_08074d30` | 选定的城 |
| 君主 `0x08074D30` | `gba_ruler_switch_08072bee` | 这座城的委任已经切换 |
| 君主 `0x08074D30` | `gba_ruler_type_choice_080c6478` | 答案：委任的种类 |
| 君主 `0x08074D30` | `gba_ruler_type_saved_080c6478` | 选定的种类 |
| 君主 `0x08074D30` | `gba_ruler_office_choice_080c6478` | 答案：任命的官职 |
| 君主 `0x08074D30` | `gba_ruler_office_saved_080c6478` | 选定的官职 |
| 君主 `0x08074D30` | `gba_ruler_tantou_choice_080c6478` | 答案：担当的种类 |
| 君主 `0x08074D30` | `gba_ruler_tantou_saved_080c6478` | 选定的担当种类 |
| 君主 `0x08074D30` | `gba_ruler_disposal_choice_080c6478` | 答案：処分的种类 |
| 君主 `0x08074D30` | `gba_ruler_disposal_saved_080c6478` | 选定的処分 |
| 君主 `0x08074D30` | `gba_ruler_officer_choice_080af800` | 答案：武将 |
| 君主 `0x08074D30` | `gba_ruler_officer_saved_080af800` | 选定的武将 |
| 君主 `0x08074D30` | `gba_ruler_item_choice_0801c5a4` | 答案：没収的物品 |
| 君主 `0x08074D30` | `gba_ruler_item_saved_0801c5a4` | 选定的物品 |
| 君主 `0x08074D30` | `gba_ruler_words_08072e14` | 処分前说出的句子，只说一次 |
| 君主 `0x08074D30` | `gba_ruler_confirm_080b00d8` | 答案：`0x080B00D8` 的确认 |
| 君主 `0x08074D30` | `gba_ruler_confirm_080b0138` | 答案：`0x080B0138` 的确认 |
| 訪問 `0x080A605C` | `gba_visit_command_pending_080a605c` | 命令没有走完 |
| 訪問 `0x080A605C` | `gba_visit_mode_080a605c` | 答案和选定：助言还是訪問 |
| 訪問 `0x080A605C` | `gba_visit_confirm_080b00d8` | 答案：确认 |
| 情報 `0x080C5D38` | `gba_info_command_pending_080c5d38` | 命令没有走完 |
| 情報 `0x080C5D38` | `gba_info_stage_080c5d38` | 菜单还是页 |
| 情報 `0x080C5D38` | `gba_info_menu_choice_080c6478` | 答案：情報菜单的格子 |
| 情報 `0x080C5D38` | `gba_info_menu_saved_080c6478` | 选定的格子 |
| 情報 `0x080C5D38` | `gba_info_land_choice_080c50d8` | 答案：地方情報的城 |
| 情報 `0x080C5D38` | `gba_info_land_saved_080c50d8` | 选定的城 |
| 情報 `0x080C5D38` | `gba_info_land_officer_choice_080af800` | 答案：该城的武将 |
| 情報 `0x080C5D38` | `gba_info_land_officer_saved_080af800` | 选定的武将 |
| 情報 `0x080C5D38` | `gba_info_city_choice_0801bbbc` | 答案：都市情報的城 |
| 情報 `0x080C5D38` | `gba_info_city_saved_0801bbbc` | 选定的城 |
| 情報 `0x080C5D38` | `gba_info_city_saved_city_080c5390` | 都市情報打开前的当前城 |
| 情報 `0x080C5D38` | `gba_info_city_page_choice_080c6478` | 答案：都市页的格子 |
| 情報 `0x080C5D38` | `gba_info_city_page_saved_080c6478` | 选定的格子 |
| 情報 `0x080C5D38` | `gba_info_city_page_cli_08091dd8` | 都市页的行 |
| 情報 `0x080C5D38` | `gba_info_cityinfo_choice_080010cc` | 答案：城的两页之间按的键 |
| 情報 `0x080C5D38` | `gba_info_cityinfo_saved_080010cc` | 按下的键 |
| 情報 `0x080C5D38` | `gba_info_cityinfo_page_080c1fc8` | 城的两页中的哪一页 |
| 情報 `0x080C5D38` | `gba_info_officer_choice_080af800` | 答案：武将情報的武将 |
| 情報 `0x080C5D38` | `gba_info_officer_saved_080af800` | 选定的武将 |
| 情報 `0x080C5D38` | `gba_info_dossier_choice_080010cc` | 答案：武将的两页之间按的键 |
| 情報 `0x080C5D38` | `gba_info_dossier_page_080c2b40` | 武将的两页中的哪一页 |
| 情報 `0x080C5D38` | `gba_info_item_pending_0801c5a4` | 物品情報开着 |
| 情報 `0x080C5D38` | `gba_info_item_choice_0801c5a4` | 答案：物品 |
| 情報 `0x080C5D38` | `gba_info_event_choice_080c6478` | 答案：イベント的格子 |
| 情報 `0x080C5D38` | `gba_info_event_saved_080c6478` | 选定的格子 |
| 情報 `0x080C5D38` | `gba_info_event_cursor_080c5568` | イベント菜单的光标 |
| 休息 `0x080ACD00` | `gba_rest_command_pending_080acd00` | 命令没有走完 |
| 休息 `0x080ACD00` | `gba_rest_confirm_080b0138` | 答案：确认 |
| 月末 `0x08062EA0` | `gba_month_lines_08062ea0` | 屏幕上已经说出、控制台还没有印出的句子 |

## 战略 COM 数据流

```text
commands._gba_open_actor_0801a11c（开始或续上一个月）
  -> _gba_force_list_0801a180（逐个势力）-> _gba_com_turn_0801a25c：一个电脑势力的整回合
       -> 运送、人事、内政
       -> 战略段 0x08015F74：外交前缀 0x08015E20、同盟、策略
       -> 战斗段 0x08019FE4：0x08014EC8 选目标与编成 -> 0x0801903C 判定
            -> 在地图上打：battle_scene.battle_0807f1a4
            -> 不在地图上打：_gba_auto_battle_080726bc -> _gba_after_battle_0808db50
commands._gba_post_turn_0807f508（`0x0801A82C` 返回之后）：结局、城市标记、下一轮
```

有人类势力参加或 `0x02013500` 的位 `8` 置位时在地图上打。

## 战斗数据流

```text
玩家 戦争 / 评定会议                     电脑发动                  月末续战 0x0807F0E4
  war_command.war_command_08093c08        commands 的 0x08014EC8      城 +0x56 & 0x200
  （会议只用 launch_08093388）                 |                          |
        |  0x5000                              |  0x6000                  |  0x7000
        +------------------> battle_scene.battle_0807f1a4 <---------------+
                               -> open_battle：写 0x0200EFB0..、0x0200EFD0、0x020221FC 的初值
                               -> battle_opening.enter_0804aa38
                               -> battle_loop 外层循环 0x0804CD3C（六个 mode 轮流）
                                    人类一方 -> battle_player.human_side_0804c8cc
                                    电脑一方和委任的部队 -> 0x08023780
                               -> 攻城判定、入城、第二阶段、破门后的决战（battle_ending）
                               -> close_battle：清 0x0201CE70，工作块留在内存
                               -> commands._gba_after_battle_0808db50：城归属、俘虏、残存部队
```

战斗机制和战场 COM 共享状态。修改任何一侧时，都要保持 action/route/RNG 顺序。

## 测试层级

- 静态源码检查：expected entrypoint、地址和文档。
- focused smoke：针对单一边界的小型 synthetic state。
- regression fixture：确定性剧本或 snapshot。
- playthrough：从启动到战略/战斗行为的命令流程。
- long-run matrix：多月 emergent strategic behavior。
- emulator differential：固定 fixture 下比较 GBA raw 或可见输出。

低层测试通过不能替代高层验收。
