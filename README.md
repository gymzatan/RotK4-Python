# 三国志 IV · 命令行版

在自己的电脑上用 Python 玩《三国志 IV》。规则、数值、电脑的决定、历史事件和战争都照 GBA 日版复刻，画面换成文字：游戏打印你应当看到的内容，你输入编号来选择。
界面有简体中文、繁體中文、日本語和 English。

[English](#english) · [玩法说明](MANUAL.md) · [权利说明](DISCLAIMER.md) · [开发资料](dev/README.md)

## 开始玩

需要两样东西：

- **Python 3.11 或更新的版本**，从 <https://www.python.org/downloads/> 安装，安装时勾选「Add python.exe to PATH」。不需要再装任何别的程序包。
- **你自己的 GBA 日版《三国志》卡带映像**，即 `Sangokushi (Japan).gba`。本仓库不提供它。

Windows 上三步：

1. 在本页点 **Code → Download ZIP**，下载后解压。
2. 把 GBA 文件**拖到 `play.bat` 上**。几秒后游戏资料就生成好了，游戏随即开始。
3. 以后**双击 `play.bat`** 就能玩，不再需要 GBA 文件。

也可以先双击 `play.bat`，再把 GBA 文件拖进窗口，按回车。GBA 文件只被读取，不会被改动，也不会上传到任何地方。

macOS 和 Linux 在终端里运行，第一次写上 GBA 文件的位置，以后不写：

```sh
python3 play.py "/path/to/Sangokushi (Japan).gba"
python3 play.py
```

## 常见问题

**说文件不对。** 只认日版原样的映像：8 MiB，SHA-1 为 `8A22032C016F876753EC50CC194E90D9397E297B`。汉化版、修改版和压缩包都不行，压缩包请先解压。

**存档在哪里？** 在 `saves/sangokushi4.sav`，与原卡带的存档格式完全相同，模拟器导出的 64 KiB 存档可以放在这里接着玩，反过来也一样。

**怎么更新？** 下载新的 ZIP，把旧文件夹里的 `saves` 搬过去，再拖一次 GBA 文件。

**怎么换语言？** 主菜单里有「语言」；也可以这样启动：`play.bat --lang cht`（`chs`、`cht`、`ja`、`en`）。

**增强版模式是什么？** 开新游戏时会先问要不要开启。开启后加上 DOS 威力加强版独有的内容：三个假想剧本、历史事件、水浒武将、武将列传等。
这些内容已经附在本仓库里，不需要 DOS 版的文件。默认关闭，关闭时与 GBA 版相同。

更多玩法见 [`MANUAL.md`](MANUAL.md)。

## English

Play *Romance of the Three Kingdoms IV* in a terminal. The rules, numbers, computer players, events and wars are those of the Japanese GBA version; text takes the place of the pictures.

You need **Python 3.11 or newer** (<https://www.python.org/downloads/>, tick "Add python.exe to PATH"; no other packages) and **your own GBA file of the Japanese cartridge**,
`Sangokushi (Japan).gba`, which is not part of this repository.

1. Choose **Code → Download ZIP** on this page and unpack it.
2. **Drop the GBA file on `play.bat`.** The game data are made in a few seconds and the game starts.
3. From then on **double-click `play.bat`**; the GBA file is not needed any more.

On macOS and Linux: `python3 play.py "/path/to/Sangokushi (Japan).gba"` the first time, `python3 play.py` afterwards.
To start in English, add `--lang en`, or choose the language in the main menu. The game is saved in `saves/`.
The optional expansion of the DOS version comes with this repository; no DOS files are needed.

## 仓库里有什么

| 位置 | 内容 |
|---|---|
| `play.bat`、`play.py` | 启动游戏 |
| `game/` | 游戏本身、四种语言的文字、增强版的内容 |
| `saves/` | 你的存档，第一次存档时出现 |
| `dev/` | 逆向资料、与 ROM 的对照检查和工具；玩游戏不需要，下载的 ZIP 里没有 |

本项目是基于逆向工程的 Python 重写：规则依据对原版程序的逆向分析重新实现，仓库里没有能编译回原版 ROM 的 C 或汇编源码。

这是非官方、非商业的爱好者项目，与光荣特库摩游戏公司没有关系。见 [`DISCLAIMER.md`](DISCLAIMER.md)。
