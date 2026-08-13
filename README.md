# GBA《三国志 IV》Python 重建

本仓库用于持续重建 GBA 日版《三国志 IV》的内部逻辑和可运行 Python 版本。

项目已经包含可运行的纯 CSV runtime，以及大量带 ROM 地址证据的逆向成果；
但它还不是完整反编译。战略 COM 规划、战场 COM 对等、全部玩家可见事件日志、
难度差异和若干硬件/UI 边界仍未闭合。

## 最重要的技术入口

[`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)
是当前唯一的逆向技术事实源。

ROM 地址、字段、公式、调用链、状态机、命令行为和战争逻辑以该文档为准。
`PROJECT_STATUS.md` 只负责完成范围，`docs/REMAINING_BOUNDARIES.md` 是完整剩余边界
总账，`TASKS.md` 只负责当前迭代；其他 trace、探针输出和研究笔记只能作为证据，
不得覆盖该技术事实源。

## 开始阅读

新协作者或新 Codex 会话应按以下顺序完整阅读：

1. [`AGENTS.md`](AGENTS.md)：不可违反的工作规则。
2. [`README.md`](README.md)：项目入口和文档层级。
3. [`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)：唯一逆向技术事实源。
4. [`PROJECT_STATUS.md`](PROJECT_STATUS.md)：各子系统当前已闭合、局部闭合和未闭合范围。
5. [`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md)：整部 ROM 重建的唯一剩余边界总账。
6. [`TASKS.md`](TASKS.md)：当前迭代和实际验证结果。
7. [`HANDOFF.md`](HANDOFF.md)：新会话与人工协作者的接手步骤。
8. [`CONTRIBUTING.md`](CONTRIBUTING.md)：证据、测试、文档和法律边界。
9. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)：源码、数据和运行路径。
10. [`docs/STRATEGY_AND_BATTLE_STATUS.md`](docs/STRATEGY_AND_BATTLE_STATUS.md)：战略 COM 与战场现状的辅助说明。
11. [`docs/TESTING.md`](docs/TESTING.md)：验证命令与结果解释。
12. [`docs/ROM_RESEARCH_GUIDE.md`](docs/ROM_RESEARCH_GUIDE.md)：不分发 ROM 的地址级调查方法。
13. [`docs/LOGGING_REQUIREMENTS.md`](docs/LOGGING_REQUIREMENTS.md)：玩家可见日志要求。

完成上述阅读前不要修改行为。

## 运行纯 CSV 版本

```powershell
Set-Location .\rom_free_csv_runtime
python -S run_game.py
```

该 runtime 读取 `rom_free_csv_runtime/game_data/`，正常运行不需要 ROM、模拟器、
提取图像或音频。

运行数据审计：

```powershell
Set-Location .\rom_free_csv_runtime
python -S csv_game_data_audit.py
```

完整运行方式见
[`rom_free_csv_runtime/docs/RUNNING.md`](rom_free_csv_runtime/docs/RUNNING.md)。

## 仓库边界

本仓库不得包含 ROM、卡带 dump、模拟器存档或状态、提取的图像/音频、缓存、
完整策略矩阵或私人诊断输出。需要运行 ROM 地址审计的协作者必须自行提供合法
取得的 ROM，并确保它不进入 Git。

CSV 游戏数据来源于原作，其权利仍归原权利人所有。详见
[`rom_free_csv_runtime/DISCLAIMER.md`](rom_free_csv_runtime/DISCLAIMER.md)。

## 当前结论

runtime 和许多地址级 helper 已经可执行并有回归覆盖，但目前不能声称战略 COM、
战场 COM、事件呈现、完整 UI 或整部 GBA ROM 已经重建完成。
