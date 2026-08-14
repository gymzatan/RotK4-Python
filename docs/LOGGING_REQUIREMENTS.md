# 玩家可见日志要求

## 目标

生成的 play log 必须包含模拟输入和 GBA 玩家能够看到的全部信息。内部诊断必须
使用独立输出。

此前发现过日志行截断，以及内部策略诊断混入 play log；两者都属于验收失败。

## 两个输出通道

### 玩家日志

可以包含：

- 剧本、君主、难度、历史模式和回合日期。
- 原作中可见的玩家或 COM 选择。
- 游戏消息、报告、事件和战斗叙述。
- 完整的 actor、target、city、force、amount 和 result 文本。

不得包含：

- Python 字段名。
- raw object dump。
- ROM 地址。
- 内部 gate reason。
- 原作没有展示的隐藏敌方状态。
- `[策略评分]` 等策略分数。
- `[出征前源城]`、`[出征前目标]` 等 debug snapshot。

### 诊断 trace

可以包含：

- ROM 地址和 branch identifier。
- candidate list 和 score。
- raw field value。
- RNG bound 和 return value。
- 明确标为 omniscient 的外部策略所用隐藏状态。
- mutation 前后的 state snapshot。

诊断 trace 必须是独立文件或结构化 artifact，并明确标为玩家不可见。

## 结构化事件 schema

每个可见事件都应先形成结构化 record，再渲染文本。

必须共有的字段：

| 字段 | 含义 |
|---|---|
| `event_type` | 稳定的事件族标识 |
| `year` / `month` | 战略日期 |
| `turn` | 适用时的战斗或战略回合 |
| `visibility` | 玩家可见范围 |
| `actor_force_id` | 适用时的行动势力 |
| `actor_officer_id` | 适用时的行动武将 |
| `target_force_id` | 适用时的目标势力 |
| `target_officer_id` | 适用时的目标武将 |
| `city_id` | 适用时的主要城市 |
| `target_city_id` | 适用时的目标城市 |
| `amounts` | 结构化资源/兵力变化 |
| `result` | 稳定结果码 |
| `text_key` | localization key 或原始消息标识 |
| `text` | 完整渲染的玩家消息 |

optional field 必须按照统一 schema 省略或显式设为 null；不得输出只完成一部分
格式化的 fragment。

## 当前已接入的局部事件

共享城市转属工作组已经生成下列玩家可见结构化事件；focused fixture 同时检查实际
状态变化、事件身份和完整文本：

- `force_flag_raised`
- `periodic_rebellion_immediate_independence`
- `periodic_rebellion_battle_started`
- `periodic_rebellion_battle_result`
- `recruit_single_resident_city_transfer`
- `force_annexed_by_recommend`

这些 producer 只闭合各自 ROM apply 支。`0x08069A9C` 完整月度事件根、其后十四个
事件 helper、所有其他城市归属和全局一年/完整运行日志仍按下文验收，不能因这六种
record 已存在而宣称日志子系统完成。

## 必须覆盖的事件族

### 回合与日历

- 月/年切换。
- 原作可见时，受控势力回合的开始和结束。
- 年度报告边界。

### 经济与定时任务

- 开发、治水、商业和技术完成。
- 训练和制造完成。
- 原始 UI 展示的金、粮、人口、忠诚、开发或技术报告。
- 商人和市场消息。

### 灾害与年度事件

- 洪水、旱灾、蝗灾、疫病、歉收、丰收，以及其他已重建灾害/特殊事件族。
- 受影响城市/势力。
- 完整可见结果。

如果 GBA 会显示有名称的事件，不能只记录数值 mutation。

### 外交与其他势力消息

- 同盟提议、接受、拒绝、期限、到期和破弃。
- 原作可见时的停战、威胁、赠礼、交易、俘虏归还、劝降和异民族入侵请求。
- 宣战或战争爆发。
- 玩家可见的其他势力同盟和外交事件。

原作会通知玩家时，必须包含非玩家控制势力之间的同盟。

### 势力生命周期

- 势力建立或举旗。
- 势力崩溃或灭亡。
- 君主死亡、继承人和继承失败。
- 放浪或再起。
- 统一和游戏结束。

### 武将生命周期

- 发现、推荐、登用、失败和移动。
- 俘虏、监禁、俘虏登用、释放、交换和逃脱。
- 出奔、反叛、投降、死亡和消失。
- 原作可见时的太守变化。

### 城市生命周期

- 归属变化。
- 中立化。
- 接收/占领空城。
- 太守或本城变化。
- 原作可见时的资源运输和兵力移动消息。

### 战争发起

- 源城、目标城、双方势力、主将和参战武将。
- 原作可见时的携带金、粮和攻城器械。
- 宣战和出发消息。

### 战场行动

- round/day 和行动方。
- 移动和接触事件。
- 普通攻击、群攻、突击、远程和攻城攻击。
- 每种计略和工程行动。
- 成功、失败、目标和完整效果文本。
- 原作可见时的恢复、持续状态变化、火、天气和风效果。
- `0x0805E2E0` 实际显示时的退场携粮夺取/被夺事件；结构化 `amounts` 必须包含转移量、
  来源 side 和接收 side，文本使用对应势力名。food 为零或 linked replacement 仅转供粮位时
  原作不显示该消息，日志也不得自行补一条。
- 撤退、单挑、失败、胜利和战斗结束。

输出不得以未配对的 `(` 等 fragment 结束，也不得在“对”之后缺少 target 名称。

### 战后结算

- 胜者和败者。
- 剩余兵力。
- 城市归属变化。
- 被俘、登用、释放、逃脱或死亡的武将。
- 战果导致的势力崩溃。

## 渲染要求

- 格式化前解析完整 localized name。
- 每个事件一次性完整渲染，不跨无关 write 拼接 optional fragment。
- 内部使用结构化 ID，玩家文本使用 localized name。
- 验证每个 placeholder 都已填充。
- 保留预期换行，但不能在 actor/target 表达式中间拆开一个逻辑句子。
- 生成文本文件保持 UTF-8。

## 信息边界

玩家日志只能展示原作消息或 UI 状态提供的信息。外部自动玩家可以使用诊断
trace 作为 policy input，但隐藏信息不得泄漏到玩家日志。

## 审计要求

log audit 应验证：

- 每个结构化可见事件都有非空完整文本。
- template 引用的每个 actor/target ID 都能解析。
- 不出现禁止的诊断 prefix 或 ROM 地址 pattern。
- 不存在未配对括号或未完成的 format placeholder。
- targeted fixture 中出现要求的事件族。
- 玩家日志与诊断文件彼此独立。
- 一年和完整运行日志均可无截断解析。

建议禁止 pattern：

```text
[策略评分]
[出征前源城]
[出征前目标]
native_call_pending
0x080
gba_runtime_raw
```

准确禁止列表必须进入长期维护的 audit，不能只写在文档里。

## 闭合条件

只有以下条件全部成立，日志子系统才能闭合：

- 所有玩家可见事件族都有 producer。
- 结构化 record 和 localized text 一致。
- 原作展示时，包含其他势力之间的外交。
- 灾害和生命周期 fixture 通过。
- 战斗叙述完整且无截断。
- 干净日志没有内部诊断。
- 一年运行和一次完整统一/灭亡运行均通过 log audit。
