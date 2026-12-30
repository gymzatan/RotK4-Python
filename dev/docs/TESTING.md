# 测试与验证

## 验证原则

- 报告准确命令和实际结果。
- focused smoke 通过不代表完整 strict suite 通过。
- 确定性的 synthetic fixture 不能证明长期战略行为。
- 可玩不能证明 ROM 对等。
- 每条精确路径都必须保持 RNG 调用次数和顺序。
- 验证必须对应 `REMAINING_BOUNDARIES.md` 中已登记的工作组，并按
  `COMPLETION_PLAN.md` 当前阶段执行；focused 结果只关闭它实际
  证明的下层分支。
- 每轮迭代后用当前结果更新 `TASKS.md`。
- 在 Windows 上运行回归前设置 `PYTHONUTF8=1`，否则经管道输出中文或日文时会因代码页出错。

## 环境

项目使用 Python 和标准库依赖。命令使用 `python -S`，避免 user-site package
影响结果。只有录制程序 `gba_build_recorded_games.py`、`gba_build_branch_cases.py`、`gba_build_inner_calls.py` 和重走程序 `gba_replay_strategy_worlds.py` 另需 `unicorn` 包，因此不带 `-S` 运行。

没有写明目录的命令都在 `dev/` 里运行；以 `checks\` 或 `Set-Location` 写明的除外：

```powershell
Set-Location .\dev
python --version
git status --short
```

游戏本身不读取 ROM。校验 ROM 哈希的审计、把数据与 ROM 比较的 regression 和导出工具需要协作者自备且受 Git 忽略的
`Sangokushi (Japan).gba`；它们查找仓库目录和它的上一级目录，放在上一级最省事。
检查要有游戏资料 `game/game_data/`：第一次启动游戏时由 GBA 文件生成，或在 `dev/` 里运行 `python -S gba_export_rom_tables.py`。没有它时，
用到游戏的脚本什么都不检查，以 `3` 结束并写明办法。检查对照的是原版的资料：自己改过 `game/game_data/`，或改了 `game/rom_import.py` 以后，先重新生成再检查。

## 本地文件与退出码

三样东西不在仓库里：卡带的 ROM，由它生成的游戏资料 `game/game_data/`，和从它提取的素材包 `gba_extracted_assets/`。素材包由一条命令生成：

```powershell
python -B -S gba_extract_assets.py --rom <本地只读 ROM 路径> --out <目录> --common-formats
$env:GBA_SANGOKUSHI_ASSET_DIR = "<目录>"
```

不设环境变量时，素材包在仓库的 `gba_extracted_assets/`。`dev/` 和 `dev/checks/` 的每个脚本都以同样的几行结束：

```text
名字: checked: 实际检查了什么
名字: failed: 一处错误
名字: left out: 没有检查的部分; missing: 缺少的本地文件
名字: to check it too: 得到该文件的命令或办法
名字: OK | FAILED faults=N left_out=N | LEFT OUT parts=N
```

| 退出码 | 含义 |
|---|---|
| `0` | 全部检查过，没有错误 |
| `1` | 有错误；同时缺少本地文件时也是 `1`，两类行都打印 |
| `2` | 命令行写错 |
| `3` | 没有错误，但有部分因缺少本地文件而没有检查；这不是通过 |

写法在 `checks/audit_result.py`，`dev/` 的脚本经 `gba_local_files.py` 使用同一套。什么都没有检查、也没有写明缺少什么时，结果是「有错误」，不是通过。
仓库自己的文件缺失、或模块不能导入时，脚本在导入处停止：最后是 Python 的报错，退出码是 `1`，没有「名字: 结果」一行。
由 `run_child` 启动的子进程超过时限时，连同它启动的全部进程一起结束，并成为一行写明时限的错误。素材包不完整时，在场的文件照样检查，缺少的逐项列出；
ROM 不代替素材包里的文件，素材包也不代替 ROM。`gba_strict_verify.py` 的素材各组自己在临时目录里提取，只需要 ROM；
它的 `regressions` 和 `performance` 两组读取环境变量指向的（或仓库里的）素材包，没有素材包时直接读 ROM。
完整运行以 `0` 结束不说明手边的素材包完好：逐个文件核对素材包的是 `gba_asset_full_audit.py`。
新增检查时不得用 fallback 绕过缺少的文件，也不得跳过而不报告。

## 快速语法检查

针对修改过的文件：

```powershell
python -S -m py_compile ..\game\commands.py
```

命令中必须加入每个直接修改的 Python 文件。

## CSV runtime 审计

```powershell
python -S checks\csv_game_data_audit.py
```

修改 `game/texts/`、`game/expansion/` 或 `game/rom_import.py` 后都必须运行。

## 不需要 ROM 的证明

```powershell
python -S checks\rom_free_audit.py
```

它先确认没有一个游戏模块写有 ROM 文件名、提取素材目录或 ROM loader，每个模块只用一个名字引入别的模块，再让随机玩家从标题开局：六个剧本各四个月，剧本 0 另玩满一年，增强版的第 8、9 剧本各四个月。
每局是单独的进程，装有 `run_game._install_rom_forbid_hooks`，并记录游戏模块打开的每个文件；数据文件不在 `game_data/`、`texts/` 或 `expansion/` 里，
或 `rom_tables.MISSING` 里有没有数据的地址，都算失败。没有一局走到玩家指挥的战场也算失败。

规则写到新的 ROM 地址后，用本机 ROM 重写并核对数据：

```powershell
python -S gba_export_rom_tables.py
python -S gba_export_rom_tables.py --check
python -S gba_static_data_regression.py
```

`gba_export_rom_tables.py` 列出仍没有数据的地址并以退出码 1 结束；写法见 `ROM_FREE_GAME_DATA_RUNBOOK.md`。
`gba_static_data_regression.py` 把 `game_data/` 的全部 ROM 数据和 `RUNTIME_SOURCE_TABLES` 与 `RUNTIME_SOURCE_ROWS` 里写在源码中的数值表逐字节与 ROM 比较；写在函数里面的表以 `函数.名称` 列出。

## Runtime audit 程序

在 `dev/checks/` 中运行，`PYTHONUTF8=1`，每个脚本都可单独运行：

```powershell
python -S player_text_source_audit.py
python -S war_flow_ui_audit.py
python -S war_launch_matrix_audit.py
python -S battle_rom_cases_audit.py
python -S rule_sweep_audit.py
python -S rule_numbers_audit.py
python -S life_cases_audit.py
python -S player_months_audit.py
python -S level_pairs_audit.py
python -S key_waits_audit.py
python -S new_game_audit.py
python -S long_game_audit.py
python -S recorded_games_audit.py
python -S scenario_reach_audit.py
python -S panel_text_audit.py
python -S play_log_audit.py
python -S strategy_comparison_audit.py
python -S auto_player_audit.py
python -S real_machine_audit.py
python -S branch_cases_audit.py
python -S battle_gameplay_audit.py
python -S strategic_ai_audit.py
python -S memory_audit.py
python -S open_surface_audit.py
python -S expansion_audit.py
```

最后一行和退出码见「本地文件与退出码」。一个部分失败不阻止其余部分：失败的部分各有一行，写明审计中的行号和说法。通过的检查数只记在 `TASKS.md`。

| 程序 | 期望值的来源 | 覆盖 | 不覆盖 |
|---|---|---|---|
| `branch_cases_audit.py` | `branch_cases.jsonl`：ROM 函数或 ROM 的主循环在模拟的 ARM7（Unicorn）中，从同一份内存、同一个种子出发，用同样的回答执行一次留下的记录 | 规则函数的各个分支：电脑和玩家的命令与提问、信息页、战场、宣战与战后、月末和日历、计略、机能菜单、标题、存档与读档，见下节 | 只为画面服务的块 |
| `battle_rom_cases_audit.py` | 脚本内 `ROM_RUNS` 和 `ROM_PICTURES`：ROM 函数在模拟的 ARM7（Unicorn）中执行一次留下的记录 | 玩家战争路径的函数，见下节 | 整局游戏 |
| `rule_sweep_audit.py` | `rule_sweep.csv`：每条规则的 ROM 函数在模拟的 ARM7（Unicorn）中，从同一份内存、同一个种子、同样的参数执行一次留下的记录 | 战略和战场的单个规则函数，各在许多抽出来的国家和战场上：结果、抽数的次数和上限、改变的字节，见下节 | 句子；画面；玩家在菜单里的一长串选择（见 `player_months_audit.py`） |
| `rule_numbers_audit.py` | `rom_numbers.csv`：ROM 函数代码里的数，按代码的次序；`rule_numbers.csv`：每个规则函数怎样持有这些数 | 源码中的每个数、比较、掩码、移位和表格下标：与同一地址的 ROM 函数里的数按用途和次序比较，不执行规则，见下节 | 一个数用得对不对；规则函数里不来自该 ROM 函数的数只与登记的清单比较 |
| `life_cases_audit.py` | 脚本内 `ROM_RUNS`：ROM 的主循环 `0x0807F46E` 在模拟的 ARM7（Unicorn）中，从同一份内存、同一个种子出发，用同样的回答执行整月留下的记录 | 势力、君主、继承、放浪、叛乱、灭亡、统一，有期限的任务和投资，商人和市场，俘虏、埋伏者、伤病和约定的期限，武将所带宝物的去向，对空城的施舍，玩家之间的外交提案，被俘的君主和继承人，战争当月到期的任务，流浪途中的守军和途中登用，受雇的异族，有日期的史实事件，历史事件 `0x0807EFDC` 的 24 种场景（徐庶、三顧、貂蝉、献帝、反董卓連合），登场的儿子，断粮断饷，志愿兵，终章；每例是整整一到六个月，见下节 | 战场命令本身；逐个函数的分支 |
| `player_months_audit.py` | `player_months.csv`：与 `life_cases_audit.py` 相同，ROM 的主循环在模拟的 ARM7（Unicorn）中执行整月留下的记录；国家和命令是抽出来的 | 玩家的命令：軍事、人事、内政、商人、策略、外交、君主、情報、訪問的菜单、名单、数量、取消和结果，随后电脑的回合和月末，见下节 | 句子的先后；画面 |
| `level_pairs_audit.py` | 脚本内 `ROM_PAIRS`：ROM 函数从同一份内存和同一个种子出发，在模拟的 ARM7（Unicorn）中按通常和上級各执行一次留下的记录 | 读取难度 `0x08070CE4` 的 23 个调用点：两级各自的结果、句子和改变的字节，两级之间不同的字节；ROM 还询问君主是否为玩家时，另有两级结果相同的一对 | 这些函数里与难度无关的分支；整月和整场战斗 |
| `key_waits_audit.py` | 脚本内的记录：ROM 函数在模拟的 ARM7（Unicorn）中用同一串按键执行一次 | 等待中的按键：句子、换季画面、伤害数字、委任窗口、START 接管、命令盘的 START、SELECT、L、R、攻击记录 `0xFFFF` 与走向它的格子时的停止；流言读到窗口内存时的停止 `0x080A40FC` 和结束语 | 菜单的长按 repeat、标题和结局画面 |
| `new_game_audit.py` | 脚本内 `ROM_SESSIONS`：ROM 函数在模拟的 ARM7（Unicorn）中按同样的回答执行整段会话留下的记录；`KEYBOARDS`：逐键按下 ROM 的两个键盘留下的记录 | 标题的三行：开局、载入、登録编辑器；登録武将的一月登场；存档；命令行为每个问题印出的文字和它读到的按键，见下节 | 画面和光标；开局以后的月份 |
| `long_game_audit.py` | `long_game_months.csv`：真机（BizHawk）从标题开局、25 位君主全部由电脑操作时逐月留下的记录 | 从标题开新局到统一：每月的年月、随机种子、规则抽数和七段内存 | 玩家的选择 |
| `recorded_games_audit.py` | `recorded_games.csv`、`recorded_games_places.csv`、`recorded_games_screens.csv`：ROM 代码在模拟的 ARM7（Unicorn）中从开机运行、由按机会作答的玩家走完的整局留下的记录 | 有玩家的整局：每次提问的地址、文字、选项和回答，随机数的次数和上限，句子，画面上写出的数字和姓名，命令行为每次提问印出的文字，每个标记处的种子，每月和每场战斗后的全部工作内存，每次存档的 64 KiB | 图块上的词、按键时机、新君主与登録武将，以及没有一局进入的函数和分支 |
| `scenario_reach_audit.py` | 条件从 `game_data/` 的剧本、武将、城、势力和年表算出；“见”由重走上面几个程序的对局得到 | `docs/ROM_SCENARIO_REACH.csv`：每个事件、命令、特殊势力、战斗方式、结局和画面在六个剧本、两种模式和两种级别里能不能到达，见下节 | 规则的结果 |
| `strategy_comparison_audit.py` | 结局分类的定义；同一局的两次运行 | `strategy_comparison.py`：五类结局各自的句子、月份和优先次序；势力号归新君主后旧君主的结局；程序停止与机器故障的区别；进程被杀后继续、分段玩与一次玩完、另一进程重放的结局和逐月内存指纹相同；最低优先级；汇总表与逐局 JSON 相符；输出不含本机路径 | 策略的强弱；游戏规则 |
| `panel_text_audit.py` | 脚本内 `ROM_ROWS`：ROM 的绘制函数在模拟的 ARM7（Unicorn）中对同一份内存执行一次时写出的数字和姓名 | 58 种面板、页和名单（技术事实源 14.6）在 107 个状态下的字段、可见性和名单行列，月旗在载入后、换月时和没有城的君主那里画不画，主菜单地图的都市标签，地图上部队的图块和编号，菜单图片的词，四种语言的数字与姓名，几句连写的句子的整句译文，消息引擎的 1332 条消息能作出的每一句，ROM 的字符串；`docs/ROM_SCREENS.csv` 的每个画面和 `docs/ROM_SOUNDS.csv` 的每个声音由哪些用例对照，这些用例都执行一次，见下节 | 图块上的词、部队上方的数字（见 `battle_rom_cases_audit.py`）、登録画面、提问与句子的次序 |
| `play_log_audit.py` | `battle_rom_cases_audit.py` 与 `life_cases_audit.py` 里 ROM 自己的句子；`branch_cases_audit.py` 各例留下的每一行；同一局没有日志时的运行；`play_log_games.csv` 里录下的整局（剧本、君主、种子、全部回答和日志的校验值）；命令行界面显示的内容 | 玩家日志：每个 ROM 文字和消息的事件族与角色，句子不丢失来源，record 重新生成的文字，玩一年、统一、灭亡和放浪各一局的日志与画面逐条相同、月份连续、事件族齐全，命令行界面的十四局和增强版的三局与屏幕逐条相同，与游戏的词同名的登録武将，植入的错误 | 自动玩家的诊断文件 |
| `battle_gameplay_audit.py` | ROM 函数整段哈希、BL 与 caller；同法记录的字节差分；固定的 RNG 序列 | 战场 COM、移动和路线、双方共用的命令、部署物化、每回合处理和退却 | 向玩家提问的顺序；整场战斗的结算（见 `battle_rom_cases_audit.py`） |
| `real_machine_audit.py` | `real_machine_games.csv`：真机（BizHawk）上由程序按键玩过的整局留下的记录 | 玩家的一局：六剧本、一至三位玩家君主、两种级别和模式；策略命令、出兵、地图战斗、战斗中和地图上的保存与载入、在标题载入。每次提问和每个主循环标记处的规则抽数、种子、内存和 64 KiB 存档；武将和城的名单、数量的上下限 | 句子的文字；菜单的行和战场上可选的格子；等待期间的抽数；登録武将和新君主 |
| `war_launch_matrix_audit.py` | `ROM_OPENINGS`：ROM 的 `0x0804AA38` 写入内容的 CRC-32 | 六剧本第一个月全部可行的攻击：发动 `0x08093388`、开场 `0x0804AA38`、部队站位；应援部队加入保存的战场 | 战斗经过 |
| `war_flow_ui_audit.py` | 四种语言的输出、提问的地址和状态写回；输入的答案交给规则的数（十二项：评定的席位、撤回移动、按住的 START、武将名单的上限、能力的分配、战场的格子、外交的条件和数量） | 命令 `戦争`（直接调用 `0x08093C08`，不经过命令循环）：目标、编成、兵器、金粮、确认，进入 `battle_scene` 战斗并撤退；屏幕上没有内部词 | 命令循环 `0x08019B4C` 和其余命令菜单 |
| `player_text_source_audit.py` | 游戏模块源码里的全部文本键；内部词清单 | 代码要求的键与 `ui_text.csv` 的键一一对应，放在变量里再交出去的键也算；四列齐全，填空相同；没有一句日文顶替缺少的句子；`ui_text.csv`、`game_text.csv`、`profiles.csv` 和 `static_cities.csv` 的译文里没有假名、这种文字没有的字、文本键和程序里的名字，程序自己的文字里没有 `%s` | 翻译是否通顺；ROM 原文 |
| `memory_audit.py` | 同一局的另一次运行：每次提问之后只由 EWRAM 的字节和 `structures.PROGRESS` 重建状态 | 没有哪个值存在内存之外：六剧本、随意作答的玩家、`FastUnifyPlayer` 和没有玩家的整局，含战斗、存读档和月末续战，见下节 | 值是否与 ROM 相同 |
| `open_surface_audit.py` | 源码的语法树、`checks/docs/` 的五张表和总账 | 从 `run_game.main` 到达的每处停止、拒绝、`except` 和 pending 字样各有类别和理由；总账所说的停止与表相符，总账每项都指向一个文件或 ROM 函数，见下节 | 理由的内容；规则是否与 ROM 相同 |
| `expansion_audit.py` | 威力加强版程序 `MAIN.EXE` 的条件和数，读出后写在脚本内；`game/expansion/` | [增强版模式](EXPANSION.md)：每个历史事件和继承人之争在条件齐全时发生、缺一个条件时不发生，它的提问、抽数、句子和改变的数；三个剧本的开局；水浒武将的选取、开局和登场；列传和宝物说明；武将与城市的修改和武将的话；单挑决战的名册、单场、十六人和八队；四种语言的每一句和它在玩家日志里的事件族；关闭时不进入这些规则 | 威力加强版运行时的行为；关闭时的规则（其余各程序） |
| `rom_free_audit.py` | 打开的文件和 `rom_tables.MISSING`；`run_game.module_name` | 新游戏从标题开始的随机整局，含玩家指挥的战场；每个模块只以唯一的名字引入别的模块，`import_module` 里写的名字也算，要的名字都存在，没有试着引入的写法 | 规则是否与 ROM 相同；存档 |

`csv_game_data_audit.py` 与 `rom_free_audit.py` 把打开 ROM 视为错误。`battle_gameplay_audit.py` 与 `strategic_ai_audit.py` 在仓库目录和它的上一级目录查找
`Sangokushi (Japan).gba`；其余程序只读 `game_data/`。ROM 不得复制进仓库、提交或上传。

这些程序覆盖 runtime-facing behavior，不能替代 ROM 地址证据；某个程序通过只证明它列出的检查。

`recorded_games_audit.py`、`battle_rom_cases_audit.py`、`life_cases_audit.py`、`branch_cases_audit.py`、`new_game_audit.py` 和策略命令的检查比较整个工作内存 `0x02000000..0x0203FFFF`，
只除去 `console_memory.LEFT_OUT` 的各段。那里每段写明理由：只由画面、声音或运行库使用，或者读它的函数在同一次调用里先写好它。
规则按名字读的单元若在其中，`docs/ROM_RAM_WORK.csv` 必须写出它的函数和理由，由 `gba_rom_coverage_audit.py` 检查。改变 `LEFT_OUT` 之后要从 ROM 重录这些记录：
`gba_build_branch_cases.py --changes` 重写每行改变的字节和 `branch_cases_questions.csv`，`gba_build_recorded_games.py` 重写整局，`battle_rom_cases_audit.py`、`life_cases_audit.py` 的 `ROM_RESTS` 按各例重新执行 ROM 函数得到，`new_game_audit.py` 的 `marks` 由 ROM 按记录的回答重玩会话得到。

### `expansion_audit.py`

事件的每个用例有自己的国家：剧本里的人和势力全部清空，只放进该事件要的势力和人。抽数按次序给定，多抽、少抽或句子的编号不同都是错误；每个用例再去掉一个条件重试，事件不得发生。
期望值从威力加强版的程序读出，不是威力加强版运行的记录，所以通过不等于与威力加强版逐字节相同。

```powershell
python -S expansion_audit.py
```

数据另由 `dev/` 的 `python -S dos_export_expansion.py --check` 与威力加强版的文件逐字节比较；没有 `三国志4/` 或没有认识 EUC-TW 的 `iconv` 时以 `3` 结束。
增强版关闭时的规则由其余各程序对照，它们都不开启增强版；只有 `rom_free_audit.py` 和 `memory_audit.py` 另玩增强版的剧本。

### `memory_audit.py`

每一局由同一个玩家玩两遍。第一遍照常运行；第二遍在每次提问和每场战斗之后丢掉状态，只用三样东西重建：`0x02000000..0x0203FFFF` 的字节、是否正在战斗、`structures.PROGRESS` 的名字。
在命令菜单的提问处换成新的对象，旧的填满 `0xEE`；在回合中途把内存抹去再填回。两遍的每次提问和当时的内存必须相同。留在对象、属性、缓存里的值在第二遍里丢失或过时，两遍就会分开。
每月开始时和命令菜单提问时没有命令在进行，那里只有 `STANDING` 的七个名字可以有值，它们都在下次读取之前重写；`structures.PROGRESS` 的其他名字有值就是错误。

模块、类和函数保存的值在两遍里都在，所以每局之后还与只载入模块的进程逐个比较：只有 `KEPT` 所列的名字可以不同，每个写明它为什么不是游戏的值。状态的对象不得有自己的值，
每个都与新状态的对象比较。双端队列、数组、计数器、生成器、随机数对象、`ctypes` 的块、绑定的方法、上下文变量的默认值也看进去；所用的 Python 模块不得多出名字，环境变量不得改变。
`KEPT` 里来自文件的表在第二遍里每隔 `FORGET_EVERY` 次提问清空一次、重新读入，所以游戏的值也不能藏在这些表里。一局在第三个月存档，把卡带放进另一局的内存，从标题读出后继续。

```powershell
python -S memory_audit.py
python -S memory_audit.py --long
python -S memory_audit.py --game any 4 4 5
```

默认九局，约一分钟；`--long` 是二十四局，六个剧本和增强版的第 8、9 剧本各有三种玩家。`--game` 只玩一局：玩家（`any`、`fast`、`nobody`）、剧本、种子、月数。

### `open_surface_audit.py`

从 `run_game.main` 可到达的函数里，凡可能不照规则继续的地方都要有类别；类别的含义写在脚本开头。

| 表（`checks/docs/`） | 每行 |
|---|---|
| `STOP_RECORDS.csv` | 一种带 `stop_addr` 的记录：模块、函数、地址、分支、处数、类别；类别由源码得出 |
| `STOP_TESTS.csv` | 源码本身证明不了的条件：个数、类别、ROM 地址和理由 |
| `RAISES.csv` | 其他 `raise` 和 `assert`：条件、错误、类别、地址和理由 |
| `HANDLERS.csv` | 既不抛出也不交出错误的 `except`：改做什么、为什么不是缺少的规则 |
| `PENDING_MARKS.csv` | 含有 pending、placeholder、unsupported 一类名字的函数和理由 |

源码里多出一处、表里多出一行、处数或类别不同，都是错误。沿链表的循环走回到过的编号时必须停止，不能无声结束。类别是 `open` 的地址必须写在总账的未勾选项里，`rom` 的写在总账任一项里；
总账中写着停止或抛出的地址必须在表里；总账每一项都要指向仓库里的一个文件或一个 ROM 函数；本文件要列出每个审计。

`--write` 重写停点表，并给新的拒绝留出空行；条件、拒绝和 `except` 的理由读过代码和 ROM 之后手写。`--show` 只打印源码给出的内容。

### `long_game_audit.py`

Python 从标题开同一局（剧本、第一位君主、级别、模式相同，种子取真机在 `0x0808937C` 和第一次 `0x08062EA0` 的值，两处之间只有开局句 `0x08089C9E` 在等待中抽数，次数取决于真机的按键；仮想模式在 `0x0808937C` 中抽数，史実不抽），第一回合 `0x0807F504` 之后每位君主都由电脑操作。
每次到 `0x0807F46E` 都要与真机相同：年月、种子、自第一回合起规则抽数的总数，以及剧本头、城市、势力、武将两表、全局块和逐城工作表七段内存的哈希。
`0x0808B980`、`0x08065A40` 等六处循环（事实源 6.7）按处理器速度读键并抽数，抽多少次不是规则；表中 `wait` 行给出真机离开这种循环时的种子，`asked` 行给出第一回合前回答提问之后的种子。

```powershell
python -S long_game_audit.py --months 24 --jobs 4
python -S long_game_audit.py --games 4-normal-shijitsu --months 0
```

默认每局 24 个月，`--months 0` 对到录制的最后一个月。记录由 `dev/` 的 `gba_month_recorder_bizhawk.lua` 在 BizHawk 中从开机录下，再由 `gba_build_long_game_months.py` 写成表；脚本在第一回合把 25 个人类君主标记清零一次，此外不写游戏内存；
录制时卡带须是空的（登録武将会写进武将表的空位），第一个月里只在 `0x080B00D8` 提问时按键，因为按键会缩短报文的等待并改变抽数。运行审计不需要模拟器，也不需要它的内存。

### `recorded_games_audit.py`

表中每一局都从开机开始：ROM 的代码运行到标题，玩家选剧本、君主和设定，或读取表中另一局留下的存档；此后 ROM 等待按键的地方都由玩家按机会作答。
`803-chain` 两次用「終了」回到标题：第一次另开一局，第二次读取第一局的存档。编号的百位是 19 的对局（`artisan`）由照计划行事的玩家走完，个位和十位是录制程序中 `TASKS` 的行：它们走到碰运气很少走到的规则，例如投石车、連環、内应回来、
山贼的头领、一月会议的出兵、战斗中学到兵法、统一后的全部结局文（最长的一局从 201 年走到 234 年）。有的对局在卡带里先放登録人物，表中写的是 `new_game_audit.py` 的那种一行文字，不是卡带的内容。
Python 从标题用同样的选择和同一个种子开同一局（新局的种子在 `0x080899B4`，读档的在 `0x08089CBE`），回答从表中取得。
开局句 `0x08089CA0` 等多久由按键决定：等待中的抽数照常对照，之后两边都回到句子之前的种子。对照的内容：

- 提问：调用它的地址、文字、可选的内容（武将、城市、君主、宝物、区域地图上的城市及其顺序，菜单的行数或文字行，数量的上下限，B 键和 START 是否有效）；用 SELECT 排序后的武将顺序。
  反复提问的名单和战场格子每次都对照；有一项没有对照就走到下一次提问或标记，该局失败；
- 随机数：自开局起的次数和每次的上限；等待按键的循环按最短的一次计算；
- 句子：ROM 显示的每一句，包括武将在对话框里说的，都按原来的顺序出现在 Python 显示的文字中；统一以后的结局文也在内；Python 多说的句子由 `branch_cases_audit.py` 查出，这里不查；
- 命令行：同一个回答变成按键，由 `game_loop` 自己再问一次（`typed_command_line.py`）。它必须得出同样的回答，不改变别的内存，不多抽数；
  印出的文字必须按次序含有上一次提问以来的句子，含有问句，并含有 ROM 写在画面上的每个词和数（`recorded_games_screens.csv`，由 ROM 写数字和姓名的函数录下）；
  同一个函数写出的数字在印出的文字里也要按 ROM 的次序一个接一个。名单和武将页分几页，命令行一次印出，所以这四个函数的数字之间可以有别的数；
- 标记：开局句、回合、月末、月份、战斗开始和结束、存档、读档、统一、失败和回到标题处的种子；其中每月、战斗结束、读档后、失败和回到标题时，还有存档所含的十六段内存和其余的工作内存；
- 存档：整个 64 KiB 卡带。

第一处不同即结束这一局，并给出对局、月份、提问的编号，以及不同的地址、文字、选项、种子或内存段。表中只有哈希、回答和次数，没有 ROM 的文字和内存。
菜单在 ROM 中是整幅图画时（例如 `0x080760F8` 的セーブ和ロード），能对照的是行数、所选的行和它的结果，不是图上的词。
玩家选了不允许的战场格子时，ROM 先拒绝再问；Python 只列出允许的格子，所以拒绝的话不对照，末行给出它们的次数。
命令行没有而不对照的画面内容：`0x0804C594` 倒数的秒数、页码、没有部队的一行里的 `0 歩兵`，以及没有改变而重画的年月日和地名。
只供翻看的画面（`only_shown`）在 Python 中一次印出，不作为提问对照。君主、城市和宝物的名单分页时，玩家只从第一页选。

```powershell
python -S recorded_games_audit.py
python -S recorded_games_audit.py --all --jobs 4
python -S recorded_games_audit.py --games 304 1302-historian
```

默认只走程序中 `CORE` 列出的对局，约一分钟；`--all` 走全部。使用存档的对局会先走留下存档的那一局。

表由 `dev/` 的 `gba_build_recorded_games.py` 写成，`gba_rom_machine.py` 是它运行 ROM 代码的主机。两者需要仓库目录或上一级目录中的 ROM 和 `unicorn` 包，不需要模拟器：

```powershell
python gba_build_recorded_games.py --jobs 2
python gba_build_recorded_games.py 304 --output <folder> --blocks <file>
```

对局的编号决定它的一切：百位以上是玩家的作风，其余决定剧本、君主、设定、种子和回答；`CHOSEN` 是表中的编号，`--output` 所指的目录要先建好，`--blocks` 写出运行过的代码块。
期望值只来自 ROM，Python 与表不同时改 Python，不改表；只有录制程序自身有错或增加对局时才重录。

### `scenario_reach_audit.py`

`docs/ROM_SCENARIO_REACH.csv` 每行是一个事件、命令、特殊势力、战斗方式、结局或画面，或一个读剧本号、模式、难度的 ROM 函数。`rule` 写明 Python 在哪里做这件事：
`模块.函数`；`@文字` 是函数中含有这段文字的行；`?名字=值` 只算这个局部名字等于该数、或者就是该名字的函数的时候；`?词` 是脚本 `PLACES` 中的一个判断。`condition` 用一句话说明 ROM 的条件，公式的全文在技术事实源；
`limit` 是条件中由剧本数据决定的部分，写法见脚本的 `LIMITS`。其余各列是六个剧本、两种模式和两种级别，一格有四种内容：

- `见 对局`：这一局在那里执行了这条规则。名字前的 `recorded`、`real`、`long`、`title` 指 `recorded_games_audit.py`、`real_machine_audit.py`、`long_game_audit.py`、
  `new_game_audit.py` 的对局，期望值都来自 ROM；
- `晚 对局`：同样由这一局执行，但要运行一分钟以上才走到，只有 `--late` 查它；
- `可 理由`：条件在那里能够成立，但没有对局走到；
- `否 理由`：条件在那里不能成立，例如日期已过、人物已死或不登场。

ROM 不读模式或难度的行，后四列为空。下列各项都算失败：

- `rule` 的函数、文字或判断在 runtime 中不存在；
- “可”和“否”的理由与从 `game_data/` 重新算出的不同；
- “见”或“晚”的对局没有在那里执行这条规则，或者对局本身与 ROM 的记录不同；
- 菜单的一个词、十一种部队命令、九种计略，或 13 个读剧本号、10 个读模式、22 个读难度的函数之一没有行；
- 月末 `0x08064ECC`、换季 `0x08069A9C`、一月 `0x0806AA30` 和历史事件 `0x0807EFDC` 依次调用的一个函数没有行，或者月末显示句子的一个函数没有行；
- 画面的行与 `docs/ROM_SCREENS.csv` 不一致；
- 一行在某个剧本能够到达，却没有任何对局走到它。

```powershell
python -S scenario_reach_audit.py
python -S scenario_reach_audit.py --rows 洛阳 三顾茅庐
python -S scenario_reach_audit.py --late
python -S scenario_reach_audit.py --write
```

默认同时使用一半的处理器，每一局只走到表中写给它的格子为止；用一个进程（`--jobs 1`）约需一刻钟。`--rows` 只查含有这些词的行，`--late` 另外走完“晚”的对局，
`--write` 把全部对局走完并重写各格；录制了新的对局或改动了 `rule` 以后使用。`family` 到 `limit` 六列由人维护，画面的行由 `--write` 从 `docs/ROM_SCREENS.csv` 取得。

“可”只证明条件能够成立：ROM 除上述函数外不分剧本，同一条规则在别的剧本里由“见”或“晚”证明。这张表不证明规则的结果，结果由各对局自己的审计对照。

### `real_machine_audit.py`

表里只有数字：开局方式（剧本、级别、模式、玩家君主，或“载入哪一局的最后一次存档”）、起始种子、玩家的回答，以及真机在每次提问和每个标记处的结果。
Python 从标题开同一局，用同样的回答玩下去，每一处都要与真机相同：规则抽数的个数、逐抽（上限和抽前种子）的 CRC-32、当前种子。
标记是回合开始 `0x0801A11C`、回合结束 `0x0807F508`、每月末尾的 `0x0807F0E4`、进入下一个月的 `0x0807F4D4`、战斗结束 `0x0807F1E4` 和保存之后 `0x080754C2`；
标记处还比较存档所含各段内存的 CRC-32，保存之后比较整片 64 KiB 的 CRC-32。`…-loaded` 的局使用 Python 自己刚写出的存档。

菜单每帧抽一个数，玩家想多久不是规则：`ask` 行的 `after` 给出回答之后的种子，`wait` 行给出等待按键的句子、按键中断的月份图画和按处理器速度循环之后的种子。
`sort` 行是玩家在下一次提问的武将名单里按 SELECT 所选的列。
`ask` 行的 `offer` 取自真机内存：数量的 `下限:上限`，或名单的人数（城数）和按画面顺序排列的编号的 CRC-32；记录中没有这一项时为空。
每局的最后一行是 `end`，写明这一局的行数和全表的局数；表不完整时脚本失败。
不计入 CRC 的只有上限为 1 的抽数、图画 `0x080215EC` 自己的抽数，以及菜单打开时城市图画的动画 `0x08091540` 的抽数；其余差异一律失败。

```powershell
python -S real_machine_audit.py --games scenario1-a scenario1-a-loaded
```

### `battle_rom_cases_audit.py`

每个用例用 `battle_gameplay_audit` 的夹具建立战场，执行一个函数，再与 `ROM_RUNS` 的一行比较：起始种子、每次提问的地址和回答、`r0`、
全部改变的字节（包括种子 `0x020111BC`）和玩家读到的句子的 CRC-32；`ROM_RESTS` 是整个工作内存中改变的字节的校验值。从战斗中开始的用例还与 `ROM_PICTURES` 比较：部队和城门上的数字、
比武的体力条（ROM 逐点画 64 格的条，命令行写起点、终点和每次交手后的 220 制体力，比较时换算成格）、天候、风和攻城前的部队。运行时不需要 Unicorn。城一方是 mode 0，出征一方是 mode 3；
`army_editor` 与 `war_command` 的用例在战略地图上执行。

| 模块 | 用例覆盖的 ROM 入口 |
|---|---|
| `army_editor` | `0x080B7068`、`0x080B8E10` |
| `war_command` | `0x08093388`、`0x080934EC`、`0x08093C08` |
| `battle_opening` | `0x0801E1E0`、`0x0803DD7C`、`0x0804787C`、`0x08047F40`、`0x0804802C`、`0x0804822C`、`0x080485B0`、`0x08048898`、`0x08048BC4`、`0x08048C60`、`0x08048D28`、`0x0804900C`、`0x08049100`、`0x08049394`、`0x08049778`、`0x08049CB4`、`0x0804A0C4`、`0x0804A720`、`0x0804A894`、`0x0804AA38`、`0x0804BAC4` |
| `battle_player` | `0x0803090C`、`0x08032B44`、`0x08032C24`、`0x08032EF0`、`0x0804AF68`、`0x0804B338`、`0x0804B410`、`0x0804B554`、`0x0804B614`、`0x0804BC54`、`0x0804BD8C`、`0x0804C088`、`0x0804C200`、`0x0804C3FC` |
| `battle_orders` | `0x0802B3B8`、`0x0802C85C`、`0x080311A4`、`0x08031CA8`、`0x08032238`、`0x080323C4`、`0x08032A94`、`0x08053094`、`0x08053610`、`0x08053E98`、`0x08054F10`、`0x08055464`、`0x08055798`、`0x08055B3C`、`0x08056858`、`0x08056E5C` |
| `battle_units` | `0x0805CF0C`、`0x0805D36C`、`0x0805D5C8`、`0x0805DAC4`、`0x0805DBFC`、`0x0805DD80`、`0x0805E080`、`0x0805E0B4`、`0x0805E2E0`、`0x0805E3FC`、`0x0805E6D0`、`0x0805E788`、`0x0805EED8`、`0x0805F198` |
| `battle_ending` | `0x08041028`、`0x0804CE8C`、`0x0804CEB4`、`0x0804D124`、`0x0804E304`、`0x0804EAB8`、`0x0804EB38`、`0x0804EC48`、`0x0804F52C`、`0x0804FE00`、`0x080506B4`、`0x080506E4`、`0x08057008`、`0x0805746C`、`0x0805815C`、`0x08058B30`、`0x08058BAC`、`0x08058E88`、`0x08058EE8`、`0x08059108`、`0x080592B0`、`0x080594F0`、`0x08059654`、`0x08059860`、`0x08059960`、`0x08059A28`、`0x0805A528`、`0x0805ECA4` |
| `battle_contact` | `0x080284DC`、`0x0802876C`、`0x080288D4`、`0x08028CF0`、`0x08029BD4`、`0x0802A674`、`0x0802BF6C`、`0x0802C1E4`、`0x08046C14`、`0x08046C5C` |
| `battle_loop` | `0x08022570`、`0x08022E78`、`0x08022EE4`、`0x080247B8`、`0x0802542C`、`0x080273A8`、`0x0803486C`、`0x08034CF8`、`0x0803DEA8`、`0x0803F560`、`0x080480E4`、`0x0804BBF0`、`0x0804CD3C`、`0x0805D8B4` |
| `battle_move` | `0x0802F06C` |
| `battle_init` | `0x08035E50` |
| `battle_records` | `0x0802CB60`、`0x0803E078`、`0x0803F8D0`、`0x08040110`、`0x08040AC0`、`0x0805C194` |
| `battle_scene` | `0x0804D1D4`、`0x0807F038`、`0x0807F1A4` |
| `commands` | `0x08006F48`、`0x08007D8C`、`0x080405B4`、`0x0805A924`、`0x0805AA40`、`0x0805ED5C` |
| `roving` | `0x08051B80`、`0x08051CC0`、`0x08052618` |
| 一个入口经两个以上的函数 | `0x08023354`、`0x08024550`、`0x08026BA0`、`0x0802709C`、`0x08028CF0`、`0x0802DAB4`、`0x0802E7E4`、`0x080300E0`、`0x08030F44`、`0x0804BBF0`、`0x0804C818`、`0x0805D8B4`、`0x08071500`、`0x080726BC` |

其余的命令函数和战场 COM 由 `battle_gameplay_audit.py` 执行。用例中有没有军的一侧、编号 `0xFFFF` 的武将、绕回自身的环、不在图上的格子和没有 mode 的俘虏。

CRC 证明 Python 显示的句子与记录相同，并且 ROM 每个文本框的句子都在其中；它不证明句子的先后，也看不到 ROM 作为图画显示的内容。
有部队自行行动的用例例外：标题 `0x08023354`（`%sの戦略`）和句子按 ROM 的先后逐字比较后才记录；`information` 中部队的种类同样取自 ROM 的部队页 `0x080BCEB4`。
新增或修改用例时，`ROM_RUNS` 的行必须来自 ROM 函数的执行结果，不得抄写 Python 的输出。

### `new_game_audit.py`

一段会话从一张卡带和一个种子开始，在同一份内存里依次走几步；Python 在命令行的标题（`game_loop.SangokushiGame._title_screen`）上玩，回答由记录给出。
卡带里的登録人物按一行文字生成（`cartridge_of`，例如 `rulers=3 officers=40 women=12 lots=5 o3.parent=r1`），不含任何存档或 ROM 字节。
步骤名后面的 `a18+09=05` 一类文字是这一步之前改动的内存字节，用来造出少见的局面。

| 步骤 | ROM 入口 | 会话覆盖 |
|---|---|---|
| `editor`、`editor L+R` | `0x0808458C` | 新建、修改、名字和读音、年龄、性别、能力点、技能、头像、血縁；人数、性别、年龄差、子女数和头像的拒绝；断绝血縁；名字是主人公的人；天赋武将；L+R 全部清除的三种回答；离开时保存与不保存 |
| `setup` | `0x08089820` | 六个剧本；没有玩家、旧君主、一至三位新君主；城和配下（子女、未成年、没有人、全部被选走）；四项设置的两种值；从每一处退回，直到标题 |
| `start` | `0x08089C9C` | 开局的句子到月循环之前：信息速度 0、3、5 的等待抽数，标志位 `0x40`，`0x0200E278` |
| `january 年` | `0x0806A790`、`0x0806A920`、`0x0806A9D4` | 登録武将登场：有父母、有子女、没有亲属；父母在野、是俘虏、势力或城不能接纳、没有城；没有空记录 |
| `save` | `0x08075214` | 写出整张卡带；带同盟期限的局面 |
| `power 种子` | 冷启动 | 关闭程序，用同一张卡带重新打开；随后直接载入、进编辑器或开局 |
| `load` | `0x08089CBE`、`0x08075F0C`、`0x080755CC` | 显示存档并提问，回答是和否；没有存档、校验和或签名损坏；载入后继续、再开局、再进编辑器；载入后城、势力、武将对象与内存记录一致 |
| `look` | 不执行函数 | 只比较当时的内存：一局结束或取消开局回到标题之后留下的内容，城列表 `0x020109CA` 的 `0x2C` 字节，以及上次 `look` 以来 `0x0808A560` 交给 `0x0801B9F8` 上色的城 |

每个问题都由 `game_loop` 再问一次：记录的回答变成按键，读到的回答必须相同，内存不变；印出的文字必须按次序含有句子，含有问句、可选的各行和上下限。
每个问题留四位十六进制：问题的种类、文字、行序和上下限，上一问以来的句子和每次抽数的上限，种子，以及当时 `console_memory.LEFT_OUT` 以外的整个工作内存。每一步结束时比较结果、抽数、种子、全部句子、
存档各段、登録人物各表、全部名字和 64 KiB 卡带的 CRC-32；有游戏在进行时还比较接触矩阵 `0x02010BD8`、势力汇总 `0x0200FE8C` 和城标记 `0x0201C44C`；`start` 和 `look` 还比较 `0x0200E278`。第一处不同就结束该会话，并指出是哪一步的第几个问题。
命令行要能用简体、繁体和英文显示每个问题和每个句子，其中有玩家起的名字，见“四种语言的显示”。
另有四项检查。`keyboards`：名字键盘的 1958 个字和读音键盘的 60 个键写出的字节，以及四个字和十个字的上限。`typed`：标题中只属于命令行的各行、错误的按键、各处退出和不是卡带的文件。`file`：卡带文件写不进时玩家读到原因，芯片里仍是文件的内容，下一次写入成功。
`damage`：存档页有一个字节不对时，`0x0800085C` 和 `0x08000904` 的回答和缓冲区与 ROM 相同（`ROM_DAMAGE`）。

```powershell
python -S new_game_audit.py
python -S new_game_audit.py loads spoiled
```

参数是会话名；没有参数时执行全部会话。

不覆盖：键盘和头像条上光标的移动、画面和声音；开局以后的月份（见 `long_game_audit.py`）；命令行文字的内容（只查它能否用每种语言显示）。
新增会话时，`marks`、`end` 和 `memory` 必须来自 ROM 函数的执行结果，不得抄写 Python 的输出。

### `rule_sweep_audit.py`

`world(编号)` 按编号建立一个国家：六剧本之一、史実或仮想、两种级别、任意月份，经过 `life_cases_audit` 的几步准备（俘虏、放浪、职务、任务、协定、内应等），
再把抽出来的数写进城市、武将和势力的记录；一半的数取规则改变答案的整数及其相邻的数。从编号 `1000` 起是战场：部队的位置、兵力、兵科、士气、状态、天候、风、火和城门同样抽出；从 `2000` 起战场上另有应援和联军，六个环 `0x0803FE9C` 都有部队。
从 `3000` 起另有衝車和発石車；从 `4000`（`OWN`）起按各部队所在的格子重算战场的派生内存，奇数编号六个环都有部队，编号的第二位为 1 时有兵器。
编号 `5000`（`LANDS`）以下的战场都是同一座城和同一处野战；从 `5000` 起是 43 座城和 45 处野战地图中的任意一处，每支部队站在抽出来的一格上，放下零到两座跳ね橋，
地形、高度差、河、桥和城壁的界限因此两侧都有部队。从 `6000`（`LAST`）起有一支部队由最后一个编号 400 的武将率领；从 `7000`（`MARKED_FIELDS`）起记录里的每个标记位也抽出，从 `8000`（`STRANGERS`）起战场上每个武将另有抽出来的特技和人物记录。
编号 `900`（`MARKED`）到 `999` 是标记位也抽出的国家；从 `9000`（`HIGH`）起又是国家，其中编号 n 与 n + 200 的武将互换，编号 216 以上的武将因此也有城和君主。
编号相同，国家就相同；记录里只写编号、种子和参数，不写内存。

`rule_sweep.csv` 的一行是一次调用：规则（模块和函数，函数名以 ROM 地址结尾）、国家、种子、参数、ROM 返回的数和比较用的掩码、抽数的个数与全部上限的 CRC-32、
改变的字节（多时写字节数与 CRC-32）。行的选择办法是把规则里的每个常数和比较逐个改错，留下能发现这些错误的调用；一条规则的行里必须至少有一个数、一次抽数或一处改变；只有审计的 `NOTHING` 所列 16 条规则例外：ROM 在所抽的国家里对它们立即返回，既不抽数也不改变内存，Python 也必须什么都不做。
规则名后的 `/` 写明返回值的哪一部分是 ROM 返回的数（字典的键、第几项、`len`、`first`；`some` 是有没有答案，`any` 是答案里有没有东西）。规则名以 `rule_sweep_audit:` 开头的是审计里的一层，它把 ROM 函数的寄存器交给 Python 中写法不同的规则：
`stone_way`（`0x08053D1C` 与 `0x08053B04`，`stone_cells_08053e04` 的两部分）、`add_half_08071148`、`less_half_08071194`、`add_byte_080711d4`（ROM 在原处加减，Python 交回得数）、`side_0804c818`、`captive_let_go_080093c8`、`title_08089ad8`（ROM 自己读取模板 `0x08219238`）、`ruler_answers_0809c860`（谈判就是内存 `0x0200EA94` 里的那一次）、`sort_0800bad0` 和 `sort_0800bc80`（名单和分数放在比较的工作内存 `0x0200E2D8` 和 `0x0200E890`）。
战场上比较的内存包括路线格 `0x0200F03C`（220 个半字）和路线 `0x0200F1F6`；参数 `p` 是 `0x0200FA3C` 所选武将的编号，ROM 从该处读取，不作为寄存器传入；参数 `C` 把城的记录对象交给规则，ROM 收到它的编号。
参数 `@地址=字节` 不传给函数，而是在两边的内存里先写下这些字节，用于抽不到的情形。ROM 的许多函数从内存读取当前势力 `0x0201069C`、它的君主 `0x0201069E` 和当前城市 `0x020101B8`，
Python 的规则则由参数得到它们；这样的行用 `@1069C=`、`@1069E=`、`@101B8=` 写下与参数相同的势力、君主和城市。
`@aN.偏移=`、`@bN.偏移=` 写进武将 N 的 runtime-A 和 runtime-B 记录，`@cN.偏移=` 写进城 N 的记录，国家和战场上都可以；`@EA94=` 写下一次谈判的内存 `0x0200EA94`。
战斗开场 `0x0804A894`、`0x0804AA38`、`0x0804822C`、`0x080485B0`、`0x08048898`，以及途中有城内武将出战的 `0x08049100` 和 `0x08023354`，在 `0x0200F03C` 上画自己的布阵图；`0x0802E7E4` 在别处读取这些格之前全部重写。
这些规则（`OWN_MAP`）的行不比较这 220 个半字，`battle_rom_cases_audit.py` 的 `ROM_RESTS` 比较它们。
另有一项不属于某条规则：`start of the machine` 是标题出现时的内存。它取 `console_memory.KEPT` 的每一段，`START` 列出 ROM 执行 `0x0800020C`、`0x080CBB18`、`0x0807F35C` 和 `0x08089AD8` 以后不为零的各段的 CRC-32，其余各段必须为零。
规则在途中询问玩家时，两边收到由种子抽出的同样的回答（名单的第几行，或取消），一次提问在抽数的上限中记作 0。

```powershell
python -S rule_sweep_audit.py
python -S rule_sweep_audit.py 080acaec 0805746c
```

后一条只执行名称含有这些词的规则；没有规则含有某个词时以失败结束。运行时不需要 ROM，也不需要 Unicorn。表中的行必须来自 ROM 的执行结果，不得抄写 Python 的输出；
`world` 的任何改动都会使全部记录失效，必须重新录制。从只有一项的名单里选择也是一次抽数：它得 0，种子照样前进，两边都计入。
只有画面等待按键时每帧的抽数（代码里直接写着上限 1）两边都不计。

### `rule_numbers_audit.py`

执行规则只能发现改变结果的数。这个审计不执行规则，而是把源码与 ROM 的代码并排读：名称带 ROM 地址的函数和表格必须按用途、按次序持有该 ROM 函数的数；名称没有 ROM 函数地址的函数（没有地址，或是表格的地址）除正文里写明的 ROM 函数以外，还与调用它的规则所对应的 ROM 函数比较（`rule_numbers.csv` 的列 `beside`，至多三个）。
`rom_numbers.csv` 每行是一个 ROM 函数和它的数：`L` 界限以上的第一个数，`E`、`N` 相等比较，`T` 两个寄存器的比较，`J` 跳转表，`S` 移位，`F` 乘数，`A` 加数，`M` 掩码，`K` 常数，`O` 读写的位置和宽度，
`C` 所调用的函数和 `P` 交给它的常数，`R` 返回的常数。`rule_numbers.csv` 每行是一个规则函数：有多少个数按 ROM 的次序排列、它们占住 ROM 代码的哪些位置、多少个 `==` 与 `!=` 和掩码对得上，
以及列 `apart`：ROM 的这个函数里没有、或者没有这么多次的数。改动任何一个数都会使这一行不同。

`apart` 里带 `*` 的数，ROM 的代码在另一种用途里有；带 `=` 的数，ROM 的代码里有，但次数比 Python 少；没有记号的数，ROM 的代码里看不到。
`apart` 取自 Python 的源码，不是 ROM 的证据：它只使这些数的改动不会无人知晓。这一列新增的每一项都要先读 ROM，确认 ROM 在哪里做这件事（所调用的函数、寄存器宽度、Python 自己的记录），再登记。
规则改变后在 `dev/` 里用本机 ROM 重写两张表，程序印出 `rule_numbers.csv` 中新增的内容：

```powershell
python -S gba_build_rule_numbers.py
python -S gba_build_rule_numbers.py --check
python -S gba_build_rule_numbers.py 0805746C
```

`--check` 只把 `rom_numbers.csv` 与 ROM 比较；带地址时印出一个 ROM 函数的数。运行时不需要 ROM。

### `life_cases_audit.py`

每个用例是一份文字配方：新游戏（剧本、玩家势力、史实或假想、随机字），`STEPS` 中的准备词，开始时的随机字和要执行的月数。
程序按配方建立状态，用记录里的回答从 `0x0807F4AC` 起执行整月，再与 `ROM_RUNS` 的一行比较：

- 每次电脑和玩家的回合开始 `0x0801A11C`、回合结束 `0x0807F508`、每月结束 `0x0807F46E` 和游戏结束时，抽数的次数、全部上限的 CRC-32，
  以及城市、武将 runtime-A 和 runtime-B、势力、`0x02013500` 与日期、接触矩阵、随机字的 CRC-32，和整个工作内存中改变的字节的校验值 `ROM_RESTS`；
- 每次提问的地址，按次序；`question_words.csv` 另存每次提问的文字、数量的下限和上限，以及武将名单和城市名单的行，与命令行提供的逐一比较；
- 用例所关心的字段，改变前和改变后的明文；
- ROM 显示的每个句子：长度和 CRC-32，命令行的文字必须按同样次序含有它们。Python 多说的句子由 `branch_cases_audit.py` 查出，这里不查。历史事件的场景还比较每句由谁说。

战争之后和月末固定流程的用例覆盖：

- 被俘的君主：斩首后由电脑或玩家选出继承人、没有继承人、最后一名玩家的君主、君主带有玉璽、君主的军队在外而本城陷落、继承人正被玩家围攻、称帝的君主出仕玩家、带着放浪军仓库的新君主获释；
- 俘虏：君主的亲族、回到原主的埋伏者；势力灭亡时它在另一场围城中的协战军解散（`0x0808C4FC`）；
- 协战的谢礼，守方玩家以外交了结的战争；
- 玩家的城被攻而守住的当月，制造、训练、探索、谍报各任务到期，以及刚过上限的一个月训练；两名玩家争城时治水和商业到期；攻方出征武将带着各种任务；
- 没有城的势力：途中登用（`0x08050BE4`，收留和拒绝）、在野武将的登用、索要援助、旗揚（训练和士气分别结算）、被守军捉住的武将（带宝物、带约定、忠诚在 80 到 89 之间）、唯一去路被封锁、武将死在途中、武力低的君主死在途中（有继承人和无人可继）；
- 受雇的异族（`0x080063C8`）：迎击、劫掠、无兵不出、部族武将被俘和获释后回部族、目标城正被围攻、五十单位兵力即迎击、人口的下限、怨恨的分界；
- 有日期的事件：反董卓联盟、王允的宴会、吕布与貂蝉、董卓之死、皇帝的去留、徐庶、诸葛亮的三次访问和拒绝；
- 登场的儿子而父亲是埋伏者、俘虏或在被围的城中，断饷、断粮、志愿兵、君主患病、埋伏者回归或投靠、武将学会特技、同盟期满、终章。

用例的名称所说的分支必须真的执行：收入一例之前，用行跟踪确认对应的那一行在该例中运行过。

场景的一部分以 `, waits` 结尾：它在提问处停下，再从同一份状态继续，结果必须与一次走完的相同。

`question_words.csv` 的一行属于一个用例或 `player_months.csv` 的一个月，每次执行都必须有一行：`questions` 按 ROM 提问的次序列出有文字或数量限的提问，一项是地址、文字的长度和
CRC-32（UTF-16，去掉空白），数量提问再加下限和上限；紧接着重复的同一提问只写一次。`lists` 是全部名单的个数和 CRC-32，行按屏幕上的次序。
ROM 没有显示文字和限的提问（菜单、情報的翻页、战场上的格）只比较地址和回答。

`python -S life_cases_audit.py 词 ...` 只执行名称含有这些词的用例；没有用例含有某个词时以失败结束。运行时不需要 ROM，也不需要 Unicorn。`ROM_RUNS` 的行必须来自 ROM 的执行结果，不得抄写 Python 的输出。

### `player_months_audit.py`

`player_months.csv` 的一行是 `life_cases_audit` 的一份配方加上 ROM 对它的执行记录：列 `orders` 写明玩家下的命令，`steps` 是抽出来的准备词，`asked` 是每次提问的地址和回答。
ROM 与 Python 收到同样的回答，比较的内容与 `life_cases_audit.py` 相同，由同一个函数 `life_cases_audit.play` 完成；提问的文字、数量的限和名单也在 `question_words.csv`。
行的选择办法是让抽出来的国家和命令长时间在两边并行，留下能走到其他审计走不到的规则的月份。

`python -S player_months_audit.py 词 ...` 只执行命令含有这些词的月份；没有月份含有某个词时以失败结束。表中的行必须来自 ROM 的执行结果，不得抄写 Python 的输出；准备词 `STEPS` 的任何改动都会使用到它的记录失效。

### `panel_text_audit.py`

`ROM_ROWS` 的一段是一份文字配方和若干行。配方由 `new_game` 的开头和 `STEPS` 中的准备词组成，程序按它建立状态，不保存内存；每行是 `面板 | 参数 | 字段`，
字段是 ROM 的绘制函数在同一状态下写出的数字和姓名，按绘制次序。`PANELS` 说明每种面板的 ROM 入口、命令行的哪段程序写它，以及 ROM 的字段在命令行里的次序。
战略画面、谈判、编成、存档卡片、新游戏的君主与新君主、战场上的部队页、行动标题和比武都在其中。新增的行必须来自 ROM 的执行结果，不得抄写 Python 的输出。
`ROM_LABELS` 是 `0x080190DC` 在光标停在每座都市上时写的标签；命令行的全国地图在四种语言里都必须把每座都市的标签完整地写一次，互不相碰，不超过 100 列；`ROM_AREAS` 是 `0x0801B9F8` 在捜索的地图上不着色的都市，
`ROM_UNITS` 是 `0x080BA194`、`0x080BA2F4` 和 `0x080BA4A0` 给每支部队的图块和颜色（不在地图上的部队没有图块，城壁上的部队不分兵科），`ROM_MENUS` 和 `ROM_BATTLE_MENUS` 是菜单图片上的词
（图片号、次序、宽度从 ROM 取得，词从图片读出），`SENTENCES` 是由几段文字连成、必须有整句译文的句子，
`READINGS` 是这类句子在简体、繁体和英文里应有的译文，`UNWRITTEN` 是存档文件写不成时系统的说明，四种语言都必须照原样显示。
`python -S panel_text_audit.py 词 ...` 只执行名称含有这些词的面板，不检查下面的表。

`docs/ROM_SCREENS.csv` 每行是一个画面：打开它的函数和画它的函数（`address`）、显示的内容和隐藏的条件（`information`）、可作的选择和返回值（`choices`）、
写它并提问的 Python（`python`）、对照它的用例（`check`，写作 `程序：用例、用例`）、这些用例对照的内容（`compared`：词、数、句子、问句、选项、关着的项、上下限、次序、图形、存档）和命令行的不同之处（`note`）。
地址是范围（`起..止`）的行只属于硬件，`information` 写图画带给玩家的内容，`note` 写命令行代替它的内容。
`docs/ROM_SOUNDS.csv` 每行是一组发出声音的函数：哪支曲子或哪个音效（`sound`）、它告诉玩家什么（`information`）、命令行用哪句话或哪个数说出同一件事（`words`），后面的列相同；不带信息的行没有用例，`note` 写原因。
表中的用例全部执行一次（`screen_samples.py`），执行时记下经过了哪些函数。下列各项都算失败：

- `DRAWING` 中的函数（ROM 中调用文字、句子窗口、部队数字、菜单和数字输入的全部函数）有一个没有行，或者落在硬件范围内；
- `SOUNDING` 中的函数（ROM 中播放曲子和音效、使曲子淡出或停止的全部函数）有一个没有行，或者有两行；
- `python` 列的函数或方法在 runtime 中没有定义；有画面内容的行没有用例；
- `check` 列的用例不存在，与 ROM 的记录不同，或者没有经过这一行的任何一个函数；
- 这一行的某个函数没有一个用例经过；
- `compared` 写了这些用例没有对照的内容；对整局按录下的画面和提问逐个函数判断，对 `branch_cases.jsonl` 按该行所含的键判断；
- 本程序的面板没有写进表里；
- 只属于硬件的行里有 Python 执行的函数。

菜单的词是图片，由 `ROM_MENUS` 和 `ROM_BATTLE_MENUS` 对照；用例 `words of the menus` 只能写在函数会打开其中一张菜单的行里。

### 四种语言的显示

`panel_text_audit.unshown` 让 `game_loop` 用简体、繁体和英文各画一遍一次提问：提问之前的句子、页面、各行和问句，直到它等待输入；战斗里选格子的提问另画一次地图和部队表。
没有整句译文、缺少名单或记录、页面没有问出问题，都算失败；印出的页面和问句里除玩家起的名字以外有假名、没有填的位置、控制符、文本键、地址或程序里的名字，英文里有汉字，也算失败（`misplaced`）。`panel_text_audit.untold` 对句子作同样的检查。两者不抽数，也不改变状态。

| 审计 | 用四种语言显示的内容 |
|---|---|
| `branch_cases_audit.py`、`life_cases_audit.py`、`player_months_audit.py` | 每次提问和 ROM 的每个句子 |
| `new_game_audit.py`、`battle_rom_cases_audit.py`、`key_waits_audit.py` 的战斗用例 | 每次提问和每个句子 |
| `recorded_games_audit.py` | 每次提问和每个句子 |
| `real_machine_audit.py` | 每次提问和它之前的句子 |
| `panel_text_audit.py` 的用例 `messages of the ROM` | 消息引擎 `0x080771F0` 的全部 1332 条消息：先用抽出来的武将和都市各作几次，再走遍每个条件和每个选择（`ways`），一次用十位游戏里的武将，一次用与武将、都市、宝物和游戏的词同名的登録武将；`UNUSED` 是 ROM 从不显示、没有译文的消息 |
| `panel_text_audit.py` 的用例 `strings of the ROM` | `rom_tables/strings.csv` 的每个字符串，位置里放一个名字和一个数；`ENDED` 列出 ROM 用另一段文字收尾的 270 句，它们只和句尾一起显示：句尾、格式和调用处给出的词的地址，读自 `0x0807F574`、`0x0807F5B0`、`0x080B4FEC` 的调用；`UNUSED_STRINGS` 是不会照原样出现在画面上的字符串 |
| `play_log_audit.py` 的部分 `names` | 见下 |

`life_cases_audit.py`、`player_months_audit.py`、`recorded_games_audit.py` 和 `real_machine_audit.py` 中，同一处提问的每段文字除数字以外都已在同一次运行中显示过时，不再显示它。

玩家起的名字在每种语言里都照原样显示，即使它与武将、都市、宝物或游戏的词相同。`play_log_audit.py names` 用登録编辑器写两张卡带：一张上的八人叫
劉備、金、民、商人、兵糧、許昌、玉璽、休養，另一张上的八人叫字数相同、游戏文字里没有的名字（`NAMED`）。前两人是新君主。
两张卡带上按同样的随机回答从标题开局玩三个月，四种语言各一次；屏幕上的每一行和日志的每一行除名字以外必须相同，八个名字都必须出现过。

### `branch_cases_audit.py`

`branch_cases.jsonl` 每行一个用例，由文字配方和 ROM 的结果组成，不含内存转储，也不含 ROM 字节。带 `start` 的行是几个用例共用的起点。
配方是剧本、逐字的改写、种子、ROM 入口和参数、按次序的回答；武将名单里另有 SELECT、翻页和移动光标的按键，标题的用例另有卡带上原来的存档。
`blocks` 列出这一行所为的 ROM 基本块。各键的含义写在脚本开头。
带 `holds` 的行守住规则的边界。百分数的边界由 `reseed` 把 `0x08071468` 的抽数定在最后一个命中值（`+`，百分数减一）或第一个落空值（`-`，等于百分数），ROM 在同样的抽数下执行；
没有抽数的边界写成比较指令的地址和界限，`-` 是界限内的最后一个值，`+` 是界限外的值。`gba_build_branch_cases.py` 核对 ROM 在这一行里确实遇到每个标记的值。

所有领域共用一个状态建立程序、一个给出回答的玩家和一种比较：

- 抽数的次数、全部上限的 CRC-32 和最后的随机字；
- 每次提问的地址、所给的选项、句子和发生的时刻；武将、都市和宝物的名单另核对每行的姓名属于该行的编号，
  ROM 用文字画出的菜单（`TEXT_MENUS`，`0x080BFF08`）另比较各行的词；
- ROM 显示的句子：长度和 CRC-32，按次序；提问上方的话（军师、武将、住民、使者）也在内。Python 的句子按命令行印出的次序收集；
- 多说的句子：命令行印出的每一行，或者是 ROM 的句子，或者是 ROM 在同一处画出的图画、面板和标题（`BESIDE` 按 ROM 函数列出它们的写法），
  或者是一个问题紧上方以 `？` 结尾的一行；其余的行都算 ROM 没有说过的话；
- `blows` 所在的行：战场上每次攻击的图说出的种类（通常、一斉、弓矢、火矢、突撃、発石）；
- 武将名单按键之后的次序；
- 调用者读取 `r0` 时的返回值；
- `console_memory.LEFT_OUT` 以外的整个工作内存里改变的每个字节；`aside` 是只对一行不比较的字：录制时由主机代替调用者写进去的参数；
- 每次提问的那一刻，同样范围的整个工作内存：`branch_cases_questions.csv` 每行是一个用例，`sums` 按次序给出各次提问时与起点不同的字节的 CRC-32。
  调用结束时已经恢复的单元（窗口、标记、作用域内的标志）只在这里比较；
- 途中的调用：`inner_calls.csv` 列出 ROM 函数和承担它们的规则函数、参数所在的寄存器和栈位、返回值；`branch_calls.csv` 按用例保存这些函数收到什么、交回什么的 CRC-32。
  一个算错而仍然胜出的分数、一条没有部队站在边上的界限，结局相同，途中的调用不同（写法见 `inner_calls.py`）；
- 含存档的用例另比较整张卡带的 CRC-32。卡带写在临时目录中。

命令行还要能用简体、繁体和英文显示每次提问、提问之前的句子和每个 ROM 句子，见“四种语言的显示”。

| 领域 | 内容 |
|---|---|
| `com` | 战略 COM：电脑的城、势力和回合 |
| `orders` | 玩家的命令和提问 |
| `pages` | 信息页、名单和选择画面 |
| `warfield` | 战场 COM、移动、命令和结算 |
| `warcase` | 宣战、编成、应援、战后处置 |
| `months` | 月末、日历、事件和人事 |
| `more` | 计略、名单的排序、机能菜单、标题、新君主、存档与读档等其余的规则块；各领域百分数的边界 |
| `words` | 其他领域和整局都没有显示过的句子：每行至少显示一句 |

名称含 `edge` 的计略用例取界限两侧的值：`reseed` 把决定成败的抽数换成仍然成功的最后一个数或失败的第一个数，忠诚、义理、开发值和军师也放在规则的界限上。
名称含 `crowd` 的用例打开一张长名单并按列排序，间隔 `9`、`10` 改为 `11` 的次序只有在这样的名单中才看得出来。

```powershell
python -S branch_cases_audit.py --area com --area months
python -S branch_cases_audit.py --jobs 4
python -S branch_cases_audit.py 词 ...
```

`--area` 可重复；词只执行名称含有它们的用例。全部相同时退出码为 `0`，否则逐例列出不同之处，退出码为 `1`。运行时不需要 ROM，也不需要 Unicorn。

`BESIDE` 只认这些行的写法，不比较其中的数字和姓名；它们见 `panel_text_audit.py`。

`dev/` 的 `gba_build_branch_cases.py` 用本机 ROM 的代码重走这些用例，核对表中的每个结果和 `blocks`：

```powershell
python gba_build_branch_cases.py --area more --jobs 2
python gba_build_branch_cases.py 词 ... --blocks <file>
python gba_build_branch_cases.py --write
python gba_build_branch_cases.py --changes
```

它先由 Python 提问，再让 ROM 从同一份内存、同一个种子出发回答同样的问题；提问的地址、选项、句子、抽数、种子、内存、返回值和卡带有一处不同就列出并以 `1` 退出，
一行的 `blocks` 中有没走过的块也算不同。`--write` 把只有配方的行补全，`--changes` 重写每行改变的字节，两者都写出 `branch_cases_questions.csv`，`--blocks` 写出每行走过的代码块。
`branch_calls.csv` 由 `gba_build_inner_calls.py` 从 ROM 取得；新的用例和改了名称的规则函数都要重写。词末的 `?` 是 ROM 没有这样作出的调用，重写后新增的每个 `?` 都要读 ROM：

```powershell
python gba_build_inner_calls.py 词 ... --jobs 4
python gba_build_inner_calls.py 词 ... --write
```

带 `page` 的行各是一页、一份名单、一张菜单、一个键盘或一段短文。ROM 从同一份内存出发，以调用者给的寄存器执行画它的那个函数（`Screen`、`DRAWN`）；
写到画面上的字和数（`page`）、抽数（`draws`）、随机字（`word`）和改变的内存（`changes`）都必须与这一行相同；`branch_cases_audit.py` 不用 ROM，对 Python 比较同样四项。等待按键的循环先走遍按键能到的每一处，连同 ROM 必须拒绝的按键，再走到这一行的回答。
取样按键的 `rand(1)` 只在 `0x080C1FC8` 和 `0x080C2B40` 的行里计入抽数（`Screen.turning`、`_turning`），那里 Python 也等待按键。
名称以 `keys city`、`keys force`、`keys amount`、`keys yesno` 开头的行核对 ROM 自己的光标：起始位置、翻页、首尾相接和进位；命令行没有光标，Python 只收到它的回答。
名称以 `points` 开头的行另外比较新人物五项能力各自能到的最低值和最高值。
名称以 `answers` 开头的行把命令行里输入的每个词与 ROM 对应的按键比较：接受、拒绝和返回的值都要相同。数字取上下限两侧的数、数字框的最大数、多一位的数和超过一个半字的数；
名单取每一行、最后一行之后的一行和返回；是非取空行、`y` 和 `n`。
期望值只来自 ROM：Python 与表不同时改 Python，不改表。
新增或修改用例时，结果必须来自 ROM 的执行，不得抄写 Python 的输出。

### `battle_gameplay_audit.py`

夹具由真实的发动 `0x08093388` 和 `battle_scene.open_battle` 建立，再按各检查放置部队。检查分组：

- ROM 锚点：mode 分派、评分、行动结束、委任桥接等函数的整段哈希、BL 顺序和 direct caller。
- 战场状态的来源：`0x020221FC` init-work 与 `0x0200F450` current-battle work 的长度、来源和写回，保存城恢复 `0x080414EC`，
  占位格只含已部署部队。
- 移动与路线：`0x0802FC28`、`0x08030F44`、`0x0802E19C`、`0x0802E7E4`、`0x08025BC0`、`0x080259EC`、`0x080260CC`、`0x0802DAB4` 等。
- 命令：普通攻击、一斉、突撃、弩射、発石、火矢、罵声、寝返り、虚報、同士討ち、混乱、連環、消火、城門攻撃と修復、火計、落石、落雷、一騎討。
- 战场 COM：根预检 `0x08022FA8`、阶梯 `0x0802231C`、计略组 `0x08024EC8..0x08027960`、单挑 `0x08026A84`、突击 `0x080267EC`、
  援军出现 `0x080273A8`、让开 `0x08026590`、待机尾 `0x08027B3C`。
- 每回合处理 `0x08034CF8` / `0x080344F4`、状态恢复、天气和风向漂移。
- 退场：`0x0805E788`、`0x0805DBFC`、`0x08057F54`。

夹具必须满足：整块写入内存时长度与 `structures.py` 登记的不同就停在该块的地址，不补零、不重建；实际提问的回答逐次给出，没有回答时停在提问处的地址；
没有合法目标时不选默认格子、默认目标或默认城市；断言比较内存的字节和由它读出的属性。

### `strategic_ai_audit.py`

单个 ROM 函数的检查有下面几张表，每一行都是 ROM 代码在同一份内存和同一个种子上运行得到的结果：

- `ROM_CALLS` / `ROM_CALL_ROWS`：外交对话的判断、取舍和文字函数。
- `RULE_ROWS`：`commands.py` 中参数只有数字的规则函数；比较 `r0`、抽数次数、随机种子和所有写入的 CRC-32。
- `POKED_ROWS`：同样的规则函数，但先按行内的写法改动内存（城市、势力、武将、地图位置、清单），使某一条分支成立。
- `WEIGHED_ROWS`：`0x080136D0` 的权重与取舍。
- `RULERLESS_ROWS`：失去君主的势力在 `0x0801A048` 与 `0x08019F36` 之后的回合。
- `SETUP_ROWS`：六个剧本各有与没有自设剧本标志时的开局写入 `0x0808937C`。

其余分组：ROM 锚点；目标规划 `0x0800FF0C` 的来源；战争与同盟共用的发动后门 `0x0808E2F0` 的调用关系；城市转属 `0x08051F80` / `0x080A0560`；
玩家的同盟、共同、进献、劝告、破弃、俘虏和请求命令在 ROM 中的调用和文字；玩家的六条策略命令 `0x080A59C0`；评定会议的发动决定 `0x0808F1D8`；季度根 `0x08069A9C`；电脑回合与结束 `0x0801A11C`；
武将名单 `0x080AF594` 的全部调用点和 `0x080AD4B0` 重置点，以及 `0x080AD828` / `0x080AD938` 十三列的值与顺序（ROM 代码运行结果的 CRC-32）。
电脑的整回合由 `long_game_audit.py` 逐月的整段内存对照。

### `war_launch_matrix_audit.py`

它对六个剧本里能发动的攻击逐一执行真实发动，比较开场 `0x0804AA38` 写入内容的 CRC-32，并断言全部部队站在合法格。
ROM 的开场并不保证攻守双方处在同一个连通区域，所以不检查这一点。

## 玩家战争路径与 ROM 的对照

`battle_rom_cases_audit.py` 之外，玩家战争、整场战斗、月末流程和多月游戏还与 ROM 做过逐例对照：同一份内存和同一个种子分别交给 Unicorn 中的 ROM 函数和
Python，两边使用同一串回答，比较返回值、写入的字节、抽数次数与参数、提问地址和句子。对照需要本机 ROM 和 Unicorn，脚本不入库；例数、相同数和
ROM 自身不返回的场次写在 `TASKS.md`「当前验证记录」。

判断一处差异时，先确认 ROM 一侧真的返回：ROM 有自身不结束的循环（没有太守的守方必须编成时、带君主的援军必须重编时），这样的用例不计为相同，也不计为 Python 的错误。

## Focused strategic smoke

在 `dev/` 里运行：

```powershell
python -S -c "import gba_strict_verify as v; problems=v.game_loop_autorun_smoke(); print('problem_count', len(problems)); [print(p) for p in problems]"
```

发动、最后一城的战争和结算改动：

```powershell
python -S -c "import gba_strict_verify as v; problems=v.last_city_war_smoke(); print('problem_count', len(problems)); [print(p) for p in problems]"
```

不得用 combined focused pass 声称 `gba_strict_verify.py` 的其余部分已经通过。

## 严格验证

```powershell
python -S .\gba_strict_verify.py
```

该 suite 汇总新游戏、战争、存读档、CSV 数据、素材提取和 `dev/` 的全部 regression，需要数分钟。必须等待结束并记录最终的退出码和输出。
没有 ROM，或者所指的素材包不完整时，它以 `3` 结束并逐项写明；有 ROM 而没有素材包时全部检查。

全部部分分成组，每组约一分钟，写在 `GROUPS` 里；不加参数时按次序执行全部组，每个部分恰好属于一组（`group_faults` 在每次运行开始时核对）：

```powershell
python -S .\gba_strict_verify.py --list
python -S .\gba_strict_verify.py --group game
python -S .\gba_strict_verify.py --group assets-data --group assets-faces
```

| 组 | 内容 |
|---|---|
| `game` | 禁用的字段名、状态字段与 `docs/ARCHITECTURE.md` 的字段总表、状态的复制、最后一城的战争、新游戏、存读档 |
| `regressions` | ROM 完整性、质量语料、剧本、战场资源、静态数据、命令分派、文字与字库、战场 AI、包清单、说明书对照 |
| `sources` | 在一份新的源码副本里：没有游戏资料时每个脚本以命名的结果结束，`play.py` 询问 GBA 文件；放入游戏资料后每个脚本在没有 ROM 和素材包时编译、导入和启动 |
| `performance` | 性能预算和超时 |
| `assets-data`、`assets-faces`、`assets-tables`、`assets-battle`、`assets-backgrounds` | 素材提取的各族和读取它们的程序；五组合起来是完整的提取 |

检查的内容包括：

- 禁用的字段名、状态字段与 `docs/ARCHITECTURE.md` 的字段总表、城市、君主和人物记录按偏移读写。
- 战争：对最后一城的发动 `0x08093388`、战斗与结算 `0x0807F1A4`；玩家自己的战争在地图上打完。
- 新游戏：没有玩家的四个月、君主选择、第一个剧本的一个月。
- 卡带存档写出并在新的内存里读入。
- 剧本、姓名与城市名，六剧本的表。
- 素材提取和读取它的 regression：ROM 完整性、质量语料、战场资源、静态数据、文字与字库。
- 命令分派表、源码入口、战场 AI、性能预算、包清单和说明书对照。

`gba_post_boundary_audit.py` 汇总源码包、完整性和素材的状态，同样把「失败」与「缺少本地文件」分开：素材包不完整时它以 `3` 结束并列出缺少的文件。

## 月末与长期对照

```powershell
python -S .\gba_annual_event_rom_audit.py --rom <本地只读 ROM 路径>
python -S .\gba_monthly_special_event_rom_audit.py --rom <本地只读 ROM 路径>
python -S .\gba_monthly_target_planner_trace_audit.py
python -S .\gba_level_rom_audit.py --rom <本地只读 ROM 路径>
python -S .\gba_rom_coverage_audit.py
python -S checks\long_game_audit.py --months 24 --jobs 4
```

前两条和 `gba_level_rom_audit.py` 需要 ROM；不写 `--rom` 时查找仓库目录和它的上一级目录，找不到就以退出码 `3` 结束并说明办法。
`gba_monthly_target_planner_trace_audit.py` 与 `long_game_audit.py` 不需要本地文件。

修改 strategic state、annual processing、force lifecycle、target slot 或 RNG 后使用。
难度 ROM audit 重新扫描整个代码区，核对难度的 23 处读取、一处写入、各处紧接着的比较值，以及技术事实源中的难度表：每行的函数，和难度与玩家的条件是否就是 ROM 分支的条件。
年度 ROM audit 固定六个 root BL、三个 month-root BL、四段死亡/继承 body、八个关键 BL、400 槽模板和六剧本登场表。
月度固定尾 ROM audit 固定 31 段 body、直接 BL、六张 profile-key 表和 `0x08006CF4` no-op。`gba_monthly_target_planner_trace_audit.py` 核对 BizHawk capture 的
27 次 planner、56 次 RNG 和 21 势力双槽。
`gba_record_play_log_games.py` 在规则或日志的句子、角色改正以后更新 `play_log_audit.py` 所用的各局；回答仍然相符的一局只重新写出校验值。
`gba_one_year_play_log.py` 让自动玩家玩一年，写出玩家日志、可读报告和诊断文件，再用 `play_log_audit.faults_of` 检查；它不读 ROM，发现问题时退出码为 1。
月末由 `commands.py` 与 `month_events.py` 执行，和真机的逐月对照是 `long_game_audit.py`：每月的种子、抽数和七段内存都要相同。

实际结果和未通过的项目写在 `TASKS.md`。结果与真机不符时先找到第一处不同的月份和内存段，不能修改记录。
玩家方同样使用游戏内置 COM 时，原版可能本来就会停滞、失败或被消灭；验收以同初态、同难度、同 RNG 的原版决策、状态变化、RNG 调用顺序/次数和
玩家可见日志为准，不能把 `com_builtin` 的验收目标替换为 `player_fast_unify`。

## 全 ROM 覆盖

```powershell
python -S .\gba_rom_coverage_audit.py
python -S .\gba_rom_coverage_audit.py --forbid-rom
python -S .\gba_rom_coverage_audit.py --write
```

审计从所有入口走遍 ROM 的代码区，并与五张表比较：

| 表 | 每行 |
|---|---|
| `docs/ROM_FUNCTION_COVERAGE.csv` | 一个 ROM 函数：类别、证明、实现它的 Python 函数、是否写状态、抽数、读键、调用数、执行过它的对照记录数 `equal_runs`、它在基本块表里各结论的行数 `unrun` |
| `docs/ROM_DATA_COVERAGE.csv` | 代码用到的一处 ROM 表、RAM 单元或硬件地址：类别、读者、写者、Python 名；规则用到或存档的 RAM 单元还有保存者 `held_by` |
| `docs/ROM_BRANCH_COVERAGE.csv` | 一个逐块定性的基本块：`rule`、`display`、`dead` 或 `endless`，以及依据；录制对局也执行其中一部分 |
| `docs/ROM_RAM_WORK.csv` | 一段没有名字的、或不与 ROM 比较的工作内存：首尾地址、共用它的函数、理由 |
| `docs/ROM_STOP_COVERAGE.csv` | 源码的一处停点、`stop_addr` 记录或 `pending`、`placeholder` 字样：模块、所在函数、种类、地址、ROM 函数、个数 |

`equal_runs` 既计整局对照，也计单个函数的对照；基本块表按块定性，不看 `equal_runs`，所以一个函数可以两处都有。
数据表按代码里写出的地址分行：由下标算出的单元属于表首那一行，单独写出地址的单元按直接写出它的代码归类。

它同时检查反方向：表中的 Python 函数存在并能从 `run_game.main` 到达；源码的每个停点、`stop_addr`、`pending` 和 `placeholder` 都落到表中的函数或总账；
总账的每个未勾选项都有归属；`endless` 的块都写在技术事实源 6.9。只写在字符串里的函数名不算到达。

基本块的结论还要与代码的分支和调用一致：活的块不能只通向 `dead` 块，也不能只由 `dead` 块通入，不能调用入口为 `dead` 的函数；
只被 `dead` 块调用、又没有指针的函数也是 `dead`；只由不可达代码登记的回调同样不可达。交给另一个函数、由它经指针调用的函数，返回值算作被读取，所以电脑的选择条件不能归为显示。
`display` 的块如果能走到随机数发生器 `0x08071498`，它的依据或所在函数的说明里必须有「抽签」，写明这些抽签怎样计：不同的次数会改变种子。
`display` 的块不能写存档段，经调用者交来的地址写入也算；如果能走到写存档的函数，它的依据或所在函数的说明里必须有「存档」，写明存档怎样。
`presentation` 的函数同样：调用者交来的地址里有存档段或规则函数使用的 RAM 时，不能归为 `presentation`，例如 `0x08070C64` 写难度两位、`0x080132AC` 把兵分进出征包。
没有执行记录的函数，不论类别，每个块都要有结论。

`rule` 的依据必须是仓库里的一个案例，审计核对它确实存在：

- `branch_cases：` 案例的 `blocks` 列出这个块；`gba_build_branch_cases.py` 用 ROM 核对每个案例确实走过它列出的块；
- `new_game_audit：`、`life_cases_audit：` 案例或整段会话的名字。

没有 ROM 时只核对表与表、表与源码，输出以 `not checked` 写明省略了什么。

`held_by` 由 `structures.py` 的地址表得出：`state.`、`battle.`、`officer.`、`city.`、`force.` 加字段名，取盖住该单元的最小字段；`window` 是由构造函数一次填好常量的对象；
`call` 是在这些函数的每次调用里先写后读的单元；其余的取 `docs/ROM_RAM_WORK.csv` 的话。没有保存者的单元、存档而不与 ROM 比较的单元、没有理由而不比较的规则单元都是错误。

- `--write` 重写四张表（`ROM_RAM_WORK.csv` 由人手写）；停点表照源码重写，所以先读完它报告的每一处新停点再运行。Python 函数改名后，它按名字里的地址找回归属；手工判定的行（证明为 `read`）和基本块的结论保留。
  备注以「没有同名函数时：」开头的行，在源码删去该函数之后采用备注里的类别和理由；其他函数删去后若既没有执行记录也没有归属，审计失败，须读代码后写入类别。
- `--runs 文件...` 从执行记录重新计 `equal_runs`，并指出既没有执行过也没有结论的块，以及执行过的 `dead` 块。执行记录不在仓库里，所以平时不能发现改错的 `equal_runs`。
- `--marks` 列出每个标记、所属的 ROM 函数和该块的结论；`--open` 列出未判定的函数和没有玩法到达的带地址定义；`--show 地址...` 列出一个函数的全部资料。

基本块的结论改变时直接修改那一行，再运行审计。

## Battle AI regression

```powershell
python -S .\gba_battle_ai_regression.py
```

修改 tactical COM 顺序、目标、移动、计略、撤退或 RNG 后使用。新分支必须有
focused fixture；不得只更新 expected output 来迎合无法解释的行为变化。
该回归的场景由 `war_command.launch_08093388` 建立，战斗由新游戏所用的 `battle_scene.battle_0807f1a4(state, 0x5000)` 执行，结果与同一状态下 ROM `0x0807F1A4` 的结果
（`BATTLE_AI_ROM_SCENES`）比较；它不覆盖出征命令和编成。战场代码会读取年份 `0x0201345C`、特技位、主将位和 25 个势力，夹具必须给出这些字段；缺失时直接失败是
正确结果，不能让代码容忍缺失。实际结果写在 `TASKS.md`。

真实 BizHawk 连续 COM 对照使用 gitignored 轨迹，不得提交：

```powershell
python gba_battle_ai_emulator_diff.py _diag\battle_ai\bizhawk_battle_ai_trace.xuzhou_complete.jsonl
```

轨迹按局面命名。每条记录比较选中的部队、动作和对象，走路的动作还比较整条路径；`matched` 与 `mismatched` 分别计数，结果写在 `STRATEGY_AND_BATTLE_STATUS.md` 的「真机战场记录」。对照不要用全量
`contact.jsonl`；不得覆盖已有的记录，也不要在 BizHawk 里按 F5 重新加载采集脚本：加载会清空它的输出文件，见 `ROM_RESEARCH_GUIDE.md`「工具」。

## Source 与包的 regression

```powershell
python -S .\gba_source_entrypoint_regression.py
python -S .\gba_package_manifest_regression.py
python -S .\gba_command_surface_regression.py
python -S .\gba_manual_parity_regression.py
```

修改 schema、import、package layout、CLI 或 runtime boot 后使用。
`gba_source_entrypoint_regression.py` 先用十二个虚构的检查核对 `audit_result.py` 的结尾：退出码和最后一行；缺文件旁边的错误仍须以 1 结束，什么都没检查也以 1 结束。
存档是 ROM 的卡带镜像，由 `cartridge_save.py` 读写；写出和读入由 `gba_strict_verify.py` 的 `game_loop_save_resume_smoke` 检查。

实际结果写在 `TASKS.md`。
package reproducibility 的 zip size/hash 随文档内容变化，只以最后一次运行输出为准；
它不是可重复值，不写成固定期望。
source-only 子进程会清除父进程的 `GBA_SANGOKUSHI_ASSET_DIR` 和 `ROTK4_ASSET_DIR`，确保
汇总审计先加载部分本地素材后，临时源码副本仍不会回连主仓库资产目录或重复登记素材红项。

## 策略比较

短期 focused run：

```powershell
Set-Location .\checks
python -S strategy_comparison.py --out-dir strategy_reports_focus --scenario 0 --force 11 --strategy player_fast_unify --difficulty advanced --months 36 --log
```

全部剧本、主角、难度和模式：

```powershell
python -S strategy_comparison.py --out-dir strategy_reports --difficulty both --history-mode both
```

`--log` 为每局另写玩家日志 `<game>.jsonl`、由它生成的报告 `<game>.md` 和诊断 `<game>.diagnostic.jsonl`，要求见 `LOGGING_REQUIREMENTS.md`。
每个结局恰有一类，由 `strategy_comparison.py` 写入 `ends.jsonl` 和 summary.md；程序停止（`stop`）是需要调查的错误，不是游戏结果。

矩阵中的电脑世界再由 ROM 自己的代码走一遍（在 `dev/` 里运行，需要 ROM 和 `unicorn` 包；24 个世界八个同时约五分钟）：

```powershell
python gba_replay_strategy_worlds.py --jobs 8
python gba_replay_strategy_worlds.py scenario_4 --reports 矩阵的目录 --jobs 4
```

它从开机起选同样的剧本、模式和级别，不选君主，写入同样的种子，在开局、每个月初 `0x08062F38` 和结束处把种子与存档的十六段内存算成指纹，和对局文件里 Python 的指纹逐个比较；
有一个不同、ROM 向玩家提问或结束得早，都以 `1` 结束。

生成目录已被忽略。只可把小型确定性 fixture 提交到 Git。

结果解释必须说明：

- 是否为 shared COM world。
- 所选君主、剧本、难度、历史模式、最大月份和 RNG seed/continuation。
- 区分 world unification 与 player-ruler unification。
- 分别分类 timeout、elimination 和 victory。
- 分离 GBA COM 和外部自动玩家结果。
- `com_builtin` 的 timeout、失败或被消灭是 outcome；只有与同初态、同难度、同 RNG 的
  ROM 决策、状态变化、RNG 调用顺序/次数或玩家可见日志不一致才构成复刻失败，不能要求
  它达到 `player_fast_unify` 的统一目标。

## 使用 ROM 的审计

部分 audit 程序需要 Git 跟踪范围外的本地 `Sangokushi (Japan).gba`。接受地址
断言前：

- 在本地验证 ROM identity/hash。
- 验证 Thumb 地址 normalization。
- 记录直接 caller/callee 证据。
- 记录 literal address 和 structure offset。
- 添加 expected instruction target 发生变化时会失败的测试。

不得提交 ROM byte 或大批量反汇编输出。

## 干净仓库审计

commit 前：

```powershell
git status --short
git diff --check
git diff --cached --name-only
```

`git diff --check` 只允许报出 `game/texts/game_text.csv`：行尾空格是 ROM 文字的一部分。

禁入扩展名扫描：

```powershell
Get-ChildItem -Recurse -File | Where-Object { $_.Extension -in '.gba','.agb','.sfc','.smc','.sav','.srm','.state','.bk2' } | Select-Object FullName
```

结果只能是被 `.gitignore` 排除的本地文件；`git ls-files` 里不得有这些扩展名。

生成目录扫描：

```powershell
Get-ChildItem -Recurse -Directory | Where-Object { $_.Name -match '^(__pycache__|_diag|_planner_check|strategy_reports|play_logs|saves)$' } | Select-Object FullName
```

stage 前审查每个结果。

## 当前 baseline 规则

`docs/REMAINING_BOUNDARIES.md` 是唯一剩余边界总账，`docs/COMPLETION_PLAN.md` 是走到
整部 ROM 完成的执行顺序，`TASKS.md` 是当前迭代与实际验证结果的唯一 baseline。验证结果
改变时替换 `TASKS.md` 中旧的当前结果，不要在本文件
追加带日期的测试历史，也不得用测试计数覆盖总账中的开放边界。

总账结构和源码开放面 owner 映射可单独验证：

```powershell
python -S -c "import gba_post_boundary_audit as a; l=a.remaining_boundary_ledger_surface(); s=a.source_pending_marker_ownership_surface(); print(l['ok'], l['open_count'], l['closed_count'], l['total_count']); print(s['ok'], s['marker_count'], s['owner_count'], s['mapped_owner_count'], s['kind_counts'])"
```

两个 `ok` 都应为 `True`。总账的计数、源码标记数和 owner 数随工作变化，最后一次的数写在 `TASKS.md`。
这里的通过只证明每个字面开放 owner 已经登记，不证明父 gameplay/UI 边界闭合。新增源码 marker 时必须同步登记到总账，不能靠排除源码文件或改名绕过；
删除 marker 后，总账中多出的 owner 列在 `stale_owner_tokens`，不算失败，整理总账时删去。
