# 三国志 CSV-only 运行说明

这份说明对应当前的可运行版本：游戏本体直接加载 `rom_free_csv_runtime/game_data/` 里的 CSV 文本数据，不读取 GBA ROM，不读取模拟器，不读取运行用二进制表，也不需要图像或音频素材。

## 当前结论

正常运行只需要：

- Python 源码文件
- `rom_free_csv_runtime/game_data/`

正常运行不需要：

- `.gba`
- BizHawk、mGBA 或其他模拟器
- `gba_extracted_assets/`
- `gba_game_data/`
- `.bin` 运行表
- PNG/BMP/PGM 图像
- MID/MIDI/WAV/M4A 音频

`gba_game_data/` 现在只是生成 CSV 包时的中间来源，不是游戏默认运行目录。
`gba_csv_game_data/` 也只属于开发/打包流程，不是当前根目录入口的默认运行目录。

## 运行游戏

在 PowerShell 里进入目录：

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4
```

直接运行：

```powershell
python -S run_game.py
```

`run_game.py` 默认会读取：

```text
rom_free_csv_runtime/game_data/
```

也可以显式指定：

```powershell
python -S run_game.py --asset-dir .\rom_free_csv_runtime\game_data
```

启动时可以指定界面语言：

```powershell
python -S run_game.py --lang chs
python -S run_game.py --lang cht
python -S run_game.py --language ja
python -S run_game.py --language en
```

不指定时默认简体中文。主菜单里也有 `语言 / 言語 / Language` 选项，可以在简体中文、繁體中文、日本語、English 之间切换。语言选择页固定使用多语言标题和提示，选项使用各自语言名称显示：`简体中文`、`繁體中文`、`日本語`、`English`。

选择剧本后会直接进入合并后的登场势力/选择势力页面，同一页显示剧本年月、剧本名、可选势力、君主、城市数和武将数，不再先停在单独的剧本说明页。

天下地图使用 `[城市名:势力名]` 标签显示每个城市，当前势力城市前带 `*` 标记，空城显示为 `空`，未知所属显示本地化未知势力，并按全角字符宽度对齐。

如果 CSV 数据包在别的位置：

```powershell
python -S run_game.py --asset-dir D:\Somewhere\game_data
```

启动器会检查 `manifest.json`，只接受：

```text
asset_format = sangokushi_csv_game_data
```

如果误指到旧的 `gba_game_data/` 或 `gba_csv_game_data/`，会拒绝启动，因为这些目录不是当前独立运行包的数据格式。

## 策略比较

`rom_free_csv_runtime/strategy_comparison.py` 用真实剧本和初始主角比较 `player_fast_unify` 与 `com_builtin` 两种策略。`player_fast_unify` 是外部自动玩家策略，不是 GBA 内置 COM AI；它按可见地图和本城在野候选信息评分，并通过 runtime 命令执行战争、移动、登用、输送、征兵和训练。`com_builtin` 走 `StrategicAI` 和 `TurnManager` 的建模 COM 回合路径。比较报告不会写入 `[策略评分]`、`attacker_power`、`defender_power` 或 raw score 诊断，交互日志只保留 `[模拟输入]` 和 `[输出]`。

每个报告文件名包含剧本、主角名、策略和难度；`summary.md` 与 `summary.json` 汇总胜率、超时、平均月数、战斗数和动作数。详细规则见 `rom_free_csv_runtime/docs/STRATEGY_COMPARISON.md`。

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime
python -S strategy_comparison.py --out-dir strategy_reports --max-months 420 --resume
```

## 独立运行包

干净运行包在：

```text
rom_free_csv_runtime/
```

这个目录是面向运行的发布包，不包含素材提取脚本、ROM 提取脚本、回归测试脚本、地址来源表或媒体素材。它的 Python 文件名不使用 `gba_` 前缀，默认读取：

```text
rom_free_csv_runtime/game_data/
```

独立运行包的入口：

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime
python -S run_game.py
```

根目录的 `run_game.py`、`game_loop.py`、`commands.py` 和 `gba_battle_contact.py` 都是兼容入口，都会转到这个独立运行包；正常运行建议使用根目录 `python -S run_game.py` 或进入 `rom_free_csv_runtime/` 后运行 `python -S run_game.py`。

独立运行包的数据格式标识是：

```text
asset_format = sangokushi_csv_game_data
```

独立运行包审计：

```powershell
python -S csv_game_data_audit.py
python -S player_text_source_audit.py
python -S war_flow_ui_audit.py
python -S battle_ui_audit.py
python -S battle_interactive_flow_audit.py
python -S battle_gameplay_audit.py
python -S battle_save_load_audit.py
```

当前通过输出：

```text
CSV game data audit OK
asset_dir=D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime\game_data
entries=30 manifest_sha256=38ae19358202e5956e3f2cef18b2dcc1e8f1bad530573a850ce120bb9a6eb156
reference_texts=1344
scenario=0 date=189/12 cities=43 active_forces=18 officers=108
scenario=1 date=194/11 cities=43 active_forces=16 officers=138
scenario=2 date=201/10 cities=43 active_forces=8 officers=150
scenario=3 date=208/9 cities=43 active_forces=10 officers=179
scenario=4 date=221/4 cities=43 active_forces=3 officers=169
scenario=5 date=235/2 cities=43 active_forces=3 officers=147
battle UI audit OK
battle interactive flow audit OK
battle gameplay audit OK
battle save/load audit OK
war flow UI audit OK
player text source audit OK
```

## CSV 数据包

当前 CSV 包位置：

```text
rom_free_csv_runtime/game_data/
```

当前运行包 CSV 审计结果：

```text
entries=30
manifest_sha256=38ae19358202e5956e3f2cef18b2dcc1e8f1bad530573a850ce120bb9a6eb156
reference_texts=1344
```

磁盘上共有 31 个文件，其中 `manifest.json` 本身不计入 manifest entries。

当前文件：

```text
rom_free_csv_runtime/game_data/
  README.txt
  manifest.json
  battle_terrain_layers.csv
  game_text.csv
  scenarios.csv
  static_cities.csv
  ui_text.csv
  scenarios/
    scenario_0_state.csv
    scenario_0_cities.csv
    scenario_0_forces.csv
    scenario_0_officers.csv
    scenario_1_state.csv
    scenario_1_cities.csv
    scenario_1_forces.csv
    scenario_1_officers.csv
    scenario_2_state.csv
    scenario_2_cities.csv
    scenario_2_forces.csv
    scenario_2_officers.csv
    scenario_3_state.csv
    scenario_3_cities.csv
    scenario_3_forces.csv
    scenario_3_officers.csv
    scenario_4_state.csv
    scenario_4_cities.csv
    scenario_4_forces.csv
    scenario_4_officers.csv
    scenario_5_state.csv
    scenario_5_cities.csv
    scenario_5_forces.csv
    scenario_5_officers.csv
```

这些文件都是 CSV/TXT/JSON 文本。审计确认没有 `.bin`、`.gba`、图像或音频文件。

## CSV 字段说明

`scenarios.csv` 是剧本索引，包含每个剧本的标题、四语标题、年月、城市数、势力数、武将数。标题列包括：`title`、`title_chs`、`title_cht`、`title_ja`、`title_en`。`title` 是默认简体中文标题。

每个剧本有四张核心表：

- `scenario_N_state.csv`：整局状态的一行记录，比如当前年月、剧本号、全局运行标志。
- `scenario_N_cities.csv`：43 个城市的完整运行字段，并包含 `name_chs`、`name_cht`、`name_ja`、`name_en`。
- `scenario_N_forces.csv`：25 个势力槽位的完整运行字段，并包含 `name_chs`、`name_cht`、`name_ja`、`name_en`。
- `scenario_N_officers.csv`：该剧本实际登场武将的完整运行字段，并包含 `name_chs`、`name_cht`、`name_ja`、`name_en`。

`static_cities.csv` 保存城市静态信息，比如城市名、四语城市名、坐标、邻接城市、商人/交易标志。城市名列包括：`city_name`、`city_name_chs`、`city_name_cht`、`city_name_ja`、`city_name_en`。`city_name` 是默认日文原名。

英文城市名、英文武将名、英文势力名来自本地 SFC 英文版 ROM 提取结果。简体中文名、繁體中文名、日文名和英文名都直接保存在 CSV 中，运行时不会再从 ROM 补取名称。

`ui_text.csv` 保存当前已接入界面的四语文本列：`chs`、`cht`、`ja`、`en`。主菜单、语言菜单、剧本菜单、读档界面、势力选择、玩家主命令、城市命令、移动/输送和战场命令都会读取这些文本。

`game_text.csv` 保存运行时引用到的内部文字字符串。它不是原始索引转储，而是可以直接由游戏读取的四语文本表，列包括：`string_id`、`text_type`、`text_ja`、`text_chs`、`text_cht`、`text_en`、`format_signature`、`control_signature`。明显误提取的乱码、内部符号名和调试残留不会写入这张表。

`text_type` 是按文本内容分类出来的类型，目前包括：`battle`、`diplomacy`、`domestic`、`format_fragment`、`menu`、`message`、`name`、`officer`、`prompt`、`system`。`game_text.csv` 会按 `text_type` 再按 `string_id` 排序，方便直接查看同类文本。

`format_signature` 记录 `%s`、`%u`、`%d` 等格式参数，审计会确认各语言文本没有丢参数或改变参数数量；`control_signature` 记录游戏内的 `\n` 和 `\x1B..` 控制序列，避免文本窗口控制码被翻译过程破坏。

`docs/reference_text_sources.csv` 是文档用途的来源表，保存 `string_id`、`text_type`、`addr`、`offset`、`byte_len`、`source_count`、`text_role`、`text_ja`、`format_signature`、`control_signature`。这些 ROM 参考信息只保存在根目录 `docs/`，不进入运行用数据包。

为了让游戏能直接从 CSV 复原内部对象，简单字段直接用人可读值保存，例如数字、布尔、城市名、武将名。复杂字段用 JSON 文本保存在 CSV 单元格里，例如列表、字典、嵌套 dataclass、原始字节镜像。原始字节镜像会写成十六进制文本，不是二进制文件。

## 验证 CSV 包

运行：

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime
python -S csv_game_data_audit.py
```

当前通过输出：

```text
CSV game data audit OK
asset_dir=D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime\game_data
entries=30 manifest_sha256=38ae19358202e5956e3f2cef18b2dcc1e8f1bad530573a850ce120bb9a6eb156
reference_texts=1344
scenario=0 date=189/12 cities=43 active_forces=18 officers=108
scenario=1 date=194/11 cities=43 active_forces=16 officers=138
scenario=2 date=201/10 cities=43 active_forces=8 officers=150
scenario=3 date=208/9 cities=43 active_forces=10 officers=179
scenario=4 date=221/4 cities=43 active_forces=3 officers=169
scenario=5 date=235/2 cities=43 active_forces=3 officers=147
```

玩家文本源审计命令：

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime
python -S player_text_source_audit.py
```

这个审计会检查 `game_data/ui_text.csv` 的 `chs`、`cht`、`ja`、`en` 四个显示文本列，不检查内部 key；还会以四种语言模拟搜索发现武将、密侦情报更新和任务完成三类月度通知，并检查战略 AI 备用命令返回文本和战场命令层无战场失败文本。显示文本不得包含 `GBA`、`ROM`、地址、`pending`、`modeled`、`native`、`runtime`、`raw`、`packet`、`officer_id`、`target_id`、`area=`、`report byte`、手动目标、武将 ID、未完成/中止等玩家不应看到的内部词。

审计会检查：

- manifest 是否存在。
- 数据格式是否是 `sangokushi_csv_game_data`。
- 是否声明不包含二进制运行表。
- 是否声明不包含媒体导出。
- 是否声明不包含 ROM。
- manifest 中的文件是否都存在。
- 磁盘上是否有 manifest 未登记的额外文件。
- 是否混入 `.bin`、`.gba`、图像或音频。
- 6 个剧本是否都能直接从 CSV 构建 `GameState`。
- referenced text 是否有 `text_type` 分类，且分类和日文源文本一致。
- referenced text 是否保留四语文本、格式参数签名和控制码签名。
- 审计期间是否触发 ROM loader。

## 重新生成 CSV 包

正常玩游戏不需要重新生成。

如果改了中间数据包，重新生成 CSV-only 包：

```powershell
python -S gba_build_referenced_text_translations.py --model sonnet
python -S gba_export_csv_game_data.py
```

默认输入：

```text
gba_game_data/
```

默认输出：

```text
gba_csv_game_data/
```

`gba_build_referenced_text_translations.py` 只属于开发/打包流程。它调用本机 Claude Code 的 Sonnet 模型，把 `gba_game_data/readable/text/referenced_strings.csv` 中仍被代码引用的文本整理成 `referenced_text_translations.csv`，并校验四语文本的格式参数和控制码。正常运行游戏时不会调用 Claude Code，也不会访问网络。

重新生成后审计：

```powershell
cd rom_free_csv_runtime
python -S csv_game_data_audit.py
cd ..
```

如果连中间 `gba_game_data/` 也要重新做，则先运行：

```powershell
python -S gba_export_game_data.py
python -S gba_build_referenced_text_translations.py --model sonnet
python -S gba_export_csv_game_data.py
cd rom_free_csv_runtime
python -S csv_game_data_audit.py
cd ..
```

这属于开发/打包流程，不是普通运行流程。

## 进入游戏后的操作

启动后显示：

```text
[主菜单]
1. 新游戏
2. 继续游戏
3. 语言 / 語言 / 言語 / Language (简体中文)
4. 退出
```

输入 `1` 开始新游戏。

剧本菜单有 6 项。菜单数字 `1` 到 `6` 对应内部剧本 `0` 到 `5`。

选择剧本后会显示登场势力。选择势力时：

- 输入势力前面的数字可以选中或取消。
- 可以选择多个玩家势力。
- 输入 `0` 确认。
- 至少选择一个势力。

玩家回合主菜单包含：

- 天下地图
- 城市管理
- 情报查看
- 保存游戏
- 结束回合

天下地图会按 CSV 中的 43 座城池坐标重新缩放到终端画布，所有城池都会显示。地图标签使用 `[城市名:势力名]`，当前势力城市显示为 `*[城市名:势力名]` 并在图下显示说明，空城显示为 `[城市名:空]`，未知所属显示本地化未知势力，不显示裸 `?`。

城市和势力信息页只显示玩家可读的游戏语义，例如资源、内政、军备、任命、委任、同盟、俘虏和制造进度。通用武将选择表会显示姓名、统率、武力、知力、政治、兵力、忠诚、士气、训练和本月可行动状态；缺少姓名、纯数字姓名或占位姓名会显示本地化未知武将。内部运行字段、地址、raw 值和诊断快照不会在这些玩家界面里显示。运行入口不安装输出过滤遮罩；玩家可见文本必须由菜单、格式化函数和本地化文本源头输出为干净内容。

战争发动前的出征候选表会显示武将姓名、现有兵力、统率、武力、知力、政治、魅力、忠诚、士气、训练、兵科适性和默认兵种。选择兵种时会显示当前可用库存，每个兵种选项会显示最大可编成百人数和编成消耗；器械兵种会区分每百人士兵消耗和额外器械消耗。战略军事的移动和输送会先用资源完整表选择目标城市，再用完整武将选择表选择执行武将；搬运资源面板会显示来源城市到目标城市的路线，并按资源显示 0 到当前可搬上限。移动和输送完成消息缺少武将名或城市名时，会显示本地化未知武将或未知城市，不会回退显示原始 ID。战场地形里的 `#` 是真实不可通行格；战争开局部署会把攻守双方放在同一个可通行连通区域内，避免双方被不可通行地形隔在两个无法互达的区域。

战争进入战场后会先显示战场格子和双方部队标记。战场图顶部显示 X 坐标，左侧显示 Y 坐标，并在图下显示部队标记图例、地形符号图例和候选数字说明。战场状态表按攻方/守方两栏显示地图标记、姓名、坐标、兵力、士气和行动力；缺少姓名时显示本地化的未知武将，不会显示 `???` 或武将 ID。移动命令会在战场图上标出可到达目标格，再让玩家按目标编号选择；如果当前部队没有可到达目标，也会先显示当前战场位置再提示不能移动。普通攻击、突击、火矢、挑衅、虚报、离间、混乱、连环、一骑讨、弩射和发石等命令会在战场图上标出可选目标，再按目标编号选择。目标列表和格子目标列表缺少姓名时，会通过当前游戏状态解析姓名；仍无法解析时显示本地化的未知武将，不会把候选记录里的武将 ID 当作名称显示。玩家界面不会要求手动输入武将 ID，也不会显示 `stop_reason`、`pending`、`modeled`、地址或底层 reason。手动战场命令造成攻方或守方全灭时，会立即进行战略结算并写回目标城归属、参战武将位置和俘虏状态，不需要再选择自动战斗。战斗结果和结算战报缺少姓名、城市名或势力名时，会显示本地化的未知武将、未知城市或未知势力，不会回退显示原始 ID。

战争流程 UI 审计命令：

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime
python -S war_flow_ui_audit.py
```

这个审计会分别以简体中文、繁體中文、日本語、English 运行真实剧本中的战争入口：战略阶段军事菜单不能混入战场命令；天下地图必须显示当前势力标记、当前势力说明和本地化未知所属，不能显示裸 `?`；战争目标城市列表必须显示所属势力和完整资源表格；天下地图和目标城市列表在城市名或势力名缺失时必须显示本地化未知标签，不能回退成城市 ID 或势力 ID；出征候选表必须显示完整武将属性和默认兵种，出征武将缺名时必须显示本地化未知武将；战略军事移动/输送的武将选择表必须显示兵力、忠诚、士气、训练和本月可行动状态，资源搬运提示必须显示来源到目标路线，移动/输送命令结果缺名时必须显示本地化未知标签而不是纯数字名；兵种选择界面必须显示库存和编成消耗；出征结果必须显示城市名、出征武将、携行资源和战场已展开；无效出征编成必须显示本地化失败原因，不能泄露内部编成问题串；战争发动必须把随军金粮、城内兵力、编成器械、额外携带器械、战争 packet 剩余库存和战场部队兵力一致写回，额外携带的冲车/投石车不能超过编成后剩余库存；完整出征路径必须进入战场并显示战场格子；暂时离开未决战场后，军事菜单必须能重新进入战场并保留未决战场状态。战争发动矩阵审计还会验证所有真实出征路径的攻守单位都部署在同一个可通行连通区域内，不能被 `#` 地形隔成无法互达的两边。所有输出不得包含手动目标、内部字段名、地址、`pending`、`modeled`、`native`、`runtime`、`raw` 或“未完成/中止”类文本；英文输出不得混入中日文字。

战场 UI 审计命令：

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime
python -S battle_ui_audit.py
```

这个审计会用真实剧本创建一场战斗，分别以简体中文、繁體中文、日本語、English 调用战场状态、移动、移动无可达目标、普通攻击、普通攻击无相邻目标、一齐攻击、突击、火矢、挑衅、虚报、离间、混乱、连环、消火、城门修复、火计、落石、一骑讨、弩射、发石、工兵陷阱、天候变化、风向变化和撤退处理器，并检查移动/接触预览命令、缺少姓名/城名/势力名的战斗结算文本、移动/普通攻击/单挑/天候变化/陷阱/接触结果缺姓名时的本地化未知标签、目标选择列表缺姓名时不能显示原始 ID，以及当前行动武将缺名时的本地化未知武将标签。每个战场处理器都必须显示战场图、坐标轴说明、部队图例、地形图例和战场状态表关键列；行动力为 0 的部队必须在状态表和选择表中显示 0，移动目标列表必须为空，包含相邻 direct move 在内的所有可达性都必须受地形成本和剩余行动力限制；预览、目标列表、命令结果和结算输出必须显示武将姓名、城市名、势力名或本地化未知标签，而不是武将 ID、城市 ID、势力 ID、空白名或 `?`；即使命令结果或战斗场景日志传入的是整数或纯数字字符串，也必须按未知标签处理。所有输出不得包含手动目标、内部 reason、地址、`pending`、`modeled`、`native` 等调试文本；英文输出不得混入中日文字。

战场交互写回审计命令：

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime
python -S battle_interactive_flow_audit.py
```

这个审计会分别以简体中文、繁體中文、日本語、English 通过玩家交互处理器执行一次移动、一次普通攻击、一次普通攻击直接击破守方后的即时结算和一次战斗结算，并通过完整战场菜单分别执行移动、普通攻击、普通攻击无相邻目标、撤退和自动战斗到胜负。移动必须在战场图上选择目标格并改变部队坐标；普通攻击必须在战场图上选择敌军目标并减少目标兵力；普通攻击没有可选目标时必须显示当前战场和本地化提示，不能要求手动输入武将 ID，也不能显示底层 reason；普通攻击击破守方最后部队后必须自动清除当前战场并把目标城市归属写回攻方；从战场菜单发起移动或普通攻击后必须回到战场菜单，暂时离开时保留未决战场；撤退必须按当前可指挥方结算战斗，并把城市归属和参战武将位置写回；战斗结算必须先显示战场，确认后清除当前战场并把目标城市归属写回胜方。输出同样不能包含手动目标、内部字段名、地址、`pending`、`modeled`、`native` 等调试文本；英文输出不得混入中日文字。

未决战场存档审计命令：

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime
python -S battle_save_load_audit.py
```

这个审计会分别以简体中文、繁體中文、日本語、English 创建一个未决战场，保存到审计专用高号槽，读档后从军事菜单恢复战场，再自动战斗到胜负并验证城市归属写回。审计不会覆盖已有存档；如果审计槽已经存在会直接失败。读档后的战场显示和结算输出同样不得包含内部字段名、地址、`pending`、`modeled`、`native` 等调试文本；英文输出不得混入中日文字。

战场玩法写回审计命令：

```powershell
cd D:\Others\Emulators\BizHawk\Roms\GBA\RoTK4\rom_free_csv_runtime
python -S battle_gameplay_audit.py
```

这个审计会用 CSV 数据包创建多场真实战斗，逐项验证移动、普通攻击、一齐攻击、突击、弩射、发石、火矢、挑衅、虚报、离间、混乱、连环、消火、城门修复、火计、落石、一骑讨、天候变化、风向变化和战后结算。每项必须写回对应的游戏状态：坐标、行动消耗、兵力、士气、状态、火格、城门、天气、风向或目标城归属。手动命令造成守方全灭时必须触发攻方胜利结算，造成攻方全灭时必须触发守方胜利结算。战后结算还会分别验证攻方胜利和守方胜利：参战武将只能出现在一个城市驻将列表中，武将 `city_id` 必须和驻将列表一致，俘虏状态必须符合胜负方，0 兵力部队不能被战略层旧兵力回填，攻下城市时目标城归属、攻方驻军、守方俘虏和兵力写回必须一致。

保存游戏仍写入：

```text
saves/save_数字.json
```

## 常见问题

### 启动时报 expected 'sangokushi_csv_game_data'

说明 `--asset-dir` 或 `GBA_SANGOKUSHI_ASSET_DIR` 指到了旧数据目录。当前运行入口只接受 `rom_free_csv_runtime/game_data/` 这种独立运行包数据。

直接运行：

```powershell
python -S run_game.py --asset-dir .\rom_free_csv_runtime\game_data
```

### 启动时报 binary/media/ROM file is listed

说明 CSV 包里混入了不该出现的文件，或者 manifest 记录了不该出现的文件。重新生成并审计：

```powershell
python -S gba_export_csv_game_data.py
cd rom_free_csv_runtime
python -S csv_game_data_audit.py
```

### 中文显示异常

可以先切换 PowerShell 代码页：

```powershell
chcp 65001
python -S run_game.py
```

### 非交互运行直接退出

如果通过非交互管道运行，程序可能在 `请选择>` 处收到 EOF，然后选择最后一个菜单项退出。请在普通 PowerShell 窗口直接运行。

## 已验证

已经验证：

```powershell
python -S gba_build_referenced_text_translations.py --model sonnet
python -S gba_export_csv_game_data.py
cd rom_free_csv_runtime
python -S csv_game_data_audit.py
python -S player_text_source_audit.py
python -S war_flow_ui_audit.py
python -S battle_ui_audit.py
python -S battle_interactive_flow_audit.py
python -S battle_gameplay_audit.py
python -S battle_save_load_audit.py
cd ..
python -S run_game.py
```

还验证了新游戏初始化路径：默认 `rom_free_csv_runtime/game_data/`，选择剧本 0，选择刘繇后可以建立 `GameState` 和 `TurnManager`。
