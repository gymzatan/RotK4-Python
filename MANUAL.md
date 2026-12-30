# 玩法说明

[中文](#操作) · [English](#english) · [日本語](#日本語)

安装和第一次启动见 [`README.md`](README.md)。

## 操作

画面是文字，选择时输入选项前的编号，再按回车。能离开的问题有返回项；不能离开的问题没有。

启动时可以加的参数，写在 `play.bat`、`sh play.sh` 或 `python play.py` 后面：

| 参数 | 作用 |
|---|---|
| `--lang chs`、`cht`、`ja`、`en` | 只管这一次启动的语言；不写时用你在主菜单里选定的语言，还没选过就是简体中文 |
| `--play-log my_game.jsonl` | 把看到的每一句、每个问题和你的回答记进文件，每行一个 JSON 对象；文件已存在时接着写。不改变游戏 |

主菜单有原作标题的三项（开始新游戏、载入进度文件、登录新武将），以及单挑决战、语言和退出。选定的语言立刻记在 `saves/settings.json` 里，以后启动都用它。

## 开始新游戏

1. 是否开启**增强版模式**。`否`（第一项）是原来的内容和规则；`是` 加上威力加强版（Power-Up Kit）独有的内容：三个假想剧本、历史事件、继承人之争、水浒武将、武将列传、宝物说明，
   以及 `功能` 里的 `修改档案`。一局开始后不能改变，读档后照旧。
2. 选剧本。
3. 选由你操作的君主。可以选多位：`*` 是已选，再选一次取消，选 `决定` 结束。
4. 依次回答：是否观看别国之间的战争、史实或假想模式、登录武将是否登场、难度，最后确认。

君主列表最后三行是新君主：从登录的新君主里选一位，给他一座空白城，再从登录武将里选至多 5 名配下；他满 15 岁的子女自动加入。
登录武将登场时，没有被带走的人从下一个一月起，满 15 岁的登场。

## 登录新武将

标题的 `登录新武将` 可以新建或修改 8 名新君主和 100 名新武将：名字（1 到 4 个字，直接输入，只接受原作键盘上有的字，汉字用日文字形）、读音（假名，最多 10 个）、
年龄、性别、能力、头像（用编号选择）和血缘。

离开时询问是否保存。不保存的改动下一局仍可使用，但一局结束回到标题时会重新读取保存过的登录武将，没有保存的随之消失；从未保存过登录武将时它们仍然保留。
原作没有删除一人的功能；选 `按住 L＋R 打开` 可以清除全部登录武将。

## 单挑决战

不开新局，从 400 名武将里选人单挑：个人战、十六人淘汰赛和八队的团体战，缺的人由抽签补足。进入时询问是否使用水浒武将，不用时登录武将也在名册里。
它与增强版模式无关，也不影响存档。

## 名单和地图

选武将的名单可以重新排序：输入 `s`，再选一列。可选的列与原作相同，每张名单不一样；没有可选列的名单不显示 `s`。
多选时已做的标记随武将移动，命令按名单最后的顺序逐人执行。

主菜单的 `地图` 用文字画出全国地图：43 座城各在自己的位置上，写作 `[7 邺: 袁绍]`，没有君主的空白地写作 `10 陈留`，自己的城前面有 `*`。
输入城名前的数字，就打开那座城的情报页。地图宽 100 列，窗口窄了会折行，请把窗口拉宽。

## 战争

`战争` 逐步提问：攻打哪座城、目标已开战时是否派应援部队、武将的进言、编成（先选各队大将和副将，再定兵数和兵科）、攻城车和投石车、金、军粮，最后确认；
确认后立即进入地图战斗。派往已开战城的应援部队不立即战斗，在月末参战。
敌军来攻你直辖的城时，同样询问出城迎击还是守城、是否求援和守军编成。

每逢你的一方行动，画面列出 20x11 战场格和部队表：在地图外等候的敌方部队不写；付侦察费之前，敌方的武将和数字写作 `?`。然后询问选哪支部队，移动到哪一格，
或执行哪条命令：`计略`、`撤退`、`停战`、`灭火`、`倒戈`、`修复`、`叫骂`、`情报`、`委任`、`陷阱`、`出征`，以及对相邻敌军的攻击菜单。选格子时输入 `x,y`。
战报写主将的名字和他在地图上的标记，例如 `曹仁(A2) 攻击 袁绍军(D1)`；付侦察费之前，敌军只写是谁的军队。
单挑时，每次交手后写出双方剩下的体力，例如 `典韦 63/220`；满值是 220，到 0 就落败。
委任的部队由电脑指挥。打满 30 回合仍没有结果的战斗在之后的月末继续。

选部队时输入 `1` 打开 `储存`、`载入`。

## 功能

你的回合的 `功能` 有五项：`储存`、`载入`、`讯息速度`（消息等待的长短，1 到 5）、`战争`（是否观看别国之间的战争）、`结束`（这位君主改由电脑操作，再问是否回到标题；
还有别的玩家时可以继续）。增强版模式多一项 `修改档案`：修改任何武将的能力、特技、忠诚等，或任何城市的数值，不用掉回合。

所有玩家都离开之后可以继续看电脑之间的天下：程序在电脑的回合之后询问，看到下一位君主、一个月、一年，或者选一位君主接着玩。

## 存档

`功能` 菜单和战斗中的 `储存` 写同一份存档 `saves/sangokushi4.sav`。原作只有一份存档，再存会覆盖；存之前会显示现有存档的年月、城市和君主并询问。
`载入` 在标题、`功能` 菜单和战斗中都有。

存档是一块 64 KiB 的映像，与原卡带的存档逐字节同格式：模拟器导出的存档可以直接放在这里读出，反过来也一样。想多留几份，复制这个文件就行。
增强版模式的局只能用本程序继续。

随机数种子不在存档里，与原作相同：开机后读档，种子由标题画面停留的情形决定。

## 修改游戏资料

`game/game_data/` 是第一次启动时由 GBA 文件生成的 CSV 文本。生成以后它就是你的，可以随意修改：改好存盘，再启动游戏就生效。游戏只看文件是否齐全，不管内容有没有改过。

| 想改什么 | 文件 | 什么时候生效 |
|---|---|---|
| 武将的统御、武力、智力、政治、魅力等 | `game/game_data/profiles.csv` | 立刻，已有的存档也一样 |
| 开局时的城市、势力和武将（金、军粮、士兵、忠诚、所在城市等） | `game/game_data/scenarios/`，`scenario_0` 至 `scenario_5` 依次是六个剧本 | 新开的局 |
| 武将和城市的中文名、英文名 | `game/texts/people_names.csv`、`game/texts/city_names.csv` | 立刻 |
| 武将的日文名 | `profiles.csv` 的 `name_ja` | 立刻 |

- 列名冒号后面是写法：`u8` 是 0 到 255 的整数，`u16` 是 0 到 65535 的整数，`x` 开头的是 `0x` 开头的十六进制数，`*21` 表示用空格隔开的 21 个数，`text9` 是最多 9 个字节的日文字。
- 不要改 `address` 一栏和行首的编号，也不要增删行。
- 用表格软件保存时选「CSV UTF-8（逗号分隔）」。填错的地方，启动时会指出是哪个文件、哪一行、哪一栏。
- 再拖一次 GBA 文件会重新生成全部资料，**盖掉你的修改**；想恢复原样时就这样做，想保留就先备份。
- 想同时留着几套资料，把整个 `game_data` 复制到别处再改，用 `play.bat --asset-dir 文件夹`（macOS 和 Linux 是 `sh play.sh --asset-dir 文件夹`）启动。

---

## English

For installing and the first start see [`README.md`](README.md#english).

### Controls

The screen is text. Type the number in front of a row and press Enter. A question that you can leave has a row for going back; one that you cannot leave has none.

These can follow `play.bat`, `sh play.sh` or `python play.py` when you start the game:

| Option | What it does |
|---|---|
| `--lang chs`, `cht`, `ja`, `en` | the language of this start only; without it the game speaks the language that you have chosen in the main menu, and Simplified Chinese before any choice |
| `--play-log my_game.jsonl` | writes every sentence you see, every question and your answers to a file, one JSON object per line; a file that exists goes on. The game itself does not change |

The main menu has the three rows of the original title (`Start a new game`, `Load the saved game`, `Register a new officer`), and the single combats, the language and `Quit`. The language that you choose is written to `saves/settings.json` at once, and the game starts in it from then on.

### A new game

1. Whether to play the **expanded version**. `No`, the first row, keeps the original content and rules. `Yes` adds what only the Power-Up Kit has: three imagined scenarios, events of history,
   quarrels over the succession, the people of Water Margin, the lives of the officers (in Chinese only), the stories of the treasures, and `Edit the files` under `System`. It cannot be changed once the game has begun, and loading keeps it.
2. The scenario.
3. The rulers you play. There can be several: `*` marks a chosen one, choosing again takes the mark away, and `Done` ends the choice.
4. Then: whether to watch the wars of the others, normal or fictional mode, whether registered officers appear, and the level. A last question confirms everything.

The last three rows of the list of rulers are new rulers. Choose one of your registered rulers, give him an unowned city, and pick up to 5 registered officers to follow him; his children of 15 and over join by themselves.
When registered officers appear, those who were not taken along come in from the next January on, once they are 15.

### Registering officers

`Register a new officer` on the title creates or changes 8 new rulers and 100 new officers: the name (1 to 4 characters typed directly; only characters on the keyboard of the original, in their Japanese form),
the reading (up to 10 kana), age, sex, abilities, portrait (chosen by number) and family.

You are asked whether to save when you leave. Unsaved changes can still be used in the next game, but the saved officers are read again when a game ends and returns to the title, and what was not saved is then lost. If officers were never saved at all, they stay.
The original cannot delete a single person; `Open it with L+R held` can delete all registered officers.

### Single combats

Officers from a list of 400 fight each other without a new game: one against one, a tournament of sixteen, or eight teams. Empty places are filled by lot. You are first asked whether the people of Water Margin take part; if not, your registered officers are in the list too.
This does not depend on the expanded version and does not touch the saved game.

### Lists and map

Lists of officers can be sorted: type `s` and choose a column. The columns are those of the original and differ from list to list; a list without them does not show `s`.
When several officers can be chosen, the marks move with them, and the order is carried out in the final sequence of the list.

`Map` among the orders draws the whole country in text: each of the 43 cities stands in its place, as `[7 Ye: Yuan Shao]`, or as `10 Chen Liu` if it has no ruler, and your own cities have a `*` in front.
Type the number of a city to open its page of information. The map is 100 columns wide; widen the window if its lines break.

### War

`War` asks step by step: which city to attack, whether to send reinforcements if a battle is already going on there, what the officers advise, the units (first the leader and deputy of each, then men and type), battering rams and catapults, gold and food. A last question confirms.
The battle on the map begins at once. Reinforcements for a battle that is already going on do not fight at once but at the end of the month.
When an enemy attacks a city that you rule directly, you are asked in the same way whether to meet him outside or hold the city, whether to ask for help, and how to form the defenders.

Whenever your side moves, the game prints the 20x11 fields of the battle and a table of the units. Enemy units still waiting off the map are not listed, and until you pay for scouting, the officers and numbers of the enemy read `?`.
Then you choose a unit and either a field to move to or an order: `Schemes`, `Retreat`, `Truce`, `Put out fire`, `Defection`, `Repair the gate`, `Taunts`, `Information`, `Delegate`, `Traps`, `Sortie`, or an attack on an enemy next to it. A field is typed as `x,y`.
Reports of the fighting give the leader and his mark on the map, for example `Cao Ren (A2)`; until you pay for scouting, an enemy unit is only called by its army.
In a duel, the strength that both fighters have left is printed after every clash, for example `Dian Wei 63/220`; 220 is full, and whoever comes down to 0 has lost.
The computer leads a delegated unit. A battle without a result after 30 turns goes on at the end of the following month.

Type `1` while choosing a unit to open `Save` and `Load`.

### System

`System` in your turn has five rows: `Save`, `Load`, `Wait` (how long messages stay, 1 to 5), `War` (whether to watch the wars of the others) and `Finish` (the computer takes over this ruler, and you are asked whether to return to the title;
with other players left, the game can go on). The expanded version adds `Edit the files`, which changes the abilities, skills, loyalty and more of any officer, or the figures of any city, without using up a turn.

After all players have left you can go on watching the computer players: the program asks after their turns whether to go on to the next ruler, for a month or for a year, or to take over a ruler and play.

### Saved games

`Save` under `System` and in battle writes the same file, `saves/sangokushi4.sav`. The original has a single saved game, and saving again replaces it; before that the game shows the date, city and ruler of the one that is there and asks.
`Load` is on the title, under `System` and in battle.

The file is an image of 64 KiB, byte for byte in the format of the cartridge: a save exported from an emulator can be read here, and the other way round. Copy the file if you want to keep several.
A game of the expanded version can only be continued with this program.

As in the original, the seed of the random numbers is not saved. After a fresh start and a load it depends on how long the title was open.

### Changing the game data

`game/game_data/` is CSV text, made from your GBA file at the first start. From then on it is yours to change: save your changes and start the game again. The game only looks whether the files are all there, not whether they were changed.

| What to change | File | When it counts |
|---|---|---|
| leadership, martial, intelligence, politics, charm and more of the officers | `game/game_data/profiles.csv` | at once, in saved games too |
| the cities, forces and officers at the beginning (gold, food, soldiers, loyalty, place and more) | `game/game_data/scenarios/`; `scenario_0` to `scenario_5` are the six scenarios in their order | in new games |
| the English and Chinese names of officers and cities | `game/texts/people_names.csv`, `game/texts/city_names.csv` | at once |
| the Japanese names of officers | `name_ja` in `profiles.csv` | at once |

- The part of a column name behind the colon says how it is written: `u8` is a whole number from 0 to 255, `u16` one from 0 to 65535, `x` stands for a hexadecimal number that begins with `0x`, `*21` means 21 numbers with spaces between them, and `text9` is Japanese text of at most 9 bytes.
- Leave the column `address` and the numbers at the beginning of the rows as they are, and do not add or remove rows.
- Save as "CSV UTF-8 (Comma delimited)" in a spreadsheet program. If something is filled in wrongly, the game names the file, the line and the column when it starts.
- Dropping the GBA file again makes all the data anew and **overwrites your changes**. Do that to get the original back; make a copy first if you want to keep yours.
- To keep several sets, copy the whole folder `game_data` elsewhere, change the copy and start with `play.bat --asset-dir FOLDER` (`sh play.sh --asset-dir FOLDER` on macOS and Linux).

---

## 日本語

インストールと最初の起動については [`README.md`](README.md#日本語) をご覧ください。

### 操作

画面は文字です。選択肢の番号を入力し、Enter キーを押します。やめられる質問には戻る項目があり、やめられない質問にはありません。

起動するとき、`play.bat`、`sh play.sh`、`python play.py` の後ろに次の指定を付けられます。

| 指定 | 働き |
|---|---|
| `--lang chs`、`cht`、`ja`、`en` | 今回の起動だけに使う言語。書かなければメインメニューで選んだ言語、まだ選んでいなければ簡体字中国語です |
| `--play-log my_game.jsonl` | 表示された文、質問、自分の答えをすべてファイルに記録します。一行が一つの JSON オブジェクトで、ファイルがすでにあれば続きに書き足します。ゲームの内容は変わりません |

メインメニューには、元のタイトル画面の三項目（`新しくゲームを始める`、`データをロードする`、`新武将を登録する`）と、一騎討ち、言語、`終了` があります。選んだ言語はすぐに `saves/settings.json` に保存され、次からはその言語で起動します。

### 新しくゲームを始める

1. **増強版モード**を使うかどうか。最初の項目 `いいえ` は元の内容とルールのままです。`はい` を選ぶと、パワーアップキットだけにある内容が加わります。仮想シナリオ三本、歴史イベント、跡継ぎ争い、水滸伝の武将、武将列伝（中国語のみ）、宝物の説明と、
   `機能` の中の `ファイル修正` です。始めた後は変えられず、ロードしてもそのままです。
2. シナリオを選びます。
3. 自分で操作する君主を選びます。複数選べます。`*` は選択済みの印で、もう一度選ぶと外れます。`決定` で終わります。
4. 続いて、他国の戦争を見るか、モード（通常か仮想）、登録武将を登場させるか、ゲームレベルを答え、最後に全体を確認します。

君主の一覧の最後の三行は新君主です。登録した新君主から一人を選び、空白の都市を一つ与え、登録武将から配下を五人まで選びます。十五歳以上の子は自動的に加わります。
登録武将を登場させる場合、連れて行かなかった人物は、次の一月から、十五歳になった者が順に登場します。

### 新武将の登録

タイトルの `新武将を登録する` では、新君主 8 人と新武将 100 人を作成・変更できます。名前（1 〜 4 文字を直接入力。元のゲームの文字盤にある字だけが使えます）、読み（仮名で 10 文字まで）、
年齢、性別、能力、顔（番号で選択）、血縁を決めます。

終わるときに、保存するかどうかを聞かれます。保存しなかった変更も次のゲームでは使えますが、ゲームが終わってタイトルに戻ると保存済みの登録武将が読み直され、保存していない分は消えます。一度も保存したことがなければ、そのまま残ります。
元のゲームに一人だけを消す機能はありません。`L＋R を押しながら開く` を選ぶと、登録した武将をすべて消せます。

### 一騎討ち

新しいゲームを始めずに、400 人の中から選んだ武将どうしを戦わせます。個人戦、十六人の勝ち抜き戦、八組の団体戦があり、足りない人数は抽選で補います。最初に水滸伝の武将を使うかどうかを聞かれ、使わない場合は登録武将も名簿に入ります。
増強版モードとは関係なく、セーブデータにも影響しません。

### 一覧と地図

武将の一覧は並べ替えられます。`s` を入力し、列を選びます。選べる列は元のゲームと同じで、一覧ごとに違います。選べる列がない一覧には `s` が出ません。
複数を選ぶ一覧では、付けた印は武将と一緒に動き、命令は最後の並び順に一人ずつ実行されます。

コマンドの `地図` は、全国地図を文字で描きます。43 の都市がそれぞれの位置に `[7 鄴: 袁紹]` のように並び、君主のいない空白地は `10 陳留`、自分の都市には前に `*` が付きます。
都市の前の数字を入力すると、その情報が開きます。地図の幅は 100 桁です。行が折り返されるときは、ウィンドウを広げてください。

### 戦争

`戦争` では順に質問されます。攻める都市、すでに戦っている都市へ応援部隊を送るか、武将の進言、編成（先に各部隊の大将と副将、次に兵数と兵科）、衝車と発石車、金、兵糧を決め、最後に確認します。
確認すると、すぐに地図上の戦いに入ります。すでに戦っている都市への応援部隊はすぐには戦わず、月末に参戦します。
敵が直轄の都市に攻めてきたときも、出陣して迎え撃つか城を守るか、援軍を求めるか、守備側の編成をどうするかを同じように聞かれます。

自分の側が動くたびに、20x11 の戦場と部隊の表が表示されます。地図の外で待っている敵の部隊は載りません。偵察の費用を払うまで、敵の武将と数は `?` です。
次に部隊を選び、移動先を選ぶか、命令を出します。命令は `計略`、`退却`、`停戦`、`消火`、`寝返`、`修復`、`罵声`、`情報`、`委任`、`罠`、`出陣` と、隣の敵への攻撃です。場所は `x,y` の形で入力します。
戦いの結果は `曹仁(A2)` のように、大将の名前と地図上の印で表示されます。偵察の費用を払うまで、敵の部隊はどの軍かだけが分かります。
一騎討ちでは、打ち合うたびに両者の残りの体力が `典韋 63/220` のように表示されます。満タンは 220 で、0 になると負けです。
委任した部隊はコンピュータが指揮します。30 ターンで決着がつかない戦いは、その後の月末に続きます。

部隊を選ぶときに `1` を入力すると、`セーブ` と `ロード` が開きます。

### 機能

自分の番の `機能` には五つの項目があります。`セーブ`、`ロード`、`ウェイト`（メッセージの待ち時間、1 〜 5）、`戦争`（他国の戦争を見るかどうか）、`終了`（その君主をコンピュータに任せ、タイトルに戻るかどうかを聞かれます。
ほかのプレイヤーが残っていれば続けられます）です。増強版モードには `ファイル修正` が加わり、どの武将の能力、特技、忠誠なども、どの都市の数値も、手番を使わずに変えられます。

プレイヤーが全員抜けた後も、コンピュータどうしの成り行きを見続けられます。コンピュータの番の後に、次の君主まで、一か月、一年のどこまで見るか、または君主を選んで続きを遊ぶかを聞かれます。

### セーブ

`機能` と戦闘中の `セーブ` は、同じ一つのファイル `saves/sangokushi4.sav` に書き込みます。元のゲームと同じくセーブデータは一つだけで、もう一度セーブすると上書きされます。その前に、今あるデータの年月、都市、君主を示して確認します。
`ロード` はタイトル、`機能`、戦闘中にあります。

ファイルは 64 KiB で、カートリッジのセーブデータと一バイトも違わない形式です。エミュレータから書き出したデータをここで読み込むことも、その逆もできます。いくつか残したいときは、このファイルをコピーしてください。
増強版モードのゲームの続きは、このプログラムでしか遊べません。

乱数の種は、元のゲームと同じくセーブデータに入りません。起動してからロードした場合、種はタイトル画面にいた間の様子で決まります。

### ゲームデータの変更

`game/game_data/` は、最初の起動のときに GBA ファイルから作られる CSV です。作られた後は自由に変更できます。書き換えて保存し、ゲームを起動し直せば反映されます。ゲームが確かめるのはファイルがそろっているかどうかだけで、中身が変わっていても構いません。

| 変えたいもの | ファイル | 反映される時期 |
|---|---|---|
| 武将の統率、武力、知力、政治、魅力など | `game/game_data/profiles.csv` | すぐに。セーブデータの続きにも反映されます |
| 開始時の都市、勢力、武将（金、兵糧、兵士、忠誠、所在など） | `game/game_data/scenarios/`。`scenario_0` から `scenario_5` が順に六つのシナリオです | 新しく始めたゲーム |
| 武将と都市の中国語名、英語名 | `game/texts/people_names.csv`、`game/texts/city_names.csv` | すぐに |
| 武将の日本語名 | `profiles.csv` の `name_ja` | すぐに |

- 列名のコロンの後ろは書き方です。`u8` は 0 から 255 までの整数、`u16` は 0 から 65535 までの整数、`x` で始まるものは `0x` で始まる十六進数、`*21` は空白で区切った 21 個の数、`text9` は 9 バイトまでの日本語の文字です。
- `address` の列と行の先頭の番号は変えないでください。行の追加や削除もしないでください。
- 表計算ソフトでは「CSV UTF-8（コンマ区切り）」で保存してください。書き間違いがあると、起動時にファイル、行、列を示します。
- GBA ファイルをもう一度ドロップすると、データがすべて作り直され、**変更した内容は上書きされます**。元に戻したいときの方法でもあります。残したいときは先にコピーを取ってください。
- 何種類か使い分けたいときは、`game_data` フォルダを丸ごと別の場所にコピーして書き換え、`play.bat --asset-dir フォルダ`（macOS と Linux では `sh play.sh --asset-dir フォルダ`）で起動します。
