# 重建进度

本文件是协作仓库各子系统完成范围的当前状态源。详细逆向技术事实以
`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md` 为准；其他研究
笔记可以包含更多取证细节，但不得覆盖本文件的范围分类，也不得覆盖唯一技术
事实源。

## 范围与完成用语

项目有两个不同目标：

1. 重建可玩的纯 Python runtime，其行为由 GBA 代码和数据支持，并且正常运行
   不依赖 ROM。
2. 重建全部可观察的 GBA 内部逻辑，包括战略 COM、战场 COM、命令、事件、
   save/load、UI 状态机和运行时数据结构。

第一个目标已经大体实现；第二个目标尚未完成。

本仓库严格使用以下状态：

- **闭合**：声明范围具有已识别 source/address chain、可执行 Python 路径、
  focused verification，且该明确范围内没有当前已知缺口。
- **局部闭合**：helper 或局部 chain 已闭合，但上游 planner、下游 consumer、
  presenter 或 integration path 仍然开放。
- **已实现并有覆盖**：Python 行为存在且有测试，但尚未证明完整 ROM 对等。
- **开放**：证据、实现、integration 或 verification 仍有缺失。

“闭合”不会自动向上级子系统传播。target resolver 闭合不代表战略 AI 完成；
某个 battle scenario 通过也不代表战场 COM 精确。

## 当前项目快照

仓库包含：

- `rom_free_csv_runtime/` 中的独立纯 CSV runtime。
- 六个剧本和 43 城市的可读 CSV runtime 数据。
- city、officer、force、scenario、annual、command、diplomacy、military、
  battle、save/load、localization 和 presentation state 的 Python model。
- ROM 地址 audit helper 和 regression program。
- 用于比较外部自动玩家与 modeled GBA COM 的 strategy-comparison driver。
- `docs/` 下的大型地址级研究文档。

仓库不包含且不得加入：

- 原始 ROM 或其他卡带 dump。
- 模拟器存档或 save state。
- 提取的图像、音频或二进制 asset package。
- 生成的策略矩阵、play log、诊断目录、缓存或本地一次性 trace。

## 状态矩阵

| 区域 | 状态 | 当前可用内容 | 主要剩余边界 |
|---|---|---|---|
| CSV runtime 与剧本加载 | 已实现并有覆盖 | 独立启动、六剧本、可读游戏数据 | 整部 ROM 忠实度远大于 runtime loading |
| Runtime structure 与 raw mirror | 已实现并有覆盖 | city/officer/force/profile 字段和许多 raw helper | 完整 structure ownership 和全部 transient work area |
| 城市与人事命令 | 已实现并有覆盖 | 可玩 command surface 和许多地址公式 | 完整 UI/presenter 对等和剩余命令边界 |
| CITY 四领域 policy editor | 在声明 editor 范围内闭合 | 开发、治水、商业、技术的投资/武将编辑 | COM 和外部策略如何选择领域 |
| 年度经济与定时工作 | 季度根、一月年度根与月度固定尾闭合 | `0x08069A9C` 完整季度事件根；`0x0806AA30` 的薪俸、人口、仕官计数、登场、忠诚、民忠；`0x0807EFDC` 的徐庶/三顾茅庐、貂蝉、洛阳皇帝与反董卓联合事件；六剧本登场表与 400 槽初始化 | 其余年度/月度事件、完整 timed-task、呈现和难度盘点 |
| 外交与计略命令 | 许多 command path 局部闭合 | native-address packet 和可执行命令面 | 完整 COM planner 和全部 presentation state machine |
| 战略 COM 非战争 turn | 在实际 caller 调用链范围内闭合 | `0x0801A3A2 -> 0x08019FA8` 连续执行 city-buffer 两次 dispatch、`0x08011BE8` 四 child 和 `0x0801A084 -> 0x08018798..0x08018E96`；`0x080109B0/0x080942D4/0x0800DB3C/0x080AC954/0x080C152C/0x08012968/0x08008B60` 的实际 caller/mode 已收口，`0x080942D4` 生成准确 completion event；特殊势力自动外交具备原子暂停/恢复；faithful 公共入口不调用 legacy 非战争 `_decide_*` | 独立事件和势力生命周期属于各自上层边界；通用 callback、外交 UI/硬件对等仍在对应工作域 |
| 战略 COM war launch chain | 在 selector 声明范围内闭合 | target-slot caller/cadence、准确 RNG/gate、BizHawk 逐月差分、`0x0808F630` 全失败矩阵、shared `0x0808E2F0`、target/source city 与 formation staging | 独立事件和势力生命周期 |
| 中立/空城 COM 行为 | 五个独立转属事件及季度根链已闭合 | 普通 COM 调动和跨归属登用均排除中立/空城；举旗、两种周期叛乱、单驻将登用转属与劝告吞并已按 ROM apply；季度死亡/灾害/丰歉/缺粮/特殊势力关系刷新已接入；旧 guessed fallback 已禁用 | 其余年度事件、势力生命周期、长期可见事件日志与完整 target/war 驱动 |
| 战斗 terrain/init/route/move | 已实现并有回归覆盖 | 可玩 tactical map、移动、显式可选接触确认与目标选择 | mid-step 接触 UI 时点和每个 transient state 的模拟器对等 |
| 战斗命令与结算 | 已实现并有回归覆盖 | 攻击、计略、工程、精确攻门、撤退、结算 | 其余 handler 的完整地址覆盖 |
| 战场 COM | 根优先级、攻击、计略 picker 与五个 precontact movement wrapper 已闭合，通用路线/撤退/结束仍开放 | `SET_TURNTBL`、mode/readiness 初始化、fresh blocked-city `0x080AA790 -> 0x080414EC -> 0x080476C0` raw 恢复、`0x0804C818` input/委任桥接、`0x0804C3FC` 玩家 wrapper、`0x08040340/0x0804C088/0x0804AF68` 选择与整轮结束、`0x0804C00C/0x0804C200` selected-step/widget、`0x0804BC0C/0x0804BC54/0x0804BD64/0x0804BD8C` occupied/target bridge、`0x0803090C/0x0802F7B4` 移动/接触 (occupancy deployed units only) 及 action-end、`0x0802BF6C` 攻门、`0x08032EF0` primary-menu dispatcher及其 11 个顶层 wrapper、落雷玩家/COM 共用 apply、`0x0802C85C` enemy-target dispatcher及其全部七个 handler、高层决斗 `0x08046C14 -> 0x0802B300` draw/普通 E788/category-7 结果桥、`0x08026A84 -> 0x08024984 -> 0x08023EC4 -> 0x0802AA98` 自动单挑完整评分/RNG/显式 challenge 桥、`0x0805E788` direct-caller `(0,0)/(1,0)/(1,1)` apply 与通常/突撃/一斉/弩射/火矢/発石/誤撃/落石击破、`0x08026944` shared attack 的一斉/rebuild/move/normal/失败分流、`0x08024EC8 -> 0x0802709C` 火计、六计略 picker 与 `0x08027960` 调度、`0x080254C4/0x080255E8/0x08025738/0x0802583C/0x08025968` 五个 precontact wrapper 及 `0x0802D2E4/0x0802D488/0x0802D6A0/0x0802D8A0/0x0802DAB4` selector、ordinary self-root direct bit `0x20` 已证明在稳定行动态必为 mode head、`0x08058EE8 -> 0x0805815C -> 0x08057AA8 -> 0x08057A20` class `1/2/3/4/5` 人工取消/选城/通用无城 apply、dynamic→single/tag-`0x0A`/no-city mixed successor、同一 saved-next root 的 preflight/commit live family 重分派及 bit20 当前 mode→自动/委任或人工 non-primary support→result 连续链、`0x0805DC8E/0x0805D8B4 -> 0x0805DBFC` ordinary-root 手动/自动多候选继任及 `0x08058064` 多次提示/fresh-head 父循环、`0x0805DAC4 -> 0x080BFE8C -> 0x080BFAB8 -> 0x080BFF08 -> 0x0805DD80 -> 0x0805DBFC` linked-root 手动/自动可见继任、既有同模式后继与 bit/init/fresh-head 重建、`0x0200FDD8` 零/任意非零 DBFC 门和两个 caller-owned owner scope、resource-carry、`0x08023780` 稳定候选顺序、`0x08022FA8` 三 precheck/class-primary 分流/五 ladder 与 `0x08027B3C` wait-readiness tail、`0x0805DBFC` count==0 零 active candidate 已判定为原生错误状态、officer runtime-B record/table 镜像同步、appear-bushou active-head/兵力投影同步、`0x080588EC` 待機武将退却、TAIKI 与结果转换已接入并有 ROM fixture | 通用 reachable-cell/route-work 生产消费与清理、出阵 editor、完整撤退、HCOM/决战结束与全程 RNG 对等 |
| Save/load 与 RNG continuation | 已实现并有回归覆盖 | runtime save/load 和 RNG seed 恢复 | 完整卡带 storage/UI 对等 |
| 文本/localization/UI presenter | 已实现且许多局部闭合 | 多语言 runtime 和许多已解码 presenter helper | 完整 frame/input/DMA/VRAM 等价 |
| 玩家可见事件日志 | 子系统级开放 | 部分 annual/strategic event 与 `strategic_conscript_completed` 已记录 | 全部其余可见事件、干净 schema、无诊断泄漏 |
| 难度行为 | 部分实现 | difficulty byte 影响部分经济/训练路径 | 完整通常/上级行为盘点与比较 |
| 自动策略比较 | 工具已实现 | 每势力 Markdown/JSON 和 summary generation | AI 与日志闭合后的完整剧本矩阵 |
| 整部 ROM 重建 | 开放 | 已有大量地址覆盖 | 多个 planner、presenter、UI、battle AI 和 transient state path |

## 已闭合边界

### 战略 COM 执行入口

范围：

- `com_builtin` 表示所有非玩家势力在同一个 shared world 中运行。
- 回合路径调用
  `execute_strategic_com_turn(state, force, rng, allow_war=True)`。
- runtime 通过 `rotk_game.data.strategic_ai` 导入战略模块；instrumentation 必须
  patch 这个准确模块对象。

证据：

- `turn_manager.py` 与 `game_loop.py` 包含 shared entry。
- `gba_strict_verify.strategic_com_smoke()` 检查 active-war entry path。

排除项：

- 这里只说明公共入口；内部已闭合范围见下一节，独立事件和势力生命周期仍开放。

### 非战争 COM 实际条件调用链

范围：

- `0x08011BE8 -> 0x080109B0 -> 0x080108DC` 自动执行招募 child。
- `0x0801A084 -> 0x08018798..0x08018E96` 到达 planner epilogue。
- `0x080942D4` 完整 apply 与 selected-special completion event。
- `0x0800DB3C`、`0x080AC954` 的所有实际 caller/callback/mode。
- `0x080C152C -> 0x080C126C` 的 mode `0/1`、43 城写回。
- `0x08012968` 的 exact `0x0200E890`、43 城 score、sort、逐城 process 链。
- `0x08008B60` 的 `0x00..0x31` 完整 mode dispatcher。

证据：

- direct xref、两张 jump table、callback literal、mode 指令和 formatter/presenter
  call window 均由 ROM audit 固定。
- focused fixture 覆盖返回、RNG、raw/object/global 写回、失败短路和缺输入拒绝。
- strategic full、battle `116/116`、source-only `19/19`、六剧本 72/216 个月回归通过，
  RNG 与既有 manifest 均未漂移。

排除项：

- prefix-only trace 和通用未授权 callback 仍可保留显式诊断/拒绝，不属于 live caller gap。
- 其他事件、日志、通用 UI/硬件与势力生命周期不由本节闭合。

### 势力目标字段与崩溃 cleanup

范围：

- `force+0x08`：COM alliance target。
- `force+0x09`：COM attack target。
- `force+0x02`：head city。
- helper：`_force_com_alliance_target_08060a88`、
  `_force_com_attack_target_08060ad8`、`_force_head_city_08060a40`。
- 势力失去全部城市或崩溃时，其他势力 `+0x08/+0x09` 中对它的引用被清除，
  并同步 raw byte。

证据：

- focused strategic smoke coverage。
- 已记录的全剧本 turn regression 在六个剧本、72 个月上通过，得到预期 5 个
  manifest entry。

排除项：

- caller、月度刷新、单势力双次 planner 调用、fixed-seed 多年周期性重写结果和
  相同初态/相同 RNG 的 BizHawk 逐月差分均已闭合。

### 战略 COM 目标城 resolver

范围：

- wrapper `0x0808E2AC` 和 resolver `0x08015DEC`。
- 遍历当前势力按顺序拥有的城市。
- 通过 `0x080AAACC` 读取 neighbor slot。
- 过滤所选目标势力。
- 记录 source row、candidate count、positive score、best score、
  `0x020101B8` 和 `0x0200E26C` selection state。

Python 入口：

- `_resolve_gba_com_attack_target_city_0808e2ac`
- `_resolve_gba_com_attack_target_city_08015dec`

排除项：

- resolver 不修复不合适的上游 target-force slot。

### 战略 COM 源城 filter

范围：

- `0x0808F100` source candidate 与目标城相邻。
- source 属于当前势力。
- 通过 `0x080AA790` blocked-state check。
- `0x080A8724` soldiers 有效。
- 满足 `0x080D058C(0x20)` selector gate。

Python 入口：

- `_source_candidates_0808f100`

排除项：

- 不闭合后续战场决策。

### Faithful COM 中立/空城正常路径边界

范围：

- `allow_war=True` COM 路径不使用旧 `_decide_neutral_expansion`
  compatibility shell。
- 不伪造空城 officer move，也不静默占领城市。
- 普通 COM 调动 `0x0801A072 -> 0x08012968 -> 0x0801256C ->
  0x08012946 -> 0x08092564` 在 owner 不同时跳过邻城。
- 跨归属登用 `0x08015E20 -> 0x0801621C -> 0x08010BA4` 只接受驻将数
  大于一的异归属邻城；空城被排除。
- `0x08010BA4` 的目标计数大于一与 `0x0809ACA0` 城市转属特例要求的
  selector count 等于一互斥，因此这条 COM 路径只迁移被登用武将。

证据：

- `gba_strict_verify.strategic_com_smoke()` 断言 neutral target 不变，且没有记录
  legacy `move_officer` action。
- focused ROM audit 固定 `0x08092564`、`0x080AC004`、`0x080A8990`、
  `0x080ABFA4`、`0x080ABFD4` 的直接 caller 集合，并覆盖普通调动的
  owner-mismatch、跨归属登用成功、失败、空城拒绝和独立 apply 转属特例。
- `gba_city_owner_transfer_caller_families_surface_080ac004()` 与 focused audit
  把七个 caller 固定为：`0x0800997E` 共享首将插入无主空城、`0x08051FC2`
  旗揚げ、`0x080666DA/0x0806712E` 两种周期叛乱、`0x0808B794` 攻方胜利、
  `0x0809AD7E` 单驻将登用特例、`0x080A0764` 劝告吞并。
- 同一审计固定 `0x08009924` 的 17 个 direct caller、七条参数桥接、九段完整
  函数体哈希、叛乱 ROM 文本，以及旧链移除、新链追加、owner byte、city
  `+0x56` 和双 refresh 的确定性状态差分。
- `gba_wandering_flag_raise_apply_surface_08051f80()` 沿 force 的 live runtime-A 链
  调用 `0x08009924` 安置武将，消费并逐字段清空 `force+0x2A..+0x34` payload。
- `gba_periodic_rebellion_event_dispatch_surface_08069aa4()` 已执行两种叛乱分支：
  立即独立固定 100 次 shuffle 交换、200 次 `rand(43)`；战斗分支保留胜利转属和
  失败逃亡的不同 raw 变化与可见结果。
- `gba_recruit_apply_tail_surface_0809aca0()` 只在旧 `0x0100` 单驻将支记录转属；
  `gba_recommend_annex_apply_surface_080a0560()` 逐城、逐 live 武将链执行一次
  `rand(20)` 忠诚公式、道具/类型/间谍状态处理、policy slot 压缩和目标势力退场。

排除项：

- 五个事件 apply、`0x08069A9C` 完整季度根、`0x0806AA30` 一月年度根与
  `0x0807EFDC` 月度固定尾均已闭合；这不等于其余年度/月度事件、完整势力生命周期、
  target planner 以外的战争选择或全部玩家可见事件日志已经闭合。

### 放浪 flag-raise target selector `0x0808ACD4`

范围与顺序：

1. 原 pending city 无主时使用它。
2. 否则选择相邻同势力且粮最多的城市。
3. 否则选择相邻无主城市。
4. 否则失败。

Python 入口：

- `commands.gba_wander_select_flag_raise_city`
- `commands.cmd_gba_wander_flag_raise_apply`

过时的 global-neutral fallback 已被排除，不得恢复。

### 放浪 landing selector `0x0808AE54`

范围：

- 扫描 base city 和 `0x080AAACC` neighbor slot。
- 第一 random pool：owner 与 subject force 不同。
- 第二 random pool：全部扫描城市。
- 最终 ROM branch：`0x08071500(0x2B)`。

Python 入口：

- `commands.gba_wander_random_fallback_select_city_0808ae54`

排除项：

- 上层 caller `0x0808B064`、`0x0808C812` 仍有 selector 边界以外的副作用。

### CITY 四领域 editor

范围：

- 开发、治水、商业和技术领域。
- 投资编辑。
- 每个领域分配 0 至 2 名武将。
- 重复和城市成员检查。
- staging、dirty check、确认、取消和 commit。

Python 入口：

- `commands.gba_city_policy_editor_state_machine`
- `commands.cmd_city_policy_set_officers`
- `commands.cmd_city_policy_set_investment`

排除项：

- 不能证明自动策略选择治水的时机与原始 COM 相同。

## 局部闭合或已实现的战略路径

### Active-war 与 alliance entry chain

可执行局部链覆盖：

```text
0x08019BDE -> 0x08071468(0x1E)
             -> 0x0808F630
             -> 0x0808F528
             -> 0x0808F1D8
```

已覆盖 gate：

- 当前势力有 head city。
- 当前势力没有 active-war flag。
- 30-percent upper random gate 成功。
- `force+0x08/+0x09` 产生 target。
- target force 存在且不同于当前势力。
- target force 有 head city。
- alliance term 和 contact/war flag 允许所选 mode。
- target city resolver 产生城市。
- source candidate filter 产生源城。
- directed relation 和 source-soldier gate 通过。

局部实现还包括：

- `0x080AFA4C -> 0x080C50D8` COM auto-confirm source selection。
- `0x080B8E10` COM unit-row formation surface。
- `0x0808F1D8` carried-resource initialization：当前解码为金 0、可用时粮 1、
  冲车 0、投石车 0，且该资源 block 不调用 RNG。

target-slot 的 Python 长期验证和模拟器差分均已闭合；战场 COM、独立事件和势力
生命周期仍然开放，因此这里只闭合 selector 的声明范围。

### Force candidate count、月度顺序与 planner cadence

`_force_candidate_count_08062260`、`_force_candidate_filter_0806202c`、
`0x080635F0 -> 0x08062EA0/0x08062F74 -> 0x0801A11C` 已可执行并有 ROM 审计。
`0x020106A0` 由 `0x08064ECC` 月度刷新，`0x08062F74` 生成
`0x02013507` 并执行 100 轮双随机交换，`0x02013506` 保存恢复索引。
普通势力通过 `0x0801A2AE` 与 `0x08019FA8 -> 0x0801A06E` 两次调用
`0x0800FF0C`；特殊势力和已确认 UI early-return 只到达外层调用。

`0x0806202C` 的参数方向、六个 mask 位，以及 `0x08062260/0x0806212C/
0x08062234` 全部固定 mask caller 已闭合。`0x0808937C` 仍是 scenario random
setup，不是 candidate table。Python 多年变化已由六剧本 36 个月 fixture 锁定；
BizHawk 逐月差分也已闭合。后续不得重开 caller/cadence、mask/filter、RNG 或该
target-slot 声明范围。

### GBA 季度、一月年度与月度固定尾事件

季度范围已经闭合：

- `0x08062EA0 -> 0x08062F52 -> 0x08069A9C` 在日期推进后按
  `current_month % 3 == 1` 执行。
- `0x0806632C` 处理死亡、太守替换与君主继承；后续按 ROM 顺序执行叛乱、民变、
  疾病、疫病、蝗灾、台风、洪水、丰收、歉收、季度 flag 清理、义勇兵、缺粮和特殊
  势力关系刷新。
- 玩家选择、runtime-A/B、city/force/global 写回、RNG 和可见文本均由 focused fixture
  与六剧本长期回归覆盖；旧 SFC 随机事件处理器不进入 live 月度路径。

一月年度根也已经闭合：

- `0x08062F5E -> 0x0806AA30` 在季度根之后执行，并严格调用
  `0x08069AF4/0x08069E2C/0x08069E94/0x0806A790/0x0806A920/0x0806A9D4`。
- 薪俸不足、人口增长、仕官计数、隐藏/预定武将登场、忠诚与民忠的 RNG、raw/object/
  global 写回、失败支和可见文本均已接入生产 `TurnManager`。
- 六剧本登场记录/年份表逐字节通过 ROM 审计；scenario init 物化全部 400 个 runtime-A/B
  槽，空槽保持 type `7`，正常 runtime 不读取 ROM。
- 君主死亡统一先经 `0x0800A2F0 -> 0x08009640` 从城市链摘除，再进入
  `0x08065A9C` 继承并最终写 type `7`；focused 夹具固定继承后的 owned 链。

每月固定尾也已经闭合：

- `0x08062F62 -> 0x0807EFDC` 按固定顺序调用 `0x0807DC68/0x0807DCF8/
  0x0807DE8C/0x0807EF60/0x0806E2F0(0)`，不执行通用税收或粮收。
- 徐庶/三顾茅庐、貂蝉、洛阳皇帝与反董卓联合的 profile 表、显式玩家选择、RNG、
  runtime/global 写回和失败支均已实现；31 段函数体、直接 BL、六张表与
  `0x08006CF4` no-op 有 ROM 审计，focused regression 为 `7/7`。
- live 月末顺序、六剧本 72/216 个月回归和 source-only 入口均通过。

一月根以外的其他年度/月度事件、完整生命周期和全局日志仍按总账开放。

## 已实现并有回归覆盖的 runtime 区域

以下区域具有可执行行为和 focused test；除非上文较窄的边界明确写为闭合，否则
不宣称整部 ROM 精确。

### 数据与 structure

- 六个剧本的 CSV scenario loading。
- city、force、officer、profile 和 battle record。
- raw runtime mirror 和 encode/decode helper。
- runtime game-data manifest check。
- scenario normalization 和 ownership chain。

### 命令

- city policy 编辑和 timed-task assignment。
- 登用、征兵、训练、制造、褒美和施し。
- 军事移动、运输、编成和战争发起 surface。
- 外交、情报、访问、请求、信息和君主命令。
- 商人/市场分支和 assignment report。

### 战斗

- terrain layer 和 battle resource loading；`0x080474BC..0x08047538` 选出的
  payload 解压到 `0x02030000`，`0x080BAEFC` 只执行 VRAM 图形传输，不再被当作
  `0x020221FC` init-work 底板。
- 初始部署和 unit construction；COM `war_launch` 要求 caller-owned 精确 `0x280`
  raw，并按 `0x080B7FAC -> 0x0805A924 -> 0x080BB178` 只为每个 packet row root
  做首空 init-entry 插入。defender row 仍按每侧部署 UNIT 上限
  `GBA_BATTLE_SIDE_DEPLOY_UNIT_CAP=5`（packet `0x41` unit_cap）生成，与 materialize
  的 `_city_defender_rows(cap=5)` 一致；linked member 不占 init entry。
- fresh scenario 的 init-work 零块由
  `0x080000C0 -> 0x0807F55C -> 0x0800020C` 的 DMA3 全 EWRAM 清零显式物化；
  normalize 对缺块保持缺失、对非空短块报错，不能替 war launch 或保存态补零。
- route generation 和 movement acceptance。
- contact handling、persistent status、weather 和 wind state。
- battle scene loop、玩家命令、结算和 save/resume。
- battle AI tactical scenario regression fixture。
- display label、OAM-oriented surface 和 text message regression。

### Save、replay 与完整性

- runtime save/load schema。
- RNG seed persistence 和 sequence-alignment fixture。
- save-payload 和 WRAM snapshot corpus。
- source-only entrypoint 和 command playthrough regression。
- package manifest 和 ROM-integrity fixture check。

### UI 与文本

- 多语言 runtime 文本。
- command 和 battle text-source audit。
- 多个已解码 selector、formatter、tilemap、text-object 和 presenter helper。
- 正常玩家输出不显示内部地址和 diagnostic reason field。

## 开放的重建边界

整部 ROM 的完整、可勾选剩余边界只维护在
[`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md)。本节保留各子系统证据摘要，
不能替代总账，也不能把旧 `post_boundary` 或 `boundary_count=0` 口径当成完成证明。
总账当前为 `92` 个开放、`35` 个已闭合验收项，并以六条全 ROM 覆盖/未知消除门禁防止未分类区域成为计划外
工作。非测试源码当前 `80` 个字面 pending/显式未实现 marker 已归并为 `39` 个 owner，
全部映射到总账父项并由 `gba_post_boundary_audit.py` 双向检查；详细清单和 owner 归属只维护在
`docs/REMAINING_BOUNDARIES.md`。

特别需要纠正的是：开放范围不只包括 target planner、中立事件和战场 COM；玩家战略命令
集成、战争结算、runtime/save/RNG、UI/硬件和音频呈现也都在总账中保持开放。但
`0x0801A3A2/0x08019FA8` 非战争 COM 主调度、`0x08011BE8` 四 child 和
`0x0801A084 -> 0x08018798..0x08018E96` 已由公共入口连续执行，不能继续引用旧
policy-placeholder 文案把它们列为剩余边界。legacy `StrategicAI._decide_*` 只作为兼容
surface 存在，faithful 公共路径不调用其中的非战争策略。

### 城市归属转换后的独立事件实现与日志

已闭合范围：

- 已审计的 `0x0801256C -> 0x08092564` 正常 COM 调动只接受同 owner 邻城。
- 已审计的 `0x08010BA4` 跨归属登用排除空城，且不能触发城市转属特例。
- `0x080AC004` 的直接 caller 是 `0x0800997E`、`0x08051FC2`、
  `0x080666DA`、`0x0806712E`、`0x0808B794`、`0x0809AD7E`、
  `0x080A0764`；它们已经分别归入共享首将插城、旗揚げ、两种周期叛乱、攻方
  胜利、单驻将登用特例和劝告吞并。
- `0x08009924` 的共享上层还包括武将迁移、俘虏逃亡/交换、战后安置、剧本
  设置/读取和俘虏外交；它不构成普通 COM 通用占空城入口。
- `0x08051F80` 举旗、`0x08066680/0x08066C54` 立即独立、
  `0x08066D8C/0x080675AC` 叛乱战斗、`0x0809ACA0` 单驻将登用转属和
  `0x080A0560` 劝告吞并均已可执行；每条成功/失败支都有 focused raw/object/RNG
  差分和 caller/event 身份明确的可见 record。
- 劝告吞并忠诚写入为
  `u16(100-rand(20)-(isqrt(profile_distance*90)>>1))`；每名 live 武将只消费一次
  `rand(20)`。policy slot-0 清除会把 slot-1 压到 slot-0，不得误写成整表清空。

已接入边界：

- `0x08062F3C -> 0x08062F52 -> 0x08069A9C` 已整体接入生产月度路径：
  `0x0806632C` prepass、两种叛乱和十四个后续 helper 按 ROM 顺序执行，玩家继承人/
  太守选择显式注入，缺输入直接失败；旧 SFC 月度事件 pass 不再运行。

剩余边界：

- 一月根以外的其他年度/月度事件、完整势力崩溃/再起/统一状态机和全局玩家可见日志。
- 长期运行中的每次归属变化写入干净的玩家可见事件日志，并保留 caller/event
  身份；不得用猜测 fallback 代替。

### Target planner 长期验证

已闭合范围：

- fixed-seed 六剧本各 36 个月的 `force+0x08/+0x09` first、last、unique、写入
  时点和消费结果。
- `0x08071498/0x08071500` 使用完整 32 位 LCG、高 15 位 raw 与 `n==0` 不推进；
  `0x0800DCEC` 只有 rank 不大于首轮且第二轮非零时返回 0/提前结束，其余分支返回 1。
  `0x080068E0` 的 runtime-A `+0x12` index 与 `0x08219A40` 表转换已固定。
- 边境、同盟、战争、势力崩溃和载入后的 slot/raw 同步与陈旧槽清理。
- planner 4238 次、决策 2129 次、RNG 请求 436510 次；unexplained change、
  raw mismatch、stale slot、初始链异常和运行中链异常全部为 0。
- summary/monthly/RNG/load-check 四项确定性 fixture 为 `4/4`，manifest SHA-256
  `d558de26f986129d4c6d96f072cd9f4093bb9a389bbac097deaf3ec74f9a6bbd`。
- 相同初态和 RNG 的 BizHawk trace 两次完全一致：27 planner、56 RNG、8 stale-slot
  clear；逐调用比较 21 势力双槽与 seed-after，mismatch 为 0，trace SHA-256 为
  `21F48AEFB146B417F638BBDC3C5761836F53E16DE2DA476012217F1147E59B3D`。
- `0x0808F630` 先写 `0x0201C248`，any-war gate 后才清 `0x0201C246/C247`；
  active/alliance child 都经 `0x0808E2F0`，10+2 byte packet 的 partial write 和所有
  失败顺序已有 focused matrix。

### 战争武将链与攻城 owner apply

已接入实际结算：

- `0x08097734` 对选中武将逐个执行 mode `0` 的 `0x080097AC` 或非零 mode 的
  `0x08009640`，先从 source city raw owned-officer 链移出。
- `0x0805746C` 建立最多三人的 id/mark 表，`0x080572A0` 再逆序对 mark `1/0`
  分别调用 `0x0805EA54/0x0805E788`；只有实际进入 `0x0805EA54 -> 0x08009924`
  的条目才插入战略城市链，不能在选择城市时无条件建链。
- `0x0805EA54` 已按完整 apply 接入：root-active occupancy/坐标清理、carried 粮金、
  `0x0805E820` 百人兵/质量/七兵科库存换算、`0x0805AA40/0x0805AC1C`
  active/linked 脱链、`0x08009924` 战略插链、`0x0805CD38` runtime-B reset、
  `0x0805C10C` action-ended 和 `0x08041028` 地形扫描均有 ROM/hash/raw-diff 证据。
  city owner 不在本体中分支；中立空城只由 `0x08009924 -> 0x080AC004` 转属，高层
  post-battle city projection 不再标成该原生函数。
- 攻方胜利先经 `0x0808B7C4 -> 0x0805EE54 -> 0x080097AC` 清目标城旧链，
  再经 `0x0808B794 -> 0x080AC004` 更新旧/新势力城市链与 city owner raw byte，
  随后才安置参战武将。
- city head 与 runtime-A next/city lane 同步 object record 和 live central table；
  六剧本长期 fixture 每月检查 cycle、越界和跨城重复，问题数为 0。
- city record object<->central-table **整条 0x5C 记录**镜像同步已闭合：
  `normalize._mirror_city_records_to_table` 逐城把对象 `gba_runtime_raw_record` 整条镜像进
  `gba_city_runtime_table_raw`，在 `repair_state_links` 末尾与 `gba_war_launch_apply` 战斗场景
  读表前两处调用。ROM 只有单张 city runtime table（`0x080A8188`）；Python 拆成对象记录与中央表
  两份，office-slot setter `0x080A8458/0x080A8408`（含 `0x080097AC` 清空離任軍師 `+0x0C`）与金/粮 op
  只写对象，故活跃列（office slot `+0x0C/+0x0E`、gold `+0x12`、food `+0x14`、soldiers `+0x16`）漂移。
  全量镜像使这些活跃列在退却选城读表前与对象一致；结构列（next-city `+0x00`、head `+0x02/+0x03`、
  owner `+0x18`）本就同步、全量复制对其无影响（文件级探针证明实际改写偏移恒为
  `{0x0C,0x0D,0x0E,0x0F,0x12,0x13,0x16,0x17}`）。战斗退却选城 `0x08057AA8 -> 0x080A8724` 的
  逐字节 object==table 检查因此通过。
- `0x080273A8` appear-bushou（援軍/武将出現）apply 的 battle unit runtime-B 镜像物化
  已闭合：`_battle_ai_materialize_appear_bushou_080273a8` 构造 `BattleUnit` 时按投影
  `flags1a` 设 `battle_runtime_flags1a`（+0x1A）、按官 `+0x17` 设 `wait_recovery`，与主
  部署物化路径一致，使 wait-recovery action-ended 谓词 `0x0805C15C` 接受 appeared root。
  `0x080273A8` 多 appearing 官的 mode-ring 整合（`0x0803FE9C` 单 head 不变量）也已闭合：
  ROM 反汇编证明 `0x080273A8` 在 `0x0802778A` 对物化 root 调用一次 `0x0805A924(root)`；
  `_battle_ai_mode_ring_link_appear_0805a924` 按该规则从 `0x0200F3EC + mode*2` raw head
  建链：force head（`0x08009040`）或 `+0x1A bit 0x20`
  （`0x0805BEA8`）前插，否则沿 `0x0805A890(+0x0C)` 尾插，并重写整条链 `+0x0C` 镜像，
  同步 runtime-B object/table、current-city raw head 与 Python mode 索引，使普通援军
  尾插、`0x0803FE9C` 只保留一个 active head；已退场但保留 source class 的可见 unit
  不会被误算为第二 head。
- officer runtime-B object record、中央表与战略 task 属性的战前镜像同步已闭合：剧本
  物化与 `0x0808937C` setup 写表后由 `_sync_officer_runtime_b_raw_records_from_table` 把
  中央表整条 0x1C 字节回灌 object 缓存；`gba_war_launch_apply` 在战略→战斗边界调用
  `_mirror_officer_runtime_b_to_table`，只从属性刷新表 `+0x03/+0x04/+0x05` 三列，再使
  object==table，不重打包 `+0x0C/+0x0E/+0x12/+0x14..+0x1A` battle-transient 列。追击伤害
  `0x080571C8 -> 0x0805AD1C` 的 record/table preflight 因此通过。
- `0x080273A8` appear-bushou（援軍/武将出現）apply 的 runtime-B 根字段投影同步
  已闭合：`0x08027724` 经 `0x0805AD1C` 写 `+0x12` 兵力；`0x08027746..0x0802777E`
  把当前战场城市 `0x080A9218` 的 `sanzoku` 经 `0x0805AF0C` 写 `+0x14`，把
  `0x080A910C` 的 `toboku` 经 `0x0805AF6C` 写 `+0x15`。
  `_battle_ai_appear_bushou_write_runtime_b_root_fields_08027724` 在 readiness 与
  `BattleUnit` 构造前同步中央表和 object 记录的 `+0x12/+0x14/+0x15`，使追击兵力
  preflight 和两项质量投影都来自 exact raw。非部署武将被当作追击 actor 时的
  `+0x12` 处理见下一条 `0x080588EC`。
- 初始部署 row root 的 runtime-B `+0x12/+0x14/+0x15` 物化已闭合：`0x080B7FAC` 第一轮先经
  `0x0805CD38` 重置每名 row officer，第二轮只读取
  `0x020220E8.officer_triplets[row][0]` root；`0x080B817C..0x080B81A6` 从
  `0x020220E8+0x28+row*2` 读取百人兵、乘 `100` 截为 `u16`，再调用
  `0x0805AD1C(root, troops)`；只有该百人兵非零时，`0x080B81C2..0x080B81EC` 才把
  packet `+0x3F city_sanzoku` 写入 root `+0x14`，把 `+0x3E city_toboku` 写入
  root `+0x15`。主物化在 readiness seed 前同步三个字段；linked member 和零兵 root
  的 `+0x14/+0x15` 仍保持第一轮清零值，未部署预备武将不进入该写入。
  未受伤守方退却时的 `0x0805746C -> 0x080571C8 -> 0x0805ACF8` 因而读取到与
  `BattleUnit.soldiers` 一致的 raw gauge。
- `0x080588EC` 待機武将退却移城已闭合：`0x08058BAC` 的 `0x0800A9E4(0x10)` 待機列表与
  `0x08026590` MAKE_AWAY（ROM 于 `0x08026622` 调 `0x080588EC`）逐个经 `0x080588EC` 移城，
  序列 `0x080097AC` 摘链 → `0x0805CD38` 重置 runtime-B → `0x0805BC70(officer,0)` 设 battle
  class 0（`+0x1A=0x0100`）→ `0x0805A924` 接 mode ring → `0x0805746C` 追击/移城 →
  `0x08009924` 插入目标城战略链。
  `_battle_ai_officer_runtime_reset_0805cd38` 按 `0x0805EA54` 已用的重置字节集把 `+0x12`→0
  （x/y=FF、mode/linked-next=FFFF、`+0x14/+0x15/+0x16=0`、linked-root=self），保留
  `unit_soldiers`/`+0x08`/`+0x09`/`+0x17`；`_battle_ai_retreat_waiting_officer_apply_080588ec`
  组合战略摘链、reset、class 写入、现有追击/移城与目标城插链，`0x08058BAC` 待機路径与
  MAKE_AWAY 统一改用它。非部署预备武将因 `+0x12=0` 追击零损失、战略兵力随本人移城；瞬态
  `0x0805A924` 接链无持久 Python 影响，未单独投影。
- 玩家 selected `0x0805899C` 待机武将子集退却已闭合：完整函数体 SHA-256、唯一 caller
  `0x08058E1A`、13 个 BL、literal 与 saved-LR 已固定。无待机武将、无 selector-5 城市、
  人工选城 `0xFF`、`0x080AF9BC` 返回 `0/0xFFFF` 均按原分支返回；正返回与 marker bitmap
  分开解释，只对非零 marker 调 `0x080588EC`。focused diff 固定 runtime-A/B 与源/目标城市
  改变，battle global/current-city work/route 和当前行动武将不变；本体无直接 RNG，
  选中项的 `0x0805746C` 仍按原生追击路径消费 RNG。

排除项：俘虏和战后每名武将的全部上层命运分支仍按各自边界调查；这不等于整个
战斗结算或战场 COM 已闭合。

### 战场 COM

已闭合并接入的调度边界：

- `0x0804CBD4` 按 `0x081E47D4` 两组模式表构造带 `0xFF` 终止符的 mode order。
- 接纳 mode ring 时按 `0x0805B6F8 -> 0x0805B070` 写 linked-root readiness；
  船战地图类、骑兵、冲车/发石车和 `runtime-B +0x14/+0x15` 分支均保留。
- `0x0805BD98` 不是 root identity predicate：它先经 `0x0805A6B8 -> 0x0805A68C`
  解析 linked root 及其 runtime-B record，再测试 `+0x1A bit 0x08`；root identity
  由独立的 `0x0805A708` 判断，因此 member 读取的是 root 的 active-head bit。
- `0x0805BDD0(root,value)` 已按 ROM 接为 bit `0x08` 的精确 set/clear；
  `0x08047770` 只在可见部署坐标写入后调用它置位。init-work projection 不提前置位，
  初始部署和 `出陣` materialize 只写可见 root，member 通过 root 继承该判定。
- `0x08023594` 先取自身战力十分之一；有邻敌时执行邻敌和减自身的 capped subtract，
  再加 linked-root 最大有效智力乘 50；无邻敌时只返回自身项。
- `0x0800BEF4` 的 mode 候选为稳定降序；`0x08023780` 的 preview/pass1、五项
  skip gate、pass2 重扫、selected officer 和 `0x08023354 -> 0x0805B070(..., 0)`
  action-end 均进入 runtime trace。
- `0x0804C818` 的确定性开头已接入：沿 mode ring 对 readiness 非零 unit 调
  `0x080BB660`，再由 `0x080BB7C8` 按已验证 slot/mask 表重建
  `base+0x04..+0x0C` 五个 halfword；pass1 和 action-end 通过
  `0x080BB714 -> 0x080BB7C8` 清 active 并重建。
- `0x08022FA8` 根策略与五条 `_LAST_WAIT_CHANCE` 已在下层返回接口处闭合：
  六段完整 body、逐 call-site BL 和唯一 direct caller 均固定；precheck 严格按
  `0x08022B60 -> 0x08022E78 -> 0x08022EE4` 短路。`0x0805C598`
  按 runtime-B battle class 分流，class `0/3` 再以 selected id 是否等于
  `0x0200EFBC` 区分 TOP/ZAKO，class `1/2/4/5` 直接走 SUP_OTHER；linked-root
  identity 不参与该分类。候选为空、gate 或 command 原生失败才继续下一项；缺 raw、
  非 mapping 返回和 Python 异常直接上抛，不转换成失败或 wait。无目标仍进入 root，
  正常穷尽后才执行 action-end。
- `0x08027B3C` wait tail 已按 `0x0802542C -> 可选 0x080323C4 -> 必做
  0x0805B070(selected,0)` 接入。`0x0802542C` 先跑 repair predicate、gate-state、
  single-opponent `0x0803DEA8` contact，再且仅再调用一次
  `0x08071468(100-gate_state)`；前置失败零 RNG。最终 `+0x16=0` 同步 linked-root
  BattleUnit、officer record 和 full runtime-B table，repair 成功不追加伪 wait。
- active-summary 后的 exact gate 也已接入：`0x0805C5DC` 按 owner force 的
  `0x0201351D+force` byte 判断人控，非人控分支读取 `0x0200FD28` 和 raw
  `0x030C` chord；`0x0804C534/0x0804C594` 执行全委任 predicate、A-release、
  301-tick 窗口和 exact A/B 分支。
- `0x080B00D8(0x0201059C,0)` 非零时才沿 mode ring 调
  `0x0805BE58(unit,0)`；getter/setter 都先解析 linked root，Python 同步 root
  decoded state、unit mirror、officer raw record 和 full runtime-B table raw。
- raw input、confirm 返回和已解析的 `0x0804C3FC/0x08023780` 返回必须显式提供；
  输入耗尽、10-bit 越界或需要的返回缺失均直接报错。
- 玩家入口已接入 `0x08040340` 两种 scan mode、`0x0804C088` mode/readiness/
  delegated/status/current-cell 选择 gate、`0x0804AF68` end-all confirm/apply 和
  `0x0804C3FC` 的 `0x7020` mask/cursor/返回 wrapper。
- `0x0804C200` selected-unit step 已按主 chooser 返回闭合：`0xFFFF` 共用
  `0x0804AF68`，`1` 进入 lazy save/load widget，`0x07D0..0x07D4` 直接映射
  `0x0804C00C index 0..4`，其余返回先经 `0x0803E028` 再走
  `0x0803DF98 -> 0x0804C088`。widget 返回只解释 `0 = save`、`1 = load`、
  其他重试，不与 command code 混用。
- widget 首次建立会物化 `0x0200FD48` 的 `0x14` 字节 descriptor 和
  `0x0200FD5C` latch；load 成功执行 `0x080BAEA0`，按 ROM 范围清 init-work
  header、22 entries 的确认字段和 sentinel，同时同步 BattleState/GameState raw/
  decoded mirrors。
- `0x0804C00C` 的 index `0/2` 分别按 `0x0804AF68/0x0804B5FC` 非零返回转换为
  dispatcher `0`；index `1/3/4` 调用下层后固定返回 `1`。`0x0804C3FC` 现在可
  直接执行 C200，C200 返回 `1` 后再执行 BD8C；C200 返回 `0` 时读取 live
  `0x02013500`，不再必须由调用者伪造 C200 return/global bridge。
- `0x0804BD8C` context target bridge 已接入 entry action-ended/delegated gate、
  chooser `0/非零/0xFFFF`、retry seed、empty reachable move、gate 分支、occupied
  resolver `0/1/2` 解释、active clear/rebuild 与 shared result tail；所需 chooser、
  confirm 和尚未闭合的下层返回均须显式提供，输入耗尽直接报错。
- `0x0804BC54` 已接入同 linked-root、opposite-side menu、friendly switch gate、
  shared tail 和 selected-root rebind；`0x0805A6B8/0x0805C68C/0x0805C558/
  0x0805C15C/0x0805BE20/0x0805C290/0x0805C3F0` 直接执行。敌方 7-entry
  availability table 仍必须显式提供；被实际调用的 `0x0804AE20` 直接读取严格
  raw battle globals；同-root
  `0x08032EF0` 与敌方 `0x0802C85C` 都可隔离提供 trace，也可执行 strict
  dispatcher。BC54 与 2C85C 的两次 `0x0802C658` 结果分别显式，不静默复用。
- `0x08032EF0` primary-menu dispatcher 已按 11-slot availability、visible-order
  映射、command `1` 的 `0x08032B44` predispatch/rebuild 和固定 handler pointer
  接入；cancel 的 `0xFFFF` 与 handler `r0` 均被 epilogue 的 saved LR 覆盖，唯一
  caller 下固定返回 `0x0804BC7F`。32EF0 的唯一 direct caller、三段 body hash、
  两张 ROM table 和 `8/7` 个 BL 顺序均已固定。
- 11 个 primary 顶层 wrapper 已按完整 body、BL 顺序、direct caller、嵌套 command/
  dispatch table 和 native return 接入 executable bridge；dispatcher 会记录
  runtime-A/B、battle-global、current-city/current-battle work、init-work、route-work、
  unit 与 RNG 的前后差分。`消火/寝返/修復/罵声` 执行精确 apply shell，`情報/罠`
  只执行 presenter 控制，`委任` 同步 runtime-B raw mirror；其余 wrapper 严格停在
  已有直接证据的顶层边界。
- `0x08055CBC..0x08056388` 落雷已接入玩家 `計略` raw slot 7 与 COM
  `0x08027960` 首选分支：九段完整 body hash、全部 BL/direct caller、天气与
  capability bit 23 gate、caster later-equal tie、三段目标 RNG、零候选陈旧
  `0x020106A8[0]` 读取、共享 action-end、兵力十成留一、伤兵、粮减半、
  runtime-B `+0x15/+0x17/+0x08/+0x07` 写回和 saved-LR return 均有 ROM/raw
  fixture。玩家与 COM 只通过 `0x080562D4` 这一条共享 apply tail；没有默认目标或
  失败补救。
- `0x0802C85C` enemy-target dispatcher 已按 internal `0x0802C658`、target/
  selected `0xFFFF` 坐标分支、7-slot visible mapping、固定 handler pointer、
  `0x080CBB3C` 寄存器桥和 saved-LR epilogue 接入。它的 388-byte body、9 个 BL、
  唯一 caller、两张 table 与 bx-r3 thunk 均有 ROM hash；count-zero、cancel 和
  handler 路径固定返回 `0x0804BCD1`，BC54 executable mode 保留 outer/inner
  两次 availability。
- `0x08028CF1/0x08028CF0` enemy-target `通常` handler 已可执行：216-byte body、
  13 个 BL、七个 direct caller、table pointer 和 saved-LR return 均已固定；互伤、
  linked-root action-end、linked-member cost、target-first 击破分支与 runtime-B raw
  写回有四种存亡 fixture，runtime-A、battle global、位置、朝向、route-work 保持不变。
- `0x08029BD5/0x0802A539/0x0802A8F1/0x0802975D/0x0802B3B9/0x0802B621`
  六个非常规 enemy-target handler 已逐 slot 接入 2C85C：六段完整 body hash、
  `24/13/17/1/7/15` 个 BL、全部 direct caller、`r0/r1` 参数、handler
  `r0=0x0802C9CF` 与 dispatcher `r0=0x0804BCD1` 均有 ROM fixture。状态差分覆盖
  一斉 count `0/1/>1`、弩射/火矢/突撃/発石伤害与 action-end、火矢天气及 marker
  spread、一騎接受/拒绝和 init-active refresh；所有分支都不清 route-work，也不在
  失败时改选 fallback 命令。
- `0x0804BC0C` 成对清 `0x0200FB0C/+0x0E` overlay latch；`0x0804BD64`
  只按 selected linked-root `+0x1A bit 0x80` 返回。两段和 `0x0804C00C`、
  `0x0804C200`、`0x0804BC54`、`0x0804BD8C`、`0x0805C15C` 均有完整 ROM body
  hash；C00C 的 5 个、C200 的 20 个、BC54 的 17 个、BD8C 的 30 个 Thumb BL
  call-site/target 顺序也逐项固定。
- status reject 经 `0x0805C194` 清 linked-root runtime-B `+0x16` 并置
  `+0x1A bit 0x80`；end-all 只清 current-mode non-delegated root readiness 与
  当前 officer init-entry active。两条路径都同步 raw record/full table，且有逐字节
  差分 fixture。
- 成功移动现在区分 route path 的剩余/消耗 readiness 与最终动作状态；坐标写回
  runtime-B raw `+0x0A/+0x0B` 后，direct/normal move 均经 `0x0805C194` 把
  linked-root readiness 清零并置 action-ended bit，不再保留旧的 direct-move 偏差。
- `0x0803090C..0x08030F44` 完整 body、57 个 Thumb BL 和两个 direct caller 已固定。
  `0x0804BBF0 -> 0x0803C5CC -> 0x0802E7E4` chooser overlay 与 normal executor
  各自执行一次 10 轮双 `rand(6)`；direct `0x08030194` executor 不再建路且零 RNG。
  score grid、route work 和 reverse-direction buffer 原样驻留、不做清理；两支均保持
  runtime-A 与朝向不变。`0x08027B3C` 的完整 caller 集只来自 COM ladder，因此玩家
  普通链没有独立待机 handler，空格移动的 `0x0805C194` 即统一 action-end。
- `0x0802F7B4` local-target dispatcher 已闭合：496-byte body、13 个 Thumb BL、
  四个 direct caller、mode-1 直取、human/nondelegated 六项 manual chooser、取消/
  重试、`<=1500` 自动拒绝、later-equal weakest tie-break 和三条 native return 均有
  ROM/raw fixture。`0x0803090C` 的 attack confirm 与 target cancel 都是显式输入，
  拒绝不触发默认目标；外层移动仍按 ROM 结束 linked-root action。当前交互执行最终
  `0x08030EC2` surface，`0x08030DE2` mid-step UI 调度仍未拆成独立时点。
- `0x0802BF6C -> 0x0802BDB4 -> 0x0802BB14` 已作为 BD8C executable gate path
  接入：side/tag/gate/range reject、普通与特殊地图公式、冲车投影、发石车范围、
  严格两次 RNG、门值写回、action-end、cost 和开门 mode `3/0` tails 均有整段
  body/BL/caller/raw-diff 证据。predicate reject 零 RNG/零写入；apply 不改
  runtime-A、battle global、route-work、位置或朝向。
- `0x0805AFA8` 已校正为 `runtime-B +0x15` 饱和减，`0x0805AFEC` 为活单位
  `+0x15` 加法并 cap `100`；两段 wrapper 与 `0x080711D4/0x08071238` 下层 helper
  都有 ROM hash/BL 和 raw-table focused fixture。状态、落石与开门调用不再沿用旧的
  相反语义。
- `0x0805C614` 只按 `0x0803E8EC` 的 shared battle-cell bitmap 判断，不使用
  `fire_cells` fallback；`0x081E4790/0x081E4794` 四个 reason code 已由 ROM 表固定。
- `0x080BAF1C` sentinel 写入、`0x080BAF44` 缺失 officer no-op、
  `0x080BA424` 的 `0x0805C290/0x0805C3F0` guard，以及 raw/decoded 双 mirror
  同步均有确定性 fixture；损坏 raw 或分叉 mirror 不进入 fallback。
- 自动 battle scene 与手动回合敌方阶段不再使用 side/武将编号临时排序，也不再把
  mode 猜成 `0/3`。
- `0x0804C990 = TAIKI_KAIFUKU` 与 `0x0804CB40 = TAIKI_FIRE` 已作为每个
  turn-order mode entry 的后置 subrunner 接入。wait-recovery 的 linked-member
  重复 capped add、fire-cell 的兵力/士气/训练/携粮分支、两类 side-local food raw
  lane、保存 LR 的 native return 和零 RNG 消耗均有 ROM body/BL/direct-caller 与
  focused 状态差分证据。
- `0x0804AE20` battle-result converter 已闭合：328-byte body、六个 BL、五个
  direct caller、`0x0804ADB4/0x0804ADD8/0x0803EE64/0x0803F000/0x0803EEA8/
  0x08040834` 下层 body/BL、`0x081E3938` 43-byte gate-cap table 和 battle-stage
  `[5]/[6]=0xFF` 初始化窗口均有 ROM hash。Python 严格读取 0x1F8/0x64 raw work，
  按 side-1-first 的 ruler/ring 优先级只写 `[5]/[6]`，保持零 RNG、零 route-work，
  并已接入 `0x08023562`、BC54、BD8C 和 `0x0804CE30`。selector `4` 只标记
  `0x080506E4` continuation pending，不提前结算。
- `0x0805A528` 下 `降伏勧告 / 開城 / 和議` 三条谈判已闭合并接入 executable
  nested handler：21 段完整 ROM body、逐段 Thumb BL、全 ROM direct caller、
  `0x081E4B48/0x081E4B50` 表和 `0x080CBB34` 间接桥均有固定证据。使者自动/手动
  选择、10% gate 的 `rand(100)`、空候选 `0x08071500(0)` 与显式陈旧栈值、三套
  接受概率、支付、城市 selector `1/5/6`、资源转移、runtime-B action-end/bit8、
  `[5]/[6]=01 03 / 01 02 / 00 06` 和 `0x080572A0` 延迟战略插城边界均有 raw-diff
  fixture；取消、拒绝、无城市、资源不足和缺失输入都不选 fallback。
- `0x08058EE8 -> 0x08057008` 即时撤退分支已接入 executable handler：两段完整
  ROM body、逐段 BL、全部 direct caller 与 saved-LR epilogue 已固定；human 且
  nondelegated 的确认取消零写，接受时按 root-active 整 mode ring 或非 active 单
  selected 分流，依次执行 readiness/action-end 与
  `0x0805ECA4 -> 0x0805EA54 -> 0x08009924`。linked member 先于 root 插入当前战斗
  城市，runtime-A/B、城市、battle work/global、route-work、位置、朝向与 RNG 差分
  均有 fixture；不读取撤退城市或目标 fallback，也不提前结束 mode、round 或 battle。
- `0x08058EE8 -> 0x0805815C -> 0x08057AA8` 的 class `1/2/3/4/5` 退却入口已接入。
  class `0` 由 `0x0805C558` 分到 `0x08057008`；其余 class 进入同一 tail。bit `0x20`
  清零时可执行人工选城或无城 group exit；无城下层由
  `0x08057A20 -> 0x0805E788 -> 0x08009040` 的 live 结果选择 force-head/ordinary
  apply。bit `0x20` 非零时另接受自动、已委任或有显式人工返回的当前 mode，并在
  当前 mode 清空后以严格 `0x08057F54`
  处理同侧 mode `1/2/4/5` non-primary support ring：自动/委任与 human/nondelegated
  city selector 均已接入，返回后按 side 写 `[5]/[6]=01 02` 或 `00 02`。
  `0x08057D54/0x08057F54/0x08058064` 三段完整 body、逐 call-site BL、全部 direct
  caller、manual preselector 的 `0x0A/0x0D/0x0F` tag、`0x08057AA8` 返回 `0/1`
  循环和 side `0/1` 结果字节均有 ROM/Unicorn/raw-diff 证据；manual preselector
  取消与接受后 city selector 取消已用显式 UI 返回接入 outer handler，均为零
  gameplay 写入。manual 选中城市后的 `0x0805746C` 一至三项 linked scan 与
  `0x080572A0` 逆序 apply 已接入：每项先保存 `0x0805AB40` next，再按
  result-state `5`、item bit、result-state `6` 的优先级直接 mark，或按 active/flag
  公式评分。直接 mark 零 RNG 并清最终追击标志；inactive `flag=0` 仍消耗一次
  `rand(0)`，随后强制 mark `1` 并清标志；评分成功置标志，失败不清先前标志。
  三项 mixed fixture 得到 `ids=[root,m1,m2]`、`marks=[1,0,1]`、RNG 参数
  `[100,0]`，再按 source index `2,1,0` 依次执行 member mark-1
  `0x0805EA54`、member mark-0 `0x0805E788 -> 0x0805E6D0`、root mark-1
  `0x0805EA54`；runtime-A/B、active/linked/retired ring、城市链、occupancy、
  init-work、route、结果和 RNG 次序均有 raw diff。第四项、循环和缺镜像在任何
  gameplay 写入前严格拒绝。最终追击标志非零时，`0x08057130` 的粮草转移与 supply
  bit 清零、`0x080571C8 -> 0x0805AD1C` 的兵力损失均同步 city/current-work/runtime-B
  raw 镜像和对象投影。单 root 的 chance `0/100` 仍分别固定 mark `0/1`、
  `0x0805E788/0x0805EA54` 以及城市兵力/质量/兵装转换。tag `0x0F`
  中立空城也已连续闭合：selector `[24,25,26]/[0x0F,0x0A,0x0D]` 选中 owner/head
  `0xFF/0xFFFF` 的 city `24`，经 `0x08009924 -> 0x080AC004` 追加 force-city chain、
  写 owner/head，并由 `0x080C0F04` 把可见性网格 `+0x33C` 从 `0` 写成 `5`；
  随后按进入时缓存的 neutral、反向 index `2`、mark `1` 和结算前
  `0x0805BEA8 bit 0x20` 四项 gate 执行 `0x08057424 -> 0x0800947C(24,187)`；新城头
  `187` 是所属势力首将，因此只调用 `0x080A827C/0x08009040` 后零写返回。
  `0x0800947C` 的完整 body、16 个 BL、8 个 direct caller 以及非首将城头的摘链、
  重挂链首、`0x0400/0x0100` 与官职槽替换深分支均有 ROM/raw fixture。runtime-A/B、
  battle work、两次 init reset、route、朝向、结果字节和一次 pursuit RNG 均有精确
  差分。异 owner 非空目标 fixture 同时断言不调用 `0x0800997E`、owner 与双方
  force-city chain 不变。
  同 mode successor-root 循环另在严格范围内接入：首 root 必须 mark `1`；有城的后续 root
  必须同 owner/class、自 root、保持精确 runtime-A/B/linked 镜像，自动 selector 只能以
  唯一候选或首个 tag `0x0A` 稳定选中同 owner 城。后续 mark `1` 走完整
  `0x0805EA54`；最后一颗无 linked member、非势力首将的 root
  也可得到 `[0,0,0]` mark 表并走 terminal ordinary-root `0x0805E5AC/0x0805E618`。
  实际 apply 每轮重新读 `0x0803FE9C` head，首项 selector `r3=0`、后续为 `1`，每项
  沿连续 RNG seed 执行 action-end、pursuit 与 `0x080572A0` 写回，mode head 成为
  `0xFFFF` 后才调用严格 `0x08057F54` 并写结果。双 root fixture 得到 fresh-head
  `[successor,FFFF]`、后续 `r3=[1]`。mark-1 fixture 两次调用 `0x08071468(100)`；
  terminal mark-0 fixture 的参数为 `100/0`，首 root 结算后 successor action-end、
  ordinary exit，最后写 `00 02`。该 successor 置 supply bit 时按
  `0x0805E2E0` 转移来源 side 的全部 food，再完成同一 result tail；仍有后继的 mark `0`
  按已闭合 DBFC 分支处理。
  `0x0805A924` 的完整 ROM body 证明 active mode ring 按 battle class、而非 owner
  建链。最后一颗 different-owner successor 的零候选路径已以 `r3=1` 连续执行
  `0x08057CB8 -> 0x08057A20 -> 0x0805E618`：不 action-end、不 pursuit、不推进 RNG，
  mode-3 head 清空并插入 ordinary retired mode 0，结果写 `00 02`。该 successor 的
  supply bit 以自身 class/side 搬粮，不借用首 root owner。`0x08057944` 的 dynamic metric
  successor 也已闭合：完整 body、两个 `0x080A8724` call-site 和五个
  direct caller 已固定；候选按顺序扫描，tag `0x0A` 立即返回，否则读取 live city
  raw `+0x16`，最后一个并列最大值胜出。`0x080580EE..0x08058112` 精确字节证明成功后
  只清首轮 flag 并返回 fresh-head loop，没有 dynamic terminal gate。父链预检只验证
  结构，不缓存 target；连续 dynamic suffix 要求每颗 nonterminal root live mark `1`，且
  后续 root 继续进入 dynamic branch。三 root fixture 固定 city `22/24` 从预检
  `100/105` 到首 root 后 `107/105`、第一 dynamic 后 `114/105`、第二 dynamic 后
  `121/105`，实际目标两次从预检 city `24` 改为 live city `22`；fresh heads
  `[16,179,FFFF]`、后继 `r3=[1,1]`、三次 pursuit RNG 和结果 `00 02` 均固定。
  `0x08058BAC` class-0 current-root 入口复用相同 apply tail 并写 `01 02`。末 root supply
  由 state-copy 预演与真实提交以相同 RNG 次序执行。dynamic 后转 stable/tag-`0x0A`/
  无城的 mixed successor 已按 fresh root 独立 selector 接入：矩阵覆盖 same-owner tag、
  different-owner 单一中立候选、terminal ordinary/force-head no-city、nonterminal
  ordinary no-city 以及 supply 全量转移/`9999` 饱和；不缓存 target、metric row 或 selector family。
- class `1/2/4/5` focused raw matrix 的 no-city 子矩阵已逐类覆盖 actor 为/不为
  所属势力首将；selected-city、support、取消与 supply 子矩阵使用 ordinary actor。
  全矩阵固定 runtime-B `+0x1A` class、
  `0x0200F3EC` mode head、`0x0803FF80` side、首轮/后续 selector `r3=0/1`、
  `0x0805B044 -> 0x0805C194` action-end、`0x080572A0` 逆序 writeback、
  `0x08057F54` support 顺序和 result `[5:7]`。无城 ordinary root 清 readiness、坐标、
  兵力与 mode head，插入 side 对应 retired mode；force-head 另按
  `0x0805E42E/0x0805E530/0x0805E584/0x0805E590` 的 class→head→side 链写
  battle `+0x08` side completion。
  人工 preselector/city selector 取消逐类零写；supply bit `0x0040` 逐类按
  `0x0803FF80` side 进入 `0x0805E2E0`，来源 food 全清、对侧以 `9999` 封顶。
  no-city/cancel 均保持 runtime-A、city table、battle global、RNG 与
  route-work 不变。
- `0x08057AA8 -> 0x08057A20 -> 0x0805E788` 的无可选退却城市通用分支已严格接入：
  `r2=r3=0` 时由 `0x08009040` live 结果
  选择 force-head 或 ordinary lower apply。member-first/root-last 顺序、active/retired 两套
  mode 链头、`+0x15` 压力扣减、runtime-B 字段与 readiness、occupancy scene gate、
  battle-init entry reset/`+0x178` sentinel、battle `+0x08` side bit 以及 runtime-A/
  global/RNG/route 不变均有 ROM hash、BL/caller、Unicorn 与 focused raw diff；
  正兵力 `0x0805E480` 与零兵力 `0x0805E4E4 -> 0x0805E2E0` 两支均已覆盖。
- `0x0805C0DC(actor) -> 0x0805E2E0` resource-carry 已闭合。固定 body SHA-256 为
  `4cdc7fb01e3de269dde351f32f4386470ec89c7544d0b6a6dac5d7959d73e63e`，六个
  direct caller 为 `E4B0/E4F0/E60C/E698/EFC4/F07A`。bit 清零立即返回；置位时可先按
  `r2` 对 source/destination active root 的 `B15` 做 `-2/+1`；source 的 DBA4 即使
  零兵也减，destination 的 DBD0 在零兵时跳过。随后把 actor
  side 的全部 food 转给对侧并以 `9999` 封顶，不搬 gold、不清 bit、不耗 RNG、不写 route。
  linked replacement 分支不调用 E2E0，而由 `0x0805DD80 -> 0x0805C08C` 把 bit 转给
  replacement，food 当下不变；outgoing 最终 retired flags 覆盖清位。ordinary/force-head、
  零/正兵力、support、dynamic/different-owner successor、linked replacement 与两种可见
  消息指针均有 ROM/Unicorn/focused fixture。
- `0x0805E788` 的 17 个 direct call site 与参数矩阵已固定并严格接入：只出现
  `(r2,r3)=(0,0)/(1,0)/(1,1)`；所有 nonzero `r2` 为 `1`，只有决斗尾
  `0x0802B3A8` 传 `r3=1`。outer `B15 -3/+2`、E2E0 inner `-2/+1`、DBFC `-10`
  的准确时点，以及 `0x0805D36C/0x0805D5C8` 的 `30000` cap、百人桶 B15/B14
  加权、七兵科 exact/special pass 均有 ROM/Unicorn/raw fixture。普通非势力首将
  root 在 supply bit `0x0040` 清零/置位范围内严格接入。
  无 linked member 时 mode-next 可为 terminal `0xFFFF`，也可指向已验证的 ordinary
  successor；有 linked member 时另接受正兵力、无 mode-next 的严格 replacement：
  `0x0805E788 -> 0x0805E6D0` 先以 `0x0805A708` 区分 member/root，零兵进入
  `0x0805E5AC`、正兵进入 `0x0805E618`。两个 body 的唯一 caller、完整 BL 顺序和
  Unicorn 参数桥已固定；focused raw diff 覆盖 active head 清空、ordinary retired
  插入、runtime-B 坐标/兵力/readiness/flags、init reset/sentinel、occupancy、
  runtime-A/global/RNG/route 不变，并确认不写势力首将专属 battle `+0x08` 完成位。
  `0x0805DBFC` 的完整 `0x180`-byte body、20 个 BL 和五个 direct caller 已固定：
  outgoing direct bit `0x20` 为零时在 `0x0805BEA8` 后早退，`0x0805AA40` 仍使
  mode head 前移；bit `0x20` 非零且只剩一个 active root 时直接选择，多 active root
  的 automatic/delegated 分支按 `0x0805D8B4` 的完整 `u16` 评分选择；
  manual/nondelegated 分支按 `0x0805DC8E -> 0x080AF800` 以显式
  `0x080AF594` 索引映射候选表。flags `0x11` 生成 mask `0x00F5`，B 被屏蔽并重试，
  A 确认当前索引，所以该窗口没有 cancel/no-selection 返回。两条路径均从
  `0x0805DCEE` 复用同一 apply tail；selected bit
  置位、outgoing bit 清零，selected runtime-B `+0x08 bit 0x0400` 清零，并按
  `0x080BB5F4 -> 0x0805AA40 -> 0x0805A924 -> 0x080BB178 -> 0x080BB660/714`
  保存、重建、恢复 init active。手动首项/中间项、B 后 A、缺失/`0xFFFF`/越界输入，
  以及自动三 active-root、同分和 count `0` fixture 固定
  伤病扣减、候选顺序、摘链重插、严格大于 tie-break 与零 RNG/route/global/runtime-A
  写入。`0x0805746C` 首 root mark `0` 与后续
  `0x08057A20` 无城 ordinary root 均有父链 focused fixture，fresh head、action-end/
  零 action-end、RNG 与失败原子性已区分。`0x08058064` 多次 manual 提示也已接入：
  每次 DBFC 只取得一个显式 index，选择中间项后按重排 ring 重新读取 fresh head；
  `[1,1]` fixture 固定 `middle -> last -> first -> FFFF`，state-copy trial/commit 的提示与
  RNG 序列一致，缺失第二项或多余第三项均在真实首写前零变化失败。`0x0805DAC4`、`0x0805D770`、
  `0x0805DD80`、`0x080BFE8C` 的完整 body、BL、caller 与 Unicorn/raw diff 也已固定：唯一 member
  直接继任；automatic/delegated 双候选按忠诚差与 effective leadership/忠诚严格
  比较；replacement 接管 XY、兵力、`+0x14/+0x15/+0x16/+0x18`，保留自身
  `+0x17`，重建 linked root、active/retired head、inactive init entry 和 occupancy。
  无候选返回 `0xFFFF` 且无 fallback。manual/nondelegated 双候选也已固定
  `0x080BFAB8 -> 0x080BFF08` 的 `1x2` mask `0x30C1`：B/Left/Right 屏蔽重试、
  A 确认、Up/Down wrap、`0x080BD0F1` 恒返零且无 cancel/`0xFFFF`；显式 index
  `0/1` 映射原链两 member，手动第二项进入共同 `0x0805DD80` tail，非法输入零写失败。
  replacement 后已有 mode successor 的深支也已固定 `0x0805A924` 尾追加/首将或 bit20
  前插、active candidate 顺序、count-one inactive current head、automatic/manual
  selection、selected 为既有 successor/replacement 时的 bit/init 重建和最终 fresh head。
  `0x0200FDD8` 的五个 literal 引用、两个唯一 `1 -> 0` owner scope
  `0x0805E3FC/0x0805EF18`、`0x0805E050` 零值调用 DBFC/任意非零跳过和 DD80
  零全局写入已由 ROM xref、body hash 与最小 Unicorn 固定。Python 对 raw
  `0/1/0x1234` 严格重放：非零保持初次 A924 ring，不扫描/选择/转 bit20/重建
  DBFC init，外层仍完成 outgoing 退场；非法 raw/多余 selector 输入原子失败。
  ordinary E788→E6D0 自身不产生非零值，因此实现使用 caller-owned 显式 u16，
  不持久化或猜测来源。supply-carry 与 direct-caller nonzero `r2/r3` 下层均已闭合。
  普通 actor 位于 active ring 中段、direct bit20 清零的摘链也已验证：保留原 head、
  predecessor `+0x0C` 跳过 actor、actor 进入 retired ring。ordinary self-root 的
  direct bit `0x20` 已由 17 个 E788 caller、8 个 `0x0805BF08` writer、
  `0x080B7FAC -> 0x0805A924` 和 `0x0804822C/0x08049100 -> 0x08047FCC ->
  0x08047770` 部署链证明在稳定行动态必为 mode head；producer/deploy 间的 non-head
  形态不能进入 `0x0804CD3C`。严格实现对人工拼出的 non-head+bit20 在首写前拒绝，
  不设计 promotion 或 fallback。零 active
  candidate 的下游已判定为原生错误状态：count==0 时 automatic `0x0805D8B4`
  返回 `0xFFFF`，无守卫的 `0x0805DCEE` apply tail 经 `0x0805A68C`
  （`0x020159AC + officer*0x1C`）越界写（`0xFFFF` 经 EWRAM 镜像落到表基址减
  2），严格实现在真实首写前拒绝，不代选 current head/table[0] 或恢复 active 位。
- 通常、突撃、一斉、弩射、火矢、発石、誤撃与落石的 target/actor-zero 分支现在共用
  同一严格 E788 apply，按 caller 原生检查顺序和对侧 `0x0805BC24` class 传 `(1,0)`；
  击破会实际更新 active/retired ring、runtime-B、current-city/battle work、init、
  occupancy 与 map sweep，不再只写 shell flag。高层 `一騎` 结果桥也已闭合：
  `0x0802B302` 的唯一 wrapper 是 `0x08046C14`，`0x08046C5C` 是其他路径的 sibling；
  native 返回 `0xFFFF` 时零退场写，否则按返回的参战胜者确定败者，期间没有兵力读取或
  零兵判断。败者 runtime-A category 非 `7` 时调用
  `0x0805E788(loser,winner_class,1,1)`；category `7` 时进入
  `0x0805FB58 -> 0x0805F198` alternate 链，按 ordinary root、linked member/root 或
  force-head 清坐标、兵力、质量、occupancy/readiness 并写 category `7`，不插 ordinary
  retired ring，也不调用 `0x08041028`。严格 Python 桥要求显式原生
  `winner_return_08046c14`；底层 `0x08046AD8` 仍为 modeled 计算，缺少原生返回时不从
  Python 文本、武力或 modeled winner 猜测 apply。
- `0x08057F54` 同侧 non-primary support runner 已按原生 mode `0..5` 顺序严格
  接入：side 过滤、跳过 `0/3`、每项先保存 runtime-B `+0x0C` 再做
  `0x0805BD98` active gate，active 项调用 `0x08057AA8(...,r3=1)` 且忽略返回值。
  有城连续执行 action-end、`0x0805746C -> 0x080572A0`；无城连续执行
  `0x08057A20 -> 0x0805E788`。side `1` 的 mode `4/5` focused fixture 覆盖
  active/inactive、saved-next、same-owner city、ordinary terminal no-city、raw mirrors、
  零 RNG 和 supply-carry 资源写入。父级 `0x0805815C/0x08058064` 已严格接入：
  primary 完成后调用 runner，返回后才写 result；非空 support 时先在 state copy 上
  按 primary→support→result 全链预演。mode-4 ordinary terminal root fixture 固定
  两颗 root 的退出和 `00 02` 结果，support supply bit fixture 固定 food
  `555/100 -> 0/655`、真实退场/result、RNG 与 route 不变。human/nondelegated candidate 非空时每个实际提示独立消费
  `0x080BF7D8` u8，栈参数 `(8,0)`，且不调用 `0x080BF948` 或自动
  `0x08057944 -> 0x080A8724`；`0xFF` 返回 `0`、零 apply，
  runner 仍沿 apply 前保存的 next 继续。candidate 为空不调用 picker而走 `0x08057A20`。
  自动/委任分支的候选表不预填 metric：单候选和首个 tag `0x0A` 直接返回且不调用
  `0x080A8724`，只有比较分支才从 live city table 延迟读取，并对每个新 winner 二次回读。
  `100/100` 两候选 fixture 固定四次 BL 顺序和值以及最后并列项胜出。
  ordinary mark-0 多 active successor 另按原生提示顺序消费 `0x080AF594` index，并在
  `0x0805DCEE` 共用 apply tail 后继续旧 saved-next。初始带两名 linked member 的 support
  fixture 固定 marks `[0,1,0]`：`0x080572A0` 先按 member-2 mark-0、member-1 mark-1、
  root mark-0 逆序写回；两名 member 分别经 `0x0805E788 -> 0x0805AC1C` 和
  `0x0805EA54 -> 0x0805AC1C` 摘链，root apply 前 live `+0x0E=0xFFFF`，因此本 caller
  不调用 `0x0805DAC4/0x080BFF08`，随后 `0x080AF594` 的候选仅来自 root 原有
  `+0x0C` 同 mode successor ring。取消后继续、全取消零写、缺失城市/后继输入零写、
  父级 preflight/commit 提示与 RNG 等价均有 focused raw fixture。resource-carry 已闭合；
  同一 saved-next root 在预检为 dynamic、提交时转 single、首项 tag `0x0A` 或 no-city
  时按实时 head/owner/lane/city/tag 重分派，single/tag 零 metric、no-city 零 action-end/
  pursuit/RNG，trial/commit raw 写回一致且多余 index 原子拒绝。旧 broad projection 不算
  faithful 路径。
  `0x08009040` 已统一为 `0x08009000 -> 0x08006F48/0x080609B0` 势力首将比较，
  不再解释成 linked-root predicate；君主与首将不同的候选 fixture 只排除首将。
- 玩家普通退却 `0x08058EE8 -> 0x08058E28` 的二级分派已接入：class 非零转已声明的
  `0x0805815C` class `1/2/3/4/5` 路径，class `0` 再按 selected runtime-B
  `+0x1A bit 0x20` 转
  `0x08058D70/0x08058330`。`0x08058E28/0x08058330/0x08058D70` 的完整 body hash、
  BL、caller、literal 与 saved-LR 已由 ROM anchor 固定。`0x08058330` 的菜单取消、
  无候选和有候选到已声明 lower tail 已闭合；菜单结果 `0` 精确执行 readiness 清零、
  action-end 与 `0x0805ECA4` 战略结算。`0x08058D70` 的无候选和菜单取消为零写 return；
  selected `0x0805899C` 待机武将路径已经执行完整 `0x080583D0` 人工/自动选城、
  `0x080AF9BC` 独立返回/bitmap 和逐项 `0x080588EC` apply。selected
  `0x080585C0 -> 0x08058BAC` 全军 outer/shared/current-primary 桥也已严格接入：
  `0x080BF948` 的候选城市返回值只在
  `0x080585C0` 栈帧内转为成功布尔值，不写 battle work、不传给 shared tail；等待武将、
  俘虏和 current-root 各自读取独立 selector。`0x080411FC` 同步 captive chain、runtime-A
  lane/flags 和城市 `+0x08` head，actor `0xFFFF` 资源支路同步金粮 object/record/table；
  菜单取消、preselector `0xFF` 与后续 selector 取消均保留原分支。
  `0x08058064` 后进入人控 non-primary support selector 时由独立有序输入序列驱动；
  缺失或多余输入由父级 state-copy 预演在首写前拒绝。

- enemy-side COM move/contact 已在声明范围内闭合：`0x08026BA0` 的完整 body/BL
  顺序与失败返回、`0x08023B54` 共用 argmax、`0x080248E4/0x08024A5C/0x08024ACC`
  三个 picker、siege-aware `0x0802CB60` 和 `0x08025BC0 -> 0x08030F44` 已接入。
  候选严格沿 `0x020106A8`，严格大于更新、同分首项、零分不选；根 target 只取
  `0x0200EFBE` 或地址明确的 picker。focused 差分固定 runtime-B
  `+0x0A/+0x0B/+0x16/+0x1A`、runtime-A/global 不变和 route-work 保留。
- friend-side `0x08026EC4` 已在声明范围内闭合：六个 caller 全部显式传
  `0x0200EFBC`，它只提供友军压力探测和移动坐标；selected `0x0200FA3C` 执行
  move/contact、门攻、远程、突击、协攻、接敌移动或普通攻击。siege return-zero、
  pressure-contact 下层零值、no-target wait 和 action consume 返回均保持原分支；raw
  `0x08024ACC` 不包含 `0x08022B60 -> 0x08009040` 势力首将压力翻倍，且本路径
  不再连接 `寝返` command。
- escape `0x08025F30` 已在声明范围内闭合：完整 `0x19C` body、12 个 BL、九个
  direct callers 和 `0x0200FA3C/0x0200EFD0/0x080D9714` literal 已锁定；下层
  `0x080259EC` 的 `0x1D4` body、11 个 BL、唯一 caller 与四参数 byte bridge 也已固定。
  Python 不再读取 pressure target 或补 readiness，而是执行 `0x08023A4C` row-0
  randomization、首方向 row freeze、逐步成本/敌邻接 gate，再把最终坐标和返回交给
  `0x08030F44`。focused raw diff 固定 runtime-B `+0x0A/+0x0B/+0x16/+0x1A`、
  runtime-A/`0x02013500` 不变和 route-work 保留。
- current-cell relocation `0x080260CC` 已在声明范围内闭合：完整 `0x1C8` body、
  14 个 BL、唯一 caller 与九个 literal 已锁定；calm 随机 row 0、wind row 1..6、
  六候选全扫描/首项保留、入口 readiness 返回、二次投影和 `0x08030F44` apply 已可执行。
  无候选不合成 `0xFF`；只有入口 readiness 本来就是 `0xFF` 才继续 run-away。executor
  返回零时调用的 `0x08026944(0)` 已按 `0x080248E4 -> ATACK_ENEMY_NORMAL ->
  0x08028CF0` 实现。
- shared attack `0x08026944(flag)` 已在声明范围内闭合：完整 `0x140` body、14 个 BL、
  四个 direct caller 与 selected/battle-work/candidate-list/两个 label literal 已锁定。
  flag-1 严格按 `0x0803F000 -> 0x0805B670 -> 0x08029784` 一斉 gate、仅
  helper `<=1` 的 `0x0803FF80 -> 0x080408F4` rebuild、双 siege probe、
  `0x0804D658 -> 0x08025BC0` movement 和共同 `0x08028CF0` normal tail 执行。
  任何非零 movement return 都进入 normal；无目标/siege 零写，movement/normal/一斉
  的 route、damage、action-end 与 RNG 分别归下层 helper，wrapper 不 cleanup 或 fallback。
- remote attack `0x0802484C/0x08024898 -> 0x08026638/0x080266E8` 已在声明范围内
  闭合：两个 picker/scorer、两个 wrapper、`0x0804E00C/0x0804E200` 和五个 bitset
  helper 的完整 body/BL/direct caller/callback-only 关系已锁定。prepass 直接读取固定
  `0x081E3780`，按 y/x 顺序写 current-battle work `+0x1DA` 的 28 bytes；picker 只扫
  `0x020106A8`，弩兵以 `u16 troops` 且兵力不少于 500 评分，发石以
  `u16(troops+10)` 评分，共用严格首个最大值。弩兵先执行 `rand(100)<30` 的失败门，
  发石没有该门且先试 gate assault；海战发石、无正分和 availability reject 均返回零，
  不 fallback、不 action-end、不清 route-work。普通弩射/火矢/发石 apply 的伤害、
  runtime-B、readiness/bit-`0x80` 与 RNG 各由原生 handler 所有；失败会继续调用者的
  下一 root-ladder subaction。
- shared auto duel `0x08026A84 -> 0x08024984 -> 0x08023EC4 -> 0x0802AA98`
  已在声明范围内闭合：wrapper/picker/scorer/helper 四段完整 body hash、33 个 BL、
  direct caller 和 scratch/threshold/callback/label literal 已锁定。`0x0802AA98` exact 为
  `u16(wait_ratio² + martial_ratio*160)`；scorer 保持单将 `chance(0x46)`、兵力门后的
  `rand(10)` 和三段 score band，wrapper 只在非相邻路径调用 `chance(0x41)` 并按
  selected battle side 短路。玩家目标列表不再调用 auto scorer 或推断默认目标；
  `0x0802AFBC` challenge 接受结果必须显式输入。拒绝 challenge 仍消耗 wrapper action，
  但 runtime-A/B、battle global、init-work、位置、朝向、兵力和 route-work 不变。
- fire/enemy-trick group 已在声明范围内闭合：`0x08024EC8/0x08024454 ->
  0x0802709C(mode)` 与 `0x080251FC/0x08025028/0x08025340/0x080250C4/
  0x08025160/0x0802528C -> 0x08027960` 已直接接入。候选只扫预建
  `0x020106A8`，共享 `0x08023B54` 保持严格首个最大值和零分不选；`0x08053224`
  写 FD98/FDA8 propagated list，混乱要求 `0x0803F000/0x0803EF78` 同为零，伪报
  两个 head 条件独立，挑衅保留 prefilter 对 EFFC 的覆盖且 callback 零 RNG。落石 picker
  和每次 downhill builder 各自消费 `20 * rand(6)`，共享现有 availability scratch，
  不重复构表。`28` 段 ROM body hash、火计相等阈值/direct apply、六 picker 参数桥、
  根失败继续和无目标 runtime-A/B/global/route 零写均有 focused fixture。
- precontact movement group 已在声明范围内闭合：`0x080254C4/0x080255E8/0x08025738/
  0x0802583C/0x08025968` 的唯一 direct caller 均在 `0x08026BA0`；共享 selector
  `0x0802D2E4/0x0802D488/0x0802D6A0/0x0802D8A0/0x0802DAB4` 的 row-major 候选、
  terrain、battle-side、capability、height、projection、strict range、tie 与 RNG 已按 ROM
  接入。`0x0802DAB4` 对拒绝格清 `0`，接受格覆盖 `2*score + rand(3)`，再严格最大值取
  首项；Unicorn 最小差分确认 score `10`、roll `2` 写 route `22`。wrapper 自身不写
  runtime-A/B 或 battle global，成功统一委托 `0x08030F44`，失败不补攻击、待机或 cleanup。

开放的子系统行为：

- `0x0805815C` 父链已按每轮 fresh head 与实时 owner/lane/city/tag 重算同一
  saved-next root 的 selector family，并覆盖 dynamic→single/tag-`0x0A`/no-city；
  仍开放 `0x0804B7F4` 出阵 editor/materialize 和其余 primary 下层结果本体；C3FC 的
  executable C200/BD8C/BC54/32EF0/2C85C 桥、32EF0 的 11 个顶层 wrapper、落雷
  raw slot 7 与 2C85C 七个 handler 已接入，但 primary 下层未因此整体闭合。
- `0x080506E4` decisive-battle continuation、结果 presenter/side-switch 的完整上层
  结束语义；整个 `HCOM_SYORI` 尚未闭合。
- 五个 precontact movement wrapper 及各自 selector 已闭合，不重查；仍开放通用
  reachable-cell/route-work 的其余生产、消费与清理，以及尚未归入这五个 wrapper 的路线状态。
- retreat、final battle 和下层 failed-action behavior；root wait/action-end 已闭合。
- 准确 RNG 消耗和顺序。
- day/round termination 及其与 battle settlement 的交互。

已有 tactical scenario regression 是安全网，不是完整 GBA 对等证明。

### 玩家可见事件日志

当前已接入的城市转属/势力事件 record 包括 `force_flag_raised`、
`periodic_rebellion_immediate_independence`、`periodic_rebellion_battle_started`、
`periodic_rebellion_battle_result`、`recruit_single_resident_city_transfer` 和
`force_annexed_by_recommend`。这些局部 producer 不代表全局日志覆盖完成。

最终 clean log 至少必须记录 GBA 玩家可见的：

- 灾害和 annual special event。
- 同盟、停战、宣战和其他势力外交消息。
- force collapse、君主死亡、武将死亡和继承。
- 俘虏、释放、登用、投降和武将移动。
- 城市归属和太守变化。
- 战争发起、战场行动、撤退、结算和俘虏结果。
- timed-task completion 和月度/年度可见报告。

玩家日志不得出现内部评分、raw state dump、Python 字段名和诊断地址。

### 难度行为

已知实现：

- runtime difficulty 值包括通常 `0` 和上级 `2`。
- difficulty byte 已连接部分 annual economy 和 training path。

开放工作：

- 盘点 difficulty field 的每次 ROM 读取。
- 分类经济、训练、命令、战略 COM 和战场影响。
- 添加确定性的通常/上级 paired fixture。
- 为两种难度运行并发布同口径策略矩阵。

### 外部自动玩家

`player_fast_unify` 是项目编写的自动玩家，不是 GBA COM。

开放工作：

- 明确 omniscient，或限制为 player-visible 信息。
- 记录战争评分和全部 policy module。
- 覆盖前线补给、空城接收、轮换、训练、制造、治水和计划统一路线。
- 不得通过调整它来替代 GBA COM 重建。

### UI、presenter 与硬件状态

许多局部 helper 已解码，但完整对等还需要：

- 完整 input state machine 和 retry/cancel loop。
- text-object、tilemap、OAM、palette、DMA、VRAM 和 frame timing 副作用。
- 注册和修正 screen 的完整 interactive flow。
- startup/menu state、storage presentation 和全部 transition effect。
- visually observable state 的 emulator differential fixture。

## 当前策略比较证据

源码工作区当前 authoritative generated matrix 覆盖剧本 0、上级难度、史实模式、
18 个初始君主和两个策略，共 36 次运行。

| 策略 | 运行数 | 玩家君主统一 | Timeout | 平均月份 | 平均战斗数 |
|---|---:|---:|---:|---:|---:|
| `com_builtin` | 18 | 0 | 18 | 420.0 | 48.0 |
| `player_fast_unify` | 18 | 0 | 16 | 411.4 | 40.6 |

这是当前策略结果，不是复刻失败判据。`com_builtin` 可能原本就会停滞、失败或被消灭；
它的验收是同初态、同 RNG 下与 ROM 的决策、状态变化和 RNG 消耗一致，不是必须在给定
月份统一。生成矩阵不提交到干净协作仓库；相关行为变化后用 `strategy_comparison.py`
在本地重现。

## 验证 baseline

本轮实际 focused 结果：

- ROM-anchored strategic audit：`231/231`。active-war fixture 已提供 exact `0x1F8`
  bytes `0x0200F450` current-battle work；严格 `0x080969F0` 前置条件仍拒绝长度 `0`
  或短块，未用补零或 fallback 绕过。
- ROM-anchored battle gameplay audit：`116/116`；candidate/move-contact fixture
  固定 `0x08023B54/0x080248E4/0x08024A5C/0x08024ACC` 的预构造顺序、评分、严格
  argmax 与零分返回，`0x0802CB60` siege projection，`0x08025BC0` 的 42-byte atlas、
  terrain/readiness/friend-enemy/RNG 次序、`0x08030F44` apply 差分，以及根 target
  只取 `0x0200EFBE`。friend-side `0x08026EC4` fixture 固定 `0x1D8` body、24 个 BL、
  六个 direct caller 的 `0x0200EFBC` 实参、selected `0x0200FA3C` 行动语义、十一条
  消费/失败出口和 no-target wait 的 runtime-B `+0x16` raw diff；escape fixture 固定
  `0x080259EC/0x08025F30` 完整 body、BL/callers/literals、所有 step reject、row-0
  randomization、首方向 row freeze、局部预算、无路线/下层失败和 runtime-A/B/global/
  route-work 差分；relocation fixture 固定 `0x080260CC` 的 `0x1C8` body、14 个 BL、
  唯一 caller、九个 literal、calm/wind row、六 gate 全扫描、无候选返回入口 readiness、
  二次投影、`0x08030F44` 成败和 `0x08026944(0)` flag-0 normal attack，并覆盖
  runtime-A/B/global/route-work 与两条 run-away continuation；shared-attack fixture
  另固定 `0x08026944` 的完整 body、14 个 BL、四个 caller、十个 literal、八条纯控制
  分支及真实 no-target/siege/movement/normal/一斉 raw/RNG/action-end ownership；
  自动突击 fixture 固定
  `0x080267EC -> 0x08024934 -> 0x08023D2C -> 0x0802975C` 三段完整 body、
  BL/caller/literal、callback-only scorer、strict-first/zero-no-select、ratio clamp、
  head `3/2`、`12*trait` RNG、`EFB6/EFB7/F450` 有符号回合门、全部短路返回及
  runtime-A/B/global/route-work ownership；玩家手动突击缺显式目标时原样拒绝，不复用
  COM scorer 或默认目标；root/五 ladder fixture 继续固定六段完整 body、逐 BL/direct caller、
  battle-class/current-primary 分流、三 precheck 短路、严格异常传播和 `0x08027B3C`
  repair/no-repair readiness raw 差分；高层决斗 fixture 继续固定
  `0x0802AFBC/0x0802B360/0x08046C14/0x08007C64/0x0805FB58/0x0805EED8..0x0805F20E`
  的 body hash、BL/direct callers，以及 draw、ordinary E788、category-7 ordinary/member/
  force-head 的 raw 差分；current-battle-work provenance
  fixture 固定开机 EWRAM producer、`0x080969F0` 的目标城 `+0x07`、
  `0x0804AA38 -> 0x08047578` 的 `rand(5)/rand(6)/rand(3)` 顺序、六个 mode force-head
  cache、220 格 occupancy reset/部署重放、tail clear、`0x0804A894` 后期 caller 和
  normalize 不补零；blocked-city fixture 固定 `0x080AA514/0x080AA790/0x080414EC/`
  `0x080476C0/0x0804AA38` body hash、16 个 restore caller、BL/literal/saved-LR、
  三种 blocked bit 组合、`0x0806AF2C` 的 `0x80000032` DMA、精确 100-byte 差分、
  `rand(6),rand(3)`、mode-ring occupancy rebuild，以及 terrain/route/runtime/global/
  saved-table 零写；init-work fixture 继续固定图形 resource 分离、
  `0x080BAE44` 写入范围、strict raw ownership 和
  packet row-root 首空插入；其余既有用例继续通过。其中
  `audit_defection_promise_broken` 与
  `audit_auto_targeted_defection_promise_broken_08031ca8` 固定
  `0x08031D1A..0x08031D3E` 的三次 runtime-B 写入：`+0x01=0xFF`、
  `+0x08 &= ~0x0100`、`+0x08 &= ~0x0070`，manual/COM 共用尾部且目标
  runtime-A、`force_id/city_id` 和 `BattleUnit.force_id` 不变；
  `audit_battle_occupancy_deployed_units_only_0802f7b4` 固定战场占据网格 `0x0200F466` 只含
  当前战斗部署单位（= `battle.units`）：非部署预备武将即使残留陈旧 `battle_runtime_x/y`/
  `battle_runtime_b12` 属性或陈旧 runtime-B 记录也不上占据图，`0x0804D724` 本地敌军候选表
  因此只提供已物化单位，`0x0802F7B4` automatic 分支不会扫描到无 `BattleUnit` 的候选；
  `audit_battle_ai_retreat_waiting_officer_apply_080588ec` 固定 `0x080588EC` 待機武将移城的
  `0x0805CD38` 重置（`+0x12`→0、保留 `unit_soldiers`）、`0x0805BC70(0)` 的 `+0x1A=0x0100` 与
  追击 preflight `+0x12==投影==0`；
  `audit_battle_ai_appear_bushou_troop_gauge_0805ad1c` 固定 `0x080273A8` 的
  `0x08027724` 兵力写入及 `0x08027746..0x0802777E` 当前城市
  `sanzoku/toboku -> +0x14/+0x15` 写入，三字段中央表/object/投影相等；
  `audit_battle_materialize_root_troop_gauge_080b7fac_0805ad1c` 固定主部署
  `0x080B817C..0x080B81EC` 的 root-only `+0x12` 与非零兵 root `+0x14/+0x15`
  写入、攻守双方镜像、readiness 质量输入和未受伤守方追击 preflight；linked member
  与零兵 root 的质量字节保持 reset 零值；
  `audit_player_unit_no_city_exit_0805815c` 新增同一 saved-next root 的
  preflight dynamic→commit single/tag-`0x0A`/no-city matrix，固定
  `0x08058092..0x080580A8` 与 `0x080580BC..0x080580F2` ROM 窗口、每轮 fresh
  head/owner/lane/city/tag、single/tag 零 metric、no-city 零 action-end/pursuit/RNG、
  trial/commit family 与 raw 写回一致，以及多余 successor index 的真实首写前原子拒绝；
  `audit_officer_runtime_b_record_table_mirror_0805ad1c` 固定 officer runtime-B 的
  object record、中央表与战略 task 属性在战前的强一致（war_launch 只刷新
  `+0x03/+0x04/+0x05` 三列、保留 `+0x12` battle-transient 兵力列）；
  `audit_battle_ordinary_root_zero_active_native_oob_0805dbfc` 固定 `0x0805DBFC`
  count==0 的原生错误下游（`0x0805D8B4(0) -> 0xFFFF`、`0x0805DCEE` 无守卫、
  `0x0805A68C` 的 `0x020159AC + officer*0x1C` 越界写经 EWRAM 镜像落到表基址减 2）；
  `audit_battle_ai_appear_bushou_mode_ring_link_0805a924` 固定 `0x080273A8` 在
  `0x0802778A` 经 `0x0805A924` 接链（force head `0x08009040` 或 `+0x1A bit 0x20`
  `0x0805BEA8` 前插，否则沿 `0x0805A890(+0x0C)` 尾插）使多名普通援军尾插、
  `0x0803FE9C` 单 head 不变量成立；
  `audit_war_launch_defender_init_work_deploy_cap` 固定 COM `war_launch` init-work
  defender 行按 `GBA_BATTLE_SIDE_DEPLOY_UNIT_CAP=5` 生成、mode-ring 终止且不指向未
  物化驻将（回归守卫可捕获旧的 11-slot cap）；
  `audit_war_launch_city_record_table_mirror_sync`（本轮由原 `+0x16`-only 审计改名扩展）
  固定 normalize（`repair_state_links`）与 war_launch 两条路径把每座城市对象的整条 0x5C 记录
  镜像进中央表，断言 office slot `+0x0C`、gold `+0x12`、soldiers `+0x16` 三列发散均被 re-sync，
  使战后退却选城 `0x08057AA8 -> 0x080A8724` 的逐字节 object==table 检查通过；
  `audit_officer_runtime_b_record_table_mirror_0805ad1c` 固定 officer task field 镜像同步及
  表切片/object 缓存全宽强一致，使追击 `0x0805AD1C` preflight 校验通过；
  C00C/C200 focused fixture 覆盖
  body/BL、chooser/widget/command、load-success init-work raw diff 和 executable
  C3FC→C200→BD8C bridge；BC54 fixture 覆盖 17 个 BL、三类 target、五个 reject
  gate、shared tail、root rebind 和 BD8C executable call；32EF0 fixture 覆盖
  direct caller、三段 body、两张表、`8/7` BL、cancel、稀疏 visible mapping、
  command-1 rebuild、handler return 和 BC54 executable integration；2C85C fixture
  覆盖 388-byte body、9 个 BL、唯一 caller、两张表、bx-r3 thunk、outer/inner
  availability、count-zero/cancel、target sentinel、稀疏映射、七个 pointer、
  寄存器/return 和 BC54 executable integration；七个 handler fixture 另覆盖六个
  非常规 body、`24/13/17/1/7/15` BL、caller/native return、一斉三分支、四类
  damage/action-end、火矢 u16/天气/marker 和一騎拒绝/接受/init refresh；AE20 fixture 覆盖完整 body/BL、
  五个 caller、gate-cap/reset 证据、全部短路优先级、raw diff、alias 分叉和零 RNG/
  route-work；新增 F7B4 fixture 覆盖三类 target dispatch、confirm/cancel、native
  return 和 raw diff，BF6C fixture 覆盖 predicate/apply、两种 ordinary 公式、siege
  范围、开门 tails、RNG 与 raw diff；落雷 fixture 覆盖九段 body/BL/caller、
  availability、确认、caster、三段目标 RNG、陈旧 scratch、玩家/COM 共用 apply 和
  runtime-B/兵力/粮/action-end/route-work 差分；停战谈判 fixture 覆盖 21 段
  body、BL/caller、自动/手动/空候选使者、三套概率与 RNG 顺序、支付/城市选择、
  成功/拒绝/取消/无城市/资源不足，以及 runtime-A/B、battle/current-city work、
  city table、global、位置和 route-work 前后差分。
- 即时撤退 fixture 覆盖 `0x08057008/0x0805ECA4` 两段 body、BL/caller、saved-LR、
  玩家取消零写、整 mode-ring、单 selected、members-first/root-last 城市结算、
  action-end、零 RNG、route-work 不变、occupancy 清空、坐标重置为 `FF/FF`，以及
  缺失或多余输入硬失败。
- 玩家 class `1/2/3/4/5` 退却 fixture 覆盖 `0x08058EE8/0x0805C558/0x0805815C` 和
  `0x08057D54/0x08058064/0x08057F54/0x08057AA8/0x0805746C/0x080572A0` 的完整 body、全部
  BL/caller/saved-LR、
  prompt cache、preselector tag、selector `0/1`、逐类 mode/side/result、自动/委任
  当前 mode→自动或人工同侧
  non-primary support→result bytes、完整
  `0x08057A20 -> 0x0805E788 -> 0x08009040` 通用 apply，以及开放分支失败零写；
  最小 Unicorn 覆盖两个无城 call site，focused raw matrix 另覆盖 class `1/2/4/5` 的
  ordinary no-city、selected-city、support/result、人工两类取消和 supply 全量转移；
  manual 两种取消、选中同 owner 城后的 chance-0 mark 表与 `0x0805E788` 参数桥、
  chance-100 mark-1 到完整 `0x0805EA54` 的连续 apply、tag `0x0F` 中立空城经
  `0x08009924 -> 0x080AC004 -> 0x08057424 -> 0x0800947C` 的 owner/force-city/
  visibility-grid/finalize apply、`0x0800947C` 非首将城头深分支、异 owner非空城不
  转属、同 mode 双 root 的 fresh-head/selector `r3=0,1`/连续 RNG/连续城市结算、
  两颗连续 dynamic successor 的 live metric 重选、fresh heads `16,179,FFFF`、
  `0x08058BAC` class-0 共享桥、dynamic→single/tag-`0x0A`/no-city mixed matrix 和
  supply `9999` 饱和、
  第二 root terminal mark `0` apply、different-owner terminal no-city 的
  `0x08057CB8 -> 0x08057A20 -> 0x0805E618` 零 action-end/零 pursuit/零 RNG、
  different-owner/terminal mark-0 supply apply、empty ring、非空 mode-4 terminal support、
  manual support 的 `0x080BF7D8(8,0)` 取消后 saved-next 继续/全取消零写/选城 apply、
  mark-0 多后继 `0x080AF594` 选择、linked marks `[0,1,0]` 的 member-first 摘链、
  root apply 前 `+0x0E=0xFFFF` 且本 caller 不调用 `0x0805DAC4/0x080BFF08`、缺失输入
  父级原子拒绝、support supply-bit `555/100 -> 0/655` 和 side `0/1` 写回。
- 32EF0 的 11 个 primary 顶层 wrapper fixture 逐项覆盖完整 body hash、BL 顺序、
  direct caller、两组 nested menu table、`0x080CBB34` thunk、native return、稀疏
  visible mapping、retreat 三分支、停战三 subslot、情報 loop、委任 raw mirror 写回和
  消火 executable state diff；落雷 raw slot 7 与三条停战 handler 已执行；
  `0x08058E28/0x08058330/0x0805899C/0x08058D70/0x080585C0/0x08058BAC`
  声明范围已执行；缺失人工 selector 输入或出阵 editor 结果仍严格报错。
- unresolved-battle 四语言 save/load/resolve 通过；strict save/schema regression
  `4/4`，package reproducibility `4/4`；generic synthetic state 的缺失 init-work
  保持为空，fresh scenario 则由开机 producer 物化，encode/decode/re-encode 闭合。
- strategic COM focused smoke：`problem_count 0`；当前 Python source in-memory
  compile：`119/119`。
- annual root ROM/focused regression：`0x0806AA30` 六个 BL、month root 三个 BL、
  六剧本登场表、400 槽模板、死亡/继承四段 body 与八个关键 BL 全部通过；focused
  `7/7` 覆盖六剧本各 30 年共 180 个一月根。季度专项为 `8/8`，包括 settled ruler
  death 的城市 owned 链摘除。
- fixed-seed target-slot long-run：`gba_turn_regression.py --target-slots` 已完成六剧本
  `216` 个月，`4/4` manifest 通过；planner `4238`、决策 `2129`、RNG 请求
  `436510`，unexplained change、raw mismatch、stale slot、initial chain issue 和
  runtime chain issue 均为 `0`。manifest 为
  `d558de26f986129d4c6d96f072cd9f4093bb9a389bbac097deaf3ec74f9a6bbd`。
- all-scenario turn regression：`gba_turn_regression.py --forbid-rom` 已完成六剧本
  `72` 个月，`5/5` manifest 通过，RNG 调用 `166955`，manifest 为
  `44141b302b2cc336e11c9822e95829c20461c0bad18e7e03ebc5dcae0845f039`。路径已覆盖
  `0x080A8724` city record 全量镜像、`0x0805C15C` appear-bushou unit `+0x1A`/`+0x17`、
  `0x0803FE9C` 多 appearing 官 mode-ring、`0x0805AD1C` officer runtime-B 表镜像、
  `0x0805ACF8` appear-bushou 兵力投影、`0x080588EC` 待機武将退却、`0x0802F7B4` local-target
  占据网格（仅已部署单位）、`0x080A8724` city record<->table 全量镜像，以及主部署
  `0x080B81A6 -> 0x0805AD1C` root `+0x12` 兵力物化和
  `0x08031CA8 -> 0x08031D1A` 破约 runtime-B-only 尾部。旧 actor `force_id=-1`
  与 officer 57 chain cycle 都由旧实现误将破约目标脱离势力/城市造成；
  修正后两条长期回归均通过，不再列为开放边界。
- all-scenario full-game outcome regression：当前 `ok=False`、五个确定性条目 `0/5`，
  `completed=0/6`；六剧本 600 个月后的 owned/neutral 分别为 `7/36`、`6/37`、
  `11/32`、`0/43`、`11/32`、`23/20`，manifest 为
  `4efbb71fb2cc095bbe5de7147b01df2b454c115a85e9862043946a6158da2bb8`。第 4 个剧本的
  全城市中立结果尚无 ROM 长期对照，expected 基线保持不变。这一失败不来自“没有统一”；
  玩家方同样由内置 COM 控制时，
  原版可能同样停滞、失败或被消灭；必须以同初态、同 RNG 的原版模拟器长期对照区分原生
  能力边界和重建差分。不得为了制造统一结果恢复 guessed neutral claim、添加 fallback，
  或把 `com_builtin` 改造成 `player_fast_unify`。

这些 focused/长期结果不等于 `gba_strict_verify.py` 的全部入口已经建立完整通过
baseline；协作者仍必须在 `TASKS.md` 记录每轮实际结果。

干净协作目录当前验证：

- 无 ROM/save/state/movie 扩展名和生成诊断目录。
- CSV data audit 对 32 个 manifest entry 和全部六剧本通过。
- battle gameplay `116/116`、四语言 battle UI、interactive flow 和
  四语言 battle save/load audit 通过；全部 119 个 Python source 文件的 in-memory
  compile 通过；battle command-label regression 为 `34/34`，
  command-surface regression 为 `28/28`。
- strategic audit 已以 exact 0x1F8-byte current-battle work 跑完 `231/231`；active-war
  launch、shared post gate、failure matrix 和战略 raw 投影均通过。
- `battle_ui_audit.py` 的火计夹具已隔离全局 RNG 造成的战场天气顺序依赖：专用夹具把天气
  设为 `0x08054B10` 允许值，不改变火计 apply 自身 RNG。四语言 direct wrapper、分组菜单
  和完整交互链全部通过。
- `player_normal_retreat_08058e28_08058330` focused fixture 覆盖 ROM body/BL/caller/
  literal/epilogue、class/bit20 分派、menu `0xFFFF/0/other`、无候选、显式 lower、
  readiness/action-end/settlement 和完整 raw diff；取消、无候选与失败不动 runtime、
  battle/global、route-work 或 RNG，结算不改 facing/target/hit/damage/contact。
- `0x08058064` 的 ROM body/七个 BL/direct caller 与 fresh-head 回环已固定；父级 focused
  fixture 覆盖三候选 index `0/1`、第二次两候选 index `1`、选择后 ring 重排、每轮
  `0x0803FE9C` fresh-head、共同 `0x0805DCEE` apply、state-copy/commit 提示和 RNG 等同。
  缺失第二项、多余第三项、下层 `0xFFFF` 或越界 index 均在真实 gameplay 首写前失败，
  runtime-A/B、城市、battle/init/global、单位、route-work 和 RNG 零变化。
- `gba_battle_ai_regression.py` 的 scene-loop fixture 先显式执行 power-on raw
  producer，再以可辨识输入执行 `0x080BAE44`、packet-root 插入、
  `0x08047770 -> 0x0805BDD0` active-head apply、`0x080969F0 +0x07` 和 fresh
  `0x0804D1D4 -> 0x08023C08` atlas reload、`0x0804AA38 -> 0x08047578`。blocked restore
  另由 focused gameplay fixture 独立覆盖。无约束 TOP/TOP 场景的零攻击已经定位为
  `0x08025BC0` 原生“敌邻接数低者优先”：守方从 `(3,2)` 移到 `(4,2)` 后双方待机，
  不是缺失 wrapper。Q09 现显式物化 `0x0803E8EC` bitmap，同步写入 exact current-city
  work `+0x46..+0x61`，阻断守方五个空邻格而保留唯一敌占接触格；原生 selector 返回
  `0xFF` 后进入既有攻击尾。战斗结束还按 `0x0804E304 -> 0x080BAE44` 清 22 条
  init-work entry、sentinel 与 header，并验证 GameState/BattleState raw mirror 一致。
  实际 command cases `11/11`、scene actions `30`、attacks `1`、expected `6/6`，manifest
  `23f2984010de6c931b6a36be1858cfd973e868a282230835b655eb8c7e55ccc9`。玩家突击候选
  不含 COM 专用 `assault_score/assault_score_detail`；snapshot 同时固定其余十条 trace、
  战果、摘要、scene loop 和 RNG 状态。
- `0x08025BC0..0x08025F30` 的完整 body hash、22 个 BL、三个 direct caller、
  `0x08025D94..0x08025DA8` 敌邻接比较和 `0x08025E8A..0x08025E9C` 友邻接比较 halfword
  均进入 ROM audit；focused lower/higher matrix 与现有 route/runtime raw diff 全通过。
- battle raw mirror/captive selector focused `3/3` 通过：side-local gold/food setter 同步
  两份 `0x0200F3EC` 镜像，current-mode writer 同步两份 `0x0200F450[2]`；
  `0x0800A9E4(0x80)` 只从城市 `+0x08` captive 链构表，空链不扫描高层对象作 fallback。
- `gba_battle_resource_regression.py` 因本地提取素材
  `data/battle_terrain_resources/resource_02D.bin` 缺失而失败；不把该二进制素材提交
  到协作仓库。
- `war_flow_ui_audit.py` 当前在简中 `war_launch_result` 失败：
  `battle_resource_surface.terrain_summary.initial_weather_seed_pending` 仍为真；单独进程复现，
  本轮未添加默认天气或清 pending 的 fallback。该审计在进入其他语言前停止，不能宣称
  四语言战争入口全绿。
- 74 个根级脚本的 source py_compile 和 package import 均通过；package regression
  `scripts=74, expected=4/4, zip_size=3363662`，zip SHA-256 为
  `b66310e46469de2a23e80e737eb248e603d5c8d2cb765e3178d992d6a85eb887`，manifest 为
  `17c5818c7162309d9980f08c06192443ea8982fab654cb2d3e925414944caa99`。
- source-only entrypoint 当前完整矩阵为 `19/19`，manifest 为
  `e46255d319b7a24504bbfeae963fbfadfd8db34b28a8b564b9b25fde05ba9bb7`；
  synthetic package import 为 `74/74`。
  command playthrough `4/4`、RNG fixture `6/6`（manifest
  `afcddc8e189d9aa99a08c62c91c381818cceb904083ab706b6cc5084328ae299`）、WRAM corpus
  `6/6`、save payload corpus `8/8`。post-boundary audit 当前 `issues=2, warnings=0`，两项均是同一本地
  `resource_02D.bin` 缺失分别连带 quality corpus 与 battle resource regression；
  不重复登记为玩法边界，也不用默认 fixture 或 fallback 掩盖。
- `battle_init_smoke()` 当前在既有 `city_toboku and city_sanzoku` 必填边界失败；
  `battle_contact_smoke()` 当前在既有
  `0x0805C194 requires a materialized linked-root id` 边界失败。两处都不在自动突击
  结果桥差分内，不能把 focused/full battle gameplay 通过写成 strict smoke 全绿。
- ROM-anchored battle gameplay 需要协作者自备本地 ROM；`0x0801256C` 的完整
  dispatch audit 在本轮新增 owner-mismatch 断言之后还需要本地
  `range_122_src_08219238_u16le.tsv`，不宣称它们是 clean-clone pass。

这些红色 prerequisite 是协作任务，不是分发受版权保护 binary fixture 的理由。

## 当前阶段验收条件

只有以下全部成立，当前战略/战争/日志阶段才能闭合：

- 已审计 COM 路径之外的城市归属转换已按事件族分类，没有猜测的 neutral claim。
- target-slot planning 完整可执行；`0x0808937C` 只按 scenario random setup 验收。
- 战略 COM 在全部剧本中推进，不出现由缺失 planner 导致且无法解释的 target
  freeze。
- 战场 COM 决策有地址证据，且 fixed RNG fixture 下确定。
- 每个玩家可见事件都进入 clean log。
- 通常和上级难度行为已有文档与比较。
- 两个自动策略对全部剧本和初始君主重新运行。
- focused test、full strict verification 和 long-run matrix 通过各自验收检查。
- `PROJECT_STATUS.md`、`TASKS.md`、唯一技术事实源和相关文档只描述最终当前
  实现，不含过时结论。

即使该阶段闭合，整部 ROM 完成度仍需另行检查 UI、presenter、startup、save
hardware、registration 和全部剩余 runtime boundary。
