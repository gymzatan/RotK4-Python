# 新会话交接

本文写新会话在同一工作树上继续时要知道的事：仓库的规矩、从哪里读起、改代码时容易违反的约定、完成前跑什么。
做到哪里和下一步做什么写在 [`docs/COMPLETION_PLAN.md`](docs/COMPLETION_PLAN.md)「当前执行点」，验证的实际输出写在 [`TASKS.md`](TASKS.md)。

## 仓库与工作树

- GitHub：`https://github.com/gymzatan/RotK4-Python`，分支 `main`。
- 唯一工作目录是本仓库的根目录。不要在它的上一级目录或旧 SFC 副本中开发，也不要从那些目录批量复制文件。
- 工作树里若有未提交的修改，它们都是要保留的工作：不得清理，不得 `reset --hard`、checkout 覆盖或批量还原，也不要先执行 `git pull`。
- 连续解决一组共享边界后统一提交，不为一个小 helper 反复提交推送。未得到用户明确要求时不要 commit / push。
- 持续的 goal 只有一个：精确复刻《三国志 IV》的游戏系统，直到总账没有开放项。新会话继续它，不另建重复的 goal，也不调用完成标记。
- ROM 只读使用，放在仓库上一级目录：`Sangokushi (Japan).gba`，SHA-1 `8A22032C016F876753EC50CC194E90D9397E297B`。
  不得修改、提交、上传，也不得把私人绝对路径写进提交内容。游戏只在生成 `game/game_data/` 时读它；哪些检查读它，见 `docs/TESTING.md`。
- 仓库根目录的 `_slot.py` 不得改动、不得删除。其余 `_*.py`、`*_snip.txt` 是一次性探针，不得提交；`_diag/`、ROM、存档、模拟器状态和提取资产同样不得提交。

开始时先执行只读检查：

```powershell
git rev-parse --show-toplevel
git status --short --branch
git log -3 --oneline --decorate
git diff --stat
```

## 开始前阅读顺序

1. `README.md`
2. `docs/COMPLETION_PLAN.md` 的「当前执行点」
3. `docs/REMAINING_BOUNDARIES.md`
4. `TASKS.md`
5. `PROJECT_STATUS.md`
6. `docs/ARCHITECTURE.md`：模块的分工和状态的字段
7. `docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`：要改的那条规则所在的一节

事实源与实现冲突时，以 ROM 证据修正事实源，不保留过时说法。
总账已勾选的范围不重查、不重开，例如战场电脑的根优先级 `0x08022FA8`、接触之前的五个移动函数、路线、委任电脑的收尾、决战的续行，以及 24 份已相符的真机战斗记录；
只有新的 ROM 证据表明它与 ROM 不同时，才先取消它的勾选，再改正。

没有写全的路径都从 `dev/` 算起；游戏的模块在 `../game/`，审计在 `checks/`。

## 行尾

- CRLF：`TASKS.md`、`HANDOFF.md`、`PROJECT_STATUS.md`、`docs/COMPLETION_PLAN.md`、
  `docs/REMAINING_BOUNDARIES.md`、`docs/STRATEGY_AND_BATTLE_STATUS.md`、`docs/TRACED_FORMULAS.md`，
  `game/` 的 `battle_data.py`、`battle_move.py`、`battle_route.py`、`battle_terrain.py`、`commands.py`、
  `display.py`、`game_loop.py`、`officer_runtime.py`、`profile_runtime.py`、`structures.py`，`checks/` 的 `battle_gameplay_audit.py`、`strategic_ai_audit.py`；`play.bat`
- LF：其余 Markdown 文档、`game/` 和 `checks/` 的其余文件
- `gba_*.py`：有的是 LF，有的是 CRLF，有的两种都有；改动的行沿用旁边的行尾

改这些文件后必须复核行尾，不要把 CRLF 文件改成 LF。复核要读原始字节；Git Bash 的 `grep` 会吞掉行尾的 CR。
`commands.py` 很大，局部替换用脚本按字节改，不要用会截断的编辑器整文件写入。

## 改代码时的约定

- 每个 ROM 函数在 `game/` 里只有一份函数体，名字以 ROM 地址结尾；改行为时改这一份，不要另写第二份。`gba_*.py` 是工具和回归，不是规则的实现。
- 改行为前先读 ROM。报文渲染失败时先核 `0x0807732C` 的参数块和种类，不要改句子的字去凑输出。
- 游戏运行时只读 `game/` 的 `game_data/`、`texts/` 和 `expansion/`。代码里新写的 ROM 地址要登记在 `rom_import.py`（句子写进 `NAMED_TEXTS`，数值表写进 `TABLES`），再运行 `gba_export_rom_tables.py`，否则运行时抛出 `RomDataMissing`。
- `game_data/` 由 ROM 生成，不入库。提交的文件里不写卡带的数据表和日文文本。玩家只在第一次需要 GBA 文件，生成的资料归玩家，可以自行修改：启动时只看文件是否齐全，不判定过期，也不比较内容。
  所以 `rom_import.py` 新增表或句子以后，玩家手里的旧资料里没有它们，要在更新说明里请玩家再拖一次 GBA 文件。
- 状态是 EWRAM 本身（`GameState.memory`）。加一个字段就是在 `structures.py` 的表里加一行「名字、地址、宽度」，并在 `docs/ARCHITECTURE.md` 的字段总表加同一行；
  在提问与回答之间要记住的位置写进 `structures.PROGRESS` 和同一文件的「没有地址的名字」。`gba_strict_verify.py` 比较两者。表里没有的名字写不进状态。
- 威力加强版独有的规则属于增强版模式，写在 `expansion_*.py`，数据写在 `game/expansion/`，不写进带 ROM 地址的函数里：`rule_numbers_audit.py` 逐个比较那些函数里的数。
  `GameState.expansion` 为假时行为必须与卡带逐字节相同；依据写在 `docs/EXPANSION.md`，不写进事实源。
- 模块、类或缓存里不能留游戏的值，`memory_audit.py` 会发现；确实不是游戏的值写进它的 `KEPT`。
- 显示代码以外的函数留在工作内存里的内容要写在 ROM 写的地方：审计比较 `console_memory.LEFT_OUT` 以外的每个字节。
- 一局只有 `state.gba_rng_seed_word_020111bc` 一个种子；它不在存档里，读档后沿用当前的种子，与 ROM 相同。
- 电脑回合中途要玩家回答时，只经 `commands._gba_ask_player` 与 `gba_player_console`。
- 新的停止、拒绝、`except` 或 pending 字样要在 `checks/docs/` 的五张表里写明类别、ROM 地址和理由；停点表用 `open_surface_audit.py --write` 重写。
- 测试存档时 `insert(Cartridge(<自己目录里的路径>))`，不要碰 `SAVE_PATH`；会走到标题「语言」的测试把 `localization.SETTINGS_PATH` 换成自己目录里的文件。
- 重放一局时不要在 ROM 的写入点（开局确认君主、機能菜单的接管）之前补写势力的人类字节，也不要为了重放改动电脑势力的路径。
- 真机采集脚本 `gba_battle_ai_bizhawk_capture.lua`、`gba_war_editor_bizhawk_capture.lua` 和对照器 `gba_war_editor_emulator_diff.py` 保持原样，不改前者的 `OUTPUT_PATH`；
  不得覆盖 `_diag/battle_ai/` 下已有的任何记录，不得用修改游戏内存制造战斗局面。前者一加载就重新建立 `OUTPUT_PATH` 所指的文件，加载之前要做什么见 `docs/ROM_RESEARCH_GUIDE.md`「工具」。
- 这两个脚本的路径从脚本所在的目录算起，在仓库里加载就写进仓库的 `_diag/`。任何文件里出现一台机器的路径都是错误，由 `gba_package_manifest_regression.py` 检查。

## 完成一个工作组之前

在 `PYTHONUTF8=1` 下先跑与改动直接相关的审计，再按影响范围补其余的；每个程序查什么、要多久写在 `docs/TESTING.md`：

```powershell
Set-Location .\dev
$env:PYTHONUTF8 = "1"
python -S checks\strategic_ai_audit.py
python -S checks\battle_gameplay_audit.py
python -S checks\battle_rom_cases_audit.py
python -S checks\rule_sweep_audit.py
python -S checks\rule_numbers_audit.py
python -S checks\branch_cases_audit.py
python -S checks\life_cases_audit.py
python -S checks\player_months_audit.py
python -S checks\key_waits_audit.py
python -S checks\panel_text_audit.py
python -S checks\recorded_games_audit.py --all --jobs 4
python -S checks\memory_audit.py
python -S checks\open_surface_audit.py
python -S checks\war_launch_matrix_audit.py
python -S checks\war_flow_ui_audit.py
python -S checks\expansion_audit.py
python -S gba_battle_ai_regression.py
python -S gba_source_entrypoint_regression.py
python -S gba_package_manifest_regression.py
python -S gba_post_boundary_audit.py
```

把实际输出写入 `TASKS.md`；失败的项目先查明原因，不得用 fallback 或直接刷新 hash 掩盖。然后更新事实源、`PROJECT_STATUS.md`、`docs/COMPLETION_PLAN.md`「当前执行点」，
删除本轮自己创建的探针。总账各项只有在下层子项归零后才勾选。

统一提交前：

```powershell
git status --short
git diff --check
git diff --stat
git diff -- .gitignore README.md MANUAL.md dev
git ls-files | Select-String -Pattern '\.(gba|sfc|sav|state|bk2|bin)$'
```

`git diff --check` 只允许报出 `game/texts/game_text.csv`：行尾空格是 ROM 文字的一部分。

总账仍有未勾选项，或「整体完成条件」有一条没有满足时，不得宣布整个逆向或 Python 重建完成。
