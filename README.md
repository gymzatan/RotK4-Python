# 三国志 IV · 开源引擎

**Romance of the Three Kingdoms IV · Open-Source Engine Reimplementation**<br>
**三國志IV · オープンソース・エンジン**

[中文](#开始玩) · [English](#english) · [日本語](#日本語)

光荣《三国志 IV》核心引擎的开源复刻。规则、数值公式、电脑君主的决策、历史事件和战争，都从 GBA 日版程序逆向得出，用 Python 重新写成，可以读、可以改，也可以拿去做自己的重制版或数值模拟。

**据我们所知，这是第一个完整公开的光荣历史策略游戏引擎。**

命令行界面只是一层外壳，用来证明这套引擎能从头玩到尾：游戏打印你应当看到的内容，你输入编号来选择。界面有简体中文、繁體中文、日本語和 English。

[玩法说明](MANUAL.md) · [权利说明](DISCLAIMER.md#中文简体)

## 开始玩

需要两样东西：

- **Python 3.11 或更新的版本**，从 <https://www.python.org/downloads/> 安装，安装时勾选「Add python.exe to PATH」。不需要再装任何别的程序包。
- **你自己的 GBA 日版《三国志》卡带映像**，即 `Sangokushi (Japan).gba`。本仓库不提供它。

Windows 上三步：

1. 在本页点 **Code → Download ZIP**，下载后解压。
2. 把 GBA 文件**拖到 `play.bat` 上**。几秒后游戏资料就生成好了，游戏随即开始。
3. 以后**双击 `play.bat`** 就能玩，不再需要 GBA 文件。

也可以先双击 `play.bat`，再把 GBA 文件拖进窗口，按回车。GBA 文件只被读取，不会被改动，也不会上传到任何地方。

macOS 和 Linux 上用 `play.sh`：

1. 同样下载 ZIP，解压。
2. 打开终端，输入 `sh` 和一个空格，把 `play.sh` 拖进窗口，再把 GBA 文件拖进去，按回车。拖文件等于写上它的位置，自己写也一样：

   ```sh
   sh play.sh "/path/to/Sangokushi (Japan).gba"
   ```

3. 以后只写 `sh play.sh`，不再需要 GBA 文件。

## 常见问题

**说文件不对。** 只认日版原样的映像：8 MiB，SHA-1 为 `8A22032C016F876753EC50CC194E90D9397E297B`。汉化版、修改版和压缩包都不行，压缩包请先解压。

**存档在哪里？** 在 `saves/sangokushi4.sav`，与原卡带的存档格式完全相同，模拟器导出的 64 KiB 存档可以放在这里接着玩，反过来也一样。

**怎么更新？** 下载新的 ZIP，把旧文件夹里的 `saves` 和 `game/game_data` 搬过去，照样启动。只有更新说明要求时才需要再拖一次 GBA 文件。

**可以自己改武将和城市的数值吗？** 可以。资料都是 CSV 文本，用表格软件或记事本改好，再启动游戏就生效。写法见[修改游戏资料](MANUAL.md#修改游戏资料)。

**怎么换语言？** 主菜单第 5 行是「语言」，选定以后就记住了，下次启动直接用它。只想这一次换一种语言，可以这样启动：`play.bat --lang cht` 或 `sh play.sh --lang cht`（`chs`、`cht`、`ja`、`en`）。

**增强版模式是什么？** 开新游戏时会先问要不要开启。开启后加上威力加强版（Power-Up Kit）独有的内容：三个假想剧本、历史事件、水浒武将、武将列传等。
这些内容已经附在本仓库里，不需要威力加强版的文件。默认关闭，关闭时与 GBA 版相同。

更多玩法见 [`MANUAL.md`](MANUAL.md)。

## 仓库里有什么

| 位置 | 内容 |
|---|---|
| `play.bat`、`play.sh`、`play.py` | 启动游戏：Windows 用 `play.bat`，macOS 和 Linux 用 `play.sh` |
| `game/` | 引擎和命令行界面、四种语言的文字、增强版的内容 |
| `saves/` | 你的存档和选定的语言，第一次存档或选语言时出现 |
| `dev/` | GBA 版的逆向工具 |

本项目是基于逆向工程的 Python 重写：规则依据对原版程序的逆向分析重新实现，仓库里没有能编译回原版 ROM 的 C 或汇编源码。

这是非官方、非商业的爱好者项目，与光荣特库摩游戏公司没有关系。见 [`DISCLAIMER.md`](DISCLAIMER.md#中文简体)。

---

## English

An open-source reimplementation of the core engine of Koei's *Romance of the Three Kingdoms IV*. The rules, the formulas, the decisions of the computer rulers, the events of history and the wars were worked out by reverse engineering the Japanese GBA version and written anew in Python. Read them, change them, or build your own remake or simulation on them.

**To our knowledge, this is the first complete reimplementation of the engine of a Koei historical strategy game with public source code.**

The command line is only a shell around the engine, there to show that it plays from beginning to end: the game prints what you should see, and you choose by typing a number. It speaks Simplified Chinese, Traditional Chinese, Japanese and English.

[How to play](MANUAL.md#english) · [Disclaimer](DISCLAIMER.md#english)

### Getting started

You need two things:

- **Python 3.11 or newer** from <https://www.python.org/downloads/>; tick "Add python.exe to PATH" while installing. No other packages are needed.
- **Your own GBA file of the Japanese cartridge**, `Sangokushi (Japan).gba`. It is not part of this repository.

On Windows:

1. Choose **Code → Download ZIP** on this page and unpack it.
2. **Drop the GBA file on `play.bat`.** The game data are made in a few seconds and the game starts. The first time it speaks Simplified Chinese: choose `English` in row 5 of the main menu, `Language`, and it will start in English from then on.
3. From then on **double-click `play.bat`**; the GBA file is not needed any more.

You can also double-click `play.bat` first, drag the GBA file into the window and press Enter. The GBA file is only read. It is never changed and never uploaded.

On macOS and Linux, use `play.sh`:

1. Download the ZIP and unpack it in the same way.
2. Open a terminal, type `sh` and a space, drag `play.sh` into the window, then the GBA file, and press Enter. Dragging a file writes its path; you can also type it:

   ```sh
   sh play.sh "/path/to/Sangokushi (Japan).gba"
   ```

3. From then on `sh play.sh` is enough; the GBA file is not needed any more. The language is chosen as on Windows.

### Questions

**It says that the file is wrong.** Only the unchanged Japanese cartridge works: 8 MiB, SHA-1 `8A22032C016F876753EC50CC194E90D9397E297B`. Translated or modified files and archives do not; unpack an archive first.

**Where is my saved game?** In `saves/sangokushi4.sav`. The format is exactly that of the cartridge: a 64 KiB save from an emulator goes on here, and the other way round.

**How do I update?** Download the new ZIP, move the folders `saves` and `game/game_data` over from the old one, and start the game as before. Drop the GBA file again only if the notes of the update ask for it.

**May I change the officers and cities?** Yes. The data are CSV text. Change them with a spreadsheet program or an editor and start the game again. See [Changing the game data](MANUAL.md#changing-the-game-data).

**How do I change the language?** Row 5 of the main menu, `Language`. The game remembers your choice and starts in it from then on. For another language in one start only, use `play.bat --lang en` or `sh play.sh --lang en` (`chs`, `cht`, `ja`, `en`).

**What is the expanded version?** A new game first asks whether to play it. It adds what only the Power-Up Kit has: three imagined scenarios, events of history, the people of Water Margin, the lives of the officers and more.
All of it comes with this repository; no files of the kit are needed. It is off unless you choose it, and then the game is the same as the GBA version.

There is more in [`MANUAL.md`](MANUAL.md#english).

### What is in the repository

| Place | Contents |
|---|---|
| `play.bat`, `play.sh`, `play.py` | start the game: `play.bat` on Windows, `play.sh` on macOS and Linux |
| `game/` | the engine and its command line, the texts in four languages, the content of the expanded version |
| `saves/` | your saved game and your language; appears when you first save or choose a language |
| `dev/` | reverse engineering tools for the GBA version |

This is a Python rewrite based on reverse engineering: the rules were implemented anew from an analysis of the original program. There is no C or assembly source here that could be built back into the original ROM.

It is an unofficial, non-commercial fan project and has nothing to do with Koei Tecmo Games. See [`DISCLAIMER.md`](DISCLAIMER.md#english).

---

## 日本語

光栄『三國志IV』のコアエンジンを再実装した、オープンソースのプロジェクトです。ルール、計算式、コンピュータ君主の判断、歴史イベント、戦争は、GBA 版（日本版）のプログラムを解析し、Python で書き直したものです。読むことも、変えることも、自分だけのリメイクやシミュレーションに使うこともできます。

**私たちの知る限り、光栄の歴史シミュレーションゲームのエンジンを最後まで再実装し、ソースコードを公開したのは、これが初めてです。**

コマンドラインの画面は、このエンジンで最初から最後まで遊べることを示すための外側にすぎません。見えるはずの内容をゲームが文字で表示し、番号を入力して選びます。表示は簡体字中国語、繁体字中国語、日本語、英語に対応しています。

[遊び方](MANUAL.md#日本語) · [権利について](DISCLAIMER.md#日本語)

### 始め方

必要なものは二つです。

- **Python 3.11 以降**。<https://www.python.org/downloads/> から入手し、インストール時に「Add python.exe to PATH」にチェックを入れてください。ほかのパッケージは不要です。
- **自分で用意した GBA 版『三國志』（日本版）のファイル** `Sangokushi (Japan).gba`。このリポジトリには含まれていません。

Windows での手順：

1. このページの **Code → Download ZIP** からダウンロードし、展開します。
2. GBA ファイルを **`play.bat` にドラッグ＆ドロップ**します。数秒でゲームデータが作られ、そのままゲームが始まります。最初は簡体字中国語で表示されるので、メインメニューの 5 番 `Language` で `日本語` を選んでください。次からは日本語で起動します。
3. 次からは **`play.bat` をダブルクリック**するだけで遊べます。GBA ファイルはもう必要ありません。

先に `play.bat` をダブルクリックし、開いたウィンドウに GBA ファイルをドラッグして Enter キーを押しても構いません。GBA ファイルは読み取るだけで、書き換えることも、どこかへ送信することもありません。

macOS と Linux では `play.sh` を使います。

1. 同じように ZIP をダウンロードし、展開します。
2. ターミナルを開き、`sh` と空白を入力してから、`play.sh`、続けて GBA ファイルをウィンドウにドラッグし、Enter キーを押します。ドラッグするとファイルの場所が入力されます。自分で書いても同じです。

   ```sh
   sh play.sh "/path/to/Sangokushi (Japan).gba"
   ```

3. 次からは `sh play.sh` だけで遊べます。GBA ファイルはもう必要ありません。言語の選び方は Windows と同じです。

### よくある質問

**ファイルが違うと言われる。** 使えるのは、手を加えていない日本版だけです。容量は 8 MiB、SHA-1 は `8A22032C016F876753EC50CC194E90D9397E297B` です。翻訳版や改造版は使えません。圧縮ファイルは先に展開してください。

**セーブデータはどこ？** `saves/sangokushi4.sav` です。形式はカートリッジとまったく同じなので、エミュレータから書き出した 64 KiB のセーブデータをここに置けば続きを遊べます。その逆もできます。

**更新するには？** 新しい ZIP をダウンロードし、古いフォルダの `saves` と `game/game_data` を移して、これまでどおり起動します。GBA ファイルをもう一度ドロップするのは、更新の説明に書いてあるときだけです。

**武将や都市の数値を変えてもいい？** はい。データは CSV なので、表計算ソフトやエディタで書き換えて、ゲームを起動し直せば反映されます。書き方は[ゲームデータの変更](MANUAL.md#ゲームデータの変更)をご覧ください。

**言語を変えるには？** メインメニューの 5 番 `Language` で選びます。選んだ言語は記憶され、次からその言語で起動します。一度だけ別の言語で起動したいときは、`play.bat --lang ja` または `sh play.sh --lang ja` とします（`chs`、`cht`、`ja`、`en`）。

**増強版モードとは？** 新しいゲームを始めるとき、最初に使うかどうかを聞かれます。使うと、パワーアップキットだけにある内容（仮想シナリオ三本、歴史イベント、水滸伝の武将、武将列伝など）が加わります。
内容はこのリポジトリに含まれているので、パワーアップキットのファイルは不要です。初期設定では使わず、その場合は GBA 版と同じです。

詳しい遊び方は [`MANUAL.md`](MANUAL.md#日本語) をご覧ください。

### リポジトリの中身

| 場所 | 内容 |
|---|---|
| `play.bat`、`play.sh`、`play.py` | ゲームの起動。Windows では `play.bat`、macOS と Linux では `play.sh` |
| `game/` | エンジンとコマンドラインの画面、四つの言語の文章、増強版の内容 |
| `saves/` | セーブデータと、選んだ言語。最初にセーブするか言語を選んだときに作られます |
| `dev/` | GBA 版のリバースエンジニアリング用ツール |

このプロジェクトは、リバースエンジニアリングに基づいて Python で書き直したものです。元のプログラムを解析し、その結果に基づいてルールを実装し直しました。元の ROM に戻せる C やアセンブリのソースコードは含まれていません。

非公式・非営利のファンプロジェクトであり、株式会社コーエーテクモゲームスとは関係ありません。[`DISCLAIMER.md`](DISCLAIMER.md#日本語) をご覧ください。
