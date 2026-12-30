# 开发资料

[中文](#开发资料) · [English](#english) · [日本語](#日本語)

这里是《三国志 IV》精确复刻的逆向资料、与 ROM 的对照检查和工具。玩游戏不需要这个目录，见 [`../README.md`](../README.md)。

本项目精确复刻的是游戏本身：规则、数值、公式、随机数、状态机、命令结果、战略与战争、事件和存档。SFC、GBA、NDS、DOS 等是同一游戏，GBA 日版是取证平台。
tile、palette、VRAM、动画和音频播放这些 GBA 独有的呈现由命令行代替，不在精确范围内。

新游戏和读出的存档都按 ROM 的命令循环、月末流程和地图战斗进行。剩余边界总账 [`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md) 没有未勾选项，
「整体完成条件」各条都已满足；其中也写明了 ROM 自身不返回、由 CPU 时间或画面内容决定的几处界限。
增强版模式是另加的可选内容，规则来自威力加强版，不属于复刻范围，见 [`docs/EXPANSION.md`](docs/EXPANSION.md)。

## 目录

| 位置 | 内容 |
|---|---|
| `../game/` | 游戏本身：每个 ROM 函数一份函数体，名字以 ROM 地址结尾 |
| `docs/` | 技术事实源、总账、架构、测试和函数、数据、基本块的表 |
| `checks/` | 审计（`*_audit.py`）、它们所对照的 ROM 执行记录、外部自动玩家和策略比较 |
| `gba_*.py`、`*.lua` | 回归、ROM 的读取和对照、写表的程序、真机采集脚本 |
| `dos_export_expansion.py` | 从威力加强版写出 `../game/expansion/` |

本目录的文档里，没有写全的路径都从 `dev/` 算起；没有写目录的模块在 `../game/`，审计在 `checks/`。

## 开始

需要 Python 3.11 或更新的版本。把自己的 `Sangokushi (Japan).gba` 放在仓库的上一级目录，然后在本目录运行：

```powershell
$env:PYTHONUTF8 = "1"
python -S gba_export_rom_tables.py
python -S checks\csv_game_data_audit.py
python -S checks\rom_free_audit.py
```

第一条写出游戏资料 `../game/game_data/`；没有它时用到游戏的检查以 `3` 结束。验证命令和结果的解释见 [`docs/TESTING.md`](docs/TESTING.md)。

## 开始阅读

[`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md) 是当前唯一的逆向技术事实源：
ROM 地址、字段、公式、调用链、状态机、命令行为和战争逻辑以它为准。其他 trace、探针输出和研究笔记只能作为证据，不得覆盖它。

新协作者或新会话按以下顺序完整阅读，读完之前不要修改行为：

1. [`../AGENTS.md`](../AGENTS.md)：不可违反的工作规则。
2. 本文：项目入口和文档层级。
3. [技术事实源](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)。
4. [`PROJECT_STATUS.md`](PROJECT_STATUS.md)：各子系统的完成范围和支撑它的证据。
5. [`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md)：游戏系统重建的唯一剩余边界总账。
6. [`docs/COMPLETION_PLAN.md`](docs/COMPLETION_PLAN.md)：执行顺序和当前执行点。
7. [`TASKS.md`](TASKS.md)：当前迭代和实际验证结果。
8. [`HANDOFF.md`](HANDOFF.md)：接手步骤和改代码时的约定。
9. [`CONTRIBUTING.md`](CONTRIBUTING.md)：证据、测试、文档和法律边界。
10. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)：源码、数据和运行路径。
11. [`docs/STRATEGY_AND_BATTLE_STATUS.md`](docs/STRATEGY_AND_BATTLE_STATUS.md)：战略回合与战场回合由哪些函数执行，真机战场记录。
12. [`docs/TESTING.md`](docs/TESTING.md)：验证命令与结果解释。
13. [`docs/ROM_RESEARCH_GUIDE.md`](docs/ROM_RESEARCH_GUIDE.md)：不分发 ROM 的地址级调查方法。
14. [`docs/LOGGING_REQUIREMENTS.md`](docs/LOGGING_REQUIREMENTS.md)：玩家可见日志要求。
15. [`docs/ROM_FREE_GAME_DATA_RUNBOOK.md`](docs/ROM_FREE_GAME_DATA_RUNBOOK.md)：游戏数据的来源、写法、生成和核对。
16. [`docs/EXPANSION.md`](docs/EXPANSION.md)：可选的增强版模式。
17. [`docs/ROADMAP.md`](docs/ROADMAP.md)：以后的发布要做的事，即威力加强版的规则和《三国志DS2》。
18. [`checks/docs/STRATEGY_COMPARISON.md`](checks/docs/STRATEGY_COMPARISON.md)：策略比较的方法和报告字段。

[`docs/TRACED_FORMULAS.md`](docs/TRACED_FORMULAS.md) 是 SFC 版的公式，只供比较，不是本仓库的规则。

## 仓库边界

本仓库不得包含 ROM、由 ROM 生成的 `game/game_data/`、模拟器存档或状态、提取的图像和音频、缓存、完整策略矩阵或私人诊断输出，见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。

---

## English

This folder holds the notes on the original program, the checks against the ROM and the tools behind the exact reconstruction of *Romance of the Three Kingdoms IV*.
You do not need it to play; see [`../README.md`](../README.md#english). The other documents linked from here are in Chinese.

What is reconstructed exactly is the game itself: rules, numbers, formulas, random numbers, state machines, the results of commands, strategy and war, events and saved games.
The SFC, GBA, NDS and DOS versions are the same game; the Japanese GBA version is the one that is examined.
What belongs only to the display of the GBA, that is tiles, palettes, VRAM, animation and sound, is replaced by the command line and is not part of the exact reconstruction.

New games and loaded games both run through the command loop, the end of the month and the map battles of the ROM. The ledger of open points,
[`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md), has no open item, and every condition for the whole is met; it also names the few places where the ROM itself does not return
or where CPU time or the contents of the screen decide.
The expanded version is an optional addition. Its rules come from the Power-Up Kit and are not part of the reconstruction; see [`docs/EXPANSION.md`](docs/EXPANSION.md).

### Folders

| Place | Contents |
|---|---|
| `../game/` | the game: one function body for every ROM function, its name ending in the ROM address |
| `docs/` | the technical reference, the ledger, the architecture, testing, and tables of functions, data and basic blocks |
| `checks/` | the audits (`*_audit.py`), the records of the ROM that they are compared with, the automatic players and the comparison of strategies |
| `gba_*.py`, `*.lua` | regressions, reading of the ROM and comparison with it, the programs that write tables, scripts for recording on the real machine |
| `dos_export_expansion.py` | writes `../game/expansion/` from the Power-Up Kit |

In the documents of this folder, a path that is not complete starts from `dev/`; a module without a folder is in `../game/`, an audit in `checks/`.

### Getting started

You need Python 3.11 or newer. Put your own `Sangokushi (Japan).gba` into the folder above the repository, then run in this folder:

```powershell
$env:PYTHONUTF8 = "1"
python -S gba_export_rom_tables.py
python -S checks\csv_game_data_audit.py
python -S checks\rom_free_audit.py
```

The first command writes the game data `../game/game_data/`; without them, the checks that need the game end with `3`. [`docs/TESTING.md`](docs/TESTING.md) explains the commands and their results.

### Where to begin reading

[`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md) is the only technical reference:
ROM addresses, fields, formulas, call chains, state machines, commands and war follow it. Traces, the output of probes and research notes are only evidence and do not override it.

New contributors read the following in this order, in full, before they change any behavior:

1. [`../AGENTS.md`](../AGENTS.md): the working rules that must not be broken.
2. This page: the way into the project and the order of its documents.
3. [The technical reference](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md).
4. [`PROJECT_STATUS.md`](PROJECT_STATUS.md): how far each subsystem is complete, and the evidence.
5. [`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md): the only ledger of what is left to reconstruct.
6. [`docs/COMPLETION_PLAN.md`](docs/COMPLETION_PLAN.md): the order of the work and where it stands.
7. [`TASKS.md`](TASKS.md): the current round and the results of the checks that were run.
8. [`HANDOFF.md`](HANDOFF.md): how to take over, and the conventions for changing the code.
9. [`CONTRIBUTING.md`](CONTRIBUTING.md): evidence, tests, documents and legal limits.
10. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): source, data and the way the program runs.
11. [`docs/STRATEGY_AND_BATTLE_STATUS.md`](docs/STRATEGY_AND_BATTLE_STATUS.md): which functions carry out the turns of strategy and battle, and the battles recorded on the real machine.
12. [`docs/TESTING.md`](docs/TESTING.md): the commands that check the work and what their results mean.
13. [`docs/ROM_RESEARCH_GUIDE.md`](docs/ROM_RESEARCH_GUIDE.md): how to examine addresses without passing the ROM on.
14. [`docs/LOGGING_REQUIREMENTS.md`](docs/LOGGING_REQUIREMENTS.md): what the log for the player must contain.
15. [`docs/ROM_FREE_GAME_DATA_RUNBOOK.md`](docs/ROM_FREE_GAME_DATA_RUNBOOK.md): where the game data come from, how they are written, made and compared.
16. [`docs/EXPANSION.md`](docs/EXPANSION.md): the optional expanded version.
17. [`docs/ROADMAP.md`](docs/ROADMAP.md): what later releases are to bring, the rules of the Power-Up Kit and *Sangokushi DS 2*.
18. [`checks/docs/STRATEGY_COMPARISON.md`](checks/docs/STRATEGY_COMPARISON.md): the method of the comparison of strategies and the fields of its report.

[`docs/TRACED_FORMULAS.md`](docs/TRACED_FORMULAS.md) holds formulas of the SFC version. They are there for comparison only and are not the rules of this repository.

### What must stay out

The repository must not contain a ROM, the `game/game_data/` made from it, saves or states of an emulator, extracted pictures and sound, caches, complete strategy matrices or private diagnostic output.
See [`CONTRIBUTING.md`](CONTRIBUTING.md).

---

## 日本語

このフォルダには、『三國志IV』を正確に再現するための解析資料、ROM との照合、ツールがあります。
遊ぶだけなら必要ありません。[`../README.md`](../README.md#日本語) をご覧ください。ここからリンクしているほかの文書は中国語で書かれています。

正確に再現するのはゲームそのもの、つまりルール、数値、計算式、乱数、状態遷移、コマンドの結果、戦略と戦争、イベント、セーブデータです。
SFC、GBA、NDS、DOS などの各版は同じゲームとして扱い、GBA 版（日本版）を解析の対象にしています。
タイル、パレット、VRAM、アニメーション、音声の再生といった GBA だけの表現はコマンドラインで置き換えており、正確な再現の範囲には含みません。

新しく始めたゲームも読み込んだセーブデータも、ROM のコマンド処理、月末の処理、マップ上の戦闘のとおりに進みます。残った課題の台帳
[`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md) に未完了の項目はなく、全体の完成条件もすべて満たしています。ROM 自身が処理から戻らない箇所や、
CPU の処理時間や画面の内容で決まるわずかな箇所も、そこに書いてあります。
増強版モードは任意の追加内容です。ルールはパワーアップキットから取ったもので、再現の範囲には含みません。[`docs/EXPANSION.md`](docs/EXPANSION.md) をご覧ください。

### フォルダ

| 場所 | 内容 |
|---|---|
| `../game/` | ゲーム本体。ROM の関数ごとに一つの関数があり、名前は ROM のアドレスで終わります |
| `docs/` | 技術資料の基準となる文書、台帳、構成、テスト、関数・データ・基本ブロックの表 |
| `checks/` | 監査（`*_audit.py`）、照合に使う ROM の実行記録、自動プレイヤー、戦略の比較 |
| `gba_*.py`、`*.lua` | 回帰テスト、ROM の読み取りと照合、表を書き出すプログラム、実機での記録用スクリプト |
| `dos_export_expansion.py` | パワーアップキットから `../game/expansion/` を書き出します |

このフォルダの文書では、省略したパスは `dev/` を起点とします。フォルダ名のないモジュールは `../game/`、監査は `checks/` にあります。

### 準備

Python 3.11 以降が必要です。自分の `Sangokushi (Japan).gba` をリポジトリの一つ上のフォルダに置き、このフォルダで実行します。

```powershell
$env:PYTHONUTF8 = "1"
python -S gba_export_rom_tables.py
python -S checks\csv_game_data_audit.py
python -S checks\rom_free_audit.py
```

最初のコマンドがゲームデータ `../game/game_data/` を書き出します。これがないと、ゲームを使う検査は `3` で終了します。コマンドと結果の説明は [`docs/TESTING.md`](docs/TESTING.md) にあります。

### 読む順番

[`docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md) が、解析結果のただ一つの基準です。
ROM のアドレス、項目、計算式、呼び出しの流れ、状態遷移、コマンドの動作、戦争の処理はこの文書に従います。ほかの実行記録、調査用の出力、研究メモは証拠として使うだけで、この文書を上書きしません。

初めて参加する方は、動作を変更する前に、次の順ですべて読んでください。

1. [`../AGENTS.md`](../AGENTS.md)：必ず守る作業規則。
2. この文書：プロジェクトの入口と文書の構成。
3. [解析結果の基準となる文書](docs/GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)。
4. [`PROJECT_STATUS.md`](PROJECT_STATUS.md)：各部分の完成範囲とその証拠。
5. [`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md)：再現に残った課題のただ一つの台帳。
6. [`docs/COMPLETION_PLAN.md`](docs/COMPLETION_PLAN.md)：作業の順序と現在の位置。
7. [`TASKS.md`](TASKS.md)：現在の作業と、実際に行った検査の結果。
8. [`HANDOFF.md`](HANDOFF.md)：引き継ぎの手順と、コードを変更するときの約束。
9. [`CONTRIBUTING.md`](CONTRIBUTING.md)：証拠、テスト、文書、法的な範囲。
10. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)：ソースコード、データ、実行の流れ。
11. [`docs/STRATEGY_AND_BATTLE_STATUS.md`](docs/STRATEGY_AND_BATTLE_STATUS.md)：戦略と戦場のターンをどの関数が実行するか、実機での戦闘の記録。
12. [`docs/TESTING.md`](docs/TESTING.md)：検査のコマンドと結果の見方。
13. [`docs/ROM_RESEARCH_GUIDE.md`](docs/ROM_RESEARCH_GUIDE.md)：ROM を配布せずにアドレス単位で調べる方法。
14. [`docs/LOGGING_REQUIREMENTS.md`](docs/LOGGING_REQUIREMENTS.md)：プレイヤーが見る記録に必要な内容。
15. [`docs/ROM_FREE_GAME_DATA_RUNBOOK.md`](docs/ROM_FREE_GAME_DATA_RUNBOOK.md)：ゲームデータの出所、書き方、生成、照合。
16. [`docs/EXPANSION.md`](docs/EXPANSION.md)：任意の増強版モード。
17. [`docs/ROADMAP.md`](docs/ROADMAP.md)：今後のリリースで行うこと。パワーアップキットのルールと『三國志DS2』です。
18. [`checks/docs/STRATEGY_COMPARISON.md`](checks/docs/STRATEGY_COMPARISON.md)：戦略の比較の方法と報告書の項目。

[`docs/TRACED_FORMULAS.md`](docs/TRACED_FORMULAS.md) は SFC 版の計算式です。比較のためのもので、このリポジトリのルールではありません。

### 入れてはいけないもの

ROM、ROM から作った `game/game_data/`、エミュレータのセーブデータやステート、取り出した画像と音声、キャッシュ、完全な戦略比較表、個人的な診断出力をリポジトリに入れてはいけません。
[`CONTRIBUTING.md`](CONTRIBUTING.md) をご覧ください。
