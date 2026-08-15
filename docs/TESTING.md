# 测试与验证

## 验证原则

- 报告准确命令和实际结果。
- focused smoke 通过不代表完整 strict suite 通过。
- 确定性的 synthetic fixture 不能证明长期战略行为。
- 可玩不能证明 ROM 对等。
- 每条精确路径都必须保持 RNG 调用次数和顺序。
- 验证必须对应 `REMAINING_BOUNDARIES.md` 中已登记的工作组；focused 结果只关闭它实际
  证明的下层分支。
- 每轮迭代后用当前结果更新 `TASKS.md`。

## 环境

项目使用 Python 和标准库依赖。命令使用 `python -S`，避免 user-site package
影响结果。

在仓库根目录运行：

```powershell
python --version
git status --short
```

独立 runtime 不需要 ROM。使用 ROM 的 audit helper 需要协作者自备且受 Git
忽略的本地副本。

部分根级 regression 还会使用 extraction pipeline 生成的小型 table。干净 clone
故意不包含 `gba_extracted_assets/`。运行完整 strict suite 前，应从合法 ROM 在
本地生成这些 fixture。不得用 fallback 绕过 missing-fixture error。

## 快速语法检查

针对修改过的文件：

```powershell
python -S -m py_compile .\rom_free_csv_runtime\strategic_ai.py .\rom_free_csv_runtime\commands.py
```

命令中必须加入每个直接修改的 Python 文件。

## CSV runtime 审计

```powershell
Set-Location .\rom_free_csv_runtime
python -S csv_game_data_audit.py
```

修改任何 `game_data/` 内容后都必须运行。manifest 与每个 required entry 必须
匹配。

## Runtime audit 程序

在 `rom_free_csv_runtime/` 中运行：

```powershell
python -S player_text_source_audit.py
python -S war_flow_ui_audit.py
python -S war_launch_matrix_audit.py
python -S battle_ui_audit.py
python -S battle_interactive_flow_audit.py
python -S battle_gameplay_audit.py
python -S strategic_ai_audit.py
python -S battle_save_load_audit.py
```

这些程序覆盖 runtime-facing behavior，不能替代 ROM 地址证据。

`battle_ui_audit.py` 的火计顺序依赖已经闭合：完整脚本的前序建战场会推进全局 RNG，使
火计夹具生成天气 `4`，而 `0x08054B10` 原生拒绝天气 `3/4`。专用夹具现固定为允许天气，
不改变火计 apply 自身 RNG，也不选择默认格子。四语言 `battle_ui_audit.py`、
`battle_interactive_flow_audit.py` 与 `battle_save_load_audit.py` 均通过。

`battle_gameplay_audit.py` 和 `strategic_ai_audit.py` 包含 ROM function anchor，
因此需要协作者把自备的
`Sangokushi (Japan).gba` 放在协作仓库的上一级目录；ROM 不得复制进仓库、提交或
上传。该 audit 当前还校验 `0x081E47D4` mode 表、dispatch/score/preview/turn、
`0x0804C818`、init-active sentinel/set/clear/summary 函数整段哈希、`SET_TURNTBL`
readiness 写入、`0x08023594` 两个评分分支、稳定降序、五项 skip gate、22 个
one-hot aggregate 投影、缺失 officer no-op、early active prefix、共用 action-end，
以及 `0x0805C5DC/0x0804C534/0x0804C594/0x0805BE20/0x0805BE58` 的 input/委任
桥接。后者覆盖 work-zero、隐藏 chord、A-release、exact A/B、301-tick 超时、
全局 bit `0x20` 抑制、confirm 接受/拒绝、linked-root runtime-B 差分和缺失输入拒绝。

`strategic_ai_audit.py` 的特殊势力自动外交 fixture 同时固定 wrapper 到
`0x0809DCCC` 的同步 BL、`0x0809CB98 -> 0x0809CA70 -> 0x080C6478` 输入链、shared UI
pending 时零关系/同盟 apply，以及 `0x0800D028 -> 0x080A140C(0,0)` 零 payload 在
`0x0800D030..0x0800D03C` 直接返回且不请求输入。公共 COM fixture 覆盖首次/重复/部分/
错误 force/错误 RNG 暂停、完整 bundle 原子恢复、pre-shared wrapper prefix 与 outer
planner 均不重放，以及 TurnManager/GameLoop 不提前推进月份。
当前完整脚本为 `231/231`；新增共享城市转属事件 fixture 覆盖举旗、立即独立、
叛乱战斗失败、单驻将登用转属和劝告吞并的 raw/object/RNG/可见事件差分。active-war
项使用 exact `0x1F8` current-battle work
fixture，缺失或短块仍必须拒绝，不得补零。
同一 audit 还固定 `0x08040340/0x0804C088/0x0804AF68/0x0804C3FC`、
`0x0805B044/0x0805B070/0x0805C10C/0x0805C194` 与
`0x0805C558/0x0805C614/0x0805BEA8` 的完整 ROM body 和两张 reason table；fixture 覆盖两种 scan mode、
linked member、status/delegated/readiness reject、selected officer、runtime-B
`+0x16/+0x1A` 差分、end-all accept/reject、global `0x7020` mask 与缺失下层返回拒绝。
同一 audit 还固定 `0x0805BD98/0x0805BDD0/0x08047770` 的完整 ROM body、全部
BL、setter 的七个 direct caller，以及 `0x0805A708` identity 与 bit predicate 的区别；
fixture 覆盖 set/clear、init-work 不提前置位、可见 root 部署置位、member 继承 root
active-head bit/readiness 和 manual mark-0 退却的真实 `0x0428 -> 0x04A8` raw 差分。
同一 audit 还固定 `0x0804C00C`、`0x0804C200`、`0x0804AD28`、`0x080C5E80`、
`0x080C7850`、`0x080BA95C`、`0x080BA990`、`0x080BAEA0` 完整 body，以及 C00C 的 5 个和 C200 的 20 个 Thumb
BL 顺序；fixture 覆盖主 chooser cancel/empty/occupied、lazy descriptor/latch、
widget save/load/other、direct `0x07D0..0x07D4` command mapping、dispatcher
success/retry、load-success init-work 逐字节差分和可执行 `C3FC -> C200 -> BD8C`
状态写回。
同一 audit 还固定 `0x08030194`、`0x0804BC0C`、`0x0804BC54`、`0x0804BD64`、
`0x0804BD8C`、`0x0805C15C` 完整 body，以及 `0x0804BC54` 的 17 个和
`0x0804BD8C` 的 30 个 Thumb BL 顺序；fixture 覆盖 chooser cancel/retry、empty
move、gate、occupied return `0/1/2`、paired-latch clear、active rebuild/skip、
可执行 battle-result return、runtime-B 坐标/readiness/action-ended raw 差分、
缺失 raw work 和未提供下层返回时的严格拒绝。BC54 focused fixture 另覆盖 same-root、enemy menu count
`0/nonzero`、五个 friendly reject gate、shared-tail `0/1`、friend-root rebind、
BD8C executable call，以及 runtime-A/B、init-work、`0x02013500` 的逐字节不变
断言。该 fixture 现在还固定 `0x08032B44/0x08032C24/0x08032EF0` 三段 body、
`0x081E373E/0x081E3754` 两张 table、32B44/32EF0 的 `8/7` 个 BL 和 32EF0
唯一 direct caller；执行覆盖 cancel 内部值、稀疏 visible-index mapping、
command-1 accept/rebuild/seed 保留、handler pointer、saved-LR return、BC54 executable call、
raw-state 不变和所有缺失输入拒绝。2C85C fixture 另固定 388-byte body、9 个 BL、
唯一 caller、`0x081E361C/0x081E362C` 两张 table 和 `0x080CBB3C` thunk；执行覆盖
outer/inner 两次 availability、count-zero、cancel native-return ownership、target
`0xFFFF`、稀疏 visible mapping、全部七个 handler pointer、寄存器桥、三类
saved-LR return、BC54 executable call、raw-state 不变与缺失/不一致输入拒绝。
同一 fixture 还固定 `0x08028CF0..0x08028DC8` 216-byte body、13 个 BL、七个
direct caller 与 `0x081E362C` table pointer；执行覆盖双方存活、target 归零、actor
归零、双方归零的目标优先级、严格七次 RNG upper 顺序、击破四参数、
runtime-B `+0x07/+0x12/+0x14/+0x15/+0x16/+0x1A` 允许写入集合，以及
runtime-A、battle global、位置、朝向和 route-work 不变。新增 fixture 固定
`0x08029BD4/0x0802A538/0x0802A8F0/0x0802975C/0x0802B3B8/0x0802B620`
六个非常规 enemy-target handler 的完整 body、`24/13/17/1/7/15` 个 BL、全部
direct caller 和 saved-LR return；2C85C executable fixture 覆盖六个 raw slot、
一斉 count `0/1/>1`、四类伤害/action-end/cost、决斗接受/拒绝、init-active refresh、
runtime-A/B/global/current-city/init/route/unit/RNG 前后差分及无 fallback 输入拒绝。
火矢 fixture 另固定 `0x0802A60C/0x0802A674/0x0802A6D0/0x0802A764`、
`0x0803E434/0x0803E4C4/0x0803E518/0x0803E5D0/0x0803EF78/0x0803FE28/
0x0803FE48/0x08070FB0` 的整段 hash；执行覆盖 u16 isqrt/mul-div/除零、天气 `3/4`
零概率 RNG、special/terrain/marker chance、目标格起火、七方向 marker spread、
marker 清除和 `+0x18` capability 不变。TAIKI fixture 另固定
`0x0804C990/0x0804CA38/0x0804CA7C/0x0804CB40/0x0805B23C` 五段完整 body、
五段 BL 顺序、direct callers 和 saved-LR epilogue；执行覆盖空 ring、linked member、
负伤 cap、action-ended、fire-cell/non-fire-cell、`<=99` 清零、携粮/不携粮、
runtime-B record/table、current-city-work side-food、city record/table food、
turn-order 接入和零 RNG 消耗。
同一 audit 还固定 `0x0804AE20` 328-byte body、六个 BL、五个 direct caller、
`0x0804ADB4/0x0804ADD8/0x0803EE64/0x0803EEA8/0x0803F000/0x08040834`
完整 body/BL、`0x081E3938` gate-cap table 和 stage reset 窗口；fixture 覆盖双方
ruler bit、双方 empty ring、双条件优先级、已有结果保持、gate-zero selector `4`、
海战短路、raw 差分、alias 分叉、RNG/route-work 不变和 caller 返回转换。current-battle-work
fixture 另固定 `0x080000C0 -> 0x0807F55C -> 0x0800020C` 开机清零、
`0x08093456 -> 0x080969F0` 的 `+0x07` 目标城市写入，以及
`0x0804AA38 -> 0x080476C0 -> 0x080476D8 -> 0x08047578` fresh 初始化；执行覆盖
exact `0x1F8` raw 长度、普通城三次 RNG、mode force-head cache、occupancy 重建、tail 清零、
runtime/state/battle mirror 一致和 resume 不重建。blocked-city fixture 另固定
`0x080AA790 -> 0x080414EC -> 0x080476C0`：从 exact saved city-work table 复制所选
100-byte row、DMA3 control `0x80000032`、只消费 `rand(6),rand(3)`、按 mode ring 重建
occupancy 且不重放普通部署 overlay；saved table 缺失或 raw 镜像分叉时严格拒绝。
当前 battle 结果为 `116/116`，strategic full entry 为 `231/231`。active-war fixture
已物化 exact `0x1F8` bytes `0x0200F450` current-battle work；严格实现仍拒绝长度 `0`
或短块，不得补零掩盖。candidate/move-contact fixture
新增固定 `0x08023B54/0x080248E4/0x08024A5C/0x08024ACC` 的预构造候选顺序、
评分、严格 argmax 和零分返回，`0x0802CB60` siege projection，`0x08025BC0` 的
atlas/terrain/readiness/friend-enemy/RNG 顺序、`0x08030F44` route/apply raw diff，
以及根 target 只取 `0x0200EFBE`、不走 nearest fallback。escape fixture 另固定
`0x080259EC/0x08025F30` 的完整 body、BL、direct caller 和 literal；执行覆盖
投影/同格/bitmap/敌友占位/兵科地形/成本/敌邻接、早停零 RNG、row-0 randomization、
首方向 row freeze、多步局部预算、无路线、executor 失败透传，以及 runtime-A/B/global/
route-work 差分。relocation fixture 另固定 `0x080260CC..0x08026294` 的 `0x1C8`
body、14 个 BL、唯一 caller、九个 literal，以及 `0x08026944..0x08026A84` body 与四个
caller；执行覆盖 calm/wind row、六 gate 全扫描、首个通过项、`0xFF` 成本比较、无候选
返回入口 readiness、二次投影、executor 成败、flag-0 normal attack、runtime-A/B/global/
route-work 差分和两条 run-away continuation。shared-attack fixture 再锁定 14 个 BL、
十个 literal、八条 flag-0/flag-1 控制路径，以及 real no-target/siege/movement/normal/一斉
的 runtime-A/B/global/route/position/RNG/action-end ownership。auto-duel fixture 固定
`0x08026A84/0x08024984/0x08023EC4/0x0802AA98` 四段完整 body hash、33 个 BL、
direct caller、callback pointer 和 scratch/threshold/label literal；执行覆盖 scorer 的
availability、单将 flag、`chance(0x46)`、兵力、平均武力加 `rand(10)`、三段 score
band，picker 的低 EFB0/武力、trait floor、linked max B17、零分和 linked-root
normalize，以及 wrapper 的 EFB8、broken/mole、EFB0/EFBA、contact、非相邻
`chance(0x41)`/side 和 challenge 输入短路。live fixture 固定
`0x0802AA98 = u16(wait_ratio² + martial_ratio*160) = 5060`、RNG 顺序
`chance(0x46) -> rand(10)`，并证明拒绝 challenge 仍消耗动作但不写 runtime-A/B、
battle global、位置、兵力或 route-work；玩家显式目标列表另证明零 RNG、无默认 argmax。
auto-charge fixture 固定 `0x080267EC/0x08024934/0x08023D2C` 三段完整 body hash、
18 个 BL、六个 wrapper direct caller、唯一 picker caller、callback pointer 和关键
scratch/threshold/label literal；执行覆盖 relation/availability、ratio 49/50、1/99 clamp、
head `3/2`、strict-first/zero-no-select、EFB8、move-context、`12*trait` chance、
EFC8、current-cell effect、`EFB6<EFB7`、F450 halfword 和
`0x080CBB6C` trunc-toward-zero。真实 apply fixture 另确认 `0x0802975C` 拥有伤害、
runtime-B action-end 和可选追击位移，wrapper 不清 route-work；玩家手动突击无显式
target 时必须零 RNG、零状态变化返回，不能调用 COM scorer 选默认目标。
root strategy fixture 固定
`0x08022FA8` 与五条 `_LAST_WAIT_CHANCE` 的六段完整 body、逐 call-site BL、
唯一 direct caller、battle-class/current-primary 分流和三颗 precheck 短路；执行另覆盖
target/command 异常不转失败、无目标仍进 root 后 action-end，以及
`0x08027B3C` repair/no-repair 两支对 linked-root BattleUnit、officer runtime-B record/
full table `+0x16` 的同步差分和 RNG 边界。寝返り fixture 另固定
`0x08031CA8 -> 0x08031D1A..0x08031D3E` 破约分支对 runtime-B
`+0x01/+0x08` 的三次 object/中央表同步写，manual/COM 共用尾部、
runtime-A owner、战略势力/城市和战场 unit owner 不变，以及后续
`0x0805C5DC` owner-human gate 仍读到原势力。同一 ROM audit 锁定
`0x08031CA8..0x08031D80` 的 216-byte 完整 body hash 和 13 个 BL 顺序。
friend-side fixture 另固定 `0x08026EC4..0x0802709C` 的 `0x1D8` body、24 个 BL、
六个 direct caller 与六个 `0x0200EFBC` literal；branch matrix 覆盖
pressure-contact 成功/返回零、move-to-friend、gate、ranged、no-target wait、charge、
cooperative、move consume、normal contact 和 siege return-zero。真实 no-target 分支固定
selected `0x0200FA3C` 与 friend
argument `0x0200EFBC` 分离、linked-root runtime-B `+0x16` 清零，以及 runtime-A/global/
route-work/RNG 不变。
即时撤退 fixture 固定
`0x08057008/0x0805ECA4/0x0805EA54/0x0805E820/0x0805CD38/0x08041028` 完整 body、
BL 顺序、全部 direct caller 与 saved-LR epilogue；执行覆盖玩家取消零写、
root-active 整 mode-ring、非 active 单 selected、members-first/root-last 战略插城、
carried 资源、百人兵/质量/七兵科装备换算、active/linked ring、occupancy、位置
`FF/FF`、init-work、runtime-B reset/action-end，以及 battle global/route/朝向/RNG
不变；异 owner 非空目标还固定 owner/head 前置形态、`0x0800997E` 未调用和双方
force-city chain 不变；缺失或多余输入硬失败。落雷 fixture 固定
`0x08055CBC..0x08056388` 九段完整 body、
每段 BL 顺序、全部 direct caller 与 saved-LR return；执行覆盖 availability、天气、
runtime-A bit 23 与 wait gate、确认取消、caster tie、自身/同 side/敌 side RNG、
`rand(0)` 不推进、显式陈旧 `0x020106A8[0]`、玩家 raw slot 7、COM 首选分支，
以及 runtime-B/兵力/粮/action-end/route-work 前后差分。
火计与 enemy-trick group fixture 另固定 `0x08024454..0x0802542C`、
`0x0802709C..0x080273A8`、`0x08027960..0x08027B3C`，以及
`0x0804D5A8/0x0804DEC8/0x08052D90/0x08053224/0x08054530/0x08054614/
0x08056388/0x080564B0/0x0805CB4C/0x0802E0D4` 共 `28` 段完整 body SHA-256。
执行覆盖预建 `0x020106A8` 顺序、严格首个最大值、零分不选、火计 mode-0 相等阈值、
direct target apply、伪报双 head 独立 gate、同士討ち/連環 propagated list、混乱双零 gate、
挑衅 EFFC 覆盖且 callback 零 RNG、落石 picker/downhill 各 `20 * rand(6)`、无目标
runtime-A/B/global/route-work 零写，以及 `0x08027960` 从落雷到挑衅的完整失败继续与
成功短路顺序。测试内的结果转换 caller 用例隔离 COM command choice，避免前序正确 RNG
消耗把预置结果 fixture 变成先执行致死攻击；生产逻辑不做对应替代。
precontact movement fixture 固定五个 wrapper
`0x080254C4/0x080255E8/0x08025738/0x0802583C/0x08025968`、五个 selector
`0x0802D2E4/0x0802D488/0x0802D6A0/0x0802D8A0/0x0802DAB4` 及共享 helper 的完整
body/BL/direct caller/literal。执行覆盖 row-major 零格扫描、`0xFF` sentinel、地形/occupancy/
battle-side/capability/height/projection、无目标/无路径、strict tie、`chance(50)`、
`rand(count)`、`rand(3)`、wrapper gate 和共享 `0x08030F44` 返回零透传；最小 Unicorn
前后差分另确认拒绝格清 route `0`、接受格以 `2*score + rand(3)` 覆盖，score `10`、roll `2`
写 `22`。wrapper 前置阶段 runtime-A/B、battle global、readiness/action-end 均不写。
停战谈判 fixture 固定
`0x08059108..0x0805A528` 的 21 段完整 body、逐段 BL、全 ROM direct caller、
`0x081E4B48/0x081E4B50` 与 `0x080CBB34`；执行覆盖 10% `rand(100)` gate、
有/无候选使者、`0x08071500(0)` 不推进和显式陈旧栈 halfword、三套概率、支付、
城市 selector `1/5/6`、三种成功结果、拒绝/取消/无城市/资源不足/缺失输入，以及
runtime-A/B、battle/current-city work、city table、global、位置和 route-work 差分。
空格移动 fixture 还固定
`0x0803090C..0x08030F44` 的完整 body、
57 个 BL、两个 direct caller，以及 `0x08027B3C` COM-only wait tail 的完整 body、
三个 BL 和全部 direct caller；执行覆盖 chooser overlay 与 normal executor 各 20 次
`rand(6)`、direct executor 零 RNG、route score/work/reverse-direction 驻留不清理、
runtime-A/朝向不变和最终 linked-root action-end。
无可选退却城市 fixture 另固定 `0x08057A20/0x0805E788/0x0805E3FC/
0x0805E6D0` 及下层清理函数的 body hash、BL/caller 和 saved-LR；执行覆盖 mode
`0/3`、单 root、一个/两个 member、active 链头/中段、既有 retired 链、scene
occupancy gate、init entry reset、source-mode `+0x15` 扣减、side bit、零 RNG/
route 写入、正兵力 `0x0805E480`、零兵力 `0x0805E4E4 -> 0x0805E2E0`，以及供粮位
清零/置位时的完整 food 差分。
`0x0805E2E0` focused 覆盖必须同时固定：body hash、十五个 BL、六个 direct caller；bit
清零立即返回；bit 置位但 food 为零时零资源写；正 food 的全量 subtract、对侧 `9999`
饱和；`r2=1` 的 source `B15 -2` 与 destination `B15 +1`，以及零兵力 source 仍减、
零兵力 destination 跳过；
gold/RNG/route 零写；
`0x080E346C/0x080E3488` 呈现分支；linked replacement 只转 bit、不调用 E2E0、不搬粮。
普通非势力首将 root fixture 固定
`0x0805E788 -> 0x0805E6D0 -> 0x0805E5AC/0x0805E618`、后续
`0x0805DBFC` 的完整 body、逐 call-site BL、全部 direct caller；执行覆盖
direct caller 实际出现的 `(r2,r3)=(0,0)/(1,0)/(1,1)`、无 linked member 时的零兵与正兵
两支、ordinary retired 插入、
坐标/兵力/readiness/flags、scene occupancy gate，以及不写势力首将专属 battle
`+0x08` 完成位。terminal 形态固定 active head 清空、init entry reset 和 sentinel；
同 mode 唯一后继的 `bit20=0` 形态固定 `0x0805AA40` 摘链后直接以 fresh head 继续，
`bit20!=0` 形态固定 current head bit20 置位、退场 root bit20 清零、selected init active entry
重建及 runtime-B `+0x08 bit0x0400` 清零。`0x0805746C` 的首 root mark `0` 和后续
无城 root 集成 fixture 分别覆盖这两种后继语义，并固定 action-end 只发生在 mark `0`
路径。另以非链头 ordinary root 固定 `0x0805AA40` 保留原 head、前驱 `+0x0C`
跳过 actor、actor 进入 retired ring。direct-bit20 形态另由
`audit_battle_nonhead_direct_bit20_unreachable_080b7fac_08047770` 固定 17 个 E788
actor 来源、8 个 `0x0805BF08` writer、B7FAC mark gate、A924 插 ring 顺序、
`0x0804822C/0x08049100 -> 0x08047FCC -> 0x08047770` 的零兵也必经部署链，以及
B7FAC/49100/47770 最小 Unicorn 调用轨迹。合法稳定行动状态中，ordinary self-root
direct bit `0x20` 非零必为 mode-ring head；人工 non-head+bit20 必须在首写前拒绝，
并断言 runtime-A/B、current/battle/init work、mode map、RNG 和 route 全部不变。
linked root fixture 另固定 `0x0805D770/0x0805DAC4/0x0805DD80/0x080BFE8C`
四段 body、完整 BL 和全部 direct caller；执行覆盖零候选原样返回 `0xFFFF`、
automatic/delegated 双候选按忠诚差选择 effective leadership、严格大于 tie-break、
第二 member 继任、remaining member 重挂、旧 root 退场、XY/兵力以及
`+0x14/+0x15/+0x16/+0x18` 复制、replacement `+0x17` 保留、active/retired head、occupancy、
inactive init entry、descriptor `0x0A80`、bit `0x20` 转移，以及 runtime-A/global/
RNG/route-work 不变。linked manual 双候选另固定
`0x080BFAB8/0x080BFF08/0x080BD0F0` body hash、BL、direct caller、mask `0x30C1`、
`[B,A] -> 0`、`[B,Down,A] -> 1`、无取消、显式 index `0/1` 映射、手动第二项完整
`0x0805DD80` apply，以及缺失/`0xFFFF`/越界输入零写失败。ordinary-root 另用三 active-root raw fixture 固定
`0x0805D8B4` 的完整评分、伤病扣减、中间候选重插为 head、平分保序、count `0`
返回 `0xFFFF`、selected init active 重建和零 RNG/route/global/runtime-A 写入。
manual/nondelegated 另固定 `0x080AF800` body/BL/40 个 direct caller、
`0x080AF594 index -> candidate[index]`、flags `0x11 -> mask 0x00F5`、B 被屏蔽后
A 确认，以及首项/中间项复用 DBFC common apply tail。缺少 index、人工 `0xFFFF`
或越界 index 必须在 gameplay 首写前失败且零变化。
linked replacement 后已有同 mode successor 的 fixture 还固定 `0x0805A924` 完整 body：
普通 replacement 追加到既有链尾，势力首将或原带 bit `0x20` 时前插；replacement
以 active root 身份进入 DBFC 候选表。bit20 清零早退、两个既有 successor 加
replacement 的 automatic 三候选和 manual index `0/2` 均覆盖；count 恰为 `1` 时另以
`[inactive_head,replacement(active)]` 证明 `0x0805DC66` 使用 current head 而不读
table[0]，并固定 inactive runtime-B/init active 仍为零。每条路径逐项断言最终 fresh
head、mode-next、linked/retired 链、occupancy、bit/init 重建、runtime-A/global/RNG/route
不变；缺失/`0xFFFF`/越界 DBFC index 在首写前原子失败。
`0x0200FDD8` focused matrix 另固定：ROM 代码区只有五个 literal-load 引用，
`0x0805E3FC` 与 `0x0805EF18` 是仅有的 `1 -> 0` owner scope；最小 Unicorn
`0x0805E050..0x0805E066` 控制窗对 raw `0/1/0x1234` 的 DBFC 调用次数分别为
`1/0/0`，且 DD80 不写 FDD8。Python raw fixture 对 `1` 与 `0x1234` 都断言初次
`0x0805A924` ring 原样保留、候选扫描/selector/DCEE/DBFC init 重建全不发生、
bit `0x20` 无接收者、outgoing 仍由外层退场、runtime-A/`0x02013500`/RNG/route
不变；越界 u16 和 skip 分支上的多余 `0x080AF594` 输入在首写前原子失败。
父级逐次提示 fixture 还必须固定 `0x080580A4 -> 0x0803FE9C` 每轮重读 fresh head：
输入 `(0,)` 从首组三候选选择首项；输入 `(1,1)` 依次从
`[first,middle,last]` 选择 `middle`、再从 `[first,last]` 选择 `last`，最终 fresh-head
顺序为 `[middle,last,first,FFFF]`。state-copy trial 与 commit 的候选、索引、返回
officer、提示次数和 RNG 序列必须完全相同；缺少第二项或多余第三项均须在真实
gameplay 首写前失败，且第一项不得被隐式复用于下一提示。
E788 direct-caller matrix 另固定 17 个 call site、全部 nonzero `r2=1`、仅决斗
`0x0802B3A8` 传 `r3=1`、其余 nonzero caller 传 `r3=0`，以及退却 caller 的
`(0,0)`。outer `DBA4/DBD0 -3/+2`、E2E0 inner `-2/+1` 和 DBFC `-10` 的调用顺序
分别断言；`DBA4` 对零兵 source 仍写，`DBD0` 对零兵 destination 跳过。
`0x0805D36C/0x0805D5C8` fixture 固定兵力 cap `30000`、百人桶 B15/B14 加权、
special `{0,5,6}` 单 pass、普通兵科 exact 后 special fallback、稳定表序与零 RNG。
通常/突撃/一斉/弩射/火矢/発石/誤撃/落石的击破 fixture 断言准确对侧 class、caller
检查顺序、E788 前后的 action-end/cost/presenter 时点和 runtime-A/B、current work、
init、occupancy、RNG、route 差分。高层决斗 result fixture 另固定
`0x0802AFBC..0x0802B3B8`、`0x0802B360..0x0802B3B8`、
`0x08046C14..0x08046C5C`、`0x08007C64..0x08007C90`、`0x0805FB58` 和
`0x0805EED8..0x0805F20E` 的 body hash、BL 顺序与全部 relevant direct caller；
执行矩阵覆盖 `0xFFFF` draw 零写/零 RNG、非法 winner 首写前拒绝、普通败者
`E788(loser,winner_class,1,1)`、category-7 ordinary root 无 linked、linked member
摘链和 force-head 无 linked/side completion。每支逐项断言 runtime-A/B、active/retired/
linked ring、current work、init、occupancy、B15、兵力归并、物品、FDD8、RNG、route 和
map-sweep 差分；dispatcher 缺显式 `winner_return_08046c14` 时只标记待输入，不将
modeled `0x08046AD8` 胜者用于退场。
非空 ring 零 active candidate 已判定为原生错误状态：新增
`audit_battle_ordinary_root_zero_active_native_oob_0805dbfc` fixture 固定
`0x0805DC66/0x0805DC68` 只在 count 恰为 `1` 时走共同 tail、`0x0805DCEE`
apply tail 在 selector 与首个 `0x0805BF08` 之间无 `0xFFFF` 守卫、`0x0805A68C`
的 `0x020159AC + officer*0x1C` 无界记录公式，以及 `0xFFFF` 越界写经 EWRAM 镜像
落到 runtime-B 表基址减 2；严格实现在真实首写前拒绝，不代选 head/table[0]
或恢复 active 位。
COM `war_launch` init-work 与 materialized 单位的一致性由
`audit_battle_init_work_provenance_080474bc_080bae44_080bb178` 和
`audit_war_launch_defender_init_work_deploy_cap` 固定：前者用非零 raw 证明
`0x0800020C` 开机 DMA 清零范围与 fresh scenario 初值、normalize 不合成缺失/短块、
`0x080BAE44` 写入范围、图形 resource 与 init-work 分离、缺 raw 严格失败，以及
`0x080B7FAC -> 0x0805A924 -> 0x080BB178` 只插入 row root、首空 slot、fresh active
保持零；后者证明 defender row 按每侧部署 unit 上限
`GBA_BATTLE_SIDE_DEPLOY_UNIT_CAP=5`（packet `0x41` unit_cap）生成，与 materialize 的
`_city_defender_rows(cap=5)` 一致，mode-ring `0x0805A890` 链在最后一个已物化 root
处终止，不指向未部署驻将。
退却选城 `0x08057AA8 -> 0x080A8724` 的 city record<->table 全量镜像同步由
`audit_war_launch_city_record_table_mirror_sync` 固定：normalize（`repair_state_links`）
与 `gba_war_launch_apply`（读表前）两条路径都用 `_mirror_city_records_to_table` 把每座
城市对象的整条 0x5C 记录镜像进中央 `gba_city_runtime_table_raw`，因 ROM `0x080A8188` 是
单表，而 Python object 镜像的活跃列（office slot `+0x0C`、gold `+0x12`、soldiers `+0x16`
等）会因对象级的 setter/op 漂移；镜像只改漂移列，结构列不变。fixture 先制造 `+0x0C`/`+0x12`/
`+0x16` 发散，再断言两条路径都令中央表切片被重新同步、与对象逐字节一致，使退却选城
`0x08057AA8 -> 0x080A8724` 的 object==table 检查通过。
`0x080273A8` appear-bushou（援軍/武将出現）apply 物化 appearing 官 battle unit 的
runtime-B 镜像由延伸的 `audit_battle_ai_appear_bushou_080277e4` fixture 固定：
`_battle_ai_materialize_appear_bushou_080273a8` 构造 `BattleUnit` 时按投影 `flags1a`
设 `battle_runtime_flags1a`（+0x1A）、按官 `+0x17` 设 `wait_recovery`，与主部署物化
路径一致；fixture 断言 appeared unit 的 `+0x1A`/`+0x17` 与 decoded 官/shell 逐字段
一致，使 wait-recovery action-ended 谓词 `0x0805C15C` 接受 appeared root。
`0x080273A8` 把多名 appearing 官接入 mode ring 的接链由
`audit_battle_ai_appear_bushou_mode_ring_link_0805a924` fixture 固定：`0x080273A8` 在
`0x0802778A` 对物化 root 调用一次 `0x0805A924(root)`，`0x0805A924` 在 force head
（`0x08009040`）或 runtime-B `+0x1A bit 0x20`（`0x0805BEA8`）非零时前插，否则沿
`0x0805A890(+0x0C)` 走到 sentinel 尾插。fixture 先建 3 root 的 mode-0 链，再连续物化
两名普通援军并断言各自尾插（`chain_after` 追加、尾项 `+0x0C == 0xFFFF`）且
`0x0803FE9C` 严格 resolver 只解析一个 head，最后以 `+0x1A bit 0x20` 援军断言前插成新
head；接链同步写 runtime-B `+0x0C` object/table、`0x0200F3EC + mode*2` raw head、
`mode_first_officers/mode_next_by_officer` 与 current-work summary。`0x0803FE9C`
严格 resolver 必须从该 raw head 遍历 active ring；已进入 retired ring 但 flags 仍保留
source class 的可见 unit 不得被反推为第二个 active head。
officer runtime-B object record、中央表与战略 task 属性的战前镜像同步由
`audit_officer_runtime_b_record_table_mirror_0805ad1c` fixture 固定：追击伤害
`0x080571C8 -> 0x0805AD1C(officer, value)` 写 runtime-B `+0x12` 兵力前，要求该 officer 的
object raw record（`gba_runtime_b_raw_record`，0x1C 字节）与中央
`gba_officer_runtime_b_table_raw` 表切片逐字节一致。剧本物化/`0x0808937C` setup 写表后由
`_sync_officer_runtime_b_raw_records_from_table` 把中央表整条 0x1C 字节回灌 object 缓存；
`gba_war_launch_apply` 在战略→战斗边界由 `_mirror_officer_runtime_b_to_table` 只从属性
重新推导表 task 列 `+0x03/+0x04/+0x05`（经
`pack_gba_officer_runtime_b_record(base_record=当前切片)`）再使 object==table，不触碰
mode-next `+0x0C`、linked-next `+0x0E`、troops `+0x12`、readiness/wait/flags `+0x14..+0x1A`
等 battle-transient 列。fixture 断言 war_launch fixture build 后全 officer 的 object==table，
再模拟高层命令改 `status_b03`/`status_b04`/`assigned_area_id` 并破坏 object 记录，运行
mirror 后断言 object==table==从属性打包的 `+0x03/+0x04/+0x05`，且 `+0x12` 兵力列不变。
`0x080273A8` appear-bushou apply 的 runtime-B 根字段投影由
`audit_battle_ai_appear_bushou_troop_gauge_0805ad1c` fixture 固定：`0x08027724` 经
`0x0805AD1C` 写 `+0x12` 兵力，`0x08027746..0x0802777E` 再从当前战场城市读取
`0x080A9218` 的 `sanzoku` 和 `0x080A910C` 的 `toboku`，分别经
`0x0805AF0C/0x0805AF6C` 写 `+0x14/+0x15`。
`_battle_ai_appear_bushou_write_runtime_b_root_fields_08027724` 在 readiness 与 unit 构造前
同步中央表/object 的 `+0x12/+0x14/+0x15`。fixture 断言未部署援军仍为零，出现后表、
记录和 `BattleUnit` 兵力/质量投影一致，且追击 preflight 通过。
初始部署 row root 的 `+0x12/+0x14/+0x15` 物化由
`audit_battle_materialize_root_troop_gauge_080b7fac_0805ad1c` 固定：
`0x080B7FAC..0x080B822C` 的完整 body、16 个 BL 与 8 个 direct caller 已进入 ROM
anchor；`0x080B817C..0x080B81A6` 从 `0x020220E8+0x28+row*2` 读取百人兵、乘
`100` 截为 `u16`，再调用 `0x0805AD1C(root, troops)`；`0x080B81C2` 的零兵 gate 后，
非零 root 把 packet `+0x3F city_sanzoku` 写入 `+0x14`、`+0x3E city_toboku` 写入
`+0x15`。fixture 断言攻守双方 root 的表/object/`BattleUnit` 三字段一致、守方追击
preflight 通过，并固定零兵 root 和 linked member 的 `+0x14/+0x15` 保持 reset 零值。
`0x080588EC` 待機武将退却移城由 `audit_battle_ai_retreat_waiting_officer_apply_080588ec`
fixture 固定：ROM 证明 `0x08058BAC` 的 `0x0800A9E4(0x10)` 待機武将与 `0x08026590` MAKE_AWAY
（`0x08026622` 调 `0x080588EC`）逐个经 `0x080588EC` 移城，序列 `0x080097AC` 摘链 →
`0x0805CD38` 重置 runtime-B → `0x0805BC70(officer,0)` class 0 → `0x0805A924` 接 mode ring →
`0x0805746C` 追击/移城。fixture 用 `_prepare_waiting_resident` 造一名非部署预备武将
（`unit_soldiers=2233`、`battle_runtime_b12=-1`、表 `+0x12=0`、object==table），断言这就是
崩溃前提（`_troops` 回退到 `2233`）；调 `_battle_ai_officer_runtime_reset_0805cd38` 后断言
`+0x12`/x/y/mode-next/linked-next/`+0x14/+0x15/+0x16` 均按 `0x0805CD38` 重置、linked-root=self、
`battle_runtime_b12=0`、`unit_soldiers` 保留 `2233`、object==table；调
`_battle_ai_battle_class_set_0805bc70(officer, 0)` 后断言 `+0x1A=0x0100`；最后断言追击
preflight 读表 `+0x12` 与投影 `_troops` 同为 `0`。`audit_battle_ai_make_away_08026590` 现走
完整 `0x080588EC`（`apply_addr = 0x080588EC`）。
`0x0802F7B4` local-target dispatch 的 automatic 分支候选来源由
`audit_battle_occupancy_deployed_units_only_0802f7b4` fixture 固定：战场占据网格 `0x0200F466`
由 `0x0803E078(officer, present_flag)` 按 `get_unit_xy` 逐单位写入（部署/移动驱动），只含当前
战斗部署单位，`0x0802F7B4` 的候选表由 `0x0804D724 -> 0x0804D368 -> 0x0804D2F0 -> 0x0803DF98`
逐格从占据网格读取。fixture 取一名非部署预备武将，Case 1 写陈旧 `battle_runtime_x/y`/
`battle_runtime_b12` 属性并重置 runtime-B 记录、Case 2 写陈旧 runtime-B 记录（坐标+兵力）但无
`BattleUnit`，两种情形都断言该武将不出现在 `_occupied_by_xy`；再断言 `gba_battle_local_enemy_list`
（`0x0804D724`）的候选恒为已物化单位，故 automatic `0x0802F7B4` 不会扫描到无 `BattleUnit`
的候选 id。
strict support-runner fixture 固定 `0x08057F54` 的完整 body、九个逐 call-site BL、
两个 direct caller 和 saved-LR；side `1` 执行 mode `0..5`，只读取 mode `4/5` head。
有城形态以 mode `4` active→inactive 链固定 saved-next、inactive selector 零调用、
result-state `5` direct mark、action-end、`0x0805746C -> 0x080572A0 -> 0x0805EA54`
和 caller 忽略 selector 返回值；无城形态固定普通非势力首将
`0x08057A20 -> 0x0805E788` 退场而 mode `5` inactive 保留。copy preflight 另断言
supply-carry 深分支的 trial/commit 资源、退场与 result 一致，RNG/route 不变。
human/nondelegated fixture 必须逐实际提示消费 `0x080BF7D8`，断言栈参数 `(8,0)`、
`0x080BF948` 与自动 `0x08057944/0x080A8724` 未调用、首 root `0xFF` 取消后按 apply
前 saved-next 继续第二 root、两项
全取消时完整 gameplay/RNG 零写。缺少第二个 city 返回必须在真实首写前失败。ordinary
mark-0 三-root 形态固定 `0x080AF594 index=1`、第二 successor 被提升为新 head、runner
仍访问旧 first successor；缺少该 index 也必须零写。该 fixture 另加入两名 linked member，
固定 ids/marks `[root,member1,member2]/[0,1,0]` 与 `0x080572A0` 的
`member2 -> member1 -> root` 写回顺序，断言两名 member 在 root apply 前均已摘链、root
live `+0x0E=0xFFFF`、本 caller 不调用 `0x0805DAC4/0x080BFF08`，AF594 候选仍只含
原有同 mode successors，选择与父级预演/提交重放一致。
玩家无城退却入口 fixture 固定 `0x08058EE8/0x0805C558/0x0805815C` 和
`0x08057D54/0x08057F54/0x08058064/0x08057AA8` 的完整 body、逐 call-site BL、
全部 direct caller 和 saved-LR；执行覆盖 prompt cache、human/delegated gate、manual
preselector 的
`0x0A/0x0D/0x0F` tag、`0x08057AA8` 返回 `0/1`、`0x08057CB8/0x08057CD2`
无城落点、自动/委任 primary→自动或人工 non-primary support→result 的原生顺序、
side `0/1` 的 `[5]/[6]=01 02 / 00 02`、通用
`0x08057A20 -> 0x0805E788 -> 0x08009040` 分派，以及开放分支在任何写入前严格失败。
class `1/2/4/5` raw matrix 必须逐类构造 runtime-B `+0x1A` class、对应
`0x0200F3EC` mode head；no-city 子矩阵分别覆盖 actor 为/不为所属势力首将，
selected-city、support、取消与 supply 子矩阵使用 ordinary actor。force-head 子支另固定
`0x0805E42E -> 0x0805E530 -> 0x0805E584 -> 0x0805E590` 的 class/head/side-completion
桥。class `1/2 -> side 0 -> retired
mode 3 -> 01 02`，class `4/5 -> side 1 -> retired mode 0 -> 00 02`；首轮/后续
selector `r3=0/1`、ordinary readiness/坐标/兵力/source-head 清理、selected-city
`0x0805B044 -> 0x0805C194 -> 0x0805746C -> 0x080572A0`、同侧 support runner 和
result writer 均按原生顺序发生。preselector 与 city selector 的 `0xFF` 取消逐类保持
全部 gameplay state 不变；actor supply bit `0x0040` 逐类按 class/side 验证来源 food
归零、对侧 capped add。
非空 mode-4 ordinary terminal support fixture 断言 primary/support 两颗 root 依次退出；
support supply bit `0x0040` fixture 断言 food `555/100 -> 0/655`、primary/support/result
写入完整，RNG 和 route-work 不变。父级 manual-support fixture 还必须证明
primary 先执行、support 独立消费 `(8,0)` picker、result writer 最后执行，并断言
copy-preflight/commit 的 support 提示序列与 RNG seed-after 相等。manual fixture 以显式 u8 返回覆盖
preselector cancel 与 preselector accept 后 city selector cancel，并断言 outer handler、
候选/tag、`r3=0`、栈参数 `(4,0)`、apply helper 未调用和全部 gameplay 状态不变；
manual 选中城市 fixture 另固定 `0x080572A0/0x0805746C` 完整 body、44 个逐 call-site
BL 和全部 direct caller。单 root stats `1/1`、chance `0` 断言一次 RNG、ids/marks
`[actor,FFFF,FFFF]/[0,0,0]`、`0x0805E788(actor,0,0,0)`、所选城零写和最终
`[5]/[6]=00 02`；stats `100/100`、chance `100` 断言一次 RNG、mark `1`、完整
`0x0805EA54 -> 0x08009924`、兵力 `1234//100`、质量加权、弩库存、runtime-A/B、
active ring、occupancy、init reset 和相同结果字节。三项 linked fixture 断言
`0x0805AB40` saved-next 先于各项判定、`ids=[root,m1,m2]`、mixed
`marks=[1,0,1]`、RNG 参数 `[100,0]`、最终追击标志清零，以及 index `2,1,0` 的
member/root `0x0805EA54/0x0805E788` 真实 apply 顺序；raw diff 覆盖
active/linked/retired ring、城市链、runtime-A/B、occupancy、battle-init、route 和
result。另有 result-state `5` direct mark 零 RNG、inactive `flag=0` 的
`rand(0)` 后强制 mark、第四 linked 项写入前严格拒绝。追击尾 fixture 还固定
`0x08057130` 的 side-local food 清零、`0x080A86A4` 上限加粮、`0x0805C08C`
清 supply bit，以及 `0x080571C8 -> 0x0805AD1C` 的兵力损失；current-city work、
city object/table、runtime-B record/table 与投影必须逐项一致。tag `0x0F` fixture 使用原生邻接
布局，固定 selector candidate/tag `[24,25,26]/[0x0F,0x0A,0x0D]`、city `24` 的
owner/head `0xFF/0xFFFF`、真实 `0x080097AC` 战前移出、一次 pursuit RNG，以及
`0x0805EA54 -> 0x08009924 -> 0x080AC004` 的 owner/head、force-city 尾追加、
`0x080C0F04` 可见性网格 `+0x33C: 0 -> 5`、runtime-A/B、mode/occupancy、两次
init reset、route/朝向不变和 `[5]/[6]=00 02`。同一 fixture 还必须覆盖
`0x08057424 -> 0x0800947C` 的 neutral/index-2/mark-1/bit-`0x20` gate、势力首将
early return 和动态 BL；独立非首将城头 fixture 覆盖摘链、重挂链首、runtime-B
`0x0400`、runtime-A `0x0100`、`0x08009590` 官职槽替换、table/object 镜像与零 RNG。
同 mode 双 root fixture 固定 `0x08058064` 每轮重新读 `0x0803FE9C`、首项/后续
selector `r3=0/1`、fresh-head `[successor,FFFF]`、固定 city list 的首个 tag
`0x0A`、两次连续 `0x08071468(100)`、两份 mark `[1,0,0]`、两次 action-end/
`0x080572A0 -> 0x0805EA54` 写回、strict support runner 和最终 `[5]/[6]=00 02`。
第二 root stats `1/1` 的 terminal fixture 固定 `0x08071468` 参数 `100/0`、mark
`[1,0,0]/[0,0,0]`、首 root settlement、末 root action-end 后
`0x0805E788 -> 0x0805E618`、active/ordinary-retired ring 与相同结果。末 root
supply bit fixture 断言 whole-parent copy preflight 令真实首 root、runtime-A/B、城市、
battle/init、route、结果和对象投影全部零变化；仍有后继的 mark `0` 继续零写拒绝。
different-owner terminal no-city fixture 另把 successor runtime-A/object owner 改为
攻方 owner，并让全部邻城保持首 root owner；它必须固定 class-keyed mode ring、后续
selector `r3=1`、candidate count 0、`0x08057CB8 -> 0x08057A20 -> 0x0805E618`、
零 action-end、零 pursuit、零 successor RNG、ordinary retired mode-0 插入和最终
`00 02`。给该 successor 置 supply bit 后，父级 copy preflight 必须令首 root、
runtime-A/B、city、battle/init/global、result、单位投影、RNG 与 route 全部零变化。
dynamic metric fixture 还固定 `0x08057944` 完整 body、两个
`0x080A8724` call-site、五个 direct caller 和 raw `+0x16` 输入。并列 `100/100`
返回后一个候选，并按 first compare、first winner reload、second compare、second
winner reload 断言四次 live-table 读取的候选、用途和值。单候选与首个 tag `0x0A`
另断言 metric call trace 为空、`0x080A8724` 未调用且 candidate scan 不预填 metric；
连续父链预检以 city `22/24 = 100/105` 选中 `24`，首 root 结算把 city `22` 改为
`107` 后，两个 dynamic successor 都从 fresh head 重新选择 `22`，依次得到
`114/105` 与 `121/105`。必须断言 `0x080580EE..0x08058112` 精确控制字节、fresh heads
`[16,179,FFFF]`、后继 `r3=[1,1]`、两次 preflight/live target 不同、恰有三次
`rand(100)`、route-work 不变和最终 `00 02`；`0x08058BAC` class-0 桥必须得到
`01 02`。mixed successor matrix 必须允许每颗 fresh root 独立重选 selector family：
覆盖 dynamic→tag `0x0A`、different-owner dynamic→single neutral、
dynamic→terminal ordinary/force-head no-city 和 dynamic→nonterminal ordinary
no-city→terminal；固定 fresh head、`r3`、owner、target、mark、action-end、pursuit、
RNG、result、route 和原生 settlement。末 successor supply bit 必须令真实父链全部
零变化；不得把它改成默认目标、沿用前一 target 或人为 family gate。
同一 saved-next root 的 copy-preflight/commit 漂移 matrix 另外固定
`0x08058092..0x080580A8` class-cache/fresh-head 窗口与
`0x080580BC..0x080580F2` live owner/lane/candidate/selector 窗口。三组 fixture 都令
preflight family 为 dynamic，并由前一 root apply 令 commit family 依次变为 single、
首项 tag `0x0A` 和 no-city；single/tag 必须零 `0x080A8724` 调用，无城必须零
action-end/pursuit/新增 RNG。断言 trial/commit family/drift rows、fresh head、目标、
runtime-A/B、城市 owner、结果和 route-work 完全一致；向无需 DBFC 提示的 single case
多给一个 `0x080AF594` index，必须在真实首写前原子拒绝。
当前格 run-away、primary shared retreat 和 MAKE_AWAY 的中立候选 fixture 必须同时
写 city 对象 owner、city raw record `+0x18` 和整张 raw table；不允许用仅修改
高层 `force_id` 的不一致状态测试 `0x080A8960/0x080A8724`。
高层 post-battle city projection
不再标成 `0x0805EA54`。最小 Unicorn 连续执行真实
`0x08057AA8/0x0805746C/0x080572A0`，固定 `0x0805C194` 中间 EWRAM 差分。
新增 local-target/gate fixture 固定 `0x0802F7B4`、`0x0802BF6C`、
`0x0802BDB4`、`0x0802BB14`、`0x0805AFA8`、`0x0805AFEC` 及下层
`0x080711D4/0x08071238` 的完整 body、BL 顺序和 caller；执行覆盖显式确认/取消、
六项 chooser、兵力阈值/tie-break、普通/特殊地图攻门、冲车/发石车、开门 tails、
严格 RNG 顺序和 runtime-A/B/global/city/route/position raw diff。`0x08026EC4` focused
branch matrix 覆盖 pressure-contact 成功/返回零、move-to-friend、gate、ranged、
no-target wait、charge、cooperative、move consume、normal contact 和 siege return-zero；
并确认该 wrapper 的 raw `0x08024ACC` 路径不包含 `0x08022B60` caller-owned 的
`0x08009040` 势力首将压力翻倍。
`gba_battle_ai_regression.py` 的 synthetic state 显式执行开机 lifecycle，物化 exact
0x64-byte current-city-work 和 exact `0x1F8` current-battle-work；scene-loop 以非零、
可辨识的 `0x280` 输入先执行 `0x080BAE44`，再经
`0x080B7FAC -> 0x0805A924 -> 0x080BB178` 插入双方 root，并显式重放
`0x08047770 -> 0x0805BDD0` active-head bit、`0x080969F0` 目标城市写入、
`0x0804D1D4 -> 0x08023C08` direction-atlas reload 和
`0x0804AA38 -> 0x08047578` fresh 初始化。无约束相邻 TOP/TOP 场景会由
`0x08025BC0` 选择敌邻接数更低的空格并脱离接触；focused audit 以 ROM 比较指令和
lower/higher matrix 固定该行为。Q09 quality fixture 另显式物化 `0x0803E8EC` bitmap，
同步写入 exact current-city work `+0x46..+0x61`，将守方五个空邻格置位、保留唯一
敌占接触格，不添加默认攻击。当前 11 个 command case
全部通过，scene loop 为 30 个动作、1 次攻击、1 次移动，expected `6/6`，manifest
`af9c8be63ed45cf925c3aa08d8915900e64d7fdc84dc03a95905e826939a3e25`。该基准要求玩家
突击候选不含 `assault_score/assault_score_detail`，并固定其余十条 trace、战果、
摘要、scene loop 和 RNG 状态。
blocked-city 路径由独立 focused gameplay fixture 覆盖 exact saved row、
两次 RNG 和 occupancy rebuild，缺失 saved table 时仍严格拒绝，不得用 fresh 分支、
零表或 fallback 代替。
`player_normal_retreat_08058e28_08058330` 同时覆盖
`0x08058E28/0x08058330/0x08058D70/0x080583D0/0x080585C0/0x080588EC/0x0805899C/0x08058BAC`
的完整 ROM
body、BL/caller、literal 与 saved-LR。菜单取消、无候选、零待机武将和 picker 取消的
raw diff 必须为零；`0x08058330` 结果 `0` 必须依次记录
`0x0805B044 -> 0x0805C194 -> 0x0805ECA4`，readiness 清零、action-end 置位、
linked-root 战略结算和位置退出，同时 facing、目标/命中/伤害/接触、route-work 与 RNG
保持 ROM 观察值。selected `0x0805899C` 的正向 fixture 必须分别提供
`0x080BF7D8` 城市结果和 `0x080AF9BC` 的 `return_u16/bitmap_u8`，验证只移动 bitmap
非零的预备武将；`0x080097AC/0x08009924` 改 runtime-A/城市链，
`0x0805CD38/0x0805BC70` 改 runtime-B，而 battle global、current-city work、route 与当前行动武将
保持不变。正返回缺 bitmap 必须在首写前拒绝。selected 全军 fixture 必须证明
`0x080BF948` 的非 `0xFF` 城市只令 `0x080585C0` 返回 `1`，不会成为后续目标；再分别以
`waiting_target_city_result_080bf7d8`、`prisoner_target_city_result_080bf7d8` 和
`current_root_target_city_result_080bf7d8` 驱动 `0x08058BAC`。正向 raw diff 必须覆盖全部
等待武将、captive source/target chain 与 runtime-A lane/flags、actor `0xFFFF` 金粮的
object/record/table 同步、current-root result bytes，以及 state-copy/commit RNG 一致。
任何缺失的实际 selector 输入都必须在首写前拒绝，测试禁止恢复“默认首城”。
其他 runtime audit 可先用于验证不带 ROM 的干净 clone。

`battle_save_load_audit.py` 必须覆盖 unresolved battle 保存、载入、继续手动攻击和
最终结算；严格存档需保留 officer runtime-B、city runtime 与 `0x0201C44C`
city-flag 原始表，不能在载入后重新猜测或补造这些表。

## Focused strategic smoke

在仓库根目录运行：

```powershell
python -S -c "import gba_strict_verify as v; problems=[]; problems.extend(v.strategic_com_smoke()); print('problem_count', len(problems)); [print(p) for p in problems]"
```

放浪/君主命令改动：

```powershell
python -S -c "import gba_strict_verify as v; problems=v.ruler_commands_smoke(); print('problem_count', len(problems)); [print(p) for p in problems]"
```

不得用 combined focused pass 声称 `gba_strict_verify.py` 的其余部分已经通过。

## 严格验证

```powershell
python -S .\gba_strict_verify.py
```

该 suite 汇总 runtime、command、battle、strategic、annual、save、data、replay、
visual、performance 和 post-boundary 检查，可能需要数分钟。必须等待结束并记录
最终 exit code/output。

主要分组包括：

- Runtime codec、profile 和 snapshot。
- Strict save 和 schema。
- Command surface。
- Battle terrain、initialization、route、movement、contact、status、scene、
  weather、display、resource、label、AI 和 OAM。
- Strategic rebellion、desertion 和 COM。
- Game-loop startup、player selection、victory、real scenario、manual war、
  scripted war 和 save/resume。
- Annual processor 和 assignment report。
- City policy、merchant、diplomacy、visit、request、move 和 transport。
- RNG alignment、trace fixture、snapshot、save payload 和 source-only
  entrypoint。
- Playthrough、turn、package、manual-parity 和 emulator-difference audit。

## Turn regression

```powershell
python -S .\gba_quarterly_event_regression.py
python -S .\gba_annual_event_rom_audit.py --rom <本地只读 ROM 路径>
python -S .\gba_annual_event_regression.py
python -S .\gba_monthly_special_event_rom_audit.py --rom <本地只读 ROM 路径>
python -S .\gba_monthly_special_event_regression.py
python -S .\gba_turn_regression.py --forbid-rom
python -S .\gba_turn_regression.py --target-slots
python -S .\gba_monthly_target_planner_trace_audit.py
python -S .\gba_turn_regression.py --full-game --forbid-rom
```

修改 strategic state、annual processing、force lifecycle、target slot 或 RNG 后使用。
季度专项固定完整季度根 8 组检查；年度 ROM audit 固定六个 root BL、三个 month-root BL、
四段死亡/继承 body、八个关键 BL、400 槽模板和六剧本登场表；年度 focused regression
覆盖六剧本各 30 年共 180 个一月根。月度固定尾 ROM audit 固定 31 段 body、直接 BL、
六张 profile-key 表和 `0x08006CF4` no-op；focused regression 覆盖四组事件、所有显式
选择、RNG 重试与失败支。72 个月回归验证 live 顺序，36 个月 target-slot
矩阵固定 planner 调用、slot 写入/消费/清理、完整 RNG 请求和 owned-officer raw 链不变量；
BizHawk capture 锁定 27 次 planner、56 次 RNG 和 21 势力双槽差分。600 个月 full-game
只记录 outcome，不以“必须统一”作为通过条件；未完成场景必须跑满预算，完成场景必须有
单一 43 城 winner，所有场景还要满足 43 城 accounting 和五个精确条目 hash。不得用兼容
neutral-claim fallback 改变结果。

target-slot fixture 必须同时满足：unexplained change、raw mismatch、stale slot、
initial chain issue 和 runtime chain issue 均为 0。运行时链检查直接读取 live city
table 的 `+0x02/+0x03` head 与 live runtime-A table 的 `+0x00/+0x01` next，检测
cycle、越界和跨城重复，不能只检查 Python 对象列表。
当前实测：季度专项 `8/8`，六剧本四个季度月份共 24 个根调用且 failures 为 0；年度
ROM audit 全部通过，年度专项 `7/7`，六剧本共 180 个一月根；月度固定尾 ROM audit
全部通过，月度专项 `7/7`；live 顺序专项固定季度→年度→固定尾。`--forbid-rom` 六剧本
`72` 个月、`5/5` manifest 通过、RNG 调用 `166955`，manifest
`44141b302b2cc336e11c9822e95829c20461c0bad18e7e03ebc5dcae0845f039`；
`--target-slots` 六剧本 `216` 个月、`4/4` manifest 通过，planner `4238`、决策
`2129`、RNG 请求 `436510`，五类 invariant 均为 `0`，manifest
`d558de26f986129d4c6d96f072cd9f4093bb9a389bbac097deaf3ec74f9a6bbd`。
模拟器紧凑审计通过，capture SHA-256 为
`21F48AEFB146B417F638BBDC3C5761836F53E16DE2DA476012217F1147E59B3D`。
600 个月 full-game outcome regression 当前为 `ok=False`、`completed=0/6`、五个确定性条目
`0/5`；六剧本有主/中立城市数为 `7/36`、`6/37`、`11/32`、`0/43`、`11/32`、
`23/20`，manifest `4efbb71fb2cc095bbe5de7147b01df2b454c115a85e9862043946a6158da2bb8`。
第 4 个剧本的全城市中立结果尚未通过原版长期对照，因此 expected 基线不更新；当前失败
不是因为 `completed=0/6`。
玩家方同样使用游戏内置 COM 时，原版可能本来就会停滞、失败或被消灭；验收必须以同初态、
同 RNG 的原版模拟器长期决策、状态变化和 RNG 消耗判断它是原生 COM 能力边界还是 Python
首次状态差分。baseline 只能在 ROM/运行时直证且连续两次输出相同后更新，不能把
`com_builtin` 的验收目标替换为 `player_fast_unify`。

## Battle AI regression

```powershell
python -S .\gba_battle_ai_regression.py
```

修改 tactical COM 顺序、目标、移动、计略、撤退或 RNG 后使用。新分支必须有
focused fixture；不得只更新 expected output 来迎合无法解释的行为变化。
当前实测为 cases `11/11`、scene actions `30`、scene attacks `1`、entries `6/6`，
manifest `23f2984010de6c931b6a36be1858cfd973e868a282230835b655eb8c7e55ccc9`；
完整 `battle_gameplay_audit.py` 为 `116/116`。战后结果还必须断言
`0x0804E304 -> 0x080BAE44` 的 22-entry init-work 清理和双 raw mirror 一致。

## Save 与 source regression

```powershell
python -S .\gba_save_schema_regression.py
python -S .\gba_source_entrypoint_regression.py
python -S .\gba_playthrough_regression.py
python -S .\gba_package_manifest_regression.py
```

修改 schema、import、package layout、CLI 或 runtime boot 后使用。
strict-save synthetic generic state 不执行 fresh-scenario lifecycle，因此缺失的
init-work raw 与 current-battle-work raw 都必须保持空；非空 current-battle-work 必须是
exact `0x1F8`，短块不得被补零。回归同时把两个 legacy Optional 字段的 schema 名称规范化，
避免解释器的等价类型字符串表示改变 manifest。

当前基线：save/schema `4/4`；source-only pycompile `74/74`、package import
`74/74`、entrypoints `19/19`，manifest
`e46255d319b7a24504bbfeae963fbfadfd8db34b28a8b564b9b25fde05ba9bb7`；
command playthrough `4/4`、RNG expected-call fixture `6/6`，manifest
`afcddc8e189d9aa99a08c62c91c381818cceb904083ab706b6cc5084328ae299`；WRAM corpus `6/6`、
save payload corpus `8/8`。package reproducibility 为 `4/4`、`scripts=74`、
`zip_size=3363662`，zip SHA-256 为
`b66310e46469de2a23e80e737eb248e603d5c8d2cb765e3178d992d6a85eb887`，manifest 为
`17c5818c7162309d9980f08c06192443ea8982fab654cb2d3e925414944caa99`。
post-boundary audit 当前为 `issues=2, warnings=0`，两项只来自缺失本地
`resource_02D.bin` 对 quality corpus 与 battle resource regression 的连带影响。
source-only 子进程会清除父进程的 `GBA_SANGOKUSHI_ASSET_DIR` 和 `ROTK4_ASSET_DIR`，确保
汇总审计先加载部分本地素材后，临时源码副本仍不会回连主仓库资产目录或重复登记素材红项。
`war_flow_ui_audit.py` 另在简中 `war_launch_result` 的
`battle_resource_surface.terrain_summary.initial_weather_seed_pending` 失败；
`battle_init_smoke()` 仍缺 `city_toboku/city_sanzoku`，`battle_contact_smoke()` 仍缺
`0x0805C194` 所需 materialized linked-root id。不得用默认目标、默认城市字段或默认 linked
root 掩盖这些失败。

## 策略比较

短期 focused run：

```powershell
Set-Location .\rom_free_csv_runtime
python -S strategy_comparison.py --out-dir _local_diag --scenario 0 --force 11 --strategy com_builtin --difficulty advanced --history-mode shijitsu --max-months 36 --progress-months 0
```

完整 scenario run：

```powershell
python -S strategy_comparison.py --out-dir strategy_reports --scenario 0 --difficulty advanced --history-mode shijitsu --max-months 420 --progress-months 0
```

生成目录已被忽略。只可把小型确定性 fixture 提交到 Git。

结果解释必须说明：

- 是否为 shared COM world。
- 所选君主、剧本、难度、历史模式、最大月份和 RNG seed/continuation。
- 区分 world unification 与 player-ruler unification。
- 分别分类 timeout、elimination 和 victory。
- 分离 GBA COM 和外部自动玩家结果。
- `com_builtin` 的 timeout、失败或被消灭是 outcome；只有与同初态、同 RNG 的 ROM 行为
  不一致才构成复刻失败，不能要求它达到 `player_fast_unify` 的统一目标。

## 使用 ROM 的审计

部分 audit 程序需要 Git 跟踪范围外的本地 `Sangokushi (Japan).gba`。接受地址
断言前：

- 在本地验证 ROM identity/hash。
- 验证 Thumb 地址 normalization。
- 记录直接 caller/callee 证据。
- 记录 literal address 和 structure offset。
- 添加 expected instruction target 发生变化时会失败的测试。

不得提交 ROM byte 或大批量反汇编输出。

## 干净仓库审计

commit 前：

```powershell
git status --short
git diff --check
git diff --cached --name-only
```

禁入扩展名扫描：

```powershell
Get-ChildItem -Recurse -File | Where-Object { $_.Extension -in '.gba','.agb','.sfc','.smc','.sav','.srm','.state','.bk2' } | Select-Object FullName
```

结果必须为空。

生成目录扫描：

```powershell
Get-ChildItem -Recurse -Directory | Where-Object { $_.Name -match '^(__pycache__|_diag|_planner_check|strategy_reports|play_logs|saves)$' } | Select-Object FullName
```

stage 前审查每个结果。

## 当前 baseline 规则

`docs/REMAINING_BOUNDARIES.md` 是唯一剩余边界总账，`TASKS.md` 是当前迭代与实际验证
结果的唯一 baseline。验证结果改变时替换 `TASKS.md` 中旧的当前结果，不要在本文件
追加带日期的测试历史，也不得用测试计数覆盖总账中的开放边界。

总账结构和源码开放面 owner 映射可单独验证：

```powershell
python -S -c "import gba_post_boundary_audit as a; l=a.remaining_boundary_ledger_surface(); s=a.source_pending_marker_ownership_surface(); print(l['ok'], l['open_count'], l['closed_count'], l['total_count']); print(s['ok'], s['marker_count'], s['owner_count'], s['mapped_owner_count'], s['kind_counts'])"
```

当前应得到总账 `True 92 35 127`，源码归属 `True 80 39 39`，marker 分类为
`literal_pending_true=74`、`not_implemented_error=6`。这里的通过只证明每个字面开放 owner
已经登记，不证明父 gameplay/UI 边界闭合；删除或新增源码 marker 时必须同步修改总账，
不能靠排除源码文件或改名绕过。
