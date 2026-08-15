# 战略与战场重建状态

本文件分别回答两个问题：

1. 项目自建的外部自动玩家如何运行。
2. 原始 GBA COM 的战略和战场行为已经重建到什么程度。

二者绝不能混为一谈。

## 策略身份

### `player_fast_unify`

归属：项目自建的外部 automation。

用途：在同一战略 runtime 中以统一为目标运行，并提供比较 baseline。

它不是逆向得到的 GBA COM。它可以对空城接收、开发、征兵、补给、调动、前线
增援、突破、训练和战争评分使用项目策略。

开放要求：明确它是 omniscient，还是只允许使用 player-visible 信息。直接读取
全局敌军兵力或隐藏武将能力时，必须标注并测试。

### `com_builtin`

归属：GBA COM 路径的 Python 重建。

用途：通过有地址证据的城市命令、外交、目标、同盟和战争发起逻辑，执行非玩家
势力回合。

它尚未完整重建。战略 target planner 已在声明 caller/cadence/差分范围内闭合；独立事件、
势力生命周期、玩家可见日志和战场 COM 在子系统级仍然开放。
它不以“在指定月份内统一”为正确性目标；停滞、失败或被消灭都可能是原生 outcome。
验收依据是同初态、同 RNG 下与 ROM 的决策、状态变化和 RNG 消耗一致。

## 战略 COM 调用流程

shared COM world 运行：

```text
TurnManager.process_turn
  -> execute_strategic_com_turn(state, force, rng, allow_war=True)
```

executor 暂存当前势力 global，运行上层 city-buffer 和 diplomacy surface，执行
已解码的 city-buffer tail，并在当前模型回合路径中尝试一次 active war/alliance
selector。

准确导入模块身份是：

```text
rotk_game.data.strategic_ai
```

diagnostic 必须 patch 该对象。

## 已闭合的战略局部边界

### 势力目标字段

| 字段 | 当前重建中的含义 | Helper |
|---|---|---|
| `force+0x02` | 本城 | `_force_head_city_08060a40` |
| `force+0x08` | 同盟目标 | `_force_com_alliance_target_08060a88` |
| `force+0x09` | 攻击目标 | `_force_com_attack_target_08060ad8` |

势力崩溃或失去全部城市时，其他势力 target slot 中对它的引用会被清除，并同步
raw byte。

随时间写入目标的直接 caller、月度刷新节奏、单势力双次 planner 调用和
fixed-seed 六剧本 36 个月目标变化已在声明范围内闭合。相同初态和 RNG 序列的
BizHawk 逐月差分也已完成：两次 capture 完全一致，覆盖 27 次 planner、56 次 RNG、
8 次陈旧攻击槽清理和每次调用后的 21 势力双槽，mismatch 为 0。

### Active-war 入口 gate

当前局部路径：

```text
0x08019BDE
  -> 0x08071468(0x1E)
  -> 0x0808F630
      mode 0 -> 0x0808E2AC -> 0x0808F528
      mode 1 -> 0x0808F480
  -> 0x0808E2F0
      mode 0 -> 0x0808F1D8
      mode 1 -> 0x0808F064
```

chance miss 不进入 selector。命中后先写 `0x0201C248`，已有战争门通过后才清
`0x0201C246/C247`；mode selection 读取同盟和攻击 slot，两槽都在时只调用一次
`rand(2)`。选槽后逐层检查势力有效性、放浪状态、自身目标、本城、同盟期限、战争/
接触状态、candidate count、目标城、源城、关系 threshold、兵力 threshold 和 formation
availability。active/alliance child 成功后共同进入 `0x0808E2F0`，准确写入
`0x0201C23A` 10-byte packet 与 `0x0201C244` 2-byte UI packet；失败保留 partial scratch，
不重新选目标。

这条 selector、失败矩阵和 post gate 已在声明范围内闭合；它不等于战略 COM、独立事件、
继承或势力生命周期整体闭合。

### 目标城解析

地址：

- wrapper：`0x0808E2AC`。
- resolver：`0x08015DEC`。
- neighbor slot：`0x080AAACC`。

resolver 按顺序遍历己方源城，应用 source gate，扫描目标势力拥有的邻城，计算
`0x08015694` target score，并保存最佳 source/target work byte。

Python：

- `_resolve_gba_com_attack_target_city_0808e2ac`
- `_resolve_gba_com_attack_target_city_08015dec`

### 源城候选

地址：`0x0808F100`。

条件：

- 与所选目标城相邻。
- 归当前势力所有。
- 未被 `0x080AA790` 阻塞。
- `0x080A8724` 兵力为正。
- 通过 `0x080D058C(0x20)`。

Python：

- `_source_candidates_0808f100`

### 编成和携带资源

局部实现：

- `0x080AFA4C -> 0x080C50D8`：COM 自动确认源城选择。
- `0x080B8E10`：COM unit-row formation surface。
- `0x0808F1D8`：携带资源初始化。

当前解码结果：金 0；源城有粮时粮 1；冲车 0；投石车 0。该资源 block 不消耗
ROM RNG。

### 非战争 COM 条件 surface

当前实际 caller 范围已闭合：

- `0x080109B0` 只由 `0x08011C14` 调用，命中城市分支后直接执行
  `0x080108DC`，不再需要生产执行开关。
- `0x08018798` 只由 `0x0801A0E4` 调用；live composite 到达
  `0x08018E96` epilogue 并继续城市循环。
- `0x080942D4` 两个 caller、完整资源/raw apply 和 selected-special
  `strategic_conscript_completed` 玩家可见事件均已执行。
- `0x0800DB3C` 两个 caller、`0xFF` callback 分支、mode sort、sentinel 截断和返回值
  已执行；`0x080AC954` 四个 caller 均使用 `0x080AC605`，mode `0/1` 分别执行
  降序/升序 comb-sort。
- `0x080C152C` 四个 caller 的 mode `0/1` 都逐行执行 43 城 `0x080C126C` 写回。
- `0x08012968` 只由 `0x0801A072` 调用；通过早期 gate 后要求 exact
  `0x0200E890`，执行全部 score write、sort 和逐城 `0x0801256C`，不接受预制结果。
- `0x08008B60` 已覆盖 `0x00..0x31` 两张 jump table、三个 direct mode 和越界零返回。

这些结论不把 prefix-only trace、未被实际 caller 使用的任意 callback 或通用硬件
presenter 误写成 gameplay 未闭合，也不代表独立事件和势力生命周期完成。

## 开放的战略 COM 边界

### 中立/空城正常路径边界

faithful `allow_war=True` 路径明确不使用旧 compatibility
`_decide_neutral_expansion` 逻辑。

`0x08092564` 的整部 ROM 直接 caller：

- `0x08012946`：普通 COM 调动链。
- `0x08015338`：玩家/命令/UI 移动族。
- `0x08092C3A`：玩家/命令/UI 移动族。

普通 COM 链 `0x0801256C -> 0x08012946 -> 0x08092564` 在
`0x0801265A/0x08012666` 比较 source/neighbor owner，不同即跳过，不能接收
中立城。

跨归属登用链 `0x08015E20 -> 0x0801621C -> 0x08010BA4` 的邻城选择器
`0x08010B08` 要求异 owner 且 `0x080ACA08(city) > 1`，因此排除空城；其成功
apply `0x0809ACA0` 的城市转属特例又要求同一 owned-officer 链的 selector count
等于一，在该调用点不可达。成功只迁移被登用武将，resolve 失败也不扣金或调用
apply，但仍给本城发起武将写行动标记并返回已处理。

`0x080AC004` 的七个 direct caller 已按事件族闭合：

- `0x0800997E`：`0x08009924(city, officer)` 在 owned-officer head 为
  `0xFFFF` 且 `0x080AA7C8(city) != 0` 时，以武将 owner 建立无主城 owner；
  其 17 个上层 caller 覆盖迁移、登用、俘虏、旗揚げ、战后、周期事件、剧本
  设置/读取和俘虏外交，不是独立 COM 占城命令。
- `0x08051FC2`：放浪势力旗揚げ。
- `0x080666DA/0x0806712E`：周期叛乱的立即独立与叛乱军胜利分支；失败分支逃亡，
  不改 owner。
- `0x0808B794`：`0x0200F450[5] == 1` 的 mode-3 攻方胜利占城；守方胜利不改
  owner，玩家与 COM 共用结算。
- `0x0809AD7E`：旧 `0x0100` 武将所在单驻将城的登用转属特例；在
  `0x08010BA4` COM 入口因驻将计数条件互斥而不可达。
- `0x080A0764`：劝告成功吞并目标势力的逐城 apply。

focused audit 固定 direct caller、上层 xref、参数 bridge、函数体哈希、叛乱文本和
公共 `0x080AC004` 状态差分。五个共享事件 apply 也已可执行：

- `0x08051F80` 沿 force live 武将链安置武将，消费并逐字段清空举旗 payload，只在
  成功支生成 `force_flag_raised`。
- `0x08066680/0x08066C54` 保持立即独立资格门和 100 次 shuffle；
  `0x08066D8C/0x080675AC` 保持叛乱战斗的胜利转属、失败逃亡和两段可见事件。
- `0x0809ACA0` 只在旧 `0x0100` 单驻将支生成城市转属事件。
- `0x080A0560` 逐城、逐 live 武将链执行；每名武将消费一次 `rand(20)`，忠诚写入为
  `u16(100-rand20-(isqrt(profile_distance*90)>>1))`，policy slot-0 清除按 ROM 压缩
  slot-1，最后转属城市并退场目标势力。它不会附带猜测的全表外交/贸易清理。

季度门在 `0x08062F52`，生产根 `0x08069A9C` 已按原生顺序接入
`0x0806632C` prepass、两种叛乱和十四个后续事件 helper。live `TurnManager` 不再执行
旧 SFC 月度事件 pass。一月门 `0x08062F5E -> 0x0806AA30` 也已按薪俸、人口、仕官计数、
登场、忠诚、民忠六段顺序接入；六剧本表、400 槽初始化、RNG、失败支和可见消息均有
ROM/focused audit。每月固定尾 `0x0807EFDC` 的徐庶/三顾茅庐、貂蝉、洛阳皇帝与反董卓
联合四组事件也已按显式选择、RNG 和状态写回接入。这些闭合不定义 best-neighbor claim
heuristic，也不闭合其余年度/月度事件或完整势力生命周期。

### `0x0808937C` 剧本随机初始化

`0x0808937C` 受 `0x02013500 bit 0x10` 控制，是 scenario random setup：初始化或
洗牌 runtime mapping，并在该 setup path 写随机关系和攻击槽。它不是 candidate
table，也不与 `0x08062260/0x0806202C` 合并成候选表任务。

`0x0808937C` 之外的 target planner caller、更新节奏、mask/filter 和 Python
长期矩阵和 `force+0x08/+0x09` 模拟器逐月差分均已按下节闭合。

特殊势力自动外交的公共状态桥已经闭合。ROM 在 `0x0800D05E/0x0800D060` 和
`0x0800D334/0x0800D336` 以普通 BL 同步调用 `0x0809DCCC(1)`，其特殊选择链继续到
`0x0809CB98 -> 0x0809CA70 -> 0x080C6478`；关系/同盟 apply 位于返回之后。自动进物在此
之前还有 `0x0800D028 -> 0x080A140C(0,0)`：返回零时由 `0x0800D034..0x0800D03C`
清 result-force 并直接返回，不进入共享 UI。runtime 因而先执行一次 wrapper prefix，只有
真正到达共享调用时才保存 wrapper scratch、使者、target、city buffer、planner 结果和
prefix 后 RNG token，并在缺少完整显式 selector/presenter/tail 输入时停止整个势力和月份。
部分输入只做副本预检，不会提前写关系或同盟；完整输入通过后消费 pre-shared trace 和原
packet，从暂停点继续而不重放 wrapper prefix、planner、候选或 RNG。`TurnManager` 与
`GameLoop` 都保存 force-order index，恢复前不推进月份。

### 目标规划与月度调度

当前已确认的调用链是：

```text
0x0807F4D4 -> 0x080635F0
  fresh: 0x08062EA0 -> 0x08064ECC -> 0x08062260(0x20, 0xFF)
       -> 0x08062F74 生成 0x02013507 势力表并执行 100 轮双随机交换
  resume(bit 0x20): 从 0x02013506 继续
  -> 0x0807F504 -> 0x0801A82C -> 0x0801A83E -> 0x0801A11C
```

`0x0801A11C` 对每个有效、非放浪且有本城的普通势力，先在 `0x0801A2AE`
调用一次 `0x0800FF0C`，随后经 `0x08019FA8 -> 0x0801A06E` 再调用一次。
特殊势力只到达外层调用；`0x02013500 bit 0x00020000` 的 UI 状态分支也可能在
嵌套调用前返回。所有完成和跳过分支在 `0x0801A4B8` 增加
`0x02013506`，索引指向 `0xFF` 后由 `0x0801A4E0` 清当前势力与 head work。

`0x0800DCEC` 只读取月度缓存 `0x020106A0`，不在每次 planner 调用时重新统计。
special force、缓存不大于 9、rank 大于首次 `rand(3)` 或第二次 `rand(arg)==0` 均返回
`1`，caller 继续 planner；只有 rank 不大于首轮且第二轮非零时返回 `0` 并提前结束。
rank 来自 runtime-A `+0x12` index 与 `0x08219A40` 表。RNG 使用完整 32 位 LCG，
返回 seed 的 bits 16..30；`rand(0)` 不推进。

`0x0806202C(mask, base_or_excluded_force, candidate)` 的参数方向和 mask 位已经
固定：`0x01` 选无效势力槽且跳过滤器，`0x02/0x10` 分别要求 base 到 candidate
同盟期限非零/为零，`0x08/0x20` 分别要求 candidate 放浪状态非零/为零，
`0x40` 要求 candidate 的 `0x080627F8(candidate, 0xFF)` 行扫描为零。所有
`0x08062260`、`0x0806212C` 和 `0x08062234` 直接 caller 的固定 mask 已进入 ROM
审计。

当前 Python 已按这一 cadence 执行外层/嵌套 planner、月度计数缓存、势力表洗牌、
resume index 和 sentinel epilogue。fixed-seed 六剧本 36 个月回归记录完整 slot
写入、消费、清理、载入同步和 RNG 请求序列：216 个月内 planner 4238 次、决策
2129 次、RNG 请求 436510 次，unexplained change、raw mismatch、stale slot 和
owned-officer chain issue 全部为 0，四项 fixture 为 4/4。模拟器差分也已通过；
仍不能据此宣称整个战略 COM 完成。

diagnostic 至少应记录：

- `_decide_war` call count。
- action 和 reason counter。
- 每个势力 target slot 的 first、last 和 unique value。
- selected slot、target force 和 target mode。
- candidate count 和 source-soldier gate。
- resolver score call 和 selected city。
- relation 和 alliance gate。

### 战争武将链与攻城转属 apply

战争发起、退却和结算不能只修改 `City.stationed_officers` 或 `Officer.city_id`：

```text
0x08097734 selected 5x3 scan
  mode 0    -> 0x08097808 -> 0x080097AC(source_city, officer)
  mode != 0 -> 0x08097822 -> 0x08009640(source_city, officer)

0x0805746C retreat-city / pursuit writeback
  -> 不插入战略 owned-officer 链
0x0805EA54 battle officer settlement
  -> 0x0805EC7C -> 0x08009924(city, officer)

attacker victory:
0x0808DC1C -> 0x0808B7C4
  -> 0x0805EE54 -> 0x080097AC，逐个清目标城旧武将链
0x0808DC20 -> 0x0808B6CC
  -> 0x0808B794 -> 0x080AC004(city, winner_force)
```

`0x080097AC` 同时清匹配的 city `+0x0C/+0x0E` 任官槽、runtime-A `0x0100`、
CITY policy slot、task kind 和相关 city flags；没有替补人选 fallback。攻城 owner
转移必须发生在战后武将 `0x08009924` 插入前，否则插入 helper 会从旧 live raw
city table 把旧 owner 重新物化。玩家和 COM 共用这套 settlement apply。

`0x0805EA54` 的完整 apply 已落地，不再由高层城市 projection 冒充：root-active
先清 occupancy 并把 runtime-B 坐标置 `FF/FF`，root-only carried 粮金回灌城市，
`0x0805E820` 将兵力按百人向下取整后写城市兵力/质量/兵装，root/member 分别由
`0x0805AA40/0x0805AC1C` 脱离 active/linked 链，再经 `0x08009924` 插入战略链、
`0x0805CD38` reset runtime-B、`0x0805C10C` 置 action-ended、`0x08041028` 扫描
地形。该函数不读 city owner；中立空城转属只由 `0x08009924 -> 0x080AC004`
完成，异 owner 非空城不自动转属。`0x0805EA54` 本体不改朝向、
target/hit/damage/contact、route-work 或 RNG；普通非空目标不改 `0x02013500`，
中立空城则由下游 `0x080AC004 -> 0x080C0F04` 写势力×城市可见性网格。位置、
current-city/current-battle work 与 init-work 会改变。

owned-officer 链的 object record 与 live central table 必须同步相同字段：city
`+0x02/+0x03` head、runtime-A `+0x00/+0x01` next 和 `+0x09` city lane。长期
fixture 每月检查循环、越界和跨城重复，六剧本初始与运行中问题均为 0。

## 战场架构

战略战争发起产生 battle packet，随后进入：

```text
resource/terrain load
  -> initial deployment
  -> scene/round loop
  -> unit selection
  -> movement or command
  -> action resolution
  -> status and battle-end checks
  -> strategic settlement
```

runtime 提供可玩的战场，包括地形、移动、攻击、计略、攻城/工程命令、撤退、
俘虏、归属结算和 save/resume。

## 已实现的战场区域

已实现并有回归覆盖：

- 地形 layer 加载和 20×11 地图表示。
- 攻守双方初始放置和 unit construction。
- route generation 和 movement validation。
- contact behavior 和移动触发效果。
- action/move availability state。
- 普通和特殊攻击命令。
- 计略和工程 command surface。
- 天气和风状态。
- persistent battle status。
- round progression 和即时 battle-end check。
- `0x0804CBD4` mode table/readiness 初始化，以及 `0x08023780` current-mode
  auto/delegated 候选排序、skip gate、两阶段调度和 action-end readiness 清零。
- 战略结算、俘虏和城市归属。
- 战斗显示文本和 unit label。
- modeled battle AI 的 tactical regression fixture。

这些事实证明 runtime 有用并提供安全网，但不能证明完整 GBA 战场 COM 对等。

## 开放的战场 COM 边界

### Dispatch 与单位顺序

已闭合的当前边界：

- `0x081E47D4` 提供 `[0,1,2,3,4,5,3,4,5,0,1,2]`，
  `0x0804CBD4` 按 group/side gate 输出 mode byte 并追加 `0xFF`。
- 接纳 mode 时沿 runtime-B `+0x0C` ring，以 `0x0805B6F8 -> 0x0805B070`
  初始化 linked-root readiness。
- `0x0805BD98` 先经 `0x0805A6B8 -> 0x0805A68C` 解析 linked root 及其
  runtime-B record，再测试 `+0x1A bit 0x08`；它不是 root identity predicate，后者是
  独立的 `0x0805A708`。因此 linked member 继承 root 的 active-head bit/readiness。
- `0x0805BDD0(root,value)` 对 bit `0x08` 执行精确 set/clear；`0x08047770` 在可见
  部署坐标写入后才置位。init-work projection 不提前置位，初始部署和 `出陣`
  materialize 只写可见 root。
- 初始部署 `0x080B7FAC` 的第二个五行循环只处理每行 root：
  `0x080B817C..0x080B81A6` 读取 `0x020220E8+0x28+row*2` 百人兵、乘 `100`
  截为 `u16`，再调用 `0x0805AD1C(root, troops)`。Python 主物化现同步每个可见
  root 的 runtime-B `+0x12` 中央表/object 镜像。若百人兵非零，
  `0x080B81C2..0x080B81EC` 还把 packet `+0x3F city_sanzoku` 写入 root `+0x14`，
  把 `+0x3E city_toboku` 写入 `+0x15`；readiness 与 unit 构造读取这两个 exact raw。
  零兵 root 和 linked member 保持第一轮 `0x0805CD38` 写入的质量零值，未部署预备武将
  不进入该写入。
- 同一个 row-root 尾部经 `0x0805CC94 -> 0x0805A924 -> 0x0805A8E0 ->
  0x080BB178` 插入 `0x020221FC` 首个空 real entry；col 1/2 linked member 不占
  init entry，fresh entry `+0x0A` 保持零，之后才由 `0x0804C818 -> 0x080BB660`
  按 readiness 激活。war launch 必须提供 caller-owned exact `0x280` raw，不能从
  图形 resource 或默认零表合成。
- fresh scenario 的 caller-owned raw 来自明确的开机生命周期：
  `0x080000C0 -> 0x0807F55C -> 0x0800020C` 以 DMA3 control `0x85010000`
  清空完整 `0x02000000..0x0203FFFF`。场景构造器显式物化该零块；normalize 对缺块
  保持空、对短块报错，保存态和运行中路径不得重放开机事件。
- 同一开机清零还提供 exact `0x0200F450` `0x1F8` current-battle-work backing raw。
  `0x080969F0` 在战争 wrapper 的 `0x08093456` caller 下只写 `+0x07=target_city`；
  fresh 非 blocked 入口 `0x0804AA38 -> 0x08047578` 按
  `rand(5), rand(6), rand(3)` 顺序写天气、风向、风态，置 `[5]/[6]=FF/FF`，缓存
  六个 mode 的 force head，清/rebuild 220 格 occupancy 并清尾部工作区。部署已经
  物化的 Python handoff 随后重放 `0x08047770 -> 0x0803E078` 占位写。bit `0x20`
  resume 保持 raw 且零 fresh RNG。blocked-city 在 `0x080476C0` 前执行
  `0x080414EC`，把 `0x0201A9A4 + city*0x64` 的 saved row 精确复制到
  `0x0200F3EC`；它不执行普通城 `rand(5)` 或 gate 计算，随后只消费
  `rand(6),rand(3)` 并由 `0x08047578` 按 mode ring 重建 occupancy。缺 saved table、
  短块或 raw 镜像分叉直接失败。
- `0x080474BC..0x08047538` 的 selected resource 解压到 `0x02030000`；
  `0x080BAEFC` 忽略 caller 传入的 `0x020221FC`，以
  `(4,0x280,0xA0,0x02030000)` 进入 VRAM 传输 helper。该 payload 与 init-work
  已在 runtime 和审计中分离。
- 胜负确定后的 lifecycle 由 `0x0804E304 -> 0x080BAE44(0x020221FC)` 清理：
  22 条 entry 经 `0x080BA914/0x080BA990` 清已确认字段，再清 sentinel 和 header，
  同步 `BattleState/GameState` raw/decoded 镜像。实现严格要求 exact init-work 与
  `0x0201CE48` scene state；连续战斗回归已确认不会再因上一场残留导致
  `0x080BB178` first-empty 表耗尽。
- `0x08040834(mode,0)` 候选按 `0x08023594` 分值经 `0x0800BEF4` 稳定降序；
  相等项保持 ring 原顺序。
- `0x08023780` 依次检查 readiness、linked-root active-head bit、`0x2000`、`0x0800`、
  player/delegated gate；pass1 只在 `0x08023708` 命中时尝试豪雨，pass2 调用
  `0x08023354`，并从其统一尾部清 readiness。
- `0x08022FA8` 根策略与五条 `_LAST_WAIT_CHANCE` 已在 wrapper-return 边界闭合。
  六段完整 body SHA、逐 call-site BL 和唯一 direct caller 均已固定；三颗 precheck
  严格按 `0x08022B60 -> 0x08022E78 -> 0x08022EE4` 短路。
  `0x0805C598` 只让 battle class `0/3` 进入 TOP/ZAKO，class `1/2/4/5`
  进入 SUP_OTHER；TOP/ZAKO 只比较 selected id 与 `0x0200EFBC`，不使用
  linked-root identity。current side 来自 exact current-work mode `+0x02`，raw 与
  decoded mode 分叉直接失败。
- ladder 失败语义现已区分：候选为空、gate 返回零或 command 明确返回失败才沿 ROM
  顺序继续；缺失 raw、非法返回类型和 Python 下层异常原样上抛，不被吞成下一命令或
  wait。没有敌军目标也仍进入 root，只有正常分支全部返回失败后才 action-end。
- `0x08027B3C` wait tail 已按 `0x0802542C -> 可选 0x080323C4 -> 必做
  0x0805B070(selected,0)` 接入。repair 前置失败零 RNG；single-opponent contact
  经 `0x0803DEA8 -> 0x0804D92C/0x0803EDA0` 判定；最终 readiness raw
  `+0x16=0` 同步 BattleUnit、officer record 和 full table。repair 成功不再追加伪 wait。
- `0x0804C818` 开头沿当前 mode ring 把 readiness 非零 unit 交给
  `0x080BB660`，随后由 `0x080BB7C8` 重建五个 aggregate halfword；pass1 天候
  命令和 `0x08023354` action-end 均经 `0x080BB714 -> 0x080BB7C8` 清 active 并
  重建 summary。
- `0x0804C818` active-summary 后的控制流已接入：`0x0805C5DC` 通过
  `0x08009070 -> 0x08006F48 -> 0x080615D0` 读取 owner force 对应的
  `0x0201351D+force` 人控 byte；非人控时按 `0x0200FD28` 和 raw chord
  `0x030C = L+R+Start+Select` 决定是否直接转 `0x08023780`。
- 全委任分支按 `0x0804C534` 遍历 mode ring；`0x0804C594` 先等待 A 释放，再对
  tick `0..300` 逐帧 poll，exact B 接受、exact A 拒绝，并在
  `59/119/179/239/299` 更新倒计时。`0x080B00D8(0x0201059C,0)` 非零后才沿
  ring 调 `0x0805BE58(unit,0)`。
- `0x0805BE20/0x0805BE58` 均先定位 linked root；Unicorn 差分确认 setter 只改
  root runtime-B `+0x1A bit 0x10`，不改 member record。Python 同步 decoded
  root、root battle-unit mirror、单 officer raw record 和 full runtime-B table raw。
- gate 要求调用者显式提供 raw input、confirm 返回以及已经解析的
  `0x0804C3FC/0x08023780` 返回；缺失或非法输入直接报错，不合成 UI 行为。
- 玩家 wrapper 内部的局部边界也已接入：`0x08040340` 精确区分 scan mode `0/1`；
  `0x0804C088` 执行 mode/readiness/delegated/status/current-cell gate 并写
  `0x0200FA3C`；`0x0804AF68` 在 confirm 后只清 current-mode non-delegated
  root readiness/active；`0x0804C3FC` 执行 global `0x7020` mask、cursor 外层和
  返回转换。
- `0x0804C200` selected-unit loop 已按主 chooser 的四组返回闭合：cancel、
  `1` 的 lazy save/load widget、`0x07D0..0x07D4` 的 direct C00C command code，
  以及 `0x0803E028 -> 0x0803DF98 -> 0x0804C088` cell activation。widget 返回
  只解释 save/load/retry；command code 不从 widget 返回猜测。
- `0x0804C00C` 已按五项 jump table 和返回桥接入；load-success 的
  `0x080BAEA0` 会同步清 `0x020221FC` header、22 entries 的已确认字段和 sentinel，
  并保留 entry `+0/+E`。C3FC 可直接执行 C200，再在 return `1` 时执行 BD8C；
  return `0` 时读取 live global bit，不再需要伪造整段下层返回。
- `0x0804BD8C` 已作为严格 context target bridge 接入：entry reject、chooser
  `0/非零/0xFFFF`、retry、empty move/gate、occupied resolver `0/1/2`、active
  clear/rebuild 和可执行 `0x0804AE20` 返回转换保持 ROM 顺序；未闭合下层的返回
  必须显式提供，AE20 则要求已物化且一致的 raw battle globals，缺失时直接报错。
- `0x0804BC54` occupied resolver 的控制流和参数桥已可执行：同 linked-root、
  opposite-side 7-entry menu、同 side 的 mode/action-ended/delegated/status gate、
  shared tail 与 friend-root rebind 均保持 ROM 顺序。BD8C 可选择隔离返回码或直接
  调用 BC54；executable 模式的 return `2` 由 BC54 自身写 `0x0200FA3C`，BD8C
  不重复写入。
- 同-root path 的 `0x08032EF0` 已作为 strict primary-menu dispatcher 接入：
  11-slot visibility、visible choice 到 raw command id 的映射、command `1` 的
  `0x08032B44` reject/rebuild 和固定 pointer dispatch 保持 ROM 顺序。cancel 的
  `0xFFFF` 与 handler `r0` 都会被 epilogue 的 saved LR 覆盖；唯一 caller 下三类
  退出均返回 `0x0804BC7F`。availability/UI input 仍显式。
- 表中的 11 个 primary 顶层 wrapper 已可执行：完整 body hash、BL 顺序、direct
  caller、nested table、native return 和 runtime-A/B、battle-global、current-city/
  current-battle work、init/route/unit/RNG 差分均有 fixture。`消火/寝返/修復/罵声`
  进入精确 apply shell，`情報/罠` 保持 presenter-only，`委任` 同步 runtime-B raw
  mirror；`計略/停戦/退却/出陣` 只在已证明的顶层控制边界内执行。
- `寝返り` 承诺破裂支已按 `0x08031CA8 -> 0x08031D1A..0x08031D3E`
  闭合：`0x08007144(target,0xFF)` 写 runtime-B `+0x01`，
  `0x08007B58(target,0x0100)` 清 `+0x08 bit 0x0100`，`0x08007D24(target,0)`
  对 `+0x08 mask 0x0070` 写零。此尾部不改 runtime-A owner、战略
  `force_id/city_id` 或战场 unit owner；manual 与 COM auto-targeted resolver 共用同一
  runtime-B object/中央表 strict apply。`0x08008F24/0x08008F4C/0x08007110`
  也分别改为读 runtime-B `+0x08 bit 0x0008`、`+0x08 bit 0x0100` 和 `+0x01`。
- `計略` raw slot 7 的 `0x08056340` 已接入：确认非零后进入玩家/COM 共用的
  `0x080562D4`。availability、天气、runtime-A bit 23 与 wait gate、caster tie、
  自身/同 side/敌 side 三段目标 RNG、零候选陈旧 scratch、兵力/粮/伤兵/
  runtime-B/action-end 写入和 saved-LR return 均由九段完整 ROM body、BL/caller 与
  focused raw diff 固定。COM `0x08027960` 在虚报之前先尝试该分支。
- enemy path 的 `0x0802C85C` 已作为 strict 7-slot dispatcher 接入：internal
  `0x0802C658`、target/selected 坐标分支、visible choice 到 raw slot、固定
  handler table 与 `0x080CBB3C = bx r3` 的 `r0/r1/r2/r3` 桥保持 ROM 顺序；
  count-zero、cancel 和 handler 三类退出均由 epilogue 返回 saved LR
  `0x0804BCD1`。BC54 与 2C85C 的两次 availability 独立显式。
- enemy raw slot 0 的 `0x08028CF1/0x08028CF0` `通常` handler 已接入：完整
  216-byte body、13 个 BL、七个 direct caller、table pointer、saved-LR return、
  严格 RNG 顺序和四种存亡分支均由 ROM/fixture 固定。它执行双方 runtime-B
  `+0x12` 互伤、归零 `+0x14/+0x15` 清理、linked-root `+0x16/+0x1A`
  action-end、linked member `+0x07` cost，并保持 runtime-A、battle global、位置、
  朝向和 route-work 不变；双方同时归零时先执行 target 击破分支。
- enemy raw slot `1..6` 的 `一斉/弩射/火矢/突撃/一騎/発石` 也已逐项接入：
  六段完整 body、`24/13/17/1/7/15` 个 BL、direct caller、saved-LR return 与
  `r0=selected/r1=target` 参数桥均有 ROM anchor。focused diff 覆盖一斉 count
  `0/1/>1`、四类伤害 action-end、火矢天气/marker、决斗接受/拒绝及 init summary；
  所有路径保持 route-work，不实现相邻命令或默认目标 fallback。
- 自动突击已按 `0x080267EC -> 0x08024934 -> 0x08023D2C -> 0x0802975C`
  接入。三个完整 body hash、BL/caller/literal、`EFFA/EFFC/EFFE/EFC8/FA42`
  scratch、strict-first 候选顺序、ratio clamp/head `3/2`、`12*trait` chance、
  `EFB6/EFB7/F450` 有符号回合门和全部零返回均有 focused ROM/raw fixture。
  wrapper 只决定是否 consume 并桥接显式 candidate，伤害、追击位移、cost、击破和
  action-end 继续由 `0x0802975C` 所有；玩家手动突击不运行 COM scorer，缺目标时
  原样拒绝，不选择默认敌军。
- `0x0804BC0C` 清 `0x0200FB0C/+0x0E` paired latch，`0x0804BD64` 只按
  selected linked-root action-ended bit 返回；完整 body hash、`0x0804C00C` 的 5 个、
  `0x0804C200` 的 20 个、`0x0804BC54` 的 17 个和 `0x0804BD8C` 的 30 个 Thumb
  BL 顺序，以及 focused raw diff 已进入 ROM-anchored audit。
- `0x0805C194` 的 linked-root `+0x16` 清零及 `+0x1A bit 0x80`、
  `0x0805B070` readiness raw mirror、`0x081E4790/0x081E4794` reason table 均有
  ROM body/table hash 和逐字节 fixture。`0x0805C614` 只读 shared battle-cell
  bitmap，不从 `fire_cells` 补值。
- direct/normal successful move 均在坐标 raw `+0x0A/+0x0B` 写回后进入
  `0x0805C194` action-end；route path 的剩余/消耗 readiness 单独记录，最终
  linked-root readiness 为零并置 `+0x1A bit 0x80`。
- `0x0803090C..0x08030F44` 完整 body、57 个 Thumb BL 和两个 direct caller 已固定。
  chooser overlay 与 normal executor 各调用一次 `0x0802E7E4`，每次严格消耗
  10 轮双 `rand(6)`；direct `0x08030194` executor 零 RNG。route score grid、route
  work、reverse-direction buffer 在执行后驻留而不清理，runtime-A 与朝向不变。
  `0x08027B3C` 的完整 caller 集仅属于 COM ladder，玩家普通链不存在独立待机 handler；
  空格移动统一由 `0x0805C194` 结束行动。
- `0x0802F7B4` 已按 `r0=selected/r1=mode/r2=id_list` 接入三条 target dispatch：
  mode `1` 直取首项、human 且 nondelegated 的六项 cursor chooser、以及兵力大于
  `1500` 后的 later-equal weakest 自动选择。496-byte body、13 个 BL、四个 direct
  caller、chooser 取消/重试、三条内部 return 和 normal-attack raw diff 都有 fixture；
  可选攻击确认或 target chooser 拒绝不会改选默认目标，移动外层仍结束动作。
- `0x0802BF6C -> 0x0802BDB4 -> 0x0802BB14` 已接入 BD8C gate path。side `0`、
  非门格、门值零、tag `0x0F` 和范围失败原样返回 `0`，不耗 RNG、不写状态；成功
  严格执行 ordinary normal/special-map、冲车或发石车公式，两次 RNG、门值/action-end/
  cost 写回和 mode `3/0` 开门 tails。三段主体、开门三段、BL、caller 和 raw diff
  均已固定。
- `0x0805AFA8` 的真实语义是 `runtime-B +0x15` 饱和减；`0x0805AFEC` 仅对
  非零兵力单位做 capped-to-100 加法。状态、落石和开门路径已改用相同语义，wrapper/
  下层 helper 的 ROM hash 与 runtime-B table 写入均有 focused fixture。
- `0x020221FC` raw block、BattleState/GameState mirror 和 decoded entry mirror
  同步写回；缺失 officer 依 ROM sentinel no-op，损坏长度或 mirror 分叉直接报错。
- runtime 已按 mode order 执行自动战斗和手动回合的敌方阶段，并保留每项输入、
  score、skip、selected officer 与 readiness 前后值。
- `0x0804C990 = TAIKI_KAIFUKU` 与 `0x0804CB40 = TAIKI_FIRE` 已接入每个
  turn-order mode entry。前者按 linked-member 数对未 action-ended current 的
  runtime-B `+0x17` 重复 capped `+5`，上限为 `100 - 5 * wound_bucket`；后者只在
  shared battle-cell bitmap 命中且未 action-ended 时执行 `+0x12/+0x14/+0x15`
  火格衰减及可选 side-local food 衰减。两函数的 `r0` 均为保存的 LR，不是业务
  返回值；raw mirrors 与零 RNG 消耗已有 ROM/hash/状态差分 fixture。side-local 金粮写入
  同时同步 `GameState/BattleState` 对同一 `0x0200F3EC` 的双镜像；current-mode 写入同样
  同步两份 `0x0200F450[2]`，不把 Python 镜像分叉解释为两个 ROM 状态。
- `0x0804AE20` 已按 ROM 短路顺序接入：先判 side 1/0 ruler-defeat，再保持已有
  `[5]`，再判 side 1/0 primary linked-root ring 是否为空，最后判非海战且 gate 为零。
  0x1F8/0x64 raw work、decoded alias、`0x081E3938` gate cap 和 fresh
  `0x08047578` 的 `[5]/[6]=0xFF` 初始化均严格物化；`0x0804A894` 只属于后期
  accepted-battle stage transition，不是首次 AE20 的 producer。AE20 只写 `[5]/[6]`，
  零 RNG、零 route-work。
  五个 direct caller 的返回转换已接入；selector `4` 不提前结算，继续保留
  `0x080506E4` 明确边界。
- `0x0805A528 -> 0x080CBB34` 的 raw command `27/28/29` 已接入
  `0x08059654/0x08059C64/0x0805A244` executable handler。21 段 ROM body、
  BL/caller、使者 10% gate 与空列表陈旧栈读取、三套概率、支付、selector
  `1/5/6`、结果字节、runtime-B/action-end、资源和延迟战略插城边界均有 focused
  raw diff；取消、拒绝、无城市、资源不足和缺失输入不走 fallback。
- `0x08058EE8 -> 0x08057008` 的 class-0 即时撤退已接入 executable handler。
  human/nondelegated 确认零写返回；接受后按 head-active 整 mode ring 或单 selected
  分流，执行 `0x0805C194` action-end，再由 `0x0805ECA4` 以 linked member 先、root
  后的顺序经 `0x0805EA54 -> 0x08009924` 结算到当前战斗城市。两段完整 body、
  BL/caller/saved-LR 与 runtime-A/B、城市、active/linked ring、occupancy、init-work、
  battle/global/route/位置/朝向/RNG 差分均已固定。
- `0x08058EE8 -> 0x0805815C -> 0x08057AA8` 的 class `1/2/3/4/5` 退却入口已接入。
  class `0` 由 `0x0805C558` 分到 `0x08057008`；其余 class 共用 `0x0805815C`。
  bit `0x20` 清零可执行人工选城或通用无城 group exit；无城下层按
  `0x08057A20 -> 0x0805E788 -> 0x08009040` live 结果选择 force-head/ordinary
  apply。bit `0x20` 非零另接入自动、已委任或有显式人工返回的当前 mode，以及该 mode
  清空后处理
  同侧 mode `1/2/4/5` non-primary support ring 的结果链；自动/委任与
  human/nondelegated city selector 均在声明范围内可执行。`0x08057A20` 后由
  `0x08058064 -> 0x08057F54` 按 side 写
  `[5]/[6]=01 02` 或 `00 02`。`0x08057D54/0x08057F54/0x08058064` 的完整 body、BL/caller、
  preselector tag、selector `0/1` 返回和 side `0/1` result bytes 均有
  ROM/Unicorn/raw-diff 证据。manual preselector 取消与接受后的 city selector 取消
  已用显式 UI 返回接入，均零 gameplay 写入。manual 选城后的 `0x0805746C` 已覆盖
  一至三项 linked chain：每项先保存 next，direct result/item mark 不调用 RNG 并清
  最终追击标志；active 评分路径按 pressure/chance 调 RNG；inactive `flag=0` 仍调用
  `rand(0)`，随后强制 mark `1` 并清标志。三项 mixed fixture 得到
  `marks=[1,0,1]` 和 RNG 参数 `[100,0]`，最后一个 item direct mark 清除较早成功的
  追击标志；`0x080572A0` 再按 index `2,1,0` 连续执行 member mark-1
  `0x0805EA54`、member mark-0 `0x0805E788 -> 0x0805E6D0`、root mark-1
  `0x0805EA54`。全部 runtime-A/B、active/linked/retired ring、城市链、occupancy、
  init-work、route、结果与 RNG 次序均有 raw diff；第四项在写入前严格拒绝。单 root
  chance `0/100` 仍分别固定 mark `0/1` 及 `0x0805E788/0x0805EA54`。最终追击标志
  非零的尾部还固定 `0x08057130` 粮草/raw city 转移、`0x0805C08C` supply bit 清零和
  `0x080571C8 -> 0x0805AD1C` runtime-B 兵力写回。
  `0x08058064` 的同 mode successor-root 在可证明范围内连续执行：首 root mark 可为
  `1`，也可在普通非势力首将、无 linked member 且仅余一 root 时为
  `0`；有城的后续 root 必须同 owner/class、自 root，自动 selector 只能由唯一候选或首个
  tag `0x0A` 稳定选中同 owner 城。后续 mark `1` 走 `0x0805EA54`；最后一颗无 linked
  member、非势力首将的 root 也可用 `[0,0,0]` mark 表走 terminal
  ordinary-root `0x0805E5AC/0x0805E618`。实现先从初始 RNG seed
  无副作用预演全部 linked scan，失败时恢复 seed 且零 gameplay 写；实际阶段每轮重新
  读取 mode head，首项 selector `r3=0`、后续 `r3=1`，连续执行 action-end、追击和
  `0x080572A0`。双 root fixture 固定 fresh-head `[successor,FFFF]`、两次 RNG、两次
  mark `1`、两次城市结算，最后才调用严格 `0x08057F54` 并写 `[5]/[6]=00 02`。
  terminal mark-0 fixture 的两次 `0x08071468` 参数为 `100/0`，首 root 结算、末 root
  action-end/ordinary exit 后仍写 `00 02`；非 terminal mark `0` 的唯一后继由
  `0x0805AA40` 变成 fresh head，direct bit `0x20` 非零时再由 `0x0805DBFC` 重建
  bit/init。末 root supply bit 按 `0x0805E2E0` 搬粮。`0x0805A924` 证明 active mode ring 按 battle class 而非 owner
  建链；different-owner terminal successor 的零候选路径已按
  `r3=1 -> 0x08057CB8 -> 0x08057A20 -> 0x0805E618` 执行，不 action-end、不 pursuit、
  不推进 RNG；supply 来源按该 successor 自身 class/side 解析。后续普通 root 无城且仅有一个
  后继时也按 `0x0805AA40` 前移；bit `0x20` 为零则 `0x0805DBFC` 早退。多 active
  后继的 manual index 已按每次 DBFC 提示逐项传入，选择后 `0x08058064` 从重排 ring
  重新读 fresh head。`0x08057944` dynamic metric 已按完整 body、两个
  `0x080A8724` call-site 和五个 direct caller 接入：候选没有 tag `0x0A` 时读取 live
  city raw `+0x16`，最后一个并列最大值胜出；单候选与首个 tag `0x0A` 在读取 metric
  前短路，比较分支才按 candidate compare、新 winner reload 的原生顺序延迟读取，
  `100/100` fixture 固定四次调用。`0x080580EE..0x08058112` 精确字节证明 selector
  成功后只清首轮 flag 并回到 fresh-head 读取，不存在 metric 专属终止 gate。父链预检
  不缓存目标；nonterminal dynamic root 必须 live mark `1`，下一颗 fresh root 独立
  重建候选表，可继续 dynamic，也可转唯一候选、首个 tag `0x0A` 或零候选。三 root
  consecutive-dynamic fixture 固定预检 `100/105 -> city 24`，
  首 root 后 `107/105 -> city 22`，第一 dynamic 结算后 `114/105 -> city 22`，最终
  `121/105`；fresh heads `[16,179,FFFF]`、`r3=[1,1]`、三次 RNG、结果 `00 02`
  和 route 不变均已固定。`0x08058BAC` class-0 current-root 桥复用同一 apply tail 并写
  `01 02`。mixed matrix 另固定 dynamic→tag `0x0A`、different-owner
  dynamic→single neutral、dynamic→terminal ordinary/force-head no-city 和
  dynamic→nonterminal ordinary no-city→terminal；无城项不 action-end、不 pursuit、
  不推进 RNG，neutral 项只经原生 settlement 转属。末 root supply 由父级原子预演后按
  `0x0805E2E0` 搬粮并完成原有退场/result，不能默认目标或退场。
  class `1/2/4/5` focused raw matrix 的 no-city 子矩阵已逐类覆盖 actor 为/不为
  所属势力首将；selected-city、support、取消与 supply 子矩阵使用 ordinary actor。
  全矩阵固定 runtime-B class、current-city mode head、
  `0x0803FF80` side、首轮/后续 `r3=0/1`、action-end、`0x080572A0`、support runner
  与 result `[5:7]`。ordinary no-city 清 readiness、位置、兵力和 source head，按 side
  插入 retired mode；force-head 由 `0x0805E42E/0x0805E530/0x0805E584/0x0805E590`
  的 class→head→side 链另写 side completion。人工 preselector/city selector 取消均零 gameplay 写入；supply bit
  `0x0040` 按 class/side 把来源 food 全量转给对侧并以 `9999` 封顶。no-city/cancel 不改变 runtime-A、city、
  battle global、RNG 或 route-work。
  tag `0x0F` 中立空城连续 fixture 选中 candidate `[24,25,26]` 的 city `24`，固定
  owner/head `0xFF/0xFFFF -> 7/187`、force-city 尾追加、`0x080C0F04` 可见性网格
  `+0x33C: 0 -> 5`，并按 neutral/index-2/mark-1/结算前 bit-`0x20` gate 执行
  `0x08057424 -> 0x0800947C`；新城头是势力首将，故两次 getter/predicate 后零写
  返回。`0x0800947C` 完整 body/BL/caller 和非首将城头的摘链、重挂、flag、官职槽
  替换深分支均有 fixture；runtime-A/B、battle/init/route/朝向/结果和一次 pursuit RNG
  已固定。
  即时撤退的异 owner 非空城 fixture 同时固定不调用 `0x0800997E`、owner 与双方
  force-city chain 不变。
- `0x08057AA8` 无可选退却城市时的 `0x08057A20(root) -> 0x0805E788` 通用分支
  已接入严格实现。`0x08057A20` 以 linked member 先、root 后的顺序调用
  `0x0805E788(actor, destination_mode, 0, 0)`；每项由 `0x08009040` 决定所属势力
  首将 `0x0805E3FC` 或 ordinary `0x0805E6D0` 下层。active/retired 链、runtime-B 清理、readiness、
  source-mode `+0x15` 饱和减 10、battle-init entry reset 与 `+0x178` sentinel、
  occupancy scene gate、side completion bit 和零 RNG/route 写入均有 ROM/Unicorn
  差分；正兵力 `0x0805E480` 与零兵力 `0x0805E4E4 -> 0x0805E2E0` 两支均已覆盖。
  runtime-B `+0x1A bit 0x0040` 资源分支已闭合；无城 caller 本身固定传 `(0,0)`。
- `0x0805E2E0` 的六个 direct caller、十五个 BL、`r0/r1/r2`、body hash 与最小
  Unicorn 差分已固定。bit 清零立即返回；置位时 `r2` 可先对 source/destination 的
  active、非零兵力 root 做 `B15 -2/+1`，随后 actor side 的全部 food 经
  `0x0803DAB0/0x0803DA58` 转到对侧、上限 `9999`，gold 零写且 bit 不在本函数清除。
  linked replacement 分支跳过 E2E0，由 `0x0805DD80 -> 0x0805C08C` 把 bit 转给
  replacement，food 当下不变。玩家可见消息指针为 `0x080E346C/0x080E3488`。
- `0x0805E788` 全 direct-caller 边界已严格接入：17 个 call site 只出现
  `(r2,r3)=(0,0)/(1,0)/(1,1)`；所有 nonzero `r2` 都是 `1`，只有决斗尾
  `0x0802B3A8` 传 `r3=1`。入口 outer B15 `-3/+2`、E2E0 inner `-2/+1`、
  DBFC `-10` 与 `r3=1 -> 0x0805D5C8` 的发生顺序均有 ROM/Unicorn/raw fixture。
  `0x0805D36C/0x0805D5C8` 已固定 `30000` cap、百人桶 B15/B14 加权和七兵科
  exact/special pass 顺序。普通非势力首将 root 在 runtime-B `+0x1A bit 0x0040`
  清零/置位范围内严格接入；无 linked member 时 mode-next 可为 `0xFFFF` 或已验证的 ordinary
  successor，有 linked member 时另接受正兵力且无 mode-next 的 visible replacement。
  `0x0805E788 -> 0x0805E6D0` 经 `0x0805A708` 区分 member/root，零兵进入
  `0x0805E5AC`，正兵进入 `0x0805E618`；active/ordinary-retired ring、runtime-B
  坐标/兵力/readiness/flags、init reset/sentinel、occupancy 以及不写 battle `+0x08`
  side-completion 均有 ROM/Unicorn/focused raw diff。`0x0805DBFC` 的完整 body、
  20 个 BL、五个 direct caller 和 raw diff 已固定：direct bit `0x20`
  为零时早退，但 `0x0805AA40` 已使 head 前移；bit 非零且 active count 恰为 `1`
  时保留 current head 而不读取 table[0]，再重建 selected bit、runtime-B `+0x08`
  与 init slot/active；bit 非零且 active root 多于一名的
  automatic/delegated 分支已按 `0x0805D8B4` 完整 `u16` 评分接入；
  manual/nondelegated 分支已按 `0x0805DC8E -> 0x080AF800` 接受显式
  `0x080AF594` 索引。flags `0x11` 生成 `0x00F5` input mask，B 被屏蔽并重试、
  A 确认当前索引；首项/中间项均从 `0x0805DCEE` 复用相同 bit/init apply tail。三 root fixture
  固定中间候选择优、摘链后插为 head、其余 root 相对顺序、伤病扣减、selected
  `+0x08 bit0x0400` 清零和 init active 重建；同分保留表中第一项，count `0`
  直接 selector 返回 `0xFFFF`，全程不调用 RNG。`0x0805746C` mark `0` 保持 action-end
  先于 apply，`0x08057A20` 无城分支不 action-end、不 pursuit、不推进 RNG。
  `0x08058064` 父循环按 `0x080580A4 -> 0x0803FE9C` 每轮读取 fresh head；三候选
  index `1` 后第二次两候选再取 index `1` 的顺序固定为 `middle,last,first,FFFF`。
  state-copy 与 commit 复用同一不可变输入 tuple，提示/RNG 序列相同；缺失或多余项零写失败。
  `0x0805D770/0x0805DAC4/0x0805DD80/0x080BFE8C` 的 body、BL、caller、零候选
  `0xFFFF`、automatic/delegated 双候选忠诚/统率选择、remaining member 重挂、
  replacement 字段复制与 `+0x17` 保留、active/retired head、inactive init entry 和
  occupancy 均有 Unicorn/raw fixture。manual 双候选另固定 `0x080BFAB8 ->
  0x080BFF08` 的 `1x2` mask `0x30C1`、无取消、显式 index `0/1` 到原链 member
  的映射和共同 `0x0805DD80` apply tail。replacement 后已有 mode successor 的
  `0x0805A924 -> 0x0805DBFC` 深支也已固定：普通 replacement 尾追加、势力首将/
  原 bit20 前插、active candidate 顺序、count-one inactive current head、
  automatic/manual 选择、既有 successor 或 replacement 的 bit/init 重建与最终
  fresh head 均有 ROM/Unicorn/raw fixture。`0x0200FDD8` 门也已闭合：
  `0x0805E050` 读取 u16，零值调用 `0x0805DBFC`，任意非零值跳到
  `0x0805E066`；唯一写入作用域为 `0x0805E3FC` 与 `0x0805EF18`，两者都在调用
  `0x0805DD80` 前写 `1`、返回前写 `0`，而 DD80 自身不写该全局。非零分支保持
  初次 `0x0805A924` ring，不扫描候选、不选择、不转 bit `0x20`、不做 DBFC init
  重建；显式 raw `1/0x1234` 与零值对照、runtime-A/B、init、occupancy、retired、
  RNG/route/global 差分均有 ROM/Unicorn/focused fixture。普通
  `0x0805E788 -> 0x0805E6D0` 自身不设置该值，Python 只以 caller-owned u16 输入
  暴露 raw 函数语义，不持久化或猜测来源。资源位与 direct caller 的 nonzero
  `r2/r3` 下层均已闭合；
  非空 ring 但零 active candidate 的下游已判定为原生错误
  状态：count==0 时 automatic `0x0805D8B4` 返回 `0xFFFF`，无守卫的 `0x0805DCEE`
  apply tail 经 `0x0805A68C`（`0x020159AC + officer*0x1C`）越界写（`0xFFFF`
  经 EWRAM 镜像落到表基址减 2），严格实现在真实首写前拒绝。
- 战斗伤害 caller 已共用同一严格 E788 apply：`0x08028CF0` target-first、
  `0x08029354` actor-first、`0x08029BD4` 每 helper 的 target/helper 顺序，以及
  弩射、火矢、発石、誤撃、落石的 target-zero tail 均按对侧 `0x0805BC24`
  class 传 `(1,0)`。击破时准确更新 active/retired ring、runtime-B、current-city/
  battle work、init、occupancy 和 map sweep，不再只置 Python shell flag。
  高层 `一騎` 结果桥也已严格接入：`0x0802B302` 只调用 `0x08046C14(first,second)`，
  `0x08046C5C` 是其他 caller 的 sibling wrapper。返回 `0xFFFF` 时不做退场 apply；
  否则胜者为第一名时败者取第二名，其余合法胜者取第一名。resolver 返回到 apply 之间
  没有兵力读取或零兵判断。败者 runtime-A low-nibble category 非 `7` 时调用
  `0x0805E788(loser,winner_class,1,1)`；category `7` 时先调
  `0x0805FB58(loser,winner)`，再由唯一 caller `0x0802B38C -> 0x0805F198`
  分派 ordinary root、linked member/root 和 force-head alternate 清理。
  `0x0805EED8` 最终清格上 occupancy、self-root readiness、坐标、兵力和质量并写
  category `7`，不插 ordinary retired ring、不调用 `0x08041028`。Python 只在提供
  显式原生 `winner_return_08046c14` 时提交该桥；底层 `0x08046AD8` 仍为 modeled，
  缺输入不从 Python 文本或 modeled winner 猜测。非 head ordinary root 已在
  direct-bit20 清零形态闭合。17 个 E788 direct caller、8 个 `0x0805BF08` writer、
  `0x080B7FAC -> 0x0805A924` producer 顺序与 `0x0804822C/0x08049100 ->
  0x08047FCC -> 0x08047770` 部署链证明 ordinary self-root 在稳定行动态带 direct bit
  `0x20` 时必为 mode-ring head；producer/deploy 暂态不能进入 `0x0804CD3C`。
  人工 non-head+bit20 在首写前严格拒绝，不实现 promotion 或 fallback。
- `0x08057F54` non-primary support runner 已按原生扫描顺序严格接入。
  side `1` focused fixture 固定 mode `4/5` head、active/inactive gate、每项先保存
  `0x0805A890(next)`、selector return ignored；有城走 action-end 后
  `0x0805746C -> 0x080572A0`，无城普通 root 走 `0x08057A20 -> 0x0805E788`。
  资源位由 copy preflight 与真实提交按同一结果执行。`0x0805815C/0x08058064`
  已在 primary 清空后调用该 strict runner，返回后才写 result bytes；非空 support
  形态先在 state copy 上按 primary→support→result 的完整顺序预演。mode-4 ordinary
  terminal root focused fixture 固定两颗 root 的退出与 `00 02` 结果，support supply
  bit `0x0040` fixture 固定 food `555/100 -> 0/655`、真实 primary/support/result，以及
  RNG 和 route 不变。
  human/nondelegated candidate 非空时逐提示消费显式 `0x080BF7D8` u8，栈参数 `(8,0)`，
  不调用 `0x080BF948` 或自动 `0x08057944 -> 0x080A8724`；`0xFF` 取消只令
  selector 返回 `0`，runner 仍沿 saved-next。
  candidate 为空不消费 picker。自动/委任候选先保留原生 id/tag 表，不预填 metric；
  单候选/tag-`0x0A` 路径不读 `0x080A8724`，metric 比较才从 live table 延迟读取。
  ordinary mark-0 多 active successor 另逐次消费 `0x080AF594` index，经共同
  `0x0805DCEE` tail 重排 head 后，runner 仍访问旧 saved-next。初始带两名 linked member
  的 fixture 固定 marks `[0,1,0]`：`0x080572A0` 先处理 member-2 mark-0、member-1
  mark-1，再处理 root mark-0；两个 member 均先经 `0x0805AC1C` 摘链，root apply 前
  live `+0x0E=0xFFFF`，故本 caller 不进入 `0x0805DAC4/0x080BFF08`，AF594 候选只来自
  root 原有同 mode successor ring。取消后继续、全取消零写、缺失输入零写及父级提示/RNG
  重放一致均有 fixture。resource-carry 已闭合，旧 broad city-id projection 不属于 faithful
  实现。
  同一 saved-next root 在 copy-preflight 时为 dynamic、实际 commit 时因前一 root apply
  改变城市归属而转为 single、首项 tag `0x0A` 或 no-city 的三条路径也已固定。
  `0x08058064` 每轮重新读 fresh head、实时 owner/lane/city/tag，不缓存预检 family；
  single/tag 分支零 metric 读取，无城分支零 action-end/pursuit/RNG。trial/commit family、
  目标、runtime-A/B、城市、结果、route-work 必须一致，多余 successor index 在真实首写前
  原子拒绝。
- `0x08009040` 已按 `0x08009000 -> 0x08006F48/0x080609B0` 固定为“输入武将是否
  等于所属势力 raw `+0x00` 首将”；它不是 linked-root 判定。战争/战略候选过滤和
  压力翻倍均使用这一语义。
- `0x08058EE8 -> 0x08058E28` 二级分派已按 selected battle class 和 runtime-B
  `+0x1A bit 0x20` 执行。`0x08058330` 菜单取消与无候选为零 gameplay 写入；菜单
  结果 `0` 执行 `0x0805B044 -> 0x0805C194 -> 0x0805ECA4`，准确发生 readiness
  清零、action-end、linked-root 战略结算和位置退出，facing、目标/命中/伤害/接触、
  route-work 与 RNG 不变。非零选择有候选进入已声明的 `0x0805815C`；`0x08058D70`
  的无候选与菜单取消为零写，菜单非零的 `0x0805899C` 待机武将子集路径已闭合。
  该路径按 `0x080583D0` human/nondelegated gate 消费人工 `0x080BF7D8` 或自动
  `0x08057944` 选城，并把 `0x080AF9BC` 的返回和 bitmap 分开处理；只对非零 bitmap
  条目执行 `0x080588EC` 的战略摘链、runtime-B 重置、追击和目标城插链。无显式 UI
  目标或 bitmap 时不默认城市、武将或分支。全军 `0x080585C0 -> 0x08058BAC` 的
  outer/shared/current-primary 桥也已闭合：
  `0x080BF948` 选中候选城市后，`0x080585C0` 只把它转成成功布尔值，既不写 battle work
  也不向 `0x08058BAC` 传参；shared tail 的待机、俘虏与 current-root selector 各自独立。
  focused raw diff 覆盖 BF948 取消、等待武将全表迁移、`0x080411FC` captive chain、
  actor `0xFFFF` 金粮搬运、current-root `0x08058064`、result bytes 与 RNG 原子预演。
  `0x0800A9E4(0x80)` 严格从城市 `+0x08` captive head 沿 runtime-A next 构表；空链时
  即使 Python 高层对象残留 `is_captured/city_id` 也必须返回空，不以对象扫描补候选。
  current-root 后的人控 non-primary support selector 使用独立有序输入序列；缺失或
  多余输入由父级复制预演在首写前拒绝。

仍需精确证明并接入：

- `0x0804B7F4` 出阵 editor/materialize 和其余 primary 下层结果本体；
  C200/C3FC/BD8C/BC54/32EF0/2C85C 连续控制桥、32EF0 的 11 个顶层 wrapper、
  落雷 raw slot 7 与 2C85C 七个 handler 已接入，不能据此宣称 primary 行动选择或
  战场 COM 已闭合。
- `0x080506E4` decisive continuation，以及 selector `4` 之后与 presenter、
  side-switch、round/battle end 的完整关系。

### Action-class 选择

根级优先级已经由 `0x08022FA8`、三颗 precheck 和五条 ladder 的完整 BL 顺序固定。
enemy-side `0x08026BA0` 也已闭合到 move/contact apply：根 target 只来自
`0x0200EFBE` 或明确 picker；`0x08023B54` 严格沿 `0x020106A8`、严格大于更新、
同分首项、零分不选；`0x080248E4/0x08024A5C/0x08024ACC`、siege-aware
`0x0802CB60`、`0x08025BC0 -> 0x08030F44` 与 friend-side `0x08026EC4` 已可执行。
后者严格区分 caller 参数 `0x0200EFBC` 与 selected 行动者 `0x0200FA3C`，覆盖
move-to-friend、gate/ranged、weak、charge、cooperative、candidate rebuild、move
consume、normal contact 和 siege return-zero；raw `0x08024ACC` 不包含仅属于
`0x08022B60` caller 的 `0x08009040` 势力首将压力翻倍。`0x08025F30` escape apply
也已闭合：它不读取 pressure target，而是无条件随机 row 0，首个通过 `0x080259EC`
的方向固定后续 atlas row，以 linked-root readiness 作为只读局部预算，最后把坐标与
返回值交给 `0x08030F44`。current-cell `0x080260CC` 也已闭合：calm 随机 row 0、
wind row 1..6、六候选全部扫描并只保留首个通过项；无候选返回入口 readiness 低字节，
只有该值为 `0xFF` 才继续 run-away；有候选时二次投影并调用 `0x08030F44`，下层返回零
再调用 `0x08026944(0)` 普通攻击分支。shared attack `0x08026944(flag)` 现已完整闭合：
先由 `0x080248E4` 从预构造 `0x020106A8` 取 candidate；flag-1 按
`0x0803F000 -> 0x0805B670 -> 0x08029784` 检查一斉，仅 helper count `<=1`
分支才经 `0x0803FF80 -> 0x080408F4` 重建对侧表；随后两次 siege probe 包围
`0x0804D658 -> 0x08025BC0` move-consume 和共同 `0x08028CF0` normal tail。无目标和
siege 零写返回 `0`；一斉、移动和 normal 返回 `1`。任何非零 movement return 都进入
normal tail，ROM 没有额外补救。focused raw matrix 已固定双方 runtime-B、RNG、位置、
route-work 和 action-end 的下层 ownership，wrapper 不清 route-work、不添加 fallback。
自动单挑也已沿同一候选表闭合：`0x08026A84` 先执行 EFB8、broken/mole、EFB0/EFBA
门，再由 `0x08024984` 写 EFFA/EFFC/EFFE 并把 `0x08023EC4` callback 交给
`0x08023B54`。scorer 按单将 flag、`chance(0x46)`、目标根兵力、目标平均武力与
actor 最大武力加 `rand(10)` 过滤，再以
`0x0802AA98 = u16(wait_ratio² + martial_ratio*160)` 返回三段 score band 内的值。
wrapper 的非相邻路径才调用 `chance(0x41)`；challenge 接受结果保持显式 UI 输入，
不从玩家/COM 身份或属性推断。玩家目标列表与自动 scorer 已分离，缺少 target 时不
自动 argmax。

远程攻击组也已闭合。`0x0802484C/0x08024898` 都先把 selected 写入 EFFA、把
`500` 写入 EFFC，再由 `0x0804E200` 按 ROM 固定表 `0x081E3780` 构造
`0x0200F450+0x1DA` 的 28-byte cell bitset，最后把 `0x08023C55/0x08023CC5`
callback 交给 `0x08023B54`。候选只来自预建 `0x020106A8`；弩兵分数为通过 cell gate
且兵力不少于 500 时的 `u16 troops`，发石为 `u16(troops+10)`，共同采用严格大于更新、
同分首项、零分不选。`0x080266E8` 的弩兵路径先执行 chance(30)：内部
`rand(100)<30` 时直接返回失败且不构 bitset，继续时再按 actor-only
`0x0802C31C` 分到普通弩射或火矢。`0x08026638` 发石路径没有该随机门，gate state
不大于 30 时先试 `0x08026294`，未消费才 picker→`0x0802C560`→`0x0802B620`；
海战拒绝和无目标均返回零，不改选 fallback。失败 picker 保留已经完成的 bitset 写，
但不 action-end、不清 route-work、不写 runtime-A/battle global；成功后的伤害、目标
runtime-B、readiness/bit-`0x80` 与 cost 均由三个原生 apply handler 所有。八个
`0x080266E8` direct caller、两个 wrapper、两个 picker、两个 scorer、cell predicate/
prepass 与 bitset helper 的完整 body/BL/callback-only 关系已由 ROM audit 固定；focused
matrix 同时证明远程失败会继续 `0x08026BA0` 的下一原生 subaction。

火计与 enemy-trick group 也已闭合。`0x08024EC8/0x08024454 -> 0x0802709C(mode)`
只扫预建 `0x020106A8`，mode-0 以 `intel < u8(0x46-step)` 拒绝，因此相等通过；随后按
calm 随机 row0 或 `wind+1` atlas 选择 direct target cell，只有 mode0 且 EFB0 足够时才走
front-of-enemy empty fallback。伪报、同士讨、落石、混乱、连环、挑衅严格按
`0x080251FC -> 0x08025028 -> 0x08025340 -> 0x080250C4 -> 0x08025160 ->
0x0802528C` 接在落雷之后。共用 `0x08024550/0x08024F50`、FD98/FDA8/FDB8 target
list、伪报独立双-head gate、混乱双零 terrain gate、挑衅 EFFC 覆盖和落石两层
`20 * rand(6)` 均已按 ROM 顺序执行。picker 原生失败 sentinel 继续下一项，首个成功
apply 短路；无目标不清 route-work、不写 runtime-A/B/global，也不生成默认计略。
`28` 段 ROM body SHA-256 与完整 root-priority/raw/RNG fixture 已进入
`battle_gameplay_audit.py`。

五个 precontact movement wrapper 已闭合：`0x080254C4/0x080255E8/0x08025738/
0x0802583C/0x08025968` 的 direct caller 均只在 `0x08026BA0`，对应 selector 为
`0x0802D2E4/0x0802D488/0x0802D6A0/0x0802D8A0/0x0802DAB4`。ROM audit 固定
row-major 候选、terrain/occupancy/battle-side/capability/height/projection gate、无目标返回、
严格 tie 和 RNG；成功统一交给 `0x08030F44`，失败不补攻击或待机。

仍需继续精确确定通用 reachable-cell/route-work 的其余生产消费与清理、撤退、
failed-action continuation、HCOM outer tail 和最终决战的上层 continuation。

### 移动与路线评分

`0x08025BC0` 接敌移动的 `0x370` body、22 个 BL、三个 direct caller、42-byte direction
atlas、terrain/readiness/occupancy gate、敌邻接数低者优先 → terrain score 高者优先 →
友邻接数低者优先 → `0x08071468(25)` tie-break，以及
`0x08030F44` route/apply 已闭合。`0x08025F30` 逃脱移动另固定 unconditional row-0
randomization、首方向 row freeze、`0x080259EC` 逐步成本/敌邻接 gate 和局部预算；成功
fixture 只由下层写 runtime-B 坐标、readiness、action-ended，并保留 route-work；
runtime-A 和 `0x02013500` 不变。`0x08025D94..0x08025DA8` 与
`0x08025E8A..0x08025E9C` 的比较 halfword 已进入 ROM audit；focused fixture 固定敌邻接
`1 -> 0` 选择和基线 `0` 时候选 `1` 拒绝。

五个 precontact selector 另已固定各自规则：`0x0802D488` 用 hex distance 加同 x 首个敌军
`troops//100` 的 u16 分数取严格最小，平分才 `chance(50)`；`0x0802D6A0` 保留 y=0 与
y!=0 的 terrain-F 非对称；`0x0802D8A0` 先筛 marker/capability 再 `rand(count)`；
`0x0802DAB4` 按目标地形选择 strict score range/height flag，拒绝格清 route `0`，接受格
覆盖 `2*score + rand(3)` 后按 row-major 严格最大值取首项。actor 当前占据格不从
occupancy 检查中豁免，若在底板内会被拒绝并清 route。最小 Unicorn 前后差分确认
score `10`、roll `2` 写 route `22`。

仍需精确重建的是总账中更广的 reachable-cell/route-work 生产、消费和 cleanup；不得把
这五个 wrapper 的局部闭合外推为全部移动/路线系统完成。

### 目标选择

`0x080248E4/0x08024A5C/0x08024ACC` 已固定 eligible list、整数评分、u16 宽度与
首个并列最大值。仍需精确重建：

- eligible target list。
- officer/unit ability filter。
- 兵力、士气、训练、状态、射程和地形输入。
- score arithmetic 和 integer width。
- tie 与 RNG 消耗。

### 撤退与 action failure

需要精确重建：

- 撤退资格和 trigger。
- 移动/计略失败是否消耗 action。
- ROM 明确存在时，action class 之间的 fallback。
- 没有合法行动时的待机行为。
- action 后的 battle-end timing。

不得插入项目自建 fallback 来让 COM 看起来活跃。

## 当前策略矩阵

源码工作区对剧本 0、上级难度、史实模式的当前证据：

| 策略 | 运行数 | 玩家君主统一 | Timeout | 平均月份 | 平均战斗数 |
|---|---:|---:|---:|---:|---:|
| `com_builtin` | 18 | 0 | 18 | 420.0 | 48.0 |
| `player_fast_unify` | 18 | 0 | 16 | 411.4 | 40.6 |

shared COM world 可以发起战争，但该结果不能作为战略模型完成或失败的验收。对
`com_builtin`，timeout、失败或被消灭只记录 outcome；只有与同初态、同 RNG 的 ROM
行为不一致才构成复刻失败。外部策略也在许多开局失败，且不得冒充 GBA COM。

## 闭合顺序

完整依赖顺序以 `docs/REMAINING_BOUNDARIES.md` 为准。本文件只说明战略和战场两个
子系统，不能用这里的局部顺序省略非战争 COM planner、玩家命令、战争结算、日志、
难度、UI/硬件、存档/RNG、音频和验证基础设施。

战场内部下一连续组是其余 reachable-cell/route-work 生产消费与清理、撤退、失败继续、
HCOM outer tail、决战 continuation 和 day/round/battle 结束时点。远程/发石、Q09、
shared attack、自动单挑、自动突击、火计、六个计略 picker 与五个 precontact movement
wrapper 已经闭合，不再重复调查。

Python target-slot 长期回归当前已完成六剧本 `216` 个月，五类
slot/raw/chain invariant 均为 `0`；模拟器相同初态、相同 RNG 的逐月差分也已通过。
季度根、一月年度根与每月固定尾工作组也已闭合。下一工作组只从总账领取其余年度/月度
事件、势力生命周期、玩家命令、战场 COM 或其他连续边界，不重复调查本节已经锁定的
target-slot/季度/一月/固定尾链。

每轮迭代都更新 `TASKS.md`，不要等全部项目结束后再写。
