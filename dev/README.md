# 开发资料

这里是《三国志 IV》精确复刻的逆向资料、与 ROM 的对照检查和工具。玩游戏不需要这个目录，见 [`../README.md`](../README.md)。

本项目精确复刻的是游戏本身：规则、数值、公式、随机数、状态机、命令结果、战略与战争、事件和存档。SFC、GBA、NDS、DOS 等是同一游戏，GBA 日版是取证平台。
tile、palette、VRAM、动画和音频播放这些 GBA 独有的呈现由命令行代替，不在精确范围内。

新游戏和读出的存档都按 ROM 的命令循环、月末流程和地图战斗进行。剩余边界总账 [`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md) 没有未勾选项，
「整体完成条件」各条都已满足；其中也写明了 ROM 自身不返回、由 CPU 时间或画面内容决定的几处界限。
增强版模式是另加的可选内容，规则来自威力加强版，不属于复刻范围，见 [`docs/EXPANSION.md`](docs/EXPANSION.md)。

## 目录

| 位置 | 内容 |
|---|---|
| `../game/` | 游戏本身：每个 ROM 函数一份函数体，名字以 ROM 地址结尾 |
| `docs/` | 技术事实源、总账、架构、测试和函数、数据、基本块的表 |
| `checks/` | 审计（`*_audit.py`）、它们所对照的 ROM 执行记录、外部自动玩家和策略比较 |
| `gba_*.py`、`*.lua` | 回归、ROM 的读取和对照、写表的程序、真机采集脚本 |
| `dos_export_expansion.py` | 从威力加强版写出 `../game/expansion/` |

本目录的文档里，没有写全的路径都从 `dev/` 算起；没有写目录的模块在 `../game/`，审计在 `checks/`。

## 开始

需要 Python 3.11 或更新的版本。把自己的 `Sangokushi (Japan).gba` 放在仓库的上一级目录，然后在本目录运行：

```powershell
$env:PYTHONUTF8 = "1"
python -S gba_export_rom_tables.py
python -S checks\csv_game_data_audit.py
python -S checks\rom_free_audit.py
```

第一条写出游戏资料 `../game/game_data/`；没有它时用到游戏的检查以 `3` 结束。验证命令和结果的解释见 [`docs/TESTING.md`](docs/TESTING.md)。

## 开始阅读

[`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md) 是当前唯一的逆向技术事实源：
ROM 地址、字段、公式、调用链、状态机、命令行为和战争逻辑以它为准。其他 trace、探针输出和研究笔记只能作为证据，不得覆盖它。

新协作者或新会话按以下顺序完整阅读，读完之前不要修改行为：

1. [`../AGENTS.md`](../AGENTS.md)：不可违反的工作规则。
2. 本文：项目入口和文档层级。
3. [技术事实源](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)。
4. [`PROJECT_STATUS.md`](PROJECT_STATUS.md)：各子系统的完成范围和支撑它的证据。
5. [`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md)：游戏系统重建的唯一剩余边界总账。
6. [`docs/COMPLETION_PLAN.md`](docs/COMPLETION_PLAN.md)：执行顺序和当前执行点。
7. [`TASKS.md`](TASKS.md)：当前迭代和实际验证结果。
8. [`HANDOFF.md`](HANDOFF.md)：接手步骤和改代码时的约定。
9. [`CONTRIBUTING.md`](CONTRIBUTING.md)：证据、测试、文档和法律边界。
10. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)：源码、数据和运行路径。
11. [`docs/STRATEGY_AND_BATTLE_STATUS.md`](docs/STRATEGY_AND_BATTLE_STATUS.md)：战略回合与战场回合由哪些函数执行，真机战场记录。
12. [`docs/TESTING.md`](docs/TESTING.md)：验证命令与结果解释。
13. [`docs/ROM_RESEARCH_GUIDE.md`](docs/ROM_RESEARCH_GUIDE.md)：不分发 ROM 的地址级调查方法。
14. [`docs/LOGGING_REQUIREMENTS.md`](docs/LOGGING_REQUIREMENTS.md)：玩家可见日志要求。
15. [`docs/ROM_FREE_GAME_DATA_RUNBOOK.md`](docs/ROM_FREE_GAME_DATA_RUNBOOK.md)：游戏数据的来源、写法、生成和核对。
16. [`docs/EXPANSION.md`](docs/EXPANSION.md)：可选的增强版模式。
17. [`docs/ROADMAP.md`](docs/ROADMAP.md)：以后的发布要做的事，即威力加强版的规则和《三国志DS2》。
18. [`checks/docs/STRATEGY_COMPARISON.md`](checks/docs/STRATEGY_COMPARISON.md)：策略比较的方法和报告字段。

[`docs/TRACED_FORMULAS.md`](docs/TRACED_FORMULAS.md) 是 SFC 版的公式，只供比较，不是本仓库的规则。

## 仓库边界

本仓库不得包含 ROM、由 ROM 生成的 `game/game_data/`、模拟器存档或状态、提取的图像和音频、缓存、完整策略矩阵或私人诊断输出，见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。
