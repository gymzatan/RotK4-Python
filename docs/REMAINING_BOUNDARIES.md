# 《三国志 IV》游戏系统剩余边界总账

本文是《三国志 IV》精确复刻的唯一剩余边界总账。精确的是游戏规则，不是
GBA 画面。SFC、GBA、NDS、DOS 等版本是同一游戏；GBA 日版是当前取证平台。
tile、palette、VRAM、OAM、转场、头像点阵、动画帧和音频播放用命令行呈现
代替，不要求像素级或周期级精确。会改变状态的选择仍按规则精确实现。技术结论仍以
[`GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)
为唯一事实源；本文只负责把仍缺证据、实现、集成或验证的工作完整登记出来。

## 使用规则

- 任何实现、ROM 调查、fixture 修复或验证工作，开始前都必须属于下面一个未勾选项。
- 从当前工作树走到整部 ROM 完成的执行顺序见
  [`COMPLETION_PLAN.md`](COMPLETION_PLAN.md)；该文不增加验收项，勾选仍只发生在本文。
- 新发现若只是既有边界的下层 caller、callee、失败支或 raw 字段，直接登记为该项的子项，
  不另起计划外工作。下面十一个工作域连同“全 ROM 覆盖与未知边界消除”构成封闭上位集合；
  尚未分类的地址也先归入覆盖审计，不能游离在总账之外。
- 只有新证据证明当前分类错误时，才可以先修正本文、`TASKS.md` 和事实源，再开始实现；
  这属于总账分类修正，不是临时增加一个计划外工作包。
- 一个边界只有同时具备 ROM/运行时证据、Python 实现、focused test、相关广泛回归、
  事实源和状态文档更新，才可勾选。
- 缺少本地 ROM、提取素材或模拟器 capture 时保持未勾选并写明前置条件；不得添加
  默认值、空 fixture、跳过或 fallback。
- 地址 helper 的局部闭合不能自动勾选其上层 planner、状态机、presenter 或完整子系统。
- 每次连续处理一个有共同依赖的工作组；在工作组闭合时统一跑广泛回归、整理文档和提交，
  不为单个小 helper 重复打包。
- 某个审计以 `OK` 结束只证明它自己检查的内容，不能代替本文的勾选。
- 质量 manifest、严格验证、source-only、性能、打包和各 regression 入口从本文读取当前开放计数
  （`gba_post_boundary_audit.current_remaining_boundary_count`）；可复现源码包必须携带本文，不能复制一份独立的数字或空清单。

## 当前台账快照

当前共有 `0` 个开放验收项、`121` 个已闭合验收项。它们覆盖全部**已知**缺口；“全 ROM 覆盖与未知边界
消除”的六项是完整性门禁，已经归零：ROM 的每个函数、数据和基本块都有分类和证明。全部勾选只说明没有已知缺口；新证据证明某项有错时，先取消它的勾选。

| 工作域 | 开放项 |
|---|---:|
| 战略 COM 与势力生命周期 | 0 |
| 年度、月度事件与玩家战略命令 | 0 |
| 战争入口、战前与战后结算 | 0 |
| 玩家战场行动与 local-war 状态机 | 0 |
| 战场 COM | 0 |
| 玩家可见事件日志 | 0 |
| 通常与上级难度 | 0 |
| UI、presenter、输入与 GBA 硬件副作用 | 0 |
| Runtime 结构、存档、RNG 与素材验证 | 0 |
| 外部自动玩家与最终策略矩阵 | 0 |
| 当前验证基础设施红项 | 0 |
| 全 ROM 覆盖与未知边界消除 | 0 |

`gba_post_boundary_audit.py` 直接解析下面的复选项，校验章节、重复项以及上文的开放数、已闭合数和各章的开放数；任何增删都
必须同时替换本快照和 `TASKS.md` 的当前状态。

## 收敛工作组

上表没有开放项。取消某项的勾选以后，工作从那个工作域领取，不临时挑一个小 helper 作为独立交付。各域的依赖次序是：

- **规则各域**（战略 COM、年度与月度事件、玩家命令、战争、战场、存档与 RNG）在前：新证据证明其中某项有错时，
  先取消该项的勾选，按 ROM 改正并补上 ROM 记录，再继续后面的域。
- **覆盖与总账的双向检查**随每次改动更新：源码停点、ROM 函数、数据表、逐块定性和本文的数字由审计核对，
  新发现只能成为已有边界的下层证据。
- **难度、外部自动玩家与最终矩阵**在最后：只消费前面已闭合的行为，不得反向引入 fallback。

电脑势力的回合只有一条主链，除它以外没有别的电脑策略：`0x0801A3A2 -> 0x08019FA8` 依次执行外交与出兵 `0x08015E20`、
由此发生的战斗 `0x0807F1A4/0x0807F1EC` 和其后的 `0x0800FC0C`、目标规划 `0x0800FF0C`、`0x08012968`、`0x08012B74`、`0x08011BE8`，
再由 `0x0801A084` 逐城执行 `0x08018798`，跳过玩家自己指挥的城和 `0x080AA790`、`0x080AA7C8` 成立的城。
玩家的势力只执行 `0x08012B74`、`0x08011BE8` 和逐城的一步，用于委任的城。

## 统一验收字段

每个勾选项的完成记录必须能够回答：

- ROM 地址、完整函数体或表项范围是什么。
- direct caller/callee、参数、返回值和短路顺序是什么。
- runtime-A、runtime-B、city/force/global/battle work、route-work、RNG 分别怎样变化。
- 无候选、无路径、资源不足、取消和失败时执行哪条原生分支。
- 玩家、COM、委任和特殊势力是否共用 apply tail。
- focused fixture 与模拟器/Unicorn/内存前后差分证明了什么。
- 哪些广泛回归实际通过，哪些外部前置条件仍然存在。

## 源码开放面与总账归属

这张表把当前源码中所有字面 `pending=True` 和显式 `NotImplementedError` 的实际 owner
映射到下面的父验收项。`gba_post_boundary_audit.py` 会扫描非测试源码并核对这张表：未登记的 owner、源码里已经没有
marker 的 owner、不是本文某一项的父边界，或者下面的数目不对，都使审计失败。当前为 `1` 个 marker、`1`
个 owner：选将画面 `0x0801EC94` 的“推荐”是玩家回答之前的一个等待状态，不是缺少的实现。

| 总账父边界 | 当前源码 owner |
|---|---|
| 闭合通用 selector、列表、城市/势力/武将 picker 和 numeric input 状态机。 | `rom_free_csv_runtime/commands.py::_gba_officer_preselect_0801ec94` |

条件变量以 `True` 起步不一定代表可达玩法分支尚未实现：有些会在得到 exact raw 或
下层 trace 后转为 `False`。但在完整 caller/mode 可达性证明之前，它仍必须归属父边界；
不能以“正常 fixture 没触发”为由从总账移除。

## 战略 COM 与势力生命周期

### 自动外交与战争目标

- [x] 闭合 `0x08015E20 -> 0x0800CF40/0x0800D130 -> 0x0809DCCC ->
  0x0809CB98` **人类势力目标**的自动外交：证明真实调用是同步等待 `0x0809CA70 ->
  0x080C6478` 输入还是由上层状态驱动，接入公共 COM 的暂停/恢复、结果、失败和
  post-result tail。非人类目标（含羌、烏丸、山越）走普通 `0x0809C860`，其候选、排序、结果和关系/同盟尾已经闭合，不重查。门 `0x0800DCEC` 之后的战略段 `0x08015F74..0x080164CC` 已接；目标为人类时由玩家经 `0x0809CB98` 应答。
- [x] 闭合上述人类势力目标自动外交所复用的 `0x0809DCCC` shared negotiation gameplay/UI
  状态桥；缺真实 selector/presenter 状态时只能保持显式暂停，不得预选结果或把 apply
  标成已完成。
- [x] 对 `0x0800FF0C` target planner 做同初态、同 RNG 的模拟器逐月差分，逐项比较
  target mode、目标势力、目标城市、slot 写入/消费和 RNG 调用。
- [x] 闭合 target-slot 到 `0x0808F630 -> 0x0808E2AC/0x0808F480` 的完整战争/同盟
  选择与所有失败分支；不得发明 repointing heuristic。ROM 中 `0x0808F630` 是玩家专用的一月评定会议，COM 势力不进入。
- [x] 闭合评定会议决定开战后的门 `0x0808F528` 与出兵 `0x0808F1D8`，并使 ROM-anchored 的 `strategic_ai_audit.py` 走完全部项目。
  门的两处 `> 49`（`0x08062BE8` 与源城最大兵力）由 `audit_active_war_slot_launch_decision_0808f1d8` 核对 ROM 字节；选源城、编成和携行由
  `branch_cases_audit.py` 的 `pages`、`words`、`more` 中的评定用例与 ROM 对照，源城名单 `0x0808F100` 另由 `rule_sweep_audit.py` 直接对照。
- [x] 闭合已执行非战争 COM 主链仍暴露的条件 helper、callback 和 mode：
  `0x080109B0`、`0x08018798`、`0x080942D4`、`0x0800DB3C`、`0x080AC954`、
  `0x080C152C`、`0x08012968`、`0x08008B60`；逐项证明可达输入、返回和 mutation，
  或以完整 xref/caller 证据证明静态不可达。不得把这项误写成已闭合主调度链整体重开。

### 中立城、独立事件与势力生命周期

- [x] 闭合 `0x08051FC2` 旗扬事件的触发、pending payload、武将安置、城市转属和日志，
  不只复用已闭合的 owner apply。
- [x] 实现 `0x080666DA` 周期叛乱的完整触发、即时独立、资源/武将变化和失败分支。
- [x] 实现 `0x0806712E` 周期叛乱的战争、胜负、逃脱、城市/势力结果和 RNG。
- [x] 闭合 `0x0809AD7E` 单驻将登用导致城市转属的全部资格、apply 和失败分支。
- [x] 闭合 `0x080A0764` 劝告吞并的城市、势力、武将、关系和结果转换。
- [x] 闭合无活动在职武将势力的崩溃、中立化或继承语义。ROM 没有解散无武将势力的单独步骤：
  ROM 主循环中，唯一武将死亡的势力由 `0x080658D4` 结束，城成为空城；电脑、两名玩家之一、最后一名玩家、城中有在野武将、狱中有俘虏的情形由 `life_cases_audit.py` 逐例与 ROM 记录对照。
- [x] 闭合君主死亡、继承人选择、继承失败、放浪、再起、势力灭亡和统一/game-over
  的连续状态机。季度 `0x0806632C -> 0x08065C78/0x08066010/0x08065A9C` 已闭合
  城市四条武将链、放浪势力链、特殊势力尾链、死亡概率、太守替换和继承 apply。
  已按 ROM 实现：无城势力的月份、菜单、移动和举旗（`roving.py`，`0x08052618/0x0801A508/0x08051AB0/0x08051F80`）、全国统一
  `0x080AC4E4 -> 0x0807F020 -> 0x0807A4E4` 的句子、结语和回到标题、最后一个人类势力灭亡 `0x08074F3C`、战斗中换主将 `0x0805DAC4/0x0805DD80`。
  没有人类势力的世界也按 ROM 执行：每月第一个势力以 `rand(12)` 决定是否移动视点（`0x0801A346`）。
  继承（电脑、玩家选择、继承人在他城、埋伏者继位、皇帝）、放浪、举旗、独立、叛乱、势力表已满、最后一城陷落、最后一名玩家灭亡、电脑和玩家的统一，
  由 `life_cases_audit.py` 的命名用例整月与 ROM 记录对照。最后一个对手病死时国家不统一，要等他留下的空城被占领。
- [x] 闭合六剧本 600 个月 outcome 的 ROM parity：相同剧本初态、玩家方也由内置 COM 控制、相同 RNG 输入，与原版长期对照。
  电脑势力自己打不出统一就是原生 COM 的能力边界，按复刻一致性闭合，不得强迫 `com_builtin` 达到 `player_fast_unify` 的统一目标。
  办法：新局第一个月开始时把 25 个人类势力标记清零，此后不按键；每月比较年月、种子、规则抽数和内存。不等帧、尽快取样的循环（事实源 6.7）抽数取决于 CPU，
  单独计数，出来以后双方接用真机的种子。
  通常难度、史実模式：六剧本各 600 个月（或到统一为止，共 3157 个月、6061772 次抽数、468 次战争），ROM 主循环在 Unicorn 中的执行与 Python 全同；
  208 年的剧本在第 527 个月、221 年的在第 230 个月由电脑势力统一，其余四个剧本 600 个月没有统一。上級难度、仮想模式六剧本共 1750 个月也全同。
  通常・仮想与上級・史実的十二局也各走到 600 个月或统一为止，共 5615 个月、14644459 次抽数、1214 次战争、1353 场电脑结算的战斗，全同；上級・史実的 194、208、221、235 年四局分别在第 363、76、84、292 个月后统一。
  真机（BizHawk）从开机录下每个月：通常・史実六剧本各 600 个月或到统一，上級・仮想六局各 120 个月或到统一，运行包的 `long_game_audit.py` 从标题开局逐月对照，全同。
  不得恢复 guessed neutral claim 或添加兼容 fallback。

## 年度、月度事件与玩家战略命令

### 年度和定时系统

- [x] 接入季度 gate `0x08062F3C -> 0x08062F52 -> 0x08069A9C`，闭合整条季度根：`0x0806632C` 病死段、独立、谋反和十四个后续
  event helper 按 ROM 实现，保持 RNG、raw/object 写回、玩家选择、可见文本与失败支；不执行旧 SFC 月度事件 pass。
- [x] 闭合一月年度根 `0x08062F5E -> 0x0806AA30`：严格按
  `0x08069AF4/0x08069E2C/0x08069E94/0x0806A790/0x0806A920/0x0806A9D4`
  执行薪俸、人口、仕官计数、登场、忠诚和民忠；六剧本登场表、400 槽 runtime 模板、
  失败支、RNG、raw/object/global 写回和可见消息均有 ROM audit 与长期回归。
- [x] 闭合每月固定尾 `0x08062F62 -> 0x0807EFDC` 的年月不匹配支；命中年月时的四组特殊事件由 `month_events.py`
  按 ROM 执行：日期、profile 表、玩家选择、RNG、runtime/global 写回、失败支和可见句子。不得把该 root 误写为通用税收或粮收结算。
- [x] 闭合一月根以外的年度经济、税收、粮收、灾害和其他特殊事件的触发顺序、RNG、
  mutation 与可见结果，含定日历史事件命中支；不得把已闭合的一月年度根、季度根或死亡预处理重复登记。
  整月顺序、季度根、一月根、定日事件和画面 `0x080215EC` 的抽数都已与 ROM 逐抽对照；新局的第一个月与真机相同（剧本 1 是 189 年 12 月）。
  君主死亡画面后的 `0x08065A40` 和占城后的 `0x0808B980` 在声音播放期间循环，抽数随 CPU 时间变化，不是规则，Python 不抽。
  定日历史事件 `0x0807B250..0x0807E694` 的规则分支、文字与选择已逐例对照。月历区间中对照局没有执行到的基本块均有结论（规则、显示或不可达，逐块见 `docs/ROM_BRANCH_COVERAGE.csv`）；规则块的用例保存在 `branch_cases_audit.py` 的 `months`，
  其中每组定日事件（徐庶之母、三顾茅庐、貂蝉、洛阳的皇帝、反董卓联合）另有逐条改掉一个条件的用例，是否上演、句子和内存都与 ROM 相同。
- [x] 闭合武将年龄、死亡、出奔、反叛、忠诚和身份变化的年度/月度状态机。
  一月登场 `0x0806A790` 与登録武将的登场 `0x0806A1E8/0x0806A47C` 按 ROM 执行到底，后者单独对照 4320 次调用，并随走过一月的新游戏逐抽对照。
  病死、欠俸出奔、太守独立、武将叛乱（胜、负、无空势力号）和被挖走，已有命名用例与 ROM 记录对照（`life_cases_audit.py`）。`0x08064F0C` 的继承下野分支在六个剧本的武将之间不会成立。
  俘虏和在野武将病死、所带宝物的去向、太守死后换人、俘虏忘记旧主、埋伏者回归、约定到期和伤病恢复，已有命名用例与 ROM 记录对照。
  君主不会在单挑中阵亡：写势力标志 `0x80` 的 `0x0805EF18` 要求败者既是君主又是身份 7，而 `0x08044118` 对君主直接返回 0。君主被俘后处斩、由电脑或玩家立继承人、无人可继、
  继承人自己正被围攻、武力低的君主死在途中（有继承人和无人可继），已有整月用例（`life_cases_audit.py`）。
  武将的新值 `0x0806A144`、带战斗的叛离 `0x08066D8C`、义勇兵 `0x080694B4` 和 `0x08065A9C` 的死亡、继承分支已从指定状态与 ROM 逐例对照。
- [x] 闭合开发、治水、商业、技术、训练、制造、密侦等 timed-task 的启动、逐月推进、
  中断、完成和 presenter 结果。月末推进、完成、资金用尽和报告句（`0x0801DF00/0x0801D874/0x0801D1FC/0x0801D37C/0x0801C8F0`）
  已随整月与 ROM 对照。
  正常完成、资金用尽、执行者死亡、出奔、被挖走、君主死亡、城陷落、独立和叛乱已逐类整月对照，`life_cases_audit.py` 保留代表用例。编入部队的武将由 `0x08097734 -> 0x080097AC` 清任务。
  带弩、训练、搜索、开发任务的武将被俘，已有命名用例与 ROM 记录对照。同城第二名制造者完成时种类为 `7`，连弩减 1。
  途中登用是 `0x08050BE4`，只由流浪途中事件 `0x08050F84` 调用，收留和拒绝都有整月用例。玩家守住城的当月各类任务到期、两名玩家争城时投资到期、攻方出征武将带着任务，也已逐类整月对照。
  密侦月结算 `0x0801D1FC` 的「目标城无主」分支在游戏中到不了：任务期间状态 `0x8000` 不会清除（`0x08006EFC`），`0x08006E38` 因此返回 `0xFF`。
- [x] 闭合商人/市场首月 seed、出现/消失和全部月度可见报告。
  商人出现、停留、每月价格和存量、买空和卖空，以及城市易主、独立、成为空城时的市场，由 `life_cases_audit.py` 的命名用例与 ROM 记录对照。
  商人来到一城之后不再离开：没有任何调用清除城 `+0x56` 的 `0xF000`。

### 玩家战略命令的 gameplay 边界

- [x] 人事：搜索、登用、褒美、施舍的全部候选、公式、取消、失败、apply 和行动日语义。从 ROM 菜单进入的人事命令已由随机玩家逐问对照：
  名单、句子、RNG 和全部内存。
  玩家命令中随机对照没有到过的基本块已逐块定性并经第二人复核（规则、显示或不可达，逐块见 `docs/ROM_BRANCH_COVERAGE.csv`）；规则块的用例保存在 `branch_cases_audit.py` 的 `orders`。
  地图光标停在名单外的城上按 A 时，ROM 在 `0x0801BE88` 显示一句拒绝后重选；命令行只列出可选的城，没有这种输入。
- [x] 商人：米卖、米买、弩、强弩、军马的 availability、数值输入、价格、库存和 apply。
  从 ROM 菜单进入时由随机玩家逐问对照，价格、存量和额度的分支见 `branch_cases_audit.py`；商人的出现与每月价格见 `life_cases_audit.py`。
- [x] 计略：埋伏、作敌、驱虎、流言、烧讨、谍报的目标、成功率、RNG、结果和失败支。从 ROM 菜单进入的 50–55 六条命令由 `schemes.scheme_command_080a59c0` 执行，
  已由随机玩家逐问对照：名单、句子、RNG 和全部内存；各级取消、拒绝、仮想模式的特征表和 `0x080A29C8..0x080A5A38` 的可达分支都已走到，数目见 `TASKS.md`。
  流言 `0x080A3E64` 的 kind 1 用在有主而没有武将的城时，`0x08009040(0xFFFF)` 返回 1，下标是 `rand(0xFFFF) + 1`（`1..0x8000`），武将号取自名单缓冲
  （电脑与进言为 `0x0201C7F0`，玩家的命令为 `0x0201CB12`）之后的半字。`0x02023B80` 起 ROM 不命名也不写入，照 ROM 计算：武将 1，或流言自己划掉的 `0xFFFF`；
  占 32768 个下标中的 17977 个（玩家 18378 个），由 `branch_cases_audit.py` 的 `more` 345–350 守住。更低处有 84 个下标是规则自己的字，也照 ROM 计算，由 `strategic_ai_audit.POKED_ROWS` 守住；其余是两份名单的残留和窗口、文字、地图、战场画面的内存，
  内容随玩家看过的画面而变；命令行没有这些画面，Python 不代以任何值，在 `0x080A40FC` 停住，用一句话说明后回到标题。这是没有窗口的程序的限度，不是缺失的规则。
  这种城只在双方同一次行动里都失去最后主力或君主时出现，随机对局和真机录制中从未自行出现；最多留到当月结算（`0x0806320C`）去掉城主。
- [x] 外交：同盟、共同、进物、劝告、破弃、俘虏、请求对非人类/人类目标的结果、支付、
  关系、期限和失败支。从 ROM 菜单进入的七类命令、电脑提案以及人类君主的应答 `0x0809CB98`（含流浪军索要，命令 7）已与 ROM 对照；对人类君主的 2597 次提案逐问相同。
  电脑从不向玩家劝告降伏：`0x0809E87C` 只由玩家命令表 `0x081F84B4` 经 `0x0809E9DC` 调用。进言同盟 `0x08093900` 也先清 `0x0200EA94`；要請只在城市名单非空时才在 `0x0809F6FC` 写入异族编号。
  要請名单只排除 owner `0xFF`、`0x080AA790` 非 0 和当前势力的城；成功时扣当前城条件金、把约定写给部族并减关系 3，部族不得金；失败时关系加 5。
- [x] 君主：处分、任命、放浪、委任、本国、属领的资格、选择、提交和生命周期影响。从 ROM 菜单进入时已由随机玩家逐问对照，分支用例见 `branch_cases_audit.py`。
- [x] 情报：城市/势力/武将 viewer、筛选、排序、L/R 切换和信息可见性。从 ROM 菜单进入的各页、名单和停战中城市的情报页 `0x080C181C` 已接到命令行，返回值、RNG 和提问已对照；
  页内文字已与 ROM 逐格对照（武将 960、君主 616、城 1720、城情报页 952、武将资料 7680、停战中城市的窗口 1374 组）；数字、姓名、顺序和可见性的固定样本在 `panel_text_audit.py`。
  武将名单可以按其他列重新排序（`0x080AEC0C`）：48 个调用点的列、重置和缓冲与 ROM 相同，三个半字 `0x0201C7E4..E8` 跨名单保留；君主名单和城市名单在 ROM 中不能排序。
  命令行没有翻页：单选停在所选行的页，带标记的名单停在最后标记的武将的页；玩家若先翻到别页才取消或決定，`0x0201C7E4` 可能不同，只影响下一张名单先显示哪一页。
- [x] 助言/访问：月度 gate、消息选择、item/aid family、apply 和重复访问语义。助言 `0x080A80E4` 的打分表、门槛和报文，访问 `0x080A605C` 的五组处理、
  等待和对白，以及电脑来访事件已接入；从 ROM 菜单进入时由随机玩家逐问对照。
- [x] 军事非战争：移动、输送、征兵、训练、制造、密侦的候选、资源、任务和失败支。从 ROM 菜单进入时已由随机玩家逐问对照，分支用例见 `branch_cases_audit.py`。
- [x] 对上述命令逐 family 清除调用者必须注入 native result 才能完成 gameplay 的集成缺口；
  UI/硬件副作用在后面的呈现工作组单独验收。
  新游戏和读出的存档都由 ROM 命令循环 `0x08019B4C` 接手，出征、评定会议 `0x0808F1D8`、流浪军命令、访问和機能 `0x080760F8` 都已走通；没有第二条回合路径。
  没有命令要由调用者给出本该由规则算出的结果才能走完，也没有描述调用过程的记录；名字里带 pending 的字段都是等待玩家回答时的状态，每一个都有读取方。
  命令读取而规则不写的字段只有玩家的回答，由 `game_loop` 按提问的地址写入。`docs/ROM_SCENARIO_REACH.csv` 里玩家命令的 138 行（人事、内政、商人、計略、外交、軍事、君主、情報、助言、地図、機能）
  都由只有玩家回答的整局走到，提问、抽数、句子和内存与 ROM 相同（`recorded_games_audit.py`、`real_machine_audit.py`）。

## 战争入口、战前与战后结算

- [x] 闭合玩家模式的 `0x080B8E10` 战前编成 editor 输入、取消/重试、队列、资源和
  packet apply；mode 3 COM auto-row、raw-key/input cache 和 `0x48` packet 已闭合，不重查。
  编成由 `army_editor` 按 ROM 执行：武将格、兵数格、列规则 `0x080B7068`、兵数上限 `0x080B7288`、兵种、携行金粮、攻城兵器、总大将
  和最后确认 `0x080B8DD8`；出征全链由 `war_command.war_command_08093c08` 执行：目标名单 `0x08096624`、进言 `0x080934EC` 的各门、
  编成、確認 `0x0801EFE4`、发动 `0x080930C0 -> 0x08093388`、出迎或笼城的通知。取消、重试、援军与评定会议的编成走同一编辑器。
  已与 ROM 对照：编成单独运行、整条出征命令和随机玩家的整局游戏（提问、句子、RNG、全部内存）；数目见 `TASKS.md`。
  ROM 自身不返回的局面，Python 停在同一提问处，不另造出口：守城方既没有太守也没有君主时，`0x080B7068` 永远拒绝编成；
  协同军由君主率领而到场后取走主军的主将位时，攻城前的再编成 `0x08049CB4` 从 `0x080B9056` 得到 `0xFFFF`，编辑器反复打开；
  出征目标的守城方没有任何武将时停在兵数页 `0x080B8C98`。
  发言画像、窗口滚动和调色板 `0x080701B0` 等显示体不执行，只输出文字。真机上由按键做的编成见 `real_machine_audit.py`。
- [x] 查明并实现初始天气 seed 的原生生产者。初始天气由开场 `0x0804AA38` 写入 current-city work 的 `+0x0D`；
  六剧本首月 210 次进攻的开场逐字节与 ROM 相同，`war_launch_matrix_audit.py` 固定全部 210 次。
- [x] 为 battle init 提供原生的城的士気与訓練，并证明 `0x020220E8`、
  current-city work、current-battle work 和 runtime-B 初始镜像一致。战斗只由发动 `0x08093388` 与开场 `0x0804AA38` 建立：
  城的士気 `+0x1F` 与訓練 `+0x20` 由城记录写入 `0x020220E8` 的 `+0x3E/+0x3F`，整段内存已对照。
- [x] 闭合 `0x080BB178` init-work root 插入表的容量、linked grouping 与原生失败分支；
  表内 22 个 real entry 只为 row root 做首空插入，战后由
  `0x0804E304 -> 0x080BAE44(0x020221FC)` 按原生字段清理，因此连续战争不会耗尽；
  不截断部署、不合成缺失 block，也不把整块默认清零。
- [x] 闭合战争失败、撤回、延迟状态失效和 active-war resume 的原始清理分支。
  地图战斗总是经 `battle_scene.battle_0807f1a4` 执行，阶段字 `0x020106A4` 为 `0x5000`（玩家回合）、`0x6000`（电脑回合）或 `0x7000`（月末续战）。
  人类守方的迎击与编成 `0x08098880`、援军选城 `0x08098568/0x08097D20`、委任城的求援 `0x080981C4` 与报告 `0x08097F04`、答应求援或协战后的编成、
  30 回合未决后的 `0x0807F0E4/0x0807F038` 续战和战斗中到达的第二支军都已实现，并与 ROM 整场对照；数目见 `TASKS.md`。
  电脑攻击“没有人”（编号 `0xFFFF`）的普通攻击、一斉 `0x08029BD4`、俘获与走向图外格子按 ROM 重建并整场对照；它的兵数（武将 399 的 runtime-A `+2`）没有任何函数写入，总是 0，
  不为 0 的算式 `0x080284DC` 由写入该半字的内存核对。
  总大将离开时，他的环里若只剩在地图外等待的部队，`0x0805DCBA` 打开一张没有武将的名单：六个空行，不能取消，A 键交出 `0x020106A8` 中该行原有的半字。玩家能走到这里：
  跨月的野战里道路上五个出场格都不能用，援军在 `0x08049100` 等待，图上最后一位总大将在同一回合被擒或战死。Python 同样显示六个空行，并按所选半字改写同一块内存；`battle_rom_cases_audit.py` 从开战起用 ROM 对照
  撤退被擒、单挑被擒和单挑战死，以及援军已上场（不提问）和没有援军（环已空）两个相邻状态；`branch_cases_audit.py` 的 `the last commander has no heir` 对照名单的按键。
  所选半字是已被俘的本方武将时，环与俘虏名单相接，战后他可以在本城的武将链里而城号是敌城；本城以后被攻陷时 ROM 在 `0x0808B7C4` 不再返回，Python 以该地址停止。
  槽 398 有人（第 98 名登録武将）或势力 12 有目标时，ROM 从别处的内存取记录 `0xFFFF` 的格子、下一支部队和成员，也往那里写；Python 在同一块内存里算出同样的地址。
  只有落在 `structures.SHOWN`（只由画面代码写、命令行不画的内存）的读取以该地址停止，它们的内容由画面决定，不是规则。
  落雷 `0x080562D4` 选中敌方而对方在地图上没有部队时，读 `0x020106A8` 第一个半字里上一张名单留下的编号，与 ROM 相同；由 `battle_rom_cases_audit.py` 的 `thunder_strikes_who_waits`、`thunder_strikes_a_comrade`、`thunder_strikes_nobody` 守住。
  宣战与战后没有随机到达的分支保存在 `branch_cases_audit.py` 的 `warcase`。ROM 自身不返回的战斗只能对照到停住处：攻击编号 `0xFFFF` 的部队而成员链回到走过的记录时停在 `0x0805B5A8`；
  逃跑名单 `0x0805746C` 排到第九人时停在 `0x0805793C`（记录 0 在前三人里时，这三人的到达句子没有显示），有第十一人时停在 `0x08057842`；
  `0x08040C14` 列出链已断的俘虏时写到 IWRAM 之外；決戦中抓到俘虏后 `0x080726BC(1)` 可在 `0x08072340` 无休止地抽数。
- [x] 闭合战后俘虏、登用、释放、逃脱、死亡、迁移和 linked group 的全部上层命运分支。
  战后处理 `0x0808DB50` 随整场战斗与 ROM 对照；没有随机到达的命运分支保存在 `branch_cases_audit.py` 的 `warcase`，带任务和带宝物的俘虏见 `life_cases_audit.py`。
  忠诚的亲族、埋伏者、皇帝和部族武将作俘虏，获释的君主继承在野势力的存货，势力灭亡时它在另一场围城中的协战军由 `0x0808C4FC` 解散，都有整月用例；协战军手中有俘虏的情形以直接调用对照。
- [x] 闭合战斗结果到城市 owner、force city chain、武将链、资源和外交状态的完整回灌。
  结算只有 `battle_scene.battle_0807f1a4`、`battle_ending` 与战后处理 `0x0808DB50` 一份实现；城市 owner、城链、武将链、资源和关系在每场战斗后随全部内存对照，
  仓库内由 `battle_rom_cases_audit.py`、`life_cases_audit.py`、`long_game_audit.py` 和 `recorded_games_audit.py` 检查。

## 玩家战场行动与 local-war 状态机

- [x] 闭合 `0x0804B7F4` 出阵 editor/materialize：候选、格位、mode ring、runtime-B、
  init-work、occupancy、取消和失败。战斗中的出阵只有 `battle_opening.sortie_0804bac4` 一份实现，随整场战斗与 ROM 对照；固定用例在 `battle_rom_cases_audit.py`。
- [x] 对 `0x08032EF0` 的 11 个 primary family（计略、退却、停战、消火、寝返、修复、
  罵声、情报、委任、陷阱、出阵）逐项闭合 top wrapper 以下的结果本体、返回值和 apply；
  已闭合的 dispatcher/顶层 wrapper 不重复调查。十一类命令都由 `battle_player.own_menu_08032ef0` 执行，并随整场战斗与 ROM 对照，没有第二份入口。
  随机战斗没有到过的分支已逐块与 ROM 对照，用例保存在 `branch_cases_audit.py` 的 `warfield` 和 `battle_rom_cases_audit.py`。
- [x] 对普通攻击、移动、待机和接触后的 attack prompt 做玩家/委任/COM 共用 apply-tail
  对照，固定 readiness、action-end、位置、朝向、目标、命中、伤害、接触和 route 清理。整场对照逐抽相同，战斗结束时全部内存相同；
  攻守双方按 mode 认边（`0x0805BD18 -> 0x0805BC24 -> 0x0803FF80`），没有按势力编号认边的入口。
  部队的一方由它的 mode 经 `0x0803FF80` 决定（`battle_records.side_0805bd18`），mode 位全为 0 的记录与 ROM 一样属于第 1 边；没有另存的一方。
  战斗部分每个 ROM 函数只有一份函数体，读写部队与地图的函数集中在 `battle_records.py`，参数是 state 与 ROM 的寄存器。
  玩家的菜单、委任和电脑的部队调用同一组函数：普通攻击 `0x08028CF0`、接触后的攻击 `0x0802F7B4`、走一步 `battle_move.step_to`、走完 `end_walk`、耗尽行动力 `0x0805C194`、占据格 `0x0803E078`、攻击的收尾 `_acted`。
  `recorded_games_audit.py --all` 的战斗里，玩家、委任、电脑的部队都经它们普通攻击、接触后攻击和行走；
  每次抽数、每个句子和战斗后存档所含的十六段内存都与 ROM 相同。单个行动后的全部战场内存由 `battle_rom_cases_audit.py` 和 `branch_cases_audit.py` 的 `warfield` 对照。
- [x] 闭合移动中途接触 UI 时点、取消/确认、可继续移动与 action 消耗的模拟器差分。
  两步之间不读按键，走路不能中途取消；接触后的攻击提问在 `0x08030D9A`（途中）和 `0x08030EA0`（终点），途中接触后无论回答是、否还是按 B 都结束移动并耗尽行动力。
  终点提问只在走完后仍有行动力、不是攻城兵器、相邻敌军的士气都不超过 30 时出现。两处提问和回答由 `recorded_games_audit.py --all` 与 ROM 对照，真机上由按键走出的途中提问见 `real_machine_audit.py`。
  等待中途随机按键的玩家已整场对照，抽数、提问、句子和内存相同；仓库检查为 `key_waits_audit.py`。
- [x] 闭合玩家计略和工程各下层 handler 的失败是否耗费行动、资源和 RNG。
  开场布阵 `0x0804787C`、兵粮官 `0x0804802C`、陷阱与柴草 `0x08048C60`、攻方找陷阱 `0x0804900C`、野战转攻城 `0x0804A894`、玩家回合
  `0x0804C3FC`、电脑行动中对人类一方的提问和攻城决战中的选人都已与 ROM 整场对照。
  ROM 自身不返回或不确定的几处：攻城兵器找不到两个相邻空格时，ROM 在 `0x0803DCB4`（玩家）或 `0x08047EA8/0x08047EB4`（电脑）不返回；
  全队体力为 0 时一騎的名单是空的，Python 按“不移动光标直接确认”取人（栈半字 `0x03007CD0`）；光标每下移一次取下一个栈半字，命令行没有光标，不产生这种输入；
  一队也没有的守方在野战布阵时，`0x080481C2` 把位 `0x40` 写到编号 `0xFFFF` 所指的记录，Python 相同（`branch_cases_audit.py` 的 `more` 353、355）；
  第 30 回合之后 `0x08034C1C` 按 CPU 时间轮询，抽数不确定，Python 不抽；陷阱、落石和落雷在随机战斗中出现得少，由单项用例对照。
- [x] 闭合战场存档/读取后当前选择、菜单层、route-work、RNG、round/mode 的连续恢复。
  选部队的光标上按 START 打开 `0x0804C316`（セーブ、ロード两项），命令行输入 `1`。存出的 64 KiB、读档后的提问、抽数、句子和内存与 ROM 全同，
  含 `0x5000/0x6000/0x7000` 三个阶段；随机战斗的数目见 `TASKS.md`。仓库内由 `recorded_games_audit.py --all` 检查战斗中的存档和读档，真机上战斗中存出并读回的对局见 `real_machine_audit.py`。

## 战场 COM

### 攻击和目标选择

- [x] 闭合发石 `0x08024898 -> 0x08026638` 的 eligible list、scorer、tie、RNG、
  wrapper 参数和失败返回：只扫预建 `0x020106A8`，先写 28-byte cell bitset，按
  `u16(troops+10)` 严格首个最大值；城门不超过 `0x1E` 时先攻门，发石 wrapper 自身没有弩兵的
  chance(30)。不在城内的战斗里 `0x0802C560` 总是失败，返回零，不改选别的命令。
- [x] 闭合弩射/火矢 `0x0802484C -> 0x080266E8` 的 eligible list、射程、地形、
  scorer、tie、RNG、apply 和失败返回：`0x08071468(30)` 的 `rand(100)<30` 先返回失败，
  其余路径按 `0x0804E200 -> 0x08023C54` 和 `0x0802C31C` 分流普通弩射/火矢；无正分只
  保留 bitset 写入，不 action-end、不清 route-work。
- [x] 对普通攻击、一斉、自动突击、自动单挑、攻门的已闭合 apply 链完成 root-ladder
  integration parity：根梯 BL 顺序、wrapper direct caller、候选失败继续与 action consume
  short-circuit 由 `battle_gameplay_audit.py`（函数体哈希、BL 表和单项用例）、`branch_cases_audit.py` 的 `com` 和录制对局固定。
- [x] 所有攻击 picker 的兵力、士气、训练、状态、能力、射程、地形输入及整数宽度已在
  normal/一斉/突撃/一騎/攻门/弩射/火矢/発石各自 callback 与 availability 范围内固定；
  共享 `0x08023B54` 使用 `u16` score、`0xEA60` 累计 cap、严格大于更新、同分首项、零分不选。

### 火计和计略 picker

- [x] 闭合火计 `0x08024EC8/0x08024454 -> 0x0802709C(mode)` 的 mode 分支、
  cell 候选、方向 atlas、score、tie、RNG、失败和 apply。
- [x] 闭合伪报 `0x080251FC` 与 callback `0x08024728`。
- [x] 闭合同士讨 `0x08025028` 与 callback `0x080246A0`。
- [x] 闭合落石 `0x08025340` 的地图/方向候选、score 和 apply。
- [x] 闭合混乱 `0x080250C4` 与 callback `0x080245E0`。
- [x] 闭合连环 `0x08025160` 与 callback `0x08024640`。
- [x] 闭合挑衅 `0x0802528C` 与 callback `0x080247B8`。
- [x] 闭合六个 picker 共用 scorer `0x08024550`、`0x08024F50` prefilter 的参数桥、
  candidate order、tie 和失败继续；移除 generic target-builder/entry-gate 代替物。

### 移动、撤退和结束语义

- [x] 闭合 reachable-cell candidate construction 与 route-score work 的生产、消费和清理：
  `0x0804BBF0 -> 0x0803C5CC` 已按 paired latch、mode `0` presenter-only、mode 非零
  `0x0802E7E4` 建路、敌军/门/普通可达格第一轮和特殊地图 direct-move 第二轮扫描接入；
  玩家 `0x0803090C` 使用 forward route + `0x0802F9A4` reverse buffer，自动/委任
  `0x08030F44 -> 0x08030218 -> 0x0802FF9C/0x0802FC28` 则从目标建 mode-1 route 后
  原地逐步消费，不调用 reverse builder。`0x0802E7E4` 建路零 RNG；每次非零
  route-score next-direction 消耗 `20` 次 `rand(6)`；score 为零的 next-direction 零 RNG。
  三块 route-work 只由后续 producer 覆盖，command/action-end、overlay clear、init-active
  rebuild 和 battle result converter 都不清理；direct `0x08030194` 保持三块 route state
  与 RNG 不变。完整 caller 集、ROM body hash、占用格 `0xFFFE` 改写、mobility ceiling、
  runtime-B/action-end 和无路径/失败分支由 `battle_gameplay_audit.py`、`battle_rom_cases_audit.py` 和 `branch_cases_audit.py` 的 `com`、`warfield` 固定。
- [x] 逐项闭合 `0x080254C4/0x080255E8/0x08025738/0x0802583C/0x08025968`
  五个 precontact movement wrapper 及其 objective/distance/reachable-cell selector。
- [x] 固定上述移动家族对火、陷阱、门、墙、occupancy、特殊地形和无路径的原始分支。
  见 `battle_gameplay_audit.py` 和 `branch_cases_audit.py` 的 `warfield`。
- [x] 固定各移动 wrapper 自己的 destination tie-break 与 RNG；不得外推 `0x08025BC0`。
- [x] 闭合 `0x0802646C` 撤退资格、trigger、目标城市/无城市、成功/失败和 action 消耗：
  不在城内的战斗里 mode 0 立即退回城中、有退路时主将/非主将分流、无退路时主将和非 mode-0 拒绝、
  最终 `effective martial - 0x5A` 随机自退均保持 ROM 短路与 RNG；四条成功尾分别进入
  `0x08057008/0x08058E88/0x0805815C/0x0805C194 -> 0x0805ECA4`，没有默认目的城。
- [x] 闭合无合法行动时的 wait、失败行动是否继续 ladder、以及 ROM 明确存在的 class 间
  fallback：`0x08022FA8` 三个 precheck、五条 class ladder、各 picker 零返回继续、
  `0x08027B3C` 最终待机/修门和 action-end 已按原始顺序接入；只有 ROM 明确的
  `0x080260CC -> 0x08026944(0)` 等分支跨到下一 action family，不补攻击、移动或撤退。
- [x] 闭合 `0x08023780` 后的 HCOM outer tail、mode 结束、side switch 和 mode 重建：
  `0x0804D124 -> 0x0804D0BC/0x0804CFF8` 的 selector-5、human/COM split、全 linked-root
  兵力、city `+0x16`、80% 短路和 95% RNG，连同 `0x0804A894` 全状态转换、
  `0x0804D1D4` 分支接线、`0x0804D1B4` 外层结束、`0x0804CE8C/0x0804CEB4` side/result
  ownership 都已接入可执行入口；bit-4 direct epilogue、first/second loop、无结果
  `0x0804E354` 和 route-work 保留语义由 `battle_gameplay_audit.py`、`battle_rom_cases_audit.py`、`branch_cases_audit.py` 的 `warfield` 和录制对局固定。
- [x] 闭合 `0x080506E4` 决战 continuation、selector `4`、gameplay 结果 ownership 与
  round/battle end：城方有可退的邻城而 `0x080506B4` 不应战时由 `0x08058BAC` 弃城，否则重置 `[5]/[6]`（`0x080015B0` 只画背景，命令行不执行），
  再经 `0x080504BC` 选择 `0x08050424` 或 `0x0804FBF4`。两条尾已覆盖
  `0x0804EB38` 回城 normalize、`0x0804F52C/0x0804EED8` 人工/COM 编排、
  `0x0804FD80` 兵科归一、`0x0804FE00` 支援退却前奏、`0x0804F958` 决胜解析、地形重载
  和 `0x08058E88` 退场桥。raw winner `0xFF` 及 `(winner ^ 1)=0xFE` 保持原生 u8 语义，
  不归一化为 side `0/1`。
- [x] 固定 day/round termination、天气/火/状态 tick 与 battle settlement 的准确时点：
  `0x08034CF8` 在每轮 mode 表前执行：第 2 回合起学习 `0x0803499C`、士气为 0 的部队逃兵 `0x08033D98`、断粮 `0x08033CA8`，
  第 1 回合改为在新的战斗里说出内应 `0x08034B60`；随后是天气、两次风与火、root refresh、部署与援军。`0x08034D8C` 只在 turn-table `0xFF` 尾执行供粮、城市 tick、状态衰减，
  随后才递增 `[0]`。自然 `[0] > 0x1E` 经 `0x0804E354` 保存当前城 work、清 init-work/
  城市报告标志并以无战果终止。
- [x] 对整个战场 COM trace 验证 RNG 调用次数和顺序，并用模拟器 action sequence 对比
  接触、远程、攻城、计略、撤退和无行动状态。一个部队的行动从 `0x08022FA8` 到 `0x0804AE20`
  （`lr=0x08023567`）；`gba_battle_ai_emulator_diff.py` 用真机记录重放接触、待机、突击/一齐路径接触、弩射、
  火矢、発石轰击/攻门、衝車攻门、火计、挑衅、落石、同士讨、伪报 apply、混乱
  失败/成功、连环 apply、撤退成功/拒绝，RNG 参数、返回、seed 与关键 WRAM 相同；记录不入仓库，数目见 `TASKS.md`。
  仓库内由 `branch_cases_audit.py` 的 `com`、`battle_rom_cases_audit.py`、`battle_gameplay_audit.py`、`gba_battle_ai_regression.py`
  和 `recorded_games_audit.py` 检查。

## 玩家可见事件日志

- [x] 建立统一结构化 schema、optional field 规则、localization key 和完整文本 renderer。
  `play_log.py` 把每一句、每个窗口、每个问题和回答写成 JSON record；缺少的字段省略，只有 `answer` 可为 null。`text_key` 只取 `game_text.csv` 的 `text.<string_id>`、
  消息编号、窗口名或 `ui_text.csv` 的 `log.*`。`render` 从 record 重新生成四种语言的文字，与显示的日文不同就停止。事件族、各处的角色和结果在
  `event_texts.csv`（1302 个文字）与 `event_messages.csv`（1332 条消息），角色取自填写格式的 ROM 函数。字段见 `docs/LOGGING_REQUIREMENTS.md`。
- [x] 覆盖月/年切换、回合开始/结束和年度报告。
  `date` 在 ROM 画出年月处 `0x08062F34` 写入，没有任何句子的月份也有；`turn` 来自月旗 `0x0806D138`。回合结束时 ROM 不显示句子，下一条 `turn` 或 `date` 就是界线，
  日志不自行补写。评定的句子属于 `council`（10 个文字、45 条消息）。ROM 没有单独的年度报告：一月 `0x0806AA30` 只显示俸禄不足 `0x081F6CA0`、出奔 `0x081E1B14`
  和登録武将登场（`0x08069F8C`）的句子，各按自己的事件族写。
- [x] 覆盖内政、训练、制造、密侦、商人和市场等定时完成消息。
  `works`（70 个文字、85 条消息）和 `scheme`（29 个、50 条）；各事件族的句子列在 `event_texts.csv` 和 `event_messages.csv`。
- [x] 覆盖灾害、丰歉和年度特殊事件。
  `disaster`（21 个文字）和 `special`（16 个文字、216 条消息）；月末事件不写行动势力。`life_cases_audit.py` 的 241 例在写日志时运行，ROM 的每一句都在 record 里。
- [x] 覆盖同盟、停战、宣战、赠礼、交易、请求、俘虏外交和其他势力消息。
  `event_messages.csv` 的 `diplomacy`（64 个文字、160 条消息）、`tribe`（17 个文字）和 `counsel`（6 个文字、117 条消息）；其他势力之间的句子只在 ROM 显示时出现。
- [x] 覆盖势力建立、崩溃、继承、放浪、再起、统一和 game-over。
  `event_messages.csv` 的 `force`（13 个文字、132 条消息）和 `wandering`（25 个文字、1 条消息）；一局结束写 `end`，`result` 为 `unified`、`defeat` 或 `left`。
- [x] 覆盖武将发现、推荐、登用、移动、俘虏、释放、交换、逃脱、反叛、投降和死亡。
  `event_messages.csv` 的 `officer`（58 个文字、43 条消息）；姓名都带武将编号和角色。
- [x] 覆盖城市归属、中立化、空城接收、太守/本城变化和可见运输。
  `owner` 比较战略地图上 43 座城市的归属字节，写在它改变的月份；从卡带读出另一局不算换归属。太守、本城、移动和运输的句子属于 `city`（29 个文字）和 `officer`；
  选定太守之后的确认（`0x080B0138`）是单独的一问。
- [x] 覆盖战争发起、双方编成和携带资源。
  `event_texts.csv` 的 `war`（74 个文字）；出阵各画面的问题、可选的行、数量上下限和回答写成 `ask`，编成和携带的资源写成 `panel`。
- [x] 覆盖所有战场行动、成功/失败、持续效果、撤退、单挑、胜负和结束。
  `battle`（147 个文字、162 条消息）；`battle_rom_cases_audit.py` 的全部例子由 record 生成的句子与 ROM 相同。自行行动的部队先显示标题「%sの戦略」
  （`0x08023354`，只从 `0x080239F0` 调用）。画面以百人为单位显示的兵力，日志里也只有整百的人数。
- [x] 覆盖战后兵力、城市、俘虏、武将命运和势力崩溃。
  `event_messages.csv` 的 `aftermath`（26 个文字、27 条消息）；归属变化另写 `owner`，势力崩溃属于 `force`。
- [x] 建立玩家日志与诊断 trace 的强制隔离及禁止 pattern audit。
  种子、规则、命令和逐月汇总只写进独立的 `<game>.diagnostic.jsonl`；`play_log_audit.py` 拒绝玩家日志中的地址、`seed`、`score`、`trace`、未填的位置和未配对的括号。
  在记录和源码里植入的错误全部被发现。
- [x] 一年运行和一次完整统一/灭亡运行的日志都能无截断解析并通过事件族覆盖审计。
  `play_log_games.csv` 保存一年、统一、灭亡和放浪各一局的剧本、种子和全部回答；四局合起来含有全部事件族，有日志与没有日志时抽数、句子和内存相同，
  显示的句子与日志逐条相同。命令行界面的各局按屏幕逐条核对。`recorded_games.csv` 里由 ROM 录下的各局在写日志时重放，提问、抽数和内存仍与 ROM 相同，
  ROM 的每一句都依次在 record 里，每个回答和每局的结局也照写（`play_log_audit.py` 的 `recorded`）。本节写明的各事件族的数目由同一审计的 `tables` 与两张表核对。数目见 `TASKS.md`。

## 通常与上级难度

- [x] 完成 difficulty byte 的全 ROM xref，列出每次读取、比较值和调用上下文。
  下层子项：难度是 `0x02013500` 的 `0x00600000` 两位，`0x08070CE4` 读出（通常 `0`、上級 `2`），全部 23 处调用的比较值与作用列在技术事实源；
  没有绕过它直接读这两位的代码。`gba_level_rom_audit.py` 从 ROM 重算这张表，并核对技术事实源各行的调用点、函数和条件。
- [x] 闭合经济、训练、命令、战略 COM、战场 COM、事件和呈现的所有难度分支。
  `0x08070CE4` 的 23 处调用在两种难度下都已把所在函数与 ROM 对照，数目见 `TASKS.md`。
- [x] 为每个难度分支建立相同初态/相同 RNG 的 paired fixture，证明相关差异和无关状态不变。
  `level_pairs_audit.py` 覆盖全部 23 处：41 对相同初态，42 项检查。
- [x] 两种难度使用同一口径进入最终策略矩阵（`strategy_comparison.py --difficulty both`）。
  通常与上级各 128 局、232 个结局：同一个程序，同样的剧本、君主、策略和模式，同样的月数上限和分类；两种级别之间只有开局菜单 `0x08088C70` 的级别一格和由组合得出的种子不同。
  自动玩家在通常级别统一 82 局、灭亡 34 局，上级统一 63 局、灭亡 53 局。

## UI、presenter、输入与 GBA 硬件副作用

这些条目记录 GBA 呈现和输入硬件。它们不是游戏系统的精确门禁。闭合口径是
命令行能表达同一信息和同一选择，并让状态机继续；不要求 tile、palette、
VRAM、动画或音频播放与 GBA 一致。

- [x] 闭合 controller sample、按键边沿、长按 repeat、debounce、retry/cancel 和 frame input loop。
  按键只经 `0x080010CC` 取样，新按键 `0x0200DCE2` 没有读者，长按 repeat 只用于等玩家回答的画面。菜单以外的等待中，按键只改变时间和抽数；
  给出选择的只有 START 接管 `0x08018F74` 和全军委任窗口 `0x0804C594`，命令行都作为问题提出。整场战斗和多月游戏已用随机按键对照；
  六处不等帧的循环按 CPU 圈数抽数，不作对照。仓库检查为 `key_waits_audit.py`。
- [x] 闭合通用 selector、列表、城市/势力/武将 picker 和 numeric input 状态机。
  武将名单按掩码给出的列、君主名单四列、城市名单十六列与 ROM 单元函数相同（`panel_text_audit.py`）；翻页键由一次打印全部行列代替。
  取消、多选、並替、上下限和返回值与 ROM 相同；名单的列名（`0x081F901A`、`0x081F94F8`、`0x081F9540`）和主菜单地图的都市标签（`0x080190DC`：都市名和君主，或空白地）也与 ROM 相同。
  各名单、地图选城、选方面、选武将和数字输入的地址、选择与返回值见 `docs/ROM_SCREENS.csv`。
- [x] 闭合 text-object、CP932 formatter、glyph writer、字符串/整数格式化和消息窗口 pacing。
  ROM 中调用文字、数字、句子窗口、菜单和数字输入的函数分属 120 个画面，全部列在 `docs/ROM_SCREENS.csv`。
  数字和姓名由 `panel_text_audit.py` 与 ROM 的绘制结果逐字段比较，由几段文字连成的句子有整句译文，等待中的按键和抽数由 `key_waits_audit.py` 比较。字形不画。
- [x] 闭合 tilemap、BG/OBJ、OAM、palette、DMA、VRAM、display I/O cache 和 VBlank/frame timing。
  不执行，也不作门禁：函数范围和命令行代替它的内容列在 `docs/ROM_SCREENS.csv` 中只属于硬件的各行；
  `panel_text_audit.py` 核对这些行里没有运行时执行的函数，规则内存不受影响。
- [x] 闭合标题、新游戏设置、剧本/君主选择、启动菜单和全部 transition effect。
  标题、剧本、君主、设定和登録的提问与次序和 ROM 相同；君主页写出该君主的全部都市（`0x0801B9F8`）。转场不画。
- [x] 闭合新君主/新武将注册、修正、能力点、年龄、性别、头像、关系、隐藏字段和清档 hotkey。
  开局 `0x08089820`（剧本、君主、新君主的城与配下、四项设置、收尾 `0x080899B4`）由 `new_game.py` 执行，登録编辑器 `0x0808458C` 由 `registered_officers.py` 执行：整套开局、编辑器的提问与抽数、存储区 page `11..12` 都与 ROM 全同。
  `new_game_audit.py` 重放由 ROM 代码录下的 114 段会话（开局、登録编辑器、一月登场、开局后的句子、存档、重新打开、载入），逐个问题比较文字、抽数、种子和 `console_memory.LEFT_OUT` 以外的整个工作内存，每步之后比较存档各段和整张卡带；键盘和头像条的光标移动、画面和声音不在其内。
  名字和读音用文字输入，只接受原作键盘能打出的字；头像用编号选择，不显示图像。原作没有删除一人的功能，按住 L＋R 打开会清除全部。
- [x] 闭合 START save/load、SRAM slot、错误提示、secondary persistent bank 和 storage presentation。
  `cartridge_save.py` 按 ROM 的 page 读写一份 64 KiB flash 映像（`rom_free_csv_runtime/saves/sangokushi4.sav`，与原卡带逐字节同格式）：签名 `SAN_AGB`、校验和 `0x08000750`、
  主档 page `0..10`、登録人物 page `11..12`。機能菜单的セーブ、ロード，战斗中的 START，标题的ロード都接到命令行；签名不对、校验和不对、没有存档的句子与 ROM 相同。
  存档卡片 `0x08075C5C`、`0x0807584C` 的内容与 ROM 的绘制结果逐字段相同；只有一个主档。
  `new_game_audit.py` 覆盖标题的ロード提问、没有存档、校验和或签名损坏、重新打开程序后的载入，以及整张 64 KiB 卡带的内容；战斗中的存档和它的摘要由 `branch_cases_audit.py` 连同整张卡带与 ROM 比较。
- [x] 闭合 SELECT 切城、本国 quick-jump、主菜单地图、情报 viewer 和各命令 presenter。
  機能菜单 `0x080760F8` 的セーブ、ロード、ウェイト、戦争、終了，以及没有玩家时在电脑回合之后按 START 接管君主的 `0x08018F74` 由 `system_menu.py` 执行，随整场对局与 ROM 对照；
  地图城标页 `0x080C84D4` 的四页与翻页 `0x080D0730` 已接到命令行；`0x08091B44` 之后的 `0x080917D8` 只画本城画面，命令行不执行。
  次の都市、本国、主菜单地图、情報各页和各命令的画面都有对应的命令行输出；菜单的词按图片 `0x08246C08` 写在 `commands.GBA_MENU_WORDS_081F7234`，由 `panel_text_audit.py` 的 `ROM_MENUS` 对照；
  换月时先写新的年月（`0x08062F34`）；他国的数字按报告等级 `0x080C16E0` 隐藏。
- [x] 闭合外交/计略复杂文本、profile frame、choice redraw 和 shared negotiation UI tail。
  使者面板、助言人、要援助的金和兵糧、双方条件（`0x080B59DC`、`0x080B5BAC`、`0x080B5D5C`、`0x080B5E14`）与 ROM 的绘制结果逐字段相同；计略的菜单词和连写的句子也与 ROM 相同；重画不重复。
- [x] 闭合战场命令菜单、编成/出阵、攻击/计略动画、天气/火、单挑、结算 popup 和 side switch。
  编成、部队页、行动标题 `0x08023354`、比武、天候和风、部队数字与战后各页都写出；攻击、计略和处置俘虏的菜单词按图片写（`0x080BF360`、`0x0808BFCC`）。
  敌方部队在付侦察费 `0x0804B01C` 之前只写地图上看得见的：兵科、混乱或連環的漩涡（`0x080BA2F4`）、别的君主的军队的颜色（`0x081F9260`），由 `ROM_UNITS` 对照；动画不画。
- [x] 闭合 BGM/SFX 触发、曲目切换、音量/声部/采样播放和帧时序；素材提取已闭合不等于
  runtime 音频呈现闭合。
  不播放。规则只读“是否在播放”（`0x080B60B8`）：战场的曲子总在播放，`0x0802ECD4` 的标记照写；边等曲子边取样的循环按 CPU 圈数抽数，不作对照。
- [x] 为逻辑可见 UI、输入、视觉和音频状态建立模拟器 differential fixture；不得把所有差异
  预先分类为 cosmetic。
  120 个画面和 7 行硬件列在 `docs/ROM_SCREENS.csv`，27 组声音（98 个函数）列在 `docs/ROM_SOUNDS.csv`；有内容的每一行都写明仓库内的用例和它们对照的内容，
  `panel_text_audit.py` 把 283 个用例全部执行一次，核对它们确实经过这一行的函数。
  `panel_text_audit.py` 保存 58 种面板在 107 个状态下的 35866 个字段，以及菜单图片的词、都市标签、捜索的地图上不着色的都市（`0x0801B9F8`）和地图上部队的图块；城壁上的部队不分兵科，不在地图上的敌军不写。
  `battle_rom_cases_audit.py` 的 516 个用例保存战斗的句子和次序，`ROM_PICTURES` 保存其中 107 个的数字、体力条、天候和风；
  `branch_cases_audit.py` 保存提问的位置、选项、上下限和句子，名单每行的姓名必须属于该行的编号，ROM 用文字画出的菜单（`0x080BFF08`，15 处）比较各行的词，命令行多说的句子也算不同。
  `recorded_games_audit.py` 和 `life_cases_audit.py` 只查缺少的句子，多说的句子由 `branch_cases_audit.py` 查出。命令行只列出可选的都市和格子，
  所以 ROM 在按下不可选的都市（`0x080D72DC`，`0x0801BBBC`）或格子时说的拒绝句不会印出；它们只多等一次就重问，重放时只计数。
  输入和提问的固定样本是 `real_machine_audit.py`：真机上由按键玩过的 39 局，每次提问的位置、名单、上下限和回答、规则抽数与种子都与真机相同。

## Runtime 结构、存档、RNG 与素材验证

- [x] 完成所有 gameplay-relevant runtime structure 的 owner、生命周期和 raw mirror 清单，
  包括尚未纳入 model 的 transient work area。
  状态就是 EWRAM，`structures.py` 的地址表给出每个字段的名字、地址和宽度，没有 raw mirror。规则用到或存档的每个 RAM 单元在 `docs/ROM_DATA_COVERAGE.csv` 写明读者、写者和保存者 `held_by`；
  没有名字的临时工作区写在 `docs/ROM_RAM_WORK.csv`：共用它的函数、先写后读还是留给下一个函数。`gba_rom_coverage_audit.py` 双向检查，没有保存者的单元为 0。
  临时工作区也与 ROM 比较：整局、整月、分支和战斗用例之后，`console_memory.LEFT_OUT` 以外的全部工作内存逐字节相同；`LEFT_OUT` 的每段写明为什么规则不依赖它。
- [x] 对 object record、central table、packet、current-city/current-battle work 的每次跨层复制
  建立一致性检查，消除只在局部 helper 成立的镜像假设。
  状态就是 EWRAM 的 `0x40000` 字节，武将、城、势力、部队和战斗都是它的视图，没有镜像可以不一致。`gba_strict_verify.py` 检查记录字段、偏移、复制和 `docs/ARCHITECTURE.md` 的字段总表。
  内存以外只有 `structures.PROGRESS` 的名字：提问与回答之间的位置，逐个写在 `docs/ARCHITECTURE.md`，由 `gba_strict_verify.py` 比较；没有哪个名字保存规则的数值。
  `memory_audit.py` 在整局的每次提问之后只由内存重建状态，继续的结果必须相同，所以没有值存在内存之外；与 ROM 的比较覆盖整个工作内存，见 `docs/TESTING.md`。
  按编号取记录的函数对越界编号与 ROM 相同：城编号大于 `0x2A` 时 `0x080A8188` 给 0 号城的记录，`0x080A8960`、`0x080AA790`、`0x080AA7C8`、`0x080ABC04` 先认出 `0xFF`；
  `0x080AB080/0x080AB0DC` 不改越界编号；`0x0200E890` 表后的行是别的内存：编号 43、44 读 `0x0200EA94`，`0xFF` 读战斗块的 `0x0200F484`；武将 `0xFFFF` 的城是 `0xFF`（`0x08006DC8`）；武将编号为 0 或大于 400 时 `0x080067C4/0x0800680C` 给武将 1 的记录，`0x0805A68C` 不设界，读写的就是算出的地址。
  城、武将和部队的链都由 `commands._gba_walk` 走；绕成圈的链在 ROM 里走不完，Python 带地址报错。只有逃跑名单 `0x0805746C` 自己走，因为它的名单写过栈上的位置后会改变走法。
  每个 ROM 函数在运行包里只有一份函数体；带同一地址的几个名字是头与体、选择与执行、询问与续行，或同一张表的名字与文本，不重复同一段计算。
- [x] 闭合 SRAM backend、slot header/footer/checksum/signature、main/secondary bank 的原生读写和错误支。
  主档 page `0..10` 和登録人物 page `11..12` 的读写、签名和校验和都在 `cartridge_save.py`。`new_game_audit.py` 覆盖没有存档、签名或校验和损坏时的返回值、缓冲区和句子；
  `real_machine_audit.py` 的 24 次真机存档（地图上、战斗中和没有城的君主）整片 64 KiB 与 Python 写出的相同，本机另外录制的真机对局也全部相同。ROM 不看写入是否失败，命令行在写不了文件时显示系统的错误并继续。
- [x] 闭合所有可存档时点的 encode/decode/re-encode，包括战略中间态、未决战争和战场中间态。
  战略菜单、没有城的势力、战斗三个阶段和月末续战都能存，读出后由同一条主循环 `0x0807F444` 接着走，与 ROM 和真机对照全同。
  `recorded_games_audit.py` 固定玩家回合、玩家战斗、电脑战斗和月末续战四种时点的 19 次存档，另有 13 次读档后继续。
  存档只有卡带映像一种。
- [x] 导入真实模拟器 WRAM staged snapshot corpus：把真机的 EWRAM 整块写进 `GameState.memory`，逐段存档、读档并比较。
  本机有 935 份真机状态（189 年 12 月到 191 年 7 月，战略菜单、玩家回合、电脑回合和月末续战）；存入再读出时映像和内存与 ROM 全同。
  仓库里的回归是 `real_machine_audit.py`：在回合开始、回合结束、月初、月末、战斗结束和保存之后共 326 处，比较存档所含各段内存（保存之后为整片存档）与真机的 CRC-32；只有数字，没有内存映像。
- [x] 导入真实 manual-slot save/staged payload corpus，验证 strict save 与原生 payload 双向转换。
  `real_machine_audit.py` 的 39 局中有 24 次真机存档，整片 64 KiB 的 CRC-32 相同，其中 14 局从标题载入后继续；仓库里只有得到这些存档的回答和 CRC-32。
  登録武将的两页（11、12）在本机与真机逐字节相同；仓库内由 `new_game_audit.py` 与 ROM 写出的卡带逐段比较。
- [x] 导入关键路径模拟器 RNG call stream，验证 call kind、参数、值、次数和顺序。
  战略层和地图战斗共用 `state.gba_rng_seed_word_020111bc` 一个种子（`RomRng.follow`）；策略比较玩的是同一套游戏，也只有这一个种子；种子不在存档里，读档后沿用当前的种子，与 ROM 相同。
  每次抽数的上限、值、次序和位置都在整局对照中比较；仓库内 `long_game_audit.py` 固定真机 3407 个月的种子与抽数，`real_machine_audit.py` 对有玩家的真机对局逐抽比较上限和抽前种子（142,846 次），`life_cases_audit.py`、`level_pairs_audit.py` 与
  `battle_rom_cases_audit.py` 固定各用例的抽数和上限。
- [x] `resource_02D.bin` 由 `gba_extract_assets.py --common-formats` 从本机 ROM 生成，`gba_battle_resource_regression.py` 用它全部通过；二进制素材不提交。
- [x] 维持素材 common-format、source-coverage、unclassified scan 的完整门禁；任何新高置信
  未归属 ROM source 必须先登记到本总账再调查。
  `gba_asset_full_audit.py` 依次运行四项（common-format、source-coverage、unclassified scan 和 low-ROM 探查）：素材包 41068 个条目全部通过，已识别的来源全部在素材包里，没有归属的高置信来源为 0；出现新的高置信来源、条目与 manifest 不符或已识别的来源不在素材包里时，它以失败结束。
  `game_data/` 的数值和日文全部取自 ROM，由 `gba_export_rom_tables.py` 一条命令写出，同一份 ROM 每次字节相同；`--check` 逐项与 ROM 比较并指出文件、行和列。译文与 `ui_text.csv` 是我们自己的文字。
  `ui_text.csv` 每一行 `native.*` 的日文都在 ROM 的句子里，或由 ROM 的句子和我们的词拼成；有一行两者都不是时，`gba_export_rom_tables.py --check` 失败并给出它的键。
  译名在数据里就是正确的，显示时不改写。缺少键、语言或整句译文时，`localization.t()` 和 `localization.rom_text()` 抛出异常并给出键或原文。
  重放 ROM 记录的各审计用简体、繁体和英文显示它们遇到的提问和句子，并检查印出的页面（`panel_text_audit.unshown`、`panel_text_audit.untold`）；
  1332 条消息的每个条件和每个选择能作出的句子以及 ROM 的字符串和 ROM 用另一段文字（`ありません`、`しますか？` 等）收尾的句子由 `panel_text_audit.py` 的用例 `messages of the ROM` 和 `strings of the ROM` 全部显示一次，所以重放没有经过的句子也不会缺译文；例外是该文件的 `UNUSED`（ROM 从不显示、没有译文的消息）和 `UNUSED_STRINGS`（不会照原样出现在画面上的字符串）。
  玩家起的名字在每种语言里都照原样显示，与武将、都市、宝物或游戏的词相同也不翻译；`play_log_audit.py` 的部分 `names` 用八个这样的名字和八个没有意义的名字玩同一局，屏幕和日志除名字以外逐行相同。
  缺少消息、都市、武将、剧本或表的一行时，`rom_tables` 停止并给出编号或地址；没有一句日文顶替缺少的句子，`player_text_source_audit.py` 检查这一点。
  `battle_terrain_layers.csv` 恰为 ROM 会请求的 88 张图：野战类别 `0..44`，攻城类别 `0..42`；请求其他类别时停止并给出地址。

## 外部自动玩家与最终策略矩阵

- [x] `player_fast_unify` 的信息边界是 player-visible。策划模块只经 `auto_player_sight.Sight` 看世界：本国全部页面，他国按报告等级 `0x080C16E0` 显示的数字，君主列表和当前提问；
  交战中的城市只看得到归属和战事，他国的太守与武将也不显示。页面不显示的值是 `UNKNOWN`，不能比较、计数或当作条件。`auto_player_audit.py` 在策划模块读取状态、原始记录或规则函数时失败。
- [x] 前线补给、空城接收、轮换、训练、弩的购买与製造、徵兵、治水与内政、防御、人事和统一路线各有独立的 planning module，共同服务于每支军队的目标城和集结城，由 `auto_player_plan.py` 汇合。
  每个决定都写入诊断记录：输入值（含未知标记）、结果，以及没有下命令或命令失败的原因；进攻、侦察、内政、运输和弩的决定还写出落选的方案。
- [x] 评分只写入 `StrategyRunResult.diagnostics`，不进入玩家日志；`com_builtin` 不进入策划模块。`auto_player_audit.py` 检查两者。
- [x] 运行全部剧本、全部初始君主、`com_builtin`/`player_fast_unify`、通常/上级、
  史实/假想适用组合的最终矩阵（`strategy_comparison.py`）。
  六个剧本的初始君主依次为 18、16、8、10、3、3 位，共 58 位，由 `game_data/scenarios` 的城市归属另行数出。`player_fast_unify` 每位君主、每种级别和模式一局，共 232 局；
  电脑世界与比较哪位君主无关，每个剧本、级别和模式一局，共 24 局，给每位初始君主一个结局。合计 256 局、464 个结局，每个组合恰有一个；月数上限 600，共 32902 个月、16171 次战争、17984 场战斗，没有一局因程序停止。
- [x] 每次运行明确分类 victory、elimination、timeout、world unification、player-ruler
  unification，并记录 seed/continuation、月份、战斗、行动、城市和事件数量；分类由 `strategy_comparison_audit.py` 检查。
  胜利就是本主角统一（`player_ruler_unification`）159 个；他人统一（`world_unification`）93 个，失去全部城池（`elimination`）131 个，月数用尽（`timeout`）81 个，程序停止（`stop`）0 个。
  自动玩家：统一 145、灭亡 87、月数用尽 0；电脑世界：本主角统一 14、他人统一 93、灭亡 44、月数用尽 81。
  每个结局的类别又由最后的城市归属、宣布统一的君主和月数独立重算，全部相同。
- [x] 对 `strategy_comparison.py` 的所有未统一、被消灭或 timeout 组合给出可复现分类。`com_builtin` 只要求与同初态、
  同 RNG 的 ROM 决策/状态/RNG 一致，不要求按期统一；`player_fast_unify` 另按外部策略目标
  评估。不能用调高月份或兼容 fallback 隐藏真正的状态差分。
  不是由本主角统一的 305 个结局各有类别、月份、原因、种子和重玩它的命令，列在运行写出的 summary.md。从各种结局里抽出的 24 局照它们的命令再玩一次，每个月的内存指纹、句子和结局都相同。
  24 个电脑世界由 ROM 自己的代码从开机起用同样的种子和选项走到同样的结局（`gba_replay_strategy_worlds.py`）：开局、每个月初和结束时共 9460 处，种子和存档的十六段内存处处相同，共 25158275 次抽数。所以通常级别的电脑势力在 600 个月内多半没有统一是 ROM 自己的行为。

## 当前验证基础设施红项

- [x] 使 `war_flow_ui_audit.py` 四语言战争入口通过。入口走 `0x080930C0 -> 0x0807F1A4`：
  简体、繁体、日文和英文各玩一次出阵、战斗和退却，检查每次提问的地址、战后的城和君主，以及印出的文字没有漏译和内部字样。
- [x] 战场初始化与占用格 `0x0200F450` 的检查只用游戏自己建立的战场（发动 `0x08093388`、开场 `0x0804AA38`），没有自拟的 packet 或占用格：
  `war_launch_matrix_audit.py` 210 次进攻，`battle_rom_cases_audit.py` 的全部用例。
- [x] `0x0801256C` 的 dispatch 用 `game_data/rom_tables/` 里的表运行，不需要本地提取的文件。
  `rule_sweep.csv` 和 `strategic_ai_audit.py` 的规则对照在没有 ROM 时照样检查它的结果；同一审计里核对它的 ROM 字节和调用次序的部分需要 ROM，缺少时列为未检查。
- [x] 使 `gba_quality_corpus.py` 在本地素材包下完整通过。素材包由 `gba_extract_assets.py --common-formats` 生成，不缺文件。
  素材包缺少文件时，其余条目照样检查，缺少的逐条列出，以 `3` 结束；素材审计读取 `GBA_SANGOKUSHI_ASSET_DIR` 所指的素材包。
- [x] 使 `gba_strict_verify.py` 在合法本地 fixture 齐备时完整跑完并记录最终结果，不能用
  focused smoke 代替全套验证。结果写在 `TASKS.md`「当前验证记录」。
  它分为九组，`--list` 列出，`--group 名字` 单独执行，不加参数时依次执行全部；每次运行先核对每个部分、每族素材恰好属于一组。
  每个根级脚本和 runtime 审计都以命名的结果结束，素材包清单损坏、数据表有坏行时也一样：`0` 全部检查过，`1` 有错误，`3` 有部分因缺少本地文件没有检查，并写明缺少的文件和生成它的命令；错误与缺少文件同时存在时是 `1`。
  仓库自己的文件缺失时，脚本在导入处以 `1` 停止，没有命名的结果。`gba_source_entrypoint_regression.py` 用十二个虚构的检查核对这些结尾。
  运行时不读 ROM，`rom_free_audit.py` 在禁读 ROM 的条件下跑完六个剧本。
- [x] 建立“源码中的 gameplay placeholder/pending surface 必须映射到本总账”的审计，把条件分支与真实开放项分开，不让真实开放项游离在清单之外。
  `gba_post_boundary_audit.py` 扫描字面 pending 与显式未实现（现有 `1` 个，见上表），`gba_rom_coverage_audit.py` 核对每个停点与 pending，见 `docs/ROM_STOP_COVERAGE.csv`。
  在源码里加入新的 pending 标记、`NotImplementedError`、停点（带 ROM 地址的 `raise`，或名字含 Stop 的异常）、`stop_addr` 记录（字典的一行、参数或下标赋值）或 placeholder 字样，
  或者从上表删去 owner，两个审计中至少一个以失败结束并写出它的函数。不带地址的 `raise` 只计数：它们拒绝错误的参数或损坏的数据文件。
  `open_surface_audit.py` 从源码给每处带地址的停止定类：提问、不成立的条件、ROM 自身不返回、转交上一层、由 ROM 的下一个函数接走；其余的条件、拒绝、`except` 和 pending 字样在
  `rom_free_csv_runtime/docs/` 的五张表里各有类别、ROM 地址和理由，多一处或少一处都算错误。类别是 `open` 的必须写在本总账的未勾选项里，现在没有这样的地方。

## 全 ROM 覆盖与未知边界消除

- [x] 建立日版 ROM 可执行区的完整函数清单和地址覆盖图，分类 direct BL、tail call、
  jump table、Thumb function pointer、callback thunk、IRQ/VBlank 和无法归属的代码区。
  `gba_rom_coverage_audit.py` 从所有入口走遍 `0x080000C0..0x080D1AEC`，共 4336 个函数，每个字节归入代码、不可达代码、常量池、分派表或填充，没有剩余。
- [x] 将每个已识别函数映射为“已闭合事实源条目”“本总账未勾选项的下层”“纯数据/
  presenter/硬件 helper”或“待分类”；待分类计数必须归零，不能仅以现有 Python export
  数量代替 ROM 覆盖率。
  已实现 1807、并入调用者 1206、呈现 631、运行库 86、硬件 134、不可达 472，待分类 0；见 `docs/ROM_FUNCTION_COVERAGE.csv`。
- [x] 建立所有 gameplay-relevant ROM 表、字符串分派表、函数指针表、runtime global、
  SRAM 区和硬件寄存器访问的生产者/消费者清单，并映射到事实源或本总账。
  `docs/ROM_DATA_COVERAGE.csv` 共 6044 处，每处有读者、写者和 Python 名；其中规则 1603、存档 211。
- [x] 将 Python public entry、地址 helper、条件性 pending/placeholder、审计 manifest 和总账
  做双向检查：源码不得存在未登记开放面，总账也不得存在没有 owner/证据入口的孤立项。
  表中的 Python 函数都存在并能从 `run_game.main` 到达；源码的每个停点、`stop_addr` 记录和 pending、placeholder 字样都记在 `docs/ROM_STOP_COVERAGE.csv`，与源码双向相等。
  `open_surface_audit.py` 区分真正开放的停点与 ROM 自身的条件分支，并检查反方向：本总账和技术事实源所说的每处停止都在它的表里，每一项都指向仓库里的一个文件或 `docs/ROM_FUNCTION_COVERAGE.csv` 中的一个 ROM 函数
  （那里有它的 Python 函数和证明），`docs/TESTING.md` 列出每个审计。
  本总账里函数、数据、基本块、ROM 记录和抽样规则的数目由 `gba_rom_coverage_audit.py`（`LEDGER_NUMBERS`）与表比较，数目不对或句子不见都算错误。
  消息引擎 `0x080771F0` 在 ROM 中从不拒绝一条消息，`0x08091250`、`0x0807732C`、`0x0801EFE4` 也没有停止；调用者给出的编号是常数或 ROM 表里的项，都在 1332 条消息之内，`panel_text_audit.py` 的用例 `messages of the ROM` 逐条作出它们，每个条件和每个选择都走到。
  规则里的数由两类审计守住。由 ROM 执行记录的用例守住改变结果的数；`rule_numbers_audit.py` 另把每个规则函数的数与同一 ROM 函数代码里的数按用途和次序比较。
  ROM 的代码里看不到的数登记在 `rule_numbers.csv` 的列 `apart`，每一项都已对照反汇编读过；这份清单使改动不会无人知晓，但它取自源码，不是 ROM 的证据。
  下列各处故意写错，每一处都由 ROM 记录的用例发现：`0x080B7068`、`0x080145A0`、`0x08042D60`、`0x0803F050`、`0x080246A0`、`0x08023E34`、`0x0804BAC4`；
  玩家走完以后攻击（`0x08030EA0`），然后放下面前的桥（`0x0802EE18`）；电脑对条件的判断 `0x0809C488` 中第一个条件的下限（想要的数的五分之一）和同类的第二个条件的百分比 `110..120`；
  电脑君主第三次答复使者（`0x0809C860`）；玩家第三次答复使者（`0x0809CB98`）；玩家讨价 `0x080A12B4` 之前看本城付不付得起。
  从活的规则的全部数中任取 150 处，逐处真正写错：134 处由 ROM 记录的用例发现；11 处由与 ROM 代码、ROM 数据或登记的比较发现，其中剧本的年份
  由 `gba_static_data_regression.py` 与 ROM 的表比较，其余只涉及声音、画面和菜单光标，或写错以后结果不变；另外 5 处不改变游戏，也没有审计发现：
  两处是没有规则读取的内存名称，一处是 Python 自己的提问标记（只看有没有），一处是从不使用的缺省值，一处是只决定窗口是否重画的 `0x02011248`。没有一处既改变游戏又没有审计发现。
- [x] 复核六剧本可达路径与静态不可达路径，证明没有因当前策略、fixture 或菜单覆盖不足而
  漏掉事件、命令、特殊势力、战斗 mode 或 presenter family。
  `docs/ROM_SCENARIO_REACH.csv` 的 630 行列出全部历史事件、每月每季每年的事件、玩家与电脑的命令、特殊势力、战斗方式、野战计略、一骑打、结局和 120 个画面，逐格写明在六个剧本、史実与仮想、通常与上級里能不能到达；
  能够到达的每一行都至少在一个剧本里由与 ROM 逐抽对照的整局走到。从未走到的只有两行，都已证明在任何剧本里不会出现：交战城的都市窗口 `0x080C87F0`，和即位后部下离去 `0x08064F0C -> 0x08009E44`。
  `scenario_reach_audit.py` 从 `game_data/` 重算每个“可”和“否”的理由，并重走写明的对局；菜单的每个词、`0x08032EF0` 的十一种命令、九种计略、月末、换季、一月和历史事件依次调用的函数，以及 13 个读剧本号、10 个读模式、22 个读难度的函数缺一行就失败。
  `docs/ROM_BRANCH_COVERAGE.csv` 逐块定性的 8598 个基本块都有结论：规则 4760、显示 2597、不可达 1232、ROM 不返回 9；录制对局也执行其中一部分。
  不可达的块和函数由两套独立的代码闭包和逐组反汇编复核；另有 220 局 ROM 自身代码的随机对局（六个剧本各 36 或 37 局，共 1414 个月）监视其中 1694 个地址，没有一个被执行。
  显示类的块不写存档：`gba_rom_coverage_audit.py` 连经由调用者所给地址的写入一并核对，能走到存档写入的显示块须在证据里写明「存档」怎样，能走到随机数的须写明「抽签」怎样。
  规则块的证据都是仓库内的用例：`branch_cases.jsonl` 3346 块，`new_game_audit.py` 1354 块，`key_waits_audit.py` 49 块，`panel_text_audit.py` 10 块，`battle_rom_cases_audit.py` 1 块；没有仓库内用例的规则块算作错误。
  `branch_cases_audit.py` 的 1711 行 ROM 记录守住 5064 个基本块，并在每次提问和结束时比较整个工作内存，`gba_build_branch_cases.py` 用 ROM 重走其中每一行；带 `holds` 的 176 行有 397 个界值标记，分在 193 处比较上，每处比较的界内和界外都有记录：百分数的抽数、`0x08053B04` 第一段的落差 3 与 7、第二段的落差 3 与 4、`0x080259EC` 的地形 `0x0F` 与剩余步数；ROM 是否遇到这些界值由同一程序核对。
  宽于一个字节或在战场之外的值也有 ROM 记录：使者的编号大于 255 时 `0x0809DA84` 与 `0x0809E9DC` 写整个半字（`orders` 112、113），战场没有城门时 `0x0802BDB4` 照 ROM 读格 `(0xFF, 0xFF)`（`more` 378）。
  `rule_sweep_audit.py` 用 `rule_sweep.csv` 的 9699 行把 983 条规则在抽出来的国家和战场上与 ROM 函数的执行记录比较；除 `NOTHING` 所列 16 条在所抽的国家里立即返回的以外，每条规则至少比较一个数、一次抽数或一处改变；
  `player_months_audit.py` 重玩玩家下过命令的 104 个整月；`question_words.csv` 按 ROM 的次序固定 345 次运行中 5031 处提问的文字、数量的限和名单，每个用例都有这项记录。
  光标的移动、翻页和按键重复是显示；数字的上下限与半字、名单的每一行、是非和返回由 `answers` 行把命令行的输入与 ROM 的按键逐个比较。
  `0x0805EF18` 与 `0x0805F1E8` 的七个规则块只由手工算例直接执行：单挑 `0x08044118` 不让君主死去，对局里没有状态能到达；Python 与 ROM 一致。
- [x] 只有上述覆盖审计（`gba_rom_coverage_audit.py`）归零后，后续新发现才可被判定为旧分类错误；必须先修正总账和事实源，
  不能把它作为计划外工作直接实现。
  覆盖审计的待分类是 0，条件成立。以后发现与 ROM 的差异时，先取消它所属各项的勾选，改正总账和事实源，再改代码并补上 ROM 记录。

## 整体完成条件

只有同时满足以下条件，才可以宣布《三国志 IV》游戏系统复刻完成。
GBA 像素、显示硬件和音频播放精确不是完成条件。

- 游戏系统条目没有未勾选项。上面「UI、presenter、输入与 GBA 硬件副作用」
  不要求像素级闭合；命令行呈现表达同一选择和同一游戏信息即可。
- 覆盖审计里属于游戏规则的函数、间接调用、数据表、global 和 SRAM 没有待分类项。
  已确认只服务画面、调色板、VRAM、OAM、帧时序或音频播放的地址不阻塞完成。
- 事实源中不存在与实现冲突的公式、状态转换或完成声明。
- 六剧本长期运行、完整战争、存取档、玩家日志、难度 paired fixture 和模拟器差分通过。
- 最终策略矩阵覆盖全部声明组合，失败均可解释且不依赖 fallback。
- 仓库在干净 clone 中可复现，禁入文件、私人路径、ROM、提取素材和生成诊断均为零。
  `gba_package_manifest_regression.py` 逐个读 `.gitignore` 放过的文件：只许文本，不许一台机器的路径、邮件地址和根目录的本机脚本 `_*.py`。
  没有例外；真机采集脚本的路径从脚本所在的目录算起。
