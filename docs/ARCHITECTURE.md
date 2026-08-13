# 架构说明

## 文档层级

- `GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md` 是 ROM 地址、字段、
  公式、调用链和状态机的唯一技术事实源。
- `PROJECT_STATUS.md` 记录各子系统的当前完成范围。
- `REMAINING_BOUNDARIES.md` 是整部 ROM 重建的唯一剩余边界总账。
- `TASKS.md` 记录当前迭代和实际验证结果。
- 本文件只说明仓库布局和模块责任，不覆盖上述文档。

## 仓库布局

```text
.
|-- README.md
|-- PROJECT_STATUS.md
|-- TASKS.md
|-- HANDOFF.md
|-- CONTRIBUTING.md
|-- docs/
|   |-- ARCHITECTURE.md
|   |-- REMAINING_BOUNDARIES.md
|   |-- TESTING.md
|   |-- STRATEGY_AND_BATTLE_STATUS.md
|   |-- ROM_RESEARCH_GUIDE.md
|   |-- LOGGING_REQUIREMENTS.md
|   |-- TRACED_FORMULAS.md
|   `-- GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md
|-- rom_free_csv_runtime/
|   |-- run_game.py
|   |-- game_loop.py
|   |-- turn_manager.py
|   |-- commands.py
|   |-- strategic_ai.py
|   |-- battle_loop.py
|   |-- game_data/
|   `-- docs/
`-- gba_*_regression.py and audit helpers
```

根级 regression/audit 脚本假定 `rom_free_csv_runtime/` 是同级目录。除非同时
更新全部 import 和 path fixture，否则保持该布局。

## Runtime 启动流程

```text
rom_free_csv_runtime/run_game.py
  -> 验证 game_data/ manifest 和 required CSV file
  -> 安装 rotk_game package shell
  -> 以 rotk_game.data.* 导入 runtime module
  -> 创建 SangokushiGame
  -> 标题/剧本/势力选择
  -> GameState + TurnManager
  -> 战略回合与战斗
```

runtime 特意设计为不依赖 ROM。audit 脚本可以用本地 ROM 验证地址，但正常游戏
不得读取 ROM。

## 主要模块责任

### `rom_free_csv_runtime/run_game.py`

- CLI entrypoint。
- CSV data-pack 验证。
- dynamic package shell 安装。
- 语言和 asset-directory 选择。

### `rom_free_csv_runtime/scenario_data.py`

- 剧本 metadata 和加载。
- 把 CSV record 转换成 runtime state。
- 通过 normalized runtime structure 应用史实/假想设置。

### `rom_free_csv_runtime/structures.py`

- high-level city、officer、force、battle 和 game-state object。
- 必须与精确 helper 使用的 raw record mirror 同步。

### `rom_free_csv_runtime/runtime_codec.py`

- raw runtime encode/decode 行为。
- width、endianness、sentinel 和 schema 边界。

### `rom_free_csv_runtime/turn_manager.py`

- 战略回合顺序。
- 玩家与 COM 势力 dispatch。
- 月结/年结/定时任务整合。
- 势力 lifecycle 和胜利检查。

### `rom_free_csv_runtime/commands.py`

- 玩家战略命令和许多已解码 low-level helper surface。
- 城市 policy、人事、军事、外交、情报、请求、访问、注册、selector、formatter
  和 presenter 行为。
- 文件较大；贡献必须标明地址族，并避免宽泛 refactor。

### `rom_free_csv_runtime/strategic_ai.py`

- GBA COM 城市命令、外交、目标、同盟和战争发起 surface。
- faithful `allow_war=True` 路径和仅用于兼容的 direct AI surface。
- target planning 仍是主要开放边界。

### `rom_free_csv_runtime/auto_player_strategy.py`

- 项目自建的外部自动玩家。
- 不是 GBA COM。
- 必须明确其 policy 和信息边界。

### `rom_free_csv_runtime/annual.py`

- 年度经济、定时工作和年度事件处理。

### `rom_free_csv_runtime/strategic_events.py`

- 反叛、出奔等战略事件 processor。

### 战斗模块

- `battle_data.py`：战斗 record 和常数。
- `battle_terrain.py`：地图 layer 和地形语义。
- `battle_init.py`：单位/部署初始化。
- `battle_route.py`：路线和候选生成。
- `battle_move.py`：移动验证和 apply。
- `battle_contact.py`：接触和移动触发效果。
- `battle_loop.py`：战场命令、COM action、round 和结算。
- `battle_display.py`：玩家可见战术呈现。

### Save 与 RNG

- `save_load.py`：独立 runtime persistence。
- `rom_rng.py`：runtime 逻辑使用的 ROM 风格 RNG provider。
- save state 必须保存 RNG continuation。

### 文本与 localization

- `localization.py`：runtime 语言选择和玩家文本。
- `reference_text.py` 与 CSV 文本：source/reference mapping。
- 内部诊断地址和 Python 字段名不得泄漏到正常玩家输出。

## 数据布局

`rom_free_csv_runtime/game_data/` 是正常 runtime 唯一的数据根目录。

重要内容：

- `scenarios.csv`：剧本列表。
- `static_cities.csv`：城市 topology 和静态 metadata。
- `game_text.csv`：runtime source 和翻译文本。
- `ui_text.csv`：项目自建界面文本。
- `battle_terrain_layers.csv`：战场地图 layer。
- `scenarios/`：逐剧本 city、force、officer 和 runtime record。
- `runtime/`：以可读 CSV 保存的 raw template 和 runtime table。
- `manifest.json`：canonical entry size/hash inventory。

不得用二进制 runtime table 作为捷径。

## 状态同步规则

许多精确 helper 操作 raw byte，而可玩 runtime 使用 Python attribute 和
collection。只有全部 owned view 同步，mutation 才算完成：

- high-level object attribute。
- raw city/officer/force record。
- force city 和 officer chain。
- global work byte 或 contact matrix。
- cached selector 或 current-city state。
- 持久化时的 save payload。

测试应在 mutation 后同时断言两种 view。

战斗 init-work 还具有一条更严格的 ownership 规则：`0x020221FC` 的精确
`0x280` bytes 同时由 `BattleState.battle_template_init_block` 和
`GameState.gba_last_battle_init_block_raw` 持有。active set/clear/summary 写入后必须
同步两份 raw 与 decoded entry；非空 raw 长度错误或两份 raw 分叉时直接失败，不能
补零、重建或任选一份作为 fallback。`base+0x170` sentinel 属于同一 raw block，
但不属于 22 条真实 entry。`battle_template_payload` 则是解压到 `0x02030000`、经
`0x080BAEFC` 上传到 VRAM 的图形资源，绝不是 init-work 来源。war launch 只接受
caller-owned 精确 raw，再按 `0x080B7FAC -> 0x0805A924 -> 0x080BB178` 为每个
packet row root 做首空插入；linked member 不占 init entry，缺 raw 时直接失败。
fresh scenario 的唯一零块来源是开机链
`0x080000C0 -> 0x0807F55C -> 0x0800020C` 对全部 EWRAM 的 DMA3 清零；场景构造器
显式重放该 lifecycle event。normalize 只验证“空或精确 `0x280`”，不会把缺失或短块
补成零块；save hydrate 和运行中状态也不得借用开机事件。

同一开机事件也是 `0x0200F450` current-battle-work 的初始 backing raw 来源。战争
finalizer `0x080969F0` 只写 `+0x07=target_city`；fresh 非 blocked 场景由
`0x0804AA38 -> 0x080476C0 -> 0x08047578` 写固定字段、风向/风态、六个 mode
force-head cache、220 格 occupancy 和尾部工作区，Python 在其后重放已经物化的
`0x08047770 -> 0x0803E078` 占位写。GameState/BattleState 两份 `0x1F8` raw 必须
精确相等；normalize、stage transition 和 result converter 都不补零。runtime flag
bit `0x20` 是保存态继续路径，不执行 fresh RNG。blocked-city 先由
`0x080414EC` 从 `0x0201A9A4 + city*0x64` 向 `0x0200F3EC` 精确复制 100 bytes；
该 helper 不消费 RNG，也不写 current-battle、terrain、route 或其他持久 raw。随后
`0x08047578` 只消费 `rand(6),rand(3)` 并按 mode ring 重建 occupancy；普通城仍是
`rand(5),rand(6),rand(3)` 和部署 overlay。saved table 缺失、长度不精确或两份
current-city raw 分叉时直接失败，不生成默认行。

## 战略 COM 数据流

```text
TurnManager
  -> execute_strategic_com_turn
  -> upper city-buffer and diplomacy surfaces
  -> city command tail
  -> StrategicAI._decide_war
  -> upper random gate
  -> force target slots
  -> candidate count/filter
  -> target-city resolver
  -> source-city filter
  -> formation/resource staging
  -> war launch
  -> battle scene
```

尚未重建的 target planner 位于局部闭合的 target-city 和 source-city helper 上游。

## 战斗数据流

```text
war launch packet
  -> battle terrain/resource loader
  -> deployment/unit construction
  -> side turn and unit selection
  -> route/move or command selection
  -> action resolution and status mutation
  -> battle-end checks
  -> strategic settlement, capture, and city ownership
```

战斗机制和战场 COM 共享状态。修改任何一侧时，都要保持 action/route/RNG 顺序。

## 测试层级

- 静态源码检查：expected entrypoint、地址和文档。
- focused smoke：针对单一边界的小型 synthetic state。
- regression fixture：确定性剧本或 snapshot。
- playthrough：从启动到战略/战斗行为的命令流程。
- long-run matrix：多月 emergent strategic behavior。
- emulator differential：固定 fixture 下比较 GBA raw 或可见输出。

低层测试通过不能替代高层验收。
