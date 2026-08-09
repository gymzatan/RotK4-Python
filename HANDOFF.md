# 新会话交接说明

本文档用于启动新的 Codex 会话或人工协作者工作。

## 仓库

- 私有仓库：`https://github.com/gymzatan/RotK-GBA-Decompilation`
- 工作分支：`main`
- 克隆前先接受 GitHub collaborator 邀请。
- 只在本仓库的干净 clone 中工作。不要回到旧源码目录继续开发，也不要把旧目录
  批量复制进干净 clone。

首次检出：

```powershell
git clone https://github.com/gymzatan/RotK-GBA-Decompilation.git
Set-Location .\RotK-GBA-Decompilation
git switch main
git pull --ff-only
git status --short --branch
```

## 持续目标

请建立并持续维护以下 goal：

> 把当前战略 COM、战场 COM、玩家可见事件日志、难度差异和策略比较阶段完整
> 收口；每轮迭代更新任务清单、实现文档和实际验证结果，同时保持 GitHub 协作
> 仓库干净可复现。

不要把可玩、某个 smoke test 通过或兼容模型可运行，当作完整 GBA 对等已经成立。

## 唯一技术事实源

`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md` 是当前唯一的
逆向技术事实源。ROM 地址、字段、公式、调用链、状态机和战争逻辑必须以它为准。

- `PROJECT_STATUS.md` 只记录各子系统的当前完成范围。
- `TASKS.md` 只记录当前迭代、验收条件和开放任务。
- 其他研究文档、探针、trace 和诊断输出只用于取证。
- 新证据推翻旧结论时，直接修正技术事实源和相关当前文档，不保留过时说法或
  变更历史。

## 开始前必须完整阅读

严格按以下顺序阅读：

1. `AGENTS.md`
2. `README.md`
3. `docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`
4. `PROJECT_STATUS.md`
5. `TASKS.md`
6. `HANDOFF.md`
7. `CONTRIBUTING.md`
8. `docs/ARCHITECTURE.md`
9. `docs/STRATEGY_AND_BATTLE_STATUS.md`
10. `docs/TESTING.md`
11. `docs/ROM_RESEARCH_GUIDE.md`
12. `docs/LOGGING_REQUIREMENTS.md`

未完成上述阅读前，不得修改行为。

## 不可违反的规则

- 未经用户或维护者明确设计，不实现 fallback。
- 不猜测平衡常数、目标评分、候选顺序、RNG 调用或 tie-break。
- 未确认任务相互独立前，不启动并行作业。
- 任何命令都不得使用 `nul`。
- 不向 Git 添加 ROM、模拟器存档、提取的二进制资产、生成报告、缓存或私人
  trace。
- 保留他人已有工作，不 reset、revert 或覆盖不是自己创建的改动。
- 手工编辑文件使用 `apply_patch`。
- 经确认的实现变化必须同步到相关文档；逆向结论变化必须同步到唯一技术事实源。
- 文档只保留当前状态，删除过时内容，不追加变更历史。
- 不在代码或文档中使用版本号、数字优先级简称。
- 除代码标识、ROM 地址、原作文本和必须原样保留的输出外，协作文档使用中文。

## 每轮迭代流程

开始实现前：

1. 从 `TASKS.md` 选择一个主要闭合边界。
2. 用本轮边界、所需证据、预计修改文件和验证命令替换 `Current iteration`。
3. 找到相关 Python 入口和已有测试。
4. 使用协作者自备 ROM 定位证据，不把 ROM 复制进仓库。

实现期间：

1. 记录准确 ROM 地址、caller、callee、原始字段、sentinel、分支条件和 RNG 调用。
2. 只实现已有证据支持的边界。
3. 为成功、失败、tie、sentinel 和原始状态同步添加确定性测试。
4. 玩家输出和诊断 trace 必须分离。

结束前：

1. 运行 focused test。
2. 运行与影响范围相称的广泛回归。
3. 子系统状态改变时更新 `PROJECT_STATUS.md`。
4. 在 `TASKS.md` 记录实际结果、剩余边界和下一步。
5. 更新相关技术文档和唯一技术事实源。
6. 检查暂存区没有禁入文件。
7. 明确报告本轮闭合内容、仍未闭合内容和实际测试证据。

## 建议的下一边界

`0x08057F54` 的自动非空同侧 non-primary support runner 已严格闭合并接入
`0x0805815C/0x08058064` 父级：原生 mode `0..5`、side 过滤、跳过 `0/3`、saved
mode-next、active gate、ignored selector return、有城 `0x0805746C` 与无城
`0x08057A20 -> 0x0805E788` 均有 focused raw fixture；父级在 primary mode 清空后
调用，返回后才写 result bytes。初始 support 非空时，primary→support→result 全链
先在 state copy 上从相同 seed 预演；support supply bit 失败不会留下 primary 部分写入。
普通非势力首将的 same-mode 摘链与 `0x0805DBFC` 已在严格范围内闭合：linked-next
为 `0xFFFF`、supply bit 清零、`r2=r3=0`；mode-next 可以为 terminal，也可以指向
已验证后继。direct bit `0x20` 为零时 `0x0805DBFC` 早退，但上层 `0x0805AA40` 已使
head 前移；bit 非零且唯一后继时，ROM/Python raw fixture 固定后继 bit、runtime-B
`+0x08`、init first-empty 重插与 active 恢复。`0x0805746C` mark `0` 和
`0x08057A20` 无城父链均已连续验证并由 copy preflight 保证原子性。`0x0805A924` 已证明
mode ring 按 battle class 而非 owner 建链；最后一颗 different-owner successor 的
零候选路径已按 `r3=1 -> 0x08057CB8 -> 0x08057A20 -> 0x0805E618` 接入，且零
action-end、零 pursuit、零 RNG，supply 失败保持父链零写。`0x08057944` terminal
dynamic metric successor 也已接入：tag `0x0A` 缺失时按 live city raw `+0x16`
选择最后一个并列最大值，父级预检不缓存 target；focused fixture 固定首 root 结算后
目标从 city `24` 改为 city `22`，且 supply 失败保持父链零写。下一边界是
`0x0805DAC4 -> 0x0805DD80` 的 linked-successor replacement：固定完整 body、caller、
linked predecessor/root replacement、mode/init/runtime-B 写入和失败分支，并与已经闭合的
ordinary `0x0805AA40/0x0805DBFC` 分开。manual support selector 仍保持显式边界。
随后再拆 class `1/2/4/5` 玩家入口、`r2/r3 != 0`、battle/round-end 与
`0x08058E28`；缺少原始下层结果时继续显式报错，不得另选撤退类型、城市或结果作为
fallback。

`0x08032EF0` 十一个 primary 顶层 wrapper、`0x0802C85C` 七个 enemy-target
handler、`0x08056340` 落雷、三条停战谈判、`0x08057008` 即时撤退、
`0x08058EE8 -> 0x0805815C -> 0x08057AA8 -> 0x08057A20` 严格无城势力首将分支、
`0x08058064` 中首 root mark `1`、同 mode 后续 root 稳定自动选中同 owner 城的
fresh-head 循环，以及最后单 root mark `0` 的 terminal ordinary exit、
`0x0803090C` 空格移动、`0x0802F7B4` local contact 和 `0x0802BF6C` 攻门已接入，
不能重复列为待办。`0x0805815C` 的其余分支、`0x08058E28` 玩家撤退深层 tail、
`0x0804B7F4` 出阵 editor/materialize、`0x08030DE2` 中途接触 UI 时点、
selector `4` 的 `0x080506E4` decisive continuation 和 target-slot 模拟器逐月差分
仍分别开放。

当前已闭合起点：

- 普通 COM 调动 `0x0801256C -> 0x08092564` 只接受同 owner 邻城。
- 跨归属登用 `0x08010BA4` 排除驻将数小于等于一的异归属邻城，且不能触发
  `0x0809ACA0` 的单驻将城市转属特例。
- `0x080AC004` 的七个 direct caller 已分类为共享首将插入无主空城、旗揚げ、
  两种周期叛乱、攻方胜利、单驻将登用特例和劝告吞并；共享 `0x08009924`
  的 17 个上层 caller 也已按迁移、俘虏、战后、周期事件、剧本初始化/读取和
  外交等族划分。
- `gba_city_owner_transfer_caller_families_surface_080ac004()` 与 focused audit
  固定 direct caller、上层 xref、参数 bridge、函数体哈希、叛乱文本和公共状态
  写入。该 surface 不执行尚未 Python 化的独立事件本体。
- faithful `allow_war=True` COM 路径不调用旧 `_decide_neutral_expansion`
  兼容 shell。
- `0x080635F0` fresh/resume 月度路径、`0x08062F74` 势力表与 100 轮双随机交换、
  `0x020106A0` 缓存、`0x02013506` 进度和 `0x0801A4E0` sentinel epilogue 已接入。
- `0x0800FF0C` direct caller 仅 `0x0801A2AE/0x0801A06E`；普通势力每条目执行
  外层与嵌套两次，特殊势力和已确认 UI early-return 只执行外层。
- `0x0806202C/0x08062260/0x0806212C/0x08062234` 参数方向、mask 位与全部固定
  mask caller 已有 ROM 审计。
- `0x0801AA80` 已闭合 owner 主将条件预加入、`0x1030` city-chain capability
  过滤、不去重拼接和 `0x0800BE30` 稳定排序；不能再按旧断言去重主将。
- fixed-seed 六剧本 36 个月 target-slot 回归为 `4/4`：planner `4114`、决策
  `2188`、RNG 请求 `772647`，unexplained/raw mismatch/stale slot/chain issue
  均为 0。
- `0x08097734 -> 0x080097AC/0x08009640` 战前移出、
  `0x0805EA54 -> 0x08009924` 战后插城，以及攻方胜利
  `0x0808B7C4 -> 0x0805EE54 -> 0x080097AC` 清旧链后
  `0x0808B794 -> 0x080AC004` owner 转属已经接入。
- `0x0804CBD4 -> 0x08023780` 的 mode 表、readiness seed/write、
  `0x08023594` 评分、稳定降序、preview、skip gate 和 action-end readiness 清零
  已接入；整个 `HCOM_SYORI` 仍未闭合。
- `0x080BAF1C/0x080BAF44` sentinel 搜索、`0x080BB660/0x080BB714` active
  set/clear、`0x080BB7C8` 五 halfword raw summary，以及 `0x0804C818` 的
  readiness-to-active 前缀和共用 action-end 已接入；损坏 raw/mirror 不走 fallback。
- `0x0804C818` 的 owner-force 人控 byte、`0x0200FD28/0x030C` 分支、
  `0x0804C534/0x0804C594` 全委任窗口、`0x080B00D8` 返回和
  `0x0805BE58` linked-root runtime-B 写入已经桥接；raw input 与尚未执行的
  native return 必须显式提供。
- `0x0804C00C/0x0804C200` 的完整 ROM body、5/20 个 BL 顺序、主 chooser、
  lazy save/load widget、五项 command return bridge、cell activation 与
  load-success `0x080BAEA0` init-work clear 已接入；C3FC 可直接执行 C200，再在
  return `1` 时执行 BD8C。
- `0x0804BC54` 的三类 target、五个 friendly reject gate、enemy 7-entry table、
  shared-tail `0/1` 和 friend-root rebind 已可执行；17 个 BL 顺序与 runtime-A/B、
  init-work、global raw diff 已固定，BD8C executable mode 不重复 selected-root 写入。
- `0x08032EF0` primary-menu dispatcher 已接入：固定 11 项 descriptor/pointer、
  visible mapping、command-1 predispatch/rebuild、cancel 和 handler return；它自身
  不拥有 readiness、action-end、位置、route 或伤害写入；`0x08057008` 已作为
  executable 即时撤退接入，`0x0805815C` 的严格无城势力首将分支也已可执行。
  剩余具体边界是 `0x0805815C` 的其余分支、`0x08058E28`、出阵
  editor/materialize 和其余尚未闭合的 primary 下层本体。
- `0x0802C85C` enemy-target dispatcher 已接入：固定 7 项 command/pointer、
  internal second availability、target/sentinel 坐标、visible mapping、bx-r3 寄存器桥
  和 handler 完整返回；BC54 outer/inner 两次 builder 独立。七个具体 handler 已全部
  可执行：`通常/一斉/弩射/火矢/突撃/一騎/発石` 的 body、BL、caller、native return、
  RNG 与 raw diff 均有 fixture；这不包含命令选择优先级。
- `0x0803090C` 空格移动最终 tail 已闭合：完整 body、57 个 BL、两个 direct caller、
  chooser overlay 与 normal executor 两个独立 20-call RNG block、direct executor
  零 RNG、route score/work/reverse-direction 驻留、runtime-A/朝向不变及最终
  linked-root action-end 均有 ROM/raw fixture。`0x08027B3C` 的完整 caller 集证明其
  只属于 COM ladder，玩家普通链没有独立待机 handler。
- `0x0802F7B4` optional-contact target dispatch 已闭合：mode-1、六项 manual
  chooser、取消/重试、兵力阈值、later-equal weakest、13 个 BL、四个 caller、
  三条 native return 和 `0x08028CF0` 状态桥均有证据；移动确认/取消不走 fallback。
- `0x0802BF6C -> 0x0802BDB4 -> 0x0802BB14` 已接入 clicked-gate executable
  path；普通/特殊地图、冲车、发石车、失败零写入、两次 RNG、门值/action-end/cost
  和开门 mode tails 有 ROM/raw fixture。
- `0x0805AFA8` 已校正为 `runtime-B +0x15` 饱和减，`0x0805AFEC` 为活单位
  capped-to-100 加法；旧的相反解释已从当前文档和 Python 调用点删除。
- `0x0805BD98` 已校正为 linked-root runtime-B `+0x1A bit 0x08` 测试，不是
  `officer == root`；identity predicate 是 `0x0805A708`，member 因而继承 root
  active-head bit/readiness。`0x0805BDD0(root,value)` 已按 ROM 接为精确 set/clear，
  `0x08047770` 证明 bit 只在可见部署坐标写入后物化，init-work projection 不提前置位。
- 落雷 `0x08055CBC..0x08056388` 已按九段 ROM body/BL/caller 接入玩家 raw slot 7
  与 COM `0x08027960`；两者共用 `0x080562D4`，零候选只接受显式陈旧 scratch，
  不实现 fallback。
- 停战 `0x0805A528 -> 0x080CBB34` 的 `降伏勧告/開城/和議` 已接入三条
  executable handler。21 段 body、BL/caller、使者 `rand(100)` 与空列表陈旧栈、
  三套概率、支付/城市选择、结果字节、runtime-B/资源/route raw diff 均有 fixture；
  `0x08058FB0` 直接走 `0x080572A0`，再由 mark `1/0` 当场分流到完整
  `0x0805EA54/0x0805E788`，不使用高层城市 projection 冒充原生 apply。
- `0x08058EE8 -> 0x08057008` 即时撤退已按两段完整 ROM body、BL/caller、
  saved-LR、确认取消、mode-ring/selected 分流、action-end 与 members-first/root-last
  战略插城接入。
- `0x0805EA54` 的 occupancy/坐标、root 粮金、`0x0805E820` 百人兵/质量/兵装、
  root/member 脱链、`0x08009924` 插城、`0x0805CD38` reset、action-ended 和
  `0x08041028` 地形扫描已按 ROM body/BL/caller/hash/raw diff 完整接入。manual
  class-3 同 owner 单 root 的 mark-1 路径已连续执行该 apply；manual tag `0x0F`
  中立空城也已从 selector 连续执行到 `0x08009924 -> 0x080AC004 ->
  0x08057424 -> 0x0800947C`，精确验证 owner/head、force-city chain、
  `0x02013500+0x33C` 可见性 byte、finalize 四项 gate、势力首将 early return、
  runtime-A/B、battle/init/route/结果和 RNG。`0x0800947C` 非势力首将城头的摘链、
  重挂链首、flag 和官职槽替换深分支另有 focused fixture。异 owner 非空城不调用
  `0x0800997E` 且不转属。`0x0805746C` 的一至三项 linked scan 已固定 saved-next
  时点、direct/score mark、inactive `rand(0)`、最终追击标志和最后评分 pressure；
  mixed `[1,0,1]` 表按 index `2,1,0` 连续执行 member/root 的
  `0x0805EA54/0x0805E788`，全部 raw 状态与 RNG 次序有 focused fixture；追击尾的
  粮草、supply bit 和兵力损失同步 current-work/city/runtime-B raw 镜像。同 mode
  successor 在稳定同 owner 城的 mark `1` settlement、ordinary mark `0` 的 terminal/
  唯一后继摘链，以及 different-owner no-city `0x08057A20 -> 0x0805E618` 的
  terminal/唯一后继范围内已接入 fresh-head 循环；terminal dynamic metric successor
  也已接入。linked visible replacement 的 automatic/delegated 无 mode-next 边界已闭合；
  双候选 manual widget、replacement 后仍有 mode successor、bit `0x20` 非零且多
  ordinary 后继 selector、dynamic metric 后仍有后继、manual support selector 和其他
  class 仍开放。
- `0x08058EE8 -> 0x0805815C -> 0x08057AA8` 的 class 3、bit `0x20` 清零、邻城
  全为敌方、所属势力首将无城分支已接入；四段 body、逐 call-site BL、caller、
  saved-LR、prompt cache、两个 `0x08057A20` 落点、外层返回与失败零写均有
  ROM/Unicorn/raw-diff 证据。其余 `0x0805815C` 分支和 `0x08058E28` 仍开放。
- `0x08057AA8 -> 0x08057A20 -> 0x0805E788` 的无城势力首将整组退场已在
  `r2=r3=0`、runtime-B `+0x1A bit 0x0040` 未置范围内严格接入；零兵力
  `0x0805E4E4 -> 0x0805E2E0` 与正兵力 `0x0805E480`、member-first/root-last、
  active/retired 链、runtime-B、init reset/sentinel、occupancy、side bit 和零
  RNG/route 写入有 ROM/Unicorn/raw diff。`0x08009040` 已统一为所属势力 raw
  `+0x00` 首将判定，不是 linked-root 判定。
- 普通非势力首将 root 已在 `r2=r3=0`、资源位清零范围内严格接入；无 linked member
  时 mode-next 可为 terminal 或已验证后继，有 linked member 时另接受正兵力、无
  mode-next 的 visible replacement。零兵经 `0x0805E5AC`、正兵经
  `0x0805E618`；active/retired ring、runtime-B、init reset/sentinel、occupancy、
  不写势力首将专属 side-completion，以及 mark `0` 的 action-end 后 apply 顺序均有
  ROM/Unicorn/focused raw diff。`0x0805DBFC` 的 bit `0x20` 早退和唯一后继 bit/init
  重建均已闭合；`0x0805DAC4 -> 0x0805DD80` 的自动双候选选择、linked 重挂、字段
  复制、inactive init entry、occupancy 与旧 root 退场也已闭合。资源位、linked 双候选
  manual widget、replacement 后仍有 mode successor、`0x0200FDD8 != 0`、bit `0x20`
  非零且多 ordinary 后继 selector 与 `r2/r3 != 0` 仍是显式边界。
- 当前 strategic audit `227/227`、battle gameplay audit `83/83`；六剧本
  72 个月 turn regression 为 `5/5`，RNG 调用数 `154109`。
- player-text、210-case war launch、battle UI、四语言 interactive flow、四语言
  battle save/load 和 war-flow UI 均通过；war-flow 的资源写回 fixture 已同步 object
  与 authoritative city raw table，不再由战前武将移除时的 raw hydrate 覆盖测试输入。
- battle command-label regression 为 `34/34`，package reproducibility 为 `4/4`
  且包含 68 个脚本。battle AI command corpus 已补齐 exact 0x64-byte current-city-work
  fixture，当前仍在 scene-loop 的 init-work raw mirror 未物化处失败；battle resource
  regression 仍需协作者自备 `data/battle_terrain_resources/resource_02D.bin` 等提取素材。

下一轮应交付：

- 从战场 COM 的剩余独立边界中选择一个完整闭环：`0x0805815C` 的 bit `0x20`
  非零/选城/class `1/2/4/5` 分支、`0x08058E28`、出阵
  editor/materialize、完整 action priority 或 `0x080506E4` continuation。
  2C85C 七个 handler、32EF0 十一个 wrapper、落雷、`0x0804AE20`、`0x0803090C`、
  `0x0802F7B4` 和 `0x0802BF6C` 已闭合，但不得把这些局部 apply bridge 误报成
  战场 COM 完成。
- 继续以并列证据任务完成模拟器相同初态、相同 RNG 序列的逐月 target-slot
  对比。
- 更新 `TASKS.md`、`PROJECT_STATUS.md`、唯一技术事实源和相关测试。

## 重要模块身份

runtime package shell 以以下名称加载战略 AI：

```text
rotk_game.data.strategic_ai
```

探针必须 patch 这个模块对象。patch `rotk_game.game.strategic_ai` 会创建另一个
模块对象，无法观察 turn-manager 实际路径。

## 常用命令

运行纯 CSV runtime：

```powershell
Set-Location .\rom_free_csv_runtime
python -S run_game.py
```

运行 CSV 数据审计：

```powershell
Set-Location .\rom_free_csv_runtime
python -S csv_game_data_audit.py
```

使用本地 ROM 运行战略 COM focused instrumentation：

```powershell
Set-Location .\rom_free_csv_runtime
python -S _diag_com_war_current_codex.py
```

该诊断 helper 不是干净仓库的一部分，除非它被整理成长期维护的确定性审计。
不要新增一次性 `_diag` 文件来代替正式测试。

运行严格验证：

```powershell
Set-Location ..
python -S .\gba_strict_verify.py
```

运行 turn regression：

```powershell
Set-Location ..
python -S .\gba_turn_regression.py
```

运行一个短期 COM 策略案例：

```powershell
Set-Location .\rom_free_csv_runtime
python -S strategy_comparison.py --out-dir _local_diag --scenario 0 --force 11 --strategy com_builtin --difficulty advanced --history-mode shijitsu --max-months 36 --progress-months 0
```

`_local_diag` 已被忽略，不得提交。

## 上下文丢失后仍必须保留的事实

- 可玩的外部策略不是 GBA COM。
- 当前建模的 GBA COM 尚未整体重建完成。
- 目标城市、源城市、target planner caller/cadence、mask/filter 和 fixed-seed
  多年 target-slot 结果已闭合；模拟器逐月对比没有闭合。
- 战场机制可玩且有回归覆盖，但战场 COM 对等没有闭合。
- 部分事件已实现，但玩家可见事件日志没有全覆盖。
- 难度已经影响部分路径，但完整 ROM 难度行为尚未盘点。
- 当前策略矩阵没有证明天下统一。
