# 参与贡献

欢迎提交地址追踪、runtime 重建、测试、文档、干净日志和可复现的 GBA 对比。

## 唯一技术事实源

`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md` 是唯一的逆向
技术事实源。任何涉及 ROM 地址、字段、公式、调用链、状态机和战争规则的贡献，
都必须与该文档一致；新证据改变结论时，必须同步修正它。

## 证据等级

行为变化必须明确证据等级：

- **ROM 精确**：已知准确地址范围、分支行为、字段、sentinel、call target 和
  RNG 使用。
- **运行时观察**：模拟器或 snapshot 行为可复现，但完整指令路径尚未解码。
- **项目策略**：属于外部自动玩家或 runtime 呈现，不宣称是原始 GBA 逻辑。
- **兼容模型**：临时的非精确行为。未经维护者批准，不得把兼容模型作为
  fallback 放进 faithful 路径。

只有第一类可以描述为精确 ROM 重建。局部 helper 闭合时，其上级 planner 仍可
保持开放。

## Pull request 范围

每个 pull request 应从 `docs/REMAINING_BOUNDARIES.md` 领取一个未勾选工作组。工作组可
连续处理若干共享 caller、state、RNG 或 fixture 的下层边界，但不得混入总账外工作。
合适的工作组应能清楚说明：

- ROM 入口和结束地址。
- 直接 caller 与下层 call。
- 运行时输入和输出。
- raw structure 字段与 sentinel。
- 分支与 tie-break 行为。
- RNG 调用次数和顺序。
- focused test。
- 已同步的当前文档。

不要把无关 cleanup、formatting、生成报告和行为变化混在一起。

## Pull request 必填内容

必须说明：

1. 原先开放的边界。
2. ROM 或运行时证据。
3. 新增或修正的准确 Python 行为。
4. 仍然开放的明确排除项。
5. 实际运行的测试及其输出。
6. 已更新的文档。
7. 是否影响 RNG 调用次数。

局部调用链修正后，不得声称整个子系统已经完成。

## 文档纪律

每次确认实现后都必须更新相关文档。

最低要求：

- 开始前在 `docs/REMAINING_BOUNDARIES.md` 对应未勾选项下登记范围；新发现的下层缺口
  先归入该项，不能直接变成计划外工作。
- 每轮迭代更新 `TASKS.md`。
- 边界状态改变时更新 `PROJECT_STATUS.md`。
- 地址、字段、公式、事件 schema、测试命令或策略行为改变时，更新相关技术文档
  和唯一技术事实源。

文档只表示当前状态。删除过时说法，不追加变更历史，不引入版本号或数字优先级
简称。除代码标识、ROM 地址、原作文本和必须原样保留的输出外，协作文档使用
中文。

## 忠实度规则

- 未经维护者明确设计，不添加 fallback。
- 不发明常数、概率公式或评分。
- 没有 ROM 证据，不重排或增加 RNG 调用。
- 项目已有结构化 parser 和 raw-record helper 时，不使用临时 byte/string
  操作代替。
- 保持 sentinel、整数宽度和 wrap 行为。
- raw mirror 与 high-level state 必须同步。
- 外部自动玩家必须与 GBA COM 分离。
- 外部策略读取隐藏敌方状态时，必须明确标为 omniscient。

## 测试要求

先运行改动边界的 focused test，再运行与影响范围相称的广泛回归。具体命令见
`docs/TESTING.md`。

常见最低要求：

- 战略 COM 改动：strategic smoke、fixed diagnostic、turn regression。
- 战场 AI 改动：tactical regression 和相关 battle smoke。
- 命令改动：command smoke 和 command-surface regression。
- save/raw-state 改动：save/schema、snapshot、RNG 和 source-entrypoint
  regression。
- 数据改动：重新生成 manifest 并运行 `csv_game_data_audit.py`。
- 日志改动：event fixture 和一年 clean-log audit。

不得把预期结果、正在运行或只完成一部分的测试写成通过。

## 数据 manifest 规则

修改 `rom_free_csv_runtime/game_data/` 下的文件时：

1. 使用项目格式重新生成 `game_data/manifest.json`。
2. 每个 entry 包含 size 和 SHA-256。
3. 对不含自身 `manifest_sha256` 字段的 canonical JSON payload 重新计算
   `manifest_sha256`。
4. 运行 `python -S csv_game_data_audit.py`。
5. 数据、manifest 和文档一起提交。

## 仓库卫生

不得提交：

- ROM、SFC、存档、状态或模拟器 movie。
- 提取的图像、音频或二进制 ROM table。
- `__pycache__`、编辑器文件、虚拟环境或本地缓存。
- 完整策略矩阵、play log、临时 `_diag` 目录或一次性结果 dump。
- 私人绝对路径或个人数据。

一次性诊断只有在整理成使用确定性输入、长期维护的 audit/regression 后，才能
进入仓库。

## ROM 使用

协作者必须自行取得合法 ROM。部分 audit 脚本预期本地日版 ROM 文件名为
`Sangokushi (Japan).gba`；该文件必须放在 Git 忽略范围内。

不得发布 ROM byte、大型反汇编 dump、提取的受版权保护资产，或超出项目已记录
文本/CSV 研究边界、包含原始游戏数据的 patch。

## Commit 纪律

- 只 stage 与本轮边界相关的文件。
- commit 前检查 `git diff --cached`。
- 确认 `git status --short` 没有生成文件或禁入材料。
- commit message 简洁说明被重建的边界。
- 不 rewrite 或丢弃其他协作者的未提交工作。

## 协作认领

开始长任务前，从 `docs/REMAINING_BOUNDARIES.md` 认领一个未勾选工作组，并在 issue
或 pull request 讨论中注明总账标题、依赖和所需 fixture，避免多人用不兼容假设重复
解码同一条链。

只有在任务不修改相同 state model、RNG path、fixture 或文档章节时，才适合并行
工作。
