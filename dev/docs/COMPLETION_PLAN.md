# 《三国志 IV》游戏系统复刻完成计划

本文把从当前工作树走到游戏系统复刻完成的全部工作排成可连续执行的顺序。精确的是游戏规则，不是 GBA 画面。
tile、palette、VRAM、OAM、转场、头像点阵、动画帧、按键采样和音频播放不要求精确，用命令行呈现同一信息和同一选择即可。

SFC、GBA、NDS、DOS 等版本是同一游戏。GBA 日版 ROM 是当前取证来源；不得用「其他版本大概一样」改公式、概率、候选顺序或 RNG。

验收勾选仍只在 [`REMAINING_BOUNDARIES.md`](REMAINING_BOUNDARIES.md)；技术事实仍只在
[`GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)。
本文不增加验收项，不覆盖总账，也不把可玩的 runtime 写成精确复刻已经完成。

当前总账快照：开放 `0`、闭合 `121`、合计 `121`。可玩范围见 [`PROJECT_STATUS.md`](../PROJECT_STATUS.md)。

新会话打开仓库后先读本文「当前执行点」，再读 `HANDOFF.md`、`TASKS.md` 和总账中对应的验收项，然后只做该执行点的下一个确定差异。

## 当前执行点

总账没有开放项，各阶段都已闭合；「整体完成条件」各条都已满足，见 `PROJECT_STATUS.md`「总账」。没有开放的停点；ROM 自身不返回或由 CPU 时间和画面内容决定的情形写在事实源 6.9 和 11.5，不是下一步。

以后的工作只有两种：

1. **发现与 ROM 的差异。** 先取消它所属各项的勾选并改正总账和事实源，再改代码，补上由 ROM 执行记录的用例。
2. **改动代码、`game/texts/` 或 `game/expansion/`。** 重跑受影响的审计。改动规则、数值、剧本或策略时，`strategy_comparison.py` 的矩阵整套重来，重跑以后更新总账里矩阵各项的数目；只改译文时不重跑矩阵。
   不为了结果好看而改策略、调高月份或添加 fallback。

改动规则或新增规则时，用例由 ROM 执行记录：单个函数写进 `rule_sweep.csv`，要有局面、提问或句子的写进 `branch_cases.jsonl`；
然后故意改错新的数，确认审计以 `1` 结束。

可选的增强版模式来自威力加强版，不是本计划的阶段，也不改变总账；它的内容和检查见 [`EXPANSION.md`](EXPANSION.md)。

除 ROM 证据和已固定的 RNG 夹具允许的范围外，不得重开阶段 A 至 G、J 已守住的行为；发现差异时先确认它属于总账哪一项。

## 完成定义

只有同时满足以下条件，才可以宣布《三国志 IV》游戏系统复刻完成。GBA 像素、显示硬件和音频播放精确不是完成条件。

- 游戏系统总账没有未勾选项。已确认只服务 GBA 画面、调色板、VRAM、OAM、帧时序或音频播放的地址，不阻塞完成；命令行呈现须表达同一选择和同一游戏信息。
- 覆盖审计里属于游戏规则的待分类项归零。只服务上述 GBA 呈现的地址可以保持已分类的呈现项。
- 事实源中不存在与实现冲突的公式、状态转换或完成声明。
- 六剧本长期运行、完整战争、存取档、玩家日志、成对的难度状态和真机对照通过。
- 最终策略矩阵覆盖全部声明组合，失败均可解释且不依赖 fallback。
- 仓库在干净 clone 中可复现；禁入文件、私人路径、ROM、提取素材和生成诊断均为零。

## 全程硬约束

1. 未经用户或维护者明确设计、且没有 ROM 证据，不得实现 fallback，不得猜测常数、概率、候选顺序、评分、tie-break 或 RNG。
2. 缺少值、文件或表项时直接失败并说出地址或名字，不合成默认值，不使用 `nul`。
3. 除非 ROM 证据证明需要改变，否则保持 RNG 调用次数和顺序。
4. 局部 helper 闭合不得写成上级子系统或整部 ROM 已完成。
5. 一个 ROM 函数只有一份 Python 函数体，一个 ROM 单元只有 `GameState.memory` 里的一份；不另建副本、镜像或第二条路径。
6. 上下文将满时，先把下一个确定差异写入本文「当前执行点」和 `HANDOFF.md`，再在同一工作树上续做。
7. 不为单个小 helper 提交。工作组闭合后准备统一回归和文档；**只在用户明确要求时**才 commit / push。不得提交 ROM、存档、提取资产、诊断目录、缓存或私人路径。
8. 保留不是自己创建的未提交改动，不得 `reset --hard`、checkout 覆盖或批量还原。
9. 未确认相互独立前不得并行作业。
10. 文档只描述当前事实，不写变更历史、版本号或数字优先级简称。
11. 一个工作组闭合后直接进入下一个，不因次序停下来询问；只有缺少用户才能提供的东西时才提问，同时继续做其余不受它影响的工作。

## 每个验收项的标准闭环

对总账每一个未勾选项，按这个顺序做完才能勾选：

1. **归类**：确认属于总账哪一个未勾选项；新下层缺口写成该项目的子项。
2. **证据**：ROM 函数体或表项范围、direct caller/callee、参数、返回值、短路顺序、写过的内存与 RNG 变化、失败支。
3. **实现**：规则在 `game/`，函数名以 ROM 地址结尾；`dev/` 的 `gba_*.py` 是工具和回归，不是规则的入口。
4. **用例**：期望值由 ROM 执行记录，覆盖成功、失败、无候选、取消和 RNG 次数。
5. **相称的广泛回归**：见 [`TESTING.md`](TESTING.md)。
6. **文档**：事实源、`PROJECT_STATUS.md`、`TASKS.md`、相关技术文档、本文「当前执行点」。
7. **勾选总账**：只有 1–6 全部满足。然后更新总账快照计数；`gba_post_boundary_audit.py` 必须继续解析通过。

统一验收字段以总账「统一验收字段」为准。

## 阶段顺序

总账「收敛工作组」给出上位依赖。各阶段的开放项：

| 阶段 | 内容 | 对应总账开放项 |
|---|---|---:|
| A | 战场 COM 完整模拟器 action / RNG 对照 | 0 |
| B | 战争连续链：战前、出阵、玩家战场、战后回灌 | 0 |
| C | 战略 COM 剩余势力生命周期 | 0 |
| D | 一月根以外年度事件、timed-task 与玩家战略命令 | 0 |
| E | 玩家可见事件日志 | 0 |
| F | Runtime 结构、存档、RNG 与素材验证 | 0 |
| G | 命令行呈现；不要求 GBA 像素、VRAM 或音频播放精确 | 0 |
| H | 通常与上级难度 | 0 |
| I | 外部自动玩家与最终策略矩阵 | 0 |
| J | 验证基础设施红项（随前置闭合随时收口，最后清零） | 0 |
| K | 全 ROM 覆盖与未知边界消除 | 0 |

阶段 K 的分类随每个工作组更新；**待分类归零**是最后门禁，不能提前宣布穷尽。

### 各阶段由什么证明

规则写在事实源，完成范围写在 `PROJECT_STATUS.md`；这里只写每个阶段的证明，修改该范围时运行它们。

- **A 战场电脑**：`battle_gameplay_audit.py`、`gba_battle_ai_regression.py`，以及 24 份真机记录的逐动重放 `gba_battle_ai_emulator_diff.py`
  （列在 [`STRATEGY_AND_BATTLE_STATUS.md`](STRATEGY_AND_BATTLE_STATUS.md)「真机战场记录」）。
- **B 战争连续链**：`battle_rom_cases_audit.py`、`war_launch_matrix_audit.py`、`war_flow_ui_audit.py`、`key_waits_audit.py`，`branch_cases_audit.py` 的 `warcase` 与 `warfield`，
  整场战斗在 `recorded_games_audit.py` 与 `real_machine_audit.py`。
- **C 势力生命周期**：`life_cases_audit.py` 的继承、放浪、旗揚げ、灭亡与统一；没有人类势力的六个剧本由真机录到统一或期满，`long_game_audit.py` 逐月对照。
- **D 年度、月度事件与玩家战略命令**：`life_cases_audit.py`、`player_months_audit.py`、`branch_cases_audit.py`、`strategic_ai_audit.py`，
  `gba_annual_event_rom_audit.py` 与 `gba_monthly_special_event_rom_audit.py`。没有命令要由调用者给出 ROM 函数的结果才能走完。
- **E 玩家日志**：`play_log_audit.py`；要求见 [`LOGGING_REQUIREMENTS.md`](LOGGING_REQUIREMENTS.md)。
- **F 内存、存档、RNG 与素材**：`memory_audit.py`、`gba_rom_coverage_audit.py`、`new_game_audit.py` 与 `gba_strict_verify.py` 的存档检查，真机存档在 `real_machine_audit.py`，
  素材在 `gba_asset_full_audit.py` 与 `gba_quality_corpus.py`。
- **G 命令行呈现**：`panel_text_audit.py`、`player_text_source_audit.py` 与 `docs/ROM_SCREENS.csv`。只要求同一信息和同一选择；会改变状态的选择、取消和数值输入按规则精确实现。
- **H 难度**：`gba_level_rom_audit.py` 从 ROM 重算全部读取，`level_pairs_audit.py` 是成对的固定状态。最终矩阵把两种级别的全部组合各玩一遍。不得为了「更好玩」改数值。
- **I 自动玩家与矩阵**：`auto_player_audit.py`、`strategy_comparison_audit.py`。自动玩家只能消费已按 ROM 实现的行为，评分只进诊断，不替代 GBA 的电脑势力。矩阵的结局写在总账，产物不得提交。
- **J 验证基础设施**：`gba_quality_corpus.py` 要先由 `gba_extract_assets.py --common-formats` 生成本地素材包；`gba_strict_verify.py` 完整跑完，不能用局部检查代替；
  源码中的 pending 字样与总账 owner 由 `gba_post_boundary_audit.py` 双向检查。
- **K 覆盖与未知边界**：`gba_rom_coverage_audit.py`、`open_surface_audit.py`、`scenario_reach_audit.py`。每个 ROM 函数、数据、基本块、停点和画面在 `docs/ROM_*.csv` 里有一行和一个证明；
  不能用 Python 函数的数量代替覆盖率。

## 宣布完成前的最终清单

在用户要求发布或打完成声明之前，按顺序核对：

1. `docs/REMAINING_BOUNDARIES.md` 开放计数为 `0`，快照表与解析结果一致。
2. `gba_post_boundary_audit.py` 无 error，没有未登记的 pending marker。
3. `gba_strict_verify.py` 在本地素材包齐备时完整通过。
4. 六剧本长期对照 `long_game_audit.py` 通过。
5. 最终矩阵全部跑完并分类，产物留在本地不入库。
6. 事实源无冲突的完成声明。
7. 干净 clone：无 ROM、无 `_diag`、无提取素材、无私人路径；`git ls-files` 不含 `\.(gba|sfc|sav|state|bk2|bin)$`。
8. `PROJECT_STATUS.md` 的总账一节没有开放范围。

未满足任一条，本文「当前执行点」必须仍指向第一个未完成阶段。

## 每轮会话的最小动作

1. 读 `CONTRIBUTING.md`、总账、本文「当前执行点」、`HANDOFF.md`、`TASKS.md`。
2. 只做当前阶段的下一个确定差异。
3. 改行为前先有 ROM 或可复现的运行时证据。
4. 先跑与改动直接相关的审计，再跑与影响范围相称的回归。
5. 更新 `TASKS.md` 的实际结果、本文「当前执行点」和必要的事实源。
6. 不勾选未满足标准闭环的总账项。

模块的分工见 [`ARCHITECTURE.md`](ARCHITECTURE.md)，真机采集脚本与重放程序见 [`ROM_RESEARCH_GUIDE.md`](ROM_RESEARCH_GUIDE.md)。
