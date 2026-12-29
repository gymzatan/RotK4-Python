# 玩家可见日志要求

## 目标

玩家日志记录玩家在屏幕上看到的每一句话、数值窗口和城市归属的变化，以及游戏提出的每个问题和玩家的每个回答；名单只记录各行的名称，
不记录能力、忠诚等统计列。内部诊断使用独立输出。
日志不得截断任何一行，也不得改变游戏：同一种子在有日志和没有日志时，规则抽数、句子和内存必须完全相同。

## 两个输出通道

### 玩家日志

包含：

- 剧本、君主、模式、级别和每个月的日期。
- 君主回合的开始（月旗），以及游戏向玩家提出的问题、当时画面上可选的各行、玩家的回答。
- 游戏消息、报告、事件、战斗叙述、部队上方的数字，以及问题旁边的数值窗口。
- 战略地图上能看到的城市归属变化。
- 完整的 actor、target、city、force、amount 和 result。

不得包含：

- Python 字段名、raw object dump、ROM 地址。
- 内部 gate reason、种子和抽数。
- 原作没有展示的隐藏敌方状态。
- `[策略评分]` 等策略分数，`[出征前源城]`、`[出征前目标]` 等 debug snapshot。

### 诊断文件

可以包含种子、策略规则、自动玩家的命令、逐月势力汇总，以及 ROM 地址、candidate、score 和 state snapshot。
它是独立文件，每条 record 带 `"channel": "diagnostic"`，由玩家日志以外的代码写出。

## 产生日志的程序

| 程序 | 作用 |
|---|---|
| `rom_free_csv_runtime/rom_text.py` | `RomText` 是带来源的字符串：ROM 文字的地址或消息编号、填入各处的词，以及词自己的来源。`rom_tables.cstring` 读出的字节从一开始就带地址。游戏规则不读取来源 |
| `commands._gba_keep_lines` | 保留一行时给它盖上日期和地点（`commands._gba_line_stamp`）：年、月、当时行动的势力、战斗中的城市和日 |
| `game_data/event_texts.csv`、`event_messages.csv` | 每个 ROM 文字和每条消息所属的事件族、各处的词担任的角色、结果 |
| `gba_build_event_text_table.py`（仓库根目录） | 写出这两张表；角色取自填写各格式的 ROM 函数。`--check` 只比较 |
| `rom_free_csv_runtime/play_log.py` | `record_of` 把一行变成 record，`question_record` 把一个问题和回答变成 record，`render` 从 record 重新生成任一语言的文字，`PlayLog` 写文件，`report` 生成可读的 Markdown |
| `game_loop.question_of` | 从停止点的 detail 取得问题、可选的行和旁边的窗口；命令行界面和 `NativeGame` 共用 |
| `play_log.shown_lines` | 上次提问以来显示的句子；命令行界面和 `NativeGame` 共用 |
| `rom_free_csv_runtime/play_log_audit.py` | 日志审计 |
| `gba_record_play_log_games.py`（仓库根目录） | 让审计所用的四局和命令行界面各局符合现在的规则和日志，写出 `play_log_games.csv` |

写日志的入口：

```powershell
Set-Location .\rom_free_csv_runtime
python -S run_game.py --play-log <文件>
python -S strategy_comparison.py --out-dir strategy_reports_focus --scenario 0 --force 11 --months 36 --log
```

- `run_game.py --play-log` 的文件已存在时接着写。一局从第一件显示的事开始，标题画面和新游戏的菜单不写入。
  一局进行中从卡带读出另一局时，另写一个 `begin`；读出的城市归属是新一局的起点，不算换了归属。
- `strategy_comparison.py --log` 为每局写三个文件：`<game>.jsonl` 是玩家日志，`<game>.md` 是由这些 record 生成的可读报告，`<game>.diagnostic.jsonl` 是诊断。
  中断后继续的一局从保存时的位置接着写；保存的内容不含文件夹，移动后的结果照样继续。保存时没有日志的一局带 `--log` 时重新开始。
- `gba_one_year_play_log.py`（仓库根目录）让自动玩家玩一年，写出同样三个文件，并用审计的规则检查。

## 结构化事件 schema

文件是 UTF-8，每行一个 JSON 对象，没有长度限制。缺少的字段省略，不写 null；唯一的例外是 `answer`。

| 字段 | 含义 |
|---|---|
| `kind` | record 的种类，见下表 |
| `event_type` | 事件族，见下节；日历用 `calendar` |
| `visibility` | 固定为 `player` |
| `year` / `month` | 战略日期 |
| `turn` | 战斗中的日 |
| `battle` | 战斗中的城市 `city_id` 和正在行动的一方 `side`（`defender`、`attacker`） |
| `actor_force_id` / `actor_officer_id` | 句子说到的行动势力、行动或说话的武将；句子没有说出势力时，是战场以外当时行动的势力。月末的事件没有行动势力 |
| `target_force_id` / `target_officer_id` | 目标势力、目标武将 |
| `city_id` / `target_city_id` | 主要城市、目标城市；战斗中没有说出城市时，是战场所在的城市 |
| `units` / `amounts` | 编成的部队；资源、兵力、伤害、携粮转移（`food`、`from_side`、`to_side`）等数量。画面以百人为单位显示的兵力，这里也只有整百的人数 |
| `result` | 稳定结果码，例如 `success`、`failure`、`accepted`、`refused`、`captured`、`died`、`unified`、`defeat` |
| `speaker` | 说话的人 |
| `text_key` | `text.<string_id>`（`game_text.csv`）、`message.<编号>`（`rom_tables/messages.csv`）、`panel.<窗口>`、`numbers.<数字>` 或 `log.<词>`（`ui_text.csv`） |
| `args` | 按顺序填入各处的词：姓名带编号和角色（`actor`、`target`、`other`、`to`、`city`、`target_city`），文字带自己的 `text_key`，数字不变。`other` 和 `to` 只在这里，没有自己的字段 |
| `wording` | 消息这一次使用的日文措辞；与表中的日文相同时省略 |
| `typed` | 玩家自己输入的姓名（登录武将和新君主），任何语言都照原样显示，即使它同时是游戏中的词、武将、城市或宝物：姓名的部分写 `true`，窗口和数字的 `wording` 写每个姓名在其中的起止位置 `[起, 止]`；没有这样的姓名时省略 |
| `parts` | 一行由几段文字组成时的各段 |
| `title` / `rows` / `closed` / `low` / `high` / `map` / `answer` | 问题的标题、画面上的行、其中不可选的行、数量的上下限、战场地图、回答；`answer` 为 null 表示返回 |
| `text` | 用本局语言完整生成的文字 |

| `kind` | 内容 |
|---|---|
| `begin` / `end` | 一局开始或从卡带继续；一局结束，`result` 为 `unified`、`defeat` 或 `left`（玩家离开） |
| `date` / `turn` | 新的一个月，在 ROM 画出年月处（`0x08062F34`）记录，玩家退出后旁观的月份也不例外；一位君主的回合开始 |
| `owner` | 战略地图上一座城市换了归属，写在它换归属的月份 |
| `battle` | 一场战斗开始或结束 |
| `say` | 一句话 |
| `numbers` | ROM 不带句子画出的数字，例如部队上方的损失 |
| `panel` | 数值窗口 |
| `ask` | 一个问题和它的回答。问题之前显示的句子和窗口先各自成为 record；选中一行后的确认（`0x080B0138`）是另一个 `ask`，回答“否”的也写入 |

record 只由来源生成：文字没有来源、表中没有它的行、还有未填的位置，或 record 重新生成的日文与显示的不同，都抛出 `ValueError`，没有替代写法。

种子、地址和策略分数不进入任何 record。

## 必须覆盖的事件族

`event_type` 的取值：`council`、`works`、`disaster`、`special`、`diplomacy`、`counsel`、`force`、`wandering`、`officer`、`scheme`、`city`、`war`、
`tribe`、`battle`、`aftermath`、`calendar`、`system`、`label`（窗口的标题和选项），以及 `general`（没有更具体事件的一般用语）。

### 回合与日历

- 月/年切换。
- 原作可见时，受控势力回合的开始和结束。
- 年度报告边界。

### 经济与定时任务

- 开发、治水、商业和技术完成。
- 训练和制造完成。
- 密侦、情报、商人和市场消息。
- 原始 UI 展示的金、粮、人口、忠诚、开发或技术报告。

### 灾害与年度事件

- 洪水、旱灾、蝗灾、疫病、歉收、丰收，以及其他灾害/特殊事件族。
- 受影响城市/势力。
- 完整可见结果。

如果 GBA 会显示有名称的事件，不能只记录数值 mutation。

### 外交与其他势力消息

- 同盟提议、接受、拒绝、期限、到期和破弃。
- 原作可见时的停战、威胁、赠礼、交易、俘虏归还、劝降和异民族入侵请求。
- 宣战或战争爆发。
- 玩家可见的其他势力同盟和外交事件。

原作会通知玩家时，必须包含非玩家控制势力之间的同盟。

### 势力生命周期

- 势力建立或举旗。
- 势力崩溃或灭亡。
- 君主死亡、继承人和继承失败。
- 放浪或再起。
- 统一和游戏结束。

### 武将生命周期

- 发现、推荐、登用、失败和移动。
- 俘虏、监禁、俘虏登用、释放、交换和逃脱。
- 出奔、反叛、投降、死亡和消失。
- 原作可见时的太守变化。

### 城市生命周期

- 归属变化。
- 中立化。
- 接收/占领空城。
- 太守或本城变化。
- 原作可见时的资源运输和兵力移动消息。

### 战争发起

- 源城、目标城、双方势力、主将和参战武将。
- 原作可见时的携带金、粮和攻城器械。
- 宣战和出发消息。

### 战场行动

- round/day 和行动方。
- 移动和接触事件。
- 普通攻击、群攻、突击、远程和攻城攻击。
- 每种计略和工程行动，电脑部队行动之前的标题「%sの戦略」（`0x080D8F6C`）。
- 成功、失败、目标和完整效果文本。
- 原作可见时的恢复、持续状态变化、火、天气和风效果。
- `0x0805E2E0` 实际显示时的退场携粮夺取/被夺事件；结构化 `amounts` 必须包含转移量、
  来源 side 和接收 side，文本使用对应势力名。food 为零或 linked replacement 仅转供粮位时
  原作不显示该消息，日志也不得自行补一条。
- 撤退、单挑、失败、胜利和战斗结束。

输出不得以未配对的 `(` 等 fragment 结束，也不得在“对”之后缺少 target 名称。

### 战后结算

- 胜者和败者。
- 剩余兵力。
- 城市归属变化。
- 被俘、登用、释放、逃脱或死亡的武将。
- 战果导致的势力崩溃。

## 渲染要求

- 格式化前解析完整 localized name。
- 每个事件一次性完整渲染，不跨无关 write 拼接 optional fragment。
- 内部使用结构化 ID，玩家文本使用 localized name。
- 验证每个 placeholder 都已填充。
- 保留预期换行，但不能在 actor/target 表达式中间拆开一个逻辑句子。
- 程序显示的每一句都以 `RomText` 到达句子函数；f-string、`join` 和写在源码里的日文会失去来源，只能用于 `panel_text` 和 `numbers_text` 的窗口。

## 信息边界

玩家日志只能展示原作消息或 UI 状态提供的信息。外部自动玩家的诊断记录是另一个文件，策划模块只写它、不读它；隐藏信息不得泄漏到玩家日志。

## 审计要求

`python -S rom_free_csv_runtime/play_log_audit.py [部分 ...]` 检查：

| 部分 | 检查 |
|---|---|
| `tables` | 每个 ROM 文字和每条消息恰有一行，角色数等于格式的位置数，每个窗口有事件族，命令菜单的标题都已登记（`play_log.HEADINGS`），`log.*` 的四种语言齐全 |
| `source` | 没有句子函数收到源码自己写的句子 |
| `battles` | `battle_rom_cases_audit.py` 的全部例子：由 record 生成的句子与 ROM 相同 |
| `life` | `life_cases_audit.py` 的全部例子在写日志时运行：内存、抽数、提问与 ROM 相同，例子中记下的 ROM 的每一句都按顺序在 record 里 |
| `branches` | `branch_cases_audit.py` 的全部例子：规则函数留下的每一行都能成为 record，并能重新生成同一文字 |
| `games` | `play_log_games.csv` 里录下的四局：玩一年、统一、灭亡、放浪。每局保存剧本、君主、模式、级别、种子和逐月的全部回答，没有内存快照。有日志与没有日志时抽数、句子和内存相同；日志与录下的日志逐字节相同（`log` 一行是 record 数和 CRC-32），所以角色、结果、数量和事件族的任何改变都会被发现；日志与没有日志的一局显示的句子和问题逐条相同，既不少也不多；停止点的任何字段都没有既未显示也未提问的句子；每行都能重新生成同一文字；四局合起来含有全部事件族；月份连续；战斗有始有终；结束的一局以 `end` 收尾；四种语言都能生成 |
| `recorded` | `recorded_games.csv` 里 ROM 走过的各局写日志时重玩：ROM 的每一句依次在 record 里，每个回答和每局的结局也照写 |
| `console` | 命令行界面的十四局，各三个月，回答由 `play_log_games.csv` 里 `console` 各行的随机数键入：日志与屏幕上依次出现的句子、窗口和问题相同；没有日志时键入的回答和内存相同。前两局四种语言各玩一次，record 除文字外相同；其余各用一种语言。其中须有战斗，也须有太守人选确认的“否”和“是”，不同的问题不少于一百个 |
| `expansion` | 增强版的三局，各三个月，四种语言各玩一次：日志与屏幕上依次出现的句子、窗口和问题相同，「修改档案」对武将、都市和特技的每种提问都在日志里 |
| `names` | 登録武将的名字与游戏的词相同和换成没有意义的名字时，屏幕和日志除名字以外逐行相同 |
| `loads` | 一局进行中读出另一局：另写 `begin`，没有虚假的归属变化；拒绝读出时原来的一局继续 |
| `ends` | 一局怎样结束：统一、玩家离开（`0x08075010`）、没有玩家留下；下一局重新开始 |
| `away` | 收起的一局在它的文件里接着写：收起之后显示的内容不属于它 |
| `months` | 没有任何句子和问题的月份也有 `date`；城市归属的变化写在它发生的月份 |
| `faults` | 植入的错误必须全部被发现 |

录下的回答只适合录制时的规则：改正一条规则后，一局可能问出别的问题，`games` 就报告从哪个地址开始不同；句子、角色或 record 的形式改变时，`games` 报告日志与录下的不同。此时运行 `python -S gba_record_play_log_games.py`：回答仍然符合全部问题的一局保留回答，只重新写出事件族和校验值；不符合的一局按种子重新寻找；命令行界面各局不再包含所要求的内容时，另加能补上的随机数。没有找到时停止，表保持原样。

文件本身的规则在 `play_log_audit.faults_of`：没有空文字、未配对括号、未填的位置和未知字段；句子各处的武将、势力和城市都有角色，角色对应的字段在 record 里；禁止的 pattern 是

```text
[策略评分]
[出征前源城]
[出征前目标]
native_call_pending
0x080
gba_runtime_raw
```

以及任何 ROM 地址、`seed`、`score`、`trace`。

## 闭合条件

只有以下条件全部成立，日志子系统才算闭合：

- 所有玩家可见事件族都有 producer。
- 结构化 record 和 localized text 一致。
- 原作展示时，包含其他势力之间的外交。
- 灾害和生命周期 fixture 通过。
- 战斗叙述完整且无截断。
- 干净日志没有内部诊断。
- 一年运行和一次完整统一/灭亡运行均通过 log audit。
