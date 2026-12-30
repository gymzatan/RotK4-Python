# 当前任务清单

本文记录当前工作组、余下的任务和现行代码上的验证结果，只描述当前状态。每轮实现结束前都必须更新本文。

- 验收项和勾选只在 [`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md)。
- 执行顺序只在 [`docs/COMPLETION_PLAN.md`](docs/COMPLETION_PLAN.md)。
- 各子系统的范围在 [`PROJECT_STATUS.md`](PROJECT_STATUS.md)。
- 规则、公式和地址在 [`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)。

## 每轮必须遵守的流程

开始时：

1. 阅读上面四份文档和本文。
2. 从总账选择一个有共同依赖的连续工作组，且必须是完成计划中当前未闭合的阶段；不把单个小 helper 当作独立交付，也不跳过当前阶段。
   总账没有未勾选项时，先取消要改的那几项的勾选，并在总账写明差异和证据。
3. 用该工作组、预期证据、预计修改文件和验证命令替换「当前迭代」。
4. 确认同时启动的作业相互独立。

进行中：

1. 改变行为前先取得 ROM 地址或运行时状态的证据。
2. 不添加猜测的 fallback。
3. 除非 ROM 证据证明需要修改，否则保持 RNG 调用次数和顺序。
4. 每个新分支都要有由 ROM 记录期望值的用例。
5. 实现变化时同步更新相关文档和唯一技术事实源。

结束前：

1. 记录实际的输出，不记录预期结果；期望值先查明原因再改。
2. 只有明确的验收条件全部满足后，才能在总账里勾选。
3. 删除过时说法，不追加历史。
4. 不留下失真的“进行中”状态。
5. 子系统状态改变时更新 `PROJECT_STATUS.md`。

## 当前迭代

总账没有未勾选项，没有进行中的工作组。最终策略矩阵已跑完，结果和它所用的代码见总账「外部自动玩家与最终策略矩阵」和本文「当前验证记录」。

总账「将 Python public entry、地址 helper、条件性 pending/placeholder、审计 manifest 和总账做双向检查」一项写明规则里的数由哪些审计守住。
改动规则时，用例写进 `rule_sweep.csv` 或 `branch_cases.jsonl`，期望值由 ROM 执行记录；做法见 [`docs/TESTING.md`](docs/TESTING.md)。

以后发现与 ROM 的差异时，先取消它所属各项的勾选，再开始新的工作组；一个工作组闭合后直接开始下一个，不停下来询问。

可选的增强版模式（[`docs/EXPANSION.md`](docs/EXPANSION.md)）按用户的要求做成：威力加强版有、GBA 版没有的内容，在开新游戏选剧本之前询问，默认关闭。
它不属于总账；没有余下的任务。描画头像和交换头像属于图像，不做。

玩家的启动方式也按用户的要求做成：在 Windows 上把自己的 GBA 文件拖到根目录的 `play.bat` 上，在 macOS 和 Linux 上运行 `play.sh`；`game/rom_import.py` 在本机生成 `game/game_data/`，然后直接开局；以后只需双击 `play.bat` 或运行 `play.sh`，不再需要 GBA 文件。生成的资料归玩家，可以自行修改：启动时只看文件是否齐全，填错的一栏按文件、行、列说明。
在含空格和中文的文件夹里实测：拖入一次、删去 GBA 文件后双击照常开局；改过的能力在旧存档和新局里生效，改过的剧本数值在新局里生效；另一套资料用 `--asset-dir` 启动正常。
主菜单的 `地图` 用文字画出全国地图，战报写主将的名字和他的标记；付侦察费之前，敌军只写军名。
只需要 Python，不需要威力加强版的文件和任何 Python 包。游戏在 `game/`，开发资料都在 `dev/`，GitHub 的 ZIP 不含 `dev/`。由 ROM 生成的数据不进仓库。没有余下的任务。

`README.md`、`MANUAL.md`、`DISCLAIMER.md`、`game/README.txt` 和 `dev/README.md` 各有中文、英文、日文三段。四份 Markdown 的链接都有效；后两份三段里的链接、步骤、地址和文件名逐项核对一致。英文和日文没有请母语者审读。

后续发布的计划在 [`docs/ROADMAP.md`](docs/ROADMAP.md)：先是增强版模式里采用威力加强版自己的规则，再是《三国志DS2》。两件都没有开始。
已对照的部分：六条计略的成功率公式两版相同，只有电脑的情报加成不同；城市判断的网络大小相同而 1247 个权重全部不同，威力加强版另有一张判断其他势力的网络；威力加强版的难度有三档。全部对照要逐个配对约 3,580 个函数，并需要威力加强版的运行记录，所以不放进这一次发布。

## 改动之后要做的事

总账没有开放任务，「整体完成条件」各条都已满足。

### 重跑矩阵

改动规则、数值、剧本或策略以后，已经玩过的对局作废，定稿以后重跑全部组合；只改译文、画面文字或文档时不重跑，结局不受影响，总账和本文的数目照旧有效。
`strategy_comparison.py` 的程序指纹把译文表也算在内，所以只改译文以后它仍会把旧对局当作另一个程序的，用同一条命令继续会从头再玩。用法见
[`checks/docs/STRATEGY_COMPARISON.md`](checks/docs/STRATEGY_COMPARISON.md)，再更新总账里矩阵各项和本文的数目。
不得为了统一率改变 `com_builtin` 的目标、调高月份或加入中立城。外部策略不是 GBA 的电脑势力，报告里写明。完整矩阵是本地输出，不提交到源码仓库。

### 重跑检查

- 改动规则、句子或角色：ROM 句子有增减时先运行 `gba_build_event_text_table.py`；录下的一局不再相符时先查明原因，再运行 `gba_record_play_log_games.py`，然后运行 `play_log_audit.py`。
- 改动画面或提问：运行 `panel_text_audit.py`、`key_waits_audit.py` 和 `branch_cases_audit.py`；新增的行必须来自 ROM 的执行记录。
- 改动 `game/rom_import.py`：运行 `gba_export_rom_tables.py` 与 `gba_export_rom_tables.py --check`；改动 `game/texts/`：运行 `csv_game_data_audit.py` 与 `player_text_source_audit.py`。

ROM 自身不返回的情形和由 CPU 时间或画面内容决定的情形不是任务，见事实源 6.9 和 11.5。

## 当前验证记录

数值只写实际运行的输出；每个程序的运行方法见 `docs/TESTING.md`。

审计（`checks/`）：

```text
strategic_ai_audit:              OK，75 项；夹具都建在一块内存上
battle_gameplay_audit:           OK，104 项；夹具都建在一块内存上
battle_rom_cases_audit:          520 项通过，0 项失败；每项比较整个工作内存
war_launch_matrix_audit:         OK，checked=210
war_flow_ui_audit:               OK，四种语言和 12 项输入
player_text_source_audit:        OK，代码要求的 128 个键与 `ui_text.csv` 一一对应
level_pairs_audit:               OK，23 处读取，41 对，42 项通过
key_waits_audit:                 OK，42 处等待，95 个按键战斗用例，5 次 START 探询，21 张长名单，7040 个取样
life_cases_audit:                OK，241 例，2600303 次抽数，10045 次提问；每个月末和回合比较整个工作内存
rule_sweep_audit:                OK，983 个规则函数，9699 次调用
rule_numbers_audit:              OK，2606 个规则函数，22589 个数和调用按 ROM 代码的次序比较
player_months_audit:             OK，104 个月，1850052 次抽数，19954 次提问
panel_text_audit:                OK，58 种面板与内政的城标，107 个状态，35869 个字段，4 种语言；画面 127 行、声音 27 行，283 个用例
branch_cases_audit:              OK，1711 例，5064 个基本块，397 个界值标记；每次提问和结束时整个工作内存相同，每个句子有四种语言
long_game_audit --months 3:      OK，12 局
long_game_audit --months 0:      OK：通常・史実 189 年 600 月、194 年 600 月、201 年 600 月、208 年 470 月（统一）、221 年 211 月（统一）、235 年 253 月（统一）；上級・仮想 189 年 120 月、194 年 120 月、201 年 120 月、208 年 73 月（统一）、221 年 120 月、235 年 120 月；共 3407 个月、8797229 次抽数
new_game_audit:                  OK，114 段会话，3490 次提问，216362 次抽数；每次提问和每个句子有四种语言
real_machine_audit:              OK，39 局（25 局从标题开，14 局从存档载入），14586 次提问，4432 份名单和数量，326 个标记，24 次存档，142846 次规则抽数
csv_game_data_audit:             OK，game_data 的 29 个文件、1282 条译文，六剧本
rom_free_audit:                  OK，六剧本各 4 个月、189 年 13 个月、增强版第 8、9 剧本各 4 个月，打开的数据文件都在 game_data、texts 和 expansion
strategy_comparison_audit:       OK，262 项
auto_player_audit:               OK
play_log_audit:                  OK，1347 个文字、1332 条消息；四局：一年 12 个月 15358 条 record、统一 8 个月 12338 条、灭亡 6 个月 830 条、放浪 10 个月 171 条；
                                 命令行界面 14 局、125 个不同的问题；增强版 3 局各四种语言，「修改档案」的 26 种提问都在日志里；
                                 分支用例留下的 20647 行都能成为 record；植入的 29 处错误全部发现
recorded_games_audit --all:      OK，118 局，2725 个月，428 场战斗，19 次存档，13 次读档，186094 次提问，24685 个句子，18580938 次抽数；每次提问比较整个工作内存
scenario_reach_audit:            OK，630 行；剧本的格中 2688 格由对局走到，957 格能到达，135 格不能
memory_audit --long:             OK，24 局各玩两遍（增强版第 8、9 剧本 6 局），48575 次提问（战斗中 2026 次），每次都只由内存重建，没有差别
open_surface_audit:              OK，3256 个函数，129 处停止（等待回答 119，交给下一段 5，写明的停点 3，ROM 不返回 1，ROM 自己停住 1），53 处判断，22 个带 pending 字样的函数，145 处拒绝，13 处 `except`；没有开放的停点
expansion_audit:                 OK，32 个部分
```

增强版的长局（通常・史実的电脑世界和上級・史実的 `player_fast_unify`，脚本不入库）：第 7 剧本 155 个月和 16 个月、第 8 剧本 601 个月和 44 个月、第 9 剧本 261 个月和 19 个月，
都走到结局或月数上限，没有停止。威力加强版没有运行过：增强版的规则依据是威力加强版的程序和数据，不是它的运行记录。

最终策略矩阵（`strategy_comparison.py --difficulty both --history-mode both`）在加入增强版模式之前的代码上跑完；增强版关闭时的规则由上面与 ROM 的对照证明没有变，所以没有重玩：

```text
对局 256，结局 464，月数上限 600，共 32902 个月、16171 次战争、17984 场战斗，程序停止 0
player_fast_unify: 本主角统一 145，灭亡 87，月数用尽 0（通常 82/34，上级 63/53）
com_builtin:       本主角统一 14，他人统一 93，灭亡 44，月数用尽 81
重玩 24 局: 逐月指纹、句子和结局相同
24 个电脑世界由 ROM 代码用同样的种子和选项从开机走完: 开局、每个月初和结束共 9460 处全同，25158275 次抽数（`gba_replay_strategy_worlds.py`）
```

`dev/` 的脚本（先运行 `gba_extract_assets.py` 生成完整素材包）：

```text
每个脚本的最后一行都是 `名字: OK`；下面是它检查过的内容。
gba_scenario_regression:         六剧本的 12 张表
gba_static_data_regression:      6 张静态表；game_data 与 56 张源码中的表和 ROM 相同
gba_battle_resource_regression:  147 张战场图
gba_battle_ai_regression:        战场 AI 的 3 张表
gba_text_message_regression:     60 个文字、表和代码的哈希
gba_command_surface_regression:  命令菜单的 14 张表
gba_quality_corpus:              141 个条目，118 个 ROM 数据的哈希
gba_performance_regression:      时间预算内
gba_manual_parity_regression:    手册对照的 6 张表
gba_package_manifest_regression: 48 个脚本
gba_source_entrypoint_regression: 143 个文件可编译，111 次导入，44 个脚本在没有 ROM 时、72 个脚本在没有 game_data 时以命名的结果结束
gba_level_rom_audit:             难度的读取 23 处、写入 1 处、事实源 23 行
gba_annual_event_rom_audit, gba_monthly_special_event_rom_audit, gba_monthly_target_planner_trace_audit, gba_rom_integrity: OK
gba_asset_full_audit:            素材包 41068 个文件
gba_export_rom_tables --check:   game_data 的 618133 个字节与 ROM 相同，没有缺少的地址，点名的句子不缺不多
dos_export_expansion --check:    18 个文件、2771 行与威力加强版的文件相同
gba_post_boundary_audit:         总账 open=0、closed=121、total=121；源码 pending 1 个 marker、1 个 owner，全部映射
gba_strict_verify:               29 个部分分九组运行，全部通过（素材包齐全）
gba_rom_coverage_audit:          4336 个函数，6044 处数据，8598 个逐块定性的基本块，open=0
gba_battle_ai_emulator_diff:     24 份真机记录，622 个行动，mismatched=0
gba_war_editor_emulator_diff:    本机的 122 行记录分成 6 段，4 段相同，2 段配不成对，以 1 结束：记录中途读过档（帧号从 36048494 退回 2667575，后面又退回几次），
                                 第 3 段的确认配到了另一局的出阵，第 4 段没有结尾；编成页与 ROM 的对照见 real_machine_audit
```

下载的 ZIP（没有 `dev/`）解压到带空格的中文路径以后，用 `play.bat` 试过：双击、把 GBA 文件拖到 `play.bat` 上、拖进窗口、再次双击、`--lang en`，以及没有 Python、压缩包、改过的映像、别的游戏和文件夹，
都说明了原因或直接开局。`play.sh` 在 Windows 的 Git Bash 里试过同样的情形；没有在 macOS 和 Linux 上运行过。用 Python 3.11 从标题开始随意作答玩五局（两局原版、三局增强版，四种语言），没有停止。

干净 clone：

- 没有 ROM，也没有 `game_data/`：每个脚本都以命名的结果结束。用到游戏的以 `3` 结束并写明怎样得到 `game_data/`，`gba_source_entrypoint_regression.py` 仍检查全部文件的编译和启动；
  `gba_package_manifest_regression.py`、`gba_manual_parity_regression.py` 和 `gba_monthly_target_planner_trace_audit.py` 不需要它们，全部通过。
- 把 ROM 放进上一级目录、用 `play.py` 生成 `game_data/` 以后：27 个审计按默认范围全部通过，`dev/` 的脚本和 `gba_strict_verify.py` 的九组也全部通过（素材包齐全）；`git status` 没有变化。
  例外是 `gba_battle_ai_emulator_diff.py` 和 `gba_war_editor_emulator_diff.py`：没有真机记录时以 `3` 结束，并写明怎样采集。

目录整理只移动文件、改路径，并把日文和译名改为从新的位置读取，没有改动规则、数值和抽数，所以没有重玩策略矩阵，`recorded_games_audit.py --all`、`long_game_audit.py --months 0` 和 `memory_audit.py --long` 也沿用上面的结果。

录制对局：随机玩家的整局、标题与存档、情报和名单、会议与来访四组各 60 局，提问、句子、抽数和内存与 ROM 全同。

现行中文译文（以 DOS 繁体中文版的译法为准，见 `docs/ROM_FREE_GAME_DATA_RUNBOOK.md`「文本」）写入以后运行过、结果为 OK 的检查：
`csv_game_data`、`player_text_source`、`panel_text`、`play_log`、`war_flow_ui`、`key_waits`、`new_game`、`open_surface`、`rom_free`、`branch_cases`、`life_cases`、`real_machine`、`battle_gameplay` 等审计，
以及 `gba_command_surface_regression`、`gba_manual_parity_regression`、`gba_package_manifest_regression`、`gba_static_data_regression` 和 `gba_export_rom_tables --check`。
策略矩阵和 118 局录制对局没有用现行译文再玩：译文不影响规则和抽数。

四种语言的画面：118 局录制对局的 203303 个画面、114 段会话的 3625 个、1711 个分支用例的 29751 个和 241 个势力用例的 14954 个，用日文、简体、繁体和英文各显示一次，没有一处缺少译文，印出的页面里也没有留下的假名、空位或内部的词。
重放 ROM 记录的各审计自己也作这项检查；`panel_text_audit` 另把消息引擎 1332 条消息的每个条件和每个选择以及 ROM 的字符串用四种语言各显示一次。

玩家起的名字照原样显示：登録武将叫劉備、金、民、商人、兵糧、許昌、玉璽、休養的一局，与同一局里换成没有意义的名字时，屏幕和日志除名字以外逐行相同（`play_log_audit.py names`）；
随机打字的 24 局（约 24 万行日志）和偏好战争的 24 局（412 场战斗、约 18 万行日志）也相同。

与本机 ROM 的逐例对照（ROM 函数在 Unicorn 中执行，两边从同一份内存开始，比较内存、种子、抽数、句子和提问；脚本不入库）：

```text
没有录进仓库的随机整局 117 局（十九类玩家），连同已录的 8 局，每次提问比较整个工作内存: 全同，4464 个月、203 场战斗、203352 次提问、20060156 次抽数
另抽的随机整局 418 局（六剧本，一到三名人类势力，两种难度，两种历史模式，战斗由人指挥，中途存档和读档，31 局的卡带里有登録武将），每次提问比较整个工作内存: 全同，3270 个月、1448 场战斗、309 次存档、243 次读档、813599 次提问、72139 个句子、44675863 次抽数
登録新君主与武将以后开局再玩几个月: 40 次开局，36 次全同，220 个月、258 场战斗、75626 次提问、3251553 次抽数；2 次回到标题，2 次没有可玩的势力
没有人类势力的世界到统一、灭亡或 900 个月: 12 局全同，4675 个月、1903 场战斗、29616093 次抽数
打乱的内存上任取的规则函数: 内政、外交与月历 150 个，战争两次抽取共 190 个；不同的只有游戏不会给出的参数和内存（空名单、不存在的势力、自己给自己兵力、剧本号 7）
branch_cases.jsonl 的 1711 行由 ROM 重走: 全同；其中不是信息页的 1552 行，途中各函数收到和交回的数也与 ROM 相同（`gba_build_inner_calls.py`）
真机内存 935 份: 由 ROM 存档、由 ROM 载入，与 Python 的存档和载入全同；存档和载入之后的整个工作内存也相同
```

真机对照（BizHawk 2.11.1 的独立副本驱动同一 ROM，只观察；没有人类势力的世界另在第一回合把 25 个人类君主标记清零一次）：

- 真机在機能菜单里存出的卡带映像，与 ROM 代码在 Unicorn 中从同一内存存出的映像，前 `0xD000` 字节全同；读档之后 16 段内存与 Python 全同。
- 935 份真机状态各存一次、读一次，映像和整个工作内存与 ROM 代码全同。
- 新局第一个月（玩家休养）到下个月菜单的 3878 次抽数，真机与 Unicorn 逐次相同，内存相同。
- 真机上用按键玩过的 248 段录制（一至三位玩家、六剧本、两种级别和模式、地图战斗、战斗中存读档）：48766 个事件、704863 次规则抽数、36792 次提问、130 场战斗、402 个月、72 次存档，真机、ROM 代码和 Python 三方全同。
- 没有人类势力的世界由真机从开机录到第 600 个月或统一为止，六个剧本（通常・史実）全部录完，另有上級・仮想六局；`long_game_audit.py` 从标题开局逐月对照，年月、种子、抽数和七段内存全同。有的世界在期限内统一，有的没有，没有统一不是失败。
- 战场电脑一方的 24 份记录、622 个行动，动作与 RNG 全部一致；各自覆盖的分支见 [`docs/STRATEGY_AND_BATTLE_STATUS.md`](docs/STRATEGY_AND_BATTLE_STATUS.md)「真机战场记录」。
