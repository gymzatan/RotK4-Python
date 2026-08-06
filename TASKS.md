# 当前闭合任务清单

本文件是实时任务账本，只描述当前状态，不记录变更历史。每轮实现结束前都必须
更新本文件。

## 每轮必须遵守的流程

开始时：

1. 阅读 `PROJECT_STATUS.md`、本文件和相关技术文档。
2. 只选择一个主要闭合边界。
3. 用该边界、预期证据、预计修改文件和验证命令替换“当前迭代”。
4. 确认同时启动的作业相互独立。

进行中：

1. 改变行为前先取得 ROM 地址或运行时状态证据。
2. 不添加猜测的 fallback。
3. 除非 ROM 证据证明需要修改，否则保持 RNG 调用次数和顺序。
4. 每个新闭合分支都要有 focused fixture。
5. 实现变化时同步更新相关文档和唯一技术事实源。

结束前：

1. 记录实际通过/失败输出，不记录预期结果。
2. 只有明确验收条件全部满足后，才能把任务移入“已闭合边界”。
3. 删除过时说法，不追加历史。
4. 不留下失真的“进行中”状态。
5. 子系统状态改变时更新 `PROJECT_STATUS.md`。

## 当前迭代

- 边界：把剩余必读状态和技术说明文档改为中文，同时保持全部技术标识不变。
- 状态：完成。
- 实际文件：`PROJECT_STATUS.md`、`docs/ARCHITECTURE.md`、
  `docs/STRATEGY_AND_BATTLE_STATUS.md`、`docs/TESTING.md`、
  `docs/ROM_RESEARCH_GUIDE.md`、`docs/LOGGING_REQUIREMENTS.md`。
- 实际验证：逐文件比较翻译前后的 ROM 地址、Python/脚本名称和数值 token，
  未丢失任何项目；所有 code fence 成对；必读文档 Markdown 链接缺失数为 0；
  Markdown whitespace、禁入 tracked file 和私人路径检查均通过。
- 明确不包含：本轮不改变 Python 行为、ROM 公式、地址结论、RNG 或 fixture。
- 下一主要逆向边界：证明 COM 中立/空城行为，不恢复
  `_decide_neutral_expansion`。

## 协作仓库状态

- 私有仓库：`https://github.com/gymzatan/RotK-GBA-Decompilation`
- 工作分支：`main`
- `madeye` 的 collaborator 邀请已经发送，当前等待接受。
- 当前干净树包含完整选定 Python 重建源码、测试、CSV 数据和当前文档。
- 禁止把旧工作区批量复制进本仓库。

## 开放任务

### 证明 COM 中立/空城行为

状态：开放。

已知证据：

- `0x08092564` 的直接 caller：`0x08012946`、`0x08015338`、
  `0x08092C3A`。
- 第一处属于 COM 同归属转移路径。
- 后两处属于玩家/命令/UI 移动路径。
- 尚未找到明确的全局 COM 中立城接收路径。

所需工作：

- 追踪 COM city-buffer tail 周围的 owner 写入、force 城市链 append/remove
  调用及其 caller。
- 对长时间运行中的每次 owned-to-neutral 和 neutral-to-owned 转换按 caller
  与事件分类。
- 找到可执行的原始 COM 路径，或有界证明相关战略 dispatcher 中不存在该
  路径。

禁止方案：

- 没有 ROM 证据，不得在 faithful `allow_war=True` COM 路径中重新启用
  `_decide_neutral_expansion`。

验收条件：

- 有地址级文档。
- 有确定性的 focused fixture。
- strategic smoke 通过。
- 长期转换报告中没有无法解释的中立城接收。

### 重建 `0x0808937C` candidate table

状态：开放。

所需工作：

- 确定 row width、字段类型、sentinel、owner 和生命周期。
- 找到全部 producer 和 consumer。
- 解释它与 `0x08062260`、`0x0806202C` mask 的关系。
- 精确确定 `force+0x08/+0x09` 如何被选择和写入。
- 保持 tie-break 和 RNG 顺序。

验收条件：

- 逐字段 table model。
- 每个字段和写入都有 ROM xref 证据。
- 覆盖空表、单候选、多候选、同盟、交战、放浪和 force collapse 的 fixture。
- runtime diagnostics 能解释每次 target-slot 变化。

### 闭合战略目标规划

状态：开放；依赖 candidate table。

所需工作：

- 连接候选生成、目标评分、目标模式、外交状态、接触/战争 flag、关系、同盟、
  地理和 slot 写入。
- 确定更新节奏和全部 early-return gate。
- 验证随边境变化，剧本加载时的陈旧目标会被替换。

验收条件：

- fixed-seed diagnostics 中的 `slot_first`、`slot_last`、`slot_uniques`、
  `target_modes` 和 `selected_targets` 全部可解释。
- `com_builtin` 中不存在发明的 repointing heuristic。
- 多年运行由已重建 planner 驱动。

### 闭合战场 COM 决策

状态：子系统级开放。

所需工作：

- 找到战场 COM dispatch root 和逐单位迭代顺序。
- 重建 action class 的选择与优先级。
- 重建移动目的地与路线评分。
- 重建攻击、计略目标选择和 tie-break。
- 重建撤退、待机、失败和 battle-end 分支。
- 验证每个分支的 RNG 消耗。

验收条件：

- 每个 COM action 都带地址支持的 decision trace。
- 固定 snapshot 产生确定性 action sequence。
- tactical regression 覆盖接触、远程、攻城、计略、撤退和无行动状态。
- 已覆盖 fixture 与模拟器比较时，没有无法解释的 action class 或目标差异。

### 完成玩家可见事件日志

状态：子系统级开放。

所需工作：

- 使用 `docs/LOGGING_REQUIREMENTS.md` 的 schema。
- 接入年结、战略、外交、城市、武将、战斗、俘虏和 force lifecycle 的可见
  事件。
- 干净日志只保留 simulation input 与玩家可见输出。
- diagnostics 写入独立 debug artifact。

必须覆盖的事件族：

- 灾害和年度事件。
- 其他势力的同盟、停战、宣战和外交。
- force collapse、继承、君主/武将死亡。
- 俘虏、释放、登用、投降和移动。
- 城市归属和太守变化。
- 战争发起、战场行动、撤退、结果和俘虏处理。
- 定时任务完成和玩家可见报告。

验收条件：

- 每个事件族都有文本和结构化记录 fixture。
- actor 或 target 名称不截断。
- 玩家日志不含内部评分、raw state、Python 字段名或 ROM 地址。
- 一年日志和完整运行日志都通过 log audit。

### 完成通常/上级难度重建

状态：开放。

所需工作：

- 找到 difficulty byte 的每次读取。
- 分类它对经济、训练、命令、战略 COM、战场 COM、事件和呈现的影响。
- 添加固定状态的 paired fixture。

验收条件：

- 每个已知难度分支都有地址文档。
- paired test 显示预期差异，且无关状态保持不变。
- 两种难度生成等价口径的策略矩阵。

### 完成外部自动玩家策略

状态：开放；等待上述 GBA COM 边界稳定后再做。

所需工作：

- 明确并强制执行 player-visible 或 omniscient 信息边界。
- 记录战争评分和每个 policy module。
- 覆盖补给、中立城接收、城市轮换、训练、制造、治水、防御和路线规划。
- 外部决策与 GBA COM trace 必须清楚分离。

验收条件：

- 信息边界有测试。
- 评分输入只进入 debug artifact，不进入玩家日志。
- 所有剧本和初始君主在既定策略下完成，或产生可分类、可复现的失败。

### 运行最终策略比较矩阵

状态：等待 COM、日志、难度和外部策略闭合。

矩阵必须包含：

- 全部剧本。
- 全部初始君主。
- `com_builtin` 与 `player_fast_unify`。
- 通常与上级难度。
- 剧本支持时同时覆盖史实与假想模式。

输出要求：

- 每次运行各有一份 Markdown 和结构化报告。
- 文件名包含剧本、君主、策略、难度和历史模式。
- 汇总胜率、timeout、月份、战斗、行动、城市和事件数量。
- 明确声明外部策略不是 GBA COM。

生成报告属于 release artifact 或本地输出。除非维护者明确选择少量 canonical
fixture，否则不得把完整矩阵提交到源码仓库。

### 闭合剩余 UI 与硬件边界

状态：超出当前战略/战争阶段，仍然开放。

所需工作：

- 输入 callback 和 retry/cancel 状态机。
- tilemap、text-object、OAM、palette、DMA、VRAM 和 frame timing 副作用。
- 注册、启动、存储和 transition 流程。
- emulator differential fixture。

验收条件：

- 每个边界分别闭合，并给出明确 raw-state input。
- 不用 generic presenter fallback 代替未解码状态。

## 已闭合边界

详细范围和排除项以 `PROJECT_STATUS.md` 为准。当前已闭合或局部闭合内容包括：

- 共享 strategic COM turn entry。
- force target-field 读取和 force-collapse target cleanup。
- `0x0808E2AC -> 0x08015DEC` target-city resolution。
- `0x0808F100` source-city filtering。
- faithful COM 排除旧 neutral expansion shell。
- `0x0808ACD4` 放浪 flag-raise target selection。
- `0x0808AE54` 放浪 landing selection。
- CITY 四领域 editor 在声明范围内闭合。
- active-war launch gate、formation staging 和 carried-resource initialization
  在声明范围内局部闭合。

不得把这份列表缩写成“战略 AI 完成”或“战斗完成”。

## 当前验证记录

具有本地提取 fixture 的源码工作区已知结果：

```text
strategic and ruler-command focused smoke: problem_count 0
all-scenario turn regression: ok=True, scenarios=6, months=72,
entries=5, expected=5/5, rng_call_count=161116
```

干净协作仓库直接结果：

```text
forbidden files: 0
generated/junk directories: 0
CSV game data audit: OK, entries=32, six scenarios
player text source audit: OK
war flow UI audit: OK
war launch matrix audit: OK, checked=210
battle UI audit: OK
battle interactive flow audit: OK
battle save/load audit: OK
source-only py_compile: 68/68
source-only package import: 68/68
source-only entrypoints: 12/19
```

干净仓库不宣称需要本地 ROM 或提取 fixture 的测试通过。hash regression mismatch
仍是开放的 baseline 工作；对应状态变化审核前，不得直接更新 expected hash。

## 当前禁止的结论

- 战略 COM 已完整重建。
- 战场 COM 已完整重建。
- 所有玩家可见事件已经记录。
- 通常与上级难度已经完全解释。
- 当前策略矩阵满足天下统一验收。
- 局部 helper 闭合等于整个子系统完成。
- 项目已经完整重建整部 GBA ROM。
