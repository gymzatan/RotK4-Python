# ROM 重建指南

## 目的

本文规定如何在不分发原始 ROM 的前提下，把一个疑似 GBA 行为整理成可审查的
Python 重建边界。

## 本地 ROM 边界

协作者自行提供合法 ROM，并确保它不受 Git 跟踪。部分现有 audit 预期本地文件
名为：

```text
Sangokushi (Japan).gba
```

不得提交 ROM byte、模拟器存档、大批量反汇编、提取图像/音频或二进制 table
dump。

## 单一边界的证据包

每个重建边界开始前必须归入 `REMAINING_BOUNDARIES.md` 的一个未勾选工作组。调查中
发现的 caller、callee、字段或失败分支先登记为该项的子项；只有证明确实不属于现有
工作组时，才先扩充总账和 `TASKS.md`，不得先实现再补计划。

每个重建边界都应记录：

- 入口地址和结束地址。
- Thumb/ARM mode。
- 直接 caller。
- 直接下层 call 及 call site。
- literal pool 和引用的 global address。
- input register 和 stack argument。
- return value 和 output field。
- raw record offset、width、signedness 和 sentinel。
- 分支条件和 early return。
- loop 顺序和结束条件。
- candidate 顺序和 tie-break。
- RNG 入口、参数、调用次数和调用顺序。
- persistent 与 transient side effect。
- 负责该重建的 Python 函数。
- 证明每个分支的 focused fixture。
- 仍然开放的明确上/下边界。

## 地址调查流程

1. 从总账认领一个未勾选工作组，并在 `TASKS.md` 写明本轮连续范围。
2. 确定需要解释的可见行为或运行时行为。
3. 找到最近的已知地址或字符串 xref。
4. 解码一个有界 call window。
5. 枚举直接 caller 和下层 call。
6. 把 raw field 追到稳定 structure helper。
7. 确定 candidate 顺序、sentinel 和 RNG 行为。
8. 条件允许时，与受控模拟器状态比较。
9. 实现名称边界明确的 Python helper。
10. 添加确定性 fixture。
11. 更新总账、当前状态、唯一技术事实源和相关技术文档。

## 整部 ROM xref 纪律

声称不存在 caller 或行为时：

- 搜索规范化 Thumb pointer 和直接 BL target。
- 考虑 jump table 和 indirect callback thunk。
- 考虑最低位为 1 的 Thumb 地址 data pointer。
- 搜索所有相关 owner-write 和 chain-mutation helper，不能只查某个上层命令。
- 把结论限制在明确子系统或 dispatcher 中。“ROM 中没有直接 caller”强于
  “当前战略 dispatcher 中未找到”，必须提供相应强度的证据。

没有找到 caller，不代表可以发明 fallback。

## Raw-state 规则

- 使用与指令序列一致的定宽算术。
- 保持 byte/halfword/word 截断和 wrap。
- 保持 `0xFF` 和 `0xFFFF` sentinel。
- 区分 signed 与 unsigned comparison。
- 保持 table 迭代顺序。
- 同步 Python attribute 和 raw record mirror。
- 除非 ROM 在该边界明确执行 normalize，否则不修正 malformed value。

## RNG 规则

每次 RNG 调用都要记录：

- ROM 地址。
- input bound 或 chance。
- bound 是否可能为 0。
- 出现调用的准确分支。
- candidate count 是否影响调用。
- 失败分支是否消耗 RNG。

测试应使用 recording/fixed RNG，同时断言返回值和请求 bound 的完整顺序。

## 命名约定

名称应包含行为和地址：

```text
gba_wander_random_fallback_select_city_0808ae54
_source_candidates_0808f100
_resolve_gba_com_attack_target_city_08015dec
```

不要用超出已解码函数范围的子系统级名称。

## 文档状态分类

技术说明只使用以下状态：

- 在声明范围内闭合。
- 局部闭合；上层边界开放。
- 已实现并有回归覆盖；尚未证明 ROM 对等。
- 只有静态 surface；side effect 需要显式 state。
- 开放。

闭合结论旁必须立即写出排除项。

## 战略 COM 调查清单

- force runtime target slot 和 head field。
- candidate table producer/consumer。
- relation、alliance、contact/war matrix。
- border 和 neighbor topology。
- city blocked/task state。
- officer 和 soldier candidate list。
- random gate 和 tie-break。
- target city 和 source city。
- formation 和 carried resource。
- war flag 和 force lifecycle cleanup。

## 战场 COM 调查清单

- scene root 和 side/round loop。
- unit candidate 顺序。
- action-state byte。
- move/attack/strategy dispatch。
- route 和 destination scoring。
- target 和 ability filter。
- strategy success gate。
- retreat 和结束条件。
- failure behavior，以及 action 是否被消耗。
- RNG sequence。

## 审查标准

审查者应能从贡献中回答：

- 重建的是哪个准确 GBA 边界？
- 哪些输入能复现每个分支？
- 哪些状态发生变化？
- RNG 调用了多少次？
- 哪些内容仍在边界之外？
- 实现漂移时，哪个测试会失败？

如果无法回答，这份工作仍是研究笔记或兼容模型，不能算闭合的重建边界。
