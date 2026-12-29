# 《三国志 IV》精确复刻

本仓库精确复刻《三国志 IV》的游戏系统，并提供可运行的 Python 命令行版本。
SFC、GBA、NDS、DOS 等是同一游戏。GBA 日版是当前取证平台。tile、palette、
VRAM、动画和音频播放这些 GBA 独有呈现不要求像素级精确，由命令行代替。

新游戏和读出的存档都按 ROM 的命令循环、月末流程和地图战斗进行，玩家发动和迎击的战争、战斗中的存档都在其中；对照范围见 `PROJECT_STATUS.md` 与 `TASKS.md`。
剩余边界总账 `docs/REMAINING_BOUNDARIES.md` 没有未勾选项；其中也写明了 ROM 自身不返回、由 CPU 时间或画面内容决定的几处界限。
「整体完成条件」各条都已满足，见 `PROJECT_STATUS.md`「总账」。
GBA 画面和音频播放不在精确范围内。

开新游戏时可以选择「增强版模式」，加上 DOS 威力加强版独有的剧本、历史事件和其他内容；默认关闭，关闭时规则与 GBA 版相同。见 [`docs/EXPANSION.md`](docs/EXPANSION.md)。

## 最重要的技术入口

[`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)
是当前唯一的逆向技术事实源。

ROM 地址、字段、公式、调用链、状态机、命令行为和战争逻辑以该文档为准。
`PROJECT_STATUS.md` 只负责完成范围，`docs/REMAINING_BOUNDARIES.md` 是完整剩余边界
总账，`docs/COMPLETION_PLAN.md` 是走到游戏系统复刻完成的执行顺序，`TASKS.md` 只负责
当前迭代和验证结果；其他 trace、探针输出和研究笔记只能作为证据，不得覆盖该技术事实源。

## 开始阅读

新协作者或新会话应按以下顺序完整阅读：

1. [`AGENTS.md`](AGENTS.md)：不可违反的工作规则。
2. [`README.md`](README.md)：项目入口和文档层级。
3. [`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)：唯一逆向技术事实源。
4. [`PROJECT_STATUS.md`](PROJECT_STATUS.md)：各子系统的完成范围和支撑它的证据。
5. [`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md)：游戏系统重建的唯一剩余边界总账。
6. [`docs/COMPLETION_PLAN.md`](docs/COMPLETION_PLAN.md)：从当前工作树走到游戏系统复刻完成的执行顺序和当前执行点。
7. [`TASKS.md`](TASKS.md)：当前迭代和实际验证结果。
8. [`HANDOFF.md`](HANDOFF.md)：新会话与人工协作者的接手步骤和改代码时的约定。
9. [`CONTRIBUTING.md`](CONTRIBUTING.md)：证据、测试、文档和法律边界。
10. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)：源码、数据和运行路径。
11. [`docs/STRATEGY_AND_BATTLE_STATUS.md`](docs/STRATEGY_AND_BATTLE_STATUS.md)：战略回合与战场回合由哪些函数执行，真机战场记录。
12. [`docs/TESTING.md`](docs/TESTING.md)：验证命令与结果解释。
13. [`docs/ROM_RESEARCH_GUIDE.md`](docs/ROM_RESEARCH_GUIDE.md)：不分发 ROM 的地址级调查方法。
14. [`docs/LOGGING_REQUIREMENTS.md`](docs/LOGGING_REQUIREMENTS.md)：玩家可见日志要求。
15. [`docs/ROM_FREE_GAME_DATA_RUNBOOK.md`](docs/ROM_FREE_GAME_DATA_RUNBOOK.md)：游戏数据的来源、写法和重新生成。

16. [`docs/EXPANSION.md`](docs/EXPANSION.md)：可选的增强版模式，规则来自 DOS 版，不属于 GBA 的复刻范围。

[`docs/TRACED_FORMULAS.md`](docs/TRACED_FORMULAS.md) 是 SFC 版的公式，只供比较，不是本仓库的规则。

完成上述阅读前不要修改行为。

## 运行命令行版本

```powershell
Set-Location .\rom_free_csv_runtime
python -S run_game.py
```

剧本、城市、武将、规则表、战场地图和文本都来自 `rom_free_csv_runtime/game_data/` 的 CSV；运行不需要 ROM、模拟器、提取图像或音频。

运行数据审计：

```powershell
Set-Location .\rom_free_csv_runtime
python -S csv_game_data_audit.py
python -S rom_free_audit.py
```

完整运行方式见
[`rom_free_csv_runtime/docs/RUNNING.md`](rom_free_csv_runtime/docs/RUNNING.md)。

## 仓库边界

本仓库不得包含 ROM、卡带 dump、模拟器存档或状态、提取的图像/音频、缓存、
完整策略矩阵或私人诊断输出。需要运行 ROM 地址审计的协作者必须自行提供合法
取得的 ROM，并确保它不进入 Git。

CSV 游戏数据来源于原作，其权利仍归原权利人所有。详见
[`rom_free_csv_runtime/DISCLAIMER.md`](rom_free_csv_runtime/DISCLAIMER.md)。
