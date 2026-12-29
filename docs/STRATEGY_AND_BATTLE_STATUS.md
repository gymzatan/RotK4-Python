# 战略与战场：执行路径

本文件回答三个问题：

1. 自动玩家和电脑势力各是什么。
2. 战略回合与战场回合在 ROM 中经过哪些函数，由哪个 Python 函数执行。
3. 哪些真机战场记录作过逐动对照。

规则、公式、字段和 RNG 次序只写在
[`GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)，
完成范围只写在 [`PROJECT_STATUS.md`](../PROJECT_STATUS.md)，各地址的对照见 [`ROM_FUNCTION_COVERAGE.csv`](ROM_FUNCTION_COVERAGE.csv) 和
[`ROM_BRANCH_COVERAGE.csv`](ROM_BRANCH_COVERAGE.csv)。

## 策略身份

### `player_fast_unify`

项目自建的自动玩家，不是 GBA 的电脑势力。它代替玩家按键，以统一全国为目标玩 `run_game.py` 的新游戏，并提供比较基准。

它只使用玩家看得到的内容：本国城市、武将和行情的全部页面，他国按报告等级显示的数字，君主列表和游戏的提问。交战中的城市只看得到归属和战事。
看不到的数字按未知处理，先派密偵。

每城留一人之外，每 12 名武将编成一支军队，至少一支；每支军队每月选定一座目标城和一座集结城，补给、轮换、徵兵和训练都为它服务。
战斗用 ROM 的委任交给电脑，守方不出城。

取舍的依据只写入诊断记录，不进入玩家日志。规则和公式见
[`rom_free_csv_runtime/docs/STRATEGY_COMPARISON.md`](../rom_free_csv_runtime/docs/STRATEGY_COMPARISON.md)，`auto_player_audit.py` 检查信息边界、诊断记录和日志。
开局城池很少的君主仍可能停滞或被消灭。

### `com_builtin`

GBA 电脑势力的重建。`run_game.py` 和 `strategy_comparison.py` 都由 `commands.py` 按 ROM 的整回合 `0x0801A11C` 执行它。

它不以“在指定月份内统一”为正确性目标；停滞、失败或被消灭都可能是原作的结果。验收依据是同初态、同难度、同种子下与 ROM 的决策、
状态变化、抽数的次序和次数以及玩家看到的句子一致。

## 战略回合

新游戏、读出的存档和战后都由同一条主循环 `0x0807F444` 执行。模块在内存里的名字是 `rotk_game.game.commands`，`rotk_game.data.commands` 是同一个对象；
诊断程序必须替换这个对象里的函数。

| ROM | Python | 内容 |
|---|---|---|
| `0x0801A11C` | `commands._gba_open_actor_0801a11c` | 开始或续上一个月 |
| `0x0801A180` | `commands._gba_force_list_0801a180` | 按洗过的势力表逐个势力 |
| `0x0801A25C` | `commands._gba_com_turn_0801a25c` | 电脑势力的整回合 |
| `0x0800FF0C` | `commands._gba_planner_0800ff0c` | 写同盟目标 `force+0x08` 与攻击目标 `force+0x09` |
| `0x08015F74` | `commands._gba_strategy_08015f74` | 战略段：破盟、同盟或進物、对外登用、援军、出兵、计略 |
| `0x08014EC8` | `commands._gba_launch_08014ec8` | 电脑出兵 |
| `0x08019B4C` | `commands._gba_command_loop_enter_08019b4c` | 玩家的命令循环，一月先开评定会议 `0x0808F630` |
| `0x08093C08` | `war_command.war_command_08093c08` | 玩家出征 |
| `0x08093388` | `war_command.launch_08093388` | 发动；此处不打仗 |
| `0x08069A9C` | `commands._gba_month_event_08069a9c` | 季度根 |
| `0x0807EFDC` | `month_events.py` | 每月固定尾的历史事件 |

没有城的势力由 `roving.py` 执行。目标为人类势力的交涉由玩家经 `0x0809CB98` 应答，其他势力和部族走 `0x0809C860`。

分析一局为什么不出兵时，应记录每个势力两个目标槽的写入与使用、同盟和关系的门、候选数、源城兵力的门、目标评分 `0x08015694` 和选中的城市。

## 战场回合

战斗由调用者在 `0x08019EF2`（命令循环）或 `0x08019FF6`（电脑回合）进入 `0x0807F1A4`；三十回合未决的战斗在次月末由 `0x0807F038` 接着打。
电脑之间且玩家没有选“見る”的战斗走 `0x0807F1EC`，只计算结果。

| ROM | Python | 内容 |
|---|---|---|
| `0x0807F1A4` | `battle_scene.battle_0807f1a4` | 整场地图战斗：开场、双方回合、收尾、写回 |
| `0x0804AA38` | `battle_opening.enter_0804aa38` | 工作块、天气、城门、布阵、陷阱、兵粮官 |
| `0x0804D1D4` | `battle_scene.battle_scene_0804d1d4` | 回合循环与结果的分支 |
| `0x0804C818` | `battle_loop.mode_acts_0804c818` | 一个 mode 的行动：玩家一方或电脑一方 |
| `0x0804C3FC` | `battle_player.side_turn_0804c3fc` | 玩家回合：选部队 `0x0804C200`、命令 `0x0804BD8C`、结束回合 `0x0804AF68` |
| `0x08032EF0` | `battle_player.own_menu_08032ef0` | 自己部队的十一项命令 |
| `0x0802C85C` | `battle_orders.enemy_menu_0802c85c` | 对敌部队的七项攻击 |
| `0x0804B7F4` | `battle_opening.sortie_0804bac4` | 战斗中的出陣 |
| `0x08023780` | `battle_loop.computer_moves_08023780` | 电脑一方与委任中的部队：排序、豪雨、逐个行动 |
| `0x08022FA8` | `battle_loop.decides_08022fa8` | 一支部队的决定，由 `0x08023354` 收尾 |
| `0x08034CF8` | `battle_loop.gba_battle_everyturn_08034cf8` | 每轮之前的天候、火与部队更新 |
| `0x0804AE20` | `battle_loop.ending_0804ae20` | 战斗是否结束 |
| `0x080506E4` | `battle_ending.gate_broken_080506e4` | 城门破后的决战 |
| `0x08058EE8` | `battle_ending.retreat_08058ee8` | 退却、全军退却、弃城 |
| `0x0805A528` | `battle_ending.negotiate_0805a528` | 降伏、开城与停战的使者 |
| `0x0808DB50` | `commands._gba_after_battle_0808db50` | 战后：资源、俘虏、君主、谢礼、城主变更 |

电脑的部队依次试下列行动，不成立才试下一项；哪些项、什么次序由 `0x08022FA8` 按部队的种类决定：

| ROM | Python | 行动 |
|---|---|---|
| `0x0802646C` | `runs_away_0802646c` | 撤退 |
| `0x080260CC` | `leaves_the_fire_080260cc` | 离开火或不利的格子 |
| `0x08025F30` | `moves_away_08025f30` | 逃离敌军 |
| `0x080266E8`、`0x08026638` | `shoots_080266e8`、`catapult_shoots_08026638` | 弩射与火矢、発石 |
| `0x0802709C` | `sets_fire_0802709c` | 火计 |
| `0x08027960` | `tries_a_trick_08027960` | 落雷、虚報、同士討、落石、混乱、连环、挑衅 |
| `0x080267EC` | `charges_080267ec` | 突撃 |
| `0x08026A84` | `duels_08026a84` | 一騎討 |
| `0x08026944` | `strikes_beside_08026944` | 一斉与通常攻击 |
| `0x08026BA0` | `goes_for_08026ba0` | 走向敌军或城门 |
| `0x08026EC4` | `helps_08026ec4` | 走向友军 |
| `0x08027B3C` | `waits_08027b3c` | 修门、待机 |

它们都在 `battle_loop.py`。走路由 `battle_move.py`，寻路由 `build_route_0802e7e4`，接触、落坑和各种攻击由 `battle_contact.py`，计略由 `battle_orders.py`，击破与俘获由 `battle_units.py` 执行。

## 真机战场记录

`_diag/battle_ai/` 下的记录由 `gba_battle_ai_bizhawk_capture.lua` 在真机上录得，不入库；`gba_battle_ai_emulator_diff.py` 从每个行动入口的内存重放 Python，
比较部队、动作、对象、路径、抽数和行动之后的内存。24 份共 622 个行动，`mismatched` 全部为 0。文件是表中的名字加 `.jsonl`；前两行、第三行和
`a5_xuzhou_cat.for_diff` 共 8 份的文件名前面还有 `bizhawk_battle_ai_trace.`：

| 记录 | 行动 | 覆盖 |
|---|---:|---|
| xuzhou_complete、xuzhou_16、a4 | 2、16、12 | 连续多个行动，含撤退成功 |
| contact.slice、contact.retreat | 46、1 | 接触攻击、待机、突撃与一斉路径上的接触、逃离 `0x08025F30`；撤退成功 `0x0802646C -> 0x08058E88` |
| a4_com40、a4_act40_end | 40、79 | 挑衅、落石、衝車的移动与攻门 `0x08026294 -> 0x0802BB14` |
| a4_families.for_diff | 98 | 21 次弩射 |
| a5_missing.wan.for_diff、a5_xipi.for_diff、a5_xuzhou_cat.for_diff | 88、11、60 | 同士討成功、発石打部队 |
| a4_fill2.for_diff、a4_fill6.for_diff、a4_fill16.for_diff | 25、14、5 | 火计、発石攻门 |
| a4_fill19_fire.for_diff、a4_fill19_wu1.for_diff、a4_fill19_xuwall.for_diff | 8、59、36 | 火矢、歩兵攻城墙 |
| a4_fill19_konran.for_diff、a4_fill19_konran_ok.for_diff | 3、1 | 混乱的失败与成功 |
| a4_fill19_false.for_diff、a4_fill19_chain.for_diff、a4_fill19_retreat_deny.for_diff | 1、1、2 | 虚報、连环、撤退被拒绝 |
| a4_cao_feb2.for_diff、a4_cao_feb4.for_diff | 10、4 | 全委任的回合：混乱、虚報、连环没有邻敌可选，第三轮以后直接撤退 |

最后一个行动之后，重放器按 ROM 的次序执行 `0x080506E4 -> 0x0804CE8C -> 0x0804CEB4 -> 0x0804D1B4`，再比较战场块、城的工作块、路线块和胜负；
`0x0804CEB4` 之后等待画面的抽数不比较。

- 全量的 `contact.jsonl` 含动画期的抽数，不能整份重放。
- `a4_fill19_wu.for_diff.jsonl` 的首个行动不完整，用跳过它的 `wu1`。
- 弩射命中后接着攻击的 `0x0802A2D0` 没有真机记录，由 `battle_gameplay_audit.py` 和 ROM 用例守住。
- 录新的战斗写入新文件，不得清空或覆盖已有的记录，也不得用写内存制造局面。
