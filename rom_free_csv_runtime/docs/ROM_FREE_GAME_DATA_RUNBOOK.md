# 三国志 IV CSV-only 运行包

这个目录是独立运行包。运行游戏只需要本目录里的 Python 文件和 `game_data/`，不需要 ROM、模拟器、素材提取目录、图片、音频或二进制运行表。

运行包内不保留 `gba_` 前缀脚本，也不保留旧的 `gba_csv_game_data/` 数据目录。当前默认数据目录只有 `game_data/`。

随机数由运行包内的 `rom_rng.py` 提供；保存游戏时会写入当前 RNG 种子，继续游戏会恢复该种子，以保证读档后的随机流程从同一位置继续。

## 运行

在 PowerShell 里进入本目录：

```powershell
Set-Location .\rom_free_csv_runtime
```

启动游戏：

```powershell
python -S run_game.py
```

指定语言：

```powershell
python -S run_game.py --lang chs
python -S run_game.py --lang cht
python -S run_game.py --language ja
python -S run_game.py --language en
```

不指定语言时默认简体中文。主菜单也可以在简体中文、繁體中文、日本語、English 之间切换。语言选择页固定使用多语言标题和提示，选项使用各自语言名称显示：`简体中文`、`繁體中文`、`日本語`、`English`。

选择剧本后会直接进入合并后的登场势力/选择势力页面，同一页显示剧本年月、剧本名、可选势力、君主、城市数和武将数。

天下地图使用 `[城市名:势力名]` 标签显示每个城市，空城显示为 `空`，并按全角字符宽度对齐。

## 战争和战场

军事菜单的 `战争` 会先选择目标城市，再选择最多 5 支出征部队和携行物资。出征候选表会显示姓名、兵力、五项能力、忠诚、士气、训练、步兵/弓兵/骑兵/水军适性和默认兵种。出征队列、战场地形层、初始天气/风向和战斗单位都从 `game_data/` 与当前游戏状态生成，不需要 ROM 资源或模拟器。进入战场后，`查看战场` 会显示 20x11 战场格、X/Y 坐标、攻守双方标记、地形图例和双方部队状态。

战场状态表包含地图标记、姓名、坐标、兵种、兵力、士气、训练、`行动力`、`行动`、`移动` 和异常状态。`行动` 为可时，该部队本战斗回合还能执行普通攻击、一齐攻击、突击、火箭、挑衅、倒戈、虚报、离间、混乱、连环、灭火、城门修复、火计、落石、一骑讨、弩射、投石、工兵陷阱、天气变化或风向变化。`移动` 为可时，该部队本战斗回合还能移动一次。移动只消耗 `移动`；攻击和战法类命令消耗 `行动`。已经消耗对应状态的部队不会再出现在该命令的武将选择表里。战场命令的行动武将选择表会显示同样的地图标记、坐标和行动状态，方便对照战场格。

战场主菜单使用分组结构：`移动` 直接执行移动，`攻击` 下包含普通攻击、一齐攻击、突击、火箭、一骑讨、弩射和投石，`计略` 下包含挑衅、倒戈、虚报、离间、混乱、连环、火计和落石，`支援` 下包含灭火、城门修复、工兵陷阱、天气变化和风向变化。`情报` 会显示战场和全体存活部队列表，选择部队后显示阵营、势力、坐标、兵种、部队成员、兵力、行动力、行动/移动状态、武将能力、士气、训练和异常状态；该命令只读信息，不消耗行动。

移动和地图目标类命令会先显示带编号标记的战场格，再用编号选择目标格；目标表显示地图标记、坐标、地形、目标和判定信息。移动后若触发接敌、陷阱或其他即时战场事件，事件结果会跟在移动结果后直接显示。普通攻击和其他武将目标类命令会显示可选目标表和战场格标记。倒戈会先选择目标部队，再显示该部队中可倒戈武将的兵力、忠诚和成功率。普通攻击只接受当前可攻击列表里的邻接敌军作为目标；没有邻接敌军时只显示战场和可读提示，不会要求输入武将 ID，也不会显示内部 reason 字段。战争和战场菜单不会把内部地址、调试标记、实现字段名或未本地化 reason 直接显示给玩家。

`结束战斗回合` 会结束本方当前战斗回合，让敌方按战场 AI 执行一轮行动，并显示敌方移动、普通攻击、一齐攻击、突击、弩射、投石、火箭、火计、落石、混乱、连环、虚报、挑衅或待机的战斗经过；相邻敌军在没有可执行的一齐攻击或突击时会回到普通攻击，不会被火计、落石等地图计略抢走接触战。随后处理混乱/连环的自然恢复或负担加重，进入下一战斗回合并恢复双方存活部队的 `行动` 和 `移动` 状态。`撤退` 会按整方撤退结算；手动命令若击破一方最后存活部队，会立即执行战略结算并退出战场。战斗结算会显示战斗回合、行动数、胜负结果、胜方、攻守双方剩余兵力和城市归属变化。

默认读取：

```text
game_data/
```

也可以显式指定数据目录：

```powershell
python -S run_game.py --asset-dir .\game_data
```

## 数据

`game_data/` 是可读 CSV 数据包，格式标识是：

```text
asset_format = sangokushi_csv_game_data
```

运行文本在：

```text
game_data/game_text.csv
```

这张表只保留运行需要的字段：`string_id`、`text_type`、`text_ja`、`text_chs`、`text_cht`、`text_en`、`format_signature`、`control_signature`。带地址、offset、长度和来源计数的来源对照表不放在这个运行包里。

`game_data/runtime/global_02013500_template.csv` 保存 ROM `0x08219238` 的
`0x02013500` work-area 初始化模板，运行时从这份文本 CSV 初始化 raw mirror，
不读取 ROM 文件。

`game_data/runtime/raw_runtime_tables.csv` 保存假想模式随机 setup 需要的
profile 表、custom profile 表和六个剧本的 officer runtime-A 表，均为文本 CSV。

## 策略比较

`strategy_comparison.py` 用真实剧本和初始主角比较 `player_fast_unify` 与 `com_builtin` 两种策略。`player_fast_unify` 是外部自动玩家策略，不是 GBA 内置 COM AI；它按可见地图和本城在野候选信息评分，并通过 runtime 命令执行战争、移动、登用、输送、征兵和训练。`com_builtin` 由 `TurnManager` 调用 decoded COM 回合路径：非战争城市工作走 `0x08019FA8/0x08011BE8/0x0801A084`，并物化 `0x02010A10` work-RAM marker 供资源平衡读取；`StrategicAI` 只承载 ROM-backed 战争/同盟 selector。比较报告不会写入 `[策略评分]`、`attacker_power`、`defender_power` 或 raw score 诊断，交互日志只保留 `[模拟输入]`、`[输出]` 和玩家可见/公共可见 `[事件]`。`D0:52B4` 城市自然衰减只写入内部月度衰减记录，不作为 `[事件]` 输出。

每个报告文件名包含剧本、主角名、策略和难度；`summary.md` 与 `summary.json` 汇总胜率、超时、平均月数、战斗数和动作数，并在逐主角表列出双方月数、战斗数和最终自城数。详细规则见 `docs/STRATEGY_COMPARISON.md`。

```powershell
python -S strategy_comparison.py --out-dir strategy_reports --max-months 420 --resume
```

## 审计

运行：

```powershell
python -S csv_game_data_audit.py
python -S player_text_source_audit.py
python -S war_flow_ui_audit.py
python -S war_launch_matrix_audit.py
python -S battle_ui_audit.py
python -S battle_interactive_flow_audit.py
python -S battle_gameplay_audit.py
python -S battle_save_load_audit.py
```

其中 `battle_gameplay_audit.py` 需要协作者自备并由 Git 忽略的
`Sangokushi (Japan).gba`；它不属于干净克隆可直接通过的审计。

当前通过结果：

```text
CSV game data audit OK
asset_dir=<repository-root>\rom_free_csv_runtime\game_data
entries=32 manifest_sha256=a4411ff58fafae214eed2e87770a25b5943e6e49518a60ad2cfb1abca37d0b30
reference_texts=1344
scenario=0 date=189/12 cities=43 active_forces=18 officers=108
scenario=1 date=194/11 cities=43 active_forces=16 officers=138
scenario=2 date=201/10 cities=43 active_forces=8 officers=150
scenario=3 date=208/9 cities=43 active_forces=10 officers=179
scenario=4 date=221/4 cities=43 active_forces=3 officers=169
scenario=5 date=235/2 cities=43 active_forces=3 officers=147
player text source audit OK
war flow UI audit OK
war launch matrix audit OK: checked=210
battle UI audit FAILED: chs direct-wrapper fire_stratagem order-dependent fixture has no candidates
battle interactive flow audit OK
battle gameplay audit: requires a contributor-provided ROM
battle save/load audit OK
```
