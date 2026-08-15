# 新会话交接说明

本文档只描述当前可继续工作的状态，用于新的 Codex 会话或人工协作者接手。

## 仓库

- GitHub：`https://github.com/gymzatan/RotK-GBA-Decompilation`
- 分支：`main`
- 唯一工作目录：当前 Git clone 的仓库根目录；用 `git rev-parse --show-toplevel` 确认，
  不在仓库父目录或任何旧副本中开发。
- ROM fixture：协作者自行合法取得并放在仓库外，只读使用；需要时显式传入本地路径，
  不在文档、配置、提交或日志中保存私人绝对路径。
- 以 `origin/main` 当前 HEAD 为准。不要回到旧源码目录继续开发，也不要从旧目录
  批量复制文件。

开始前执行：

```powershell
git switch main
git pull --ff-only
git status --short --branch
git log -3 --oneline --decorate
```

必须确认工作树干净后才开始修改。

## 持续 goal

请建立并持续维护：

> 按整部 ROM 重建剩余边界总账，连续收口战略 COM、玩家命令、战争与战场、
> 玩家可见事件日志、难度、UI/硬件、存档/RNG、外部策略和最终验证；每轮迭代
> 更新任务清单、实现文档和实际验证结果，同时保持 GitHub 协作仓库干净可复现。

可玩、局部 smoke 通过或一条地址链闭合，都不等于整个战略 COM 或战场 COM 已完成。

## 开始前必须完整阅读

按顺序阅读：

1. `AGENTS.md`
2. `README.md`
3. `docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`
4. `PROJECT_STATUS.md`
5. `docs/REMAINING_BOUNDARIES.md`
6. `TASKS.md`
7. `HANDOFF.md`
8. `CONTRIBUTING.md`
9. `docs/ARCHITECTURE.md`
10. `docs/STRATEGY_AND_BATTLE_STATUS.md`
11. `docs/TESTING.md`
12. `docs/ROM_RESEARCH_GUIDE.md`
13. `docs/LOGGING_REQUIREMENTS.md`

`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md` 是 ROM 地址、字段、
公式、调用链和状态机的唯一技术事实源。其他 trace、探针和研究笔记只用于取证。

## 不可违反的规则

- 不实现未经明确设计和 ROM 证据支持的 fallback。
- 不猜测常数、概率、目标评分、候选顺序、tie-break 或 RNG 调用。
- 缺少精确 raw、下层返回或资源时直接报告，不生成默认值。
- 未确认任务相互独立前，不启动并行作业。
- 命令中不得使用 `nul`。
- 不提交 ROM、存档、模拟器状态、提取资产、缓存、诊断目录或私人路径。
- 不回滚其他人的改动。
- 手工修改文件使用 `apply_patch`。
- 每轮开始先更新 `TASKS.md`“当前迭代”；结束前写入实际验证、剩余边界和下一步。
- 子系统状态改变时同步更新 `PROJECT_STATUS.md`。
- 逆向结论或实现口径变化时同步更新唯一技术事实源和对应技术文档。
- 文档只保留当前状态，不写变更历史、版本号或数字优先级标签；协作文档尽量使用中文。
- `docs/REMAINING_BOUNDARIES.md` 是唯一剩余边界总账。任何工作开始前必须归入其中
  一个未勾选项；新发现先登记再实现，不得直接插入计划外闭合工作。
- 总账的十二个工作域与“全 ROM 覆盖与未知边界消除”构成封闭上位集合。当前为
  `92` 个开放、`35` 个已闭合验收项；未分类地址先作为覆盖审计的子项，只有证据证明
  分类错误时才先修正总账，不能临时增加总账之外的交付。
- 非测试源码的字面 pending/显式未实现基线为 `80` 个 marker、`39` 个 owner；owner 与
  父边界的完整映射在总账“源码开放面与总账归属”一节，新增未登记或过时映射会使
  `gba_post_boundary_audit.py` 失败。
- 连续处理有共同依赖的工作组，在工作组闭合时统一回归、更新文档和提交；不要为单个
  小 helper 反复打包。

## 当前闭合状态

### Battle raw provenance

`gba_battle_ai_regression.py` 已越过原来的 `0x020221FC` raw mirror 缺失边界。

确认的 ROM 事实：

- `0x080000C0 -> 0x0807F55C -> 0x0800020C` 用 DMA3 control `0x85010000`
  从栈上零字清空 `0x02000000..0x0203FFFF`，所以 fresh scenario 的
  `0x020221FC` 初始 `0x280` bytes 是有 ROM 证据的零块。
- `0x080474BC..0x08047538` 把选中的战场图形 resource 解压到 `0x02030000`。
- `0x08047530` 虽把 `0x020221FC` 传给 `0x080BAEFC`，但 callee 不读取该实参；
  它实际调用 `0x080013C8(4,0x280,0xA0,0x02030000)`，最终进入 VRAM DMA。
- `battle_template_payload` 因而只是图形 payload，不能作为 init-work 的前
  `0x280` bytes。
- post-battle `0x080BAE44` 清 header、sentinel 和 22 条 entry 的
  `+0x02/+0x04/+0x08/+0x0A`；scene active 时才同时清 `+0x0C`，始终保留
  `+0x00/+0x0E` 与其他未确认 bytes。
- runtime 已在胜负转换和战略 settlement 后、结果封包前执行
  `0x0804E304 -> 0x080BAE44`，严格读取 `0x0201CE48`，并同步 GameState/BattleState
  raw/decoded mirror；六剧本连续战斗不再耗尽 `0x080BB178` 表。
- load-success `0x080BAEA0` 无条件清 `+0x0C`。
- `0x080B7FAC` 为所有 row member 写 runtime-B linked-root/class，但只让每个 row
  root 经 `0x0805CC94 -> 0x0805A924 -> 0x0805A8E0 -> 0x080BB178` 插入
  init-work 首个空 real entry。linked member 不占 init entry。
- 同一第二轮把 packet 百人兵写入 root runtime-B `+0x12`；非零兵 root 还把 packet
  `+0x3F city_sanzoku` 写入 `+0x14`、`+0x3E city_toboku` 写入 `+0x15`。第一轮
  `0x0805CD38` 已清全 row 的三字段，所以零兵 root 和 linked member 保持质量零值。
- `0x080273A8` 援军出现时，`0x08027724` 写 root `+0x12`，
  `0x08027746..0x0802777E` 从当前城市 raw 读取 `sanzoku/toboku` 写 `+0x14/+0x15`；
  Python 在 readiness 与 unit 构造前同步 object/table 和投影。
- `0x080BB178` 不写 entry `+0x0A`；fresh root 保持 reset 后的零，之后由
  `0x0804C818 -> 0x080BB660` 按 readiness 激活。
- `0x080BAF68` 遍历 officer 非零 entry，不读取 `+0x0A`；唯一 caller 是
  `0x080BDBD0`。

当前实现：

- `rom_free_csv_runtime/battle_init.py`
  - `gba_battle_initialize_init_work_from_power_on_0800020c`
  - `gba_battle_clear_init_work_080bae44`
  - strict caller-owned `0x280` raw builder
  - packet row-root 首空插入链
  - 图形 resource 与 init-work 明确分离
- `rom_free_csv_runtime/commands.py`
  - war launch 只接受 `GameState.gba_last_battle_init_block_raw`
  - raw 缺失或长度不等于 `0x280` 时直接失败
- `rom_free_csv_runtime/scenario_data.py` 与 `normalize.py`
  - fresh scenario 显式执行开机 producer
  - normalize 对缺 raw 保持空，对非空短块直接失败，不会合成零块
- `rom_free_csv_runtime/battle_loop.py`
  - deployment metadata 枚举 officer 非零 entry，不再错误要求 `+0x0A != 0`
- `gba_battle_ai_regression.py`
  - scene-loop fixture 使用可辨识的非零 `0x280` 输入
  - 先执行 `0x080BAE44`，再执行双方 packet-root 插入链
  - 没有零表、当前单位或图形 payload fallback
- 根级 `gba_battle_init.py` 的 builder 转发到 canonical runtime 实现，避免平铺
  smoke 与 runtime 分叉。

`0x0200F450` current-battle-work 也已闭合到首个普通回合所需范围：

- 开机 DMA 全 EWRAM 清零显式提供初始 `0x1F8` raw；save/resume 保存该块。
- `0x08093456 -> 0x080969F0` 只写 `+0x07=target_city`。
- fresh 非 blocked 入口执行 `0x0804AA38 -> 0x080476C0 -> 0x08047578`，RNG
  顺序严格为 `rand(5), rand(6), rand(3)`；写天气、风向/风态、`FF/FF` 结果、
  六个 mode force-head cache、220 格 occupancy 和尾部清零。
- Python 的单位已经在该 reset 前物化，所以 fresh initializer 后重放
  `0x08047770 -> 0x0803E078` 主格/攻城兵器投影格占位写。
- bit `0x20` resume 不执行 fresh initializer，也不消费上述三次 RNG。
- fresh blocked-city 先由 `0x080AA790` 检查 city runtime `+0x56 & 0x0300`；
  `0x0100`、`0x0200`、`0x0300` 均进入 `0x080414EC`，从
  `0x0201A9A4 + city*0x64` 向 `0x0200F3EC` 精确复制 100 bytes。
- `0x080414EC` 通过 `0x0806AF2C` 使用 DMA3 control `0x80000032`，没有语义返回、
  不消费 RNG，也不写 current-battle、terrain、route、runtime-A/B、global 或 saved table。
  随后的 `0x08047578` 只消费 `rand(6),rand(3)`，按 mode ring 重建 occupancy，
  不重放普通 fresh 部署 overlay。
- Python 只接受 exact `43*0x64` saved city-work table；缺表、短块、越界 city id 或
  GameState/BattleState current-city raw 分叉时直接失败，不生成默认 saved row。
- `0x0804A894` 唯一直接 caller 是 `0x0804D29A`；它是后期 stage transition，
  不再被当作首个 `0x0804AE20` 前的 raw producer。
- current-battle raw 缺失、短块或 GameState/BattleState 分叉时直接失败；normalize、
  war launch、stage transition 和 result converter 均不补零。
- Q09 fixture 另显式重放已有直证的 `0x08047770 -> 0x0805BDD0` active-head apply，
  防止把未执行的部署写误判成 AI 空 ring；随后物化 `0x0803E8EC` bitmap，并同步写入
  exact current-city work `+0x46..+0x61`，将守方五个空邻格置位并保留唯一敌占接触格，
  使原生 `0x08025BC0` 无撤离候选后进入既有攻击尾。

对应 focused audit：

`audit_battle_init_work_provenance_080474bc_080bae44_080bb178` 与
`audit_battle_blocked_city_restore_080aa790_080414ec`

前者固定开机 DMA 清零 body hash、fresh scenario 初值、normalize 不补零、直接 caller、
非零 raw 写入范围、scene gate、首空 slot、root-only、fresh active、opaque bytes
保留和缺 raw 严格失败；后者固定五段 ROM body、16 个 restore caller、BL/literal/
saved-LR、blocked bit 组合、100-byte raw diff、两次 RNG 和无关 raw 零写。

## 一月年度根当前状态

`0x08062EA0` 的 live 一月顺序已经接入：先执行季度根 `0x08069A9C`，再执行
`0x0806AA30` 的六段年度链：

```text
0x08069AF4 -> 0x08069E2C -> 0x08069E94 ->
0x0806A790 -> 0x0806A920 -> 0x0806A9D4
```

- 已闭合薪俸不足/出奔、人口、仕官计数、隐藏与预定武将登场、忠诚和民忠。
- 六剧本登场表从 checked-in CSV 读取，ROM audit 逐字节固定；运行时不读取 ROM。
- scenario init 物化全部 400 个 runtime-A/B 槽；空槽保持 type `7`，不能退回只创建活跃
  武将的旧模型。
- 君主死亡统一经 `0x08066010 -> 0x0800A2F0` 先从城市链摘除，再调用
  `0x08065A9C` 继承，最后写 type `7`。不要恢复 force-head 直接跳到继承的旧路径。
- 每月固定尾 `0x08062F62 -> 0x0807EFDC` 已闭合：徐庶/三顾茅庐、貂蝉、洛阳皇帝与
  反董卓联合的选择、RNG、写回、失败支和 live 顺序均有 ROM/focused/长期回归。
  其余年度/月度事件仍开放。

## 下一项工作

下一轮不要直接挑一个零散 battle helper，也不要只按战场专项计划工作。先阅读
`docs/REMAINING_BOUNDARIES.md` 的全部十二个工作域、源码 owner 映射和全 ROM 覆盖门禁，
再从未勾选项领取有共同依赖的连续工作组。特殊势力自动外交、target-slot 模拟器差分、
完整消费/失败链、exact `0x1F8` current-battle work，以及非战争 COM 八个实际条件
surface 均已闭合。八项为 `0x080109B0/0x08018798/0x080942D4/0x0800DB3C/
0x080AC954/0x080C152C/0x08012968/0x08008B60`；不得恢复 helper 执行开关、预制排序
结果、默认 raw 表或未授权 callback fallback，也不得重复调查
`0x0801A3A2 -> 0x08019FA8 -> 0x08018798` 已执行链。

共享城市转属和玩家可见日志依赖的五个独立事件已经作为一个批次闭合：
`0x08051F80` 旗扬、`0x08066680/0x08066C54` 立即独立、
`0x08066D8C/0x080675AC` 叛乱战斗、`0x0809ACA0` 单驻将转属和
`0x080A0560` 劝告吞并。不要重复调查其 apply、忠诚公式、policy slot 压缩或事件身份。

完整季度事件根链 `0x08062F3C -> 0x08062F52 -> 0x08069A9C` 和一月年度根
`0x08062F5E -> 0x0806AA30` 已闭合：
`0x0806632C` prepass、两种叛乱和十四个后续 event helper 已作为一个顺序/RNG 整体
接入 live 月度路径，旧 SFC 月度 pass 已移除。玩家继承人/太守选择必须显式提供；不得
重新拆开、重复调查或恢复默认选择。

下一连续工作组必须从总账领取共享依赖组。就当前依赖顺序，优先选择其余年度/月度事件与
剩余势力生命周期，或按总账整组推进战场 COM 的移动撤退/outer tail；
不要把一个 helper 当作单独交付，也不要重查 `0x0807EFDC`。

五个 precontact movement wrapper 已闭合，不再重查。战场后续必须按总账中的通用
reachable-cell/route-work 生产消费与清理、撤退、失败继续、HCOM outer tail 和
`0x080506E4` 决战 continuation 作为连续工作组推进，不再以“一个 picker + 一次打包”作为
单轮交付。任何边界都不得恢复默认目标、默认攻击、wait-to-attack 或其他自建 fallback。

### 不要重查的战场边界

不要重做已经闭合的 `0x08022FA8` 根 action priority、`0x08026BA0` enemy-side
move/contact、`0x08026EC4` friend-side wrapper、`0x08023B54`、
`0x080248E4/0x08024A5C/0x08024ACC`、`0x080260CC`、`0x08026944(flag=0/1)`、
`0x08026A84/0x08024984/0x08023EC4/0x0802AA98`、
`0x080267EC/0x08024934/0x08023D2C/0x0802975C`、远程/发石、火计、六计略
picker 与 `0x08027960`、五个 precontact movement wrapper
`0x080254C4/0x080255E8/0x08025738/0x0802583C/0x08025968` 及其
`0x0802D2E4/0x0802D488/0x0802D6A0/0x0802D8A0/0x0802DAB4` selector、E788、决斗结果桥
或 DBFC 下层；也不要恢复最近敌军、固定一步、hex-distance 目标替代或普通攻击 fallback。

当前已闭合的相邻边界：

- `0x08058EE8` 在 current-city work `+0x10 != 0` 时先调用
  `0x0805C558(selected,0)`；只有 class `0` 转 `0x08057008`，class `1/2/3/4/5`
  均从 `0x08058F1E` 调 `0x0805815C`。`0x0805815C` 本体没有 class-3 gate。
- `0x0805815C` bit `0x20` 清零直接调用 `0x08057AA8(...,r3=0)`；bit 非零先以
  `0x0805BC24 -> 0x0803FE9C` 取所选 class head，再进入人工 preselector 或
  `0x08058064`。`0x08058064` 每轮用 fresh `0x0803FE9C(class)` head；首项 `r3=0`，
  后续 `r3=1`。
- 无城 `0x08057A20` 先用 `0x0805BD18 -> 0x0805BC24 -> 0x0803FF80` 求 side，
  按 runtime-B `+0x0E` 保存的 linked 顺序 member-first/root-last 调
  `0x0805E788(actor,destination,0,0)`；`0x0805E788` 内部才用 `0x08009040` 分派
  force-head `0x0805E3FC` 或 ordinary `0x0805E6D0`。Python 已用通用 bridge 复刻，
  不再把 class `3` 或 no-city 一律解释为 force head。
- class `1/2/4/5` raw matrix 的 no-city 子矩阵已逐类覆盖 actor 为/不为所属势力首将；
  selected-city、support、取消与 supply 子矩阵使用 ordinary actor。全矩阵固定
  runtime-B `+0x1A`、对应 `0x0200F3EC + class*2` head、side、retired destination、readiness/位置/兵力清理、
  首轮/后续 `r3`、`0x080572A0`、同侧 support 和结果：class `1/2` 为 side `0`、
  destination `3`、`[5:7]=01 02`；class `4/5` 为 side `1`、destination `0`、
  `[5:7]=00 02`。force-head 下层另由
  `0x0805E42E/0x0805E530/0x0805E584/0x0805E590` 证明按 live class 取 head、side
  并写 completion bit。
- 四类人工 preselector `0xFF` 与 city selector `0xFF` 均零 gameplay 写入；四类
  selected-city 逐项经过 action-end、`0x0805746C -> 0x080572A0` 和 result writer；
  四类 supply bit `0x0040` 都按 class/side 进入 `0x0805E2E0`，来源 food 全清、对侧
  cap `9999`。
- `0x08057F54` 仍按 mode `0..5` 扫描、跳过 `0/3`，对同 side active root 先保存
  runtime-B `+0x0C` next 再调 `0x08057AA8(...,r3=1)`，忽略 selector return；
  primary/current mode 完成后才运行 support，runner 返回后才写 result。
- 连续 dynamic suffix 已接入：preflight 只验证结构，不缓存 target；每颗后继从 fresh
  head 重新读取 live city raw `+0x16`。已验证三 root 的 fresh heads
  `[16,179,FFFF]` 与 metric `100/105 -> 107/105 -> 114/105 -> 121/105`。
- 每颗 fresh root 独立选择 selector family。focused matrix 已覆盖 dynamic→tag
  `0x0A`、different-owner dynamic→single neutral、dynamic→terminal ordinary/
  force-head no-city、dynamic→nonterminal ordinary no-city→terminal；中立目标只经
  原生 settlement 转属，无城项不 action-end、不 pursuit、不推进 RNG。末 root
  supply bit 按对应 class/side 搬粮，父级预演与提交保持同一 RNG/route 结果。
- `0x0805DAC4 -> 0x0805DD80` 在 `0x0200FDD8=0` 的唯一/自动/人工 replacement、
  replacement 后已有 mode successor 的 `0x0805A924 -> 0x0805DBFC` 深支已经闭合。
  FDD8 非零门也已闭合。代码区仅有五个 literal-load 引用：`0x0805E050` 读取，
  `0x0805E41E/0x0805E594` 和 `0x0805EF2A/0x0805F030` 分别在
  `0x0805E3FC/0x0805EF18` 中形成 `1 -> 0` 作用域；两个 owner 的唯一 caller 为
  `0x0805E7F6/0x0805F1F2`。最小 Unicorn 固定 raw `0/1/0x1234` 的 DBFC 调用数
  `1/0/0` 且 DD80 不写 FDD8。非零时保持初次 A924 ring，不扫描候选、不选择、
  不转 bit `0x20`、不做 DBFC init 重建；outgoing 仍由外层 E080 退场。
  ordinary `0x0805E788 -> 0x0805E6D0` 自身不设置 FDD8，Python 仅以显式 u16
  表达预置 raw 的函数语义，不持久化或猜测来源。
- `0x0805C0DC(actor) -> 0x0805E2E0` resource-carry 已闭合。body SHA-256 为
  `4cdc7fb01e3de269dde351f32f4386470ec89c7544d0b6a6dac5d7959d73e63e`，direct caller
  为 `E4B0/E4F0/E60C/E698/EFC4/F07A`。bit 清零立即返回；置位且 `r2!=0` 时先对
  source/destination active、非零兵力 root 的 B15 做 `-2/+1`，再把 actor side 全部
  food 转给对侧并 cap `9999`；gold、RNG、route 零写，bit 不在 E2E0 清除。linked
  replacement 分支不调用 E2E0，而由 `0x0805DD80 -> 0x0805C08C` 把 bit 转给
  replacement，food 当下不变。消息指针为 `0x080E346C/0x080E3488`。

- `0x0805E788..0x0805E820` body SHA-256 为
  `48bd88f1a330a1cf32d8dd41e3d42d593b4e5504b6d57633eda13dc579b6bc89`；17 个 direct
  call site 只传 `(r2,r3)=(0,0)/(1,0)/(1,1)`。所有 nonzero `r2=1`，只有
  `0x0802B3A8` 传 `r3=1`。outer `DBA4/DBD0 -3/+2`、E2E0 inner `-2/+1`、
  DBFC `-10` 的顺序已分开实现；DBA4 对零兵 source 仍减，DBD0 对零兵 destination
  跳过。`0x0805D36C/0x0805D5C8` 已固定 `30000` cap、百人桶 B15/B14 加权、兵科
  exact/special pass 和零 RNG。
- 通常、突撃、一斉、弩射、火矢、発石、誤撃、落石的击破分支已调用统一严格 E788
  apply，按各 caller 原生 target/actor 检查顺序和对侧 class 更新 active/retired ring、
  runtime-B、current work、init、occupancy 和 map sweep。普通 non-head root 的
  direct-bit20 清零摘链已验证。17 个 E788 direct caller 的 actor 来源、8 个
  `0x0805BF08` direct writer，以及 `0x080B7FAC -> 0x0805A924`、
  `0x0804822C/0x08049100 -> 0x08047FCC -> 0x08047770` 的部署时序共同证明：
  ordinary self-root 在稳定行动态带 direct bit `0x20` 时必为 mode-ring head。
  producer/deploy 暂态不能进入 `0x0804CD3C`；人工 non-head+bit20 在首写前严格拒绝，
  不实现 promotion 或 fallback。
- 高层决斗结果桥已闭合。`0x0802B302` 只调用 `0x08046C14(first,second)`；
  `0x08046C5C` 是其他路径的 sibling wrapper。native 返回 `0xFFFF` 时零退场写；
  否则按“胜者为第一名则败者为第二名，否则败者为第一名”取败者，返回到 apply 之间
  没有兵力读取或零兵判断。败者 runtime-A category 非 `7` 时调用
  `0x0805E788(loser,winner_class,1,1)`；category `7` 时经
  `0x0805FB58 -> 0x0805F198` alternate 链处理 ordinary root、linked member/root
  或 force-head，最终清坐标/兵力/质量、按 scene 清 occupancy、清 self-root readiness
  并写 category `7`，不插 ordinary retired ring、不调用 `0x08041028`。
- Python 的 `gba_battle_duel_result_apply_0802b300` 必须取得显式原生
  `winner_return_08046c14` 和两个 scene word；底层 `0x08046AD8` 仍是 modeled 计算，
  dispatcher 缺原生胜者时只记录 post-resolver apply 待输入，不从文本、武力或 modeled
  winner 猜测退场。category-7 手动继任或 force-head 后续需要各自显式 selector/followup。
- `0x0804D17C -> 0x080B1ED4(...,1)` 物化 battle scene globals
  `0x0201CE48/0x0201CE70=1/1`；E788 不再读取缺失默认值。初始部署与 appear-bushou
  同步 runtime-B XY/linked-root/mode-next、central table 和 `0x0200F3EC` raw head；
  active ring resolver 从 raw head 遍历，不把 retired unit 按旧 class 误算为 active head。
- `0x08022FA8` 与五条 `_LAST_WAIT_CHANCE` 的六段完整 body、逐 BL 和唯一 direct
  caller 已进入 ROM audit。三颗 precheck 按 `22B60 -> 22E78 -> 22EE4` 短路；
  `0x0805C598` 只让 battle class `0/3` 进入 TOP/ZAKO，class `1/2/4/5`
  进入 SUP_OTHER；TOP/ZAKO 只比较 selected 与 scratch `0x0200EFBC`，不能再用
  linked-root identity。正常候选/gate/command 返回失败才继续，缺 raw、非法返回或
  Python 异常直接上抛。没有敌军目标也必须进入 root，正常穷尽后才 action-end。
- `0x08027B3C` 已按 `0x0802542C -> 可选 0x080323C4 -> 必做
  0x0805B070(selected,0)` 接入。repair gate 前置失败零 RNG；single-opponent contact
  使用 `0x0803DEA8 -> 0x0804D92C/0x0803EDA0`。最终 linked-root readiness
  同步 BattleUnit、officer raw record 与 full table `+0x16=0`；修门成功不追加 wait。
- `0x08023B54` 已按 `0x020106A8` 预构造顺序执行 callback；score 全量累加并 cap
  `0xEA60`，严格 `>` 更新，首个并列最大值胜出，零分不选。`0x080248E4` 的 signed
  quotient、`0x08024A5C` 的 u16 `3*EFB8` 和 `0x08024ACC` 的 nearby pressure 均已接入。
- `0x0802CB60` 已按衝車/発石車投影方向 `2/6` 取最小 relation；根 runner 只接受
  `0x0200EFBE` 的 opposite-primary，不再用 nearest-enemy。目标缺失或未物化直接失败。
- `0x08025BC0` 已按 `0x0200EFD1 + wanted_dir*6` 扫六个方向，固定 terrain table、
  cavalry terrain-5 reject、readiness、enemy/terrain/friend/RNG 比较并调用 `0x08030F44`。
  成功 fixture 写 runtime-B `+0x0A/+0x0B/+0x16/+0x1A`，runtime-A/global 不变；
  route-score/reverse-dir work 保留且没有 cleanup。
- `0x0805C470(officer)` 已纠正为当前武将所在格的 terrain-low getter，不是兵科 getter；
  gameplay 与 UI 落石 fixture 均通过写当前格 terrain-low 表达条件，不再伪造兵科 `0x0A`。
- `0x08026BA0` 已接入 entry ranged、発石車 move、direct move、四个 pre-contact move、
  gate、二次 ranged、weak picker/wait、charge、cooperative、candidate rebuild、
  `0x08025BC0` 与 `0x08028CF0` 的原生顺序。无 weak target 进入 wait；siege 在 rebuild 后
  返回零；move selector 返回零表示动作已由移动消费，返回 `0xFF` 才进入 normal contact。
- `0x08026EC4` 已由 `_try_battle_ai_friend_mirrored_08026ec4` 执行：六个 caller 的唯一
  实参都是 `0x0200EFBC`，只用于 friend pressure/move 坐标；selected `0x0200FA3C`
  执行 move/contact、gate/ranged、weak、charge、cooperative、candidate rebuild、
  `0x08025BC0` 或 `0x08028CF0`。raw `0x08024ACC` 不执行 caller-owned 的
  `0x08022B60 -> 0x08009040` 势力首将压力翻倍。十一条消费/失败出口与 siege
  return-zero 均有 focused matrix；真实 no-target wait 只清 selected linked-root
  runtime-B `+0x16`。
- `0x08025F30` 已执行原生 escape route：`0x08023A4C` 无条件随机 row 0，首个
  `0x080259EC` 通过方向固定后续 atlas row，linked-root readiness 只作为栈内预算，
  最后把坐标与返回原样交给 `0x08030F44`。旧 `_best_step_away_from`、压力目标距离评分
  和 readiness refresh 已删除。完整 `0x19C/0x1D4` body、BL、callers/literal、所有
  step reject、早停/无路线/下层失败与 raw/route-work 差分均有 focused fixture。
- `0x080260CC` 已执行原生 current-cell relocation：完整 `0x1C8` body、14 个 BL、
  唯一 caller 与九个 literal 已固定；calm 随机 row 0、wind row 1..6，扫描全部六项并
  只保存首个通过项。无候选返回入口 readiness 低字节；有候选二次投影后调用
  `0x08030F44`，executor 返回零才调用 `0x08026944(0)`，最终返回 `0`。
- `0x08026944(flag)` shared attack 已执行原生完整分流：`0x140` body、14 个 BL、四个
  direct caller 和十个 literal 已锁定；flag-1 依次执行一斉 gate、仅 helper `<=1` 的
  opposite candidate rebuild、双 siege probe、`0x0804D658 -> 0x08025BC0` movement
  与共同 `0x08028CF0` normal tail。flag-0 直接进入共同 tail。任何非零 movement return
  都进入 normal；无目标/siege 返回 `0`，一斉/移动/normal 返回 `1`。真实 raw fixture
  固定 movement、normal、一斉各自下层的 runtime-B、route、damage、RNG 与 action-end
  ownership；wrapper 没有 generic cooperative fallback 或 route cleanup。
- `0x0802484C/0x08024898 -> 0x08026638/0x080266E8` 远程攻击组已闭合：两个
  picker/scorer、两个 wrapper、`0x0804E00C/0x0804E200` 与 bitset helper 的完整
  body/BL/direct caller/callback-only 关系均进入 ROM audit。prepass 直接读取
  `0x081E3780`，按 y/x 顺序写 current-battle work `+0x1DA` 的 28 bytes；候选只来自
  `0x020106A8`。弩兵兵力不足 500 或 cell bit 为零时得零分，发石为
  `u16(troops+10)`；共同严格首个最大值。弩兵在 prepass 前以 `rand(100)<30` 返回失败，
  发石没有该门且先试 gate assault。无目标、海战发石或 availability reject 均不
  fallback、不 action-end、不清 route-work；成功 apply 自己拥有伤害、runtime-B、
  readiness/bit-`0x80`、cost 与后续 RNG。focused matrix 还固定失败后继续
  `0x08026BA0` 下一 subaction。
- 火计与 enemy-trick group 已闭合：`0x08024EC8/0x08024454 -> 0x0802709C(mode)`、
  `0x080251FC/0x08025028/0x08025340/0x080250C4/0x08025160/0x0802528C` 和
  `0x08027960` 已直接接入。六个 unit picker 只扫预建 `0x020106A8`，落石只扫
  `0x08053E04` direction scratch；失败 sentinel 继续下一项，首个成功 apply 短路。
  `0x08053224` propagated list、`0x08052D90` 双零 gate、`0x08056388` 独立双 head、
  `0x0805CB4C/0x080564B0` owner/target gate、挑衅 EFFC 覆盖与 callback 零 RNG 已固定。
  落石 picker/downhill builder 各消费 `20 * rand(6)`，`0x080549A0` 复用 availability
  scratch 而不重新构表。focused audit 固定 `28` 段 ROM body hash、火计相等阈值和
  direct apply、全部优先级及无目标 runtime-A/B/global/route 零写；旧 generic
  target-builder/entry-gate 代替物已删除。
- 五个 precontact movement wrapper 已闭合：共同候选表按 `y=0..10/x=0..19` 扫描
  `0x081E3780` 的零 halfword；各 selector 的 terrain、battle-side、capability、height、
  projection、strict range、tie 与 RNG 均按 ROM 执行。`0x0802DAB4` 对拒绝格清零，接受格
  覆盖 `2*score + rand(3)`，再按 row-major strict-max 取首项；Unicorn raw diff 固定
  `(3,4)` 的 `score=10/rand=2 -> route=22`。五个 wrapper 都只把成功坐标交给共享
  `0x08030F44`，失败返回 `0`，不拥有 runtime-A/B、battle global、readiness/action-end
  写回，也不补普通攻击或待机。
- `0x08026A84` 自动单挑 wrapper 及 `0x08024984 -> 0x08023EC4 -> 0x0802AA98`
  候选/评分链已闭合：四段完整 body hash、BL 顺序、direct caller/callback literal、
  门槛、linked-root 归一、区间评分、距离关系与两个可达 RNG 点已固定。
  `0x0802AA98` 精确为两个 `0x08071278` 比例的
  `wait_ratio² + martial_ratio * 160`；选定后必须显式提供
  `0x0802B3B8` 挑战/结果桥输入，拒绝挑战仍消耗该 action，不存在默认目标或默认结果。
- `0x080267EC` 自动突击 wrapper 及 `0x08024934 -> 0x08023D2C` 候选/评分链已闭合：
  scorer/picker/wrapper 三段完整 body hash、18 个 BL、caller/callback/literal、
  EFFA/EFFC/EFFE/EFC8/FA42、strict-first/zero-no-select、ratio clamp/head `3/2`、
  `12*trait` chance 与 `EFB6/EFB7/F450` 有符号回合门均已固定。consume 后只桥接
  `FA3C/candidate` 到既有 `0x0802975C`；下层拥有伤害、追击位移、cost、击破与
  action-end。手动突击缺显式 target 时零 RNG、零状态变化返回，不生成默认目标。
- `0x08025BC0` 的 `0x370` body、22 个 BL、三个 direct caller 与比较指令已锁定：
  `0x08025D94..0x08025DA8` 对敌邻接数取更低值，`0x08025E8A..0x08025E9C` 对同分
  友邻接数也取更低值。focused fixture 固定敌邻接 `1 -> 0` 选中、基线 `0` 时候选
  `1` 拒绝，以及既有 runtime/route/action-end 差分。

下一轮调查顺序：

1. 八个非战争条件 surface 已闭合，不再重查；prefix-only diagnostic 和实际 caller
   未使用的 callback 拒绝不构成新工作包。
2. 五个城市转属事件已闭合，不再重做 apply、RNG、policy slot 或局部日志。
3. `0x0806632C/0x08069A9C/0x0806AA30/0x0807EFDC`、远程/发石、火计、六个计略
   picker 与五个 precontact movement wrapper 已闭合，不再重查。战场 COM 下一连续组是
   其余 reachable-cell/route-work 生产消费与清理、撤退、失败继续、HCOM outer tail、
   `0x080506E4` 决战 continuation 和 day/round/battle 结束时点。也可从总账选择其他完整
   共享依赖组；完成一组实现、回归、文档后再统一提交推送。

`0x0805815C -> 0x08058064` 同一 saved-next root 的 live selector-family 重分派已闭合；
`0x08022FA8` 根行动优先级、`0x08027B3C` wait/readiness、`0x08026BA0` enemy-side
move/contact、friend-side `0x08026EC4`、escape `0x08025F30`、relocation `0x080260CC`
、shared attack `0x08026944(flag)`、自动单挑链
`0x08026A84 -> 0x08024984 -> 0x08023EC4 -> 0x0802AA98`、自动突击链
`0x080267EC -> 0x08024934 -> 0x08023D2C -> 0x0802975C`、远程/发石链
`0x0802484C/0x08024898 -> 0x08026638/0x080266E8`、火计、六计略 picker 与三个
通用 picker 也已闭合；
battle/round/mode 的剩余结束语义仍开放。
当前局部闭合不等于完整战场 AI 已完成。

## 最近一次实现回归基线

下列是当前仓库的有效 gameplay/package 基线；月度固定尾已按 ROM 调用顺序接入，既有
非战争 COM 与战场闭合范围保持不变。最新实际验收以 `TASKS.md` 为准。

本轮实际结果：

```text
focused non-war COM conditional surfaces:
  0x080109B0/0x08018798/0x080942D4/0x0800DB3C/0x080AC954/
  0x080C152C/0x08012968/0x08008B60 caller, table, raw, RNG and failure matrix: OK
focused 0x08023B54/0x080248E4/0x08024A5C/0x08024ACC:
  prebuilt order, strict-first argmax, zero-no-select, scores and widths: OK
focused 0x0802CB60/0x08025BC0/0x08030F44:
  siege projection, atlas slice, terrain/readiness/friend-enemy/RNG order,
  runtime-A/B/global/route-work diff: OK
focused 0x08026BA0 and root target:
  ordered move/contact branches, exact failure returns, 0x0200EFBE only,
  no nearest fallback: OK
focused 0x08026EC4:
  0x1D8 body, 24 BL, 6 direct callers/EFBC literals, dual-role branch matrix,
  no-target runtime-B +0x16 raw diff: OK
focused 0x080259EC/0x08025F30:
  full bodies, BL/callers/literals, step rejection matrix, random row/frozen direction,
  readiness/runtime-A/B/global/route-work and lower-return bridge: OK
focused 0x080260CC/0x08026944(flag=0/1):
  full bodies, BL/callers/literals, calm/wind rows, six-gate full scan, exact readiness return,
  executor success/failure, issei/rebuild/siege/move/normal branch matrix,
  runtime-A/B/global/position/route-work/RNG/action-end ownership: OK
focused 0x08026A84/0x08024984/0x08023EC4/0x0802AA98:
  full bodies, BL/callers/callback/literals, picker/scorer gates, linked-root normalization,
  exact ratio formula and RNG order, explicit 0x0802B3B8 input, reject/success state diff: OK
focused 0x080267EC/0x08024934/0x08023D2C/0x0802975C:
  full bodies, BL/callers/callback/literals, strict-first/zero-no-select, ratio clamp/head boost,
  12*trait RNG, EFB6/EFB7/F450 signed round gate, manual/COM split, apply ownership: OK
focused 0x0802484C/0x08024898/0x08026638/0x080266E8/0x0804E00C/0x0804E200:
  full bodies, BL/direct callers/callback-only/literals, 28-byte bitset, fixed table scan,
  prebuilt candidate order, troop floor, strict-first/zero-no-select, bow chance(30),
  ranged/fire-arrow/catapult RNG and apply ownership, native failure continuation: OK
focused 0x08024EC8/0x08024454/0x0802709C + six trick pickers/0x08027960:
  28 ROM bodies, prebuilt candidate order, shared score/prefilter, strict-first/zero-no-select,
  fire direct/fallback, false-report/friendly-fire/confusion/chain/taunt parameter bridges,
  rockfall dual 20-draw shuffles, root priority and no-target state/RNG diff: OK
focused special-force auto diplomacy:
  synchronous BL/input chain, low-level no-early-apply, first/repeat/partial/wrong-force/wrong-RNG wait,
  atomic full resume, outer-planner single execution, TurnManager/GameLoop month stop/resume: OK
precontact movement focused audit: five wrappers/selectors, route overwrite, tie/RNG, no-path and raw diff OK
battle gameplay audit: 116/116 OK
war launch matrix audit: checked=210 OK
strict save/schema regression: 4/4 OK
four-language battle save/load audit: OK
four-language battle interactive flow audit: OK
package reproducibility regression: 4/4 OK
  scripts=74, zip_size=3363662
  zip_sha256=b66310e46469de2a23e80e737eb248e603d5c8d2cb765e3178d992d6a85eb887
  manifest=17c5818c7162309d9980f08c06192443ea8982fab654cb2d3e925414944caa99
gba_battle_ai_regression.py: OK
  command cases=11/11, scene actions=30, attacks=1
  expected entries=6/6, manifest=23f2984010de6c931b6a36be1858cfd973e868a282230835b655eb8c7e55ccc9
source-only: OK
  py_compile=74/74, package import=74/74, entrypoints=19/19
  manifest=e46255d319b7a24504bbfeae963fbfadfd8db34b28a8b564b9b25fde05ba9bb7
remaining-boundary ledger: open=92, closed=35, total=127
source pending ownership: markers=80, owners=39/39
playthrough/RNG/WRAM/save payload: 4/4, 6/6, 6/6, 8/8 OK
  RNG manifest=afcddc8e189d9aa99a08c62c91c381818cceb904083ab706b6cc5084328ae299
strategic_ai_audit.py: 231/231 OK
gba_annual_event_rom_audit.py: root/month/death BLs, function hashes and six scenario tables OK
gba_annual_event_regression.py: 7/7 OK, six scenarios and 180 January roots
gba_quarterly_event_regression.py: 8/8 OK, six-scenario quarter cases=24, ruler chain cleanup OK
gba_monthly_special_event_rom_audit.py: 31 bodies, root/direct BLs, six tables and 0x08006CF4 no-op OK
gba_monthly_special_event_regression.py: 7/7 OK, all four event families and explicit-choice failures
battle_ui_audit.py: four languages OK
war_flow_ui_audit.py: FAILED at chs war_launch_result pending weather seed marker
battle_init_smoke(): FAILED at existing city_toboku and city_sanzoku required boundary
battle_contact_smoke(): FAILED at existing 0x0805C194 materialized linked-root boundary
```

source-only 19 个入口已经全部通过。post-boundary audit 当前为
`issues=2, warnings=0`；两项都来自本地
`data/battle_terrain_resources/resource_02D.bin` 缺失对 quality corpus 与 battle resource
regression 的连带影响。source-only 子进程已隔离父进程的两类资产目录环境变量，因此不会
把同一缺失重复计为第三个入口失败。不得提交该素材，也不得添加缺省 fixture 或 fallback 掩盖。

`battle_ui_audit.py` 的火计顺序依赖已经闭合：完整审计的前序战场生成会把全局 RNG 推到
`weather=4`，而 `0x08054B10` 原生拒绝天气 `3/4`。火计专用夹具现固定为允许天气，不改变
火计 apply 自身 RNG；四语言 battle UI 与 interactive flow 均通过，没有补默认目标格。

`war_flow_ui_audit.py` 也已在独立进程复现简中 `war_launch_result` 的
`battle_resource_surface.terrain_summary.initial_weather_seed_pending`。该红项在语言循环
继续前停止，当前不能写成四语言战争入口全绿；后续按 fresh weather seed producer 边界
单独调查，不得直接清 pending marker 或补默认天气。

当前长期战略验证状态：

```text
gba_turn_regression.py --forbid-rom:
  scenarios=6, months=72, manifest=5/5, RNG calls=166955
  manifest=44141b302b2cc336e11c9822e95829c20461c0bad18e7e03ebc5dcae0845f039

gba_turn_regression.py --target-slots:
  scenarios=6, months=216, manifest=4/4,
  planner=4238, decisions=2129, RNG requests=436510,
  five slot/raw/chain invariant counts=0,
  manifest=d558de26f986129d4c6d96f072cd9f4093bb9a389bbac097deaf3ec74f9a6bbd

gba_turn_regression.py --full-game --forbid-rom:
  ok=False, completed=0/6, expected=0/5, max_months=600
  owned/neutral=7/36, 6/37, 11/32, 0/43, 11/32, 23/20
  manifest=4efbb71fb2cc095bbe5de7147b01df2b454c115a85e9862043946a6158da2bb8
  expected 基线保持不变，等待同初态/同 RNG 的 ROM 对照定位首次分歧

gba_monthly_target_planner_trace_audit.py:
  two identical BizHawk captures, planner=27, RNG=56, stale clears=8, mismatches=0
  trace sha256=21F48AEFB146B417F638BBDC3C5761836F53E16DE2DA476012217F1147E59B3D
```

`--full-game` 只记录 outcome，不以“必须统一”作为门禁。玩家方同样使用内置 COM 时，原版
可能长期停滞、失败或被消灭；验收必须比较同剧本初态、同 RNG 下 ROM 与 Python 的决策、
状态变化和 RNG 消耗。原版若一致，就记录原生 COM 能力边界；若出现分歧，才从首次状态
差分继续逆向。不得通过 neutral-claim fallback、改变 `com_builtin` 目标或换用
`player_fast_unify` 制造胜利。

`gba_strict_verify.py` 全入口仍会在既有、与本轮无关的 smoke 前置条件失败：
`battle_init_smoke()` 缺 `city_toboku/city_sanzoku`，`battle_contact_smoke()` 缺
`0x0805C194` 所需 materialized linked-root id。不要把 116/116 focused/full gameplay
通过写成 strict smoke 全入口已通过，也不要在 smoke 中补默认城市字段或 linked root。

## 常用命令

从仓库根目录：

```powershell
python -S gba_annual_event_rom_audit.py --rom <本地只读 ROM 路径>
python -S gba_annual_event_regression.py
python -S gba_quarterly_event_regression.py
python -S gba_turn_regression.py --forbid-rom
python -S gba_turn_regression.py --target-slots
python -S gba_battle_ai_regression.py
python -S rom_free_csv_runtime\battle_gameplay_audit.py
python -S rom_free_csv_runtime\war_launch_matrix_audit.py
python -m py_compile gba_battle_ai_regression.py rom_free_csv_runtime\battle_init.py rom_free_csv_runtime\battle_loop.py rom_free_csv_runtime\commands.py
```

ROM-anchored battle audit：

```powershell
Set-Location .\rom_free_csv_runtime
python -S battle_gameplay_audit.py
```

纯 CSV runtime：

```powershell
Set-Location .\rom_free_csv_runtime
python -S run_game.py
```

## 重要模块身份

runtime package shell 把战略 AI 加载为：

```text
rotk_game.data.strategic_ai
```

探针必须 patch 这个模块对象；patch `rotk_game.game.strategic_ai` 无法观察
turn-manager 实际路径。

## 交付前检查

```powershell
git status --short
git diff --check
git diff --stat
git diff -- .gitignore README.md PROJECT_STATUS.md TASKS.md HANDOFF.md docs
git ls-files | Select-String -Pattern '\.(gba|sfc|sav|state|bk2|bin)$'
```

只有本轮边界有直接 ROM/运行时证据、实现、focused test、广泛回归和同步文档后，
才能提交并推送。未彻底闭合战争逻辑前，不得宣布整个逆向完成。
