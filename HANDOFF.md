# 新会话交接说明

本文档只描述当前可继续工作的状态，用于新的 Codex 会话或人工协作者接手。

## 仓库

- GitHub：`https://github.com/gymzatan/RotK-GBA-Decompilation`
- 分支：`main`
- 本机唯一工作目录：
  `D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\RotK GBA Decompilation`
- 本机只读 ROM fixture：
  `D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\Sangokushi (Japan).gba`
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

> 把当前战略 COM、战场 COM、玩家可见事件日志、难度差异和策略比较阶段完整
> 收口；每轮迭代更新任务清单、实现文档和实际验证结果，同时保持 GitHub 协作
> 仓库干净可复现。

可玩、局部 smoke 通过或一条地址链闭合，都不等于整个战略 COM 或战场 COM 已完成。

## 开始前必须完整阅读

按顺序阅读：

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
- load-success `0x080BAEA0` 无条件清 `+0x0C`。
- `0x080B7FAC` 为所有 row member 写 runtime-B linked-root/class，但只让每个 row
  root 经 `0x0805CC94 -> 0x0805A924 -> 0x0805A8E0 -> 0x080BB178` 插入
  init-work 首个空 real entry。linked member 不占 init entry。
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
  防止把未执行的部署写误判成 AI 空 ring。

对应 focused audit：

`audit_battle_init_work_provenance_080474bc_080bae44_080bb178` 与
`audit_battle_blocked_city_restore_080aa790_080414ec`

前者固定开机 DMA 清零 body hash、fresh scenario 初值、normalize 不补零、直接 caller、
非零 raw 写入范围、scene gate、首空 slot、root-only、fresh active、opaque bytes
保留和缺 raw 严格失败；后者固定五段 ROM body、16 个 restore caller、BL/literal/
saved-LR、blocked bit 组合、100-byte raw diff、两次 RNG 和无关 raw 零写。

## 下一项工作

继续闭合 `0x08057F54` 的人控、非委任同侧 non-primary support-ring。自动/委任
support-ring 已闭合；selected 全军 `0x08058D70 -> 0x080585C0 -> 0x08058BAC`
的 outer/shared/current-primary 桥也已闭合，但进入尚未闭合的人工 support 形态仍严格拒绝。

当前严格边界：

```text
0x08058EE8 player primary retreat wrapper
  selected = MEM16[0x0200FA3C]
  if MEM8[0x0200F3EC + 0x10] == 0:
      0x08058E28()                         # 二级分派已闭合
        if battle_class(selected) != 0:
            0x0805815C(selected)            # 该入口仍 explicit lower trace
        elif runtime-B +0x1A bit 0x20 == 0:
            0x08058330(selected)            # 完整控制流与 menu-result 0 apply 已闭合
        else:
            0x08058D70(selected)            # outer/shared/current-primary 已闭合；manual support 开放
  elif battle_class(selected) == 0:
      0x08057008()                         # executable，已闭合
  else:
      0x0805815C(selected)                 # 声明范围内 executable

Python key:
executable_normal_retreat_dispatch_08058e28
```

当前已经固定：

- `0x08058E28..0x08058E88` SHA-256
  `e196fba95505bec6b86f073236f8f156422af8eaa52c16707f585573ead0e1f5`，唯一直接
  caller `0x08058F28`，BL 为 `5C558,5BEA8,58D70,58330,5815C`，三处 literal 都是
  `0x0200FA3C`；它没有参数或有语义返回值。
- `0x08058330..0x080583D0` SHA-256
  `b133f6d7dee7d351cc576c99841c20e0cb76af269a0215a3213a58675f7f665c`。菜单
  `0x08058294(0x081E4A74)` 返回 `0xFFFF` 时零写；返回 `0` 时精确执行
  `0x0805B044 -> 0x0805C194 -> 0x0805ECA4(actor,0)`；其他值先检查
  `0x080AC458(5,current-city)`，无候选只显示消息，有候选才到 `0x0805815C`。
- menu-result `0` 会清 linked-root readiness、置 action-end，并执行 members-first/
  root-last 战略结算；位置退出战场但 facing 不变，不写 target/hit/damage/contact，不清
  route-work，不调用 RNG。取消、无候选、显式开放 lower trace 都经 raw state diff 证明零写。
- `0x08058D70..0x08058E28` 的完整 body/hash、九个 BL 和唯一 caller 也已固定；
  `0x080AC458 == 0` 与菜单 `0xFFFF` 是零写 return。菜单非零执行 `0x0805899C`；
  菜单 `0` 执行 `0x080585C0 -> 0x08058BAC`。`0x080BF948` 虽返回候选城市字节，
  `0x080585C0` 只在栈上比较 `0xFF` 并向 caller 返回布尔值，不写 battle work，也不把
  城市 id 传给 shared tail。
- 遗留 `_battle_ai_all_army_retreat_target_selector_080585c0` 已删除“无输入时选择第一个
  城市”的 fallback；高层命令没有显式目标时保持未决。
- `0x0805899C..0x08058B30` 共 `0x194` 字节，SHA-256 为
  `ea39b85135d9b4947b97c710b15c7a3aba4789bda8b7f7d75d429751486441be`，唯一直接
  caller 是 `0x08058E1A`。它先用 `0x0800A9E4(0x10)` 建待机武将表，再建 selector-5
  城市表；无待机武将、无城市、选城 `0xFF`、子集 picker 返回 `0/0xFFFF` 都按 ROM
  原分支返回。
- `0x080583D0` 的人工/自动选城已接入：只有
  `0x0805C5DC(actor) != 0 && 0x0805BE20(actor) == 0` 才消费显式
  `0x080BF7D8` 结果，否则走 `0x08057944`；同 owner tag `0x0D`，中立 tag `0x0F`。
- `0x080AF9BC` 的 u16 返回和 `0x02010A10` bitmap 是两个独立输出。严格入口只在返回
  为正且非 `0xFFFF` 时读取长度等于 wait-count 的 byte bitmap，并只对非零项调用
  `0x080588EC`；不把返回值解释成选中数量，也不补默认武将。
- `0x080588EC..0x08058948` 完整 SHA-256 为
  `14e4c66a55349b5a4eddc8eb6526b9858f314fbf0fac059408a04f9b01cc4444`；三个直接 caller
  是 `0x08026622/0x08058B0C/0x08058C3E`，BL 顺序为
  `0x080097AC -> 0x0805CD38 -> 0x0805BC70 -> 0x0805A924 -> 0x0805746C`。
  Python 在 `0x0805746C` 后用已闭合的 `0x08009924` 同步目标城战略链；这是该 ROM
  移城链的持久化投影，不是 fallback。
- focused raw diff 固定：选择一名预备武将时 runtime-A、runtime-B 和源/目标城市投影
  改变；battle global、current-city work、route-work 和当前行动武将的位置、朝向及动作
  字段不变。`0x0805899C` 本体不直接调用 RNG；被选中的每个 `0x080588EC -> 0x0805746C`
  按其原生追击路径消费 RNG，当前单武将 fixture 消费一次。
- selected 全军 shared tail 严格保持原顺序：全部待机武将经独立 mode-1
  `0x080583D0 -> 0x080588EC`，俘虏经独立 `0x08058760 -> 0x080411FC`，最后 current root
  直接进入 `0x08058064(actor, selector5-list, 0)`。三类 selector 输入不能复用 BF948。
- `0x080411FC` 已按 `0x08009D94 -> 0x08009C04/0x08009C44 ->
  0x080093C8/0x080092FC` 同步源/目标 captive head、runtime-A next、`+0x09` 城市栏和
  `+0x10` 的 `0x0200/0x0800` 位；actor `0xFFFF` 分支按 getter/subtract/getter/subtract/
  add/add 顺序搬运金粮并同步 43 条城市表。
- 父级在首个真实写入前用状态副本从同一 RNG seed 预演，提交后核对 RNG；BF948 取消、
  等待批量迁移、俘虏链、资源搬移、current-root apply 与结果 bytes 均有 focused raw diff。

严格 Python 输入：

```text
all_army_menu_result_08058294 = 0
executable_all_army_retreat_08058d70 = {
    preselector_result_080bf948,
    waiting_target_city_result_080bf7d8,     # 仅存在等待表时读取
    prisoner_target_city_result_080bf7d8,    # 仅存在俘虏链时读取
    current_root_target_city_result_080bf7d8,
    manual_successor_selector_indexes_080af594,
    scene_active_0201ce48,
    scene_active_0201ce70,
}
```

下一轮调查顺序：

1. 从 `0x08057F54` 四个 non-primary mode 的扫描 body 和 caller 重新固定人工 gate；确认
   `0x08057AA8(...,r3=1)` 在 human/nondelegated 时传给 `0x080BF948/0x080BF7D8` 的完整参数。
2. 固定每个 support root 的 saved-next、selector 返回 `0/1`、取消后是否继续 ring、以及
   `0x08057F54` 忽略 callee 返回的精确含义。
3. 为每次实际 UI 调用设计独立显式输入；缺输入、返回 `0xFF`、无目标、无路径或资源不足
   必须在首个 gameplay 写入前按 ROM 原分支返回或拒绝。
4. 记录 runtime-A/B、city record/table、battle global、current work、route、位置、
   result bytes、action-end 和 RNG 的完整前后差分，并保持父级 state-copy 原子预演。
5. 增加 focused raw diff 后再跑完整 battle gameplay、Q09、war-launch matrix、
   save/schema、source-only 和 package regression，并同步全部当前状态文档。

该项闭合不等于完整战场 AI 已完成。战场行动优先级、失败分支、battle/round/mode
结束语义，以及 `0x0805815C` 其余分支、`0x0804B7F4`、
`0x080506E4` 等仍按
`TASKS.md` 开放。

## 当前验证结果

本轮实际结果：

```text
focused player normal-retreat 0x08058E28/0x08058330/0x0805899C/0x08058D70/0x080585C0/0x08058BAC: OK
ROM full-body/BL/caller anchors 0x080588EC/0x0805899C/0x08058D70/0x080585C0/0x08058BAC: OK
battle gameplay audit: 97/97 OK
battle init smoke: problems=[]
war launch matrix audit: checked=210 OK
strict save/schema regression: 4/4 OK
four-language battle save/load audit: OK
tracked Python in-memory compile: 110/110 OK
package reproducibility regression: 4/4 OK
gba_battle_ai_regression.py: 6/6 OK, actions=30, attacks=21,
  manifest=9fffd831eaf04db60b804752ba771d18c20a98160b5c731f2dac4061644a32bf
package deterministic zip: size=3186260,
  sha256=70f6c28fce9125ef323dca248f4da5e41be033e282b8c77e8fb9fbacbdf2bc1b,
  manifest=7771927b51f5156e41625f71d1d17180cf06c7ed5350e6f6b5faf4343bce9af8
source-only: py_compile=68/68, package import=68/68, entrypoints=13/19,
  manifest=7c2fcc3ce16ed2b9e7482725ea14ddb65a3c549716b6aa5944597fb0fb7fa357
```

source-only 仍失败的六个入口为 `gba_quality_corpus.py`、
`gba_playthrough_regression.py`、`gba_rng_fixture_regression.py`、
`gba_wram_snapshot_corpus.py`、`gba_save_payload_corpus.py` 和
`gba_manual_parity_regression.py`；不得添加缺省 fixture 或 fallback 掩盖。

最近仍有效的长期战略 baseline：

```text
gba_turn_regression.py --forbid-rom:
  scenarios=6, months=72, manifest=5/5, RNG calls=154471

gba_turn_regression.py --target-slots:
  scenarios=6, months=216, manifest=4/4,
  planner=4108, decisions=2140, RNG requests=614049,
  five slot/raw/chain invariant counts=0
```

`gba_strict_verify.py` 全入口仍会先在既有、与本轮无关的
`0x0805C194 requires a materialized linked-root id` smoke 边界失败；本轮只单独执行并
通过 `battle_init_smoke()`，不要把全入口写成已通过。

## 常用命令

从仓库根目录：

```powershell
python -S gba_battle_ai_regression.py
python -S -c "import gba_strict_verify as v; p=v.battle_init_smoke(); print(p); raise SystemExit(1 if p else 0)"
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
