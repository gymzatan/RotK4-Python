# Disclaimer & Notice / 免责声明 / 免責事項

[English](#english) · [中文](#中文简体) · [日本語](#日本語)

## English

This project is an **unofficial, fan-made reimplementation** of the strategy game
*Romance of the Three Kingdoms IV* (三國志IV). It is **not affiliated with,
authorized, sponsored, or endorsed by Koei Tecmo Games Co., Ltd.**

*Romance of the Three Kingdoms*, *三國志 / 三国志*, and the original game, its
scenarios, characters, text, artwork, and music are trademarks and/or
copyrighted works of **Koei Tecmo Games Co., Ltd.** All rights to the original
game belong to their respective owners. The names "KOEI" and "Koei Tecmo" are
used only for identification and do not imply any endorsement.

### What is in this distribution
- **Source code** (`*.py`): written in Python by this project's authors. It
  reimplements the game logic on the basis of reverse engineering the program of
  the GBA version (for the optional expansion mode, that of the Power-Up Kit), for
  study and game-preservation purposes. It contains no machine code of the
  original program and cannot be built back into the original ROM.
- **`game/texts/`**: the words on the screen and translations. The English wording
  is this project's own. The Chinese wording follows the official Chinese DOS
  edition with the Power-Up Kit. In `ui_text.csv` the rows `native.*` also hold
  Japanese sentences of the original game, by which the program finds their
  translations. What is taken from the original **remains the property of its
  rights holders**.
- **`game/expansion/`**: scenarios, people and sentences that only the Power-Up Kit
  has, as CSV text. They are **derived from the original game and remain the
  intellectual property of Koei Tecmo Games**, not an original work of this project.
- **`dev/`** (not part of the ZIP download): notes on how the original game works
  and recorded cases that the checks compare with.
- **Not included**: any ROM image, and any program or data file of the original
  game. The scenario tables and the officer and city parameters of the GBA version
  are not included either: the program reads them, and the text that the game
  shows, on your own computer out of the GBA file that you supply, into
  `game/game_data/`. Do not pass that folder on.

### Intent
This is a **non-commercial** project for educational study and game preservation.
It is not a substitute for the original game; please support the official
release.

### Rights holders
If you represent Koei Tecmo Games and object to any material here, please contact
the maintainers; the disputed material will be removed promptly.

---

## 中文（简体）

本项目是策略游戏《三国志IV》的**非官方、爱好者重制版**，**与光荣特库摩游戏公司
（Koei Tecmo Games Co., Ltd.）没有任何隶属、授权、赞助或背书关系**。

《三国志》及原版游戏的剧本、人物、文本、美术与音乐均为**光荣特库摩游戏公司**的
商标及/或受版权保护的作品，原版游戏的一切权利归各自所有者所有。文中出现的
"KOEI / 光荣特库摩"仅用于指代识别，不代表任何形式的认可或合作。

### 本发行包含内容
- **源代码**（`*.py`）：由本项目作者用 Python 编写，依据对 GBA 版程序的逆向分析（增强版模式依据
  威力加强版的程序）重新实现游戏逻辑，仅用于学习研究与游戏保存。其中不含原版程序的机器码，也不能编译出原版 ROM。
- **`game/texts/`**：界面文字和译文。英文由本项目编写；中文照官方 DOS 中文威力加强版的译法；
  `ui_text.csv` 的 `native.*` 各行还有原版游戏的日文句子，程序靠它们查找译文。
  取自原版的部分**权利仍归原权利人所有**。
- **`game/expansion/`**：威力加强版独有的剧本、人物和句子，写成 CSV 文本。它们**取自原版游戏，
  其知识产权仍归光荣特库摩所有**，并非本项目原创。
- **`dev/`**（下载的 ZIP 里没有）：原版游戏运作方式的笔记，以及检查所对照的记录。
- **不包含**原版游戏的任何 ROM、程序或数据文件，也不包含 GBA 版的剧本表、武将和城市数值：
  程序在你自己的电脑上从你提供的 GBA 文件里读出它们和游戏显示的原文，写进 `game/game_data/`。
  请不要传播那个文件夹。

### 目的
本项目为**非商业**的学习研究与游戏保存项目，无法替代原版游戏，请支持官方正版。

### 权利人
若您是光荣特库摩游戏公司的权利代表并对此处任何内容持有异议，请联系维护者，
相关内容将被及时移除。

---

## 日本語

本プロジェクトは、シミュレーションゲーム『三國志IV』の**非公式なファンによる再実装**です。
**株式会社コーエーテクモゲームス（Koei Tecmo Games Co., Ltd.）とは提携しておらず、許諾、後援、
推奨のいずれも受けていません。**

『三國志』および元のゲームのシナリオ、人物、文章、美術、音楽は、**株式会社コーエーテクモゲームス**の
商標または著作物です。元のゲームに関するすべての権利は、それぞれの権利者に帰属します。
「KOEI」「コーエーテクモ」の名称は識別のために用いるもので、承認や協力関係を示すものではありません。

### 配布物に含まれるもの
- **ソースコード**（`*.py`）：本プロジェクトの作者が Python で書いたものです。GBA 版のプログラム
  （任意の増強版モードについてはパワーアップキットのプログラム）のリバースエンジニアリングに基づき、
  研究とゲーム保存のためにゲームのロジックを実装し直しています。元のプログラムの機械語は含まず、
  元の ROM を作り出すこともできません。
- **`game/texts/`**：画面の文章と翻訳です。英語は本プロジェクトが書いたものです。中国語は公式の DOS 中国語版
  パワーアップキットの訳に従っています。`ui_text.csv` の `native.*` の行には、訳文を探すために使う、元のゲームの
  日本語の文も入っています。元のゲームから取った部分の**権利は元の権利者に帰属します**。
- **`game/expansion/`**：パワーアップキットだけにあるシナリオ、人物、文章を CSV にしたものです。**元のゲームに
  由来し、その知的財産権はコーエーテクモゲームスに帰属します**。本プロジェクトの創作物ではありません。
- **`dev/`**（ZIP には入っていません）：元のゲームの仕組みについての記録と、検査で照合する記録です。
- **含まれないもの**：元のゲームの ROM、プログラム、データファイルは一切含みません。GBA 版のシナリオの表、
  武将と都市の数値も含みません。これらとゲームが表示する原文は、利用者自身のパソコンで、利用者が用意した
  GBA ファイルから読み出し、`game/game_data/` に書き込みます。このフォルダを他人に渡さないでください。

### 目的
本プロジェクトは、研究とゲーム保存のための**非営利**のプロジェクトです。元のゲームの代わりになるものでは
ありません。公式の製品を応援してください。

### 権利者の方へ
株式会社コーエーテクモゲームスの権利を代表する方で、ここにある内容に異議がある場合は、管理者までご連絡ください。
該当する内容を速やかに削除します。
