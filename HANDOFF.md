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

### Battle init-work raw provenance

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

对应 focused audit：

`audit_battle_init_work_provenance_080474bc_080bae44_080bb178`

它固定开机 DMA 清零 body hash、fresh scenario 初值、normalize 不补零、直接 caller、
非零 raw 写入范围、scene gate、首空 slot、root-only、fresh active、opaque bytes
保留和缺 raw 严格失败。

## 下一项工作

继续闭合 `gba_battle_ai_regression.py` scene-loop 的 exact
`0x0200F450` current-battle-work raw 生产链。

当前首次失败：

```text
gba_battle_scene_main_loop
  -> _battle_turn_order_post_mode_tail_0804ce28
  -> gba_battle_result_conversion_0804ae20
  -> _battle_result_exact_raw_work

ValueError:
0x0804AE20 requires exact 0x0200F450 current-battle-work raw mirror:
expected 0x1F8 bytes, got 0
```

调查顺序：

1. 检查 `gba_battle_ai_regression.py::_base_battle_state/_scene_loop_state`、
   `rom_free_csv_runtime/battle_loop.py::gba_battle_result_conversion_0804ae20`、
   stage-transition 初始化和 war-launch 的现有 raw producer，避免重复实现。
2. 固定 `0x0804CE28` 首次读取的准确偏移、`0x0804AE20` 的 caller/BL 顺序、
   `0x1F8` work 的生产 caller 和进入首回合前的写入范围。
3. 用 ROM 反汇编和最小内存前后差分确认初始化链；不能直接塞
   `bytes(0x1F8)`，不能生成默认 winner/state，也不能复用 current-city-work。
4. 让 Q09 fixture 显式执行该真实链；在它越过此边界后，只报告出现的下一处真实
   严格边界，不顺手添加 fallback。
5. 增加 focused audit，跑 battle gameplay、Q09、war-launch matrix、compile/import，
   同步 `TASKS.md`、`PROJECT_STATUS.md`、本文件、`docs/TESTING.md`、
   `docs/STRATEGY_AND_BATTLE_STATUS.md` 和唯一技术事实源。

该项闭合不等于完整战场 AI 已完成。战场行动优先级、失败分支、battle/round/mode
结束语义，以及 `0x0805815C` 其余分支、`0x08058E28`、`0x0804B7F4`、
`0x080506E4` 等仍按 `TASKS.md` 开放。

## 当前验证结果

本轮实际结果：

```text
focused init-work provenance: OK
battle gameplay audit: 94/94 OK
battle init smoke: problems=[]
war launch matrix audit: checked=210 OK
strict save/schema regression: 4/4 OK
tracked Python in-memory compile: 110/110 OK
package reproducibility regression: 4/4 OK
gba_battle_ai_regression.py: FAILED at missing exact 0x1F8 current-battle-work raw
```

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
