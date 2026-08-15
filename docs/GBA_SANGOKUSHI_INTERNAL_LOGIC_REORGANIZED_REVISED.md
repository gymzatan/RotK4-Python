# GBA《三国志4》反编译参考文档

> **ROM**: `SANGOKUSHI` (`ASXJ / C8`) | GBA | 8 MiB

# Part I: 概述与约定

本文档汇总 GBA 版《三国志4》的反编译结果，用于支撑以下工作：

- 静态表与剧本数据提取
- 运行时结构建模
- 命令系统与月结算复刻
- 战争与战场系统复刻
- 工程命名、别名与代码映射整理

文档只保留三类内容：

- 可由 ROM 代码、静态表、字符串、交叉引用或稳定运行时行为直接支持的结论。
- 对公开词牌尚未恢复、但行为边界已稳定的函数、字段与流程给出的**工程别名**。
- 明确标注为**未定项**的空白点；这类条目只说明缺口，不补猜测公式。

地址默认写作 GBA ROM 绝对地址；字段偏移默认相对于对应 runtime 结构基址。除特别说明外，文中的“字段”“函数”“helper”“wrapper”“dispatcher”“presenter”“editor”“work-object”“scratch packet”等术语均用于描述代码结构与调用角色，而非原作 UI 文案。

## 文档约定

- **已确认**：有直接 ROM 证据支持，可以据此实现。
- **工程别名**：行为边界已稳定，但原始公开词牌或更细命名尚未恢复；可直接用于代码命名。
- **未定项**：当前证据不足，只列缺口，不做推断。

## 当前实现完整性边界

当前不能使用“玩法边界已经全部关闭”或 `boundary_count=0` 作为技术结论。已知仍开放的
上层边界至少包括：

- 无活动在职武将势力的崩溃/中立化、继承/再起/统一完整状态机，以及六剧本长期 outcome
  的同初态、同 RNG ROM parity；已闭合的 target-slot 逐月差分不再列作开放项。
- 战场通用 reachable-cell/route-work 的其余生产消费与清理、`0x0804B7F4` 出阵、完整撤退、
  HCOM outer tail 和 `0x080506E4` 决战 continuation；远程、火计、六个计略 picker 和
  五个 precontact movement wrapper 已在各自声明范围内闭合，不能再列作开放项，也不能
  据此外推整个战场 COM 已完成。
- 玩家可见日志、难度全 xref、完整输入/presenter/hardware/audio、真实 WRAM/save/RNG
  corpus 和最终全剧本策略矩阵。

完整工作范围和逐项验收规则维护在 `docs/REMAINING_BOUNDARIES.md`。该总账不覆盖本文的
技术事实；任何新下层缺口必须先归入总账，再根据直接证据更新本文并实现。

战争之外的公共 COM 主链已经连续接入：`0x0801A3A2 -> 0x08019FA8` 运行
`0x08012968/0x08012B74/0x08011BE8`，再经 `0x0801A084` 调用完整
`0x08018798..0x08018E96` 城市命令 planner。`execute_strategic_com_turn()` 的 faithful
路径不会调用 legacy `StrategicAI._decide_*` 非战争 policy；这些方法只保留为兼容
surface。因此这条链不属于当前剩余边界，也不得用旧 placeholder 文案把它重新列为开放。

## 目录

- Part II: 数据层地基
  - 静态数据与剧本加载
  - 运行时总结构
  - 共享 helper、属性与标志
  - 生命周期与非战争 runtime foundation
- Part III: 命令系统
  - 内政四项：开发 / 治水 / 商业 / 技术
  - 人事：搜索 / 登用 / 褒美 / 施し
  - 商人：米売 / 米買 / 弩 / 強弩 / 軍馬
  - 计略：埋伏 / 作敵 / 駆虎 / 流言 / 焼討 / 諜報
  - 外交：同盟 / 共同 / 進物 / 勧告 / 破棄 / 捕虏 / 要請
  - 君主：処分 / 任命 / 放浪 / 委任 / 本国 / 属領
  - 情报
  - 助言 / 訪問
- Part IV: 界面与系统外围
  - 标题 / 新游戏设置 / 新武将注册 / START / SELECT / 主菜单地图
- Part V: 军事与战争
  - 军事（战争之外，战争入口到进图初始化已切开）
  - 战场 direction / weather / wind / strategy family
  - 已验证覆盖的 battle root precheck / retreat 分支

---
# Part II: 数据层地基
## 静态数据与剧本加载

### 4.1 ROM 基本信息

- 标题：`SANGOKUSHI`
- 游戏码：`ASXJ`
- 厂商码：`C8`
- 版本：`0`
- ROM 大小：8 MiB

### 4.2 静态主表

#### 城市静态表

- 基址：`0x0821C724`
- 数量：43
- 步长：`0x20`

已确认：

- `+0x0C..+0x19`：邻接城市 ID 列表
- `+0x1A/+0x1B`：地图坐标
- `+0x1C`：静态城市商贸旗标

#### profile / 人物静态表

- ROM profile bank 基址：`0x082095C0`
- 步长：`0x24`
- 已验证并非只有 200 条，至少覆盖 `0..461`
- 462 以后转入 RAM custom profile bank

profile 已确认字段：

- `+0x00..+0x07`：CP932/gaiji 武将名，零终止
- `+0x09..+0x13`：半角カナ读音，零终止
- `+0x1A` 低 byte：`family_id`
- `+0x1A` 高 byte：personality byte
- `+0x1C`：packed hidden-trait family
- `+0x1E`：统率
- `+0x1F`：武力
- `+0x20`：知力
- `+0x21`：政治
- `+0x22`：魅力

`0xEBxx` 区间有一组游戏内 gaiji，用于 `瓚 / 彧 / 遼 / 龐 / 褚 / 鄴 / 譙 / 笮 / 蹋` 等 CP932 标准表外或本作字库重定义字。`gba_profile_runtime.decode_gba_cp932_text()` 现在作为 profile 名称、读音与 static city 名称的共享解码器；profile hydrate 会把真实姓名写入 `Officer.name/name_ch`。

### 4.3 剧本静态块

- 剧本头表：`0x21C34C`，`6 × 0xA4`
- 剧本标题指针表：`0x1F7F24`
- 剧本城市初始值总表：`0x21CC84`，`6 × 43 × 0x5C`
- 剧本元数据 hub：`0x0F9CC0`

剧本头已确认：

- `+0x00`：年份（u16）
- `+0x02`：月份（byte）
- 6 个剧本 header 原始年月为 `189/11, 194/10, 201/9, 208/8, 221/3, 235/1`。剧本选择文本显示为下一月：`189/12, 194/11, 201/10, 208/9, 221/4, 235/2`；`scenario_data.build_scenario()` 使用显示年月作为实际开局 `GameState.current_month`，同时保留 raw header。

剧本城市初值块 `0x5C` 中已确认字段：

- `+0x00`：`next_owned_city_id`（byte）
- `+0x10`：人口（100 人单位）
- `+0x12`：金
- `+0x14`：粮
- `+0x18`：归属 `force_slot`，`0xFF` 表无主
- `+0x19`：开发
- `+0x1A`：治水
- `+0x1B`：商业
- `+0x1C`：技术
- `+0x1D`：城市级别 `city_class`
- `+0x1E`：民忠

- GBA 剧本初值不是完全照搬 SFC。
- 208（赤壁）与 221（三国鼎立）与 SFC 极近。
- 189 / 194 / 201 / 235 差异明显，应单独以 GBA 表为准。

### 4.4 剧本初始化主入口

主入口：`0x08086D6C`

执行链：

1. 保存旧 `*(u32*)0x02013500` 与 `*(u8*)(0x02013500+4)`
2. 从 ROM 模板 `0x08219238` 拷 `0x588` 字节到运行时 `0x02013500`
3. 从剧本头表取 `0xA4` 字节，拷到运行时 `0x0201345C`
4. 恢复旧 flags word、恢复 byte `+0x04`、把 1-based 剧本号写入 `0x02013500+5`
5. `0x0AABF8(start=0, count=43, scenario_id)`：把 43 城剧本块拷到 `0x02018588`
6. `0x0616A0(start=0, count=25, scenario_id)`：把 25 槽 force/special-slot 表拷到 `0x020194FC`

因此 GBA 开局加载链是：

```text
global runtime template
-> scenario header
-> city init block
-> 25-slot force/special-slot runtime block
-> active officer runtime init
-> runtime summaries rebuild
```

---

## 运行时总结构

### 5.1 官员 runtime 双表

#### runtime-A

- getter：`0x080067C4`
- 基址：`0x02013A88`
- 步长：`0x14`
- 有效 id 范围：`1..400`

已确认字段：

- `+0x00`：`next_officer_id_u16`
- `+0x08`：忠誠度
- `+0x0C`：battle-side capability dword
  - `0x080076B8 .. 0x08007928` 会直接测试这颗 dword 的 bit `12..26`
  - 其中 `0x080077D0 / 0x08007818` 不是纯 bit test：
    - bit `19` 命中，或 `0x0805FF2C(officer, 0x22) != 0`
    - bit `20` 命中，或 `0x0805FF2C(officer, 0x23) != 0`
- `+0x10`：flag / office word
  - 低 4 位：`slot_nibble / office code`
  - `0x0100`：`0x08007B9C` 测试的 raw bit
  - `0x4000`：`0x08008E84` 测试、`0x08008EB0 / 0x08008ED4` 读写的 raw bit
- `+0x12`：`profile_index_u16`

配套 helper：

- `0x08006FC8`：忠誠度 getter
- `0x08006FEC`：忠誠度 setter
- `0x08007028 / 0x08007070`：忠誠度 clamp/add

#### runtime-B

- 基址：`0x020159AC`
- 步长：`0x1C`

已确认字段：

- `+0x03`：两个 4-bit selector 打包 byte
  - `0x08007344`：取高 nibble；若值为 `0xF` 则返回 `0xFF`
  - `0x0800738C`：取低 nibble，并映射为 `nibble + 4`；若值为 `0xF` 则返回 `0xFF`
  - `0x080073D8(officer, code)`：测试给定 `code` 是否命中这两个 transformed selector 之一
- `+0x05`：搜索/密偵 area id
- `+0x06`：CITY 四项月增长 per-officer side-effect capped byte
  - `0x08007E4C`：raw getter
  - `0x08007EAC`：capped add / setter
  - cap 来自 runtime-B template `0x080D2F68[+0x06] = 0xFA`
  - 最终工程名可按 `city4_monthly_gain_side_effect_byte` 理解
- `+0x07`：battle-side cost capped byte
  - `0x08007F54(officer, value)`：capped add / setter
  - cap 来自 runtime-B template `0x080D2F68[+0x07] = 0xFA`
  - `0x0805B88C(officer, amount)` 会从 `linked_root = 0x0805A6B8(officer)` 开始，沿 `0x0805AB40 = runtime-B +0x0E next` 扫整条 chain，并对每个 officer 调 `0x08007F54(each, amount)`

初始化：

- `0x08008B34`：runtime-B blank/template init
- 在 scenario init 中对 active officers 调用

### 5.2 profile bank

- getter：`0x08006728`
- ROM bank：`0x082095C0 + idx * 0x24`，有效到 `idx=461`
- RAM custom bank：`0x0201597C + idx * 0x24`，范围 `462..569`（`108` 槽，恰好对应 `0x02019A74..0x0201A9A3`）

- 更准确的对象是“profile bank”，其中包含标准武将、特殊 profile、边境/异民族 profile 以及可编辑 custom profile。

### 5.3 城市 runtime 表

- getter：`0x0A8188`
- 基址：`0x02018588`
- 步长：`0x5C`

已确认字段总表：

| 偏移 | 含义 |
|---|---|
| `+0x00` | `next_owned_city_id_u8` |
| `+0x02` | `head_owned_officer_id_u16` |
| `+0x04` | `head_slot5_ff_officer_id_u16` |
| `+0x06` | `head_slot6_ff_officer_id_u16` |
| `+0x08` | `head_captive_officer_id_u16` |
| `+0x0A` | `frontier_tribe_slot_link_id` |
| `+0x0C` | office-slot/code 2 的 cached representative officer（任命 role code 2 = `軍師`） |
| `+0x0E` | office-slot/code 3 的 cached representative officer（任命 role code 3 = `侍中`） |
| `+0x10` | population_100 |
| `+0x12` | gold |
| `+0x14` | food |
| `+0x16` | `兵士` |
| `+0x18` | owner_force_slot |
| `+0x19` | development |
| `+0x1A` | flood_control |
| `+0x1B` | commerce |
| `+0x1C` | tech |
| `+0x1D` | city_class |
| `+0x1E` | people_loyalty |
| `+0x1F` | `土木` |
| `+0x20` | `山賊` |
| `+0x22` | `弩` |
| `+0x24` | `強弩` |
| `+0x26` | `軍馬` |
| `+0x28` | `連弩` |
| `+0x2A` | `発石車` |
| `+0x2B` | `衝車` |
| `+0x2C` | 米卖比率 |
| `+0x2D` | 米买比率 |
| `+0x2E` | 弩价格 |
| `+0x2F` | 強弩价格 |
| `+0x30` | 軍馬价格 |
| `+0x32..+0x38` | CITY 四项剩余投资金（4×u16） |
| `+0x3A..+0x49` | CITY 四项两名担当官表（4×2×u16） |
| `+0x4C` | 米卖月剩余额度 |
| `+0x4E` | 米买月剩余额度 |
| `+0x50` | 軍馬月剩余额度 |
| `+0x52` | 弩月剩余额度 |
| `+0x54` | 強弩月剩余额度 |
| `+0x56` | merchant availability bits |

关于 `+0x04 / +0x06 / +0x08`：

- `+0x04`：add/remove 时明确把官员设为 `slot_nibble=5`、`force_slot=0xFF`
- `+0x06`：add/remove 时明确把官员设为 `slot_nibble=6`、`force_slot=0xFF`
- `+0x08`：captive overlay chain，不写 `slot_nibble`，运行时专用

关于 `city +0x0A`：

- 它不是普通 officer slot
- 它与 special force slots `21..24` 存在固定连接
- 已确认映射：
  - `21 ↔ 江州`
  - `22 ↔ 西涼`
  - `23 ↔ 襄平`
  - `24 ↔ 呉`

结合剧本样本中的 `南蛮王 / 羌王 / 烏丸王 / 山越王` 及对应族群 profile，这颗字段现在可直接按：

> 边境异民族 / frontier tribe slot 连接值

处理。

因此三条链不是一类东西：

- `+0x02`：正常驻城官员链
- `+0x04/+0x06`：两类 `FF` 官员链，最终工程名按 `head_slot5_ff_officer_id_u16 / head_slot6_ff_officer_id_u16`
- `+0x08`：俘虏/运行时 overlay 链

city-side officer helper alias：

- `0x080A827C / 0x080A82A0`：`city +0x02` getter/pointer-getter，可按 `city resident head officer` 处理
- `0x080A830C / 0x080A8330`：`city +0x08` getter/pointer-getter，可按 `city prisoner/overlay head officer` 处理
- `0x080A8434 / 0x080A8458`：`city +0x0C` getter/setter，可按 `city 軍師 cache` 处理
- `0x080A83E4 / 0x080A8408`：`city +0x0E` getter/setter，可按 `city 侍中 cache` 处理
- `0x080ABD14(city)`：城市当前 representative officer getter；在 ruler 模块里它与 force head officer 相等时即“本国 / valid head-officer city”
- `0x080ABCD4(city)`：按现有 caller 证据，可直接作为 `city owner-force ruler officer getter` 使用

关于 `city +0x1F/+0x20`：

- `+0x1F` 的 getter 入口是 `0x080A910C`，其中 raw load 位于 `0x080A9120`
- `+0x1F` 的 helper family 已 exact：
  - `0x080A910C`：getter
  - `0x080A9130`：setter
  - `0x080A9170`：capped add
  - `0x080A91C8`：subtract / lower
- `+0x20` 的 helper family 已 exact：
  - `0x080A9218`：getter
  - `0x080A9244`：setter
  - `0x080A9284`：capped add
  - `0x080A92E0`：subtract / lower
- 两者写回后都统一调用 `0x080AB0DC(city, 0x20)`
- 目前已知 caller 形态：
  - `0x0805E944 / 0x0805E9A8`：以 weighted-average 形式重算后写回
  - `0x08088D74 / 0x08088D80`：初始化路径同时设置 `+0x20` 与 `+0x1F`
  - `0x08094354 / 0x08094394 / 0x0809437C / 0x080943BC`：把 `+0x20/+0x1F` 与 `city +0x16` 一起送进同一公式后写回
  - `0x080C7FB4 / 0x080C7FE2`：情报/展示路径成对读取 `+0x20/+0x1F`
  - `0x080ACABC`：用 `(+0x20 + +0x1F + 100) >> 2` 生成一颗 derived 值
- 通过城市信息页图形资源页 (`0x080C84D4 -> 0x08272380[*] -> 0x080C83E8`) 的 4bpp 解码，page 2 右列公开标签已 exact：
  - row2 = `山賊` -> `city +0x20`
  - row3 = `土木` -> `city +0x1F`
- 因而这两颗字段现在已经不仅是 raw byte stat，而且连城市信息页的公开词牌也已经落下来了。

关于 `city +0x22..+0x2B`：

- `0x080A9330..0x080A940E`：`+0x22` 的 getter / setter / capped-add / subtract family
- `0x080A9410..0x080A94EE`：`+0x24` 的 getter / setter / capped-add / subtract family
- `0x080A97C0..0x080A989E`：`+0x26` 的 getter / setter / capped-add / subtract family
- `0x080A94F0..0x080A95CE`：`+0x28` 的 getter / setter / capped-add / subtract family
- `0x080A95D0..0x080A96C6`：`+0x2A` 的 getter / setter / capped-add / subtract family
- `0x080A96C8..0x080A97BE`：`+0x2B` 的 getter / setter / capped-add / subtract family
- 因而城市结构在 `+0x22..+0x2B` 这一段不是松散裸字段，而是一整串带模板 cap 的库存/资源型 accessor 区。
- template cap 也已经可直接读到：
  - `+0x22/+0x24/+0x26/+0x28`：`u16`，cap = `9999`
  - `+0x2A/+0x2B`：`u8`，cap = `100`
- 结合城市信息页 page 3 图形标签与军事 bundle 已切开的制造/库存链，现在可以一一绑定：
  - `city +0x22`：`弩`
  - `city +0x24`：`強弩`（图形页简写为 `強`）
  - `city +0x26`：`軍馬`（图形页简写为 `馬`）
  - `city +0x28`：`連弩`（图形页简写为 `連`）
  - `city +0x2A`：`発石車`（图形页简写为 `石`）
  - `city +0x2B`：`衝車`（图形页简写为 `衝`）

文本侧已经能 exact 的公开标签：

- `city +0x19`：`開発力`
- `city +0x1A`：`治水度`
- `city +0x1B`：`商業値`
- `city +0x1C`：`技術力`
- `city +0x1E`：公开文案里出现为 `民忠誠度`

对应的 officer-side / category 公开词也已由文本直接锚定：

- `1`：`開発技術`
- `2`：`治水技術`
- `3`：`商業知識`
- `4`：`武具技術`

- 当前在 ROM plain-text 里没有找到可直接唯一对应这些字段的公开词。
- 但通过城市信息页背景资源页的 4bpp 解码，`city +0x1F/+0x20` 与 `city +0x22..+0x2B` 的可见标签现已从图形页侧 exact。

### 5.4 force runtime 表

- getter：`0x08060978`
- 基址：`0x020194FC`
- 步长：`0x38`
- normal force slots：`0..20`
- frontier / special slots：`21..24`

已确认字段/别名：

| 偏移 | 含义 |
|---|---|
| `+0x00` | `head_officer_id_u16` |
| `+0x02` | `head_city_id_u8` |
| `+0x08` | city `+0x16` 汇总的一部分 |
| `+0x0C` | derived composite summary |
| `+0x0E + target` | directed relation byte |
| `+0x23` | target force slot |
| `+0x24` | target city id |
| `+0x2A..+0x34` | wandering / 旗揚げ过渡包 |
| `+0x36` | 被 joint-op / diplomacy descriptor 消费的 field |

`+0x0C` 的重要结论：

- 不是 scenario raw 值
- 开局 raw block 这一格为 0
- 真值由 `0x08061B4C` rebuild
- 至少综合 officer-count-like、city-count-like、city `+0x16` 汇总

### 5.5 全局表与工作区

#### 当前 / 每城 city-work 系统

- `0x0200F3EC`：current city-work workspace buffer
- `0x0201A9A4`：per-city saved city-work table，`43 * 0x64`
- `0x0200FC5C`：bulk rebuild scratch backup
- `0x0200F72C`：per-city derived summary cache，`43 * 8`

#### 当前城 / wandering / comparison globals

- `0x0201C201`：`current_city_id`
- `0x0201C1FD`：release / wandering pipeline 的 `subject_force_slot`
- `0x0201C1FC`：generic comparison / excluded force scratch

#### 外交 / 计略 / 情报共享表

- `0x02013536`：`normal_force_alliance_term_matrix`
- `0x02013500 + 0x1F7 + force*0x2B + city`：`force×city report / infiltration byte table`
- `0x0200EA94`：外交与军事搬运类 scratch packet 家族之一；外交、移动、运输分别给出上下文别名

#### 战争 local table 边界

---

## 共享 helper、属性与标志

### 6.1 有效能力 getter

已可直接用高层语义名：

- `0x08006AF4`：effective martial
- `0x08006BAC`：effective intelligence
- `0x08006C64`：effective charm
- `0x08006D3C`：effective politics

它们都以 profile 五维为 base，并叠加 `0x0805FF2C` 道具修正；但不能统一成
一个无条件的“base + item”：统率 `0x080069D8` 与武力 `0x08006AF4` 先以
`runtime-B +0x08 & 7` 为伤病档，每档从 profile base 减 `4`、最低为 `1`。
统率和魅力在 item additive 恰为 `100` 时硬返回 `100`；武力、智力、政治没有
这个硬返回。

### 6.2 personality / family 相关

- `0x0800827C`：取 `family_id`
- `0x080082F4`：giri-like / 义理映射值
- `0x0800837C`：ambition / 野望映射值
- `0x08009120`：same-family / same-clan predicate

### 6.3 `profile + 0x1C` hidden-trait family

bit layout：

- bits `3..5`：slot0
- bits `6..8`：slot1
- bits `9..11`：slot2
- bits `12..15`：builder / projector mode-class nibble

getter / setter：

| 槽 | getter | setter | mask |
|---|---|---|---|
| slot0 | `0x0800842C` | `0x08008464` | `0x0038` |
| slot1 | `0x080084B0` | `0x080084EC` | `0x01C0` |
| slot2 | `0x08008538` | `0x08008574` | `0x0E00` |

最终工程边界：

- getter 面向全部 profile
- setter 只写 editable custom profile bank
- 这三槽的最终工程名就是 `profile hidden-trait code slot0/1/2`
- 当前没有 ROM 级证据表明它们存在另一套独立的公开 UI 名牌

配套系统：

- existing officer -> custom work buffer projector：`0x080807AC`
- randomized builders：`0x08081280`、`0x080826F8`
- primary work buffers：`0x0201BDBC`、`0x0201BDD0`
- mirror work buffers：`0x0201BDF4`、`0x0201BE08`

### 6.4 搜索 / 密偵 assignment

- `0x08006EBC`：取 officer runtime-B `+0x05` 的 assigned area
- `0x08006EFC`：写 area id 并置 `0x8000` assignment flag
- `0x0801B220`：查当前势力下是否已有 officer 占用某 `(force, area, mode)`
- `0x0801B5DC`：构建并确认一个可用 area

`0x08006EFC`、`0x0800727C` 和 `0x08007470` 的写入所有权同时覆盖 officer object 的
runtime-B record 与 live central table `0x020159C8 + (officer-1)*0x1C`。前者写 assigned
area/assignment 状态，后二者分别写 task kind 位域与 task month/status byte；任何 caller
若只更新 object mirror，后续从 `0x020159C8` 重新读取时都会恢复旧任务。当前公共 setter
逐 byte 同步两份镜像，并由 focused audit 比较 exact table offset，不使用事后 normalize。

- 搜索与军事里的密偵共享同一套 area-based assignment family
- `type 6` = 军事 `密偵` timed assignment
  - 前端 stamp：`0x0809543E -> 0x0801C87C(officer, 6, months) -> 0x08006EFC(officer, area_id)`
  - 月结算：`0x0801D1FC`
  - 完成/中断时清 `0x0200` flag，并用 `0x0801C954(officer, 6)` 走完成消息
- `type 7` = 搜索 area-mission timed assignment
  - 前端 stamp：`0x0801055C`
  - area 选择：从 8 个方面里收集当前 force 下 `mode=0` 未占用的 area，随机取 1 个
  - 月数：`rand(5) + 3`，即 `3..7`
  - 月结算：`0x0801D874`
  - 每月结果：`0x0801D70C(city, officer)`，并通过 `0x0801C8F0(officer, result)` 写回
  - 完成时清 `0x0200` flag，并通过 `0x0FA4` completion-result family 收尾

### 6.5 计略共享 helper

- `0x080A29C8`：`max(0, a + c - b) + 5`
- `0x080090AC`：150 环 pair distance helper，值域 `0..75`
- `0x08008F24`：`埋伏の毒 / 内应 / 暗桩` flag test
- `0x080A32FC`：city covert-support helper

`0x080A32FC` 已确认：

- 若目标城已有我方 ambush mole，直接 `+10`
- 若本 force 有 `force×city report / infiltration byte`，则取其 `*4`
- 否则 fallback `+20`

### 6.6 商人首月 seed 锁存位

- 位置：`0x02013500 bit 0x40`
- 最终命名：`new-game first-month market normal-branch latch`

- 开局置位
- 首次月 seed 时影响市场/商人是否走 poor/scarce 分支
- 随后清掉
- 不是长期“丰作/灾年” flag

---

## 生命周期与非战争 runtime foundation

### 7.1 force 有效 head-officer city

- helper：`0x08062344`
- 语义：`force_get_valid_head_officer_city()`

返回条件：

- force 必须有 head officer
- `force +0x2A == 0xFF`
- `0x080609B0(force)` 返回的 head officer 经 `0x08006DC8(officer)` 得到 city lane
- 该 city 的 owner force 必须等于当前 force

### 7.2 owner/city metric 联动

- `0x080A8724 / 0x080A8748`：读写 `city +0x16`
- `0x080A8960 / 0x080A8990`：读写 `city +0x18`（owner force）

其中 `city +0x16` 现已能 exact 到：

- 它的公开标签就是城市信息页 page 2 的 `兵士`
- 类型为 `u16`
- setter 会先减旧值，再加新值
- 并且它会并入 force summary composite

### 7.3 放浪 / 旗揚げ过渡包

force `+0x2A..+0x34` 最终应作为：

> 放浪态下待落脚 / 待旗揚げ的 runtime 容器

- `+0x2A`：`wandering_pending_city_id_u8`
- `+0x2C`：`wandering_pending_city_gold_u16`
- `+0x2E`：`wandering_pending_city_food_u16`
- `+0x30`：`wandering_pending_city_metric_u16`
- `+0x32`：copy of `city+0x20`
- `+0x34`：copy of `city+0x1F`

状态链已确认：

- 主动放浪：`0x08074C78 -> 0x08074A48`
- 放浪后旗揚げ：`0x08052154 -> 0x08051F80`
- 逃放后零 payload 放浪 seed：`0x0808C8B0 -> 0x0808C804`

### 7.4 放浪调度器关键规则

- `0x0808ACD4`：挑城规则为
  - 优先原地
  - 其次相邻同势力中粮最多的城
  - 再其次无主邻城
  - 否则失败
- `0x08051F80`：消费 force `+0x2A..+0x34` 旗揚げ payload
  - 目标城允许为无主或同势力城市；他势力城市不落地
  - 先经 `0x080AC004(city, force)` 走 owner-transfer 数据路径
  - 顺 force 首将的 live runtime-A `+0x00` 链逐名调用 `0x08009924(city, officer)`，
    把所属武将安置到落脚城；链缺失或成环时拒绝执行，不补造武将
  - `+0x2C/+0x2E/+0x30` 分别经 `0x080A85C4/0x080A86A4/0x080A87C4` 加入目标城金/粮/兵
  - `+0x32/+0x34` 分别经 `0x080A9244/0x080A9130` 写入山贼/土木
  - 每个字段写回后立即清对应 force payload，最后把 `+0x2A` 写为 `0xFF`；成功时记录
    `force_flag_raised` 玩家可见事件，他势力 owner 拒绝支不写成功日志
- `0x0808AE54`：两层池随机 fallback selector
  - 从 base city 和 `0x080AAACC` 邻城槽构造扫描池
  - 第一池为 owner 不等于 subject force 的 city，非空时用 `0x08071500(count)` 随机取
  - 第一池为空时，从全部扫描 city 池随机取
  - 两池均为空时执行 `0x08071500(0x2B)` 随机 city id

### 7.5 季度叛乱两条事件本体

季度入口为：

```text
0x08062F3C
  -> 0x08062F52            current_month % 3 == 1
  -> 0x08069A9C
       -> 0x0806632C       前置势力生命周期处理
       -> 0x08066C54       即时独立；返回非零时跳过下一条
       -> 0x080675AC       叛乱战斗
       -> 0x080678E8 / 0x08067D28 / 0x08067D98 / 0x08068370
       -> 0x080687FC / 0x08068B30 / 0x08068F6C / 0x08069000
       -> 0x080691B0 / 0x080692FC / 0x08069344 / 0x080695C8
       -> 0x08069644 / 0x080699F8
```

`0x08069AA4..0x08069AB4` 的两条叛乱 dispatcher 与完整 `0x08069A9C` 已成为可执行
Python 路径，并在 live `TurnManager` 中由 `0x08062F52` 月门整体调用。旧 SFC 月度事件
pass 已移除；玩家继承人与太守选择由 caller 显式提供，缺失或非法选择直接失败。

即时独立链为 `0x08066944 -> 0x08066BBC -> 0x08066680`：

- `0x08062234(mask=1)` 必须先提供空闲势力槽；没有空槽时返回 `0`，不 shuffle、
  不创建势力。
- 扫 43 城，只接受有 owner、非 blocked、非空且城首将不是势力首将的城市；城首将带
  strategy flag 时拒绝。runtime-A `0x0400` 是强制候选，并清除此前普通候选；普通候选
  还要求 `0x0800837C > 10`、忠诚 `<= 69`、`0x080082F4 <= 9`，随后依次消费
  `rand(2)` 与 `0x08071468((rand2 + 1) * profile_837c + 20)`。
- 有候选后，`0x08066BBC` 固定执行 100 次交换，每次各消费一次 `rand(43)`，合计
  200 次；按 shuffle 后第一个非 `0xFFFF` 城执行 apply，不能换成排序或一次随机抽取。
- `0x08066680` 先以 `0x0800A468(new_force, rebel)` 建势力，再以
  `0x080AC004(city, new_force)` 转城；随后按每名驻将的 `0x0400`、忠诚、同 owner
  邻城和 `rand(2)` 原支选择归顺、迁往同势力邻城或逃往静态邻城，并以
  `0x080665C0` 初始化关系。缺少需要的邻城时显式拒绝，不选择默认城市。
- 成功记录 `periodic_rebellion_immediate_independence`，包含旧/新势力、武将、城市和
  `referenced_text` 身份。

叛乱战斗链为 `0x08067474 -> 0x080675AC -> 0x08066D8C`：

- 候选只来自每城 owned-officer 链的第二名及以后；必须有 runtime-A `0x0400`、没有
  strategy flag，并且仍要求空闲势力槽。零候选时不消费选择 RNG、不写开始日志。
- 非空时先消费 `rand(candidate_count)` 选叛将，记录
  `periodic_rebellion_battle_started`，再把空闲势力表首项传给 `0x08066D8C`。
- `0x08066D8C` 按叛军/守军武将的有效统率和魅力分兵：
  `rebel_share = city_soldiers * rebel_charm_sum // total_charm_sum`，守军为余数；
  `rebel_share >= defender_share` 且叛军统率和不小于守军统率和时胜利。
- 胜利支保留叛军兵份额、把民忠乘 `75%`、建势力、处理原城首将、经
  `0x080AC004` 转城、安置叛将并清 `0x0400`，再逐将按原分支归顺/迁移/逃亡，最后
  初始化关系并记录 `rebel_victory`。
- 失败支保留守军兵份额，把土木和民忠各乘 `85%`，所有 `0x0400` 叛将依静态邻城表
  逐名消费 `rand(count)` 逃亡；不转属城市。特殊叛将记录
  `rebel_failure_escape`，普通失败按 ROM 不追加结果消息。

### 7.6 完整季度事件根

生产调用序列严格为：

```text
0x0806632C
0x08066C54 -> 返回非零时跳过 0x080675AC，否则调用 0x080675AC
0x080678E8  0x08067D28  0x08067D98  0x08068370
0x080687FC  0x08068B30  0x08068F6C  0x08069000
0x080691B0  0x080692FC  0x08069344  0x080695C8
0x08069644  0x080699F8
```

- `0x0806632C -> 0x080662C8` 依次扫描每城 slot-5、slot-6、俘虏、在职链，再扫描
  放浪势力链和特殊势力尾链；每项在死亡判定前保存 live next。`0x08065C78` 从
  runtime-A `+0x10 bits 4..6` 取寿命系数，阈值为 `35+5*coefficient`，概率为
  `5*(age-threshold)+5`。概率大于 100 直接成功且不耗 RNG；等于 100 仍调用
  `0x08071468(100)`。`0x08066010` 的四类死亡入口分别在 `0x08066130/0x08066176/
  0x08066244/0x080662BA` 调用统一清理 `0x0800A2F0`；已安置武将先在
  `0x0800A408 -> 0x08009640` 从城市 owned 链摘除。若死者是势力首将，随后在
  `0x0800A42E -> 0x08065A9C` 执行继承；最后统一由 `0x0800A456 -> 0x08007210`
  写 type `7`。因此君主死亡不能绕过城市链清理直接进入继承。`0x08065A9C` 负责道具
  转交、继承、无继承人中立化/退场；COM 取稳定降序评分首项，玩家选择必须由上层提供。
- `0x080678E8` 对有主、非 blocked 且民忠不高于 59 的城按
  `(100-loyalty)//2` 判定，43 城工作表做固定 100 次双随机交换，最多处理 5 城。
  apply 为民忠减半、兵减十分之一、人口大于 499 时 `population*95//100+1`，开发和
  商业分别乘 `(80+rand(10))%`。
- `0x08067D28` 只扫描城首将之后的在职链；年龄大于 44、无伤、状态与势力 gate 合格
  者按 1% 入候选，固定洗牌后最多 10 人，各写 `rand(7)+1` 伤病。
- 疫病季度概率表 `0x081F6A22=(10,15,15,25)`。有旧疫病城时逐邻城判 50% 传播后清
  源 flag；无旧疫病时命中季度概率后重复扫描，直到产生 1..3 个初发城。
  `0x08067D98` 只在第一季度清 `0x0001`。
- 蝗灾资源系数表 `0x081F6A2A=(85,80,75)`，入口概率表
  `0x081F6B0C=(15,20,30,0)`。旧灾城从原邻接表随机传播并清源 flag；末季度跳过。
  开发乘 `(factor+rand(5))%`，民忠乘 `(90+rand(5))%`，非 blocked 城粮乘 factor。
- 台风只在第二季度且 75% gate 未命中时发生，从 `rand(43)` 起沿原邻接表最多 10 步；
  已受灾邻城被拒绝时仍用原邻接数重复取模，第 6 步起每步判 50% 停止。势力通知文本
  `467/468` 按 `0x0806AC00` 计算的原 ROM 势力名称字节长度 `<=7` 分流。
- 洪水只在第二季度；已有台风 flag 时入口阈值 20，否则 40。`rand(8)` 选择
  `0x081F6B4C` 八区域之一；`0x081F6B8C` 提供区域名称。apply 按治水值降低开发、
  商业、技术、人口、兵，再写 `flood_control*(85+rand(5))//100`。
- 七月丰收先清 `0x020101B0`，65% gate 未命中才置 latch；无灾害 flag `0x000E` 的
  城市固定洗牌，每轮逐城判 20%，该轮命中超过 4 城才停止，写 `0x0040`、卖价
  `15+rand(3)`、买价 `7+rand(3)`。歉收只在 latch 为零且 80% gate 未命中时执行，
  重复扫描到至少一城命中，写 `0x0080`、卖价 `11-rand(3)`、买价 `3-rand(3)`。
- `0x080692FC` 在第三季度清 `0x000C`；`0x08069344` 在第四季度清 `0x00C2`。
  `0x080695C8` 对非君主城首将魅力大于 84、民忠大于 80 的候选城固定洗牌并逐城判
  12%；首个命中城增加兵 `rand(6)+5`、粮/金各为兵两倍、土木 `rand(5)+5`、山贼
  `rand(4)+3`。
- `0x08069644` 只在第三季度处理粮收/消耗；丰收/歉收 flag 分别将收入变为 `3/2`、
  `1/2`。粮不足时清粮、按缺口 `//10` 减兵，并沿 live 在职链处理忠诚和 20% 出奔。
  `0x080699F8` 刷新 `0x0200E278` 四条特殊势力记录，只对 `record+0x06 != 0` 的记录
  逐普通势力消费 `rand(4)`，关系增加 `rand(4)+0x08070CE4` 并封顶 100。

`gba_quarterly_event_regression.py` 固定六剧本月份 `1/4/7/10` 共 24 个根调用，以及
丰收重复扫描、台风原邻接取模、缺粮 live 链、叛乱可见消息/写入时点、100% 死亡 RNG
边界、君主死亡 owned 链摘除和 live 月门；8 组检查失败数为 0。季度根闭合不代表一月根
以外的年度/月度事件、完整
势力生命周期或全部玩家可见日志已完成。

### 7.7 一月年度根 `0x0806AA30`

live 月度入口为：

```text
0x08062EA0
  -> 0x08062F52 -> 0x08069A9C   month % 3 == 1
  -> 0x08062F5E -> 0x0806AA30   month == 1
  -> 0x08062F62 -> 0x0807EFDC   每月固定尾；四组特殊事件已闭合
```

一月同时满足季度门，因此生产顺序是先执行季度根，再执行年度根。`0x0806AA30` 的六个
直接 BL 不允许重排：

```text
0x0806AA34 -> 0x08069AF4   薪俸/年初金收支
0x0806AA38 -> 0x08069E2C   人口增长
0x0806AA3C -> 0x08069E94   仕官计数
0x0806AA40 -> 0x0806A790   隐藏武将激活与剧本登场表
0x0806AA44 -> 0x0806A920   武将忠诚增长
0x0806AA48 -> 0x0806A9D4   民忠增长与报告 flag 清理
```

各段语义如下：

- `0x08069AF4` 扫描有效城市。blocked 城只把 `0x080AB3D4(city)` 加入金；普通城以
  `available = gold + metric_A` 和 `required = metric_C_080AB640` 比较。足够时写
  `min(available-required, 0x080AAD4C(0x10))`；不足时金清零、兵减少
  `(required-available)//10`。玩家城显示文本 `1395/1306`。随后按 live owned 链扫描，
  首将不扣忠诚；其余武将先取 `distance=0x080090AC(ruler, officer)`，令
  `q=deficit//100`、`threshold=10-(distance>>3)`、
  `raw=(q-10+(distance>>3)) if q>threshold else 1`，再减
  `max(raw-10,0)` 忠诚。只有扫描已经越过首将、扣后忠诚不高于 30 时才调用
  `0x08071468(20)`；命中后经 `0x08009E44` 出奔，玩家武将显示 `1315/1309`。
- `0x08069E2C` 对全部 43 城依次消费 `rand(3)`，增长率为 `2..4`，写
  `min(population + population*rate//100, 30000)`。上限来自
  `*(0x080A851C)=0x080FA2BC` 的 `+0x10` 半字 `30000`。
- `0x08069E94` 扫 officer id `1..400`；只处理 category `1..4`、runtime-A
  `+0x10 & 0x0200 == 0` 且 runtime-B `+0x00 <= 99` 的武将，把 `+0x00` 加一。
  runtime-B `+0x08 & 0x0008` 时同时把 `+0x02` 加一；本段不消费 RNG。
- `0x0806A790` 先把 `0x020101B4` 清零；global `0x02013500+0x00 & 0x00080000`
  时扫描隐藏武将激活链。剧本登场记录指针表为 `0x081F6D10`，年份指针表为
  `0x081F6D28`，六剧本项数为 `(296,235,200,160,114,60)`，每条 runtime-A 记录
  `0x14` bytes。当前索引存于 `0x02013A80`；只有 `year_byte+100 <= current_year`
  才处理。它寻找首个 type `7` 槽，复制 runtime-A 记录，并把 runtime-B 初始化为
  `0x080D2F84` 的 28-byte 模板
  `01ffffff00ff00000000ffffffffffffffff00000000000000000000`。安置失败时把槽恢复
  type `7` 且不推进索引；成功才把索引加一。没有空槽、未来年份和表结束各自原样停止，
  不选择替代槽或默认城市。
- `0x0806A920` 使用与仕官计数相同的 eligibility；只在更新后的 runtime-B `+0x00`
  可被 3 整除时消费 `rand(2)`，忠诚增加 `1..2`。
- `0x0806A9D4` 对有效城市依次消费 `rand(2)`，民忠增加 `1..2`、封顶 100，再由
  `0x080AB080(city,0x0011)` 清报告 flag。

剧本初始化 `0x08086D6C` 先把全部 400 个 runtime-A 槽填成 `0x081F7F10` 的
20-byte type-7 模板 `ffff00000000000000ffff00000000000700ffff`，再覆盖剧本有效记录；
`0x08008B34` 为所有槽写上述 runtime-B 模板。因此 Python 必须物化完整 400 槽，空槽
保留 category `7`，不能只创建剧本已有武将。

ROM 审计固定年度六段、root、剧本初始化、runtime-B 初始化及死亡/继承四段函数体；其中
`0x0806AA30..0x0806AA54` SHA-256 为
`4144f097f306348b9c458e94f631dd808fa6ba7b79aedeb46d09e0fae7853e2b`，
`0x0800A2F0..0x0800A468` 为
`1a603e7066d02ebd5437bd44c5106d32d4b25dbcef9200821cb734edf200e763`，
`0x08065A9C..0x08065C78` 为
`2b66c384417f4de829eb1a46f64d6eef6f8e1ab30330f029375c8c78efcfc768`，
`0x08066010..0x080662C8` 为
`eac3f6c03ec73dc7df8bd8c2b347c587926238dba3e4c8b380adce48abeb73bb`。
checked-in CSV 的六张登场记录/年份表逐字节与 ROM 相同；正常 runtime 不读取 ROM。
`gba_annual_event_regression.py` 覆盖六剧本各 30 年共 180 个一月根、薪俸不足/出奔、
人口、仕官计数、登场成功/失败和忠诚/民忠；`gba_turn_regression.py` 的六剧本 72 个月
路径以及 216 个月 target-slot 长期矩阵均通过。完整势力生命周期仍按总账开放。

### 7.8 每月固定尾 `0x0807EFDC`

live 月度根无条件从 `0x08062F62` 调用固定尾。`0x0807EFDC` 不执行通用税收、粮收或灾害
结算；它的五个直接 BL 顺序固定为：

```text
0x0807EFE0 -> 0x0807DC68   207/12—208/3 定时事件组
0x0807EFE4 -> 0x0807DCF8   192/1—192/5 定时事件组
0x0807EFE8 -> 0x0807DE8C   玩家势力洛阳特殊事件扫描
0x0807EFEC -> 0x0807EF60   190/2 反董卓联合事件
0x0807EFF2 -> 0x0806E2F0   r0=0，非战争界面刷新
```

`0x0807EFDC..0x0807EFFC` 的 SHA-256 为
`7415e2e8fd4da620270a1b512711424ddaa232dd08905b70076c2b9bbe9df733`。
ROM 审计同时锁定该 root 的五个 BL、31 段函数体、六张 profile-key 表以及
`0x08006CF4..0x08006D10` 的逐半字 no-op body。下面四组事件的条件、选择、RNG、写回和
失败分支均已接入 `TurnManager.everyturn2()`；人工分支缺少显式选择 provider 时直接报错，
不自动接受或拒绝。

#### 徐庶与三顾茅庐：`0x0807DC68`

`0x0807DC68` 从 `0x0201345C` 读取年月，只在 `207/12`、`208/1`、`208/2`、`208/3`
分别调用 `0x0807B7BC`、`0x0807C5A0`、`0x0807C6AC`、`0x0807C7AC`。
`0x0807B46C(profile_key, city)` 的共同过滤为：profile 可解析、所在城相同、
`0x08008F24 == 0`、`0x08007C38 == 0`、runtime-A `+0x10 & 0x0800 == 0`，且身份
低半字节在 `1..4`。

- `207/12` 的 `0x0807B618` 要求曹操 profile `59` 在 city `18`、刘备 profile `35`
  在 city `22`，两者都是有效非游荡势力首将；city `18/22` 有效，刘备势力只有一城。
  玩家控制曹操时还要求 key `105` 在 city `18`，玩家控制刘备时要求 key `158` 在
  city `22`；key `1/0/38` 均须在 city `22`，其中 key `38` 的身份必须为 `2`。
- 玩家选择顺序固定为 `0x0807B0E4` 的曹操侧确认，再按需要进入
  `0x0807B74C -> 0x0807ADD0` 的刘备侧确认。接受后 `0x0807B774` 把 key `38` 移到
  city `18`，写身份 `4`、目标城 owner、slot-5 链、runtime-B byte `0 = 1`，忠诚
  `max(0, old-50)`，并置 `0x02013A82` bit `0x0001`；拒绝支清该 bit，不补默认选择。
- `208/1..3` 的 `0x0807C3F8` 要求 city `22` 未 blocked、进度 bit 已置、刘备仍为
  city `22` 的有效非游荡首将、关羽/张飞通过 `0x0807B46C`，诸葛亮 key `44` 身份为
  `6`。COM 势力直接走 `0x0807C380`；玩家势力按月分别通过
  `0x0807B984/0x0807BB48`、`0x0807BD48`、`0x0807BFA4` 显式选择。成功时把诸葛亮从
  scenario selector 为 `1` 时的 city `16`、否则 city `23` 的 slot-6 链移入 city
  `22` 的 slot-5 链，再经 `0x0800A2AC` 登用、写身份 `2` 和 city `+0x0C` 军师槽。
  `208/3` 的 root 无论事件是否成功都清 bit `0x0001`。

#### 貂蝉连环计：`0x0807DCF8`

`0x0807D4D8` 要求董卓 profile `67` 属于玩家控制、有效且非游荡的势力，位于 city `12`，
runtime-A `+0x10 & 0x0800 == 0`；表 `0x081F7B2E` 的十个 profile key 必须全部通过
`0x0807B46C(..., 12)`。city `12` 民忠 `<=10` 只属于 `192/1` 的
`0x0807D574` 入口，不属于共同 predicate；一月命中后置 global bit `0x0002`。
`192/3` 不重新检查民忠，只通过 `0x0807CD44` 取得显式玩家选择，该选择只改变演出分支，
不写 gameplay 状态。

`192/4` 的 `0x0807D34C` 先经 `0x0800A2F0` 处理 profile key `118` 与 `0xF905`
死亡，临时置 bit `0x0004` 后处理董卓死亡，再清临时 bit；随后按表 `0x081F7B24`
的 `0x0044/0x00EB/0xF8CD/0xE107/0x0029` 顺序调用 `0x08009E44(officer, 15)`，
最后清进度 bit。这里同步 destination slot-5 的原尾武将 raw/object 镜像，不能只写新插入者。
若到 `192/5` 进度 bit 仍在，root 对 profile key `2/170` 调用
`0x08007A0C(officer, 0x0400)`，然后清 bit；不存在五月补做四月 apply 的 fallback。

#### 洛阳皇帝事件：`0x0807DE8C`

force id `0..20` 只扫描有效、非游荡且由玩家控制的势力。`0x0807DDE4` 要求同 owner
城市数大于 `21`、首将位于 city `10`、city `10 +0x0E` 的皇帝武将不是 `0xFFFF`、
首将 runtime flag `0x00800000` 已置位，且日期不晚于 `234/4`。命中后
`0x0807D71C` 必须取得显式称帝选择。

- 接受支 `0x0807D9C4` 写 force flag `0x0040`、首将 flag `0x10000000`，对本势力身份
  `1..4` 的武将忠诚加 `20`、cap `100`。随后按 force id 升序处理其他有效势力：对方
  flag `0x0040` 已置时关系写 `100` 且无条件清已有同盟；未置时关系加 `20`，只有已有
  同盟才调用 `0x08071468(50)`，命中后清同盟。
- 拒绝支 `0x0807DBB4` 计算 `min(100, 0x08006C64(head)+15)` 并把它传给
  `0x08006CF4`，但该函数只保存参数后返回，所以魅力不写回；唯一 gameplay 写回是
  `0x0805FA44(head, 23)` 移除玉玺。不得把计算值误实现为魅力提升。

`0x0807DDE4` 与 `0x0807DE8C` 函数体 SHA-256 分别为
`e332641975d2edf4d061b85fe260c5de59c13b746f3926486b2c044410398eca`、
`d3d4a58b8771ccee3c2d08d9cdd2ef8b88ab3322315c152b3f5a9d76a164a458`；
`0x08006CF4..0x08006D10` 为
`430c052e88e8585971e05c731d46e843079ddb82719112a42db3aceefdf502ab`。

#### 反董卓联合：`0x0807EF60`

`0x0807EF60` 只在 `190/2` 调用 `0x0807EC20`。表 `0x081F7B72` 的董卓、曹操、袁绍
三名 root 必须存在、身份为 `0` 且势力有效非游荡；董卓须在 city `10`、势力城市数
大于 `2`，并满足表 `0x081F7B6C` 的李儒/吕布/华雄 cast；曹操须在 city `9`、势力
城市数大于 `1`、由玩家控制，且同 owner 城含 city `18`。表 `0x081F7B42` 的十名候选
逐项检查存在、身份 `0`、势力有效非游荡，连同固定参加的曹操至少须有三名 eligible。

ROM 对每名 eligible 候选按表序调用 `0x08071468(75)`；若本轮连曹操在内的参加者不超过
两名，重新执行整轮，没有重试上限。随后反复调用 `0x08071500(10)+1`，直到抽中的索引
eligible；盟主不要求已经通过本轮 `75%` 参加判定。袁绍参加时，参加势力对董卓关系写
`100`、相互同盟期限写 `36 | 0x80`；袁绍未参加时期限为 `12 | 0x80`，对董卓关系只在
原值 `<=59` 时写 `60`。已有同盟不覆盖，失败或无资格分支不补候选、不截断重试。

predicate `0x0807EC20`、日期根 `0x0807EF60` 与 apply `0x0807E8C8` 的 SHA-256 分别为
`10c3608404bb89f98bd30ede4c5579dea4ef695167a93e44ed60d4ec6afffa54`、
`d1537e31cab904e5b52527ad700fbb4b7f44a3c3499948d7e48d0b92aeca8e51`、
`1940e61cdcdfcf720b00a58af136a0e6fad9bf01ff7c645c3d5ac93d644ac7be`。

`gba_monthly_special_event_regression.py` 为 `7/7`：覆盖无事件零 RNG、徐庶四组选择、
三顾茅庐 COM/玩家五阶段、貂蝉一至五月、洛阳接受/拒绝和两种关系 RNG、反董卓有/无
袁绍、整轮重试/盟主重抽，以及缺选择硬失败。`gba_annual_event_regression.py` 的 live 顺序
为季度根→一月年度根→固定尾；六剧本 72 个月与 216 个月长期结果为 RNG
`166955/436510`，target-slot 五类 invariant 为零。`0x0807EFDC` 声明范围至此闭合；
税收、粮收、灾害、timed-task、商人/市场和其余生命周期仍按总账开放。

- 非内政/非战争的 runtime foundation 已经完成

---

---
- Part III: 命令系统

## 内政四项：开发 / 治水 / 商业 / 技术

### 8.1 域索引与城市字段

domain index：

- `0`：开发
- `1`：治水
- `2`：商业
- `3`：技术

城市 stat 字段：

- 开发：`city +0x19`，cap `200`
- 治水：`city +0x1A`，cap `100`
- 商业：`city +0x1B`，cap `200`
- 技术：`city +0x1C`，cap `200`

四组 getter/setter/add/sub family 已完整。

### 8.2 城市侧持久容器

#### 剩余投资金

位置：

```text
city + 0x32 + domain_idx * 2
```

- `u16`
- cap `50000`
- 高层语义已确认是 **per-domain remaining investment gold**

#### 两名担当官表

位置：

```text
city + 0x3A + domain_idx * 4 + officer_slot * 2
```

- 每项 2 格
- 空值 `0xFFFF`
- setter 会同步 officer runtime selector 状态

### 8.3 命令入口与 staging

顶层入口：`0x080A1854`

- delegated-city guard
- 进入 CITY 四项 editor

staging RAM：

- `0x020133A8`：current city id
- `0x020133AA`：staged city gold
- `0x020133B0`：staged 担当官表
- `0x020133C0`：staged investment gold 表

`0x0807822C`：

> load current city into CITY editor staging

### 8.4 editor 状态机

主循环：`0x0807812C`

16 个逻辑状态：

- `0..3`：四项投资金格
- `4..11`：8 个担当官格
- `12..15`：同一“离开/提交”按钮的 4 个行保持 alias

`0x08077E18` 已确认方向键状态机：

- 投资格、担当格、离开 alias 三组各自循环
- `12..15` 不是 4 个按钮，只是 1 个视觉按钮的 4 个逻辑别名

### 8.5 投资金编辑

helper：`0x08077C38`

精确语义：

1. 取 `staged_city_gold + old_pool`
2. 以此为本次可编辑总额，最大 `9999`
3. 数字输入
4. 确认后：
   - `staged_gold += old_pool`
   - `staged_gold -= new_pool`
   - `staged_pool[domain] = new_pool`

### 8.6 担当官选择

核心链：

- `0x08077D5C`：toggle / pick 单个 officer cell
- `0x080776F8`：选择担当官
- `0x08077698`：8 格全局去重
- `0x0800A7D0(kind=0x10)`：候选构造 core

候选规则：

- 来源：当前城 `head_owned_officer_id` 链
- 排除 raw `slot_nibble 7/8`
- 排除任何已占用在 8 个 CITY 格中的武将

- 去重范围是四项 CITY 共 8 格全局，不是单行局部

### 8.7 dirty-check / commit

#### 比较 helper

`0x080777DC`

比较对象：

- pair0 / pair1（无序比较）
- pool

- `(A,B)` 与 `(B,A)` 视作同一组
- 担当官顺序本身不构成 dirty source

#### close / commit helper

`0x08077ACC`

mode 0：

- dirty-check
- 无改动则直接退出
- 有改动则走 cancel-confirm path

mode 1：

- commit 四项 pair / pool / gold 回 runtime city

#### pair canonicalization

`0x080778D0`

行为：

- 若 slot1 有人且 slot0 为空，则左移
- 若 `0x08007B9C(slot1)` 为真，也可能把 slot1 提升到 slot0

### 8.8 每月执行

#### 月耗费 helper

`0x0801D934`

公式骨架：

```text
compat_term = (75 - pair_metric) // 3
cost = count * 90 + 70 - attr3_sum - compat_term + (current_stat >> 2)
```

其中：

- `count`：累计某 officer-side hidden 值
- `pair_metric`：两人相性环距离；单人视作 `75`
- `attr3_sum`：通过 `0x0800AD5C(..., attr_index=3)` 聚合

#### 月增长 helper

`0x0801DA50`

当前已可 exact 到可直接复刻的程度：

```text
current_stat = getter_table[domain_idx](city_id)
officer_count = len(officer_list)
sum_b06 = Σ get_offB06(officer)
penalty_flag[i] =
    test_bit4000(officer_i)
    || any(match_selector(officer_i, code) for code in 4..7)

attr3_sum = sum_attr(officer_count, 3, officer_list)
pool = get_city_domain_pool(city_id, domain_idx)

if pool != 0:
    bonus = sum_b06 // [5, 4, 5, 4][domain_idx]
    base = attr3_sum + bonus
    if domain_idx == 1:
        gain = base // (current_stat + 1)
    else:
        gain = base // ((current_stat >> 1) + 1)
else:
    gain = 0

if officer_count > 1:
    for each flagged officer:
        gain = max(0, gain - (gain >> 2))
else:
    if penalty_flag[0]:
        gain >>= 1

gain = min(gain, 12)

for each officer:
    side = gain * 2 if domain_idx == 1 else gain
    add_offB06(officer, side)

return gain
```

- `0x08007E4C(officer)` = 取 `runtime-B +0x06`
- `0x08007EAC(officer, value)` = 对 `runtime-B +0x06` 做 capped add
- `0x08008E84(officer)` = 测试 `runtime-A[+0x10] bit 0x4000`
- `0x080073D8(officer, code)` = 测试 `runtime-B[+0x03]` 两个 transformed selector 是否命中 `code`
- `0x0800AD5C(officer_count, 3, officer_list)` = 聚合 attr index 3
- `0x081E2394` halfword table = `[5, 4, 5, 4]`

#### 单项目 executor

`0x0801DD18`

1. 若 stat 已达 cap，return
2. 若 pool 为 0，return
3. 计算 `cost`
4. 若 `cost <= pool`，计算 `gain`；否则 `gain = 0`
5. stat 加 `gain`
6. pool 扣 `cost`
7. pool 扣到 0 时组 completion message

#### 每城四项目 monthly sweep

`0x0801DF00`

- 对 `domain=0..3`
- 若第一担当官不是 `0xFFFF`
- 则执行该 domain 的 monthly executor

## 人事：搜索 / 登用 / 褒美 / 施し

### 9.1 顶层 dispatcher

顶层：`0x08099ED8`

功能：

- per-command precheck
- 按 `0x081F8400` 分发

命令表：

- 搜索：`0x08098EE4`
- 登用：`0x08098FC0`
- 褒美：`0x0809989C`
- 施し：`0x08099B8C`

### 9.2 搜索

流程：

1. 选执行武将
2. `0x0801B5DC(0)` 选方面/area
3. 若该 area 已在搜索或已有密偵潜入，则报错
4. 通用执行包装
5. `0x08006EFC(actor, area_id)` 写 `runtime-B +0x05`
6. 置 `0x8000` assignment flag
7. `0x0801C87C(actor, 7, rand(5)+3)` 盖 timed-task/stamp

相关字符串直接表明其本体是“方面搜索 / 派密偵”。

### 9.3 登用

- 顶层命令：`0x08098FC0`
- shared persuasion core：`0x08099F5C`
- 两条 apply path：
  - 异势力/外部对象：`0x0809B03C`
  - 同势力/本地对象：`0x0809B378`

候选构造：

- 若 `selected_city.owner_force != current_force`
  - `0x0800A9E4(0x0F, city, listbuf)`
- 若 `selected_city.owner_force == current_force`
  - `0x0800A9E4(0x40, city, listbuf)`
  - 再 append `0x0800A9E4(0x80, city, listbuf + offset)`

执行武将预选：

- `0x0801EC94(current_city, 4)`

四种说服方式与 branch 已一一绑定：

- `強硬` → `0x0809A054`
- `懇願` → `0x0809A0DA`
- `丁寧` → `0x0809A160`
- `魅惑` → `0x0809A1E0`

底层属性 helper 现阶段建议命名：

- `0x08006AF4`：effective martial
- `0x08006BAC`：effective intelligence
- `0x08006C64`：effective charm
- `0x08006D3C`：effective politics
- `0x0800842C`：soft-persuasion / investigation hidden-trait getter
- `0x080084B0`：coercive / aggressive hidden-trait getter

shared persuasion core exact 算式：

```text
assoc_actor = 0x08009000(actor)
```

若 `path_flag != 0`，先构造 shared resistance：

```text
assoc_target = 0x08009000(target)

common_resist =
    (officer_loyalty(target) // 3)
  + 3 * yili_base(target)
  + ((75 - compat_150ring(target, assoc_target)) // 3)
```

四个说服分支的 exact score 为：

```text
強硬:
pre =
    ((eff_war(assoc_actor) >> 2)
   + (eff_war(actor) >> 1)
   + (context_bonus // 10)) // 2
pen = common_resist + 2 * hidden_hard(target)
score = max(0, pre - pen)

懇願:
pre =
    ((eff_pol(assoc_actor) >> 2)
   + (eff_pol(actor) >> 1)
   + (context_bonus // 9)) // 2
pen = common_resist + 2 * hidden_soft(target)
score = max(0, pre - pen)

丁寧:
pre =
    ((eff_int(assoc_actor) >> 2)
   + (eff_int(actor) >> 2)
   + (context_bonus >> 3)) // 2
pen = common_resist + 2 * hidden_soft(target)
score = max(0, pre - pen)

魅惑:
pre =
    ((eff_charm(assoc_actor) >> 2)
   + (eff_charm(actor) >> 1)
   + (context_bonus // 10)) // 2
pen = common_resist + 2 * hidden_soft(target)
score = max(0, pre - pen)
```

若 `path_flag == 0`，`0x08099F5C` 不走上面四分支，而是进入同势力/本地 fallback core：

```text
fallback_base = eff_pol(actor) + (eff_charm(assoc_actor) >> 1)

if 0x080071E0(target) == 5:
    score = fallback_base * (100 - compat_150ring(target, assoc_actor)) // 150
elif !0x08007C38(target):
    score = 0
elif off_force_slot_get(target) != 0xFF:
    score = fallback_base * (100 - compat_150ring(target, assoc_actor)) // (2 * officer_loyalty(target) + 10)
else:
    score = fallback_base * (120 - compat_150ring(target, assoc_actor)) // 150
```

同势力/本地 final resolve `0x0809A560` 里，目前已经 exact 到：

```text
if path_flag == 0 and officer_has_ambush_mole_flag(target):
    if 0x08007110(target) == off_force_slot_get(actor):
        success = 1
    elif 0x08009070(actor) != 0:
        success = 1
    else:
        success = 1 if rand100() < 0x0800C244(target) else 0
elif 0x0800BFB4(target, off_force_slot_get(actor)) != 0:
    success = 1
elif 0x080071E0(target) != 5 and 0x0809A398(actor, target, path_flag) != 0:
    success = 0
else:
    score = 0x08099F5C(actor, target, mode, path_flag, context_bonus)
    if flags_test(actor, 0x0200):
        score = min(100, score + 10)
    success = 1 if rand100() < score else 0
```

cross-owner apply tail `0x0809B03C` 现已 exact 到：

```text
# selected_city = target city chosen at top-level
# actor = selected acting officer
# target = selected recruit target

if actor_has_ambush_mole_in(target.force):
    mode = 0
    carry_gold = 0
else:
    mode = choose_approach(actor, target)   # 0x0809A700
    if mode == 0xFFFF:
        return 0

    if confirm("金を持って行きますか？"):
        carry_gold = prompt_int(
            title = "持って行き",
            max_value = min(city_gold(current_city), 1000),
        )
        if carry_gold == 0xFFFF:
            return 0
    else:
        carry_gold = 0

success = recruit_resolve(actor, target, mode, path_flag=1, context_bonus=carry_gold)   # 0x0809A560
```

其中 `choose_approach(actor, target) = 0x0809A700` 的 exact 逻辑为：

```text
if 0x08009040(actor) != 0:
    mode = prompt_choice("どのような態度で臨みますか？", [強硬, 懇願, 丁寧, 魅惑])
elif 0x080075A0(actor) != 0:
    mode = 0
    for _ in range(3):
        if score(mode) < score(mode + 1):
            mode += 1
else:
    mode = rand100(4)
```

这里的 `score(k)` 就是 `0x08099F5C(actor, target, k, 1, 0)`。

`0x0809A398(actor, target, path_flag)` 的 hard-fail guard 也已 exact：

```text
current_head = force_head_officer_get(off_force_slot_get(actor))
target_head =
    force_head_officer_get(off_force_slot_get(target))
    if off_force_slot_get(target) != 0xFF
    else 0xFFFF

if path_flag != 0:
    if officer_loyalty(target) > 89:
        reject = 1
    elif same_family(target, target_head):
        reject = 1
    elif target_head != 0xFFFF and compat_150ring(target, target_head) <= 3 and officer_loyalty(target) > 84:
        reject = 1
    elif compat_150ring(target, current_head) > 49:
        reject = 1
    else:
        reject = 0
else:
    if 0x08007C38(target) != 0 and off_force_slot_get(target) != 0xFF:
        if officer_loyalty(target) > 94:
            reject = 1
        elif same_family(target, target_head):
            reject = 1
        elif compat_150ring(target, target_head) <= 3 and officer_loyalty(target) > 89:
            reject = 1
        elif compat_150ring(target, current_head) > 49:
            reject = 1
        else:
            reject = 0
    else:
        reject =
            0 if (0x08007110(target) == 0xFF or officer_has_ambush_mole_flag(target) or 0x08008F4C(target))
            else 1
```

cross-owner fail-special helper `0x0809AB74(actor, target)` 也已 exact：

```text
if 0x08009040(actor) != 0:
    fallback_success = 0
elif 0x0809A398(target, actor, 1) != 0:
    fallback_success = 0
elif 0x08007B9C(actor) != 0 and 0x08006880(actor) == 0xFFFF:
    fallback_success = 0
else:
    head = force_head_officer_get(off_force_slot_get(target))
    score =
        eff_charm(head)
      + eff_politics(actor)
      - (
            6 * yili_base(actor)
          + officer_loyalty(actor)
          + (75 - compat_150ring(actor, head))
        )
    fallback_success = 1 if rand100() < max(0, score) else 0
```

cross-owner final state machine 现可直接写成：

```text
if success:
    if !actor_has_ambush_mole_in(target.force):
        recruit_presenter(target, actor, mode, result_kind=1, extra=0)   # 0x0809A878
    recruit_apply(selected_city, target, current_city)                   # 0x0809ACA0
    city_gold(current_city) -= carry_gold
else:
    if rand100() < 10:
        special = 0x0809AB74(actor, target)
        if !actor_has_ambush_mole_in(target.force):
            recruit_presenter(target, actor, mode, extra_failure_kind = 2 if special else 1)
        if special:
            recruit_apply(selected_city, target, current_city)
            city_gold(current_city) -= carry_gold
            show_message_id(0x0FCA)
    else:
        if !actor_has_ambush_mole_in(target.force):
            recruit_presenter(target, actor, mode, extra_failure_kind=0)
```

- `0x0809ACA0`：recruit apply tail 已切开。
  - 常态分支会把 target officer 移入 `current_city`，清理其 `0x0100 / 0x4000` 相关状态，并在命中过往 `0x0100` 状态时追加一条 current-city refresh path
  - 若 target 命中 `0x0100` 且 `selected_city` 通过对应 city-class guard，则会先把 `selected_city` owner 转到当前 force，再把 target officer 落到 `selected_city`，随后同步一组 force/city descriptor，并扫描 `selected_city` 内同 force officer 做追加迁移/刷新
- COM 的跨归属登用入口 `0x08015E20 -> 0x0801621C -> 0x08010BA4` 已闭合到 owner/recruit 最终 apply；首个候选非空时的可选 `0x080A3E64` 流言 apply 仍按独立 native boundary 报告，不用默认行为代替：
  - `0x08010BB8` 先调用 `0x0800DBC8(2, 0x10, 0x18, 0x190, 0x020106A8)`；有候选时由 `0x08010BDA -> 0x0800BEF4(callback=0x0800B439, mode=0)` 排序，首项只在 `0x08010C9E` 作为 `0x080A3E64(selected_city, first, 1)` 的可选参数使用。
  - `0x08010BF2` 再调用 `0x0800DBC8(3, 0x10, 0x14, 5, 0x020106A8)`；返回零立即返回 `0`。`0x08010C24 -> 0x08071500(count)` 从该表选择本城发起武将，`0x08010C3E -> 0x08006DC8` 取得其所在 `current_city`。
  - `0x08010C4C -> 0x08010B08(current_city)` 按六个邻城槽扫描：跳过 `0xFF`、`0x080AA7C8` 无效城、同 owner 城，以及 `0x080ACA08(neighbor) <= 1` 的城市。`0x080ACA08` 是从 city `+0x02` 开始完整遍历 runtime-A next 链的驻城武将计数，因此无主空城和只有一名武将的城都不能成为此入口的目标。
  - 目标城成立后，`0x08010C70 -> 0x08010814(current_city, selected_city, 1)` 从异归属邻城选择被登用武将；无邻城或返回 `0xFFFF` 都立即返回 `0`，不设计补救分支。
  - 携金上限是 `min(0x0800F244(current_city) >> 1, 1000)`；`0x08010CC6 -> 0x08071500(bound)` 取携金，`0x08010CD2 -> 0x08071500(4)` 取 mode。`0x08010CEE` 的准确参数桥接是 `0x0809A560(本城发起武将, 邻城被登用武将, mode, 1, carry_gold)`。
  - resolve 非零时才依次执行 `0x08010D06 -> 0x0809ACA0(selected_city, 邻城被登用武将, current_city)`、`0x08010D16 -> 0x080A8608(current_city, carry_gold)` 和 `0x08010D20 -> 0x080103B4(邻城被登用武将)`；resolve 为零时三者全部跳过。只要已经到达 resolve，`0x08010D2A -> 0x08008EB0(本城发起武将)` 总会写行动结束标记并返回 `1`。
  - `0x0809ACA0` 的城市转属特例要求被登用武将原先有 `0x0100`，且 `0x080D058C(0x10, selected_city) == 1`。但 `0x08010B08` 对同一 city `+0x02` owned-officer 链要求计数大于 `1`；selector `0x10` 不会排除链内成员。因此该城市转属特例不能从 `0x08010BA4` 的正常 COM 调用点到达，COM 成功路径只迁移被登用武将，不取得该城。`0x0809ACA0` 的其他直接 caller `0x0809B232/0x0809B2DA` 仍可独立到达该特例。
- `0x08009F88(officer, force, mode)` 的已使用 mode 公式：jump table `0x08009FE8..0x08009FF4` 把 mode `0` 指向 `0x0800A004`，返回 `min(u16(100 - ((loyalty >> 2) + profile_distance)), 100)`；mode `1/2/3` 都指向 `0x0800A020`，返回 `min(u16(100 - ((profile_distance + 20) // 2)), 100)`。mode `0` 的迁移由 `0x0800A0BC -> 0x08009640` 从原 owned-officer 链移除，`0x08009590` 在需要替换链头职类时沿 next 链寻找相同 low-nibble 状态；mode `2` 没有从当前已解码 wrapper 获得授权，Python 明确拒绝。
- `0x0809A878`：recruit presenter / result presenter。

- 登用主链、候选构造、path split、4 mode branch binding 已 exact
- `0x08099F5C` 的 shared persuasion score 已 exact；cross-owner / same-owner 两条 final resolve tail 均已切开
- 子系统内可继续用上述玩法类目别名；回到结构层时，最终工程名仍以 `slot0/1/2 hidden-trait code getter` 记

### 9.4 褒美

顶层：`0x0809989C`

结构：

1. `0x0809B6D0` 检查本城是否有可褒美对象
2. 选目标武将
3. `何を与えますか？`
4. 分两条子模式：
   - 金褒美：`0x08099340`
   - 物品褒美：`0x080995B4`
5. 统一走结果消息表 `0x081F83D4`

金褒美 exact 公式：

先由 `0x0809B5D4(current_city, selected_count)` 决定单人金额：

```text
max_gold_each = min(city_gold(current_city) // selected_count, 100)

if max_gold_each == 0:
    fail("金が足りません")
elif max_gold_each == 1:
    gold_each = 1
else:
    gold_each = prompt_int(
        "金を一人いくら与えますか？" if selected_count > 1 else "金をいくら与えますか？",
        min_value = 1,
        max_value = max_gold_each,
    )
```

确认后，`0x08099340` 的 loyalty 增量为：

```text
base_gain =
    isqrt(
        eff_charm(0x080ABCD4(current_city))
      + gold_each * eff_charm(0x080ABD14(current_city))
    ) // 24

for each marked officer in selected_list:
    delta =
        base_gain
      + ((75 - compat_150ring(officer, assoc(officer))) // 15)
    officer_loyalty(officer) = min(100, officer_loyalty(officer) + delta)
    set_flag(officer, 0x2000)
```

执行侧 exact 细节：

- `selected_count == 1` 时，命中第一名 marked officer 后就 break
- 最后统一扣金：`city_gold -= selected_count * gold_each`
- 若存在正增量且 `selected_count > 1`，走 `それぞれの忠誠が上がりました`
- 若存在正增量且 `selected_count == 1`，走 `%sの忠誠度は%dに\n%s`
- 否则走 `効果がありませんでした`

物品褒美 exact 公式：

先从当前 force 的 head officer 物品表里选 `action_code`；`0x0805FE94(action_code, 5)` 已 exact 为：

```text
item_reward_delta = item_record[action_code].byte1
```

这里的 item record 位于 `0x082197C0`，stride = `20` bytes。

确认后，`0x080995B4` 的 apply 为：

```text
for each marked officer in selected_list:
    transfer_item(action_code, officer)   # 0x0805FAF8
    officer_loyalty(officer) = min(100, officer_loyalty(officer) + item_reward_delta)
    set_flag(officer, 0x2000)
```

执行侧 exact 细节：

- item path 自身没有额外的 single-target guard；raw apply 逻辑会按 marker table 逐个执行
- 因为 `transfer_item(action_code, officer)` 每次都会改物品归属，若 marker table 里有多名 officer 被置位，最终 owner 会落在最后一名 processed officer
- `item_reward_delta != 0` 时走单人消息 `%sの忠誠度は%dに\n%s`
- `item_reward_delta == 0` 时走 `効果がありませんでした`

### 9.5 施し

顶层：`0x08099B8C`

已确认 city helper：

- `0x080A8644`：city food getter
- `0x080A86E8`：city food apply/sub
- `0x080A8FE8`：people loyalty getter
- `0x080A900C`：people loyalty setter

exact 增量公式：

```text
old_loyalty = get_city_people_loyalty(current_city)
head_officer = force_head_officer_get(current_force)

charm_term =
    eff_charm(actor)
    + (eff_charm(head_officer) >> 2)
    + (flags_test(actor, 0x0200) ? 20 : 0)

temp = ((amount * 2) * charm_term) // 100
pop_term = isqrt(city_population_100(current_city))
delta = temp // (6 * pop_term + 1)

new_loyalty = min(80, old_loyalty + delta)
```

流程：

1. 若粮为 0，报 `兵糧が足りません`
2. 选执行武将，预选位 `0x0801EC94(current_city, 5)`
3. 输入施粮量，输入上限取 `min(current_food, 1000)`
4. 按上式计算 `delta`
5. 若 `new_loyalty > old_loyalty`，则写回并显示结果
6. 否则显示 `効果がありませんでした`
7. 成功执行后扣粮并消费行动武将

- 施し就是 **粮食消耗型民忠提升命令**
- people loyalty 硬上限为 `80`

---

## 商人：米売 / 米買 / 弩 / 強弩 / 軍馬

### 10.1 顶层 dispatcher

- 顶层：`0x080A281C`
- handler 表：`0x081F8594`

映射：

- `0`：米売
- `1`：米買
- `2`：弩
- `3`：強弩
- `4`：軍馬

### 10.2 runtime 字段

价格 / 比率：

- `city+0x2C`：米卖 rate
- `city+0x2D`：米买 rate
- `city+0x2E`：弩 price
- `city+0x2F`：強弩 price
- `city+0x30`：軍馬 price

月剩余额度：

- `+0x4C`：米卖
- `+0x4E`：米买
- `+0x50`：軍馬
- `+0x52`：弩
- `+0x54`：強弩

availability bits（`city+0x56`）：

- `0x2000`：可米売
- `0x1000`：可米買
- `0x8000`：可买武器
- `0x4000`：可买軍馬

### 10.3 静态城市商贸旗标

static city `+0x1C`：

- `0x20`：米卖 unlimited
- `0x10`：米买 unlimited
- `0x80`：武器 unlimited
- `0x40`：軍馬 unlimited

同时它还参与 guaranteed availability。

### 10.4 monthly seeding kernel

#### availability 刷新

`0x08063BE4`

规则：

- 对四类商人逐项检查 static guaranteed flag 或 `random(commerce/5 + 15)%`
- 命中则置 availability bit
- 若四类全空，则随机保底开 1 类

#### 米市 seed

`0x08063630`

结果区间：

- `sell_rate in [9, 17]`
- `buy_rate in [1, 9]`

额度：

- `sell_quota = rand(1000) + 1000 * (sell_rate + 4)`
- `buy_quota = rand(1000) + 1000 * (22 - buy_rate)`

#### 弩 / 強弩 seed

`0x08063878`

- 弩价格 `[20, 30]`
- 強弩价格 `[30, 40]`

额度：

- `xbow_quota = rand(100) + 10 * (xbow_price - 10)`
- `strong_xbow_quota = rand(100) + 10 * (strong_xbow_price - 20)`

#### 軍馬 seed

`0x08063AB4`

- `horse_price in [10, 30]`
- `horse_quota = rand(100) + 10 * (horse_price - 2)`

### 10.5 五项命令结算语义

#### 米売

- 检查 availability 与剩余额度
- `gold_gain = floor(qty / sell_rate)`
- `food -= qty`
- `gold += gold_gain`

#### 米買

- `gold_cost = floor(qty / buy_rate)`
- `food += qty`
- `gold -= gold_cost`

#### 弩 / 強弩 / 軍馬

- 买武器走 `qty * price`
- 非 unlimited 城扣月度额度
- 弩与強弩库存已分别绑到 `city+0x22` / `city+0x24`
- 制造库存现已全部收口：
  - `city+0x28 = 連弩`
  - `city+0x2B = 衝車`
  - `city+0x2A = 発石車`

## 计略：埋伏 / 作敵 / 駆虎 / 流言 / 焼討 / 諜報

### 11.1 顶层结构

- dispatcher：`0x080A59C0`
- shared resolve：`0x080A29C8 = max(0, a + c - b) + 5`
- pre-execute presenter：`0x080A2B14`

`0x080A2B14` 已确认是：

> 计略预判 / 谏止 / 确认 presenter

exact bucket 逻辑：

- `mode 9`：埋伏
- `mode 0`：駆虎
- `mode 1`：作敵
- `mode 2`：流言
- `mode 3`：焼討
- `mode 4`：諜報

除埋伏外，先看本地支援条件；支援不足直接走 `0x36D0 = よく調査してから...`。支援足够时再按 score 分桶：

- `score <= 9`：mode-specific discourage / warning
- `10 <= score <= 0x1D`：`0x36D2 = あまり期待しない方が...`
- `score > 0x1D`：mode-specific confident line

埋伏走特例台词 `0x36E2 = 私が行けば必ずうまく...`。
最后统一追加 `よろしいですか？`，再进入通用确认包装 `0x0801EFE4`。

### 11.2 埋伏

结构已确认：

- wrapper：`0x080A30D0`
- apply split：`0x080A3068`
- owner_diff path：`0x080A2D84`
- owner_same path：`0x080A2EC8`

候选 acting officer 条件也已 exact：

- `0x08008E84(officer) != 0`
- `0x08007B9C(officer) != 0`
- `officer_loyalty(officer) > 0x5E`

direct strings：

- `埋伏の毒として送るには信用できる武将がおりません`
- `%s殿を%sへ埋伏させます`

- 先按目标 owner 与当前 force 的关系分到 `owner_diff / owner_same`
- `owner_diff` 成功路径会对目标 officer 置 `flag 0x0008`
- `0x08008F24(officer)` 就是该 `0x0008` 的 test，也就是 `埋伏の毒 / 内应 / 暗桩` flag

因此埋伏在复刻里应当按：

> 选可信己方武将 -> 植入目标城/目标侧 -> 成功后在目标 officer 上落一个可被 `0x080A32FC` 消费的 covert flag

处理。它没有再单独暴露出类似作敵/駆虎那种三段 score 公式，核心是候选筛选 + owner-sensitive apply state machine。

### 11.3 作敵

- wrapper：`0x080A3B0C`
- apply core：`0x080A396C`
- formula core：`0x080A3808`

wrapper exact：

1. `0x138A = どの都市に仕掛けますか？`
2. 选目标城
3. `0x0800A9E4(0x10, city, listbuf)` 构目标 officer 列表
4. 若空，`0x1398 = 寝返らせる武将がおりません`
5. 否则继续 `0x138B = 誰に仕掛けますか？`
6. 再选 acting / 第二节点
7. 最后进 `0x080A396C(city, selected, 0x080ABD14(city))`

`0x080A3808(city_id, actor_officer, target_officer)` exact：

guard：

- 若 `officer_loyalty(target) > 0x59`，则 `0x080082F4(target) <= 7`
- `officer_loyalty(target) <= 0x5E`
- `0x08007AB4(target, 0x0100) == 0`
- `0x08008F24(target) == 0`
- `0x08009120(target, 0x08009000(target)) == 0`

否则直接返回 `0`。

`scoreA`：

```text
assoc = 0x08009000(actor)
compat = 0x080090AC(target, assoc)

scoreA =
    (0x08006C64(assoc) + 0x08006BAC(actor) + 75 - compat) // 5
```

`scoreB`：

```text
scoreB =
    2 * 0x080082F4(target)
  + (officer_loyalty(target) >> 1)
```

`scoreC`：

```text
scoreC = 0x080A32FC(city_id)
```

final：

```text
result = max(0, scoreA + scoreC - scoreB) + 5
```

`0x080A396C` 会先写 `0x0201C448 = owner_force(city)`，再调公式 core；成功后把 apply packet 写到 `0x0201C3F8`，然后进入通用结果路径。

### 11.4 駆虎

- wrapper：`0x080A3718`
- apply core：`0x080A3594`
- formula core：`0x080A3404`

wrapper exact：

1. `0x1393 = どこの太守に仕掛けますか？`
2. 选目标城
3. 若 `0x080ABCD4(city) == 0x080ABD14(city)`，提示 `0x1394 = この都市は 君主自ら統治しています`
4. `0x1395 = 誰を送りますか？`
5. 选 acting officer
6. 最后进 `0x080A3594(city, selected, 0x080ABD14(city))`

所以这项是明确的 `city + target + third-node` 三节点命令，不是泛“对城计略”。

`0x080A3404(city_id, actor_officer, target_officer)` exact：

guard：

- `officer_loyalty(target) != 100`
- `0x08009040(target) == 0`
- `0x080082F4(target) <= 12`
- 若 `officer_loyalty(target) > 0x59`，还要求 `0x080082F4(target) <= 7`
- `0x08008F24(target) == 0`
- `0x08007AB4(target, 0x0100) == 0`

否则直接失败返回 `0`。

`scoreA`：

```text
scoreA =
    2 * 0x0800837C(actor)
  + ((0x08006C64(actor) + 0x08006BAC(actor)) // 10)
```

`scoreB`：

```text
compat = 0x080090AC(target, 0x08009000(target))

scoreB =
    2 * 0x080082F4(target)
  + (officer_loyalty(target) >> 2)
  + ((75 - compat) // 5)
  + 5
```

`scoreC`：

```text
scoreC = 0x080A32FC(city_id)
```

final：

```text
result = max(0, scoreA + scoreC - scoreB) + 5
```

`0x080A3594` 同样会写 `0x0201C448 = owner_force(city)`，成功后把 packet 写到 `0x0201C3F8`，再进入通用结果路径。

### 11.5 流言

- wrapper：`0x080A4620`
- apply core：`0x080A3E64`
- formula core：`0x080A3C98`

direct strings：

- `0x080F8B5C = %sにて流言飛語を%s`
- `0x080F8B70 = %sで、%sの悪い噂が\n流れて%s……`

`0x080A3C98(city_id, target_officer, category_like)` exact：

`scoreA`：

```text
scoreA =
    ((0x08006C64(target) + 0x08006BAC(target)) >> 2)
  + (0x08007578(target) ? 6 : 0)
```

`scoreB` 按 `category_like` 分支：

`arg2 == 1`：

```text
if 0x080A8434(city) != sentinel:
    scoreB =
        0x080CBFB0(0x08006C64(0x080ABCD4(city)), 5)
      + 2 * (0x08006BAC(0x080A8434(city)) - 0x50)
else:
    scoreB =
        (0x08006C64(0x080ABCD4(city)) + 0x08006BAC(0x080ABCD4(city))) >> 2
```

`arg2 != 1`：

```text
if 0x080A8434(city) != sentinel:
    scoreB =
        0x080CBFB0(0x080A8FE8(city), 5)
      + 2 * (0x08006BAC(0x080A8434(city)) - 0x55)
else:
    scoreB =
        0x080CBFB0(0x080A8FE8(city), 5)
      + (0x08006C64(0x080ABCD4(city)) >> 2)
```

`scoreC`：

```text
scoreC = 0x080A32FC(city_id)
```

final：

```text
result = max(0, scoreA + scoreC - scoreB) + 5
```

结果 message family 也已锁定：

- `0x13B6`：配下骚动
- `0x13B7`：目标 officer 疑心暗鬼
- `0x13B8`：城市内恶评扩散
- `0x13B9`：住民反乱

### 11.6 焼討

- wrapper：`0x080A4E4C`
- apply core：`0x080A49C0`
- formula core：`0x080A4870`

direct strings：

- `0x081E4968 = どこに火を掛けますか？`
- `0x080F8BD0 = %sにて焼き討ちを%s`
- `0x080F8BE4 = %sの街に、火の手が\n上がりました！`

`0x080A4870(city_id, target_officer)` exact：

`scoreA`：

```text
scoreA =
    0x080CBFB0(0x08006AF4(target), 6)
  + 0x080CBFB0(0x08006BAC(target), 5)
  + 2 * 0x0800842C(target)
```

`scoreB`：

```text
if 0x080A8434(city) != sentinel:
    scoreB =
        0x080CBFB0(0x08006BAC(0x080ABD14(city)), 5)
      + 2 * (0x08006BAC(0x080A8434(city)) - 0x50)
else:
    scoreB =
        (0x08006BAC(0x080ABD14(city)) + 0x08006D3C(0x080ABD14(city))) >> 2
```

`scoreC`：

```text
scoreC = 0x080A32FC(city_id)
```

final：

```text
result = max(0, scoreA + scoreC - scoreB) + 5
```

- `0x13A7`：兵糧庫被烧
- `0x13A8`：武具庫被烧
- `0x13A9`：街中火海

被害通知族：

- `0x13B1`：兵糧庫被害通知
- `0x13B2`：武具庫被害通知
- `0x13B3`：城市火灾通知

### 11.7 諜報

- wrapper：`0x080A5868`
- apply core：`0x080A5204`
- formula core：`0x080A5048`

category：

- `1`：开发技术
- `2`：治水技术
- `3`：商业知识
- `4`：武具技术

result_status：

- `0`：纯调查
- `1`：可应用成功态
- `2`：更强成功态
- `3`：对方不弱于我方
- `4`：无法应用

`0x080A5048(city_id, target_officer, category)` exact：

`scoreA`：

```text
scoreA =
    (0x08006BAC(target) >> 2)
  + 0x080CBFB0(0x08006D3C(target), 5)
  + (0x08007578(target) ? 5 : 0)
```

`scoreB`：

```text
if 0x080A8434(city) != sentinel:
    scoreB = 2 * (0x08006BAC(0x080A8434(city)) - 0x4B)
else:
    scoreB =
        (0x08006BAC(0x080ABCD4(city)) + 0x08006D3C(0x080ABD14(city))) >> 2
```

`scoreC`：

```text
if 0x080A83E4(city) != sentinel:
    scoreC = 0x080CBFB0(0x08006D3C(0x080A83E4(city)), 5)
else:
    scoreC = 0
```

然后先合成：

```text
scoreBC = scoreB + scoreC
scoreD = 0x080A32FC(city_id)
result = max(0, scoreA + scoreD - scoreBC) + 5
```

`0x080A5204` 的 compare/apply 状态机也已 exact：

- `status 0`：纯调查
- `status 1`：可应用成功态
- `status 2`：更强成功态
- `status 3`：对方不弱于我方
- `status 4`：无法应用

四个 category 对应字段：

- `1 -> 0x080A8A34` 开发
- `2 -> 0x080A8B58` 治水
- `3 -> 0x080A8C7C` 商业
- `4 -> 0x080A8DA0` 技术

阈值 exact：

- 开发 / 商业 / 技术：`99`
- 治水：`49`

当 `status in {1, 2}` 时先算 gain：

```text
if status == 1:
    gain = random(5) + 2
else:
    gain = random(5) + 4

if category == 2:
    gain >>= 1
```

然后按 category 调 adder：

- `1 -> 0x080A8AA0` development add
- `2 -> 0x080A8BC4` flood add
- `3 -> 0x080A8CE8` commerce add
- `4 -> 0x080A8E0C` tech add

因此諜報在复刻里必须按：

> 调查 -> 比较 -> 状态分流 -> 若成功则把 gain 直接写回 CITY 四项

处理，而不是单纯的信息查看。

---

## 外交：同盟 / 共同 / 進物 / 勧告 / 破棄 / 捕虏 / 要請

### 12.1 关系与矩阵

directed relation byte：

- 位置：`force + 0x0E + target_force`
- helper：
  - `0x08060B34` get
  - `0x08060B68` add clamped
  - `0x08060BB4` sub floored
- `0x08060BFC` set raw

Python runtime keeps the materialized `Force.directed_relations` mapping and
the force raw record bytes `+0x0E..+0x22` synchronized for these helpers; if
the mapping lacks a target entry, `0x08060B34` / `0x08062BE8` reads the raw byte.

同盟剩余月数矩阵：

- 基址：`0x02013536`
- entry：`0x02013536 + forceA + 21 * forceB`
- 形状：21×21 directed byte matrix，writer 对称写 `[A,B]` 与 `[B,A]`

位语义：

- `0x3F`：remaining alliance months
- `0x80`：formal alliance bit

helper：

- `0x08061DA0`：取剩余月数
- `0x08061E00`：取 formal bit
- `0x08061E60`：monthly tick decrement
- `0x08061F64`：对称写入

- 先对整 byte 做 `-1`
- 再检查 low6 是否归零
- 归零则整格清 `0`

> normal-force 21×21 同盟剩余月数矩阵

### 12.2 外交 scratch packet

基址：`0x0200EA94`

常见别名：

- `+0x00`：目标/伙伴 head-officer city
- `+0x01`：目标 force / tribe
- `+0x08`：negotiation selected officer/result slot
- `+0x1C`：同盟年限

命令特化字段：

- 捕虏：
  - `+0x04` prisoner officer id
  - `+0x06` exchange officer id 或 `0xFFFF`
  - `+0x0A` payment amount
- 要請：
  - `+0x01` tribe code
  - `+0x02` target city
  - `+0x03` owner force of target city

### 12.3 七项命令

#### 同盟

- wrapper：`0x0809E030`
- 年限选择：`0x0809DF74`
- 成功写入：`0x0809FC68`

wrapper exact：

1. `0x0806212C(selector=0x70, current_force, listbuf)` 构可同盟 ruler 列表
2. 若空，`0x0809DF28(3)`，即“同盟を結ぶ君主”
3. prompt：`誰と同盟を結びますか？`
4. `scratch +0x01 = selected target force`
5. `scratch +0x00 = head_officer_city(selected_target_force)`
6. 进入 `0x0809DF74`

年限选择 `0x0809DF74` exact：

- prompt：`同盟期間は何年に%s`
- 选中 years 写 `scratch +0x1C`
- 然后进 `0x0809DA84(0)` 与 `0x0809DCCC(1)`

成功 apply `0x0809FC68(current_force, target_force, years, 1)` exact：

1. 先做 `alliance_months = 12 * years`
2. 再写 `alliance_months | 0x80` 到矩阵
3. 双向 `0x08060BB4(..., 20)` 调整 directed relation
4. 双向 `0x0809FC28` 清与新同盟对象匹配的 `force+0x09` COM active attack target slot

> 写 `12 * years | 0x80` 月数位图 + 双向 relation 调整 + COM active attack target cleanup

#### 共同

- 第一阶段 `0x0809E0E0`：
  - 若当前已有共同作战 promise，则先显示 `%s殿と%sを共同で\n攻める約束を取り消%s`
  - 若确认取消：`0x080A0830(current_force)` 清 target descriptor
  - 然后 `0x08060B68(owner_force_of_target_city, current_force, 3)`
- `0x0809E308`：joint-operation possible target-city builder
- `0x0809E1A8`：joint-operation possible partner-force builder
- 第二阶段 `0x0809E40C`：
  - `scratch +0x01 = selected partner force`
  - `scratch +0x00 = partner head-officer city`
  - `scratch +0x02 = selected target city`
- 第三阶段 `0x0809E578` 成功后：
  - `0x08060CD0(current_force, ...)` 写 `force +0x36`
  - `0x080A0798(current_force, partner_force, target_city, flag=1)` 建立 force-level target descriptor
  - `0x0809B7FC()` 成功 presenter

因此共同的 exact 语义是：

> 先撤销旧 promise -> 选共同攻打的城市 -> 选合作 ruler -> 建立 force-level target descriptor

#### 進物

- `0x0200E278` 是四条特殊势力/异民族 `0x18`-byte 记录，不是礼物持有者表；本 wrapper
  只读取各记录 `+0x06`，把有效特殊势力目标追加进 selector buffer。
- 礼物 code `0..8` 的独立可用性由 `0x0809FCF0(item_code, current_force, 1)` 扫描。
- wrapper `0x0809E6D4` exact：
  - `0x0806212C(selector=0x60, current_force, candidate_buf)` 构可送礼对象
  - 若空，`0x0809DF28(1)`，即“進物を贈る相手”
  - 扫四条 record 的 `+0x06`
  - 再用 `0x0809FCF0(item_code, current_force, 1)` 检查 gift entry
  - 若没有可送物品，提示 `進物する物が%s`
  - 否则 prompt：`誰に進物を%s`
  - `scratch +0x01 = target force`
  - `scratch +0x00 = target head-officer city`
- apply core `0x0809E63C` exact：
  - `0x0809DA84(0)`
  - `0x0809DCCC(1)`
  - 成功后读取 `scratch +29 / +32`
  - 移除 selected gift payload
  - 再经 `0x08070FB0` 与 `0x08071500(4)` 算出 `delta`
  - 最终 `0x08060BB4(target_force, current_force, delta)`

这里不硬翻译 `delta` 的 UI 名，但数值路径已经 exact 到“gift payload 消费后，通过 `sub_floored` 改 directed relation byte”。

#### 勧告

- wrapper：`0x0809E9DC`
- core：`0x0809E87C`
- 成功 apply：`0x080A0560`

`0x080A0560` 已最终收紧为：

> 降伏勧告成功时的“目标势力整体归顺 / 吸收” apply helper

wrapper `0x0809E9DC` exact：

- `selector=0x60` 构可勧告对象
- 若空，`0x0809DF28(2)`，即“降伏を勧める君主”
- prompt：`誰に降伏を勧めますか？`
- 写 `scratch +0x01 / +0x00`
- 进入 `0x0809E87C`

`0x0809E87C` exact：

1. `0x080A0C08()` 取 negotiation-selected officer / envoy
2. 若回 `0xFFFF` 直接失败
3. `0x0809C488(0)` 选 result-prompt table 分支
4. `0x0801EFE4(..., 交渉を, ...)`
5. 若 presenter 失败：
   - 给 acting officer 置 `0x0200`
   - 失败返回
6. 成功则先取 `old = 0x08060B34(target_force, current_force)`
7. 再进 `0x0809DCCC(1)`
8. 若 negotiation 成功：
   - `0x080A0560(target_force, current_force)`
9. 若 negotiation 失败：

```text
if 0x08061DA0(current_force, target_force):
    delta = (100 - old_relation) // 2
else:
    delta = 15
0x08060B68(target_force, current_force, delta)
```

所以勧告失败侧 relation 变化公式已经 exact。

`0x080A0560` 的 annex apply 主链 exact：

- `0x08060A40(target_force)` 取目标势力城市链 head；每座城在任何 mutation 前先保存
  `0x080A821C(city)` 的 next city，再执行 `0x0800AF34` 俘虏链清理。
- 顺 live `city.head_owned_officer_id -> runtime-A +0x00` 扫驻城官员链。若 strategy flag
  存在且 runtime-B `+0x01 == current_force`，先执行 `0x0800A0BC(..., mode=0)` 解开
  埋伏/内应；如果 type low nibble 为 `0`，则写为 `4` 并经 `0x08007978` 清 runtime-A
  高半字。
- 每名访问武将依次执行 `0x0805FB58(officer, current_ruler)` 转交物品、runtime-B
  `+0x00 = 1`、owner 改为 current force，然后**恰好消费一次** `rand(20)`。忠诚公式为：

```text
distance = 0x080090AC(officer, current_ruler)
loyalty = u16(100 - rand(20) - (isqrt(distance * 90) >> 1))
```

  忠诚由 `0x08006FEC` 写回。下一名武将只在以上 mutation 全部完成后再从 live
  runtime-A 链读取；内应 resolve 可能改变链，因此不得预先快照链或调整 RNG 顺序。
- CITY 担当官表按 `domain=0..3`、`slot=0..1` 顺序逐槽调用 `0x080A9F98`；非
  `0xFFFF` 时调用 `0x080AA070`。清 slot 0 会把原 slot 1 压到 slot 0，随后循环探测
  slot 1 已为 `0xFFFF`，所以初始 `[A,B]` 最终是 `[B,0xFFFF]`，不是无条件清空 `4 x 2`。
- 随后 `0x080AC004(city, current_force)` 转移 owner，并再次经
  `0x080AA5A4(city, 0x0800)` 清 flag；全部城市完成后才调用
  `0x080658D4(target_force)` 退役目标势力。
- 该 apply 不做广义同盟、关系或贸易清扫；只能执行函数体内已经证明的 target-force
  retire 范围。成功记录 `force_annexed_by_recommend` 玩家可见事件。

#### 破棄

- wrapper：`0x0809EA88`
- clear helper：`0x0809FAF4`

`0x0809FAF4` 做：

1. `0x08061F64(src_force, dst_force, 0, 0)` 清同盟矩阵
2. 若双方 `force +0x23` 互相指向对方，则 `0x08060C70(..., 0xFF)` 清 target-force refs
3. `old = 0x08060B34(src_force, dst_force)`
4. relation 变化 exact：

```text
if old <= 59:
    delta = 20
else:
    delta = 10
0x08060B68(dst_force, src_force, delta)
```

5. `0x08060E90(src_force, 36)` 写 `force +0x0A = 36`

wrapper `0x0809EA88` 还会在成功后按条件追加一条 notice/UI path。

#### 捕虏

- candidate force builder：`0x0809EC70`
- city captive list-by-force builder：`0x0809EBB8`
- wrapper：`0x0809F2A4`
- core：`0x0809EDC0`

- `city +0x08` 最终确定为 `head_captive_officer_id_u16`
- `0x0809EBB8(city, force, outbuf)` 不是 generic eligibility helper，而是 `city_captive_officer_list_by_force_builder`

`0x0809F2A4` / `0x0809EDC0` exact 状态机：

1. `0x0809EC70(current_force, listbuf)` 构可谈判敌方势力列表
2. 选 enemy force，写 `scratch +0x01 / +0x00`
3. 扫 target force 的城市链，按 `0x0809EBB8` 取可返还 prisoner
4. 若多于 1，走 prisoner 选择 prompt；若刚好 1，直接确认 `%sの返還を求めますか？`
5. 再看是否有交换对象：
   - 若有，prompt：`誰と交換%s`
   - 若无，则走金额输入；若当前城 gold == 0 直接失败
6. `scratch +0x04 = prisoner`
7. `scratch +0x06 = exchange_officer or 0xFFFF`
8. `scratch +0x0A = payment`
9. `0x0809DA84(0)` -> `0x0809DCCC(1)`
10. 成功 apply：
   - 把 prisoner 从 target side 脱离并移回 current_force
   - 若 `payment != 0`，把金转给 target head-officer city 并从 current city 扣除
   - 若 `exchange_officer != 0xFFFF`，对交换对象做对称 remove + move
   - `0x0809B7FC()`
   - `0x08060BB4(target_force, current_force, 5)`
11. 失败仅走 `0x0809B820()`

#### 要請

- wrapper：`0x0809F590`
- target-city builder：`0x0809F36C`
- apply：`0x0809F488`

wrapper / apply exact：

1. 扫特殊势力 4-record table `0x0200E278`
2. 只保留 `+0x06 != 0` 的 code `21..24`
3. prompt：`どの異民族に要請%s`
4. `scratch +0x01 = tribe code`
5. `0x0809F36C(current_force, tribe_code, city_buf)`：
   - 从 `record + 0x0C` 扫 9 个 city-id byte
   - 排除 `0xFF`、无主、wandering、inactive、己方城、不满足 `0x080AAB0C` 的城市
6. 若无目标城：`侵略させる都市が%s`
7. 否则 prompt：`どの都市を侵略%s`
8. `scratch +0x02 = selected target city`
9. `scratch +0x03 = owner_force(target_city)`
10. `0x0809DA84(0)` -> `0x0809DCCC(1)`
11. 若成功：
   - `0x080A0798(current_force, tribe_code, target_city, 0)`
   - `0x08060BB4(tribe_code, current_force, 3)`
12. 若失败：
   - `0x08060B68(tribe_code, current_force, 5)`

---

## 君主：処分 / 任命 / 放浪 / 委任 / 本国 / 属領

### 13.1 顶层

handler 表 `0x081F7610` 只有 4 条：

- `委任 / 本国 / 属領 family`
- `任命`
- `処分`
- `放浪`

### 13.2 処分

wrapper：`0x08074885`

三子命令：

- 解任
- 解雇
- 没収

### 13.3 任命

wrapper：`0x08073B79`

五职表：

- 軍師
- 侍中
- 将軍
- 太守
- 担当

结构：

- 前四职走 shared handler `0x080735E5`
- `担当` 走独立 handler `0x0807313B`

guard：

- `本国に太守は任命できません`

### 13.4 放浪

- wrapper：`0x08074C79`
- 最终落地核心：`0x08074A48`

- 君主菜单中的放浪直接接到 wandering pipeline
- 不是另一套孤立状态

### 13.5 本国

严格结论：

> 本国 = 当前 force 的 valid head-officer city

证据：

- `0x08072918` 构建 subject-city list 时显式排除 `force_get_valid_head_officer_city()`
- 任命 `太守` 时对 valid head-officer city 直接触发 guard

### 13.6 属領 / 委任

apply helper：`0x080727C8`

- 直轄 <-> 委任 切换
- delegate_type 写入

三条上层流程：

- `0x080729E8`：全属領一括委任型变更
- `0x08072A91`：全属領一括直轄戻し
- `0x08072B10`：单都市直轄 / 委任切替

### 13.7 城市 officer cache

- `city +0x0C`：office-slot/code 2 cached representative officer
- `city +0x0E`：office-slot/code 3 cached representative officer

- `0x08072FB8`：按 mode 2/3 选最佳 officer
- `0x080730C8`：seed 缓存
- `0x08072EF8`：同步 / 去重缓存

---

## 情报

### 14.1 顶层结构

- dispatcher：`0x080C5D38`
- callback：`0x080C5CE4`
- handler 表：`0x081F9670`
- remap 表：`0x081F9684`

五项 exact 标签与 handler 对应：

- `武将` -> `0x080C5B60`
- `領地` -> `0x080C5994`
- `都市` -> `0x080C5390`
- `イベント` -> `0x080C5568`
- `報告` -> `0x080C5A94`

- force-state predicate `0x08061604(current_force)` 会切换 alternate remap
- 因而菜单五项存在 normal/special mapping

### 14.2 viewer 家族

- `0x080C5B60`：officer dossier viewer
- `0x080C5C0C`：dossier subpage chooser
- `0x080C566C`：city -> officer selector + viewer
- `0x080C5390`：city condition / city appearance viewer
- `0x080C5568`：six-event disaster/harvest overlay viewer

六类 overlay 已确认事件名：

- いなご
- 疫病
- 洪水
- 台風
- 豊作
- 凶作

#### 城市信息页图形资源

城市信息页不是只靠普通字符串表。

- `0x080C84D4(city, page_id)`
  - 从 `0x08272380[page_id-1]` 取出一块 `0x2000`-byte 资源
  - 复制到 `0x02030000`
- `0x080C83E8`
  - 把 `0x02030000` 中的 tile 数据重排
  - 使用 scratch `0x02032000`
- `0x080C81CC`
  - 另取 `0x08272380[6] = 0x082712C0`
  - 复制到 `0x02032800`
  - 再做一轮小型 tile 重排 / 文案拼装

> 这些词牌在城市信息页背景图 / tile page 里。

`gba_extract_assets.py` 会按这条加载链导出城市信息页资源：`0x2000` 字节的大页拆成两张游戏显示页，每页按游戏内部 `16×1` 个 `2×4 tiles` 大块直接展开成 `32×4 tiles / 256×32`，文件名带 `page_00/01`，不再把两页合成 `256×64`；小条带资源按对应代码布局保留，PNG/BMP 使用 `0x082723B4` 起的原生 BGR555 palette。

- page 2：
  - 左列 exact 可读为 `肥沃 / 開墾 / 特産`
  - 右列 exact 为 `兵士 / 山賊 / 土木`
- page 3：
  - 图形简写 `弩 / 強 / 連 / 馬 / 衝 / 石`
  - 对应展开为 `弩 / 強弩 / 連弩 / 軍馬 / 衝車 / 発石車`
- page 4：
  - 两个 header：`金収支 / 兵糧収支`
  - 两侧行标签：`現 / 入 / 出`

### 14.3 主界面 L/R 数值跟踪

游戏内主界面可随时用 L/R 切换的“当前城市数值页”，不是另一套独立 viewer。

它直接复用上面这组城市信息页 page 1..4。

- global tracker widget：`0x0202261C`
- 当前观察城市 global：`0x0201069C`
- widget 布局：
  - `+0x00 = current_page_id_u16`
  - `+0x02 = active / dirty flag`
  - `+0x06 = bound_city_id_u8`
- `0x080C8A94(widget, city_id)`：
  - 重绑 `bound_city_id`
  - 置 dirty flag
  - 立即进 `0x080C89EC`
- `0x080C89EC(widget)`：
  - 按 `widget.page_id` 与 `widget.bound_city_id` 刷新当前 page
  - 常态分发目标就是 `0x080C84D4(bound_city, page_id)`
- 主界面 / 地图 special-case caller：
  - `0x08019814`
  - `0x0801A554`
  - `0x0801A596`
- close path：
  - `0x08019DDC`
  - `0x08019F90`
  - 最终落到 `0x080C8A68 / 0x080C8AFC`

- page 1：
  - row 1：`人口 / 開発`
  - row 2：`金 / 治水`
  - row 3：`糧 / 商業`
  - row 4：`民忠 / 技術`
  - getter 顺序：
    - `人口 = 0x080A8484(city) * 100`
    - `金 = 0x080A8564(city)`
    - `糧 = 0x080A8644(city)`
    - `民忠 = 0x080A8FE8(city)`
    - `開発 = 0x080A8A34(city)`
    - `治水 = 0x080A8B58(city)`
    - `商業 = 0x080A8C7C(city)`
    - `技術 = 0x080A8DA0(city)`
- page 2：
  - row 1：`肥沃 / 兵士`
  - row 2：`開墾 / 山賊`
  - row 3：`特産 / 土木`
  - getter 顺序：
    - `肥沃 = 0x080D058C(0x10, city)`
    - `開墾 = 0x080D058C(0x80, city)`
    - `特産 = 0x080D058C(0x40, city)`
    - `兵士 = 0x080A8724(city)`
    - `山賊 = 0x080A9218(city)`
    - `土木 = 0x080A910C(city)`
  - `0x080D058C(selector_mask, city)`：
    - `0x10 / 0x80 / 0x40` 用于城市显示页的 static-city selector family
    - `0x20` 用于 GBA COM 战争源城过滤；它经 `0x0800AA24` 从 city `+0x02` owned-officer 链计数，并由 `0x0800A5CC` 排除 `0x08008E84(officer)` 为真的武将
- page 3：
  - row 1：`弩 / 軍馬`
  - row 2：`強弩 / 衝車`
  - row 3：`連弩 / 発石車`
  - getter 顺序：
    - `弩 = 0x080A9330(city)`
    - `強弩 = 0x080A9410(city)`
    - `連弩 = 0x080A94F0(city)`
    - `軍馬 = 0x080A97C0(city)`
    - `衝車 = 0x080A96C8(city)`
    - `発石車 = 0x080A95D0(city)`
- page 4：
  - 左列：`金収支`
    - `現 = 0x080A8564(city)`
    - `入 = 0x080AB3D4(city)`
    - `出 = 0x080AB640(city)`
  - 右列：`兵糧収支`
    - `現 = 0x080A8644(city)`
    - `入 = 0x080AB540(city)`
    - `出 = 0x080AB754(city)`
  - visible cache 布局：
    - `0x0201C44E + city*0x10 + 0x0 = gold_in`
    - `0x0201C44E + city*0x10 + 0x2 = gold_out`
    - `0x0201C44E + city*0x10 + 0x4 = food_in`
    - `0x0201C44E + city*0x10 + 0x6 = food_out`
  - `gold_in = 0x080AB27C(city)`：

```text
commerce_term = (commerce * 70) // 100 + 60
loyalty_term = (people_loyalty * 70) // 100 + 30
rep_term = 50 if 0x080AA790(city) != 0 else eff_charm(0x080ABD14(city))
city_class = 0x080A8EC4(city)

base =
    (
        (commerce_term + (commerce_term >> 1) * (city_class + 1))
      * ((rep_term >> 1) + loyalty_term)
    ) // 7

rand2 = 0x08070CE4()
if 0x080ABC04(city) == 0:
    if rand2 == 0:
        gold_in = base
    else:
        gold_in = (base * (120 - 20 * (2 - rand2))) // 100
else:
    gold_in = (base * (120 - 20 * rand2)) // 100
```

  - `food_in = 0x080AB43C(city)`：

```text
flood_term = ((flood_control + 50) * 20) // 100
city_class = 0x080A8EC4(city)

base =
    flood_term
  * (development + (development >> 1) * (city_class + 1))

rand2 = 0x08070CE4()
if 0x080ABC04(city) == 0:
    if rand2 == 0:
        food_in = base
    else:
        food_in = (base * (120 - 20 * (2 - rand2))) // 100
else:
    food_in = (base * (120 - 20 * rand2)) // 100
```

  - `gold_out = 0x080AB5A8(city)`：

```text
count_e = 0x080D058C(0x0E, city)
count_1 = 0x080D058C(0x01, city)
soldiers = 0x080A8724(city)

gold_out = min(50000, 150 * count_e + 100 * count_1 + 3 * soldiers)
```

  - `food_out = 0x080AB6A8(city)`：

```text
count_e = 0x080D058C(0x0E, city)
count_1 = 0x080D058C(0x01, city)
soldiers = 0x080A8724(city)

food_out = min(
    50000,
    min(50000, 250 * count_e) + 150 * count_1 + 4 * soldiers,
)
```

  - renderer 会在打印 `入 / 出` 前比较 `入 >= 出`，并通过 `0x0802179C(2 or 3)` 选择对应 presenter style。

### 14.4 城市筛选器家族

- `0x080AC238`
- `0x080AC2CC`
- `0x080AC090`

`0x080AC090` 已确认多个 mode bit 语义，包括：

- 同势力
- 异势力
- 若干城市状态/旗标判定
- `0x80` shortcut success

### 14.5 两条城市情报路线

- `0x080C5994`：`領地` 路线，same-owner city route -> city officer viewer
- `0x080C5A94`：`報告` 路线，broad target-city intelligence route

其中 `0x080C5A94` 会读取 `force×city report / infiltration byte table`，再过可见性 gate。

> 每势力 × 城市的“报告等级 / 情报渗透程度”byte 表

它同时服务于：

- 【情报】里的 `報告`
- 【计略】里的当地内应 / 潜入支援值计算

---

## 助言 / 訪問

### 15.1 助言

> 助言没有“9 个玩家可见 topic 标签”的子菜单。

真实结构：

- wrapper：`0x080A80E4`
- primary selector：`0x080A7D8C`
- fallback selector：`0x080A7CF4`
- primary validators：`0x081F86E4[0..8]`
- primary message ids：`0x081F8708[0..8]`
- fallback family：`0x081F86C8[...]` + `0x081F8708[9..15]`

本质：

- 按条件选一条 advice 文本直接显示
- 不存在 9 项 topic 供玩家选择

### 15.2 訪問

8 个 mode 与 NPC 一一绑定：

- `0`：華佗
- `1`：司馬徽
- `2`：許子将
- `3`：干吉
- `4`：左慈
- `5`：管輅
- `6`：普浄
- `7`：馬鈞

handler 表 `0x081F8690` 已确定。

### 15.3 item / aid family

已最终区分：

- mode 0（華佗）→ `青嚢書`
- mode 3（干吉）→ `太平清領道`
- mode 4（左慈）→ `遁甲天書三巻`

额外 family：

- mode 1/2：ability-grant
- mode 5/6：longevity
- mode 7：technology boost

---

---
- Part IV: 界面与系统外围

## 标题 / 新游戏设置 / 新武将注册 / START / SELECT / 主菜单地图

### 16.1 标题画面顶层菜单

- `新しくゲームを始める`
- `データをロードする`
- `新武将を登録する`

- 新游戏
- 读档
- 进入注册武将 / 新君主 editor

此外，`0x08089F90..0x0808A01C` 这段会直接消费 `0x080F0B40 = シナリオを選択して下さい`，并按 `0..5` 枚举 6 个剧本；它可以作为：

> title -> new game -> scenario chooser

### 16.2 新游戏设置

summary / prompt 家族：

- `シナリオを選択して下さい`
- `シナリオ:%s`
- `選択君主:`
- `戦争　:%s`
- `モード :%s`
- `登録武将:%s`
- `レベル :%s`
- `すべてよろしいですか？`
- `それでは\nゲームスタートです`

- `戦争`：
  - `見る`
  - `見ない`
- `モード`：
  - `通常`
  - `仮想`
- `登録武将`：
  - `登場する`
  - `登場しない`
- `レベル`：
  - `通常`
  - `上級`

> `通常 / 仮想`

来建模，而不是强行写成另一套未见词牌。

- `新君主を選んで下さい`

说明新游戏侧确实存在“从已注册新君主中选一位带入开局”的显式路径。

### 16.3 新武将 / 新君主注册

`0x081F80A0` 是注册菜单的字符串 / handler table 锚点。前四项可见标签 exact 为：

- `新君主`
- `一般武将`
- `新規登録`
- `内容変更`

表后还直接挂着 Thumb handler：

- `0x08090851`
- `0x0809091D`
- `0x08090B1D`
- `0x08090BB1`
- `0x08090CC1`
- `0x08090D19`

目前已经能 exact 读出的 editor / validator public surface 包括：

- 创建 / 修正：
  - `新君主を作成します`
  - `新武将を作成します`
  - `新君主作成を\n中止します`
  - `新君主修正を\n中止します`
  - `新武将作成を\n中止します`
  - `新武将修正を\n中止します`
- 保存 / 清空：
  - `武将データのセーブが\n終了しました`
  - `武将データの入力^変更が\nありました`
  - `セーブして`
  - `新武将データのクリア`
  - `する / しない`
- 年龄输入：
  - 新君主：`年齢を入力%s(20-49)`
  - 新武将：`年齢を入力%s(1-49)`
- 头像选择：
  - `顔を選択して下さい(ＬＲ切替)`
  - `その顔は既に選択されています`
- 父子关系：
  - `親子関係を結びますか？`
  - `どちらと関係を結びますか？`
  - `親と子を同時に\n選択は出来ません`
  - `血縁者が多すぎます\n親子関係設定は行な%s`
  - `年齢差に問題があります\n親子関係設定は行な%s`
  - `親となる%sは登録されて%s`
- 新君主附带配下选择：
  - `子供の%sを\n配下武将にします`
  - `%s人まで選択できます`
  - `%sはまだ未成年なので\n配下武将に出来ません`
- 人数上限：
  - `新君主は８人までです`
  - `新武将は%d人までです`
  - `新君主は１人も\n登録されて%s`
  - `新武将は１人も\n登録されて%s`

- editable custom/new profile 的索引范围是 `462..569`（`108` 槽）
- `profile +0x1C` 三个 hidden-trait code slot 的 setter 只写这段 custom bank
- `0x080807AC` 会把 existing officer 投影到 primary custom work buffer
- `0x08081280 / 0x080826F8` 会在 custom work buffer 中 seed 新 profile 的 hidden-trait family

> custom profile editor + registration frontend

而且这套 registration data 不是“只活在 RAM 的 editor 临时页”。结合 secondary SRAM trace，现在已经可以把它接到一条更完整的持久化链上：

- persistent payload 的第一段 `0x02019A74..0x0201A9A3`，正好就是 `profile bank` 里 editable custom slice `idx 462..569`
- 对应的 custom officer runtime id 也已闭合成 `293..400`
  - `293..300` = `新君主` 8 槽
  - `301..400` = `新武将` 100 槽
- 也就是说，start-time 的 `登録武将を登場させますか？` 并不是一颗抽象 toggle；它真正控制的是这套 **已从 secondary SRAM 载入的 registered-officer bank** 是否被带进新开局

同时，新游戏配置页里的：

- `登録武将を登場させますか？`

#### registered-officer work-object 结构

### `0x0201BDBC / 0x0201BDD0 / 0x0201BDF4 / 0x0201BE08` 四联 work-object 结构闭合

- `0x0201BDBC`, size `0x14`
  - **primary runtime-A registration edit buffer**
- `0x0201BDD0`, size `0x24`
  - **primary profile registration edit buffer**
- `0x0201BDF4`, size `0x14`
  - **mirror runtime-A registration edit buffer**
- `0x0201BE08`, size `0x24`
  - **mirror profile registration edit buffer**

- `0x0201BDD0 - 0x0201BDBC = 0x14`
- `0x0201BDF4 - 0x0201BDD0 = 0x24`
- `0x0201BE08 - 0x0201BDF4 = 0x14`
- `0x0201BE2C - 0x0201BE08 = 0x24`

### `0x08008D28 / 0x08008D58 / 0x08008D80 / 0x08008DB4 / 0x08008E3C` hidden-trait accessor family

因此 helper family 的方向需要整体翻转成下面这样：

- `0x08008D28(src_small_buf, _, officer_id)`
  - 调 `0x080067C4(officer_id)` 取 runtime-A pointer
  - 再走 `0x0806AF2C(src_small_buf, runtimeA_ptr, 0x14)`
  - 即 **commit small runtime-A edit buffer into officer runtime-A**
- `0x08008D58(officer_id, dst_small_buf, _)`
  - 调 `0x080067C4(officer_id)` 取 runtime-A pointer
  - 再走 `0x0806AF2C(runtimeA_ptr, dst_small_buf, 0x14)`
  - 即 **load officer runtime-A slice into small edit buffer**
- `0x08008D80(_, src_big_buf, officer_id)`
  - 调 `0x080066DC(officer_id)` 取 profile pointer
  - 再走 `0x0806AF2C(src_big_buf, profile_ptr, 0x24)`
  - 即 **commit big profile edit buffer into officer profile**
- `0x08008DB4(officer_id, _, dst_big_buf)`
  - 调 `0x080066DC(officer_id)` 取 profile pointer
  - 再走 `0x0806AF2C(profile_ptr, dst_big_buf, 0x24)`
  - 即 **load officer profile slice into big edit buffer**
- `0x08008E3C(officer_id, profile_index)`
  - exact setter：`runtime-A(officer_id)[+0x12] = profile_index`

- `0x0201BDBC / 0x0201BDF4` = **small runtime-A edit buffers**
- `0x0201BDD0 / 0x0201BE08` = **big profile edit buffers**

而 create / correction / clear path 里真正的读写方向，也都因此完全顺了。

### `0x08084404()`: blank current+mirror work-object initializer

这颗函数只有一个 direct caller：`0x0807F350`。它对四块 work-object 的默认值现在都已 exact。

对两块 `0x14` small buffer（`0x0201BDBC / 0x0201BDF4`）：

- `+0x00 = 0xFFFF`
- `+0x04 = 0`
- `+0x08 = 0x64`
- `+0x09 = 0`
- `+0x0A = 0xFF`
- `+0x0C = 0`
- `+0x10 = 0`
- `+0x12 = 0xFFFF`

对两块 `0x24` big buffer（`0x0201BDD0 / 0x0201BE08`）：

- `+0x00 = 0`
- `+0x09 = 0`
- `+0x14 = 0xFFFF`
- `+0x16 = 0xFFFF`
- `+0x18 = 0`
- `+0x19 = 0`
- `+0x1A = 0`
- `+0x1C = 0`
- `+0x1E = 0`
- `+0x1F = 0`
- `+0x20 = 0`
- `+0x21 = 0`
- `+0x22 = 0`

因此这颗函数现在可以稳写成：

> **blank current+mirror registration work-object initializer**

### registration frontend 关键路径

#### 4.1 `0x08082100..0x080821E0`：工程别名 = registered `新君主` generation/append path

- 先走已有的生成器 / hidden-trait builder
- 然后：
  - `0x0802176 -> 0x08008D28`：把目标 officer runtime-A 复制到 `0x0201BDBC`
  - `0x080218C -> 0x08008E3C`：写 `runtime-A(officer)[+0x12] = officer_id + 0xA9`
  - `0x0802198 -> 0x08008D80`：把目标 profile 复制到 `0x0201BDD0`
- 再把 `0x0201BE2C` 加一
- 并把 `0x0201BE2E` 置成 frontend state byte 的某个 create-side code

> **registered `新君主` generation/append path over primary edit buffers**

#### 4.2 `0x080823E2..0x0808246E`：apply current primary work-object into selected registered slot

- `target_officer_id = 0x0124 + slot_byte`，也就是 `293..` 那批 registered officer id
- 然后顺序是：
  - `0x080823FC -> 0x08008DB4`：把 `0x0201BDD0` 写回 officer profile
  - `0x08082408 -> 0x08008D58`：把 `0x0201BDBC` 写回 officer runtime-A
  - 再做若干 post-commit derive / UI state writeback

因此这颗现在可以直接落成：

> **commit current primary registration work-object into selected registered-officer slot**

#### 4.3 `0x08082672..0x080826D4`：reload current selected registered officer into primary work-object

- 取 `0x0201BE3C` 当前 halfword 作为 selected registered-officer id / slot-resolved officer id
- `0x08082694 -> 0x08008D28`：reload runtime-A 到 `0x0201BDBC`
- `0x080826A0 -> 0x08008D80`：reload profile 到 `0x0201BDD0`

> **reload current selected registered officer into primary edit buffers**

### `0x0201BE2E`: registration frontend state/action byte

当前直接观察到的写值至少包括：

- `0`
- `1`
- `2`
- `4`
- `5`
- `6`
- `0x0B`
- `0x0C`
- `0x0E`

而且 `0x0808492C..0x08084B46` 一整段会把它当成 frontend state/action byte 参与 switch/dispatch，而不是只当 boolean dirty 位。

> **registration frontend state/action byte**

### `0x0808458C()`

这颗函数仍然只有一个 direct caller：`0x08089CE8`。

- 它开头会把 current/mirror 两对 work-object 全部 reset 到 blank default
- 调 `0x0808428C()` 恢复 / rebind registered custom officers
- 然后对 `293..400` 这批 registered officer 做 profile-binding / slice sync
- 后面还会落到 `0x080751AC()`，也就是 secondary registered-officer bank commit family

因此它现在最稳的工程读法是：

> **title-side registered-officer root/init + bank-sync dispatcher**

#### registration root menu and correction flows

核心新增结论：

- `0x080848F8..0x08084BB6` 现在可稳写成
  **title-side registered-officer main-menu root over explicit save / 新君主作成 / 新君主修正 / 新武将作成 / 新武将修正 / exit-back**
- `0x08084318()` 现在是
  **explicit registered-officer bank save-all path**,
  其 exact flow 是：
  - 全 108 槽 `0x08007210(id, 7)` pre-pass
  - `0x080751AC()` commit registered-officer bank
  - 全 108 槽 `0x08007210(id, 4)` post-pass
  - `武将データのセーブが\n終了しました`
- `0x080843BC()` 现在是
  **dirty-on-exit save prompt**，会显示
  `武将データの入力^変更が\nありました`，并询问 `セーブして`。
- `0x0201BE3A` 已可 exact：
  - `1 = 新君主`
  - `0 = 新武将`
- `0x08082388()` 已闭到
  **registered 新君主 correction/edit flow**：
  - selected slot -> officer id `293..300`
  - commit current primary work-object into selected slot
  - 写 `0x0201BE3C = selected_id`
  - 写 `0x0201BE38 = 1`, `0x0201BE42 = 1`
  - 7-way correction submenu
  - cancel item 直显 `新君主修正を\n中止します`
  - common cancel tail 会在确认后 reload selected officer back into primary edit buffers
- `0x08083D4C()` 已闭到
  **registered 新武将 correction/edit flow**：
  - selected slot -> officer id `301..400`
  - commit current primary work-object into selected slot
  - 写 `0x0201BE3C = selected_id`
  - 写 `0x0201BE38 = 1`, `0x0201BE42 = 1`
  - 7-way correction submenu
  - cancel item 直显 `新武将修正を\n中止します`
  - common cancel tail 同样是 reload selected officer back into primary edit buffers
- `0x0201BE38 / 0x0201BE42` 这对 halfword 还不能最终拆名，但 create/correction 分层已 exact：
  - create entry = `0 / 0`
  - correction entry = `1 / 1`

`GBA_REGISTRATION_ROOT_MENU_AND_CORRECTION_FLOWS_2026-03-14.md`

#### registration 年龄 / 性别 frontend

对相关 global 的边界如下：

### `0x0201BE40`

> **current registration public-age byte**

- `0x08081F98()` 使用 public prompt
  `年齢を入力%s(20-49)`
  也就是 `新君主` 年龄输入 chooser。
- `0x0808397C()` 使用 public prompt
  `年齢を入力%s(1-49)`
  也就是 `新武将` 年龄输入 chooser。
- 这两颗 chooser 在确认后都会把玩家输入的 **public age** 写到 `0x0201BE40`。
- 同时它们还会把 profile side 的 byte 编成：
  `profile[0x19] = 0x59 - public_age`

因此现在已经可以稳定写成：

- `0x0201BE40 = current registration public age`
- `0x0201BDD0[0x19] = age-encoding byte = 0x59 - public_age`

### `0x08080760()`: age encoding

> **rebuild current registration public-age byte from profile age encoding,
> and derive coarse age band**

它会从 `profile[0x19]` 反推出：

```text
0x0201BE40 = 0x59 - profile[0x19]
```

同时还会按 public age 落一个三段式 coarse band：

- `<= 29`
- `30..39`
- `>= 40`

> **public age <-> profile encoded age byte**

### `0x0201BE44`

> **current registration male flag**
>
> - `1 = 男性`
> - `0 = 女性`

- `0x081F7BF4` 是一张 4-entry public string table：
  - `0x080EED7C = 男性`
  - `0x080EED84 = 女性`
  - `0x080EEE24 = 君主`
  - `0x080EEE2C = 武将`
- `0x08080278(index)` 会从这张 table 中取一项并做 label render。
- registration summary redraw 一带（当前 caller-side 证据最强的是 `0x0808048C` 附近）会按 `0x0201BE44` 分支：
  - `!= 0` -> render `男性`
  - `== 0` -> render `女性`

### `0x08008944 / 0x08008978` 的关系也进一步收紧了

- `0x08008944(officer_id)`：
  - resolve officer runtime object
  - 读 `+0x1C` halfword
  - 测 bit `0x1000`
- `0x08008978(officer_id)`：
  - exact inverse boolean wrapper over `0x08008944`

结合 correction-entry path：

- `0x0808241A..0x08082446`
- `0x08083E1C..0x08083E46`

可以稳定看到：

```text
0x0201BE44 = 0x08008978(selected_id)
```

再结合 summary redraw 的 `男性 / 女性` 分支，

- `0x08008944 = is_female_flag_set`（工程别名）
- `0x08008978 = is_male_flag`
- `0x0201BE44 = current registration male flag`

### `0x08080278()`

工程别名：

> **shared registration/public label renderer over**
> `男性 / 女性 / 君主 / 武将`

因为它直接索引 `0x081F7BF4` 这张 4-entry table，
而这张表正好构成 registration summary / correction shell 里
最稳定的一组 public facet labels。

### `0x0201BE36 / 0x0201BE38 / 0x0201BE42`

这三颗目前还不能 final 命名。

- 在 native code 侧，当前直接观察到的 xref 仍然主要是 **write-side entry writes**
- 而且它们同时还出现在 registration frontend 的 **data-driven descriptor blocks** 里，
  典型就是：
  - `0x080EEF80` 一带
  - `0x080EF2BC` 一带

而更像是：

> **frontend entry-mode / selector halfwords consumed indirectly by generic UI/script runner**

#### registration create flows and summary redraw

- `新君主作成`
- `新武将作成`
- registration summary redraw
- 以及 `0x0201BE36` 这颗一直悬着的 frontend state

现在这几块都已经不只是 caller-side 归纳，而是能按 native flow 直接复刻。

### `0x0808206C()` registered `新君主作成 / append` flow

开头直接做：

```text
selected_id = 293 + registered_ruler_count
0x0201BE3C = selected_id
0x0201BE38 = 0
0x0201BE36 = 0
0x0201BE42 = 0
0x0201BE3A = 1   # 新君主
```

随后显示：

- `新君主を作成します`

并进入 create-side 7-way submenu shell。

```text
0x08008D28(0x0201BDBC, selected_id)      # copy runtime-A slice into primary small edit buffer
0x08008E3C(selected_id, selected_id+0xA9) # runtime-A[+0x12] = profile_index
0x08008D80(0x0201BDD0, selected_id)      # copy profile slice into primary big edit buffer
0x0201BE2E = 1
0x0201BE2C++
```

工程别名：

> **registered `新君主作成 / append` flow over primary edit buffers**

- `新君主作成を\n中止します`

### `0x08083A28()` registered `新武将作成 / append` flow

它和 `新君主作成` 的外壳同构，但 selected id 的计算改成：

```text
selected_id = 301 + registered_officer_count
0x0201BE3C = selected_id
0x0201BE38 = 0
0x0201BE42 = 0
0x0201BE36 = 0
0x0201BE3A = 0   # 新武将
```

随后显示：

- `新武将を作成します`

并进入对应的 create-side 7-way submenu。

```text
0x08008D28(0x0201BDBC, selected_id)
0x08008E3C(selected_id, selected_id+0xA9)
0x08008D80(0x0201BDD0, selected_id)
0x0201BE2E = 0x0B
0x0201BE2D++
```

工程别名：

> **registered `新武将作成 / append` flow over primary edit buffers**

对应 create cancel public text：

- `新武将作成を\n中止します`

### `0x0808048C()`：summary redraw

```text
render age from 0x0201BE40                  -> 0x080802F0
render gender from 0x0201BE44              -> 0x08080278(男性/女性)
render profile public bytes [0x1E..0x22]   -> repeated 0x080B3AF4
render selected officer identity/name      -> 0x08080248(0x0201BE3C)
render class facet from 0x0201BE3A         -> 0x08080170 / 0x0808007C -> 0x080B2AC0
```

其中最关键的 class branch 现在也已经硬了：

- `0x0201BE3A != 0` -> `君主`
- `0x0201BE3A == 0` -> `武将`

工程别名：

> **registration summary redraw over age / gender / profile public bytes / selected-id name / class label**

### `0x0201BE36`

- `0x08082E94()` 会显式写
  `0x0201BE36 = 1`

- `能力値を決定%s`
- `これで`

再结合两条 create-entry flow 在进入 create shell 前都会写：

- `0x0201BE36 = 0`

> **`0x0201BE36 = current registration ability-decision / stat-allocation frontend state halfword`**

`0x0201BE36` 的边界如下：

- 它不是 create/correction class byte（那是 `0x0201BE3A`）
- 它不是 selected id（那是 `0x0201BE3C`）

它更像是：

- create/correction 前端内部某个 **能力决定 / 参数分配** 子状态

更细粒度的公开名牌仍待 descriptor runner 层证据。

### `0x0201BE38 / 0x0201BE42`

create flow 现在已经可以稳定看到：

- `0x0201BE38 = 0`
- `0x0201BE42 = 0`

而 correction flow 则仍保持：

- `0x0201BE38 = 1`
- `0x0201BE42 = 1`

所以它们目前仍最像一对：

> **frontend entry-mode / correction-context paired halfwords**

更细粒度命名未定。

### registration root/init + hidden clear-data hotkey

### `0x0808458C()`

工程别名：

> **title-side registered-officer root/init + hidden clear-data hotkey dispatcher**

它的主流程现在可以直接写成：

```text
# blank-init current/mirror work-objects
inline reset 0x0201BDBC / 0x0201BDD0 / 0x0201BDF4 / 0x0201BE08
# 与 0x08084404() 的 default layout 对齐

# save current text object position and move it
saved_text_x = 0x080B3CA4(0x0201CE48)
saved_text_y = 0x080B3C78(0x0201CE48)
0x080B29A8(0x0201CE48, 45, 97)

# restore registered custom officers from persistent bank
if 0x0808428C() == 0:
    return

# rebind all 108 registered officer ids to custom profile indices
for idx in 0..107:
    officer_id    = 293 + idx
    profile_index = 462 + idx
    0x08008E3C(officer_id, profile_index)

# hidden clear-data hotkey gate
if 0x080010CC(2, 0, 0) == 0x0300:
    # raw L|R
    if 0x0808A8A0("新武将データのクリア", "する", "しない", 0) == 0:
        for officer_id in 293..400:
            0x0201BDBC[0x12] = officer_id
            0x08008D28(0x0201BDBC, ?, officer_id)   # commit blank small buffer -> runtime-A
            0x08008D80(?, 0x0201BDD0, officer_id)   # commit blank big buffer  -> profile
        0x080751AC()                                # commit secondary registered-officer bank
        return

# recount occupied registered slots
0x0201BE2C = 0
0x0201BE2D = 0
for officer_id in 293..400:
    charm = 0x08006C38(officer_id)   # exact = 0x08006728(officer_id)[+0x22]
    if 1 <= charm <= 100:
        if officer_id <= 300:
            0x0201BE2C++
        else:
            0x0201BE2D++

# 6-way root chooser + jump-table dispatch
case = 0x080906F0(...)
switch case:
    0: 0x08084318(); 0x0201BE2E = 0
    1: if 0x0201BE2C == *(u8*)0x081F7BE8: show "新君主は８人までです"
       else: 0x0808206C()
    2: if 0x0201BE2C == 0: show "新君主は１人も\n登録されて%s" + "いません"
       else: 0x08082388()
    3: if 0x0201BE2D == *(u8*)0x081F7BE9: show "新武将は%d人までです"
       else: 0x08083A28()
    4: if 0x0201BE2D == 0: show "新武将は１人も\n登録されて%s" + "いません"
       else: 0x08083D4C()
    5/back:
       0x080840D8()
       if 0x0201BE2E != 0:
           0x080843BC()
       for officer_id in 293..400:
           0x08007210(officer_id, 7)
       0x080B29A8(0x0201CE48, saved_text_x, saved_text_y)
       return
```

### `0x08006C38(officer_id)` exact source

现在它已经能稳定写成：

> **`0x08006C38(officer_id) = 0x08006728(officer_id)[+0x22]`**

`0x08006728(officer_id)` 对应：

> **profile pointer resolver over ROM/static bank + custom profile bank**

结合已知 profile layout：

- `profile +0x22 = 魅力`

> **用 registered officer 的 profile `魅力` byte (`1..100`) 当 occupied predicate 来重数 `新君主 / 新武将` 槽位。**

### `新武将データのクリア` exact hidden subflow

- `新武将データのクリア`
- `する / しない`

- root/init 阶段先读 `0x080010CC(2,0,0)`
- 命中 raw event `0x0300` 才进入 clear prompt

```text
for officer_id in 293..400:
    commit blank small runtime-A edit buffer into runtime-A(officer)
    commit blank big profile edit buffer  into profile(officer)
0x080751AC()
```

> **registered-officer bank full clear + immediate secondary-bank commit**

### registration 相关补充结论

- title-side root/init
- occupied-slot recount exact predicate
- hidden clear-data hotkey
- explicit save-all case
- exit/back common tail

- `0x0201BE36 / 0x0201BE38 / 0x0201BE42` 的最后 naming
- correction/create submenu descriptor archaeology
- 全工程最后一层零散 label 收尾

#### registration descriptor 与 gender/face/relation submenu

- `0x08080B98`
- `0x08082DA8`
- `0x08082A80`
- 以及 `0x0201BE38 / 0x0201BE42` 这对半 word 在 code-side / descriptor-side 的真实边界

> **`0x08080B98` 不是 generic chooser / template picker，**
> **而是 shared registration gender chooser。**

### `0x08080B98()`

> **shared registration gender chooser with family-specific gender-cap validator**

证据链已经闭了：

- 直挂 public text：
  - `0x080EEE78 = 性別を入力%s`
  - `0x080EEE88 = 性別を入力して下さい`
- chooser result 只接受两项：
  - `choice = 0 -> 0x0201BE44 = 1`
  - `choice = 1 -> 0x0201BE44 = 0`
  - `0x0201BE44 = current registration male flag`
  - `1 = 男性`
  - `0 = 女性`
  完整对上。
- 选择后不会直接结束，而会按 family flag 落到两颗 validator：
  - `0x08080950(BE44, selected_id)`：`新君主` family
  - `0x08080A64(BE44, selected_id)`：`新武将` family

```text
show 性別 input chooser

choice 0 -> BE44 = 1  # 男性
choice 1 -> BE44 = 0  # 女性

if family_flag != 0:
    ok = 0x08080950(BE44, selected_id)   # 293..300 family
else:
    ok = 0x08080A64(BE44, selected_id)   # 301..400 family

if ok == 0:
    retry
else:
    return current gender-index
```

### `0x08080950 / 0x08080A64`

- `0x08080950` =
  **registered 新君主 family gender-cap validator**
- `0x08080A64` =
  **registered 新武将 family gender-cap validator**

共同边界：

- 都会扫描对应 registered slot family
- correction path 会排除 current selected id
- occupied predicate 仍是 `0x08006C38(id) != 0`
- 并按 `0x08008944(id)`（female bit test）分出 male/female 计数

更关键的是，这两颗失败时都直显：

- `0x080EEE48 = 性別の変更はできません`

- `新君主` family（`293..300`）：
  - chosen male / female 两边都要满足 `count <= 5`
- `新武将` family（`301..400`）：
  - total occupied 要满足 `male_count + female_count <= 0x63`
  - chosen male 要满足 `male_count <= 0x45`
  - chosen female 要满足 `female_count <= 0x1D`

这些阈值已经可按 native flow 直接实现。

### `0x08082DA8()` exact wrapper

> **shared registered-officer face chooser wrapper**

这颗函数的 caller-side / string-side 证据现在已经足够硬：

- current registration male flag `0x0201BE44` 会直接决定 mode：
  - `BE44 != 0 -> mode = 2`
  - `BE44 == 0 -> mode = 3`
- 然后调：
  - `0x0808FE3C(mode, ...)`
- 成功返回的 halfword 会被直接写入：
  - `0x0201BDD0[0x14]`

- `0x080F2470 = 顔を選択して下さい(ＬＲ切替)`
- `0x080F2490 = その顔は既に選択されています`

它们的 xref 分别稳定落在：

- `0x0808FF44`
- `0x08090370`

也就是 `0x0808FE3C` 下面那串 face-selection family 内。

而应直接实现为：

> **按当前性别选择男/女脸谱族，再把结果提交到 profile edit buffer 的 face byte/halfword wrapper**

### `0x08082A80()`

> **shared registered-officer blood-relation / parent-child relation editor**

- `0x080EF1A4 = 親子関係を結びますか？`
- `0x080EF1BC = どちらと関係を結びますか？`

它们的 code xref 直接就在：

- `0x08082B1C`
- `0x08082B24`

所以 `0x08082A80()` 现在已经不是 caller-side 猜测，

- `0x080F02D8 = 子供の%sを\n配下武将にします`
- `0x080F02F4 = %s人まで選択できます`
- `0x080F030C = %sはまだ未成年なので\n配下武将に出来ません`

它们分别 xref 到：

- `0x080878C8`
- `0x080879C0`
- `0x08087A5C`

这说明 `0x08082A80()` 下面那条 relation family
还继续连到了 **child -> retainer selection / eligibility** 子流程。

所以这颗函数目前最稳的工程写法应该升级成：

> **shared registered-officer blood-relation editor, with child-retainer eligibility/selection subflow downstream**

### `新武将作成` 的 pre-submenu boot sequence 完全排顺

```text
0x08083A28()  # registered 新武将作成 / append

selected_id = 301 + 0x0201BE2D
BE3C = selected_id
BE38 = 0
BE42 = 0
BE36 = 0
BE3A = 0   # 新武将

show 新武将を作成します

# pre-submenu boot sequence
0x08080D30()                              # 名前を入力%s
0x08080CE4()                              # 読み仮名を入力%s
age_band   = 0x0808397C()                 # 年齢を入力%s(1-49)
gender_idx = 0x08080B98(0, 0xFFFF, selected_id)
0x08082E94(gender_idx, age_band)          # full interactive officer ability allocator
0x08082DA8(0x0201BE2D, 1)                 # face chooser
0x08082A80(0x0201BE2D)                    # 親子 / 血縁 relation editor
0x080826F8(gender_idx)
confirm with すべて
```

### `新武将修正`：7-way correction submenu

- case 0:
  - `0x08080D30()` = `名前を入力%s`
  - `0x08080CE4()` = `読み仮名を入力%s`
  - `0x0201BE2E = 0x0C`
  - `0x080826F8(current_gender_idx)`
  - = **name/kana re-entry + hidden-field reseed case**
- case 1:
  - `0x080813F4(selected_id)` gate
  - `0x0808397C()` age input
  - `0x08082A80(...)`
  - `0x0201BE2E = 0x0E`
  - = **age change path with relation re-entry**
- case 2:
  - `0x08080B98(0, current_gender_idx, selected_id)`
  - `0x080807AC(gender_idx, selected_id)`
  - `0x08082DA8(..., 1)`
  - `0x08082A80(...)`
  - `0x0201BE2E = 0x0F`
  - = **gender change path + face chooser + relation editor**
- case 3:
  - `0x08082E94(current_gender_idx, age_band)`
  - `0x0201BE2E = 0x10`
  - = **rerun full seeded 5-stat officer ability allocator**
- case 4:
  - `0x080813F4(selected_id)` gate
  - `0x08082DA8(..., 0)`
  - `0x0201BE2E = 0x11`
  - = **face-only correction**
- case 5:
  - `0x080813F4(selected_id)` gate
  - `0x08082A80(...)`
  - `0x0201BE2E = 0x12`
  - = **relation-only correction**
- case 6:
  - cancel prompt
  - `0x080EF30C = 新武将修正を\n中止します`

未定项：

- case 3 对应的公开菜单词牌未定

### `0x0201BE38 / 0x0201BE42` 几乎纯属 descriptor-consumed frontend fields

#### `0x0201BE38`
code-side hits 只有：

- `0x080820D0`
- `0x080824D8`
- `0x08083A9C`
- `0x08083EC4`

descriptor/data hits 则是：

- `0x080EF028`
- `0x080EF0A4`
- `0x080EF2C8`
- `0x080EF358`

#### `0x0201BE42`
code-side hits 只有：

- `0x080820D8`
- `0x080824DC`
- `0x08083AA0`
- `0x08083EC8`

descriptor/data hits 则是：

- `0x080EF030`
- `0x080EF0A8`
- `0x080EF2CC`
- `0x080EF35C`

- code-side 它们只在四条 create/correction entry 上被写
- 真正的消费几乎都在 descriptor blocks / generic UI runner 那边

> **它们对应 registration frontend 的 descriptor-consumed mode / selector fields。**

individual offset-name 仍待 descriptor runner 层证据；

### Registration Ability-Editor / Hidden-Field Seed

### `0x080813F4(selected_id)`：relation-clear confirm gate

这颗函数的 direct public text 直挂：

- `0x080EEEFC = 血縁関係がすべて解除されます`

完整行为现在可以直接写成：

```text
0x080813F4(selected_id)

show "血縁関係がすべて解除されます"

if confirm == no:
    return 0

0x0807FB74(selected_id)      # clear all current blood-relation links for this registered officer
0x080B25F0(0x0201CE48, 7, 0, 4)
0x0807FE8C(0xFFFF)
return 1
```

所以 `新武将修正 / 新君主修正` 里那些先过 `0x080813F4(selected_id)` 的 age / face / relation path，
现在应直接读成：

> **shared blood-relation clear-all confirm prerequisite**

不再是 generic 未命名 guard。

### `0x0201BE36` : ability-point editor active flag

`0x08082E94()` 开头直接：

```text
0x0201BE36 = 1
```

而成功 commit 之后又直接：

```text
0x0201BE36 = 0
```

所以这颗 halfword 现在最稳的精确名已经可以升级成：

> **`0x0201BE36 = current registration ability-point editor active flag`**

而只是是否还要再压到更短的单词牌。

### `0x08082E94(gender_idx, age_band)` interactive 5-stat point-allocation editor

- `能力値を決定%s`
- `これで`

#### 3.1 初始化阶段

函数会在 stack 上准备：

- `u16 current_stats[5]`
- `u16 baseline_stats[5]`
- `u16 selected_stat_idx` 的镜像/临时变量
- `u16 remaining_points`
- `u16 initial_point_pool`
- `u16 current_total`

初始化过程：

```text
remaining_points = 70

0x0806AB30(0x0201BDD0, "主人公") 返回 nonzero 时，point pool 额外 +29。该 helper 的更细命名未定。
if 0x0806AB30(0x0201BDD0, 0x080EEED4 /* "主人公" */) != 0:
    remaining_points += 29       # 70 -> 99

initial_point_pool = remaining_points
BE36 = 1
```

#### 3.2 5 项能力 seed / reroll 阶段

函数会先不断 reroll 五项值，直到总和落在固定窗口内：

```text
do:
    current_total = 0
    for i in 0..4:
        value = 10 + rand_u16_mod(61)   # 10..70
        current_stats[i]  = value
        baseline_stats[i] = value
        current_total    += value
while current_total <= 249 or current_total > 300
```

也就是说，`0x08082E94` 不是直接从零开始空表分配，
而是：

> **先生成五项 seed 值，要求总和在 `250..300` 之间，再进入手工 point-allocation editor。**

#### 3.3 editor 内部的真实状态

这颗函数内部当前已能稳认出两颗关键 state：

- `0x0201BE32 = current selected stat index (0..4, wrap)`
- `0x0201BE30 = fixed editor-side cursor/layout field`

#### 3.4 输入分支 exact

结合 `0x080010CC` 返回值和原生 GBA key mask，这颗 editor 的真实操作现在已能按行为写成：

```text
UP(0x40):
    selected_stat_idx = (selected_stat_idx == 0 ? 4 : selected_stat_idx - 1)

DOWN(0x80):
    selected_stat_idx = (selected_stat_idx == 4 ? 0 : selected_stat_idx + 1)

A(0x0001):
    if remaining_points != 0 and current_stats[idx] != 99:
        remaining_points -= 1
        current_stats[idx] += 1

B(0x0002):
    if remaining_points < initial_point_pool and current_stats[idx] != baseline_stats[idx]:
        remaining_points += 1
        current_stats[idx] -= 1

R(0x0100):
    if remaining_points > 9 and current_stats[idx] <= 89:
        remaining_points -= 10
        current_stats[idx] += 10

L(0x0200):
    if remaining_points + 10 <= initial_point_pool and current_stats[idx] - 10 >= baseline_stats[idx]:
        remaining_points += 10
        current_stats[idx] -= 10
```

这里最重要的新边界是：

- 单步减点不能跌破 `baseline_stats[idx]`
- 十步减点同样不能跌破 `baseline_stats[idx]`
- 加点上限是 `99`

> **对一组 seed 能力做 capped redistribution**

#### 3.5 commit 条件 / apply tail

只有当：

```text
remaining_points == 0
```

而且 `これで` 确认通过，函数才会真正 commit。

commit 时会把五项结果逐字节写回：

```text
0x0201BDD0[0x1E] = current_stats[0]
0x0201BDD0[0x1F] = current_stats[1]
0x0201BDD0[0x20] = current_stats[2]
0x0201BDD0[0x21] = current_stats[3]
0x0201BDD0[0x22] = current_stats[4]
0x0201BE36       = 0
```

> **shared registration interactive ability-point allocator over seeded 5-stat baseline**

### `0x080826F8(gender_idx)` new registered-officer hidden-field seed path

> randomized builder / hidden-trait seed path

#### 4.1 随机源

```text
a = rand_u16_mod(3) + 5
b = rand_u16_mod(8)
c = rand_u16_mod(8)
d = rand_u16_mod(8)
```

#### 4.2 profile-side write

函数会先读当前 public ability bytes：

```text
sum_public = 0x0201BDD0[0x1F] + 0x0201BDD0[0x20]
```

然后写：

```text
0x0201BDD0[0x18] = (sum_public % 150) + 1

0x0201BDD0[0x1C] =
      (b << 3)
    | (c << 6)
    | (d << 9)
    | (gender_idx << 12)
```

所以它不是泛化“随机一些 hidden 值”，
而是：

- 一颗 `sum_public` 驱动的 byte (`+0x18`)
- 外加一颗 exact packed word (`+0x1C`)

#### 4.3 runtime-A-side write

函数还会写当前 primary runtime-A work buffer：

```text
0x0201BDBC[0x0C/4] = 0x080810E0(0)
0x0201BDBC[0x10/2] = (a << 4) | 0x0004
```

因此 `0x080826F8()` 现在最稳的工程名已可升级成：

> **new registered-officer hidden-field seed/apply path**

### `0x080807AC(gender_idx, selected_existing_id)` 也从 generic projector 升到了 exact family

这颗函数现在也不该只写成：

> existing officer -> custom work buffer projector

> **existing-officer hidden-field projector into current registration buffers, with requested gender override**

它会从 selected existing officer 上取一组 hidden/public derived bytes，
然后精确写入 current profile/runtime-A work object：

```text
0x0201BDD0[0x18] = (0x0201BDD0[0x1F] + 0x0201BDD0[0x20]) % 150 + 1

0x0201BDD0[0x1A] =
      byte10
    | (byte4 << 8)
    | (byte5 << 12)

0x0201BDD0[0x1C] =
      (byte7 << 3)
    | (byte8 << 6)
    | (byte9 << 9)
    | (gender_idx << 12)

0x0201BDBC[0x10/2] = (byte6 << 4)
```

这和 `0x080826F8()` 的差别现在已经很清楚：

- `0x080826F8()` = **new slot 的随机 seed**
- `0x080807AC()` = **existing officer 的投影/覆写 path**

### Registration Ruler Correction / Face-Chooser / Hidden-Seed

没有再去补 generic prose，而是直接用 raw Thumb disassembly 把 `0x08081280 / 0x08081464 / 0x08082388`
压到了 **exact flow**。

### `0x08081280(gender_idx)` exact 的 registered-`新君主` hidden-field seed/apply path

> **registered-ruler hidden-field seed/apply path into current primary work buffers**

```text
rand4_a = rand_u16_mod(0x10)        # 0..15
rand4_b = rand_u16_mod(0x10)        # 0..15
rand3   = rand_u16_mod(3) + 5       # 5..7
rand8_a = rand_u16_mod(8)           # 0..7
rand8_b = rand_u16_mod(8)           # 0..7
rand8_c = rand_u16_mod(8)           # 0..7
```

然后精确写 current primary profile/runtime-A edit buffer：

```text
profile[0x18] = ((profile[0x1F] + profile[0x20]) % 0x96) + 1
profile[0x1A] = 0x005B | (rand4_b << 8) | (rand4_a << 12)
profile[0x1C] = (rand8_a << 3) | (rand8_b << 6) | (rand8_c << 9) | (gender_idx << 12)

runtimeA[+0x0C] = 0x080810E0(1)
runtimeA[+0x10] = rand3 << 4
```

所以它和 `0x080826F8()` 虽然是 sibling family，
但并不是同一套打包：

- `0x080826F8()` 是 `新武将` create family 的 hidden seed/apply path
- `0x08081280()` 则是 `新君主` correction/create family 的另一套 exact packed layout

### `0x08081464(slot_idx, retry_on_cancel)` exact 的 registered-ruler face chooser wrapper

> **registered-ruler face chooser wrapper over fixed `0x0125 + slot_idx` face family**

它的 exact flow 现在可以直接写成：

```text
initial_face = 0x0125 + slot_idx
mode = (0x0201BE44 == 0 ? 1 : 0)   # BE44: 1=男性, 0=女性

while True:
    face = 0x0808FE3C(mode, initial_face)
    if face != 0xFFFF:
        break
    if retry_on_cancel == 0:
        return

0x0201BDBC[0x14/2] = face
0x0806FA9C(... preview redraw ...)
return
```

这里最重要的新边界有两条：

- 它不是 generic face chooser，而是 **`新君主` family 专用**，base id 固定从 `0x0125 + slot_idx` 起跳
  - `0`：chooser cancel 直接返回
  - `!= 0`：chooser cancel 会继续重进 face chooser loop

但 caller + string + table 侧证已经足够把它从 generic helper 收紧成：

> **shared registered-ruler derived ability-sheet projector / redraw helper**

理由已经很硬：

- 它直接挂着 `0x080EEF38 = 能力値を決定%s`
- 并会配合 `0x080EEF48 / 0x080EEF50` 那组 remaining-count 文本碎片重画 sheet
- 输入明确就是 `gender_idx, age_band`
- 它会从 `0x081F7C38 / 0x081F7C3B` 两张表生成一组派生展示值，再刷新 registration ruler side 的能力显示页

内部 5 项 table projector 的命名仍待进一步证据；

```text
0x08082388()  # registered 新君主 correction/edit flow

BE36 = 0
BE3A = 1

slot = (registered_ruler_count <= 1) ? 1 : 0x08087398(registered_ruler_count)
selected_id = 292 + slot            # 293..300

0x08008DB4(selected_id, 0x0201BDBC, 0x0201BDD0)
0x08008D58(selected_id, 0x0201BDBC, 0x0201BDD0)

current_age_band  = 0x08080738(selected_id)
current_gender_ix = is_female_flag_set(selected_id) ? 1 : 0
0x0201BE44        = (current_gender_ix == 0 ? 1 : 0)
0x0201BE3C        = selected_id
0x0201BE38        = 1
0x0201BE42        = 1

run 7-way correction submenu
```

#### case 0

```text
0x08080D30()                              # 名前を入力%s
0x08080CE4()                              # 読み仮名を入力%s
0x0201BE2E = 2
0x08081280(current_gender_ix)
```

最稳读法：

> **registered-ruler name/kana re-entry + hidden-field reseed case**

#### case 1

若 `0x080813F4(selected_id) != 0`：

```text
new_age_band = 0x08081F98()
0x08081534(current_gender_ix, new_age_band)
0x08081464(slot - 1, 0)
0x0201BE2E = 4
```

最稳读法：

> **age-change path with derived-sheet redraw + non-retrying ruler-face chooser**

#### case 2

若 `0x080813F4(selected_id) != 0`：

```text
gender_ix = 0x08080B98(1, current_gender_ix, selected_id)
0x080807AC(gender_ix, selected_id)
0x08081534(gender_ix, current_age_band)
0x08081464(slot - 1, 1)
0x0201BE2E = 5
```

最稳读法：

> **gender-change path + existing-officer hidden-field projector + retrying ruler-face chooser**

#### case 3

```text
0x08081534(current_gender_ix, current_age_band)
0x0201BE2E = 6
```

最稳读法：

> **projector-only derived ability-sheet redraw case**

#### case 4

若 `0x080813F4(selected_id) != 0`：

```text
0x08081464(slot - 1, 0)
0x0201BE2E = 7
```

最稳读法：

> **face-only correction**

#### case 5

若 `0x080813F4(selected_id) != 0`：

```text
0x0201BE2E = 7
```

这里虽然 action byte 和 case 4 一样落到 `7`，
但行为级已经可以收口成：

> **blood-relation clear-only correction**

因为真正的关系清除动作已经在 `0x080813F4(selected_id)` 里完成了。

#### case 6

```text
show 0x080EF070 = 新君主修正を
中止します
```

然后进入 common confirm/cancel tail。

#### `0x08081534` registered-ruler full interactive allocator

> **`0x08081534(gender_idx, age_band)` 不是 projector / redraw helper。**
>
> 它实际是 **registered-ruler interactive ability-point allocator over deterministic age/gender baselines**。

它本身就已经包含了：

- age/gender baseline table 装载
- 5-stat interactive allocation loop
- `A/B/L/R/UP/DOWN` 输入分支
- `これで` commit prompt
- `0x0201BDD0[0x1E..0x22]` apply tail

### `0x081F7C38 / 0x081F7C3B` 两张表

`0x08081534` 开头先按 `age_band` 取两张 3-entry table：

```text
base_stat_seed_table = [0x37, 0x3C, 0x46]   # 55 / 60 / 70
remaining_pool_table = [0x46, 0x3C, 0x28]   # 70 / 60 / 40
```

其中 `age_band` 沿用 registration 侧既有三段式：

- `0 = <= 29`
- `1 = 30..39`
- `2 = >= 40`

随后函数会构造 ruler family 的初始能力页：

```text
base = base_stat_seed_table[age_band]
rem  = remaining_pool_table[age_band]

if gender_idx == 1:          # female branch
    base -= 5
    rem  += 0x14             # +20

current_stats[0..4] = [base, base, base, base, base]
remaining_points    = rem
initial_pool        = rem
common_baseline     = base
```

> **从 age/gender 决定的一张 deterministic ruler baseline sheet 出发，再做交互式再分配。**

### editor state machine

- `0x0201BE32 = current selected stat index (0..4, wrap)`
- `0x0201BE30 = fixed cursor/layout x-field`, 在本 family 内初始化为 `10`
- `0x0201BEBE = current ruler ability-sheet dirty/redraw latch`（工程别名）

- editor init 写 `0`
- 每次 stat 成功变化后统一写 `1`

所以它现在已经不再像 random spare byte，更接近一颗 **ability-sheet dirty flag / redraw latch**。

### 输入分支

```text
UP(0x40):
    selected_stat_idx = (selected_stat_idx == 0 ? 4 : selected_stat_idx - 1)

DOWN(0x80):
    selected_stat_idx = (selected_stat_idx == 4 ? 0 : selected_stat_idx + 1)

A(0x0001):
    plus_action  = 1
    minus_action = 0
    if remaining_points != 0 and current_stats[idx] != 100:
        remaining_points -= 1
        current_stats[idx] += 1
        dirty = 1

B(0x0002):
    plus_action  = 0
    minus_action = 1
    if remaining_points < initial_pool and current_stats[idx] != common_baseline:
        remaining_points += 1
        current_stats[idx] -= 1
        dirty = 1

R(0x0100):
    plus_action  = 1
    minus_action = 0
    if remaining_points > 9 and current_stats[idx] <= 90:
        remaining_points -= 10
        current_stats[idx] += 10
        dirty = 1

L(0x0200):
    plus_action  = 0
    minus_action = 1
    if remaining_points + 10 <= initial_pool and current_stats[idx] - 10 >= common_baseline:
        remaining_points += 10
        current_stats[idx] -= 10
        dirty = 1
```

因此 ruler family 这颗 allocator 的硬边界现在很清楚：

- 所有 5 项初值都相同
- 不能跌破 `common_baseline`
- 不能升过 `100`
- 允许 `±1 / ±10` 两种调节粒度

### `これで` commit gate / apply tail

- 条件是：

```text
plus_action != 0
minus_action == 0
remaining_points == 0
0x0201BE30 != 2        # observed guard; in this family current init value is 10
```

满足后会弹：

```text
0x080EF58 = これで
```

若确认通过，apply tail 现在已经是 exact：

```text
0x0201BDD0[0x1E] = current_stats[0]
0x0201BDD0[0x1F] = current_stats[1]
0x0201BDD0[0x20] = current_stats[2]
0x0201BDD0[0x21] = current_stats[3]
0x0201BDD0[0x22] = current_stats[4]

0x0201BE36 = 0
```

然后再走页面 redraw / restore text position / return。

它实际已经包含了 **完整 interactive allocate + confirm + commit**。

### `新君主`：family case map

- case 1：
  - 不是“age change + derived redraw”
  - 而是 **age change + rerun full ruler ability allocator + face chooser**
- case 2：
  - 不是“gender change + projector + redraw”
  - 而是 **gender change + hidden-field projector + rerun full ruler ability allocator + face chooser**
- case 3：
  - 不是“projector-only redraw”
  - 而是 **rerun full ruler ability allocator with current gender/age band**

同理，`新君主作成` 主线中：

```text
name input -> kana input -> age chooser -> gender chooser -> 0x08081534 -> face chooser -> hidden-field seed
```

其中前两步分别就是 `0x08080D30 = 名前を入力%s` 与 `0x08080CE4 = 読み仮名を入力%s`，
而第三步也应明确写成 **full interactive allocator**，不是轻量 redraw helper。

#### registration 姓名 / 読み仮名 prelude + correction case0

把 registration create/correction 里一直当成匿名 prelude 的两步真正钉成了 public-text exact，
并顺手纠正了两条 case-level 旧读法。

### `0x08080D30()`

最直接的证据链是：

```text
0x08080D30
  -> local 0x0C-byte buffer zero-init
  -> 0x08086480(local_buf)
       prompt = 名前を入力%s
       suffix = して下さい
  -> if success:
       copy local_buf -> 0x0201BDD0
       0x0807F860(0, 1)
       return 1
     else:
       return 0
```

> **shared registration public-name input wrapper**

同时也拿到了一个新的 profile-side exact write：

- `0x0201BDD0 + 0x00` 起始处承接当前 registration public name string

### `0x08080CE4()` 也shared registration 読み仮名 input wrapper

证据链同样是 caller + callee + public text 三点闭合：

```text
0x08080CE4
  -> local buffer <- "          "
  -> 0x08086898(local_buf)
       prompt = 読み仮名を入力%s
       suffix = して下さい
  -> if success:
       copy local_buf -> 0x0201BDD9
       0x0807FA40(0, 0)
       return 1
     else:
       return 0
```

因此这颗现在最稳工程名是：

> **shared registration reading/furigana input wrapper**

并且 profile edit buffer 又多了一条 exact write：

- `0x0201BDD0 + 0x09` 起始处承接当前 registration 読み仮名 string

### `新君主作成` / `新武将作成` exact flow

#### `新君主作成`

```text
show 新君主を作成します

0x08080D30()                              # 名前を入力%s
0x08080CE4()                              # 読み仮名を入力%s
age_band   = 0x08081F98()                 # 年齢を入力%s(20-49)
gender_idx = 0x08080B98(1, 0xFFFF, selected_id)
0x08081534(gender_idx, age_band)          # full interactive ruler ability allocator
0x08081464(slot-1, 0)                     # face chooser
0x08081280(gender_idx)                    # hidden-field seed/apply
confirm with すべて
```

#### `新武将作成`

```text
show 新武将を作成します

0x08080D30()                              # 名前を入力%s
0x08080CE4()                              # 読み仮名を入力%s
age_band   = 0x0808397C()                 # 年齢を入力%s(1-49)
gender_idx = 0x08080B98(0, 0xFFFF, selected_id)
0x08082E94(gender_idx, age_band)          # full interactive officer ability allocator
0x08082DA8(0x0201BE2D, 1)                 # face chooser
0x08082A80(0x0201BE2D)                    # relation editor
0x080826F8(gender_idx)                    # hidden-field seed/apply
confirm with すべて
```

### `新君主修正 / 新武将修正`：case 0

raw Thumb recheck 后，真正的 case 0 都是：

#### ruler family (`0x080824F0` case 0)

```text
0x08080D30()                              # 名前を入力%s
0x08080CE4()                              # 読み仮名を入力%s
0x0201BE2E = 2
0x08081280(current_gender_ix)
```

#### officer family (`0x08083ED8` case 0)

```text
0x08080D30()                              # 名前を入力%s
0x08080CE4()                              # 読み仮名を入力%s
0x0201BE2E = 0x0C
0x080826F8(current_gender_idx)
```

所以 case 0 现在应统一改读为：

> **name/kana re-entry + hidden-field reseed case**

行为逻辑已切开。

### officer correction case 3

`0x08083ED8` 的 case 3 不是 projector-only redraw。
它实际是：

```text
0x08082E94(current_gender_idx, age_band)
0x0201BE2E = 0x10
```

所以这里也应改读为：

> **rerun full seeded 5-stat officer ability allocator**

#### registration descriptor master-block atlas + selector-pair

### `0x080EF000` shared registration final-confirm master block

现在 direct callers 已经闭了：

```text
0x0808215C  -> 0x080B0138(0x080EF000, 1)   # 新君主作成 final confirm
0x0808267A  -> 0x080B0138(0x080EF000, 1)   # 新君主修正 root tail
0x08083B30  -> 0x080B0138(0x080EF000, 1)   # 新武将作成 final confirm
0x0808405E  -> 0x080B0138(0x080EF000, 1)   # 新武将修正 root tail
```

而 `0x080EF000` 本体开头就是：

```text
0x080EF000 = "すべて"
```

所以这颗现在最稳的工程读法已经可以升级成：

> **shared registration `すべて` / final-confirm master block**

它是两大家族 **create / correction 共用的最后确认块**。

### registration 四个 descriptor block exact word map

#### 2.1 `新君主作成` descriptor @ `0x080EF020`

```text
+00  0x0201BE2C   # registered 新君主 count
+04  0x0201BE3C   # selected registered officer id
+08  0x0201BE38   # descriptor-consumed selector A
+0C  0x0201BE36   # ability-point editor state / related selector
+10  0x0201BE42   # descriptor-consumed selector B
+14  0x0201BE3A   # class byte (1 = 新君主)
+18  0x080EEFEC   # "新君主を作成します"
+1C  0x0201BDD0   # current profile edit buffer
+20  0x080EF000   # shared final-confirm master block
+24  0x0201BDBC   # current runtime-A edit buffer
+28  0x0201BE2E   # frontend state/action byte
+2C  0x0201BDA8   # current selector/work object
+30  0x0807F8A5   # shared runner callback
+34  0x0202207C   # UI/global state
+38  0x0201059C   # UI/global state
+3C  0x081F7C40   # ruler-family table/data
```

#### 2.2 `新君主修正` descriptor @ `0x080EF088`

```text
+00  0x0201BE36
+04  0x0201BE3A
+08  0x0201BE2C
+0C  0x0201BDBC
+10  0x0201BDD0
+14  0x0201BE44   # current registration male flag
+18  0x0201BE3C   # selected registered officer id
+1C  0x0201BE38   # selector A
+20  0x0201BE42   # selector B
+24  0x02022624   # family-specific runtime/global
+28  0x0201BDA8
+2C  0x0807F8A5
+30  0x0201BE2E
+34  0x080EF070   # "新君主修正を\n中止します"
+38  0x080824F0   # ruler correction submenu dispatcher
+3C  0x080EF000   # shared final-confirm master block
```

#### 2.3 `新武将作成` descriptor @ `0x080EF2BC`

```text
+00  0x0201BE2D   # registered 新武将 count
+04  0x081F7BE8   # 8 / 100 / 108 table
+08  0x0201BE3C   # selected registered officer id
+0C  0x0201BE38   # selector A
+10  0x0201BE42   # selector B
+14  0x0201BE36   # ability-point editor state / related selector
+18  0x0201BE3A   # class byte (0 = 新武将)
+1C  0x080EF290   # "新武将を作成します"
+20  0x080EF000   # shared final-confirm master block
+24  0x0201BDBC
+28  0x0201BDD0
+2C  0x0201BE2E
+30  0x0201BDA8
+34  0x0807F8A5
+38  0x080EF2A4   # "新武将作成を\n中止します"
+3C  0x08083C34   # officer create submenu/runner
```

#### 2.4 `新武将修正` descriptor @ `0x080EF324`

```text
+00  0x0201BE36
+04  0x0201BE3A
+08  0x0201BE2D
+0C  0x0202207C
+10  0x0201059C
+14  0x080EF2FC   # "武将を選択%s"
+18  0x081E1AD4   # shared chooser text table
+1C  0x0201CE48   # text x/y or similar UI state
+20  0x081F7BE8   # count table
+24  0x0201BDBC
+28  0x0201BDD0
+2C  0x0201BE44
+30  0x0201BE3C
+34  0x0201BE38   # selector A
+38  0x0201BE42   # selector B
+3C  0x0201BDA8
+40  0x0807F8A5
+44  0x0201BE2E
+48  0x080EF30C   # "新武将修正を\n中止します"
+4C  0x08083ED8   # officer correction submenu dispatcher
+50  0x080EF000   # shared final-confirm master block
```

### `0x0201BE38 / 0x0201BE42`

#### 3.1 `0x0201BE38` 的所有 literal xref

```text
code:
  0x080820D0   # 新君主作成 entry write
  0x080824D8   # 新君主修正 entry write
  0x08083A9C   # 新武将作成 entry write
  0x08083EC4   # 新武将修正 entry write

data:
  0x080EF028   # ruler create descriptor
  0x080EF0A4   # ruler correction descriptor
  0x080EF2C8   # officer create descriptor
  0x080EF358   # officer correction descriptor
```

#### 3.2 `0x0201BE42` 的所有 literal xref

```text
code:
  0x080820D8   # 新君主作成 entry write
  0x080824DC   # 新君主修正 entry write
  0x08083AA0   # 新武将作成 entry write
  0x08083EC8   # 新武将修正 entry write

data:
  0x080EF030   # ruler create descriptor
  0x080EF0A8   # ruler correction descriptor
  0x080EF2CC   # officer create descriptor
  0x080EF35C   # officer correction descriptor
```

- code-side **只有四个 entry 写入**
- create path 一律写：
  - `0x0201BE38 = 0`
  - `0x0201BE42 = 0`
- correction path 一律写：
  - `0x0201BE38 = 1`
  - `0x0201BE42 = 1`
- 其余所有命中都只剩 **descriptor block 消费**

> **duplicated descriptor-consumed create/correction selector pair**

也就是：

- 它们确实是 registration frontend state
- 但它们主要服务于 descriptor/template runner
- 当前没有足够证据把两者拆成两个不同的最终 public 单词牌

- `0x0201BE38 = registration descriptor selector A`
- `0x0201BE42 = registration descriptor selector B`

### `0x080EF290` “泛 officer master block”收紧了

```text
0x080EF290 = "新武将を作成します"

xref:
  0x08083AAC   # 新武将作成 entry 的 intro display
  0x080EF2D8   # officer create descriptor
```

> **registered officer create-intro block/string**

### 几条 public-label atlas 一并钉实

- `0x080EEFEC = 新君主を作成します`
  - xref:
    - `0x080820A6`
    - `0x080EF038`
- `0x080EF008 = 新君主作成を\n中止します`
  - xref:
    - `0x0808236C`
    - `0x080EF068`
- `0x080EF070 = 新君主修正を\n中止します`
  - xref:
    - `0x08082660`
    - `0x080EF0BC`
- `0x080EF2A4 = 新武将作成を\n中止します`
  - xref:
    - `0x08083D2C`
    - `0x080EF2F4`
- `0x080EF2FC = 武将を選択%s`
  - xref:
    - `0x08083DBC`
    - `0x080EF338`
- `0x080EF30C = 新武将修正を\n中止します`
  - xref:
    - `0x08084044`
    - `0x080EF36C`

###：registration 边界

现在更真实的状态是：

- create/correction 的行为流：已 exact
- name / kana / age / gender / ability allocator / face / relation：已 exact
- hidden-field seed/apply：已 exact
- root/init / clear hotkey / persistent bank：已 exact
- descriptor atlas：
  - shared final-confirm master block 已 exact
  - `BE38 / BE42` 已收紧成 **descriptor-only selector pair**

未定项主要包括：

- `0x0201BE38 / 0x0201BE42` 的 **individual** final single-word naming
- `0x080B0138 / 0x080B4FEC / 0x080B3578` 这层 template/descriptor parser 的更细粒度语义
- 全工程最后零散的一层 label archaeology

---

#### registration formatter / confirm family raw trace

`0x080B0138 / 0x080B4FEC / 0x080B3578` 的 parser/template runner
已经按 raw Thumb 拆开到 formatter family。

> **`0x080B3578 / 0x080B4FEC` 根本不是 registration descriptor parser。**
>
> 它们实际是一套 **Shift-JIS aware custom `printf` / `vsprintf` formatter family**。

这会直接影响对 `BE38 / BE42` 剩余边界的理解：

- 它们当前确实还没 individual final name
  **最后命名问题不在 `0x080B3578` 这层 formatter 里**
- 真正还值得继续追的是 descriptor consumer / frontend runner。

### `0x080B2DC4 / 0x080B2F24 / 0x080B2FA8 / 0x080B2FF0`

#### 1.1 `0x080B2DC4` = `FORMAT_PARSE_FLAGS`

它是标准 `printf` flags parser，不是 registration descriptor switch。

```text
' ' -> bit 0x08
'#' -> bit 0x10
'+' -> bit 0x02
'-' -> bit 0x01
'0' -> bit 0x04
```

> **left-justify / plus / zero-pad / space-sign / alt-form flag parser**

Python helper `gba_format_parse_flags_080b2dc4` 已按 ROM 跳表和最终 `0x00C0`
mask 清理语义执行，并固定审计 `-+0 #` 组合样例。

#### 1.2 `0x080B2F24` = `FORMAT_PARSE_WIDTH`

- 直接读十进制 width
- 遇到 `*` 时返回 `-1`
- caller (`0x080B3578`) 看到 `-1` 后会从 vararg stream 再取一颗 `int`

Python helper `gba_format_parse_width_080b2f24` 已覆盖普通数字和 `*` 分支。

#### 1.3 `0x080B2FA8` = `FORMAT_PARSE_PRECISION`

- 只有遇到 `.` 才继续解析
- 解析器内部复用 `0x080B2F24`
- 因此 precision 也支持 `.*`
- 返回 `-1` 时同样由 caller 从 vararg stream 取值

Python helper `gba_format_parse_precision_080b2fa8` 已覆盖 absent 与 `.digits`
分支，并记录内部 `0x080B2F24` 调用。

#### 1.4 `0x080B2FF0` = `FORMAT_PARSE_LENGTH_MODIFIER`

- `h -> 1`
- `l -> 1`
- none -> 0

Python helper `gba_format_parse_length_080b2ff0` 已覆盖 `h`、`l` 和 absent
分支。GBA 当前这些 caller 的 numeric consume path 没有出现明显的 16/32-bit
分流收益。

### `0x080B3578` custom `vsprintf`-like formatter

```text
0x080B3578(obj, fmt, va_ptr)
```

它的真实流程是：

- 先把 literal chunk 累进一个本地小 buffer
- 遇到 `%`：
  - 先把 literal chunk 用 `0x080B2B84` flush 出去
  - `%%` 输出字面 `%`
  - 否则走完整的
    `flags -> width -> precision -> length -> conversion`
- 末尾再 flush 一次剩余 literal chunk

当前支持的 conversion set 也已经 exact：

```text
%X
%c
%d
%i
%o
%s
%u
%x
%%
```

所以它更稳的工程名现在应是：

> **`FORMAT_VPRINTF_SJIS_AWARE`**

### `0x080B2B84 / 0x080B303C / 0x080B3220 / 0x080B3498` 这组 formatter helper

#### 3.1 `0x080B2B84` = `FORMAT_EMIT_SJIS_CHUNK_CAPPED`

它会：

- 逐字节/双字节扫当前 chunk
- 区分 ASCII / half-width / Shift-JIS 双字节字符
- 控制 **character-count cap**
- 然后把字形码经 object writer callback 发出去

> **SJIS-aware capped emit helper**

当前 Python 侧对应为 `gba_format_emit_sjis_chunk_capped_080b2b84`：已按 ROM
`0x080B2B84` 覆盖 ASCII、half-width、`0x80..0x9F`/`0xE0..0xFC`
双字节 lead byte、tab count 调整、cap-blocked 双字节退出、`0xFD..0xFF`
invalid lead 退出，以及通过 `0x080CBB38` (`bx r2`) 进入 writer callback
的调用计划。writer callback 的实际执行仍由调用方显式提供状态。

这条文字输出链的主字形表也已经收口：`0x080B2B84` 把 Shift-JIS/半角/ASCII 解析出的 glyph code 交给 object writer callback，常规文本 writer 进入 `0x080B219C`。`0x080B219C` 先调用 `0x080B20EC(code)` 在 `0x081F584C` 的有序 u16 编码表里查 glyph id，然后执行 `glyph_id << 5` 加到 `0x081E5EAC`，所以 `0x081E5EAC` 是主文本 8×8 / 4bpp 字形表，单字 `0x20` 字节。writer tail 也已经按 ROM 收口：config 值大于 2 时 tile attribute 加 `0x1000`，随后把四个连续 halfword 写到 callback 第三参指向的输出缓冲，并调用 `0x080B2A14(text_object,4)` 递进 `text_object+0`，若 signed `text_object+0` 已达到 signed `text_object+4` 则回卷到 `text_object+2`。`0x081F584C - 0x081E5EAC = 0xF9A0`，刚好是 `0x07CD` 个 glyph，编码表也正好有 `0x07CD` 项；素材提取器据此导出 `font/main_text_glyphs/` 下的原始字形表、编码表、1997 个单字 raw/PGM/BMP/PNG、TSV/JSON 索引，以及原尺寸 `256×504` 和 4 倍 `1024×2016` 字形总览图。除空白 glyph 0 外，1996 个单字还会各自写出 `_x4` PGM/BMP/PNG，把 8×8 放大为 32×32，避免单字文件只能依赖总览图查看。当前 1997 项全部可命名：1945 项为普通 CP932，52 项为游戏 gaiji，其中 `0xEBAA/0xEBC3/0xEBC8/0xEBC9/0xEBF6/0xEBF8/0xEBF9/0xEBFA/0xEBFB/0xEBFC` 已按同码位 JIS X 0213 字符补齐为 `橅/歷/每/毖/渴/湜/湞/溫/溱/滁`。

`0x080B2648` 现在收口到 char-write 控制门这一层：它读取全局
`0x0201DD72` control word。control 为 1 时，输入 code 在 `0x42..0x43`
会把 control word 置为 2，其它 code 清零；control 为 2 时，`'0'..'9'`
映射为 `code - 0x30`，`'A'..'F'` 映射为 `code - 0x37`，再通过
`0x080B25F0` 写入 text-object config 后清零，其它 code 只清零。
control 为 0 时，入口 `0x080B2084` 也已闭合为 cursor wrap helper：它先用
signed compare 判断 `cursor_x(+0x08) > right(+0x10)`，满足时把 x 写回
`+0x0C` 且 y 加 `+0x14`；随后判断 `cursor_y(+0x0A) > bottom(+0x12)`，
满足时把 y 写回 `+0x0E` 并返回 1，否则返回 0。cursor wrap 之后的 mode 0
dispatch 也已闭合不依赖 writer 的控制码：`0x08` backspace 按 ROM 做
cursor_x--、跨左边界时 y 减 `+0x14`、必要时用 `0x080CBB6C` 计算回卷 y；
`0x09` tab 执行 `(cursor_x + 8) & ~7`；`0x0A` newline 执行 y 加 `+0x14`
且 x 回 `+0x0C`；`0x0D` carriage return 只把 x 回 `+0x0C`；`0x1B` 把
`0x0201DD72` 置为 1。half-width writer `0x080B2504` 本体也已闭合：
它只取低字节，`0xA5..0xDF` 映射为 `code - 0xA5 + 0x80` 并写到输出
halfword，范围外写 0。ASCII writer `0x080B2440` 本体已闭合：它先把
code 截到低字节，只有 `0x20..0x5F` 进入有效分支；`0x0806C07C` 用
`0x081F71E0` 的 20 字节表（`0-9`、`-/:()^_[]`, `0x5C`）查 index，并用
`floor((text_object+0x16) / 3)` 计算 `base = (index + div3 * 20 + 1) * 2`，
space 和表 miss 返回 0；随后 `0x080B2440` 写两个 halfword
`(base, base + 1)`，若 `s16(text_object+0x16) > 2` 则先对 `base` 加
`0x1000`，范围 miss 写 `(0, 0)`。writer 后的 `0x080D0E68` pair-store
已按 ROM 写两个 halfword，mode0 writer call plan 会记录 double-byte `(2,2)`、
half-width `(1,1)`、ASCII `(1,2)` 的 trace。`0x080B4654` render-update
wrapper 也已闭合：它读取 cursor pair 与 extent pair，调用 `0x080D1460`
生成 8 字节 rect，再调用 `0x080B1F7C`。`0x080B1F7C` 在 `0x02022078`
非零时按 `0x0201D572 + y*0x40 + x*2` 起点、32 halfword 行 pitch 写入
shadow tile-source；在 `0x02022078 == 0` 时按 ROM 参数计划 `0x080014C4`
tilemap-copy。render 返回后的 cursor advance 也已闭合：double-byte 分支
`0x080B2786` 把 `text_object+0x08` 加 2，half-width/ASCII 共享分支
`0x080B2986` 把 `text_object+0x08` 加 1。double-byte writer handoff 和完整
native frame/VRAM integration 仍是 native boundary，未误标成已复刻。

`0x080B3578` format-loop 的扫描和调度计划已按 ROM 执行：literal 字节累进 `0x02021D78`，遇到 `%` 前和格式串末尾分别按 call site `0x080B35DA`/`0x080B3AA8` 计划调用 `0x080B2B84`，`%%` 作为字面 `%` 回填；`0x080B2DC4` 解析 `-`、`+`、`0`、空格、`#` flags，`0x080B2F24` 解析 width 数字并把 `*` 作为 signed `-1` 返回，`0x080B2FA8` 在看到 `.` 后复用 width parser 解析 precision，`0x080B2FF0` 消费一个 `h` 或 `l` length modifier 并返回 1，absent 返回 0。`gba_format_vprintf_sjis_core_plan_080b3578` 已记录 `*` width/precision 的 vararg 消费，并对 `%X/%d/%i/%o/%u/%x` 计划调用 `0x080B3220`、对 `%s` 计划调用 `0x080B3498`、对 `%c` 计划经 `0x080CBB38` 进入 writer callback；不支持的 conversion 只记录 ROM unsupported branch，不补兼容 fallback。writer callback 的真实执行、格式化结果对 `0x0201CE48` text-object/输出指针/VRAM/frame state 的物化副作用仍是显式 native boundary。

`0x080B3578` 的 wrapper 入口已经按 ROM 参数转发闭合：`0x080B3B38` 固定使用全局 `0x0201CE48` text-object，忽略原始 `r0`，以原始 `r1` 为 format 指针、原始 `r2/r3...` 为 varargs；`0x080B3ACC` 是显式 text-object 的同类 vararg wrapper；`0x080B3AF4` 和 `0x080B3B64` 先通过 `0x080B2568` 写 cursor，再把 format/varargs 转交 `0x080B3578`。

#### 3.2 `0x080B303C` = `FORMAT_ITOA_RADIX_RECURSIVE`

它已经不是 generic helper。
当前可以稳定写成：

- 递归做 `quotient / remainder`
- base 由 caller 给定（8 / 10 / 16）
- 对 `digit >= 10` 时：
  - `+7` 进入 `A..F`
  - 若 caller 传 `case_offset = 0x20`，则再落 `a..f`

也就是：

> **radix integer-to-string recursive digit builder**

当前 Python 侧对应为 `gba_format_itoa_radix_recursive_080b303c`：已按 ROM
`0x080B303C` 覆盖 `0x080CBB6C` signed quotient、`0x080CBEE0` signed
remainder、递归写高位到低位、`digit > '9'` 时加 `case_offset + 7`、
返回更新后的输出指针，以及写入 `NUL` 终止符。调用方若提供显式
output buffer 和 base address，也会按 ROM 指针写入 materialized raw。

#### 3.3 `0x080B3220` = `FORMAT_PRINT_INTEGER`

这颗现在已经是 exact numeric formatter 了。

它会完整实现：

- signed / unsigned / octal / hex 的 shared formatting
- `-` 号、`+` 号、space-sign
- `#` alt-form：
  - octal -> leading `0`
  - hex   -> leading `0x / 0X`
- width / precision / left-justify / zero-pad
- precision priority 高于 zero-pad

因此它最稳工程名已经可以写成：

> **shared integer formatter over `%d/%i/%u/%o/%x/%X`**

当前 Python 侧对应为 `gba_format_print_integer_080b3220`：已按 ROM
`0x080B3220` 覆盖 sign/prefix flag 处理、调用 `0x080B303C` 生成 digit
buffer、`0x0806AC00` 长度计算、precision zeroes、width padding、
left-justify / zero-pad / space-pad 三种阶段顺序，以及 `0x080B315C`
prefix、`0x080B3104` zeroes+digits、`0x080B31D4` padding 的 helper
调用。`0x080B315C` 已解码为 sign byte 非零时经 `0x080CBB38` 直接调用
writer callback，且 `flags&0x20` 时再发出 `0x58 + case_offset`；
`0x080B3104` 已解码为 signed zero-count 循环发出 `'0'`，随后调用
`0x080B2B84(context, chunk, 0x7FFF)`；`0x080B31D4` 已解码为 signed count
循环发出指定 pad char。实际 writer callback side effects 仍由调用方显式执行。

#### 3.4 `0x080B3498` = `FORMAT_PRINT_STRING`

该函数边界如下：

- 先取实际字符串长度
- precision 非零时按 precision 截断
- `pad = width - visible_len`
- `flag&1` -> string first, trailing spaces
- 否则先 pad，再出 string
- `flag&4` 时 pad char 用 `0`，否则用空格

因此现在可直接收口成：

> **shared `%s` formatter over width / precision / left / zero-pad**

当前 Python 侧对应为 `gba_format_print_string_080b3498`：已按 ROM
`0x080B3498` 覆盖 precision 为 0 / 非 0 / 大于实际长度三条 `strlen`
路径、visible-length cap、width padding、left-justify、right zero-pad、
right space-pad，以及 `0x080B2B84` chunk emit 和 `0x080B31D4` padding 的
phase order；在提供显式 text-object raw 和 writer descriptor raw 时，
`0x080B31D4` padding helper trace 与 `0x080B2B84` chunk trace 会挂到 phase
里。实际 writer callback side effects 仍由调用方显式执行。

### `0x080B4FEC` vararg formatting wrapper

```text
0x080B4FEC(obj, outbuf, fmt, ...):
    obj[0x20] = outbuf
    if outbuf != 0:
        outbuf[0] = 0

    va_ptr = &first_vararg
    0x080B3578(obj, fmt, va_ptr)

    obj[0x20] = 0
    return
```

所以这颗现在应稳定改写成：

> **`FORMAT_TO_BUFFER_WRAPPER` over `0x080B3578`**

它当前 whole-ROM direct BL caller 数也已经复核过：

```text
0x080B4FEC <- 21 direct BL callers whole-ROM
```

Python 侧对应为 `gba_format_to_buffer_wrapper_080b4fec`：已按 ROM 执行
`text_object+0x20` 的 output-buffer pointer 写入与返回前清零，`outbuf != 0`
时清 `outbuf[0]`，并按 wrapper 栈布局把保存的原始 `r2` 作为 format 指针、
`r7+0x18` 指向保存的原始 `r3` 作为 vararg pointer 传给 `0x080B3578`。
当调用方提供 `format_raw` 时，它会直接挂接
`gba_format_vprintf_sjis_core_plan_080b3578` 的 dispatch trace；否则只记录
core call pending。审计同时固定 `0x080B5014 -> 0x080B3578` 的 BL target、
关键 halfword anchor，以及 21 个 direct BL caller 的完整地址集合。这进一步说明它是通用 formatter wrapper，不是 registration 专属 parser。

### `0x080B0138`

```text
0x080B0138 <- 29 direct BL callers whole-ROM
```

raw flow 现已可直接写成：

```text
0x080B0138(message, inline_layout_flag):
    if message != 0:
        if inline_layout_flag != 0:
            0x080B4FEC(0x0202207C, localbuf, "%s%s", message, 0x081E1A64)
        else:
            0x080B4FEC(0x0202207C, localbuf, "%s\n%s", message, 0x081E1A64)
    else:
        strcpy(localbuf, 0x081E1A64)   # よろしいですか？

    return 0x080B00D8(localbuf, inline_layout_flag)
```

其中：

- `0x081E1A64 = よろしいですか？`
- `0x080FB9E4 = "%s%s"`
- `0x080FB9EC = "%s\n%s"`

因此这颗现在应稳定改名为：

> **shared formatted confirm-yes/no wrapper over `message + よろしいですか？`**

registration 的 final confirm 只是它的一个 caller family，而不是全部语义。

### 16.4 START 五项

START popup wrapper：`0x080760F8`

handler 表 `0x080EAE20`：

- セーブ：`0x08075DD8`
- ロード：`0x080760B4`
- ウェイト：`0x08074DE4`
- 戦争：`0x08074E90`
- 終了：`0x08075010`

- START 里的 `ウェイト` 是 **表示时间设置**，不是结束回合
- START 里的 `戦争` 是 **战争显示/观看开关**，不是直接开战

- `0x08075C5C`：
  - exact flow：
    - 若 `0x02010DA4 != 0` 或 `0x0201CE70 == 1`，会把 caller 给的 `0x10-byte` summary packet 拷到本地后直调 `0x0807584C`
    - 否则走 compact summary path：
      - `0x080EAD18 = セーブデータ`
      - `0x080EACBC = シナリオ%s`
      - `0x080EAD28 = %3d年%2d月`
      - `flags bit7 == 0` 时显示 `0x080EAD44 = 君主`
      - `flags bit7 != 0` 时改调 `0x08075D20(flags & 0x40)`，直接显示 `0x080EAD34 = 野戦` 或 `0x080EAD3C = 攻城戦`
      - 尾部统一显示 `0x080EAD4C = レベル` 与 `0x080EACAC / 0x080EACB4 = 上級 / 通常`
- `0x08075D20(flag)`：
  - 现在已可 exact 到：
    - **save/load slot summary type-label renderer over `野戦 / 攻城戦`**

```text
if flag != 0:
    print(8, 8, "野戦")
else:
    print(7, 8, "攻城戦")
```

- `0x0807584C`：
  - 是 **full save/load slot detail-card renderer over the same `0x10-byte` summary packet**
- 当前已能稳定落下来的 shared slot-summary packet 布局：

```text
+0x00 u16 save_year
+0x02 u8  save_month
+0x03 u8  summary_flags
           bit 0x80 = battle-context summary
           bit 0x40 = 野戦(1) / 攻城戦(0) when bit 0x80 set
+0x04 u8  renderer-opaque / not consumed here
+0x05 u8  scenario_index_for_シナリオ%s
+0x06 u8  difficulty (0 = 通常, nonzero = 上級)
+0x07 ..  short slot name string (compact card 在 non-battle path 下会以 `君主` 标签显示)
```

- 先前 battle 章节里那句“`0x08075AC0 / 0x08075D20` 是 battle pre-scene presenter 直证 `野戦 / 攻城戦 / 君主 / レベル`”并不准确
- 它们实际属于 **START -> セーブ / ロード 的 slot metadata renderer family**
- 但它们依然给出了直接 public label 证据：
  - 游戏确实把 `野戦 / 攻城戦` 作为公开 battle family 写进 save/load summary packet，而不是只存在于内部 map-class 推断里

#### START save/load SRAM backend

### staging bank 与 4KB page helper

- `0x080004E4(page, offset)`：
  - **main SRAM staging pointer helper**
  - exact:
    - `return 0x02000850 + page*0x1000 + offset`
- `0x08000564(page, offset)`：
  - **secondary SRAM staging pointer helper**
  - exact:
    - `return 0x0200B850 + page*0x1000 + offset`

据此可以直接落成两套独立 RAM staging bank：

```text
main staging bank      = 0x02000850 .. 0x0200B84F   (11 x 0x1000 pages)
secondary staging bank = 0x0200B850 .. 0x0200D84F   ( 2 x 0x1000 pages)
```

- `0x0800051C()` = `0x080004E4(10, 0x0FF4)` = main checksum footer pointer
- `0x08000540()` = `0x080004E4(10, 0x0FF8)` = main signature footer pointer
- `0x0800059C()` = `0x08000564(1, 0x0FF4)` = secondary checksum footer pointer
- `0x080005C0()` = `0x08000564(1, 0x0FF8)` = secondary signature footer pointer

### footer / checksum / signature family

`0x081E1718` 的前 8 bytes 是固定 footer signature：

```text
"SAN_AGB\0"
```

对应 helper：

- `0x08000660()`：
  - 从 **SRAM page 10 + 0x0FF8** 读 8 bytes
  - 与 `SAN_AGB\0` 比较
  - **main signature verifier**
- `0x080006D8()`：
  - 从 **SRAM page 12 + 0x0FF8** 读 8 bytes
  - 与 `SAN_AGB\0` 比较
  - **secondary signature verifier**

byte-sum checksum family：

- `0x08000750()`：
  - 从 `0x080004E4(0, 0)` 累加到 `< 0x0800051C()`
  - **main staged-bank byte-sum checksum**
- `0x08000794()`：
  - 先把 `0x08000750()` 的结果写到 `*0x0800051C()`
  - 再把 `SAN_AGB\0` 写到 `0x08000540()`
  - **stamp main staged-bank checksum + signature**
- `0x080007C8()` / `0x0800080C()`：
  - 对 secondary staging bank 做完全同型的 checksum + signature stamp

非常关键的一点：

- 所以 unused slack bytes 也是 checksum 的真实组成部分；这里不能用“写 payload 后再自动补零”的现代实现去替代。

### 低层 read / write / verify wrapper

- `0x080005E4(page, page_offset, dst, size)`：
  - 参数原样透传到 `0x080CB280`
  - **low-level SRAM page read wrapper**
- `0x08000610(page, src_ptr)`：
  - 先过 `0x080CBB3C(0x03001274[0], page, src_ptr)`
  - success 后再过 `0x080CB32C(page, src_ptr)`
  - 只有两步都过才回 `1`
  - **low-level SRAM page write + verify wrapper**

上层 verify/commit runner：

- `0x0800085C()`：
  - 先用 `0x08000660()` 验 main footer signature
  - signature 不符直接 return `1`
  - 否则进入 SRAM critical section，逐页把 **page 0..10** 读到 `0x02000850 + i*0x1000`
  - 读完后算 `0x08000750()`，与 `*0x0800051C()` 比较
  - mismatch return `2`
  - success return `0`
  - **read + verify main SRAM staged bank**
- `0x08000904()`：
  - 完全同型，但对象是 **page 11..12 / secondary bank**
  - return code 同样是：
    - `0 = success`
    - `1 = signature missing/invalid`
    - `2 = checksum mismatch`
- `0x080009B4()`：
  - 先 `0x08000794()` stamp main checksum + signature
  - 然后逐页把 `0x02000850 + i*0x1000` 写回 **SRAM page 0..10**
  - 每页最多 retry `5` 次
  - 任一页五次全失败则 return `0`
  - 全部成功 return `1`
  - **commit main staged bank to SRAM**
- `0x08000A68()`：
  - 完全同型，但对象是 **secondary bank -> SRAM page 11..12**
  - **commit secondary staged bank to SRAM**

### `0x08075214`: main slot snapshot writer / builder

> **main slot snapshot builder + staged writer over summary packet and runtime blocks**

builder 侧 exact packet 逻辑：

```text
packet[+0x00..+0x01] = *(u16*)(0x0201345C + 0x00)   # year
packet[+0x02]        = *(u8 *)(0x0201345C + 0x02)   # month
packet[+0x03]        = 0

if 0x020106A4 != 0x4000:
    packet[+0x03] |= 0x80                            # battle-context summary
    if *(u8*)(0x0200F3EC + 0x10) != 0:
        packet[+0x03] |= 0x40                        # 野戦(1) / 攻城戦(0)

packet[+0x05] = *(u8*)(0x02013500 + 0x05)           # scenario
packet[+0x06] = 0x08070CE4()                        # difficulty
```

`packet[+0x07..]` 的 string source 也已 exact 到 caller-side：

- normal / strategic path（`0x020106A4 == 0x4000`）：
  - `packet[+0x07..] <- 0x08061CCC(0x0201069C)`
  - 同时 `packet[+0x04] = 0`
- battle-context path（`0x020106A4 != 0x4000`）：
  - `packet[+0x07..] <- 0x08075124(0x0200F3EC[0x10], 0x0200F3EC[0x0C], 0x0200F450[7])`
  - 同时 `packet[+0x04] = 0x0200F450[7]`

这里也就是说，上一轮只能保守写成 “renderer-opaque / not consumed here” 的 `packet[+0x04]`，现在更准确的边界是：

> **normal path 固定清 0；battle-context path 写当前 battle-side byte `0x0200F450[7]`**

payload staging 侧 exact copy order 也已封口：

```text
offset 0x000000  size 0x0010  <- local 16-byte summary packet
offset 0x000010  size 0x00A4  <- 0x0201345C
offset 0x0000B4  size 0x0F74  <- 0x02018588
offset 0x001028  size 0x0578  <- 0x020194FC
offset 0x0015A0  size 0x1F40  <- 0x02013A88
offset 0x0034E0  size 0x2BC0  <- 0x020159C8
offset 0x0060A0  size 0x0588  <- 0x02013500
offset 0x006628  size 0x0F30  <- 0x02019A74
offset 0x007558  size 0x10CC  <- 0x0201A9A4
offset 0x008624  size 0x0097  <- 0x0201BA70
offset 0x0086BB  size 0x0010  <- 0x0201BB07
offset 0x0086CB  size 0x0008  <- 0x0201BB17
offset 0x0086D3  size 0x0064  <- 0x0200F3EC
offset 0x008737  size 0x01F8  <- 0x0200F450
offset 0x00892F  size 0x00DC  <- 0x0200F648
offset 0x008A0B  size 0x0007  <- 0x0200F724
offset 0x008A12  size 0x0001  <- 0x0200F72B
```

随后直调 `0x080009B4()` commit main bank。

### `0x080755CC`: main snapshot apply exact flow

`0x080755CC` 现在可以稳定落成：

> **apply main staged bank back to runtime blocks + post-load rebuild tail**

exact flow：

1. 从 `0x080004E4(0, 0)` 读 main staged bank
2. 先把前 `0x10` bytes 读到 local summary packet
3. 然后按与 `0x08075214` 完全一致的 block order，把 payload 回写到：
   - `0x0201345C`
   - `0x02018588`
   - `0x020194FC`
   - `0x02013A88`
   - `0x020159C8`
   - `0x02013500`
   - `0x02019A74`
   - `0x0201A9A4`
   - `0x0201BA70`
   - `0x0201BB07`
   - `0x0201BB17`
   - `0x0200F3EC`
   - `0x0200F450`
   - `0x0200F648`
   - `0x0200F724`
   - `0x0200F72B`
4. 尾部 exact side-effects：
   - `0x0201069E = 0xFFFF`
   - `0x020101B8 = 0xFF`
   - `0x08061B4C()`
   - `0x080C1648()`
   - `0x08062ABC()`
   - `0x02013500 |= 0x20`
   - 若 `(0x02013500 & 0x7000) <= 0x3FFF`，则：
     - `0x02013500 &= 0xFFFF8FFF`
     - `0x02013500 |= 0x4000`

- `0x080755CC` 当前只确认 1 个 direct caller：
  - `0x0807F4BA`
- 也就是说，manual `ロード` menu 自身并不直接把 staged image apply 到 runtime；
  - menu path 先通过 `0x080757EC -> 0x0800085C` 做 **stage + verify**

### `0x080751AC / 0x08075540`

- `0x080751AC` / `0x08075540` 虽然也走同一套 SRAM checksum / signature backend
- 但它们**不是** manual `セーブ / ロード` 的 main slot snapshot 本体

理由现在已经很硬：

- `0x080751AC` direct callers 目前只见：
  - `0x0808435C`
  - `0x080848F8`
- `0x08075540` direct caller 目前只见：
  - `0x08089C42`
- 而 START save menu path 真正调用的是：
  - `0x08075E6C -> 0x08075214`
- START load menu path 真正调用的是：
  - `0x08075FB0 -> 0x080757EC -> 0x0800085C`

因此更准确的工程分层应是：

- `0x08075214 / 0x080755CC / 0x0800085C / 0x080009B4`
  - **manual slot snapshot family**
- `0x080751AC / 0x08075540 / 0x08000904 / 0x08000A68`
  - **secondary persistent-bank family (outside manual slot save/load path)**

`0x080751AC` 本身的 exact flow 也已经闭合：

```text
buf = 0x08000564(0, 0)

copy 0x02019A74, size 0x0F30
copy 0x0201BB20, size 0x01B0
copy 0x0201BCD0, size 0x00D8

0x08000A68()   # commit secondary bank
```

`0x08075540` 则是它的 inverse：

```text
if 0x08000904() != 0:
    return 0

buf = 0x08000564(0, 0)

load 0x02019A74, size 0x0F30
load 0x0201BB20, size 0x01B0
load 0x0201BCD0, size 0x00D8

return 1
```

### 6.1) secondary persistent bank：secondary persistent bank payload

> **registered-officer persistent bank family**

三段 payload 现在都能直接对回运行时对象：

- `0x02019A74`，size `0x0F30 = 108 * 0x24`
  - 精确等于 `profile bank` editable custom slice
  - `0x0201597C + 462 * 0x24 = 0x02019A74`
  - 因而对应的 profile index 范围应修正为 **`462..569`**，不是旧文档里的 `462..570`
- `0x0201BB20`，size `0x01B0 = 108 * 4`
  - **custom officer runtime-A `+0x0C` dword table**
  - 即 officer id `293..400` 的 `battle-side capability dword` 持久化切片
- `0x0201BCD0`，size `0x00D8 = 108 * 2`
  - **custom officer runtime-A `+0x10` word table**
  - 即 officer id `293..400` 的 `flag / office word` 持久化切片

相关 helper 也已经能串成 exact flow：

- `0x080840D8()`：
  - 遍历 `slot_idx = 0..107`
  - 取 `profile = 0x02019A74 + slot_idx * 0x24`
  - 对应 `officer_id = 0x125 + slot_idx`（即 `293..400`）
  - 若 `profile[+0x14] == 0xFFFF`（blank slot），则把两张 side-table 对应项清零
  - 否则把 `runtime-A(officer_id)[+0x0C] / [+0x10]` 分别写到 `0x0201BB20[idx] / 0x0201BCD0[idx]`
- `0x080841A8()`：
  - 反向把 `0x0201BB20[idx] / 0x0201BCD0[idx]` 写回 `runtime-A(officer_id)[+0x0C] / [+0x10]`
  - occupied slot 还会额外把 `runtime-A(officer_id)[+0x08] = 0x64`
  - 也就是说 registered custom officer 在 activation path 上会统一落 `忠誠度 = 100`
- `0x0808428C()`：
  - 先调 `0x080841A8()` 恢复 runtime-A side tables
  - 再遍历全部 `108` 槽，把 `officer_id -> profile_index` 重新绑成 `profile_index = officer_id + 0xA9`
  - 对应关系因此精确为：
    - `officer_id 293..400`
    - `profile_idx 462..569`

- `0x0201BE2C` = `新君主` registered count
- `0x0201BE2D` = `新武将` registered count
- `0x0201BE2E` = registration frontend state/action byte（不是 simple dirty flag）
- ROM 常量 `0x081F7BE8..0x081F7BEA = 8 / 100 / 108`
  - 因而 slot split 现在可以明确写成：
    - `293..300` = `新君主` 8 槽
    - `301..400` = `新武将` 100 槽

- `新君主は８人までです`
- `新武将は%d人までです`
- `新君主は１人も\n登録されて%s`
- `新武将は１人も\n登録されて%s`

而在 title side，`0x08089C42` 现在也可以更硬地说成：

> **title main-menu root over `新しくゲームを始める / データをロードする / 新武将を登録する`, with mandatory registered-officer bank preload**

它开头总是先 `0x08075540()` 读 secondary bank；之后三路分流才分别去：

- 新游戏
- 读主存档
- 新武将注册 frontend

> **registered custom/new officer persistent state**

### 16.5 SELECT 切城

handler：`0x080ACF70`

流程：

1. 构建“可命令城市列表”
2. 若只有 1 个则报 `他に命令できる都市がありません`
3. 选 next city
4. 写 `0x020101B8`
5. 重载当前城市显示

### 16.6 本国 quick-jump

`0x080ACD28`

- 跳到当前 force 的 valid head-officer city / 本国
- 若 valid head-officer city 不可用，则退到另一 owned city
- 长期开战时有专门 guard 文案

### 16.7 主菜单地图

- 顶层 wrapper：`0x080190DC`
- 上层 normal chooser binding：`0x080197F0`
- alternate / wandering chooser binding：`0x08019A5C`
- confirm core special-case branch：`0x08019B4C`

`0x080190DC` 语义：

- 进入 map-mode city picker
- 从 43 城中选一座
- 取消返回 `0xFF`
- 确认返回 `0..42` 的 `city_id`

上层 `0x08019B4C` 再 special-case：

- 若是本势力且可切换，直接切当前观察城市
- 若是外势力城或特殊状态，走 foreign-city/report 路线
- 同时会对 `0x0202261C` 当前城市 tracker 做 rebind / close 处理

```python
city_id = choose_city_from_all_cities(...)
if city_id is not None:
    handle_main_map_city_pick(city_id)
```

---

---
- Part V: 军事与战争

## 军事（战争之外，战争入口到进图初始化已切开）

### 17.1 顶层

- 军事 wrapper：`0x08095519`
- 7 项 handler 表：`0x081F8374`

映射：

- 移動：`0x0809280D`
- 輸送：`0x08092D8D`
- 戦争：`0x08093C09`
- 徴兵：`0x08094619`
- 訓練：`0x08094969`
- 製造：`0x08094E51`
- 密偵：`0x08095475`

### 17.2 战争之外的 exact 命令链

#### shared timed-task 编码

- `0x0801C87C(officer, task_type, months)`：
  - 先经 `0x0800727C(officer, task_type)` 取对应 task byte
  - 再把 `months` 同时写入 low/high nibble
  - 最终等价于 `task_byte = months | ((months << 4) & 0xF0)`
- `0x0801C7B0(officer, task_type)`：
  - low nibble 视作 remaining months
  - high nibble 视作 initial months
  - 每月只减 low nibble
  - remaining 归零时走 `0x0801C754(officer, task_type)` 清空 task byte
  - return = 新的 remaining months
- `0x0801C754(officer, task_type)`：清空该 task byte

因此军事里所有“按月执行”的命令，其 runtime 编码边界现在都是：

```text
task_byte.low_nibble  = remaining_months
task_byte.high_nibble = initial_months
```

#### 移動

- 共享 transfer packet：`0x0200EA94`
- `0x080959E8(target_city)`：
  - 以 **当前城市 `0x020101B8`** 为 source、`target_city` 为 target
  - 逐项构造 packet max：

```text
packet.gold     = min(src_gold,     cap(0x10) - dst_gold)
packet.food     = min(src_food,     cap(0x11) - dst_food)
packet.soldiers = min(src_soldiers, cap(0x12) - dst_soldiers)
packet.crossbow = min(src_crossbow, cap(0x14) - dst_crossbow)
packet.strong   = min(src_strong,   cap(0x15) - dst_strong)
packet.horse    = min(src_horse,    cap(0x13) - dst_horse)
packet.repeat   = min(src_repeat,   cap(0x16) - dst_repeat)
packet.catapult = min(src_catapult, cap(0x08) - dst_catapult)
packet.ram      = min(src_ram,      cap(0x09) - dst_ram)
packet.byte10   = src_city.byte20
packet.byte11   = src_city.byte1F
```

  - `byte10 / byte11` 不做 target-cap 截断，直接镜像 source 当前值
- `0x08095D48(target_city, mode)`：
  - 逐项对 packet max 做手动输入
  - `mode=0` 是 `移動` 路径
  - `mode=1` 是 `輸送` 路径
- `0x08092564(target_city, officer_list, officer_markers, prisoner_list, prisoner_markers)`：
  - `移動` 的 final apply helper
  - 第一轮循环处理普通官员：
    - 仅当 marker 非 0 且 `0x08007CBC(officer) == 0` 时才处理
    - `0x08009D94(officer, target_city)`：迁移 officer / captive-chain 城市上下文
    - `0x08008EB0(officer)`：置 `bit 0x4000`
    - `0x0800727C(officer, 0xFF)`：清 task byte
    - `0x08007470(officer, 0)`：清 task/status byte
  - 第二轮循环处理俘虏列表：
    - `owner_force = 0x08006F48(officer)`
    - 若 `rand(10) != 0`、`owner_force != 0xFF` 且 source city 的 `0x080ABC34(current_city)` selected-special-force gate 为真：
      - 显示 `0x080F3B70` 逃亡消息
      - `0x080B1540(0x0201059C, 3, 0x15)`
      - `0x0800ADE8(officer)`：俘虏逃回原 owner 一侧
    - 否则直接 `0x08009D94(officer, target_city)`
  - 刷新 source / target 的 representative / viewer cache 后，尾部固定执行：
    - `0x08095664(current_city)`：从 source 扣除 packet payload
    - `0x08095734(target_city)`：向 destination 加入 packet payload
    - `0x08095880()`：清 packet

`0x08095664(source_city)` 与 `0x08095734(target_city)` 的 exact 语义：

- `0x08095664`：
  - 对金、粮、各类军资逐项做 subtract
  - 以 source 当前 `city+0x20 / city+0x1F` 覆盖 packet `byte10 / byte11`，作为本次搬运士兵的质量/属性镜像
  - 对士兵走 `0x080A8850` subtract helper；source 士兵归零时会顺带把 `city+0x20 / city+0x1F` 清零
- `0x08095734`：
  - 对金、粮、各类军资逐项做 capped add
  - 若 packet 士兵量非 0，则用
    `weighted_avg(packet.byte10, packet.soldiers, dst.byte20, dst.soldiers)`
    与
    `weighted_avg(packet.byte11, packet.soldiers, dst.byte1F, dst.soldiers)`
    重算目标城 `city+0x20 / city+0x1F`
  - 最后对士兵走 `0x080A87C4` add helper

- 不是单纯换城市
- 是城市级资源 / 士兵 / 军资整体搬运 packet apply
- `0x080A9218 / 0x080A910C` 这两颗 byte stat 在军事公式里直接参与征兵、训练、搬运；实现阶段更安全的做法是先按 raw `city+0x20 / city+0x1F` 使用，而不是在军事代码里依赖 page-side标签词

#### 輸送

- 目标城市复用 shared city-list builder
- actor 预选位：`0x0801EC94(current_city, 0)`
- 底层也落到 shared transfer packet family

`0x0801B10C(src_city, dst_city, officer)` 已 exact 为 **输送保留率百分比**：

```text
attr_term  = 0x08006D3C(officer)
route_term = 0x080AC57C(src_city, dst_city)
percent    = 2 * attr_term - 10 * route_term

if 0x08008F78(officer) != 0:
    percent = min(100, (3 * percent) // 2)
```

- `0x08096240(percent)`：
  - 把 shared transfer packet 的全部 payload 按 `percent/100` 缩放
  - 覆盖字段：
    - `+0x0A/+0x0C/+0x0E`
    - `+0x12/+0x14/+0x16/+0x18`
    - `+0x1A/+0x1B`
- `0x08092C6C(target_city, officer)`：
  - 是 `輸送` 的 final apply tail
  - exact 顺序仍是：先 `0x08095664(current_city)` 从 source 扣 packet，再按 `percent` 缩放/清 packet，最后 `0x08095734(target_city)` 写入 destination

```text
if percent > 89:
    packet unchanged
    message = 0x080F3C60  # 無事に届きました
elif percent > 59:
    packet = scale_packet(packet, percent)
    message = 0x080F3C74  # 一部を山賊に...
elif percent > 19:
    packet = scale_packet(packet, percent)
    message = 0x080F3C88  # 輸送したもののほとんどを...
else:
    clear_packet()
    message = 0x080F3CA8  # 輸送中にすべてのものを...
```

> exact `percent` 公式 + exact packet 缩放 helper + exact 4 档结果阈值

#### 戦争

- `0x08093C09` 所在的 battle/local-war 链按已恢复 surface 分层实现：战前命令链、编成 packet、进图模板与初始化位置、battle scene COM、天气/风向、移动/目标选择、战术命令、结算/退却分别由运行时和审计固定。
- 当前战争模块分成三层：
  - 战前命令/UI：选择目标城、编成、副将、兵数/兵科、携带金粮、攻城兵器分配、确认出征
  - 进图初始化：terrain map、图形资源上传、init-work root entry、officer runtime-B 坐标/兵科投影
  - battle/local-war 本体：回合、移动、目标选择、伤害、AI、环境漂移、结算/退却

#### 战前命令链

最稳的工程顺序是：

```text
choose target city
-> 0x080971F4(packet_ptr=local+0x1C, src_city=current_city, ...)
-> 0x080B8E10(packet head copied to local+0x68)
-> choose carried gold / food
-> choose siege-engine remainder split
-> confirm attack / reinforcement
-> 0x08093388(...)
```

其中 `0x08093F14` 之后的链路已经足够直接复刻：

- `0x080971F4(packet_ptr=local+0x1C, src_city=current_city, arg3=local+6, arg4=local+8, arg5=local+0xA, arg6=local+0x64)`：
  - 构造战前 packet
  - 建 candidate officer list
  - 带入当前城库存、可出征人数上限、单位数上限、以及“是否援军”语义位
- `0x080B8E10`：
  - 消费 packet
  - 进入编成 editor
  - 返回 `0xFFFF` 时整条 `戦争` 命令取消
- `0x08093F68..0x080942BA`：
  - 读当前城库存
  - 决定 `衝車 / 発石車` remainder split
  - 输入随军 gold / food
  - 选择最终确认文案
- `0x0801EFE4`：
  - `local+0x64 != 0` 时提示 `応援部隊を送りますか？`
  - 否则提示 `攻め込みますか？`
- 确认后调用：

```text
0x08093388(
    current_city,
    target_city,
    editor_ret,
    carried_gold,
    carried_food,
    remaining_発石車,
    remaining_衝車,
    reinforcement_flag,
)
```

`0x08093C09` 在 confirm 前已经把以下值整理好：

- `local+0x0C` = 本次随军携带后的 `発石車` 余量
- `local+0x0E` = 本次随军携带后的 `衝車` 余量
- `local+0x10` = carried gold，来自 `0x0801AD90`
- `local+0x12` = carried food，来自 `0x0801AE14`
- `local+0x14` = confirm prompt selector，`0x36B5` 或 `0x36C4`
- `local+0x16` = current city gold
- `local+0x18` = current city food

#### `0x020220E8` 战前 packet

`0x080B8E10` 不直接在 caller stack 上改 packet，而是先把 caller packet 拷到 global work area `0x020220E8`。
`0x080B64EC` 是这一步的 copy helper。

```text
+0x00 u8  flags
+0x01 u8  source_city
+0x02 u8  mode/type selector
+0x04     officer_triplets[5][3]   ; u16 x 15
+0x22     unit_type[5]             ; u8  x 5
+0x28     troop_count[5]           ; u16 x 5
+0x32 u16 city_soldiers_stock
+0x34 u16 city_horses_stock
+0x36 u16 city_弩_stock
+0x38 u16 city_強弩_stock
+0x3A u16 city_連弩_stock
+0x3C u8  city_発石車_stock_if_relevant_else_0
+0x3D u8  city_衝車_stock_if_relevant_else_0
+0x3E u8  city_土木
+0x3F u8  city_山賊
+0x40 u8  officer_cap
+0x41 u8  unit_cap
+0x42 u16 candidate_count
+0x44 u32 candidate_list_ptr       ; 固定指向 0x020106A8
```

`0x080971F4` 的 candidate-list builder 也已经 exact：

- 若 `flags & 0x04 != 0`：
  - `count = 0x0800A9E4(0x20, city, 0x020106A8)`
- 若 `flags & (0x08 | 0x10 | 0x02) != 0`：
  - `count = 0x08096738(city, 0x020106A8)`
- 否则：
  - `count = 0x0800A9E4(0x10, city, 0x020106A8)`

写回：

```text
packet.candidate_count    = count
packet.candidate_list_ptr = 0x020106A8
```

`flags / mode selector` 目前已切到 jump-table 级，但尚未全部人话命名：

- mode 0 -> `0x080972DE`
- mode 1 -> `0x0809735C`
- mode 2 -> `0x08097322`
- mode 3 -> `0x0809727C`
- mode 4 -> `0x0809735C`
- mode 5 -> `0x08097322`

#### `0x080B8E10` 编成 editor

`0x080B8E10` 是战前编成 editor runner。
它把 mutable packet 绑到 `0x020220E8`，同时挂接 UI object `0x0201CE48`。

当前已切开的 exact 阶段：

1. `0x080B87DC`
   - 条件：`packet+0x44` 指向的 candidate list 首项不是 `0xFFFF`
   - 作用：`部隊を編成` 阶段
   - 相关可见文本：
     - `0x080FDF50 = 部隊を編成%s`
     - `0x080FDEEC = %sを選んで下さい`
     - `0x080FDF08 = 大将`
     - `0x080FDF00 = 副将`
     - `0x080FDF10 = 太守は副将に%s`
   - 其内的 `0x080B8580` 是 commander/deputy picker
2. `0x080B8BD4`
   - 作用：`兵数・兵科` 阶段
   - 可见文本：`0x080FDFB0 = 兵数・兵科を選んで下さい`
3. `0x080B8DD8`
   - 作用：最终编成确认
   - 可见文本：`0x080FDFF4 = 編成はこれで`
   - 使用 `0x080B0138` 做 yes/no confirm

返回约定：

- `0xFFFF` = cancel
- `0xFFFE` = 第二条 sentinel path
- 其他值 = 已 resolve 的出征主 officer / formation subject

另外，攻城兵器分配的两条提示文案也已对上：

- `0x080FE088 = 誰に攻城兵器を配備しますか？`
- `0x080FE0C8 = どちらを持たせますか？\n        衝車   発石車`
- `0x080FE0A8 = 残りの兵器分配を中止しますか`

#### launch 前 side-effect / final apply

`0x08093388` 是最终 launch wrapper。
它把 caller 已确认的输入打包后，串起“出征前 side-effect -> source city 扣减 -> immediate battle handoff 或 deferred/pending return”。

其本地 frame 的高层语义是：

```text
byte0  = src_city
byte1  = dst_city
half2  = editor_ret
half4  = carried_gold
half6  = carried_food
byte8  = remaining_発石車
byte9  = remaining_衝車
halfA  = reinforcement_flag
byteC  = src_force
byteD  = dst_force
```

调用顺序：

```text
0x08096678(src_force, dst_force)
-> 0x08097734(src_city)
-> 0x080969F0(src_city, dst_city, editor_ret, gold, food, rem_catapult, rem_ram, reinforcement_flag, 0)
-> if reinforcement_flag == 0:
       0x080930C0(src_force, dst_force, src_city, dst_city)
   else:
       0x080932F0(src_force, dst_force, src_city, dst_city)
```

这里必须额外记一条边界：

> `戦争` 不是“确认后必定当回合立即切进 battle scene”。

当前静态证据已能确认：

- `0x080930C0` 是 attack launch tail
  - 其公共尾部会调用 `0x080B9EC8`
  - 然后置 `0x02013500 bit 0x00020000`
  - 因此它属于 **immediate battle-scene handoff** 路径
- `0x080932F0` 是 reinforcement / support launch tail
  - 若 `dst_city.owner_force != src_force` 且 `current_city_work[0x10] == 0`：
    - 追加文本 `城に立て篭りました`
    - 调用 `0x080B9EC8`
    - 置 `0x02013500 bit 0x00020000`
    - 这时同样属于 **immediate battle-scene handoff**
  - 若 `current_city_work[0x10] != 0`：
    - 只追加文本 `軍は\n迎撃してきました`
    - **不调用** `0x080B9EC8`
    - 直接返回
  - 若 `dst_city.owner_force == src_force`：
    - 也不会走 immediate battle handoff

因此从工程上必须把战争 launch 分成两类：

- immediate battle-scene handoff
- deferred / pending war-state return

不能把 `0x08093388` 之后统一建模成“本回合立即进图”。

### 战略 COM 月度顺序与目标规划调用节奏

月度势力调度和 `0x0800FF0C` 的完整直接调用链如下：

```text
0x0807F4D4 -> 0x080635F0
  if !(0x02013500 & 0x20):
      0x0806360C -> 0x08062EA0
          0x08062F38 -> 0x08064ECC
              0x08064EFA -> 0x08062260(mask=0x20, excluded=0xFF)
              -> byte 0x020106A0
      0x08063610 -> 0x08062F74
          -> byte 0x02013506 = 0
          -> valid force list at 0x02013507, terminated by 0xFF
          -> 100 rounds of two 0x08071500(count) calls and swaps
  else:
      preserve 0x020106A0 and resume from 0x02013506
  -> 0x0807F504 -> 0x0801A82C -> 0x0801A83E -> 0x0801A11C
```

`0x08062F74` 按势力编号 `0..20` 扫描，只有 `0x080609B0(force) != 0xFFFF`
且 `0x08060A40(force) != 0xFF` 才写入顺序表。fresh 分支固定进行 100 轮交换，
每轮先后调用两次 `0x08071500(count)`；Python 不再使用 SFC 的君主能力速度排序。
`0x080635F0` 的 bit `0x20` resume 分支不推进月份、不重建计数缓存，也不重新洗牌。
上层 `0x0807F4D8` 在 bit `0x20` 与 bits `0x7000` 全部置位时跳过
`0x0801A82C`；`0x0801A82C` 在 bit `0x80` 置位时跳过 `0x0801A11C`。

`0x0801A11C` 从 `0x02013507[0x02013506]` 取势力，写
`0x0201069C=current_force`，再把 `0x080609B0(current_force)` 写入
`0x0201069E`。无效势力、`0x08061604 != 0` 或 `0x08060A40 == 0xFF`
均直接汇入 `0x0801A4B8`。普通势力每个条目执行两次 `0x0800FF0C`：

```text
0x0801A2AE -> 0x0800FF0C                 # 外层
0x0801A3AA/0x0801A3E0 -> 0x08019FA8
    -> 0x0801A06E -> 0x0800FF0C          # 嵌套
```

`0x080615D0 != 0` 的特殊势力仍执行外层调用，但 `0x08019FA8` 跳过嵌套
`0x0801A06E` 与 `0x08012968`。当 `0x02013500 bit 0x00020000` 置位时，
`0x08019FA8` 还会经 `0x0801903C` 扫描 `0x0200F3EC` 前六个武将；若扫描结果
非零且 global bit `0x04` 置位，也在嵌套 planner 前返回。所有正常完成和上述
跳过分支最终在 `0x0801A4B8` 把 `0x02013506` 加一；新索引指向 `0xFF` 后，
`0x0801A4E0` 写 `0x0201069C=0xFF`、`0x0201069E=0xFFFF`。

`0x0800DCEC(force, arg=3)` 只读取缓存 byte `0x020106A0`，不调用
`0x08062260` 重算。返回值语义是“非零继续 caller、零值提前结束 caller”；准确 gate 是：

```text
if 0x080615D0(force) != 0: return 1
if byte[0x020106A0] <= 9: return 1          # 不消耗 RNG
rank = 0x080068E0(0x080609B0(force))
roll = 0x08071500(3)
if rank > roll: return 1                    # 不调用第二次 RNG
if 0x08071500(arg) == 0: return 1
return 0
```

`0x0800FFD8` 对该返回值执行 `cmp r0,#0 / beq epilogue`，所以只有
`rank <= first_roll` 且第二次结果非零时才停止本次 `0x0800FF0C`；special force、
缓存计数不大于 9、rank 大于首轮或第二轮为零都继续 planner。`0x080068E0` 先经
`0x080067C4(officer)` 取得 runtime-A record，读取 `+0x12` halfword rank index：
`index > 0x023A` 返回 `0`，`0x01CD < index <= 0x023A` 返回 `3`，其余返回
`u16[0x08219A40 + index*2] & 3`。

全局 RNG 的精确实现为：`0x08071498` 从 `0x020111BC` 读取 32 位 seed，写回
`seed = (seed * 0x41C64E6D + 0x3039) & 0xFFFFFFFF`，返回
`(seed >> 16) & 0x7FFF`；`0x08071500(n)` 在 `n==0` 时返回零且不推进 seed，
否则返回该 raw 值对 `u16(n)` 取模。Python、长程录制 RNG、战场审计和 fixture
生成器均保持这一次数、顺序和完整 32 位状态，不再截断到 31 位或直接用 seed 取模。

`0x0806202C` 的参数桥固定为
`(mask_u16, base_or_excluded_force_u8, candidate_force_u8)`；两个直接 caller
`0x080621D6` 与 `0x08062300` 都按此方向传参。mask 位语义为：

- `0x01`：候选的 `0x080609B0` 必须为 `0xFFFF`，并跳过 `0x0806202C`。
- `0x02`：base 到 candidate 的 `0x08061DA0` 同盟期限必须非零。
- `0x08`：candidate 的 `0x08061604` 必须非零。
- `0x10`：base 到 candidate 的 `0x08061DA0` 同盟期限必须为零。
- `0x20`：candidate 的 `0x08061604` 必须为零。
- `0x40`：`0x080627F8(candidate, 0xFF)` 整行扫描必须为零。

`0x08062260` 的固定 mask caller 是：月度/载入/叛乱缓存刷新
`0x08064EFA/0x08065C58/0x080675FC` 使用 `0x20`，COM 同盟与主动战争 gate
`0x0808F48A/0x0808F534` 使用 `0x30`，劝告 fallback 的
`0x080A7702/0x080A7714` 分别使用 `0x20/0x02`。`0x0806212C` 的直接固定
mask 使用点是 `0x0809E03E:0x70`、`0x0809E0F2:0x62`、
`0x0809E6E2:0x60`、`0x0809E9EA:0x60`、`0x0809EA96:0x22`、
`0x0809F806:0x00`、`0x080A65AE:0x30`、`0x080A6974:0x30`；
`0x08062234` wrapper 的固定 mask 使用点是 `0x08018FA0:0x00`、
`0x08065B50:0x00`、`0x08066954:0x01`、`0x08067484:0x01`。

Python 已把月度缓存、势力表、200 次 RNG 调用、resume index、sentinel epilogue、
外层/嵌套 planner 和全部上述 mask caller 接入实际回合路径并由 ROM body hash、
direct caller、BL sequence、literal、fixed RNG 与 raw-state 差分审计。relation-scan
候选还必须满足候选 force raw `+0x2A != 0xFF`（`0x08061604` 非零）；这不是可省略的
状态筛选。

fixed-seed 长期验证覆盖六个真实剧本各 36 个月，共 216 个月；实际执行 planner
4238 次、决策 2129 次、RNG 请求 436510 次。每次 `force+0x08/+0x09` 变化均能归入
planner 写入、同盟/战争消费、势力退场清理或载入同步；unexplained change、raw
mismatch、stale slot、初始 owned-officer 链异常和运行中链异常均为 0。四个锁定
fixture 的 summary/monthly/RNG/load-check SHA-256 分别为
`c66d2b9bc01056064ff65ad2ef6fb65fd3bb47f4f9287c95789bc6cc78195841`、
`a2f335b831934385bddc5d51378f4183a25a3287f8d3f7c97c115d300068d890`、
`0a5a4363efa5999ab7ebd2d5b9e348efdc843ed18654b399a4a7e693d1b0837a`、
`5271526a75d636ed240e77e768f0b225b40594e51813956402365d4020c044a3`；
manifest SHA-256 为
`d558de26f986129d4c6d96f072cd9f4093bb9a389bbac097deaf3ec74f9a6bbd`。

相同初态、相同 RNG 的 BizHawk 月度差分已执行两次并得到完全相同的 trace：
SHA-256 `21F48AEFB146B417F638BBDC3C5761836F53E16DE2DA476012217F1147E59B3D`，
覆盖 27 次 planner、56 次 RNG 调用和 8 次陈旧 attack-slot 清理；每次调用比较 RNG
参数、结果、seed-after 与 21 个势力的 `+0x08/+0x09`，mismatch 为 0。仓库只保留
`gba_monthly_target_planner_trace_audit.py` 的紧凑证据，不保存 ROM、WRAM dump 或模拟器
状态。该差分闭合的是本节已声明的 target planner 范围，不代表整个战略 COM 已闭合。

当前 Python 的 immediate handoff 默认只 materialize active battlefield 并返回
`battle_scene_ready=True`，供玩家手动或从军事菜单恢复指挥。COM 或自动结算调用会显式传
`auto_resolve_battle=True` 进入 `gba_battle_scene_main_loop()`；战斗结束后由
`gba_battle_apply_strategic_settlement()` 写回战略层：

- 目标城 owner 改写后同步攻守双方 `Force.cities`、`head_city_id`、`capital_city_id`。
- 败方无城且没有放浪 pending city 时，清空势力 runtime head/capital/ruler/target descriptor 与 `force+0x08/+0x09` COM 目标槽，并移除其他势力指向它的联盟、战争、通商和共同作战目标引用。
- 被俘武将仍保留原 `force_id`，用于 city `+0x08` captive overlay 和 捕虏外交扫描；他们不再计入在职武将列表。
- 已决战斗清空 `state.battle`，并同步清掉 raw `0x02013500 bit 0x00020000`；未决 ready launch 保留该 handoff flag 供战场恢复。
- CLI 手动 `戦争` 命令以该 GBA handoff 结果为准；ready launch 进入战场指挥，不再调用旧 `BattleEngine`。
- `game_loop._main_turn_loop()` 在载入月初、每个势力行动后、月末事件后都会调用 `_handle_victory_if_any()`；玩家侧 `_human_turn()`、`_city_management()`、`_manage_city()` 嵌套菜单与手动 `戦争` 返回点也会检查同一入口。一旦 GBA 战后结算留下单一存活势力，CLI 立即显示统一画面并停止，不再执行后续菜单、后续势力或统一后的月末事件。
- 新游戏的 `TurnManager` 会在玩家势力选择完成后创建，并使用最终 `player_force_ids`；显式传入 `[]` 会保留为空列表供全 COM autorun 使用，只有省略参数时才默认 `[0]`。
- `TurnManager.process_turn()` 在生成行动顺序前和月末事件后只按城市当前 owner 重新同步 `Force.cities`；`_collapse_officerless_forces()` 当前不把有城无活动在职武将的势力合成为中立，也不生成城市转属事件。无城且没有放浪 pending city 的势力仍由 cityless-force cleanup 清空 head/capital/ruler/target descriptor。月推进后会复位 `Officer.has_acted` 与 `Force.turn_days_used`，普通行动留下的 runtime-A `0x4000` 通过已解码的 `0x08007A70` clear helper 清除，并同步 `Officer.item_flags`、单武将 runtime-A raw record 和 live `0x02013A88` 表；带 `0x8000` assignment、`0x1000` timed-task、`0x0100` strategy guard 或非零 `status_b04` 的记录保留忙碌状态。
- `execute_strategic_com_turn(... allow_war=True)` 遵循上节的月度与单势力 cadence：先执行 `0x0801A2AE` 外层 `0x0800FF0C`，普通势力再经 `0x08019FA8 -> 0x0801A06E` 执行嵌套 planner；`0x08015E20` profile/自动外交前缀只在其 ROM gate 允许时执行。两个 planner 调用共享月度 `0x020106A0` 缓存但各自保持原始 RNG 分支。之后 `0x08019B4C -> 0x08019BDE -> 0x0808F630` 每势力条目只尝试一次战争/同盟 selector。`0x08060AAC(force, value)` 写 `force+0x08` 同盟目标，`0x08060AFC(force, value)` 写 `force+0x09` 主动攻击目标；目标写入、清理和消费边界见本章后续各节。
- `0x0801AA80(city, selector, kind, dst)` 的完整候选拼接顺序已经固定。它先以 `0x080A8960(city)` 取得 owner 和 `0x080609B0(owner)` 取得主将；当原 selector 的 `0x3000` 两位均未设置、`0x08062344(owner)` 等于当前 city 且 `0x08008E84(head)` 为零时，先把主将写入候选表，这一步不套用 kind capability mask。随后才把 selector 与 `0x1020` 合并；`kind=0x12..0x29` 分别转换为 `1 << (kind-0x12)`，经 `0x0800A7D0` 追加满足能力位的 city-chain 候选。ROM 不在主将与 city-chain 两段之间去重；候选非空且 `kind != 0xFF` 时，对合并表调用 `0x0800BE30(list, kind, 0)` 稳定排序。直接调用点依次为 `0x0801AAD2 -> 0x080A8960`、`0x0801AAE4 -> 0x080609B0`、`0x0801AB0E -> 0x08062344`、`0x0801AB26 -> 0x08008E84`、`0x0801AB3A -> 0x080609B0`、`0x0801AB7C -> 0x0800A7D0`、`0x0801ABA8 -> 0x0800BE30`。因此 `selector=0x10, kind=0x12` 时，owner 主将可能在没有 capability bit `0x0001` 的情况下入表；能力位只过滤随后追加的 `0x1030` city-chain 候选。
- `0x0800D130` 自动同盟包装和 `0x0800CF40` 自动进物包装的 ROM 边界已固定审计：`0x0800D130` 由 `0x080160B6` 调用，`0x0800CF40` 由 `0x0800D200/0x0801616E` 调用。当前实现已接入 `0x0800D130` 前置分流：当前势力 head-officer city 先经 `0x08062344`，target->current 关系 `<=59` 时进入自动同盟 packet；关系更差时要求 target summary 不小于 current summary 的一半，并且一到两次 `0x08071468(current->target relation)` 未命中后才委托 `0x0800CF40` 自动进物。两条 wrapper 已按初始段 staging `0x0200EA94`：`+0x28` command marker、`+0x01` target force、`+0x00` target head-officer city。`0x0800DBC8` 记录 `0x08060A40` head city、`0x080A821C` owned-city 链和逐城 `0x0801AA80(city, 0x10, 0x12, dst)` 追加到 `0x020106A8` 的 pre-sort halfword 候选；`0x0800DB3C` 已接入该 wrapper 的 `0x0800BE30(list, mode=3, flag=0)`：`0x0800DBC8` 把 `r0=3` 作为 `0x0800DB3C` sort selector，把 `r3=1` 作为 selector limit；`0x08008B60(mode=3)` 分发到 `0x08006D3C` effective politics，`0x0800BAD0` 按分数降序稳定排序，再执行 `min(1, count)` 截断。后续 selector/result negotiation path 的 `0x080A0C98` result setup 已可执行：mode `0/1/2/6/default` 读取 `0x0200EA94+0x01/+0x08/+0x1D`，按 ROM 关系/政治/随机公式计算结果，并执行 `0x08062D18` priority target 与 `0x080615D0` special-force 尾部调整；surface 继续审计 scratch 字段、mode cases、BL 目标、`0x0200EA94` literal 和分支半字；`0x080A140C` 也已固定为 ROM 审计 surface，覆盖完整 `0x080A140C..0x080A1854` 函数范围、BL 目标、scratch/result-byte literal、`0x081F8528/0x081F8532` 表 literal、分支半字与返回序列；其内部 `0x080A13C4` helper 已闭合为可执行 scratch 读取并委托 `0x080A0F84`；普通势力目标的自动 wrapper 已接入 `0x0800FC0C -> 0x0200E890` materialization、`0x0809C488(0)` 和关系/同盟尾部；special-force 目标的 `0x0809DCCC -> 0x0809CB98 -> 0x0809CA70 -> 0x080C6478` 已接入显式同步输入和 shared presenter/tail 状态桥，不以手动同盟/进物命令代替；其中 `0x0809C488(0)` 已固定为 ROM 审计 surface：读取 `0x0200EA94+0x1D/+0x20/+0x26/+0x28`、`0x0200EA94+0x08` 和 `0x0201069C`，返回码仅 `0`、`5`、`0xFF`，precheck 依赖已闭合到 `0x080A095C` mode-3 helper；`0x0809BB38` 已闭合为 mode `0/1/5` precheck，其中 `0x0809B844` 已闭合为五项 effective stat 降序组合 helper，`0x0809B9FC` 已闭合为 mode 5 stat-blend 比较 helper；`0x08060A88`、`0x08061170`、`0x08061250`、`0x08061A08`、`0x0806252C`、`0x08071468` 和 `0x0809BDE4` 已闭合为可执行 raw getter / matrix gate / RNG gate / resource precheck helper；`0x0809BEE8` 已闭合为三字节参数 precheck，mode `0/1/2/6` 分别走关系/同盟随机门、硬通过、`0x080A0F84` 进物阈值比较、force `+0x23` 与 city-selector 门，其中 `0x08060EFC`、`0x08060AD8`、`0x08061DA0`、`0x08061D44`、`0x08060C44`、`0x080A8434`、`0x08060B34/0x08062BE8` 以及 `0x080A0F84` 已闭合为 raw-record getter/gate、关系评分 helper 与 present payload value helper；`0x0809C08C` 已闭合为 mode `0/1/2/4/5/6/7` precheck，包含 `0x08070FB0` 整数平方根、`0x08071194` capped subtract、`0x080CBB6C` signed quotient，以及 mode 7 对 `0x0200EA94+0x1C` 的 marker 写入，mode `3` 委托可执行的 `0x080A095C`；`0x080A10DC` 已闭合为可执行 switch，case 0/1 分别返回金/粮的请求上限，case 2/3/5 使用 ROM 表 `0x081F8514=(15,25,35,20,2500,3500)` 和 `0x081F8520=(20,21,255,19,0,0)` 计算 `min(arg2 // ratioA[index] + 1, report_level(city, ratioB[index]) 或其半值)`，case 4 与大于 5 的值进入 ROM sentinel 并在 Python 中显式拒绝，其中 `0x080A8564/0x080A8644/0x080A8724` 已闭合为 city raw record `+0x12/+0x14/+0x16` halfword getter，`0x0800F1F4/0x0800F278` report-value helper 链已闭合到可执行分支体，内部 `0x0800E828/0x0800EA60` 及共享 `0x0800E4F4/0x0800E340` 按 ROM `0x0200E890` work row、`0x0201345C` 剧本年月、report-cache metrics、profile coefficient 和默认值表执行，调用方仍必须先按 ROM 调用路径 materialize `0x0200E890` scratch，`0x080AAC68` 已固定为 selector/table surface，其中 `0x080A9E70` runtime-halfword branch 已闭合为 city raw record `+0x32/+0x34/+0x36/+0x38` halfword getter，`0x080AA710` flag-param branch 已闭合为 city raw record `+0x56` bit test，`0x081F8758` direct callback branch 已闭合为固定 offset/width 的 city raw record getter 表；成功同盟落账 `0x0809FC68` 已由共享 helper 建模。
- 特殊势力分支的同步顺序由 wrapper 本体固定。自动进物先在 `0x0800D028` 调用 `0x080A140C(0,0)`，`0x0800D030 cmp r0,#0 -> 0x0800D032 bne`；零结果沿 `0x0800D034..0x0800D03C` 清 `0x0201069C` 并直接返回 `0`，不会到达共享交涉。只有非零结果才继续到 `0x0800D05E mov r0,#1 -> 0x0800D060 BL 0x0809DCCC`；自动同盟对应 `0x0800D334 mov r0,#1 -> 0x0800D336 BL 0x0809DCCC`。关系/同盟 tail 位于 BL 返回之后。`0x0809CB98` 的选择循环调用 `0x0809CA70`，后者在 `0x0809CB5E` 同步调用 `0x080C6478`。因此 Python 必须先且只执行一次 wrapper prefix；若自动进物 payload 为零就同步完成，不请求 UI 输入。确实到达共享调用但没有 `0x0809CA70/0x080C6478` 选择结果或 `0x0809DCCC` presenter/tail raw 状态时，才保留 pending，且不写关系、同盟、result-force clear 或 wrapper return。
- `execute_strategic_com_turn()` 在实际到达上述共享等待点时保存 current/target force、wrapper/mode、已排序使者、prefix 后 scratch packet、outer `0x0800FF0C` 结果、cadence、city buffer 和 prefix 后精确 RNG resume token。无 provider、部分输入、错误势力或 RNG 状态不一致均保持原 continuation；重复轮询不调用 RNG，也不执行 `0x08012968` city-buffer tail、`0x08019B4C` 战争/同盟 selector 或 action apply。provider 必须同时给出 `special_result_code_0809cb98_kwargs` 与 `shared_core_0809dccc_kwargs`；实现先在 state/RNG 深副本完整跑到 aggregate pending 为零，才在真实状态执行一次。完成后直接消费保存的 pre-shared trace、packet 与 city buffer，不重跑 wrapper prefix、外层 planner、tribe decay、front gate 或候选构建。
- `TurnManager.process_turn()` 和 `SangokushiGame._main_turn_loop()` 分别保存 force-order index continuation；等待期间不做月末 epilogue、不复位行动态、不推进年月。显式输入完成后从同一势力恢复，再处理剩余势力和月末。focused audit 覆盖首次等待、重复等待、部分输入、错误势力、错误 RNG、完整恢复、关系/同盟 tail、outer-planner 单次性、TurnManager/GameLoop 月份阻断和恢复。
- `StrategicAI` 的 GBA COM 战争/同盟上层路径对应每 turn 一次的
  `0x08019B4C -> 0x08019BDE -> 0x0808F630`。`0x08019BDE` 先执行
  `0x08071468(0x1E)`；未命中时不进入 `0x0808F630`，也不写这一族 scratch。命中后
  `0x0808F630` 的准确顺序是：把当前 force `+0x02` head city 写入 `0x0201C248`；
  head city 为 `0xFF` 或 `0x080627F8(current,0xFF)` 表示已有任意战争时直接返回，且此时
  尚未清 `0x0201C246/+C247`；通过后才把这两 byte 清为 `0xFF`，再读取 force `+0x09`
  主动攻击槽与 `+0x08` 同盟提案槽。两槽都有效时调用一次 `0x08071500(2)`，零选
  `+0x09/mode 0`，非零选 `+0x08/mode 1`；只有一个槽时不调用 RNG。选中目标立即写
  `0x0201C246`，两槽都空则保持 `0xFF` 返回。
- 选槽后的共同前置门按顺序要求目标通过 `0x08061D6C`、`0x08061604`，目标不等于
  current force，且目标 `+0x02` head city 有效。mode 0 随后经
  `0x0808E2AC -> 0x08015DEC/0x08015C50` 解析目标城并把结果写 `0x0201C247`；解析失败
  保留 `0xFF` 并返回。mode 0 的 child gate 为 `0x0808F528`，mode 1 为
  `0x0808F480`；静态落点为 `0x0808F7B0 -> 0x0808F480`、
  `0x0808F7C6 -> 0x0808F528`，两支成功后都经 `0x0808F7E2 -> 0x0808E2F0`，不是
  绕过该 helper。`0x0808F630` 函数体 SHA-256 为
  `276be6636cdceea18a950d50846bf5f8bdc16adbc1b820e1ced83751711af7ec`。
- `0x0808F528` 与 `0x0808F480` 共享 `0x08062260(current,0x30)>1`、同盟期限为零、
  目标仍有 head city 和双方无既有战争。主动战争还要求 `0x0808F100` 有源城、
  `0x08062BE8 > 49`，且源城 `0x080A8724` 最大兵士大于 49；同盟提案要求关系
  `<=0x32`，并由 `0x0801AA80(0x0201C248,0x10,0x12)` 产生至少一名使者。mode 1
  最终作为 `StrategicAction.ALLIANCE` 进入 `0x0809DF74 -> 0x0809DA84 -> 0x0809DCCC`，
  不进入 `0x08093388` 战争 packet；mode 0 在共同后置门通过后才进入 `0x0808F1D8`。
- `0x0808E2F0` 是两条 action path 共用的后置门。入口先把 10-byte
  `0x0201C23A` 与 2-byte `0x0201C244` 全部初始化为 `0xFF`；随后要求 current force 的
  `0x08062344` city 有效、`0x080D058C(0x10,city)>6`。`0x0808DD44` 选出武将后写
  packet `+0x02` halfword，失败时保留这次之前的写入；`0x0808DF64` related count 必须
  大于 4；然后依次写 selected-target valid word 到 `+0x04`、current-force valid word
  到 `+0x06`，`0x0808E14C` 若选出第三势力则写其 valid word 到 `+0x08`。mode 0 的
  alternate target city 写 UI packet `+0x01`，最后 caller-owned `0x0201C247` 写 UI packet
  `+0x00`。任何失败都保留截至该点的 partial scratch，不清回默认，也不自行改选目标。
  `0x0808E2F0` 函数体 SHA-256 为
  `b67145ff22a0a0d2bd8bf87be902e721ea94e484a7f8518e579fbbb9e1fe33c3`；focused failure
  matrix 固定 chance miss、head-city、已有战争、双空槽、target valid/status/self/head、
  mode child gate 和 partial packet 的原始返回顺序。
- `0x080A095C` 已闭合为可执行 helper：读取 `0x0200EA94+0x08` selected envoy，经 source/target head city、`0x080AC2FC(1, city)`、`0x080AC458(4, city)`、contact bit0、force summary、relation、selected-envoy politics 和 profile distance 逐层判定；`0x080082AC`、`0x080A0888`、`0x080AC2FC`、`0x080AC458` 已分别闭合为 profile halfword getter、邻接势力强度累计、全城 selector count 和邻城 selector count。
- `0x08009040(officer)` 是“该武将是否为所属势力首将”的判定，不是 linked-root 判定。调用链固定为 `0x08009040 -> 0x08009000 -> 0x08006F48/0x080609B0`：`0x08006F48` 取 owner force，owner 为 `0xFF` 时 `0x08009000` 返回 `0xFFFF`，否则 `0x080609B0(force)` 读取 force raw `+0x00` 的 `head_officer_id_u16`；最终仅比较该 halfword 是否等于输入 officer。ROM body SHA-256 分别为 `0x08009000..0x08009040 = d3e4ae0739f934c14a315ad16b44daa7c4730356729100d0a6efba06a6d41be5`、`0x08009040..0x08009070 = ba53189551be0a97f6a949830fdd480f155ffb0bf356ad2a7e0c0106e6cbe4be`、`0x080609B0..0x080609E4 = ca5f8d94cbf2e51cd767c12a1789dbe1c6009fe00585772d623fa4c7231fa9d7`；BL 锚为 `0x08009010 -> 0x08006F48`、`0x08009024 -> 0x080609B0`、`0x08009050 -> 0x08009000`。势力君主与 raw 首将不是同一武将时，只排除 raw 首将，君主仍按普通候选处理。
- COM 目标城由 `0x08015DEC/0x08015C50` 形态的 owned-city 链和邻城扫描选择。每座源城先经 `0x080130DC(source, buffer, mode=3, max=10, threshold)` 候选计数，`threshold = 0x08013080(0x0201069E) = ((hidden_slot1 + hidden_slot2 + 7 - hidden_slot0) * 4) + 10`；计数使用 `0x0800A9E4/0x0800A5CC` 的 `0x20` 或 `0x1020` selector，包含 `0x08008E84` 排除和所属势力首将排除。`0x08008E84` 按 ROM `0x080079CC(officer, 0x4000)` 读取 runtime-A status word，live raw record 已物化时以 raw 为准，`item_flags` 只作为无 raw 合成对象的镜像。`mode != 0` 分支会按 `min(count, max(resident_count - 1, 0))` 截断，因此 COM 前线调动与战争源城选择会在有敌邻且有兵源或可征兵的城市保留至少两名武将；这条计数规则本身不证明存在空城接收。候选目标再经 `0x08015694` 形态评分；其中百分比缩放调用 `0x080710A0`，即 `0x0807104C(value, percent, 100)` 的 low-u16 包装；source-shape 加成先由 `0x0800DAE8` 按 `0x081E4E2A` 表长 clamp 后读取 `0x081E4E2C`，再由 `0x0800DAAC` 按 Thumb `mul` 的 low32 乘积调用 `0x080CBB6C(product, 0xFFFF)` 有符号除法并返回低 16 位；shape 加成调用 `0x08071544`，即 `value + min(0xFFFF - value, addend)` 的 low-u16 饱和加法；target-shape 权重位于 `0x08015B52`，先将 `candidate_count * row0 * 10` 经 `0x080CBB6C` 除以 category row sum，再经 `0x0806AC84` 封顶 100，读取 `0x080A8EC4` city class 后返回 `(weight + city_class * 25 + 25) >> 1`。最终源城候选由 `0x0808F100` 过滤，包含 `0x080AA790(city)` 的 city+0x56 `0x0300` 阻塞位、`0x080A8724(city)` 兵士字段，以及 `0x080D058C(0x20, city)` 的 owned-officer 链计数。
- active path 的 `0x0808F1D8` 生成源城、编成和携行资源，交给 `gba_war_launch_apply(..., auto_resolve_battle=True)` 进入本地战斗主循环。多源城选择 `0x080AFA4C -> 0x080C50D8` 已按 COM 自动确认路径接入：`0x080C3C20(0)` 清空 selector cursor，初始 index 保持 `0`，`0x080C50D8` 返回 `list[0]`。主动战争 packet 由 `0x08096CC0(mode=3)` 设置 `flags=0x49`、officer cap `10`、unit cap `5`，candidate list 由 `0x08096738` 从 `0x0800A9E4(0x20, city, list)` 结果中过滤 `0x08009040` 所属势力首将和 `0x08007B9C` runtime `0x0100` 条目。
- `0x080B8E10` 的 mode 3 编成使用固定 raw-key auto-input 表面，并逐步记录 `0x080C609C -> 0x080C6478` selector、`0x080010CC(0, 0x0F, input_mode)` input wrapper、`0x08002104` repeat gate、`0x0200DCE0/DCE2/DCE4/DCE8/DCDC` 输入缓存字段；方向键和确认键按 GBA raw key 位记录。commander selector `0x080B87DC`、callback `0x080B673C`、officer write helper `0x080B8424`、commander cells `0,3,6,9,12`、confirm cell `0x0F`；troop selector `0x080B8BD4`、callback `0x080B6888`、逐 row 确认兵数 cell、troop numeric input `0x080B7288 -> 0x080B1064` 选择 row 最大值，最后确认 row `col=2` 的 done gate `0x080B7068`。这些 raw-key selector input 和 row input 状态写入 launch packet；`0x080B8E10` 返回后的携行资源初始值为金 `0`、粮 `1`、投石车 `0`、冲车 `0`，该资源块没有 ROM RNG 调用，mode 3 成功确认的 editor return 为 `0xFFFE`。当前 runtime 由 `gba_war_formation_editor_state_machine()` 闭合 mode 3 editor states 与 0x48-byte prebattle packet，`strategic_ai_audit.py` 覆盖候选过滤、selector raw-key/input cache 地址记录、numeric input、done gate 和 `0xFFFE` 返回。
- 战争之外，ROM-backed COM 主路径执行 `0x08019FA8` 的 city-buffer tail、`0x08012968/0x08012B74` 城市缓冲分派和 `0x0801A084` inline city-command loop。普通调动链为 `0x0801A072 -> 0x08012968 -> 0x0801256C -> 0x08012946 -> 0x08092564`；`0x0801256C` 在 `0x0801265A/0x08012666 -> 0x080A8960` 读取邻城与当前城 owner，owner 不同即跳过，且不会到达 `0x08011ECC/0x08092564`。整部 ROM 的 `0x08092564` 直接 BL caller 只有 `0x08012946`、`0x08015338`、`0x08092C3A`，后二者属于玩家/命令/UI 移动族，ROM 也没有 `0x08092565` raw callback pointer。因此该普通 COM 调动链不能取得中立城。另一路 `0x08015E20 -> 0x0801621C -> 0x08010BA4` 也由 `0x08010B08` 的异 owner 且驻将数大于一 gate 排除空城，并因“驻将数大于一”与 `0x0809ACA0` 城市转属特例要求的 selector-count 等于一互斥，只能迁移成功登用的武将。旧 `cmd_gba_move()` 相邻中立城接收、同势力空城迁移和单势力清图逻辑只属于外部/兼容策略 surface，不作为 `allow_war=True` 的 GBA COM 通过证据；当前已审计的正常 COM 调动和跨归属登用路径都没有中立城占领 fallback。
- 已执行非战争 COM 主链中的八个条件 surface 已按实际 caller/mode 收口，不再依赖测试开关或预制下层结果：
  - `0x080109B0` 的直接 caller 只有 `0x08011C14`。`0x08011BE8` 第二个 gate 返回零时进入 child-B；城市扫描命中后无条件调用 `0x080108DC(city)`，只有测试显式给出该 helper 的结果时才替换该次返回。无命中仍按原扫描分支返回，不补造招募目标；RNG 仍只由已解码的两层 chance 和 `0x080108DC` 自身消费。
  - `0x08018798` 的直接 caller 只有 `0x0801A0E4`，位于 `0x0801A084` 城市循环。live 路径执行 prefix、`0x0801886C..0x08018C5C`、`0x08018C5C..0x08018D5C`、`0x08018D5C..0x08018E2A`、`0x08018E2A..0x08018E96` 五段并到达 epilogue，返回后继续下一个 city byte；prefix-only surface 的 `planner_tail_pending` 只表示“尚未拼接后段”的诊断状态，不是 live caller 的未实现分支。
  - `0x080942D4` 的直接 caller 只有 `0x08018C58` 与 `0x080947DC`。资源、人口、民忠、山贼/土木、驻兵、force summary、武将行动位和 city `+0x56 |= 0x0400` 写回顺序保持既有 exact apply；selected-special 分支还按 `0x0809442A/36/44/50` 执行 `0x080AA960 -> 0x080A8724 -> 0x0807F5B0 -> 0x080B1540`。其中 `0x080F41BC` 对应 reference text `865`，`0x081E1AE0` 对应 suffix `1311`，work buffer 为 `0x0201059C`；`0x0807F5B0` 只调用 `0x080B4FB8/0x0806AC00`，`0x080B1540` 只包装 `0x080B1444`。Python 以同一格式串生成 `strategic_conscript_completed` 玩家可见事件并写入 `gba_last_visible_events/gba_visible_event_history`；这只闭合该 exact completion message，不替代其他通用 formatter/presenter 的硬件边界。
  - `0x0800DB3C` 的直接 caller 只有 `0x0800DC74/0x0800DCD6`。count 为零直接返回零；selector `0xFF` 走 `0x0800BEF4 + 0x0800B1E5`，其他实际 selector 走 `0x0800BE30`；排序后按 `min(limit,count)` 返回，并在截断点写 `0xFFFF`。任意未由 caller 使用的 callback 地址仍显式拒绝，不成为 live fallback。
  - `0x080AC954` 的直接 caller 为 `0x0800F942/0x08012B02/0x08012D1E/0x08012F96`，四处 callback 均为 `0x080AC605`；前两处 mode `1` 升序，后两处 mode `0` 降序。它写 `0x0201059A=0xFFFF`、逐项经 `0x080CBB38 -> 0x080AC604` 写 `0x020101BA` score work，再进入 `0x080AC7C0/0x080AC62C` comb-sort；未知 callback 继续显式拒绝。
  - `0x080C152C` 的直接 caller/模式为 `0x0801A24A(mode=0)`、`0x0801A4B4(mode=1)`、`0x0801A77C(mode=0)`、`0x080C1666(mode=1)`。row `>0x14` 直接返回；其余 row 无条件对 43 城执行 `0x080C126C(row,city,mode)` 并把结果写入 `0x02013500` 对应 grid。per-city kwargs 只用于证据夹具覆盖输入，不再决定是否执行；六剧本 mode 1 与一组 mode 0 raw fixture 均为 native-clean。
  - `0x08012968` 的直接 caller只有 `0x0801A072`。早期特殊势力、城数、`rand(5)`、`0x0801A930`、`0x0800DCEC` 短路保持原样；一旦进入 43 城扫描，必须取得 caller 已由 `0x0800FC0C` 物化的 exact `0x0200E890`，缺失即拒绝，不生成零表。随后对每城执行 `0x080AC5C4`（不属于当前势力或 blocked 的城写零）、执行 `0x080AC954(mode=1)`，按排序结果逐城执行 `0x0801256C`，最终写 `0x020101B8=0xFF`。旧的预制 sorted buffer/score table 注入口已删除。
  - `0x08008B60` 的直接 caller 全集为 `0x08008C88/0x0800ADA4/0x0800BE6C/0x0801E15E/0x0801E710/0x0801EDCE/0x0807680A/0x080909E0/0x080A5D38/0x080C22E4`。low jump table `0x081E179C` 覆盖 mode `0x00..0x10`：五维、忠诚、身份类别、runtime-B task 两个 nibble、`0x0201BA70` 映射、profile 两个表值、runtime-A status `bits4..6`、三项 hidden profile 值和 ROM 年龄公式；high table `0x081E17E0` 覆盖 `0x11..0x2E`：profile `+0x14`、capability/item-effect `0x12..0x29`、性别正反、profile `+0x16`、capability bit28 和 status bit `0x80`；`0x2F/0x30/0x31` 直接分派到 city/owner/assignment，其他 mode 返回零。所有模式均以 raw/profile/work 输入执行，不为缺失表项猜默认值。
- 上述八项的 focused ROM/xref/raw fixture、完整战略审计、六剧本 72 个月与 216 个月 target-slot 回归均通过。接入完整季度根、一月年度根、月度固定尾和当前精确战场计略 RNG 后的长期 RNG 数为 `166955/436510`；这些值包含原生季度/年度/固定尾事件消费。八项只闭合实际非战争 caller 的条件 surface；一月根以外的其他年度/月度事件、完整势力生命周期和通用 UI/硬件边界仍按总账开放。
- 城市归属的实际数据入口是 `0x080AC004(city, new_owner)`。它先以 `0x080A8960(city)` 取得旧 owner；旧 owner 不大于 `0x14` 时经 `0x080ABFA4(old_owner, city)` 从旧势力城市链移除，再固定执行 `0x080ABFD4(new_owner, city)` 追加到新势力城市链、`0x080A8990(city, new_owner)` 写 city `+0x18` owner byte、`0x080AA5A4(city, 0x0800)` 清 city `+0x56`，最后分别执行 `0x080C0F04(old_owner, city, 1)` 与 `0x080C0F04(new_owner, city, 1)`。整部 ROM 的直接 BL caller 全集固定为 `0x0800997E/0x08051FC2/0x080666DA/0x0806712E/0x0808B794/0x0809AD7E/0x080A0764`；`0x080A8990` 来自 `0x08063294/0x080632CA/0x080ABF72/0x080AC052`，`0x080ABFA4` 只有 `0x080AC036`，`0x080ABFD4` 只有 `0x080AC044`。这些 helper 均无 raw Thumb callback pointer。
- 七个 `0x080AC004` caller 的事件族和参数桥接已经逐项闭合：
  - `0x0800997E` 位于共享城市插入 helper `0x08009924(city, officer)`。`0x0800994A -> 0x080A827C(city)` 必须返回 `0xFFFF`，随后 `0x0800995E -> 0x080AA7C8(city)` 必须非零，才以 `r0=city`、`r1=u8(0x08006F48(officer))` 调用 `0x080AC004`；因此此分支的旧 owner 是 `0xFF`，语义是“第一名归属武将插入无主空城时建立城市 owner”。`0x08009924` 的 17 个直接 caller 分属：`0x08009D94/0x08009EE4/0x08009F48` 武将城市上下文迁移、`0x0800A0BC` 登用迁移、`0x0800ADE8` 俘虏逃亡、`0x08011838` 战略 COM 俘虏返还/交换、`0x08051F80` 旗揚げ武将安置、`0x0805EA54` 战斗武将结算、`0x08069F8C` 周期武将/势力事件、`0x08088E60/0x08089014` 剧本设置/读取、`0x0808B064/0x0808BB48` 战后与撤退武将处理、`0x0809EDC0` 俘虏外交 apply。它是共享数据分支，不是独立的 COM 占空城入口；其中普通 COM 调动仍受 `0x0801256C` 同 owner gate，跨归属登用仍受 `0x08010B08` 驻将数大于一 gate。
  - `0x08051FC2` 是放浪势力旗揚げ apply：`r0` 为 `0x08051F80` 的 pending city 参数，`r1` 为 `0x0201069C` 当前势力。其两个直接上层 call site 为 `0x0805220A/0x080526EA`；caller 只接受无主或本势力城市，拒绝其他 owner。Python 已执行 `0x080AC004`、force 武将 live 链的逐名 `0x08009924`、`+0x2A..+0x34` 的金/粮/兵/山贼/土木写回与逐字段清零，并只在成功支写 `force_flag_raised` 玩家日志。
  - `0x080666DA` 是 `0x08062F52 -> 0x08069A9C -> 0x08066C54 -> 0x08066680` 周期叛乱/独立即时结算。`r0` 为 `0x08066680` arg0 city，`r1` 为 `0x020109F6[0]` 经 local `+0x14` 传入的新势力；此前先执行 `0x0800A468(new_force, officer)`。`0x081F6878` 指向的两条 ROM 文本分别包含“反旗を翻し、独立”和“謀反し、独立”，确认其事件身份。Python 已执行 `0x08066944` 的空闲势力/城市/首将/strategy/`0x0400`/普通概率 gate，`0x08066BBC` 固定 100 次交换的 200 个 `rand(43)`，以及 `0x08066680` 的建势力、转城、逐将归顺/迁移/逃亡、关系初始化和成功日志；零空槽、零候选与缺邻城均走原拒绝支，不补救。
  - `0x0806712E` 是同一 `0x08062F52 -> 0x08069A9C` 调度器下的叛乱战斗结果。city 由 `0x08006DC8(rebellious_officer)` 写入 local `+0x02`，new owner 由 `0x020109F6[0]` 写入 local `+0x34`；只有“謀反軍が勝利し…独立”分支调用 `0x080AC004`，失败分支使用“謀反は失敗し…逃亡”并转入逃亡处理，不转属城市。Python 已执行 `0x08067474` 的第二名以后 `0x0400` 且无 strategy flag 候选、`rand(candidate_count)` 选择、开始消息，以及 `0x08066D8C` 的魅力分兵/统率胜负、胜利 75% 民忠和转属、失败 85% 土木/民忠与逐将逃亡。季度 live root 已连同 `0x0806632C` 和十四个后续 helper 整体接入。
  - `0x0808B794` 是战后攻方胜利占城。`0x0808DB50 -> 0x0808DA40` 先把 `0x0200F450[7]` 当前战场城市写到 `0x0201C201`，并按 `0x0200F450[5]` 将 mode `3`/mode `0` 势力写为 winner/loser `0x0201C1FC/+1FD` 与 winner/loser mode `+1FE/+1FF`。攻方胜利先在 `0x0808DC1C -> 0x0808B7C4` 循环读取目标城 owned-officer head；每名旧武将经 `0x0808B802 -> 0x0805EE54 -> 0x0805EE7A -> 0x080097AC` 从城市链移出。循环结束后才到 `0x0808DC20 -> 0x0808B6CC`，并在 `0x0808B784` 检查 `[5] == 1`；成立时以 `r0=[0x0201C201]`、`r1=[0x0201C1FC]` 经 `0x0808B794 -> 0x080AC004` 转属，mode `0` 守方胜利不改 owner。该结算对玩家与 COM 共用，不能在旧链清理后只修改高层 `City.force_id`：后续 `0x08009924` 会从 live raw city table 重新物化 owner，必须先执行 `0x080AC004` 的旧势力城市链移除、新势力链追加和 city `+0x18` 写回。
  - `0x0809AD7E` 是共享登用 apply `0x0809ACA0` 的单驻将城市转属特例：目标武将旧 runtime-A 必须命中 `0x0100`，且 `0x080D058C(0x10, selected_city) == 1`；`r0=selected_city`，`r1=0x080A8960(current_city)`。直接上层为 `0x08010D06/0x0809B232/0x0809B2DA`。Python 在特例支依次执行 owner transfer、`0x0800A2AC(..., mode=0)`、`0x0100` 设置、行动结束、双 `0x080C0F04`，再扫描 selector `0x80` 俘虏候选并只迁移 owner 匹配者；成功写 `recruit_single_resident_city_transfer`，普通 relocation 支不冒充城市转属事件。`0x08010BA4` 的 COM 邻城选择要求同一目标城驻将数大于一，因此在该 COM 调用点此特例不可达。
  - `0x080A0764` 是 `0x0809E87C -> 0x0809E96E -> 0x080A0560` 劝告成功后的势力吞并 apply：循环目标势力城市，`r0` 为 local `+0x03` 的目标城，`r1` 为 local `+0x01` 的当前势力。Python 按 live 城/武将链执行俘虏清理、内应 resolve、type/high16、物品转交、runtime-B byte0、owner、每将一次 `rand(20)` 和 `u16(100-rand20-(isqrt(distance*90)>>1))` 忠诚；CITY `4 x 2` 表按 ROM slot loop 清理，slot 0 的压缩语义保留。逐城 `0x080AC004` 后由 `0x080658D4` 退役目标势力，并写 `force_annexed_by_recommend`；它不做函数体外的广义外交/贸易清扫。
- Python 的 `gba_city_owner_transfer_caller_families_surface_080ac004()` 保存完整 caller/event/参数边界，五条此前独立的上层事件现也有可执行 apply surface 和确定性 raw/RNG fixture。focused audit 固定七个 direct caller、`0x08009924` 的 17 个直接 caller、上层调度 xref、完整函数体 SHA-256、叛乱文本、参数装载、旗揚げ payload、即时叛乱 200 次 shuffle RNG、叛乱失败不转城、单驻将转属，以及劝告三将 `rand(20)` 和 CITY slot 压缩。该闭合仍不定义通用战略 COM 中立城 fallback；季度根以外的年度事件、完整势力生命周期和全事件日志覆盖继续由各自总账边界负责。
- 战争武将的 raw 链迁移顺序已进一步闭合。`0x08097734` 扫描 prebattle packet 的 `5 x 3` 武将格；packet mode `+0x02 == 0` 时走 `0x08097808 -> 0x080097AC(source_city, officer)`，非零时走 `0x08097822 -> 0x08009640(source_city, officer)`。`0x0805746C` 本体先建立最多三名武将的 id/mark 表，再由 `0x080572A0` 对 mark `1` 的条目立即调用 `0x0805EA54(officer, city)`，最终在 `0x0805EC7C -> 0x08009924(city, officer)` 插入战略 owned-officer 链；mark `0` 则调用 `0x0805E788(officer, opposite_mode, 0, 0)`，不会写入所选城市。因此战前移出标记必须保留到实际 `0x0805EA54`，不能在进入 `0x0805746C` 时无条件把 actor 建入所选城市。
- `0x080097AC..0x080098D0` 的完整 apply 为：`0x080A82A0 -> 0x080093C8` 移出 owned-officer 链；city `+0x0C/+0x0E` 任官槽等于该武将时清为 `0xFFFF`；runtime-A `0x0100` 命中时清除；按 runtime-B task domain 清匹配的 CITY policy slot；最后清 task kind、city `0x002C` flags 和邻城 `0x0020` flag。它没有替换任官者或其他 fallback。完整函数体 SHA-256 是 `e91971afcf23e2c8414b965a4e9e073e43462034784a135ecdaf1469f96434c8`；`0x0805EA54..0x0805ECA4`、`0x08097734..0x080978CC`、`0x0808B7C4..0x0808B814`、`0x0805EE54..0x0805EEA0` 的 SHA-256 分别是 `2662c73af0930c78da4755971130c05299c739cf4d9ee1761d6400c34ff97978`、`1a79612d51b4d5f09ac5fadec2aabf7803d367eb718ffc2cce06418a8681fce9`、`7516f928808b301e8b0672f90941d2541a9337ef23845a03407105a5f85d250a`、`b8ba5264c8569c60a5aef4c9be4a2e3b9aa0181b9d25c5ce35ff4c5ab0b61503`。
- owned-officer 链同时存在 object record 与 live central table 两套镜像。重建链时 city 只同步 `city+0x02/+0x03` head，链中武将只同步 runtime-A `+0x00/+0x01` next 和 `+0x09` city lane；不得把整个旧 object row 覆盖 live table，也不得只改 object record。六剧本 36 个月回归逐月从 live city/runtime-A 表检查 cycle、越界和跨城重复，初始与运行中问题均为 0。
- 月度出走/寝返事件的触发公式仍属于年度/月度事件边界；但事件已经选定移动结果后的 GBA raw 投影顺序已固定：先以 `0x08006F7C` 写 runtime-A owner、`0x08006FEC` 写 loyalty，再重建来源城和目标城 owned-officer 链；没有目标城的纯出走最后以 `0x08006DFC(officer,0xFF)` 清 runtime-A `+0x09` city lane。目标城分支由链同步写入正确 lane。该尾部只投影既定结果，不改变候选、概率、忠诚或目标，也不为缺链输入设计 fallback。
- `gba_strict_verify.py` 覆盖了无模拟器、无 UI 输入的 `SangokushiGame._main_turn_loop()` 全 COM smoke：COM 通过 `execute_strategic_com_turn(... allow_war=True)` 发起 `戦争`，进入 GBA battle scene main loop，结算到单一存活势力后主循环立即停机且不推进到统一后的月末。
- player-force selection wiring smoke 会脚本化新游戏剧本选择、等待与输入，选择非 0 号势力后确认 `SangokushiGame.player_force_ids` 与 `TurnManager.player_force_ids` 完全一致；同一 smoke 也确认全 COM 的空玩家列表不会被隐式改成 `[0]`。
- `run()` new-game victory smoke 会从标题菜单入口开始，脚本化「新游戏 → 剧本选择 → 选择非 0 号玩家势力 → 城市管理 → 军事 → 戦争」，随后由真实 `_main_turn_loop()` 完成 GBA battle scene handoff、战后势力崩溃与统一停机，覆盖可执行程序入口到胜利画面的无模拟器链路。
- `run()` load-game victory smoke 会先用真实 `save_game()` 写出当前 strict schema 存档，再从标题菜单「继续游戏」分支用真实 `list_saves()` / `load_game()` 读回；读回后继续走城市管理、军事、手动 `戦争`，确认入口读取存档、玩家势力集合、RNG seed、GBA 战后结算与统一停机完整贯通。
- `scenario_data.py` 现在提供真实 `SCENARIOS/build_scenario()`：剧本年月与 `gba_scenario_header_raw` 来自 `0x21C34C` header，城市/势力来自 GBA scenario runtime 表，城市名、坐标、商人静态标志与 156 条有向邻接来自 static city 表，武将槽位来自每剧本 officer runtime-A 表 `0x20D6B8 + scenario_id * 0x1F40`（400×0x14）。城市驻将链按 `city.head_owned_officer_id` 起步并沿 runtime-A `next_officer_id` 连接；势力君主按 `force.head_officer_id` 的 runtime slot 映射到 runtime-A `profile_index` 后再读取 GBA profile 姓名和五维，避免把 runtime slot 当成 profile id。若 `GBA_SANGOKUSHI_ASSET_DIR` 指向的目录或默认 `gba_extracted_assets/` 中存在 `manifest.json`，则剧本 header、profile bank、static city table、scenario city/force init 表和 scenario officer runtime-A 表直接从提取素材目录读取，不再访问 ROM；素材目录存在但缺少必需文件时视为数据错误并立即失败。`scenario_data_surface_smoke` 覆盖 header 年月、gaiji 名称、真实城市名、slot 60=孔融、slot 87=曹操、force 1=袁術、force 2=袁紹；`run()` real-scenario smoke 会从标题菜单选择真实剧本 0、选玩家势力、结束首轮，确认 43 城、25 势力、可玩武将、邻接图、月度商人种子和 `TurnManager` 玩家集合都能从程序入口贯通。
- `gba_turn_regression.py` 的 all-scenario monthly/annual 回归直接使用
  `scenario_data.build_scenario()` 构建六个真实 GBA 剧本；每个剧本按玩家可见开局月份起跑，
  所有活跃势力都作为 COM 执行。`--forbid-rom` 会在子进程内禁止 ROM loader。当前
  72 个月回归为 `5/5`、RNG `166955`、manifest
  `44141b302b2cc336e11c9822e95829c20461c0bad18e7e03ebc5dcae0845f039`；
  `--target-slots` 的 216 个月回归为 `4/4`，planner `4238`、决策 `2129`、RNG
  `436510`，五类 slot/raw/chain invariant 均为 0，manifest
  `d558de26f986129d4c6d96f072cd9f4093bb9a389bbac097deaf3ec74f9a6bbd`。
  `gba_monthly_target_planner_trace_audit.py` 对同初态模拟器 trace 的 27 次 planner、56 次
  RNG 和 8 次陈旧攻击槽清理逐项比较，差异为 0。单独的 600 个月 outcome regression
  当前为 `ok=False`、`completed=0/6`、五个确定性条目 `0/5`；最终有主/中立城市数依次为
  `7/36`、`6/37`、`11/32`、`0/43`、`11/32`、`23/20`，manifest 为
  `4efbb71fb2cc095bbe5de7147b01df2b454c115a85e9862043946a6158da2bb8`。第 4 个剧本的
  全城市中立结果尚无 ROM 长期对照，expected 基线保持不变。
  `0/6` 本身不作为 ROM parity 失败；verifier 仍检查六场景、月份上限、43 城 accounting、
  completed/timeout 结构以及 summary/trace/snapshot/RNG 精确哈希。`0/6` 本身既不证明
  Python 遗漏路径，也不证明原生 COM 必然停滞。玩家方同样使用内置 COM 时，必须以同剧本初态、同
  RNG 输入的原版模拟器长期对照区分原生能力边界和重建差分：原版结果一致时按复刻一致性
  收口，出现分歧时从首次状态差分继续追查。不能据此恢复 guessed neutral claim、添加
  fallback，或把 `com_builtin` 改造成 `player_fast_unify`；季度根、target-slot 长期
  fixture 与模拟器逐月差分已闭合，季度根以外的年度事件、完整势力生命周期、战争选择
  和战场 COM 仍按总账开放。
- `gba_one_year_play_log.py` 是真实剧本一年游玩日志入口：`python -S gba_one_year_play_log.py --forbid-rom --out play_logs/gba_one_year_play_log.json` 使用资产包构建剧本 5、玩家势力 0，禁止 ROM loader 后从 235 年 2 月推进到 236 年 2 月。脚本在玩家方按真实驻城武将执行城政策四项、交易、市场买卖、开发、治水、筑城、施米、征兵、训练、制造、投石车建造、战争发起和 battle scene 预览，同时让非玩家势力按月走真实 `TurnManager` COM 处理；JSON 日志保存每月起止状态、26 个玩家动作、COM 月度摘要、coverage 位、最终 snapshot hash 与 log hash。`battle_scene_logs` 会保存每场 modeled battle scene 的逐动作复盘，包括回合、攻守方、武将名、移动/待机/攻击、坐标、目标、双方损失、剩余兵力、胜负原因和战后结算摘要。
- `gba_extract_assets.py` 是独立素材提取入口：默认从当前 ROM 提取到 `gba_extracted_assets/`，也可用 `--rom` / `--out` 指定来源与输出目录；写入前会重建素材目录，避免保留旧提取文件，非默认的非空输出目录若没有 `manifest.json` 会拒绝覆盖。输出包含 `manifest.json`、原始数据表、可读 JSON 索引、每剧本 city/force/officer runtime-A 原始表、带城名/武将名/势力初始归属的剧本 JSON、搜索区域城市表、ROM 文本窗口、font-glyph code 窗口、ROM 指针引用的 1415 条 CP932/ASCII 字符串、92 组连续字符串指针表、17 组二次引用 ROM 指针表、26 个二次 ROM 指针表目标块、7 组二级数据指针表与 153 个目标块、音频 song table/header/track bytecode/tone bank、battle command label 图集与 PGM 切片、40 个 battle resource 解压 payload 与原始 KOEI-LZ 压缩流，其中 39 个 4bpp payload 会导出可视 tile sheet，`resource_25` 是 120 字节 BG screen-entry tilemap、全部 compact/direct 战斗地图所需的 272 个 terrain/visual 解压资源、147 个战斗地图索引、147 组 terrain raw/low/high 层及摘要、147 个 visual payload，其中 131 个完整 10×11 4bpp 背景会导出背景图，16 个 220-byte visual payload 会按 `20×11` 战场格子导出 visual-layer 可视图，不强行解释为背景图；城市信息页 `0x08272380` 表的 13 个 4bpp 资源、`0x082723B4` 起的 4 组城市信息页 BGR555 palette、脸谱选择链 `0x0806F8EC -> 0x0806F9A4 -> 0x0806FA08` 使用的 `0x08219DDC` face code 表、`0x08280CC8` 指针表和 592 个 `0x3E0` 字节头像块、native display loader 使用的 `0x08281608` 嵌入 palette 4bpp 表、`0x08263714 / 0x0826524C` 两组代码直接加载的 native tile pointer table、`0x0823BB00 / 0x08281B6C / 0x08281F98 / 0x082829BC / 0x08285430 / 0x0828633C / 0x08286618` 七组 native screen pointer table、15 组静态 `0x080014C4` BG tilemap-copy 源数据、对应 BGR555 palette window 与 30×20 screen-map、battle setup / visual decode 链引用的 5 组 BGR555 palette 也会作为独立素材导出。`--common-formats` 会在不改变运行时原始素材的前提下额外写出 BMP/PNG 图像：city-info `0x2000` 字节大页拆成两张 `256×32` 游戏显示页，每页按内部 `16×1` 个 `2×4 tiles` 大块顺序导出，文件名带 `page_00/01`，小条带按 16 列导出；face portrait 使用每个头像块内置的 16 色 BGR555 palette 按 `5×6 tiles` 导出为 `40×48`；native embedded 4bpp 资源按 `5×5 tiles` 导出为 `40×40`；native tile pointer table 按 ROM tile 顺序导出 PGM 和同名 PNG/BMP，并按代码确认的 BGR555 palette window 生成 palette PNG/BMP，索引也记录 PNG/BMP 路径；`0x0826524C` 表中 `0x080014C4` 复制的局部 BG tilemap 另按游戏实参导出 `30×6 tiles / 240×48` 与 `20×6 tiles / 160×48` 的 display map，使用 palette bank 7 的原生 BGR555 颜色；所有静态 ROM 来源的 `0x080014C4` copy 另输出 raw `.bgmap.bin`、按 8×8 展开的 tile-index/palette-bank 可视图，已能配回 tile/palette 的 `0x0822B940`、`0x0823B650`、`0x08247188`、`0x08248608` 会额外渲染为游戏像素尺寸 PNG/BMP；native pointer table 背景按游戏 screen-map 还原为 `240×160`，其中 4bpp 资源使用 screen-entry palette bank，8bpp 资源使用代码复制到 palette index `0x60/0xA0` 或表内 256 色 palette 的原生 BGR555 window；battle command label 和完整 battle background 也使用 ROM 原生 BGR555 palette 写入 PNG PLTE/BMP palette；battle resource `resource_25` 按 `10×6 tiles / 80×48` 导出 tile-index/palette-bank 可视图，并用 resource `0x21` 的 command-label atlas、tile base `0xD0` 和 `0x08280748` OBJ palette bank 10 渲染出原尺寸彩色 PNG/BMP 与 4 倍可读图；terrain raw/low/high 层和 220-byte visual-layer payload 都按每格 8×8 放大成 `160×88` PNG/BMP/PGM，仍作为数据层可视化图。文字会额外导出原始 CP932 `.bin`、UTF-8 `.txt`、JSON 与 TSV 索引，固定覆盖 `金`、`弩`、`%2d`、`%d`、`○`、`×`、`晴`、`０`、`---`、`未`、`兵糧`、`強弩`、`君主`、`虚報`、`物資輸送`、`させますか？`、义勇兵事件等已知指针字符串；已知 `text/windows` 里的 19 个 CP932 文本窗口会写同名 `.txt`，`advice_message_id_table` 会写同名 `.tsv`，8 个 code-head window 会写 Thumb halfword TSV，2 个 raw pointer/data window 会写逐字节 TSV，`font/windows` 下 4 个 font-glyph code window 也会写 halfword TSV。音频额外写出 63 首 Standard MIDI (`audio/midi/song_XX.mid`) 与逐曲解析摘要，MIDI 转换会展开 M4A/Sappy 的 wait、tempo、voice、volume、pan、bend、note、tie/eot、pattern、repeat 和有限循环；同时保留 `audio/m4a_native/*.m4a` GBA M4A/Sappy 原生 song header / track event stream 副本，这些 `.m4a` 不是 MPEG-4/AAC 播放器文件；tone bank 内 72 个 DirectSound wave pointer 会继续导出为 `audio/samples/*.gba_wave.bin`、signed PCM、逐样本 JSON，并在 `--common-formats` 下写成普通 8-bit mono WAV。`gba_assets.py` 负责运行时定位、读取和 manifest 校验。profile、scenario city/force、scenario officer runtime-A、static city、scenario header、搜索区域、城市商人静态 flag、text/message window、font-glyph window、audio song/track/tone bank、face portrait 与 battle resource helper 都会在素材包存在时直接从素材目录读取。`gba_battle_resource_regression.py` 也可在 `include_rom=False` 时使用素材包跑完 147 个 compact/direct 战场地图资源与 4 个聚合 hash。`asset_extraction_smoke` 会先完整提取素材，再强制禁止这些 helper 读 ROM，确认真实剧本、战斗模板、指令标签、地形层、背景 visual、display 图像、文本窗口、1415 条引用文字、92 组字符串指针表、17 组二次引用 ROM 指针表、26 个二次 ROM 指针表目标块、7 组二级数据指针表与 153 个目标块、font-glyph 窗口、音频 song table/header/track/tone bank、63 首 Standard MIDI 的 MThd/MTrk、format、division 和 track 摘要、72 个 DirectSound WAV sample、city-info native-layout 图像、face portrait 图像、native display 40×40 / 240×160 图像、native tile table 图像、battle resource tilemap 图像、`0x0826524C` 局部 display map 与 `0x080014C4` tilemap-copy 图像、全战场地图资源聚合和静态数据 helper 都可以完全从提取目录构建；同一 smoke 还会从 `SangokushiGame.run()` 标题菜单进入真实剧本 0、选择玩家势力、执行一个月回合，并从真实剧本中选择相邻敌城走手动 `戦争`，验证 GBA prebattle packet、battle scene、战后城市转属和武将移动都能在素材包存在且 ROM loader 被禁止时完成。另一路会在素材包环境下以 `forbid_rom=True` 跑完整 all-scenario turn regression：六个真实 GBA 剧本各连续 12 个月、全活跃势力 COM、每剧本跨一次年度处理，且子进程中任何 ROM loader 调用都会失败；完整完局验证由 `gba_turn_regression.py --full-game --forbid-rom` 在同一素材包模式下覆盖六个真实剧本。快速素材格式审计由 `python -S gba_asset_common_format_audit.py` 执行，它只检查当前素材目录，不跑整局回归，会验证 manifest 自哈希、每个条目的文件存在性/大小/SHA256、无重复路径、无未索引素材文件、PNG/BMP/PGM/MIDI/WAV/text 结构、manifest 尺寸一致性、代表性总览 PNG 的像素多样性、全量单色 PNG/BMP 白名单、MIDI event stream 与 note/duration 摘要、WAV 波形变化，以及所有 PGM 是否有 PNG/BMP 变体。
- 去重后的 272 个 battle terrain resource 本体会写入 `graphics/battle_terrain_resources.json` 并各自生成通用图像：184 个 220-byte grid 资源按 `20×11` 战场格子放大为 `160×88` PNG/BMP/PGM，88 个 `0xDC0` 字节 4bpp visual/background 资源按 `10×11 tiles` 与战斗 BG palette 渲染为 `80×88` PNG/BMP/PGM。快速审计固定检查 `resource_000_grid.png` 与 `resource_0B0_background.png` 的尺寸、资源总数和两类布局计数。
- 素材包根目录和主要目录都会导出 README：`README.txt`、`graphics/README.txt`、`font/README.txt`、`text/README.txt`、`data/README.txt`、`audio/README.txt`。这些说明文件直接区分通用可读文件（PNG/BMP、MIDI/WAV、TXT/TSV/JSON）和 runtime parity raw 数据（`.bin/.4bpp/.bgr555/.bgmap/.gba_wave/.pcm8s/.portrait`），并列出常用 contact sheet、索引 JSON/TSV 和可播放音频入口；快速审计固定检查这些 README 已登记进 manifest 且包含关键入口短语。
- 音频素材除 raw song table/header/track/tone bank、GBA M4A/Sappy native 副本、63 首 Standard MIDI 和 72 个 WAV sample 外，还会在音频根目录导出 `audio/README.txt`，明确列出可播放的 `audio/midi/song_XX.mid` 与 `audio/samples/sample_XX_XXXXXXXX.wav`，并把 `audio/songs/*.bin`、`audio/m4a_native/*.m4a`、tone bank、GBA wave/PCM 标为 native/raw engine data；同时导出四个可读 TSV：`audio/song_table.tsv`、`audio/samples.tsv`、`audio/tone_banks.tsv`、`audio/tone_bank_voices.tsv`。`audio/m4a_native/*.m4a` 是原生 GBA M4A/Sappy 序列副本，不是 MPEG-4/AAC 播放器文件，也不计入通用可播放音频数量；这些表直接列出 MIDI/WAV/native 路径、track 数、note 数、采样率、loop、tone voice 和 sample 绑定；快速审计固定检查 README 提示和 TSV 表头/行数，并逐项确认 63 首歌的 raw header/track、native M4A 副本、MIDI 与 MIDI summary 互相一致，72 个 sample 的 GBA wave、PCM、WAV 与 sample JSON 互相一致，tone-bank voice 行引用的 sample/WAV 与 samples TSV 中的反向引用一致；asset smoke 固定检查 TSV 表头和行数。
- 脸谱头像除 592 张单独 `40×48` PNG/BMP/PGM 外，还会为最终显示非单色的 591 张头像按自身 BGR555 palette 额外导出 `160×192` 的 `_x4` PNG/BMP/PGM，单独打开也能看清；最终显示为单色的 face 591 不写无意义放大图。`graphics/face_portraits/contact_sheet.png` (`1280×912`) 和 `contact_sheet_x2.png` (`2560×1824`) 仍然保留；总览图不是套用单一 palette，而是把每张头像先按自身 BGR555 palette 渲染为 RGB 后按 face index 32 列 row-major 拼接，最后一行空格为黑底。快速审计固定检查 kind 计数、代表性 `_x4` 和尺寸，逐格比对总览图的 592 个头像格与对应单图，并确认 `contact_sheet_x2.png` 是严格 2 倍像素放大；asset smoke 检查索引、代表性 `_x4` 与 x2 PNG 尺寸。
- 城市信息页图形除 13 个资源各自的 palette PNG/BMP 外，还会导出 `graphics/city_info/contact_sheet.png` (`4864×128`) 和 `contact_sheet_x2.png` (`9728×256`)。`0x2000` 字节大页拆成两张游戏显示页，每页按内部 `16×1` 个 `2×4 tiles` 大块顺序导出为 `256×32`，文件名带 `page_00/01`，不再把两页合成 `256×64`；这些大页和 resource 06..12 的 `128×8/128×16` 短条带都会为每套 palette 额外写出 `_x4` PNG/BMP，放大为 `1024×128`、`512×32/512×64`，单独打开也能看清。总览按 19 个游戏显示页列、4 行 palette 排列，每格 `256×32`，短条带保持原尺寸不拉伸；快速审计固定检查 kind、尺寸、76 个 `_x4` 路径，逐像素检查 6 个大页的 12 张 PGM 与实际 palette PNG 都是 `16×1` 游戏页顺序，并显式确认这些页不等于 raw tile 流简单按 `32×4` tile 直排的旧图，再逐格比对总览图的 palette/display-page 排列和 `contact_sheet_x2.png` 的 2 倍像素放大，asset smoke 检查索引、短条 `_x4` 与 x2 PNG 尺寸。
- 大批图形资源除逐项 PNG/BMP/PGM 外，还会导出可直接浏览的总览图：39 个 battle resource tile sheet 固定单元格总览为 `graphics/battle_resources/tile_sheets_contact.png` (`1024×1360`)，其中 35 个任一轴小于等于 96 像素且非单色的 tile sheet 额外导出 `_x4` PNG/BMP/PGM；131 张完整战场背景除单图外额外写出 `_x4`，总览为 `graphics/battle_backgrounds/contact_sheet_full_backgrounds.png` (`960×968`)；16 张 visual-layer 除单图外额外写出 `_x4`，总览为 `contact_sheet_visual_layers.png` (`640×352`)；compact/direct 的 raw/low/high 地形层每张都额外写出 `_x4`，总览分别为 `1280×616` 与 `1280×1056`；184 个 terrain byte-grid 每项额外写出 `_x4`，总览为 `graphics/battle_terrain_resources/contact_sheet_grids.png` (`1280×2024`)；88 个 terrain 4bpp background 每项额外写出 `_x4`，总览为 `contact_sheet_backgrounds.png` (`880×704`)；25 个 native embedded palette 图块按各自 palette 导出 `40×40` 单图，除最终显示为单色的 resource 24 外，其余 24 项额外导出 `160×160` `_x4` PNG/BMP/PGM，整表总览为 `graphics/native_display/embedded_4bpp_08281608/contact_sheet.png` (`200×200`)，并按 resource id 5 列 row-major 逐格比对到对应单图；`0x08246C08` 的 152 个 referenced 4bpp 资源按 `128×128` 固定单元格生成 `2048×1280` 总览，并额外输出 2 倍浏览总览 `4096×2560`；`0x0827DD28` 的 10 个 referenced battle 4bpp 资源按两个 palette window 生成 `1280×256` truecolor 总览，排列为 palette-window 行、resource-id 列，其中 9 个小图和对应 18 张 palette 图额外导出 `_x4` PNG/BMP。快速审计固定检查这些总览的 kind、索引、资源计数和尺寸，battle resource tile sheet 总览会按 resource id 8 列 row-major 逐格比对到对应单图并确认最后空白格为黑底，战场完整背景、visual-layer、compact/direct raw/low/high 地形层、terrain byte-grid 和 terrain 4bpp background 总览都会按各自索引顺序逐格比对到对应单图并确认最后空白格为黑底，`0x08246C08` 总览还会按 resource id 16 列 row-major 逐格比对到对应单图并确认最后 8 个空白格为黑底、2 倍总览为严格像素放大，`0x0827DD28` 总览会逐格比对每个 palette window/resource 单图；审计同时扫描所有小 PNG：除显式允许的单色/空白图外，任一轴小于等于 96 像素的单图都必须有同名 `_x4`。asset smoke 固定检查代表性 PNG 与 `_x4` 尺寸。
- 主文本字库作为 `font/main_text_glyphs/` 独立导出：`glyph_table_081E5EAC.4bpp.bin` 保存 `0x081E5EAC` 起的 1997 个 `0x20` 字节 8×8/4bpp glyph，`code_table_081F584C.u16le.bin` 保存与之同序的 1997 项 Shift-JIS/gaiji code；`resources.json` 和 `resources.tsv` 记录 glyph id、code、可解码文本、source address、单字文件路径与 `_x4` 可读单字路径。`--common-formats` 下每个 glyph 都有 PGM/BMP/PNG，除空白 glyph 0 外另有 1996 个 32×32 `_x4` PGM/BMP/PNG；同时保留原尺寸 `contact_sheet.png` (`256×504`) 和 4 倍可读总览 `contact_sheet_x4.png` (`1024×2016`)。`gba_assets.py` 提供 `read_main_text_glyph_table()`、`read_main_text_glyph_code_table()` 和 `read_main_text_glyph_index()`，素材 smoke 和快速审计固定检查表大小、首尾 code、代表性 PNG、代表性 `_x4` 与总览尺寸；快速审计还会把原尺寸总览按 glyph id 32 列 row-major 逐格比对到 1997 张单字 PNG，确认最后空白格为黑底，并确认 `contact_sheet_x4.png` 是严格 4 倍像素放大。
- 数据表的可读格式不再只依赖大型 JSON：profile、static city、scenario headers、battle terrain cost、deployment template、non-naval mirror、battle resource offset、`0x080474BC` battle template payload summary/bytes、battle terrain resource offset、search area city table，以及六个剧本各自的 city/force/officer 初始表都会导出 TSV。TSV 保留城名、武将名、势力首城、城池归属、资源数值、部队/武将链等已解码字段；battle template payload 逐字节 TSV 固定覆盖 resource `0x04/0x05/0x1C/0x1D/0x1E/0x1F` 共 13440 字节；快速审计固定检查 29 个 data TSV 的行数和代表性表头/内容。
- `0x08246C08` 引用 4bpp 指针表会导出到 `graphics/referenced_4bpp_pointer_table_08246c08/`：保留 pointer table 和 152 个 `.4bpp.bin` 资源，并在 `--common-formats` 下为每个资源写出 PGM/BMP/PNG。线性 tile sheet 按已确认的 `16` tile VRAM 行宽展开，小条带不会为了浏览被改排；151 个任一轴小于等于 96 像素且非单色的资源还会额外写出 `_x4` PNG/BMP/PGM，例如 `resource_036_src_083BAF5C.png` 保持 `128×8`，`resource_036_src_083BAF5C_x4.png` 为 `512×32`；`resource_000_src_0823F348` 与 native direct-load `0x0823F348` 共用源地址，因此会用紧邻的 direct-loaded BGR555 palette `0x0823F328` 输出 `*_adjacent_palette_0823f328.png`、BMP 与 `_x4`；`resource_151_src_083C1D5C` 与 `0x0827DD28` 战场 4bpp resource 00 共用源地址，因此还会用 `0x0827DD54` 的两组 16 色 palette window 输出 `*_battle_palette_window_00/01.png` 和 BMP。整表还会写出 `contact_sheet.png` (`2048×1280`) 和 `contact_sheet_x2.png` (`4096×2560`) 方便人工浏览；审计固定检查 `0x0823F348` 与 `0x083BAF5C` 等条带为 `128×8`、代表性 `_x4` 尺寸、索引中的 `readable_x4_paths` 和 exact palette 变体元数据，并逐格比对 contact sheet 的 152 个资源格、8 个空白格和 x2 严格放大。8bpp native tile sheet 的拼接也按当前确认的行 stride 写出，审计固定检查 `native_bg_table_082829bc/resource_00.png` 为 `128×256`。
- `graphics/native_direct_loads/` 会从 ROM 代码静态解析 `0x08001368 palette_copy`、`0x080013C8 tile_load` 和 `0x08000ECC memcpy` 的固定实参，导出所有能解析出 ROM 源地址和尺寸的直接加载素材。palette load 写出 BGR555 与 JSON；tile load 写出 `.4bpp.bin`、PGM、BMP 和 PNG；memcpy load 保留原始 `.bin`，payload 是 4bpp tile 倍数时额外写出可视图；任一轴小于等于 96 像素且不是单色的 tile/memcpy 可视图还会额外写出 4 倍 `_x4` PNG/BMP/PGM，保留原游戏内部行宽和 tile 顺序，只放大像素便于直接查看。已确认是数据表的 payload 会额外写出通用可读格式：`0x081E1718` 写成 `SAN_AGB` UTF-8 txt，`0x081E2E40` 写成 `7×6` TSV 和 `96×112` 矩阵 PNG/BMP/PGM，`0x0823BC20` 与 `0x08247B78` 写成 u16le TSV。`asset_extraction_smoke` 固定检查 `graphics/native_direct_loads/resources.json`、`src_0827F948_count_004.pgm`、`src_0823F348_count_016_x4.png`、`src_0827F7E8_count_032_x4.png`、`src_081E2E40_count_042.png` 和 `src_0827DCE8_count_032.bgr555.bin`，确认这层不会被遗漏。
- native/direct 线性 tile sheet 的通用格式图像按已确认的游戏内部行宽输出；已经确认是 30×20 screen tiles、20×20 块或 5×5 图标的资源仍保留自身显示尺寸。`native_tile_table_08263714` 的 resource 08/09 以及代码直接加载的 `0x08261714`、`0x08262714`、`0x0825D714`、`0x0825F714` 是 `16×1` 个 `2×4` tile 大块，导出为 `32×4` 个 8×8 tile，也就是 `256×32`。这类资源不是把 raw tile 流简单设成 32 列铺平，而是先按每 8 个 tile 还原一个 `2×4` metatile，再把 16 个 metatile 横向排成游戏内部 `16×1` strip；索引会记录 `metatile_columns=16`、`metatile_rows=1`、`tile_stream_order=2x4 metatile-major row-major`，快速审计会从 raw 4bpp 重新还原并逐像素比对 PGM，同时显式确认它不等于 raw tile 流简单按 32 列铺平的图，防止再次退回成 `8×2` 或其他浏览矩阵。它们也不再排成 `16×8` tiles 的 `128×64`；同表 24 个 140/280 字节小块是 BG screen-entry 局部 map，会按资源 ID 显式布局导出为 `10×7 tiles / 80×56` 或 `20×7 tiles / 160×56` 的 tile-index 与 palette-bank PNG/BMP/PGM。native pointer table 的单独 tile sheet 也会写出同名 PNG/BMP，避免只有 PGM 或只有 screen-map 合成图；任一轴小于等于 96 像素且非单色的 native pointer tile sheet 还会写出 `_x4` PNG/BMP/PGM，带原生 palette 的小 tile sheet 写出 `_x4` PNG/BMP，当前快速审计固定要求 52 张 tile-sheet `_x4` PNG 和 73 张 palette tile-sheet `_x4` PNG。七组 native BG pointer table 中 71 个 `1200` 字节 BG screen map 会按 `30×20 tiles / 240×160` 单独写出 tile-index 与 palette-bank PNG/BMP/PGM，避免 raw map 只能依赖合成背景图间接查看。`native_bg_table_0828633c` 的 55 项指针覆盖 `0x0844C4F2..0x084A2442`，其中 27 组 4bpp tile + `30×20` map 以两套 BGR555 palette 渲染为 54 张 `240×160` screen 图。`native_bg_table_08285430` 中不符合整屏 1200 字节的 BG map 已按资源证据显式配对：`resource_06+07`、`resource_08+09` 是 `30×35 tiles / 240×280` 的 8bpp screen，`resource_34..55` 范围内的小 map 按 `15×6 tiles / 120×48` 输出且另有 `480×192` `_x4`，`resource_64..73` 范围内的小 map 按 `9×5 tiles / 72×40` 输出且另有 `288×160` `_x4`；其中实际是 4bpp tile payload 的资源按 4bpp 解码并使用 screen-entry palette bank 渲染，不再按表级 8bpp 默认误排。`native_bg_table_0823bb00` 的 `resource_06+07` 不再走 table-wide `0x0823BB60/0x0823BB80` palette，而是按代码在 `0x08077A64/0x08077A72/0x08077A8C` 加载的 `0x0823BB20` palette、`0x0823AD70` tile 和 `0x0823B650` map 显式渲染为 `240×160` screen 图。`0x0826524C` 中已经确认由 `0x080014C4` 作为局部 tilemap 使用的 `resource_02 + resource_03` 和 `resource_00 + resource_01` 另输出到 `display_maps/`，尺寸分别为 `240×48` 与 `160×48`，并额外写出 `960×192` 与 `640×192` `_x4`；其中 raw map 资源 `resource_03` / `resource_01` 也会单独按 `30×6` / `20×6` tiles 输出 tile-index 与 palette-bank PNG/BMP/PGM，不再把这些画面只当线性 tile sheet 看。`graphics/native_tilemap_copies/` 还会保存 15 组静态 `0x080014C4` BG tilemap copy：每组都有 raw `.bgmap.bin`、JSON、tile-index/palette-bank PNG/BMP；4 组静态 render spec 的 tile source 另保存 `.4bpp.bin`、原尺寸 tile sheet 与 4 倍可读 PNG/BMP/PGM，其中 `0x0822B940`、`0x0823B650`、`0x08247188`、`0x08248608` 已能按对应 tile source 和 BGR555 palette 渲染成 `240×160`、`240×160`、`240×160`、`152×144`。`asset_extraction_smoke` 会检查 `src_0823F348_count_016.pgm` 为 `128×8`、`src_0827EC38_count_064.pgm` 为 `128×32`，并固定检查 native pointer table `resource_08.png` 为 `256×32`、`resource_08_x4.png` 为 `1024×128`、`native_tile_table_08263714/tilemaps/resource_11_tile_indices.png` 为 `80×56`、`resource_02_map_03_palette_08265260.png` 为 `240×48`、`resource_02_map_03_palette_08265260_x4.png` 为 `960×192`、`native_tile_table_0826524c/tilemaps/resource_03_tile_indices.png` 为 `240×48`、`native_bg_table_0823bb00/tilemaps/resource_01_tile_indices.png` 为 `240×160`、`native_bg_table_0823bb00/screens_explicit/pair_06_map_07_4bpp_30x20_palette_0823bb20.png` 为 `240×160`、`native_bg_table_08285430/screens_explicit/pair_06_map_07_8bpp_30x35_palette_0828555c.png` 为 `240×280`、`native_bg_table_08285430/screens_explicit/pair_34_map_35_4bpp_15x6_palette_0828555c.png` 为 `120×48`、`native_bg_table_08285430/screens_explicit/pair_34_map_35_4bpp_15x6_palette_0828555c_x4.png` 为 `480×192`、`native_bg_table_08285430/screens_explicit/pair_66_map_67_4bpp_9x5_palette_0828555c.png` 为 `72×40`、`native_bg_table_08285430/screens_explicit/pair_66_map_67_4bpp_9x5_palette_0828555c_x4.png` 为 `288×160`、`src_0822B940_chr_0822A680.png` 和 `src_0823B650_chr_0823AD70.png` 为 `240×160`，避免把一行 tile 错排成方块或多行拼接图。
- `0x0827DD28` 是 11 项图形指针表，后续紧跟 `0x0827DD54` 的 32 色 BGR555 palette。提取器会把前 10 个独立 4bpp payload 写到 `graphics/referenced_battle_4bpp_table_0827dd28/`，保留 `.4bpp.bin`、PGM/BMP/PNG，并按 palette window 0/1 输出彩色 PNG/BMP；其中 9 个任一轴小于等于 96 像素且非单色的小图额外写出 `_x4` PNG/BMP/PGM，对应两套 palette 的 18 张小图额外写出 `_x4` PNG/BMP。总览图 `contact_sheet.png` 是两行十列：行是 palette window 0/1，列是 resource id，不把不同 palette 的同一资源错排成浏览矩阵。最后一个目标 `0x083CBADC` 已由 `native_bg_table_08285430` 覆盖，索引只记录复用关系，不按错误 bit-depth 重复导出。快速审计固定检查该表 11 个资源、10 个渲染资源、`0x083C1D5C` 的 `128×128` palette PNG、`0x083C775C` 的 `512×96` `_x4`、总览逐格匹配和 `0x083CBADC` 的 native 覆盖标记。
- `0x081F7B10` 是 5 项 BGR555 palette pointer table，目标为 `0x0828166C..0x08281A6C`，每项 `0x100` 字节 / 128 色。由于这些 palette 不以透明紫开头，不能依赖通用 transparent-color palette 扫描；提取器显式写入 `graphics/referenced_bgr555_pointer_tables/referenced_palette_table_081f7b10/`，每项都有 `.bgr555.bin`、JSON 和 `256×128` swatch PNG/BMP/PGM。
- `0x081E24A4` 与 `0x081F77D8` 是代码通过 `0x08001368 palette_copy` 使用的变长 BGR555 palette pointer table，不是 4bpp 图块或 BG tilemap。提取器会把它们写入 `graphics/referenced_bgr555_variable_pointer_tables/`：`0x081E24A4` 覆盖 27 项，其中 21 项为 16 色、6 项为 240 色；`0x081F77D8` 覆盖 50 项，其中 20 项为 16 色、28 项为 240 色、2 项为 256 色。每项保留 `.bgr555.bin`、JSON 和 swatch PNG/BMP/PGM；240 色块的 swatch 是 `256×240`，256 色块是 `256×256`。快速审计和 `asset_extraction_smoke` 固定检查两张表的 pointer count、unique target count、color-count histogram 与代表性 swatch 尺寸。
- `--common-formats` 还会为所有已知 BGR555 palette（包括 `0x0827FDC8`、`0x0827FEE8`、`0x0827FF68`、`0x0827FF88`、`0x0827FFC8` 这些低地址 code/table referenced blocks，以及 `0x08280B48` 的 192 色 code/table referenced palette block；`0x0827A034` 容器另保存前 2 个 tilemap 指针，并把 `0x0827A03C` 起 1088 色拆成 17 组 64 色 swatch）写出 `.swatch.png/.swatch.bmp/.swatch.pgm`，色块直接使用同一个 GBA BGR555 palette 写入 PNG PLTE/BMP palette，不经过猜色或替代 palette。`asset_extraction_smoke` 以 `export_common_formats=True` 提取临时素材包，并固定检查 direct palette `src_0827DCE8_count_032.swatch.png` 为 `256×32`。
- 所有 PNG/BMP/PGM 条目的 manifest metadata 都会标出颜色来源：能追到原生调色板的图写 `palette_color_format = GBA BGR555`、palette address 和 palette role；没有固定 BGR555 palette 的图只作为索引/数据层预览，写 `palette_color_format = indexed grayscale visualization`，避免把灰度预览误认成已恢复 palette。快速审计固定检查所有 PNG/BMP/PGM 都带这类颜色来源 metadata，并读取 PNG PLTE/BMP palette 与 manifest 中的 `palette_rgb888_sha256` 比对；所有同名 BMP/PNG 还会逐像素比对底层 RGB，PNG 的透明 alpha 不参与这项比较，因为 BMP 没有 alpha 通道。
- `gba_asset_common_format_audit.py` 现在还包含 manifest 级 raw 覆盖合同：当前 87 类 `.bin/.4bpp.bin/.bgr555.bin/.pcm8s.bin/.gba_wave.bin/.portrait.bin/.u16le.bin/.bgmap.bin` 原始备份都必须登记到 `RAW_KIND_COVERAGE`，并为每一类指定足够的 PNG/BMP/PGM、MIDI/WAV、TXT/TSV 或 JSON 索引证据；direct tile/memcpy 和 native pointer table 里已能配回代码 palette 的资源，其 exact palette PNG 与可读 `_x4` 变体也属于合同必需项。审计会在 manifest 自哈希不一致、manifest 条目缺文件/大小/SHA256 不符、素材文件未登记、新增 raw kind 未登记、已有 raw kind 的通用格式数量不足、索引路径断链、或覆盖合同已经过期时失败；这层检查用来证明原始备份不是孤立文件，而是能回到可读或可浏览的通用格式；审计还会递归读取 manifest 中的 1398 个 JSON 索引，固定检查其中 38797 个非空素材路径引用全部登记在 manifest 且磁盘文件存在；同时读取所有 TSV 索引中的 `path/paths/*_path/*_paths` 字段，固定检查 14634 个非空素材路径引用全部登记且存在，防止图形、字库、文字、数据、音频索引指向缺失或未登记文件；审计还会解码代表性总览 PNG 的像素内容，校验全量 28618 个 PNG/BMP/PGM 图像条目的 manifest width/height metadata 与实际文件头尺寸一致，要求每个 PGM 都有同名 PNG/BMP，只有 city-info 13 个基础 PGM 和 `native_tile_table_0826524c` 的 2 个 display map PGM 可以用显式登记的 palette PNG/BMP 变体替代，逐项校验带 GBA BGR555 元数据的 PNG PLTE/BMP palette 哈希，要求 PNG/BMP 只能使用已登记的精确 BGR555、已知 BGR555 渲染 RGB888 总览或显式允许的灰度索引可视化 kind；所有 `_x2.png` / `_x4.png` 必须有同名基础 PNG，并逐像素严格等于 2 倍或 4 倍放大，避免可读放大图被重新采样、错位或套错来源；所有同名 BMP/PNG 必须逐像素 RGB 一致，防止 BMP 通道、palette 或行顺序和 PNG 不一致。审计还会按最终显示颜色扫描全量 PNG/BMP 的单色图白名单，逐 track 解析 MIDI event stream、对齐 note/duration 摘要、检查 WAV 是否有实际波形变化，并交叉核对 audio TSV、raw/native 路径、MIDI/WAV/JSON 元数据和 tone-bank voice 引用，防止尺寸正确但画面全空、全同色、调色板退化、音频空壳或音频索引指向错误文件。
- `gba_asset_source_coverage_audit.py` 会反向读取 ROM，确认已识别的素材来源入口都被当前素材包索引覆盖。它不重新提取文件，而是比对 ROM 中的 1415 条引用文字、92 组字符串指针表、17 组二次 ROM 指针表、26 个二次 ROM 指针表目标块、7 组二级数据指针表、153 个二级数据指针表目标块、主文字 glyph 表、战场数字 glyph 表、63 首 M4A/Sappy song header 与 track 指针、2 个 tone bank、72 个 DirectSound sample、119 个 native direct load、15 个 `0x080014C4` tilemap copy、9 组 native pointer table、25 个 embedded 4bpp 指针、592 个 face 资源、13 个 city-info 资源及 6 个大页的 `16×1` 显示布局、`0x08246C08` 的 152 个 4bpp 指针、`0x0827DD28` 的 11 个战斗 4bpp 指针、134 段 code/table referenced data candidate、41 组 code/table referenced BGR555 palette、1 个 `0x0827A034` BGR555 palette container、40 个 battle resource 及其原始 KOEI-LZ 压缩流、147 个战场地图与 272 个 battle terrain resource 索引及其原始 KOEI-LZ 压缩流。profile、static city、scenario header、搜索区域、战斗模板，以及 6 个剧本的 city/force/officer runtime-A 原始表都会校验 manifest 中的 `source_addr/source_offset/byte_count`，并把导出 `.bin` 与 ROM 对应区间逐字节比对；40 个 battle resource 解压 payload、battle command label atlas、272 个 battle terrain 解压 payload、147 个 battle background payload 和 147 组 terrain raw/low/high 层都会校验 compressed/derived provenance，避免把派生 `.bin` 误标成 ROM 连续切片。当前 source coverage 为 2423 项检查。审计还会把已导出的 KOEI-LZ 压缩流按 ROM 区间合并，固定要求 battle terrain 压缩 blob 无空洞覆盖 `0x084A2442..0x084BA43D`（98299 字节），battle resource 压缩 blob 无空洞覆盖 `0x084BA43D..0x084C6120`（48355 字节），防止 blob 中间存在未索引压缩素材。该审计用于证明当前 extractor 已识别的 ROM 来源没有只存在于 ROM 而没进入素材包；它和 common-format 审计一起作为素材完整性验证入口。
- `gba_asset_unclassified_scan.py` 会在 common/source 审计之后生成 `gba_extracted_assets/audits/unclassified_rom_sources.json` 与 `.tsv`，用于继续收敛 ROM 中还没有被 manifest 覆盖的 ROM 指针目标。它会先从 manifest 元数据还原已覆盖 ROM 区间，只把真实 raw 源文件的地址范围计入覆盖，避免用 PNG/PGM/JSON 预览文件大小误覆盖 ROM 空间；报告还会列出每个候选指针值的 source contexts，便于区分代码引用和已提取二进制 payload 内的偶然值。当前严格报告为 318 个未归属唯一目标，高置信 review 队列为 0；剩余项全部是低置信类别，其中 241 个来自已提取非指针 payload 内部值，25 个是 Thumb code pointer 值，16 个是未对齐值，36 个是空白/擦除区。
- `gba_asset_full_audit.py` 是当前素材包完整门禁入口：`python -S gba_asset_full_audit.py` 会依次运行 common-format 审计、source coverage 审计和 unclassified ROM pointer 扫描，并重写 `gba_extracted_assets/audits/unclassified_rom_sources.json/.tsv`。它会在任一通用格式问题、已识别 ROM 来源缺失、高置信未提取指针目标非 0、低置信分类出现未知类别，或低置信数量超过已审计上限时失败；命令行执行时会打印 common/source/unclassified/low-ROM 阶段进度，便于定位长耗时审计。完整门禁还会额外从 `0x08000000` 探测整段 ROM 指针目标，用来证明 `0x080D0000` 之前的代码/跳转表区域没有把高置信候选漏进素材扫描区；当前低地址探测为 2232 个未归属目标，高置信 review 队列为 0，分类为 401 个 low-ROM code/literal、42 个 low-ROM code pointer table、470 个 Thumb code pointer 值、1152 个已提取非指针 payload 内偶然值、131 个未对齐值和 36 个空白/擦除区。当前重新提取的素材包为 `entries=41066`，`manifest_sha256=75e53fd4615b8e026e8ee398fe6633fed5ee73cc8d5ba98e9fe43001ed680eab`，完整审计通过，未分类计数为 318 个唯一目标且高置信 review 队列为 0。
- native direct-load 的 tile/memcpy 可视图现在还会做 exact palette 变体：只有当 ROM 源地址精确等于 city-info 指针表资源、带 `render_tile_sheet_palette_variants` 的 native tile pointer table 资源、已由静态 `0x080014C4` tilemap render spec 证明 tile/palette 配对，或 ROM 中 direct-loaded BGR555 palette 数据正好紧邻在 direct-loaded tile 数据前方时，才写出额外 palette PNG/BMP。当前会生成 50 张 direct tile palette PNG 与 38 张 direct memcpy palette PNG；其中非单色小尺寸 palette 变体还会写出 49 张 direct tile `_x4` PNG/BMP 与 38 张 direct memcpy `_x4` PNG/BMP；`0x0823F348/0x0823F328`、`0x0827C0E4/0x0827C0C4` 和 `0x0827DD94/0x0827DD54` 三组 direct tile 会按紧邻 BGR555 palette 输出彩色 PNG/BMP，`0x0827DD54` 的 32 色 palette 会拆成两个 16 色 window；`0x0827F7E8..0x0827F928` 的 11 个战场数字 glyph direct memcpy 命中会按 `0x0827DD54` 两组 palette window 输出彩色 PNG/BMP 与 `_x4`。`asset_extraction_smoke` 固定检查 `src_0826512C_count_009_native_tile_table_0826524c_palette_08265260.png`、`src_0826512C_count_009_native_tile_table_0826524c_palette_08265260_x4.png`、`src_0823AD70_count_072_tilemap_copy_render_src_0823B650_chr_0823AD70_palette_00.png`、`src_0823AD70_count_072_tilemap_copy_render_src_0823B650_chr_0823AD70_palette_00_x4.png`、`src_0826D2C0_count_128_city_info_palette_00.png` 与 `src_0826D2C0_count_128_city_info_palette_00_x4.png` 的尺寸和 PNG 头。
- battle command label 除了 30 张 `24×24` 单独标签图，也会为每张标签导出 `96×96` 的 `_x4` PNG/BMP/PGM；另生成 `graphics/battle_command_labels/atlas_contact.png/.bmp/.pgm`，以 5 列 × 6 行排布完整标签集，总尺寸 `120×144`，使用同一组 `battle_setup_obj_palette_0x1A0`。battle resource `resource_21` 也会在 `graphics/battle_resources/command_label_atlas/` 下输出同一 palette 的 `120×144` 彩色 contact 图和 `480×576` `_x4` 可读图，并在 `graphics/battle_resources/tile_sheets/` 下输出完整 `128×136` atlas 的 `resource_21_battle_setup_obj_palette_0x1a0.png/.bmp`；索引记录 `resource_21` 到原始 atlas、palette、完整彩色 tile sheet 和解码标签总览的路径。快速审计逐格比对总览和 30 张单图，并确认每张 `_x4` 与 resource_21 contact `_x4` 都是严格像素放大；`asset_extraction_smoke` 会固定检查代表性单图 `_x4` 和总览 PNG 的尺寸。
- 战场数字字形也会作为字库素材导出：ROM 链 `0x08021682` 加载 `0x0827DD54` 的 32 色 palette，随后 11 个 `0x20` 字节 glyph 记录位于 `0x0827F7E8..0x0827F928`，运行时对应 `0x0203B580 + digit * 0x20`。提取器写出每个 glyph 的 `.4bpp.bin`、两组 16 色 palette 窗口下的 PNG/BMP/PGM；除单色 glyph 04 外，每个 palette 窗口单字还会写出 `32×32` `_x4` PNG/BMP/PGM。另有 `contact_palette_window_00/01.png` 原尺寸总览和 `contact_palette_window_00/01_x4.png` 4 倍可读总览；快速审计逐格比对两套 palette window 的原尺寸总览和 11 张单字 PNG，并确认总览 `_x4` 与每个非单色单字 `_x4` 都是严格 4 倍像素放大，且单色 glyph 04 不写无意义 `_x4`；`asset_extraction_smoke` 固定检查单字 `8×8`、单字 `_x4` `32×32`、原尺寸总览 `88×8` 和 4 倍总览 `352×32` PNG。
- `run()` real-scenario manual-war smoke 会在真实剧本 0 中动态寻找一个有相邻敌城和本城武将的势力/城市，从标题菜单进入新游戏后选择该势力，走真实城市管理、军事、`戦争` 菜单，验证真实 static adjacency、GBA prebattle packet、battle scene handoff、active battlefield materialize 和战场指挥入口可以贯通。
- 同一严格验证还覆盖 scripted human smoke：脚本化 `display_menu` / `display_city_select` / `input()` 从 `_human_turn()` 进入城市管理、军事、手动 `戦争`，调用真实 `_initiate_attack()` 与 `gba_war_launch_apply()`；ready launch 保留 active battlefield，后续战斗结算仍由 battle command/resolve 路径应用。
- strict-save resume smoke 会先用真实 `save_game()` 写出当前 GBA schema 存档，再用 `load_game()` 读回 `GameState` 与玩家势力列表；读回状态随后进入同一 scripted human `戦争` handoff，确认保存/读取后的城市、武将、RNG seed 和 active battlefield 仍可贯通。
- 战场移动、接触、攻撃 presenter、天气/风向、情報 viewer、助言/訪問等玩家可见 CLI surface 现在使用 `*_modeled` / `*_closed` 状态描述；内部 `native_*_pending` 旗标只保留在返回 packet 和审计脚本里，不再作为玩家菜单的完成状态文案。同士討ち/連環传播目标列表 `0x0804D5A8` 已按 `0x0802E0D4` 方向乱序、`0x0804D2F0` projected occupant 查询、`0x0805BD18` battle-class side 筛选和 `0x0804D368` 去重规则执行。

其中：

- `0x08097734`：
  - 对 `packet.officer_triplets[5][3]` 做一次逐 officer prelaunch scan
  - 会调用：
    - `0x08007B9C`
    - `0x08008EB0`
    - `0x08007A0C(officer, 0x0800)`
    - `0x080097AC` 或 `0x08009640`
  - 若命中特定条件，还会走：
    - `0x080D058C(src_city, 0x10)`
    - `0x08096488(src_city)`
    - 或 `0x0800AF34 / 0x080098D0 / 0x080C0F04`
- `0x080969F0`：
  - 是 source city 扣减 / remaining stock sync / target-city mirror 的 finalizer
  - exact 扣减字段：
    - 兵士 `0x080A8850`
    - 軍馬 `0x080A9864`
    - 弩 `0x080A93D4`
    - 強弩 `0x080A94B4`
    - 連弩 `0x080A9594`
    - 金 `0x080A8608`
    - 兵糧 `0x080A86E8`
    - 発石車 `0x080A9688`
    - 衝車 `0x080A9780`
  - 并把 target city 写入 `0x0200F450[7]`

#### 战场地形图三层编码

- `0x08047140`：战场 terrain-grid loader
- `0x08046F24`：三层 grid unpacker
- `0x0803EC88(x, y)`：terrain low-layer getter
- `0x0803ECDE(index)`：terrain low-layer linear getter
- `0x0803EDA0(x, y)`：terrain high-layer getter
- `0x0803DEC0 / 0x0803DF60`：raw-layer special-marker probes
- `0x081E3648`：terrain code -> movement cost / blocked 判定表

`0x08046F24` 的 exact 结构：

- `0x0200F960`：raw layer，`220` bytes
- `0x0200F648`：terrain low layer，`220` bytes
- `0x0200F884`：terrain high layer，`220` bytes
- movement / terrain 判断走的是 low layer；`0x0803EC88` 返回 `terrain_lo[y*20 + x] & 0x0F`
- `0x081E3648` 的 cost table 中，cost = `0x00FF` 的 code 视为 blocked
- 当前提取出的 `terrain_lo` 全部已经 `<= 0x0F`；low layer 运行时没有再塞第二个 nibble

```text
terrain_code = terrain_lo[y * 20 + x] & 0x0F
move_cost    = terrain_cost_table[terrain_code]
blocked      = (move_cost == 0x00FF)
```

更低层的 accessor / helper 边界现在也已经够直接复刻：

- `0x0803ECDE(index)`：`terrain_lo[index] & 0x0F`
- `0x0803ED08(x, y, code)`：`get_lo(x, y) == code`
- `0x0803ED4C(x, y, value)`：full-byte write 到 `0x0200F648`
- `0x0803EDA0(x, y)`：读 `terrain_hi[y*20 + x]`
- `0x0803DEC0`：包含 `terrain_raw[x, y] == 0x0A` 的 direct branch
- `0x0803DF60`：包含 `terrain_raw[x, y] == 0x0B` 的 direct branch

因此三层的工程语义可以直接先固定成：

- `terrain_lo`：移动 cost / blocked source
- `terrain_hi`：secondary terrain variant byte
- `terrain_raw`：战斗逻辑直接探测的 special-marker layer，不是纯显示资源

#### Loader family

`0x08047140` 的 terrain-grid family 与 `0x08046EAC / 0x08046EE0` 的 companion visual family 是两条不同索引链。

terrain-grid family `0x08047140`：

```text
map_class = current_city_work[0x0C]
mode_flag = current_city_work[0x10]

if mode_flag != 0:
    load(table[map_class + 0x00], dst=0x02030000)
    load(table[map_class + 0x58], dst=0x020300DC)
else:
    load(table[map_class + 0x2D], dst=0x02030000)
    load(table[map_class + 0x85], dst=0x020300DC)

unpack_0x08046F24()
```

companion visual family `0x08046EAC / 0x08046EE0`：

```text
if mode_flag != 0:
    bg_entry = map_class + 0xB0
else:
    bg_entry = map_class + 0xDD

load(table[bg_entry], dst=0x02030000)
copy 0xDC0 bytes -> 0x02039BC0
run 0x08046E64 / 0x08046E18 decode chain
```

因此 war-side 资源现在至少已分成：

- background / visual page family
- terrain-grid raw/lo/hi family

#### 两种地形图家族

通过 Unicorn 直接执行 `0x08047140`，目前已 exact 得到两种 `map_class` 家族：

- compact family：`mode_flag == 0`
  - valid `map_class = 0..50`
  - 共 `51` 个 runtime 变体
- direct family：`mode_flag != 0`
  - valid `map_class = 0..95`
  - 共 `96` 个 runtime 变体

两者的 exact overlap：

- `direct 45..95` 基本等于 `compact 0..50`
- 唯一例外是：
  - `direct 71`
  - `compact 26`

这两者 **low/high layer 完全相同**，但 full runtime output 不同。
差异来自 `0x080470A8 / 0x08047118` 的 special patch，它只在：

```text
mode_flag == 0 and map_class == 0x1A
```

时触发，并修改：

- `0x0200F960 + 0x64` -> cell `(x=0, y=5)` 置 `0xFF`
- `0x0200F648 + 0xC2/+0xC3` -> cells `(14,9)` / `(15,9)` 的 low code 置 `3`
- `0x0200F884 + 0xC2/+0xC3` -> 同两格的 high code 置 `4`

所以目前更保守也更正确的说法是：

- **unique runtime terrain outputs = 97**
- 若忽略 `compact[26]` 的 runtime patch，只看 base terrain family，则是 `96` 份 base outputs

从 extracted palette / blocked 分布看，两套 family 的差异也已经非常明确：

- `direct 0..44` 的 low-layer palette 只有 `0x0..0xA` 加 `0xD`
  - 不出现 `0xB / 0xC / 0xE / 0xF`
  - blocked cells 平均只有约 `24.98 / 220`
- overlap / compact 一侧的 low-layer palette 覆盖完整 `0x0..0xF`
  - `lo=0xC` 出现 `1705` 次
  - `lo=0xF` 出现 `415` 次
  - blocked cells 平均约 `85~86 / 220`

raw-layer 证据也站得住：

- `raw == 0x0A` / `0x0B` 只出现在 compact `0..42` 那一侧；`direct 0..44` 完全不用这两类 marker
- `raw == 0x0A` 的格子 `(lo, hi)` 永远是 `(1, 2)`
- `raw == 0x0B` 的格子 `(lo, hi)` 永远是 `(10, 6)`
- 反过来，`raw == 0x05 / 0x06 / 0x07` 只出现在 `direct 0..44`

- `direct 0..44`：更像 **野战** family
- `compact 0..50` 与 `direct 45..95`：更像 **攻城战** family

但对“先做移动/地形可通行复刻”这一步来说，已经足够安全：

- 直接用 `20x11` 三层编码
- 直接用 low-layer + `0x081E3648` 判 blocked
- 直接按 compact/direct 两套 class range 管理战场目录

另外还要明确一层边界：战斗里至少存在七种兵科，ROM 文本已经能直读到

- `歩兵 / 騎兵 / 弩兵 / 強弩 / 連弩 / 衝車 / 発石車`

- `0x0803EC88` 只吃 `(x, y)`
- `0x081E3648` 只是单张 `16-entry` terrain cost table，不是显式 `7 x 16` 矩阵

- battlefield map decoder 负责输出公共 terrain catalog 与 baseline passability

#### 进图图形资源与 init-work

terrain map 之外还存在一条战场图形资源上传链；它与 `0x020221FC` init-work 是两块
独立数据，不能把资源 payload 的前 `0x280` bytes 当作 init-work 底板。

- `0x080474BC..0x08047538`：
  - current-city work `+0x10 != 0` 时选择 resource index `4/5`；否则先把
    `0x0827E138[0x1E]` 解压到 `0x02030C00`，再按 `0x0803F050()` 选择
    index `0x1C/0x1D`
  - 选中的 resource 经 `0x08034DB0` 解压到 `0x02030000`
  - `0x08047530` 虽把 literal `0x020221FC` 放入 `r0` 后调用 `0x080BAEFC`，但
    callee 只把该值保存到 `r4`，后续从不读取 `r4`
- `0x080BAEFC` 的实际调用为：

```text
0x080013C8(4, 0x280, 0xA0, 0x02030000)
```

  `0x080013C8` 再把 `0x02030000` 作为第五参数交给 `0x08002698`；mode `4`
  进入 VRAM `0x06010000 + (0x280 << 5)` 的 DMA 目标分支。因此它是图形资源传输，
  不写 `0x020221FC`。
- 只读解压的 index `0x1C/0x1D` payload 都为 `0xC00` bytes；其前 `0x280`
  SHA-256 分别为
  `1dfbb5146e000afa182c23641f593f5475b69c4ce18f0d415b0466c69ecdb116` 与
  `c9b79851224f916928bc0e05ec8e980dfa47f972fd53418fe3d0b20a16af5474`。
  Python 只把它们保存在 `battle_template_payload` 图形镜像，不再投影到 init-work。

- `0x020221FC` 是整块 `0x280-byte` 的 battle init work block
- `base+0x10 .. base+0x160` 是其中 **22 条 officer-id-addressable init-entry**
- 这 22 条 officer-entry 的 stride = `0x10`
- 真实 officer payload 只在这 22 条 entry；`0x080BB660 / 0x080BB714` 的线性搜索
  还会以 `base+0x170` 的第 23 条 sentinel entry 作为确定终点，但 sentinel 不参与
  active 写入或 materialize
- `0x080BAF68(base)` 负责遍历并 materialize 这块 init work area 里的 placement entry
  - 它只检查 `entry+0x08 officer_id != 0`，不读取 `entry+0x0A active`；普通兵科走
    `0x080B9F44(entry)`，冲车/发石车走 `0x080BA194(entry,0)`
  - 全 ROM 唯一直接 caller 为 `0x080BDBD0`

init-work 的生命周期与生产链为：

```text
power-on 0x080000C0
    -> 0x0807F55C -> 0x0800020C
    -> DMA3 source-fixed 32-bit clear
       [0x02000000, 0x02040000) = 0
    -> 初始 0x020221FC..0x0202247B 全零

post-battle 0x080BAE44(base)
    -> 22 * [0x080BA914(entry), 0x080BA990(entry)]
    -> sentinel +0x08 = 0
    -> base[0:8] = 0

packet 0x080B7FAC(...)
    -> 所有 row member 写 runtime-B linked-root/class
    -> 每个非空 row root 调 0x0805CC94 -> 0x0805A924
    -> 0x0805A8E0(root) -> 0x080BB178(base, root)
    -> 首个 officer_id==0 的 real entry 写 root + descriptor

scene 0x080BDBD0
    -> 0x080BAF68(base)
```

- 开机 ARM 入口 `0x080000C0` 经 `0x0807F55C` 调 `0x0800020C`。后者把栈上的
  零字设为 DMA3 source，destination=`0x02000000`，control=`0x85010000`；source-fixed、
  32-bit、count field 为零表示传输 `0x10000` words，故精确清空全部 `0x40000-byte`
  EWRAM。`0x020221FC..0x0202247B` 在范围内，因此 fresh scenario 的 init-work
  初值有直接 ROM 来源；这不授权 normalize、save hydrate 或 war launch 在缺 raw 时
  临时补零。
- `0x080BAE44` 无条件清每条 entry 的 `+0x02/+0x04/+0x08/+0x0A`；只有
  `0x080B3BD8(0x0201CE48)==1` 时，`0x080BA914` 才同时清 `+0x0C`。
  `+0x00/+0x0E` 与其余未确认 bytes 保持不变。直接 caller 只有
  `0x0804E314/0x0808B948`。
- load-success `0x080BAEA0` 改用无条件 `0x080BA95C(entry)`，所以总会清
  `+0x0C`，其余写入范围与 `0x080BAE44` 相同；唯一 caller 为 `0x0804C35A`。
- `0x080BB178` 先把 sentinel officer 写零，再从 slot 0 顺序找首个空 real entry；
  写 `+0x08=root` 后调用 `0x080BA194(entry,0)`，不会写 `+0x0A`。若表满则停在
  sentinel，不替换、不另选。直接 caller 为
  `0x08040CD8/0x0804772A/0x0805A8F2`。
- `0x080B7FAC` 只为每个 packet row 的 root 建 init entry；linked member 只获得
  runtime-B `+0x10/+0x0E` 链，不占独立 init slot。fresh root entry 的 active
  halfword 保持 reset 后的零，之后由 `0x0804C818 -> 0x080BB660` 按 readiness 激活。
- 对应 ROM body SHA-256：
  - `0x0800020C..0x08000242` = `43c9e3ecec90e9d032136b969bb4733f0c798a167d7e38c6a909df145d8835a1`
  - `0x080474BC..0x08047540` = `b20ffc5959c0aedf56e978a9f7683c4151e8cbf380df050e16d98011b8a34da7`
  - `0x080BAE44..0x080BAEA0` = `4f6d6a0605fc408c362c233ea054fe15fd182e546f757a1c0e7628c8a8da539b`
  - `0x080BAEFC..0x080BAF1C` = `99d5e77e2a9f2718a13ee3ec86b552e96443ecf8a5df2e656125296a402b9328`
  - `0x080BAF68..0x080BAFDA` = `7287b4e0aa6571ad5a049c84c3dc3d2586547865351d6218ceff152f641f8501`
  - `0x0805A8E0..0x0805A924` = `190168c8eb68724a3db4522de841b38a94b144ba35052fad5463e149b73765b2`

单条 entry 目前可按下面实现：

```text
+0x00 u16 base_slot_or_anchor
+0x02 u16 packed_placement_descriptor
+0x04 u32 placement_aux_or_ptr
+0x08 u16 officer_id
+0x0A u16 active_or_materialized_flag
+0x0C u16 processed_flag
+0x10 next entry
```

accessor family：

- `0x080BA3E8 / 0x080BA410` = officer id setter / getter
- `0x080BA424 / 0x080BA478 / 0x080BA464` = active flag set / get / clear
  - `0x080BA424(entry)` 不是无条件 set：它先以 `entry+0x08` 的 officer id 调
    `0x0805C290`，再调 `0x0805C3F0`；任一非零都保持 `entry+0x0A` 不变，只有
    两者都为零才写 `1`
  - `0x080BA464(entry)` 无条件把 `entry+0x0A` 写成 `0`
- `0x080BA48C` = processed flag getter
- `0x080BA914 / 0x080BA958` = processed/materialized clear helper with / without `0x0201CE48` scene-active gate
  - `0x080BA914(entry)` exact flow：

```text
if 0x080B3BD8(0x0201CE48) == 1:
    0x080015B0(entry->u16[0], 2)
    0x080015B0(entry->u16[0] - 0x2C, 2)
    entry->u16[0x0C/2] = 0
```

`0x080BA04C(entry, packed_desc, aux)` 的 exact 作用是：

```text
entry+0x02 = packed_desc
entry+0x04 = aux
0x080B9F44(entry)
```

其内部最终调用 `0x08003090` 两次，写入 `0x0200D854 + slot*8` 这组 tile-descriptor scratch。

#### 初始坐标与 officer runtime-B

- `0x0805A68C(officer)` = runtime-B base
- `0x0805A6B8(officer)` = `runtime-B +0x10` getter
- `0x0805A6DC(officer, value)` = `runtime-B +0x10` setter
- `0x0805A738(officer)` = battle x = `runtime-B +0x0A`
- `0x0805A75C(officer)` = battle y = `runtime-B +0x0B`
- `0x0805A780(officer, out_x, out_y)` = battle `(x, y)` getter from `runtime-B +0x0A/+0x0B`
- `0x0805A7C4(officer, x, y)` = battle `(x, y)` setter to `runtime-B +0x0A/+0x0B`
- `0x0805A890(officer)` = `runtime-B +0x0C`
- `0x0805AB40 / 0x0805AB64` = linked-root chain `next officer` at `runtime-B +0x0E`

`runtime-B +0x1A` 也已经明确进入 battle 语义：

- low 3 bits = `unit_type_code`
- `0x0805BA08(officer)` = `unit_type_code = (runtime-B+0x1A) & 7`
- `0x0805BA38(officer)` = `unit_type == 0`，即 `歩兵`
- `0x0805BB14(officer)` = `unit_type == 5`，即 `衝車`
- `0x0805BB40(officer)` = `unit_type == 6`，即 `発石車`
- `0x0805BB6C(officer)` = `unit_type in {5,6}`
- `0x0805BA64(officer)` = `unit_type == 1`，即 `騎兵`
- `0x0805BA90(officer)` = `unit_type == 2`，即 `弩兵`
- `0x0805BABC(officer)` = `unit_type == 3`，即 `強弩`
- `0x0805BAE8(officer)` = `unit_type == 4`，即 `連弩`
- `0x081E3F94` = current-mode unit-type predicate table：
  - `[騎兵, 弩兵, 強弩, 連弩, 衝車, 発石車]`
  - 即 `[0x0805BA64, 0x0805BA90, 0x0805BABC, 0x0805BAE8, 0x0805BB14, 0x0805BB40]`
- `0x08040404(mode, unit_type_idx)` = **shared current-mode unit-type aggregate counter**
  - exact flow：

```text
unit = 0x0803FE9C(mode)
total = 0

while unit != 0xFFFF:
    next = 0x0805A890(unit)

    if 0x081E3F94[unit_type_idx](unit) != 0:
        if unit_type_idx <= 3:
            total += floor(get_runtimeB_12(unit) / 100)
        else:
            total += 1

    unit = next

return total
```

- `0x080404C4(mode)` = `0x08040404(mode, 0)` = current-mode `騎兵` aggregate
- `0x080404EC(mode)` = `0x08040404(mode, 1)` = current-mode `弩兵` aggregate
- `0x08040514(mode)` = `0x08040404(mode, 2)` = current-mode `強弩` aggregate
- `0x0804053C(mode)` = `0x08040404(mode, 3)` = current-mode `連弩` aggregate
- `0x08040564(mode)` = `0x08040404(mode, 4)` = current-mode `衝車` unit count
- `0x0804058C(mode)` = `0x08040404(mode, 5)` = current-mode `発石車` unit count
- `0x080405B4(mode, field_idx)` = **troop-weighted current-mode average over fire-side bytes**
  - exact flow：

```text
unit = 0x0803FE9C(mode)
weighted = 0
total    = 0

while unit != 0xFFFF:
    next   = 0x0805A890(unit)
    troops = get_runtimeB_12(unit)
    total += troops

    getter = [0x0805AF48, 0x0805AEE8][field_idx]
    weighted += getter(unit) * troops

    unit = next

if total == 0:
    return 0
return floor(weighted / total)
```

- `0x08040674(mode)` = `0x080405B4(mode, 0)` = troop-weighted current-mode average `runtime-B +0x15`
- `0x0804069C(mode)` = `0x080405B4(mode, 1)` = troop-weighted current-mode average `runtime-B +0x14`
- bits `8..10` 经 `0x0805BC24` 解释为 `battle_class = (((runtime-B+0x1A) & 0x0700) >> 8) - 1`
- `0x0805BD18(officer)` = `0x0803FF80(0x0805BC24(officer))`
- `0x0805A708(officer)` = `officer == 0x0805A6B8(officer)`；这是 linked-root
  **身份判定**。
- `0x0805BD98(officer)` = test linked-root **active-head bit**，不是身份判定：

```text
root = 0x0805A6B8(officer)
runtime_b = 0x0805A68C(root)
flags1a = *(u16 *)(runtime_b + 0x1A)
return 0x080713A8(flags1a, 0x08)
```

  - 因此 member 自身 `+0x1A bit 0x08` 清零时，只要 root 的该位非零，member
    调用 `0x0805BD98` 仍返回非零；readiness 同样经 root 读取。
  - `0x0805BD98..0x0805BDD0` SHA-256 =
    `818f93014294593d85ce0c2308a340b996bf51899af8c3e26d9f4d146019b6c2`。
  - 三个 BL 为 `0x0805BDA8 -> 0x0805A6B8`、
    `0x0805BDB2 -> 0x0805A68C`、`0x0805BDBC -> 0x080713A8`。
- `0x0805BDD0(officer, value)` = linked-root active-head bit 写入：先由
  `0x0805A6B8` 解析 root；`value != 0` 经 `0x0805B95C(root, 0x08)` 置位，
  `value == 0` 经 `0x0805B99C(root, 0x08)` 清位。
  - `0x0805BDD0..0x0805BE20` SHA-256 =
    `98945a17611545fd2c827e8c2cf4c349b4517bb1915986ba13fc1c359a68ea5a`。
  - 四个 BL 为 `0x0805BDF0/0x0805BE08 -> 0x0805A6B8`、
    `0x0805BDFC -> 0x0805B95C`、`0x0805BE14 -> 0x0805B99C`。
  - 全 ROM 直接 caller 为 `0x080477B2`、`0x0805CDFC`、`0x0805D16A`、
    `0x0805D176`、`0x0805DF1A`、`0x0805ED8E`、`0x08072676`；其中既有置位也有清位，
    不能把该 helper 写成无条件 OR。
- `0x08047770(officer, x, y)` 的部署 apply 在 `0x08047792` 写坐标后，于
  `0x080477B2` 调用 `0x0805BDD0(officer, 1)`；因此 init-work record 已建立并不
  等于 active-head 已置位，只有完成可见部署的 root 才在该阶段置 bit `0x08`。
  `0x08047770..0x08047878` SHA-256 =
  `ab5b39f098b0e99394c16f63b7d4234195d4bcc1fae5fbfa99f4cee0772a6a45`。
- `0x0805BEA8` = test **current officer** `runtime-B +0x1A bit 0x20`
- `0x0805ACF8 / 0x0805AD1C / 0x0805AD9C` = `runtime-B +0x12` getter / setter / capped subtract
  - `0x0805ACF8(officer)` exact：

```text
return runtimeB(officer)->u16[0x12/2]
```

  - `0x0805AD1C(officer, value)` exact：

```text
runtimeB(officer)->u16[0x12/2] = value
```

  - `0x0805AD9C(officer, amount)` exact：

```text
new_value = runtimeB(officer)->u16[0x12/2]
new_value -= min(new_value, amount)     # via 0x08071194
runtimeB(officer)->u16[0x12/2] = new_value

if new_value == 0:
    set_runtimeB_14(officer, 0)
    set_runtimeB_15(officer, 0)

return new_value
```
- Python 模型说明：`runtimeB(officer)` 在原始 GBA 里是 `0x020159AC + officer*0x1C`
  的单一 EWRAM 记录，但 Python 重建把它镜像成三份表示——officer 高层属性
  （`status_b03`/`status_b04`/`assigned_area_id` 等）、object 缓存
  `officer.gba_runtime_b_raw_record`（0x1C 字节）与中央表
  `state.gba_officer_runtime_b_table_raw`（400×0x1C）。战斗读写这条记录前三份必须一致：
  剧本物化与 `0x0808937C` setup 后由 `_sync_officer_runtime_b_raw_records_from_table` 把
  权威中央表整条回灌 object 缓存；`gba_war_launch_apply` 在战略→战斗边界由
  `_mirror_officer_runtime_b_to_table` 只从属性刷新表的 strategic task 列
  `+0x03/+0x04/+0x05` 再使 object==table，而 battle-transient 列（mode-next `+0x0C`、
  linked-next `+0x0E`、troops `+0x12`、`+0x14..+0x1A`）仍归战斗 materialize/apply 路径
  所有，不在战略边界重打包。追击 `0x080571C8 -> 0x0805AD1C` 的 record/table preflight
  据此成立。
- `0x0805AF0C` = `runtime-B +0x14` setter
- `0x0805AF48 / 0x0805AF6C` = `runtime-B +0x15` getter / setter
- `0x0805B044 / 0x0805B070` = `runtime-B +0x16` getter / setter
  - `0x0805B044(officer)` exact：

```text
linked_root = 0x0805A6B8(officer)
return runtimeB(linked_root)->u8[0x16]
```

  - `0x0805B070(officer, value)` exact：

```text
linked_root = 0x0805A6B8(officer)
runtimeB(linked_root)->u8[0x16] = value
```
- `0x0805B6F8(officer)` = linked-root **battle mobility / initial readiness seed**
  - 先取 `linked_root = 0x0805A6B8(officer)`
  - 若 `0x0803EF78() != 0`，直接返回 `0x0C`
  - 若 `0x0805BA64(linked_root) != 0`，直接返回 `0x0F`
  - 若 `0x0805BB6C(linked_root) != 0`，直接返回 `0x06`
  - 否则 exact 走 `runtime-B +0x14/+0x15` 两颗 byte：

```text
b14 = get_runtimeB_14(linked_root)
b15 = get_runtimeB_15(linked_root)

seed = 6 if b14 <= 0x1E else 7 + floor((b14 - 0x1F) / 0x14)

if b15 <= 0x1E:
    seed -= 1
else:
    seed += floor((b15 - 0x1F) / 0x1E)

return seed
```

- `0x0805B0B4 / 0x0805B200` = `runtime-B +0x17` getter / setter
- `0x0805B23C / 0x0805B298` = `runtime-B +0x17` capped add / capped subtract
- `0x0805B180(officer)` = linked-root chain 上 `runtime-B +0x17` 的 max byte
- `0x08007F54` = `runtime-B +0x07` capped add / setter
- `0x0805B0D8(officer)` = follow linked-root chain by `+0x0E` and return average `runtime-B +0x17`
- `0x0805B380(officer)` = linked-root chain 上 `0x08006AF4(officer)` 的 unsigned floor average
- `0x0805B420(officer)` = linked-root chain 上 `0x08006AF4(officer)` 的 max byte
- `0x0805B4A4(officer)` = linked-root chain 上 `0x080084B0(officer)` 的 max byte
- `0x0805B88C(officer, amount)` = follow linked-root chain by `+0x0E` and apply `0x08007F54(each, amount)`
- `0x0805B820(officer)` = linked-root `runtime-B +0x18` raw capability byte getter
- `0x0805B84C(officer, bit_index)` = set capability bit inside the same linked-root `runtime-B +0x18` byte
- `0x0805C10C(officer, onoff)` = set/clear linked-root unit `+0x1A bit 0x80`
- `0x0805C15C(officer)` = test unit `+0x1A bit 0x80`
- `0x0805C194(officer, amount)` = capped subtract `runtime-B +0x16` over linked-root unit and force-set `bit 0x80`
  - exact：

```text
new_readiness = get_runtimeB_16(officer)
new_readiness -= min(new_readiness, amount)   # via 0x08071194

set_runtimeB_16(officer, new_readiness)
0x0805C10C(officer, 1)

return new_readiness
```
- `0x0805C1F0(officer)` = `runtime-B +0x16 == 0`
- `0x0805C21C(officer, onoff)` = set/clear linked-root record `+0x1A bit 0x0800`
- `0x0805C290(officer)` = test linked-root record `+0x1A bit 0x0800`
- `0x0805C2CC(officer, onoff)` = set/clear linked-root record `+0x1A bit 0x1000`
- `0x0805C340(officer)` = test linked-root record `+0x1A bit 0x1000`
- `0x0805C37C(officer, onoff)` = set/clear linked-root record `+0x1A bit 0x2000`
- `0x0805C3F0(officer)` = test linked-root record `+0x1A bit 0x2000`
- `0x0805C42C(officer, onoff)` = set/clear current officer `+0x1A bit 0x4000`
- `0x0805C0DC(officer)` = test unit `+0x1A bit 0x40`
- `0x0805C558(officer, mode)` = `0x0805BC24(officer) == mode`
- `0x0805C598(officer)` = `battle_class in {0, 3}`
- `0x0805C5DC(officer)` = `officer != 0xFFFF && 0x08009070(officer) != 0`
- `0x0805BD48(officer)` = thin wrapper over `0x0805BD18(officer)`
- `0x0805C614(officer)` = 读当前 `(battle_x, battle_y)` 后过 `0x0803E8EC(x, y)` 的 shared battle-cell effect / fire-bit predicate
- `0x0803E028(x, y)` = shared battle occupancy predicate over `0x0200F466 + 2*(x + 20*y)`；`!= 0xFFFF` 时返回 `1`
- `0x0803E8EC(x, y)` = 通过 `0x0803E800` 读取 `0x0200F3EC + 0x46` 这张 shared battle-cell bit map 上的当前 cell bit
- `0x0803E968(x, y, onoff)` = 对同一张 `0x0200F3EC + 0x46` battle-cell bit map 做 set / clear

- `runtime-B +0x12` = battle strength / troop gauge
- `runtime-B +0x14/+0x15` = paired fire-side byte state
- `runtime-B +0x16` = readiness / action gauge, seeded by `0x0805B6F8`
- `runtime-B +0x17` = wait-recovery gauge

- `0x0805C194(actor, 0x0805B044(actor))` 会把 actor 所在 linked-root unit 的 readiness gauge 一次性清到 `0`
- 并立即置 `bit 0x80`
- 这正是战场上“消耗本步行动并进入等待态”的统一 apply
- `0x0805B0D8(officer)` 则会沿同一 linked-root chain 取 `runtime-B +0x17` 平均值
- 所以 `TAIKI_KAIFUKU` / `TAIKI_FIRE` 那组 phase 应直接围绕 `+0x16/+0x17` 建模，而不是把它们当匿名 raw byte
- `0x0805C68C(a, b)` = 比较 `0x0805BD18(a)` 与 `0x0805BD18(b)`；只要不同就返回 `1`

- `bit 0x80` family 不是一般 persistent-status，而是会沿 `0x0805A6B8` 指向的 linked-root officer 写入/查询的 battle-side gate bit

初始 placement descriptor 的构造器是 `0x080BA194(entry, side_flag)`。

非攻城兵器 unit_type `<= 4` 时：

```text
if (current_city_work[0x10] != 0 and 0x0200FD20 == 0) or battle_class > 2:
    base = 0x280 + unit_type * 8
else:
    base = 0x2B0 + unit_type * 8

packed_desc = base | table_0x081F9260[battle_class]
packed_desc |= (side_flag != 0) ? 0x0C00 : 0x0800
```

其中 `0x081F9260[battle_class]` 当前已确认：

- index 0 = `0x1000`
- index 1 = `0x1000`
- index 2 = `0x3000`
- index 3 = `0x0000`
- index 4 = `0x0000`
- index 5 = `0x2000`

这里的非攻城兵器 side mask 是 Thumb 指令 `0x80 << 4` / `0xC0 << 4`，即
`0x0800/0x0C00`。`0x0805DBFC` 的原生 class-3、unit-0、side-0 重插样本得到
descriptor `0x0A80`，与 `0x280 | 0x0000 | 0x0800` 完全一致。

攻城兵器 unit_type `> 4` 时：

```text
base = 0x2E0 + (unit_type - 5) * 0x20
packed_desc = base | ((side_flag != 0) ? 0x4C00 : 0x4800)
```

随后统一走：

```text
0x080BA04C(entry, packed_desc, 0)
```

```text
terrain map load
-> selected battle graphics decompress to 0x02030000 and upload through 0x080BAEFC
-> caller-owned exact 0x020221FC raw mirror
-> 0x080B7FAC -> 0x0805A924 -> 0x080BB178 insert row roots
-> 0x080BAF68 materialize entries
-> officer runtime-B +0x0A/+0x0B 成为战场坐标
```

`0x080BDBD0` 则是这一整套 materialization 的 battle-scene-side caller。
它会先调用 `0x080BAF68(0x020221FC)`，然后继续进入 scene/runtime setup。

#### 战场内选中部队与命令入口

进入地图后，战场内“点一支部队 -> 打开命令入口”的主链已经可以单独实现：

```text
candidate-unit chooser
-> 0x0804C088(validate / activate selected unit)
-> 0x0200FA3C = selected officer
-> 0x0804C200(selected-unit loop)
-> C200 return 1 后由 0x0804C3FC 调 0x0804BD8C
   (selected-unit target-resolution / context-sensitive battle command wrapper)
```

- `0x0804BB40`：
  - 构造 battle-side candidate unit list
  - 输出落在 shared scratch `0x020106A8`
  - 若为空，会报：
    - `0x080DF31C = 出陣できる武将が%s`
  - 非空时交给 `0x0804B7F4` 跑 unit chooser UI
- `0x0804B7F4`：
  - 是 battle-side unit chooser / prelaunch editor bridge
  - exact flow：

```text
candidate_list_ptr = r0
active_count = r1
mode0_count = r2

0x080B6350(local_editor_obj)

current_battle_city = 0x0200F450[7]
local_editor_obj[0x48] = current_battle_city
local_editor_obj[0x44] = candidate_list_ptr
local_editor_obj[0x00] = 0xE0
local_editor_obj[0x01] = current_battle_city
local_editor_obj[0x02] = 0

local_editor_obj[0x32] = 0x080A8724(current_battle_city)
local_editor_obj[0x34] = 0
local_editor_obj[0x36] = 0x080A9330(current_battle_city)
local_editor_obj[0x38] = 0x080A9410(current_battle_city)
local_editor_obj[0x3A] = 0x080A94F0(current_battle_city)
local_editor_obj[0x3C] = 0
local_editor_obj[0x3D] = 0
local_editor_obj[0x3E] = 0x080A910C(current_battle_city)
local_editor_obj[0x3F] = 0x080A9218(current_battle_city)
local_editor_obj[0x40] = 0x0A - active_count
local_editor_obj[0x41] = 0x05 - mode0_count

0x0806CC2C(...)
0x080BBD6C(0x020221FC)
0x080B66A8(0)

memcpy(stack+0x54, local_editor_obj, 0x48)
memcpy(sp, stack+0x64, 0x38)

ret = 0x080B8E10(*(stack+0x54), *(stack+0x58), *(stack+0x5C), *(stack+0x60))
if ret == 0xFFFF:
    0x0804B774()
    return

primary_active_officer = 0x08040110(0)
0x080B7FAC(current_battle_city, 0, primary_active_officer, 1)

0x080A8850(current_battle_city, 0x080A8724(current_battle_city) - 0x020220E8[0x32/2])
0x080A93D4(current_battle_city, 0x080A9330(current_battle_city) - 0x020220E8[0x36/2])
0x080A94B4(current_battle_city, 0x080A9410(current_battle_city) - 0x020220E8[0x38/2])
0x080A9594(current_battle_city, 0x080A94F0(current_battle_city) - 0x020220E8[0x3A/2])

0x0804B774()
0x0200FD22 = 1
0x08049100(0)
0x0200FD22 = 0
```

    - **battle-side exact bridge into the same `0x080B8E10` force-comp editor family**
  - `0x0804B774()`：
    - `0x0804B7F4` 的 shared cleanup / scene restore tail
    - exact flow：

```text
0x080B1ED4(0x0201CE48, 1)
0x080015B0(0, 0x80)
0x080B6044(0x020133FC, 1, 1)
0x08000EAC(0)
0x080BDC34(0x020223D8)
0x0804754C()
0x08040F20(0)
0x080BDB2C(0x020223D8)
0x080BB2AC(0x020221FC)
0x0803D228()
0x0803D2E8()
0x080BB7C8(0x020221FC)
0x08000EAC(1)
0x08052B7C()
0x0802ECD4(1)
```

  - `0x080B7FAC(city, battle_class, primary_active_officer, arg3)`：
    - `0x0804B7F4` success tail 里的 packet -> runtime materialize family
    - exact flow：

```text
leader_city = city
class_arg = battle_class
primary_active = primary_active_officer
param3 = arg3

city_head = 0x080ABC90(city)

for row in 0..4:
    for col in 0..2:
        officer = 0x020220E8.officer_triplets[row][col]
        if officer == 0xFFFF:
            continue

        0x0805CD38(officer)
        0x0805A6DC(officer, 0x020220E8.officer_triplets[row][0])
        0x0805BC70(officer, class_arg)

        if param3 != 0:
            0x08008EB0(officer)
            0x08007A0C(officer, 0x0800)
            0x080097AC(leader_city, officer)

        if col != 0:
            0x0805AB90(0x020220E8.officer_triplets[row][0], officer)

if class_arg in (0, 3) and (0x020220E8.flags & 0x02) == 0:
    0x0805BF08(primary_active, 1)   # direct runtime-B +0x1A bit 0x20

for row in 0..4:
    leader = 0x020220E8.officer_triplets[row][0]
    if leader == 0xFFFF:
        continue
    troops_100 = *(u16*)(0x020220E8 + 0x28 + row*2)
    0x0805AD1C(leader, (troops_100 * 100) & 0xFFFF)
    if troops_100 != 0:
        0x0805AF0C(leader, *(u8*)(0x020220E8 + 0x3F))
        0x0805AF6C(leader, *(u8*)(0x020220E8 + 0x3E))
    0x0805CC94(leader)
    0x0805A924(leader)
```

    - 它至少固定了三件 raw 语义：
      - 每个 row 的 `triplets[row][0]` 是该 row 的 linked-root leader id
      - 全 row officers 都会被 `0x0805A6DC(officer, leader_id)` 绑回该 leader
      - 第二参数是 battle class，不是 force id；`0x0805BC70` 从
        `0x081E4B5C[index]` 读取 `0100/0200/0300/0400/0500/0600` 写入 class bits
      - 第一轮结束后、第二轮插 ring 前，`0x080B80F4..0x080B8122` 只在
        `battle_class == 0/3` 且 packet `flags & 0x02 == 0` 时调用
        `0x0805BF08(primary_active_officer,1)`，直接设置该 officer 自身
        runtime-B `+0x1A bit 0x20`。这不是 active-head bit `0x08`，也不解析
        linked root；`0x0805BF08` 的 set/clear 本体分别在 `0x0805BF2A/0x0805BF38`
        以固定 mask `0x20` 调 `0x0805B95C/0x0805B99C`
      - `arg3 != 0` 时，才会走 `0x08008EB0 / 0x08007A0C(0x0800) / 0x080097AC` 这组 city-side materialize tail
      - 第一轮的 `0x0805CD38` 把每名 row officer 的 runtime-B `+0x12` 清零；第二轮只对
        `triplets[row][0]` leader 在 `0x080B817C..0x080B81A6` 读取
        `0x020220E8+0x28+row*2` 的百人兵、乘 `100` 截为 `u16`，再经
        `0x0805AD1C(leader, troops)` 写回。因此可见 row root 持有整队兵力，linked member
        保持 `+0x12=0`。Python
        `_battle_materialize_root_troop_gauges_080b7fac_0805ad1c` 在建立可见
        `BattleUnit` root 后同步中央 runtime-B 表和 officer object 记录；未部署预备武将与
        linked member 不被补写
      - 同一第一轮的 `0x0805CD38` 也把全 row officer 的 runtime-B `+0x14/+0x15`
        清零。第二轮在 `0x080B81C2` 先检查本 row 的 `troops_100`：只有非零 root 才在
        `0x080B81D2..0x080B81EC` 把 packet `+0x3F` 经 `0x0805AF0C` 写到
        runtime-B `+0x14`，把 packet `+0x3E` 经 `0x0805AF6C` 写到 `+0x15`；零兵 root
        与 linked member 保持零。war packet 编码和守方 `0x0804B7F4` 本地编辑器共同证明
        `+0x3F = city_sanzoku`、`+0x3E = city_toboku`。Python 在 readiness seed 前按该
        条件同步 root 的 `+0x12/+0x14/+0x15`，并让 `BattleUnit.morale/training` 读取这两项
        runtime-B 投影，不再从战略武将属性代入
      - 每个非空 row leader 最终都经 `0x0805CC94 -> 0x0805A924` 插入 active
        mode ring
      - `0x0805A924` 的共同尾部还会调用 `0x0805A8E0(leader)`；后者通过
        `0x080BB178(0x020221FC,leader)` 把该 row root 插入首个空 init entry。
        row 的 col 1/2 member 不走 `0x0805A924`，因此不占 init entry

`0x0805A924(officer)` 先由 `0x0805BC24` 取得 battle class，再读
`0x0803FE9C(class)`：空 ring 写 head 并令 `officer.+0x0C=FFFF`；需要成为新 head
时写 head、令 `officer.+0x0C=old_head`；普通尾插则沿 `0x0805A890(+0x0C)` 走到
sentinel，再以 `0x0805A8B4(tail, officer)`、`0x0805A8B4(officer, FFFF)` 接链。
整段没有调用 `0x08006F48`，也不读 runtime-A owner；active mode ring 因而按
battle class 建链，不按 owner 分链。ROM 证据如下：

| 区间 | SHA-256 | 直接 BL caller |
|---|---|---|
| `0x0805A8B4..0x0805A8E0` | `2e1426bee89dcc0f5577de0e6b04312cb858c962547c7145a44b6c3a4556ae9b` | `0x0805A986/0x0805A9D2/0x0805AA0A/0x0805AA18/0x0805AAB6/0x0805AB02/0x0805AB1C/0x0805C788/0x0805C7C2/0x0805C7D0/0x0805C84E/0x0805C896/0x0805C8A4/0x0805CD68` |
| `0x0805A924..0x0805AA40` | `14012d1204cf4a73a3da374fc8ea3c01d483c4f248bd464beaf58a8d67a1348e` | `0x0802778A/0x08031474/0x080319FA/0x08058928/0x0805D236/0x0805DD30/0x0805E014/0x0805ED82/0x080652E2/0x080B8204` |
| `0x0805BC70..0x0805BCB2` | `34ad4d673d1a810c5d9627f560b8f9e4118a049556adc94a4f4fa28c8e34d8ff` | `0x08027694/0x0803146A/0x080319F0/0x0805891E/0x0805BD00/0x0805CFEC/0x080B806A` |
| `0x080B7FAC..0x080B822C` | `8fc66eefa798e6ac1b85de1c7cc66da7023afaf4eb761fa88907a699a991cc55` | `0x08005DFC/0x080495CA/0x08049C4E/0x0804A098/0x0804A5D4/0x0804BA0A/0x080503C2/0x08096C7C` |
- `0x0804C088(officer)`：
  - battle-side selected-unit validation / activation helper
  - exact flow：

```text
mode = 0x0200F450[2]

if 0x0805C558(officer, mode) == 0:
    return 0

if 0x0805C1F0(officer) != 0:
    return 0

if 0x0805BE20(officer) != 0:
    show `0x080DF3AC = そのユニットは委任中です`
    return 0

if 0x0805C290(officer) != 0 or 0x0805C3F0(officer) != 0:
    reason_code = *(u16*)(0x081E4790 + (0x0805C290(officer) == 0 ? 2 : 0))
    msg = 0x0807738C(officer, reason_code)
    0x080B01C0(officer, msg)
    0x0805C194(officer, 0x0805B044(officer))
    return 0

if 0x0805C614(officer) != 0:
    reason_code = *(u16*)(0x081E4794 + (0x0805BEA8(officer) == 0 ? 2 : 0))
    msg = 0x080773B4(reason_code, officer)
    0x080B01C0(officer, msg)

0x0200FA3C = officer
return 1
```

    - participation-mode / zero-readiness / delegated 失败：直接 reject
    - `0x0805C290 / 0x0805C3F0` 命中：先报 reason message，再清空当前 readiness 并 reject
    - `0x0805C614` 命中：只报 reason message，但仍 accept 并激活当前 officer
- `0x0804C3FC` 中的 `0x0804C200 -> 0x0804BD8C` 返回桥：
  - 两段共同构成 selected-unit command loop，但不是 C200 直接调用 BD8C；
    C200 返回 `1` 后才由 C3FC 调 BD8C，C200 返回 `0` 时 C3FC 只读取
    `0x02013500 bit 0x04` 并转换 wrapper 返回
  - `0x0200F450[2]` 现在至少已能 exact 到 battle participation mode label selector：
    - `0 = 正規`
    - `1 = 応援`
    - `2 = 共同`
  - `0x0804BD8C` 会用：
    - `0x081E4784 -> 0x080DF364 = %s%s`
    - `0x081E4788 -> 0x080DF36C = %s様、%s%s`
    - `0x081E478C -> 0x080DF378 = の部隊に\nご命令を？`
    - 先把 prompt 文本 format 到 `0x0201059C`
    - 再经 `0x080BC7CC` 进入 map-cell / target chooser
    - 最后按 chosen cell 的 occupancy / terrain / linked-root relation 做 **context-sensitive dispatch**
  - prompt 组装 exact 为：
    - `0x08009040(selected_officer)` = selected officer 是否就是所属势力 raw `+0x00` 首将；这与 linked-root 关系无关
    - `0x0805C8F0(selected_officer)` = linked-root commander display-name getter
    - 若 `0x08009040 != 0`，走 `%s%s`
    - 否则走 `%s様、%s%s`
    - 两条都再接 `の部隊に\nご命令を？`
  - `0x0201059C` 是 formatted prompt buffer，不是 command-id table
    - `0xFFFF`：不会直接 `0x0804BC0C(); return 0`，而是先共用 `0x0804AF68()`：
      - confirm accept：清空 current mode ring 上所有 non-delegated unit 的 linked-root readiness，并 clear officer-entry active set / rebuild aggregate active summary；随后 `return 0`
      - confirm reject：回到 chooser loop，继续当前 selected-unit flow
    - `!= 0`：直接跳 shared tail
    - `== 0`：继续解释当前选中的 `(x, y)`
  - chosen cell dispatcher exact flow：

```text
if 0x0805C15C(0x0200FA3C) != 0 or 0x0805BE20(0x0200FA3C) != 0:
    0x0804BC0C()
    return 0

retry_seed = 1

while True:
    skip_init_entry_rebuild = 0

    if 0x08009040(0x0200FA3C) != 0:
        format `0x080DF364 = %s%s`
    else:
        format `0x080DF36C = %s様、%s%s`

    0x0804BBF0(retry_seed)
    retry_seed = 0

    chooser_rc = 0x080BC7CC(&x, &y, 0x0201059C, 2, stack_arg = 1)
    if chooser_rc == 0xFFFF:
        if 0x0804AF68() != 0:
            return 0
        continue

    if chooser_rc != 0:
        goto shared_tail

    chosen_officer = 0x0803DF98(x, y)

    if chosen_officer != 0xFFFF:
        if chosen_officer == 0x0200FA3C and
           0x0805A738(chosen_officer) != x and
           0x0805BB6C(chosen_officer) != 0 and
           0x080300E0(x, y) != 0:
            0x0804BC0C()
            0x0803090C(x, y)
            goto shared_tail

        occupied_rc = 0x0804BC54(chosen_officer)
        if occupied_rc == 0:
            goto shared_tail
        if occupied_rc == 2:
            0x0804BC0C()
            retry_seed = 1
        goto retry_loop

    if 0x080300E0(x, y) != 0:
        0x0804BC0C()
        0x0803090C(x, y)
        goto shared_tail

    if 0x0803ED08(x, y, 0x0D) != 0:
        0x0804BC0C()
        if 0x0802BF6C(x, y) == 0:
            skip_init_entry_rebuild = 1
        goto shared_tail

    0x080B60D0(0x02013400, 0x23)
    skip_init_entry_rebuild = 1
    goto shared_tail

retry_loop:
    continue
```
  - shared tail exact 为：
    - 若 `skip_init_entry_rebuild == 0`：
      - `0x080BB714(0x020221FC, selected_officer)`
      - `0x080BB7C8(0x020221FC)`
    - 然后统一执行 `0x0804AE20()`
    - 若 `0x0804AE20 != 0`，`return 1`
    - 否则 `0x0804BC0C()`，`return 0`
  - `0x0804BC0C()` 也已能单独 exact：
    - **selected-unit candidate / chooser overlay clear wrapper**
    - exact flow：

```text
if 0x0200FB0C == 0 and 0x0200FB0E == 0:
    return

0x080BDFCC(0x020223D8)
0x0200FB0E = 0
0x0200FB0C = 0
```

    - 它不是 generic scene clear，而只是把 `0x0803C5CC(mode == 0)` 建过的 candidate / chooser overlay state 关掉，并清掉两颗 paired active latch
  - `0x0804BD64()` 也已能单独 exact：
    - **selected-unit occupied-target shared tail predicate**
    - exact flow：

```text
if 0x0805C15C(0x0200FA3C) != 0:
    return 0
return 1
```

    - 也就是说，shared tail 最后的 accept/reject 并不再依赖 caller-local 临时变量，而只看当前 selected unit 是否命中 `0x0805C15C`
    - **selected-unit target-resolution / context-sensitive battle command wrapper**
  - `0x0804C200` 本体已经按 ROM 分支闭合。入口先读取
    `0x0200F450[2]`，调用 `0x080BDF5C(0x020223D8)`，随后循环执行：

```text
mode_name = 0x080406F0(0x0200F450[2])
format 0x0201059C through 0x081E4798 / 0x081E47BC / 0x081E1A88
0x0804113C()
0x080BED00(0x020223D8, &x, &y)
chooser_rc = 0x080BC7CC(&x, &y, 0x0201059C, 4, stack_arg = 0)
0x080411AC()

if chooser_rc == 0xFFFF:
    if 0x0804AF68() != 0:
        return 0
    continue

if chooser_rc == 1:
    if *(u32*)0x0200FD5C == 0:
        0x080C5E80(0, 0x12, 3, 3, 2, 1, 3, 0, 0x33, 0)
        *(u32*)0x0200FD5C = 1
    0x0804AC8C()
    copy 0x14 bytes from 0x0200FD48 to local through 0x080CFD14
    widget_rc = 0x080C6478(0, local..., callback = 0x0804AD89)
    0x0804AD28()
    if widget_rc == 0:
        0x08075DD8()
        continue
    if widget_rc == 1:
        if 0x080760B4() != 0:
            0x080BAEA0(0x020221FC)
            return 0
        continue
    continue

if 0x07D0 <= chooser_rc <= 0x07D4:
    index = low8(chooser_rc + 0x30)  # 0..4
    if 0x0804C00C(index) == 0:
        return 0
    continue

if 0x0803E028(x, y) == 0:
    continue
officer = 0x0803DF98(x, y)
if 0x0804C088(officer) == 0:
    continue
return 1
```

    - `0x0200FD5C` 是 widget-created u32 latch；`0x0200FD48` 是精确
      `0x14` 字节 descriptor。首次建立后的十个 halfword 为
      `[0, 0x12, 3, 3, 2, 1, 3, 0, 0x33, 0]`
    - `0x080C6478` 的返回只解释为 `0 = save`、`1 = load`、其他值重试；
      **`0x07D0..0x07D4` 来自主 chooser `0x080BC7CC`，不是 widget 返回**
    - load 成功后的 `0x080BAEA0(0x020221FC)` 对 22 个 `0x10` 字节 entry 依次
      调 `0x080BA95C / 0x080BA990`，清 entry `+0x02/+0x04/+0x08/+0x0A/+0x0C`，
      保留 `+0x00/+0x0E`；随后清 sentinel entry `+0x08`，并通过
      `0x080010A0` 清 work header 前 8 字节
    - cell path 必须先读 `0x0803E028(x,y)`；只有非零才调用
      `0x0803DF98 -> 0x0804C088`，不能用 occupant id 猜测 occupancy predicate
    - C200 本体既不调用 `0x0804BD8C`，也不写 `0x02013500`；这两项分别由
      C3FC 的 return-1 和 return-0 分支处理
    - C200 的 20 个 BL 中没有 route-work cleanup 或直接 runtime-A/runtime-B
      setter；readiness/action-ended/init-entry/selected-officer 写入只可能来自嵌套的
      `0x0804AF68 / 0x0804C00C` 下层或 `0x0804C088`，并保留在对应 nested trace

#### selected-unit secondary command widget

`0x0804C00C(index)` 现在已经不是黑盒。
它是 `0x0804C200` 主 chooser secondary-command code 的 exact 5-entry dispatcher：

```text
0 -> 0x0804AF68
1 -> 0x0804B338
2 -> 0x0804B5FC
3 -> 0x0804B614
4 -> 0x0804BAC4
```

- 输入先写为 u8；大于 `4` 时直接返回 `1`
- index `0`：`0x0804AF68` 返回非零时 dispatcher 返回 `0`，否则返回 `1`
- index `2`：`0x0804B5FC` 返回非零时 dispatcher 返回 `0`，否则返回 `1`
- index `1/3/4`：下层调用仍会发生，但下层返回被忽略，dispatcher 固定返回 `1`
- 因而 C200 只在 index `0/2` 的下层成功时返回 `0`；其余 index 执行后回到
  C200 chooser loop

- `index 0 / 0x0804AF68`：
  - direct text：
    - `0x080DF18C = すべての命令を終了します`
    - `0x081E1A64 = よろしいですか？`
  - exact flow：

```text
show_message_pair(0x080DF18C, 0x081E1A64)
if confirm_yes_no(0x0201059C) == 0:
    return 0

mode = 0x0200F450[2]
unit = 0x0803FE9C(mode)

while unit != 0xFFFF:
    next = 0x0805A890(unit)
    if 0x0805BE20(unit) == 0:
        0x0805B070(unit, 0)
        0x080BB714(0x020221FC, unit)
    unit = next

0x080BB7C8(0x020221FC)
return 1
```

    - `0x0804C00C(index 0)` = secondary chooser 明示的 “结束全部命令” 入口
  - 因而它现在更准确的工程边界应是：
    - **current-mode end-all-commands confirm/apply over non-delegated unit ring**
- `index 1 / 0x0804B338`：
  - 顶层 prompt：
    - `0x080DF20C = どの部隊の情報を...`
  - 选中目标 unit 后走：
    - `0x0804B2FC -> 0x0804B01C / 0x0804B0F4`
    - **unit-info viewer family**
- `index 2 / 0x0804B5FC -> 0x0804B554`：
  - 顶层 prompt：
    - `0x080DF24C = どの部隊を...`
  - 它只接受与当前 selected unit 同 battle participation mode 的目标：
    - `0x0805BC24(target) == 0x0200F450[2]`
  - 其 target-side exact raw bit family 现在已经清楚：
    - `0x0805BE20(target)` = 先解析 `0x0805A6B8(target)`，再测试 linked-root
      runtime-B `+0x1A bit 0x10`
    - `0x0805BE58(target, onoff)` = 先解析相同 linked root，再 set/clear root
      runtime-B `+0x1A bit 0x10`
    - `0x0805BEA8(target)` = 直接测试 target runtime-B `+0x1A bit 0x20`；这颗不走
      `0x0805A6B8`
  - caller-side visible prompts也已接回：
    - `0x081E4730 = %sの部隊は現在...`
    - `0x081E4754 = %sの部隊を委任します...`
    - `0x081E476C = 全委任になりますが、...`
  - `0x0804B3C4(mode)` 则会沿当前 mode 的 unit ring 迭代，逐个 `0x0805BE58(target, 1)`，因此它不是单单位 toggle，而是：
    - **all-delegate apply helper over current mode**
  - 因而 `index 2` 现在可以 final 落成：
    - **委任 / 解除委任 / 全委任 family**
- `index 3 / 0x0804B614`：
  - 它直接读 `0x0200F3EC + 0x3C/+0x3D` nearby-hint presenter list
  - 与已确认的：
    - `0x080DF270 = 落し穴はこの辺りと...`
    - `0x080DF290 = 柴草を仕掛けた場所です`
    - `0x080DF2A8 = 落し穴を仕掛けた場所です`
    - `0x0804B615` tooltip family
    完整吻合
    - **trap / straw info command family**
- `index 4 / 0x0804BAC4`：
  - exact gate strings 现在已接回：
    - `0x080DF2F8 = これ以上出陣...`
    - `0x080DF308 = 配置できる場所が...`
    - `0x080DF31C = 出陣できる武将が...`
  - exact flow：

```text
active_count = 0x08040AC0(0, 0, 0)
mode0_count  = 0x08040834(0, 0, 0)

if active_count > 9 or mode0_count > 4:
    show `0x080DF2F8 = これ以上出陣...` + `0x081E1AA0 = できません`
    return 0

primary = 0x0803FE9C(0)
if 0x0803DD7C(primary) == 0:
    show `0x080DF308 = 配置できる場所が...` + `0x081E1A94 = ありません`
    return 0

0x0800A9E4(0x10, current_battle_city, 0x020106A8)

read_ptr  = 0x020106A8
write_ptr = 0x020106A8
while *read_ptr != 0xFFFF:
    if 0x08007AB4(*read_ptr, 0x80) == 0:
        *write_ptr++ = *read_ptr
    read_ptr++
*write_ptr = 0xFFFF

if 0x020106A8[0] == 0xFFFF:
    show `0x080DF31C = 出陣できる武将が...` + `0x081E1AB8 = いません`
    return 0

return 0x0804B7F4(0x020106A8, active_count, mode0_count)
```

    - `active_count = 0x08040AC0(0, 0, 0)` = `0x0803FE9C(0)` 起步、沿 `0x0805AB40` 扫描、只计 `0x0805BD98(current) != 0` 的条目
    - `mode0_count = 0x08040834(0, 0, 0)` = `0x0803FE9C(0)` 起步、沿 `0x0805A890` 扫描、只计 `0x0805BD98(current) != 0` 的条目

```text
if unit == 0xFFFF:
    return 0

count = 0
table_ptr = 0x081E3780
for y in 0..10:
    for x in 0..19:
        cell_tag = *table_ptr++
        if cell_tag == 0 and 0x0803DCB4(x, y, unit) != 0:
            count += 1

return count
```

  - `0x0802D12C(mode, target_x, target_y, &out_x, &out_y)` 现在也可直接 exact：

```text
unit = 0x0803FE9C(mode)
*out_x = 0xFFFF
*out_y = 0xFFFF
if unit == 0xFFFF:
    return

best_dist = 0xFF
table_ptr = 0x081E3780
for y in 0..10:
    for x in 0..19:
        cell_tag = *table_ptr++
        if cell_tag != 0:
            continue
        if 0x0803DCB4(x, y, unit) == 0:
            continue
        dist = 0x0802CA2C(x, y, target_x, target_y)
        if dist < best_dist or (dist == best_dist and 0x08071468(0x32) != 0):
            best_dist = dist
            *out_x = x
            *out_y = y
```

    - **fixed `0x081E3780` deployment-template nearest accepted-slot picker for `0x0803FE9C(mode)`**

```text
proj_ok = 1

if 0x0805BB6C(unit) != 0:
    proj_ok = 0
    proj_dir = (0x0803F050() != 0) ? 2 : 6
    (proj_x, proj_y) = (x, y)
    if 0x0803F7B8(&proj_x, &proj_y, proj_dir) != 0:
        proj_ok = 0x0803DAFC(proj_x, proj_y, unit)

return (0x0803DAFC(x, y, unit) != 0) && (proj_ok != 0)
```

  - `0x0803DAFC(x, y, unit)` 的 exact 边界当前也已足够写实：

```text
if 0x0803E8EC(x, y) != 0:
    return 0
if 0x0803E028(x, y) != 0:
    return 0
if 0x0803ED08(x, y, 0x0A) != 0 and 0x0805BA64(unit) == 0:
    return 0

terrain_lo   = 0x0200F960[y * 20 + x]
battle_class = 0x0805BC24(unit)

if 0x0803F000() != 0:
    switch battle_class:
        case 0: return terrain_lo == 0 or terrain_lo == 0x0B
        case 1:
        case 2: return terrain_lo == 1
        case 3: return terrain_lo == 2
        case 4:
        case 5: return terrain_lo == 3

if battle_class == 0:
    return terrain_lo == 6

return terrain_lo == 0x0803FAD0(current_battle_city, 0x08006DC8(unit))
```

    - **battle-side reinforcement placement-slot count over the fixed `0x081E3780` deployment template**
  - `0x0804BC54(chosen_officer)` 不只是 `index 4` 的 placement helper，而是 **shared occupied-target resolver**，同时被 reinforcement placement 与 `0x0804BD8C` 的 occupied-cell path 复用：
    - `return 0` = reject / 保持当前 flow，不切 selected root
    - `return 1` = accept，但继续沿当前 selected-unit flow 返回
    - `return 2` = rebind `0x0200FA3C` 到 `0x0805A6B8(chosen_officer)`，并切换 selected-unit root
    - exact flow：

```text
chosen_root = 0x0805A6B8(chosen_officer)

if chosen_root == 0x0200FA3C:
    0x0804BC0C()
    0x08032EF0()
    if 0x0804AE20() != 0:
        return 0
    goto shared_tail

if 0x0805C68C(0x0200FA3C, chosen_officer) != 0:
    menu_count = 0x0802C658(0x0200FA3C, chosen_officer, &tmp_flags)
    if menu_count != 0:
        0x0804BC0C()
        0x0802C85C(chosen_officer)
        if 0x0804AE20() != 0:
            return 0
    goto shared_tail

if 0x0805C558(chosen_officer, 0x0200F450[2]) == 0:
    goto shared_tail
if 0x0805C15C(chosen_officer) != 0:
    goto shared_tail
if 0x0805BE20(chosen_officer) != 0:
    goto shared_tail
if 0x0805C290(chosen_officer) != 0:
    goto shared_tail
if 0x0805C3F0(chosen_officer) != 0:
    goto shared_tail

0x0804BC0C()
0x0200FA3C = chosen_root
return 2

shared_tail:
if 0x0805C15C(0x0200FA3C) != 0:
    return 0
return 1
```

    - Python `gba_battle_occupied_target_resolver_0804bc54` 已按上面顺序可执行：
      - `0x0805A6B8` linked-root、`0x0805C68C` side、`0x0805C558` mode、
        `0x0805C15C` action-ended、`0x0805BE20` delegated 和
        `0x0805C290/0x0805C3F0` status predicate 直接读取 materialized state
      - 同 root 的 `0x08032EF0` 既可隔离提供 call trace，也可执行 exact primary-menu
        dispatcher；两种模式都要求显式提供 `0x08032C24` 的 11-entry table、
        `0x080363A8` local 坐标和 `0x080BF360` choice；实际 dispatch 时必须在 handler
        trace 与 11 个顶层 wrapper 的 executable 参数中二选一。敌方 path 的
        `0x0802C85C` 既可隔离提供 call trace，也可执行 exact
        enemy-target dispatcher；BC54 和 2C85C 各自调用一次 `0x0802C658`，两次
        7-entry 结果分别显式提供，不能静默复用。实际到达时直接执行严格的
        `0x0804AE20` raw-state 转换；缺失 raw work、非法整数或 count/table 不一致均报错
      - 友军通过全部 gate 后由 BC54 自身清 overlay、再次调用 `0x0805A6B8`，写
        `0x0200FA3C` 并返回 `2`；BD8C executable-call mode 只消费该返回和写入，
        不再重复 rebind
      - BC54 本体不读写 readiness，不改当前位置、朝向、目标、命中、伤害、接触、
        地形或 route-work；直接状态写入只有 overlay latch，以及友军成功切换时的
        `0x0200FA3C`。`0x08032EF0/0x0802C85C` 两个 dispatcher 本体也不拥有这些
        动作写入。2C85C 的七个 table handler 已分别接入并把副作用归属到 handler；
        32EF0 的 11 个 primary 顶层 wrapper 与落雷 raw slot 7 已可执行。
        `0x0805815C` 中 class `1/2/3/4/5` 的人工取消、选城与通用无城 group-exit，
        以及 bit `0x20` 非零时的当前 mode、自动/委任或人控非委任同侧 non-primary
        support-ring、result-byte 连续链已经可执行；
        `0x08058E28/0x08058330/0x0805899C/0x08058D70/0x080585C0/0x08058BAC`
        声明范围也已可执行；`0x0805815C` 的 dynamic→single/tag-`0x0A`/no-city
        mixed successor 已接入，
        `0x0804B7F4` 出阵 editor/materialize 仍开放。三条停战谈判已经由同一 executable
        bridge 进入精确 handler；AE20 只拥有已闭合的
        `[5]/[6]` 结果转换

    - **battle-side reinforcement deployment / occupied-target resolver**

#### enemy-target interaction menu

`0x0804BC54` 的 path B 现在已经足够单独成节。

- `0x0805BD18(officer) = 0x0803FF80(0x0805BC24(officer))`
- `0x0803FF80(battle_class)` 的 exact 语义非常简单：
  - `battle_class <= 2` -> `0`
  - `battle_class >= 3` -> `1`
- 因此 `0x0805C68C(a, b)` 就是：
  - **比较两 unit 是否处于相反 battle side**

`0x0802C658(current_selected, enemy_officer, out_flags)` 会建立一张 7-entry availability table。
它会先求 `relation = 0x0802CB60(current_selected, enemy_officer)`，再按 exact 顺序填 7 个 halfword flag：

```text
index 0 -> out_flags[0x00] -> handler 0x08028CF1
index 1 -> out_flags[0x02] -> handler 0x08029BD5
index 2 -> out_flags[0x04] -> handler 0x0802A539
index 3 -> out_flags[0x06] -> handler 0x0802A8F1
index 4 -> out_flags[0x08] -> handler 0x0802975D
index 5 -> out_flags[0x0A] -> handler 0x0802B3B9
index 6 -> out_flags[0x0C] -> handler 0x0802B621
```

- `0x0802CA2C(ax, ay, bx, by)` 现在也已 exact 到 battle grid 上的 shared hex-distance helper：

```text
dx = abs(ax - bx)
dy = abs(ay - by)

if ((ax & 1) != 0 and ay < by) or ((ax & 1) == 0 and ay > by):
    diag = floor((dx + 1) / 2)
else:
    diag = floor(dx / 2)

return dx + max(0, dy - diag)
```

- `0x0805C470(officer)` 不是兵科 getter，而是武将当前所在格的 terrain-low getter：

```text
x = 0x0805A738(officer)
y = 0x0805A75C(officer)
return 0x0803EC88(x, y)
```

  - 因而下文以 `actor_tag / target_tag` 表示的值均是当前格 terrain low-nibble；
    兵科仍由 runtime-B 的独立 getter 取得，不能把 `0x0A/0x0F` 写进兵科字段来满足这些 gate。

- `0x0802CB60(actor, target)` 则是这张 enemy-target menu 的 shared contact-distance helper：
  - 先取 actor / target 当前 `(battle_x, battle_y)` 的 `hex_distance`
  - 若 actor 或 target 是 `衝車 / 発石車`，则再经 `0x0803F7F0(xy, proj_mode)` 计算 extended / siege-subcell projection
  - `proj_mode = 2` 当 `0x0803F050() != 0`，否则 `6`
  - 最终返回：

```text
min(
  hex_distance(actor_xy, target_xy),
  hex_distance(actor_proj_xy, target_xy)      if actor is siege else INF,
  hex_distance(actor_xy, target_proj_xy)      if target is siege else INF,
  hex_distance(actor_proj_xy, target_proj_xy) if both are siege else INF,
)
```

- `0x0802C658` 的返回值是 available entry count。
- `0x0802C85C..0x0802C9E0(enemy_officer)` 的 exact dispatcher flow 为：

```text
target = enemy_officer
selected_entry = *(u16*)0x0200FA3C
count = 0x0802C658(selected_entry, target, local_flags[7])
if count == 0:
    goto epilogue

coord_officer = *(u16*)0x0200FA3C if target == 0xFFFF else target
x = 0x0805A738(coord_officer)
y = 0x0805A75C(coord_officer)
0x080363A8(&x, &y)

visible_choice = 0x080BF360(
    r0=0x020223A8,
    r1=(s16)x,
    r2=(s16)y,
    r3=7,
    stack0=&local_flags[0],
    stack4=0x081E361C,
    stack8=0,
    stackC=0,
)
close_r0 = 0x080BC254(0x020223A8)
if visible_choice == 0xFFFF:
    goto epilogue                # close_r0 会在 epilogue 被覆盖

raw_slot = 第 visible_choice 个 nonzero local_flags slot
handler = *(u32*)(0x081E362C + raw_slot * 4)
selected_dispatch = *(u16*)0x0200FA3C
handler_r0 = 0x080CBB3C(
    r0=selected_dispatch,
    r1=target,
    r2=target,                   # 前序 load 的残留值
    r3=handler,
)

epilogue:
    pop saved_lr into r0
    bx r0
```

  - `count` 起初保存在 `r7+2`；找到 visible choice 后，该 halfword 被 raw slot
    覆盖，再作为 `0x081E362C` 的索引。Python 对越界 visible choice 直接报错，
    不模拟 UI 契约被破坏后的表外读取，也不选择相邻/default handler
  - `0x080CBB3C..0x080CBB40 = bx r3; nop` 只把控制交给 handler；handler 返回到
    `0x0802C9CF` 后，`0x0802C9D2 pop {r0}; 0x0802C9D4 bx r0` 会把 handler `r0`
    覆盖为 2C85C 保存的 LR
  - 唯一 direct caller 是 `0x0804BCCC`，所以 count-zero、cancel 和 handler 三类
    退出都以 `r0=0x0804BCD1` 回到 caller。随后 `0x0804BCD0` 进入无参数
    `0x0804AE20`，AE20 在 `0x0804AE24` 先写 `r0=1`；2C85C 的 native `r0`
    不参与 battle-result 转换
  - BC54 在 `0x0804BCB6` 先调用一次 `0x0802C658` 只作“是否显示菜单”判定；
    清 overlay 后，2C85C 在 `0x0802C870` 再调用一次相同 builder。Python 保留
    两次独立 trace，不把第一次结果自动当成第二次结果
  - 2C85C 本体不写 readiness/action-ended、位置、朝向、目标、命中、伤害、接触、
    地形、route-work、runtime-A/B 或 `0x02013500`；UI object 写入属于
    `0x080BF360/0x080BC254`，动作状态写入属于具体 handler
- Python `gba_battle_enemy_target_menu_dispatcher_0802c85c` 已按上面控制流可执行：
  - internal availability、local 坐标和 visible choice 是显式下层输入；选中后必须
    三选一：显式 handler trace、slot 0 的可执行 `0x08028CF0`、或 slot 1..6 的
    可执行具体 handler。缺项、重复提供或向非对应 slot 注入参数均直接报错
  - 校验 7 项 count/table、availability 的 selected/target、raw slot、command id、
    handler pointer 与 handler selected/target；handler `r0` 只作 trace，不作为
    dispatcher 返回
  - slot `1/2/3/4/6` 不接收额外行为输入；slot `5` 只接收布尔值
    `duel_challenge_accepted_0802afbc`，不从玩法或状态推断接受结果
  - 可执行 handler 前后统一快照 runtime-A、runtime-B、battle global、current-city
    work、init-work、route-work、全部 unit 的坐标/朝向/兵力/readiness/flags 和 RNG；
    dispatcher 的 direct-write 标志由真实差分生成，不把 handler 写入误归给 2C85C
  - 三类退出均返回唯一 caller 的 saved-LR 值 `0x0804BCD1`；BC54 executable mode
    记录并忽略该值，再执行 live raw-state `0x0804AE20` 转换
- ROM 固定证据：
  - `0x0802C85C..0x0802C9E0`，388 bytes，SHA-256 =
    `c25e966fee78c20be7b4f35d1ae3f8c870b9caf4bb168884187e7bf6567210cc`
  - `0x081E361C..0x081E362A` command ids `20..26`，SHA-256 =
    `bf29b41853170124c7a3d16370246b8f650ae48d051cb05c16cb1b935bcd45bc`
  - `0x081E362C..0x081E3648` 七个 odd Thumb pointer，SHA-256 =
    `c8208cdafce03b137c4dd78382b06cadc3310b84ea0c0d4ba9717ab0d6aaa3a1`
  - `0x080CBB3C..0x080CBB40`，SHA-256 =
    `37621e9c1582594d06380bfb47f5e8e55f76186af57d8455c5cae1d89bfe7742`
  - 9 个 Thumb BL 顺序：

```text
0802C870->0802C658  0802C89C->0805A738  0802C8AC->0805A75C
0802C8C2->0805A738  0802C8D2->0805A75C  0802C8E0->080363A8
0802C908->080BF360  0802C916->080BC254  0802C9CA->080CBB3C
```

#### enemy-target 七个具体 handler 的可执行桥

`0x081E362C` 的七个 handler 现已全部在 dispatcher 下可执行。共同入口是
`r0=selected_officer`、`r1=target_officer`；`0x080CBB3C` 令 handler 的 LR 为
`0x0802C9CF`。六个非常规 handler 都在各自 epilogue 把保存 LR 装入 `r0`，没有业务
返回值；随后 2C85C 再把自己的保存 LR 装入 `r0=0x0804BCD1`。body、完整 BL 表和
direct caller 的固定证据如下：

| slot | body 与 SHA-256 | BL 数 | direct BL caller |
|---|---|---:|---|
| `1 / 一斉` | `0x08029BD4..0x08029F04`, `705dae7096350dc919ab67d51faae5c54b079a9b4ecb1c542acaa89ffa41acff` | 24 | `0x080269C0/0x08026E10/0x08026FE8` |
| `2 / 弩射` | `0x0802A538..0x0802A60C`, `986efcb3169e1102002b0136b3bd5d308dfe795d2ba88b3b91a3557b9d910b87` | 13 | `0x080267B6` |
| `3 / 火矢` | `0x0802A8F0..0x0802A9F8`, `fcb4185f9519d44195c7d4a25e71c7edf0b49df33eb760fb70abe7da7f842530` | 17 | `0x080267D2` |
| `4 / 突撃` | `0x0802975C..0x08029784`, `6ae6a5ae1282c4e62c041b8e4666ef70d863dd3b0695e8636ec9532e7c887ddc` | 1 | `0x0802691A` |
| `5 / 一騎` | `0x0802B3B8..0x0802B464`, `bb9052d9eca0e8c077341525267686a20e2681edc522f387068166a56698975e` | 7 | `0x08026B82` |
| `6 / 発石` | `0x0802B620..0x0802B720`, `8fa1e21050c0f90210257044baf5986ad285fa1d891f8ff68cac8e3fcf26d202` | 15 | `0x080266C8` |

handler 与 availability builder 的职责必须分开：`0x0802C658` 决定 slot 是否可见；
一旦 2C85C 已经 dispatch，弩射、火矢、突撃、発石和 `一斉 count>1` body 不再执行
第二套 availability reject，也不在失败时改选别的命令。Python 为说明 trace 读取同一
predicate 的字段，但不把它当作 apply gate。缺失 actor/target/raw mirror 属于不完整
调用环境并直接报错，不构造 ROM 中不存在的无目标或资源 fallback。

各 slot 的状态归属为：

- `一斉` 先由 `0x08029784` 建 helper list。count `0` 原样返回且零 RNG/零写入；
  count `1` 在 `0x08029C22` 调 `0x08028CF0`，该内层 native return 是
  `0x08029C27`；count `>1` 对每个 helper 调 `0x0805C194`、`0x080BB714`、
  `rand(3)+1 -> 0x0805B88C`，再按 helper 顺序伤害双方。count `>1` 结束的是所有
  helper 的 linked root，不额外结束一个抽象 actor。
- `弩射`、`火矢`、`突撃`、`発石` 的成功 apply 都在各自伤害/击破 tail 后调用
  `0x0805C194(actor, get_runtimeB_16(actor))`，把 linked-root `+0x16` 清零并置
  `+0x1A bit 0x80`，最后仅一次 `rand(3)+1` 增加 linked-member `+0x07` cost。
  位置、朝向和 route-work 不变；route-work 不清理。
- `一騎` 的 `0x0802AFBC` 返回 `0` 时立即退出，零 RNG且 runtime-A/B、init-work、
  battle global、current-city work 和 route-work 均不变。返回非零时先执行已闭合的
  duel resolver，再取 `0x0803FE9C()` 当前 mode，沿 `0x0805A890` ring 扫描；每个
  nondelegated 且 readiness 非零的 row 经 `0x080BB660` 重新置 active，最后调用
  `0x080BB7C8` 重建五 halfword summary。该 wrapper 的七个 BL 中没有
  `0x0805C194`，不能把 duel 接受误写成普通攻击的 action-end tail。
- focused 前后差分覆盖 runtime-A/B、`0x02013500`、current-city work、init-work、
  所有 unit 的坐标/朝向/兵力/readiness/flags、route-work 与 RNG。普通伤害 handler
  写 runtime-B，duel 接受 tail 可写 init-work；fixture 证明所有六个 handler 均保持
  route-work，dispatcher 本体不执行 route cleanup。

- `0x080BF360` 本身现在也已可再收紧一层：
  - 它不只是 generic menu builder
  - 在 visible-slot loop 里会直接读取 `command_id = *(u16*)(descriptor_table + slot*2)`
  - 然后执行：

```text
tile_label_base = 0x272 + command_id * 9
0x0806B1E0(tile_label_base, 9, 0x8000, tmp_3x3_tile_buf)
0x0806B320(dst_x, dst_y, 3, 3, tmp_3x3_tile_buf)
```

  - 同时把 visible command id 写进 `0x02022450 + visible_idx*2`
  - 以及把对应坐标写进 `0x02022462 / 0x02022464`
  - shared command-label atlas 的装载链也已 exact：
    - `0x080473E8` 会先跑 `0x08034DB0(0x02030000, 0xA803)`
    - 解出的 raw payload 长度是 `0x21C0` bytes = `0x10E` 个 4bpp tiles
    - 然后整页搬到 runtime tile base `0x272`
    - 因而 battle menu label atlas 精确是 `30` 个 `3x3` tile label
  - 当前四组 `command_id` slice 也已 exact：
    - `0x081E373E = 0..10` = top-level battle command menu
    - `0x081E4A14 = 11..19` = battle stratagem menu
    - `0x081E361C = 20..26` = enemy-target interaction menu
    - `0x081E4B48 = 27..29` = `停戦` submenu
    - **command-id -> shared 3x3 tile-label atlas blit**
- 再结合 Nintendo 官方 VC《三國志IV》说明页 `vc_sg4_09.html` 的 `09_data_a.gif` attack-command 表 OCR，这张 7-entry enemy-target menu 的 public short label 现在也可收紧到：
  - `index 0 / 0x08028CF1 = 通常`
  - `index 1 / 0x08029BD5 = 一斉`
  - `index 4 / 0x0802975D = 突撃`
  - `index 5 / 0x0802B3B9 = 一騎`
  - `index 3 / 0x0802A8F1 = 火矢`
  - 其中 `0x081E368C = 攻撃%s` 是 shared confirm/apply prompt，不应再误当成 `index 0` 的菜单词
- exact availability / family binding 现可写成：
  - `index 0 / 0x08028CF1`：
    - availability = `0x0802BFC4(current_selected) = !0x0805BB6C(current_selected)`
    - 也就是 actor 不是 `衝車 / 発石車`
    - 这里要区分两层地址语义：
      - `0x08028CF1` = enemy-target menu handler table 里的 Thumb entry
      - `0x08028CF0` = 同一条 `通常` apply family 的 direct-call code entry；manual/local-contact callers 走的是这颗 even code addr
    - `0x08028CF0(actor, target)` 的 exact flow 已可固定成：

```text
save actor / target to local stack

0x0803BB48(actor, target)
0x08028990(actor, target, 1, 0)
0x0805C194(actor, get_runtimeB_16(actor))
0x0805B88C(actor, rand(3) + 1)
0x080377D8(actor, target)

if get_runtimeB_12(target) == 0:
    0x0805E788(target, 0x0805BC24(actor), 1, 0)
elif get_runtimeB_12(actor) == 0:
    0x0805E788(actor, 0x0805BC24(target), 1, 0)
```

    - `actor`、`target` 分别由入口 `r0/r1` 截成 u16；`0x08028990` 的 `r2/r3`
      固定为 `1/0`。该 handler 没有确认、取消、命中或无目标分支，进入后必定按上述
      顺序执行；若双方在互伤后同时为零，先检查 target 的分支胜出
    - `0x0805C194(actor, 0x0805B044(actor))` 先取得 actor 所属 linked-root 的
      runtime-B `+0x16`，以 capped subtract 清为零，再经 `0x0805C10C` 置同一 root
      `+0x1A bit 0x80`。`0x0805B88C` 对 linked member 的 runtime-B `+0x07`
      增加唯一一次 `0x08071500(3)+1`
    - `0x08028990` 写双方 runtime-B `+0x12`；归零一方再清 `+0x14/+0x15`。
      handler 本体不直接写 runtime-A、`0x02013500`、位置、朝向或 route-work，也不
      清 route-work；结果展示与击破处理分别委托 `0x080377D8/0x0805E788`
    - `0x08028DC2 pop {r0}; 0x08028DC4 bx r0` 把保存的 LR 装进 `r0`，所以此函数
      实际没有业务返回值。经 `0x0802C9CA -> 0x080CBB3C` 间接调用时 native `r0`
      为 `0x0802C9CF`；七个 direct BL caller 分别得到调用点后的 Thumb 返回地址
      `0x08026A6F/0x08026EAF/0x08027087/0x08029C27/0x0802F7E1/
      0x0802F8B1/0x0802F99B`
    - Python `gba_battle_attack_apply_normal` 已按该顺序执行严格 RNG、互伤、linked-root
      action-end、cost、target-first defeat branch 和 raw runtime-B 同步；
      `gba_battle_enemy_target_menu_dispatcher_0802c85c` 的 raw slot 0 可直接执行它，
      raw slot 1..6 也已绑定各自 exact executable handler；调用者仍可选择显式 trace
      做隔离取证，但任何缺失或不一致输入都不会选择相邻/default handler
    - ROM 固定证据：
      - even code body `0x08028CF0..0x08028DC8`，216 bytes，SHA-256 =
        `0fc7895badb4c24fc1b44801d1f38c195866c726e13c085f41583bca71eac9af`
      - `0x081E362C = 0x08028CF1`；这是同一 body 的 odd Thumb table pointer
      - direct BL caller：`0x08026A6A/0x08026EAA/0x08027082/0x08029C22/
        0x0802F7DC/0x0802F8AC/0x0802F996`
      - 完整 13 个 Thumb BL 顺序：

```text
08028D0C->0803BB48  08028D1E->08028990  08028D2C->0805B044
08028D36->0805C194  08028D40->08071500  08028D4E->0805B88C
08028D5C->080377D8  08028D66->0805ACF8  08028D7C->0805BC24
08028D8A->0805E788  08028D96->0805ACF8  08028DAC->0805BC24
08028DBA->0805E788
```

    - 最小 Unicorn 前后差分以 stubbed lower calls 覆盖双方存活、target 归零、actor
      归零和双方归零：四条 call sequence 与上表一致，击破参数分别为
      `(target, class(actor), 1, 0)` 或 `(actor, class(target), 1, 0)`，双方归零走
      target 分支；LR sentinel 在四条路径都由 epilogue 写入 `r0`

    - 其中：
      - `0x0803BB48(actor, target)` = shared contact / pre-result presenter helper

```text
0x0805A780(actor,  &actor_x,  &actor_y)
0x0805A780(target, &target_x, &target_y)
0x0803BA50(actor_x, actor_y, target_x, target_y)
```

      - `0x0803BA50(actor_x, actor_y, target_x, target_y)` 的 exact flow：

```text
0x080BF204(0x020223D8)
0x0803B79C(actor_x, actor_y, target_x, target_y, &proj_x, &proj_y)

for outer in 0..5:
    0x080B60D0(0x02013400, 9)
    for inner in 0..1:
        0x0803BA0C(proj_x, proj_y, inner + 1)
        0x08036544(3)
    0x08036544(2)

0x080B60F8(0x02013400)
0x0803B9DC(proj_x, proj_y)
```

      - `0x0803B79C(actor_x, actor_y, target_x, target_y, &proj_x, &proj_y)` = exact local-anchor picker for contact / hit effect

```text
(actor_lx,  actor_ly)  = (actor_x,  actor_y)
(target_lx, target_ly) = (target_x, target_y)

0x080363A8(&actor_lx,  &actor_ly)
0x080363A8(&target_lx, &target_ly)

if actor_lx == target_lx:
    proj_x = actor_lx * 8
    proj_y = min(actor_ly, target_ly) * 8 + 8
else:
    proj_x = min(actor_lx, target_lx) * 8 + 8
    proj_y = min(actor_ly, target_ly) * 8 + 4
```

        - 这里的 `min` raw helper 就是 `0x0806AC84(a, b)`

      - `0x0803B89C(actor, target, &proj_x, &proj_y)` = thin wrapper over `get_unit_xy(actor/target) -> 0x0803B79C(...)`

      - `0x080377D8(actor, target)` = shared 2-entry result presenter wrapper：

```text
officer_list[0] = actor
officer_list[1] = target

value_list[0] = 0x080CBFB0(get_runtimeB_12(actor),  0x64)
value_list[1] = 0x080CBFB0(get_runtimeB_12(target), 0x64)

0x080375E4(officer_list, value_list, 2, 1)
```

      - `0x0805B88C` 在这里不是 abstract side-effect，而是：
        - **沿 linked-root chain 给每名 officer 累加一次 `runtime-B +0x07` battle-side cost byte**
    - 公开 short label 现可 final 成：
      - **`通常` = single-target non-follow-up offensive apply**
  - `index 1 / 0x08029BD5`：
    - availability = `!0x0803F000() && effective_leadership(linked_root(current_selected)) > 0x45`
    - `0x0805B670(current_selected)` 现已 exact 到：
      - `linked_root = 0x0805A6B8(current_selected)`
      - `effective_leadership = 0x0805B528(linked_root) = 0x080069D8(linked_root)`
      - `0x08006968` 直读 `profile +0x1E = 统率`
      - `0x0800698C` 先取 `wound_bucket = runtime-B +0x08 & 7`，计算
        `max(1, profile[0x1E] - 4*wound_bucket)`
      - `0x080069D8` 再叠加 `0x0805FF2C(officer, 0)`；若 additive 恰为
        `100` 则直接返回 `100`
      - 同族函数中 `0x08006AA8` 对武力执行相同伤病扣减，
        `0x08006AF4` 再加 item stat `1`，但没有 additive `100` 的硬返回；
        `0x08006BAC` 智力和 `0x08006C64` 魅力不扣伤病，后者保留
        additive `100` 的硬返回
    - top-level 先经 `0x08029784(current_selected, enemy_officer, list)` 建 **same-side local-neighbor co-attacker list**
    - `0x08029784` 的 list source 是 `0x0804D658(target, out_list)`
    - `0x0804D658(unit, out_list)` = around-unit opposite-side local-neighbor count/list wrapper
      - exact flow：

```text
(x, y) = get_unit_xy(unit)
side = 0x0805BD18(unit)
0x0804D368(x, y, side ^ 1, 0, out_list)
```

    - `0x0804D368(x, y, wanted_side, mode, out_list)` = shared local-neighbor unit collector
      - exact flow：

```text
mode_bit = mode & 1

if out_list == NULL:
    list_base = stack+0x28                # local 7-slot halfword scratch
    dir_code_list = 0x081E47EC            # fixed [1,2,3,4,5,6]
else:
    list_base = out_list
    dir_code_list = 0x0802E0D4(stack+8)   # shuffled [1,2,3,4,5,6]

prefill list_base[0..6] = 0xFFFF
write_ptr = list_base

for i in 0..5:
    dir_code = dir_code_list[i]
    unit = 0x0804D2F0(x, y, dir_code)
    if unit == 0xFFFF:
        continue

    if mode_bit != 0 and 0x0805AF48(unit) <= 0x1E:
        continue

    dup = 0
    for prev in (i - 1) down to 0:
        if list_base[prev] == unit:
            dup = 1
            break

    if dup == 0 and 0x0805BD18(unit) == wanted_side:
        *write_ptr++ = unit

return (write_ptr - list_base) >> 1
```

      - `0x0804D2F0(x, y, dir_code)` = one-step projected occupant lookup
        - exact flow：

```text
proj_x = x
proj_y = y

if 0x0803F7B8(&proj_x, &proj_y, dir_code) == 0:
    return 0xFFFF

return 0x0803DF98(proj_x, proj_y)
```
      - `0x0804D55C(x, y, out_list)` = current-turn same-side local-neighbor count/list wrapper：

```text
current_side = 0x0803FF80(0x0200F450[2])
0x0804D368(x, y, current_side, 0, out_list)
```

      - `0x0804D5A8(unit, out_list)` = around-unit same-side local-neighbor count/list wrapper：

```text
(x, y) = get_unit_xy(unit)
side = 0x0805BD18(unit)
0x0804D368(x, y, side, 0, out_list)
```

      - `0x0804D5F8(x, y, out_list)` = current-turn opposite-side local-neighbor count/list wrapper：

```text
current_side = 0x0803FF80(0x0200F450[2])
0x0804D368(x, y, current_side ^ 1, 0, out_list)
```

      - `0x0804D6BC(x, y, out_list)` = current-turn opposite-side local-neighbor count/list wrapper + `mode_bit = 1`
      - `0x0804D724(unit, out_list)` = around-unit opposite-side local-neighbor count/list wrapper + `mode_bit = 1`
    - count `== 0` 直接走 epilogue：不调用攻击、不耗 RNG、不写 runtime/init/global
    - count `== 1` 在 `0x08029C22` 直接调用 even entry `0x08028CF0`，内层返回
      `0x08029C27` 后继续走本 handler epilogue
    - count `> 1` 才进入 cooperative / surrounding assault family；公开 short label 现可 final 成 `一斉`
    - `0x08029BD5` 的 exact apply 现已可固定成：

```text
first pass over helper_list:
    total_helper_strength += get_runtimeB_12(helper)
    0x0805C194(helper, 0x0805B044(helper))
    0x080BB714(0x020221FC, helper)
    0x0805B88C(helper, rand(3) + 1)

0x0803BC54(target, helper_list, helper_count)

second pass over helper_list:
    helper_loss = 0x08029880(helper, target, total_helper_strength, helper_count)
    record helper_loss into the parallel halfword list
    if get_runtimeB_12(target) == 0:
        break

prepend target + target_loss to the same presenter list
0x080375E4(...)
0x080378D4(target, target_loss, 1)
sweep helper_list again and route any zeroed helper through 0x0805E788(...)
```

      - handler 本体不重复 `统率>0x45` availability gate；该 gate 只属于
        `0x0802C658` 的 slot 构造。count `>1` 第一遍对每个 helper 的 linked root
        执行 `0x0805C194`，因此 readiness 归零/action-ended 的准确归属是 helper list，
        不是另造一个 selected-actor tail。route-work、位置与朝向均保持不变
      - `0x08029EFC pop {r0}; 0x08029EFE bx r0` 表明 handler 没有业务返回值；
        2C85C 间接调用时 native `r0=0x0802C9CF`

      - `0x0803BC54(target, helper_list, helper_count)` = cooperative-assault staging / presenter wrapper
        - exact flow：

```text
0x080B60F8(0x02013400)
0x080BF204(0x020223D8)
alloc scratch from 0x08280708

target_lx = battle_x(target)
target_ly = battle_y(target)
0x080363A8(&target_lx, &target_ly)

for i in 0 .. helper_count-1:
    helper = helper_list[i]
    0x0803B89C(target, helper, &anchor_x[i], &anchor_y[i])

for phase in 0 .. 0x13:
    if 0x080B6118(0x02013400) == 0:
        0x080B60D0(0x02013400, 0x0A)

    frame_code = ((phase >> 1) & 1) + 1
    0x0803BBB0(anchor_x, anchor_y, helper_count, 0x00FF, frame_code)

0x0803BBB0(anchor_x, anchor_y, helper_count, 0x00FF, 0)
0x080015B0(0, 1)
```

      - `0x0803BBB0(x_list, y_list, count, unused_r3, frame_code)` = phased pairwise-anchor presenter loop

```text
for i in 0 .. count-1:
    encoded = frame_code | (i << 4)
    0x0803B918(x_list[i], y_list[i], encoded)
    0x08036544(1)
```

        - 这颗 `unused_r3` 当前 caller 里固定传 `0x00FF`，本体未消费

      - `0x0803B918(local_x8, local_y8, encoded)` = exact cooperative-anchor sprite materialize / clear helper

```text
slot_group = 0x080CC028(encoded >> 4, 3)   # (encoded >> 4) % 3
phase_nibble = encoded & 0x0F

if phase_nibble in {1, 2}:
    tile_attr = 0x6528 + (phase_nibble - 1) * 4
    0x08001630(local_x8, local_y8, tile_attr, 0x40000000)
elif phase_nibble == 0:
    0x080015B0(slot_group, 1)
else:
    no-op
```
      - `0x080375E4(officer_list, value_list, count, mode)` = shared battle-result presenter dispatcher
        - exact flow：

```text
for i in 0 .. count-1:
    officer = officer_list[i]
    local_x[i] = battle_x(officer)
    local_y[i] = battle_y(officer)
    0x080363A8(&local_x[i], &local_y[i])

if mode != 0:
    0x08036A4C(local_x, local_y, value_list, count)
else:
    0x08037424(local_x, count, value_list, local_y)   # reorder the three parallel lists in-place

    for i in 0 .. count-1:
        sign_list[i] = (-1 if i < (count >> 1) else 1)

    if count == 3 and local_x[0] == local_x[1]:
        sign_list[1] = sign_list[0]

    0x08036E74(local_x, local_y, sign_list, value_list, count)

0x08036544(3)
```

        - 也就是：
          - `mode != 0` 直接走 value-only result presenter
          - `mode == 0` 会先把 `local_x / local_y / value_list` 三张并行表做一次 in-place reorder，再按位置构造 `sign_list`
      - `0x08037424(primary_list, count, secondary_a, secondary_b)` = shared 3-list in-place reorder helper

```text
for outer in 0 .. count-1:
    for inner in count-1 down to outer+1:
        if primary_list[inner] < primary_list[inner - 1]:
            swap(primary_list[inner],   primary_list[inner - 1])
            swap(secondary_b[inner],   secondary_b[inner - 1])
            swap(secondary_a[inner],   secondary_a[inner - 1])
```

        - **以 `primary_list` 升序为主键、并镜像交换另外两张 halfword 表的 bubble-sort helper**
      - `0x080378D4(officer, value, clamp_mode)` = shared cell-value write helper

```text
if clamp_mode == 0:
    value = min(value, get_runtimeB_12(officer))

x = battle_x(officer)   # via 0x0805A738
y = battle_y(officer)   # via 0x0805A75C
0x08037330(x, y, value, 0)
```

        - 当前 direct 证据还能再收紧到：
          - `clamp_mode != 0` 时不会再对 `value` 做任何截断
          - 最终固定走 `mode = 0` 的 signed floating-number presenter，而不是 `0x08036A4C` 那条 value-only path

      - `0x08037880(officer)` = shared single-unit percent-value presenter/write wrapper

```text
x = battle_x(officer)
y = battle_y(officer)
value = 0x080CBFB0(get_runtimeB_12(officer), 0x64)
0x08037330(x, y, value, 1)
```

      - `0x08037330(x, y, value, mode)` = shared 1-entry battle-cell value presenter wrapper

```text
alloc scratch from 0x08280708

local_x = x
local_y = y
0x080363A8(&local_x, &local_y)

if mode != 0:
    0x08036A4C(&local_x, &local_y, &value, 1)
else:
    sign = (-1 if 0x0803F050() != 0 else 1)
    0x08036E74(&local_x, &local_y, &sign, &value, 1)

0x08036544(3)
```

      - `0x08036A4C(local_x, local_y, value_list, count)` = shared value-only staged numeric presenter
        - exact flow：

```text
count_u8 = count
min_x = 0x100
max_x = 0
min_y = 0x100
max_y = 0

for i in 0 .. count-1:
    abs_x[i] = local_x[i] * 8
    abs_y[i] = local_y[i] * 8 + 8
    min_x = min(min_x, abs_x[i])
    max_x = max(max_x, abs_x[i])
    min_y = min(min_y, abs_y[i])
    max_y = max(max_y, abs_y[i])

for i in 0 .. count-1:
    0x080365A4(i, abs_x[i], abs_y[i] - min_y, value_list[i], 1)

for tick in 0 .. 7:
    for i in 0 .. count-1:
        0x08036984(i, abs_x[i], abs_y[i] + (tick - 8))
    0x08036544(1)

0x08036544(count * 60)

while True:
    poll = 0x0807F5F0()
    if poll == 0:
        break
    if 0x0807F5F0() & 0x2000:
        break

for i in 0 .. count-1:
    0x080369BC(i)
```

          - **value-only battle floating-number family with absolute-grid staging, 8-step vertical drift, and count-scaled linger**
      - `0x08036E74(local_x, local_y, sign_list, value_list, count)` = shared signed staged numeric presenter
        - exact flow：

```text
count_u8 = count
min_x = 0x100
max_x = 0
min_y = 0x100
max_y = 0

for i in 0 .. count-1:
    abs_x[i] = local_x[i] * 8 - sign_list[i] * 2
    abs_y[i] = local_y[i] * 8 + 8
    min_x = min(min_x, abs_x[i])
    max_x = max(max_x, abs_x[i])
    min_y = min(min_y, abs_y[i])
    max_y = max(max_y, abs_y[i])

for i in 0 .. count-1:
    shown_value = 0x080CBFB0(value_list[i], 0x64)
    0x080365A4(i, abs_x[i], abs_y[i] - min_y, shown_value, 0)

for tick in 0 .. 7:
    step = 0x080CBB6C(tick + 8, 3)
    for i in 0 .. count-1:
        drift_x = abs_x[i] + sign_list[i] * step
        drift_y = abs_y[i] + (tick - 8)
        0x08036984(i, drift_x, drift_y)
    0x08036544(1)

0x08036544(0x3C)

while True:
    poll = 0x0807F5F0()
    if poll == 0:
        break
    if 0x0807F5F0() & 0x2000:
        break

for i in 0 .. count-1:
    0x080369BC(i)
```

        - 也就是：
      - `0x080365A4(slot_idx, local_x, local_y, value, style_flag)` = shared battle numeric-glyph materializer

```text
hundreds = 0x080CBFB0(0x080CC028(value, 1000), 100)
tens     = 0x080CBFB0(0x080CC028(value, 100), 10)
ones     = 0x080CC028(value, 10)

digit_ptr_h = 0x0803657C(hundreds)
digit_ptr_t = 0x0803657C(tens)
digit_ptr_o = 0x0803657C(ones)

staging = 0x02030000
copy 1/2/3 digit records into staging with digit-count-dependent alignment
0x080013C8(slot_idx * 2, staging, 4, 2)

tile_attr =
    (0x5400 | (slot_idx * 2)) if style_flag != 0
    else (0xB400 | (slot_idx * 2))

0x08001630(local_x, local_y, tile_attr, 0x400000)
```

        - 当前 direct 证据还能再收紧到：
          - digit record base = `0x0203B580`
          - digit record stride = `0x20`
          - `style_flag != 0` 与 `style_flag == 0` 的两条 tile-attr family 分别走 `0x5400` 与 `0xB400`
      - `0x0803657C(digit)` = shared digit-record pointer getter

```text
return 0x0203B580 + digit * 0x20
```

      - `0x08036544(frames)` = thin frame-wait wrapper

```text
while (--frames) != 0xFFFF:
    0x0807F658(0)
```

      - `0x08036984(slot_idx, local_x, local_y)` = shared numeric-sprite relocate/apply wrapper

```text
0x08001700(slot_idx, local_x, local_y, 1, 0, 1)
```

      - `0x080369BC(slot_idx)` = thin numeric-sprite clear wrapper

```text
0x080015B0(slot_idx, 1)
```

    - `0x08029880(helper, target, total_helper_strength, helper_count)` 的 exact core 可直接写成：

```text
helper_pool = total_helper_strength + 1

lhs =
  0x080288D4(
    helper,
    target,
    floor(0x080284DC(target, 0) * get_runtimeB_12(helper) / helper_pool)
  )

rhs =
  0x080288D4(
    target,
    helper,
    0x080284DC(helper, 0)
  )

ratio = 0x08071278(lhs, rhs)              ; 100*lhs/(lhs+rhs), both zero -> 50
comp  = 100 - ratio

sq_ratio = ratio * ratio
sq_comp  = comp * comp
sq_sum   = sq_ratio + sq_comp

shared_block = floor(get_runtimeB_12(target) * get_runtimeB_12(helper) / helper_pool)
target_block = floor(shared_block / 12) + 1
helper_block = floor(get_runtimeB_12(helper) / 12) + 1

target_loss_pre =
  0x0802892C(target_block, sq_comp, sq_sum)
  + floor(helper_block * (rand(10) + 10) / target_block)

helper_loss_pre =
  0x0802892C(helper_block, sq_ratio, sq_sum)
  + floor(target_block * (rand(15) + 5) / helper_block)

helper_loss_pre -= floor(helper_loss_pre * (helper_count - 1) / 20)

target_loss = min(get_runtimeB_12(target), target_loss_pre)
helper_loss = min(get_runtimeB_12(helper), helper_loss_pre)

0x0805AD9C(target, target_loss)
0x0805AD9C(helper, helper_loss)

return helper_loss
```

    - 其中 `0x0802892C(base, num, den)` 本身也已可直接实现成：

```text
floor(floor(base * (rand(0x29) + 0x50) / 100) * num / den) + rand(0x32) + 1
```
  - `index 2 / 0x0802A539`：
    - availability 只接受 `弩兵 / 強弩 / 連弩`
    - `0x0802C1E4(actor, target, relation)` 现在也已 exact：

```text
if actor not in {弩兵, 強弩, 連弩}:
    return 0

actor_tag  = 0x0805C470(actor)
target_tag = 0x0805C470(target)

if actor_tag == 15:
    return 0

if !0x0803F000():                                  # naval
    return (
        (actor is 弩兵 or actor is 連弩) and relation <= 3
    ) or (
        actor is 強弩 and relation <= 4
    )

if (actor_tag == 10 and target_tag == 10) or (
    actor_tag not in {10, 15} and target_tag not in {10, 15}
):
    return (
        (actor is 弩兵 or actor is 連弩) and relation <= 3
    ) or (
        actor is 強弩 and relation <= 4
    )

terrain_mix = 0x0805C4F0(actor, target)
dist2 = relation * relation + terrain_mix * terrain_mix

if actor is 弩兵:
    return dist2 <= 0x3D
if actor is 強弩:
    return dist2 <= 0x55
return dist2 <= 0x48                           # 連弩
```

    - 属于 **弓/弩系 ranged damage family**
      - `0x08029F04(unit, mode)` = **shared ranged / bombard score core**
        - `mode == 0` 给 `弩 / 強弩 / 連弩`
        - `mode == 1` 给 `発石`
        - exact core：

```text
officer_count = max(1, 0x08040BC0(unit, 0))

if mode == 0:
    stat_term = 225 * 0x0804DB1C(unit, 0)
else:
    stat_term = 0

morale_term = 0x0805B550(unit) + floor(0x0805B580(unit) / 2)
group_term = floor(floor(0x0805B8EC(unit) / officer_count) / 3)
status_term = 0x0805AEE8(unit) + 0x0805AF48(unit)

avg_term = floor((morale_term + stat_term + group_term + status_term) / 2)
return floor(avg_term * get_runtimeB_12(unit) / 1600) + 1
```

      - `0x0802A06C(actor, target)` = **shared ranged damage core**

```text
terrain_seed = 0x0802CB60(actor, target)

if 0x0803F000() == 0:
    base = 225 * (terrain_seed + 1)
else:
    actor_tag = 0x0805C470(actor)
    target_tag = 0x0805C470(target)

    if (actor_tag == 10 and target_tag == 10) or (
        actor_tag not in {10, 15} and target_tag not in {10, 15}
    ):
        base = 225 * (terrain_seed + 1)
    else:
        terrain_mix = 0x0805C4F0(actor, target)
        base = 225 * (floor((terrain_seed * terrain_seed + terrain_mix * terrain_mix) / 11) + 1)

actor_score = 0x08029F04(actor, 0)
target_score = 0x08029F04(target, 0)

den_input = (get_runtimeB_12(target) - target_score) & 0xFFFF
den = 0x08070FB0(den_input)
temp = 0x0807104C(actor_score, base, den)
temp = 0x0807104C(temp, 6, 0x08028820(target, actor) + 2)

if actor passes 0x0805BABC(actor) != 0:
    temp = 0x0807104C(temp, 3, 2)
if actor passes 0x0805BAE8(actor) != 0:
    temp = (temp * 3) & 0xFFFF

damage = (0x0807104C(temp, rand(40) + 80, 100) + 10) & 0xFFFF
```

      - `0x08070FB0(value)` 的数值语义是 `isqrt(value & 0xFFFF)`；函数整段
        `0x08070FB0..0x0807104C` 的 SHA-256 为
        `c9b33e5f1a278ccc02b929ab008da5f70d5a689147cf072a79286426977fa905`
      - `0x0807104C(a,b,c)` 每个参数先截成 u16；`c==0` 返回 `0xFFFF`，否则返回
        `floor((a*b)/c) & 0xFFFF`。因此 `target_troops < target_score` 不是负数开方，
        而是先发生 u16 下溢；denominator 为零也不允许用 Python 防零默认值替代

      - `0x0802A539(actor, target)` 的 apply tail 也已 exact：

```text
0x0803C3C8(actor, target, 0)
damage = 0x0802A06C(actor, target)
0x0802A4E0(target, damage)      ; presenter only
0x0805AD9C(target, damage)
0x08037880(target)

if get_runtimeB_12(target) == 0:
    0x0805E788(target, 0x0805BC24(actor), 1, 0)
else:
    0x0802A2D0(actor, target, 0, 0)

0x0805C194(actor, get_runtimeB_16(actor))
0x0805B88C(actor, rand(3) + 1)
```

      - handler body 不重复 ranged availability；到达 apply 后固定执行一次 damage
        RNG 和一次 cost RNG。`0x0805C194` 在 damage/击破分支之后发生，写 linked-root
        readiness/action-ended；位置、朝向、battle global 与 route-work 不变
      - `0x0802A608 pop {r0}; 0x0802A60A bx r0`，经 2C85C 调用时 native
        `r0=0x0802C9CF`
  - `index 3 / 0x0802A8F1`：
    - availability = `0x0805B820(current_selected) != 0 && !0x0803F000() && battle_work[0x0D] not in {3,4}`
    - 也就是：
      - actor 的 linked-root `runtime-B +0x18` raw capability byte 非零
      - 必须是海戦
      - `0x0200F3EC[0x0D]` 不能是 `3 / 4`
    - 属于 **incendiary / 火矢 family**
    - `0x0802A8F0(actor,target)` 的 outer apply 顺序是：

```text
0x0805A780(actor, ...)
0x0805B84C(target)
0x0803C3C8(actor, target, 0)
damage_core = 0x0802A06C(actor, target)
damage = 0x0807104C(damage_core, 8, 5)
0x0802A4E0(target, damage)
0x0805AD9C(target, damage)
0x08037880(target)
0x0802A764(actor, target)

if get_runtimeB_12(target) == 0:
    0x0805E788(target, 0x0805BC24(actor), 1, 0)
else:
    0x0802A2D0(actor, target, 0, 0)

0x0805C194(actor, get_runtimeB_16(actor))
0x0805B88C(actor, rand(3) + 1)
```

    - 这里 `0x0807104C` 的 u16/除零语义与弩射相同。outer body 不重复 capability、
      海战或天气 availability gate；若它被直接调用，天气 `3/4` 仍会先做伤害，只有
      `0x0802A764` 自身跳过起火概率 RNG。最后总会执行 linked-root action-end 和
      一次 cost RNG；`runtime-B +0x18` capability byte 不扣减
    - `0x0802A764(actor,target)` 的起火 tail 为：

```text
if current_city_work[0x0D] in {3, 4}:
    return                              # 此 tail 零 RNG、零 fire 写入

special = 0x0803EF78()
marker_adjacent = 0x0803E518(target_x, target_y)

if special:
    chance = max(0, score(actor, 2) + 16 - score(target, 2))
elif marker_adjacent:
    chance = 100
else:
    terrain = 0x0803EC88(target_x, target_y) & 0x0F
    chance = max(
        0,
        score(actor, 8)
        + *(u8*)(0x081E3AE2 + terrain) * 8
        - ((score(target, 8) >> 1) + 90),
    )

chance = min(chance, 100)
if rand(100) < chance:
    if 0x0803E518(target_x, target_y):
        0x0802A6D0()                    # marker 周围 direction 0..6
    else:
        0x0802A674(target_x, target_y)  # 目标格 fire bit
```

    - `score(unit,divisor) = (isqrt(troops & 0xFFFF) + floor((B14+B15)/divisor))
      & 0xFFFF`，对应 `0x0802A60C`。`0x0803EF78` 仅在 current-city-work
      `+0x10 != 0` 且 map class `+0x0C` 落在 `0x13..0x15` 时非零；旧的
      `0x12..0x15` 范围不成立
    - `0x0803E518` 还要求 `+0x10 != 0`、EF78 为零、`0x0803FE48()==0`，再把
      target 的 direction `0..6` 投影格与 marker `+0x32/+0x33` 比较。起火成功后
      marker path 的 `0x0802A6D0` 对 marker 周围 direction `0..6` 写 fire，并经
      `0x0803E5D0` 清 `+0x13 bit0`、把 `+0x32/+0x33` 写成 `0xFF`
    - weather-3 fixture 的完整 RNG upper 仅为 `(40,3)`；marker 强制成功 fixture
      为 `(40,100,3)`。前者证明 A764 不耗概率 RNG，后者证明 damage、概率、cost
      的先后顺序以及多格 spread/current-city-work 清理
    - tail 的独立 ROM body hash 为：`0x0802A60C..0x0802A674`
      `e6ad052f9ed0f04873033ee6827190bd382f359179504baa381ffa4d16c11e6f`；
      `0x0802A674..0x0802A6D0`
      `0e7290d42127bd86badc3a368f7ec8cd7153ce4d32c39f66e23af5fef59868a1`；
      `0x0802A6D0..0x0802A764`
      `f7b7a1ff97a92aacf9f00db7457e97a609d3dbb1a56da66ddb1335c97edc4ad4`；
      `0x0802A764..0x0802A8F0`
      `457ac9abe2720b1fc60598d74e085413e100d68cf806638d0e8390b1b709e754`；
      `0x0803E518..0x0803E5D0`
      `6b2ccbb6fdc8b27c4f848ae127663d93022a1b72481aecf8b11f4121c164207c`；
      `0x0803E5D0..0x0803E63C`
      `69b28ef92432906268923fe3354aca24be8e9b5958122a010c99de6c5f85e153`；
      `0x0803EF78..0x0803EFBC`
      `a81e3849d6a8b4bbcb63167939b5e949b907449bf4745624dabead65729ddec6`
    - `0x0802A9F4 pop {r0}; 0x0802A9F6 bx r0`，经 2C85C 调用时 native
      `r0=0x0802C9CF`
  - `index 4 / 0x0802975D`：
    - availability = `0x0802C028(actor, target)`，现已 exact：

```text
if 0x0803F000() != 0:                           # non-naval
    return (
        !is_siege(actor)
        and !is_siege(target)
        and 0x0805C614(target) == 0
        and 0x0805C470(actor) != 15
        and 0x0805C470(target) != 15
    )

return 0x0803EF78() == 0                        # naval
```

    - 属于 **enemy-target direct attack family**
    - `0x0802975D` 自身只是 wrapper，直接落到 `0x08029354(actor, target)`
    - `0x08029354` 下面现已可拆出五条 exact subfamily：
      - `0x08028DC8(unit)` = **rare post-assault wounded-officer chooser inside the unit chain**
        - 它会先用 `0x08040BC0(unit, officer_list)` 取 unit 内 officer list
        - 过滤 `0x08007D5C(candidate) != 0` 的候选
        - 其余候选按 `0x08006AF4(candidate) = effective martial` 取最小值优先
        - 同值时若已有 current best，则用 `rand100() < 50` 做 tie-break
        - 无候选时返回 `0xFFFF`
      - `0x080290C8(actor, target)` = **rare post-assault wounded-officer side chooser**

```text
if rand100() < 98:
    return 0xFFFF

a15 = get_runtimeB_15(actor)
t15 = get_runtimeB_15(target)
a_troops = get_runtimeB_12(actor)
t_troops = get_runtimeB_12(target)
diff15 = abs(a15 - t15)

if diff15 > 0x13:
    return actor if a15 < t15 else target

if diff15 >= 2 * min(a_troops, t_troops):
    return actor if a_troops < t_troops else target

return actor if rand100() < 0x46 else target
```

      - `0x080291E0(actor, target, chosen_unit)` = **rare officer-wound apply / presenter family**
        - `chosen_officer = 0x08028DC8(chosen_unit)`；若回 `0xFFFF` 直接退出
        - `roll = rand(100)` 后分三档：

```text
if roll <= 0x3B:
    wound_tier = 1
elif roll <= 0x59:
    wound_tier = 2
else:
    wound_tier = 3

wound_level = floor(wound_tier / 3) + 1   ; 1 / 1 / 2
```

        - exact apply：

```text
0x08007D8C(chosen_officer, wound_level)
0x0805B298(chosen_officer, wound_level * 5)
```

        - message family 已有 direct string / table 直证：
          - `0x081E356C` -> `0x080DA54C / 0x080DA55C / 0x080DA564`
          - `0x081E3558 = に\n傷を負わせました`
          - `0x081E1B04 = しました`
          - `0x080DA54C = %sが怪我を%s`
          - `0x080DA564 = 今の突撃で%s%s`
      - `0x08028F08(actor, target)` = **direct-attack follow-up chance gate**

```text
lhs =
    sum_effective_martial_over_unit_chain(actor)
  + get_runtimeB_14(actor)
  + get_runtimeB_15(actor)
  + floor(sum_effective_martial_over_unit_chain(actor) / 3)

rhs =
    sum_effective_martial_over_unit_chain(target)
  + get_runtimeB_15(target)
  + floor(get_runtimeB_14(target) / 2)

lhs = max(0, lhs - rhs)
chance = lhs + rand(10)
success = rand100() < chance
```

        - 其中 `sum_effective_martial_over_unit_chain(officer)` 由 `0x0805B310` 计算：
          - 从 `linked_root = 0x0805A6B8(officer)` 开始
          - 沿 `0x0805AB40 = runtime-B +0x0E next` 扫整条 chain
          - 对每个 officer 累加 `0x08006AF4(officer) = effective martial`
      - `0x08028FF0(actor, target)` = **direct-attack follow-up placement gate**

```text
if !0x08028F08(actor, target):
    return 0

x, y = get_unit_xy(target)
dir  = 0x0803F8D0(actor, target)

if 0x0803F7B8(&x, &y, dir) == 0:
    return 0
if 0x0803E028(x, y) != 0:
    return 0
if 0x0803E8EC(x, y) != 0:
    return 0
if dir == 0x0F:
    return 0
if 0x0805BA64(actor) != 0 and dir == 5:
    return 0
return 1
```

        - 其中这里的 `0x0803E8EC(x, y)` 已不再按 placeable gate 解释，而是：
          - **shared battle-cell effect / fire-bit gate**
        - `0x0803F8D0(actor, target)`：
          - exact 到：
            - **battle-grid relation-direction code between actor and target**
          - exact flow：

```python
actor_x = get_unit_x(actor)
actor_y = get_unit_y(actor)
target_x = get_unit_x(target)
target_y = get_unit_y(target)

return 0x0803F828(actor_x, actor_y, target_x, target_y)
```

          - 其中 `0x0803F828(actor_x, actor_y, target_x, target_y)` 的 exact flow：

```text
for dir_code in 0..6:
    x = actor_x
    y = actor_y
    0x0803F7B8(&x, &y, dir_code)
    if x == target_x and y == target_y:
        return dir_code

return 0xFF
```
        - 因而 `0x08029354` 不只是“打一轮伤害”，而是：
          - **enemy-target direct assault family with repeat-count, rare officer-wound side effect, and follow-up placement gate**
        - `0x0802975C` 到达后不重复 `0x0802C028` availability；它唯一的 BL 是
          `0x08029778 -> 0x08029354`。`0x08029354` 的完成 tail 执行 selected actor
          linked-root 的 `0x0805C194` 和一次 `rand(3)+1` cost，位置/朝向/route-work
          不变；follow-up placement 属于这颗 body 内已记录的显式分支，不是失败时
          改选移动或通常攻击
        - `0x08029780 pop {r0}; 0x08029782 bx r0`，经 2C85C 调用时 native
          `r0=0x0802C9CF`
  - `index 5 / 0x0802B3B9`：
    - availability = `0x0802C500(actor, target, relation)`，现已 exact：

```text
if !0x0803F000():                               # naval
    return (
        0x0803EF78() == 0
        and relation == 1
        and 0x0805C290(target) == 0
        and !(
            0x0805C470(actor) == 10 and 0x0805C470(target) == 10
        )
    )

if 0x0805C290(target) != 0:
    return 0
if 0x0805C470(actor) == 15 or 0x0805C470(target) == 15:
    return 0
if 0x0805C470(actor) == 10 and 0x0805C470(target) == 10:
    return 0

if 0x0805C470(actor) == 10 or 0x0805C470(target) == 10:
    return relation == 1

terrain_mix = 0x0805C4F0(actor, target)
return relation * relation + terrain_mix * terrain_mix <= 0x3D
```

    - `0x0802AFBC` 用 `0x081E3594` 直接弹 `誰が一騎討ちを\n仕掛けますか？ / 誰が一騎討ちを\n受けますか？`
    - `0x081E35AB = 一騎討ちを挑んできました`
    - 属于 **一騎討ち family**
    - `0x0802B3B8` 必须保留 `0x0802AFBC` 的原始返回分支：返回 `0` 时直接
      epilogue，零 RNG/零状态写入；返回非零时执行 duel resolver，然后按
      `0x0803FE9C -> 0x0805A890` 扫 current-mode ring，对 nondelegated 且 readiness
      非零的 row 调 `0x080BB660`，最后 `0x080BB7C8` 重建 init summary。Python
      只接受显式布尔 `duel_challenge_accepted_0802afbc`，不猜 UI 决定
    - wrapper 的完整七个 BL 为：

```text
0802B3D4->0802AFBC  0802B3E6->0803FE9C  0802B40A->0805A890
0802B418->0805BE20  0802B42A->0805B044  0802B43E->080BB660
0802B454->080BB7C8
```

    - `0x0802B45C` epilogue 把保存 LR 装入 `r0`；经 2C85C 调用时 native
      `r0=0x0802C9CF`。此 wrapper 没有 `0x0805C194`，接受决斗不能等同于普通
      attack handler 的 readiness/action-end 写入
  - `index 6 / 0x0802B621`：
    - availability = `0x0802C560(actor, target, relation)`，现已 exact：

```text
if !0x0803F000() or actor is not 発石車:
    return 0

target_tag = 0x0805C470(target)

if target_tag not in {10, 15}:
    return 3 <= relation <= 6

terrain_mix = 0x0805C4F0(actor, target)
dist2 = relation * relation + terrain_mix * terrain_mix
return 9 < dist2 <= 0x62
```

    - 属于 **発石 / catapult-only bombardment family**
    - `0x0802B4F8(actor, target)` 现在也已 exact 到 direct-hit damage core：

```text
base = 300
target_tag = 0x0805C470(target)

if target_tag == 10:
    base += 50
elif target_tag == 15:
    base -= 50

actor_score = 0x08029F04(actor, 1)
target_score = 0x08029F04(target, 1)

den_input = (get_runtimeB_12(target) - target_score) & 0xFFFF
den = 0x08070FB0(den_input)
temp = 0x0807104C(actor_score, base, den)
temp = 0x0807104C(temp, 6, 0x08028820(target, actor) + 1)
damage_core = (0x0807104C(temp, rand(40) + 80, 100) + 10) & 0xFFFF
```

    - `0x0802B621(actor, target)` 的 direct-hit apply 也已 exact：

```text
damage = (0x0802B4F8(actor, target) + 200) & 0xFFFF

0x0802B464(actor, get_unit_x(target), get_unit_y(target))   ; impact-cell effect / presenter family
0x080378D4(target, damage, 0)
0x0805AD9C(target, damage)
0x08037880(target)

if get_runtimeB_12(target) == 0:
    0x0805E788(target, 0x0805BC24(actor), 1, 0)
else:
    0x0802A2D0(actor, target, 1, 1)

0x0805C194(actor, get_runtimeB_16(actor))
0x0805B88C(actor, rand(3) + 1)
```

    - denominator 的 u16 下溢、`0x08070FB0` 整数平方根、`0x0807104C` 除零返回
      `0xFFFF` 和每步低 16 位截断均与弩射相同；`+200` 也在 u16 上回绕
    - handler body 不重复 catapult availability；到达后严格一次 damage RNG、一次
      cost RNG，并在 damage/defeat tail 后由 `0x0805C194` 结束 linked-root action。
      runtime-A、battle global、位置、朝向与 route-work 不变
    - `0x0802B71C` epilogue 把保存 LR 装入 `r0`；经 2C85C 调用时 native
      `r0=0x0802C9CF`

其中已锁定的一条是：

- `index 4 / 0x0802975D -> 0x08029354`：
  - 属于 **enemy-target direct attack family**
      - `0x080284DC(unit, mode)` = **shared combat power core**
        - exact flow：

```text
officer_count = 0x08040BC0(unit, 0)
troops = get_runtimeB_12(unit)

if officer_count == 0:
    scale_base = 0x08070FB0(troops)
else:
    scale_base = floor(troops / 3)
    avg_troops = floor(troops / officer_count)
    if avg_troops > 10000:
        scale_base -= floor((avg_troops - 10000) / 4)
    scale_base = 0x08070FB0(scale_base)

extra_term = 0
if mode != 0:
    if 0x0803EF78() != 0:
        extra_term = 300 * 0x0804DB48(unit, 0)
    elif unit is 歩兵:
        extra_term = 150 * 0x0804DAC4(unit, 0)
    elif unit is 騎兵:
        extra_term = 300 * 0x0804DAF0(unit, 0)

morale_term = 0x0805B550(unit) + floor(0x0805B580(unit) / 2)
status_term = 0x0805AEE8(unit) + 0x0805AF48(unit)

if officer_count == 0:
    group_term = 0
    extra_term = 0
else:
    group_term = floor(floor(0x0805B8EC(unit) / officer_count) / 3)
    extra_term = floor(extra_term / officer_count)

return floor((morale_term + group_term + extra_term + status_term) * scale_base / 5)
```

    - `0x0802876C(x, y)` = **shared battle-cell positional base byte**
      - exact flow：

```text
terrain_lo = 0x0803EC88(x, y)
base = [0xFF, 6, 5, 9, 11, 13, 6, 5, 4, 6, 6, 6, 0xFF, 0xFF, 0xFF, 5][terrain_lo]

if 0x0803E8EC(x, y) != 0:
    base = max(0, base - 2)

weather = 0x0200F3EC[0x0D]
if weather == 3:
    base = max(0, base - (0x0803F000() != 0 ? 1 : 2))
elif weather == 4:
    base = max(0, base - (0x0803F000() != 0 ? 2 : 4))

return base
```

    - `0x08028820(side_a, side_b)` = **shared battle-side position / matchup modifier byte**
      - exact flow：

```text
metric_a = 0x0805C4A4(side_a)
metric_b = 0x0805C4A4(side_b)
pos_term = 0x0802876C(get_unit_x(side_a), get_unit_y(side_a))
gap = abs(metric_a - metric_b)

if metric_a > metric_b:
    return pos_term + gap
if metric_a < metric_b:
    return max(0, pos_term - gap)
return pos_term
```

    - `0x080288D4(side_a, side_b, base)` = **shared position-adjusted combat power**

```text
modifier = 0x08028820(side_a, side_b)
return floor(base * (modifier + 1) / 10) + 1
```

    - `0x08028990(actor, target, mode, presenter_or_accum)` = **shared mutual-damage resolver**
        - `mode == 1` = `index 0 / 0x08028CF1` / direct-call `0x08028CF0`
        - `mode == 2` = `index 4 / 0x08029354`
        - `mode == 3` = `slot2 / 0x08053610` repeated-injury apply family
      - exact core：

```text
target_side_power =
    0x080288D4(target, actor, 0x080284DC(target, 0))

actor_side_power =
    0x080288D4(actor, target, 0x080284DC(actor, 0))

target_ratio = 0x08071278(target_side_power, actor_side_power)
actor_ratio = 100 - target_ratio

sq_target = target_ratio * target_ratio
sq_actor  = actor_ratio * actor_ratio
sq_sum    = sq_target + sq_actor

target_troops = get_runtimeB_12(target)
actor_troops  = get_runtimeB_12(actor)

if mode == 2:
    target_block = floor(target_troops / 28) + 1
else:
    target_block = floor(target_troops / 16) + 1

actor_block = floor(actor_troops / 16) + 1

target_loss_pre =
    0x0802892C(target_block, sq_actor, sq_sum)
    + floor(actor_block * (rand(10) + 5) / target_block)

if target passes 0x0805BB6C(target) != 0:
    target_loss_pre >>= 1

target_loss = min(target_troops, target_loss_pre)
0x0805AD9C(target, target_loss)

actor_loss_pre =
    0x0802892C(actor_block, sq_target, sq_sum)
    + floor(target_block * (rand(15) + 5) / actor_block)

actor_loss = min(actor_troops, actor_loss_pre)

if mode == 2 or mode == 3:
    presenter_or_accum[0] += target_loss
    presenter_or_accum[2] += actor_loss
else:
    local_ids    = [target, actor]
    local_losses = [target_loss, actor_loss]
    0x080375E4(local_ids, local_losses, 2, 0)

0x0805AD9C(actor, actor_loss)
```

      - raw flow 上还要注意一处顺序细节：
        - target writeback 是先做的
        - actor_loss 先算出来并暂存

    - `index 0` = **single-target non-follow-up offensive apply**
    - `index 4` = **direct assault / attack apply with repeat-count, optional wound side-effect, and follow-up placement gate**
    - `slot2 / 同士討ち` success tail = **repeated-injury apply built on the same mutual-damage core**
- `0x0803090C(x, y)`：
    - **selected-unit empty-cell / siege-subcell one-step move family with optional post-step local attack**
  - 相关 exact helper 现已可先固定三条：
    - `0x08030194(x, y)` = direct selected-unit move apply

```text
selected = 0x0200FA3C
old_xy = 0x0805A780(selected)

0x0803E078(selected, 0)
0x08035E50(old_xy)
0x0805A7C4(selected, x, y)
0x0803E078(selected, 1)
0x08035E90(selected)
0x0805C194(selected, 0x0805B044(selected))
```

    - `0x0803E078(officer, present_flag)`：
      - exact 到：
        - **shared battle occupancy-grid write helper over `0x0200F466`**
      - exact flow：

```text
(x, y) = get_unit_xy(officer)
if x > 0x13 or y > 0x0A:
    return

value = (present_flag != 0) ? officer : 0xFFFF
cell_ptr = 0x0200F466 + 2 * (x + 20 * y)

*cell_ptr = value

if 0x0805BB6C(officer) != 0:
    (proj_x, proj_y) = (x, y)
    proj_mode = 0x0803F050() != 0 ? 2 : 6
    0x0803F7F0(&proj_x, &proj_y, proj_mode)
    proj_ptr = 0x0200F466 + 2 * (proj_x + 20 * proj_y)
    *proj_ptr = value
```

    - `0x0805A780(officer, out_x, out_y)`：
      - exact 到：
        - **battle `(x, y)` getter from `runtime-B +0x0A/+0x0B`**
      - exact flow：

```text
runtime_b = 0x0805A68C(officer)
*out_x = runtime_b->u8[0x0A]
*out_y = runtime_b->u8[0x0B]
```

    - `0x0805A7C4(officer, x, y)`：
      - exact 到：
        - **battle `(x, y)` setter to `runtime-B +0x0A/+0x0B`**
      - exact flow：

```text
if x != 0x00FF:
    if (x & 1) != 0 and y == 0x0A:
        0x0803FEC4()   # raw side path

    terrain_lo = 0x0803EC88(x, y)
    if terrain_lo == 0 or terrain_lo == 0x0C or terrain_lo == 0x0D:
        0x0803FEC4()   # raw side path

runtime_b = 0x0805A68C(officer)
runtime_b->u8[0x0A] = (u8)x
runtime_b->u8[0x0B] = (u8)y
```

    - `0x08035DD4(x, y)`：
      - exact 到：
        - **shared battle-cell active refresh wrapper over `0x020223D8`**
      - exact flow：

```text
0x080BE790(0x020223D8, x * 2, y * 2)
0x0803576C(x, y, 0)
```

    - `0x08035E50(x, y)`：
      - exact 到：
        - **active-gated `0x08035DD4` wrapper**
      - exact flow：

```text
obj = 0x020223D8
if 0x080D0B78(obj) == 0:
    return

0x08035DD4(x, y)
```

    - `0x08035E90(officer)`：
      - exact 到：
        - **shared `get_unit_xy -> 0x08035E50` current-cell redraw wrapper**
      - exact flow：

```text
if officer == 0xFFFF:
    return

(x, y) = get_unit_xy(officer)
0x08035E50(x, y)
```

    - `0x0803576C(x, y, flags)`：
      - exact 到：
        - **shared battle-cell redraw dispatcher under `0x020223D8`**
      - exact flow：

```text
occupant = 0x0803DF98(x, y)
if occupant != 0xFFFF:
    flags |= 0x08

if 0x0803E8EC(x, y) != 0:
    if 0x0803EF78() != 0 and occupant == 0xFFFF:
        0x0803E968(x, y, 0)
    else:
        flags |= 0x01

0x080355B4(x, y, flags)
```

        - 也就是：
          - `0x0803576C` 本体只负责按 `occupant / firebit / 0x0803EF78 / 0x0803E968` 修正 `flags`
          - terrain / occupant / overlay / flush 的真正 materialize 顺序都落在 `0x080355B4`

    - `0x080355B4(x, y, flags)`：
      - exact 到：
        - **shared battle-cell redraw / materialize dispatcher under `0x020223D8`**
      - exact flow：

```text
if 0x080D0B78(0x020223D8) == 0:
    return

(tmp_x, tmp_y) = (x, y)
0x08036444(&tmp_x, &tmp_y)
0x08034E98(tmp_x, tmp_y)

terrain_lo = 0x0803EC88(x, y)
if terrain_lo == 0x0F:
    0x08034F94(x, y)
elif (flags & 0x04) != 0:
    0x080353E4()

if (flags & 0x08) != 0:
    occupant = 0x0803DF98(x, y)
    if 0x0805C290(occupant) != 0 or 0x0805C3F0(occupant) != 0:
        0x080BB040(0x020221FC, occupant)
    else:
        0x080BB24C(0x020221FC, occupant)

if (flags & 0x01) != 0:
    0x08035468()

if (flags & 0x32) != 0:
    0x080BEF04(0x020223D8, tmp_x, tmp_y)
else:
    0x080BEDF8(0x020223D8, tmp_x, tmp_y)

0x080BDC84(0x020223D8, 0)
```

    - `0x08035818(x, y, occupant_or_ffff)`：
      - exact 到：
        - **shared `0x080355B4` flag-wrapper fed by firebit + optional occupant**
      - exact flow：

```text
flags = 0
if 0x0803E8EC(x, y) != 0:
    flags |= 1
if occupant_or_ffff != 0xFFFF:
    flags |= 8

0x080355B4(x, y, flags)
```

    - `0x08034E98(overlay_x, overlay_y)`：
      - exact 到：
        - **battle overlay-grid pointer getter plus current overlay/subcell snapshot seed into `0x020223D8`**
      - exact flow：

```text
packed = overlay_x + overlay_y * 0x50

0x080BED8C(0x020223D8, 0x08034E30(1, packed))
0x080BED20(0x020223D8, 0x08034E30(0, packed))

return 0x02039BC0 + packed * 2
```

    - `0x08034F44(x, y)`：
      - exact 到：
        - **shared battle overlay/subcell materialize + flush wrapper**
      - exact flow：

```text
(overlay_x, overlay_y) = (x, y)
0x08036444(&overlay_x, &overlay_y)
0x080BEAF4(0x020223D8, x, y)
0x080BDC84(0x020223D8, 0)
```

    - `0x08035ED8(officer)`：
      - exact 到：
        - **shared current-cell occupancy snapshot / clear / redraw / restore helper**
      - exact flow：

```text
(x, y) = get_unit_xy(officer)
saved_primary = 0x0803DF98(x, y)
saved_proj = 0xFFFF

0x0803E078(officer, 0)

if 0x0805BB6C(officer) != 0:
    (proj_x, proj_y) = (x, y)
    dir = (0x0803F050() != 0) ? 2 : 6
    0x0803F7F0(&proj_x, &proj_y, dir)
    saved_proj = 0x0803DF98(proj_x, proj_y)

0x08035E50(x, y)

if saved_primary != 0xFFFF:
    0x0803E078(saved_primary, 1)
if saved_proj != 0xFFFF:
    0x0803E078(saved_proj, 1)
```

    - `0x08035FCC(officer)`：
      - exact 到：
        - **shared current-cell occupancy pulse / redraw / restore helper**
      - exact flow：

```text
(x, y) = get_unit_xy(officer)
saved_primary = 0x0803DF98(x, y)
saved_proj = 0xFFFF

0x0803E078(officer, 1)

if 0x0805BB6C(officer) != 0:
    dir = 0x0803F050() != 0 ? 2 : 6
    (proj_x, proj_y) = (x, y)
    0x0803F7F0(&proj_x, &proj_y, dir)
    saved_proj = 0x0803DF98(proj_x, proj_y)

0x08035E50(x, y)
0x0803E078(officer, 0)

if saved_primary != 0xFFFF:
    0x0803E078(saved_primary, 1)
if saved_proj != 0xFFFF:
    0x0803E078(saved_proj, 1)
```

      - 两条 helper 的唯一区别就是：
        - `0x08035ED8` = `clear self -> redraw -> restore others`
        - `0x08035FCC` = `show self -> redraw -> clear self -> restore others`

    - `0x080363A8(ptr_x, ptr_y)`：
      - exact 到：
        - **battle-grid -> current `0x020223D8` local coordinate transform**
      - exact flow：

```text
grid_x = *ptr_x
grid_y = *ptr_y

local_x = 0x080BECA8(0x020223D8, grid_x * 2)
local_y = 0x080BEC7C(0x020223D8, grid_y * 2) + 2 + (grid_x & 1)

*ptr_x = local_x
*ptr_y = local_y
```

    - `0x080BF0F8(obj)`：
      - exact 到：
        - **cursor-subobject materialize wrapper over `0x080C0D48(obj + 0x38)`**
      - exact flow：

```text
cursor = obj + 0x38
0x080C0D48(cursor)
```

      - 也就是：
        - `0x080BF0F8` 自身不做坐标投影；真正的 `battle-grid -> local` transform 与固定 `0x08001630(..., 0x7560, 0x80000000)` materialize call 都落在下游 `0x080C0D48`
      - 其中：
        - `0x080C0D48(cursor)`：

```text
(tmp_x, tmp_y) = (cursor->u16[0], cursor->u16[1])
0x080363A8(&tmp_x, &tmp_y)

if 0 <= tmp_x <= 0xF0:
    0x08001630(
        0,
        (tmp_x - 1) * 8,
        (tmp_y - 1) * 8,
        0x7560,
        0x80000000,
    )
```
    - `0x080BF204(obj)`：
      - 当前 exact 可写成：
        - **paired cursor/presenter reset wrapper over `0x080C0E9C(obj + 0x38)` plus `0x080BC254(0x0202237C)`**
      - exact flow：

```text
0x080C0E9C(obj + 0x38)
0x080BC254(0x0202237C)
```

      - 其中：
        - `0x080C0E9C(cursor)`：

```text
0x08001A30(0, 0xFF, 0xFF, 0xFF, 0, 0)
0x080C0DB8(cursor)   # thin wrapper to 0x080015B0(0, 1)
```

          - 即：
            - 先发一笔 fixed clear/setup call
            - 再 clear cursor-side sprite slot `0`
        - `0x080BC254(helper)`：

```text
if helper->u16[0x28/2] != 0:
    helper->u16[0x28/2] = 0
    0x080C8CDC(helper)

if helper->u16[0x2A/2] == 1:
    helper->u16[0x2A/2] = 0
    0x08001700(0x24, 0xB0, 0, 1, 1, 0)
    0x08001700(0x25, 0xD8, 0, 1, 1, 0)
```

      - 因而工程上最稳的读法是：
        - `0x080BF204` 先跑 cursor-side fixed clear/setup，再把 `0x0202237C` helper object 的 `0x28 / 0x2A` 两颗 runtime flag 做 exact reset/apply tail
    - `0x080BF110(obj, x, y)`：
      - 当前 exact 可写成：
        - **shared battle cursor seed / relocate wrapper**
      - exact flow：

```text
0x080BE790(obj, x * 2, y * 2)
0x080C0DCC(obj + 0x38, x, y)
```

      - 其中：
        - `0x080C0DCC(cursor, x, y)`：

```text
0x080C0CEC(cursor, x, y)
0x080C0D48(cursor)
```

        - `0x080C0CEC(cursor, x, y)`：

```text
if x > 0x13:
    0x0803FEC4()
if y > 0x0A:
    0x0803FEC4()

cursor->u16[0] = x
cursor->u16[1] = y
```

      - 也就是：
        - 它会先把 `0x020223D8` anchor 朝 `(x * 2, y * 2)` 对齐，再把 `obj + 0x38` 那颗 cursor-subobject 写到新 battle-grid 坐标，并立即走 `0x080C0D48` materialize
    - `0x080BE790(obj, target_x2, target_y2)`：
      - exact 到：
        - **shared `0x020223D8` viewport / anchor clamp runner with optional step-scroll apply**
      - exact flow：

```text
if obj->0x24 == 0 or obj->0x26 == 0:
    return 0

left   = target_x2 - 2
right  = target_x2 + 2
top    = target_y2 - 2
bottom = target_y2 + 2

flags = 0
desired_x = 0
desired_y = 0

cur_x = 0x080D15E8(obj)
if left < cur_x:
    flags |= 1
    desired_x = left
elif cur_x + 0x1E <= right:
    flags |= 1
    desired_x = right - 0x1C

cur_y = 0x080D15A0(obj)
if top < cur_y:
    flags |= 2
    desired_y = top
elif cur_y + 0x12 <= bottom:
    flags |= 2
    desired_y = bottom - 0x10

if flags != 0:
    0x080BE448(obj, desired_x, desired_y, flags)

return flags
```

      - raw flag meanings：
        - `bit0 = x-anchor changed`
        - `bit1 = y-anchor changed`
    - `0x080BB390(base, officer, old_x, old_y, new_x, new_y)`：
      - exact 到：
        - **shared `0x020221FC` init-entry movement tween runner for one officer**
      - exact flow：

```text
0x080BAF1C(base, officer)

entry = base + 0x10
while 0x080BA410(entry) != officer:
    entry += 0x20

if 0x080BAF44(base, entry) == 0:
    return

0x080363A8(&old_x, &old_y)
0x080363A8(&new_x, &new_y)

dx = new_x - old_x
dy = new_y - old_y

for tick in 0..7:
    0x080BA8A0(entry, dx, dy)
    0x08036544(1)
```

    - `0x0802FFD0(x, y)` = direct move accept predicate over clicked cell

```text
if 0x0803E8EC(x, y) != 0:
    return 0
if 0x0803E028(x, y) != 0:
    return 0

if 0x0803EFBC() == 0:
    return 1

if 0x0804D92C(x, y) == 0:
    return 0
if 0x0804D9A0(selected) == 0:
    return 0

tag = 0x0805C4A4(selected)
hi  = 0x0803EDA0(x, y)

if tag == 5 and hi == 1:
    return 1
if tag == 1 and hi == 5 and 0x0803EEA8() != 0 and 0x0805BD6C(selected) == 0:
    return 1
return 0
```

    - `0x0804D724(selected, out_list)` = post-step local enemy-neighbor count/list builder
      - exact flow：

```text
(current_x, current_y) = get_unit_xy(selected)
side = 0x0805BD18(selected)
0x0804D368(current_x, current_y, side ^ 1, 1, out_list)
```

      - 这里的 `mode = 1` 不是换 side，而是额外要求候选 unit 满足 `0x0805AF48(unit) > 0x1E`
    - `0x080300E0(x, y)` = selected-unit move-target reachability predicate
      - exact flow：

```text
(cur_x, cur_y) = 0x0805A780(0x0200FA3C)
if (x, y) == (cur_x, cur_y):
    return 0

if 0x0802FFD0(x, y) != 0:
    return 1

readiness = 0x0805B044(0x0200FA3C)
route_score = 0x0200F03C[y * 20 + x]
return route_score <= readiness
```

        - **selected-unit clicked-cell move reachability over direct-move gate or prebuilt `0x0200F03C` route-score entry**

  - `0x0803090C(x, y)` 本体的 exact flow 现在可写成：

```text
selected = 0x0200FA3C

if 0x0802FFD0(x, y) != 0:
    0x08030194(x, y)
    return

initial_readiness = 0x0805B044(selected)
(current_x, current_y) = 0x0805A780(selected)
0x0802E7E4(current_x, current_y, 2, initial_readiness)
step_index = 0x0802F9A4(target_x, target_y, current_x, current_y)

while initial_readiness != 0 and step_index != 0xFFFF:
    dir_code = 0x0200F3C4[step_index]
    if dir_code == 0x00FF:
        break

    (next_x, next_y) = (current_x, current_y)
    current_lo = 0x0803EC88(current_x, current_y)
    next_lo = 0x0803F7B8(&next_x, &next_y, dir_code)
    if next_lo == 0:
        break

    step_cost = 0x0802E2A4(next_x, next_y)
    occupant = 0x0803DF98(next_x, next_y)

    if occupant != 0xFFFF:
        if 0x0805C68C(selected, occupant) != 0:
            break
        if occupant != selected:
            step_cost += 1

    if initial_readiness < step_cost:
        break

    remaining = initial_readiness - step_cost
    carry_cell_bit = 0

    if 0x0803E8EC(current_x, current_y) != 0 and 0x0803EF78() != 0:
        0x0803E968(current_x, current_y, 0)
        carry_cell_bit = 1

    0x08035ED8(selected)
    if 0x0803DF98(current_x, current_y) == selected:
        0x0803E078(selected, 0)
    0x08035E50(current_x, current_y)

    if carry_cell_bit != 0:
        0x0803E968(next_x, next_y, 1)

    0x0805A7C4(selected, next_x, next_y)
    0x080BE790(0x020223D8, next_x * 2, next_y * 2)
    0x080BB390(0x020221FC, selected, current_x, current_y, next_x, next_y)
    0x08035FCC(selected)

    if 0x0802EF64(current_x, current_y, current_lo, next_x, next_y, next_lo, &aux_x, &aux_y) != 0:
        0x0802F318(aux_x, aux_y)

    if 0x0803E7A8() != 0 and 0x0803E728(next_x, next_y) != 0 and 0x0805BD48(selected) != 0:
        0x0803E770(next_x, next_y, 0)

    if 0x0802F754(next_x, next_y, selected) != 0:
        0x0805C194(selected, 0x0805B044(selected))
        break

    local_enemy_count = 0x0804D724(selected, &local_enemy_list)
    if local_enemy_count != 0 and 0x0803E028(next_x, next_y) == 0 and remaining != 0:
        if 0x0805BB6C(selected) == 0:
            show confirm `0x081E368C = 攻撃%s`
            if accepted:
                move_ctx = 0x0804D658(selected, &local_enemy_list)
                0x0803E078(selected, 1)
                0x0802F7B4(selected, move_ctx, &local_enemy_list)

        0x0805C194(selected, 0x0805B044(selected))
        break

    step_index -= 1

0x0803E078(selected, 1)
0x08035E50(next_x, next_y)
0x08040F20(1)

if 0x0805B044(selected) == initial_readiness:
    return

if 0x0805B044(selected) != 0 and 0x0805BB6C(selected) == 0:
    move_ctx = 0x0804D658(selected, &local_enemy_list)
    if move_ctx != 0:
        show confirm `0x081E368C = 攻撃%s`
        if accepted:
            0x0802F7B4(selected, move_ctx, &local_enemy_list)

0x0805C194(selected, 0x0805B044(selected))

if 0x0802EE18(selected) != 0:
    (tail_x, tail_y) = 0x0805A780(selected)
    0x0802EE9C(tail_x, tail_y - 1)
```

  - 这条玩家空格移动链的边界证据已补齐：
    - `0x0803090C..0x08030F44`，1592 bytes，SHA-256 =
      `6f141f154378f128e32675e68331907a2fba92a36f6bf67666333e03bcb9321b`
    - 全 ROM 只有两个 direct caller：`0x0804BF04` 与 `0x0804BF68`，都在
      `0x0804BD8C`；不存在第三条玩家移动入口
    - 全函数 57 个 Thumb BL 已按完整 call-site/target 顺序写入 ROM-anchored audit；
      最终状态关键点依次为：
      `0x0803099E->0x0802E7E4`、`0x080309BA->0x0802F9A4`、
      `0x08030BCE->0x0805A7C4`、`0x08030D24/0x08030DFE/0x08030EDE->0x0805C194`
    - native epilogue 是 `pop saved LR into r0; bx r0`，因此 BF04/BF68 caller 看到的
      `r0` 分别是 Thumb return address，不是 move success/failure；`0x0804BD8C` 不读取
      该值，随后直接进入 shared tail
  - `0x0804BD8C` 每轮在 chooser 前先执行
    `0x0804BBF0 -> 0x0803C5CC -> 0x0802E7E4`；选中普通 reachable 空格后，
    `0x0803090C` 内又独立执行一次 `0x0802E7E4`。两次不能合并：
    - 每次 `0x0802E7E4` 都调用 `0x0802E0D4`
    - `0x0802E0D4` 固定做 10 轮 `rand(6), rand(6)`，即每次 route build 消耗
      20 次 RNG；普通空格移动从 overlay 到执行共消耗两组 20 次
    - `0x0802FFD0(x,y) != 0` 的 direct-move 分支直接进入 `0x08030194`，
      `0x0803090C` 本体不再调用 route builder，因而该执行分支额外 RNG 为 0
  - route-work 的实际状态语义为“覆盖并保留”，不是 command-end cleanup：
    - `0x0802E7E4` 覆盖 `0x0200F03C[220]` 与 `0x0200F1F6` work family
    - `0x0802F9A4` 先把 `0x0200F3C4[20]` 写成 `0xFF`，再写 reverse dir
    - `0x0803090C`、`0x0804BD8C` shared tail、`0x080BB714/0x080BB7C8` 和
      `0x0804BC0C` 都没有 route-work clear call；完成后保留最后一次 grid/work/dir buffer
  - 最终 apply 与写入范围：
    - 位置只经 `0x0805A7C4` 写 runtime-B `+0x0A/+0x0B`；runtime-A 不写
    - `0x08035FCC` 只是 occupancy pulse/redraw/restore，不写 facing；该链没有已证明的
      朝向字段写入
    - 成功结束时 `0x0805C194(selected, current_readiness)` 清 linked-root
      runtime-B `+0x16` 并置 `+0x1A bit 0x80`
    - 回到 `0x0804BD8C` shared tail 后再清当前 selected init-entry active、重建 active
      summary、执行 `0x0804AE20`；AE20 为零时清 overlay 并返回 `0`，非零时返回 `1`

  - 现有“普通玩家待机”口径必须校正：
    - `0x081E1C74` 的 `待機` 是武将状态标签，不是本链 battle command
    - 已知 wait-tail `0x08027B3C..0x08027B68`，44 bytes，SHA-256 =
      `8a544c16fde08c0c45292b8673542b6af19b3ac5c73a12c74399dd83b6f58370`
    - 它的三个 BL 只有 `0x0802542C / 0x080323C4 / 0x0805B070`；全 ROM 11 个
      direct caller 全在 `0x0802231C..0x08022B60` COM ladder 或
      `0x08026BA0` auto move/contact family，没有 `0x0804C3FC/C200/BD8C` caller
    - 因而当前可实现玩家语义是“移动后的统一 action-end”与
      `0x0804AF68`“结束当前 mode 全部命令”，不得补造独立玩家待机 handler

    - `0x0802F754(x, y, selected)` = post-step immediate local-contact resolver

```text
if 0x0803E398(x, y) != 0 and 0x0805BD48(selected) != 0:
    0x0802F690(selected, x, y)
    return 1
return 0
```

        - `0x0803E398(x, y)` = gated query wrapper over `0x0803E1F4(x, y, 0, 0, 0, 0)`
          - 先拒绝 `0x0803F000() != 0`
          - 再拒绝 `0x0803EF78() != 0`
          - 再拒绝 `0x0803FE74() != 0`
        - `0x0805BD48(selected)` 在这里不是泛化布尔，而只是 `battle_side(selected)`
      - 因而 `0x0802F754()` 的 caller-side exact 条件其实是：

    - `0x0802F7B4(selected, mode, id_list)` = local target chooser / direct-or-weakest-target attack apply family

```text
if mode == 1:
    0x08028CF0(selected, id_list[0])
    return

if 0x0805C5DC(selected) != 0 and 0x0805BE20(selected) == 0:
    while True:
        0x0803CAF0()
        canceled, pick_x, pick_y = chooser("どの部隊ですか？")
        if canceled != 0:
            0x0803CB00()
            return

        target = 0x0803DF98(pick_x, pick_y)
        if target == 0xFFFF:
            continue

        for idx in 0..5:
            if id_list[idx] == target:
                0x0803CB00()
                0x08028CF0(selected, target)
                return
        # chosen cell is not one of the offered local targets; reopen chooser

if 0x0805ACF8(selected) <= 0x05DC:
    return

best_target = 0xFFFF
best_strength = 0xFFFF
for idx in 0..mode-1:
    target = id_list[idx]
    strength = 0x0805ACF8(target)
    if best_strength >= strength:
        best_strength = strength
        best_target = target

0x08028CF0(selected, best_target)
```

        - `mode == 1` = direct-first-target branch
        - `r0 = selected u16`、`r1 = mode u8`、`r2 = id_list`；`mode` 必须非零，
          automatic 分支只扫描前 `mode` 个 u16，manual 分支固定核对前六个 u16
        - `mode != 1` 且 actor 过 `0x0805C5DC(selected)` 且 linked-root
          `0x0805BE20(selected) == 0` 时，走 manual chooser
        - `0x080BCC28` 返回 `0` 表示坐标有效、非零表示取消；空格、`0xFFFF` 或不在
          前六个 id 内都重新打开 chooser，显式输入耗尽不是 ROM 分支而是验证错误
        - 否则 `mode` 作为 candidate count；actor 的 `runtime-B +0x12 <= 0x05DC`
          时原样返回，不攻击；超过阈值才挑兵力最少目标，兵力相等时后出现者覆盖前者
        - 三条攻击调用后的内部 Thumb return 分别是 `0x0802F7E1`、`0x0802F8B1`、
          `0x0802F99B`；函数 epilogue 把保存的 caller LR 还给 `r0` 后 `bx r0`，所以
          caller 看见的是原 caller return address，不是动作成败布尔值
    - ROM 固定证据：
      - `0x0802F7B4..0x0802F9A4`，496 bytes，SHA-256 =
        `11ef31814b4976674508d492c1eb73a1900aeb397f5d1c8d14f284c0e7ada935`
      - 13 个 Thumb BL 的 call-site/target 顺序为：
        `F7DC->28CF0, F7EA->5C5DC, F7FE->5BE20, F80A->3CAF0,
        F81E->BCC28, F832->3CB00, F84C->3DF98, F892->3CB00,
        F8AC->28CF0, F8D2->5ACF8, F932->5ACF8, F954->5ACF8,
        F996->28CF0`
      - 全 ROM direct BL caller 为 `0x080307C6`、`0x08030892`、`0x08030DE2`、
        `0x08030EC2`
    - Python `gba_battle_local_target_dispatch_0802f7b4` 保留上述三条分支和 native
      return ownership，并把选中的目标交给已闭合的 `0x08028CF0`；chooser 取消和
      `<= 1500` automatic reject 不消耗 RNG、不写 runtime-A/B、battle global、位置、
      朝向或 route-work。攻击成立后的命中、互伤、伤害、击破、readiness/action-ended
      和 cost 全由 `0x08028CF0` 写入；focused raw diff 证明 F7B4 没有另加 runtime-A、
      battle-global、位置、朝向或 route-work 写入
    - automatic 分支扫描的候选 `id_list` 恒为**已部署单位**：`0x0804D724 -> 0x0804D368 ->
      0x0804D2F0 -> 0x0803DF98` 逐格从战场占据网格 `0x0200F466`（= `0x0200F450 + 0x16`）读取
      occupant，而占据网格只由 `0x0803E078(officer, present_flag)` 按 `get_unit_xy(officer)`
      逐单位写入（部署/移动驱动），每场战斗重建；未部署预备武将永不上网格，因此 automatic
      分支不会遇到无单位候选。Python `_occupied_by_xy` 据此恒等于 `battle.units`（war_launch
      materialize + appear-bushou 的部署集），不得用武将的陈旧 `battle_runtime_x/y`/
      `battle_runtime_b12` 属性或陈旧 runtime-B 记录把非部署官加入占据集；该 helper 的
      assault follow-up placement、`_unit_at_xy`（`0x0803DF98` occupant 查询）、coop-helper
      builder（`0x0804D658`）与 local enemy list（`0x0804D724`）四处调用均为占据网格语义
    - `0x0803090C` 的可选攻击提示也是显式输入：只有 local target 非空、linked-root
      readiness 非零且 actor 不是 siege 时才调用 `0x080B0108`；返回非零才进入
      F7B4，返回零只拒绝攻击。manual chooser 随后取消时同样不改走其他目标。无论
      提示拒绝还是 chooser 取消，外层移动 tail 仍按 `0x0805C194` 结束该 linked-root
      动作。当前 Python 交互入口执行最终 `0x08030EC2` surface；`0x08030DE2` 中途
      call-site 已由 ROM anchor 固定，但其逐步调度仍未单独拆成第二个 UI 时点
    - `0x0802F41C(unit)` = random unwounded-officer chooser inside the same unit

```text
count = 0x08040BC0(unit, officer_list)

repeat 100 times:
    i = 0x08071500(count)
    j = 0x08071500(count)
    swap(officer_list[i], officer_list[j])

for idx in 0..count-1:
    if 0x08007D5C(officer_list[idx]) == 0:
        return officer_list[idx]

return 0xFFFF
```

    - `0x0802F544(unit)` = rare post-trigger officer-wound side-effect on the same unit

```text
candidate = 0x0802F41C(unit)

if 0x08071468(3) != 0 and candidate != 0xFFFF:    # rand100() < 3
    if 0x0805C5DC(candidate) != 0:
        show `0x081E3674 -> 0x080DB208 = %s様、%sが怪我を%s`
        commander_name = 0x0805C8F0(candidate)
        officer_name   = 0x08008034(candidate)
        suffix         = 0x081E1B04

    wound_level = 0x08071500(4) + 1                # 1..4
    0x0805B298(candidate, wound_level * 7)
    0x08007D8C(candidate, wound_level)
```

    - `0x0802F5F8(unit)` = post-trigger troop-damage core on the same unit

```text
troops = get_runtimeB_12(unit)
fire_term = floor((runtimeB_14(unit) + runtimeB_15(unit)) / 7)
seed = floor(troops * (50 - fire_term) / 100) + 0x08071500(100)
damage = min(troops, seed)

0x080378D4(unit, damage, 0)
0x0805AD9C(unit, damage)
0x08037880(unit)
```

    - `0x0802F690(selected, x, y)` = shared post-step engineering-hazard trigger / apply / clear family
      - caller-side 已可 exact 锁到：
        - `0x0803E398(x, y)` 是对 family-0 的 gated query
        - `0x0803E3FC(x, y, 0)` = clear wrapper over `0x0803E1F4(x, y, 0, 1, 0, 0)`

```text
0x0803E078(selected, 1)
0x0802F358(x, y)
0x0802F5F8(selected)

other = 0x0803FE9C(0x0805BD18(selected) == 1 ? 0 : 3)
msg_selected = 0x080773B4(0x1F48, selected)
0x080B01C0(selected, msg_selected)
if other != 0xFFFF:
    msg_other = 0x080773FC(0x1F49, other, selected)
    0x080B01C0(other, msg_other)

0x0802F544(selected)
0x0803E3FC(x, y, 0)
```

      - 再结合 `0x0802F754()` 的 side gate，这里运行时实际固定成：
        - `other = 0x0803FE9C(0)`
        - set selected hidden cell/state
        - 播放 triggered-cell effect / timing loop
        - 结算 same-unit troop damage
        - 先发 selected-side `0x1F48` message，再按 `other != 0xFFFF` 发对侧 `0x1F49`
        - 再结算 rare same-unit officer wound
        - 最后 clear family-0 slot0 entry

    - `0x0802F358(x, y)` 本体不是数值函数，而是 exact 的 triggered-cell effect / timing loop

```text
for tick in 0..5:
    0x08035CF4(x, y)
    0x0807F658(6 - tick)
    0x08035E50(x, y)
    0x0807F658(3)
    0x08035C90(x, y)
    0x0807F658(tick + 1)

0x08035C90(x, y)
0x0803D0C0(x, y, 6)
0x0807F6FC(3)
0x08035E50(x, y)
```

    - `0x0802EE18(selected)` = late post-step terrain-tag gate

```text
if 0x0803F000() == 0:
    return 0
if 0x0805BB6C(selected) != 0:
    return 0
if selected is 騎兵:
    return 0

(cur_x, cur_y) = 0x0805A780(selected)
return 0x0803F7F0(&cur_x, &cur_y, 1) == 0x0C
```

    - `0x0802EE9C(x, y)` = exact terrain-tag `0x0C` chain clear / redraw family

```text
0x080BDEBC(0x020223D8)

(cur_x, cur_y) = (x, y)
while True:
    0x0803ED4C(cur_x, cur_y, 0x0F)
    0x08035E50(cur_x, cur_y)
    if 0x0803F7F0(&cur_x, &cur_y, 1) != 0x0C:
        break

(cur_x, cur_y) = (x, y)
if 0x0803F7F0(&cur_x, &cur_y, 4) != 0:
    0x08035E50(cur_x, cur_y)

0x080BDED0(0x020223D8)
0x080BE790(0x020223D8, x * 2, y * 2)
```

    - `0x0803F660(ptr_x, ptr_y, dir, mode)` = parity-aware projected-neighbor resolver
      - exact delta tables：
        - x-delta table `0x081E3EA8 = [0, 0, +1, +1, 0, -1, -1, 0]`
        - even-column y-delta table `0x081E3EF2 = [0, -1, -1, 0, +1, 0, -1, -2]`
        - odd-column y-delta table  `0x081E3F3C = [0, -1, 0, +1, +1, +1, 0, -2]`
      - 因而 `dir_code 0..6` 的 exact battle hex mapping 为：
        - `0 = self`
        - `1 = 上`
        - `2 = 右上`
        - `3 = 右下`
        - `4 = 下`
        - `5 = 左下`
        - `6 = 左上`
      - 只有 `0 <= new_x <= 0x13`、`0 <= new_y <= 0x0A` 时才继续
      - 并且存在一条额外 hard reject：
        - `new_y == 0x0A` 且 `new_x` 为奇数时直接失败
        - 因而 battle board 的有效格更准确是 **20×11 staggered hex field with bottom-row odd columns invalid**（有效格总数 = `210`）
      - 然后读 `terrain_lo = 0x0803EC88(new_x, new_y)`
      - `mode == 0` 时会额外拒绝 `terrain_lo == 0 / 0x0C / 0x0D`
      - 两种 mode 都要求 `terrain_lo <= 0x0F`
      - 成功时写回 `(new_x, new_y)` 并返回 `terrain_lo`；失败返回 `0`
    - `0x0803F7B8(ptr_x, ptr_y, dir)` = `0x0803F660(ptr_x, ptr_y, dir, 0)`
      - 即 ordinary move / route projection wrapper
    - `0x0803F7F0(ptr_x, ptr_y, dir)` = `0x0803F660(ptr_x, ptr_y, dir, 1)`
      - 即 raw projection wrapper；不额外拒绝 `0 / 0x0C / 0x0D`
    - `0x0802EF64(cur_x, cur_y, cur_lo, next_x, next_y, next_lo, &out_x, &out_y)` = complementary special-terrain `0x0C <-> 0x0F` chain trigger-anchor picker / predicate

```text
if cur_lo == 0x0F:
    out_x = cur_x
    out_y = cur_y

    if next_lo == 0x0F:
        return cur_x != next_x

    return !(
        cur_x == next_x and
        cur_y + 1 == next_y
    )

if cur_y == 0:
    return 0
if 0x0803EC88(cur_x, cur_y - 1) != 0x0F:
    return 0

out_x = cur_x
out_y = cur_y - 1

if next_lo == 0x0F:
    return !(
        cur_x == next_x and
        next_y + 1 == cur_y
    )

return 1
```

        - **在当前 cell 或其上方 `0x0F` anchor 之间挑触发点，并决定是否进入 special-terrain apply**
    - `0x0802F318(anchor_x, anchor_y)` = special-terrain `0x0F` chain trigger wrapper

```text
if 0x0802F06C(anchor_x, anchor_y) != 0:
    0x0802F1A4(anchor_x, anchor_y)
```

    - `0x0802F06C(anchor_x, anchor_y)` = exact contiguous-`0x0F` chain predicate

```text
if 0x0803EC88(anchor_x, anchor_y) != 0x0F:
    return 0

(x, y) = (anchor_x, anchor_y)
while 0x0803E028(x, y) == 0 and 0x0803F7F0(&x, &y, 1) == 0x0F:
    pass

(x, y) = (anchor_x, anchor_y)
while 0x0803F7F0(&x, &y, 4) == 0x0F:
    if 0x0803E028(x, y) != 0:
        return 0

occupant = 0x0803DF98(x, y)
if occupant == 0xFFFF:
    return 1
if 0x0805C6D0(occupant) == 0:
    return 1

return !(
    0x0805A738(occupant) == x and
    0x0805A75C(occupant) == y
)
```

    - `0x0805C6D0(unit)` = special-terrain `0x0F` occupant gate

```text
if 0x0803F000() == 0:
    return 0
if 0x0805BB6C(unit) != 0:
    return 0
if unit is 騎兵:
    return 0
return 1
```

    - `0x0802F1A4(anchor_x, anchor_y)` = exact `terrain_lo 0x0F -> 0x0C` chain rewrite / redraw family

```text
0x080BDEBC(0x020223D8)

(x, y) = (anchor_x, anchor_y)
do:
    0x0803ED4C(x, y, 0x0C)
    0x08035E50(x, y)
while 0x0803F7F0(&x, &y, 1) == 0x0F

(x, y) = (anchor_x, anchor_y)
last_proj = 0x0803F7F0(&x, &y, 4)
while last_proj == 0x0F:
    0x0803ED4C(x, y, 0x0C)
    0x08035E50(x, y)
    last_proj = 0x0803F7F0(&x, &y, 4)

if last_proj != 0:
    tmp_x = x
    tmp_y = y
    0x08036444(&tmp_x, &tmp_y)
    overlay_ptr = 0x08034DDC(0, tmp_x, tmp_y)
    overlay_ptr[0x0803F050() != 0 ? 1 : 0] = 0
    0x08035E50(x, y)

0x080BDED0(0x020223D8)
0x080BE790(0x020223D8, anchor_x * 2, anchor_y * 2)
```

    - `0x08036444(&x, &y)` = battle-cell -> overlay-subcell coordinate transform
      - `x = x * 2`
      - `y = (x_original & 1) ? (y * 2 + 1) : (y * 2)`
    - `0x08034DDC(layer, x, y)` = pointer into `0x02039BC0` battle overlay grid
      - `0x0802F1A4` 这里只用 `layer = 0`
      - 再按 `0x0803F050() != 0 ? 1 : 0` 选择同一 overlay entry 的 halfword slot
    - `0x08030F44(x, y)` = shared auto/delegated target-normalization + route-build + move-execute wrapper

```text
occupant = 0x0803DF98(x, y)

if occupant != 0xFFFF:
    (cur_x, cur_y) = 0x0805A780(current_selected)

    if 0x0803F828(x, y, cur_x, cur_y) != 0xFF:
        return 0
    if 0x0805CC10(occupant) == 0:
        return 0

    if 0x0803DE50(cur_x, cur_y) != 0:
        count = 0x0802D850(current_selected, x_list, y_list, 0)
        if count == 0:
            goto generic_path

        idx = 0x08071500(count)
        x = x_list[idx]
        y = y_list[idx]
        if 0x0802FFD0(x, y) != 0:
            0x08030194(x, y)
            return 1
        return 0

    side_flag = 0x0805CBA4(current_selected) == 0 ? 1 : 0
    count = 0x0802D6D8(x_list, y_list, side_flag, 0)
    if count != 0:
        idx = 0x08071500(count)
        x = x_list[idx]
        y = y_list[idx]

generic_path:
move = 0x0805B044(current_selected)
if 0x0802E7E4(x, y, 1, move) == 0:
    return 0

return 0x08030218(x, y)
```

        - current cell 已在 special gate-map `terrain_hi in {1,5}` 上时，先尝试 **随机同-family hi-tag cell的 direct move**
        - 若该 direct move candidate 不可直接执行，则 **当场返回 `0`**，不会再落回 generic path
        - current cell 不在这类 hi-tag 上时，才会先经 `0x0802D6D8` 随机挑一个 family cell，再走共享 `0x0802E7E4 -> 0x08030218`

        - **shared auto/delegated battle move wrapper over occupied-target normalization, path build, and multi-step execute**
    - `0x0805CC10(target)` = special gate-map cross-family occupant predicate

```text
if 0x0803EFBC() == 0:
    return 0

if 0x0805CBA4(current_selected) != 0:
    return 0x0805CBE4(target)

return 0x0805CBA4(target)
```

      - `0x0805CBA4(unit)` = `0x0803EFBC() != 0 && 0x0805C4A4(unit) > 4`
      - `0x0805CBE4(unit)` = same predicate 的 inverse
      - 工程上最稳的读法是：
        - **special gate-map 下，当前 selected 与 target 是否分属 `unit_type_tag <= 4` / `> 4` 两个 family**
    - `0x0803DE50(x, y)` = special gate-map and `terrain_hi in {1, 5}` predicate

```text
if 0x0803EFBC() == 0:
    return 0

hi = 0x0803EDA0(x, y)
return hi == 1 or hi == 5
```

    - `0x0802D850(selected, out_x, out_y, ignore_blockers)` = special gate-map hi-tag cell collector wrapper
      - 先按 `0x0805CBA4(selected)` 决定 hi family：
        - `selected_tag > 4` 时收 `terrain_hi == 5`
        - 否则收 `terrain_hi == 1`
      - 再直接委托 `0x0802D6D8(out_x, out_y, side_flag, ignore_blockers)`
    - `0x0802D6D8(out_x, out_y, side_flag, ignore_blockers)` = exact `20x11` scan over special gate-map hi-tag cells
      - 只有 `0x0803EFBC() != 0` 时才会工作
      - 扫描时要求 ROM-side mask table 对应格为 `0`
      - 目标 `terrain_hi = (side_flag == 0 ? 5 : 1)`
      - `ignore_blockers != 1` 时还要求：
        - `0x0803E8EC(x, y) == 0`
        - `0x0803E028(x, y) == 0`
      - 通过的格按 `(x, y)` 平行写入输出列表并返回 count
    - `0x08030218(x, y)` = shared auto/delegated multi-step move / contact executor over the current `0x0802E7E4(..., mode = 1, ...)` route work

```text
selected  = current_selected
is_siege  = 0x0805BB6C(selected)
remaining = 0x0805B044(selected)
entry_remaining_mirror = remaining

while remaining != 0:
    dir = 0x0802FF9C(selected)
    if dir == 0xFF:
        break

    (cur_x, cur_y) = 0x0805A780(selected)
    (next_x, next_y) = (cur_x, cur_y)
    cur_lo = 0x0803EC88(cur_x, cur_y)
    next_lo = 0x0803F7B8(&next_x, &next_y, dir)
    if next_lo == 0:
        break

    if is_siege:
        (proj_x, proj_y) = (next_x, next_y)
        proj_mode = 0x0803F050() != 0 ? 2 : 6
        if 0x0803F7B8(&proj_x, &proj_y, proj_mode) == 0:
            break

    step_cost = 0x0802E2A4(next_x, next_y)
    occupant = 0x0803DF98(next_x, next_y)

    if occupant != 0xFFFF:
        if 0x0805C68C(selected, occupant) != 0:
            break
        if occupant != selected:
            detour_dir = 0x0802FC28(next_x, next_y)
            if detour_dir == 0xFF:
                break
            if 0x0803F7B8(&next_x, &next_y, detour_dir) == 0:
                break
            if 0x0803E028(next_x, next_y) != 0:
                break
            detour_cost = 0x0802E2A4(next_x, next_y)
            if remaining < step_cost + detour_cost + 1:
                break
            step_cost += detour_cost + 1

    if is_siege:
        (proj_x, proj_y) = (next_x, next_y)
        proj_mode = 0x0803F050() != 0 ? 2 : 6
        if 0x0803F7F0(&proj_x, &proj_y, proj_mode) != 0 and 0x0803DF98(proj_x, proj_y) != 0xFFFF:
            break

    if remaining < step_cost:
        break
    remaining -= step_cost

    carry_cell_bit = 0
    if 0x0803E8EC(cur_x, cur_y) != 0 and 0x0803EF78() != 0:
        0x0803E968(cur_x, cur_y, 0)
        carry_cell_bit = 1

    0x08035ED8(selected)
    if 0x0803DF98(cur_x, cur_y) == selected:
        0x0803E078(selected, 0)
    0x08035E50(cur_x, cur_y)
    if carry_cell_bit != 0:
        0x0803E968(next_x, next_y, 1)

    0x0805A7C4(selected, next_x, next_y)
    0x080BF204(0x020223D8)
    0x080BF0F8(0x020223D8)
    0x080BE790(0x020223D8, next_x * 2, next_y * 2)
    0x080BB390(0x020221FC, selected, cur_x, cur_y, next_x, next_y)
    0x08035FCC(selected)

    if 0x0802EF64(cur_x, cur_y, cur_lo, next_x, next_y, next_lo, &aux_x, &aux_y) != 0:
        0x0802F318(aux_x, aux_y)

    if 0x0803E7A8() != 0 and 0x0803E728(next_x, next_y) != 0 and 0x0805BD48(selected) != 0:
        0x0803E770(next_x, next_y, 0)

    if 0x0802F754(next_x, next_y, selected) != 0:
        0x0805C194(selected, 0x0805B044(selected))
        goto finalize

    if 0x0804D724(selected, &local_enemy_list) != 0 and !is_siege and remaining != 0:
        if 0x0804D658(selected, 0) != 0:
            0x0802F7B4(selected, 0x0804D658(selected, 0), &local_enemy_list)
        0x0805C194(selected, 0x0805B044(selected))
        goto finalize

finalize:
0x0803E078(selected, 1)
0x08040F20(1)

if 0x0805B044(selected) == remaining:
    return 0

if 0x0805B044(selected) != 0 and !is_siege:
    if 0x0804D724(selected, &local_enemy_list) != 0:
        if 0x0804D658(selected, 0) != 0:
            0x0802F7B4(selected, 0x0804D658(selected, 0), &local_enemy_list)

0x0805C194(selected, 0x0805B044(selected))

if 0x0802EE18(selected) != 0:
    (x, y) = 0x0805A780(selected)
    0x0802EE9C(x, y - 1)

return 1
```

      - 因而 `0x08030218` 的返回值现在也可直接按：
        - `return 0` = 本次 auto/delegated runner 没有消费任何 readiness
        - `return 1` = 至少完成了一步 movement / contact / finalize

        - **current `0x0200F03C` route-score work 上的 shared current-cell next-dir chooser**
      - 因而 auto/delegated movement 现在已经不能再写成“直接 `0x08030194` 到目标格”：
        - 它会复用 path work、逐步 consume movement、在步后插入 local-contact / optional attack，并在 finalize 时一次性清空 remaining readiness
      - **20-byte reverse-path dir buffer for `0x0802F9A4`**
      - `0x0802F9A4(target_x, target_y, current_x, current_y)` 当前已可实现成：
        - 先把 `0x0200F3C4[0x14]` 全部清成 `0xFF`
        - 若 `(target_x, target_y) == (current_x, current_y)`，直接返回 `0xFFFF`
        - 从 `(target_x, target_y)` 开始，沿现有 `0x0200F03C` score map 反向回溯到 `(current_x, current_y)`
        - 每轮枚举 6 邻居，选 `0x0200F03C[next_idx]` 最小的一格
        - 同 score 时会过 exact tie-break：
          - `0x0803E728(best_x, best_y)` = query wrapper over family-1 hidden marker pair
        - 一旦命中 `(current_x, current_y)`，就把当前 `dir` 记为 best dir
        - `0x0200F3C4[count] = ((best_dir + 2) % 6) + 1`
          - 也就是把 reverse walk 的 `best_dir` 反写成从 current 指向 target 的 forward dir code
        - 然后再按 `best_dir` 真正推进 reverse cursor，并继续下一轮
        - 返回值 = `count - 1`
      - 因而 `0x0803090C` 里那条：
        - `step_index = 0x0802F9A4(target_x, target_y, current_x, current_y)`
        - `dir_code = 0x0200F3C4[step_index]`
    - `0x0802E7E4(x, y, mode, move_budget)` 现在也不能再只写成 generic reachability flood；最稳工程语义应是：
      - **shared battle route-work / scored flood-fill builder over `0x0200F03C`**
      - caller 边界当前已可安全固定：
        - `0x08031138(..., mode = 1, move_budget = 0x0805B044(selected))` = auto/delegated movement side 的 reverse route-build / reachability probe
        - `0x0803099E / 0x0803C666(..., mode = 2, move_budget = readiness/range scalar)` = battle-side candidate / one-step move family 的 forward scored flood
        - 第三参数 = **caller-side route family selector**
        - 第四参数 = **route threshold / move budget scalar**
      - 它会先初始化一整组 movement work bytes：
        - `0x0200F1F6 = 0x0805BB6C(current_selected)` = current selected 的 siege-engine projection flag
        - `0x0200F1FA = 0x0805C470(current_selected)` = current selected 所在格的 terrain-low byte
        - `0x0200F1FC = 0x0805B6F8(current_selected)` = current selected 的 mobility / terrain-cost ceiling seed
        - `0x0200F1FE = 0x0805BA64(current_selected)` = current selected 的 cavalry flag
        - `0x0200F200 = 0x0805BD18(current_selected)` = current selected 的 side
        - `0x0200F202` = mode-1 siege projected-contact flag
        - `0x0200F204` = current route-score / expansion base
        - `0x0200F206 / 0x0200F208` = projected-contact `(x, y)`
        - `0x0200F20A` = frontier queue slot0 / seed cell index
        - `0x0200F20C` = frontier queue slot1 / initial next-free slot
      - 同时会把 `0x0200F03C[20 * 11]` 全部初始化成 `0xFFFE`
        - local `queue_read_ptr` 初值 = `&0x0200F20A`
        - local `queue_write_ptr` 初值 = `&0x0200F20C`
        - 先执行 `0x0200F20A = seed_cell_index`
        - 再执行 `0x0200F03C[seed_cell_index] = 0`
        - 每轮取 `*queue_read_ptr` 作为当前 cell，按 `x = cell % 20`、`y = cell // 20` 还原坐标
        - 当 `queue_read_ptr == queue_write_ptr` 时，函数返回 `0`
      - 若 `mode & 1 != 0 && 0x0805BB6C(current_selected) != 0`，还会额外跑一轮 siege projected-contact probe：
        - 先按 `0x0803F050() != 0 ? 5 : 3` 做 projection
        - 若 projected cell 上是 opposite-side occupant，则置 `0x0200F202 = 1`，并写 `0x0200F206 / 0x0200F208`
        - 若 seed `(x, y)` 本身已等于 current selected `(battle_x, battle_y)`，则直接返回 `1`
        - `0x0802E0D4(out_dir_list)` = six-direction shuffled worklist builder
          - exact flow：

```text
out_dir_list[0..5] = [1, 2, 3, 4, 5, 6]

repeat 10 times:
    a = rand(6)
    b = rand(6)
    swap(out_dir_list[a], out_dir_list[b])

return out_dir_list
```
        - `0x0802E250(ptr_x, ptr_y, dir)` = shared route-step projection wrapper
        - `0x0802E19C(ptr_x, ptr_y, dir)` = siege-engine route-step projection wrapper
        - `0x0802E6D0(x, y)` = siege projected-neighbor route score wrapper
          - 先按 `0x0803F050() != 0 ? 2 : 6` 做一轮 projected-neighbor move
          - 再把 projected `(x, y)` 直接委托给 `0x0802E420`
        - `0x0802E2E4(x, y)` = route-target accept predicate；要求 `0x0804D6BC(x, y, 0) != 0`，并拒绝 same-side occupant
          - `0x0804D6BC(x, y, 0)` = current-turn opposite-side local-neighbor count wrapper：

```text
current_side = 0x0803FF80(0x0200F450[2])
0x0804D368(x, y, current_side ^ 1, 1, 0)
```

          - 因而它只统计 `mode = 1` 过滤后的 enemy local-neighbor count
        - `0x0802E420(x, y)` = exact per-cell route score core
          - `terrain_lo = 0x0200F648[idx] & 0x0F`
          - `base_cost = 0x081E3648[terrain_lo]`
          - `base_cost == 0x00FF` 时直接 reject，并把 helper return 提升成 `0xFFFF`
          - `base_cost > 0x0200F1FC` 时也直接 reject
          - 当 `0x0200F1FE == 0 && 0x0200F1F6 == 0 && terrain_lo in {0x05, 0x0A, 0x0F}` 时直接 reject
          - `0x0803E930(idx) != 0` 时直接 reject
          - same-side occupant 走 `0x0802E35C(occupant)` penalty / compatibility scorer；返回 `0xFFFF` 则 reject
            - `occupant == current_selected` 时返回 `0`
            - `0x0200F1F6 != 0` 时直接返回 `0xFFFF`
            - 否则先取 `tag = 0x0805C470(occupant)`
            - `0x0200F1F8 == 0` 或 `tag != 0x0F` 时，penalty = `1`
            - `0x0200F1F8 != 0 && tag == 0x0F` 时：
              - 若 current selected 的 `0x0200F1FA` 不在 `{0x0F, 0x0A}`，直接返回 `0xFFFF`
              - 否则 penalty = `0x0805ACF8(occupant) // 500`
          - opposite-side occupant 只有在 `0x0200F1F8 != 0` 时才可继续，并额外叠加 `0x0805ACF8(occupant) // 500`
          - late tail 还会再过一层 `0x0804D6BC(x, y, 0)`：
            - 返回 `0` 时直接保留当前 `route_score`
            - `0x0200F1F8 != 0` 时先 `route_score += 2`
            - 若 `0x0200F202 != 0` 且 occupant 为 same-side、且 `0x0803F828(0x0200F206, 0x0200F208, x, y) != 0xFF`，再额外 `+ 0x11`
            - `0x0200F1F8 == 0` 且 occupant 为空时，若 `route_score + 0x0200F204 <= move_budget`，则返回 `0xFFFA`
        - `0x0802E730(x, y)` = mode-1 / reverse-projection-aware route cell score wrapper
          - `0x0200F1F6 != 0` 时先跑 `0x0802E6D0(x, y)`；若结果为 `0xFFFF`，直接返回 `0xFFFD`
          - 否则取 `base_cost = 0x0802E420(x, y)`
          - `0x0200F1F8 != 0` 时再经 `0x08071148(&projected_cost, base_cost, 0xFFFD)` 做 exact capped add
            - `0x08071148(ptr, addend, cap)` = `*ptr = min(cap, *ptr + addend)`，并返回新值
          - `0x0200F1F8 == 0` 时直接返回 `base_cost`
        - `0x0200F1F8 == 0` 且 `0x0200F204 >= move_budget` 时，直接返回 `1`
        - 否则枚举 `dir = 1..6`：
          - 先从当前 cell 复制 `(next_x, next_y)`
          - `0x0802E250(&next_x, &next_y, dir) == 0` 时跳过
          - `0x0200F1F8 != 0` 且 `(next_x, next_y) == current_selected_xy` 时直接返回 `1`
          - `next_idx = next_y * 20 + next_x`
          - 只在 `0x0200F03C[next_idx] == 0xFFFE` 时继续
          - `score = 0x0802E730(next_x, next_y)`
          - `score == 0xFFFF` 时，把该格改写成 `0xFFFF`
          - `score == 0xFFFA` 时，把该格改写成 `move_budget`
          - 其余情况写成 `score + 0x0200F204`
          - 然后把 `next_idx` 插入 `0x0200F20A..` frontier queue，按 `0x0200F03C[cell_idx]` 升序保持 insertion-sorted
        - 所有方向处理完后，`queue_read_ptr += 2`
      - 因而 `0x0802E7E4` 的参数边界现在至少应修正为：
        - 第四参数才是 movement / threshold scalar
        - `0x0200F1F8` 也不能再误读成 generic battle flag；它只是 `mode & 1`
      - 它会围绕当前 `0x0200F03C` score map 和 `0x0200F204` base score，配合 `0x0802E0D4 + 0x0803F7B8` 枚举六方向 next-step candidate
      - helper path 会透出 `0xFFFA / 0xFFFF / 0xFFFD` 这类 route-state sentinel
      - final return 仍可安全实现成：best next-step `dir_code`，找不到则 `0xFF`
    - `0x0802FF9C(selected)` 也已足够 exact：
      - `0x0805A780(selected)` 取当前 `(battle_x, battle_y)`
      - 再直接委托 `0x0802FC28(current_x, current_y)`
      - 因而它不是独立 path finder，而只是 current selected 上的 shared next-step-dir wrapper
  - 因而 `0x0802EE18 / 0x0802EE9C` 和 `0x0802EF64 / 0x0802F318 / 0x0802F1A4` 现在应作为同一条 complementary special-terrain family 实现：
    - 一侧是 `0x0C -> 0x0F` 的 clear / redraw
    - 另一侧是 `0x0F -> 0x0C` 的 trigger / rewrite
    - **先判 direct move；否则只推进一格，并在步后挂 local-contact / optional attack subchain**
  - 已有 direct string xref：
    - `0x081E368C = 攻撃%s`

- `0x081E1C54 .. 0x081E1CF0` 现已可 final 成一整张 **short-label master table**，至少包含以下 40 项：

```text
00..07 = 君主 / 将軍 / 軍師 / 侍中 / 一般 / 在野 / 未発 / 死亡
08..15 = 待機 / 太守 / 捕虜 / 皇帝 / 開発 / 治水 / 商業 / 技術
16..24 = 外交 / 情報 / 人材 / 製造 / 作敵 / 駆虎 / 流言 / 焼討 / 誑報
25..28 = 歩兵 / 騎兵 / 弓兵 / 海戦
29..39 = 火計 / 落石 / 同討 / 天変 / 風変 / 混乱 / 連環 / 落雷 / 修復 / 罵声 / 虚報
```

- 但 battle core `0x0802xxxx .. 0x0805xxxx` 这段目前并没有 direct literal xref 到：
  - `0x081E1C54`
  - `0x081E1C74`
  - `0x081E1CC8`
  - `0x081E1CE8`
- 也就是说，battle public label 的真正取表点更像是在 UI layer / menu renderer，而不是具体 handler family 里直接写死字符串。
- battle short-label / command-label resources 现已至少确认存在以下几簇：
  - `0x081E1C40` = `発石 / 君主 / 将軍 / 軍師 / 侍中 / 一般 / 在野 / 未発`
  - `0x081E1C74` = `待機 / 太守 / 捕虜 / 皇帝 / 開発 / 治水 / 商業 / 技術`
  - `0x081E1CE8` = `修復 / 罵声 / 虚報`
- 但 battle command menu 本身并不要求直接从这些 Shift-JIS short-label table 取词：
  - `0x080BF360` 已证明会按 `command_id * 9 + 0x272` 去 blit **3x3 tile label**
  - 所以 top-level / enemy-target menu 的公开命令名，更像是落在图形 atlas，而不是普通字符串表
    - `0x080473E8 -> 0x08034DB0(0x02030000, 0xA803) -> tile base 0x272`
    - 输出长度 = `0x21C0` bytes = `0x10E` tiles = `30` 个 `3x3` labels
    - `0..10` = top-level battle command
    - `11..19` = battle stratagem menu
    - `20..26` = enemy-target interaction menu
    - `27..29` = `停戦` submenu `降伏勧告 / 開城 / 和議`
- `0x081E3BAC` 邻近 mixed cluster = `攻撃 / 応援 / 共同` 加 battle presenter strings
- `0x081E3C3C .. 0x081E3C58` 这一小簇也可单独收口成：
  - `0x081E3C3C .. 0x081E3C50` = `連環 / 火計 / 落雷 / 修復 / 罵声 / 虚報`
  - `0x081E3C54 = %sの%s力が上がりました`
  - `0x081E3C58 = %sに%s能力が\n備わりました`
- 其中 `0x081E3BA4 .. 0x081E3BCC` 这簇现在还能再校正一层：
  - `0x081E3BA4 = "%s側の兵士の士気が\n低下して%s"`
  - `0x081E3BA8 = 守備`
  - `0x081E3BAC = 攻撃`
  - `0x081E3BC4 = "%s(%s)軍が\n到着%s"`
  - `0x081E3BC8 = 応援`
  - `0x081E3BCC = 共同`
  - 后面还直接挂着 `0x081E3BD0 .. 0x081E3C04` 的 bitmask table
    - **battle strategy-state / morale-arrival message family**
  - battle/public short labels 本身并不缺失

#### 战场 scene root / turn-order loop

- `0x0804D17C()`：
  - `0x08052BAC()`
  - `0x02010BD2 = 1`
  - `0x02010BD4 = 8`
  - `0x0806E390(0, 1)`
  - `0x080B1ED4(0x0201CE48, 1)`
- `0x0804D1B4()`：
  - `0x02010BD2 = 5`
  - `0x02010BD4 = 9`
- `0x0804D1D4()` = battle-scene environment seed / round-entry dispatcher
  - exact flow：

```text
if !(0x02013500 & 0x20):
    clear 0x0200F3EC[0x0D]

0x0804D17C()
0x08022290()
0x08023C08()
0x0803C4F4()
0x0804AA38()

if 0x0804CD3C() == 0:
    0x0804E354()
    goto finalize

if 0x02013500 & 0x04:
    goto finalize

if 0x0200F3EC[0x10] != 0 and 0x0200F450[5] == 1 and 0x0200F450[6] != 0:
    if 0x0803FE9C(0) != 0xFFFF or 0x080D058C(0x10, current_battle_city) != 0:
        if 0x0804D124() == 0:
            0x08058BAC(0x0803FE9C(0))
            0x0804CE8C()
            0x0804CEB4()
        else:
            0x0804A894()
            if 0x0804CD3C() == 0:
                0x0804E354()
            else:
                if 0x02013500 & 0x04:
                    goto finalize
                0x080506E4()
                0x0804CE8C()
                0x0804CEB4()
    else:
        0x080506E4()
        0x0804CE8C()
        0x0804CEB4()
else:
    0x080506E4()
    0x0804CE8C()
    0x0804CEB4()

finalize:
0x0804D1B4()
```

##### fresh battle 的 current-battle-work 生产链

`0x0200F450..0x0200F647` 是 `0x1F8-byte` current-battle-work。其 backing raw 与
`0x020221FC` init-work 一样，最早由开机链
`0x080000C0 -> 0x0807F55C -> 0x0800020C` 的 DMA3 全 EWRAM 清零取得；save/resume
保存原块，normalize、war launch 和 `0x0804A894` 都无权在缺块时临时补零。

普通开战的目标城镜像先由战争 wrapper 在 `0x08093456` 调
`0x080969F0(src_city,dst_city,...)`；该 finalizer 的
`0x08096B46..0x08096B5A` 只把 `dst_city` 写到 `current-battle-work[+0x07]`。
`0x080969F0..0x08096CBE` SHA-256 =
`0377e2d651457d7cd1ec0efad01e1b6c9536e7cb0af4748f54eaa1b153ecc5d6`。

fresh scene 的确切顺序是：

```text
0x0804D1D4
    if !(0x02013500 & 0x20):
        current-city-work[+0x0D] = 0
    -> 0x0804AA38

0x0804AA38:
    if 0x02013500 & 0x20:
        -> 0x080476C0                 # resume；fresh initializer 不执行，无下列 RNG
    elif 0x080AA790(current_city) != 0:
        -> 0x080414EC                 # saved city-work 的 0x64-byte 精确恢复
        -> 0x080476C0                 # 不执行普通城 rand(5)/gate 分支
    else:
        current-city-work[+0x0D] = rand(5)
        if 0x0803F000() != 0:
            current-city-work[+0x11] = 0x081E3938[current_city]
        elif 0x0803EFBC() != 0:
            current-city-work[+0x11] = 0x081E3963[map_class-0x16]
        else:
            current-city-work[+0x11] = 0
        -> 0x080476C0

0x080476C0 -> 0x080476D8 -> 0x08047578  # 仅 bit 0x20 clear 时执行
```

所以 fresh、非 blocked 城的初始 RNG 顺序严格为
`rand(5) -> rand(6) -> rand(3)`；fresh blocked 城只在后续 `0x08047578` 消费
`rand(6) -> rand(3)`；resume 不消费这三类调用。`0x0804D1D4` 自身只
执行 `+0x0D` 的 clear/preserve，不清天气/风锁位或计数，不写 `+0x07`，也不生成风。

`0x080AA790(city_id)` 的判定与恢复本体是两个独立边界：

- `city_id == 0xFF` 直接返回 `1`；其他 id 调
  `0x080AA514(city_id, 0x0300)`，读取 city runtime `+0x56` 半字并返回交集是否非零。
  因而 `0x0100`、`0x0200` 和 `0x0300` 都进入同一 blocked 分支，`0x0000` 与
  `0x0400` 都不进入。`0x080AA514..0x080AA558` SHA-256 =
  `495edddb4b9d4fa875e38559af202b78ff6ac8a74726419c008b3550e387303c`；
  唯一 BL 是 `0x080AA52C -> 0x080A8188`。`0x080AA790..0x080AA7C8`
  SHA-256 =
  `ada20a1a3f7d389caec34b94a037a0e2116ce7b416d4fa27d901b3cf8a6b46e4`；
  唯一 BL 是 `0x080AA7B2 -> 0x080AA514`。
- `0x080414EC(city_id)` 不再读取 city flags。它计算
  `source = 0x0201A9A4 + u8(city_id) * 0x64`，再于 `0x08041508` 调
  `0x0806AF2C(source, 0x0200F3EC, 0x64)`，把该城 saved city-work 整行覆盖到
  current-city-work。此处 source 大于 destination，`0x0806AF2C` 选择
  `0x08000ECC` 的正向复制；长度满足 DMA 门，最终 DMA3 写
  `SAD=source`、`DAD=0x0200F3EC`、`CNT=0x80000032`，即 50 个 halfword、100 bytes。
  `0x080414EC..0x0804151C`（含两个 literal）SHA-256 =
  `5ac3cbfb529e061871823753f2be58cca9a525fb4265a817071d9849610e9d17`；
  literals 是 `0x0201A9A4/0x0200F3EC`。尾部
  `0x0804150C: add sp,#4; pop {r7}; pop {r0}; bx r0` 通过 `r0` 恢复 saved LR，
  因此没有可供调用者消费的语义返回值。
- 全 ROM 的 16 个直接 caller 为
  `0x08013F3A/0x08015378/0x0804143E/0x0804AB58/0x080633C2/0x08065214/`
  `0x080657A6/0x08065C2A/0x0808C562/0x0808C616/0x0808C6AA/0x0808C6EE/`
  `0x08093D92/0x08096B6C/0x080C1832/0x080C8812`。fresh battle 的 caller 是
  `0x0804AB58`；下一条 `0x0804AB5C -> 0x080476C0` 才初始化 current-battle-work。
- 最小 Unicorn 对 `city 0/17/42` 的差分均显示 saved row 原样写满
  `0x0200F3EC..0x0200F44F`；函数本体不写 current-battle-work、terrain、occupancy、
  runtime-A/B、global、route-work 或 saved table，也不消费 RNG。blocked 分支随后
  `0x08047578` 按六条 mode ring 重建 occupancy，不重放普通 fresh 部署 overlay。

`0x08047578` 的 raw 写入现可直接实现为：

```text
u16 work[+0x00] = 1
u8  work[+0x02] = 0
u8  work[+0x03] = rand(6)
u8  work[+0x04] = rand(3)
u8  work[+0x05] = 0xFF
u8  work[+0x06] = 0xFF
u8  work[+0x08] = 0
u16 work[+0x1D0,+0x1D2,+0x1D4] = 0

0x080410C0:
    for mode in 0..5:
        head = 0x0803FE9C(mode)
        work[+0x0A + mode*2] = 0xFFFF if head==0xFFFF else 0x08009000(head)

0x08040DE8(1):
    0x08040C58: occupancy[220] = 0xFFFF
    if 0x080AA790(current_city) != 0:
        0x08040C7C: 按六条 mode ring 重建占位；冲车/发石车同时写投影格

u16 work[+0x1CE] = 0
u16 work[+0x1D8] = 0xFFFF
0x0803F428: clear work[+0x1DA .. +0x1F5]
```

Python handoff 已在 `0x080B7FAC` 后物化单位，因此执行上述 native reset 后，必须重放
`0x08047770` 尾部的 `0x0803E078(officer,1)` 占位写；普通单位写主格，冲车/发石车
还按 `0x0803F050()!=0 ? 2 : 6` 写投影格。`0x0803F050` 在
current-city-work `+0x10 != 0` 时返回零，否则以 `+0x0C` 的 bit index 查询已解压到
`0x0827E138` 的 16-halfword 表。

ROM 证据：

- `0x08047578..0x08047668` SHA-256 =
  `f09d01a6209a309aabe453218b19548ece1b76ee3c01a2b4cc6d9b8c498df882`；唯一直接
  caller 是 `0x080476D8`。
- `0x080410C0..0x0804113A` SHA-256 =
  `740a36973c58f1087066cdc45afc784fc174bdc90edff0ec4b065974af1d6e72`。
- `0x08040C58..0x08040C7C` SHA-256 =
  `ae424380ceb06f18c7474ed6509587cf3b6efddcd1b5c69c30c9f94d4eb6fc00`。
- `0x08040C7C..0x08040DE8` SHA-256 =
  `14d66b85e31db757da957a747694558b547116224ed53ddf0e0e9b64326f9a07`；唯一直接
  caller 是 `0x08040E10`。
- `0x0803F428..0x0803F478` SHA-256 =
  `9999eb6efa5f0f47e0072b41c1a240704c0014f06cf88380ea9cf82d5c4bd92c`。
- `0x0804A894` 唯一直接 caller 是 `0x0804D29A`；它属于后续 accepted-battle
  stage transition，不是首次进入 `0x0804AE20` 前的 raw producer。

当前实现对 power-on/save-owned raw、`0x080969F0 +0x07`、fresh non-blocked、
fresh blocked 和 resume 三条入口均为严格路径。blocked 分支由
`gba_battle_restore_current_city_work_080414ec()` 只读取 exact `43*0x64` saved table，
执行上述 100-byte 复制并同步 current-city 字段投影；缺表、短块、越界 city id 或
GameState/BattleState 镜像分叉直接报错，不合成 saved row。随后
`gba_battle_initialize_current_work_08047578(..., current_city_blocked=True,
replay_deployed_08047770=False)` 执行 `rand(6),rand(3)` 与 mode-ring occupancy rebuild；
non-blocked 仍执行 `rand(5),rand(6),rand(3)` 和部署占位重放，resume 保持 raw 且零 RNG。

- `0x0804A894()`：
    - **accepted `抗戦` / battle-stage transition rebuild tail**
  - exact flow：

```text
0x080406C4(0)
format 0x081E4728[0] through 0x0807F5B0(...)
0x080B1590()

0x0200FD20 = 1
0x0805CEEC()
0x0200FD20 = 0

current_battle_city = 0x0200F450[7]

saved_gold = 0x0803D854(0)
saved_food = 0x0803DA04(0)
0x080A85C4(current_battle_city, saved_gold)
0x080A86A4(current_battle_city, saved_food)
0x0803D800(0, 0)
0x0803D9B0(0, 0)

clear current_city_work[0x10]
0x0803EEC4(0x081E3938[current_battle_city])   # write raw current_city_work[0x11]
0x0803D800(0, saved_gold)
0x0803D9B0(0, saved_food)

0x08040DE8(0)
0x0200F450[5] = 0xFF
0x0200F450[6] = 0xFF

0x0803F160()                                  # clear 0x0200F3EC[0x46..0x61]
0x0803F1B0()                                  # clear 0x0200F3EC[0x3C..0x45] and [0x32..0x3B]
current_city_work[0x0C] = current_battle_city

0x08052BAC()
0x080BDC34(0x020223D8)
0x08049C88()
0x0804A844()
0x0804754C()
0x080BDB2C(0x020223D8)
0x0803D2E8()
0x0803D228()

rebuild selector/presenter state through:
  0x0802E094(1, 1)
  0x0802E094(0, 1)
  0x080B6044(0x020133FC, 2, 1)
  0x0802EBCC(...)
  0x0802EC30(...)
  0x0802ECD4(1)
  0x08052B7C()

0x0200FA3C = 0xFFFF
0x0804822C(0)
0x0804822C(1)
0x08034604(0)
```

    - **把战果/携行资源/当前城 work block 回灌到 current battle city，再重建下一段 local-war scene**
    - 战斗初次进入同样必须先物化这组状态；Python 的 launch-stage bridge 已执行：
      - `current_city_work[0x11] = 0x081E3938[current_battle_city]`
      - `0x0200F450[5] = 0xFF`
      - `0x0200F450[6] = 0xFF`
    - `0x081E3938` 共 43 字节：
      `82 5A 6E 64 78 5A 64 50 46 50 82 46 96 5A 78 8C 46 3C 82 64 3C 5A 46 78 50 50 6E 46 64 3C 3C 46 8C 6E 46 50 46 8C 50 64 78 3C 5A`，
      SHA-256 = `6cd9171bbbd7ae9e52a921f590fa788050af1526536bc008632c2b104132f6be`
    - `0x0804A93A..0x0804A958` 的 gate-setter 调用与 `[5]/[6]` reset 写入窗口共
      30 bytes，SHA-256 =
      `84905bcd9533c0b4b460fbdf39696842104c3562af598c5d9d230442599b7534`；
      唯一 BL 为 `0x0804A93C -> 0x08040DE8`

- `0x0804E354()`：
  - 是 `0x0804A894()` 之后、或 `0x0804CD3C()` 直接掉空时的：
    - **post-battle city-work restore / summary-flag normalize tail**
  - exact flow：

```text
0x0200F450[6] = 0xFF
current_battle_city = 0x0200F450[7]

0x080414B0(current_battle_city)               # reload 0x64-byte city work block into 0x0200F3EC
if 0x080AA514(current_battle_city, 0x0200) == 0:
    0x080AA558(current_battle_city, 0x0100)

0x0804E304()
0x08062ABC()
0x080AB080(current_battle_city, 0x0021)
0x080AB0DC(current_battle_city, 0x0020)
```

  - `0x0804E304()` 本身的 exact flow：

```text
0x080BDC34(0x020223D8)
0x080BAE44(0x020221FC)
0x0806CC84()
0x08084C00(0, 1)
0x080B3B64(1, 9, 0x080DFBE0)
0x0806CC1C()
0x0807F768(2)
0x0806CC2C()
0x0806E2F0(0)
```

`0x0804E304 -> 0x080BAE44(0x020221FC)` 同时是 repeated battle 之间 init-work
lifecycle 的原生清理点。`0x080BAE44` 逐一处理 22 条 `0x10`-byte entry：
`0x080BA914` 按 `0x0201CE48` scene state 条件清 `+0x0C`，随后 `0x080BA990`
无条件清 `+0x02/+0x04/+0x08/+0x0A`；最后清 sentinel officer halfword 和 8-byte
header，保留 entry `+0x00/+0x0E` 及未确认字节。Python 在胜负转换和战略 settlement
完成后、构造返回结果前调用同一清理链，要求 exact `0x1F8` current-battle work、exact
`0x280` init-work 与值为 `0/1` 的 `battle_scene_gate_0201ce48` 已物化；缺少任一输入
立即失败，不生成 replacement block。focused audit 确认 22 条 officer/active 字段归零、
sentinel/header 归零，且 `BattleState` 与 `GameState` 的 raw/decoded 镜像完全一致；六剧本
72 个月回归不再因上一场遗留 entry 耗尽 `0x080BB178` first-empty 表。

- `0x0804D124()`：
  - exact flow：

```text
current_battle_city = 0x0200F450[7]

if 0x080AC458(5, current_battle_city) == 0:
    return 1

if 0x080ABC04(current_battle_city) != 0:
    return 0x0804CFF8()

return 0x0804D0BC()
```
- `0x0804CFF8()`：
  - 是 `抗戦 / 退却` top split 的 interactive runner
  - 使用 `0x081E47E0` top prompt 和 `0x081E47E4` option table
    - menu result `== 0` 时返回 `1`
    - menu result `!= 0` 时返回 `0`
    - **return 1 iff player picks `抗戦`**
- `0x0804D0BC()`：
  - exact flow：

```text
lhs = 0x0802E094(1, 1)
rhs = 0x0802E094(0, 1) + 0x080A8724(0x0200F450[7])
ratio = 0x08071278(lhs, rhs)

if ratio > 0x50:
    if 0x08071468(0x5F) != 0:
        return 0
return 1
```

  - 其中 `0x080A8724(city)` 直读 `city +0x16`
    - **city-side metric + force-percent comparison based decisive / result-transition predicate**

- `0x0804CD3C()` 当前已能 exact 到 turn-order loop：
- 它本身还直接挂着 internal label：
  - `0x080DF504 = HCOM_SYORI`
- `0x0804CBD4()` 则已能 final 叫作：
  - **SET_TURNTBL**
  - 它挂着 internal label `0x080DF4F0 = SET_TURNTBL`
  - exact builder 形态是：
    - 外层两轮 `group = 0..1`
    - 内层六轮 `slot = 0..5`
    - source table = `0x081E47D4 = [0,1,2,3,4,5,3,4,5,0,1,2]`
    - 每轮取出 `mode_byte = table[group * 6 + slot]`
    - 用 `0x0803FE9C(mode_byte)` 取 mode ring 的 first officer；若 `0xFFFF` 则跳过
    - 若 `0x0805BD98(first_officer) == 0`，直接接纳该 `mode_byte`
    - 否则只在 `0x0805BD18(first_officer) == group` 时接纳
    - 一旦接纳该 `mode_byte`，还会从 current pointer 开始沿 `0x0805A890 = runtime-B +0x0C next` 扫整条 mode ring，并逐名执行：
      - `next_officer = 0x0805A890(officer)`
      - `0x0805B070(officer, 0x0805B6F8(officer))`
      - `officer = next_officer`
    - 接纳项会依次写入 output byte list，最后以 `0xFF` 终止
  - ROM 证据锁定：
    - `0x081E47D4` 的 12 字节表为 `00 01 02 03 04 05 03 04 05 00 01 02`，SHA-256 = `2654391eaef7d7430cadface4c28bf0dc18a6bff9c34456b3f55750f5d426c8a`
    - `0x0804CBD4..0x0804CD3C` 整段 SHA-256 = `477c232721a2eee8c15ca6ccb025fe327ec4496866f41739e410a979f785d64c`
    - `0x0804CD3C..0x0804CE8C` 整段 SHA-256 = `01b728d7cc516e883833073312d5b2be2c93af70873dc856a20d2686bfb7d450`
- `0x0804CD3C` 挂着的三条 subrunner 现在也能用 internal labels 区分：
  - `0x0804C818`：early per-step command gate；其中会进入 `0x0804C3FC = HUCOM_MAINユーザー`
  - `0x0804C990`：`TAIKI_KAIFUKU`
  - `0x0804CB40`：`TAIKI_FIRE`
- `0x0804C3FC = HUCOM_MAINユーザー` 现在已可直接按 exact flow 建模：

```text
0x08070924("HUCOM_MAINユーザー")

if (0x02013500 & 0x20) == 0:
    if 0x08040340(0x0200F450[2], 0) == 0:
        x = 0
        y = 0
        0x080B60D0(0x02013400, 0x22)
        0x0805F5B4(&x, &y, 4, 0)
        0x080B60D0(0x02013400, 0x22)
        0x080BF110(0x020223D8, x, y)
else:
    0x02013500 &= 0xFFFF8FDF
    if 0x08040340(0x0200F450[2], 0) == 0:
        x = 0
        y = 0
        0x0805F5B4(&x, &y, 4, 0)
        0x080BF110(0x020223D8, x, y)

while 0x08040340(current_mode, 0) == 0:
    if !0x0804C200():
        return (0x02013500 & 0x04) ? 1 : 0
    if 0x0804BD8C():
        return 1

return 0
```

  - 其中 `0x20` special-mode raw flag 命中时，会先清掉 `0x02013500` 的 `0x7020` family，再重做 cursor seed
    - **player-side battle-step wrapper from cursor seeding into `0x0804C200 / 0x0804BD8C`**
- `0x08040340(mode, scan_mode)`：
    - **current-mode no-eligible-unit predicate**
  - exact flow：

```text
unit = 0x0803FE9C(mode)
if unit == 0xFFFF:
    return 1

while unit != 0xFFFF:
    next = 0x0805A890(unit)

    if (
        0x0805BD98(unit) != 0
        and 0x0805C1F0(unit) == 0
        and 0x0805C290(unit) == 0
        and 0x0805C3F0(unit) == 0
    ):
        if scan_mode == 1:
            return 0
        if scan_mode == 0 and 0x0805BE20(unit) == 0:
            return 0

    unit = next

return 1
```

  - caller-side 语义：
    - `scan_mode = 0`：当前 mode ring 是否还存在可由人控继续操作的 unit
    - `scan_mode = 1`：当前 mode ring 是否还存在任意 active-head bit 非零、status-clean、readiness-nonzero 的条目
- Python 可执行边界现在与这段 raw flow 对齐：
  - `gba_battle_current_mode_no_eligible_08040340` 按 ring 原顺序和 ROM 短路顺序记录
    `next / linked-root active-head bit / readiness / 0x0800 / 0x2000 / delegated`；linked member
    通过 `0x0805A6B8` 读取 root 的 bit/readiness/status，readiness 为零时不继续读取
    status。空 ring 与无合格条目都返回 `1`；`scan_mode` 既不是 `0` 也不是 `1` 时不会
    生成可行动单位
  - `gba_battle_validate_activate_selected_unit_0804c088` 已接入 mode-class、readiness、
    delegated、`0x0800/0x2000` 和 current-cell bit 分支：status reject 会通过
    `0x0805C194 -> 0x0805B070 / 0x0805C10C` 把 linked-root runtime-B `+0x16`
    清零并置 `+0x1A bit 0x80`；普通 accept 只写 `0x0200FA3C`
  - `0x0805C614` 的 Python predicate 只读 `0x0805A780 -> 0x0803E8EC` 对应的
    shared battle-cell bitmap；`fire_cells` 或其他展示 mirror 不再作为判断 fallback
  - 两张 reason table 固定为：
    - `0x081E4790 = [0x1F50, 0x1F54]`，分别对应 `0x0800` 与仅 `0x2000`
    - `0x081E4794 = [0x1F44, 0x1F45]`，分别对应 current officer
      `0x0805BEA8 bit 0x20` 非零与为零
  - `gba_battle_end_all_commands_0804af68` 只在显式 `0x080B0108` confirm 非零时，
    沿 current mode ring 清 non-delegated unit 的 linked-root `+0x16` 和该 officer
    init-entry active，最后只调用一次 `0x080BB7C8`；confirm 为零不写状态
  - `gba_battle_player_step_wrapper_0804c3fc` 已执行 `0x02013500 bit 0x20` 命中时的
    `& 0xFFFF8FDF` 写回、两种 cursor seed 外层与返回桥接；既可使用显式下层
    返回做隔离验证，也可直接执行 `gba_battle_selected_unit_step_0804c200`，并在其
    返回 `1` 后直接执行 `gba_battle_context_target_resolution_0804bd8c`。执行 C200
    返回 `0` 时读取 live `0x02013500`；显式返回模式仍要求提供对应 post-call
    global 值，缺失即报错
  - `gba_battle_selected_unit_step_0804c200` 已接入主 chooser 的 cancel、widget、
    `0x07D0..0x07D4` command-code 与 cell activation 分支；widget descriptor/latch、
    save/load 返回、`0x0803E028` occupancy、`0x0803DF98` occupant 和未闭合 command
    下层返回都必须显式或由严格 raw mirror 提供，不生成 UI、目标或返回 fallback
  - load-success 分支通过 `gba_battle_clear_init_work_080baea0` 同步写
    BattleState/GameState 的 `0x020221FC` raw/decoded mirrors；逐字节 fixture 固定
    header、22 entries、sentinel 的写入范围及 entry `+0/+E` 保留
  - `gba_battle_context_target_resolution_0804bd8c` 已按本节 raw flow 接入严格
    chooser loop：entry action-ended/delegated reject、`0xFFFF` 结束全部命令确认、
    chooser 非零 shared tail、empty-cell move/gate、occupied resolver 返回 `0/1/2`、
    retry seed、active clear/rebuild、`0x0804AE20` 返回转换均保持 ROM 分支顺序
  - `0x0804BC0C` 同步清 `0x0200FB0C/+0x0E` 两个 u16 latch；两者原本都为零时
    不调用 presenter。`0x0804BD64` 只读取当前 selected linked-root 的
    `+0x1A bit 0x80`，命中返回 `0`，否则返回 `1`
  - chooser 与未闭合下层返回必须显式提供：`0x080BC7CC` 的返回和坐标/
    occupant、`0x0804AF68` confirm、隔离模式的 `0x0804BC54` 返回；gate path
    必须二选一提供隔离返回或执行真实 `0x0802BF6C`，两者同时提供或可执行输入耗尽
    都会报错；AE20 则要求 live 0x1F8/0x64 raw work，
    缺失或 alias 分叉直接报错，不生成目标、结果或失败 fallback。BD8C 也可执行真实 BC54 control bridge；此模式下由 BC54 自身完成
    side/mode/status 判定和 selected-root 写入，同-root path 还可继续执行
    `0x08032EF0` exact menu dispatcher，enemy path 也可执行 `0x0802C85C` exact
    dispatcher；两者的 availability/UI choice/具体 handler 仍显式，AE20 与
    `0x0802BF6C -> 0x0802BDB4 -> 0x0802BB14` 本体均可直接执行
  - empty reachable 与 siege self-subcell 分支调用真实 Python `0x0803090C`：
    坐标同时写 decoded officer、battle-unit、单 officer runtime-B raw record 和
    full runtime-B table 的 `+0x0A/+0x0B`；route 消耗后的 readiness 另存为
    `path_remaining_readiness/path_consumed_readiness`，成功尾部再按
    `0x0805C194(selected, current_readiness)` 把 linked-root `+0x16` 清零并置
    `+0x1A bit 0x80`。因此 direct `0x08030194` 也不会在动作完成后保留 readiness
  - runtime-B 写回同时修改 linked-root decoded officer、root battle-unit、单 officer
    raw record 与 full runtime-B table；member raw record 不随 root readiness 写入
  - BD8C 的每次 `0x0804BBF0` overlay rebuild 与 `0x0803090C` 内 route rebuild 现在
    分别推进 20 次 `rand(6)`；两次 seed before/after 独立记录。route-score grid、
    route-work snapshot 与 reverse-dir buffer 会同步写回 BattleState，并明确记录没有
    cleanup。direct `0x08030194` 分支则固定 0 次 RNG、三块 route state 均不变
  - focused fixture 同时固定 runtime-A 全表不变，因而该玩家移动链不再推导或补写朝向；
    `0x08035FCC` 只保留 occupancy/redraw 语义
- 该入口族的整段 ROM 证据：
  - `0x08040340..0x08040404` SHA-256 = `f8a6c74fd01598fd31213da92a473c7ee7eea429df6b07c380ec43b6dbf82461`
  - `0x0804AF68..0x0804B01C` SHA-256 = `de68ef4ca35592b62bd1f8c4db86dd9528c7c9c507e2ecbf2ff52227f11aa9e9`
  - `0x0804C00C..0x0804C088` SHA-256 = `77b18899a5b0e16f953e0de15c06ff85191fdaf62b98b211241f8c7e7f167058`
  - `0x0804C088..0x0804C200` SHA-256 = `248406f842a685dcf505d9dc3b9a2e899ad714b6d85de1442a83cdead0ee8f36`
  - `0x0804C200..0x0804C3FC` SHA-256 = `f422ca46da357ea7c03d4978c59b65591f46b3081420cb598fdb4ceeb0493956`
  - `0x0804C3FC..0x0804C534` SHA-256 = `2b69247a51ada4dbd1638f74b93344498ce6dfe6e9d04487dbc02b483b1af766`
  - `0x0804AD28..0x0804AD50` SHA-256 = `ef805cb16f0d5cee3a15ba6df3d4dcf2e0e5084f1536c1ad49eb4170256ec1df`
  - `0x080C5E80..0x080C5FD0` SHA-256 = `52ea9494a0dfc04e7ff30a1b743cd61e6aa0952a5c65b4687e8bedf6c9163168`
  - `0x080C7850..0x080C78B8` SHA-256 = `aa1983fdd4d6b895c03d638347c4d1084314767d9a1b576f62b810fc08f0a776`
  - `0x080BA95C..0x080BA990` SHA-256 = `89573616e887b6a4d311e8bf53bcc87f925160754b41e591a187b870b2093676`
  - `0x080BA990..0x080BA9D0` SHA-256 = `92c974d72fe4a0c63c98ad5afb0f1c97d65dbe62afede3002635d358343a25f2`
  - `0x080BAEA0..0x080BAEFC` SHA-256 = `40eca95eb015606178963659a1198c22ba8d77fe4bf813c5dc2ec7f4e6293164`
  - `0x0805B044..0x0805B070` SHA-256 = `968becacc3f00a826fcc09bf3d59f426f7132d408601e7049f0bbf628f94106d`
  - `0x0805B070..0x0805B0B4` SHA-256 = `127b58b8ab2e7fe534f47fbc012667926770a49a44838a73dec192e70cf8c0db`
  - `0x0805C10C..0x0805C15C` SHA-256 = `4fd6504815d507db2dabaee8fb5fa540c824b653dbb864ed2ae01a2cbac7e695`
  - `0x0805C194..0x0805C1F0` SHA-256 = `acb4a3906876792cc34c76176d254e301532be6bb1807ad300da4c8b51c2047b`
  - `0x0805C558..0x0805C598` SHA-256 = `e584c4462e6e0f7f804418be9fef385acf1008bc327b7157b48bd952fbde21e4`
  - `0x0805C614..0x0805C648` SHA-256 = `892c6d36d03bbfc6a61ae652f5a0953bcb723e63ef5c4261cf390866bc4ec450`
  - `0x0805BEA8..0x0805BED8` SHA-256 = `2fa49b988b4c1f6e880a364341a1509958bc7dbc51293b99aeb04421d133b2a9`
  - `0x08030194..0x08030218` SHA-256 = `53539f685b24760bea80b69a13be94e778a362b8ec25cc21e84cf99a35b77eff`
  - `0x0804BC0C..0x0804BC54` SHA-256 = `f1e38a025a0546911f05a0611dc70f032469367eb46814345411165c4d1f9d29`
  - `0x0804BC54..0x0804BD64` SHA-256 = `fb3d0401a64827849913e1159d6f04306b17a716b7c5294e76c5dcb9e9fac862`
  - `0x0804BD64..0x0804BD8C` SHA-256 = `63db817444ac77ad7a985a7048feedc9429271f8c7600ca313dd6ba1fa214cab`
  - `0x0804BD8C..0x0804C00C` SHA-256 = `b713384c56fa26a8e9b5d200312699cb39a7a8a3099ad6d1bf71e6ce5be60486`
  - `0x0805C15C..0x0805C194` SHA-256 = `713566abb592156581cd467a596da9cd992ebed0871f34d75c19186c240afad6`
  - `0x081E4790` 原始字节 `501f541f`，SHA-256 = `78d50a486893f674daf7f1557fc7a0ebee257dd3912842226839006abdd94e07`
  - `0x081E4794` 原始字节 `441f451f`，SHA-256 = `01594e2036e985c9436ac7d5faf2e4e8df69a78ec222374abb7322e42a4156b1`
- `0x0804C00C..0x0804C088` 的 Thumb BL 顺序固定为：

```text
0804C040->0804AF68  0804C052->0804B338  0804C058->0804B5FC
0804C06A->0804B614  0804C070->0804BAC4
```

- `0x0804C200..0x0804C3FC` 的 Thumb BL 顺序固定为：

```text
0804C218->080BDF5C  0804C22C->080406F0  0804C246->0807F5B0
0804C24A->0804113C  0804C254->080BED00  0804C264->080BC7CC
0804C26C->080411AC  0804C27A->0804AF68  0804C2E0->080C5E80
0804C2EA->0804AC8C  0804C2F8->080CFD14  0804C316->080C6478
0804C320->0804AD28  0804C32E->08075DD8  0804C34A->080760B4
0804C35A->080BAEA0  0804C390->0804C00C  0804C3B8->0803E028
0804C3CE->0803DF98  0804C3DC->0804C088
```

- `0x0804BC54..0x0804BD8C` 的 17 个 Thumb BL 按 call-site 顺序固定为：

```text
0804BC66->0805A6B8  0804BC76->0804BC0C  0804BC7A->08032EF0
0804BC7E->0804AE20  0804BCA0->0805C68C  0804BCB6->0802C658
0804BCC2->0804BC0C  0804BCCC->0802C85C  0804BCD0->0804AE20
0804BCF0->0805C558  0804BD02->0805C15C  0804BD14->0805BE20
0804BD26->0805C290  0804BD38->0805C3F0  0804BD44->0804BC0C
0804BD4E->0805A6B8  0804BD6A->0805C15C
```

- `0x0804BD8C..0x0804C00C` 的 Thumb BL 顺序固定为：

```text
0804BDA2->0805A780  0804BDAC->0805C15C  0804BDBE->0805BE20
0804BDE0->08009040  0804BDF6->08008034  0804BE02->0807F5B0
0804BE1E->0805C8F0  0804BE2A->08008034  0804BE38->0807F5B0
0804BE44->0804BBF0  0804BE5C->080BC7CC  0804BE9A->0803DF98
0804BEBC->0805A738  0804BED4->0805BB6C  0804BEEA->080300E0
0804BEF6->0804BC0C  0804BF04->0803090C  0804BF1A->0804BC54
0804BF34->0804BC0C  0804BF4E->080300E0  0804BF5A->0804BC0C
0804BF68->0803090C  0804BF7A->0803ED08  0804BF86->0804BC0C
0804BF94->0802BF6C  0804BFB2->080B60D0  0804BFD0->080BB714
0804BFD8->080BB7C8  0804BFDC->0804AE20  0804BFFC->0804BC0C
```

  审计按完整 32-bit 地址逐项比较，不只检查函数中是否出现这些 target
- focused raw diff 以两个 current-mode root 验证：status reject 只改变目标 root
  `+0x16` 与 `+0x1A` 低字节；“结束全部命令”只改变 non-delegated root `+0x16`
  和对应 init-entry active，delegated root 的 readiness 与 active 均保持原值
- target-resolution focused raw diff 另验证 reachable empty-cell move 只在目标
  officer runtime-B row 的 `+0x0A/+0x0B/+0x16/+0x1A` 已确认字段写入；坐标、
  readiness、action-ended bit 与 init-entry active 的 decoded/raw mirror 一致
- occupied-target focused raw diff 另验证友军 rebind 只清 paired overlay latch 并把
  decoded battle-global selected officer 从旧 root 改为新 root；runtime-A table、
  runtime-B table、init-work 和 `0x02013500` raw mirror 保持逐字节不变，且 BC54
  不清 route-work
- `0x0804C534(mode)` 当前也已 exact：
  - 它会从 `0x0803FE9C(mode)` 取得 mode ring 首单位，再沿 `0x0805A890` 逐个遍历
  - 只要发现任一单位 `0x0805BE20(unit) == 0`，就立即返回 `0`
  - 只有“无单位”或“整条 mode ring 全员 `bit 0x10` 已置位”时，才返回 `1`
    - **current-mode all-delegated predicate**
- `0x0804C594(officer)` 现在已能 final 到 exact polling / restore flow：
  - 它挂着：
    - `0x080DF444 = %s軍の\n委任解除が出来ます\nＢボタンで受付中 %d`
    - `0x080DF494 = %s軍の委任を\n解除%s`
  - 且只在 `0x0804C534(current_mode) != 0` 时才会被 `0x0804C818` 调用
  - exact flow：

```text
accepted = 0

0x080BBECC(&stack+0x10)
format current officer name into 0x02030000 through 0x0807F5B0(..., 5)

(base_w, base_h) = 0x0806ACEC(&stack+4, 0x080DF444)
win_w = base_h + 2
win_h = base_w * 2 + 2
center_x = (0x0202237C.u16[0] - win_w) / 2
center_y = (0x0202237C.u16[1] - win_h) / 2

0x080BF204(0x020223D8)
0x080BBF94(&stack+0x10, center_x, center_y, win_w, win_h)

stack[0x3C] = 0x080B3CA4(...)
stack[0x3E] = 0x080B3C78(...)
stack[0x40] = *0x080B4DCC(...)
stack[0x44], stack[0x48] = *0x080B3D18(...)

0x080B2A60(...)
0x080B1B98(&stack+0x10+0x0C, 1)
0x080B19F4(&stack+0x10+0x0C, 1, 1, 0x080DF494)
0x080B2AC0(...)

while (0x0807F5F0() & 1) != 0:
    continue

tick = 0
while tick <= 0x12C:
    poll = 0x0807F5F0()
    if poll == 2:
        accepted = 1
        break
    if poll == 1 or poll == 0x2000:
        break

    if 0x080CC028(tick, 0x3C) == 0x3B:
        remain = 4 - 0x080CBFB0(tick, 0x3C)
        format remain into 0x02030000 through 0x0807F5B0(..., 5)
        0x080B19F4(&stack+0x10+0x0C, 1, 1, 0x02030000)

    0x08036544(1)
    tick += 1

0x080B3D2C(..., &stack[0x44])
0x080B4DE4(..., &stack[0x40])
0x080B29A8(..., stack[0x3C], stack[0x3E])
0x080BC254(&stack+0x10)
return accepted
```

    - **all-delegated mode waiting / 4-second delegate-cancel acceptance window**

```text
mode = 0x0200F450[2]
unit = 0x0803FE9C(mode)

while unit != 0xFFFF:
    if 0x0805B044(unit) != 0:
        0x080BB660(0x020221FC, unit)
    unit = 0x0805A890(unit)

0x080BB7C8(0x020221FC)
first = 0x0803FE9C(mode)

if 0x0805C5DC(first) == 0:
    if *(u16*)0x0200FD28 == 0:
        return 0x08023780()
    if 0x0807F5F0() != 0x030C:
        return 0x08023780()

if (*(u32*)0x02013500 & 0x20) == 0 and 0x0804C534(mode) != 0 and 0x0804C594(first) != 0:
    name = 0x08008034(first)
    0x0807F5B0(0x0201059C, name, 0x081E1A88)
    if 0x080B00D8(0x0201059C, 0) != 0:
        unit = first
        while unit != 0xFFFF:
            0x0805BE58(unit, 0)
            unit = 0x0805A890(unit)

if 0x0804C3FC() != 0:
    return 1
return 0x08023780()
```
  - input-core addendum for the `0x0807F5F0() == 0x030C` gate:
    - `0x0200DCE0 = (~REG_KEYINPUT) & 0x03FF`
    - bit `0..9` map to `A / B / Select / Start / Right / Left / Up / Down / R / L`
    - `0x030C = 0x0200 | 0x0100 | 0x0008 | 0x0004 = L + R + Start + Select`
    - this compare is therefore a raw current-key bitmask check, not a menu-state enum

  - 这里的 `0x0807F5F0() == 0x030C` 现在也应按 input-core exact 语义理解：
    - 它比较的是 `0x0200DCE0` 这颗 raw cached input code
    - 不是 menu-object 层的单独状态 enum

  - 这段 gate 的函数级 ROM 边界已经固定：
    - `0x08009070..0x080090AC` SHA-256 = `eeceb091b531b241a4b0ec2a4e40c1d1ad14509ed703ab39d04f6a489ec290c5`
    - `0x080615D0..0x08061604` SHA-256 = `291dcd3dddde9b41b1271b17206ae55ddf5fdf3d15078a870ecae14023f7d804`
    - `0x0805BE20..0x0805BE58` SHA-256 = `9b308ba352a752a2e60d685d0b6e591285dffebc6bf3e14dc1a42dc7af6c4541`
    - `0x0805BE58..0x0805BEA8` SHA-256 = `e53c5cb6cbd99f9943e2729de40e1aacd70673305a97f4fd66cc4b217b14524e`
    - `0x0805C5DC..0x0805C612` SHA-256 = `87702f3993f4e155406f61296721edc727de058d3d0cb989496bea5e3e520295`
    - `0x0804C534..0x0804C594` SHA-256 = `2e52b601cc12e9e1760842a8fe2b7de46d81370cb92efe98790ec1c307cbe52f`
    - `0x0804C594..0x0804C818` SHA-256 = `69f5e86bf9893764d9f1d04beceaab69fc67122669491d9a1395dca490857a8d`
    - `0x0804C818..0x0804C990` SHA-256 = `42b65bc191a90d7889aea7d7d6ab074c966d347dd5bf1cafd35f675031a8f95f`
    - `0x0807F5F0..0x0807F61C` SHA-256 = `95d8e37c4da5ff43ea99aa806ca8806bbeabd1385eaf01e851685c89258ebde2`
    - `0x080B00D8..0x080B0108` SHA-256 = `3243cfd72fe02083ff37cc75730cd9f4b11c5241741fe29618116db79c1d7793`

  - `0x0805C5DC(first)` 不能实现为“first owner 等于当前 active force”：
    - `first == 0xFFFF` 时直接返回 `0`
    - 否则调用 `0x08009070(first)`
    - `0x08009070` 先用 `0x08006F48(first)` 取得 owner force；owner 为 `0xFF`
      时返回 `0`，否则调用 `0x080615D0(owner)`
    - `0x080615D0(force)` 精确读取 `*(u8*)(0x02013500 + 0x1D + force)`；非零
      才表示该势力由玩家控制
    - 因此 Python 读取 full global raw mirror，probe 也可显式提供从
      `0x0201351D` 开始的逐势力 byte；不得用 `active_force_id` 或攻方 id 代替

  - `0x0805BE20 / 0x0805BE58` 的 `target` 参数也不是直接访问 target 自己的
    runtime-B record：
    - 两者都先调用 `0x0805A6B8(target)` 取得 linked-root officer
    - 再经 `0x0805A68C(root)` 定位 root 的 0x1C-byte runtime-B record
    - getter 对 root `+0x1A` 调 `0x080713A8(..., 0x10)`
    - setter 的 `onoff != 0` 分支调用 `0x0805B95C(root, 0x10)`，零分支调用
      `0x0805B99C(root, 0x10)`
    - Unicorn 最小差分以 member `7 -> root 3`、root flags `0x1250` 为输入：
      `0x0805BE20(7)` 返回 `1`；`0x0805BE58(7,0)` 只把 root record
      `+0x1A` 从 `0x1250` 写为 `0x1240`，member 的 0x1C bytes 完全不变；随后
      `0x0805BE58(7,1)` 恢复为 `0x1250`

  - `0x0804C594` 的 input-only 状态转换可进一步精确为：
    - 先反复 poll，直到 `(raw & A) == 0`；使其退出的那次 poll 不复用于 tick 0
    - tick 范围是 `0..300`，共 301 次可能的 tick poll
    - 只有 raw **恰等于** `2` 才接受；恰等于 `1` 才按 A 拒绝；组合键
      `A|其他键` 在 tick loop 中不等于 `1`，会继续等待
    - 未提前退出时每个 tick 调一次 `0x08036544(1)`；所以完整超时是 301 次
      frame advance
    - countdown 在 tick `59/119/179/239/299` 更新为 `4/3/2/1/0`
    - binary 中保留 `raw == 0x2000` 的拒绝比较，但当前 `0x03FF` input mask 下不可达

  - Python 的 `gba_battle_early_per_step_command_gate_0804c818` 已执行这段完整
    control/data bridge：
    - 先执行 readiness-to-active 与五 halfword summary rebuild
    - 显式读取 per-force human bytes、`0x0200FD28`、`0x02013500` flags 和 raw key trace
    - 精确执行隐藏组合键、全委任 predicate、A-release/timed polling、确认返回和
      linked-root `bit 0x10` 清除
    - `0x080B00D8` 的调用参数固定为格式化后的 `0x0201059C, 0`；其 UI 返回必须
      由调用者显式提供，非零才沿 mode ring 清委任
    - `0x0804C3FC` 与 `0x08023780` 的已解析返回也必须显式提供；前者非零时 wrapper
      固定返回 `1`，前者为零或 early-auto 分支时返回后者的 u16
    - 输入耗尽、raw 超出 `0x0000..0x03FF`、需要的 native return 缺失或 runtime-B
      root 未 materialize 时直接报错，不合成按键、不自动确认、不选择 fallback
    - presenter/OAM/frame draw 副作用和 `0x0804C3FC` 内的实际玩家行动仍不在该
      helper 的声明范围内

- 其中 `base+0x170` 是专供这组线性搜索使用的 sentinel entry：
  - `0x080BAF1C(base, officer)` 把 requested officer id 写到
    `base+0x170+0x08 = base+0x178`
  - 搜索从 `base+0x10` 开始，每次加 `0x10`；因此即使 22 条真实 entry 都没有
    目标，也必定在 sentinel 终止
  - `0x080BAF44(base, entry)` 仅判断 `entry != base+0x170`；命中 sentinel 时返回
    `0`，所以“officer 不存在”在 ROM 中是明确的无写入分支，不是异常，也不是
    Python fallback
  - `0x080BB660(base, officer)` 是 officer-entry active set helper：

```text
0x080BAF1C(base, officer)

entry = base + 0x10
while 0x080BA410(entry) != officer:
    entry += 0x10

if 0x080BAF44(base, entry) != 0:
    if 0x0805C290(officer) == 0 and 0x0805C3F0(officer) == 0:
        entry.active = 1
```

  - `0x080BB714(base, officer)` 是对应的 active clear helper：

```text
0x080BAF1C(base, officer)

entry = base + 0x10
while 0x080BA410(entry) != officer:
    entry += 0x10

if 0x080BAF44(base, entry) != 0:
    entry.active = 0
```

  - 紧随其后的 `0x080BB6C0` / `0x080BB774` 分别遍历固定 22 条真实 entry，
    对 officer id 非零的 entry 调 `0x080BA424` / `0x080BA464`；它们不是
    `0x080BB660` / `0x080BB714` 的一部分
  - `0x080BB7C8(base)`：
    - 是 header-side aggregate active bitfield rebuild helper；active 判定均为
      `0x080BA478(entry) != 0`
    - 它不是从 slot 0 到 slot 21 只连续扫描一次，而会为后两个输出半字重新从
      slot 0 / slot 6 起扫；exact 投影为：

| 输出半字 | 初值 | active slot → OR mask |
|---|---:|---|
| `base+0x04` | 原值 `& 0x00FF` | `0:C000, 1:3000, 2:0C00, 3:0300` |
| `base+0x06` | `0` | `4:00C0, 5:0030, 6:000C, 7:0003, 8:C000, 9:3000, 10:0C00, 11:0300` |
| `base+0x08` | `0` | `12:00C0, 13:0030, 14:000C, 15:0003, 16:C000, 17:3000, 18:0C00, 19:0300` |
| `base+0x0A` | `0` | `20:00C0, 21:0030, 0:000C, 1:0003, 2:C000, 3:3000, 4:0C00, 5:0300` |
| `base+0x0C` | `0` | `6:00C0, 7:0030, 8:000C, 9:0003, 10:C000, 11:3000, 12:0C00, 13:0300` |

    - 写完后 exact call 为 `0x08001BD8(1, 0x10, 0xFFFF, 4, base)`；当前 Python
      复刻 raw 五半字写回和调用参数，但不把该 native visual-copy 副作用冒充为已复刻
    - 22 个 one-hot active pattern、全零、全 active、奇偶 active 已用只读 ROM +
      Unicorn 执行 `0x080BB7C8` 验证；仅把最终 `0x08001BD8` stub 成直接返回。全 active
      且原 `base+0x04 = 0xA5A5` 时输出严格为
      `FFA5 FFFF FFFF FFFF FFFF`
  - ROM 整段证据：
    - `0x080BA424..0x080BA464` SHA-256 = `9d63cc2c8924f410434546c88af131762cdcf88e6326146085047871caac2bef`
    - `0x080BAF1C..0x080BAF44` SHA-256 = `9d545bd8e73aa65e36e751659b86ab2b519bcf24549ee8a4049a0d6bd41ed639`
    - `0x080BAF44..0x080BAF68` SHA-256 = `db83c57f277ff6d2f1cd22f7362920e32817eacae60e480861f718d789f74caa`
    - `0x080BB660..0x080BB6C0` SHA-256 = `e6ff6c28718cab140f461d9ce36ff6578e244f605b41e4a84f72ce74fafe88af`
    - `0x080BB714..0x080BB774` SHA-256 = `51ca23609c6e93194edd07448771323233b7482178016b3948c0a2a8ea45998c`
    - `0x080BB7C8..0x080BBD6C` SHA-256 = `b9dd87e9e804f0ee2dbe4f716cd3523dfc3822042b3c4e6df19ca40971668954`
    - `0x0804C818..0x0804C990` SHA-256 = `42b65bc191a90d7889aea7d7d6ab074c966d347dd5bf1cafd35f675031a8f95f`
  - Python raw-mirror 规则：
    - active set/clear 总是写回同一块精确 `0x280` bytes，并同步
      `BattleState.battle_template_init_block` 与
      `GameState.gba_last_battle_init_block_raw` 及其 decoded entry mirrors
    - 任一非空 mirror 长度不是 `0x280`，或两份 mirror 内容分叉，直接报错；不补零、
      不重建、也不选择猜测性默认来源
    - war-launch builder 同样要求 caller 交入精确 `0x280` raw；缺失即报错。它只按
      `0x080B7FAC -> 0x0805A924 -> 0x080BB178` 为 packet row root 做首空插入，
      不读取 `battle_template_payload`，不生成零表，也不为 linked member 造 entry
    - 缺失 officer 按 sentinel no-op 原样执行，仍保留 sentinel officer-id 写入
  - 因而 `0x0804C818` 开头那条 `0x0805B044(unit) != 0 -> 0x080BB660(...)` 链，已经可以安全理解为：
    - **用当前 mode ring 上 readiness gauge 非零的 unit 去激活 battle init-entry active set，然后重建 aggregate active summary**
  - `0x08023708(mode)`：
    - 从 `0x0803FE9C(mode)` 开始沿 `0x0805A890 = runtime-B +0x0C next` 扫整条 mode ring
    - 只要发现任一单位同时满足：
      - `0x0805BD98(unit) != 0`
      - `0x08023690(unit) != 0`
    - 就直接返回 `1`；否则返回 `0`
  - `0x08023690(unit)`：
    - exact gate 已可写成：

```text
x, y = get_unit_xy(unit)

if 0x0803E8EC(x, y) == 0:
    return 0

if 0x0804D8C8(unit, 0) == 0:
    return 1
if 0x0805C290(unit) != 0:
    return 1
if 0x0805C3F0(unit) != 0:
    return 1

return 0
```

      - **current-cell effect bit + no-escape/status-locked predicate for the auto-strategy phase**
    - 其中新增切开的 helper 是：
      - `0x0804D8C8(unit, out_dir_list)` = unit wrapper over `0x0804D790`
        - exact flow：

```text
x = 0x0805A738(unit)
y = 0x0805A75C(unit)
unit_type_code = 0x0805BA08(unit)
side = 0x0805BD18(unit)

return 0x0804D790(x, y, unit_type_code, side, out_dir_list)
```

      - `0x0804D790(x, y, unit_type_code, side, out_dir_list)` = six-direction projected-neighbor accept/count builder
        - exact flow：

```text
base_ptr = out_dir_list
write_ptr = out_dir_list

for dir in 1..6:
    proj_x = x
    proj_y = y

    if 0x0803F7B8(&proj_x, &proj_y, dir) == 0:
        continue
    if 0x0803E8EC(proj_x, proj_y) != 0:
        continue
    if 0x0803E028(proj_x, proj_y) != 0:
        continue

    terrain_lo = 0x0200F648[proj_y*20 + proj_x] & 0x0F

    if unit_type_code in {1, 5, 6} and terrain_lo == 0x0F:
        continue
    if unit_type_code == 1 and terrain_lo == 0x05:
        continue

    if out_dir_list != NULL:
        *write_ptr = dir
    write_ptr++

if out_dir_list != NULL:
    *write_ptr = 0xFF

return write_ptr - base_ptr
```

        - 当前 raw 实现中 `side` 参数未被消费
  - `0x08040184(mode)`：
    - 直接读取 `0x0200F450 + 0x0A + mode*2` 的 cached current-officer slot
  - `0x08009070(officer)`：
    - exact flow：

```python
owner_force = 0x08006F48(officer)
if owner_force == 0xFF:
    return 0
return 0x080615D0(owner_force)
```

    - 其中 `0x080615D0(force)` 的 exact 行为是：

```python
if force == 0xFF:
    return 0
return 1 if *(0x02013500 + 0x1D + force) != 0 else 0
```

      - **owner force is player-controlled / human-side predicate**
  - `0x080401F4(mode)`：
    - exact 行为就是：

```text
current = 0x08040184(mode)
if current == 0xFFFF:
    return 0
return 0x08009070(current)
```

      - **current mode belongs to player-controlled side predicate**
  - `0x0804D9EC(unit, category_idx, out_ptr)`：
    - 当前已可 exact 到：
      - **shared linked-root member collector over runtime-A `+0x0C` battle-capability predicates**
    - exact flow：

```text
write_ptr = out_ptr
current = 0x0805A6B8(unit)

while current != 0xFFFF:
    next = 0x0805AB40(current)

    if *(u16*)0x0200FD60 != 0 or predicate_table_0x081E47F8[category_idx](current) != 0:
        if out_ptr != NULL:
            *write_ptr = current
        write_ptr++

    current = next

if out_ptr != NULL:
    *write_ptr = 0xFFFF

return (write_ptr - out_ptr) / 2
```

    - `0x081E47F8` 这张 predicate table 现在也已 exact 到 category-level：
      - `0 = bit12`
      - `1 = bit13`
      - `2 = bit14`
      - `3 = bit15`
      - `4 = bit17`
      - `5 = bit18`
      - `6 = bit19 OR item 0x22`
      - `7 = bit20 OR item 0x23`
      - `8 = bit21`
      - `9 = bit22`
      - `10 = bit16`
      - `11 = bit23`
      - `12 = bit24`
      - `13 = bit25`
      - `14 = bit26`
    - thin wrapper family 也已可直接列出：
      - `0x0804DAC4 = idx0`
      - `0x0804DAF0 = idx1`
      - `0x0804DB1C = idx2`
      - `0x0804DB48 = idx3`
      - `0x0804DB74 = idx4`
      - `0x0804DBA0 = idx5`
      - `0x0804DBCC = idx6`
      - `0x0804DBF8 = idx7`
      - `0x0804DDC0 = idx8`
      - `0x0804DDEC = idx9`
      - `0x0804DE18 = idx10`
      - `0x0804DC24 = idx11`
      - `0x0804DE44 = idx12`
      - `0x0804DE70 = idx13`
      - `0x0804DE9C = idx14`
    - 当前 caller-side 已可 final 绑定的 family 有：
      - `0x0804DBA0` = `同士討ち`
      - `0x0804DDC0` = `混乱`
      - `0x0804DDEC` = `連環`
      - `0x0804DE44` = `修復`
      - `0x0804DE70` = `罵声`
      - `0x0804DE9C` = `虚報`
  - `0x0804DC50(unit, sub_idx, out_ptr)`：
    - 当前已可 exact 到：
      - **shared secondary battle-capability collector with wait-gauge threshold**
    - `0x080CBB3C` 在这里不是普通 helper，而只是 `bx r3` trampoline；真正的 handler 来自 `0x081E4834[sub_idx]`
    - exact flow：

```text
handler = 0x081E4834[sub_idx]         # [0x0804DBCC, 0x0804DBF8, 0x0804DC24, 0x0804DB74]
handler(unit, stack_tmp)

write_ptr = out_ptr
scan_ptr = stack_tmp

while *scan_ptr != 0xFFFF:
    officer = *scan_ptr

    if *(u16*)0x0200FD60 != 0 or 0x0805B0B4(officer) > 0x4F:
        if out_ptr != NULL:
            *write_ptr = officer
        write_ptr++

    scan_ptr++

if out_ptr != NULL:
    *write_ptr = 0xFFFF

return (write_ptr - out_ptr) / 2
```

    - 因而 `sub_idx 0..3` 的真实 category 映射也已 exact：
      - `0 -> 0x0804DBCC = idx6`
      - `1 -> 0x0804DBF8 = idx7`
      - `2 -> 0x0804DC24 = idx11`
      - `3 -> 0x0804DB74 = idx4`
    - thin wrapper family：
      - `0x0804DD10 = sub_idx0`
      - `0x0804DD3C = sub_idx1`
      - `0x0804DD68 = sub_idx2`
      - `0x0804DD94 = sub_idx3`
    - caller-side 已可 final 绑定的 family：
      - `0x0804DD10` = `天候変化` selector / auto-strategy first-pass gate 复用
      - `0x0804DD3C` = `風向き変化` selector family
      - `0x0804DD68` = `落雷` availability / caster collector
      - `0x0804DD94` = shared map-target stratagem side helper，caller 现落在 `0x08053E48 / 0x0805495C`
  - `0x08023594(unit)`：
    - 只被 `0x08023780` 通过 `0x0800BEF4(list, 0x08023595, 0)` 间接使用
    - 当前 exact score 已可写成：

```text
base = floor(0x080284DC(unit, 0) / 10)
if 0x0804D658(unit, local_list) != 0:
    local_sum = u16(0)
    for enemy in local_list until 0xFFFF:
        local_sum = u16(local_sum + floor(0x080284DC(enemy, 0) / 10))
    0x08071194(&local_sum, base)  # local_sum -= min(local_sum, base)
    return u16(local_sum + 0x0805BF44(unit) * 50)
return base
```

      - **auto-strategy candidate ordering score callback**
    - `0x0800BEF4(list, callback, 0)` 先按原列表顺序取 callback 分值，再由 `0x0800BAD0` 排序；`0x0800BBBA` 只在左值小于右值时交换，因此结果是 **稳定降序**，相等分值不换位
    - ROM 整段证据：
      - `0x0800BEF4..0x0800BFB2` SHA-256 = `ed6558ef85c1bb547ad30d923736fdda21223919621e709eb8ad99e36e12e793`
      - `0x08023594..0x08023690` SHA-256 = `0853c5c1b4048492a97cfd96ff794993e27b5eb3b45ecf53020d5bf446e806f1`
  - `0x08023780()`：
      - `0x08023708(mode) == 0` 时，**只跳过 preview/pass1，直接进入 pass2**
      - `0x08040340(mode, 1)` 在 **pass2 exhausted 之后** 决定是否继续重扫当前 mode ring
    - 因而当前 exact flow 应写成：

```text
mode = 0x0200F450[2]

if 0x08023708(mode) != 0:
    list = 0x08040834(mode, 0, out)
    0x0800BEF4(out, 0x08023595, 0)

    pass1:
    for unit in out until count:
        if 0x0805C1F0(unit) != 0: continue
        if 0x0805BD98(unit) == 0: continue  # linked-root active-head bit clear
        if 0x0805C3F0(unit) != 0: continue
        if 0x0805C290(unit) != 0: continue
        if 0x080401F4(mode) != 0 and 0x0805BE20(unit) == 0: continue
        if 0x0804DD10(unit, 0) == 0: continue
        0x0200FA3C = unit
        0x08055464(unit, 4)
        0x080BB714(0x020221FC, unit)
        0x080BB7C8(0x020221FC)
        if 0x0200F3EC[0x0D] == 4:
            break

while True:
    list = 0x08040834(mode, 0, out)
    0x0800BEF4(out, 0x08023595, 0)

    pass2:
    for unit in out until count:
        if 0x0805C1F0(unit) != 0: continue
        if 0x0805BD98(unit) == 0: continue  # linked-root active-head bit clear
        if 0x0805C3F0(unit) != 0: continue
        if 0x0805C290(unit) != 0: continue
        if 0x080401F4(mode) != 0 and 0x0805BE20(unit) == 0: continue
        0x0200FA3C = unit
        if 0x08023354() != 0:
            return 1

    if 0x08040340(mode, 1) != 0:
        return 0
```

      - **shared current-mode auto/delegated strategy runner**
    - ROM 整段证据：
      - `0x08023690..0x08023708` SHA-256 = `b4d008dd4967c1e6920d3a9e6af1246990315dd3e82ac151d13eb5f670f7b084`
      - `0x08023708..0x08023780` SHA-256 = `e564fc7de2199193b51727d9bab91074eba979fe3517053c9871d57e58fec568`
      - `0x08023780..0x08023A4C` SHA-256 = `6a22574fba09fabb928ef50efda1bab154cb4c623b4085fae9fce63f05147d45`
    - Python 当前已按上述边界接入 `SET_TURNTBL`、mode 写入、`0x0804C818` 开头
      readiness 非零 unit 的 init-entry active set 与五半字 summary rebuild、preview/pass1
      的策略调用、稳定降序、五项 skip gate、pass2 重扫，以及
      `0x08023354 -> 0x0805B070(selected, 0) -> 0x080BB714 -> 0x080BB7C8`
      行动结束写入；pass1 天候命令也在 `0x08055464` 后执行相同 active clear/rebuild。
      每轮保留 mode 表、active raw 写回、候选分值、跳过原因、selected officer 和
      readiness 前后值
    - current mode 的唯一 raw 地址是 `0x0200F450[2]`。Python 的 `GameState` 与
      `BattleState` 各持有该地址的镜像，因此所有 SET_TURNTBL/current-mode 写入必须同时
      更新两份 raw；focused fixture 先以不同哨兵制造只差 offset `2` 的分叉，再固定
      `0x08023780` 入口写 mode 后两份逐字节相等。不得把任一对象镜像当作第二个 ROM 状态。
    - 上述 `0x0805BD98` gate 不会仅因输入是 member 而拒绝；member 先经
      `0x0805A6B8` 继承 root 的 bit `0x08`。只有 root bit 清零才走该 skip。
    - mode ring 指向未 materialize 的 linked-root 时直接报错，不把损坏状态转换成 readiness `0` 或其他 fallback
    - `0x0804C818` 从 init-work 前缀到 `0x0804C3FC / 0x08023780` 返回桥接现已闭合：
      `0x0805C5DC/0x08009070/0x080615D0` 人控判定、`0x0200FD28/0x030C`
      raw-input 分支、`0x0804C534/0x0804C594` 全委任窗口、`0x080B00D8`
      确认结果和 `0x0805BE58` linked-root raw 写入均有 focused fixture
    - 这仍不是普通玩家行动链整体闭合：`0x0804C3FC` wrapper、`0x08040340`、
      `0x0804C088`、`0x0804AF68`、`0x0804C00C/0x0804C200`、
      `0x0804BC0C/0x0804BD64` 和 `0x0804BD8C` context target bridge 已接入，
      其中 `0x0804B338/0x0804B5FC/0x0804B614/0x0804BAC4` 与 `0x08032EF0`
      11 个 primary 顶层 wrapper、`0x08056340` 落雷、三条停战谈判与
      `0x08057008` 即时撤退已接入；`0x0805815C` 的 class `1/2/3/4/5` 人工
      取消、选城与通用无城 group-exit，以及 bit `0x20` 非零时当前 mode 清空后
      自动处理同侧 non-primary support ring、
      再写 result bytes 的父链也已接入；
      `0x08058E28/0x08058330/0x0805899C/0x08058D70/0x080585C0/0x08058BAC`
      声明范围也已接入。dynamic→single/tag-`0x0A`/no-city mixed successor、
      resource-carry 以及同一 saved-next root 在 preflight/commit 间的 live
      selector-family 重分派也已接入。仍开放的是 `0x0804B7F4` 出阵
      editor/materialize 和其余 primary
      下层结果本体；
      `0x0802C85C` 的七个具体 handler 已可执行，但这只闭合 enemy-target apply
      bridge，不代表其选择优先级或 full battle AI 已闭合。`0x0802F7B4` optional-contact chooser、
      `0x0802BF6C` 门攻击与 `0x0803090C` 空格移动 apply tail 已闭合，且 full-ROM caller 集
      排除独立玩家待机 handler；
      `0x0804C990 = TAIKI_KAIFUKU` 与 `0x0804CB40 = TAIKI_FIRE` 已按当前
      mode ring 接入；`0x0804AE20` 的完整短路、raw 写入和 caller 返回转换已接入，
      但 `0x080506E4` 决战 continuation 与其余行动链仍开放，因此不能把整个
      `HCOM_SYORI` 标为完成
  - `0x08023354()`：
    - 只从 `0x080239F0` 被 `0x08023780` 第二阶段调用
    - 当前 exact flow 已可写成：

```text
selected = 0x0200FA3C

0x08023050()

title = format(0x080D8F6C, selected_unit_name)
title_w = 0x0806ACEC(title, 0x0201059C)

(grid_x, grid_y) = get_unit_xy(selected)
if occupancy_grid[grid_x, grid_y] != selected:
    0x0803FEC4()

0x08035E24(grid_x, grid_y)
(local_x, local_y) = 0x080363A8(grid_x, grid_y)

win_w = title_w + 2
win_h = 4
win_x = clamp(local_x - floor(title_w / 2), 0, 0x02010BCE - win_w)
if local_y + 2 < 0x02010BD0 - win_h:
    win_y = local_y + 2
else:
    win_y = local_y - win_h

0x080BBF94(0x0202237C, win_x, win_y, win_w, win_h)
0x080B1AF0(0x02022388, 0x0F, 0)
0x080B1B68(0x02022388, 4)

saved_text_x = 0x080B3CA4(0x0201CE48)
saved_text_y = 0x080B3C78(0x0201CE48)
0x080B29A8(0x0201CE48, 0x28, 0x49)
0x080B2A60(0x0201CE48)
saved_text_payload = *0x080B4DCC(0x0201CE48)
0x080B19F4(0x02022388, 1, 1, 0x0201059C)
0x080B4DE4(0x0201CE48, &saved_text_payload)
0x080B2AC0(0x0201CE48)
0x080B29A8(0x0201CE48, saved_text_x, saved_text_y)

0x0802ECD4(0)
0x08022FA8()

0x0805B070(selected, 0)
0x080BF204(0x020223D8)
0x080BB714(0x020221FC, selected)
0x080BB7C8(0x020221FC)
return 0x0804AE20()
```

    - 标题字符串 `0x080D8F6C = %sの戦略` 已直证
    - 因而它现在可以直接落成：
      - **per-unit battle strategy presenter / resolve runner**
  - `0x08023050()`：
    - 当前已能 exact 到：
      - **shared battle-strategy scratch refresh**
    - exact flow 现在可直接写成：

```text
current_side = 0x0803FF80(0x0200F450[2])

0x0200EFBC = 0x08040110(current_side)
0x0200EFBE = 0x08040110(current_side ^ 1)
0x0200EFC0 = 0x08009040(0x0200EFBC)

0x0200EFB2 = 0
0x0200EFB4 = 0
for mode in 0..5:
    if 0x0803FE9C(mode) == 0xFFFF:
        continue
    count = 0x08040834(mode, 0, 0)
    if count == 0:
        continue
    if 0x0803FF80(mode) == current_side:
        0x0200EFB2 += count
    else:
        0x0200EFB4 += count

cur_agg = 0x0802E014(current_side, 0) + 1
opp_agg = 0x0802E014(current_side ^ 1, 0)

if cur_agg < (opp_agg // 100):
    0x0200EFB0 = 0x2710
else:
    0x0200EFB0 = (opp_agg * 100) // cur_agg

if current_side == 0 and (0x0803F000() != 0 || 0x0803EFBC() != 0):
    0x0200EFB0 >>= 1

0x0200EFB6 = 0x08023AB8(current_side)
0x0200EFB7 = 0x08023AB8(current_side ^ 1)
0x0200EFB8 = 0x0805ACF8(0x0200FA3C) + 1
0x0200EFBA = min(100, (0x0200EFB8 * 100) // cur_agg)

0x0200EFC4 = 0xFFFF
if 0x0200EFB6 < 0x0200EFB7:
    threshold = ((0x1E - 0x0200F450[0]) * 9) // 10
    if 0x0200EFB6 < threshold:
        0x0200EFC4 = current_side
else:
    threshold = ((0x1E - 0x0200F450[0]) * 4) // 5
    if 0x0200EFB7 < threshold:
        0x0200EFC4 = current_side ^ 1

0x0200EFC2 = 0
if 0x0200EFC4 == 0xFFFF and 0x0803EFBC() != 0 and 0x0803EEA8() <= 0x3B:
    0x0200EFC4 = 0
    0x0200EFC2 = 1

0x080408F4(current_side ^ 1, 0, 0x020106A8)
```

    - 其中各 scratch field 现在最稳的工程命名边界是：
      - `0x0200EFBC / 0x0200EFBE` = current-side / opposite-side cached primary active officer
      - `0x0200EFC0` = `0x0200EFBC` active predicate
      - `0x0200EFB2 / 0x0200EFB4` = same-side / opposite-side mode-ring member counts over mode `0..5`
      - `0x0200EFB0` = opposite-over-current aggregate ratio `* 100`，带 `0x2710` saturation 和 side-0 `city-battle / special-gate-map` halve
      - `0x0200EFB6 / 0x0200EFB7` = `0x08023AB8(side)` 的 byte score
      - `0x0200EFB8` = selected-unit strength `+ 1`
      - `0x0200EFBA` = selected-unit share of current-side aggregate，clamped to `100`
      - `0x0200EFC4` = below-threshold weaker-side selector，默认 `0xFFFF`
      - `0x0200EFC2` = special-gate-map forced-selector flag
      - `0x0200EFC8` = `0x08023B54` 最近一次 candidate-pass 的 best callback score
      - `0x0200FA42` = `0x08023B54` 最近一次 candidate-pass 的 total callback score accumulator，cap = `0xEA60`
      - `0x08040110(side)` = 从 mode `0 / 3` 的 primary ring 起步，沿 `0x0805A890` 顺链查找首个 `0x0805BEA8(unit) != 0` 的 officer；无则回 `0xFFFF`
      - `0x08040834(mode, include_bit_clear, out_ptr)` = shared `0x0803FE9C(mode)` + `0x0805A890` chain collector

```text
write_ptr = out_ptr
current = 0x0803FE9C(mode)

while current != 0xFFFF:
    next = 0x0805A890(current)

    if 0x0805BD98(current) != 0 or include_bit_clear != 0:
        if out_ptr != NULL:
            *write_ptr = current
        write_ptr++

    current = next

if out_ptr != NULL:
    *write_ptr = 0xFFFF

return (write_ptr - out_ptr) >> 1
```

      - `0x08040AC0(mode, include_bit_clear, out_ptr)` = shared `0x0803FE9C(mode)` + `0x0805AB40` chain collector

```text
write_ptr = out_ptr
current = 0x0803FE9C(mode)

while current != 0xFFFF:
    next = 0x0805AB40(current)

    if 0x0805BD98(current) != 0 or include_bit_clear != 0:
        if out_ptr != NULL:
            *write_ptr = current
        write_ptr++

    current = next

if out_ptr != NULL:
    *write_ptr = 0xFFFF

return (write_ptr - out_ptr) >> 1
```

      - 也就是说，这两颗 helper 当前都已可直接实现成：
        - **同一 `accept if linked-root active-head bit or include_bit_clear` 规则**
        - 只差在扫描的 next-link 不同：`0x0805A890` vs `0x0805AB40`
      - `0x0802E014(side, kind)` = 遍历 mode `0..5`，对 `0x0803FF80(mode) == side` 的条目累加 `0x0802DF38(mode, kind)`
      - `0x08023B54(callback_ptr)` = shared candidate argmax / score-accumulator runner over prebuilt `0x020106A8`

```text
best_candidate = 0xFFFF
best_score = 0
0x0200FA42 = 0

for candidate in halfword_list(0x020106A8) until 0xFFFF:
    score = callback_ptr(candidate)
    0x0200FA42 = min(0xEA60, 0x0200FA42 + score)
    if score > best_score:
        best_score = score
        best_candidate = candidate

0x0200EFC8 = best_score
return best_candidate
```

        - candidate 顺序严格沿用 `0x08023050 -> 0x080408F4(..., 0x020106A8)` 已构造的
          halfword list，不按距离、兵力或 Python 容器顺序重排。
        - 更新条件是严格 `score > best_score`，所以同分保留首项；score 为 `0` 的候选
          永不选中，整表全零时返回 `0xFFFF`。

      - `0x08023AB8(side)` 现在已可直接按 exact flow 建模：

```text
acc = 0x0802E094(side, 0)
if side == 0 and 0x0803F000() != 0:
    acc += 0x080A8724(0x0200F450[7])

        denom = 0x080CBFB0(acc, 3) + 1
        score = 0x080CBB6C(0x0803DA04(side), denom)
        return min(0x1E, score)
        ```
  - `0x08022FA8()`：
    - 现在已能 exact 到 `%sの戦略` 下面的 **strategy selection ladder**：

```text
if 0x08022B60() != 0:
    return 1
if 0x08022E78() != 0:
    return 1
if 0x08022EE4() != 0:
    return 1

if 0x0805C598(selected) == 0:
    return 0x08022A7C()

if battle_side_of_mode(0x0200F450[2]) == 0:
    if selected != 0x0200EFBC:
        return 0x08022570()
    return 0x0802231C()
else:
    if selected != 0x0200EFBC:
        return 0x080228F8()
    return 0x080227EC()
```

      - `0x0805C598(selected)` 在这里不是 linked-root/是否为队长判定。它把
        runtime-B `+0x1A` 的 battle class `0` 或 `3` 视为真；class
        `1/2/4/5` 全部直接进入 `SUP_OTHER_LAST_WAIT_CHANCE`。
      - class 为 `0/3` 时，`TOP/ZAKO` 只比较 selected officer id
        `0x0200FA3C` 与 scratch `0x0200EFBC`。即使 selected 是 self-root，id
        不等于当前侧 primary 仍走 ZAKO；不能用 `linked_root_officer_id` 代替该比较。
      - current side 必须来自 `0x0803FF80(0x0200F450[2])`；Python 同时核对
        `BattleState.current_mode_byte` 与 exact `0x1F8` current-battle-work raw
        `+0x02`，两者分叉时直接拒绝。
      - 六段完整函数体已固定：`0x08022FA8..0x08023050`、
        `0x0802231C..0x08022570`、`0x08022570..0x080227EC`、
        `0x080227EC..0x080228F8`、`0x080228F8..0x08022A7C`、
        `0x08022A7C..0x08022B60`；SHA-256 依次为
        `220940a258e12a321ee866a620acc8c3bc6b94a5d370113a2deff37b022dee7f`、
        `2b9a6b447b377f29e2668f6208499da7f5353c15362f5cd4526559ab7db03b47`、
        `51d1e25257f7769d0668c26d7055bb4f19ec9976f6e413e9ba644fa662f866a2`、
        `39c7d1b0bd49d58925bcc6c11a0857098311049fd27fb636fcca3e65ca8d4b85`、
        `98063bb20346023213b41358f98d6000356a9383325b24751abde9bca901f06e`、
        `a9e13759a8fad2e12191b5cdfaafded1fe53651cfaeedddbd17c1aa14636dbf9`。
        各段全部逐 call-site BL 顺序已进入 ROM audit；direct caller 分别为
        `0x08023536`、`0x08023024`、`0x08023012`、`0x08023044`、
        `0x08023036`、`0x08022FE8`。
      - 前三颗 precheck 按 `22B60 -> 22E78 -> 22EE4` 顺序短路；任一原生
        非零返回即结束本 unit 的策略选择。候选数为零、gate 返回零或下层 command
        正常返回失败时才沿 ROM ladder 继续；缺失 raw、非法返回类型或 Python 下层
        抛出的异常不是 ROM 的“返回零”，必须原样向上抛出，不能吞掉后改走下一行动或
        wait fallback。
      - 当前侧没有可物化敌军目标时也不能在 `0x08022FA8` 前结束 unit：仍先执行三颗
        precheck、class/primary 分流和所选 ladder；所有正常候选失败后才进入原生
        wait/action-end。Python boundary 异常则不执行 readiness/init-entry action-end。

      - 开头前三个 direct `BL` 确实就是 `0x08022B60 / 0x08022E78 / 0x08022EE4`
      - 任一返回非 `0` 都直接 short-circuit `return 1`
      - `0x08022B60` 当前仍只在这里看到 direct caller 证据；因此它更稳的边界仍是 root ladder 下的 unlabeled sibling runner，而不是某个已丢失 UI 词的独立单技能名
    - 这组 preserved internal label 必须按 tail literal-pool xref 校正，不能按函数顺排硬猜：
      - `0x0802231C` tail `0x08022558 -> 0x080D8DD0` = `DEF_TOP_LAST_WAIT_CHANCE`
      - `0x08022570` tail `0x080227D4 -> 0x080D8E08` = `DEF_ZAKO_LAST_WAIT_CHANCE`
      - `0x080227EC` tail `0x080228E0 -> 0x080D8E48` = `OFF_TOP_LAST_WAIT_CHANCE`
      - `0x080228F8` tail `0x08022A64 -> 0x080D8E80` = `OFF_ZAKO_LAST_WAIT_CHANCE`
      - `0x08022A7C` tail `0x08022B48 -> 0x080D8EBC` = `SUP_OTHER_LAST_WAIT_CHANCE`

```text
current_side = battle_side_of_mode(0x0200F450[2])

if !0x0803F000() and 0x0803EFBC() == 0:
    if 0x0200EFC4 == (current_side ^ 1):
        if 0x08025F30() != 0:
            return 1
        0x08027B3C()
        return

    if 0x08027960() != 0:
        return 1

    threshold = 0x0805B4A4(0x0200FA3C) * 8 + 0xC8
    if 0x0200EFB0 > threshold:
        if 0x08071468(0x19) != 0:
            if 0x08025F30() != 0:
                return 1

    if 0x08026BA0(0x0200EFBE) != 0:
        return 1

    if 0x0802709C(1) != 0:
        return 1

    goto wait_tail

if 0x080277E4() != 0:
    return 1

if 0x0200EFB0 > 0x78:
    if 0x08026590() != 0:
        return 1

if 0x0200EFC4 == current_side and 0x0200EFB4 == 1:
    if 0x0802CB60(0x0200FA3C, 0x0200EFBE) <= 2:
        if 0x08026BA0(0x0200EFBE) != 0:
            return 1

if 0x0803EEA8() <= 0x14:
    if 0x08071468(0x32) != 0:
        if 0x0802542C(0x0200FA3C) != 0:
            0x080323C4()
            return 1

if 0x08027960() != 0:
    return 1

if 0x0802709C(0) != 0:
    return 1

if 0x080266E8() != 0:
    return 1

threshold = 0x0805B4A4(0x0200FA3C) * 8 + 0x96
if 0x0200EFB0 > threshold:
    if 0x08071468(0x4B) != 0:
        if 0x08025F30() != 0:
            return 1

if 0x08026BA0(0x0200EFBE) != 0:
    return 1

wait_tail:
if 0x08026944(1) != 0:
    return 1

show_label("DEF_TOP_LAST_WAIT_CHANCE")
0x08027B3C()
return
```
      - `0x080277E4()` = `APPEAR_BUSHOU` reinforcement selector over `city +0x02` resident chain

```text
if !0x0803F000():
    return 0
if 0x0200F450[2] != 0:
    return 0
if 0x08040AC0(0, 0, 0) > 9:
    return 0
if 0x08040834(0, 0, 0) > 4:
    return 0
if 0x0803DD7C(0x0200FA3C) == 0:
    return 0
if 0x080A8724(current_battle_city) <= 9:
    return 0

if 0x0200EFB0 <= 0x63:
    if 0x0200EFB6 > 5:
        return 0
    loyalty_floor = 0
else:
    loyalty_floor = 0x080CBB6C(0x0200EFB0, 0x1388) + 0x2D

officer = 0x080A827C(current_battle_city)
while officer != 0xFFFF:
    if 0x08009040(officer) == 0 and 0x08007D5C(officer) == 0 and 0x08007AB4(officer, 0x80) == 0:
        if 0x08006FC8(officer) >= loyalty_floor:
            show_label("APPEAR_BUSHOU")
            0x080BF204(0x020223D8)
            0x080273A8(officer)
            return 1
    officer = 0x08006880(officer)

return 0
```
      - `0x080273A8(officer)` = APPEAR_BUSHOU apply。它物化出现的援军，并对 root 在
        `0x0802778A` 调用一次 `0x0805A924(root)` 接入 active mode ring：force head
        （`0x08009040`）或 `+0x1A bit 0x20`（`0x0805BEA8`）非零时前插，否则沿
        `0x0805A890(+0x0C)` 走到 sentinel 尾插（见上文 `0x0805A924` 条目）。因此多名
        普通援军尾插成单链，`0x0803FE9C(class)` 仍只解析一个 head。
      - APPEAR_BUSHOU 物化 root 时还写其 runtime-B battle 字段：在 `0x08027724` 调用
        `0x0805AD1C(root, (frame[0x1C]*100) & 0xFFFF)` 把 `+0x12` 兵力 gauge 写成援军的
        实际兵力（frame[0x1C] 为百人単位）；随后 `0x08027746..0x0802777E` 从当前战场城市
        读取 `0x080A9218(city)` 的 `sanzoku`，经 `0x0805AF0C` 写 runtime-B `+0x14`，再读取
        `0x080A910C(city)` 的 `toboku`，经 `0x0805AF6C` 写 `+0x15`。Python
        `_battle_ai_materialize_appear_bushou_080273a8` 的
        `_battle_ai_appear_bushou_write_runtime_b_root_fields_08027724` 在 readiness 与
        `BattleUnit` 构造前同步中央表和 object 记录的 `+0x12/+0x14/+0x15`，使追击
        `0x080571C8 -> 0x0805ACF8` 读到的 raw 兵力与投影 `_troops` 一致，并保持援军的
        两项质量投影来自当前城市 raw，而不是默认值或武将战略属性。
      - `0x08026590()` = `MAKE_AWAY` current-city resident move-away runner

```text
if 0x0200F450[2] != 0:
    return 0
if !0x0803F000():
    return 0
if 0x0200FA3C != 0x0200EFBC:
    return 0
if 0x080A827C(current_battle_city) == 0xFFFF:
    return 0

target_city = 0x08058948(0x0200FA3C, current_battle_city)
if target_city == 0xFF:
    return 0

show_label("MAKE_AWAY")
resident = 0x080A827C(current_battle_city)
if resident != 0xFFFF:
    0x080588EC(resident, target_city)
return 1
```
      - `0x0802542C(officer)` = exact auto gate-repair chance gate

```text
if 0x08032334(officer) == 0:
    return 0

gate_state = 0x0803EEA8()
if gate_state > 0x64:
    return 0

if 0x0200EFB4 == 1:
    target = 0x0200EFBE
    if 0x0803DEA8(0x0805A738(target), 0x0805A75C(target)) == 0:
        return 0

return rand100() < (0x64 - gate_state)
```
      - 也就是 gate_state 越低，自動 `修復` 越容易触发；若对侧 mode-ring 只剩 1 支 unit，还额外要求它当前正处在 `0x0803DEA8(x, y)` 命中的 gate-contact cell 上
      - `0x0803DEA8(x,y)` 的准确分支是：`0x0803F000()!=0` 时只接受 low-layer
        terrain `0x0A`；否则先要求 `0x0803EFBC()!=0`，再要求
        `0x0804D92C(x,y)!=0` 和 `0x0803EDA0(x,y)==1`。`0x0804D92C`
        按方向 `1..6` 调邻格投影，任一邻格 low terrain 为 `0x0D` 即成功。
      - `0x0802542C` 只有通过 `0x08032334`、gate-state、可选 single-opponent
        contact 三层 gate 后才调用一次 `0x08071468(100-gate_state)`；前置失败零 RNG，
        chance 必须在 `0..100`，不得 clamp 或以默认 roll 代替缺失 RNG。

    - `0x08022570()` = `DEF_ZAKO_LAST_WAIT_CHANCE`

```text
side = battle_side_of_mode(0x0200F450[2])

if 0x0803EEA8() <= 0x14:
    if 0x08071468(0x32) != 0:
        if 0x0802542C(0x0200FA3C) != 0:
            0x080323C4()
            return 1

if 0x0200EFC4 == (side ^ 1):
    if 0x08026EC4(0x0200EFBC) != 0:
        return 1
    0x08027B3C()
    return

if 0x08027960() != 0:
    return 1

candidate = 0x080248E4(0x0200FA3C)
if candidate != 0xFFFF:
    if 0x0805ACF8(candidate) < (0x0200EFB8 >> 2) or 0x0200EFC4 == side:
        if 0x080267EC() != 0:
            return 1
    if 0x08026A84() != 0:
        return 1
    if 0x080266E8() != 0:
        return 1
    if 0x08026944(1) != 0:
        return 1

if 0x0200EFC4 == side:
    if 0x08026BA0(0x0200EFBE) != 0:
        return 1

if 0x0200EFB0 <= 0x50:
    if 0x080267EC() != 0:
        return 1
    if 0x08026BA0(0x0200EFBE) != 0:
        return 1
    goto wait_tail

if 0x0200EFB0 > 0x96:
    if 0x0200EFC0 != 0:
        if 0x08026EC4(0x0200EFBC) != 0:
            return 1
    if 0x0805B4A4(0x0200FA3C) > 5:
        if 0x08026BA0(0x0200EFBE) != 0:
            return 1
        goto wait_tail
    if 0x08026EC4(0x0200EFBC) != 0:
        return 1
    goto wait_tail

if 0x0805B4A4(0x0200FA3C) > 4:
    if 0x08026BA0(0x0200EFBE) != 0:
        return 1
    goto wait_tail

if 0x0803F000() != 0:
    if 0x08071468(0x50) != 0:
        if 0x08026EC4(0x0200EFBC) != 0:
            return 1

wait_tail:
show_label("DEF_ZAKO_LAST_WAIT_CHANCE")
0x08027B3C()
return
```

    - `0x080227EC()` = `OFF_TOP_LAST_WAIT_CHANCE`

```text
side = battle_side_of_mode(0x0200F450[2])

if 0x0200EFC4 == (side ^ 1) and 0x0200EFC2 == 0:
    if 0x08040674(0) > 0x14:
        if 0x08025F30() != 0:
            return 1
        0x08027B3C()
        return

if 0x0802709C(1) != 0:
    return 1

if 0x08027960() != 0:
    return 1

threshold = 0x3C
if 0x0200EFB2 != 0:
    threshold = 0x080CBB6C(0x3C, 0x0200EFB2)
if 0x0200EFBA > threshold:
    if 0x08026BA0(0x0200EFBE) != 0:
        return 1

if 0x080266E8() != 0:
    return 1

if 0x08026A84() != 0:
    return 1

if 0x0802709C(0) != 0:
    return 1

show_label("OFF_TOP_LAST_WAIT_CHANCE")
0x08027B3C()
return
```

    - `0x080228F8()` = `OFF_ZAKO_LAST_WAIT_CHANCE`

```text
side = battle_side_of_mode(0x0200F450[2])

if 0x0200EFC4 == (side ^ 1) and 0x0200EFC2 == 0:
    if 0x08026EC4(0x0200EFBC) != 0:
        return 1
    0x08027B3C()
    return

if 0x08027960() != 0:
    return 1

if 0x080266E8() != 0:
    return 1

if 0x0802709C(1) != 0:
    return 1

if 0x08026A84() != 0:
    return 1

if 0x080267EC() != 0:
    return 1

if !0x0803F000():
    if 0x08026BA0(0x0200EFBE) != 0:
        return 1
    goto wait_tail

if 0x0805B4A4(0x0200FA3C) <= 4:
    candidate = 0x08024A5C(0x0200EFBC)
    if candidate != 0xFFFF:
        if distance(0x0200FA3C, 0x0200EFBE) > distance(0x0200FA3C, candidate):
            if 0x0200EFB6 > 5 and 0x08026BA0(candidate) != 0:
                return 1

if 0x08026BA0(0x0200EFBE) != 0:
    return 1

wait_tail:
if 0x0802709C(0) != 0:
    return 1

show_label("OFF_ZAKO_LAST_WAIT_CHANCE")
0x08027B3C()
return
```

    - `0x08022A7C()` 也已能写成 exact strategy ladder：

```text
side = battle_side_of_mode(0x0200F450[2])

if 0x0200EFC4 == (side ^ 1) and 0x0200EFC2 == 0:
    if 0x08026EC4(0x0200EFBC) != 0:
        return 1

if 0x080266E8() != 0:
    return 1

if 0x0802709C(1) != 0:
    return 1

if 0x08026A84() != 0:
    return 1

if 0x080267EC() != 0:
    return 1

if 0x08026944(1) != 0:
    return 1

if 0x08026BA0(0x0200EFBE) != 0:
    return 1

if 0x0802709C(0) != 0:
    return 1

show_label("SUP_OTHER_LAST_WAIT_CHANCE")
0x08027B3C()
return
```

      - **exact auto-strategy priority ladders over `strong-target move-and-contact / trick / fire / charge / duel / cooperative assault / wait`**
      - `TRICK_ENEMY_RAKURAI / KYOHOU / DOUSHIUCHI / RAKUSEKI / KONRAN / RENKAN / BASEI`
      - direct BL xref 现在稳定落在 `0x08027960` branch family 及其 `_LAST_WAIT_CHANCE` 侧 callers 上
      - `0x08027960()` 现在也已可直接按 exact flow 建模：

```text
selected = 0x0200FA3C

if 0x08071468(5) != 0:         # rand100() < 5
    return 0

if !(0x0200EFB0 > 0x63 or 0x0200EFB8 <= 0x4650):
    return 0

if 0x08024F18(selected) != 0:
    show_label("TRICK_ENEMY_RAKURAI")
    0x080562D4(selected)
    return 1

target = 0x080251FC(selected)
if target != 0xFFFF:
    show_label("TRICK_ENEMY_KYOHOU")
    0x08056858(selected, target)
    return 1

target = 0x08025028(selected)
if target != 0xFFFF:
    show_label("TRICK_ENEMY_DOUSHIUCHI")
    0x08053610(selected, target)
    return 1

dir_code = 0x08025340(selected)
if dir_code != 0:
    show_label("TRICK_ENEMY_RAKUSEKI")
    0x080549A0(selected, dir_code)
    return 1

target = 0x080250C4(selected)
if target != 0xFFFF:
    show_label("TRICK_ENEMY_KONRAN")
    0x08053094(selected, target)
    return 1

target = 0x08025160(selected)
if target != 0xFFFF:
    show_label("TRICK_ENEMY_RENKAN")
    0x08055B3C(selected, target)
    return 1

target = 0x0802528C(selected)
if target != 0xFFFF:
    show_label("TRICK_ENEMY_BASEI")
    0x08032A54(selected, target)
    return 1

return 0
```

        - `0x08024F18(officer)` = auto `落雷` boolean gate：
          - raw top gate = `0x08055CBC(officer) != 0 && 0x0200EFB0 > 0x46`
          - `0x08055CBC(officer)` exact 到：
            - `0x0200FD60 != 0` 时：`!0x0803F000()`
            - 否则：`!0x0803F000() && current_weather == 4 && 0x0804DD68(officer, 0) != 0`
        - `0x0805BFE8(officer)` = linked-root unit-chain 上 `0x0800842C(officer)` 的 max byte
        - `0x08024550(candidate)` = shared auto-trick score core：

```text
score_base = max_effective_int_on_unit(candidate)
if score_base > 100:
    return 0

score = floor(
    0x0200EFFC * (101 - isqrt(score_base * 100))
  / 25
)
score = clamp(score, 2, 30)
return score
```

        - `0x08024F50(officer, ratio_limit)` = shared auto enemy-trick prefilter：

```text
eff_int = max_effective_int_on_unit(officer)
0x0200EFFC = eff_int

if eff_int <= 0x45:
    reject_seed = 100 - (eff_int + 4 * max_soft_persuasion_trait_on_unit(officer))
    if rand100() < reject_seed:
        return 0

chance = trunc(7 * (max_coercive_trait_on_unit(officer) - max_soft_persuasion_trait_on_unit(officer) + 7) / 2)
if 0x0200EFB0 < ratio_limit:
    return 0
return 0 if rand100() < chance else 1
```

        - `0x080251FC(officer)` = auto `虚報` target picker：
          - `0x08056388(officer)` exact 到：
            - require `0x0803F000() != 0`
            - require `0x0805C598(officer) != 0`
            - require `0x0804DE9C(officer, 0) != 0`
            - 再从 `(battle_class + 4) % 6 / (battle_class + 5) % 6` 两条 category ring
              head 中分别求条件：两 head 至少一名命中 `0x0805BD98` active-root，且两 head
              至少一名命中 `0x0805CB4C`；这是两个独立 `any`，不要求同一 head 同时满足
          - `0x0200EFFA = officer`
          - require `0x08024F50(officer, 0xC8) != 0`
          - require `rand100() < (0x0200F450[0] + 5)`
          - callback = `0x08024729`
        - `0x08024728(candidate)` = auto `虚報` callback score：

```text
if 0x080564B0(0x0200EFFA, candidate) == 0:
    return 0

core = floor(max_effective_int_on_unit(candidate) / 3)
core += 10 * max_soft_persuasion_trait_on_unit(candidate)
if core > 100:
    return 0
return 100 - core
```

        - `0x0805CB4C(officer)` exact gate：
          - `officer == 0xFFFF` 返回 `0`
          - `0x08006F48(officer)` 取武将所属势力
          - `0x08006DC8(officer)` 取武将 lane/city，再由 `0x080A8960(city)` 取城市所属势力
          - 两个势力相等才返回 `1`
        - `0x080564B0(actor, candidate)` exact gate：candidate class 不得为 `0/3`，
          actor/candidate battle side 必须不同，且 candidate 必须通过 `0x0805CB4C`

        - `0x08025028(officer)` = auto `同士討ち` target picker：
          - `0x08053454(officer)` exact 到：
            - reject siege-engine unit
            - require `0x0804DBA0(officer, 0) != 0`
            - require `0x08053224(officer, 0) != 0`
          - `0x0200EFFA = officer`
          - require `rand100() < (7 * max_soft_persuasion_trait_on_unit(officer) + 5)`
          - require `0x08024F50(officer, 0x5A) != 0`
          - callback = `0x080246A1`
        - `0x080246A0(candidate)` = auto `同士討ち` callback score：

```text
if 0x0805342C(candidate) == 0:
    return 0

threshold = 0x14 if 0x0200FA3C != 0x0200EFBC else 0x0F
if 0x0200EFB0 > 0x78:
    threshold >>= 1

score = 0x08024550(candidate)
return score if score >= threshold else 0
```

        - `0x08053224(officer, mode)` 是 `同士討ち/連環` 共用的 local target-list builder：
          - 从 `0x0804D658(officer, list)` 的相邻敌军顺序扫描
          - 排除冲车/发石车 target，且要求 `0x0805C614(target) == 0`
          - 对每个剩余 target 调用 `0x0804D5A8(target, propagated)`；propagated list
            中至少要有一名非冲车/发石车同侧单位
          - `mode == 0` 写 `0x0200FD98`，`mode == 1` 写 `0x0200FDA8`
          - 每次实际调用 `0x0804D5A8` 都经 `0x0802E0D4` 做 `10` 次双索引交换，
            即消费 `20` 次 `rand(6)`；不得改成固定邻接顺序

        - `0x08025340(officer)` = auto `落石` map-target picker：
          - require `0x08053E04(officer) != 0`
          - `dir_code_list = 0x0802E0D4(...)`；初始化 `1..6` 后做 `10` 次双索引交换，
            固定消费 `20` 次 `rand(6)`
          - 依序扫描最多 `6` 个 candidate `dir_code`
          - 每项都必须先过 `0x08054A1C(dir_code)`
          - `0x0803F000() != 0` 时还要过 `0x08054530(officer, dir_code)`：
            - 先从 actor cell 按 `dir_code` 用 raw `0x0803F7B8` 走到第一落点；这里不套
              ordinary-move 对 terrain `0x0C/0x0D` 的拒绝
            - 然后沿固定 `dir = 4` 继续用 raw step 下坠
            - 只要当前落点 `terrain_lo in {0x0C, 0x0D, 0x0F}` 且 empty，就继续下坠
            - 一旦当前落点出现 occupant，且 `battle_side(actor) != battle_side(occupant)`，才 accept
          - `0x0803F000() == 0` 时改过 `0x08054614(officer, dir_code)`：
            - 先从 actor cell 按 `dir_code` 走到第一落点
            - 再用 `0x0804DEC8(first_x, first_y, out_dir_buf)` 取 continuation dir list
            - `0x0804DEC8` 自己也对 `1..6` 做同样的 `20` 次 `rand(6)` 洗牌；返回表的
              第一项就是本次 continuation，不得按最大落差重新选择
            - 取首个 continuation dir 后，只有终点有 occupant 且 `battle_side(actor) != battle_side(occupant)`，才 accept
          - success return 是首个 accepted byte-sized `dir_code`；否则回 `0`
        - `0x080250C4(officer)` = auto `混乱` target picker：
          - `0x08052D90(officer)` exact 到：
            - require `0x0803F000() == 0`
            - require `0x0803EF78() == 0`
            - require `0x0804DDC0(officer, 0) != 0`
            - `0x0804D658(officer, list)` 产出的 local enemy list 中，至少要有一名 target 满足 `0x0805C614(target) == 0`
          - `0x0200EFFA = officer`
          - require `rand100() < (7 * max_soft_persuasion_trait_on_unit(officer) + 5)`
          - require `0x08024F50(officer, 0x78) != 0`
          - callback = `0x080245E1`
        - `0x080245E0(candidate)` = auto `混乱` callback score：

```text
if 0x08052D68(candidate) == 0:
    return 0
if 0x0805C290(candidate) != 0:
    return 0

score = 0x08024550(candidate)
return score if score > 0x13 else 0
```

        - `0x08025160(officer)` = auto `連環` target picker：
          - `0x080558FC(officer)` exact 到：
            - require `0x0803EF78() != 0`
            - require `0x0804DDEC(officer, 0) != 0`
            - require `0x08053224(officer, 1) != 0`
          - `0x0200EFFA = officer`
          - require `rand100() < (7 * max_soft_persuasion_trait_on_unit(officer) + 5)`
          - require `0x08024F50(officer, 0x78) != 0`
          - callback = `0x08024641`
        - `0x08024640(candidate)` = auto `連環` callback score：

```text
if 0x0805588C(candidate) == 0:
    return 0
if 0x0805C3F0(candidate) != 0:
    return 0

score = 0x08024550(candidate)
return score if score > 0x13 else 0
```

        - `0x0802528C(officer)` = auto `罵声` target picker：
          - require `0x0803F000() != 0`
          - require `0x0804DE70(officer, 0) != 0`
          - `0x0200EFFA = officer`
          - `0x0200EFFC = 0x0805BD18(officer)`
          - require `0x08024F50(officer, 0x96) != 0`；该 prefilter 随后把
            `0x0200EFFC` 覆盖为 actor linked-root 最大有效智力
          - require `rand100() < (0x0200F450[0] >> 1)`
          - callback = `0x080247B9`
        - `0x080247B8(candidate)` = auto `罵声` callback score：

```text
if 0x0805BD18(candidate) == 0x0200EFFC:
    return 0

core = floor(max_effective_int_on_unit(candidate) / 3)
core += 10 * max_soft_persuasion_trait_on_unit(candidate)
if core > 100:
    return 0
return 100 - core
```

          - callback 本身不调用 RNG；它读取的是 prefilter 覆盖后的 `0x0200EFFC`，不是
            picker 刚写入的 side byte。全局 `0x020106A8` 通常已是对侧候选，因此这个
            side 比较在正常路径上多为冗余，但实现必须保留原始覆盖顺序

        - **exact enemy-trick priority selector over `落雷 / 虚報 / 同士討ち / 落石 / 混乱 / 連環 / 罵声`**
        - Python 已按这条顺序直接执行：picker 返回原生失败 sentinel（unit target 为
          `0xFFFF`、落石方向为 `0`）时继续下一项，首个成功 apply 返回 `1` 并短路；全部
          失败返回 `0`。伪报/同士討ち/混乱/連環/罵声分别复用既有 shared apply，落石把
          `0x08053E04` 的方向 scratch 原样传给 `0x080549A0` family，避免再次构表和额外 RNG。
        - `battle_ai_fire_and_enemy_trick_group_08024ec8_08027960` 固定上述 picker、callback、
          `0x0804D5A8/0x0804DEC8/0x08052D90/0x08053224/0x08054530/0x08054614/
          0x08056388/0x080564B0/0x0805CB4C/0x0802E0D4` 共 `28` 段 ROM body SHA-256，
          并以 raw/state/RNG fixture 验证严格同分、零分、无目标、火计相等阈值、落石洗牌、
          六 picker 参数桥和根优先级。无目标只允许 EFFA/EFFC/EFFE scorer scratch 写入；
          runtime-A/B、`0x02013500` 和 route-work 不变
        - `0x080D8DD0..0x080D8EBC` 只覆盖五条 `_LAST_WAIT_CHANCE`
        - 下一批有意义的 preserved ASCII label 直接跳到 `0x080D9654 = MOVEFORHASHIGO_CHKMOVE`
        - 这中间不存在额外 battle AI preserved label；因此 `0x08022B60` 仍无 ROM 侧公开命名证据，不是文档漏补，而是 binary 里确实没再给一张更直接的名牌
      - 当前 direct probe 里能稳定读到的 runtime literal 仍是 `0x0200F450 / 0x0200FA3C / 0x0200EFBC`，所以这里继续保留 unlabeled 是更稳的做法。

```text
side = battle_side_of_mode(0x0200F450[2])
step = *(u16 *)(0x0200F450 + 0)

if 0x080AA790(0x0200F450[7]) == 0:
    if side == 0:
        if !0x0803F000() && !0x0803EFBC():
            if step <= 3:
                return 0
        else:
            if step <= 5:
                return 0
    else:
        if step <= 3:
            return 0
else:
    if step <= 1:
        return 0

if 0x0803EFBC():
    if current_selected == 0x0200EFBC && side == 0 && 0x0803EEA8() <= 0x13:
        return 0x0802646C()                     # RUN_AWAY

if 0x0803DA04(side) == 0 && 0x0805AF48(current_selected) <= 0x1D:
    return 0x0802646C()

if 0x0802E014(side ^ 1, 0) < 0x0200EFB8:
    return 0

if 0x0200EFC4 != (side ^ 1) && 0x0200EFBA > 0x5F && 0x0200EFB0 > 0x320:
    return 0x0802646C()

if 0x0200EFB8 > 0xFA0:
    return 0

candidate = 0x08024ACC(current_selected)
if candidate == 0xFFFF:
    return 0

if 0x08009040(current_selected):
    0x0200FA42 = min(0xFFFF, 0x0200FA42 * 2)

limit = min(0x0200FA42, 500)
if 0x0200EFB8 < limit:
    if 0x0804D658(current_selected, 0) && 0x0200EFB8 > (0x0200FA42 >> 3):
        if side == 1:
            if current_selected == 0x0200EFBC && 0x08025F30():
                return 1
        else:
            if 0x08025F30():
                return 1
    if 0x0802646C():
        return 1
    if 0x0200EFB0 <= 0xC7:
        return 0x08025F30()
    return 0

if !0x0805C0DC(current_selected) && current_selected != 0x0200EFBC:
    if side != 0 && 0x0200EFB0 > 0x96:
        return 0x0802646C()
    return 0

if side == 0:
    if 0x0200EFBA <= 0x50:
        return 0x08025F30()
    return 0

if 0x0200EFBA <= 0x32:
    if 0x08025F30():
        return 1
    if 0x08026BA0(0x0200EFBE):
        return 1
    return 0x0802646C()

return 0
```

      - **shared unlabeled `AUTO_SELF_PRESERVATION_PRECHECK` (engineering alias) over `RUN_AWAY / move-to-escape / move-and-contact`**
      - `0x0803DA04(...)` 这里读的是 `side-local supply`，参数是 `side`，不是 `side ^ 1`
      - `0x08024ACC` 的 callback 只接受 relation `<= 4` 的 nearby candidate；score core 是
        - relation `<= 1`：`100 + floor(troops / 8)`
        - relation `2..4`：`100 + floor(floor(troops / 8) / 8)`
      - `0x08023B54` 会把这批 score 全量累加进 `0x0200FA42`
      - 若 `0x08009040(current_selected) != 0`（所属势力首将），`0x08022B60` 还会把 `0x0200FA42` 翻倍
      - 紧接着 low-strength 分支直接做 `selected_strength < min(0x0200FA42, 500)`
    - 其中已锁定的 helper 边界有：
      - `0x08024ACC(officer)` = mode-4 candidate picker over prebuilt `0x020106A8`
        - exact scratch write：
          - `0x0200EFFA = officer`
          - `0x0200EFFC = 0x0200EFB8`
          - `0x0200EFFE = 4`
          - callback = `0x080240C5`
        - exact callback score core `0x080240C4(candidate)`：

```text
relation = 0x0802CB60(0x0200EFFA, candidate)
if relation > 0x0200EFFE:
    return 0

score = floor(get_runtimeB_12(candidate) / 8)
if relation > 1:
    score = floor(score / 8)

return score + 100
```

           - **relation `<= 4` 内的 troop-weighted nearby candidate argmax**
          - 选择顺序与并列规则完全继承 `0x08023B54`：预构造表顺序、严格大于、首个最大值胜出；
            只计算 callback-positive 项，零分不产生默认目标。
      - `0x08024A5C(officer)` = `0x080228F8 / OFF_ZAKO_LAST_WAIT_CHANCE` 下的 nearby strong-target picker
        - exact scratch write：
          - `0x0200EFFA = officer`
          - `0x0200EFFC = (3 * 0x0200EFB8) & 0xFFFF`
          - `0x0200EFFE = (battle_side_of_mode(0x0200F450[2]) == 1 ? 4 : 3)`
          - callback = `0x08024055`
        - exact callback score core `0x08024054(candidate)`：

```text
relation = 0x0802CB60(0x0200EFFA, candidate)
if relation > 0x0200EFFE:
    return 0

troops = get_runtimeB_12(candidate)
if troops < 0x0200EFFC:
    return 0

return troops
```

          - **relation `<= 3/4` 内、兵力至少达到 actor `3x` 的 strong-target argmax**；
            顺序与首个并列最大值规则继承预构造 `0x020106A8 -> 0x08023B54`。
      - `0x08024EC8(officer)` = auto `火計` target picker
        - direct callers 现已至少确认：
          - `0x0802709C`
        - exact scratch write：
          - `0x0200EFFA = officer`
          - `0x0200EFFC = 0x0200EFB8 >> 1`
          - `0x0200EFFE = 1`
          - callback = `0x08024455`
        - exact callback score core `0x08024454(candidate)`：

```text
relation = 0x0802CB60(candidate, 0x0200FA3C)
if relation > 1:
    return 0

troops = get_runtimeB_12(candidate)
if troops < (0x0200EFB8 >> 1):
    return 0

score = 0x080CBFB0(
    max_effective_int_on_unit(candidate)
  + get_runtimeB15(0x0805A6B8(candidate)),
    0x14,
)
score = 0x14 - score

if 0x0805C290(candidate) != 0 or 0x0805C3F0(candidate) != 0:
    score += 0x0A

score += troops >> 10
return score
```

          - **relation `<= 1` 内、兵力至少达到 self `1/2`，并偏向低 `INT+runtime-B+0x15` 与 `bit 0x0800/0x2000` 命中的 fire-vulnerable target argmax**
      - `0x08025F30()` = auto-strategy `MOVE_TO_ESC_CHKMOVE` family
        - exact flow：

```text
if 0x0803EF78() != 0 and 0x0805C614(current_selected) != 0:
    return 0

0x08023A4C()
(x, y) = get_unit_xy(current_selected)

best_move_code = 0
remaining_move = get_runtimeB_16(current_selected)

while True:
    found = 0
    candidate_ptr = 0x0200EFD0 + best_move_code * 6

    for i in 0..5:
        move_code = candidate_ptr[i]
        step_cost = 0x080259EC(x, y, move_code, remaining_move)
        if step_cost == 0xFF:
            continue

        0x0803F7B8(&x, &y, move_code)
        0x08071194(&remaining_move, step_cost)

        if best_move_code == 0:
            best_move_code = move_code
        found = 1
        break

    if found == 0 or remaining_move <= 1:
        break

if (x, y) == get_unit_xy(current_selected):
    return 0

show_label("MOVE_TO_ESC_CHKMOVE")
return 0x08030F44(x, y)
```

        - 输入、方向表与状态所有权现已闭合：
          - 本体无参数，行动者只读全局 `0x0200FA3C`；压力 picker 的目标只属于上层
            decision trace，不是 `0x08025F30` 的输入，也不参与距离或方向评分。
          - `0x08023A4C` 在早停未命中时无条件执行，按 `rand(6)` 的首次空 slot 顺序把
            `1..6` 写入 `0x0200EFD0..0x0200EFD5`；不是只在无风时调用。
          - 首轮从随机 row 0 扫描；第一个通过的 `move_code` 被固定为
            `best_move_code`，后续每步都读取 `0x0200EFD0 + best_move_code*6`，不会按
            压力目标、风向或后来接受的方向再次改 row。
          - `remaining_move` 是栈内局部 byte，只由 linked-root `runtime-B+0x16` 初始化，
            再经 `0x08071194` 饱和减每步成本；wrapper 不刷新、不补足也不回写 readiness。
          - wrapper 自身除 row 0 外不写 runtime-A、runtime-B、位置、朝向或 route-work；
            目标变化后才显示 `0x080D9714 / MOVE_TO_ESC_CHKMOVE` 并调用
            `0x08030F44(x,y)`。坐标、readiness、action-ended 与 route-work 的实际变化
            全归下层 executor，返回值也原样透传；无方向、最终坐标未变或 executor 失败
            均返回 `0`，不进入另一移动或待机 fallback。
          - Python `_battle_ai_move_to_escape_08025f30` 已按这条链执行；旧
            `_best_step_away_from` 与 readiness refresh 已删除。generic `0x08030F44`
            成功 fixture 只改变 selected runtime-B 表的 `+0x0A/+0x0B/+0x16/+0x1A`，
            runtime-A 与 `0x02013500` 不变，route builder 的 work 被保留而非清理。
      - `0x080259EC(cur_x, cur_y, move_code, remain_cap)` = escape-move step-cost / accept gate
        - exact flow：

```text
(next_x, next_y) = (cur_x, cur_y)
occupied_penalty = 0

if 0x0803F7B8(&next_x, &next_y, move_code) == 0:
    return 0xFF

if (next_x, next_y) == get_unit_xy(current_selected):
    return 0xFF

if 0x0803E8EC(next_x, next_y) != 0:
    return 0xFF

occupant = 0x0803DF98(next_x, next_y)
if occupant != 0xFFFF:
    if 0x0805C68C(current_selected, occupant) != 0:
        return 0xFF
    occupied_penalty = 1

terrain_lo = 0x0803EC88(next_x, next_y)
if terrain_lo == 5 and 0x0805BA64(current_selected) != 0:
    return 0xFF
if terrain_lo == 0x0F and 0x0805C6D0(current_selected) == 0:
    return 0xFF

step_cost = 0x0802E2A4(next_x, next_y)
if step_cost == 0xFF:
    return 0xFF

step_cost += occupied_penalty
if step_cost > remain_cap:
    return 0xFF

if 0x0804D5F8(next_x, next_y, 0) != 0:
    return 0xFF

return step_cost
```
        - ROM/static 证据：
          - `0x080259EC..0x08025BC0` 共 `0x1D4` bytes，SHA-256
            `21ebb7ff0fe3d7977829b8ea7cdee599922e89b2a8108f216a34622529248fb8`；唯一
            direct caller 为 `0x08025FE4`。四个参数分别从 `r0/r1/r2/r3` 进入并先截为
            `u8 cur_x/cur_y/move_code/remain_cap`，返回 `u8 cost/0xFF`。
          - 其 11 个 BL 依次为 `0x0803F7B8, 0x0805A738, 0x0805A75C,
            0x0803E8EC, 0x0803DF98, 0x0805C68C, 0x0803EC88, 0x0805BA64,
            0x0805C6D0, 0x0802E2A4, 0x0804D5F8`。
          - `0x08025F30..0x080260CC` 共 `0x19C` bytes，SHA-256
            `f8737562c7bb5ba63b7ac052509427384b242deacdcd3825bf7bb0edcdd3317b`；九个
            direct callers 为 `0x08022360/0x080223BE/0x08022514/0x08022824/
            0x08022D54/0x08022D7A/0x08022DA2/0x08022DF0/0x08022E0A`。
          - 其 12 个 BL 依次为 `0x0803EF78, 0x0805C614, 0x08023A4C,
            0x0805A780, 0x0805B044, 0x080259EC, 0x0803F7B8, 0x08071194,
            0x0805A738, 0x0805A75C, 0x08070924, 0x08030F44`；literal 分别锁定
            `0x0200FA3C`、`0x0200EFD0` 与 `0x080D9714`。
        - focused matrix 已覆盖投影失败、selected 同格、cell bitmap、敌方占位、友方
          占位 `+1`、terrain `5` 骑兵、terrain `0x0F` gate、cost `0xFF`、成本超过
          remaining、`0x0804D5F8` 敌邻接、早停零 RNG、随机 row、首方向冻结、多步停止、
          无合法方向、executor `0/1` 返回和完整 runtime-A/B/global/route-work 差分。
      - `0x08025BC0(target, move_ctx)` = shared `MOVE_TO_ATACK_CHKMOVE` chooser
        - ROM 静态边界为 `0x08025BC0..0x08025F30`，共 `0x370` bytes，SHA-256
          `6eb89b746a881ccd8cb910f28197bd876c3f2dabeecb21f092a7ce1a6a1fb59e`
        - 目前已确认的 direct callers 有：
          - `0x08026A20`
          - `0x08026E82`
          - `0x0802705C`
        - 22 个 BL 依次为 `0x0805C470, 0x0805C4A4, 0x0804D5A8, 0x0803F8D0,
          0x0805B044, 0x0805A780, 0x0803F7B8, 0x0803E8EC, 0x0803E028,
          0x0803EC88, 0x0805BA64, 0x0805C6D0, 0x0802E2A4, 0x0804D5F8,
          0x0802E2A4, 0x0803EDA0, 0x0804D55C, 0x08071468, 0x0805A780,
          0x0803F7B8, 0x08030F44, 0x08070924`；ROM audit 同时扫描全 ROM，确认没有
          第四个 direct caller。
          - `0` = 成功挑到更优接敌格并完成移动，当前策略被消费
        - exact flow：
          - 输入为显式 `target` 与 caller 传入的 `move_ctx = 0x0804D658(current_selected, 0)`；
            无 target 不构造最近敌军或固定方向。
          - 先用 `0x0803F8D0(current_selected, target)` 取单一 `wanted_dir`
          - 再以 `0x0200EFD1 + wanted_dir * 6` 作为 candidate move-code list base；底层
            `0x0200EFD0..0x0200EFF9` 必须已经由 `0x0804D1D4 -> 0x08023C08` 物化为
            7×6 atlas，不能在 selector 内补默认表
          - 对这 6 个候选 move-code 依序扫描：
            - 用 `0x0803F7B8(x, y, move_code)` 投影候选格
            - 要求 `0x0803E8EC(x, y) == 0`
            - 要求 `0x0803E028(x, y) == 0`
            - terrain-type `5` 且 `0x0805BA64(current_selected) != 0` 时拒绝，即骑兵不能选该格
            - terrain-type `0x0F` 时额外过 `0x0805C6D0(current_selected)`
            - `0x0802E2A4(x, y)` 不得大于 `0x0805B044(current_selected)` readiness
          - terrain base table `0x081E2E30` 的 16 项为：

```text
[1, 4, 3, 7, 9, 11, 4, 3, 2, 3, 4, 4, 1, 1, 1, 3]
```

          - 候选通过后按三层 score / tie-break 挑 best cell：
            - `0x0804D5F8(x, y, 0)` 低者优先
              - 直接指令证据：`0x08025D94 cmp` 后 `0x08025D96 bls` 仅让候选
                `<= baseline` 继续，`0x08025D98` 把较大值送往 reject；
                `0x08025DA6 cmp` 后 `0x08025DA8 bhs` 把相等值送往后续评分，严格较小值
                在 `0x08025DAA` 开始保存并更新 baseline
              - 即 current-turn opposite-side local-neighbor count：

```text
current_side = 0x0803FF80(0x0200F450[2])
0x0804D368(x, y, current_side ^ 1, 0, 0)
```

            - enemy count 与 baseline 相等时还要求 `readiness > step_cost`；相等且
              `readiness <= step_cost` 的格直接拒绝
            - 同分时按 `terrain_base_table[terrain_type] + 0x0803EDA0(x, y)` 高者优先
            - 再同分时按 `0x0804D55C(x, y, 0)` 低者优先；相等时调用
              `0x08071468(0x19)`，通过才替换当前 best
              - 直接指令证据：`0x08025E8A cmp -> 0x08025E8C blo` 选择严格较小值；
                `0x08025E9A cmp -> 0x08025E9C bne` 拒绝非相等的较大值
              - `0x0804D55C(x, y, 0)` = current-turn same-side local-neighbor count：

```text
current_side = 0x0803FF80(0x0200F450[2])
0x0804D368(x, y, current_side, 0, 0)
```
          - 若最终 best candidate 存在且 `(best_x, best_y) != current_xy`，就打印 preserved internal label `MOVE_TO_ATACK_CHKMOVE`，再用 `0x08030F44(best_x, best_y)` 真正执行移动
          - `0x08030F44` 返回非零时，本 wrapper 返回 `0` 表示 move/contact family 已消费；
            无候选、仍在原格或 executor 返回零时返回 `0xFF`
          - 已验证的成功格差分：runtime-A 不变，battle global `0x02013500` 不变；
            runtime-B 仅写 selected record 的 `+0x0A/+0x0B` 坐标、`+0x16` readiness 与
            `+0x1A` action-ended 标志。`0x0802E7E4/0x0802F9A4` 生成的 route-score 与
            reverse-dir work 保留，`0x08030F44` 这条路径不执行 route-work cleanup。
      - `0x08026BA0(target)` = shared auto-strategy move-and-contact family
        - 输入 target 只能来自 caller 的 `0x0200EFBE` 或已明示 picker 返回；目标缺失/
          未物化时严格失败，不调用 nearest-enemy、hex-distance 目标替代或普通攻击 fallback。
        - exact 主顺序为：

```text
if 0x080266E8(): return 1

if selected is 発石車 and 0x08025968(target): return 1

relation = 0x0802CB60(selected, target)
if non-siege direct-move gate passes:
    if 0x08030F44(target_xy) != 0: return 1

if non-siege and relation <= 1:
    candidate = target
else:
    if 0x080255E8(): return 1      # MOVEFORHASHIGO2
    if 0x08025738(): return 1      # MOVEFORRAKUSEKI
    if 0x080254C4(): return 1      # MOVEFORHASHIGO
    if 0x0802583C(): return 1      # MOVEFORMONATK
    if 0x08026294(): return 1      # gate assault
    if 0x080266E8(): return 1
    candidate = 0x080248E4(current_selected)
    if candidate == 0xFFFF:
        0x08027B3C()
        return 1

if current_selected != 0x0200EFBC and 0x080267EC(): return 1

if !0x0803F000() and leadership(current_selected) > 0x45:
    if 0x08029784(current_selected, candidate, 0) > 1:
        0x08029BD4(current_selected, candidate)
        return 1

0x080408F4(opposite_side, 0, 0x020106A8)
if selected is 衝車 or 発石車: return 0

move_ctx = 0x0804D658(current_selected, 0)
if 0x08025BC0(candidate, move_ctx) == 0: return 1

0x08028CF0(current_selected, candidate)
return 1
```

        - 五条 precontact movement wrapper 及其 selector 已逐条闭合。共同候选底板为
          `0x081E3780[20*11]` 的 halfword 表；只扫描值为 `0` 的格，固定顺序为
          `y=0..10`、每行 `x=0..19`。这些 wrapper 的 direct caller 均只有
          `0x08026BA0`：
          - `0x08026CE6 -> 0x080255E8`
          - `0x08026D02 -> 0x08025738`
          - `0x08026D1E -> 0x080254C4`
          - `0x08026D3A -> 0x0802583C`
          - `0x08026BD6 -> 0x08025968`
        - `0x0802CEFC(origin_x, origin_y, out_x, out_y, callback)` 是
          `0x0802D2E4/0x0802D6A0` 共用的 closest-cell selector：
          - 初始 `best_score=0x00FF`，`out_x=out_y=0x00FF`
          - callback 经 `0x080CBB38` trampoline 调用；返回零即跳过候选
          - score 为 `0x0802CA2C(candidate, origin)` 六角距离
          - 严格更小才替换；相等时调用 `0x08071468(0x32)`，返回非零才替换
          - 无候选时保留 `FF/FF`，不消费 RNG；只有同分才消费 RNG
        - `0x0802D2E4` 把 callback 固定为 `0x0802D281`，候选必须同时满足：

```text
0x0803E028(x, y) == 0       # 0x0200F466 occupancy grid 为空
0x0803E8EC(x, y) == 0       # shared battle-cell bitmap 未置位
0x0803DEA8(x, y) != 0       # 当前地图语义下为门/接触格
```

        - `0x0802D488(origin_x, origin_y, out_x, out_y)` 是
          `MOVEFORHASHIGO` 的独立 min-score selector：
          - 初始最小值同样为 `0x00FF`，无候选保留 `FF/FF`
          - callback `0x0802D388` 要求当前 terrain-low 不在 `{0,0x0C,0x0D}`，并且
            从候选格按 direction `1` 调 `0x0803F7F0` 后返回 terrain `0x0C`
          - base score 为候选到 actor 的六角距离
          - `0x0802D3FC` 从候选 `(x,y)` 开始沿同列向 `y=1` 扫描，第一个满足
            `0x0805C68C(0x0200FA3C, occupant)!=0` 的单位会追加
            `floor(0x0805ACF8(occupant)/100)`；halfword 加法按 `u16` 保留
          - 严格更小替换；同分调用 `0x08071468(0x32)`，返回非零才替换
        - `0x0802D6A0` 把 shared closest selector 的 callback 固定为
          `0x0802D605`：
          - `y==0` 时，当前 terrain 为 `0x0F` 或 direction `4` 投影返回 `0x0F` 即接纳
          - `y!=0` 时，当前 terrain 为 `0x0F` 直接拒绝；否则只接纳 direction `4`
            投影返回 `0x0F` 的格
        - `0x0802D8A0(out_x_list, out_y_list)` 是落石移动格 collector：
          - `0x0803F000()==0` 时直接返回 `0`，不扫描、不消费 RNG
          - 否则按底板顺序收集 `0x0803DF44(x,y)!=0 && 0x0803E028(x,y)==0`
          - `0x0803DF44` 在这里就是 special-map raw marker `0x0B`；函数返回收集数
        - `0x0802D9BC(candidate_x, candidate_y, target_x, target_y, height_flag)`：
          - `distance = 0x0802CA2C(candidate, target)`
          - `height_flag==0` 时 score 为 distance
          - 非零时 score 为 `distance^2 + 0x0803F3A0(candidate,target)^2`；
            `0x0803F3A0` 是两格 `0x0803EDA0` 高度的绝对差
          - score 大于 `100` 返回 `0xFF`，否则返回低 byte
        - `0x0802DA78(terrain)` 只对 `{0,0x0A,0x0C,0x0D}` 返回非零。
          `0x0802DAB4(actor, target, out_x, out_y)` 的完整 route-work selector 为：

```text
target_tag = 0x0805C470(target)
if target_tag in {0x0A, 0x0F}:
    max_exclusive, min_exclusive, height_flag = 99, 9, 1
else:
    max_exclusive, min_exclusive, height_flag = 7, 2, 0

out_x = out_y = 0xFF
project_dir = 2 if 0x0803F050() != 0 else 6
found = 0

for candidate in 0x081E3780 zero cells, row-major:
    if 0x0802DA78(terrain(candidate)) != 0:
        route[candidate] = 0
        continue
    if 0x0803E028(candidate) != 0 or 0x0803E8EC(candidate) != 0:
        route[candidate] = 0
        continue

    score = 0x0802D9BC(candidate, target, height_flag)
    if not (min_exclusive < score < max_exclusive):
        route[candidate] = 0
        continue

    projected = 0x0803F7B8(candidate, project_dir)
    if projected.return_value == 0 or 0x0802DA78(terrain(projected)) != 0:
        route[candidate] = 0
        continue

    found = 1
    route[candidate] = 2 * score + rand(3)  # 覆盖旧 halfword，不是 OR

if found:
    # 第二次同顺序扫描，best 初始为 0；严格更大才替换，同值保留先出现者
    out_x, out_y = argmax(route[candidate])
```

        - 这里 `route` 是真实 `0x0200F03C[220]`。底板内被拒绝的格明确写零；接纳格
          每格严格消费一次 `rand(3)` 并覆盖为 `2*score+roll`；底板外的 halfword
          保留不变。actor 自己的当前格也经过 `0x0803E028`，若落在底板中会被写零，
          不得把 actor 从 occupancy 检查中排除。该 selector 自身不写 runtime-A、
          runtime-B、位置、readiness 或 battle global。
        - 五条 wrapper 的 exact gate / apply 桥为：
          - `0x080254C4(actor)`：要求 `0x0803F000()!=0`、`0x0805C6D0(actor)!=0`、
            当前 terrain 不在 `{0x0A,0x0F}`，从 actor 原坐标独立做 direction `1` 与
            `0x0803F050()!=0 ? 6 : 2` 两次 `0x0803F7F0`，两者均不得返回 `0x0F`；
            再用 actor 坐标调用 `0x0802D488`
          - `0x080255E8(actor)`：要求 `0x0803F000()!=0`、`0x0805BD48(actor)==0`、
            当前 terrain 为 `0x0A`；从原坐标独立做 direction `4` 与
            `0x0803F050()!=0 ? 5 : 3`，两者均不得返回 `0x0F`；再调用 `0x0802D6A0`
          - `0x08025738(actor)`：要求 `0x0803F000()!=0`、`0x0805BD48(actor)==0`、
            actor 当前格 `0x0803DF44==0` 且 terrain 为 `0x0A`，并要求
            `0x0804DB74(actor,0)` 返回非零；`0x0802D8A0` 返回零时原样失败，非零时
            只消费一次 `rand(count)` 选择收集数组中的格
          - `0x0802583C(actor)`：要求 `0x0803EEA8()!=0` 且
            `0x0805BD6C(actor)==0`。`0x0805BD6C` 是 `0x0805BD18` 的逻辑反值，
            因而这里接纳的是 materialized battle-side 非零，不是 side `0`；
            `0x0803F000()!=0` 时还要求 actor 为骑兵或衝車。随后调用 `0x0802D2E4`；
            衝車会把选中格按 `0x0803F050()!=0 ? 2 : 6` 再投影，最终 move cell 必须
            满足 `0x0803DEA8==0`。非衝車没有这次投影，而 selector 本身只会返回
            `0x0803DEA8!=0` 的格，因此会在最终检查原生失败，不得补救
          - `0x08025968(actor,target)`：先调用 `0x0802DAB4`；`FF/FF` 原样失败；
            再把选中候选按 `0x0803F050()!=0 ? 2 : 6` 投影，投影返回零时失败，
            最终投影格才传给移动 executor
        - 每条成功路径都先经 `0x08070924` 显示各自 preserved label，再调用同一个
          `0x08030F44(destination_x,destination_y)`，并把其低 halfword 作为 wrapper
          返回值。所有 gate、无候选、无 marker、无 capability、投影失败和 side 失败支
          都直接返回 `0`，不显示 label、不调用 `0x08030F44`、不换候选、不进入 wait
          fallback。除 `0x0802DAB4` 明示的 route-grid 改写外，wrapper 自己不拥有
          runtime/global apply；位置、readiness、action-ended 与随后保留的 route-work
          仍统一由已闭合的 `0x08030F44` movement tail 处理。
        - ROM 证据锁定：
          - 五条 wrapper body SHA-256 依次为
            `f196b53769b526bd75262c16d29a508684a47234c142302fbc58dbc59acf7836`、
            `d3243a73344b0790dacba6eb65d17cb60bb48cb0f9ae128d5980b921338d1c0e`、
            `4d9e365a62408e3fdca5187de8aeccf0388bac78ad96614f14907df8451b6d5f`、
            `f6240efe971f158c69b58ffd7d58c3e769f3b323325b07c53a08bab11dca01f7`、
            `4cddfc9bb7280e42eedd375c54d08ef4b30f70272fd80198cfcd88102610ff3f`
          - `0x0802CEFC..0x0802D028` SHA-256 =
            `52a85166c0c49dcec37d32c453e0c8c2700931d5216d66f29f21d51ff4aee067`
          - `0x0802D488..0x0802D604` SHA-256 =
            `b43420e30250c7866b46fc1641a25bb064e271202cdb0f169871fd228ec37a21`
          - `0x0802D8A0..0x0802D9BC` SHA-256 =
            `6ba68796bb1c843d90b3085b43682d6c0ea8456e799994d1a87474cff05f6288`
          - `0x0802DAB4..0x0802DF38` SHA-256 =
            `bdba2a8e67c29452c2fa7553fb1f1a34637ddf67541385b2ba2f072eb092b0f1`
          - callback literals 为 `0x0802D318 = 0x0802D281`、
            `0x0802D6D4 = 0x0802D605`；route literals `0x0802DC00/0x0802DF14`
            均为 `0x0200F03C`
          - 最小 Unicorn probe 直接执行 `0x0802DAB4`：底板只开放 blocked cell index
            `62=(2,3)` 与 accepted cell index `83=(3,4)`，route 初值均为 `0x1234`，
            scorer 固定返回 `10`、`rand(3)=2`；结果为 `62:0x1234->0`、
            `83:0x1234->22`、输出 `(3,4)`，score/RNG 各调用一次，直接证明写式为
            `2*score+roll` 及 occupied reject 的零写入
          - `battle_gameplay_audit.py` 的同组 focused fixture 固定了 sentinel、tie 两支、
            vertical troop score、`y=0` 特例、marker/capability、side 反值、occupied actor
            清零、height score、每格 RNG、route 覆盖和 pre-tail runtime/global 零写入。

        - non-siege direct-move gate 的确切来源是 `0x0803F000`、selected battle class、
          selected/target 当前格 terrain-low、target `0x0805BEA8` 与 `0x0200EFB0 <= 0x19`；
          `0x0805C470` 在这里仍是当前格 terrain-low getter，不是兵科。
        - 无弱目标不是“返回零给 ladder 再补救”，而是原生进入 `0x08027B3C` wait tail；
          siege 在重建 opposite candidate list 后明确返回 `0`，由 caller 继续原生 ladder。
        - `0x08025BC0 == 0` 表示只移动并消费本 wrapper；返回 `0xFF` 才进入
          `0x08028CF0` 普通接触攻击。命中、伤害、接触与击破转换发生在该正常攻击 apply
          及其既有下层，不在 `0x08025BC0` 中重复写入。
      - `0x08026944(flag)` = shared `ATACK_ENEMY_ISSEI / MOVE_TO_ATACK_CHKMOVE / ATACK_ENEMY_NORMAL` wrapper
        - 先经 `0x080248E4(current_selected)` 取 candidate；无 candidate 直返 `0`
        - `0x080248E4(officer)` 本体现在也可 exact 到：
          - `0x0200EFFA = officer`
          - `0x0200EFFC = get_runtimeB_12(officer)`
          - `0x0200EFFE = 1`
          - callback = `0x08023E35`
        - exact callback score core `0x08023E34(candidate)`：

```text
relation = 0x0802CB60(0x0200EFFA, candidate)
if relation > 0x0200EFFE:
    return 0

score = 0x080CBB6C(0x7724 - get_runtimeB_12(candidate), 500)
if 0x0805BEA8(candidate) != 0:
    score *= 5

return score
```

          - `0x080CBB6C` 使用 signed quotient、向零截断；callback 结果按 u16 交给
            `0x08023B54`。候选顺序来自预构造 `0x020106A8`，严格大于更新、同分首项胜出、
            零分不选。
          - **relation `<= 1` 内优先弱兵力且 `0x0805BEA8` 命中的 candidate argmax**
        - `flag != 0` 时先读 `0x0803F000()`；只有返回 `0`、
          `u8(0x0805B670(current_selected)) > 0x45` 且
          `u8(0x08029784(current_selected,candidate,0)) > 1`，才显示
          `ATACK_ENEMY_ISSEI` 并调用 `0x08029BD4(current_selected,candidate)`
        - helper count `<= 1` 时才按 `0x0803FF80(0x0200F450[2]) ^ 1` 调
          `0x080408F4(opposite_side,0,0x020106A8)` 重建候选表；special gate 非零、
          leadership `<= 0x45` 都不重建
        - 随后若第一次 `0x0805BB6C(current_selected) == 0`，调用
          `0x08025BC0(candidate, 0x0804D658(current_selected,0))`；返回 `0` 表示移动已消费，
          任意非零值进入共同 normal tail
        - common tail 再次调用 `0x0805BB6C`；siege 返回 `0`，否则显示
          `ATACK_ENEMY_NORMAL`、调用 `0x08028CF0(current_selected,candidate)` 并返回 `1`

      - `0x0802484C(officer)` = auto `SHOOT_ENEMY` target picker
        - ROM body `0x0802484C..0x08024898` SHA-256 =
          `326c77b86f92cef41a0740178d2eb69e4ea90278ef0d0dd662f40ef3c35cbfe7`；
          唯一 direct BL caller 是 `0x08026782`。
        - exact scratch write：
          - `0x0200EFFA = officer`
          - `0x0200EFFC = 500`
          - 先跑 `0x0804E200(officer)`
          - callback = `0x08023C55`
        - exact callback score core `0x08023C54(candidate)`：
          - body `0x08023C54..0x08023CC4` SHA-256 =
            `7f5c4d42b62b328574f3509533d3ad058375996934f11241f251ea9c729e6286`；
            没有 direct BL caller，只能由函数指针 `0x08023C55` 回调。

```text
(cx, cy) = get_unit_xy(candidate)
if 0x0803F560(cx, cy) == 0:
    return 0

troops = get_runtimeB_12(candidate)
if troops < 500:
    return 0

return troops
```

          - **shared ranged-cell prepass 之后，优先兵力最高且通过 `0x0803F560` spatial-fire gate 的 `SHOOT_ENEMY` target argmax；并且带 `500` 兵力 floor**
      - `0x08024898(officer)` = auto `TOUSEKI_ENEMY` target picker
        - ROM body `0x08024898..0x080248E4` SHA-256 =
          `765acc5b63a63cc564d4e7c1d44f69959ec3b4e39d4686b5cddeee60f2923bdb`；
          唯一 direct BL caller 是 `0x0802667A`。
        - exact scratch write：
          - `0x0200EFFA = officer`
          - `0x0200EFFC = 500`
          - 同样先跑 `0x0804E200(officer)`
          - callback = `0x08023CC5`
        - exact callback score core `0x08023CC4(candidate)`：
          - body `0x08023CC4..0x08023D2C` SHA-256 =
            `ba16e516fb3ba5028d59331194b3a8cbdeaf47f3395a1e304e01f43c41b073c0`；
            没有 direct BL caller，只能由函数指针 `0x08023CC5` 回调。

```text
(cx, cy) = get_unit_xy(candidate)
if 0x0803F560(cx, cy) == 0:
    return 0

return get_runtimeB_12(candidate) + 10
```

        - 也就是说：
            - **shared ranged-cell prepass 之后，按 `troops + 10` 做 argmax 的 auto `TOUSEKI_ENEMY` target picker；实际等价于偏向最高兵力的可轰击目标**
      - `0x08026638()` = shared auto `TOUSEKI_ENEMY` wrapper
        - body `0x08026638..0x080266E8` SHA-256 =
          `8b785f54b163101987366b9b7271f4cb9c03135fbe06a827b85793612a78d685`；
          唯一 direct BL caller 是 `0x08026700`。
        - direct string xref 现在已锁到：
          - `0x080266D8 -> 0x080D97C8 = TOUSEKI_ENEMY`
        - exact flow：

```text
selected = 0x0200FA3C
if 0x0805BB40(selected) == 0:
    return 0

if 0x0803EEA8() <= 0x1E:
    if 0x08026294() != 0:
        return 1

candidate = 0x08024898(selected)
if candidate == 0xFFFF:
    return 0

relation = 0x0802CB60(selected, candidate)
if 0x0802C560(selected, candidate, relation) == 0:
    return 0

show_label("TOUSEKI_ENEMY")
0x0802B620(selected, candidate)
return 1
```

        - 因而工程上最稳的读法是：
          - **发石车优先试 gate-assault；若未消费，再按 `0x08024898 -> 0x0802C560 -> 0x0802B620` 走 enemy catapult bombardment 的 shared auto wrapper**
        - `0x08026638` 不调用 `0x08071468`；发石伤害本体才依次消费 `rand(40)` 与
          cost `rand(3)`。`0x0802C560` 拒绝（包括海战）时返回 `0`，不 action-end、
          不伤害目标，也不改选普通攻击或移动。
      - `0x080266E8()` = shared auto ranged-attack wrapper over `TOUSEKI_ENEMY / SHOOT_ENEMY`
        - body `0x080266E8..0x080267EC` SHA-256 =
          `e8aa41b10ac1a6b096ee8c948d89405dda469a6db790181d66b2d4aed70bf95d`。
        - direct BL caller 完整集合：
          `0x080224D2/0x08022674/0x080228B4/0x0802295A/0x08022AD4/`
          `0x08026BAA/0x08026D60/0x08026F4C`。
        - direct string xref 现在已锁到：
          - `0x080267C4 -> 0x080D97E0 = SHOOT_ENEMY`
        - exact flow：

```text
selected = 0x0200FA3C

if 0x0805BB40(selected) != 0:
    return 0x08026638()

if !(0x0805BA90(selected) || 0x0805BABC(selected) || 0x0805BAE8(selected)):
    return 0

if 0x0805C470(selected) == 0x0F:
    return 0
if 0x08071468(30) != 0:     # 内部消费 rand(100)，roll < 30 时返回 1
    return 0

candidate = 0x0802484C(selected)
if candidate == 0xFFFF:
    return 0

show_label("SHOOT_ENEMY")
if 0x0802C31C(selected) != 0:
    0x0802A8F0(selected, candidate)
else:
    0x0802A538(selected, candidate)
return 1
```

        - 这里的 `0x0802C31C(selected)` 已可直接借用前面 top-level `index 3` 的 exact availability：
          - `0x0805B820(selected) != 0 && !0x0803F000() && battle_work[0x0D] not in {3,4}`
          - **shared auto ranged-attack consumer：`発石車` 走 `TOUSEKI_ENEMY`，`弩兵 / 強弩 / 連弩` 则在 `火矢 / 通常弩射` 之间分流**
        - 弩兵 RNG 的准确顺序：
          - `roll = rand(100)`；`roll < 30` 时 wrapper 立即返回 `0`，不执行
            `0x0804E200`，也不写 bitset。
          - `roll >= 30` 才构造 bitset/选目标；普通弩射随后为 `rand(40), rand(3)`，
            火矢随后为 `rand(40), rand(100), rand(3)`。
        - picker 返回 `0xFFFF` 时，`0x0804E200` 已完成的 28-byte bitset 写入保留；
          wrapper 返回 `0`，不写 runtime-A、不写 battle global、不清 route-work，且不调用
          `0x0805C194`。非零 apply 的伤害、target runtime-B `+0x12`、actor linked-root
          readiness/bit `0x80` action-end 与 cost 都由 `0x0802A538/0x0802A8F0/0x0802B620`
          各自拥有；wrapper 自身只拥有候选、显示标签和返回短路。
      - `0x08024934(officer)` = auto `CHARGE_ENEMY` target picker
        - 唯一 direct BL caller 是 `0x0802680E`；success tail 会打印 preserved internal
          label `CHARGE_ENEMY` 并落到 `0x0802975C`
        - exact scratch write：
          - `0x0200EFFA = officer`
          - `0x0200EFFC = get_runtimeB_12(officer)`
          - `0x0200EFFE = 1`
          - callback = `0x08023D2D`
        - 然后调用共享 `0x08023B54`，按 `0x020106A8` 既有候选顺序扫描；只有
          `score > best_score` 才替换，因此并列保留首项，全部为零时返回 `0xFFFF`；
          best score 写 `0x0200EFC8`，累计 score 饱和到 `0xEA60` 后写 `0x0200FA42`
        - exact callback score core `0x08023D2C(candidate)`：

```text
relation = 0x0802CB60(0x0200EFFA, candidate)
if relation > 1:
    return 0

if 0x0802C028(0x0200EFFA, candidate) == 0:
    return 0

lhs = 0x080288D4(
    0x0200FA3C,
    candidate,
    0x080284DC(0x0200FA3C, 0),
)
rhs = 0x080288D4(
    candidate,
    0x0200FA3C,
    0x080284DC(candidate, 0),
)

score = 0x08071278(lhs, rhs)

if 0x0805BEA8(candidate) != 0:
    score = (score * 3) >> 1

if score <= 0x31:
    return 0

return score
```

          - `0x08071278(lhs,rhs)` 为 `lhs==rhs==0 -> 50`，否则
            `clamp(floor(lhs*100/(lhs+rhs)),1,99)`；head-active 的 `3/2` 放大发生在
            ratio 之后，最终以 `u16` 返回
          - `0x08023D2C..0x08023E34` 共 `0x108` bytes，SHA-256 =
            `75b1cdd29449d8f5d541fa42d24500b5a1b5227c512f62342336b3fb47bceade`；
            它没有 direct BL caller，只由 `0x08024978` 的 callback pointer `0x08023D2D`
            进入；八个 BL 依序为：

```text
08023D40->0802CB60  08023D6E->0802C028
08023D94->080284DC  08023DA0->080288D4
08023DB8->080284DC  08023DC4->080288D4
08023DD8->08071278  08023DEA->0805BEA8
```

          - `0x08024934..0x08024984` 共 `0x50` bytes，SHA-256 =
            `2eedc7658c8d280245343ad53b33bf592fbb63cf9f02e4be37cdc7bb949b2a39`；
            两个 BL 是 `0x0802494C->0x0805ACF8`、
            `0x0802495E->0x08023B54`
          - 关键 literal 已固定为 scorer 的 `EFFA/EFFE/FA3C`，picker 的
            `EFFA/EFFC/EFFE/0x08023D2D`；focused fixture 覆盖 relation/availability
            拒绝、49/50 分界、head `3/2`、ratio 1/99 clamp、strict-first tie 和
            zero-no-select
          - **relation `<= 1` 且 direct-assault gate 已通过时，以 shared
            assault-ratio score 做 strict-first argmax 的 `突撃` target picker**
      - `0x080267EC()` = shared auto `CHARGE_ENEMY` wrapper
        - exact flow：

```text
if 0x0200EFB8 <= 0x07FF:
    return 0

candidate = 0x08024934(0x0200FA3C)
if candidate == 0xFFFF:
    return 0

consume = 0
move_ctx = 0x0804D658(0x0200FA3C, 0)

if move_ctx > 4:
    consume = 1
    goto apply

if move_ctx > 2:
    trait = u8(0x0805B4A4(0x0200FA3C))
    if 0x08071468(u8(12 * trait)) != 0:
        consume = 1
        goto apply

if u16(0x0200EFC8) > 0x45:
    consume = 1
    goto apply

if 0x0805C614(0x0200FA3C) != 0:
    consume = 1
    goto apply

if u8(0x0200EFB6) < u8(0x0200EFB7):
    round_value = u16(0x0200F450[0:2])
    threshold = u8(trunc_toward_zero((2 * (30 - round_value)) / 3))
    if u8(0x0200EFB6) < threshold:
        consume = 1

apply:
if consume != 0:
    show_label("CHARGE_ENEMY")
    0x0802975C(0x0200FA3C, candidate)

return consume
```

        - 各 gate 为 lazy short-circuit：`move_ctx<=2` 不调用 trait/RNG；`move_ctx` 为
          `3/4` 时即使 trait 为零仍调用一次 `0x08071468(0)`；任一 gate consume 后都不再
          读取后续 gate。回合阈值只在 `EFB6<EFB7` 时调用一次
          `0x080CBB6C`，其除法按有符号 trunc-toward-zero；不得改成 floor division
        - `0x080267EC..0x08026944` 共 `0x158` bytes，SHA-256 =
          `a69092a65d2beee8247025d5d4f681443fed75608b852c35b05bff1eff6df906`；
          八个 BL 依序为：

```text
0802680E->08024934  0802683C->0804D658
08026866->0805B4A4  0802687E->08071468
080268B2->0805C614  080268EA->080CBB6C
0802690C->08070924  0802691A->0802975C
```

        - 六个 direct BL caller 为 `0x08022658`、`0x080226C4`、`0x08022986`、
          `0x08022B00`、`0x08026DB0`、`0x08026F90`；关键 literal 固定
          `EFB8/0x07FF/FA3C/0xFFFF/EFC8/EFB6/EFB7/F450/0x080D97F8`
        - `EFB8<=0x07FF` 在 picker 前返回，零 RNG、零 scratch/runtime 写；进入 picker 后，
          `EFFA/EFFC/EFFE/EFC8/FA42` 由 picker family 写入，即使后续 consume gate 全失败
          也不撤销。wrapper 本身不直接写 runtime-A、runtime-B、battle global 或
          route-work
        - consume 时 wrapper 只负责标签与参数桥；伤害、命中后的双方 runtime-B
          `+0x12`、行动者 linked-root readiness `+0x16`、`+0x1A bit 0x80`、cost、
          稀有受伤、追击位移、击破和 action-end 均由已有 `0x0802975C` apply family
          拥有。focused live apply 证明 wrapper 不写 runtime-A，route-work 保持；
          位置是否变化只由下层追击 placement/RNG 决定
        - 玩家/手动 `突撃` 的候选展示不执行 `0x08023D2C`，且 apply shell 缺显式
          target 时原样返回 `explicit_assault_target_required`；不会借用 COM argmax
          生成默认目标，也不消耗 RNG
        - 因而工程上最稳的读法是：
          - **shared auto `突撃` consume wrapper over `0x08024934`，按严格短路顺序叠
            move-context / best-score / fire-state / 双 pressure-byte + round gates，最后复用
            `0x0802975C` apply tail**
      - `0x08024984(officer)` = auto-strategy duel-target root picker
        - direct caller 现已至少确认：
          - `0x08026AF6`；success tail 会打印 preserved internal label `FIGHT_ENEMY` 并落到 `0x0802B3B8`
        - exact scratch write：
          - `0x0200EFFA = officer`
          - `0x0200EFFC = 0x08006AF4(officer)`
        - exact pre-callback rejects：

```text
if 0x0200EFB0 <= 0x77 and 0x0200EFFC <= 0x4F:
    return 0xFFFF

if 0x0200EFFC < (0x50 - (0x0805B4A4(officer) << 3)):
    return 0xFFFF

0x0200EFFE = 0x0805B180(officer)
if 0x0200EFFE <= 0x55:
    return 0xFFFF
```

        - callback = `0x08023EC5`
        - `0x08023B54(0x08023EC5)` 若回 `0xFFFF` 则直返 `0xFFFF`
        - 否则 return `0x0805A6B8(candidate)`，也就是把 chosen officer 归一化到 linked-root head
      - `0x08023EC4(candidate)` = exact duel-target suitability scorer under `0x08024984`

```text
relation = 0x0802CB60(0x0200EFFA, candidate)
if 0x0802C500(0x0200EFFA, candidate, relation) == 0:
    return 0

unit_count = 0x08040BC0(candidate, 0)
if (0x0805BEA8(candidate) != 0 or 0x0805C0DC(0x0805A6B8(candidate)) != 0) and unit_count == 1:
    return 0

if unit_count == 1 and rand(0x46) != 0:
    return 0

if get_runtimeB_12(0x0805A6B8(candidate)) < 0x0200EFB8:
    return 0

if 0x0805B380(candidate) > (0x0805B420(0x0200EFFA) + rand(10)):
    return 0

score = 0x0802AA98(0x0200EFFA, candidate)

if 0x0200EFB0 <= 0x77:
    if !(0x1193 < score and score <= 0x16A8):
        return 0
elif 0x0200EFB0 <= 0x95:
    if !(0x1193 < score and score <= 0x1964):
        return 0
else:
    if !(0x0F9F < score and score <= 0x1964):
        return 0

return score
```

        - 其中 `0x0802AA98(actor, candidate)` 不是属性差绝对值，也不是可调权重；
          它把 target 放在 `0x08071278` 的 lhs、actor 放在 rhs，exact 为：

```text
target_wait = u8(0x0805B0D8(candidate))
actor_wait = u8(0x0805B0D8(actor))
wait_ratio = u8(0x08071278(target_wait, actor_wait))

target_martial = u8(0x0805B380(candidate))
actor_martial = u8(0x0805B380(actor))
martial_ratio = u8(0x08071278(target_martial, actor_martial))

return u16(wait_ratio * wait_ratio + martial_ratio * 160)
```

          - `0x08071278(lhs, rhs)` 仍是 `lhs==rhs==0 -> 50`，否则
            `clamp(floor(lhs*100/(lhs+rhs)), 1, 99)`；因此这里比较的是两组比例，
            不是差值
          - `0x0802AA98..0x0802AB38` 共 `0xA0` bytes，SHA-256 =
            `9c7acb25e90ff8ecce5bfac9673665b33c08eb21f22d20a652179f97f6d245fe`
          - 六个 BL 依序为：

```text
0802AAB2->0805B0D8  0802AAC0->0805B0D8  0802AACA->08071278
0802AADE->0805B380  0802AAEC->0805B380  0802AAF6->08071278
```

          - 唯一 direct BL caller 是 `0x08023FD6`

          - **`一騎討ち` gate 通过后的 duel-target suitability scorer；按 unit-size / troop / effective-martial / `0x0802AA98` score band 过滤 candidate，并返回非零 score 供 `0x08023B54` 做 argmax**
      - `0x08026A84()` = shared auto `FIGHT_ENEMY` wrapper
        - exact flow：

```text
if 0x0200EFB8 > 0x1D4C:
    return 0

selected = 0x0200FA3C
if 0x08008F4C(selected) != 0 or 0x08008F24(selected) != 0:
    return 0

if !(0x0200EFB0 > 0x63 and 0x0200EFBA <= 0x32):
    return 0

candidate = 0x08024984(selected)
if candidate == 0xFFFF:
    return 0

relation = 0x0802CB60(selected, candidate)
if 0x0802C500(selected, candidate, relation) == 0:
    return 0

if relation != 1 and rand(0x41) != 0 and 0x0805BD48(selected) != 0:
    return 0

show_label("FIGHT_ENEMY")
0x0802B3B8(selected, candidate)
return 1
```

        - 因而工程上最稳的读法是：
          - **shared auto `一騎討ち` consume wrapper over `0x08024984`，再叠 relation / RNG / side gate**
        - 固定 ROM 证据：
          - `0x08023EC4..0x08024054` 共 `0x190` bytes，SHA-256 =
            `0f25b417c4f93b44320cd7a728eb22309d577dcab343f18866f4818203946df3`
          - scorer 的十三个 BL 依序为：

```text
08023EDA->0802CB60  08023EEE->0802C500  08023F0C->08040BC0
08023F1A->0805BEA8  08023F2C->0805A6B8  08023F36->0805C0DC
08023F5A->08071468  08023F70->0805A6B8  08023F7A->0805ACF8
08023F9A->0805B380  08023FA8->0805B420  08023FB0->08071500
08023FD6->0802AA98
```

          - `0x08023EC4` 没有 direct BL caller；`0x08024A44 = 0x08023EC5`
            作为 callback pointer 交给 `0x08023B54`
          - `0x08024984..0x08024A5C` 共 `0xD8` bytes，SHA-256 =
            `c242313578c58f7ddae69373fadfca046745776d1daeef98cca8ec541c6cdad4`
          - picker 的五个 BL 依序为：

```text
0802499C->08006AF4  080249D2->0805B4A4  08024A02->0805B180
08024A20->08023B54  08024A36->0805A6B8
```

          - picker 唯一 direct BL caller 是 `0x08026AF6`
          - `0x08026A84..0x08026BA0` 共 `0x11C` bytes，SHA-256 =
            `c93fa601c6acf2d3a7dac27733e42545716776190f61e907db64267479795a8d`
          - wrapper 的九个 BL 依序为：

```text
08026AA6->08008F4C  08026AB8->08008F24  08026AF6->08024984
08026B20->0802CB60  08026B34->0802C500  08026B4A->08071468
08026B5C->0805BD48  08026B74->08070924  08026B82->0802B3B8
```

          - wrapper 的全部 direct BL caller 是 `0x08022666`、`0x080228C2`、
            `0x08022978`、`0x08022AF2`
          - scratch、threshold、callback、label 和 `0xFFFF` literal 已由
            `battle_gameplay_audit.py` 逐 word 固定；其中 label pointer 是
            `0x08026B8C = 0x080D9860`
        - Python 可执行边界：
          - 玩家 `gba_battle_duel_targets` 只枚举 `0x0802C500` 允许的显式目标，
            不调用 auto scorer、不消耗 RNG，也不在缺少 target 时自行 argmax
          - COM 路径由 `_battle_ai_duel_target_picker_08024984` 写出
            `EFFA/EFFC/EFFE` trace，按 `0x020106A8` 原顺序调用 exact
            `0x08023EC4`；`0x08023B54` 仍按 strict `>` 保留第一个最大值
          - `0x08023EC4` 只在单将路径调用 `chance(0x46)`，通过该门和兵力门后才
            调 `rand(10)`；wrapper 只在 `relation != 1` 调 `chance(0x41)`，且仅当
            该 chance 非零时才读 `0x0805BD48`
          - `0x0802B3B8 -> 0x0802AFBC` 的 UI 接受/拒绝结果不从玩法状态推断；
            成功进入 handler 前必须由
            `BattleState.next_ai_duel_handler_call_0802b3b8` 显式提供
            `duel_challenge_accepted_0802afbc`，使用一次后清空
          - 挑战被拒绝时 wrapper 仍返回 `1`、记录一次 duel action，但不调用 duel
            resolver，runtime-A/B、battle global、init-work、位置、朝向、兵力和
            route-work 均不变；接受后的写入归属于 `0x0802B3B8` 下层，不伪装成
            wrapper direct write
          - focused matrix 覆盖 scorer 的 availability、单将 flag、`0x46` RNG、兵力、
            武力+`rand(10)`、三段 score band，picker 的三个 prefilter/no-score/root
            normalize，以及 wrapper 的全部 gate、非相邻 chance/side 短路、显式
            challenge 输入和拒绝 challenge 的真实 state diff
      - `0x08026EC4(officer)` = shared friend-side mirrored `MVDEF_FRIEND_*` wrapper
        - exact flow：

```text
candidate = 0x08024ACC(0x0200EFBC)
if candidate != 0xFFFF:
    return 0x08026BA0(candidate)

(x, y) = get_unit_xy(officer)
if 0x08030F44(x, y) != 0:
    show_label("MVDEF_FRIEND_CHKMOVE")
    return 1

if 0x08026294() != 0:
    return 1

if 0x080266E8() != 0:
    return 1

candidate = 0x080248E4(0x0200FA3C)
if candidate == 0xFFFF:
    show_label("MVDEF_FRIEND_WAIT_CHANCE")
    0x08027B3C()
    return 1

if 0x080267EC() != 0:
    return 1

if !0x0803F000() and 0x0805B670(0x0200FA3C) > 0x45:
    if 0x08029784(0x0200FA3C, candidate, 0) > 1:
        show_label("MVDEF_FRIENDISSEI")
        0x08029BD4(0x0200FA3C, candidate)
        return 1

side = 0x0803FF80(0x0200F450[2]) ^ 1
0x080408F4(side, 0, 0x020106A8)

if 0x0805BB6C(0x0200FA3C) != 0:
    return 0

move_ctx = 0x0804D658(0x0200FA3C, 0)
if 0x08025BC0(candidate, move_ctx) == 0:
    return 1

show_label("MVDEF_FRIENDNORMAL")
0x08028CF0(0x0200FA3C, candidate)
return 1
```

        - 因而工程上最稳的读法是：
          - **shared friend-side mirrored wrapper over `move-to-friend / gate-attack / misc tactical family / charge / cooperative assault / normal contact`**
        - ROM/调用链证据：
          - 完整 body 为 `0x08026EC4..0x0802709C`，长度 `0x1D8`，SHA-256
            `4585080e2edfebbbd2791df3d2195b4d045af99b48a3bb5483fe9d692c3afd97`。
          - 六个 direct caller 为 `0x080225DC/0x08022708/0x0802275C/0x080227C2/`
            `0x08022928/0x08022AB4`；每处 `BL` 前均为 `ldr -> ldrh -> adds r0`，相应
            literal 位于 `0x080225F4/0x08022720/0x0802276C/0x080227D0/`
            `0x08022948/0x08022AD0`，值全部是 `0x0200EFBC`。
          - body 内 24 个 BL 的顺序已经固定：`0x08024ACC -> 0x08026BA0 ->`
            `0x0805A738/0x0805A75C -> 0x08030F44 -> 0x08070924 -> 0x08026294 ->`
            `0x080266E8 -> 0x080248E4 -> 0x08070924/0x08027B3C -> 0x080267EC ->`
            `0x0803F000/0x0805B670/0x08029784/0x08070924/0x08029BD4 ->`
            `0x0803FF80/0x080408F4/0x0805BB6C/0x0804D658/0x08025BC0 ->`
            `0x08070924/0x08028CF0`。
        - 参数和状态语义：
          - 唯一显式参数是当前侧主将 `0x0200EFBC`；它只用于 `0x08024ACC` 的友军相对
            压力探测和 `0x0805A738/0x0805A75C` 的 move-to-friend 坐标。
          - 实际行动者始终是全局 selected `0x0200FA3C`；gate/ranged/weak/charge/
            cooperative、candidate rebuild、`0x08025BC0` 和 `0x08028CF0` 都对它执行。
          - `0x08024ACC` 有候选时把该候选直接传给 `0x08026BA0`，并无条件返回下层
            u16 返回值；`0x08026BA0 == 0` 时也不会继续 move-to-friend。这由
            `0x08026EE4..0x08026EF4` 的 `ldrh -> bl -> lsls/lsrs -> b epilogue` 固定。
            本路径只执行 raw `0x08024ACC` selector；势力首将判定 `0x08009040` 和压力
            翻倍属于 `0x08022B60` 调用者，不得并入本 wrapper。
            move-to-friend、gate、ranged、wait、charge、cooperative、move-selector consume
            和 normal-contact 成功均返回 `1`。重建 `0x020106A8` 后若 selected 是冲车或
            投石车，`0x0805BB6C != 0` 原样返回 `0`；不得补普通攻击。
          - `0x08025BC0 == 0` 表示移动已经消费，wrapper 返回 `1`；非零才显示
            `MVDEF_FRIENDNORMAL` 并调用 `0x08028CF0`。
        - 当前实现/验证：
          - Python 已由 `_try_battle_ai_friend_mirrored_08026ec4` 执行上述双角色控制流，
            不再连接 `寝返` command shell。
          - focused branch matrix 覆盖 pressure-contact 成功/返回零、move-to-friend、gate、
            ranged、no-target wait、charge、cooperative、move consume、normal contact 和
            siege return-zero。真实 no-target 分支只把 selected linked-root 的 runtime-B `+0x16`
            从 `7` 写为 `0`；runtime-A、global、route-work 和 RNG 不变。
          - wrapper 本身不另做 unit action-end；动作由消费它的下层 apply/wait 写入，外层
            `0x08023562` action-end tail 仍负责 unit/turn 结束。
      - `0x0802709C(mode)` = shared auto `火計` placement wrapper
        - exact flow：

```text
selected = 0x0200FA3C
if 0x08054B10(selected) == 0:
    return 0

if mode != 0:
    if 0x0200EFB8 > 0x57E3:
        return 0
else:
    if 0x0200EFB8 > 0x2BF1:
        return 0

intel = max_effective_int_on_unit(selected)
if mode == 0:
    threshold = u8(0x46 - 0x0200F450[0])
    if intel < threshold:
        return 0
else:
    if intel <= 0x59:
        return 0

if 0x0200F450[4] == 2:
    dir_seed = 0
    0x08023A4C()
else:
    dir_seed = 0x0200F450[3] + 1

target = 0x08024EC8(selected)
if target != 0xFFFF:
    (tx, ty) = get_unit_xy(target)
    dir_accept_count = 6 if (get_runtimeB_12(target) >> 1) > 0x0200EFB8 else 3
    wanted_dir = 0x0803F8D0(selected, target)
    dir_list = 0x0200EFD0 + dir_seed * 6

    for i in range(dir_accept_count):
        if dir_list[i] != wanted_dir:
            continue
        if 0x08054CFC(selected, tx, ty) == 0:
            continue
        show_label("FIRE_TRICK_FORUNIT")
        0x08054F10(selected, tx, ty)
        return 1

if mode != 0 or 0x0200EFB0 <= 0xC8:
    return 0

(mid_x, mid_y) = get_unit_xy(selected)
if 0x0803F7B8(&mid_x, &mid_y, dir_seed) == 0:
    return 0
if 0x0803E028(mid_x, mid_y) != 0:
    return 0

(probe_x, probe_y) = (mid_x, mid_y)
if 0x0803F7B8(&probe_x, &probe_y, dir_seed) == 0:
    return 0

occupant = 0x0803DF98(probe_x, probe_y)
if occupant == 0xFFFF:
    return 0
if 0x0805BD18(occupant) == 0x0805BD18(selected):
    return 0
if 0x08054CFC(selected, mid_x, mid_y) == 0:
    return 0

show_label("FIRE_TRICK_FORNOUNIT")
0x08054F10(selected, mid_x, mid_y)
return 1
```

        - 因而工程上最稳的读法是：
          - **shared auto `火計` wrapper over direct target-cell burn and front-of-enemy empty-cell fallback burn**
          - mode-0 intelligence 与 threshold 相等时通过；不得把原生 `<` 改成 `<=`
          - target 只来自预建 `0x020106A8 -> 0x08023B54`，严格 `>` 更新、同分首项、
            零分不选；无 target 或方向/cell/fallback gate 失败时原样返回 `0`
          - direct/fallback 成功均进入玩家路径共用的 `0x08054F10` apply；wrapper 本身
            不额外清 route-work，也不在 lower apply 拒绝时发明替代目标
      - `0x08026294()` = shared gate-attack wrapper over `ATACK_GATEHASSEKI / ATACK_GATESHOUSYA / ATACK_GATE`
        - direct callers 已确认有：
          - `0x08026664`
          - `0x08026D50`
          - `0x08026F3C`
        - exact flow：

```text
current_side = 0x0803FF80(0x0200F450[2])
if current_side == 0:
    return 0

gate_state = 0x0803EEA8()
if gate_state == 0:
    return 0

(ax, ay) = 0x0805A780(0x0200FA3C)
if 0x0805BB6C(0x0200FA3C) != 0:
    proj_dir = 0x0803F050() != 0 ? 2 : 6
    0x0803F7F0(&ax, &ay, proj_dir)

0x0802D350(ax, ay, &gate_x, &gate_y)
if gate_x == 0:
    return 0

if 0x0805BB40(0x0200FA3C) != 0 and 0x0802BDB4(0x0200FA3C, gate_x, gate_y) != 0:
    show_label("ATACK_GATEHASSEKI")
    0x0802BB14(0x0200FA3C, gate_x, gate_y)
    return 1

if 0x0805BB14(0x0200FA3C) != 0 and 0x0802BDB4(0x0200FA3C, gate_x, gate_y) != 0:
    show_label("ATACK_GATESHOUSYA")
    0x0802BB14(0x0200FA3C, gate_x, gate_y)
    return 1

if 0x0803DEA8(ax, ay) == 0:
    return 0

if 0x0805BA64(0x0200FA3C) == 0:
    if gate_state > 0x13 and 0x0803F000() != 0:
        return 0

if 0x0802CA2C(ax, ay, gate_x, gate_y) != 1:
    return 0
if 0x0802BDB4(0x0200FA3C, gate_x, gate_y) == 0:
    return 0

        show_label("ATACK_GATE")
        0x0802BB14(0x0200FA3C, gate_x, gate_y)
        return 1
```

          - **从 actor 当前（或 siege projected）cell 反解同侧 gate cell**

```text
if 0x0803F000() != 0:
    return 0x0200F960[y * 20 + x] == 0x0A

if 0x0803EFBC() == 0:
    return 0
if 0x0804D92C(x, y) == 0:
    return 0
return 0x0803EDA0(x, y) == 1
```

          - 也就是：
            - 非海戦时，它直接看 raw battle-map tag `0x0A`
            - 海戦 special gate-map 时，则切到 `0x0804D92C / 0x0803EDA0` 那组专用 gate-contact 判定
        - `0x0802BDB4(actor, gate_x, gate_y)` 的 exact predicate 现也能固定成：

```text
if 0x0805BD6C(actor) != 0:
    return 0
if 0x0803ED08(gate_x, gate_y, 0x0D) == 0:
    return 0
if 0x0803EEA8() == 0:
    return 0
if 0x0805C470(actor) == 0x0F:
    return 0

if actor is 発石車:
    (ax, ay) = 0x0805A780(actor)
    d0 = hex_distance(ax, ay, gate_x, gate_y)
    d1 = 0x0803F3A0(ax, ay, gate_x, gate_y)
    score = d0 * d0 + d1 * d1
    return (0x18 < score <= 0x34)

(ax, ay) = 0x0805A780(actor)

if actor is 衝車:
    proj_mode = 2 if 0x0803F050() != 0 else 6
    (ax, ay) = 0x0803F7F0((ax, ay), proj_mode)

return hex_distance(ax, ay, gate_x, gate_y) == 1
```

          - `0x0803F050` 在 current-city-work `+0x10 != 0` 时固定返回零；否则用
            `index = (raw[0x0C] >> 3) & 0x1F` 和 mask
            `0x80 >> (raw[0x0C] & 7)` 查询 `0x0827E138`。当前 ROM 表为
            `(00D7,0040,00D8,0057,002D,0020,0,0,1,1,0,FFFF,FFFF,0,1,2)`
          - ordinary damage 使用的 `0x0803EFBC` 只在 current-city-work
            `+0x10 != 0` 且 `0x16 <= raw[0x0C] <= 0x1C` 时返回非零

          - `0x0805BD6C(actor) != 0` 对应 `0x0805BD18(actor) == 0`，在入口直接拒绝
          - 因而 gate assault 只会从 `0x0805BD18(actor) != 0` 的那一侧成立
        - `0x0802BB14(actor, gate_x, gate_y)` 的 exact apply 现已可直接写成：

```text
power = 0x080284DC(actor, 1) & 0xFFFF

if actor is 発石車 or actor is 衝車:
    gate_state = 0x0803EEA8()
    gate_term = (gate_state * 200) & 0xFFFF
    summed = (power + gate_term) & 0xFFFF
    seed = floor(power * summed / 100) & 0xFFFF
    divisor = 8 if actor is 発石車 else 4
    damage = 2 * (floor(seed / divisor) + 0x08071500(2) + 1) & 0xFFFF
else:
    if 0x0803EFBC() == 0:
        damage = floor(power / 3000) + 0x08071500(3) + 1
    else:
        damage = floor(power / 2000) + 0x08071500(3) + 2

if actor is 発石車:
    0x0802B464(actor, gate_x, gate_y)
elif actor is 衝車:
    0x0802B750(actor)
else:
    0x0803BA50(get_unit_x(actor), get_unit_y(actor), gate_x, gate_y)

shown = min(damage, 0x0803EEA8()) * 100
0x08037330(gate_x, gate_y, shown, 0)

0x0803EEF8(damage)
0x08037330(gate_x, gate_y, 0x0803EEA8(), 1)

0x0805C194(actor, 0x0805B044(actor))
0x0805B88C(actor, 0x08071500(3) + 1)

if 0x0803EEA8() == 0:
    0x0802B8C4()
    0x080B156C("門が開きました")
    0x0802B800()
    0x0802B858()
```

          - damage 之后固定再调用一次 `0x08071500(3) + 1` 写 actor 的 linked-unit
            cost，因此成功 apply 的 RNG upper 顺序严格为 siege `(2, 3)`、ordinary
            `(3, 3)`；predicate reject 为零次 RNG
          - `0x0803EEF8(damage)` 对 current-city-work `+0x11` 做减法并饱和到零；
            presenter 第一笔显示 `min(damage, old_gate) * 100`，第二笔显示剩余门值
          - `0x0805C194(actor, 0x0805B044(actor))` 清 linked-root readiness 并置
            action-ended；apply 不改 runtime-A、battle global、route-work、位置或朝向
          - 门值归零后，`0x0802B800` 只处理 mode `3` ring 的 linked root：活单位
            `runtime-B +0x15 += 15` 并 cap `100`；`0x0802B858` 只处理 mode `0` ring
            的 linked root：减去原值 `>> 1`，所以保留向上取整的一半。两条 tail
            要求 battle-class/runtime-flags 和 mode-next mirrors 一致；分叉或断链直接
            报错，不改按单位列表顺序遍历

          - **selected-unit clicked gate-cell gate-assault wrapper**
          - exact flow：

```text
selected = 0x0200FA3C
if 0x0802BDB4(selected, gate_x, gate_y) == 0:
    return 0

0x0802BB14(selected, gate_x, gate_y)
return 1
```

          - 因而 `0x0804BD8C` empty-cell path 里那条 `terrain_lo == 0x0D -> 0x0802BF6C(x, y)`，实际就是：
            - **若当前 selected 能对点击到的 gate cell 发起 gate assault，则立即 apply 并返回 success**

          - ROM 固定证据：
            - `0x0802BF6C..0x0802BFC4` SHA-256 =
              `123fb7dfed392867ae0bc64e5ce91fad95bfb0c304a02fd7c3662adcb104ae7a`
            - `0x0802BDB4..0x0802BF6C` SHA-256 =
              `be6458f453f8ea039a7cac0dfee6a5639129296d04de0584294397ba0a09533b`
            - `0x0802BB14..0x0802BDB4` SHA-256 =
              `f5be0a552bbe6a6534760ade4fb0d61bed3c8641f1270d6ebb62f1efc3faa757`
            - 开门三段 `0x0802B800..0x0802B858`、`0x0802B858..0x0802B8C4`、
              `0x0802B8C4..0x0802BB14` 的 SHA-256 分别为
              `8b6fb957f38425afc0fbfa7a314425b4d6df731f75631430b80660a40d902e9b`、
              `fb3b47b9aac17452b8e494dec7e8db48546a012565e4c597115556ba7195bb63`、
              `eb68e603e01461728724a3a1cedf7bd35d303fe48f948a8e9e69254b7e8ecefa`
            - BF6C 的两个 BL 是 `0x0802BF8A->0x0802BDB4`、
              `0x0802BFAE->0x0802BB14`；全 ROM direct caller 只有 `0x0804BF94`
            - BDB4 的 direct caller 为 `0x0802633C`、`0x08026390`、`0x08026430`、
              `0x0802BF8A`、`0x0803C5A0`；BB14 的 direct caller 为
              `0x0802635C`、`0x080263B0`、`0x08026450`、`0x0802BFAE`
          - Python `gba_battle_gate_cell_assault_0802bf6c` 已接入 BD8C executable
            gate path：side `0`、非 `0x0D`、门值零、actor raw tag `0x0F`、范围失败
            均原样返回 `0`，不攻击、不耗 RNG、不写 raw state；成功返回 `1` 并执行
            BB14。focused fixture 覆盖 ordinary normal/special-map 两套公式、冲车
            `0x0803F050` 投影、发石车严格平方范围、门值归零两条 mode tail，以及
            runtime-A/B、battle global、current-city-work、route-work、位置与朝向差分

          - **full gate-assault predicate/apply family with exact damage branches**
          - **auto-strategy siege-gate assault wrapper with three preserved-label variants**
  - `0x08022E78()`：
    - 现在已能 exact 到 `0x080311A4` 的 auto-strategy fire/effect branch：

```text
if 0x0805C614(selected) == 0:
    return 0

if 0x0803EF78() != 0:
    0x080311A4()
    return 1

if 0x080260CC() != 0xFF:
    return 1

if current_side <= 1:
    return 0x0802646C()
return 0
```

    - 因而 `0x080311A4` 现在不只是在 player-side top-level menu 里出现，也明确进入了 auto/delegated strategy 选择链
    - `0x0802646C()`：
      - preserved internal ASCII label：
        - `0x0802648E / 0x08026506 / 0x08026548 -> 0x080D9790 = RUN_AWAY`
      - exact flow：

```python
mode = 0x0200F450[2]

if 0x0803F000() == 0 and mode == 0:
    show_label("RUN_AWAY")
    0x08057008()
    return 1

if 0x0805CAA8(current_selected) != 0:
    show_label("RUN_AWAY")
    if current_selected == 0x0200EFBC:
        0x08058E88(mode)
    else:
        0x0805815C(current_selected)
    return 1

if current_selected == 0x0200EFBC:
    return 0
if mode != 0:
    return 0
if 0x0803F000() == 0:
    return 0

threshold = 0x08006AF4(current_selected)
0x08071238(&threshold, 0x5A)
if rand(threshold) == 0:
    return 0

show_label("RUN_AWAY")
0x0805C194(current_selected, 0x0805B044(current_selected))
0x0805ECA4(current_selected, 0)
return 1
```

        - **exact auto-strategy `RUN_AWAY` wrapper over immediate naval retreat / shared retreat-tail / self-retreat**
      - `0x0805CAA8(current_selected)` exact 到 retreat-destination predicate：

```python
tmp_city_list = 0x080AC36C(0x80, 0x0200F450[7])
idx = 0
while tmp_city_list[idx] != 0xFF:
    city = tmp_city_list[idx]
    if 0x080AA7C8(city) != 0:          # 0x080A8960(city) == 0xFF
        return 1
    if 0x080A8960(city) == 0x08006F48(current_selected):
        return 1
    idx += 1
return 0
```

        - Python runtime uses the already materialized current battle city and
          its adjacent city chain for the `0x80` city-list shell, preserving the
          native owner-force / neutral-force tests and recording the scan trace.
  - `0x080260CC()`：
    - ROM 静态边界：
      - `0x080260CC..0x08026294`，共 `0x1C8` bytes，SHA-256
        `74ed2ef6c8575010a7b2bfe2aaaf07db36073bc2e7a9ac3ec057727bf23d8c6c`
      - 全 ROM 唯一 direct caller 是 `0x08022EAE`
      - 14 个 BL 依次为：
        `0x08023A4C`、`0x0805B044`、`0x0805A780`、`0x0803F7B8`、
        `0x0803E8EC`、`0x0803E028`、`0x0803EC88`、`0x0805BA64`、
        `0x0805C6D0`、`0x0802E2A4`、`0x0805A780`、`0x0803F7B8`、
        `0x08030F44`、`0x08026944`
      - literal 固定读取 `0x0200F450`、`0x0200EFD0/0x0200EFD6` 和 selected
        `0x0200FA3C`；函数没有显式参数
    - exact selector/apply：
      - `battle_work[4] == 2` 时先跑 `0x08023A4C()`，使用随机化 row 0；否则要求
        `battle_work[3]` 为 `0..5`，使用 row `1..6`
      - 入口先以 `0x0805B044(selected)` 读取 linked-root readiness 低字节，并保持为
        本次扫描与无候选返回值；函数不刷新或补足 readiness
      - 严格扫描方向 row 的全部六项，即使已经找到首个通过项也继续执行后续 gate；只有
        第一个通过项会保存为最终方向
      - 每项重新经 `0x0805A780` 读取当前 XY，然后依次要求：
        - `0x0803F7B8(x, y, move_code) != 0`
        - `0x0803E8EC(x, y) == 0`
        - `0x0803E028(x, y) == 0`
        - terrain type `5` 时 `0x0805BA64(selected) == 0`
        - terrain type `0x0F` 时 `0x0805C6D0(selected) != 0`
        - `0x0802E2A4(x, y) <= entry_readiness_u8`
      - 不存在独立的 `cost == 0xFF` reject；当 readiness 也是 `0xFF` 时，成本
        `0xFF` 仍通过比较
      - 六项均失败时，返回 **入口 readiness 低字节**，不是合成 `0xFF`。caller
        `0x08022E78` 截成 u8 后以 `ret != 0xFF` 判定已消费；因此无候选/readiness `7`
        会终止 precheck，只有无候选/readiness `0xFF` 才继续 `0x0802646C`
      - 有候选时重新读取 XY、再次投影并调用 `0x08030F44(target_x,target_y)`；executor
        返回零时追加调用 `0x08026944(0)`，随后无论两个下层结果如何都返回 `0`
    - shared attack wrapper `0x08026944(flag)` 已在声明范围内闭合：
      - `0x08026944..0x08026A84` 共 `0x140` bytes，SHA-256
        `6c8e7c25d4cd950e487b784771b17052b13819a499c7c127a9eba9d470585815`
      - 四个 direct caller 为 `0x0802254A/0x08022684/0x08022B10/0x08026276`
      - 14 个 BL call site/target 依次为：
        `0x08026954 -> 0x080248E4`、`0x08026978 -> 0x0803F000`、
        `0x0802698A -> 0x0805B670`、`0x080269A2 -> 0x08029784`、
        `0x080269B2 -> 0x08070924`、`0x080269C0 -> 0x08029BD4`、
        `0x080269DA -> 0x0803FF80`、`0x080269F0 -> 0x080408F4`、
        `0x080269FA -> 0x0805BB6C`、`0x08026A0E -> 0x0804D658`、
        `0x08026A20 -> 0x08025BC0`、`0x08026A42 -> 0x0805BB6C`、
        `0x08026A5C -> 0x08070924`、`0x08026A6A -> 0x08028CF0`
      - literal 锚点固定 selected `0x0200FA3C`、battle work `0x0200F450`、
        candidate output `0x020106A8`、`0xFFFF` sentinel、
        `ATACK_ENEMY_ISSEI=0x080D9824` 与 `ATACK_ENEMY_NORMAL=0x080D9838`
    - exact 控制流：

```text
candidate = 0x080248E4(selected)
if candidate == 0xFFFF:
    return 0

if flag != 0:
    if 0x0803F000() == 0:
        leadership = u8(0x0805B670(selected))
        if leadership > 0x45:
            helper_count = u8(0x08029784(selected, candidate, 0))
            if helper_count > 1:
                show(0x080D9824)                 # ATACK_ENEMY_ISSEI
                0x08029BD4(selected, candidate)
                return 1
            current_side = 0x0803FF80(0x0200F450[2])
            0x080408F4(current_side ^ 1, 0, 0x020106A8)

    if 0x0805BB6C(selected) == 0:
        move_ctx = 0x0804D658(selected, 0)
        if u16(0x08025BC0(candidate, move_ctx)) == 0:
            return 1

if 0x0805BB6C(selected) != 0:
    return 0
show(0x080D9838)                                 # ATACK_ENEMY_NORMAL
0x08028CF0(selected, candidate)
return 1
```

      - `0x080408F4` 不是所有一斉 gate 失败后的共同操作；只在
        `0x0803F000()==0 && leadership>0x45 && helper_count<=1` 时执行
      - flag `1` 且非 siege 时，若 `0x08025BC0` 返回非零，会调用
        `0x0805BB6C` 两次；`0x08025BC0` 的任意非零值都进入 normal tail，不只
        `0xFF`
      - flag `0` 跳过一斉、候选表重建和移动接触，直接进入共同 siege/normal tail
      - 无目标与 siege exit 返回 `0`；一斉、移动消费和普通攻击返回 `1`。ROM 没有为
        下层非零移动返回设计另一个补救分支
    - raw/RNG/apply ownership：
      - exact no-target 与 siege 路径对 runtime-A/B、battle global、route-work、位置、
        朝向和 RNG 都零写
      - movement-consumed 路径由 `0x08025BC0 -> 0x08030F44` 写 selected runtime-B
        `+0x0A/+0x0B`、linked-root `+0x16/+0x1A`、位置和 route-work；route-work 保留，
        wrapper 不 cleanup，也不再执行 normal tail
      - normal 路径由 `0x08028CF0` 拥有双方伤害、命中/接触下层、linked-root
        action-end 和 RNG；wrapper 只桥接 label、参数和返回
      - 一斉路径由 `0x08029BD4` 拥有各 helper 的 action-end、各轮伤害/击破和 RNG；
        真实双 helper fixture 保持 runtime-A、battle global、位置、朝向和 route-work 不变
      - wrapper 自身不增加额外 RNG，也不为失败设计 generic cooperative target builder、
        默认普通攻击或 route cleanup
    - 最小 Unicorn 实际执行 ROM body 已确认五个分支：无候选/readiness `7` 返回 `7`；
      无候选/readiness `0xFF` 返回 `0xFF`；候选且 executor 成功返回 `0`；候选且
      executor 失败会以 `r0=0` 调 `0x08026944` 后返回 `0`；calm 会先调用
      `0x08023A4C` 再扫描
    - raw ownership：selector 本身不写 runtime-A/B、battle global 或 route-work；成功
      `0x08030F44` 路径只由下层写 selected runtime-B `+0x0A/+0x0B`、linked-root
      `+0x16` 和 `+0x1A`，runtime-A 与 `0x02013500` 不变，route-score work 被建立并
      保留，不执行自建 cleanup
    - preserved-label 边界：
      - `0x08025F30` = `MOVE_TO_ESC_CHKMOVE`
      - `0x08026BA0` downstream = `MVATK_ENEMY_* / MVDEF_FRIEND_*` move-and-contact family
      - `0x08026944(flag!=0)` = `ATACK_ENEMY_ISSEI / MOVE_TO_ATACK_CHKMOVE / ATACK_ENEMY_NORMAL`
      - `0x08026944(flag=0)` = `ATACK_ENEMY_NORMAL`
  - `0x08022EE4()`：
    - 当前已能 exact 到 **targeted strategy selector**：

```text
target = 0x08024B18()
if target != 0xFFFF:
    0x08031CA8(selected, target)
    return 1

target = 0x08024C40()
if target != 0xFFFF:
    0x08031CA8(selected, target)
    return 1

if 0x0803D854(current_side) > 0x64:
    target = 0x08024D68()
    if target != 0xFFFF:
        0x08031CA8(selected, target)
        return 1

return 0
```

      - `0x08024B18(actor)` = first auto-targeted `寝返り` picker
        - 开头固定写：
          - `0x0200EFFA = actor`
          - `0x0200EFFC = 0`
          - `0x0200EFFE = 0`
        - 然后依次 early reject：
          - `0x0803EF78() != 0`
          - `0x0805C598(actor) == 0`
          - `0x0803F000() == 0 && 0x08040834(0x0805BC24(actor), 0, 0) == 5`
        - 之后 `0x08023B54(0x0802414D)` 从 opposite-side prebuilt candidate list 上找首个 callback-positive unit
        - exact flow：

```text
unit = 0x08023B54(0x0802414D)
if unit == 0xFFFF:
    return 0xFFFF

side = 0x08006F48(actor)
member = 0x0805A6B8(unit)
while member != 0xFFFF:
    if 0x0805CA08(member, side) != 0 and 0x08032020(actor, member) != 0:
        return member
    member = 0x0805AB40(member)

return 0xFFFF
```

        - exact flow：

```text
side = 0x08006F48(0x0200EFFA)
member = 0x0805A6B8(unit)
while member != 0xFFFF:
    if 0x0805CA08(member, side) != 0 and 0x08032020(0x0200EFFA, member) != 0:
        return 1
    member = 0x0805AB40(member)
return 0
```

      - `0x08024C40(actor)` = second auto-targeted `寝返り` picker
        - 开头三项 scratch write 与 early reject 完全同 `0x08024B18`
        - 只把 callback / member flag gate 换成了 `0x080241D9 / 0x0805CA58`
        - exact flow：

```text
unit = 0x08023B54(0x080241D9)
if unit == 0xFFFF:
    return 0xFFFF

side = 0x08006F48(actor)
member = 0x0805A6B8(unit)
while member != 0xFFFF:
    if 0x0805CA58(member, side) != 0 and 0x08032020(actor, member) != 0:
        return member
    member = 0x0805AB40(member)

return 0xFFFF
```

      - `0x080241D8(unit)` 同样是 boolean callback；与 `0x0802414C` 的唯一区别就是 `0x0805CA08 -> 0x0805CA58`
      - `0x08024D68(actor)` = third auto-targeted `寝返り` picker
        - 开头会先过额外 RNG gate：`if 0x08071468(0x42) != 0: return 0xFFFF`
        - 其他 early reject 与前两条相同
        - 然后固定写：
          - `0x0200EFFA = actor`
          - `0x0200EFFC = (0x0200EFB0 > 0x96 ? 0x28 : 0x32)`
          - `0x0200EFFE = 1`
        - exact flow：

```text
unit = 0x08023B54(0x080243C9)
if unit == 0xFFFF:
    return 0xFFFF

best_score = 0
best_target = 0xFFFF

member = 0x0805A6B8(unit)
while member != 0xFFFF:
    score = 0x08024264(member)
    if score > best_score and 0x08032020(actor, member) != 0:
        best_score = score
        best_target = member
    member = 0x0805AB40(member)

return best_target
```

      - `0x080243C8(unit)` = `0x08024D68` 的 score callback
        - exact flow：

```text
best = 0
member = 0x0805A6B8(unit)
while member != 0xFFFF:
    score = 0x08024264(member)
    if score > best and 0x08032020(0x0200EFFA, member) != 0:
        best = score
    member = 0x0805AB40(member)
return best
```

      - `0x08024264(member)` = third picker 的 generic free-target score callback
        - exact gate：
          - require `0x0805C598(member) != 0`
          - reject `0x08009040(member) != 0`
          - reject `0x08008F24(member) != 0`
          - require `officer_loyalty(member) <= 0x59`
          - require `0x080090AC(member, 0x08009000(0x0200EFFA)) <= 0x080090AC(member, 0x08009000(member))`
        - exact score core：

```text
assoc_actor = 0x08009000(0x0200EFFA)
compat     = 0x080090AC(member, assoc_actor)
giri_term  = 7 * 0x080082F4(member)
base_score = 0x50 + floor(0x08006C64(assoc_actor) / 3)
base_score += floor((0x4B - compat) / 3)
score = max(0, base_score - giri_term)

return score if score > 0x0200EFFC else 0
```

        - `0x0805CA08(officer, side)` = `0x08008F24(officer) != 0 && 0x08007110(officer) == side`
        - `0x0805CA58(officer, side)` = `0x08008F4C(officer) != 0 && 0x08007110(officer) == side`
      - `0x08032020(actor, target)` 现在也可以直接按 exact flow 落成：
        - 真实只是 `0x08031F3C(actor, 0x0805A6B8(target)) == 0` 的 boolean wrapper
        - 也就是说，auto-targeted `寝返り` 三条 picker 现在与 manual chooser 共享同一颗 hard-fail classifier；只要会命中 manual `klass 1..4` reject，这里就不会把 target 交给 `0x08031CA8`

  - `0x08031CA8(actor, target)`：
    - 当前已可直接按 exact flow 建模：
      - **auto-strategy targeted `寝返り` resolve helper**
    - direct strings 现在已直连：
      - `0x081E36A4 = %sが%s！`
      - `0x081E3694 = 寝返りました`
    - exact flow：

```text
success = 0

if 0x08031268(target) != 0:
    show("%sが%s！", target_name, "寝返りました")
    success = 1
    0x0805B88C(actor, 3)
    0x080B1590()
elif 0x08008F4C(target) != 0:
    0x08007144(target, 0xFF)
    0x08007B58(target, 0x100)
    0x08007D24(target, 0)

0x0805B88C(actor, 1)
0x0805C194(actor, 0x0805B044(actor))

if success:
    0x08031B1C(target)
```

      - success = `+3` 后仍会落到公共尾项，再额外 `+1`，所以总 actor cost = `4`
      - promise-broken / no-promise path = 只走公共尾项，总 actor cost = `1`
      - `0x08031CA8` 本体没有 generic fail presenter；那一支只是不触发 success，也不走 promise-broken clear
      - promise-broken 尾部的三次写入已由 `0x08031D1A..0x08031D3E` 的
        参数桥和 helper 本体闭合：
        - `0x08007144(target, 0xFF)` 写 officer runtime-B `+0x01`（内应 owner slot）
        - `0x08007B58(target, 0x0100)` 清 runtime-B `+0x08 bit 0x0100`
        - `0x08007D24(target, 0)` 对 runtime-B `+0x08` 的 `0x0070` mask 写零
        - 这三步只改 runtime-B object/中央表镜像，不写 runtime-A owner、
          战略 `force_id/city_id` 或战场 `BattleUnit.force_id`。因此“破约后目标脱离
          势力/城市”不是 ROM 行为。
        - `0x08031CA8..0x08031D80` 完整 `216` bytes body SHA-256 为
          `8006e9963b6179f12602064bde1f65608fe17da684f56e97d221869ab2e439b2`；
          完整 `13` 个 BL 的 call-site/target 顺序已由 ROM anchor audit 锁定，其中
          破约三调用点依次是 `0x08031D22 -> 0x08007144`、
          `0x08031D32 -> 0x08007B58`、`0x08031D3E -> 0x08007D24`。
      - `0x08008F24` 读 runtime-B word `+0x08 bit 0x0008`，`0x08008F4C`
        读同一 word 的 `bit 0x0100`，`0x08007110` 读 runtime-B byte `+0x01`；
        这些 predicate 不读 runtime-A status/item 镜像。
      - Python 的 manual shell 与 COM auto-targeted resolver 现共用同一
        `0x08031D1A` strict apply tail；目标 runtime-B record 或中央表镜像缺失时
        直接报错，不合成 owner 或 flag。

  - `0x08027B3C()`：
      - **shared `_LAST_WAIT_CHANCE` wait tail**
    - exact flow：

```text
selected = 0x0200FA3C

if 0x0802542C(selected) != 0:
    0x080323C4()

0x0805B070(selected, 0)
return
```

    - 完整 body `0x08027B3C..0x08027B68` SHA-256 为
      `8a544c16fde08c0c45292b8673542b6af19b3ac5c73a12c74399dd83b6f58370`；
      三个 BL 依次是 `0x08027B46 -> 0x0802542C`、
      `0x08027B52 -> 0x080323C4`、`0x08027B5E -> 0x0805B070`。
    - `0x080323C4` 只在 `0x0802542C` 非零时调用；无论是否修门，最后都执行
      `0x0805B070(selected,0)`。Python 同步 linked-root officer、BattleUnit、
      officer runtime-B record 与全表的 `+0x16=0`；修门成功只记录修门行动，不再
      追加一个伪造 wait action。
    - 其完整 direct caller 集为 `0x0802236C/0x08022560/0x080225E8/`
      `0x080227DC/0x08022830/0x080228E8/0x08022934/0x08022A6C/`
      `0x08022B50/0x08026D8E/0x08026F7A`，全部属于 COM ladder/wrapper。

  - 第一阶段会先 `0x080BBECC(&stack+0x10)` 建本地 presenter object，并用 `0x080DF444 / 0x080DF494` 两条文案布出 `委任解除` 窗口
  - 然后先 pump 一轮 input release，直到 `0x0807F5F0() & 1 == 0`
  - 第二阶段是最长 `0x12C = 300` tick 的 polling loop：
    - `poll == 2` 时：
      - `return 1`
    - `poll == 1` 或 `poll == 0x2000` 时：
      - 直接退出并保持 `return 0`
    - 其他输入则继续等待
  - loop 内每 `60` tick 会刷新一次 `%d`，实际显示：
    - `4 - floor(tick / 60)`
  - 因而结合文案，最稳的工程读法是：
    - **4-second delegate-cancel acceptance window**
  - exact input naming for this polling loop:
    - `poll == 2` = `B`
    - `poll == 1` = `A`
    - `poll == 0x2000` remains in code, but is unreachable on the current raw-input path
    - `B = accept`
    - `A = cancel`
    - retained `0x2000` compare = unreachable cancel-side dead branch
    - `0x0807F5F0()` = raw current cached input code getter
      - exact body 只是 `0x08071500(1)` 后再调 `0x080010CC(0, 0, 0)`
      - `0x080010CC(0, 0, 0)` 又直接落到 `0x08002104(0, 0)`，因此 `0x0807F5F0()` 本身**不做 repeat 过滤**，只是读取 `0x0200DCE0`
    - `0x08002104(first_delay, next_delay)` = shared cached-input repeat gate over:
      - direct sampler exact body before this repeat gate:

      ```text
      current = (~REG_KEYINPUT) & 0x03FF
      0x0200DCE2 = current & (current ^ 0x0200DCE0)
      0x0200DCE0 = current
      ```

      - `0x0200DCE0` = current cached input code
      - `0x0200DCE2` = newly pressed edge mask
      - `0x0200DCE4` = last repeated input code
      - `0x0200DCE8` = current repeat threshold
      - `0x0200DCDC` = repeat counter
    - exact flow：

```text
if first_delay == 0:
    return 0x0200DCE0

if 0x0200DCE0 == 0 or 0x0200DCE0 != 0x0200DCE4:
    0x0200DCE8 = first_delay
    0x0200DCDC = 0
    0x0200DCE4 = 0x0200DCE0
    return 0x0200DCE0

if 0x0200DCDC < 0x0200DCE8:
    return 0

0x0200DCE8 = next_delay
0x0200DCDC = 0
0x0200DCE4 = 0x0200DCE0
return 0x0200DCE0
```
  - exact key naming under this GBA input core:
    - `0x0001 = A`
    - `0x0002 = B`
    - `0x0004 = Select`
    - `0x0008 = Start`
    - `0x0010 = Right`
    - `0x0020 = Left`
    - `0x0040 = Up`
    - `0x0080 = Down`
    - `0x0100 = R`
    - `0x0200 = L`
    - `0x030C = L + R + Start + Select`
    - `0x2000` is retained in code as a compare target, but unreachable on the current raw-input path because `0x0200DCE0` is capped at `0x03FF`
    - this is also consistent with other `0x0807F5F0` callers such as `0x08036E02/0x08036E10`, `0x080372C2/0x080372D0`, and `0x08034C70`, which still test `0x2000` against the same raw key source

  - 因而 `0x0804C594 / 0x0804C818` 里比较的 `1 / 2 / 0x2000 / 0x030C` 都应理解为：
    - **raw cached input codes from `0x0200DCE0`**
    - 不是 menu-object 的高层 enum，也不是 `0x08002104` 的 repeat-filtered output

```text
if !(0x02013500 & 0x20):
    0x08034CF8()      # EVERYTURN
    0x0804CBD4(0x0200F724)
    0x0200F72B = 0

loop:
    if 0x0200F450[0] > 0x1E:
        0x08034C1C(1)
        return 0

    entry = 0x0200F724[0x0200F72B]
    if entry == 0xFF:
        0x08034D8C()   # EVERYTURN2
        0x0200F450[0] += 1
        goto loop

    0x0200F450[2] = entry
    if special-mode path requires:
        clear 0x0200F450[0x1CE]

    0x0200FA3C = 0xFFFF
    if 0x0804C818():
        return 1

    0x0804C990()
    0x0804CB40()
    if 0x0804AE20():
        return 1

    0x0200F72B += 1
    goto loop
```

- 这说明：
  - `0x0200F724` = battle-side turn-order / mode-order byte list
  - `0x0200F72B` = 当前 index
  - `0x0200F450[0]` = outer step / round counter，硬上限 `0x1E`
  - `0x0804C818 / 0x0804C990 / 0x0804CB40` 是挂在单个 turn-order entry 下的三段 per-step subrunner
  - 这三段当前可直接按 exact 名义处理：
    - user-command gate / `HUCOM_MAINユーザー`
    - wait-recovery phase / `TAIKI_KAIFUKU`
    - wait-fire phase / `TAIKI_FIRE`

- `0x08034CF8()`：
  - 挂着 preserved internal label：
    - `0x080DC1C8 = EVERYTURN`
    - `0x080DC1D4 = TAIKI_HAIC`
    - `0x080DC1E0 = ENGUN_HAIC`
  - exact flow：

```text
0x08070924(0x080DC1C8)                        # mark("EVERYTURN")

if 0x0200F450[0] != 1:
    0x0803499C()
    0x08033D98()
    0x08033CA8()
else:
    current_battle_city = 0x0200F450[7]
    if 0x080AA790(current_battle_city) == 0:
        0x08034B60()

0x08033100()
0x08034310()
0x080331C0()
0x080338FC()
0x080331C0()
0x080338FC()
0x08033E50()
0x080346EC()

0x08070924(0x080DC1D4)                        # mark("TAIKI_HAIC")
0x08034604(1)
0x08070924(0x080DC1E0)                        # mark("ENGUN_HAIC")
```

    - **turn-order round-start global runner (`EVERYTURN`)**

  - `0x08033100()` 现在已能 exact 到：
    - **natural weather drift / weather-lock expiry runner**
  - exact flow：

```text
if (0x0200F3EC[0x12] & 0x0040) != 0:
    if 0x08033038(0) == 0:
        return

old_weather = 0x0200F3EC[0x0D]
roll = rand(10)
thresholds = 0x081E3AF8 + old_weather * 5

for new_weather in 0..4:
    if roll < thresholds[new_weather]:
        0x0200F3EC[0x0D] = new_weather
        break

if old_weather != 0x0200F3EC[0x0D]:
    0x08047268()
    0x0803D228()
```

  - 其中：
    - `0x0803FDA8()` = `(0x0200F3EC[0x12] & 0x0040) != 0`
    - `0x08047268()` = weather visual refresh over `0x02030000` / `0x0827E138[8]`
    - `0x0803D228()` = weather-side scene redraw tail
    - `0x08033038(kind)` 是 shared weather/wind lock-expiry helper：
      - `kind == 0` 用 `0x0200F3FA`
      - `kind == 1` 用 `0x0200F3FB`
      - 每次先把对应 counter `+1`
      - 若 expiry roll 命中，则清对应 lock bit，并显示 unlock/result message；否则返回 `0`

  - `0x080331C0()` 现在也已能 exact 到：
    - **natural wind drift / wind-lock expiry runner**
  - exact flow：

```text
if (0x0200F3EC[0x12] & 0x0080) != 0:
    if 0x08033038(1) == 0:
        return

old_wind_state = 0x0200F450[4]
old_dir = 0x0200F450[3]

roll = rand(10)
state_thresholds = 0x081E3B35 + old_wind_state * 3
for new_wind_state in 0..2:
    if roll < state_thresholds[new_wind_state]:
        0x0200F450[4] = new_wind_state
        break

if 0x0200F450[4] == 2:        # 無風 / calm
    0x0200F450[3] = rand(6)
else:
    roll = rand(10)
    dir_thresholds = 0x081E3B11 + old_dir * 6
    for new_dir in 0..5:
        if roll < dir_thresholds[new_dir]:
            0x0200F450[3] = new_dir
            break

if old_wind_state != 0x0200F450[4] or old_dir != 0x0200F450[3]:
    0x08047200()
    0x0803D2E8()
```

  - 其中：
    - `0x0803FDE8()` = `(0x0200F3EC[0x12] & 0x0080) != 0`
    - `0x08047200()` = wind visual refresh over `0x081E467C[dir][state]`
    - `0x0803D2E8()` = wind-side scene redraw tail
    - 当前更稳的变量名应是 `wind state` 而不是 `wind strength`；其中 `state == 2` 已由 `風向き変化 -> 無風` success tail 直接证实为 **calm / no-wind**

    - **arrival-activation / placement runner for `応援 / 共同` battle groups**
  - exact flow：

```text
if 0x080344F4() == 0:
    return

for category in [1, 2, 4, 5]:
    if 0x0803FC94(category) == 0:
        continue
    if 0x0803441C(category) == 0:
        continue

    if show_message != 0:
        side_name = 0x08008034(0x08040184(category))
        arrival_name = [ "応援", "共同" ][category >> 1]
        show("%s(%s)軍が\\n到着%s", side_name, arrival_name, "しました")
```

  - 其中：
    - `0x080344F4()` = arrival activation/count helper over categories `[1, 2, 4, 5]`
      - 若 category ring 存在且 `0x0200F450[0] > 2`：
        - 已 active 则 count `+1`
        - 未 active 则以 `5 * (0x0200F450[0] - 3) + 0x14` 为上限做 RNG activate；命中后 `0x0803FCE4(category, 1)` 并 count `+1`
    - `0x0803441C(category)` = arrival placement runner
      - 沿该 category ring 遍历
      - 对每个单位要求：
        - `0x0805BD98(unit) == 0`
        - `0x0803DD7C(unit) != 0`
      - 命中后经 `0x08034320 -> 0x08047770 -> 0x080BF110 -> 0x08035E50` 完成投影坐标选择、落位、cursor/object refresh

- `0x08034D8C()`：
  - 挂着 preserved internal label：
    - `0x080DC1FC = EVERYTURN2`
  - exact flow：

```text
0x08070924(0x080DC1FC)                        # mark("EVERYTURN2")
0x08033AEC()   # side-local supply round consumption refresh
0x08033F44()   # current battle city per-round tick, only when current_city_work[0x10] == 0
0x08034270()   # persistent-status decay over 混乱 / 連環 families
```

  - caller-side 位置也已 fixed：
    - 它只在 `0x0200F724[current_index] == 0xFF` 时触发
    - 返回后立刻执行 `0x0200F450[0] += 1`
    - **end-of-turnlist round-advance tail (`EVERYTURN2`)**
  - `0x08033AEC()` 当前也已能 exact 到：
    - **per-round side-local supply consumption refresh**
  - exact flow：

```text
for side in 0..1:
    acc = 0x0802E094(side, 0)
    if side == 0 and 0x0803F000() != 0:
        acc += 0x080A8724(current_battle_city)   # city +0x16 = 兵士
    0x0803DAB0(side, floor(acc / 3) + 1)
```

  - 其中：
    - `0x0802E014(side, kind)` = 遍历 mode `0..5`，对该 side 的 mode 累加 `0x0802DF38(mode, kind)`
    - `0x0802DF38(mode, kind)` = 沿 `0x0803FE9C(mode)` 起始 ring 扫描 `runtime-B +0x12`
      - `kind == 0` 时，只计入 `0x0805BD98(unit) != 0` 的 linked-root unit
      - `kind != 0` 时，计入该 side ring 上的全部 linked-root unit
    - `0x0802E094(side, kind)` = `floor(0x0802E014(side, kind) / 100)`
    - 注意这里有两层不同 gate，不能混成一条：
      - `0x08033AEC / 0x08023AB8` 里对 `city +0x16 = 兵士` 的 additive gate 是 `side == 0 && 0x0803F000() != 0`
      - 但 `0x0803DA04 / 0x0803D9B0 / 0x0803D854 / 0x0803D79C` 的 city resource mirror gate 是 `current_city_work[0x10] == 0 && side == 0`
    - `0x0803DA04(side)` = side-local supply getter
      - 若 `current_city_work[0x10] == 0 && side == 0`，直接映射到 `0x080A8644(current_battle_city)`，也就是 city food
      - 否则读 `current_city_work + 0x2E + side*2`
    - `0x0803DAB0(side, amount)` = 先取 `0x0803DA04(side)`，再经 `0x08071194` 做 capped subtract，然后写回同一 side-local supply family
    - `0x0803D9B0(side, value)` = side-local supply setter；在 `current_city_work[0x10] == 0 && side == 0` 时还会同步写 city food
    - `0x0803D854(side)` = side-local gold getter；在 `current_city_work[0x10] == 0 && side == 0` 时直接映射到 `0x080A8564(current_battle_city)`
    - 对称地，`0x0803D800 / 0x0803D79C` 是同结构的 side-local gold family；在 `current_city_work[0x10] == 0 && side == 0` 时同步写 city gold
    - side-local work 的原始地址始终是 `0x0200F3EC + 0x2A + side*2`（gold）或
      `0x0200F3EC + 0x2E + side*2`（food）。Python 的 `GameState.gba_last_battle_current_city_work`
      与 `BattleState.gba_current_city_work_raw` 是同一 ROM 区域的双镜像；setter 除 city
      resource gate 外还必须同步这两份 raw。focused fixture 以 side 1 food 的
      offsets `0x30/0x31` 和对应 gold lane 固定写前分叉、写后逐字节相等。
  - `0x08033F44()` 当前已能 exact 到：
    - **current-battle-city per-round city-field tick gated by `current_city_work[0x10] == 0`**
  - exact flow：

```text
if current_city_work[0x10] != 0:
    return

current_battle_city = 0x0200F450[7]
pop100 = city_population_100(current_battle_city)

if rand100() < 30 and pop100 > 500:
    delta = floor(isqrt(pop100) / 5)
    sub_city_population_100(current_battle_city, delta)

if rand100() < 20:
    add_city_loyalty(current_battle_city, 1)

if rand100() < 30:
    add_city_development(current_battle_city, 1)

if rand100() < 20:
    add_city_flood_control(current_battle_city, 1)

add_city_commerce(current_battle_city, 1)

if rand100() < 25:
    add_city_technology(current_battle_city, 1)
```

  - 其中：
    - `city_population_100 = 0x080A8484(city)`
    - `sub_city_population_100 = 0x080A8528(city, delta)`
    - `add_city_loyalty = 0x080A90B4(city, 1)`，对应 `city +0x1E = 民忠`
    - `add_city_development = 0x080A8B00(city, 1)`，对应 `city +0x19 = 開発`
    - `add_city_flood_control = 0x080A8C24(city, 1)`，对应 `city +0x1A = 治水`
    - `add_city_commerce = 0x080A8D48(city, 1)`，对应 `city +0x1B = 商業`
    - `add_city_technology = 0x080A8E6C(city, 1)`，对应 `city +0x1C = 技術`
    - `0x08070FB0(value)` = `isqrt(value)`
  - `0x08034270()` 当前已能 exact 到：
    - **per-round persistent-status decay runner over `混乱 / 連環`**
  - exact flow：

```text
for mode in 0..5:
    unit = 0x0803FE9C(mode)
    while unit != 0xFFFF:
        if 0x0805C290(unit) != 0:
            0x080340C4(unit)
        elif 0x0805C340(unit) != 0:
            0x080341F4(unit)
        unit = 0x0805AB40(unit)
```

  - 其中：
    - `0x08034028(unit)` = shared round-recovery chance over these persistent states：

```text
divisor = 4
if 0x0805C5DC(unit) != 0:
    divisor += rand(4)

chance =
    floor((get_runtimeB_14(unit) + get_runtimeB_15(unit)) / 15)
  + floor(max_effective_int_on_unit(unit) / divisor)

return rand100() < chance
```

    - `0x0805AEE8(unit)` = `runtime-B +0x14`
    - `0x0805AF48(unit)` = `runtime-B +0x15`
    - `0x0805BF44(unit)` = `max_effective_int_on_unit(unit)`
    - `0x0805BFE8(unit)` = `max_soft_persuasion_trait_on_unit(unit)`
    - `0x0805AFA8(unit, amount)` 不是加法或“累积 penalty”：它读取 `+0x15`，经
      `0x08071238` 做 `max(0, old - amount)`，再由 `0x0805AF6C` 写回
    - `0x0805AFEC(unit, amount)` 先要求 `runtime-B +0x12` 兵力非零，再经
      `0x080711D4` 做 `min(100, old + amount)`；兵力为零时不写 `+0x15`
    - ROM 固定证据：`0x0805AFA8..0x0805AFEC` SHA-256 =
      `4ec927a7e215adcebd62e1d8e05e48396ab6a415359ed51bccd49c05e09c791a`，
      BL 为 `AFC0->5AF48 / AFD0->71238 / AFDE->5AF6C`；
      `0x0805AFEC..0x0805B044` SHA-256 =
      `775c6a0912730a84191e80548a565c4d4cbe78d67a6036d3f9d0ed27d8db4067`，
      BL 为 `B004->5ACF8 / B018->5AF48 / B02A->711D4 / B038->5AF6C`。
      下层 `0x080711D4..0x08071238` 与 `0x08071238..0x08071278` 的 SHA-256
      分别为 `987ce375f5817be635c9aef78c3ab55dac18d97b2e9fc370248b4419f3189fe7`、
      `521177ac5bb7db6ade10a5a0a7810084705151c18e56cfa851519a39bf736305`
    - `0x080340C4(unit)` = `混乱` round decay / recovery：

```text
if 0x08034028(unit) != 0:
    0x0805C21C(unit, 0)      # clear bit 0x0800
    show_round_message(0x1F51, unit)
else:
    0x0805AFA8(unit, 1)      # saturating subtract 1 from runtime-B +0x15
```

    - `0x0804D5A8(unit, list)` = around-unit same-side local-neighbor count/list wrapper：

```text
(x, y) = get_unit_xy(unit)
side = 0x0805BD18(unit)
0x0804D368(x, y, side, 0, list)
```

    - `0x08034120(unit)` = scan the shared `0x0804D5A8(unit, list)` list and return whether any listed unit still has `0x0805C340(listed_unit) != 0`
    - `0x08034178(unit)` = propagated `連環` list maintenance：

```text
for each listed_unit in 0x0804D5A8(unit, list):
    if 0x0805C3F0(listed_unit) == 0:
        continue
    if 0x08034120(listed_unit) != 0:
        0x0805AFA8(listed_unit, 2)   # saturating subtract 2 from runtime-B +0x15
    else:
        0x0805C37C(listed_unit, 0)   # clear propagated bit 0x2000
```

    - `0x080341F4(unit)` = `連環` round decay / recovery：

```text
if 0x08034028(unit) != 0:
    0x0805C2CC(unit, 0)      # clear root bit 0x1000
    0x0805C37C(unit, 0)      # clear propagated bit 0x2000 on root
    0x08034178(unit)         # clear remaining propagated entries
    show_round_message(0x1F55, unit)
else:
    0x0805AFA8(unit, 2)      # saturating subtract 2 from runtime-B +0x15
    0x08034178(unit)
```

- `0x08034C1C(wait_mode)`：
  - 不是战斗状态更新器，而是围绕 `0x020220BC` 的：
    - **modal round/overflow wait wrapper**
  - exact flow：

```text
0x080B62BC(0x020220BC)      # open/init modal widget

if wait_mode != 0:
    while 0x0807F5F0() != 0:
        pass                # wait for raw input release

    threshold = 0x0168
    0x08001970(0)           # reset 0x0200DCD4-backed timer
    while 0x08001970(1) < threshold:
        poll = 0x0807F5F0()
        if poll != 0:
            threshold = 0x00B4
            if poll == 0x2000:
                threshold = 0
                0x080B60D0(0x02013400, 0x22)
else:
    counter = 0x1388
    while counter != 0xFFFF and 0x0807F5F0() == 0:
        counter -= 1

0x080B61A8(0x020220BC)      # close modal widget
```

  - 这里的 `0x08001970(arg)` 也已经不是黑盒：
    - 它是 `0x08003880(arg)` 的 thin wrapper
    - `arg == 0` 会把 `0x0200DCD4` 清零
    - `arg != 0` 只返回当前 `0x0200DCD4`
    - **当前 raw-input path 下不可达**
  - 因而 `0x08034C1C(1)` 现在应理解为：
    - **outer-round overflow / transition pause with input-shortened timeout**

- `0x0804C990 = TAIKI_KAIFUKU` 现在已可直接按 exact flow 建模：

```text
0x08070924("TAIKI_KAIFUKU")

current = 0x0803FE9C(0x0200F450[2])
while current != 0xFFFF:
    next_mode = 0x0805A890(current)
    iter = current
    while iter != 0xFFFF:
        next_linked = 0x0805AB40(iter)
        if 0x0805C15C(current) == 0:
            0x0805B23C(current, 5)
        iter = next_linked
    current = next_mode

# epilogue: pop saved LR into r0; bx r0
```

  - `0x0805C15C(current)` 位于 linked-member 内循环，不是在进入内循环前只调用一次；
    它每次都检查同一个 current 的 linked-root `+0x1A bit 0x80`。由于
    `0x0805B23C` 只改 `+0x17`，正常状态下等价于：
    **对每个未 action-ended 的 current，按 linked-chain 成员数重复执行 `+5`**。
  - `0x0805B23C(current, 5)` 先调用 `0x08007E10(current)`；后者经
    `0x08007D5C(current)` 取得 `runtime_flags +0x08` 的低三位，并返回：
    - `cap = 100 - 5 * wound_bucket`
  - `0x080711D4(&b17, 5, cap)` 是 capped u8 add，随后 `0x0805B200` 把结果写回
    current 的 runtime-B `+0x17`。
  - 函数没有业务返回值：`0x0804CA34 pop {r0}` 把保存的 LR 装入 `r0`，
    `0x0804CA36 bx r0` 返回；唯一 direct caller 是 `0x0804CE28`，因此该 caller
    观察到的 `r0` 为 Thumb return `0x0804CE2D`，不是恢复量或成功标志。
  - ROM 证据：
    - `0x0804C990..0x0804CA38`，168 bytes，SHA-256 =
      `79c0663a5e61736570ebe59816cd177b9bde57078b30c248ad828c03028ecb98`
    - BL 顺序为：`0x0804C99A -> 0x08070924`、`0x0804C9A4 -> 0x0803FE9C`、
      `0x0804C9CA -> 0x0805A890`、`0x0804C9F2 -> 0x0805AB40`、
      `0x0804CA00 -> 0x0805C15C`、`0x0804CA14 -> 0x0805B23C`
    - `0x0805B23C..0x0805B298`，92 bytes，SHA-256 =
      `b32dad689e0edc6507a4af1cca3be8703d8600a322577cc7d894668ca981a6de`
    - `0x0805B23C` 的 direct callers 只有 `0x08033F0E` 与 `0x0804CA14`

- `0x0804CB40 = TAIKI_FIRE` 现在也已可直接按 exact flow 建模：

```text
processed = 0
0x08070924("TAIKI_FIRE")

current = 0x0803FE9C(0x0200F450[2])
while current != 0xFFFF:
    next_mode = 0x0805A890(current)
    if 0x0805C614(current) != 0 and 0x0805C15C(current) == 0:
        0x0804CA7C(current)
        processed = 1
    current = next_mode

# processed 不会装入 r0
# epilogue: pop saved LR into r0; bx r0
```

  - `processed` 是栈上局部观测量，只能表示本次扫描是否执行过 `0x0804CA7C`；
    它不是 native return。`0x0804CBD0 pop {r0}` / `0x0804CBD2 bx r0` 返回保存的
    LR；唯一 direct caller 为 `0x0804CE2C`，caller 下 `r0 = 0x0804CE31`。

```text
amount = 500 + ((get_runtimeB_12(unit) * 35) // 100)
new_12 = capped_sub_runtimeB_12(unit, amount)

if new_12 <= 99:
    set_runtimeB_12(unit, 0)
    set_runtimeB_14(unit, 0)
    set_runtimeB_15(unit, 0)
    if 0x0805C0DC(unit) != 0:
        0x803D9B0(0x0805BD18(unit), 0)
else:
    if 0x0805C0DC(unit) != 0:
        0x0804CA38(0x0805BD18(unit))
```

- `0x0804CA38(mode_or_class)` 的 exact flow 是：

```text
shared = 0x0803DA04(mode_or_class)
shared = (shared * 30) // 100
0x0803DAB0(mode_or_class, shared)
```

- per-unit `runtime-B +0x12/+0x14/+0x15` fire-family state decay
- optional shared `mode_or_class` fire-state decay through `0x0804CA38`
- 更精确地说，`0x0804CA7C(current)` 的状态转换为：
  - `amount = 500 + floor(runtimeB_12 * 35 / 100)`
  - `new_12 = max(0, runtimeB_12 - amount)`，先经 `0x0805AD9C` 写回
  - `new_12 <= 99` 时再把 `+0x12/+0x14/+0x15` 全清零；若
    `+0x1A bit 0x40` 置位，则把 `0x0805BD18(current)` 对应 side-local food 清零
  - `new_12 > 99` 且 `bit 0x40` 置位时，`0x0804CA38` 取当前 side-local food 的
    `floor(30%)` 做 capped subtract，因而剩余值为原值的约 70%，所有除法均向下取整
  - `0x0805C614` 仍只读 `0x0803E8EC` 的 shared battle-cell bitmap；不从
    `fire_cells` 或 `fire_bitmap` 补值
- ROM 证据：
  - `0x0804CA38..0x0804CA7C`，68 bytes，SHA-256 =
    `96290543f785bda3447e9426fe42ccdfb1206824a95c881900d8351d097f94cf`
  - `0x0804CA7C..0x0804CB40`，196 bytes，SHA-256 =
    `e757de06eed6a7b1a0e93d00c1000872b1d3a63a55ecf3644b82d2f44f128cb3`
  - `0x0804CB40..0x0804CBD4`，148 bytes，SHA-256 =
    `61c381234ca43e78c8136f37f7a3a40c9420539a64eca5a96dcfed09705aadca`
  - `0x0804CA38` 的唯一 caller 是 `0x0804CB30`；`0x0804CA7C` 的唯一 caller 是
    `0x0804CBB4`；`0x0804CB40` 的唯一 caller 是 `0x0804CE2C`
  - 三段 BL 的 call-site/target 顺序已由 ROM-anchored audit 逐项固定
- Python 可执行桥现状：
  - `gba_battle_taiki_kaifuku_0804c990` 与
    `gba_battle_taiki_fire_0804cb40` 严格遍历已物化的 mode-next/linked-next 图；
    缺 officer、断链、分叉或 cycle 直接报错，不补造 ring 或待机动作
  - wait-recovery 同步 Officer、BattleUnit alias、officer raw record 与完整
    runtime-B table 的 `+0x17`
  - fire apply 同步 `+0x12/+0x14/+0x15` 的 decoded/unit/raw mirrors；携粮分支还会
    同步 `current_city_work +0x2E + side*2`，或 mode 0 / side 0 下城市 runtime
    record/table 的 food `+0x14`
  - 两段均记录 RNG seed 前后且调用数为零；不写坐标、朝向、runtime-A、battle
    global 或 route-work
  - 自动 battle scene 和手动回合的每个 mode entry 都按
    `0x0804C818 -> mode action -> 0x0804C990 -> 0x0804CB40` 顺序记录；随后
    执行 `0x0804AE20`。若 C818 内的 `0x08023562 -> 0x0804AE20` 已返回非零，
    则按 ROM 直接退出，不执行 TAIKI；TAIKI 后 AE20 非零时也不进入 EVERYTURN2

- `0x0804CE8C()`：
  - 直接执行 `0x0200F450[5] ^= 1`
  - 然后调用 `0x08057F54(0x0200F450[5])`
  - `0x08057F54` 在这里不是返回胜方，而是：
    - **对 toggled side 的 non-primary battle rings 执行 same-side retreat-city follow-up**
- `0x0804CEB4()`：
  - 先按 `0x0200F450[5]` 取双方名字/阵营 presenter
  - 再按 `0x0200F450[6]` 走 7-case outcome switch
  - 关键 suffix strings 已能直接对上：
    - `0x080DF540 = が倒され`
    - `0x080DF54C = を全滅させ`
    - `0x080DF558 = が全滅し`
    - `0x080DF564 = は退却し`
    - `0x080DF570 = の門が開いてしまい`
    - `0x080DF584 = は降伏し`
    - `0x080DF590 = は決戦の末、...`
  - 之后统一接：
    - `0x080DF5A8`
    - `0x080B1590`
  - case table 现在也可直接按 index 落成：
    - `[6] = 0` -> `の君主 / を倒し`
    - `[6] = 1` -> `を全滅させ / が全滅し`
    - `[6] = 2` -> `は退却し`
    - `[6] = 3` -> `は降伏し`
    - `[6] = 4` -> `の門が開いてしまい`
    - `[6] = 5` -> `は決戦の末、敗れ去り`
    - `[6] = 6` -> retreat-family alias（与 `[6] = 2` 共用同一 presenter tail）
    - **battle-result / side-switch report family**

当前实现边界已经足够安全：

- 先按 `0x0804D1D4` 建 battle-scene root dispatcher
- 再按 `0x0804CD3C` 的 `0x0200F724` byte list 驱动 per-step loop
- `決戦 / 结果切换 / side switch` 则挂在 `0x0804D124 / 0x0804CE8C / 0x0804CEB4` 这组 tail family 上

#### `0x0200F03C` 候选格 / route-score 共享层

> battle-side command / target candidate-map builder over `0x0200F03C`

`0x0804BBF0(mode)` 现在也可直接 exact：

```text
return 0x0803C5CC(mode)
```

- **selected-unit chooser / candidate-overlay rebuild wrapper over `0x0803C5CC(mode)`**

其 exact flow 如下：

- 若 `0x0200FB0C != 0 && 0x0200FB0E != 0`，直接早退
- 当 `mode == 0` 时：
  - 先走 `0x080BE184`
  - 再把 `0x0200FB0C = 1`
  - 再把 `0x0200FB0E = 1`
- 主体会从 `0x0200FA3C` 取得当前 selected officer，然后：
  - `0x0805A780` 读 `(battle_x, battle_y)`
  - `0x0805B044` 取 route threshold / move-like scalar
  - `0x0805BD18` 取第二颗 command-side scalar
  - `0x0802E7E4(x, y, 2, scalar)` 做第一轮 route / reachability flood over `0x0200F03C`
- 第一轮 full-grid scan：
  - 外层 `y = 0..10`
  - 内层 `x = 0..19`
  - 维护一对 `min_x / max_x` visible-range bound
  - 每格按 raw 顺序分三支：

```text
if 0x0803C514(x, y, wanted_side) != 0:
    0x080358AC(x, y)
    update_minmax_x(x)
    continue

entry = 0x0200F03C[y * 20 + x]
if entry != 0xFFFE:
    if entry <= route_threshold or 0x0802FFD0(x, y) != 0:
        occupant = 0x0803DF98(x, y)
        if occupant != 0xFFFF and occupant != 0x0200FA3C:
            0x0200F03C[y * 20 + x] = 0xFFFE
        else:
            0x08035884(x, y)
            update_minmax_x(x)
```

- special gate-map second pass：
  - 只有 `0x0803EFBC() != 0 && 0x0804D9A0(0x0200FA3C) != 0` 时才执行
  - 再扫一遍 `20x11` grid
  - 只处理 `0x0200F03C[y * 20 + x] == 0xFFFE` 且 `0x0802FFD0(x, y) != 0` 的格子
  - 命中后执行 `0x08035884(x, y)`，并继续更新 `min_x / max_x`
- common finalize：

```text
(cur_x, cur_y) = 0x0805A780(0x0200FA3C)
0x0200F03C[cur_y * 20 + cur_x] = 0

0x080BDEFC(0x020223D8)
0x080BDED0(0x020223D8)

if min_x <= max_x:
    0x080BE6A8(0x020223D8, min_x * 2)
    0x080BE6A8(0x020223D8, max_x * 2)

0x0200FB0C = 1
0x0200FB0E = 1
0x080BE114(0x020223D8)
```
  - `0x0803C514(x, y, wanted_side)` = candidate-cell accept helper

```text
occupant = 0x0803DF98(x, y)

if occupant != 0xFFFF:
    if 0x0805BD18(occupant) != wanted_side:
        if 0x0802C658(0x0200FA3C, occupant, tmp_flags) != 0:
            return 1
    return 0

if 0x0802BDB4(0x0200FA3C, x, y) != 0:
    return 1
return 0
```

      - **有可执行 enemy-target menu 的敌军格**
      - 或 **可执行 gate assault 的 gate cell**
  - `0x08035884(x, y)` 与 `0x080358AC(x, y)` 当前 raw body 完全一致：
    - 都只是 `0x08034F44(x, y)` 的 thin wrapper
    - 在 `0x0803C5CC` 里，`0x080358AC` 对应 `0x0803C514` 命中的 command-target overlay 分支；`0x08035884` 对应普通 reachable / empty overlay 分支
  - `0x080BE184(0x020223D8)` = candidate-overlay build wrapper
    - exact flow：

```text
if 0x020223D8->u16[0x18/2] == 0:
    return

0x080BDEFC(0x020223D8)
copy 0x06E0 bytes from 0x0203BDA0 to odd bytes of 0x02038000
0x080BDC84(0x020223D8, 0)
```

  - `0x080BE114(0x020223D8)` = candidate-overlay snapshot wrapper
    - exact flow：

```text
if 0x020223D8->u16[0x18/2] == 0:
    return

copy high byte of each halfword from 0x02038000 to sequential bytes in 0x0203BDA0
```

  - `0x080BE048(obj, mode)` = candidate-overlay snapshot + clear/rebuild wrapper
    - exact flow：

```text
if obj->u16[0x18/2] == 0:
    return

0x080BDEBC(obj)

if mode == 0:
    0x080BDFCC(obj)
else:
    occ_ptr = 0x0200F466
    template_ptr = 0x081E3780
    for y in 0..10:
        for x in 0..19:
            cell_tag = *template_ptr++
            if cell_tag == 0:
                0x08035818(x, y, *occ_ptr)
            occ_ptr += 2

0x080BDED0(obj)
```

  - `0x080BDED0(0x020223D8)` = candidate-overlay visible-range latch / flush helper
    - exact flow：

```text
if 0x020223D8->u16[0x24/2] == 0:
    0x020223D8->u16[0x24/2] |= 1
    0x080BDC84(0x020223D8, 0)
```

  - `0x080BDEFC(0x020223D8)` = candidate-overlay staging wrapper
    - exact flow：

```text
select one of two fixed asset sources by 0x0200F3EC[0x10]
stage 0x30 * 0x10 bytes from the chosen source into 0x0203C520
0x08001C24(...)
0x08001C74(1, 4)
```

  - `0x080BDFCC(0x020223D8)` = candidate-overlay clear wrapper
    - exact flow：

```text
copy 0x06E0 bytes from 0x0203B6C0 to odd bytes of 0x02038000
0x08001C74(0, 4)
0x080BDC84(0x020223D8, 0)
```

- `0x0200F03C` = shared battle candidate-map / route-score grid
- `0x0803C5CC` = 为当前选中单位建立候选格与可作用区域的 two-pass builder
- `0x0802E7E4` family 也会复用这张 `20x11` grid 写 route score；`0xFFFE` 在不同 caller 里既可表示“尚未 settle”的 score 初始化值，也可在 higher-level menu builder 里表现成 accepted / reachable sentinel
- `0x0200FB0C / 0x0200FB0E` = paired candidate / chooser overlay active latch
  - `mode == 0` 的 builder 会把两颗 latch 都置成 `1`
  - `0x0804BC0C()` 则负责在 selected-unit chooser / occupied-target path 结束时 clear 这组 overlay state
  - `0x080BE114()` 则负责把 final overlay 的高字节快照回 `0x0203BDA0`

- `0x080BC7CC(x_ptr, y_ptr, prompt_ptr, mode, stack_arg)`：
  - 当前也已可直接 exact：
    - **battle map-cell / target chooser widget runner**
  - 它会把：
    - 当前 `(x, y)` 的 `cell_index`
    - prompt 几何
    - `0x02022414` chooser object
    - `0x020223D8` viewport / cursor presenter
    - `0x080BC2B5` local chooser callback
    - `0x080C6478 / 0x080C609C` chooser-runner core
    - 这几层明确串起来
  - exact flow：

```text
cell_index = *x_ptr + 0x14 * *y_ptr

prompt_span = 0x0806ACEC(&stack[0x14], prompt_ptr)
prompt_w = prompt_span + 2
center_x = floor((0x02010BCE - prompt_w) / 2)

if *y_ptr <= 4:
    0x080D0E68(&stack[0x1C], center_x, 0x14)
else:
    0x080D0E68(&stack[0x1C], center_x, 2)

0x080BCCC4(0x02022414, &stack[0x1C])
0x02022414->u16[0x3A/2] = mode

0x080BE790(0x020223D8, *x_ptr * 2, *y_ptr * 2)
0x080BF204(0x020223D8)
0x080BD7C8(0x02022414, prompt_ptr, 0)

chooser_flags = ((mode & 1) != 0) ? 0x33FD : 0x33FF
if (mode & 4) == 0:
    chooser_flags &= 0xFFF7

0x080C5E80(
    &stack[0x24],
    0,
    2,
    0x14,
    0x16,
    0x14,
    0x0B,
    1,
    2,
    chooser_flags,
    stack_arg | 0x0200
)

0x080CFD14(cell_index, &stack[0x24], &stack[0x38], 0x14)
result = 0x080C6478(
    cell_index,
    stack[0x38],
    stack[0x3C],
    stack[0x40],
    stack[0x44],
    stack[0x48],
    0x080BC2B5
)

if 0x03E8 <= result <= 0x04C3:
    packed = result - 0x03E8
    *x_ptr = 0x080CC028(packed, 0x14)
    *y_ptr = 0x080CBFB0(packed, 0x14)
    result = 0

0x080BDA24(0x02022414)
return result
```

    - `0x03E8..0x04C3` 这段 callback raw code 不会向 caller 透出；它会先翻成 `(*x_ptr, *y_ptr)`，再归一成 `0`
    - 其余非零返回值则原样透传给 caller
  - `0x080C5E80(chooser_desc, arg1, arg2, arg3, arg4, arg5, arg6, arg7, arg8, arg9, arg10)`：
    - 当前也已可直接 exact：
      - **shared chooser descriptor seed helper**
    - exact flow：

```text
stage arg1..arg10 into local halfword pack

0x080D0868(chooser_desc)

chooser_desc->u16[0x08/2] = arg5
chooser_desc->u16[0x0A/2] = arg6

0x080C7850(&tmp_rect, arg1, arg2, arg3, arg4)

chooser_desc->u32[0] = tmp_rect.word0
chooser_desc->u32[1] = tmp_rect.word1

chooser_desc->u16[0x0C/2] = arg7
chooser_desc->u16[0x0E/2] = arg8
chooser_desc->u16[0x10/2] = arg9
chooser_desc->u16[0x12/2] = arg10

return chooser_desc
```

      - `grid_w = 0x14`
      - `grid_h = 0x0B`
      - `chooser_flags`
      - `stack_arg | 0x0200`
      这组参数 materialize 成可直接喂给 `0x080C6478 / 0x080C609C` 的 chooser descriptor
  - `0x080C6478(seed_cell, arg1, arg2, arg3, arg4, arg5, callback)`：
    - 当前也已可直接 exact：
      - **thin chooser-runner wrapper over `0x080C609C`**
    - exact flow：

```text
0x080CFD14(seed_cell, &stack_arg_pack, &stack_seed_state, 0x14)

stack[0] = arg4
stack[4] = arg5
stack[8] = callback

return low16(
    0x080C609C(
        seed_cell,
        arg1,
        arg2,
        arg3,
        arg4,
        arg5,
        callback
    )
)
```

  - `0x080CFD14(dst, src, size)`：
    - 当前也已可直接 exact：
      - **shared memcpy helper**
    - raw 行为就是：
      - 尽量走 16-byte 与 4-byte block copy
      - 尾部再按 byte 补齐
    - 因而在 battle chooser family 里，它只承担：
      - `0x080BC7CC` 侧的 `stack[0x24] -> stack[0x38]` seed-state copy
      - `0x080C6478` 侧的 `stack_arg_pack -> stack_seed_state` copy

  - `0x080C609C(seed_cell, arg1, arg2, arg3, arg4, arg5, callback)`：
    - 当前也已可直接 exact：
      - **battle chooser local state runner**
    - 它只被 `0x080C6478` 调用。
    - exact flow：

```text
triple = {arg1, arg2, arg3}

flags  = 0x080D17F0(&triple)
grid_w = 0x080D182C(&triple)
grid_h = 0x080D1818(&triple)
0x080D1840(&triple, &seed_xy)

0x080C5FD0(
    &local_state,
    seed_xy.x,
    seed_xy.y,
    seed_cell,
    seed_cell,
    0,
    flags
)

0x080CBB34(&local_state, callback)

if flags & 0x0100:
    input_mode = flags & 0x00FF
else:
    input_mode = (0x0201C2C0 != 0) ? 6 : 8

if flags & 0x0200:
    local_state.u16[0x0A/2] &= 0xFDFF
    input_mode = 6
else:
    wait until 0x0807F5F0() == 0

loop:
    0x08071500(1)
    0x08001950(0)

    if 0x0201C2C0 != 0:
        0x0201C2C0 = min(0x3C, 0x0201C2C0 + 1)
        0x08091C04(0x0201C2C0)

    raw_event = 0x080010CC(0, 0x0F, input_mode)
    local_state.u16[0x08/2] = raw_event & 0x080D1804(&triple)

    switch local_state.u16[0x08/2]:
        case 1:
            0x0807F804()
            0x080CBB34(&local_state, callback)
            0x02022618 = local_state.u16[0x04/2]
            return local_state.u16[0x04/2]

        case 2:
            0x0807F7EC()
            0x02022618 = local_state.u16[0x04/2]
            return 0xFFFF

        case 0x40:
            # row-up with wrap
            local_state.u16[0x06/2] =
                (0x080CBFB0(local_state.u16[0x04/2], grid_w) != 0)
                ? local_state.u16[0x04/2] - grid_w
                : local_state.u16[0x04/2] + grid_w * (grid_h - 1)
            goto callback_phase

        case 0x80:
            # row-down with wrap
            local_state.u16[0x06/2] =
                (0x080CBFB0(local_state.u16[0x04/2], grid_w) == grid_h - 1)
                ? 0x080CC028(local_state.u16[0x04/2], grid_w)
                : local_state.u16[0x04/2] + grid_w
            goto callback_phase

        case 0x20:
            # col-left with wrap
            local_state.u16[0x06/2] =
                (0x080CC028(local_state.u16[0x04/2], grid_w) != 0)
                ? local_state.u16[0x04/2] - 1
                : local_state.u16[0x04/2] + grid_w - 1
            goto callback_phase

        case 0x10:
            # col-right with wrap
            local_state.u16[0x06/2] =
                (0x080CC028(local_state.u16[0x04/2], grid_w) == grid_w - 1)
                ? local_state.u16[0x04/2] - (grid_w - 1)
                : local_state.u16[0x04/2] + 1
            goto callback_phase

        case 4, 8, 0x0100, 0x0200, 0x0400, 0x1000, 0x2000:
            goto callback_phase

        default:
            continue loop

callback_phase:
    if 0x080CBB34(&local_state, callback) != 0:
        0x02022618 = local_state.u16[0x04/2]
        return local_state.u16[0x04/2]

    local_state.u16[0x04/2] = local_state.u16[0x06/2]
    continue loop
```

  - `0x080C5FD0(local_state, seed_x, seed_y, current_cell, next_cell, event_code, aux_word)`：
    - 当前也已可直接 exact：
      - **battle chooser local-state seed helper**
    - exact flow：

```text
local_state->u16[0] = seed_x
local_state->u16[1] = seed_y
local_state->u16[2] = current_cell
local_state->u16[3] = next_cell
local_state->u16[4] = event_code
local_state->u16[5] = aux_word
return local_state
```

      - `+0x00` = current cursor x
      - `+0x02` = current cursor y
      - `+0x04` = current packed cell / callback result code
      - `+0x06` = pending packed cell
      - `+0x08` = masked raw event code
      - `+0x0A` = callback-side auxiliary parameter / flag word
    - **battle chooser local callback over `0x080C609C` local chooser-state**
  - exact flow：

```text
event = local_state->u16[8]

if event == 1:
    local_state->u16[4] = local_state->u16[4] + 0x03E8
    return 0

if event == 8:
    local_state->u16[4] = 1
    return 1

x = 0x080CC028(local_state->u16[6], 0x14)
y = 0x080CBFB0(local_state->u16[6], 0x14)
changed = 0

if event == 0x0100:
    x = x + 1
    if y == 10:
        x = x + 1
    if x > 0x13:
        x = 0
        y = y + 1
    if y > 0x0A:
        y = 0
    0x080B60D0(0x02013400, 0x24)
    0x0805F5B4(&x, &y, local_state->u16[0x0A/2], 0)
    local_state->u16[6] = x + 0x14 * y
    changed = 1

elif event == 0x0200:
    x = x - 1
    if y == 10:
        x = x - 1
    0x080B60D0(0x02013400, 0x24)
    0x0805F5B4(&x, &y, local_state->u16[0x0A/2], 1)
    local_state->u16[6] = x + 0x14 * y
    changed = 1

elif event == 4:
    0x080B60D0(0x02013400, 0x22)
    0x080BDA24(0x02022414)
    0x080B62BC(0x020220BC)
    wait until 0x0807F5F0() != 0
    wait until 0x0807F5F0() == 0
    wait until 0x0807F5F0() != 0
    0x080B61A8(0x020220BC)
    0x080BF0F8(0x020223D8)
    return 0

else:
    if event & 0x00F0:
        0x080B60D0(0x02013400, 0x24)

    if (y == 4 and event == 0x40) or \
       (y == 0 and event == 0x80) or \
       (y == 5 and event == 0x80) or \
       (y == 10 and event == 0x40):
        changed = 1

    if y == 10 and (x & 1) != 0:
        if event == 0x10:
            local_state->u16[6] = local_state->u16[6] + 1
            x = x + 1
            if x > 0x13:
                x = 0
                local_state->u16[6] = 0x00C8
            changed = 1

        elif event == 0x20:
            local_state->u16[6] = local_state->u16[6] - 1
            x = x - 1
            changed = 1

        elif event == 0x80:
            local_state->u16[6] = 0x080CC028(local_state->u16[6], 0x14)
            y = 0
            changed = 1

        elif event == 0x40:
            local_state->u16[6] =
                0x080CC028(local_state->u16[6], 0x14) + 0x00B4
            y = 9
            changed = 1

if changed != 0:
    0x080BDA24(0x02022414)

0x080BF110(0x020223D8, x, y)

debounce = 0
if event == 0x0080:
    debounce = ((x & 1) != 0 and y == 9) or ((x & 1) == 0 and y == 10)
elif event == 0x0040:
    debounce = (y == 0)
elif event == 0x0010:
    debounce = (y == 10 and x in {0x12, 0x13})
elif event == 0x0020:
    debounce = (x == 0)

if debounce:
    while 0x0807F5F0() == event:
        pass

return 0
```

  - 另外，`0x080BC2B5` 里 `event == 0x0200` 分支后面那两段：
    - `0x080BC428 .. 0x080BC440`
    - `0x080BC444 .. 0x080BC450`
    当前 binary 中都没有 incoming branch，因而不属于 reachable raw flow；工程实现不应把它们当 active underflow-wrap 分支。

    - `event == 1` = ordinary map-cell confirm，写 `0x03E8 + packed_cell_index`
    - `event == 8` = special non-cell exit，写 `1`
    - 其余路径都只负责更新 chooser cursor / packed cell，并最终返回 `0`

#### 戦場計略 / 工兵 / 退却 / 決戦

战场内可见命令目前至少已经切成下面四个家族。

##### 工兵 / 设施布置

- `0x08048C61(mode)`：
  - 是 shared battle-side engineering dispatcher
  - `0x08048D09 -> 0x08048C61(0)` 走 **落し穴**
  - `0x08048D19 -> 0x08048C61(1)` 走 **柴草**
  - common gate 会先过：
    - `0x0803F000`
    - `0x0803EF78`
    - `0x0803E6FC() == 0`，也就是 family-0 hidden exact/trigger pair 当前无 occupied slot
    - `0x08040748`
    - `0x08048981`
  - 先从当前 battle-side candidate list 里挑出可执行 officer，再按 `mode` 分发到 `0x08048899` 或 `0x08048BC5`

- `落し穴` family：
  - `0x08048899(officer)` 是 top-level handler
  - caller-side 提示：
    - `0x081E46DC = 落し穴を造りますか？`
  - `0x08006BAC(officer)` 会先被压成四档 placement count：
    - `== 100 -> 5`
    - `98..99 -> 4`
    - `94..97 -> 3`
    - `<= 93 -> 2`
  - 若 `0x08009070(officer) != 0 && 0x0805BE21(officer) == 0`，走人控放置链 `0x080484F9(count)`
  - 否则走 AI 放置链 `0x080485B1(count)`

- `0x080484F9(count)`：
  - 是人控 **落し穴** placement runner
  - 用 `0x08036391 + 0x080BED01(0x020223D8, &x, &y)` 取 battle-side coordinate picker
  - 每次选中格子都先过 `0x0803E63D(x, y)`：
    - 先要求 fixed placement-template byte `== 7`
    - 再要求 `0x0803E398(x, y) == 0`
    - 再要求 `0x0803ED08(x, y, tag)` 在 `tag in {1, 6, 2, 3}` 里至少命中一项
  - 成功后执行：
    - `0x0803E3FC(x, y, 1)`
    - `0x08035C91(x, y)`
  - 然后 `count -= 1`，直到 count 用完
  - `0x08035C90(x, y)` 现在也可直接 exact：
    - `occupant = 0x0803DF98(x, y)`
    - 若 `occupant != 0xFFFF`，先 `0x080BB540(0x020221FC, occupant)`
    - 再统一 `0x080355B4(x, y, 4)`

- `0x080485B1(count)`：
  - 是 AI **落し穴** placement runner
  - exact flow：
```python
current = 0x08040110(0)
cur_x, cur_y = get_unit_xy(current)
0x0802D12D(3, cur_x, cur_y, &ref_x, &ref_y)
table_ptr = 0x081E3780

for y in range(11):
    for x in range(20):
        idx = y * 20 + x
        if table_ptr[idx] != 0 or 0x0803E63D(x, y) == 0:
            0x0200F03C[idx] = 0xFFFF
            continue
        d_ref = 0x0802CA2C(x, y, ref_x, ref_y)
        d_cur = 0x0802CA2C(x, y, cur_x, cur_y)
        base_score = d_cur + 2 * d_ref
        rand_term = 0x08071500(6) + 0x0A
        0x0200F03C[idx] = 0x0807104C(base_score, rand_term, 0x0A)

while count != 0:
    best_idx = argmin_non_ffff(0x0200F03C[0:220])
    if best_idx == 0xFFFF:
        break
    best_x = best_idx % 20
    best_y = best_idx // 20
    0x0803E3FC(best_x, best_y, 1)
    0x0200F03C[best_idx] = 0xFFFF
    count -= 1
```

- `柴草` family：
  - `0x08048BC5(officer)` 是 top-level handler
  - caller-side 提示：
    - `0x081E46F8 = 柴草を仕掛けますか？`
  - 若 `0x0805C5DD(officer) != 0 && 0x0805BE21(officer) == 0` 且确认接受，走人控链 `0x08048A29`
  - 否则走 AI 链 `0x08048B25`

- `0x08048A29`：
  - 是人控 **柴草** placement runner
  - exact flow：
```python
0x08001368(0x160, 0x08280008, 0x10)
0x08036390()

while True:
    x, y = 0x080BED00(0x020223D8)
    chooser_rc = 0x080BC7CC(&x, &y, 0x081E46F4, 3, stack_arg=1)
    if 0x0803E63D(x, y) == 0:
        continue

    0x0803E5D1(x, y, 1)
    0x080BE048(0x020223D8, 0)

    for idx in range(7):
        proj_x, proj_y = x, y
        if 0x0803F7B8(&proj_x, &proj_y, idx) != 0:
            0x08035D20(proj_x, proj_y, idx)

    0x0807F6E0()
    0x0807F768(2)
    break

0x08035D98()
0x080BE048(0x020223D8, 0)
```
    - `0x08035D20(x, y, idx)` = local-coordinate straw-pattern materializer：
      - 先经 `0x080363A8` 把 `(x, y)` 转成 `0x020223D8` local 坐标
      - 然后用 `tile_attr = idx + 0x21` 固定落 `0x08001630(local_x * 8, local_y * 8, 0x6400, tile_attr, 0x04000000)`
    - `0x08035D98()` = fixed clear wrapper：`0x080015B0(0x21, 7)`

- `0x08048B25`：
  - 是 AI **柴草** placement runner
  - exact flow：
```python
table_ptr = 0x081E3780
for y in range(11):
    for x in range(20):
        idx = y * 20 + x
        if table_ptr[idx] != 0:
            continue
        if 0x0803E63D(x, y) == 0:
            continue
        if 0x08071468(0x0A) == 0:
            continue
        0x0803E5D1(x, y, 1)
        return
```
  - 其中实际扫描顺序也已写死：
    - 外层 `y = 0..10`
    - 内层 `x = 0..19`
    - 每格先消费 `0x081E3780[idx]`

- shared trap / straw state helpers：
  - `0x0803E1F5` 现在已可 final 到 **two-family interleaved five-slot pair helper**：
    - `family_flag == 0`：
      - `x_base = 0x0200F41E`
      - `y_base = 0x0200F41F`
      - 实际按 `idx = 0..4` 访问 `x_slot[idx] / y_slot[idx]`
    - `family_flag != 0`：
      - `x_base = 0x0200F428`
      - `y_base = 0x0200F429`
      - 同样按 `idx = 0..4` 访问 interleaved five-slot pair
    - `action == 0` = query exact `(x, y)` match
    - `action == 1 && submode == 0` = clear first matching slot
    - `action == 1 && submode != 0` = add into first empty slot
    - `action == 2` = return occupied-slot count
    - `action == 3 || action == 4` = early-return `1` iff any occupied slot exists
  - exact flow：

```text
occupied = 0
for idx in 0..4:
    if family_flag == 0:
        px = 0x0200F41E + idx*2
        py = 0x0200F41F + idx*2
    else:
        px = 0x0200F428 + idx*2
        py = 0x0200F429 + idx*2

    if *px != 0xFF:
        occupied += 1

        if action == 3 or action == 4:
            return 1

        if *px == x and *py == y:
            if action == 0:
                return 1
            if action == 1 and submode == 0:
                *px = 0xFF
                *py = 0xFF
    else:
        if action == 1 and submode != 0:
            *px = x
            *py = y
            break

if action == 0 or action == 3 or action == 4:
    return 0
return occupied
```

  - wrapper family 现在也已能直接并回：
    - `0x0803E398(x, y)` = family-0 gated query wrapper

```text
if 0x0803F000() != 0:
    return 0
if 0x0803EF78() != 0:
    return 0
if 0x0803FE74() != 0:
    return 0
return 0x0803E1F4(x, y, 0, 0, 0)
```

    - `0x0803E3FC(x, y, submode)` = family-0 add/clear wrapper

```text
return 0x0803E1F4(x, y, 1, submode, 0)
```

    - `0x0803E6FC()` = family-0 occupied-slot count wrapper

```text
return 0x0803E1F4(0, 0, 2, 0, 0)
```

    - `0x0803E728(x, y)` = family-1 query wrapper

```text
if x == 0xFF:
    return 0
return 0x0803E1F4(x, y, 0, 0, 1)
```

    - `0x0803E771(x, y, submode)` = family-1 add/clear wrapper

```text
return 0x0803E1F4(x, y, 1, submode, 1)
```

    - `0x0803E7A8()` = family-1 any-occupied predicate

```text
return 0x0803E1F4(0, 0, 3, 0, 1)
```

    - `0x0803E7D4()` = family-0 any-occupied predicate

```text
return 0x0803E1F4(0, 0, 4, 0, 0)
```
  - `0x0803E5D1(x, y, submode)` 仍是 family-0 slot0 的 direct writer/clearer：
    - `submode != 0` 时：`0x0803FE28(1)` 后写 `slot0 = (x, y)`
    - `submode == 0` 时：`0x0803FE28(0)` 后清 `slot0 = (0xFF, 0xFF)`

```text
if fixed_placement_template[y * 20 + x] != 7:
    return 0
if 0x0803E398(x, y) != 0:
    return 0
if 0x0803ED08(x, y, 1) != 0:
    return 1
if 0x0803ED08(x, y, 6) != 0:
    return 1
if 0x0803ED08(x, y, 2) != 0:
    return 1
if 0x0803ED08(x, y, 3) != 0:
    return 1
return 0
```

    - **fixed-template tag `7` + no exact trap marker + terrain-tag family `{1,6,2,3}` 的 engineering placement predicate**
    - `0x0200F41E .. 0x0200F427` = family-0 hidden interleaved five-slot pair
    - `0x0200F428 .. 0x0200F431` = family-1 hidden interleaved five-slot pair
    - family-0 的 slot0 (`0x0200F41E / +0x1F`) = direct engineering-center / exact trigger slot
    - `0x0200F3EC + 0x32 / +0x33` = presenter-side exact-location byte list
    - `0x0200F3EC + 0x3C / +0x3D` = presenter-side nearby-hint byte list
  - 其中前两组是 helper family 的 hidden work slots，后两组是 battle tooltip / overlay presenter arrays
  - `0x0803CB11(mode)` 已直接证明 presenter 分层：
    - `mode == 0` 读 `0x0200F3EC + 0x32 / +0x33`
    - `mode != 0` 读 `0x0200F3EC + 0x3C / +0x3D`
  - `0x0803FE48()` = exact 的 raw battle-work bit predicate：
    - `return (((0x0200F3EC.u16[0x12/2] >> 8) ^ 1) & 1)`
  - `0x0803FE74()` = exact 的 raw battle-work bit predicate：
    - `return (0x0200F3EC.u16[0x12/2] & 0x0100)`
  - `0x0803E4C4(out_x, out_y)` = presenter-side exact-location slot0 getter：
    - 若 `0x0803FE48() != 0`，则写 `(0xFF, 0xFF)`
    - 否则写 `0x0200F3EC + 0x32 / +0x33`
  - `0x08048D29(x, y, attr)` 会把 real trap coordinate 投影成“附近疑似位置”：
    - 若 `rand(attr - 10) != 0`，直接落回原格
    - 否则经 `0x0802E0D5 / 0x0803F7F1 / 0x0803DAFC / 0x0803E029` 搜附近可用格
    - 最终用 `0x0803E771(out_x, out_y, 1)` 写 hint marker
  - 因此最稳的高层读法是：
    - `0x0200F3EC + 0x32 / +0x33` 保存 **落し穴 exact-location presenter list**
    - `0x0200F3EC + 0x3C / +0x3D` 保存 **落し穴 nearby-hint presenter list**
    - family-1 (`0x0200F428 .. 0x0200F431`) 很高概率是 `0x08048D29` 产出的 hidden nearby-hint source list
    - family-0 (`0x0200F41E .. 0x0200F427`) 是 `落し穴 / 柴草` 共用的 hidden exact/trigger work family；其中 slot0 才是直接被 `0x0803E5D1` 写入的 engineering-center slot

- `0x0804B615`：
  - 是 battle cursor / tooltip side 的 trap-info family
  - 若 `0x0200F450[2] > 2`：
    - 先 `0x0803CCD9`
    - 再扫描 `0x0200F3EC + 0x3C / +0x3D` 的 nearby-hint 五项坐标
    - 通过 `0x080BC7CD(..., 0x080DF270)` + `0x0803CCED`
    - 文案是：`落し穴はこの辺りと...`
  - 否则：
    - 先走 `0x0803FE74 / 0x0803E4C4 / 0x0803CE79 / 0x0803CE89`
    - 文案是：`0x080DF290 = 柴草を仕掛けた場所です`
    - 再走 `0x0803CD01 / 0x0803CD15`
    - 扫描 `0x0200F3EC + 0x32 / +0x33` 的 exact-location 五项坐标
    - 文案是：`0x080DF2A8 = 落し穴を仕掛けた場所です`
  - 这说明 `落し穴 / 柴草` 在 battle scene 内还有独立的 info / tooltip families，不只是 placement apply-tail

- shared engineering dispatcher
- human placement runner
- AI placement runner
- trap-state / tooltip overlay family

- `門の修復` 也属于 outside-menu family：
  - `0x080323C4`：
    - 是 top-level confirm / gate / apply wrapper
    - 直证文本：
      - `0x081E36DC = 門を修復します\n%s`
      - `0x081E1A64 = よろしいですか？`
    - exact gate 现已收紧到：
      - `!0x0805BE20(actor)`
      - `0x0805C5DC(actor)`
      - `0x0201059C` confirm runner 未被取消
  - `0x0803241C`：
    - 是 `0x02013400` message-id `0x17` gate presenter / pre-apply quote runner
  - success path `0x0803247E..0x0803252A`：
    - 用 `0x0805BF44(actor) >> 1` 作为 random gate
    - `tier = 0x08071500(3) + 1`
    - `0x0803EF30(tier)` 不是什么黑盒派生，而是：
      - `gate_state = min(0x081E3938[current_battle_city], gate_state + tier)`
    - `0x0805B88C(actor, tier + 2)` 记 actor-side battle cost
    - `0x081E36F0 = 門の防御度が%dに%s`
    - `0x0802D350(ax, ay, &gate_x, &gate_y)` 现在也可直接 exact：
      - 它只是 `0x0802CEFC(ax, ay, &gate_x, &gate_y, callback = 0x0802D31D)` 的 thin wrapper
      - `0x0802D31D(x, y)` 的 callback 语义就是 `0x0803ED08(x, y, 0x0D) != 0`
      - `0x0802CEFC` 会 full-scan `20x11` grid，筛出 callback 接受的格，并取 **hex-distance 最小** 的一格写回 `(gate_x, gate_y)`；同距离时以 `0x08071468(0x32)` 做 50% tie-break
    - 最终由 `0x08037330(..., 1)` 写回 gate-state
  - failure path：
    - `0x081E3704 = 門の修復に失敗%s`
    - `0x08032548 -> 0x0805B88C(actor, 1)` 仍会记录一次 actor-side battle cost
  - success / failure 的公共尾部都是：

```text
0x08032562  0x0805B044(actor)
0x0803256C  0x0805C194(actor, current_readiness)
0x08032570  return 0
```

    - 因而 `修復` 失败不是无消费返回；两支都会结束本单位本次行动

##### 战场主命令表

- `0x081E373E` 现在已可 final 落成 **11-entry battle command descriptor table**。
- exact layout：

```text
halfword command_ids[11] = 0,1,2,3,4,5,6,7,8,9,10
thumb_dispatch_entries[11] =
  0x08056E5D
  0x08058EE9
  0x0805A529
  0x080311A5
  0x08032239
  0x080323C5
  0x08032A95
  0x0804B339
  0x0804B5FD
  0x0804B615
  0x0804BAC5
```

- `0x081E3754` 就是这张 descriptor table 的 pointer half；`0x08032EF0` 取出的 `dispatch_ptr` 直接来自这里。
- 后文若写成 even code-entry（如 `0x080311A4`、`0x08032238`、`0x080323C4`），那只是把对应 Thumb entry 做了 `& ~1`；**odd Thumb entry / even code entry 指向的是同一条 family，不是两条不同命令。**
- 因而 top-level battle command 的 unified binding 现在可直接一次性写死为：

```text
index 0  = 計略  dispatch=0x08056E5D  code=0x08056E5C
index 1  = 退却  dispatch=0x08058EE9  code=0x08058EE8
index 2  = 停戦  dispatch=0x0805A529  code=0x0805A528
index 3  = 消火  dispatch=0x080311A5  code=0x080311A4
index 4  = 寝返  dispatch=0x08032239  code=0x08032238
index 5  = 修復  dispatch=0x080323C5  code=0x080323C4
index 6  = 罵声  dispatch=0x08032A95  code=0x08032A94
index 7  = 情報  dispatch=0x0804B339  code=0x0804B338
index 8  = 委任  dispatch=0x0804B5FD  code=0x0804B5FC
index 9  = 罠    dispatch=0x0804B615  code=0x0804B614
index 10 = 出陣  dispatch=0x0804BAC5  code=0x0804BAC4
```

- `0x08032EF0` 会用 `count = 11` 整张表建 battle command menu。
- `0x0802C85C` 不复用 `0x081E373E`；它自己的 command-id table 已 exact 为 `0x081E361C = 20,21,22,23,24,25,26`，dispatch 仍走独立的 `0x081E362C` handler table。
- 因而工程上应把它理解成：
  - **shared battle command-label atlas**
  - 而不是“primary menu 与 enemy-target menu 共用同一张 `command_id` 表”或“共用同一组 handler”
- `0x08032C24(current_selected, out_flags)` 现在也已 exact 到 11-slot availability builder：

```text
slot 0  = index 0 / 0x08056E5D  = always 1
slot 1  = index 1 / 0x08058EE9  = always 1
slot 2  = index 2 / 0x0805A529  = 0x0803F000() != 0 && 0x0805BEA8(current_selected) != 0
slot 3  = index 3 / 0x080311A5  = 0x0803EF78() != 0 && 0x0805C614(current_selected) != 0
slot 4  = index 4 / 0x08032239  = !0x0803EF78() && 0x0805C598(current_selected) != 0
                                     && !(0x0803F000() == 0 && 0x08040834(0x0805BC24(current_selected), 0, 0) == 5)
slot 5  = index 5 / 0x080323C5  = 0x08032334(current_selected) != 0
slot 6  = index 6 / 0x08032A95  = 0x0803F000() != 0 && 0x0804DE70(current_selected, 0) != 0
slot 7  = index 7 / 0x0804B339  = always 1
slot 8  = index 8 / 0x0804B5FD  = always 1
slot 9  = index 9 / 0x0804B615  = !0x0803EF78() &&
                                     (
                                       (0x0200F3EC[0x10] != 0
                                        && 0x0803FF80(0x0200F450[2]) == 1
                                        && 0x0803E7A8() != 0)
                                       ||
                                       (0x0200F3EC[0x10] == 0
                                        && (
                                             0x0803E7D4() != 0
                                             ||
                                             (0x0803FE74() != 0 && 0x0803E4C4(tmp_x, tmp_y) != 0 && tmp_x != 0xFF)
                                           ))
                                     )
slot 10 = index 10 / 0x0804BAC5 = 0x0803F000() != 0 && 0x0200F450[2] == 0
```

- top-level battle command menu 的 visibility matrix 已切开；剩余重点转向 battle runtime / movement / damage 公式。
- `0x08032EF0` 的 post-select flow 现在也已 exact：

```text
visible_choice = 0x080BF360(...)
if visible_choice == 0xFFFF:
    goto epilogue

command_id = first enabled slot whose visible order matches visible_choice
if !0x08032B44(command_id):
    goto rebuild_menu

dispatch_ptr = 0x081E3754[command_id]
handler_r0 = dispatch_ptr()

epilogue:
    pop saved_lr into r0
    bx r0
```

- 指令级复核补齐了以下实现细节：
  - `0x08032C24` 的 available count 写到栈上 `sp+0x12`，32EF0 后续映射只遍历
    11 个 flags；Python 会校验 count 等于非零 flag 数，且 slot `0/1` 必须非零
  - `0x080BF360` 返回的是 **visible order**，不是 raw command id；32EF0 从 slot 0
    起扫描 enabled flag，把第 `visible_choice` 个 enabled slot 转成 command id
  - `0x08032B44` 返回 `0` 时跳回 `0x08032F2C`，不重跑 availability builder；
    下一次 `0x080BF360` 的 seed 是刚被拒绝的 visible choice
  - menu cancel 在 `0x08032F6C` 装入 literal `0xFFFF` 作为内部分支值，但最终
    epilogue 会覆盖它
  - accepted command 通过 `0x080CBB40 = bx r4` 调用 table 中的 odd Thumb pointer，
    handler 返回到 `0x0803302B` 后，`0x0803302E pop {r0}; 0x08033030 bx r0`
    用 saved LR 覆盖 handler `r0`。唯一 caller 是 `0x0804BC7A`，所以 cancel 和
    handler 路径都以 `r0=0x0804BC7F` 返回；BC54 不使用该值，再调用 `0x0804AE20`
- Python `gba_battle_primary_command_dispatcher_08032ef0` 已按上述规则可执行，
  `gba_battle_primary_command_predispatch_08032b44` 也直接执行 command `1` 的
  reverse city-list scan、owner/neutral gate、battle-class `0` gate和拒绝分支。
  availability、UI local 坐标和 visible choice 仍是显式下层输入；选中后可以在
  `handler_call_trace_080cbb40` 与 `executable_handler_call_080cbb40` 中二选一。
  executable 模式会执行 11 个真实顶层 wrapper，并记录 runtime-A、runtime-B、
  battle-global、current-city/current-battle work、init-work、route-work、单位坐标/朝向/
  兵力/readiness/flags 与 RNG 的前后差分。choice 越界、表计数不一致、handler
  id/pointer 不一致、分支所需的显式下层结果缺失或输入耗尽均报错。
- 32EF0 本体没有 readiness/action-ended、位置、朝向、目标、命中、伤害、接触、
  地形、route-work、runtime-A/B 或 battle-global 写入；这些状态只可能由被选中的
  handler 改变。focused raw diff 对 cancel/显式无副作用 handler 固定
  runtime-A、runtime-B、init-work、`0x02013500`、selected、XY、readiness 与
  `flags1a` 全部不变。
- ROM 证据：
  - direct BL caller 只有 `0x0804BC7A -> 0x08032EF0`
  - `0x08032B44..0x08032C24` SHA-256 =
    `a34efd43eb2c122377ccf087f201a272d538ae69a6a470187b28541f2775162b`
  - `0x08032C24..0x08032EF0` SHA-256 =
    `1d076d5453886edc1086ed18c506e23f704b59443da4a394033a35c81b078497`
  - `0x08032EF0..0x08033038` SHA-256 =
    `82ecb3d6d8e5228e6a4dc7e30698c495ed1e5a143f8891b337f8d9fd71e743fc`
  - `0x081E373E..0x081E3754` SHA-256 =
    `88a381d1dbffb097497f610d58fd3d8b22c4cf4ff5357d9194e1f3e7accf2597`
  - `0x081E3754..0x081E3780` SHA-256 =
    `64598203401791b307c84c68955bd9771ff06642241a33b8f24c70b230e0a219`
- `0x08032B44` 的 8 个 Thumb BL 顺序：

```text
08032B5E->080AC36C  08032B82->080A8960  08032B8E->08006F48
08032BAC->080AA7C8  08032BE2->0805C558  08032BF6->0805C8F0
08032C00->0807F5B0  08032C04->080B1590
```

- `0x08032EF0` 的 7 个 Thumb BL 顺序：

```text
08032F0A->0805A780  08032F16->080363A8  08032F24->08032C24
08032F54->080BF360  08032F62->080BC254  08033008->08032B44
08033026->080CBB40
```

##### 11 个 primary handler 的顶层可执行边界

- `0x081E3754` 的 11 个 odd Thumb pointer 均已固定到完整函数体，不再只记录首段
  `0x40` byte anchor。以下区间使用“入口到下一函数入口”的完整 ROM bytes；末尾对齐
  `mov r0,r0` 也包含在区间内：

```text
計略  08056E5C..08056FC0  sha256=790b9a2b87c1d0c2f84aa11926d4d71bf8a22911012e277440604d65b5c6d94e
退却  08058EE8..08058F38  sha256=53d5d32534de5869ca8674584a2c181aba30760d8978eb9dc1e45e6f4cfecbc6
停戦  0805A528..0805A68C  sha256=4292b74c1f97c5c84306262d953d72f3dfcec579a53600f8bba8e0c29289e6f0
消火  080311A4..08031268  sha256=73a94c807155e9661077572599ecf11680cd5a66dd3343234dfb98498b885691
寝返  08032238..08032334  sha256=d8f805332bfa3cce1d56e2ed6d9a5acb3a138338df6c660abc1cbe23d6cfc3e0
修復  080323C4..08032588  sha256=7049551e82e280303c8c912da1394749592b094adc3fb296fd626a58f472de0f
罵声  08032A94..08032B44  sha256=dd15729d6cfb56df585bce4554854fc1712aacfe27605825f93fc92832fe9933
情報  0804B338..0804B3C4  sha256=e4aa998eb3d1971f48cf7426a51cb3c9c7ad9a284c93abc211283b0be0deb516
委任  0804B5FC..0804B614  sha256=8c5968492bbbd3a07aacfde75b7fc25d0dbafa0603af1b79322072de4c1e8c18
罠    0804B614..0804B774  sha256=beed353db436133cd1448f5fcb578aeee74c1b3c0ab459890256be470b95fee1
出陣  0804BAC4..0804BBF0  sha256=179091e50b0a21c6b45b24b1671d25ef1597bcc6aa4d904b5a6c05573cd87029
```

- full-ROM direct BL caller 集也已固定；空集表示只有 table/indirect 入口，不表示函数
  不可到达：

```text
08056E5C: none                    08058EE8: none
0805A528: none                    080311A4: 08022EA4
08032238: none                    080323C4: 080224A8,080225B0,08027B52
08032A94: none                    0804B338: 0804C052
0804B5FC: 0804C058               0804B614: 0804C06A
0804BAC4: 0804C070
```

- 每个完整函数体的 Thumb BL 顺序由 `battle_gameplay_audit.py` 逐项校验。关键顶层链为：

```text
08056E5C: 56C84,7F5B0,B1590,5A738,5A75C,363A8,BF360,BC254,CBB34
08058EE8: 5C558,57008,5815C,58E28
0805A528: 5A3B8,7F5B0,B1590,5A738,5A75C,363A8,BF360,BC254,CBB34
080311A4: 5B670,5BF44,5AEE8,5AF48,71468,3116C,5B044,5C194
08032238: 5BD18,321F8,BCC28,32218,3DF98,5BD18,32218,32064,32218,31D80,32218
080323C4: 7F5B0,5BE20,5C5DC,B0108,B60D0,5BF44,B6118,7F6A8,B60F8,
           71468,71500,3EF30,5B88C,3EEA8,7F5B0,B1540,5A738,5A75C,2D350,
           BF204,3EEA8,37330,5B88C,7F5B0,B15D0,5B044,5C194
08032A94: 5BD18,32A08,BCC28,32A34,3DF98,328EC,32A34,32A54
0804B338: D0888,BCC28,3DF98,4B2FC,473E8
0804B5FC: 4B554
0804B614: 3FF80,3CCD8,BC7CC,3CCEC,3FE74,3E4C4,3CE78,BC7CC,3CE88,
           3CD00,BC7CC,3CD14
0804BAC4: 40AC0,40834,7F5B0,B1590,3FE9C,3DD7C,7F5B0,B1590,A9E4,
           07AB4,7F5B0,B1590,4B7F4
```

- `計略` 的嵌套表已由 ROM bytes 固定为：
  - `0x081E4A14 = 11..19`
  - `0x081E4A28 = 0x08055085, 0x08054A49, 0x080538C1, 0x080554F9,
    0x0805582D, 0x08053171, 0x08055C31, 0x08056341, 0x08056BE5`
- `停戦` 的嵌套表已由 ROM bytes 固定为：
  - `0x081E4B48 = 27,28,29`
  - `0x081E4B50 = 0x08059655,0x08059C65,0x0805A245`
- 两张表都经 `0x080CBB34 = bx r1; mov r8,r8` 间接调用。Python 对稀疏
  availability 使用 visible order 映射；`計略` 九个 raw slot 均已可执行，其中
  `0x08056340` 落雷要求显式确认结果，且只在 ROM 会读取陈旧目标 scratch 的零候选
  分支要求显式提供 `0x020106A8[0]`；`停戦` 三条谈判本体均已进入 executable
  handler，仍允许显式 trace 作为隔离取证模式。

- 11 个顶层 wrapper 的 native `r0`：
  - `委任 / 0x0804B5FC` 原样返回 `0x0804B554` 的 `0/1`
  - 其余十条在各自 epilogue 前都固定为 `0`
  - 这些值随后仍被 `0x08032EF0` 的 saved-LR epilogue 覆盖，不会传给
    `0x0804BC54`
- 顶层 Python 行为边界：
  - `消火 / 寝返 / 修復 / 罵声` 执行现有精确 apply shell；`消火` 的
    `0x0803124A -> 0x0805B044`、`0x08031254 -> 0x0805C194`，`寝返` 的
    `0x08031D80` 下层，以及 `修復` 的 `0x08032562..0x0803256C` 都结束
    linked-root 行动：runtime-B `+0x16 = 0`，`+0x1A bit 0x80 = 1`
  - `情報 / 罠` 只记录 viewer/presenter 控制流，不写 gameplay state
  - `委任` 执行 same-mode gate、单单位 set/clear、`0x0804B3C4` 全委任以及
    `0x08040340(mode,0)` 退出判定，并同步 runtime-B raw mirror
  - `退却` 会按 current-city work `+0x10` 与 `0x0805C558(selected,0)` 精确选择
    `0x08057008 / 0x0805815C / 0x08058E28`；`0x08057008` 已执行原生确认门、
    mode-ring/selected 分流、action-end 与战略城市结算。`0x0805815C` 在 class
    `1/2/3/4/5` 均可继续执行人工取消、选城或
    `0x08057AA8 -> 0x08057A20 -> 0x0805E788` 通用无城 apply；bit `0x20` 非零还会在
    当前 mode ring 清空后调用严格
    `0x08057F54` 处理自动/委任或人控非委任的同侧 non-primary ring，再写 result
    bytes。`0x08058E28`
    二级分派和 `0x08058330` 完整控制流已执行；`0x08058D70` 无候选/取消、菜单非零的
    `0x0805899C` 待机武将子集，以及菜单零的
    `0x080585C0 -> 0x08058BAC` 全军 outer/shared/current-primary 桥均已执行。后继进入
    人控 non-primary support selector 时消费独立有序输入；缺失或多余输入在首写前
    拒绝。dynamic→single/tag-`0x0A`/no-city mixed successor 已按每颗 fresh root 的
    原生 selector/apply 接入；其余 `0x0805815C` 分支仍必须显式提供下层 trace
  - `出陣` 执行 `0x08040AC0 / 0x08040834` 容量、`0x0803DD7C` 配置格、
    `0x0800A9E4` 显式候选及 `0x08007AB4(...,0x80)` 过滤；非空时
    `0x0804B7F4` editor 结果仍必须显式提供

##### `0x08058E28` 普通退却二级分派与 `0x08058330` 非 active-head 路径

`0x08058E28` 没有语义参数；它在每个分支重新读取 `MEM16[0x0200FA3C]`。完整函数体
`0x08058E28..0x08058E88` 共 `0x60` 字节，SHA-256 为
`e196fba95505bec6b86f073236f8f156422af8eaa52c16707f585573ead0e1f5`；全 ROM 唯一
直接 BL caller 是 `0x08058F28`。完整 BL 顺序是：

```text
58E34 -> 5C558(selected, 0)
58E46 -> 5BEA8(selected)
58E58 -> 58D70(selected)
58E6A -> 58330(selected)
58E7A -> 5815C(selected)
```

literal `0x08058E60/0x08058E70/0x08058E84` 均为 `0x0200FA3C`；epilogue
`0x08058E7E: 80 bc 01 bc 00 47` 恢复 saved LR，不返回有语义的 `r0`。准确控制流为：

```python
selected = MEM16[0x0200FA3C]
if 0x0805C558(selected, 0) == 0:       # battle class != 0
    0x0805815C(selected)
elif 0x0805BEA8(selected) != 0:        # runtime-B +0x1A bit 0x20
    0x08058D70(selected)
else:
    0x08058330(selected)
```

`0x08058330..0x080583D0` 共 `0xA0` 字节，SHA-256 为
`b133f6d7dee7d351cc576c99841c20e0cb76af269a0215a3213a58675f7f665c`，唯一直接
caller 是 `0x08058E6A`。完整 BL 顺序为：

```text
5833E -> 58294   5836C -> 5B044   58376 -> 5C194   58382 -> 5ECA4
5838E -> AC458   583A4 -> 7F5B0   583A8 -> B1590   583C4 -> 5815C
```

它调用 `0x08058294(0x081E4A74)` 并把返回截为 u16：

- `0xFFFF`：立即返回，零 gameplay 写入；
- `0`：读取 `0x0805B044(actor)` 的 u8 readiness，执行
  `0x0805C194(actor, readiness)`，再执行 `0x0805ECA4(actor, 0)`；
- 其他值：调用 `0x080AC458(5, MEM8[0x0200F450+7])`；返回零只经
  `0x081E4A6C/0x081E1A94` presenter 后返回，非零才调用 `0x0805815C(actor)`。

`0x080583C8: 01 b0 90 bc 01 bc 00 47` 同样是 saved-LR/no-value epilogue。focused
raw diff 固定了菜单结果 `0` 的准确状态变化：linked root runtime-B `+0x16` readiness
被清零、`+0x1A bit 0x80` action-end 被置位，随后 `0x0805ECA4` 以 member-first/
root-last 顺序执行 `0x0805EA54` 战略结算并把单位位置移出战场；facing 保持，target、
hit、damage、contact 不写，route-work 不清，RNG 不调用。结算前先做完整
`0x0805ECA4` preflight，缺战略摘链证据时真实状态零写失败。取消、无候选以及仍开放的
`0x0805815C` lower trace 都经 runtime-A/B、city、battle/global/init、unit、route 与 RNG
快照证明零 gameplay 写入。

`0x08058D70..0x08058E28` 共 `0xB8` 字节，SHA-256 为
`25cae1319c36a2bbb14e107f0b36db709cb3cdbef43ecf1fce3dbfcdadcda07d`，唯一 caller
`0x08058E58`，BL 顺序为：

```text
58D80 -> AC458  58D96 -> 7F5B0  58D9A -> B1590  58DB0 -> 58294
58DDC -> 56FC0  58DE8 -> AC36C  58DF6 -> 585C0  58E0E -> 58BAC
58E1A -> 5899C
```

`0x080AC458(5,current-city)==0` 时只显示消息；否则调用
`0x08058294(0x081E4A8C)`。菜单返回 `0xFFFF` 直接返回，返回 `0` 时建立七项
selector-5 城市表并调用 `0x080585C0`，该函数返回零则返回、非零才调用
`0x08058BAC(actor)`；其他菜单值调用 `0x0805899C(actor)`。本层不直接调用 RNG。
当前严格 Python 执行 candidate-zero、menu-cancel、selected `0x0805899C` 和 selected
`0x080585C0 -> 0x08058BAC`。后者要求每个实际人工 selector 的独立显式结果；任何缺失
输入都在首个 gameplay 写入前拒绝。

这里不得复用旧的 headless 默认选择。`0x080585C0..0x08058760` 的 SHA-256 为
`c8cc150f055bd5d6ee8abe4cbbbc9a0cdc979079619548ced4fcb094dc2abe9e`：同 owner 候选
tag 为 `0x0D`，中立候选 tag 为 `0x0F`，它始终调用人工 `0x080BF948`，向
`0x08058D70` 只返回“结果是否不等于 `0xFF`”的布尔值，不返回目标城市。更精确地说，
`0x08058730 -> 0x080BF948` 的返回 u8 只存入 `0x080585C0` 栈帧；
`0x08058738..0x0805874E` 只比较 `0xFF` 并形成 `0/1`，没有 battle-global、current-work
或 route-work 写入。caller `0x08058DF6` 只检查该布尔值，随后
`0x08058E0E -> 0x08058BAC(actor)` 仍只传原 actor。因此 BF948 选中的城市既不通过寄存器
也不通过已观察内存传给 shared tail；不能把它当成全军统一目标。
`0x080583D0..0x080585C0` 的 SHA-256 为
`766b5fecc17bf7b12f20caad4ab92080dc0ec456ab21ee9610ce533e948713d0`；它只有在
`0x0805C5DC(actor) != 0 && 0x0805BE20(actor) == 0` 时调用人工 `0x080BF7D8`，否则
调用自动 `0x08057944`。严格实现按这个 gate 分流；人工分支缺少 UI 结果时不能选择候选表
第一项，自动分支也不能消费人工结果。

`0x08058BAC..0x08058D70` 共 `0x1C4` 字节，SHA-256 为
`d5fc3405aaecd2241d19f7ebe9a01626850fe88ae623636495696a0e5fa6726a`。四个 direct
caller 为 `0x0804D28C/0x08050722/0x08058E0E/0x08058EDC`；关键 BL 顺序是：

```text
58BC6 -> 0A9E4(0x10)  58BEA -> AC36C(5)  58BFC -> 583D0(mode=1)
58C3E -> 588EC(each waiting officer)
58C60 -> 0A9E4(0x80)  58C84 -> AC36C(5)  58C8E -> A830C(city)
58CA8 -> 58B30 -> 58760 -> 411FC
58CD0 -> A8564  58CE2 -> A8608  58CEC -> A8644  58D02 -> A86E8
58D12 -> A85C4  58D24 -> A86A4                 # actor == FFFF
58D40 -> 56FC0  58D4E -> AC36C(5)  58D60 -> 58064(actor,list,0)
```

`selected_city` 初值为 `0xFF`。待机表非空时，mode-1 `0x080583D0` 的返回只供等待武将
批量 `0x080588EC`，并留在这个局部变量中；俘虏表非空且 city `+0x08` head 非
`0xFFFF` 时，`0x08058B30 -> 0x08058760` 另做一次目标选择，返回 `0xFF` 只跳过俘虏搬移。
`actor==0xFFFF` 才把待机分支留下的 `selected_city` 用作金粮目标；它仍为 `0xFF` 时改用
当前战斗城市。`actor!=0xFFFF` 不消费这两个目标，重新建立 selector-5 表并直接调用
`0x08058064(actor,list,0)`；第一次 `0x08057AA8` 的 `r3=1`，人工 `0x080BF7D8`
stack args 为 `(8,0)`。

`0x080411FC` 对 `0x0800A9E4(0x80)` 列表逐项调用 `0x08009D94`：从源城 captive
`+0x08` 链经 `0x080093C8` 摘除，再经 `0x080092FC` 插入目标链；势力首将或空链插头，
普通武将追加到尾。每项同步 runtime-A next、`+0x09` 目标城市、`+0x10` 置 `0x0200`
并清 `0x0800`。selector `0x80` 的候选来源严格是该城市 `+0x08` head 起始、沿 runtime-A
next 连接的 captive 链；`Officer.is_captured/city_id` 等 Python 高层字段不是候选来源，
也不得作为空链 fallback。focused fixture 把 city captive head 置 `0xFFFF`，同时保留一个
高层字段仍标为该城俘虏的陈旧对象，原生候选必须为空；正向 raw diff 固定
source/target captive head、完整链和中央表同步。
actor `0xFFFF` 金粮支路严格按 getter、subtract、getter、subtract、gold-add、food-add 顺序，
并同步 city object、0x5C record 与 43 条中央表；这些路径本身不调用 RNG。

玩家全军入口在状态副本上从相同 seed 完整预演后才写真实状态，提交后核对 RNG seed。
BF948 取消为零 gameplay 写入；正向 fixture 分别覆盖等待全表、单俘虏链、金粮和
current-root `0x08058064`，并固定 result `[5:7]=(1,2)`、route-work 和无关 battle global。

`0x0805899C..0x08058B30` 共 `0x194` 字节，SHA-256 为
`ea39b85135d9b4947b97c710b15c7a3aba4789bda8b7f7d75d429751486441be`；唯一直接 caller
为 `0x08058E1A`，完整 BL 顺序为：

```text
589AE -> 0A9E4   589C0 -> 7F5B0   589C4 -> B1590   589E4 -> 56FC0
589F2 -> AC36C   58A08 -> 7F5B0   58A0C -> B1590   58A2E -> 583D0
58A86 -> 7F5B0   58A98 -> AF9BC   58AA0 -> 473E8   58AB8 -> AD4B0
58B0C -> 588EC
```

关键 literal 为 `0x080589CC=0x0200F450`、`0x080589D0=0x020106A8`、
`0x080589D4=0x080E2110`、`0x080589D8=0x081E1AB8`、
`0x08058A78/0x08058ADC=0x02010A10`、`0x08058AD8=0x020106A8`、
`0x08058AE0=0x0201059C`、`0x08058AE4=0x0000FFFF`；saved-LR epilogue 是
`0x08058B28: 06 b0 80 bc 01 bc 00 47`。准确控制流为：

1. `0x0800A9E4(0x10,current-city,0x020106A8)` 建待机武将表；count 为零只显示消息并返回。
2. `0x08056FC0(local,7) -> 0x080AC36C(5,current-city,local)` 建城市表；count 为零只显示
   消息并返回。
3. `0x080583D0(actor,city-list,0)` 返回 `0xFF` 时直接返回。
4. 将 `0x02010A10[0..400]` 共 401 字节清零，调用
   `0x080AF9BC(0x020106A8,0x02010A10,count,0,0x0201059C)`，再调用 `0x080473E8`。
5. picker u16 返回 `0` 或 `0xFFFF` 时直接返回；其他返回先调用 `0x080AD4B0(0)`，然后
   从 index `0` 扫到 `wait_count-1`。每个 `0x02010A10[i] != 0` 的条目执行
   `0x080588EC(wait-list[i],target-city)`。

picker 返回和 bitmap 是两个独立数据源：ROM 只用返回值决定是否进入循环，循环内独立读取
bitmap；不得把返回值归一化为选中数量，也不得在正返回时补造 bitmap。Python 入口
`gba_battle_player_waiting_officer_subset_retreat_0805899c()` 因而要求显式
`waiting_subset_selection_080af9bc={return_u16,bitmap_u8}`，其中 bitmap 只在正返回且非
`0xFFFF` 时读取，长度必须等于 wait-count。

`0x080588EC..0x08058948` 共 `0x5C` 字节，SHA-256 为
`14e4c66a55349b5a4eddc8eb6526b9858f314fbf0fac059408a04f9b01cc4444`；直接 caller 为
`0x08026622/0x08058B0C/0x08058C3E`，BL 顺序为：

```text
58908 -> 097AC(current-city,officer)
58912 -> 5CD38(officer)
5891E -> 5BC70(officer,0)
58928 -> 5A924(officer)
58938 -> 5746C(officer,target-city,1)
```

literal `0x08058944=0x0200F450`；saved-LR epilogue 是
`0x0805893C: 01 b0 80 bc 01 bc 00 47`。严格 Python 持久化投影在 `0x080097AC` 摘除源城
战略链后重置 runtime-B，并在 `0x0805746C` 的追击/结算投影后经已闭合的 `0x08009924`
插入目标城战略链；`0x0805A924` 对未部署预备武将只作为瞬态接链，不制造 BattleUnit。

focused 前后差分固定：选中一名预备武将时 runtime-A、runtime-B 和源/目标城市的高层投影
发生变化，battle global、current-city work、route-work 及当前行动武将的位置、朝向、
readiness/target/hit/damage/contact 均不变。`0x0805899C` 本体没有直接 RNG 调用；每个
选中条目的 `0x080588EC -> 0x0805746C` 仍按其追击路径消费 RNG，单条 fixture 消费一次。
无待机武将、无城市、选城 `0xFF`、picker 返回 `0/0xFFFF` 均为零 gameplay 写入；正返回
缺 bitmap 在首写前拒绝。

Python 入口是 `gba_battle_player_normal_retreat_08058e28()`，顶层 key 为
`executable_normal_retreat_dispatch_08058e28`。它严格校验 `0x0200FA3C`、current work、
runtime-B record/table 与投影 class/bit20；仅 ROM 实际读取的菜单/scene 输入可出现，
未使用、多余或缺失输入在首个 gameplay 写入前失败。

##### `0x08057008` 即时撤退 apply tail

- 顶层入口是 `0x08058EE8` 的
  `current-city work[0x10] != 0 && 0x0805C558(selected,0) != 0 &&
  0x0805BC24(selected) == 0` 分支，另一个直接 caller 是 `0x08026496`。函数没有
  形参，当前武将固定读取 `0x0200FA3C`。
- `0x08057008..0x08057130` 的完整 SHA-256 为
  `4a9b9eb133e1920ebb3b8a078bc2fc0d612fe68820312a7a24923e7d84ba4a23`；
  全 ROM direct BL caller 为 `0x08026496/0x08058F08`。完整 BL 顺序为：

```text
57016->5BEA8  57030->5C5DC  57042->5BE20  57062->08034
5706C->7F5B0  57076->B0108  570A2->3FE9C  570C6->5A890
570D8->5B044  570E2->5C194  570EE->5ECA4  57108->5B044
57112->5C194  5711E->5ECA4
```

- 原生控制流可直接实现为：

```python
selected = MEM16[0x0200FA3C]
selected_bit20 = 0x0805BEA8(selected)  # runtime-B +0x1A bit 0x20

if 0x0805C5DC(selected) != 0 and 0x0805BE20(selected) == 0:
    # 08008034 / 0807F5B0 只构造并显示确认提示
    if 0x080B0108() == 0:
        return

if selected_bit20 != 0:
    current = 0x0803FE9C(MEM8[0x0200F452])
    while current != 0xFFFF:
        saved_next = 0x0805A890(current)
        0x0805C194(current, 0x0805B044(current))
        0x0805ECA4(current, 0)
        current = saved_next
else:
    0x0805C194(selected, 0x0805B044(selected))
    0x0805ECA4(selected, 0)
```

  因此只有 human 且 nondelegated 分支读取 `0x080B0108`；确认零在任何 gameplay
  写入之前返回。automatic/delegated 分支不读取确认结果，也不存在撤退城市、目标或
  失败时另选路径的输入。
- `0x0805ECA4..0x0805ED5C` 的完整 SHA-256 为
  `55cc3b51198cb7af905241191b586adfb625ff31e9776d582b1c84e8c11acfa6`；
  direct caller 为 `0x0802652E/0x080570EE/0x0805711E/0x08058382/0x08059848`。
  它先以 `0x0805A6B8(actor)` 取 linked root，再从 `0x0805AB40(root)` 开始；每次
  先保存 `0x0805AB40(member)`，再调用
  `0x0805EA54(member, 0x0200F450[7])`，全部 member 完成后最后调用
  `0x0805EA54(root, 0x0200F450[7])`。其 BL 顺序为：

```text
5ECBC->5A6B8  5ECC6->5AB40  5ECE6->5AB40  5ECF8->5EA54
5ED12->5A6B8  5ED20->5EA54  5ED36->08034  5ED40->7F5B0
5ED44->B1590
```

  第二参数为零时才执行末尾 presenter；它不改变 members-first/root-last 的战略
  结算顺序。`0x0805EA54 -> 0x08009924` 按已有 raw 链规则把每个武将插入
  `0x0200F450[7]` 当前战斗城市。
- `0x0805EA54..0x0805ECA4` 已按完整 apply body 接入。函数体 SHA-256 为
  `2662c73af0930c78da4755971130c05299c739cf4d9ee1761d6400c34ff97978`；九个
  direct caller 是
  `0x0804EBFA/0x0804EC0E/0x080573CE/0x0805ECF8/0x0805ED20/0x08072454/`
  `0x0808B150/0x0808B4F2/0x0808B52C`。完整 BL 顺序为：

```text
5EA6C->5A708  5EA7E->5BD98  5EA96->5A780  5EAA8->D0B78
5EABC->BBE48  5EAD6->BF110  5EADC->36544  5EAE8->BB540
5EAF2->35ED8  5EAFE->3E078  5EB0C->5A7C4  5EB1E->D0B78
5EB38->35E50  5EB42->5A708  5EB56->5C0DC  5EB68->5BD18
5EB72->3DA04  5EB80->5BD18  5EB8C->3D9B0  5EB9A->A86A4
5EBA4->5BEA8  5EBB6->5BD18  5EBC0->3D854  5EBCE->5BD18
5EBDA->3D800  5EBE8->A85C4  5EBEC->3F000  5EBFE->5BD18
5EC08->3DA04  5EC16->5BD18  5EC22->3D9B0  5EC30->A86A4
5EC3E->5E820  5EC48->5A708  5EC5A->5AA40  5EC6E->5AC1C
5EC7C->09924  5EC86->5CD38  5EC92->5C10C  5EC96->41028
```

- 参数是 `r0=u16 officer`、`r1=u8 city`，没有业务返回值。函数体不读取目标城 owner，
  不存在“同势力/异势力/中立”分支；它统一把 city 传给 `0x08009924`。目标城 owned
  head 为 `0xFFFF` 且 owner 为 `0xFF` 时，只有 `0x08009924 -> 0x080AC004` 会把城市
  owner 建成武将所属势力；目标城已有 head 时不会因 owner 不同而自动转属。Python
  因此不替它选城或改 owner，但要求 caller 已有 `0x080097AC/0x08009640` 等直接证据，
  且 actor 已从所有战略 raw owned 链移出；缺移出标记、仍在旧链、链损坏或 raw mirror
  不一致时在第一笔写入前失败，绝不把 `0x08009924` 扩成迁移 fallback。
- root 且 `0x0805BD98 != 0` 时，先经 `0x0803E078(actor,0)` 清原战场格；冲车/发石车
  的投影占格同样清成 `0xFFFF`。随后 `0x0805A7C4(actor,0xFF,0xFF)` 把 runtime-B
  `+0x0A/+0x0B` 置 `0xFF`。这些写入会改变 current-battle occupancy 与 unit 位置，
  但不改朝向。root 的 carried-resource 标志再决定 side-local 粮/金读取、清零和城市
  `0x080A86A4/0x080A85C4` 加法；`0x0040` 是粮分支，`0x0020` 是金分支，后者在
  `0x0803F000 != 0` 时还执行同一 side 的粮分支。member 不执行这些 root-only 写入。
- `0x0805E820..0x0805EA54` 的 SHA-256 为
  `075d2403f131915551f23dde2631f4ccbe899755acbd894b227799a02ea814ad`。
  它先无条件把 actor runtime-B `+0x12` 兵力清零，再检查 runtime-A `+0x10 bit
  0x0080`；命中时跳过全部城市换算，但兵力仍保持零。未命中时令
  `q=floor(old_troops/100)`：旧兵力非零且兵科为冲车/发石车时分别给城市
  `+0x2B/+0x2A` 加一并按 ROM 静态上限 `100` 饱和；`q != 0` 时执行：

```python
den = city_soldiers_100 + q
city_toboku = (runtimeB_15 * q + old_city_toboku * city_soldiers_100) // den
city_sanzoku = (runtimeB_14 * q + old_city_sanzoku * city_soldiers_100) // den
city_soldiers_100 = sat_add_u16(city_soldiers_100, q, 9999)
```

  随后兵科 `骑兵/弩兵/强弩/连弩 = 1/2/3/4` 分别给城市马、弩、强弩、连弩库存加
  `q`；步兵不加装备，冲车/发石车只走前述单件加法。`0x080A9550` 连弩加法的
  SHA-256 为 `bb2377e138c566e311fee5b06d9c495f0cf2d0055c80c79d989bbc0bfaa50d4e`，
  `0x080A963C` 发石车和 `0x080A9734` 冲车加法分别为
  `38b68704678fec4bee3684f1f236656f6c8b362f82802e5efd6e9840f8a8217d`、
  `bf284f7e908ccf8cb808d06befe7b18f1e000870d3032b1ee37d20597023fd8b`。
- 战场链清理严格分两种：root 走 `0x0805AA40`，从 current-city work 对应 mode
  head/runtime-B `+0x0C` active ring 移出；member 走 `0x0805AC1C`，只把 linked
  root 链 predecessor 的 `+0x0E` 指向 successor，并把 member `+0x0E` 清成
  `0xFFFF`。二者都不代替战略链移出。随后 `0x08009924` 写 runtime-A 城市 lane
  `+0x09` 并插入 city head/runtime-A `+0x00` owned 链。
- `0x0805CD38..0x0805CDD4` 的 SHA-256 为
  `390993d5a9e84f0003b8f23a05f8234d938ab7344a2d499b9f2972ff454d4d79`。
  最终 runtime-B 保留 `+0x08/+0x09/+0x17`，把位置置 `FF/FF`、mode-next 和
  linked-next 置 `FFFF`、linked-root 置为自身、兵力/士气/训练/readiness/`+0x18`
  清零，再由 `0x0805C10C(actor,1)` 只留下 action-ended `+0x1A bit 0x0080`。
  root 的 init-entry 经 `0x0805AA40` 和 `0x0805CD38` 各 reset 一次，member 只经
  `0x0805CD38` reset 一次。`0x08041028..0x080410C0` 的 SHA-256 为
  `5f022bc928f37b66e27f6c2a420d37b5921a805b31576c0cd93c6bdc87b84ab4`；它按
  `x=0..19` 外层、`y=0..10` 内层扫描 `0x081E3780` halfword template，并只在既有
  `0x0802F318 -> 0x0802F06C` 条件成立时执行已证明的地形 `0x0F -> 0x0C` 重写。
- 原生最小 before/after probe 的 root-active 弩兵样本为 actor/city `10`、兵力
  `1234`、士气/训练 `80/90`；settlement 后 actor runtime-B 为
  `00000000000000000000ffffffffffff0a0000000000000000008000`，城市百人兵加 `12`，
  `+0x1F/+0x20` 加权结果和弩库存加 `12` 均与上述整数式一致。Python focused raw diff
  另覆盖 member-first/root-last、active ring、occupancy、init-work 和异 owner 非空目标；
  后者在插入前 owner 与 head 均非无效值，结算后没有 `0x0800997E` 调用，目标 owner
  和双方 force-city chain 均不变。`0x0805EA54` 本体不写 target/hit/damage/contact，
  不清 route-work，不改朝向，也不消耗 RNG。普通同 owner/异 owner 非空样本不改
  `0x02013500`；无主空城样本的可见性网格写入来自下游 `0x080AC004 -> 0x080C0F04`，
  不是 `0x0805EA54` 自身分支。它结束当前 unit，但不直接结束 mode、round 或 battle，
  也不写 battle-result `[5]/[6]`。
- 两段函数都以 `02 B0 90 BC 01 BC 00 47` 恢复保存的 LR，分别位于
  `0x08057122/0x0805ED48`，没有业务返回值；`0x08057008` 两个 direct caller
  观察到的 Thumb 返回地址分别为 `0x0802649B/0x08058F0D`。ROM body、BL、caller、
  saved-LR 与取消/整 mode-ring/单 selected/raw-diff 均由
  `battle_gameplay_audit.py` 固定。

- 因而这里闭合的是 **11 个 primary 顶层 wrapper、落雷 raw slot 7、三条停战谈判、
  `0x08057008` 即时撤退、
  `0x08058E28/0x08058330/0x0805899C/0x08058D70/0x080585C0/0x08058BAC`
  声明范围、`0x0805815C` 的 class `1/2/3/4/5` 人工取消、选城、通用无城
  group-exit、dynamic→single/tag-`0x0A`/no-city mixed successor、同一 saved-next
  root 的 live selector-family 重分派、resource-carry、自动同侧 support 父链与
  32EF0 executable bridge**；出阵 editor/materialize 仍未闭合。缺少尚未闭合边界的
  明确下层结果时 Python 直接报错，不会另选命令或补默认结果。

- `0x08032B44(command_id)`：
  - exact 到：
    - **top-level command-id `1` pre-dispatch reject gate**
  - exact flow：

```python
if command_id != 1:
    return 1

count, tmp_city_list = build_city_candidate_list(0x80, current_battle_city)

while count != 0:
    city = tmp_city_list[count - 1]
    if get_city_owner_force(city) == get_officer_owner_force(current_selected):
        return 1
    if 0x080AA7C8(city) != 0:
        return 1
    count -= 1

if 0x0805C558(current_selected, 0) != 0:
    return 1

show_message_pair(
    0x081E3724,  # %s様、\n退却できる都市が%s
    0x081E1A94,  # ありません
    0x0805C8F0(current_selected),
)
0x080B1590()
return 0
```

  - raw notes：
    - `build_city_candidate_list` 实际是 `0x080AC36C(0x80, 0x0200F450[7], tmp_list)`
    - `get_city_owner_force` 实际是 `0x080A8960(city)`
    - `get_officer_owner_force` 实际是 `0x08006F48(current_selected)`
    - `tmp_list` 是栈上 `sp+4` 的 byte list，扫描顺序是 reverse
  - index 0 / `0x08056E5C` = top-level `計略` menu family
  - index 1 / `0x08058EE8` = top-level `退却` / decisive wrapper family
  - index 2 / `0x0805A528` = top-level `停戦` wrapper family
    - `0x080E28DC = 停戦は今、行うことが\n%s`
    - 内部 3-slot submenu 现在已 exact：
      - `0x081E4B48 = 27, 28, 29`
      - `0x081E4B50 = 0x08059655 / 0x08059C65 / 0x0805A245`
      - `0x080E274C = 降伏勧告`
      - `0x080E2758 = 開城`
      - `0x080E2760 = 和議`
      - `command_id 27 / 0x08059655` = `降伏勧告`
      - `command_id 28 / 0x08059C65` = `開城`
      - `command_id 29 / 0x0805A245` = `和議`
    - shared negotiation chooser 也已 exact：
      - `0x08059239(mode)` = `誰を使者に%s` envoy chooser
      - `0x08059109(side, mode)` / `0x080592B1(side, mode)` = shared negotiation-envoy resolve family
      - `0x080E274C / 0x080E2758 / 0x080E2760` 直接给出 `mode 0/1/2 = 降伏勧告 / 開城 / 和議`
    - submenu 内部还拿到了两条 direct response/prompt：
      - `0x080E2800 = 開城の申出を\n受け入れますか？`
      - `0x080E28AC = 和議の申し出を\n受け入れますか？`
      - `0x080E2838 / 0x080E2854` = `金をいくら支払いますか？ / 兵糧をいくら支払いますか？`，属于 `和議` pay-off branch
    - 三条谈判本体、共享使者桥和结算 helper 的完整 ROM body 已固定：

```text
08059108..08059238  d9056ba2835bc79a07bc830b2c6f20f11a32e55c368871edc4ab94f97a385481
08059238..080592B0  c469937b520f8bbf82779fcbd5bcc5d992a8aa7d495fe3f43904a6c8b500cae9
080592B0..08059300  ca380457f6a9d1c436b4ab7dd788927cce907dbffdba3909e646fd33783ca4c2
08059300..08059354  7d5d5e7be6296c3f8f369f9444d46e87b1b13fe6bfec4c483bad11048efbe7b8
08059354..0805940C  4f62cb79d16a5a606548c61a67eaf1311c9f1374df4aa7e88663d7a1820285c1
0805940C..080594C4  fbb82d9c8d6d42a4cfe63900a6d9a5729be16e13b568a430ae552e4d9f1a0fc2
080594C4..080594F0  7f2452b40314342fa1b4a9b785143381c530bed91b033b1a2e83ca3007cce8fb
080594F0..08059654  827327fe654aab8ff358c56bd277938120b9daeb978febe458ea91f2008da555
08059654..08059860  8be06d19adff3566c8ba46dac902140e720c1fcbe54474e4f5a34c9dba2ae72d
08059860..08059960  1e390be9e23c22b1a6f29eb4f127a61be528c09a284a3c060aa22d72b0864374
08059960..080599E4  b9559b804d15bf59365e31f9afb136a183255be7ba915663f932141cd355dc38
080599E4..08059A28  640e1678665ba09716ed0e0d995b3dee868c5dc0f1e0e7e0730740e796e8eb0b
08059A28..08059C64  26eeb0d359d7a238b54ec2ad3bd46525609c0c84829989550f4b589ce6a5c64c
08059C64..08059E54  2dc407fa12cfdf57282287a3db21043e74b182d54c47bf5e0f133e864f921427
08059E58..08059F30  4b9d2e4e29d999972cd0d0fe5799e8ff50fdf24f0f364bb3e27facda63e7c089
08059F30..0805A010  82735de233093a206ee9bdb8904f0f5b8fbca78fb98e74af7ac558829c69d1f1
0805A010..0805A244  9fdd6b7b36efd1cc12a2805669bc69c94c99967c9efffed8fd822dbec2692f03
0805A244..0805A3B8  86d339908455b49b6e27c3c8933ae7125552e8de02a4424d540fed0faa98ab27
0805A3B8..0805A528  062746157ab52b1db7503f69fbe3e0fae37a86bc510737d8ff8791806055d26b
08058F38..08058FB0  a8813cf4a6e71c2b7b2637ced1bc3b82496dec55111fe636fe42e46b3cab0add
08058FB0..08059108  c7a6a39d3b9035e590fd91530b5eeb51427f1ddf218eda65bd7630da5c55edcf
```

    - 三个主 handler 没有直接 `BL` caller，而是由 `0x081E4B50` 经
      `0x0805A528 -> 0x080CBB34` 间接进入。完整 ROM 扫描得到的关键直接 caller 为：

```text
080592B0 <- 0805967A, 08059C98, 0805A278
08059354 <- 080597B4, 08059DEA, 0805A354
0805940C <- 080597C4, 08059DFA, 0805A362
080594C4 <- 080595DA, 08059748
080594F0 <- 08059796
08059860 <- 08059A04
08059960 <- 08059A14
080599E4 <- 08059DBE
08059A28 <- 08059E08
08059E58 <- 0805A258
08059F30 <- 0805A338
0805A010 <- 0805A38E
0805A3B8 <- 0805A538
08058F38 <- 08059C48, 0805A22C
08058FB0 <- 08059C54, 0805A238
```

    - 主体中的 Thumb `BL` 顺序也由 ROM 固定；下面列出拥有 gameplay 写回的五段，
      `battle_gameplay_audit.py` 逐地址校验全部 21 段而不是只检查这份摘要：

```text
08059654:
  BBECC,5BC24,592B0,5B044,5C194,5BD18,40110,773FC,BC1FC,7F768,
  BC254,401F4,40110,5BE20,7F5B0,B0108,594C4,7F5B0,B1590,594F0,
  59354,5940C,3FE9C,5A890,5B044,5C194,5ECA4
08059A28:
  AC36C,A8960,A8960,40110,5C5DC,5BE20,08034,7F5B0,BF7D8,A830C,
  AA960,7F5B0,B1590,57944,411FC,3D854,3D8A8,3D800,3DA04,3DA58,
  3D9B0,58F38,58FB0
08059C64:
  BBECC,5BD18,5BC24,592B0,40110,773FC,BC1FC,7F768,BC254,401F4,
  40110,5BE20,7F5B0,18EA0,B0108,599E4,59354,5940C,59A28,5B044,5C194
0805A010:
  3D900,3D8A8,3DAB0,3DA58,AC36C,40110,AA7C8,A8960,402A0,06DC8,
  5C5DC,5BE20,08034,7F5B0,BF7D8,57944,58F38,58FB0
0805A244:
  BBECC,59E58,5BC24,592B0,5BD18,40110,773FC,BC1FC,7F768,BC254,
  401F4,40110,5BE20,B0108,59F30,59354,5940C,5A010,5B044,5C194
```

    - `0x08059108 -> 0x080592B0` 的使者选择顺序如下：
      1. `0x080409BC(mode)` 收集 runtime-A `+0x0C bit 0` 命中的 linked members。
      2. `0x0805913E` 调 `0x08071468(10)`；该 helper 内部是
         `0x08071500(100)`，即一次 `rand(100) < 10`，不是 `rand(10)`。
      3. 若返回非零，`0x08059154` 再调 `0x08071500(candidate_count)`，按索引读取
         栈上 `r7+4` 的 halfword 候选。若 count 为零，`0x08071500(0)` 返回零且不推进
         RNG，`0x08059160..0x08059162` 仍读取栈上陈旧 halfword；Python 只接受显式
         `stale_auto_candidate_stack_u16`，不猜该值。
      4. 候选经 `0x0805BEA8`；linked-root `+0x1A bit 0x20` 非零时改成 `0xFFFF`。
         否则显示 `0x080B00D8` 确认；确认零同样改成 `0xFFFF`。
      5. `0x08059108` 返回 `0xFFFF` 时，`0x08059238` 用 `0x08040AC0(mode,0)`
         的 root 列表进入手动 chooser；chooser `0xFFFF` 是原样取消，不结束行动。

    - `降伏勧告 / 0x08059654`：
      - 使者确定后立即执行
        `0x0805C194(actor, 0x0805B044(actor))`，即 runtime-B `+0x16=0`、
        `+0x1A bit 0x80=1`。使者取消发生在此前，所以不消耗行动。
      - side 0 主将属于人控且未委任时，成功条件是显式确认非零，并且
        `0x080594C4 -> 0x080AC458(selector=5)` 至少存在一个城市；确认接受但无城市
        转为谈判失败，不选择默认城市。
      - 非上述人控分支走 `0x080594F0`：side-0 ruler flag 非零失败；side-0 主将的
        `ambition=0x0800837C`、`aggressive=0x080084B0` 必须满足
        `5*ambition + 3*aggressive <= 60`；mode-0 force 与使者 force 的
        `0x08060B34` 关系必须 `<=59`。随后令
        `a=side0_troops//100`、`b=side1_troops//100`；`a!=0` 时
        `ratio=b//a` 且必须 `>20`，`a=b=0` 失败，只有 `a=0,b!=0` 时
        `ratio=100`。selector-5 城市存在后，先调用
        `chance(min(8*ambition+6*aggressive,100))`，该调用命中反而失败；未命中才调用
        `chance(min(ratio,100))`，第二次命中才成功。
      - 成功写 `0x0200F450[5:7]=01 03`，再由 `0x0805ECA4` 遍历 mode-0 linked
        group：每个成员结束行动并经 `0x0805EA54 -> 0x08009924` 插入当前战斗城市。
        因而本分支会写 runtime-A 战略城市链、runtime-B reset、active/linked ring、
        occupancy、current-city/current-battle work 和 init-work，并把结算 unit 坐标置
        `FF/FF`；battle global、route-work、朝向和 RNG 不变。失败不写 `[5]/[6]`，
        但已选使者的行动仍结束。

    - `開城 / 0x08059C64`：
      - 使者取消不结束行动；使者确定后，目标侧人控且未委任时以显式确认决定，
        否则 `0x080599E4` 按 actor side 分发。
      - actor side 为 `1` 时走 `0x08059860`：mode-0 force 与使者 force 关系
        `<=69`；若 side-0 百人兵力非零，`side1//side0 > 10`；side-0 主将满足
        `6*ambition+4*aggressive<=60`；最后
        `chance(min(7*ambition+5*aggressive,100))`。
      - actor side 为 `0` 时走 `0x08059960`：side-1 ruler flag 非零直接接受；否则
        mode-3 force 与使者 force 关系 `<=79`，最后按 side-1 主将的
        `chance(80-6*aggressive)` 决定。
      - 成功先执行 `0x08059A28`：`0x080AC36C(selector=1)` 建城市候选，side-0
        主将人控且未委任时用 `0x080BF7D8`，否则 `0x08057944`；
        `0x080411FC` 转移 `0x0800A9E4(selector=0x80)` 俘虏；side 0 的全部金粮加到
        side 1 并 cap `9999`，side 0 清零；随后 `0x08058F38` 和
        `0x08058FB0(mode=0,destination)`。成功结果字节为 `01 02`。
      - 无论接受还是拒绝，已经选定使者后都在末尾执行一次 actor action-end。战场
        坐标、朝向、battle global 和 route-work 不变。

    - `和議 / 0x0805A244`：
      - `0x08059E58` 先选金、再选粮；任一 chooser 返回 `0xFFFF` 都在选使者和
        action-end 之前返回。支付值必须来自 side-0 精确资源 lane，超出资源的输入不被
        Python 接受，也不会截断或改选。
      - 使者取消同样不结束行动。目标 side 1 人控且未委任时以显式确认决定；否则
        `0x08059F30` 先拒绝 side-1 ruler flag，要求 mode-3 force 与使者 force 关系
        `<=59`，side-1 主将满足 `6*ambition+4*aggressive<=60`，再计算
        `score=5*gold+food`、`threshold=min(score//450,100)`，调用一次 chance。
      - 成功写 `0x0200F450[5:7]=00 06`，再由 `0x0805A010` 从 side 0 扣所选金粮、
        给 side 1 加同量并 cap `9999`；`0x080AC36C(selector=6)` 先收集无主城或异
        owner 非空城，再只保留无主城或 mode-3 force 的城市。tag 为：无主 `0x0F`；
        主将 lane 等于该城 `0x0A`；其余 `0x0D`。side-1 主将决定手动
        `0x080BF7D8` 或自动 `0x08057944`，最后执行 `0x08058F38` 与
        `0x08058FB0(mode=3,destination)`。
      - 接受或拒绝都在 presentation/apply 后结束 actor 行动；拒绝不转移金粮、不写
        结果字节。支付取消和使者取消都不结束行动。

    - 两条共享结算 helper 的持久写回边界：
      - `0x08058F38` 的 BL 顺序是 `0x0803FF10 -> 0x0805A890 -> 0x0805ED5C`；
        它逐 mode 重分类 active membership，并由 `0x0805BDD0` 给各 linked root 的
        runtime-B `+0x1A` 置 `bit 0x08`。active `0x0400` clear/set 的最终值不变，
        因而 focused final-state diff 不伪造一次净 runtime-A 变化。
      - `0x08058FB0` 的 BL 顺序是
        `0x0803FE9C,0x0805A890,0x0805AB40,0x080572A0,0x0800A9E4,0x08009D94`；
        `0x081E4A98` 三个 linked-member flag 精确为 `1,1,1`。这里直接调用的是
        `0x080572A0`，不是直接调用 `0x0805EA54`；但 `0x080572A0` 会立即按三项 mark
        逆序分流，mark `1` 当场执行完整 `0x0805EA54 -> 0x08009924`，mark `0` 执行
        `0x0805E788`，不存在只更新高层城市镜像的替代路径。mode 0 另把
        `0x0800A9E4(selector=0x10)` 的 waiting officers 经 `0x08009D94` 移到目标城。
      - 三个 handler 自身都固定返回 `0`，不切 current mode、不推进 round，也不直接
        调 `0x0804AE20`；它们只写上述结果字节，实际 unit/mode/round/battle 结束仍由
        `0x08032EF0 -> 0x0804BC54 -> 0x0804BD8C` 后续 result converter/scene loop 决定。
      - focused raw diff 覆盖成功、拒绝、使者取消、支付取消、selector-5 无城市、
        空使者候选的陈旧栈值、资源不足与缺失显式输入；三条路径均保持 route-work，
        不另选使者、城市、支付、谈判或动作。
  - index 3 / `0x080311A4` = top-level `消火`
    - `0x0805B670(selected)` 现已可直接落成 linked-root commander effective leadership / 统率
    - exact flow：

```text
avg =
  (
    effective_leadership(linked_root(selected))
  + 0x0805BF44(selected)
  + 0x0805AEE8(selected)
  + 0x0805AF48(selected)
  ) // 4

if 0x08071468(avg) != 0:        ; rand100() < avg
    0x0803116C(selected)

0x0805C194(selected, 0x0805B044(selected))
return 0
```

    - `0x0803116C(selected)` 的 exact 行为是：

```text
x, y = get_unit_xy(selected)
0x0803E968(x, y, 0)
0x08035E90(selected)
```

    - 其中：
      - `0x0805C614(selected)` 现在已校正为 current cell shared effect / fire-bit predicate，而不是 generic placeable gate
      - `0x0803E968(x, y, 0)` 是 clear battle-cell bit；与 `0x0802A674` 的 `0x0803E968(x, y, 1)` fire-bit set 形成直对
    - 因而工程上最稳的解释是：success branch 会清 actor 所在格的 fire-state / 同位 effect bit；无论 success / fail 都会清 actor readiness
    - battle short-label 资源层这边仍只读到了：
      - `0x081E1C74 = 待機 / 太守 / 捕虜 / 皇帝 / 開発 / 治水 / 商業 / 技術`
      - `0x081E1CE8 = 修復 / 罵声 / 虚報`
      - `0x081E1C40 = 発石 / 君主 / 将軍 / 軍師 / 侍中 / 一般 / 在野 / 未発`
      - `0x081E3BAC` 邻近 mixed cluster 还挂着 `攻撃 / 応援 / 共同`
    - 因而这里不再把 `待機` 当候选；最终工程解释改为：
      - **`index 3 = 消火` = top-level self-cell fire-clear family**
  - index 4 / `0x08032238` = top-level `寝返` chooser family
    - `0x080321F8 = 0x080320EC(side, 1)` 会扫描整张 `20x11` battle grid，并把可选 target list 写进 `0x020223D8`
    - top prompt = `0x081E3678 = どの部隊ですか？`
    - final apply tail = `0x080322D6 -> 0x08031D80`
    - reject path 现在也已经接到 classifier / message-helper 级：
      - `0x08031F3C(actor, target)` = targeted-`寝返` reject classifier

```text
if 0x0805C598(target) != 0 or 0x0805BB6C(target) != 0:
    return 1

if 0x08009040(target) != 0 and 0x08040BC0(target, 0) == 1:
    return 2

if 0x0805C470(target) == 0x0F:
    return 3

if (0x0804D8C8(target, 0) == 0 and 0x08040BC0(target, 0) != 1) or 0x0805C290(target) != 0:
    return 4

return 0
```

      - `0x08032064(actor, target)` = targeted-`寝返` reject message helper
        - 先取 `klass = 0x08031F3C(actor, target)`
        - 若 `klass == 0`，直接返回 `1`
        - 若 `0x0805C5DC(actor) == 0` 或 `0x0805BE20(actor) != 0`，也直接返回 `1`
        - 否则显示 `0x081E36CC[klass - 1] + 0x081E1AA0`
          - 即：
            - `klass 1` -> `%sは忠義の者でした`
            - `klass 2` -> `%sは我々の説得には\n応じませんでした`
            - `klass 3` -> `その部隊を\n寝返らせることはできません`
            - `klass 4` -> `その部隊には\n寝返りはできません`
        - 显示后返回 `0`
    - `0x08031D80` 也已可直接按 exact flow 建模：
      - 先用 `0x08040BC0(target_unit, officer_buf)` 拉出 unit 内 officer list
      - 若 `0x08009040(target_unit) != 0`，即目标单位的可见 root 同时是所属势力首将，则从列表里跳过该可见 root
      - 再以 `0x081E36BC = 誰を寝返らせますか？` 调 `0x080BFAB8(...)` 让玩家在该 unit 内选具体 target officer
      - `0x080BFAB8(officer_list, count, prompt_ptr, initial_index)` 当前也已可直接 exact：
        - **unit-inside officer chooser helper**
        - 它会按 `officer_list[0..count-1]` 建本地 8-item chooser text table
        - `0x0200F03A != 0` 时走 centered-name build path；否则走 `0x080FEC78` 文本模板 path
        - `0x080BFF08(chooser_obj, initial_index, prompt_ptr, text_table, ...)` 当前也已至少 exact 到 helper 级：
          - **shared text chooser widget builder / runner**
          - 它会先经 `0x080D0888 / 0x080B4DCC / 0x080B3CA4 / 0x080B3C78 / 0x080B29A8` seed chooser widget
          - exact prefix/writeback 现在也已可直接写死：

```text
stage local halfword pack from r1/r2/r3 + stack args
0x080D0888(&local_pack_0x18)

chooser_ctx = 0x080B4DCC(0x0201CE48)
metric_a    = 0x080B3CA4(0x0201CE48)
metric_b    = 0x080B3C78(0x0201CE48)
0x080B29A8(prompt_ptr, 0x28, 0x49)

chooser_obj->u8 [0x2D] = 0xFF
chooser_obj->u16[0x3C/2] = local_pack.arg8
chooser_obj->u8 [0x2C]   = (local_pack.arg7 != 0) ? local_pack.arg7 : 1
chooser_obj->u16[0x38/2] = local_pack.seed_h
chooser_obj->u16[0x3A/2] = local_pack.seed_w
chooser_obj->u16[0x2E/2] = 0
chooser_obj->u16[0x30/2] = chooser_obj->u8[0x2C] * 2 + 2

if width_bias_ptr == NULL:
    chooser_obj->u16[0x32/2] = 0
    chooser_obj->u16[0x34/2] =
        chooser_obj->u16[0x38/2] * chooser_obj->u16[0x3A/2] + 2
else:
    bias = 0x0806ACEC(&local_pack.seed_w, width_bias_ptr)
    chooser_obj->u16[0x32/2] = bias * 2 + 1
    chooser_obj->u16[0x34/2] =
        0x080C64D4(
            chooser_obj->u16[0x38/2] * chooser_obj->u16[0x3A/2],
            bias
        ) + 2
    0x080BF204(0x020223D8)
```

          - optional width-bias pointer 非空时，还会走 `0x0806ACEC -> 0x080C64D4 -> 0x080BF204(0x020223D8)` 的 width/offset adjust 路径
          - 之后按两段 `0x080C7850 -> 0x080B18A0 / 0x080BBF68` build chooser panes，再进入 item loop
        - 最终经 `0x080BFF08(...)` 跑 chooser，并在 `0x080D0BC8(...)` cleanup 后：
          - 若 chosen index = `0xFFFF`，返回 `0xFFFF`
          - 否则返回 `officer_list[chosen_index]`
      - 若 chooser 返回 `0xFFFF`，整条 family 直接结束
      - 命中 target officer 后，真实是三分支 exact flow：

```text
success = 0

if 0x08031268(chosen_officer) != 0:
    show(0x081E36B0[result - 1], officer_name, 0x081E3694)
    success = 1
    0x0805B88C(actor, 3)
elif 0x08008F4C(chosen_officer) != 0:
    show(*0x081E36C0, chosen_officer_name)
    0x08007144(chosen_officer, 0xFF)
    0x08007B58(chosen_officer, 0x100)
    0x08007D24(chosen_officer, 0)
else:
    show(0x081E36C4[rand(2)], chosen_officer_name)

0x0805B88C(actor, 1)
0x080B1590()
0x0805C194(actor, 0x0805B044(actor))
if success:
    0x08031B1C(chosen_officer)
```

      - 这里的 actor cost 也与 auto-targeted `0x08031CA8` 同形：
        - success = `+3` branch cost + 公共尾项 `+1` = total `4`
        - promise-broken / generic fail = only 公共尾项 `+1`
      - promise-broken 的 `0x08007144 -> 0x08007B58 -> 0x08007D24` 与
        auto-targeted resolver 共用上文同一 runtime-B-only apply tail；不改目标的
        战略归属、所在城市或 runtime-A owner。

      - direct 文本直证已全部对上：
        - `誰を寝返らせますか？`
        - `寝返りました`
        - `約束は破られました！\n%sは寝返りませんでした`
  - index 5 / `0x080323C4` = top-level `修復`
    - family 本体仍是城门修复：
      - `門を修復します`
      - `門の修復に失敗%s`
    - top-level availability / auto gate 都共享同一颗 exact predicate `0x08032334(officer)`：

```text
if 0x0803F000() == 0:
    return 0
if 0x0805BC24(officer) != 0:
    return 0
if 0x0805BA38(officer) == 0:
    return 0

gate_state = 0x0803EEA8()
gate_cap = 0x081E3938[current_battle_city]
if gate_state >= gate_cap:
    return 0

if 0x0805C470(officer) != 0x0A:
    return 0
if 0x0804DE44(officer, 0) == 0:
    return 0

return 1
```

      - 非海戦
      - `battle_class == 0`
      - actor 是 `歩兵`
      - 当前 gate_state 尚未满 cap
      - actor_tag `== 0x0A`
      - linked-root member collector `idx12` 命中
    - 其中 `0x0804DE44(officer, out_ptr)` 本体只是 `0x0804D9EC(officer, 0x0C, out_ptr)` 的薄包装，因此这里最后一层也应直接按 **runtime-A `+0x0C` capability idx12 present** 理解
  - index 6 / `0x08032A94` = top-level `罵声` chooser family
    - `0x08032A08 = 0x08032924(side, 1)` 会构全图 target list
    - top prompt 同样是 `どの部隊ですか？`
    - `0x080328EC(target, side)` 要求 chosen target 落在 enemy side
    - final apply tail = `0x08032A54(current_selected, chosen_target) -> 0x08032588`
    - `0x08032588` 的 direct 文本直证：
      - `0x080DB418 = %sの部隊は\n士気が下がりました`
      - `0x080DB438 = 逆に、%sの部隊は\n士気が上がりました`
  - index 7 / `0x0804B339` = top-level `情報`
    - direct prompt `0x080DF20C = どの部隊の情報を...`
  - index 8 / `0x0804B5FD` = top-level `委任`
    - direct strings `0x081E4754 = %sの部隊を委任します...`、`0x081E476C = 全委任になりますが、...`
  - index 9 / `0x0804B615`：
    - 仍是 top-level / selected-unit 共用的 trap-info viewer family
    - 官方 VC 说明页 `09_komidasi_n.gif` 的正文是“野戦で守備側が罠を仕掛けているとき実行できるコマンドで、罠の位置を確認できます”
    - 再结合 ROM atlas 这里确实是 single-kanji command，因此这里现在可 final 成：
      - **`index 9 = 罠`**
  - index 10 / `0x0804BAC5`：
    - top-level public short label 现可 final 成 `出陣`
    - top-level / selected-unit 共用的是 siege-defense waiting-officer sortie / placement family

##### 对敌部队计略

- `0x081E4934 = どの部隊に仕掛けますか？`
  - `0x080531A0`
  - `0x080538F0`
  - `0x08055C60`
  - `0x08056C20`
- 四条都会先用 `0x0803DF98 / 0x0803DF99` 把 `(x, y)` 反解成 target unit，再各自走 gate / apply helper
- 其中一条家族已能明确读到：
  - `0x080E18B8 = 部隊は既に\nこの計略に陥っています`
  - 说明 battle-side 存在“重复施加同类异常状态”的 reject path
  - short-name table `0x080D6280..0x080D62D0`：
    - `火計 / 落石 / 同討 / 天変 / 風変 / 混乱 / 連環 / 落雷 / 修復 / 罵声 / 虚報`
  - long-name table `0x080DC110..0x080DC16C`：
    - `落石 / 同士討ち / 天候変化 / 風向き変化 / 混乱 / 連環 / 火計 / 落雷 / 修復 / 罵声 / 虚報`
  - `slot0 = 火計`
  - `slot1 = 落石`
  - `slot3 = 天候変化`
  - `slot4 = 風向き変化`
  - `slot7 = 落雷`
  - `修復 = 0x080323C4 / 0x0803241C / 0x08032578` outside-menu family
- 当前对四条 unit-target family 的最终工程绑定是：
  - `slot2 / 0x080538C0 = 同士討ち`
    - top-level：`0x080531FC` show overlay，`0x08053210` hide overlay，`0x0805342C` target gate，`0x08053610` apply
    - `0x08053454(target)` 会先拒绝 siege unit，再要求 target 通过 local propagated-list gate
    - `0x080534B0(actor, target)` 的 exact 成功式是：

```text
weather_term = 5 - current_weather
if actor passes engineer/weather-family gate:
    weather_term -= 1

pen_a = max_effective_int_on_target_unit(target)
pen_b = floor((target.runtimeB_14 + target.runtimeB_15) / weather_term)
chance = max(0, 50 - (pen_a + pen_b))
success = rand100() < chance
```

    - `0x08053610(actor, target)` success 后会：
      - `0x0803D03C(actor, 2)`
      - `0x0805C194(actor, get_runtimeB_16(actor))`
      - `0x0805B88C(actor, 3)`
      - 经 `0x0804D5A8(target, list)` 扫 propagated victim list
      - 对每个 victim 执行 `0x0803BB48 / 0x08028990` 伤害或负伤处理
      - 并对每个对应 victim 执行 `0x0805AFA8(..., 5)`，即把
        `runtime-B +0x15` 饱和减 `5`
    - 关键直证：`0x080E1758` 同块里存在 `(%d)回行います`、`%sが\n怪我を%s`、`%sが\n大怪我を%s`
  - `slot5 / 0x08053170 = 混乱`
    - top-level：`0x08052D40` show overlay，`0x08052D54` hide overlay，`0x08052D68` target gate，`0x08053094` apply
    - `0x08052EF4(actor, target)` 的 exact 成功式是：

```text
best_actor_int = max_effective_int_on_actor_side(mode8_list(actor))
weather_div = 1
if target passes engineer/weather-family gate and current_weather == 2:
    weather_div = 2

pen_a = floor(max_effective_int_on_target_unit(target) / weather_div)
pen_b = floor((target.runtimeB_14 + target.runtimeB_15) / 5)
chance = max(0, pen_a + pen_b - best_actor_int)
success = rand100() < chance
```

    - `0x08053094(actor, target)` success 后会：
      - `0x0803D03C(actor, 2)`
      - `0x0805C194(actor, get_runtimeB_16(actor))`
      - `0x0805AFEC(actor, 3)`：actor 存活时把 `runtime-B +0x15` 加 `3`，cap `100`
      - `0x0805AFA8(target, 2)`：target 的 `runtime-B +0x15` 饱和减 `2`
      - `0x0805C21C(target, 1)` set target-unit persistent bit
      - `0x0805B88C(actor, 3)`
      - `0x08035E90(target)` refresh runtime / movement
    - failure path 仍会消耗 readiness，并只做 `0x0805B88C(actor, 1)`
    - 因而它现在已是 exact 的 single persistent-status family，而不是靠“9-slot 扣除法”命名
  - `slot6 / 0x08055C30 = 連環`
    - top-level：`0x08055864` show overlay，`0x08055878` hide overlay，`0x0805588C` target gate，`0x08055C30` apply
    - `0x0805588C(target)` exact gate：
      - target 必须已过 `0x0805C3F0(target)`，即 `bit 0x2000`
      - actor 必须过 `0x0805C5DC(actor)` shared engineer/weather-family gate
      - actor 不得处于 delegated 状态
    - `0x080559AC(actor, target)` 的 exact 成功式是：

```text
best_actor_int = max_effective_int_on_actor_side(mode9_list(actor))
base = 2 * max_effective_int_on_target_unit(target)
base += target.runtimeB_14 + target.runtimeB_15
chance = max(0, base - best_actor_int)
success = rand100() < chance
```

    - `0x08055AC0(target)` success 后会：
      - `0x0805C2CC(target, 1)` set `bit 0x1000`
      - `0x0805C37C(target, 1)` set `bit 0x2000`
      - `0x08035E90(target)` refresh runtime / movement
      - 经 `0x0804D5A8(target, list)` 对 propagated list 全部追加 `bit 0x2000`
  - `slot8 / 0x08056BE4 = 虚報`
    - top-level：`0x08056BA4` show overlay，`0x08056BC4` hide overlay，`0x080564B0` target gate，`0x08056858` apply
    - `0x080564B0(actor, target)` exact gate：
      - target 的 `battle_class` 不得落在 `0` 或 `3`
      - actor 与 target 不得属于同阵营
      - target 还必须通过 `0x0805CB4C(target)`
    - `0x08056858(actor, target)` 的 exact 成功式是：

```text
best_actor = actor-side mode14 list member with minimum effective_int
base = effective_int(best_actor)
pen_a = floor(max_effective_int_on_target_unit(target) / 3)
pen_b = 10 * max_soft_persuasion_trait_on_target_unit(target)
pen = pen_a + pen_b
if actor passes engineer/weather-family gate:
    pen += 8 * current_weather
chance = max(0, base - pen)
success = rand100() < chance
```

    - success 后会按 `10% / 90%` 两支分流到 `0x080565DC` 或 `0x080566DC`
    - 两支都是 distinct misinformation apply family，并都会在 actor 侧追加更重的 `0x0805B88C` battle-side cost
    - 同一 battle text cluster 里还能直接读到：
      - `異民族が攻めてくるという\n情報は敵の計略でした！`
  - top-level exact 入口已经收口为：
    - `0x08032A94 -> 0x08032A08 / 0x08032A34 / 0x08032A54 -> 0x08032588`
  - 它会先以 `どの部隊ですか？` 从全图 enemy-side target list 中选 unit
  - 然后按 `0x08032588` 的 morale-down / reverse-morale-up 两支做 apply
  - direct text 直证是：
    - `%sの部隊は\n士気が下がりました`
    - `逆に、%sの部隊は\n士気が上がりました`

##### 地形 / 天候 / 方位类计略

- `0x08056C84(officer, out_flags)`：
  - 是 battle-side stratagem availability-table builder
  - 会顺序调用 9 条 predicate，把可执行项写成 9 槽表
- `0x08056E5C`：
  - 是 battle-side stratagem menu runner
  - 若当前 selected unit 没有任何可执行项，会报：
    - `0x080E1980 = 現在実行できる計略は...`
  - 否则在当前 selected unit 坐标附近拉起 9-slot menu
  - 菜单使用的 command-id table = `0x081E4A14`
  - 最终通过 9-entry handler table `0x081E4A28` 分发

`0x081E4A28` 当前已能 exact 到 handler-family 级：

```text
slot 0 -> 0x08055084  ; 火計
slot 1 -> 0x08054A48  ; 落石
slot 2 -> 0x080538C0  ; 同士討ち
slot 3 -> 0x080554F8  ; 天候変化
slot 4 -> 0x0805582C  ; 風向き変化
slot 5 -> 0x08053170  ; 混乱
slot 6 -> 0x08055C30  ; 連環
slot 7 -> 0x08056340  ; 落雷
slot 8 -> 0x08056BE4  ; 虚報
```

- `落し穴`
- `柴草`
- `門の修復`

- `0x08054A48`：
  - caller-side prompt：
    - `0x081E4958 = どこに石を落%s`
    - **top-level `落石` map-target family**
- `0x08053B04(officer)`：
  - exact 到：
    - **top-level `落石` branch-value-2 direction-cache builder**
  - exact flow：

```text
if 0x0803F000() != 0:
    return 0

actor_tag    = 0x0805C470(officer)
actor_metric = 0x0805C4A4(officer)
if actor_tag < 3 or actor_tag > 5:
    return 0

(ox, oy) = get_unit_xy(officer)
available = 0

for dir1 in 1..6:
    (x1, y1) = (ox, oy)
    terrain1 = 0x0803F7B8(&x1, &y1, dir1)
    hi1      = 0x0803EDA0(x1, y1)

    if 0x0803E028(x1, y1) != 0:
        continue
    if terrain1 < 3 or terrain1 > 5:
        continue
    if actor_metric <= hi1:
        continue
    if abs(actor_metric - hi1) > 3:
        continue

    for dir2 in 1..6:
        (x2, y2) = (x1, y1)
        terrain2 = 0x0803F7B8(&x2, &y2, dir2)
        hi2      = 0x0803EDA0(x2, y2)

        if terrain2 == 0 or terrain2 > 7:
            continue
        if actor_metric <= hi2:
            continue
        if abs(actor_metric - hi2) > 3:
            continue

        0x0200FD90[dir1 - 1] = 2
        available = 1
        break

return available
```

- `0x08053D1C(officer)`：
  - exact 到：
    - **top-level `落石` branch-value-1 direction-cache builder**
  - exact flow：

```text
if 0x0803F000() == 0:
    return 0
if 0x0805C470(officer) != 0x0A:
    return 0

available = 0
for dir in 3..5:
    (x, y) = get_unit_xy(officer)
    terrain = 0x0803F7F0(&x, &y, dir)

    if terrain not in {0x0C, 0x0D, 0x0F}:
        continue
    if 0x0803E028(x, y) != 0:
        continue

    0x0200FD90[dir - 1] = 1
    available = 1

return available
```

- `0x08053E04`：
  - 是 `0x08056C84` slot 1 的 availability helper，但现在已经 exact 到：
    - **top-level `落石` scratch-builder / availability helper**
  - exact gate：
    - 先清 `0x0200FD90[6]`
    - require `get_runtimeB_12(officer) > 0x03E7`
    - require `0x0804DD94(officer, 0) != 0`
    - 只要 `0x08053B04(officer) != 0` 或 `0x08053D1C(officer) != 0`，就返回 `1`
  - 其中：
    - `0x0200FD90[6]` = top-level `落石` direction-accept / branch-type scratch
    - scratch value `1` 来自 `0x08053D1C`
    - scratch value `2` 来自 `0x08053B04`
- `0x08054A1C(dir_code)`：
  - exact 到：
    - **top-level `落石` direction predicate over `0x0200FD90`**
  - exact flow：

```text
slot = 0x0200FD90[dir_code - 1]
return 1 if slot != 0 else 0
```

- `0x08054A48(officer)`：
  - exact 到：
    - **top-level `落石` prompt / chooser / direction-resolve wrapper**
  - exact flow：

```text
0x08053AC4(officer)    # 0x08053954(officer, 1, 1)
choice = 0x080BCC28(
    &target_x,
    &target_y,
    0x0201059C,
    2,
    stack_arg = 1,
)                         # prompt = 0x081E4958 + 0x081E1A88
0x08053AE4(officer)    # 0x08053954(officer, 1, 0)

if choice == 0:
    actor_x = 0x0805A738(officer)
    actor_y = 0x0805A75C(officer)
    dir = relation_direction_code(actor_x, actor_y, target_x, target_y)
    if dir != 0 and dir != 0xFF and 0x08054A1C(dir) != 0:
        0x080549A0(officer, dir)
```

  - 其中 `relation_direction_code = 0x0803F93C(...)`
      - **raw geometric adjacent relation code**
    - 它直接按 `actor_x & 1` 选 `0x081E3EF2 / 0x081E3F3C`，顺扫 `dir_code = 0..6`
    - 不经过 `0x0803F7B8` / terrain gate，因此 `dir0 = same cell`
- `0x08054948(officer)`：
  - exact 到：
    - **top-level `落石` pre-apply random-member penalty tail**
  - exact flow：

```text
member_list = 0x0804DD94(officer, out_list)
chosen = member_list[0x08071500(member_count)]
0x0805B298(chosen, 0x32)    # subtract 50 from runtime-B +0x17
```
- `0x08054920(actor, dir_code)`：
  - 是 thin wrapper：
    - `0x080546C0(actor, dir_code)`
- `0x080549A0(actor, dir_code)`：
  - exact 到：
    - **top-level `落石` map-target apply dispatcher**
  - exact flow：

```text
0x080BF204(0x020223D8)
0x08054948(actor)

if 0x0200FD90[dir_code - 1] == 1:
    0x080544E0(actor, dir_code)
else:
    0x08054920(actor, dir_code)

0x0805C194(actor, 0x0805B044(actor))
```

- `0x080544E0(actor, dir_code)`：
  - exact 到：
    - **top-level `落石` branch-value-1 apply wrapper**
  - exact flow：

```text
(target_x, target_y) = get_unit_xy(actor)
0x0803F7F0(&target_x, &target_y, dir_code)
0x08054278(target_x, target_y, actor)
0x0805B88C(actor, 3)
```
- `0x08054278(target_x, target_y, actor)`：
  - 现在已能 exact 到 damage/writeback 级：
    - **adjacent-chain `落石` apply family**
  - exact flow：

```text
cur_x = target_x
cur_y = target_y
phase_flag = 1

while True:
    0x08035AEC(cur_x, cur_y, 0 if phase_flag != 0 else 1)
    0x08035E50(cur_x, cur_y)

    phase_flag = 0
    terrain = step((cur_x, cur_y), dir = 4)
    target  = occupant(cur_x, cur_y)

    if terrain not in {0x0C, 0x0D, 0x0F} or target == 0xFFFF:
        break

0x080B60D0(0x02013400, 0x19)
0x08035AEC(cur_x, cur_y, 4)
0x08036544(0x18)
0x08035AEC(cur_x, cur_y, 0xFF)

if target == 0xFFFF:
    return

factor = 0x0F
if 0x0805C470(target) == 0x0F:
    factor += 5

damage = floor(get_runtimeB_12(target) * factor / 100) + 100

0x080378D4(target, damage, 0)
0x0805AD9C(target, damage)
0x0805AFA8(target, 5)

drop_x = cur_x
drop_y = cur_y
step((drop_x, drop_y), dir = 4)
if occupant(drop_x, drop_y) == 0 and 0x0805C470(target) == 0x0F:
    0x0805412C(drop_x, drop_y, target)

0x08037880(target)

if battle_side(actor) != battle_side(target):
    0x0805AFEC(actor, 3)
    if get_runtimeB_12(target) == 0:
        0x0805E788(target, 0x0805BC24(actor), 1, 0)
else:
    0x08053E98(target)
```

  - 其中：
    - `0x0805412C(new_x, new_y, target)` = `tag == 0x0F` target 的 exact displacement / redraw family：

```text
(old_x, old_y) = get_unit_xy(target)

for tick in 0..9:
    0x080BB540(0x020221FC, target)
    0x08035ED8(target)
    0x0807F658(1)
    0x08035E50(old_x, old_y)
    0x0807F658(1)

0x080BB540(0x020221FC, target)
0x0803E078(target, 0)
0x0805A7C4(target, new_x, new_y)
0x08035E50(old_x, old_y)
0x0807F658(2)
0x0803E078(target, 1)

for tick in 0..9:
    0x08035E50(new_x, new_y)
    0x0807F658(1)
    0x080BB540(0x020221FC, target)
    0x08035ED8(target)
    0x0807F658(1)

0x08035E50(new_x, new_y)
```
- `0x080BB540(0x020221FC, target)` 也已并回 exact：

```text
0x080BAF1C(base, target)

entry = base + 0x10
while 0x080BA410(entry) != target:
    entry += 0x10

if 0x080BAF44(base, entry) != 0:
    0x080BA914(entry)
```

- `0x08053E98(target)`：
  - exact 到：
    - **same-side `落石` officer-wound side-effect tail**
  - exact flow：

```text
if 0x08071468(0x5F) != 0:
    return

officer_list[0..3] = [0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF]
count = 0x08040BC0(target, officer_list)
alive_count = count

for i in 0 .. alive_count - 1:
    if 0x08007D5C(officer_list[i]) != 0:
        officer_list[i] = 0xFFFF
        alive_count -= 1

if alive_count == 0:
    return

for _ in 0..49:
    i = 0x08071500(3)
    j = 0x08071500(3)
    swap(officer_list[i], officer_list[j])

chosen = 0xFFFF
for i in 0..2:
    chosen = officer_list[i]
    if chosen != 0xFFFF:
        break

if chosen == 0xFFFF:
    return

roll = 0x08071500(100)
if roll <= 0x3B:
    severity = 1
elif roll <= 0x5E:
    severity = 2
elif roll <= 0x62:
    severity = 3
else:
    severity = 4

0x0805B298(chosen, severity * 7)
0x08007D8C(chosen, (severity << 1) - 1)

msg = 0x081E4950[0 if severity <= 2 else 1]
0x0807F5B0(msg, 0x08008034(chosen), 0x081E1B04)
0x080B1590()
```
- `0x0804DEC8(x, y, out_dir_buf)`：
  - exact 到：
    - **top-level `落石` downhill continuation-dir builder**
  - exact flow：

```text
current_hi = 0x0803EDA0(x, y)
dir_list   = 0x0802E0D4(...)
write_ptr  = out_dir_buf

for dir in dir_list:
    (nx, ny) = (x, y)
    terrain_lo = 0x0803F7B8(&nx, &ny, dir)
    next_hi    = 0x0803EDA0(nx, ny)

    if (
        1 <= terrain_lo <= 7
        and current_hi > next_hi
        and 0x0802C9E0(current_hi, next_hi) <= 3
    ):
        if out_dir_buf != NULL:
            *write_ptr = dir
        write_ptr += 1

if out_dir_buf != NULL:
    *write_ptr = 0xFF
return write_ptr - out_dir_buf
```

- `0x080546C0(actor, dir_code)`：
  - 现在已能 exact 到 damage/writeback 级：
    - **top-level `落石` branch-value-2 continuation-dir apply family**
  - exact flow：

```text
0x0803D03C(actor, 1)

(first_x, first_y) = get_unit_xy(actor)
step((first_x, first_y), dir_code)
0x080358D4(first_x, first_y, 0, 0, 0)
0x08036544(8)

target = 0xFFFF
while True:
    dir_count = 0x0804DEC8(first_x, first_y, out_dir_buf)
    if dir_count == 0:
        break

    0x080B60D0(0x02013400, 0x18)
    0x08035E50(first_x, first_y)

    prev_x = first_x
    prev_y = first_y
    step((first_x, first_y), out_dir_buf[0])
    0x080358D4(first_x, first_y, prev_x, prev_y, 1)

    target = occupant(first_x, first_y)
    if target != 0xFFFF:
        break

0x080358D4(first_x, first_y, 0, 0, 3)
0x08036544(0x18)
0x080358D4(first_x, first_y, 0xFF, 0, 0)

0x0805B88C(actor, 1)
if target == 0xFFFF:
    return

0x080B60D0(0x02013400, 0x19)
0x0805B88C(actor, 4)

relation = 0x0802CB60(actor, target)
damage = floor(get_runtimeB_12(target) * (12 * relation) / 100) + 100

0x080378D4(target, damage, 0)
0x0805AD9C(target, damage)
0x0805AFA8(target, 0x0A)
0x08037880(target)

if battle_side(actor) != battle_side(target):
    0x0805AFEC(actor, 5)
    if get_runtimeB_12(target) == 0:
        0x0805E788(target, 0x0805BC24(actor), 1, 0)
```
- `0x08054530(actor, dir_code)`：
  - exact 到：
    - **top-level `落石` non-naval auto-pick accept gate**
  - exact flow：

```text
(fall_x, fall_y) = get_unit_xy(actor)
step((fall_x, fall_y), dir_code)

while True:
    terrain_lo = step((fall_x, fall_y), 4)
    occupant = get_unit_at(fall_x, fall_y)

    if terrain_lo in {0x0C, 0x0D, 0x0F} and occupant == 0xFFFF:
        continue
    break

if occupant == 0xFFFF:
    return 0

return 1 if battle_side(actor) != battle_side(occupant) else 0
```
- `0x08054614(actor, dir_code)`：
  - exact 到：
    - **top-level `落石` naval auto-pick accept gate**
  - exact flow：

```text
(target_x, target_y) = get_unit_xy(actor)
step((target_x, target_y), dir_code)

dir_count = 0x0804DEC8(target_x, target_y, out_dir_buf)
if dir_count == 0:
    return 0

step((target_x, target_y), out_dir_buf[0])
occupant = get_unit_at(target_x, target_y)
if occupant == 0xFFFF:
    return 0

return 1 if battle_side(actor) != battle_side(occupant) else 0
```
- `0x08055084`：
  - caller-side prompt：
    - `0x081E4968 = どこに火を掛けますか？`
  - 可直接视为 **火計** 的 top-level / map-target family
- `0x08054B10`：
    - **top-level `火計` map-target availability / direction-cache helper**
  - exact flow：

```text
if current_weather in {3, 4}:
    return 0

if 0x0804DE18(officer, 0) == 0:
    return 0

(ox, oy) = get_unit_xy(officer)
available = 0

for dir in 1..6:
    0x0200FD88[dir - 1] = 0

    (tx, ty) = (ox, oy)
    terrain_lo = 0x0803F7B8(&tx, &ty, dir)
    occupant = 0x0803DF98(tx, ty)

    if (
        terrain_lo == 0x09
        and 0x0803EF78() != 0
        and occupant != 0xFFFF
        and 0x0805C68C(officer, occupant) != 0
    ):
        0x0200FD88[dir - 1] = 1
        available = 1

    if (
        1 <= terrain_lo <= 6
        and (
            occupant == 0xFFFF
            or 0x0805C68C(officer, occupant) != 0
        )
    ):
        0x0200FD88[dir - 1] = 1
        available = 1

return available
```

  - 其中：
    - `0x0200FD88[6]` = top-level `火計` direction-accept scratch over actor-adjacent `dir = 1..6`
    - `0x0804DE18` 在这里不是 generic helper，而是 `idx10 = bit16` capability collector；actor 至少要有 1 个命中成员
- `0x08054CFC(actor, target_x, target_y)`：
  - exact 到：
    - **top-level `火計` clicked-cell direction predicate over `0x0200FD88`**
  - exact flow：

```text
dir = relation_direction_code(
    get_unit_xy(actor),
    (target_x, target_y),
)

if dir == 0xFF or dir == 0:
    return 0

return 1 iff 0x0200FD88[dir - 1] == 1
```

  - 其中 `relation_direction_code = 0x0803F828(...)`
      - **terrain-gated ordinary projected relation code**
    - 它会顺扫 `dir_code = 0..6`，每次先复制 actor 坐标，再调用 `0x0803F7B8(&x, &y, dir_code)`
    - 只有 ordinary move projection 能落到 target 时才返回该 `dir_code`；否则 `0xFF`
- `0x08054D7C(target_x, target_y, actor, target_unit)`：
  - exact 到：
    - **top-level `火計` success-chance core**
  - exact flow：

```text
if 0x0803EF78() != 0:
    terrain_base = 9
else:
    terrain_base = fire_base_table_0x081E3AE2[terrain_lo(target_x, target_y)]
    if terrain_base == 0:
        return 0

if target_unit == 0xFFFF:
    actor_bonus = max(
        effective_int(member)
        for member in 0x0804DE18(actor, member_list)
    )
    penalty = 100
else:
    actor_bonus = 0
    penalty = (
        max_effective_int_on_unit(target_unit)
        + runtimeB_14(target_unit)
        + runtimeB_15(target_unit)
    ) // 3

chance = terrain_base * 10 + actor_bonus
chance = max(0, chance - penalty)
return chance
```

  - `fire_base_table_0x081E3AE2[terrain_lo]` 当前已 exact 到前 16 项：
    - `[0, 8, 10, 6, 5, 3, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0]`
- `0x08054F10(actor, target_x, target_y)`：
  - exact 到：
    - **top-level `火計` map-target apply family**
  - exact flow：

```text
0x0805C194(actor, get_runtimeB_16(actor))
0x0803D03C(actor, 0)

target_unit = 0x0803DF98(target_x, target_y)
chance = 0x08054D7C(target_x, target_y, actor, target_unit)

0x0805B88C(actor, 1)

success = 0
if 0x0803E518(target_x, target_y) != 0:
    0x0803D2A4()
    0x0802A6D0()
    success = 1
elif rand100() < chance:
    0x0803D2A4()
    0x0802A674(target_x, target_y)
    success = 1

if success:
    show_round_message(0x1F4A, actor)

    if target_unit != 0xFFFF and 0x0805C68C(actor, target_unit) != 0:
        0x0805AFEC(actor, 3)

    0x0805B88C(actor, 1)
    0x0803369C(target_x, target_y, 1)
else:
    show_round_message(0x1F4B, actor)
```

  - 其中：
    - `0x0803E518(target_x, target_y)` = naval-only adjacent-fire / existing-burn predicate；命中时会直接走 `0x0802A6D0`，不再过 RNG
    - `0x0802A674(target_x, target_y)` = same fire-bit family 的 ordinary set / spread tail
    - `0x0805AFEC(actor, 3)` = capped add `3` to `runtime-B +0x15`
- `0x08056340` 落雷链已闭合。完整 ROM 主体与 SHA-256：

```text
08055CBC..08055D24  70302af6aca7ddf3f94e6742ef59f9203a3ed956eb428398449fad3e73503494
08055D24..08055E4C  75c5eaefedc2292cec25a4c77f5d98356ab5f2f6d679d769e2c1891921a02c35
08055E4C..08055EE4  960ee50124e5a7c0fc3a9768c7216d9a07b27f96302b2380bf78b7f5b2fb6fe3
08055EE4..08055F88  fa5b54d0e430fbb4182d9aa27f4b714bed49dd530a79a1777654a47027bc8d1e
08055F88..080560A0  6f82dda489b6e368738d8458ba4279852b3efe25b75cc9bfc84f28e619a15e55
080560A0..080561F0  2695c227dd611eb18436ef7a9b3b87dd3a06861ff1f865b4e8906033f5c470fe
080561F0..080562D4  fe5f8e9ac3359658d5489d9925e157ccb518e9fbdad3b8fa8de7126fa4a6d2df
080562D4..08056340  5df6dc43e9d73fa5e67ea794966b76323943ac7aeb65588635f91f8bb37f8871
08056340..08056388  389934d54391f0e40ddf6ab477d117676503b5788d99345eb8cd21bd67752fa9
```

  - `0x08056340(actor)` 用 `0x080E1944 = 落雷を起こします` 与
    `0x081E1A64` 建立确认文案，调用 `0x080B0108(0x0201059C, 0)`；返回零时不结束
    行动、不写 gameplay state、也不耗 RNG，非零才调用 `0x080562D4(actor)`。
  - 玩家经 `0x08056E5C -> 0x080CBB34 -> 0x08056340` 到达；COM 在
    `0x080279BC` 直接调用 `0x080562D4`。`0x080562D4` 的完整 direct caller 集只有
    `0x080279BC, 0x0805637A`，所以玩家和 COM 共用同一 apply tail。
  - `0x08055CBC(actor)` 的 availability：
    - `0x0200FD60 != 0`：只要求 `0x0803F000() == 0`；
    - 否则要求 `0x0803F000() == 0`、`0x0200F3EC[0x0D] == 4`，并且
      `0x0804DD68(actor, 0) != 0`；
    - `0x0804DD68` 是 `0x081E47F8` 的 category `11`，即 runtime-A capability
      bit `23`，并要求 linked member 的 runtime-B `+0x17 > 0x4F`；force-success
      scratch 非零时跳过 capability/wait 条件。
  - `0x08055D24(actor, selector)` 按 `y=0..10, x=0..19` 扫描
    `0x081E3780`，只处理 template halfword 为零且 `0x0803DF98(x,y)` 有单位的格。
    `selector=0` 经 `0x0803EC40` 收集同 side，`selector=1` 经 `0x0803EBB0`
    收集敌 side；结果按扫描顺序写入 `0x020106A8`。
  - `0x08055E4C(actor)` 的目标 RNG 顺序：

```text
roll = rand(100)
0..9   -> actor，自身目标；总计一次 RNG
10..29 -> 建同 side list，再 rand(count)
30..99 -> 建敌 side list，再 rand(count)
```

    `0x08071500(0)` 返回零且不推进 RNG；随后 ROM 仍读取陈旧的
    `0x020106A8[0]`。Python 不设计目标 fallback：零候选时必须显式提供该陈旧 halfword，
    否则报错。
  - `0x08055EE4(actor)` 从 `0x0804DD68` 结果中选 effective intelligence 最大者；
    相等时后出现的 member 覆盖前者。选中 caster 的 runtime-B `+0x17` 先写 `50`，
    officer id 写入 `0x0200FDC4`。
  - `0x080562D4` 的写入顺序固定为：读取 linked-root readiness，调用
    `0x0805C194(actor, readiness)` 清 `+0x16` 并置 `+0x1A bit 0x80`；选择 caster；
    选择目标；调用 `0x0803D03C(actor,4)`；调用 presenter `0x080561F0`；最后调用
    gameplay apply `0x080560A0(actor,target)`。
  - `0x08055F88(target)` 对目标 linked chain 的每个 member 执行
    `runtime-B +0x17 = max(0, old - 35) + 1`，再经 `0x08007D8C(member,7)` 把
    runtime-B word `+0x08` 的低三位置为 `7`；其下层调用链是
    `0x08007D8C -> 0x0800680C -> 0x08071414(ptr+8, value, 7)`，不调用 HP setter。
  - `0x080560A0(actor,target)`：
    - 目标兵力写为 `floor(before * 10 / 100)`；presenter casualty 参数为
      `floor(before * 90 / 100)`；
    - 目标携粮且所属 side-local food 非零时，粮写为 `floor(food / 2)`；
    - 目标 runtime-B `+0x15` 饱和减 `10`；
    - 同 side 时 actor `+0x15` 再饱和减 `5`，actor linked chain 的 `+0x07`
      cost 加 `5`；异 side 时，actor 兵力非零才把 `+0x15` capped-to-100 加 `5`，
      linked-chain cost 加 `10`；cost cap 为 `250`；
    - actor 与 target 相同时仍按上述原始写入顺序执行，因此 target 减 `10` 后，actor
      分支再减 `5`；caster 若也是被击目标，则 `+0x17` 从 `50` 变为 `16`。
  - 该 apply 不写 runtime-A，不改位置、朝向、fire/terrain 或 route-work；写入范围是
    runtime-B、目标兵力镜像和可选 side-local food/raw lane。`0x080561F0` 是 presenter，
    不拥有 gameplay 写入。
  - `0x080562D4` 与 `0x08056340` 都以 `pop r0; bx r0` 返回保存 LR；对应 native
    `r0` 分别是调用点后的 `0x080279C1 / 0x0805637F` 和间接 wrapper 后的
    `0x08056FAD`，不是业务成功布尔值。外层 `0x08056E5C` 最终仍固定返回零。
  - `0x08027960` 在 5% early reject 与
    `0x0200EFB0 > 0x63 || 0x0200EFB8 <= 0x4650` 总 gate 后，先尝试
    `0x08024F18` 落雷；该 gate 等于 `0x08055CBC(actor) != 0 && EFB0 > 0x46`。
    成功后直接调用共用 `0x080562D4` 并返回 `1`，不会继续虚报等后续分支。
- `0x081E4980..0x081E4994`：
  - `晴 / 曇 / 雨雲 / 雨 / 豪雨`
  - `0x081E4994 = どの天候に%s`
- `0x081E4998..0x081E49B4`：
  - `上 / 右上 / 右下 / 下 / 左下 / 左上 / 無風`
  - `0x081E49B4 = どの風向きに%s`
- `0x080551F0(kind)`：
  - 现在可直接写成：
    - **shared weather/wind selector chooser runner**
  - `kind == 0`：
    - item_count = `5`
    - text table = `0x081E4980`
    - prompt = `0x081E4994`
  - `kind != 0`：
    - item_count = `7`
    - text table = `0x081E4998`
    - prompt = `0x081E49B4`
  - chooser return `0xFFFF` 表示 cancel
- `0x08055348()`：
  - `0x080551F0(0)`；即 **天候変化 selector wrapper**
- `0x08055568()`：
  - `0x080551F0(1)`；即 **風向き変化 selector wrapper**
- `0x080550F4(officer, kind)`：
  - 现在已能 exact 到：
    - **shared weather/wind success RNG gate over capable-member max effective-int**
  - `kind == 0` 时用 `0x0804DD10(officer, out_list)`
  - `kind != 0` 时用 `0x0804DD3C(officer, out_list)`
  - chance = `max(0, max_effective_int(member_list) - 10)`
  - best member 还会被 `0x0805B200(best, 0x32)`，并写入 `0x0200FDC4`
  - 若 `*(u16*)0x0200FD60 != 0`，chance 被强制成 `100`
- `0x08055394(officer)`：
  - `0x080550F4(officer, 0)`；即 **weather-change success gate wrapper**
- `0x08055580(officer)`：
  - `0x080550F4(officer, 1)`；即 **wind-change success gate wrapper**
- `0x08055464(officer, weather_idx)`：
  - **top-level 天候変化 apply family**
  - success：
    - `0x080553BC(officer, weather_idx)`
  - fail：
    - `0x0805B88C(officer, 1)`
    - msg id = `0x1F6B`
- `0x080553BC(officer, weather_idx)`：
  - **weather-change success apply tail**
  - `0x0200F3EC[0x0D] = weather_idx`
  - `0x08047268()` + `0x0803D228()` + `0x080338FC()`
  - success msg id = `0x1F6A`
  - `0x0803FDCC(1)` -> set `0x0200F3EC[0x12]` bit `0x0040`
  - `0x0200F3EC[0x0E] = 0`
- `0x080554F8(officer)`：
  - `choice = 0x08055348()`
  - `choice != 0xFFFF` 时转 `0x08055464(officer, choice)`
- `0x08055798(officer, dir_idx)`：
  - **top-level 風向き変化 apply family**
  - success：
    - `0x08055698(officer, dir_idx)`
  - fail：
    - `0x0805B88C(officer, 1)`
    - msg id = `0x1F6E`
- `0x08055698(officer, dir_idx)`：
  - **wind-change success apply tail**
  - `dir_idx != 6` 时：
    - `0x0200F450[3] = dir_idx`
    - `0x0200F450[4] = 1`
  - `dir_idx == 6`（`無風`）时：
    - `0x0200F450[4] = 2`
  - `0x08047200()` + `0x0803D2E8()` + `0x080338FC()`
  - success msg id = `0x1F6D`
  - `0x0803FE0C(1)` -> set `0x0200F3EC[0x12]` bit `0x0080`
  - `0x0200F3EC[0x0F] = 0`
- `0x0805582C(officer)`：
  - `choice = 0x08055568()`
  - `choice != 0xFFFF` 时转 `0x08055798(officer, choice)`
  - `0x0200F450[4] == 2` 不是 strong wind
  - 而是 **`無風 / calm`**
  - 因而 section 21 那条 randomized `row0` 现在应改读成：
    - **calm/no-wind randomized row**

- 9-slot stratagem availability table
- 9-entry handler dispatch table
- outside-menu engineering / repair families
- unit-target stratagems
- map-target stratagems
- weather selector
- wind-direction selector

##### 退却

- `0x081E47E0`：
  - top prompt：
    - `0x080DF5E4 = %s様、\nどうなさいますか？`
  - 两项选择：
    - `0x080DF600 = 抗戦`
    - `0x080DF608 = 退却`
- `0x0804CFF8`：
  - return `1` iff selected index = `0`，也就是 `抗戦`
  - return `0` 则落到 `退却` / result-transition tail
- `0x081E4A60`：
  - retreat-submenu string family
  - 当前已对上的关键文本有：
    - `%sの部隊は追撃を受け\n%d人の兵士を失いました`
    - `%sの部隊を追撃し\n%d人の被害を与えました`
    - `%sの部隊を\nどこへ退却%s`
    - `退却できる都市が%s`
    - `どの退却を%sか？`
    - `城内 / 隣接都市 / 全軍退却 / 待機武将`
- `0x08057928`：
  - retreat target / retreat-city selector family
- `0x08058BAC(officer)`：
  - 是 shared retreat-result apply family
  - 外部 caller 目前已锁到：
    - `0x0804D28C` result-transition tail
    - `0x080506E4` decisive pre-confirm reject path
  - 它直接引用 `0x081E4A60` 那整张 retreat string table
  - 现在已可直接按 exact flow 建模：

```text
selected_city = 0xFF

wait_count = 0x0800A9E4(0x10, current_battle_city, 0x020106A8)
if wait_count != 0:
    0x08056FC0(local_city_list, 7)
    0x080AC36C(5, current_battle_city, local_city_list)
    selected_city = 0x080583D0(current_officer, city_list, 1)
    if selected_city != 0xFF:
        for i in range(wait_count):
            0x080588EC(wait_list[i], selected_city)

prisoner_count = 0x0800A9E4(0x80, current_battle_city, 0x020106A8)
if prisoner_count != 0 and 0x080A830C(current_battle_city) != 0xFFFF:
    0x08056FC0(local_city_list, 7)
    0x080AC36C(5, current_battle_city, local_city_list)
    0x08058B30(current_officer, city_list)

if current_officer == 0xFFFF:
    if selected_city == 0xFF:
        selected_city = current_battle_city

    gold = 0x080A8564(current_battle_city)
    0x080A8608(current_battle_city, gold)
    food = 0x080A8644(current_battle_city)
    0x080A86E8(current_battle_city, food)

    0x080A85C4(selected_city, gold)
    0x080A86A4(selected_city, food)
else:
    0x08056FC0(local_city_list, 7)
    0x080AC36C(5, current_battle_city, local_city_list)
    0x08058064(current_officer, city_list, 0)
```

  - 其中：
    - `0x080583D0(officer, city_list, mode)` = waiting-officer retreat target selector family
      - `mode == 0/1` 分别挂 `0x081E4A7C[0/1]`
      - 也就是：
        - `待機武将をどの都市に退却%s`
        - `捕虜武将をどの都市に移動%s`
      - 同 owner 候选使用 tag `0x0D`，中立候选使用 tag `0x0F`
      - `0x0805C5DC(officer) != 0 && 0x0805BE20(officer) == 0` 时调用人工
        `0x080BF7D8`；否则才落到自动 `0x08057944`
    - `0x08058B30(officer, city_list)` = prisoner-transfer target apply family
      - `target = 0x08058760(officer, city_list)`
      - `target == 0xFF` 时直接返回
      - 否则在 `0x080ABC04(current_battle_city) != 0` 时先显示：
        - `0x081E4A88[0] = 捕虜武将を%sへ移動させます`
      - 然后统一走 `0x080411FC(current_battle_city, target)`
    - `0x08058D70(officer)` = `全軍退却 / 待機武将` follow-up runner
      - 若 `!0x080AC458(5, current_battle_city)`，只显示 `0x081E4A6C`
      - 否则先经 `0x08058294(0x081E4A8C)` 跑二选一：
        - `全軍退却`
        - `待機武将`
      - 选 `全軍退却` 时：
        - 先经 `0x080585C0(officer, city_list)` 调人工 `0x080BF948`
        - `0x080585C0` 只返回 picker 结果是否不等于 `0xFF` 的布尔值，不返回城市 id
        - 成功后再落到 `0x08058BAC(officer)`；BF948 城市不传入该函数，shared tail 内的
          waiting/prisoner/current-root selector 必须分别执行
      - 选 `待機武将` 时：
        - 改走 `0x0805899C(officer)`
    - `0x0805899C(officer)` = waiting-officer subset retreat family
      - `wait_count = build_list(type=0x10, current_battle_city, 0x020106A8)`
      - `wait_count == 0` 时只显示 `0x080E2110 = 待機武将は%s`
      - 否则先经 `0x080583D0(officer, city_list, 0)` 选目标城市
      - 目标为 `0xFF` 时直接返回；否则清空 `0x02010A10[0..400]` marker table
      - 再经 `0x080AF9BC(..., 0x081E4A84, ..., 0x020106A8, 0x02010A10, 0x0201059C)` 让玩家在：
        - `どの武将を退却%s`
      - picker 返回 `0/0xFFFF` 时直接返回；正返回不等于选中数，ROM 仍独立扫描 marker
      - 对每个 `0x02010A10[i] != 0` 的条目，执行 `0x080588EC(wait_list[i], target_city)`
    - `0x080588EC(officer, city)` = concrete-officer retreat/move apply
      - 先跑 `0x080097AC` / `0x0805CD38` / `0x0805BC70(officer, 0)` / `0x0805A924`
      - 最终统一经 `0x0805746C(officer, city, 1)` 落地
      - `0x0805CD38` 在 `0x0805CD8E` 经 `0x0805AD1C(officer, 0)` 把 runtime-B `+0x12` 兵力
        重置为 `0`（并置 x/y=FF、mode-next/linked-next=FFFF、`+0x14/+0x15/+0x16=0`、
        linked-root=self；保留 `+0x08/+0x09/+0x17`），因此随后 `0x0805746C` 追击读到
        `+0x12=0`、零损失——未参战的预备武将没有战场伤亡，其战略兵力另随本人移入城市。
        `0x0805BC70(officer, 0)` 清 `+0x1A` 位 `0x0700` 后置 `0x081E4B5C[0]=0x0100`（class 0）。
      - Python 重建：`_battle_ai_retreat_waiting_officer_apply_080588ec`
        （`_battle_ai_officer_runtime_reset_0805cd38` +
        `_battle_ai_battle_class_set_0805bc70` + `_battle_ai_move_officer_to_city_0805746c`
        追击/移城），由 `0x08058BAC` 待機武将路径与 `0x08026590` MAKE_AWAY（`0x08026622`
        调 `0x080588EC`）共用；`0x0805CD38` 重置保留 `unit_soldiers`，瞬态 `0x0805A924`
        接链对 Python 放置无持久影响，未单独投影。严格实现另以已闭合的
        `0x08009924` 投影 `0x0805746C` 下游的目标城战略插链，使源城摘链、runtime-A 与
        源/目标城市高层列表保持一致。
    - `0x0805746C(officer, city, flag)` = retreat-city pursuit/mark builder；不是无条件 city writeback
      - id 表三个 halfword 初值全为 `0xFFFF`，mark 表三个 halfword 初值全为 `0`。每轮先以 `0x0805AB40(current)` 保存 linked-next，后读取 result/item/stat 并写当前 id/mark，最后才令 `current = saved_next`；因此本轮 apply 改链不会改变扫描顺序
      - 原生构造空间只有三项，循环内没有第四项容量门。严格 Python 只接受一至三项完整链；发现第四项、循环或缺失 raw 镜像时在任何 gameplay 写入前拒绝，不截断、不重排，也不模拟越界破坏
      - 直接 mark 的短路优先级严格为 result-state `5`、`0x0805C9A8(current)` 命中 runtime-A item bitfield `0x00700000`、result-state `6`；result-state `5` 会在调用 item helper 前短路。命中任一项均写 mark `1`、把最终追击标志清为 `0`，且该条目不调用 RNG
      - 需要评分且当前条目的 linked-root active-head bit 非零时，以首个输入 officer 的 `0x0805A6B8` linked root 计算 pressure：先取 `0x0804D658(root)` 周围敌军数；若为 0，再取 `0x0802CED4/0x0802CB60` 最近敌军距离。每个评分项都会覆盖 pressure，尾部伤亡使用最后一个实际评分项留下的值
      - `flag == 1` 时追击率：`min(100, max(0, floor((0x08006AF4 + 0x08006BAC) * 3 / 2) - 120))`
      - `flag == 0 && linked-root active-head bit != 0` 时追击率：`min(100, max(0, floor((max(武力,知力)*4 + min(武力,知力)) / 2) - pressure))`
      - `flag == 0 && linked-root active-head bit == 0` 仍调用一次 `0x08071468(0)`；无论返回值如何，随后都强制写 mark `1` 并把最终追击标志清为 `0`
      - 评分路径的 `0x08071468(chance)` 成功时写 mark `1` 并把最终追击标志置为 `1`；失败时 mark 保持 `0`，但不会清除较早评分项留下的追击标志。后续直接 mark 或 inactive 强制 mark 会再把该标志清为 `0`
      - 扫描结束时最终追击标志仍为 `1` 才执行 `0x08057130` 与 `0x080571C8`
      - `0x08057130` 在 `0x0805C0DC && 0x0803F000 && 0x0805BEA8` 成立时，把 `0x0803DA04(0x0805BD18(officer))` 的 side-local food 清零后，经已闭合的 `0x080A86A4` 以静态上限 `50000` 加入退却城市，再清 `0x0805C08C(officer, 0)`；current-city work、目标 city object/table 和 officer runtime-B record/table 均同步写回
      - `0x080571C8` 损失率：`loss_percent = 100 - min(100, max(0, u8(0x0805AF48 + 0x0805AEE8 + 50) - (pressure >> 1)))`；损失兵力为 `floor(0x0805ACF8(officer) * loss_percent / 100)`，再经 `0x0805AD1C` 同步写入 runtime-B `+0x12` record/table 与 BattleUnit/officer 投影
      - 损失非 0 时按 `0x0805C5DC(officer)` 选择 `0x081E4A60[0/1]`：被追击损失 / 追击造成伤害
      - 最后固定调用 `0x080572A0(ids, marks, city, 1)`；该 helper 按 index `2 -> 1 -> 0` 逆序处理，mark `1` 调 `0x0805EA54(officer, city)`，mark `0` 调 `0x0805E788(officer, 0x0805BD18(first)==1 ? 0 : 3, 0, 0)`
      - `0x080572A0` 进入时会把 `0x080AA7C8(city) != 0` 缓存在本地 neutral flag。仅在反向 index `2`（也就是 `ids[0]` 根条目）、该条目 mark 为 `1`、neutral flag 非零、且结算前缓存的 `0x0805BEA8(officer)` runtime-B `+0x1A bit 0x20` 非零时，`0x08057424` 才在 `0x0805EA54` 之后调用 `0x0800947C(city, ids[0])`；这里的 gate 不是 `0x0805BD98` linked-root active-head bit
      - `0x0800947C(city, first)` 先读 `0x080A827C(city)`；head 为 `FFFF` 或 `0x08009040(head)` 为真时立即返回。否则清旧 head 的 runtime-A `0x0100`，经 `0x080A82A0 -> 0x080093C8` 摘下 first，再令 `first.next = 当前 head` 并把 city head 改为 first；随后清 first runtime-B `+0x08 bit 0x0400`、置 runtime-A `0x0100`。若 city `+0x0C/+0x0E` 等于 first，则分别调用 `0x08009590(city,2/3)` 从 first 后继链选同 status kind 的替代者，找不到写 `FFFF`
    - `0x08057F54(side)` = same-side non-primary ring retreat follow-up runner
      - 会先经 `0x080AC36C(0x80, current_battle_city, local+8)` 建 `city_list`
      - 然后扫描 `idx = 0..5`
      - 只处理同时满足：
        - `0x0803FF80(idx) == side`
        - `idx != 0`
        - `idx != 3`
      - 对每个命中的 mode：

```text
officer = 0x0803FE9C(idx)
while officer != 0xFFFF:
    next_officer = 0x0805A890(officer)
    if 0x0805BD98(officer) != 0:
        show 0x081E4A68 first prompt family
        0x08057AA8(officer, city_list, 0x0201059C, 1)
    officer = next_officer
```

        - **result-side same-side support/sub-ring retreat-city runner**
      - caller 不消费它的返回值；工程上应按 side-scoped apply helper 实现，而不是 side-return helper
    - `0x08058064(officer, city_list, flag)` = concrete-unit retreat loop / result-state writer
      - 它会先取：
        - `mode = 0x0805BD18(officer)`
        - `battle_class = 0x0805BC24(officer)`
      - 然后循环：

```text
while True:
    leader = 0x0803FE9C(battle_class)
    if leader == 0xFFFF:
        0x08057F54(mode)
        0x0200F450[5] = 0 if mode == 1 else 1
        0x0200F450[6] = 2
        return

    show 0x081E4A68:
      - %sの部隊をどこへ退却%s
      - 退却できる都市が%s
      - どの退却を%sか？
      - 城内 / 隣接都市

    if 0x08057AA8(leader, city_list, 0x0201059C, 1 if flag == 0 else 0) == 0:
        return
    flag = 0
```

      - `0x08057AA8` 返回 `0` 时在 `0x080580FA -> 0x08058150` 立即结束，不能继续
        取下一颗 mode head；返回 `1` 才在 `0x08058108` 把 `flag` 清零并回到
        `0x0805809C`
      - 因此第一次从 `flag=1` 进入时 `r3=0`，只要成功跑过一轮，后续一律
        `r3=1`

    - `0x08058E88(mode)` 则是这组 tail 的 outer dispatcher：
      - `mode == 3` 时，取 `0x0803FE9C(3)` 后直接走 `0x08058064(officer, city_list, 0)`
      - 其余 mode 时，取 `0x0803FE9C(mode)` 后走 `0x08058BAC(officer)`
    - `0x08057944(count, city_ids, tag_bytes)` = non-interactive city auto-picker
      - `count == 1` 时直接返回唯一城市
      - 否则从 index `0` 顺序扫描，遇到首个 `tag == 0x0A` 立即返回该城市
      - 没有 tag `0x0A` 时，metric 直接读取 city runtime `+0x16` 的
        `0x080A8724(city)`；旧最大值只有在严格大于当前值时才保留，因此相等值也会
        更新 winner，最终返回**最后一个并列最大值**
      - 每个非 tag-`0x0A` 候选至少调用一次 `0x080A8724`；成为当前 winner 时再调用
        一次，以回读值更新 best halfword
      - `count == 0` 的函数本体会返回初始 sentinel `0xFF`，但 `0x08057AA8` 的零候选
        分支不会调用本函数

      严格 Python picker 保留这一可观察调用顺序：候选 id/tag 表先构造，不预填 metric；
      `count == 1` 与首个 `tag == 0x0A` 直接返回且 metric call trace 为空；只有实际进入
      比较分支才从 live city runtime table 延迟调用 `0x080A8724`，并分别记录
      `compare_with_current_best` 与 `winner_value_reload`。`0x08057AA8` 的零候选分支把
      `0x08057944` 标为未调用，而不是调用其 count-zero body 后复用 `0xFF`。

      完整 body `0x08057944..0x08057A20` 的 SHA-256 为
      `da9b320ef0bd177f90ab1f10ec62a76e7911afa23130e663460d3ae77a5a356a`；两个 BL
      固定为 `0x080579C4/0x080579EE -> 0x080A8724`。全 ROM direct caller 只有
      `0x08057C9E/0x080585AA/0x080588D6/0x08059BFE/0x0805A222`。

      - `0x080A8724(city)` 读的是 ROM 唯一一张 city runtime table（`0x080A8188(city)`
        指针，每条 0x5C）里该城的 `+0x16`。该表是 gameplay 全程读写的单一 live 结构。
        Python 把它拆成 per-city 对象记录 `city.gba_runtime_raw_record` 与中央表
        `state.gba_city_runtime_table_raw` 两份镜像：office-slot setter
        `0x080A8458/0x080A8408`（含 `0x080097AC` 清離任軍師 `+0x0C`）与金/粮 op 只写对象，
        故对象的活跃列（`+0x0C/+0x0E/+0x12/+0x14/+0x16`）会相对中央表漂移。退却选城
        建模因此要求两份镜像逐字节一致，由 `normalize._mirror_city_records_to_table` 在
        `repair_state_links` 末尾与 `gba_war_launch_apply` 读表前，把每城对象整条 0x5C
        记录刷进中央表来保证（结构列 `+0x00/+0x02/+0x03/+0x18` 本就一致、复制无影响）。
        `0x08058BAC(actor==0xFFFF)` 的严格资源 helper 是该一般镜像规则的局部提交点：它按
        原生六调用顺序完成 object 写入后，立即把源/目标两条 0x5C record 写回中央表。

工程上已经可以把 `退却` 单独建模成：

- `抗戦 / 退却` top split
- retreat-city / retreat-mode selector
- selected waiting-officer subset `0x08058D70 -> 0x0805899C -> 0x080588EC`
- shared retreat-result apply tail `0x08058BAC`（待機武将、捕虜移動、金糧搬運、mode 0/1/2 current-officer 退却）
- `0x0805746C -> 0x08057130/0x080571C8 -> 0x081E4A60` pursuer / casualty post-message family

selected waiting-officer subset 和 selected all-army
`0x08058D70 -> 0x080585C0 -> 0x08058BAC` 的 outer/shared/current-primary 桥都已可执行。
全军路径的精确语义不是“先选一个
全军统一目标”：BF948 只控制是否进入 shared tail；待机、俘虏和 current-root 随后各自按
原生分支重新选择。该局部闭合仍不等于 primary 行动选择或完整战场 COM 已完成。

##### 決戦

- `0x0804AE20`：
  - 负责建立 `0x0200F450[5] / [6]` 这两颗 battle-state bytes
  - 每个命中分支和 `[5] != 0xFF` 保持分支返回 `1`；末尾无结果分支返回 `0`
  - exact flow：

```text
if 0x0804ADB4(1):
    [5] = 0
    [6] = 0
elif 0x0804ADB4(0):
    [5] = 1
    [6] = 0
elif [5] != 0xFF:
    keep current state
elif !0x0804ADD8(1):
    [5] = 0
    [6] = 1
elif !0x0804ADD8(0):
    [5] = 1
    [6] = 1
elif 0x0803F000() && 0x0803EEA8() == 0:
    [5] = 1
    [6] = 4
else:
    fail
```

- 其中：
  - `0x0804ADB4(side)` = thin wrapper over `0x0803EE64(side)`
    - exact flow：

```text
return 0x0803EE64(side)
```

  - `0x0803EE64(side)` = side-local ruler-defeat bit predicate
    - exact flow：

```text
mask = (side != 0) ? 2 : 1
return 0x0200F450[8] & mask
```

  - `0x0804ADD8(side)` = side-local **non-empty linked-root ring predicate**
    - exact flow：

```text
mode = (side != 0) ? 3 : 0
return 0x08040834(mode, 0, 0) != 0
```

    - 因此调用方使用 `!0x0804ADD8(side)` 才表示该 side 的 primary linked-root
      ring 为空；不能把 helper 自身命名为空 ring predicate

  - `0x0803F000()` = `0x0200F3EC[0x10] == 0`
      - `!0x0803F000()` = 海戦-mode
      - `0x0803F000() != 0` = 非海戦 battle-mode
  - `0x0803EEA8()` = raw gate_state getter
    - exact flow：

```text
return 0x0200F3EC[0x11]
```

  - `0x0803EEC4(value)` = raw set `0x0200F3EC[0x11]`
  - `0x0803EEF8(delta)` = capped subtract on `0x0200F3EC[0x11]`
    - 入口实际经 `0x0200F3FD` 这颗 byte-pointer alias
    - helper `0x08071238(ptr, delta)` 的 exact 行为是 `*ptr = max(0, *ptr - delta)`
  - `0x0803EF30(delta)` = capped add on `0x0200F3EC[0x11]`
    - cap = `0x081E3938[current_battle_city]`
    - helper `0x080711D4(ptr, delta, cap)` 的 exact 行为是 `*ptr = min(cap, *ptr + delta)`
  - `0x0803EFBC()` = `!0x0803F000() && 0x16 <= current_city_work[0x0C] <= 0x1C`
    - 也就是海戦 且命中一段 special gate-map-class range 的 predicate
  - `0x0807104C(a, b, c)` = `c == 0 ? 0xFFFF : floor(a * b / c)`
  - `0x08071500(n)` = `n == 0 ? 0 : (0x08071498() % n)`
  - `0x080CBB6C(a, b)` = signed quotient helper（当前 battle callers 全是正数输入时，可直接按 `floor(a / b)` 理解）
  - `0x080CBFB0(a, b)` = unsigned floor quotient
  - `0x080CC028(a, b)` = unsigned remainder
  - `0x0200F450[6] == 4` = **決戦 state selector**
  - 固定 ROM 证据：
    - `0x0804AE20..0x0804AF68`，328 bytes，SHA-256 =
      `6b932897bcea4a8a9c22d7b5fba6508869fd0120519d6d73fae405dae6f62ba1`
    - `0x0804ADB4..0x0804ADD8`，36 bytes，SHA-256 =
      `86fd121a59e6d76fba36bc8e28675a4826a3dcdcc5f233ac69a510560b8f90d8`
    - `0x0804ADD8..0x0804AE20`，72 bytes，SHA-256 =
      `aafdb98c0e0f8e7f2c0262cb39bd503950771fae811362be024927f1de283506`
    - `0x0803EE64..0x0803EEA8`、`0x0803EEA8..0x0803EEC4`、
      `0x0803F000..0x0803F024`、`0x08040834..0x080408F4` 的 SHA-256 依次为：
      `0ed77b8d786799c6bb124721388025013929992124077f41b47ce7e0ac0fc417`、
      `19d5a008d772dd175bee1cddc645f4258694c500d1c83deddba05c69eba9c648`、
      `d3f30d21053ae1d1401d9c7b86caef6de309a9a8f1402f57161677f02e9cd95a`、
      `aecc8b9661ee14b30fd9fbcf75e59433dc0ad937588bd8f280f395bf31e765a7`
    - AE20 的六个 BL 顺序为
      `AE26->ADB4, AE56->ADB4, AE9E->ADD8, AED6->ADD8, AF14->3F000, AF20->3EEA8`
    - 全 ROM 扫描得到五个直接 caller：`0x08023562`、`0x0804BC7E`、
      `0x0804BCD0`、`0x0804BFDC`、`0x0804CE30`
  - Python `gba_battle_result_conversion_0804ae20` 已按上述短路顺序执行：
    - 强制要求 0x1F8-byte current-battle-work、0x64-byte current-city-work 和
      `[5]/[6]/[8]`、mode、gate 的 decoded alias 已物化且一致；缺失或分叉直接报错
    - 只允许写 `0x0200F450[5]/[6]`，不写 runtime-A/B、current-city-work 或
      route-work，RNG 调用数为零
    - 双方 ruler bit 同时存在时先判 side 1；双方 primary ring 同时为空时也先判
      side 1；`[5] != 0xFF` 时不改任何 byte
    - `0x08023562` 在 readiness/active clear-rebuild 后直接返回 AE20 结果；
      `0x0804BC7E/BCD0` 将非零结果转换为 BC54 的 `return 0`；
      `0x0804BFDC` 将非零结果转换为 BD8C 的 `return 1`；
      `0x0804CE30` 位于 `TAIKI_KAIFUKU -> TAIKI_FIRE` 之后
    - `0x0804C818` 内的自动 unit step 若 AE20 返回非零，会直接结束 mode/turn，
      不再执行 TAIKI；只有 C818 返回零时才执行 TAIKI 后的第二次 AE20。结果非零时
      不进入 `EVERYTURN2`
    - selector `0/1` 可由 `[5]` 投影为已证明的胜方；selector `4` 只记录
      `0x080506E4` continuation pending，不结算、不推导最终胜方；其他既有 selector
      不由本 helper 猜测解释
- `0x080506E4`：
  - 只在 `[6] == 4` 时走 decisive-battle path
  - exact flow 现在是：

```text
if [6] != 4:
    return

if 0x080AC458(5, current_battle_city) != 0:
    if 0x080506B4() == 0:
        0x08058BAC(0x0803FE9C(0))
        return

[6] = 0xFF
[5] = 0xFF
0x080015B0(0x24, 1)
0x080015B0(0x25, 1)
0x080504BC()
```

  - 也就是说，`[6] == 4` 只是进入 decisive family 的 selector
  - 真正落到 confirm wrapper 前，还会经过一层 `0x080506B4` 的 pre-confirm resolve
- `0x080506B4`：
  - 是 decisive pre-confirm resolve wrapper
  - 若 `0x080401F5(0) != 0`，走 `0x08050514`
  - 否则走 `0x080505D0`
- `0x08050514`：
  - 是 player-facing gate-break response menu
  - 挂着：
    - `0x080E0300 = %s様、門を破られました\nどうなさいますか？`
    - option table `0x081E48E0 = 決戦 / 退却 / 撃退 / 金と兵糧`
  - 内部还会把 `0x0200F450[6] = 5`
    - menu result `== 0` 时返回 `1`
    - menu result `!= 0` 时返回 `0`
- `0x080505D0`：
  - 是 AI-side resolver for the same `決戦 / 退却 / 撃退 / 金と兵糧` menu family
  - 现在已可直接按 exact flow 建模：

```text
ratio = 0x08071278(0x0802DFD4(0, 0), 0x0802DFD4(3, 0))
if ratio > 0x46:
    return 1

pick = 0x08040AC0(0, 1)
shortlist = 0x020106A8
0x0800BE30(shortlist, 1, 0)

if pick > 4 and 0x08006AF4(shortlist[4]) > 0x59:
    return 1
if 2 < pick <= 4 and 0x08006AF4(shortlist[2]) > 0x5E:
    return 1

chance = 100
chance = max(0, chance - 0x08006BAC(0x08040110(0)))
chance >>= 2
return 0x08071468(chance)
```

  - 也就是说，这里不是在测 `0x020106A8 +4/+8` 的 raw field，而是在测 sorted shortlist 第 `2 / 4` 名 officer 的 `effective martial`
    - 它就是 `0x0803FE9C(0)` 起步、沿 `0x0805AB40` 扫描的 collector count
    - `include_bit_clear = 1` 时不会再过 `0x0805BD98(current)` linked-root active-head bit 过滤
- `0x080504BC`：
  - 是 decisive-battle confirm wrapper
  - 它直接挂着：
    - `0x081E48C8 = この地での決戦を%s`
    - `0x081E4891 = 決戦に臨みますか？`
  - 在这句确认之后，还会再分出两条 decisive-setup subfamily：
    - 若 `0x080401F5(3) != 0`，走 `0x0804EA70`
    - 否则走 `0x0804EAB8`
  - 两条返回 `1` 时进入 `0x08050425`
  - 返回非 `1` 时进入 `0x0804FBF5`
- `0x0804EA70`：
  - 是 player-facing decisive setup menu
  - 直接挂着：
    - `0x081E4868 = %s様、\n何番勝負を%sか？`
    - option table `0x081E4848 = １番勝負 / ３番勝負 / ５番勝負 / 先鋒 / 次鋒 / 中堅 / 副将 / 大将`
- `0x0804E4F5(seed)`：
  - 是 player-facing `seed -> setup_code` normalizer
  - exact 规则现已可直接实现：

```text
prompt("%s様、何番勝負を%sか？")
visible_count = (seed >> 1) + 1
menu_idx = menu(first visible_count entries of 0x081E4848)
return (menu_idx << 1) + 1
```

  - 也就是说：
    - `seed = 3` 时只给 `１番 / ３番`
    - `seed = 5` 时给 `１番 / ３番 / ５番`
- `0x0804EAB8`：
  - 是 AI-side decisive setup predicate
  - 现在已可直接按 exact flow 建模：

```text
ratio = 0x08071278(0x0802DFD4(3, 1), 0x0802DFD4(0, 1))

if ratio > 0x3B and 0x08071468(0x5A) != 0 and 0x0802DFD4(3, 1) > 1:
    return 1
if ratio > 0x27 and 0x08071468(0x55) != 0:
    return 1
return 0
```
- `0x0804E9FD(seed)`：
  - 是 AI-side `seed -> setup_code` normalizer
  - exact flow 现在是：

```text
load/sort side-3 candidate list into 0x020106A8
load/sort current_battle_city candidate list into 0x020106A8

if seed == 3:
    return 0x0804E598(lhs_candidates, rhs_candidates)
return 0x0804E774(lhs_candidates, rhs_candidates)
```

  - 其中 `0x0804E598` 与 `0x0804E774` 都会先把候选 officer ids 过一遍 `0x08006AF4`
  - `0x0804E568(a, b)` 的 exact 条件也已经拿到：

```text
return a >= (b + 5)
```

```text
*ptr -= min(*ptr, value)
```

  - `0x0804E598(lhs, rhs)` 的 exact 规则现已可写成：

```text
lhs3 = [0x08006AF4(lhs[i]) for i in 0..2]
rhs3 = [0x08006AF4(rhs[i]) for i in 0..2]

if lhs3[0] >= rhs3[0] + 5:
    return 1
if lhs3[1] >= rhs3[1] + 5:
    return 3
if lhs3[2] >= rhs3[2] + 5 and lhs3[0] >= rhs3[1] + 5:
    return 3

rhs_adv = sum(rhs3)
rhs_adv -= min(rhs_adv, sum(lhs3))
chance = 100
chance -= min(chance, rhs_adv)
return 3 if 0x08071468(chance) != 0 else 1
```

  - `0x0804E774(lhs, rhs)` 的 exact 规则现已可写成：

```text
lhs5 = [0x08006AF4(lhs[i]) for i in 0..4]
rhs5 = [0x08006AF4(rhs[i]) for i in 0..4]

if lhs5[0] >= rhs5[0] + 5:
    return 1
if lhs5[1] >= rhs5[1] + 5:
    return 3
if lhs5[2] >= rhs5[2] + 5:
    if lhs5[0] >= rhs5[1] + 5:
        return 3
    return 5

rhs_adv = sum(rhs5)
rhs_adv -= min(rhs_adv, sum(lhs5))

if rhs_adv <= 0x18:
    chance = 100 - rhs_adv
    if 0x08071468(chance) != 0:
        return 5
    if 0x08071468(chance) != 0:
        return 3
    return 1

if rhs_adv <= 0x31:
    chance = 100 - rhs_adv
    if 0x08071468(chance) != 0:
        return 3
    if 0x08071468(chance) != 0:
        return 5
    return 1

if 0x08071468(rhs_adv) != 0:
    return 1
if 0x08071468(rhs_adv) != 0:
    return 3
return 5
```
- `0x08050425`：
  - 是 decisive confirm 之后的 accepted branch
  - 当前已能 exact 到：

```text
open 0x020223D8 presenter
show current_battle_city side
0x0804FD81()
0x0805040D()
current = 0x08040111(1)
message(current, 0x080E02D4 = "城内に突入するぞ！")
0x0200F450[6] = 5
refresh / rebuild battle scene
```

  - 其中前两步现在已经可以再展开成 exact 的 siege-prep family：
    - `0x0804FD80()`：
      - 从 `0x0803FE9C(3)` 开始沿 `0x0805A890 = runtime-B +0x0C next` 扫整条 side-3 chain
      - 对每个 `(runtime-B +0x1A) & 0x0007` 命中 `5 / 6` 的单位：
        - `0x0805BBAC(officer, 0)` 会沿 `runtime-B +0x10` 指向的 linked-root chain，把 low-3-bit `unit_type` 清成 `0`
        - 然后分别执行：
          - `0x0804001C(1)` -> `0x0200F3EC[0x14] += 1`
          - `0x080400D4(1)` -> `0x0200F3EC[0x15] += 1`
      - 结合 GBA 兵科顺序 `歩兵 / 騎兵 / 弩兵 / 強弩 / 連弩 / 衝車 / 発石車`，这两颗 byte 现在可以保守落成：
        - `0x0200F3EC[0x14] = 衝車 carryover count into siege-inside phase`
        - `0x0200F3EC[0x15] = 発石車 carryover count into siege-inside phase`
    - `0x0805040C()`：
      - 只是顺序调用 `0x0804FE00(1)` 和 `0x0804FE00(2)`
        - **pre-siege per-mode quote runner over battle mode `1 / 2`**
- `0x0804FE00(mode)`：
  - `current = 0x0803FE9C(mode)`；`current == 0xFFFF` 直接返回
  - 先过 `0x0805BD98(current)`；它先解析 linked root，再测试该 root 的
    active-head `runtime-B +0x1A bit 0x08`，不是 `current == root` 身份比较
  - 若 `0x0805CAA8(current) != 0`：
        - 会沿 `0x0805A890(current)` 链寻找第一个满足 `0x0805C5DC(officer) != 0 && 0x0805BE20(officer) == 0` 的单位
        - 再从 `0x08040834(mode, 0, ...)` 生成的同 mode ring 里随机取一员
        - 最终显示 `0x081E48C0 = 勝ち目がないようなので\n退却します`
      - 否则：
        - 若 `0x0805C5DC(current) != 0`，同样从 `0x08040834(mode, 0, ...)` 随机取一员
        - 显示 `0x081E48C4 = 逃げ場がなくては\n仕方あるまい、\n助勢いたすぞ`
        - **storm-inside prelude dialogue family over mode `1 / 2`**
  - 若 `0x0200F450[5] == 0`，tail 还会额外走：
    - `0x08058E88(3)`
    - **decisive accepted `storm inside` branch**
- `0x0804FBF5`：
  - 是 decisive setup 的 alternative branch，不是普通 reject
  - exact flow：

```text
arr_a[6] = [0xFFFF] * 6
arr_b[6] = [0xFFFF] * 6

0x080BDC34(0x020223D8)
0x0806E1C0()
0x080701B0(0x0200F450[7], 1)
0x0806CC1C()

0x0804EB38()    # shared pre-bracket normalize runner; return is ignored
menu_pick = 0x08040AC0(3, 0, 0)
count_10 = 0x080D058C(0x10, current_battle_city)
setup_code = 0x0804EC48(menu_pick, count_10)

prompt("%sを%s", 0x081E4848[setup_code >> 1], "行います")

0x0804F52D(3, setup_code, arr_a)
0x0804F52D(0, setup_code, arr_b)
0x0804F959(arr_a, arr_b, setup_code)

0x0804754C()
0x080BDB2C(0x020223D8)
0x0802B8C4()
if 0x0200F450[5] == 1:
    0x080BB5A0(0x020221FC)
else:
    0x080BBD6C(0x020221FC)
0x0803D228()
0x0803D2E8()
0x08052B7C()
0x0802ECD4(1)

0x0200F450[6] = 5
if 0x0200F450[5] == 0:
    0x08058E88(3)
```

```text
entry = base + 0x10
for idx in 0..21:
    if 0x080BA410(entry) != 0:
        0x080BA914(entry)
    entry += 0x10
```

  - `0x0804F959` 还会直接挂标题：
    - `0x080E0230 = 決勝戦`
    - **decisive alternative setup / bracket branch**
- `0x0804F52D(side, setup_code, out)`：
  - 是 decisive bracket lineup builder wrapper
  - 若 `0x080401F5(side) != 0`，走 player-facing `0x0804EED8`
  - 否则走 AI-side `0x0804F450`
- `0x0804F450(side, setup_code, out)`：
  - 是 AI-side lineup auto-builder
  - 若 `side == 3`，先经 `0x08040AC0(side, 0, 0x020106A8)` 挑当前侧候选，强度 gate 取 `0x0805BED8`
  - 否则：
    - `0x0800A9E4(0x10, current_battle_city, 0x020106A8)`
    - `0x080ABD14(current_battle_city)`
  - 两路都会把 shortlist 过 `0x0800BE30`
  - exact apply 规则现已可写成：

```text
if setup_code == 1:
    out[0] = shortlist[0]
elif 0x08006BAC(strength_metric) > 0x46 or 0x080069D8(strength_metric) > 0x5A:
    0x0804F184(setup_code, out)
else:
    0x0804F330(setup_code, out)
```

- `0x0804F184(setup_code, out)`：
  - 是 biased bracket seeder
  - exact 行为现已可写成：

```text
assert out[0:setup_code] are prefilled with 0xFFFF

if setup_code == 3:
    slot0 = rand(2)              # 0..1
    out[slot0] = shortlist[0]

    do:
        slot1 = rand(3)          # 0..2
    while slot1 == slot0
    out[slot1] = shortlist[1]

    for slot in 0..2:
        if out[slot] == 0xFFFF:
            out[slot] = shortlist[2]
else:
    slot0 = rand(3)              # 0..2
    out[slot0] = shortlist[0]

    do:
        slot1 = rand(4)          # 0..3
    while slot1 == slot0
    out[slot1] = shortlist[1]

    for src_idx in 2..4:
        do:
            slot = rand(5)       # 0..4
        while out[slot] != 0xFFFF
        out[slot] = shortlist[src_idx]
```

- `0x0804F330(setup_code, out)`：
  - 是 unbiased shortlist shuffler
  - exact 行为现已可写成：

```text
for _ in 0..99:
    i = rand(setup_code)
    j = rand(setup_code)
    shortlist[i], shortlist[j] = shortlist[j], shortlist[i]

for idx in 0..setup_code-1:
    out[idx] = shortlist[idx]
```

- `0x0804F814(winner_officer, lhs_status_ptr, rhs_status_ptr, duel_winner)`：
  - 是 `決勝戦` 的 single-pair result mapper
  - exact 行为现已可写成：

```text
if duel_winner == 0xFFFF:
    lhs = 3   # ▲
    rhs = 3   # ▲
elif duel_winner == winner_officer:
    lhs = 1   # ○
    rhs = 2   # ×
else:
    lhs = 2   # ×
    rhs = 1   # ○
```

- `0x0804F878(status5)`：
  - 是 `決勝戦` score tally helper
  - exact 规则：

```text
score = 0
for v in status5[0:5]:
    if v == 1:
        score += 2
    elif v == 3:
        score += 1
return score
```

- `0x0804F8EC(lhs_status5, rhs_status5, setup_code)`：
  - 是 decisive bracket early-stop gate
  - exact 规则：

```text
return 1 if 0x0804F878(lhs_status5) > setup_code or 0x0804F878(rhs_status5) > setup_code else 0
```

- `0x0804F959(arr_a, arr_b, setup_code)`：
  - 是 `決勝戦` presenter + bracket resolver
  - exact 规则现已可写成：

```text
lhs_status5 = [0] * 5
rhs_status5 = [0] * 5

for i in range(setup_code):
    duel_winner = 0x08046C5C(arr_a[i], arr_b[i], 0)
    0x0804F814(arr_a[i], &lhs_status5[i], &rhs_status5[i], duel_winner)
    if 0x0804F8EC(lhs_status5, rhs_status5, setup_code):
        break

render "決勝戦" board with:
  - 0x081E4854 = 先鋒 / 次鋒 / 中堅 / 副将 / 大将
  - 0x081E48B0 = ＶＳ
  - 0x081E48B4 = ○ / × / ▲
  - 0x080E0208 = %8s
  - 0x080E020C = %s
```
- `0x0804EC48(a, b)`：
  - 是 decisive setup code classifier
  - 目前 exact 规则是：

```text
if a > 4 and b > 4:
    seed = 5
elif a > 2 and b > 2:
    seed = 3
else:
    return 1

if 0x080401F5(3) != 0:
    return 0x0804E4F5(seed)
return 0x0804E9FD(seed)
```

- 另外还有一条明确文案：
  - `0x080DEB84 = %s軍は決戦の場を\n攻城戦へ持ち込みました`

所以更稳的工程边界是：

- `野戦`
- `攻城戦`
- `決戦`

这三者在高层语义上应视为并列 battle family。

- `0x08075AC0 / 0x08075D20` 确实会直接显示：
  - `野戦`
  - `攻城戦`
  - `君主`
  - `レベル`
- 但它们属于 **START -> セーブ / ロード 的 slot metadata renderer family**，不是 battle pre-scene presenter
- 也就是说，这里给出的直证是：
  - save/load summary packet 明确持久化并公开展示 `野戦 / 攻城戦` 这组 battle family label

而 `決戦` 则由独立的 state-selector + confirm wrapper 驱动。

#### 徴兵

- validator：`0x08098B84`
- amount 输入单位：`何百人`
  - 本月已做过
  - 金不足
  - 粮不足
  - 兵超人口
  - 人口太少

`徴兵` amount input 的上限现在也已 exact：

```text
max_amount =
    min(
        isqrt(min(city_population_100(city), 30000)),
        max(0, city_population_100(city) - city_soldiers(city)) // 2,
        max(0, city_population_100(city) - 500),
        city_gold(city) // 10,
        city_food(city) // 10,
    )
```

- `0x08070FB0` = `isqrt`
- `0x08071590(a, b)` = `max(0, a - b)`
- amount UI 返回 `0xFFFF` 视为取消

`0x080942D4(city, actor, amount, max_amount)` 的 exact apply：

```text
city_people_loyalty =
    (12 * amount) // (max_amount + 1)

rand_byte20_seed = rand(10) + 6
rand_byte1f_seed = rand(10) + 6

new_byte20 =
    weighted_avg(rand_byte20_seed, amount, old_byte20, old_soldiers)
new_byte1f =
    weighted_avg(rand_byte1f_seed, amount, old_byte1f, old_soldiers)

gold_cost = amount * 10
food_cost = amount * 10

city_gold        -= gold_cost
city_food        -= food_cost
city_population  -= amount
city_soldiers    += amount
city_byte20       = new_byte20
city_byte1f       = new_byte1f
actor.flag_4000   = 1
city.flag_0x0400  = 1
```

其中：

- `weighted_avg(a, wa, b, wb) = 0 if wa == 0 and wb == 0 else (a*wa + b*wb) // (wa + wb)`
- `city_people_loyalty` 写回 helper = `0x080A90B4`
- `city_population` 的 subtract helper = `0x080A8528`
- `city_soldiers` 的 add helper = `0x080A87C4`
- 若 `0x080ABC34(city)` selected-special-force gate 为真，apply 结束时按
  `0x080AA960 -> 0x080A8724 -> 0x0807F5B0 -> 0x080B1540` 拼 completion message：
  主模板 `0x080F41BC` 为 reference text `865`，suffix `0x081E1AE0` 为 reference text
  `1311`，work buffer 为 `0x0201059C`。Python 用相同参数生成
  `strategic_conscript_completed` 玩家可见事件；该路径不再标为 native pending。

#### 訓練

- shared validator：`0x08098CD0`
- 选月数执行
- cost preview 已明确

apply helper：`0x080947F4(city, officer_list, marker_list, months)`

- 对 marker 非 0 的 officer：
  - `0x0801C87C(officer, 4, months)`
- 然后：
  - `0x080AA638(city, 2)`

月结算 helper：`0x0801C9F8(city, officer_list)`

```text
for each officer in officer_list:
    remaining = dec_task_month(officer, 4)

count         = len(officer_list)
initial_month = get_task_initial_month(first_officer, 4)
remaining     = remaining_of_last_processed_officer

sum_attr0 = sum_attr(count, 0, officer_list)
sum_attr1 = sum_attr(count, 1, officer_list)
s_old     = get_city_soldiers(city)

if s_old != 0:
    gain =
        1
      + (
            ((sum_attr0 + sum_attr1) // 10)
          + count * (initial_month - remaining)
        ) // isqrt(s_old)
else:
    gain = 0

if 0x08070CE4() == 2 and 0x080ABC04(city) == 0:
    gain *= 2

if gain > 0x10:
    gain = 0x0E + rand(5)

if get_city_byte20(city) <= 0x63:
    add_city_byte20(city, gain)
    if gain != 0:
        add_city_byte1F(city, (gain >> 1) + 1)

if remaining == 0:
    clear_city_flag(city, 2)
    if viewer_active(city):
        build_completion_message(...)
```

raw helper 映射：

- `get_task_initial_month` = `0x0801C6F8(officer, 4)`
- `get_city_soldiers` = `0x080A8724(city)`
- `get_city_byte20` / `add_city_byte20` = `0x080A9218 / 0x080A9284`
- `get_city_byte1F` / `add_city_byte1F` = `0x080A910C / 0x080A9170`
- `clear_city_flag(city, 2)` = `0x080AA684(city, 2)`

因此 `訓練` 已可直接按 exact numeric formula 复刻。

#### 製造

- actor 预选位：`0x0801EC94(current_city, 1)`
- 5 类可制造对象：
  - 弩
  - 強弩
  - 連弩
  - 衝車
  - 発石車

```text
available_choice_count =
    count(tech >= 20, 40, 60, 80, 100)
```

- `tech < 20` 时直接报 `技術力が足りません`
- 也就是说 choice `0..4` 分别对应 tech 门槛 `20 / 40 / 60 / 80 / 100`

- `弩 / 強弩 / 連弩`：当前库存 `>= 9999` 则报 `これ以上、製造できません`
- `衝車 / 発石車`：当前库存 `>= 100` 则报 `これ以上、製造できません`

`0x0801CC20(city, choice)` = 标准化后的 **每月产能**：

```text
弩     : tech > 19 ? tech // 5 : 0
強弩   : tech > 39 ? tech // 6 : 0
連弩   : tech > 59 ? tech // 7 : 0
衝車   : tech > 79 ? 1 : 0
発石車 : tech > 99 ? 1 : 0
```

`0x0801CCF8(city, choice, actor)` = **单件金成本**。先取：

```text
pol_term = eff_pol(actor)
if 0x08008F78(actor) != 0:
    pol_term *= 2
```

然后：

```text
弩     : max(0, 35 - (isqrt(pol_term) + tech // 10))
強弩   : max(0, 45 - (isqrt(pol_term) + tech // 10))
連弩   : max(0, 50 - (isqrt(pol_term) + tech // 10))
衝車   : 2800 - (4 * tech + pol_term)
発石車 : 3000 - (4 * tech + pol_term)
```

`0x0801CE9C(city, choice, qty)` = **所需月数**：

```text
弩 / 強弩 / 連弩 :
    months = (qty // capacity_per_month) + 1

衝車 :
    months = 17 - (tech // 14)

発石車 :
    months = 17 - (tech // 18)
```

因此 `製造` 的数量与成本链为：

```text
if choice in {弩, 強弩, 連弩}:
    max_qty =
        min(
            city_gold // unit_gold_cost    if unit_gold_cost != 0 else 0xFFFF,
            9999 - current_stock,
            11 * capacity_per_month,
        )
    qty = input(1..max_qty)
else:
    qty = 1

total_gold_cost = unit_gold_cost * qty
months          = manufacture_months(city, choice, qty)
```

- 标准武器的 `11 * capacity_per_month` 上限，直接来自 UI/任务月数边界；它保证前三类不会被挂成超过 12 个月的制造任务
- 当 `unit_gold_cost == 0` 时，金不再约束 `max_qty`；因为 `0x0807104C(city_gold, 1, 0)` 会回 `0xFFFF`

`0x08094E51` 的 exact apply：

```text
city.manufacture_choice = choice
city.manufacture_count  = qty
stamp_task(actor, 5, months)
city_gold              -= total_gold_cost
```

对应 helper：

- `city.manufacture_choice` getter / setter = `0x080AA7F4 / 0x080AA828`
- `city.manufacture_count` getter / setter = `0x080AA864 / 0x080AA890`
- cost/month confirm prompt = `0x08094AC8`

> exact tech gate + exact 单件成本公式 + exact 数量上限 + exact 月数公式 + exact apply

#### 密偵

- actor 预选位：`0x0801EC94(current_city, 2)`
- 复用前面搜索已确定的 area-based infiltration family
- `0x0809543E` 的 apply 已 exact：
  - `0x08008EB0(officer)`：置 `bit 0x4000`
  - `0x0801C87C(officer, 6, months)`：stamp `type 6`
  - `0x08006EFC(officer, area_id)`：写 assigned area
- `type 6` 的月结算 helper = `0x0801D1FC`
  - 按 officer 读取 assigned area
  - 若 area 对应状态已失效，则直接 completion/clear
  - 否则 `0x0801C7B0(officer, 6)` 递减 remaining months
  - remaining 归零时清 `0x0200` flag，并用 `0x0801C954(officer, 6)` 走完成消息

#### shared ranged-cell prepass / bitset helpers

- `0x0803F428()` = clear shared ranged-cell bitset
  - exact 行为：清 `0x0200F450 + 0x1DA .. +0x1F5` 这 `28` 字节 bitset
  - `20 * 11 = 220` 个 battle cell 正好压成 `ceil(220 / 8) = 28` 字节
- `0x0803F478(x, y, &out_byte, &out_mask)` = shared ranged-cell bitset accessor by `(x, y)`
  - exact：
    - `cell_index = x + 20 * y`
    - `*out_byte = bitset[cell_index >> 3]`
    - `*out_mask = 0x80 >> (cell_index & 7)`
- `0x0803F500(cell_index, &out_byte, &out_mask)` = 同一 bitset accessor 的 linear-index 版本
- `0x0803F560(x, y)` = ranged-cell bitset test
  - exact：`return out_byte & out_mask`
- `0x0803F5A4(x, y, set_flag)` = ranged-cell bitset set/clear helper
  - `set_flag != 0` 时置位
  - `set_flag == 0` 时清位

  - exact：`abs(0x0803EDA0(ax, ay) - 0x0803EDA0(bx, by))`
  - 也就是 battle map `terrain_hi` 的 absolute delta helper
  - `all args == 0xFF` 的 sentinel 特例返回 `0x0F`

- `0x0804E00C(officer, x, y, relation)` = shared ranged target-cell predicate
  - catapult branch：

```text
terrain_lo = 0x0803EC88(x, y)

if actor is 発石車:
    if terrain_lo not in {0x0A, 0x0F}:
        return (3 <= relation <= 6)

    height_delta = 0x0803F3A0(actor_x, actor_y, x, y)
    dist2 = relation * relation + height_delta * height_delta
    return (9 < dist2 <= 0x62)
```

  - bow/xbow branch：

```text
if 0x0803F000() == 0:                       # 海戦
    return 0x0802C0C4(officer, relation)

actor_tag  = 0x0805C470(officer)
terrain_lo = 0x0803EC88(x, y)

same_band = (
    (actor_tag == 0x0A and terrain_lo == 0x0A)
    or
    (actor_tag not in {0x0A, 0x0F} and terrain_lo not in {0x0A, 0x0F})
)

if same_band:
    return 0x0802C0C4(officer, relation)

height_delta = 0x0803F3A0(actor_x, actor_y, x, y)
return 0x0802C138(officer, relation, height_delta)
```

  - 其中两条 leaf helper 当前也已能直接按：
    - `0x0802C0C4(actor, relation)`：
      - `弩兵 / 連弩 -> relation <= 3`
      - `強弩 -> relation <= 4`
    - `0x0802C138(actor, relation, height_delta)`：
      - `弩兵 -> relation^2 + height_delta^2 <= 0x3D`
      - `強弩 -> <= 0x55`
      - `連弩 -> <= 0x48`

- `0x0804E200(officer)` = shared ranged target-cell prepass / bitset builder
  - body `0x0804E200..0x0804E304` SHA-256 =
    `8e98c72bc3d1554626d7c51df4a758eb215d378113683bc4285e346fd2993113`；
    direct BL callers 只有 `0x0802486E` 与 `0x080248BA`。
  - cell predicate `0x0804E00C..0x0804E200` SHA-256 =
    `a36044853ce208ce05afc3e87b997906ed5bc722b3feb6f70e4747a5697a9f52`；
    唯一 direct BL caller 是 `0x0804E2A2`。
  - exact：

```text
0x0803F428()                       # clear bitset
count = 0

for y in 0..10:
    for x in 0..19:
        if 0x081E3780[y * 20 + x] != 0:
            continue

        relation = 0x0802CA2C(actor_x, actor_y, x, y)
        if 0x0804E00C(officer, x, y, relation) == 0:
            continue

        0x0803F5A4(x, y, 1)
        count += 1

return count
```

    - **把当前 actor 可轰击 / 可弩射的 battle cell 编成一张 220-cell bitset**
    - `0x0804E20A` 的 literal 是固定 ROM 表 `0x081E3780`；扫描顺序严格为
      `y=0..10` 外层、`x=0..19` 内层，非零 halfword 直接跳过。
    - `0x0803F428` 清的是 current-battle work `0x0200F450 + 0x1DA` 开始的
      `28` bytes，即 `0x0200F62A..0x0200F645`；`0x0803F5A4(x,y,1)` 以
      `mask = 0x80 >> ((y*20+x)&7)` 写入，`0x0803F560` 用相同编码读取。
    - prepass 和两个 picker 均不消费 RNG。prepass 的返回值是通过 cell 数截成 `u8`；
      picker 仍只扫描 caller 已构造的 `0x020106A8` officer-id 表，不遍历全武将表。

  - `0x0804E200(officer)` 先构 `可射 / 可轰击 cell bitset`
  - callback 再只接受 `0x0803F560(cx, cy) != 0` 的 candidate
  - 最后交给 `0x08023B54(callback)` 做 argmax

#### `0x08022B60 / 0x08023780` 与 battle debug-string cluster

- `0x08022FA8`：
    - `0x08022B60`
    - `0x08022E78`
    - `0x08022EE4`
  - 任一返回非 `0` 都直接 short-circuit 整条 `%sの戦略` root ladder
  - 这进一步坐实了 `0x08022B60` 只是 root ladder 下面的 unlabeled sibling runner，而不是另有 preserved label 但被文档漏掉

- `0x08022B60`：
  - raw `0x08022B60..0x08022E78` 与正文 pseudocode 现已逐分支对上
    - `0x0803DA04(...)` 这里读取的是 `side-local supply(side)`，不是 `side ^ 1`
    - low-strength 分支里 `0x0804D658(...)` 命中后，`side != 1` 也会先试一次 `0x08025F30()`
    - 尾段 `side == 1 && 0x0200EFBA <= 0x32` 才会按 `MOVE_TO_ESC -> 0x08026BA0(0x0200EFBE) -> RUN_AWAY` 这个次序收尾

- `0x08023780`：
  - 当前 raw 证明的行为是：
    - `0x08023708(mode) != 0` 时先跑 preview/pass1
    - `0x08023708(mode) == 0` 时直接跳到 pass2
    - `0x08040340(mode, 1)` 也不在 pass1 和 pass2 之间，而是在 pass2 exhausted 后决定是否继续重扫当前 mode ring
    - **shared current-mode auto/delegated strategy runner with optional preview pass**

- `0x080D8DD0 = DEF_TOP_LAST_WAIT_CHANCE`
- `0x080D8E08 = DEF_ZAKO_LAST_WAIT_CHANCE`
- `0x080D8E48 = OFF_TOP_LAST_WAIT_CHANCE`
- `0x080D8E80 = OFF_ZAKO_LAST_WAIT_CHANCE`
- `0x080D8EBC = SUP_OTHER_LAST_WAIT_CHANCE`
- `0x080D9654 = MOVEFORHASHIGO_CHKMOVE`
- `0x080D9670 = MOVEFORHASHIGO2_CHKMOVE`
- `0x080D9690 = MOVEFORRAKUSEKI_CHKMOVE`
- `0x080D96B0 = MOVEFORMONATK_CHKMOVE`
- `0x080D96CC = MOVEFORTOUSEKI_CHKMOVE`
- `0x080D96EC = MOVE_TO_ATACK_CHKMOVE`
- `0x080D9714 = MOVE_TO_ESC_CHKMOVE`
- `0x080D9790 = RUN_AWAY`

#### `0x0804AF68` 与 player-side chooser cancel / end-all-commands family

- `0x0804AF68()`：
  - 当前已可直接按 exact flow 建模：
    - **current-mode end-all-commands confirm/apply over non-delegated unit ring**
  - direct text：
    - `0x080DF18C = すべての命令を終了します`
    - `0x081E1A64 = よろしいですか？`
  - raw body 已确认：
    - 先显示 confirm prompt
    - reject 时直接 `return 0`
    - accept 后从 `mode = 0x0200F450[2]` 取 `0x0803FE9C(mode)` 起点，沿 `0x0805A890` 顺链扫描 current mode ring
    - 对每名 **`0x0805BE20(unit) == 0` 的 non-delegated unit**：
      - `0x0805B070(unit, 0)` 清 linked-root readiness byte
      - `0x080BB714(0x020221FC, unit)` clear officer-entry active bit
    - 全环结束后统一 `0x080BB7C8(0x020221FC)` rebuild aggregate active summary
    - 最终 `return 1`

  - `0x0804C00C(index 0)` = secondary-widget 的显式 “结束全部命令” 入口
  - `0x0804C200()` 中 `0x080BC7CC(...) == 0xFFFF` 的 cancel path
    - 这里原先最容易写错成：
      - `chooser_rc == 0xFFFF -> 0x0804BC0C(); return 0`
    - raw disassembly 证明真实不是这样：
      - cancel 后会先跑 `0x0804AF68()`
      - accept 才 `return 0`
      - reject 则回到 chooser loop，继续当前 selected-unit flow

- 因而 player-side manual family 这块当前至少可以更硬地收成：
  - `攻撃`：`0x08028CF0` 等 offensive apply family 已 exact
  - `移動`：`0x0803090C` one-step move family 已 exact
  - `结束全部命令`：`0x0804AF68` 已 exact 到 current-mode non-delegated ring clear + active-summary rebuild；玩家普通链没有独立 wait handler

#### `0x08022B60` 工程别名闭合

  - relation `<= 1`：`score = 100 + floor(troops / 8)`
  - relation `2..4`：`score = 100 + floor(floor(troops / 8) / 8)`
  - `0x0200FA42 = sum(score)`，cap = `0xEA60`
  - 若 `0x08009040(current_selected) != 0`（所属势力首将），`0x08022B60` 还会把 `0x0200FA42` 翻倍
- low-strength 分支的真实阈值因此可直接读成：

```text
selected_strength < min(nearby_enemy_pressure(commander_adjusted), 500)
```

- 再结合它其余 outer gate 全都围绕：
  - `side-local supply`
  - `enemy aggregate vs self strength`
  - `opp/current aggregate ratio`
  - `selected share of own-side aggregate`
  - `current_selected == primary`
  - `side 0 = DEF / side 1 = OFF`
  - `selected_strength <= 0xFA0`
- 而它的 consume 集合始终只落到：
  - `MOVE_TO_ESC_CHKMOVE`
  - `RUN_AWAY`
  - 以及少量 `0x08026BA0(0x0200EFBE)` fallback

所以 `0x08022B60` 现在已经可以稳定收口成：

> **shared unlabeled `AUTO_SELF_PRESERVATION_PRECHECK` (engineering alias) over `RUN_AWAY / MOVE_TO_ESC_CHKMOVE / move-and-contact`**

#### battle root-prelude label atlas / text-silent cluster

- `0x080D8EBC = SUP_OTHER_LAST_WAIT_CHANCE` 到 `0x080D9654 = MOVEFORHASHIGO_CHKMOVE` 之间，当前能扫到的可打印 ASCII run 只有一条 filler ` !"#$%&'()*+,-./01`；**没有隐藏 battle AI preserved label**。
- `0x08022B60..0x08022E78`、`0x08022E78..0x08022EE4`、`0x08022EE4..0x08022FA8`、`0x08022FA8..0x08023050` 这四段按 4-byte literal-pool 扫描，对 battle preserved ASCII cluster `0x080D8DD0..0x080D9A80` 与 public text region `0x080E0000..0x08200000` 都是 **0 hit**。

- `0x08022B60` 本体没有自己的 preserved/public label literal
- `0x08022E78` 本体也没有
- `0x08022EE4` 本体也没有
- 连 root ladder `0x08022FA8` 本体都没有；`%sの戦略` 标题真正挂在 caller `0x08023354`

- `0x08023468 -> 0x080D8F6C = %sの戦略`
- `0x080264A4 / 0x08026540 / 0x08026568 -> 0x080D9790 = RUN_AWAY`
- `0x080260BC -> 0x080D9714 = MOVE_TO_ESC_CHKMOVE`
- `0x08031D00 / 0x08031D04 / 0x08031E10 / 0x08031E70 -> %sが%s！ / 寝返りました / 誰を寝返らせますか？`

因此 `%sの戦略` 根部当前更稳的结构性收口应直接写成：

```text
0x08022B60 = AUTO_SELF_PRESERVATION_PRECHECK
0x08022E78 = AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK
0x08022EE4 = AUTO_TARGETED_NEGAERI_PRECHECK
0x08022FA8 = root strategy ladder over prelude cluster + _LAST_WAIT_CHANCE family
```

- **没有自带 label/text 的 internal prelude cluster**
- 真正的 public/preserved name 都挂在 downstream apply/helper 上

- `0x08022B60` 仍然是这组里最难拿 public-family 词牌的那颗钉子
- 但它现在的“无名”已被确认是 **整组 prelude cluster 的 binary 现状**
- 这不再构成行为级逻辑缺口，只剩 label archaeology 与总文档收尾

### battle direction-priority atlas / scratch family

目标对象是：

- `0x08023A4C`
- `0x08023C08`
- `0x081E2E40`
- `0x0200EFD0..0x0200EFFE`

它们直接被：

- `0x08025F30()`（escape route；早停未命中时无条件随机 row 0）
- `0x080260CC()`（auto-strategy movement / relocation selector）
- `0x0802709C(mode)`（auto 火計 placement wrapper）

消费；一旦切开，就能把“按风向/风力取 6 方向候选序”的来源彻底钉死。

### 21.1 `0x08023C08()` = shared battle direction-priority atlas reload + strategy-candidate scratch reset

raw disasm（`0x08023C08..0x08023C34`）现已可直接写成：

```text
r0 = 0x081E2E40
r1 = 0x0200EFD0
r2 = 0x2A
bl  0x08000ECC

0x0200EFC8 = 0
0x0200EFFA = 0xFFFF
0x0200EFFC = 0
0x0200EFFE = 0
return
```

> source, destination, byte_count 形式的 memcpy / byte-copy helper

因为这里若按反向解释，就会尝试向 ROM 源表写入，不成立。

> **shared battle direction-priority atlas reload + strategy-candidate scratch reset**

它会：

1. 把 `0x081E2E40` 的 `0x2A = 42` 字节拷到 `0x0200EFD0`
2. 同时清 strategy candidate / score scratch：
   - `0x0200EFC8 = 0`
   - `0x0200EFFA = 0xFFFF`
   - `0x0200EFFC = 0`
   - `0x0200EFFE = 0`

### 21.2 `0x081E2E40` = exact 7×6 direction-priority atlas

直接从 ROM 提取 `0x081E2E40 .. +0x29`，42 字节内容现已 exact：

```text
row0 = [1, 2, 3, 4, 5, 6]
row1 = [1, 2, 6, 3, 5, 4]
row2 = [2, 1, 3, 4, 6, 5]
row3 = [3, 2, 4, 1, 5, 6]
row4 = [4, 3, 5, 2, 6, 1]
row5 = [5, 4, 6, 1, 3, 2]
row6 = [6, 1, 5, 2, 4, 3]
```

因此 `0x0200EFD0..0x0200EFF9` 不是散乱 scratch，而是一整张：

> **7 rows × 6 entries 的 direction-priority atlas**

其中：

- `row0 @ 0x0200EFD0`：special row
- `row1..row6 @ 0x0200EFD6 + n*6`：fixed rows

- `row1..row6` = wind-direction keyed deterministic direction priorities
- `row0` = special row；默认是 `[1,2,3,4,5,6]`，但会被 `0x08023A4C()` 改写成随机排列

### 21.3 `0x08023A4C()` = row0 random permutation builder over `0x0200EFD0[0..5]`

raw disasm（`0x08023A4C..0x08023AB6`）现已可直接写成：

```text
fill_bytes(0x0200EFD0, 6, 0xFF)

value = 1
while value <= 6:
    slot = rand(6)
    if 0x0200EFD0[slot] == 0xFF:
        0x0200EFD0[slot] = value
        value += 1
```

> **把 atlas row0 (`0x0200EFD0[0..5]`) 改写成 `1..6` 的随机无重复排列**

结论非常硬：

- row0 在使用前会先清成 `FF FF FF FF FF FF`
- 最终一定落成 `1..6` 的 permutation
- 不存在重复值
- 不会改写 `row1..row6`

### 21.4 与 `battle_work[3] / [4]` 的 exact 绑定

- `0x0200F450[3]` = wind direction index `0..5`
- `0x0200F450[4]` = wind state index `0..2`（其中 `2 = 無風 / calm`）

结合 `0x08055698()` 的 success apply tail，两条 caller 现在都能写死。

#### `0x080260CC()`（auto-strategy movement / relocation selector）

```text
if battle_work[4] == 2:          # 無風 / calm
    0x08023A4C()
    dir_list_base = 0x0200EFD0   # randomized row0
else:
    dir_list_base = 0x0200EFD6 + battle_work[3] * 6

entry_readiness = u8(0x0805B044(0x0200FA3C))
scan all six directions, retaining only the first accepted direction
if no direction was accepted:
    return entry_readiness

target = project(current_xy, accepted_direction)
if 0x08030F44(target.x, target.y) == 0:
    0x08026944(0)
return 0
```

`0x08022E78` 只在该返回值截成 u8 后等于 `0xFF` 时继续 run-away；它不是普通的
“无候选 sentinel”。

#### `0x0802709C(mode)`（auto 火計 placement wrapper）

```text
if 0x0200F450[4] == 2:           # 無風 / calm
    dir_seed = 0
    0x08023A4C()
else:
    dir_seed = 0x0200F450[3] + 1

dir_list = 0x0200EFD0 + dir_seed * 6
```

- `wind_state == 2`（`無風 / calm`）时，两条 family 都会走 **randomized row0**
- 其余情况下，两条 family 都按 **`wind_dir + 1`** 选固定 row

- `1 = 上`
- `2 = 右上`
- `3 = 右下`
- `4 = 下`
- `5 = 左下`
- `6 = 左上`

那么 `row1..row6` 也能直接转成人类可读的优先序：

- `row1 / 上风` = `[上, 右上, 左上, 右下, 左下, 下]`
- `row2 / 右上风` = `[右上, 上, 右下, 下, 左上, 左下]`
- `row3 / 右下风` = `[右下, 右上, 下, 上, 左下, 左上]`
- `row4 / 下风` = `[下, 右下, 左下, 右上, 左上, 上]`
- `row5 / 左下风` = `[左下, 下, 左上, 上, 右下, 右上]`
- `row6 / 左上风` = `[左上, 上, 左下, 右上, 下, 右下]`

> exact row selection over a concrete 7×6 atlas

### battle hex-direction exact mapping + weather/wind apply correction

1. **battle hex grid 的 exact 邻接 / relation code**
2. **天候変化 / 風向き変化 的 shared selector + success/apply tail**
3. 并顺手纠正了上一轮 section 21 的一处真实误判：
   - `0x0200F450[4] == 2` 不是 strong wind
   - 而是 **`無風 / calm`**

### 22.1 `0x0803F660 / 0x0803F7B8 / 0x0803F7F0` = exact battle hex neighbor resolver family

raw Thumb disasm 现已能直接落成：

- x-delta table：
  - `0x081E3EA8 = [0, 0, +1, +1, 0, -1, -1, 0]`
- y-delta tables：
  - even-column：`0x081E3EF2 = [0, -1, -1, 0, +1, 0, -1, -2]`
  - odd-column： `0x081E3F3C = [0, -1, 0, +1, +1, +1, 0, -2]`

因此 `dir_code` 的 human-readable meaning 现在已可直接写死：

- `0 = self`
- `1 = 上`
- `2 = 右上`
- `3 = 右下`
- `4 = 下`
- `5 = 左下`
- `6 = 左上`

- 若 projected `(new_x, new_y)` 满足：
  - `new_y == 10`
  - 且 `new_x` 为奇数
- 则直接失败

> **20×11 staggered hex field with bottom-row odd columns invalid**

也就是 nominal `220` 个坐标位里，底行奇数列 `10` 格无效，**有效格总数 = `210`**。

### 22.2 `0x0803F828 / 0x0803F8D0 / 0x0803F93C` 的 exact split

#### `0x0803F828(actor_x, actor_y, target_x, target_y)`

- exact flow：

```text
for dir_code in 0..6:
    x = actor_x
    y = actor_y
    0x0803F7B8(&x, &y, dir_code)
    if x == target_x and y == target_y:
        return dir_code

return 0xFF
```

- 因而它更准确的是：

> **terrain-gated ordinary projected relation code**

只有 ordinary move projection 真能落到 target 时，才返回 `dir_code`。

#### `0x0803F8D0(actor, target)`

- 只是：
  - `get actor/target battle xy -> 0x0803F828(...)`

#### `0x0803F93C(actor_x, actor_y, target_x, target_y)`

- 它不走 `0x0803F7B8`，而是直接按 `actor_x & 1` 选 `0x081E3EF2 / 0x081E3F3C`，顺扫 `dir_code = 0..6` 比较几何邻接。

所以更准确应写成：

> **raw geometric adjacent relation code**

- `落石` prompt resolve 走 `0x0803F93C`
  - caller 自己额外拒绝 `dir == 0 / 0xFF`
- `火計` clicked-cell predicate 走 `0x0803F828`
  - 因为它要 obey ordinary move / terrain gate

### 22.3 `0x080551F0 / 0x08055348 / 0x08055568` = shared weather/wind selector chooser family

#### `0x080551F0(kind)`

- `kind == 0`：
  - item_count = `5`
  - text table = `0x081E4980` = `晴 / 曇 / 雨雲 / 雨 / 豪雨`
  - prompt = `0x081E4994 = どの天候に%s`
- `kind != 0`：
  - item_count = `7`
  - text table = `0x081E4998` = `上 / 右上 / 右下 / 下 / 左下 / 左上 / 無風`
  - prompt = `0x081E49B4 = どの風向きに%s`

chooser return `0xFFFF` 表示 cancel。

#### wrappers

- `0x08055348()` = `0x080551F0(0)` = weather selector wrapper
- `0x08055568()` = `0x080551F0(1)` = wind selector wrapper

### 22.4 `0x080550F4 / 0x08055394 / 0x08055580` = shared success RNG gate over capable-member max effective-int

> **shared weather/wind success RNG gate over capable-member max effective-int**

exact flow：

- `kind == 0`：
  - member list 来自 `0x0804DD10(officer, out_list)`
- `kind != 0`：
  - member list 来自 `0x0804DD3C(officer, out_list)`

随后：

```text
best = argmax(effective_int(member))
chance = max(0, effective_int(best) - 10)

0x0805B200(best, 0x32)
0x0200FDC4 = best

if *(u16*)0x0200FD60 != 0:
    chance = 100

return rand100() < chance
```

wrappers：

- `0x08055394(officer)` = `0x080550F4(officer, 0)`
- `0x08055580(officer)` = `0x080550F4(officer, 1)`

### 22.5 weather apply family：`0x080553BC / 0x08055464 / 0x080554F8`

#### `0x080554F8(officer)`

```text
choice = 0x08055348()
if choice != 0xFFFF:
    0x08055464(officer, choice)
```

#### `0x08055464(officer, weather_idx)`

- 先走 readiness / action-consume family
- 再跑 `0x08055394(officer)` success gate
- fail：
  - `0x0805B88C(officer, 1)`
  - failure msg id = `0x1F6B`
- success：
  - 转 `0x080553BC(officer, weather_idx)`

#### `0x080553BC(officer, weather_idx)`

- `0x0805B88C(officer, 3)`
- `0x0200F3EC[0x0D] = weather_idx`
- `0x08047268()` + `0x0803D228()` + `0x080338FC()`
- success msg id = `0x1F6A`
- `0x0803FDCC(1)` -> set `0x0200F3EC[0x12]` bit `0x0040`
- `0x0200F3EC[0x0E] = 0`

### 22.6 wind apply family：`0x08055698 / 0x08055798 / 0x0805582C`

#### `0x0805582C(officer)`

```text
choice = 0x08055568()
if choice != 0xFFFF:
    0x08055798(officer, choice)
```

#### `0x08055798(officer, dir_idx)`

- 先走 readiness / action-consume family
- 再跑 `0x08055580(officer)` success gate
- fail：
  - `0x0805B88C(officer, 1)`
  - failure msg id = `0x1F6E`
- success：
  - 转 `0x08055698(officer, dir_idx)`

#### `0x08055698(officer, dir_idx)`

- `0x0805B88C(officer, 3)`
- `dir_idx != 6` 时：
  - `0x0200F450[3] = dir_idx`
  - `0x0200F450[4] = 1`
- `dir_idx == 6`（`無風`）时：
  - `0x0200F450[4] = 2`
- `0x08047200()` + `0x0803D2E8()` + `0x080338FC()`
- success msg id = `0x1F6D`
- `0x0803FE0C(1)` -> set `0x0200F3EC[0x12]` bit `0x0080`
- `0x0200F3EC[0x0F] = 0`

> **`0x0200F450[4] == 2` = `無風 / calm`，不是 strong wind**

### 22.7：section 21 atlas row

所以现在 `0x081E2E40` 那张 7×6 atlas 应改读为：

- `row0` = **calm/no-wind randomized row**
- `row1..row6` = wind-direction keyed deterministic rows

再结合刚刚钉死的 `dir_code` human labels，可直接把 fixed rows 展开成人类可读顺序：

- `row1 / 上风` = `[上, 右上, 左上, 右下, 左下, 下]`
- `row2 / 右上风` = `[右上, 上, 右下, 下, 左上, 左下]`
- `row3 / 右下风` = `[右下, 右上, 下, 上, 左下, 左上]`
- `row4 / 下风` = `[下, 右下, 左下, 右上, 左上, 上]`
- `row5 / 左下风` = `[左下, 下, 左上, 上, 右下, 右上]`
- `row6 / 左上风` = `[左上, 上, 左下, 右上, 下, 右下]`

- “strong-wind randomization”

纠正成了：

- **no-wind fallback randomization**

该结论直接影响 movement / relocation / fire-placement 的精确复刻。

### battle canonical implementation alias atlas

### 23.2 `%sの戦略` 根部 canonical alias atlas

| 地址 | canonical alias | exact role |
|---|---|---|
| `0x08023050` | `BATTLE_STRATEGY_SCRATCH_REFRESH` | 刷新 `0x0200EFB0..0x0200EFC8` 这组 battle-strategy ratio / threshold / cached-head / weaker-side scratch |
| `0x08023354` | `BATTLE_STRATEGY_PRESENTER_AND_RESOLVE` | 显示 `%sの戦略`，seed presenter state，调用 root ladder，随后统一 cleanup / redraw / finalize |
| `0x08023780` | `CURRENT_MODE_AUTO_STRATEGY_RUNNER` | 对当前 mode ring 的 eligible unit 逐个运行 auto/delegated strategy |
| `0x08022FA8` | `BATTLE_ROOT_STRATEGY_LADDER` | `%sの戦略` 根部 dispatcher；先跑三条 precheck sibling，再分流到五条 `_LAST_WAIT_CHANCE` |
| `0x08022B60` | `AUTO_SELF_PRESERVATION_PRECHECK` | 围绕 `RUN_AWAY / MOVE_TO_ESC_CHKMOVE / move-and-contact` 的 self-preservation early runner |
| `0x08022E78` | `AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK` | 当前格 hazard / effect / relocation / retreat 相关 early runner |
| `0x08022EE4` | `AUTO_TARGETED_NEGAERI_PRECHECK` | targeted `寝返り` picker / resolve early runner |
| `0x0802231C` | `DEF_TOP_LAST_WAIT_CHANCE` | defending commander late fallback ladder |
| `0x08022570` | `DEF_ZAKO_LAST_WAIT_CHANCE` | defending subordinate late fallback ladder |
| `0x080227EC` | `OFF_TOP_LAST_WAIT_CHANCE` | attacking commander late fallback ladder |
| `0x080228F8` | `OFF_ZAKO_LAST_WAIT_CHANCE` | attacking subordinate late fallback ladder |
| `0x08022A7C` | `SUP_OTHER_LAST_WAIT_CHANCE` | support / other late fallback ladder |

- 以下别名仅作为工程命名使用，不代表已恢复公开 UI 名牌

### 17.3：已验证覆盖的 battle root precheck / retreat 分支

- battle/local-war 本体的资源、地形、主命令、`_LAST_WAIT_CHANCE` 行动梯子与 root precheck sibling 均已接入；`battle_gameplay_audit.py` 使用 ROM 字节锚点和 live battle 行为审计覆盖以下消费分支：
  - `0x0804CBD4 -> 0x0804CD3C -> 0x08023780` mode 调度边界：`0x081E47D4` source table、linked-root readiness seed/write、`0x08023594` u16 score、`0x0800BEF4` 稳定降序、preview/pass1、五项 skip gate、pass2 与 `0x08023354` action-end 清零；自动 battle scene 和手动回合敌方阶段均使用同一实现
  - `0x08023050` battle-strategy scratch refresh 已在 live battle path 记录 `0x0200EFB0..0x0200EFC4` 关键字段，当前 mode ring 来源为 runtime-B `0x0805A890` mode-next 链，并记录 `0x08040834` mode collector trace
  - `0x08022B60 -> 0x08024ACC -> 0x08025F30` 低兵力压力逃离
  - `0x08022B60 -> 0x0802646C` 低兵力无逃格战场撤出
  - `0x08022E78 -> 0x080311A4` 当前格消火
  - `0x08022E78 -> 0x080260CC -> 0x08030F44` 当前格 relocation selector / move executor
  - `0x08022E78 -> 0x0802646C` 当前格 effect fallback `RUN_AWAY`
  - `0x0802646C -> 0x0805CAA8` retreat-destination predicate 与最终 `0x08006AF4 - 0x5A` 随机自退分支
  - `0x0805815C / 0x08058E88(mode=3) -> 0x08057AA8 -> 0x08057944 -> 0x0805746C` 退却目标城选择与最多三人的 pursuit mark 构建；最终由 `0x080572A0` 按 mark 分流到 `0x0805EA54/0x0805E788`，中立目标的根条目另按 index/mark/`0x0805BEA8` gate 在 `0x0805EA54` 后调用 `0x0800947C`
  - `0x0805746C -> 0x08057130/0x080571C8 -> 0x081E4A60` 追击粮草转移、退却方兵力损失与追击/被追击 post-message；严格 Python 已接入一至三项 linked chain、直接 mark 与评分 mark、最后追击标志、资源/伤亡尾部及 `0x080572A0` 的 index `2 -> 1 -> 0` 混合 `0x0805EA54/0x0805E788` apply
  - `0x08058E88(mode=0/1/2) -> 0x08058BAC` shared retreat-result apply：`0x0800A9E4(0x10/0x80)` 待機/捕虜列表、`0x080AC36C(5)` 同势力或中立邻城列表、`0x08058760/0x080583D0` 按 human/nondelegated gate 选择人工 picker 或 `0x08057944`、`0x080411FC` 捕虜迁移、金粮 subtract/add、current-officer `0x08057AA8 -> 0x0805746C`
  - `0x08058D70` 全軍退却外层后续：`0x080AC458(5)` 退却城存在检查、`0x08058294` 二选一菜单、`0x080585C0` 人工 preselector 成功布尔值、成功后落到 `0x08058BAC`；严格 Python 已执行无候选、取消、菜单非零的 `0x0805899C` 待机武将子集和菜单零的完整 shared apply。BF948 返回城市不向后传递；待机、俘虏、current-root 使用彼此独立的 selector 输入
  - `0x08057F54` same-side non-primary ring retreat：按 runtime-B mode-next 链扫 mode `0..5`，跳过 primary mode `0/3`，对同 side 条目先保存 next，再以 linked-root active-head bit 决定是否走 `0x08057AA8`；自动/委任与人控非委任的 mode `1/2/4/5` support root 均已严格接到有城 `0x0805746C`、人工取消或无城 `0x08057A20 -> 0x0805E788`，并已由 `0x0805815C/0x08058064` 在 primary 清空后按原生顺序调用、返回后才写 result bytes；ordinary mark-0 root 的 linked members 先由 `0x080572A0` 反向写回全部摘链，root 到达 `0x0805E788` 时 `+0x0E=0xFFFF`，故只对剩余同 mode successors 消费独立 `0x080AF594` 索引，不会从该 caller 进入 `0x0805DAC4/0x080BFF08`
  - `0x08022EE4 -> 0x08024B18/0x08024C40/0x08024D68 -> 0x08031CA8` targeted `寝返り`

#### 玩家退却命令进入 class-keyed retreat tail：`0x08058EE8 -> 0x0805815C -> 0x08057AA8`

当前可连续执行的严格上层桥要求 current-city work `0x0200F3EC+0x10` 非零，
`0x0200FA3C` 所选武将的 `0x0805BC24` battle class 非 `0`。class `1/2/3/4/5`
全部由 `0x0805815C` 处理；class `0` 才被 `0x0805C558(actor,0)` 分到
`0x08057008`。bit `0x20` 清零时，无可选本方/中立邻城直接进入该 class 当前 root
的无城退出；bit `0x20` 非零时，manual 取消、manual 选城、已声明的 same-mode
successor，以及当前 mode 清空后的同侧 non-primary support runner 分别在本文声明的
严格范围内执行。无城 apply 不以 class 代替角色判断：`0x08057A20` 调
`0x0805E788` 后由 `0x08009040` 的 live 势力首将结果选择 force-head 或 ordinary-root
下层。current-city work `+0x10 == 0` 时的
`0x08058E28 -> 0x08058330` 控制、menu-result `0` apply 与
`0x08058D70 -> 0x0805899C` 待机武将子集和
`0x08058D70 -> 0x080585C0 -> 0x08058BAC` 全军 outer/shared/current-primary apply
也已闭合。`0x08057F54` 的人控非委任 support selector、resource-carry 与同一
saved-next root 在预检/commit 间改变 selector family 的 live 重分派已在下文声明
范围内闭合。support
mark-0 的初始 linked group 由 `0x080572A0` 按 member-first 顺序
在 root apply 前清空，因此本 caller 不到达 linked replacement。

`0x08058EE8` 没有直接 BL caller；它由 primary command 表以 Thumb 指针间接进入。
完整控制流为：

```python
selected = MEM16[0x0200FA3C]
if MEM8[0x0200F3FC] == 0:
    0x08058E28()                       # 二级分派已闭合；selected lower 仍按上文边界
elif 0x0805C558(selected, 0) != 0:    # 5C558 返回 5BC24(selected) == 0
    0x08057008()                       # class 0 即时撤退，已闭合
else:
    0x0805815C(selected)
return 0
```

`0x0805815C(actor)` 先在 `0x0200FDD0 == 0` 时初始化 UI prompt cache：
`0x0200FDC8 = *(u32*)0x081E4A68 = 0x080E1FE0`、
`0x0200FDCC = 0x080E1FB0`、`0x0200FDD0 = 1`。这些是 UI scratch 写入；Python
严格实现把地址和值写入 trace，不把它们伪装成 gameplay state。随后原生顺序为：

```python
city_list = [0xFF] * 7                       # 0x08056FC0(stack+4, 7)
0x080AC36C(0x80, MEM8[0x0200F457], city_list)
bit20 = 0x0805BEA8(actor)                    # actor runtime-B +0x1A bit 0x20
format_retreat_prompt(0x0201059C, actor)

if bit20 == 0:
    0x08057AA8(actor, city_list, 0x0201059C, 0)
else:
    flag = 0
    head = 0x0803FE9C(0x0805BC24(actor))
    if 0x0805C5DC(actor) != 0 and 0x0805BE20(actor) == 0:
        flag = 1
        if 0x08057D54(head, city_list) == 0:
            return
    0x08058064(actor, city_list, flag)
```

这里 `0x08057D54` 是 manual/nondelegated 的前置选择器，不是
`0x08057AA8` 的 fallback。它按 `city_list` 顺序建立两张栈上 byte table：

```python
candidate_ids = []
candidate_tags = []
for city in city_list_until_ff:
    if 0x08006F48(head) == 0x080A8960(city):
        candidate_ids.append(city)
        candidate_tags.append(0x0A if 0x08006DC8(head) == city else 0x0D)
    elif 0x080AA7C8(city) != 0:
        candidate_ids.append(city)
        candidate_tags.append(0x0F)

selected = 0x080BF948(
    len(candidate_ids), candidate_ids, 0x080E1FC4, candidate_tags, 4, 1
)
return 0 if selected == 0xFF else 1
```

`0x08057D54` 返回 `0` 时，`0x0805824C -> 0x08058278 -> 0x08058288`
直接结束 `0x0805815C`，**不会**再调用 `0x08057AA8`。返回非零时才在
`0x08058268` 调 `0x08058064(actor, city_list, 1)`；human gate 不成立或 linked-root
delegated bit 非零时则直接在同一 call site 传 `flag=0`。

`0x08057AA8` 按 `city_list` 字节顺序扫描；owner 等于 actor owner 或
`0x080AA7C8(city) != 0` 的中立城市会成为候选。本严格分支的 candidate count 为零，
因此不调用 `0x08057944`，也没有无路径后的另选城市：

- `0x0805C5DC(actor) == 0`，或 human gate 成立但 `0x0805BE20(actor) != 0` 时，
  在 `0x08057CB8` 调 `0x08057A20(actor)`。
- `0x0805C5DC(actor) != 0 && 0x0805BE20(actor) == 0` 时，在
  `0x08057CD2` 调同一个 `0x08057A20(actor)`。
- 两条无城路径的 `0x08057AA8` 都返回 `1`。`0x0805815C` 在
  `0x08058288: 05 b0 90 bc 01 bc 00 47` 用保存的 LR 覆盖 `r0`，没有业务返回值；
  最外层 `0x08058EE8` 在 `0x08058F30` 恢复 LR 后显式返回 `0`。

关键 ROM body 与调用证据：

| 区间 | SHA-256 | 直接 BL caller |
|---|---|---|
| `0x08058EE8..0x08058F38` | `53d5d32534de5869ca8674584a2c181aba30760d8978eb9dc1e45e6f4cfecbc6` | 无；primary 表间接调用 |
| `0x0805C558..0x0805C598` | `e584c4462e6e0f7f804418be9fef385acf1008bc327b7157b48bd952fbde21e4` | `0x08032BE2/0x080480BE/0x0804BCF0/0x0804C0AA/0x08058E34/0x08058EFC/0x0805C5AC/0x0805C5C0/0x0805F26A` |
| `0x0805815C..0x08058294` | `b61b360a7fbd54c3a72468350a7573969c8d7097b79418f948bfc2580bd1397c` | `0x0802657A/0x0804FEE2/0x080583C4/0x08058E7A/0x08058F1E` |
| `0x08057AA8..0x08057D54` | `d7bb1a5302bf1cae1e8f33310b88a6603b10b6af0c4fde5ab38d4f5aa5f3593d` | `0x0805802A/0x080580EE/0x08058284` |
| `0x08057D54..0x08057F54` | `6071c8d85e98b48adf7b26cdaf93de29f42934fa2a05443df43b1e5f7c57d107` | `0x08058240` |
| `0x08057F54..0x08058064` | `aadaadf97f9197b93067028050f75109da8246f962180da421a5a41e1f253afc` | `0x0804CEA2/0x0805811A` |
| `0x08058064..0x0805815C` | `d9805d52250e7e326504f3f7454f2cb0a0f6fab6af1d1208f915ee6a173b989e` | `0x08058274/0x08058D60/0x08058EC2` |

`0x0805815C` 的十二个 BL 依次为
`56FC0/AC36C/5BEA8/08034/7F5B0/5BC24/3FE9C/5C5DC/5BE20/57D54/58064/57AA8`；
`0x08057AA8` 的十三个 BL 依次为
`06F48/A8960/06DC8/AA7C8/5C5DC/5BE20/57944/57A20/57A20/BF7D8/5B044/5C194/5746C`。
`0x08057D54` 的七个 BL 依次为
`06F48/A8960/06DC8/AA7C8/08034/7F5B0/BF948`；`0x08057F54` 的九个 BL
依次为 `56FC0/AC36C/3FF80/3FE9C/5A890/5BD98/08034/7F5B0/57AA8`；
`0x08058064` 的七个 BL 依次为
`5BD18/5BC24/3FE9C/08034/7F5B0/57AA8/57F54`。
审计固定每一个 call site，而不是只校验目标集合。

最小 Unicorn 从 `0x08058EE8` 原生执行到 `0x08057A20` 边界，分别覆盖：

- prompt cache 已初始化、`0x0805C5DC=0`，落到 `0x08057CB8`；
- prompt cache 未初始化、`0x0805C5DC=1`、`0x0805BE20=0`，发生上述三次 cache
  写入并落到 `0x08057CD2`。

两例都观察到 `0x0805C558(actor,0)` 先调用 `0x0805BC24(actor)`、
`0x080AC36C` 接收 `(0x80, current_city, stack+4)`、`0x08057AA8` 接收
`(actor, stack+4, 0x0201059C, 0)`，且最外层 `r0=0`。把 `0x08057A20` 作为边界
stub 时 runtime-A/B、current-city work、battle work、global 与 route-work 不变；
Python focused fixture 再执行下一节的完整 apply，断言只有 runtime-B、active/retired
链、occupancy、battle-init entry 和 side completion bit 按原生规则改变。当前位置清除
归属于 `0x0805CF0C`；本上层桥不另写朝向、目标、命中、伤害、接触、地形、
runtime-A、城市状态、battle global、route-work 或 RNG。邻城仍为本方或中立时，
严格实现会在任何 gameplay 写入前拒绝进入本无城边界，不会自行选择别的撤退结果。

bit `0x20` 非零控制链另有原生 Unicorn 差分：manual/nondelegated 的
`0x08057D54` 以 `[10,11,12]` 生成 tag `[0x0A,0x0D,0x0F]`；`0x080BF948`
返回 `0xFF` 时直接结束且 EWRAM 零变化，返回非 `0xFF` 后进入 `0x08058064`。
在 `0x08058064` 中强制 `0x08057AA8` 返回 `0` 时立即结束；返回 `1` 后下一颗
head 为 `0xFFFF` 时，原生调用 `0x08057F54(side)`，随后只把
`0x0200F450[5:7]` 从测试哨兵 `A5 A6` 改为 side `1 -> 00 02`、side `0 -> 01 02`，
其余 EWRAM 不变。空 support-ring 例确认 side `1` 只向 mode `4/5` 请求 head，
side `0` 只向 mode `1/2` 请求 head。

class `1/2/4/5` 的 focused raw matrix 直接以 runtime-B `+0x1A` 编码
`((class+1)<<8)` 建立各自的 `0x0200F3EC + class*2` mode head；no-city 子矩阵分别
覆盖 actor 为/不为所属势力首将，selected-city、support、取消与 supply 子矩阵使用
ordinary actor。四类均从 `0x08058F1E` 进入同一 `0x0805815C`，首轮 selector
`r3=0`；无城时 `0x08057A20 -> 0x0805E788 -> 0x08009040` 依次执行 linked member
和 force-head 或 ordinary root apply。`0x0805E3FC` 也不存在 primary-mode 限制：
`0x0805E42E` 读取 actor class，`0x0805E530` 以该 class 取 fresh mode head，
`0x0805E584` 把同一 class 传给 `0x0803FF80`，`0x0805E590` 再调用
`0x0803EDE0(side,1)` 写 side completion。class `1/2` 经 `0x0803FF80` 得 side `0`、退场 mode `3`，
class `4/5` 得 side `1`、退场 mode `0`。bit `0x20` 非零时首轮及同侧 support 的
后续 selector 分别使用 `r3=0/1`，当前 mode 与 support mode 清空后才在
`0x0805811A` 写结果：side `0 -> [5:7]=01 02`，side `1 -> [5:7]=00 02`。
ordinary 与 force-head 无城 fixture 均逐类确认 source/retired head、readiness、
坐标/兵力清理和 side completion 的角色差异；人工选城逐类确认
`0x0805B044 -> 0x0805C194` 先清 readiness，再由
`0x0805746C -> 0x080572A0` 逆序处理 mark；preselector `0xFF` 与 city selector
`0xFF` 均为零 gameplay 写入。四类 supply bit `0x0040` 均按 actor class 经
`0x0803FF80` 解析来源 side，并在无 linked replacement 时进入 `0x0805E2E0`：来源 side
的全部 side-local food 归零，对侧按上限 `9999` 接收；不代选城市、退场模式或 lower
apply。上述 no-city 和 cancel fixture 不推进
RNG、不改变 route-work、runtime-A、city table 或 battle global；selected-city fixture
只按既有 pursuit/settlement 规则消费 RNG 和写对应 raw 状态。

同 mode 后续 root 与 non-primary ring 的最小原生探针另固定以下时点：

- `0x08058064` 的 class 固定为 `3` 时，令 fresh head 依次返回 `10,20,FFFF`，两次
  `0x08057AA8` 都返回 `1`，实际 head getter 参数是 `[3,3,3]`，selector 参数是
  `[(10,r3=0),(20,r3=1)]`；此后只调用一次 `0x08057F54(1)`，结果写为 `00 02`。
  这证明循环不是沿调用前保存的 mode-next 驱动，而是每次回到 `0x0805809C` 重新调用
  `0x0803FE9C(class)`；首项成功后 local flag 清零，后续项的 `r3` 才变为 `1`。
- 同一探针强制第二次 `0x08057AA8` 返回 `0` 时，head getter 只出现 `[3,3]`，不会
  调用 `0x08057F54`，也不会写结果 `[5]/[6]`。这是强制 stub 的控制流证据，不代表
  自动 selector 正常会返回取消。
- `0x08057F54(1)` 探针观察 mode-side getter 依次收到 `0,1,2,3,4,5`，只为 mode
  `4/5` 请求 head。mode `4` 链为 `10 -> 11`，mode `5` 为 `20`；三项都先调用
  `0x0805A890(current)` 保存 next，再调用 `0x0805BD98(current)`。active 结果为真的
  `10/20` 才调用 `0x08057AA8(current, city_list, text, 1)`；在处理 `10` 时故意改写其
  live next，caller 仍沿此前保存值访问 `11`，证明链推进不重新读取已处理项。caller
  不检查 `0x08057AA8` 返回值，处理完保存的 next 后继续扫描。

#### 自动与人工 non-primary support ring 的严格 apply：`0x08057F54 -> 0x08057AA8`

当前 Python 已把上述控制骨架接到已闭合下层。严格入口
`gba_battle_same_side_non_primary_retreat_followup_08057f54()` 要求完整
current-city/runtime-B 镜像与显式 scene flags，所选下层继续验证其需要的
runtime-A、city、battle/init raw 镜像。入口先在 state copy 上执行整条 ring，只有全部
条目都处于已证明范围才从相同 RNG seed 对真实状态执行。
因此后续条目落入未解分支时不会保留前面条目的部分写入；这是一致性保护，不改变 ROM
的条目顺序、选择规则或 RNG 请求。

每个 active 条目固定调用 `0x08057AA8(officer, city_list, 0x0201059C, 1)`，caller
不读取返回值：

- 自动 selector 得到城市时，先由 `0x0805B044 -> 0x0805C194` 结束 root 行动，再按
  `0x0805746C` 建立最多三项 linked id/mark 表、执行追击资源/伤亡尾，最后由
  `0x080572A0` 反向分流到 `0x0805EA54/0x0805E788`；
- 自动 selector 没有候选时，`0x08057AA8` 在 `0x08057CB8` 调
  `0x08057A20(root)` 并返回 `1`，不经过 action-end tail。所属势力首将复用已闭合整组
  退场；普通非势力首将按 linked member 顺序执行 `0x0805E788 -> 0x0805E6D0`，最后
  terminal root 进入 `0x0805E5AC/0x0805E618`；
- `0x0805BD98 == 0` 的条目只记录保存的 next，不调用 selector，也不写 gameplay 状态；
- `0x0805C5DC != 0 && 0x0805BE20 == 0` 且 candidate 非空时，在
  `0x08057D02` 调 `0x080BF7D8`，栈参数固定为 `(8,0)`；这里没有
  `0x080BF948` preselector，也不执行自动 `0x08057944 -> 0x080A8724` metric 读取。
  每次原生提示消费一个按 mode/ring 顺序提供的 u8 返回值，
  返回 `0xFF` 时 `0x08057AA8` 返回 `0` 且不调用 action-end/apply，caller
  `0x08057F54` 忽略该返回并沿调用前保存的 `+0x0C` next 继续；返回当前 candidate
  city 时返回 `1` 并进入同一 `0x0805B044 -> 0x0805C194 -> 0x0805746C` apply；
- 人工条目的 candidate 数为零时不调用 `0x080BF7D8`，而是在 `0x08057CD2`
  调 `0x08057A20` 并返回 `1`；自动/委任零 candidate 对应 `0x08057CB8`。严格入口
  不消费不存在的提示，也不允许多余输入；
- ordinary root 的 city writeback 得到 mark `0`、runtime-B `+0x1A bit 0x20`
  非零且同 mode active successor 多于一项时，human/nondelegated 分支另按实际到达顺序
  消费一个 `0x080AF594` 索引，再由 `0x0805DC8E -> 0x080AF800 -> 0x0805DCEE`
  进入自动与人工共用 apply tail。若 pursuit id/mark 表含一或两名 linked member，
  `0x080572A0` 固定先按 source index `2 -> 1` 对 member 执行 mark-1
  `0x0805EA54 -> 0x0805AC1C` 或 mark-0 `0x0805E788 -> 0x0805E6D0 ->
  0x0805AC1C`；source index `0` 的 root 最后执行时 live `+0x0E` 已为
  `0xFFFF`。所以该 caller 不进入 `0x0805E618 -> 0x0805DAC4 -> 0x0805DD80`，也不
  产生 `0x080BFF08` linked-replacement 提示；DBFC 的 candidate 表只来自 root 的
  `+0x0C` 同 mode successor ring。

自动/委任条目也严格保持 `0x08057AA8` 的 native 顺序：先完成 owner/lane/neutral
候选 id/tag 构造，再经过 `0x0805C5DC/0x0805BE20` gate；candidate 非空才进入
`0x08057944`。单候选和首个 tag `0x0A` 均不读取 `0x080A8724`；无 tag `0x0A` 的
`100/100` 两候选 fixture 按 first compare、first winner reload、second compare、second
winner reload 共四次读取，并选择最后一个并列最大值。人工条目的 scan trace 同样不含
提前生成的 metric 字段。

focused raw fixture 以 side `1` 固定两种形态。有城形态为 mode `4` 的
`active 37 -> inactive 38`：active 的 settlement 把 live head 改为 `38`，runner 仍沿
调用前保存的 `38` 继续，并确认 inactive 不调用 selector；battle result-state `5` 使
mark 直接为 `1`，RNG 不推进。无城形态为 mode `4` terminal ordinary root 与 mode
`5` inactive root：前者进入 destination retired mode `0`，后者 raw 完全保留。
supply-carry bit `0x0040` fixture 以来源 side `555`、对侧 `100` 固定执行为
`0/655`；runtime-A、city、battle global、route 与 RNG 不变，runtime-B 的供粮位只由
后续退场 flags 覆盖清除。人工 fixture 另固定：两名 active root
按保存的 next 依次提示，首项 `0xFF` 取消后第二项仍可选城；两项都取消时完整状态和 RNG
零变化；缺少第二个 `0x080BF7D8` 返回时真实状态零写；ordinary mark-0 的两名 active
successor 以 `0x080AF594 index=1` 把第二项提升为新 head，但 runner 仍按旧 root 在 apply
前保存的 next 访问原第一 successor。另一个三项 linked fixture 的 marks 为 `[0,1,0]`，
真实 reverse rows 为 member2 `0x0805E788/0x0805AC1C`、member1
`0x0805EA54/0x0805AC1C`、root；root apply 前 `+0x0E=0xFFFF`，未调用
`0x0805DAC4/0x080BFF08`，随后同一 AF594 表仍为两个既有 active mode successors。
缺少该索引同样在真实首写前失败。每个被访问条目
重新读取 live runtime-B，只有当前条目的 next 必须在其 apply 前保存。

`0x0805815C/0x08058064` 的父级现在先完成 primary mode，再调用本 strict runner，
runner 返回后才写 `0x0200F450[5]/[6]`。只要初始同侧 non-primary ring 非空，父级会
从当前 RNG seed 在 deep-copied state 上把 primary、support、result writer 按同一顺序
完整预演；任何后段未闭合分支都会在真实 primary 首次写入前失败。预演后恢复 seed，
真实提交结束时还必须与预演 seed-after 一致。这是写入原子性保护，不缓存 target、
metric 或中立城 owner，也不改变原生选择和 RNG 次序。

父级 focused fixture 使用 class `3` 的所属势力首将作为唯一 primary mode-3 root，
mode `4` 放置一名同 owner、active、非势力首将的 terminal ordinary root，mode `5`
为空；所有邻城均为敌方。观测顺序严格为 primary `0x08057A20`、support
`0x08057F54 -> 0x08057AA8 -> 0x0805E788`、最后 result writer；mode `3/4` head
都变 `0xFFFF`，两名武将坐标均清为 `FF/FF`，结果写为 `00 02`，RNG 与 route-work
不变。把 support root 的 runtime-B `+0x1A bit 0x0040` 置位后，copy preflight 与
真实提交产生相同的资源转移、support 退场和 result 写入；来源/对侧 food 为
`555/100` 时最终为 `0/655`，RNG 与 route 不变。另一父级 fixture 先让 human primary
完成一次明确选城，再把独立的 support `0x080BF7D8` 返回传入 mode-4 root；观测
`primary -> support -> result writer` 不变，父级 preflight/commit 的人工提示序列与
RNG seed-after 完全相同，且 support 路径明确不调用 `0x080BF948`。

其余未声明深支仍开放；support mark-0 初始 linked group 已证明不能从
`0x080572A0` 到达 linked replacement。非空 ring 零 active candidate已
判定为原生错误状态（见 DBFC count==0 小节），
严格实现在真实首写前拒绝。旧
`_battle_ai_same_side_non_primary_retreat_followup_08057f54` 直接移动 `city_id` 的
broad projection 不属于本 faithful 路径。

manual 取消另以两组不替换 `0x08057D54/0x08057AA8` 的原生执行固定：

- `0x080BF948=0xFF`：`0x08057D54` 收到 candidate `[10,11,12]`、tag
  `[0x0A,0x0D,0x0F]`、栈参数 `(4,1)`，返回 `0`；此后不调用 `0x08058064` 或
  `0x08057AA8`，EWRAM 零变化。
- `0x080BF948=0`、`0x080BF7D8=0xFF`：先进入 `0x08058064(flag=1)`，真实
  `0x08057AA8` 再次建立同一 candidate/tag table，以 `r3=0` 和栈参数 `(4,0)`
  调 `0x080BF7D8`；返回 `0` 后在 `0x080580FA` 结束，不调用
  `0x0805B044/0x0805C194/0x0805746C`，EWRAM 零变化。

Python 只接受显式提供的两个 u8 UI 返回值；preselector cancel 不接受多余的 city
selector 结果，preselector accept 后缺少 city selector 结果会严格失败，city selector
返回值必须是当前 candidate。两种取消都不改 runtime-A/B、current-city/battle work、
city/global、route-work、位置、朝向、目标、命中、伤害、接触、地形、readiness、
action-end 或 RNG，并已从 `0x08058EE8` executable handler 连续进入。

manual 选中城市后的 `0x0805746C` linked scan 与 `0x080572A0` 逆序 apply 已连续闭合。`0x080572A0..0x0805746C` 和
`0x0805746C..0x08057944` 的完整函数体 SHA-256 分别为
`f2a3cbf056db5e22da9867f8b07448373a151c531518d3a42c825341e95f5083`、
`97969d9786c493ed9ea0b8d55e461a2c39da42df19102513f75ef4f8e5261148`；
`0x080572A0` 的 direct caller 是
`0x080566B4/0x08056820/0x080578C4/0x080590A4`，`0x0805746C` 的 direct caller
只有 `0x08057D3C/0x08058938`。两段分别有 12 和 32 个 BL，focused ROM audit 固定
每个 call site 与 target。

`0x0800947C..0x08009590` 的完整函数体 SHA-256 是
`13ba1d9534aed76b1eb77c146b28e2d3cedd26722a02a05a8f540e32426e1b74`；16 个 BL 的
call site/target 已逐项固定。全 ROM direct caller 为 `0x0804EC36`、`0x08057424`、
`0x08065E30`、`0x08065FF6`、`0x08073952`、`0x0808B56A`、`0x0809651C`、
`0x080965F2`。
运行时深分支 fixture 以非势力首将 `16` 为 city `24` 链头和 `+0x0E` 官职槽：函数
依次执行旧 head `0x0100` clear、`0x080093C8` 摘链并暂置 runtime-B `0x0400`、
`0x080068A4` 重挂链首、`0x08007B58` 清 `0x0400`、`0x08007BC8` 置 `0x0100`，
再由 `0x08009590(city,3)` 返回 `FFFF` 清 `+0x0E`。最终 owned 链仍为 `(16)`，
runtime-A/B 净值不变，city table/object 镜像只有 `+0x0E/+0x0F` 改为 `FF/FF`，RNG
零变化。

原生 Unicorn 不替换 `0x08057AA8/0x0805746C/0x080572A0`，只在下层 helper 边界
提供确定返回。actor `10`、candidate/tag `[10,11,12]/[0x0A,0x0D,0x0F]`、
`0x080BF7D8=10` 时，连续调用为：

```text
0x0805C194(10, 7)
0x0805746C(10, 10, 0)
0x08071468(0) -> 0
0x080572A0([10,FFFF,FFFF], [0,0,0], 10, 1)
0x0805E788(10, 0, 0, 0)
```

进入 `0x0805E788` stub 前，整个 EWRAM 只把 actor runtime-B `+0x16` 从 `7` 清为
`0`，并把 `+0x1A` 从 `0x0428` 写成 `0x04A8`；没有调用
`0x08057130/0x080571C8/0x0805EA54`。Python 严格接入同一形态：class `3`、bit
`0x20` 非零、human/nondelegated、同 owner 目标城、actor 是唯一 mode root 且没有
linked member、item mask `0x00700000` 清零、result-state 非 `5/6`、effective
武力/知力恰为 `1/1`、相邻敌军恰为一名，因此 pressure `80`、chance `0`。它仍按
ROM 消耗一次 `rand(100)`；mark 为 `0`，所选城市完全不写，随后以已闭合
`0x0805E788(actor,0,0,0)` 状态 apply 清 unit/active ring，并经空 support-ring tail
写 `0x0200F450[5:7]=00 02`。runtime-A、city/global、route-work 不变；runtime-B、
current-city/battle/init-work、位置、兵力、readiness 与 action-end 只按
`0x0805E788` 既有直接证据变化。

同一 manual 选城链的 mark `1` 也已连续接入。focused fixture 使用 class `3` 单 root、
同 owner candidate、无 linked member、item/result 特例清零、effective 武力/知力
`100/100`、相邻敌军一名，因此 pressure 后 threshold 被 `min(100, ...)` 截为 `100`；
`0x08071468(100)` 消耗一次 `rand(100)` 并成功置 mark。随后执行：

```text
0x0805815C -> 0x08057D54 -> 0x08057AA8
  -> 0x0805C194(actor, readiness)
  -> 0x0805746C(actor, selected_city, 0)
  -> 0x080572A0(ids, [1,0,0], selected_city, 1)
  -> 0x0805EA54(actor, selected_city)
  -> 0x08009924(selected_city, actor)
```

actor 兵力 `1234`、runtime-B `+0x14/+0x15=80/90`、兵科弩兵时，城市百人兵与弩
库存各加 `floor(1234/100)=12`，`+0x1F/+0x20` 按本章 `0x0805E820` 加权公式写回；
runtime-B、active ring、occupancy、init-work 和战略 owned 链按完整 `0x0805EA54`
reset/insert，朝向、target/hit/damage/contact、battle global 和 route-work不变。
`0x08058064` 发现该 mode head 已空后再写结果 `[5:7]=00 02`。这条路径只消耗上述
一次 pursuit RNG；`0x0805EA54` 自身零 RNG。目标城市 owner 不在 `0x0805EA54` 中
分支：中立空城的 owner 建立只来自已闭合 `0x08009924 -> 0x080AC004`，异 owner
非空城不会被该函数自动转属。

`0x08058064` 的同 mode successor-root 循环已在下列严格范围内连续接入。首个 manual
root 若仍有 runtime-B `+0x0C` successor，`0x0805746C` mark 可以为 `1`，也可以在
普通非势力首将、无 linked member 的严格形态下为 `0`。后一形态先
action-end，再由 `0x0805AA40 -> 0x0805DBFC` 重建后继；唯一 active 后继直接选中，
多个 active 后继按每次实际 DBFC 提示取得一个显式 `0x080AF594` index。父链在任何
gameplay 写入前以 state copy 预演。每个 successor 都必须是同 class、
self-root、可见 BattleUnit，runtime-A/B table/record 与 mode-next/linked-next 对象镜像
一致；owner 也必须与自身 runtime-A `+0x0A` 一致，但不要求等于首 root owner。
`0x0805A924` 的 ROM 插入链证明 active
mode ring 只以 battle class 为 key，整个 setter 不读取 owner，因此不同 owner root
可原生同处一条 mode ring。每条 linked chain 仍限三项。

有目标城市的 successor 不要求与首 root 同 owner；当前 root 的 owner 由
`0x08006F48` 重新读取，所选城市必须属于当前 root 或为 owner `0xFF` 的中立城。
每个 mark `1` 条目还必须有已证明的战略 owned-chain 摘除标记，并且在全部 raw 城市链
中已不存在。固定的
7-byte city list 交给 `0x08057AA8(...,r3=1)` 后，唯一候选和首个 tag `0x0A` 直接按
稳定目标执行；没有 tag `0x0A` 时按上述 `0x08057944` 从 live city raw `+0x16` 选择
最后一个并列最大值。dynamic-metric successor 可以不是 same-mode ring 最后一颗：
live linked scan 的 root mark 为 `1` 时，`0x080572A0` 结算当前 root 后，父循环从
fresh head 继续；live mark 表恰为 `[0,0,0]`、无 linked member、root 不是势力首将时，
也可走本节已经闭合的 terminal/nonterminal ordinary mark-`0` 退场与 DBFC promotion。
下一颗
root 可继续进入 dynamic metric，也可进入唯一候选、首个 tag `0x0A` 或零候选分支；
不复用预演 target、上一颗 root 的 metric rows 或上一颗 root 的 selector family。
中立目标按既有 `0x0805EA54 -> 0x08009924 -> 0x080AC004` 结算；不同 owner root
只会选择自己的城市或中立城，不把敌方非中立城当成 fallback。

后续 root 的 mark `0` 闭合范围要求 linked-next 为 `0xFFFF`，linked scan 只有 root
一项且 mark 表恰为 `[0,0,0]`，root 不是所属势力首将；
mode-next 可以为 `0xFFFF`，也可以在已验证后继链的子形态中非空。
此时 selector 仍以 `r3=1` 选中稳定同 owner 城，`0x0805746C` 先执行
`0x0805B044 -> 0x0805C194` action-end，再由 `0x080572A0` 调
`0x0805E788(root, destination_mode, 0, 0) -> 0x0805E5AC/0x0805E618`；所选城市
不接收该 root。有后继时 `0x0805AA40` 先把它变成 fresh head；outgoing direct bit
`0x20` 为零则 `0x0805DBFC` 早退，非零时唯一 active 后继直接重建，多 active 后继在
automatic/delegated 形态经 `0x0805D8B4` 评分、manual/nondelegated 形态按显式
`0x080AF594` index 选中，随后摘链重插。linked member、势力首将或零 active
candidate 不在该子边界内。

后续 root 的无目标城市路径允许 terminal root，也允许只剩一个已验证同 mode 后继的
ordinary root；它可以与首 root 不同 owner，linked members 必须与该 successor owner
相同。`0x08057AA8(...,r3=1)` 的 candidate count 为零时，
按 current-officer/delegated gate 在 `0x08057CB8` 或 `0x08057CD2` 调
`0x08057A20(root)` 并返回 `1`。此分支不调用 `0x0805B044/0x0805C194` action-end，
不进入 `0x0805746C` pursuit scan，也不消耗 RNG：所属势力首将走已闭合整组退场；
普通 root 先按 linked 顺序执行 member 的 `0x0805E788 -> 0x0805E6D0`，最后 root
进入 `0x0805E5AC/0x0805E618`。后继存在时 `0x0805AA40` 负责 ring head 前移；
`0x0805DBFC` 是否继续做 bit/init promotion 先由 outgoing direct bit `0x20` 决定；
多个 active 后继的 automatic/delegated selector/apply、manual/nondelegated
selector/apply 及父循环逐提示 index 传递均已闭合；零 active candidate 下游已判定为
原生错误状态（count==0 走 selector 后 selected=`0xFFFF` 进入无守卫 apply tail，经
`0x0805A68C` 越界写），严格实现在真实首写前拒绝。

父循环本体没有缓存 mode-next，也没有原生 index 参数。ROM body
`0x08058064..0x0805815C` 的 SHA-256 仍为
`d9805d52250e7e326504f3f7454f2cb0a0f6fab6af1d1208f915ee6a173b989e`：
`0x080580A4` 每轮调用 `0x0803FE9C(class)` 读取 fresh head，`0x080580EE` 调
`0x08057AA8(head, city_list, text, r3)`；返回非零后 `0x08058108` 把首轮 flag 清零，
`0x08058110 -> 0x0805809C` 回跳并再次读取 head。DBFC 内部选择发生在
`0x08057AA8 -> 0x0805746C -> 0x080572A0 -> 0x0805E788 -> 0x0805DBFC`，因此
Python 接口的 index 序列只是逐次重放原生 UI 结果，不是新增的 ROM 父函数参数。
class-cache/fresh-head 控制窗口 `0x08058092..0x080580A8` 的精确字节为
`03 F0 C7 FD 39 1C 0E 31 08 70 38 1C 0E 30 01 78 08 1C E7 F7 FA FE`；
fresh-head 到 selector 的窗口 `0x080580BC..0x080580F2` 为
`0F 48 04 68 38 1C 0A 30 01 88 08 1C AF F7 B4 FF 01 1C 0C 4A 20 1C 27 F0 6D FA
39 1C 0A 31 08 88 79 68 09 4A 00 23 3C 1C 08 34 25 88 00 2D 00 D1 01 23 FF F7 DB FC`。
循环尾 `0x080580EE..0x08058112` 的精确字节为
`FF F7 DB FC 01 04 08 0C 00 28 06 D1 29 E0 68 4A 1E 08 78 1A 1E 08 9C 05 01 02
38 1C 08 30 00 21 01 80 C4 E7`；其中没有按 selector 原因或 metric 类型判定终止的
分支，故“dynamic 必须 terminal”不是 ROM 规则。

实现先从初始 seed 对首 root 和全部 successor 的 pursuit scan 做无副作用预演；每段
scan 的 seed-after 是下一段 seed-before，全部预检结束后把 RNG 恢复到初始 seed。
terminal successor mark `0`、terminal no-city、manual multi-successor、任意
dynamic-metric successor 或 mixed selector-family suffix 会触发完整 `0x0805815C`
state-copy 预演；下层若失败，已标记首 root
的结算不会落到真实状态。每个原生提示严格消费序列中的下一项；缺少当前项或在最后
提示后仍有多余项都在真实 gameplay 首写前失败。root apply 时仍带 live linked-next 的
独立 caller、零 active candidate、第四 linked 项、链循环、镜像错误或非 dynamic 的
稳定选择分支目标变化，仍在首个 gameplay 写入前失败。预检为 dynamic 的 root 不缓存
family：实际阶段先执行首 root，再按 ROM 每轮重新读取当前 mode head；head 必须属于
结构预检 root 集，并按 live DBFC 顺序匹配对应记录，然后重新运行 selector。预检非
dynamic 的唯一候选/tag-`0x0A` 路径仍确认目标与选择原因未变；预检 dynamic 路径接受
ROM 当次返回的 metric、single、首 tag `0x0A` 或 no-city family。只有 metric 分支逐项
验证 live raw `+0x16`；single/tag 分支断言零 `0x080A8724` 调用。有城路径执行
`0x0805B044 -> 0x0805C194 -> 0x0805746C -> 0x080572A0` 并把 RNG 精确推进到该
scan 的 seed-after，无城路径执行 `0x08057A20 -> 0x0805E788` 且 seed 不变。所有
successor 完成、fresh head 成为 `0xFFFF` 后，才调用严格
`0x08057F54(side)` 并写结果。

连续 dynamic focused fixture 使用 class `3` 的 manual root `187` 和两个 successor
`16/179`。预演时 city `22/24` 的 raw `+0x16` 为 `100/105`，两个 successor 都暂选
city `24`；manual root 先结算到 city `22` 后 live 值变为 `107/105`，successor `16`
按调用序列 `22:compare 107 -> winner reload 107, 24:compare 105` 改选 city `22` 并
把值写成 `114/105`；successor `179` 再按 `22:compare 114 -> winner reload 114,
24:compare 105` 选择 city `22`，最终为 `121/105`。fresh-head 序列为
`[16,179,FFFF]`，后继 selector `r3=[1,1]`，三颗 root 均 mark `1`，三次 pursuit RNG
连续，结果字节为 `00 02`，route-work 不变。相同两颗 dynamic successor 从
`0x08058BAC` class-`0` current-root 入口执行时复用同一 `0x08058064` apply tail，结果
字节为 `01 02`。最后一颗 successor 置 supply bit 时按其 live class/side 执行
`0x0805E2E0`，再完成原有退场与 result tail；父级预演与提交保持相同 RNG 和 route-work。

mixed successor focused matrix 的 tag/single 两个双后继 case 固定同一 class-`3`
ring 的 fresh-head 序列 `[16,179,FFFF]` 和后继 `r3=[1,1]`。dynamic→tag-`0x0A`
的 selector family 为
`[max_metric, first_tag_0x0a]`，两颗后继 mark 都是 `[1,0,0]`；dynamic→single
把第二 root 改为另一势力，并令其只剩一个中立候选，family 为
`[max_metric,single_candidate]`，第二 root 随后经原生中立城 settlement 把城市 owner
写为自身势力。dynamic→no-city 覆盖 terminal ordinary、terminal force-head 和
nonterminal ordinary→terminal ordinary：无城项不 action-end、不 pursuit、不推进 RNG，
分别复用 `0x08057A20 -> 0x0805E788` 的 ordinary/force-head 下层；末项 supply bit
`0x0040` 进入同一资源转移 tail，父级预演保证整条链的提交结果与 RNG 次序一致。

同一 saved-next root 的 preflight/commit family 漂移另由三组 live fixture 固定。
dynamic→single 让 manual root 先占领预检时的中立 city `22`，另一势力 successor 因而
从预检的 `[neutral 22, own 24]` 变为只剩 own city `24`；提交分支不调用
`0x080A8724`，目标从 `22` 改为 `24`。dynamic→first-tag-`0x0A` 使用同势力
successor，令其 lane=`22`；manual root 占领 `22` 后，目标仍为 `22`，但 selector 从
metric 改走首 tag `0x0A`，同样零 metric 调用。dynamic→no-city 使用两个 successor：
预检时两颗都看到两个中立城；manual root 先占 `22`，第一 successor live 变 single 并
占 `24`，第二 successor 再读取时两城已分别属于其他势力，因此 candidate count 为零，
直接走 `0x08057A20`，不 action-end、不 pursuit、零新增 RNG。三组都固定 preflight 与
live family 序列、fresh head、owner/lane/tag、runtime-A/B、城市 owner、结果字节和
route-work；state-copy trial 与 commit 的 family/drift rows 必须完全相同。向没有实际
DBFC 提示的 dynamic→single case多给 `0x080AF594` index，会在真实首写前原子拒绝，
不会静默消费或另选 fallback。

父级 focused raw fixture 固定两组三候选输入。首 root 选择 index `0` 时候选
`[first,middle,last]` 保持该 fresh-head 顺序；首 root 选择 index `1` 后顺序变为
`[middle,first,last]`。当 `middle` 也以 bit `0x20`、mark `0` 退场时，第二次提示的
候选严格为 `[first,last]`；再传 index `1` 后后续 fresh-head 序列为
`[middle,last,first,FFFF]`。提示记录因此为
`[(root,[first,middle,last],1,middle),
  (middle,[first,last],1,last)]`。state-copy trial 与 commit 的提示序列、最终 RNG seed
完全相同；trial 只重放不可变 index tuple，不再次消费外部输入。只提供第一项不会把
它复用于第二次提示，多给第三项也不会被静默忽略；两种失败的 runtime-A/B、城市、
battle/init/global、单位、route-work 和 RNG 均零变化。

focused fixture 使用 root `187 -> successor 16`、class `3`、同 owner city `22`、两者
effective stats `100/100`。首 root `flag=0` 与 successor `flag=1` 各调用一次
`0x08071468(100)`，两份 id/mark 表均为 `[id,FFFF,FFFF]/[1,0,0]`；实际 fresh-head
序列是 `[16,FFFF]`，selector `r3` 序列为首项 `0`、后续 `[1]`，两人依次执行
action-end 与 `0x0805EA54`，最终 `[5]/[6]=00 02`。runtime-A/B、active ring、城市
owned 链、occupancy、init-work 和两次 RNG 次序都有 focused 差分，route-work 保持
不变。把最后 successor stats 改为 `1/1` 后，其 `flag=1` threshold/mark 为 `0/0`；
首 root 仍 mark `1` 并结算，successor action-end 后进入 terminal ordinary-root
`0x0805E618`，mode `3` head 清空、ordinary retired mode `0` head 写为 successor，
目标城市 owned 链只接收首 root，最终仍写 `00 02`。两次 `0x08071468` 的参数依次为
`100/0`，seed 顺序不变。给该 successor 置 supply bit `0x0040` 时，来源/对侧 food
`432/200` 经 `0x0805E2E0` 变为 `0/632`，随后完成原有 runtime-B、battle/init、result
写入，route 与 RNG 次序不变。另把仍有唯一 successor 的首 root 改成 mark `0`，则先 action-end
并执行 ordinary-root exit；outgoing direct bit `0x20` 非零时，`0x0805DBFC` 把唯一
successor 置为 fresh active head、重建 init entry，并清其 runtime-B `+0x08 bit0x0400`。
后续无目标城市的 ordinary root 若 direct bit `0x20` 为零，也由 `0x0805AA40` 把唯一
successor 前移为 fresh head，但 `0x0805DBFC` 早退，不补 action-end、追击或 RNG。

metric focused fixture 把 successor lane 设为当前战场城市，使两个同 owner 邻城都
使用 tag `0x0D`。独立并列例把两城 raw `+0x16` 都设为 `100`，固定返回候选顺序中的
后城。连续父链例在预检时为 city `22/24 = 100/105`，所以 successor 预检 target 是
city `24`；首 root 先退入 city `22`，`0x0805E820 -> 0x080A87C4` 把其 raw
`+0x16` 加 `7` 成为 `107`。fresh head 进入 successor 后再次执行
`0x08057AA8 -> 0x08057944`，live metrics 为 `107/105`，实际 target 改为 city `22`。
两名 root 都以 mark `1` 结算，最终 city `22` raw metric 为 `114`，city `24` 保持
`105`，RNG 仍恰为两次 `rand(100)`，route-work 不变，结果为 `00 02`。实现记录
preflight target `24` 与 live target `22`，明确不缓存计划。把 successor 改成 mark
`0` 并置 supply bit `0x0040` 时，来源/对侧 food `876/9500` 最终为 `0/9999`，证明
`0x0803DA58` 的接收侧饱和上限；dynamic selector 仍按 live raw 重算，RNG 与 route 不变。

不同 owner/no-city focused raw fixture 使用同一 class-3 ring `187 -> 16`，只把
successor 的 runtime-A/object owner 改为攻方 owner，并把当前城的全部邻城设为首
root owner。首 root 仍按 `r3=0` 选中 lane 城并以 mark `1` 结算；fresh head 变成
successor 后，`r3=1` 的候选数为零，在 `0x08057CB8` 进入
`0x08057A20 -> 0x0805E788 -> 0x0805E618`。successor 没有 action-end、pursuit scan
或 RNG；坐标、兵力、readiness 清零，mode `3` head 清空并插入 ordinary retired
mode `0`，所选城市只接收首 root，结果仍为 `00 02`。整条父链只消耗首 root 的一次
`rand(100)`，route-work 不变。给 different-owner successor 置 supply bit `0x0040`
时，资源来源仍由 successor 自身 class 经 `0x0803FF80` 决定，不借用首 root owner；
focused fixture 的 `245/500` 变为 `0/745`，其余退场/result 与 RNG 次序保持原链语义。

同一控制链的 tag `0x0F` 中立空城也已用连续 focused fixture 闭合。当前战场城市
`23` 的原生邻接顺序为 `[22,24,25,26]`；过滤掉 enemy city `22` 后，selector 表是
candidate `[24,25,26]`、tag `[0x0F,0x0A,0x0D]`。选中的 city `24` 在 apply 前 raw
owner/head 为 `0xFF/0xFFFF`，驻将链为空；actor `187` 已先由直接 predecessor
`0x080097AC` 从旧战略 owned-officer 链移出，并保留该移出标记。stats `100/100`、
兵力 `1234`、士气/训练 `80/90`、弩兵、相邻敌军一名时，`0x08071468(100)` 恰消耗
一次 `rand(100)` 并得到 mark `1`，随后执行：

```text
0x08057AA8 -> 0x0805746C -> 0x080572A0
  -> 0x0805EA54(187, 24)
  -> 0x08009924(24, 187)
  -> 0x0800995E -> 0x080AA7C8(24) != 0
  -> 0x0800997E -> 0x080AC004(24, 7)
  -> 0x08057424 -> 0x0800947C(24, 187)
  -> 0x080A827C(24) = 187
  -> 0x08009040(187) != 0 -> return
```

`0x080AC004` 不调用旧 owner 移除，因为旧 owner 是 `0xFF`；force `7` 的城市链从
`(23,25,26,27)` 尾追加为 `(23,25,26,27,24)`，head city 保持 `23`，city `24`
owner/head 写为 `7/187`。其 `refresh_new_080c0f04` 以
`0x1F7 + force*0x2B + city = 0x33C` 写 `0x02013500` 势力×城市可见性/报告网格，
分支为 `special_owner_match_grid_5`，该 byte 从 `0` 变为 `5`；这是整条 settlement
trace 唯一的 `0x02013500` 差分。actor runtime-A `+0x09=24`、`+0x00=0xFFFF`；
runtime-B 坐标清为 `FF/FF`，mode-next/linked-next 清为 `FFFF`，兵力清零，最终
`+0x1A=0x0080`。mode `3` head 与原 occupancy 格均清为 `0xFFFF`，unit 坐标变成
`FF/FF`，朝向保持不变；root init-entry 恰 reset 两次，route-work 原样保留，
target/hit/damage/contact 零写，最终 result `[5]/[6]=(0,2)`。除 pursuit 的一次
`rand(100)` 外没有 RNG。`0x080572A0` 在进入时缓存到 neutral、反向 index `2` 的
mark 为 `1`，且结算前 `0x0805BEA8(187)` 的 bit `0x20` 非零，所以真实执行
`0x08057424 -> 0x0800947C`；此时新 city head `187` 正是 force `7` 首将，函数只执行
`0x080A827C/0x08009040` 后零写返回。异 owner 非空城则由即时撤退连续 fixture固定为不调用
`0x0800997E`、不改 owner、也不改旧/新双方 force-city chain。

三项 mixed fixture 已把 linked scan 与 reverse apply 连成同一条严格路径。root
`10 -> member 11 -> member 12` 的 raw `+0x0E` 链在每次
`0x0805AB40(current)` 后才进入 result/item/score gate；原生 Unicorn 在第一次
`0x0805C9A8(10)` 时故意改写 root 的 live next，后续仍严格访问 `11`、`12`，证明
保存下一指针发生在任何当前项判定之前。三项调用顺序为
`5AB40(10), C9A8(10), 5AB40(11), C9A8(11), 5AB40(12), C9A8(12)`；root 的
`chance=100` 成功，member `11` 的 `chance=0` 失败，member `12` 由 item 直接
mark，最终得到 `ids=[10,11,12]`、`marks=[1,0,1]` 和 RNG 参数 `[100,0]`。
最后一个直接 mark 会把较早成功留下的追击标志清零，所以不执行
`0x08057130/0x080571C8`。独立 result-state `5` probe 得到 mark `1` 且零 RNG；
inactive、`flag=0` probe 调用一次 `0x08071468(0)` 后强制 mark `1`，最终追击标志
仍为零。

`0x080572A0` 随后按 source index `2,1,0` 执行，因此上述 mixed 表实际依次结算
member `12` 的 `0x0805EA54`、member `11` 的
`0x0805E788 -> 0x0805E6D0`、root `10` 的 `0x0805EA54`。严格实现保存完整的
runtime-A/B、active/linked/retired ring、城市 owned 链、occupancy、battle-init、
route、结果与 RNG 差分；member mark `0` 的 linked detach/retired-tail append 采用
`0x0805E6D0` 原始分支，不借用 root group-exit。第四项 fixture 在 action-end、RNG
和全部 gameplay 写入前严格拒绝，避免把原生三项工作区后的内存当成可扩展列表。

当前 Python 还严格接入会改变 gameplay 状态的 bit `0x20` 非零父分支：selected
class 可为 `1/2/3/4/5`，actor 是该 mode 当前 root，owner-human gate 为假、linked-root
delegated bit `0x10` 非零，或由人工 selector 提供精确返回。邻城没有本方/中立候选时，
actor 由 live `0x08009040` 决定走所属势力首将或 ordinary-root apply；supply-carry
bit `0x0040` 由对应 lower apply 按本节闭合的 `0x0805E2E0`/linked-transfer 规则处理。
同侧 support mode `1/2/4/5` 可为空，也可包含严格
`0x08057F54` 已接受的自动/委任或人控非委任 active/inactive root。执行顺序为：

```text
0x0805815C
  -> 0x08058064(flag=0)
  -> 0x08057AA8(actor, city_list, text, 1)
  -> 0x08057A20 -> 0x0805E788 -> 0x08009040 dispatch; return 1
  -> 0x0803FE9C(selected_class) == 0xFFFF
  -> 0x08057F54(side), scan/apply same-side non-primary support roots
  -> 0x0200F450[5] = 0 if side == 1 else 1
  -> 0x0200F450[6] = 2
```

focused raw diff 逐类断言空 support 形态只包含 `0x08057A20` ordinary 或 force-head
下层声明的 runtime-B、active/retired 链、occupancy、battle-init 写入，以及最终 result
bytes `+5/+6`；只有 force-head 下层写 battle `+0x08` side-completion bit。非空 support
形态另只包含 strict runner 下层已经声明的写入。父级 copy
preflight 保证 support 的后段失败不会留下 primary 部分写入，且不改变 RNG/route
次序。support mode `1/2/4/5` 的 human/nondelegated city selector、linked-group
member-first writeback 与 ordinary mark-0 多后继人工选择已闭合；该父链中的 dynamic
metric 后转 stable/tag-`0x0A`/无城等 mixed successor、同一 saved-next root 在
预检/commit 间的 dynamic→single/tag-`0x0A`/no-city live 重分派以及 supply-carry
已闭合；零
active candidate 已判定为原生错误状态（见 DBFC count==0 小节），同样在首写前拒绝。

#### 无可选退却城市时的通用 group exit：`0x08057A20 -> 0x0805E788`

当前已闭合的严格边界是 `0x08057AA8` 在无目标城分支调用的
`0x08057A20(root)`。root 是否为
所属势力首将不是入口前提，而是在每次 `0x0805E788` 内由 `0x08009040` 决定
force-head 或 ordinary lower apply。`0x08057A20` 的全 ROM direct caller 只有
`0x08057CB8`、`0x08057CD2`。它先调用 `0x0805BD18(root)`；结果等于 `1` 时
destination mode 为 `0`，否则为 `3`。随后在调用前保存 `linked-next`，按
runtime-B `+0x0E` 次序对每个 member 调用
`0x0805E788(member, destination_mode, 0, 0)`，最后才调用
`0x0805E788(root, destination_mode, 0, 0)`。函数用 saved-LR epilogue
`0x08057AA0: 02 b0 90 bc 01 bc 00 47` 返回，不提供有语义的返回值。

`0x0805E788(actor, destination_mode, r2, r3)` 在本段无城边界由 caller 固定传
`r2=r3=0`：

- `0x08009040(actor) != 0` 时进入 `0x0805E3FC`，不执行尾部
  `0x08041028`。这是 root 的所属势力首将路径。
- `0x08009040(actor) == 0` 时进入 `0x0805E6D0`，再执行 `0x08041028`。
  `0x0805A708(actor) == 0` 才是 linked member 路径；原生 trace 对零兵和正兵
  member 都没有进入 `0x0805E5AC/0x0805E618`。`0x0805A708(actor) != 0`
  则是普通非势力首将 root，继续按兵力、`r3` 和 linked-next 分流。
- `r2 != 0` 的 `0x0805DBA4/0x0805DBD0` 前缀不由无城 caller 触发；其全入口
  语义和战斗伤害 caller 见下文。

##### `0x0805E788` 全入口、direct caller 参数矩阵与战斗击破接入

`0x0805E788..0x0805E820` 共 `0x98` 字节，SHA-256 为
`48bd88f1a330a1cf32d8dd41e3d42d593b4e5504b6d57633eda13dc579b6bc89`。
全 ROM direct call site 为：

```text
0x08028D8A  0x08028DBA  0x080295C4  0x080295F6
0x08029E96  0x08029EE4  0x0802A5BC  0x0802A9A8
0x0802B3A8  0x0802B6D0  0x080538A8  0x080544BE
0x080548FC  0x0805744A  0x08057A80  0x08057A9C
0x08072576
```

静态寄存器回溯固定：所有 nonzero `r2` caller 均传 `r2=1`；只有决斗尾
`0x0802B3A8` 传 `r3=1`，其余 nonzero caller 传 `r3=0`；退却/无城族传
`r2=r3=0`。没有 direct caller 传 `(r2,r3)=(0,1)`。入口的准确控制流为：

```text
save actor:u16, destination:u8, r2:u16, r3:u16

if r2 != 0:
    source = 0x0805BC24(actor)
    0x0805DBA4(source, 3)
    0x0805DBD0(destination, 2)

if 0x08009040(actor) != 0:
    0x0805E3FC(actor, destination, r2, r3)
    return                         # 不执行 0x08041028

0x0805E6D0(actor, destination, r2, r3)
0x08041028()
```

最小 Unicorn 对 `(0,0)/(1,0)/(1,1)` 固定了上述 hook 顺序。`DBA4 -> AFA8`
对 source active ring 中 bit `0x0008` 的 root 做饱和减，即使该 root 兵力为零也写；
`DBD0 -> AFEC` 对 destination 同类 root 加值、cap `100`，但兵力为零时跳过。
实测 `DBA4` 的零兵样本 `B15 50 -> 47`，`DBD0` 零兵零写，正兵样本
`B15 99 -> 100`。

战斗伤害 caller 的 E788 时点和目标 class 参数已逐项固定：

| caller family | E788 分支与参数 | 相对顺序 |
|---|---|---|
| `0x08028CF0` 通常攻击 | target 零先调 `(target,class(actor),1,0)`；否则 actor 零调 `(actor,class(target),1,0)` | action-end、cost、result presenter 后；双方同时零只处理 target |
| `0x08029354` 突撃 | actor 零先调 `(actor,class(target),1,0)`；否则 target 零调 `(target,class(actor),1,0)` | action-end、cost 后；双方同时零只处理 actor |
| `0x08029BD4` 一斉 | 每名 helper 伤害后先测 target，再测该 helper | target 使用当前 helper class；helper 使用 target class |
| `0x0802A538` 弩射 | `(target,class(actor),1,0)` | damage/presenter 后、action-end/cost 前 |
| `0x0802A8F0` 火矢 | `(target,class(actor),1,0)` | damage/presenter/起火 tail 后、action-end/cost 前 |
| `0x0802B620` 発石 | `(target,class(actor),1,0)` | damage/presenter 后、action-end/cost 前 |
| `0x08053610` 誤撃 | selected target 零时 `(selected_target,class(original_actor),1,0)` | propagated mutual-damage 列表与负伤分支之后 |
| `0x08054278/0x080546C0` 落石 | target 零时 `(target,class(actor),1,0)` | 各自 B15/负伤分支之后 |

Python 的伤害 handler 现在只在 runtime-B `+0x12 == 0` 时进入统一严格
`gba_battle_defeated_officer_apply_0805e788`；非零探测为只读。destination 必须由
caller 对侧单位的 `0x0805BC24` 结果显式传入，缺少 class、battle raw、scene global
或 selector 输入时在首写前失败，不推导默认值。`0x0804D17C` 在进入回合环前调用
`0x080B1ED4(0x0201CE48,1)`，后者把 `1` 写入 `0x0201CE70`；
`0x080B3BD8` 再直接读取 `0x0201CE70`。因此活跃 BattleState 显式物化
`0x0201CE48/0x0201CE70=1/1`，不是缺失状态 fallback。

##### 高层决斗结果桥：`0x0802AFBC -> 0x08046C14 -> 0x0802B300..0x0802B3B8`

`0x0802AFBC..0x0802B3B8` 共 `0x3FC` 字节，SHA-256 为
`d420184f4e7088f72b9f568364b84463dc48151ad54b0cdbe2e04e83871d71b0`；结果分流尾
`0x0802B360..0x0802B3B8` 的 SHA-256 为
`f015bd88ec06ee045b34db0949c85479d83551bc2fdedb6d9577ce9e7e0faa6b`。从 resolver
调用开始的完整 BL 顺序为：

```text
0x0802B302 -> 0x08046C14(first, second)
0x0802B320 -> 0x0805BC24(winner)
0x0802B360 -> 0x08007C64(loser)
0x0802B37A -> 0x0805FB58(loser, winner)
0x0802B38C -> 0x0805F198(loser, winner)
0x0802B3A8 -> 0x0805E788(loser, winner_class, 1, 1)
```

`0x08046C14..0x08046C5C` 的 SHA-256 为
`c294ddbcaf93b17a4514c0852ff5b29e37149b6d96a6300e7a9c72423a9bd101`，全 ROM 唯一
direct caller 是 `0x0802B302`。它清两个决斗全局后调用共同本体 `0x08046AD8`，并将
其 `u16` 胜者结果原样返回。`0x08046C5C` 是其他路径使用的 sibling wrapper，不是
本玩家普通 `一騎` 路径的入口；最终决战等既有 `0x08046C5C` caller 不因此改写。

结果桥严格按返回值执行：

1. 返回 `0xFFFF` 时不选择败者，也不调用任何退场 apply。
2. 返回第一名武将时，败者是第二名；否则败者是第一名。严格 Python 入口只接受
   `0xFFFF` 或两名参战武将之一，避免把 ROM 外的非法返回扩写成新行为。
3. `0x0805BC24(winner)` 取得胜者 battle class。`0x08046C14` 返回到最终 apply 之间
   **没有任何兵力读取或零兵判断**；此前“loser/兵力 predicate”的口径错误。
4. `0x08007C64..0x08007C90` 的 SHA-256 为
   `a214902d6a3a59c1df59523f80db9e73583c8ab82490878be7facc0c8040afb9`，当且仅当
   `0x080071E0(loser)` 的 runtime-A low-nibble category 等于 `7` 时返回 `1`。
   它的全部 direct caller 是 `0x0800A594/0x0802B360/0x08064818`。
5. 败者 category 不是 `7` 时，直接调用
   `0x0805E788(loser,winner_class,1,1)`；`r3=1` 的兵力归并仍只发生在该 E788
   下层的适用 root 分支，不是高层胜负判定条件。
6. 败者 category 为 `7` 时，先在 `0x0802B37A` 调一次
   `0x0805FB58(loser,winner)`，再进入唯一 direct caller 为 `0x0802B38C` 的
   `0x0805F198(loser,winner)`，不调用 E788。

category-7 链的固定 body hash 为：

| 区间 | SHA-256 |
|---|---|
| `0x0805FB58..0x0805FBB8` | `f615b33147212f086244902dace445f5b1bdd331b9d27445b228964c029ca16b` |
| `0x0805EED8..0x0805EF18` | `2a345b932e6a82bcfd2c02f30ca843635784782520ec526b5215105f0fd345d0` |
| `0x0805EF18..0x0805F048` | `98150d89bc9e8c2d9dfe36ebe59a5c2dd66aa01e15d22e9116167b216d07939c` |
| `0x0805F048..0x0805F0A8` | `1b84e3e0f273452b259131fc8ac8cc65316f7eab2fdbcc28ff5df4ae5595131b` |
| `0x0805F0A8..0x0805F0EC` | `dc7290d2e69f8a2ae3610891760b2cd1ad5997ed53bb48827db5913f69f4f292` |
| `0x0805F0EC..0x0805F198` | `68d1ded4216ba64a22323061c98029e4ea772dc27f6cce576087b44651cd7a28` |
| `0x0805F198..0x0805F20E` | `2af3c6df3cc9ac73e8f865cff8b9259cd1de9b41b6660b64e97e67500fbad673` |

`0x0805F198` 的 outer 前缀先对败者 class `B15 -3`、胜者 class `B15 +2`，再以
`0x08009040(loser)` 分派。普通 linked root 走
`0x0805EEA0 -> 0x0805DAC4 -> 0x0805DD80 -> 0x0805EED8`；普通无 linked root 走
`0x0805EEA0 -> 0x0805E2E0(...,1) -> 0x0805D5C8 -> 0x0805AA40 ->
0x0805DBFC -> 0x0805EED8`；普通 linked member 走
`0x0805EEA0 -> 0x0805AC1C -> 0x0805EED8`。势力首将分支在 caller-owned
`0x0200FDD8=1` 作用域内另执行败者 class `B15 -10`，随后按有无 linked successor
选择 `0x0805DD80` 或 `0x0805E2E0/0x0805D5C8/0x0805AA40`，再执行
`0x0805EED8`、第二次 `0x0805FB58`；mode 仍非空时进入 `0x08058E88`，最后经
`0x0803EDE0(side,1)` 写完成位并把 FDD8 清零。

共同 `0x0805EED8` 尾调用 `0x0805FB58 -> 0x0805CF0C -> 0x08007210(loser,7)`：
scene `0x0201CE70` 非零且格上仍是败者时清 occupancy；self-root readiness 清零；
坐标写 `FF/FF`，兵力和 `+0x14/+0x15` 写零，保留 class、self-root 与 action-end，
最终把 runtime-A 状态写成 category `7`。这套 alternate 链不把败者插入 ordinary
retired ring，也不调用 `0x08041028` map sweep。

Python 的 `gba_battle_duel_result_apply_0802b300` 只接受显式原生
`winner_return_08046c14` 和 scene words，并在 state copy 上完整预演后提交。
`0x08046AD8` 决斗计算仍是 modeled 实现，因此普通命令 dispatcher 未提供显式原生胜者时
只记录“post-resolver apply 待输入”，不会从 Python 文本、武力比较或 modeled winner
猜测退场；提供后则严格执行上述 draw、普通 E788 或 category-7 分支。

##### 退场供粮转移：`0x0805C0DC(actor) -> 0x0805E2E0`

`0x0805E2E0..0x0805E3FC` 共 `0x11C` 字节，SHA-256 为
`4cdc7fb01e3de269dde351f32f4386470ec89c7544d0b6a6dac5d7959d73e63e`。
入口参数为 `r0=u16 actor`、`r1=u8 destination_mode`、`r2=u16 control`；全 ROM
direct caller 严格为：

```text
0x0805E4B0  0x0805E4F0  0x0805E60C
0x0805E698  0x0805EFC4  0x0805F07A
```

完整 BL 序列为：

```text
E2FC C0DC  E318 BC24  E324 DBA4  E330 DBD0  E33A BD18
E348 3DA04 E366 3DAB0 E382 3DA58 E38C C5DC E39E 401F4
E3B4 406C4 E3BC 7F5B0 E3DE 406C4 E3E6 7F5B0 E3EA B1590
```

其中 `3DA04/3DAB0/3DA58` 分别补全为
`0x0803DA04/0x0803DAB0/0x0803DA58`。准确状态机如下：

1. `0x0805C0DC(actor)` 直接读取 actor 自身 runtime-B `+0x1A bit 0x0040`，不解析
   linked root；位清零时立即返回，零 gameplay 写入。
2. 位已置且 `r2 != 0` 时，先以 `0x0805BC24(actor)` 得 source mode，调用
   `0x0805DBA4(source_mode,2)`，再调用 `0x0805DBD0(destination_mode,1)`。
   两者经 `0x0805DB20` 只访问 mode ring 中 flags `bit 0x0008` 的 active root：
   来源 `DBA4 -> AFA8` 即使兵力为零也对 `B15` 饱和减 `2`；目标
   `DBD0 -> AFEC` 仅在兵力非零时加 `1`、cap `100`。这套前缀不调用 RNG，也不写
   route-work。
3. `0x0805BD18(actor)` 决定来源 side；`0x0803DA04(side)` 取得该 side 的全部
   side-local food。food 为零时立即返回；非零时 `0x0803DAB0(side,food)` 饱和减去
   全量，再由 `0x0803DA58(side^1,food)` 把同一 u16 数量加到对侧，上限为 `9999`。
   本函数不读取或搬运 gold，不按兵力、城市或 owner 比例折算，也不产生 fallback。
4. `0x0805E2E0` 不清 bit `0x0040`。无 replacement 的退场路径稍后由
   `0x0805E080` 覆盖 retired flags，因而在那里清除旧供粮位。
5. food 非零时才进入呈现：若 `0x0805C5DC(actor)==0` 且
   `0x080401F4(destination_mode)!=0`，使用文字指针 `0x080E346C`，按 actor side 格式化
   `「%s軍の兵糧を\n奪いました！」`；否则使用 `0x080E3488`，按对侧格式化
   `「%s軍に兵糧を\n奪われました！」`。两支都经
   `0x080406C4 -> 0x0807F5B0 -> 0x080B1590`；这是玩家可见呈现，不改变资源结果。

linked replacement 必须与上述 direct call 区分。`0x0805E618` 在 linked-next 非
`0xFFFF` 时于 `0x0805E682` 调 `0x0805DD80` 后直接跳到 `0x0805E6C6`，不会执行
`0x0805E698 -> 0x0805E2E0`。`0x0805DD80` 在 `0x0805DF24` 测 outgoing 的
`0x0040`，命中后于 `0x0805DF3A` 调 `0x0805C08C(replacement,1)`；因此 supply bit
转给 replacement，side-local food 当下不变。force-head 的 replacement 分支同样于
`0x0805E49A` 调 `0x0805DD80` 后跳过 `0x0805E4B0`。只有没有 replacement 的
ordinary/force-head 分支才立即搬粮。

最小 Unicorn 直接执行本体并 hook 上述 helper，固定了以下差分：bit 清零时只调用
`C0DC`；bit 置位而 food 为零时调用到 `BD18/DA04` 后零写；food `600/9800` 时变为
`0/9999`；`r2=1` 时先观察 `BC24 -> DBA4(source,2) -> DBD0(destination,1)`，再做同一
资源转移；两种呈现分支分别取得 `0x080E346C/0x080E3488` 与对应 side。Python focused
fixture 另固定来源 `B15 65 -> 63`、目标 `100 -> 100`、零兵力来源同样
`B15 65 -> 63` 而零兵力目标不写、零 food 不写资源，ordinary、
force-head、零/正兵力、dynamic successor、different-owner successor、support ring 和
linked replacement 均保持原生 RNG、route-work、runtime-A 与 battle global 边界。

#### 普通非势力首将 root：`0x0805E788 -> 0x0805E6D0 -> 0x0805E5AC/0x0805E618`

ROM 静态控制流与最小 Unicorn 参数矩阵固定了此前混在“member 路径”中的 root
分流。`0x0805E788` 先以 `0x08009040(actor)` 排除所属势力首将；返回零后固定调用
`0x0805E6D0(actor, destination_mode, r2, r3)`。`0x0805E6D0` 的完整 direct caller
只有 `0x0805E80E`，内部顺序为：

```text
0x0805E6F8  0x08008034(actor)
0x0805E700  0x08018EA0(name_ptr)
0x0805E70A  0x0805A708(actor)

if 0x0805A708(actor) == 0:
    0x0805E280(actor, destination_mode)
    0x0805AC1C(actor)
else:
    troops = 0x0805ACF8(actor)
    if troops != 0 or r3 != 0:
        0x0805E618(actor, destination_mode, r2, r3)
    else:
        0x0805E5AC(actor, destination_mode, r2)

0x0805E080(actor, destination_mode)
```

`0x0805E5AC` 的唯一 caller 是 `0x0805E754`，六个 BL 依次为
`0x0805E1A4`、`0x0805E280`、`0x0805E0B4`、`0x0805AA40`、
`0x0805DBFC`、`0x0805E2E0`。`0x0805E618` 的唯一 caller 是
`0x0805E742`，八个 BL 依次为 `0x0805E280`、`0x0805AB40`、
`0x0805DAC4`、`0x0805DD80`、`0x0805E2E0`、`0x0805D5C8`、
`0x0805AA40`、`0x0805DBFC`。其中 linked-next 非 `0xFFFF` 时进入
`0x0805DAC4 -> 0x0805DD80` replacement-root 路径并跳过后面的普通
`0x0805AA40/0x0805DBFC`；linked-next 为 `0xFFFF` 时进入普通 root 的
mode-ring 摘除路径。`r3 != 0` 只在无 linked successor 的 `0x0805E618`
路径额外调用 `0x0805D5C8(actor)`；`r2 != 0` 还会在 `0x0805E788` 前缀调用
`0x0805DBA4(0x0805BC24(actor),3)`、`0x0805DBD0(destination_mode,2)`，并原样
传给 `0x0805E5AC/0x0805E618` 下层。

当前严格 Python 入口覆盖 ROM direct caller 实际出现的 `(r2,r3)` 三种组合
`(0,0)/(1,0)/(1,1)`。actor 为 self-root 且不是 `0x08009040` 势力首将时，
无 linked member 的零兵力固定走 `0x0805E5AC`，正兵力或 `r3!=0` 固定走
`0x0805E618`。actor 可以是 source active ring 的 head，也可以是中段/尾部；
`0x0805AA40` 按 `0x0200F3EC + mode*2` 的真实 head 遍历并摘除任意 root。中段
`[predecessor,actor]` 且 actor direct bit `0x20=0` 的 focused raw 差分固定：head
保持 predecessor、predecessor `+0x0C` 改为 actor 原 successor、actor 进入 retired
ring。

##### ordinary self-root 的 direct bit `0x20` 稳定环首不变量

`0x0805E788` 的 17 个 direct caller 都只是从当前命令/退却工作区取得实际 actor，
没有 caller 自行改写 ring 位置或 bit `0x20`。逐点寄存器回溯如下；这张表也固定了
actor 来源，而不是只按命令名称推断：

| call site | `r0 actor` 来源 | `r1 destination, r2, r3` |
|---|---|---|
| `0x08028D8A` | 通常攻击 target | `class(actor),1,0` |
| `0x08028DBA` | 通常攻击 actor | `class(target),1,0` |
| `0x080295C4` | 突撃 actor | `class(target),1,0` |
| `0x080295F6` | 突撃 target | `class(actor),1,0` |
| `0x08029E96` | 一斉攻击共同 target | `class(current_helper),1,0` |
| `0x08029EE4` | 一斉攻击当前 helper | `class(target),1,0` |
| `0x0802A5BC` | 弩射 target | `class(actor),1,0` |
| `0x0802A9A8` | 火矢 target | `class(actor),1,0` |
| `0x0802B3A8` | 决斗 loser | `winner_class,1,1` |
| `0x0802B6D0` | 発石 target | `class(actor),1,0` |
| `0x080538A8` | 誤撃选中的 target | `class(original_actor),1,0` |
| `0x080544BE` | 第一条落石格上的 occupant | `class(actor),1,0` |
| `0x080548FC` | 第二条落石格上的 occupant | `class(actor),1,0` |
| `0x0805744A` | `0x080572A0` reverse writeback 当前 officer | caller 保存的 destination class, `0,0` |
| `0x08057A80` | `0x08057A20` 当前 linked member | root 求出的 destination class, `0,0` |
| `0x08057A9C` | `0x08057A20` root | 同上，`0,0` |
| `0x08072576` | `0x08072340` mode/linked scan 当前 officer | caller 保存的 destination class, `0,0` |

合法 battle runtime 中 fixed mask `0x20` 的直接 writer 是
`0x0805BF08(officer,onoff)`。其全部 direct caller 为：

```text
0x080319CE  0x08047854  0x08047860  0x0805DCF6
0x0805DD02  0x080652AA  0x080652B6  0x080B8122
```

- `0x080319CE` 只在自身 `0x0805DBFC(actor,0)` 后清 actor。
- `0x08047854/0x08047860` 是部署 force-head 时的 old-clear/new-set。
- `0x0805DCF6/0x0805DD02` 是 DBFC common apply 的 selected-set/outgoing-clear；
  随后的 `0x0805AA40(selected) -> 0x0805A924(selected)` 因 selected 已带 bit `0x20`
  必定把它插为 mode head。
- `0x080652AA/0x080652B6` 是同类 old-clear/target-set；self-root target 随后经
  `0x0805A924` 前插，linked member target 不构成 ordinary self-root 本节入口。
- `0x080B8122` 是上文 `0x080B7FAC` 的 primary set；它是唯一可能在 producer
  函数内部暂时让普通 marked root 后来被 force-head 前插的窗口。

这个 `0x080B7FAC` 窗口不能到达行动 apply。准确闭合链为：

```text
0x0804D1D4
  -> 0x0804AA38
     -> 0x0804AC50/0x0804AC5E -> 0x0804822C(side)
     or 0x0804AC7C -> 0x08049370 -> 0x08049100(0), 0x08049100(1)
  -> 0x0804D206 -> 0x0804CD3C turn-order loop
```

`0x0804822C` 从 `0x0803FE9C(mode)` 起沿 `0x0805A890(+0x0C)` 遍历整 ring；
`0x08049100` 也沿同一 ring 遍历，只以 `0x0805BD98` 跳过已经部署的 active root。
两段 body 都没有调用 `0x0805ACF8`，因此零兵 root 也不能绕过部署。待部署 root
统一在 `0x08048434/0x08049320` 进入 `0x08047FCC`；人工分支
`0x0804787C` 和自动分支 `0x08047F40` 最终都调用 `0x08047770`。

`0x0805A924` 已固定为：force-head `0x08009040 != 0` 或 direct bit `0x20` 非零时
前插，否则尾插。因此若 `B7FAC` 在 marked ordinary root 后又物化 force-head，
force-head 会位于 ring 最前；部署 walker 也会先访问它。`0x08047770` 在
`0x0804781C -> 0x08009040` 命中后，经 `0x0804782E -> 0x0805BED8` 取得旧 mark owner，
严格执行 `0x08047854 -> 0x0805BF08(old,0)`、
`0x08047860 -> 0x0805BF08(force_head,1)`。所以进入 `0x0804CD3C` 时：

```text
ordinary self-root direct bit 0x20 != 0  =>  officer == mode-ring head
```

最小 Unicorn 固定了三条调用轨迹：

```text
B7FAC(class=0, flags=0, primary=20, rows=[10(零兵),20])
  BF08(20,1) -> A924(10) -> A924(20)

49100(mode=0, ring=10->20->FFFF, 两根兵力均零且 active bit 0)
  47FCC(10) -> 47FCC(20)

47770(force_head=10, old_mark=20)
  BDD0(10,1) -> BF08(20,0) -> BF08(10,1) -> 3E078(10,1)
```

对应完整 body SHA-256 为：

- `0x08047FCC..0x0804802C` =
  `0b92fb936892a23b4642a2b77f0eb8bda91671ad7f85d4543308df4c83842aca`
- `0x0804822C..0x080484F8` =
  `8c1b1bf53c70ae61e6887ea84093e357439b2c44d14094453f40fd94efc9475e`
- `0x08049100..0x0804936C` =
  `8ad4fab10b36b658b77e9ee2390cf2d461025f0cd10430e428318f6fc6b49ff6`
- `0x08049370..0x08049390` =
  `32d7f8ac8fadfd03e9cf4f3af09f74d13444f60ee474d79630227c7354971334`
- `0x0804AA38..0x0804AC8C` =
  `3ad6ee570e5b294033def43ced3766c12866f9bd8d75a8ab9ca39416c6eab5ef`

因此“ordinary self-root、非 ring head、direct bit `0x20` 非零”是 producer/deploy
之间的暂态或人工损坏状态，不是任何 E788 caller 的合法入口。严格 Python 在首个
runtime-A/B、init-work、battle global、route 或 RNG 写入前拒绝该组合；不实现
DBFC promotion、默认 successor 或 fallback。合法非 head ordinary actor 必须带
bit `0x20=0`，继续按上一段已经验证的摘链路径处理。

有 linked member 时按下文的 replacement-root 边界处理；所有既有同 mode root
必须是已验证的可见 self-root。两名 linked member 的 manual/nondelegated 分支要求
显式 `0x080BFF08 index 0/1`；replacement 插回后若 `0x0805DBFC` 形成多个 active
candidate，还要求独立的 `0x080AF594` 候选表 index。`0x0200FDD8` 为 caller-owned
u16：零值进入 DBFC，任意非零值跳过，不默认取值。
无 linked member 时，两种兵力分支共享同一个 `0x0805E2E0` 供粮 apply；除资源外，
root 退场结果相同：

- `0x0805AA40` 从 source active ring 摘除 actor；无后继时 head 写成
  `0xFFFF`，有后继时先写成 actor 原 `+0x0C`，并通过
  `0x080BB1E4` 重置 actor 的 init entry、把 `0x020221FC+0x178` sentinel 写成 actor；
- `0x0805E080 -> 0x0805CF0C/0x0805C71C` 把普通 root 追加到 destination
  retired ring；坐标写 `0xFF/0xFF`，兵力、`+0x14/+0x15/+0x16` 写零，
  `+0x17/+0x18` 保留，`+0x08 bit 0x0400` 清零，flags 写成
  `((source_mode+1)<<8) | 0x0080`；
- `*(u16*)0x0201CE70 == 1` 时清 actor occupancy；runtime-A、
  `0x02013500`、RNG 与 route-work 不变；
- 这条普通 root 路径不调用势力首将 `0x0805E3FC` 尾部的
  `0x0803EDE0`，所以不写 battle work `+0x08` side-completion bit。

`0x0805746C -> 0x080572A0` 的 reverse `2 -> 1 -> 0` 写回现已把普通 root
mark `0` 接到上述严格 apply：所有 linked member 必须先由 mark `0` 的
`0x0805E788 -> 0x0805AC1C` 或 mark `1` 的 `0x0805EA54` 摘离，root 才能最后
进入 `0x0805E5AC/0x0805E618`。focused fixture 固定 action-end 先把 readiness
`7 -> 0`，随后 root apply 更新 active ring、写 retired ring。初始 linked group 已由
member-first writeback 清空，root 只进入普通 `0x0805AA40/0x0805DBFC`。供粮位按
`0x0805E2E0` 执行。无城父链自身仍只传 `(0,0)`；伤害 caller 的 `(1,0)` 与决斗
下层 `(1,1)` 由上文统一入口处理，不反向改变退却选城语义。独立
`0x0805E788` caller 在 root 仍带 linked-next 时可到达的 replacement 路径按下文边界
处理，不能倒推到 `0x080572A0` 的 root-last caller。

##### `r3 != 0` 的兵力归并：`0x0805D5C8 -> 0x0805D36C`

`0x0805E618` 仅在无 linked replacement 且 `r3!=0` 时调用
`0x0805D5C8(actor)`。全 ROM direct caller 中只有决斗尾 `0x0802B3A8` 使该条件成立。
最小执行差分和 focused raw fixture 固定以下语义：

- 单一 recipient 的兵力转移量为
  `min(actor_troops, 30000 - recipient_troops)`；recipient 已达 `30000` 时零转移。
- runtime-B `+0x15/+0x14` 依次用同一百人桶加权式重算，再写 actor 兵力、recipient
  兵力：

```text
transfer_hundreds  = transfer // 100
recipient_hundreds = recipient_troops // 100
denominator        = (transfer + recipient_troops) // 100

new_value = 0 if denominator == 0 else (
    actor_value * transfer_hundreds
    + recipient_value * recipient_hundreds
) // denominator
```

  最终按 u8 写入。因分子分别先做 `//100`，两个 `50` 兵样本合并为 `100` 时
  denominator 为 `1`、两项权重都为零，所以 `B15/B14` 都得到 `0`；不能改用精确兵数
  加权。
- actor unit type 属于 `{0,5,6}` 时只做一次 special pass，按稳定 mode-ring 顺序尝试
  同为 special 的 recipient；其他兵科先做 exact-type pass，actor 仍有兵时再做
  special fallback pass。无 RNG、无按强度排序、无重新挑选 fallback。
- body SHA-256：`0x0805D36C..0x0805D5C8` 为
  `2fe870028244ad86d135ae0f3b4b8a5d9318a549cd611b19e997accd3d8eabf3`；
  `0x0805D5C8..0x0805D770` 为
  `2f1245e6ac1b296973df3910cd28defa793e57b740bcbfb8b2e01ac7d227401f`。

Python 统一 E788 apply 已执行这套 `(1,1)` 下层，并保持 runtime-A、route-work、
battle global 与 RNG 不变；高层 `0x0802B300` 已按上文以显式原生胜者接入。

##### `0x0805DBFC`：bit `0x20` gate、手动/自动多候选择与同 mode 后继重建

`0x0805DBFC..0x0805DD7C` 共 `0x180` 字节，SHA-256 为
`5726584c5357939fc8711e5334af2e5376bda436df0919f0592320ac359ad894`。
全 ROM direct caller 是：

```text
0x080319C2
0x0805E062
0x0805E5FC
0x0805E6C2
0x0805F09A
```

本函数入口 `r0=outgoing_root`，`r1` 是上层传入的 E788 `r2` 控制参数。严格路径
覆盖 direct caller 实际出现的 `r1=0/1`。完整 BL 顺序为：

```text
0x0805DC14 -> 0x0805BC24
0x0805DC22 -> 0x0803FE9C
0x0805DC30 -> 0x0805BEA8
0x0805DC50 -> 0x0805BC24
0x0805DC5C -> 0x08040834
0x0805DC70 -> 0x0805C5DC
0x0805DC82 -> 0x0805BE20
0x0805DC92 -> 0x0807F5B0
0x0805DCA4 -> 0x080C7850
0x0805DCBA -> 0x080AF800
0x0805DCC2 -> 0x080473E8
0x0805DCE6 -> 0x0805D8B4
0x0805DCF6 -> 0x0805BF08
0x0805DD02 -> 0x0805BF08
0x0805DD12 -> 0x080BB5F4
0x0805DD26 -> 0x0805AA40
0x0805DD30 -> 0x0805A924
0x0805DD46 -> 0x080BB660
0x0805DD5C -> 0x080BB714
0x0805DD70 -> 0x0805DBA4
```

准确控制流是：

1. 先取得 outgoing root 的 source mode、当前 active head 和 direct
   `runtime-B +0x1A bit 0x20`。bit `0x20` 为零时立即返回；不会调用
   `0x08040834`，不会改 successor bit、runtime-B `+0x08` 或 init work。
   上层先执行的 `0x0805AA40(outgoing)` 已经把原 `+0x0C` 后继写成 fresh head，
   因而这个早退不等于 ring 不前进。
2. bit `0x20` 非零且当前 head 为 `0xFFFF` 时也立即返回。非空时
   `0x08040834(source_mode,0,0x020106A8)` 枚举当前 active roots。
3. `0x0805DC22 -> 0x0803FE9C` 先把当前 mode head 存入 local `u16`；
   `0x0805DC5C -> 0x08040834` 随后只把 active roots 写入候选表。
   `0x0805DC66: cmp r0,#1 / 0x0805DC68: beq 0x0805DCEE` 在 count 恰为 `1`
   时直接跳到共同 tail，**没有读取候选表第 0 项**，所以 selected 仍是此前保存的
   当前 head。通常当前 head 就是唯一 active root；若 head 不 active、链后只有一名
   active root，则原生仍选择不 active 的当前 head。count 大于 `1` 时，
   manual/nondelegated 分支走
   `0x0805DC8E -> 0x0807F5B0/0x080C7850/0x080AF800/0x080473E8`；
   automatic/delegated 分支走 `0x0805D8B4`。两条选择路径都把最终 officer id
   写入 DBFC 的 local `u16`，随后从 `0x0805DCEE` 进入完全相同的 apply tail。
   count 为 `0` 不走这个快捷分支，而会继续进入手动或自动 selector；其下游
   automatic 分支 `0x0805D8B4(count=0)` 立即返回 `0xFFFF`，`0x0805DCEE`
   apply tail 在 selector 与首个 `0x0805BF08(selected,1)` 之间没有 `0xFFFF`
   守卫，因此该 sentinel 直接进入 apply tail。这已判定为原生错误状态（详见下文
   count==0 小节），不能改写成当前 head、table[0] 或其他 fallback；严格实现
   在真实首写前拒绝。

manual/nondelegated 路径的精确桥接为：

```text
0x0807F5B0(0x081E4B68, 0x081E1A88)
    -> formatted text at 0x0201059C
0x080C7850(local_pair, 0, 0, 0x0E, stack=0x12)
    -> pair raw 00 00 00 00 0E 00 12 00
0x080AF800(0x020106A8, 0x20, 0x10, 0x0201059C,
           stack0=local_pair, stack1=1)
    -> 0x080AF594(0x020106A8, 0x20, 0, 1,
                  stack0=0x11, stack1=0x0201059C,
                  stack2=wrapper_local_pair, stack3=0x12)
0x080473E8()
    -> reload 0x02030000 resource/tile base 0x272; its return is not the selection
```

`0x08040834` 按当前 mode ring 顺序把 active roots 写到 `0x020106A8`，并在末尾写
`0xFFFF`。`0x080AF594` 返回 **表索引**；`0x080AF800` 在索引非 `0xFFFF` 时返回
`*(u16 *)(0x020106A8 + index*2)`，索引为 `0xFFFF` 时才原样返回 `0xFFFF`。
`0x080AF800..0x080AF8AC` 的 SHA-256 是
`56092530b5a712f9fd5a6ffa9d3a6851fb926e4ed124b508925aa980fd0622be`，
全 ROM 有 40 个 direct caller；本分支 call site 是 `0x0805DCBA`。它只含两个 BL：
`0x080AF82A -> 0x080C7850`、`0x080AF86C -> 0x080AF594`。
最小 Unicorn 以候选 `[101,202,303]` 固定索引 `0/1/2 -> 101/202/303`，并固定
`0xFFFF -> 0xFFFF`。

本窗口的取消语义不是“B 返回 `0xFFFF`”。`0x080AF594` 的 flags 为 `0x11`；
`0x080AE4D8 -> 0x080D0FF0` 因而把 `0x0201C770+0x6E` 写成 `0`，
`0x080AE62C` 选择 `0x00F5` 并由 `0x080D11C8` 写到 selector descriptor `+0x10`。
`0x080C609C` 在 `0x080C6202` 读取该 mask，执行 `raw_input & 0x00F5`：B 是
`0x0002`，被清成零并在 `0x080C6464` 继续 input loop；A 是 `0x0001`，在
`0x080C62BC` 接受当前索引。`0x080C609C` 唯一返回 `0xFFFF` 的 B 分支位于
`0x080C62A0`，在这个 mask 下不可达；其他 callback exit 返回当前索引，不返回
`0xFFFF`。脚本输入 `[B,A]` 的有效事件严格为 `[(0,ignored),(1,accept)]`，结果保持
原索引。因此该 DBFC 窗口没有 cancel/no-selection 返回，也没有“取消后改选”分支。

选择阶段的 transient EWRAM 包括候选表 `0x020106A8`、格式化文本
`0x0201059C`、UI object `0x0201C770`、辅助字 `0x0201C7E8`、input work
`0x0201C2C0` 与 result work `0x02022618`。这些是 UI scratch，不是
runtime-A/B、current-city/battle work、init work 或 route-work；进入共同 apply tail
前不写 gameplay battle state，也不调用 RNG。

automatic/delegated 的 `0x0805D8B4..0x0805DAC4` SHA-256 为
   `81ccdea6574d6541e0fa058eb05b666cb4528fda87dc82dfbfd2b7adca1ebbba`；
   唯一 direct caller 是 `0x0805DCE6`。入口为
   `r0=u8 count, r1=const u16 *candidate_ids`，依 `0x08040834` 写表顺序扫描；
   `count=0` 原样返回 `0xFFFF`，不调用任何 lower helper。每名候选的 exact
   `u16` 累加分为：

```text
score = 0x08008A30(candidate)
score += {1:100, 2:50, 3:25}.get(0x080071E0(candidate), 75)
score += 0x08006FC8(candidate)
score += 0x080069D8(candidate)
score += 0x08006C64(candidate) >> 1
score += 0x080CBFB0(0x08006AF4(candidate), 3)
score += 0x08006BAC(candidate) >> 2
if 0x08009120(candidate, 0x08009000(candidate)) != 0:
    score += 75
```

   每次 `+=` 后都按 `u16` 回绕。只有 `score > best_score` 才替换 best，平分
   保留候选表中较早者，全函数不调用 RNG。`0x080071E0` 读 runtime-A
   `+0x10 & 0x0F`，`0x08006FC8` 读 runtime-A `+0x08`；统率/武力先按
   `runtime-B +0x08 & 7` 每档减 `4`、最低 `1`，再计 item bonus。
   `0x08009120` 在 `0x02013500 dword bit 0x10` 非零时恒为零；否则比较双方
   profile `+0x1A` 低字节且候选值必须非零。
4. selected apply 先以 `0x0805BF08(selected,1)` 置 selected direct
   `+0x1A bit 0x20`，再以 `0x0805BF08(outgoing,0)` 清 outgoing 同一位。
   `0x0805BF08..0x0805BF44` 的 SHA-256 为
   `4d0848b5f6cc5e4e618af25bd0049d7532852a8a915c61271d97c7ab34b8f24b`。
5. `0x080BB5F4(0x020221FC,selected)` 保存 selected init entry `+0x0A` active
   halfword；该 body SHA-256 为
   `741ee9da7ffb4a918d9c75a29e56e904391fa07fa41f8ecc3b21c40f3c1a2325`。
   随后 `0x0805AA40(selected)` 把 selected 从 active ring 摘除并重置原 init
   entry；`0x0805A924(selected)` 重新插成 active head，同时通过
   `0x08007B58` 清的是 selected **runtime-B `+0x08 bit 0x0400`**，不是
   runtime-A。
6. `0x0805A924 -> 0x0805A8E0 -> 0x080BB178` 把 selected 写入 22 个 real
   init entries 中第一个 `+0x08 officer == 0` 的槽；没有替换策略。
   `0x080BB178..0x080BB1E4` 的 SHA-256 为
   `b2aee11b2d470a461450d6df397ea39b23ba15a812cbca8c340d1f117304f2ea`。
   它把 sentinel officer 先写零，再调用 `0x080BA194(entry,0)` 重建
   `+0x02 descriptor`、把 `+0x04 aux` 写零。ongoing battle 中
   `0x0200FD20=0`；class-3/unit-0 样本严格得到 `0x0A80`。
7. 保存的 active 非零时调用 `0x080BB660`，否则调用 `0x080BB714`；最终
   sentinel `0x020221FC+0x178` 为 selected。`r1 != 0` 随后调用
   `0x0805DBA4(source_mode,10)`；Python 在 E788 `r2=1` 且进入 DBFC common tail 时
   按此准确时点执行，不与入口 `-3/+2` 或 E2E0 `-2/+1` 前缀合并。

最小 Unicorn 原生评分探针用候选 `[187,16,17]` 固定全部十个 lower helper
参数：officer helper 均收到当前 candidate，除法 helper 收到
`(effective_martial,3)`，same-family helper 收到
`(candidate,0x08009000(candidate))`；三名分数不同时返回 `17`，把后二者改成
相同分数时返回表中较早的 `16`，`count=0` 返回 `0xFFFF` 且 lower-call 数为零。

最小 Unicorn apply 差分使用 outgoing `187`、唯一后继 `16`、mode `3`：最终
head 仍为 `16`，outgoing flags `0x0428 -> 0x0408`，successor flags
`0x0408 -> 0x0428`，successor runtime-B `+0x08 bit 0x0400 -> 0`，原 init
slot 清零，successor 移入第一个空槽并恢复 active `1`；runtime-A、RNG、route-work
均未变化。Python 两-root raw fixture逐项固定相同变化，并确认 outgoing 被追加到
ordinary retired mode、坐标/兵力/readiness 清零，successor 的位置、兵力、
readiness、方向/目标/命中/伤害/接触/地形效果均不改变。

Python 另以 `[inactive_head, active_later]` 固定 count-one 特例：候选表只有
`[active_later]`，但 `0x0805DCEE` 的 selected 是 `inactive_head`；它获得 bit `0x20`，
runtime-B active bit `0x0008` 仍清零，init active 经保存、重建、恢复后仍为 `0`。
这条语义同时覆盖普通 root 摘除后的 DBFC 和 linked replacement 后的 DBFC。

Python 三 active-root raw fixture以原链 `[first,middle,last]` 得到分数
`[96,366,166]`，选择 `middle`，最终 ring 为
`[middle,first,last]`：selected 从原位置摘除后插为 head，其他 root 保持原相对
顺序。只清 selected 的 runtime-B `+0x08 bit 0x0400`，其伤病低三位保留；selected
bit `0x20`、init active 保存/首空槽重建/恢复与 count-one 相同。runtime-A、
`0x02013500`、RNG 和 route-work 均不变。独立三候选同分 fixture 固定选择第一项；
独立 `count=0` selector fixture 固定 `0xFFFF` 和零写。

非空 mode ring 但所有 root 的 `0x0805BD98` active 位均清零（`0x08040834` 返回
count `0`）时，DBFC 的 count==0 下游已判定为**原生错误状态**：

- `0x0805DC66: cmp r0,#1 / 0x0805DC68: beq 0x0805DCEE` 只在 count 恰为 `1`
  时跳到共同 apply tail；count `0` 落入 `0x0805DC70 -> 0x0805C5DC`
  human gate 与 `0x0805DC82 -> 0x0805BE20` delegated gate 之后的
  automatic `0x0805D8B4` 或 manual `0x080AF800` selector。
- automatic 分支 `0x0805D8B4(count=0, table)` 在 `0x0805D8E4: cmp i,count /
  0x0805D8E6: blo` 处因 `0 < 0` 为假直接返回 `0xFFFF`，不调用任何下层 helper。
- `0x0805DCEE` apply tail 在 selector 结果与首个 `0x0805BF08(selected,1)`
  之间没有任何分支/`0xFFFF` 守卫，所以 `0xFFFF` 无条件进入 apply tail。
- `0x0805BF08 -> 0x0805B95C -> 0x0805A68C` 按 `0x020159AC + officer*0x1C`
  无界解析 runtime-B 记录；`0xFFFF` 得到总线地址 `0x021D5990`（`+0x1A` 在
  `0x021D59AA`）。GBA EWRAM 镜像把它别名到物理 `0x020159AA`，即 runtime-B
  表基址减 2，是一次不落在任何有效武将记录（id `1..400`）上的越界写。随后
  `0x0805AA40(0xFFFF)`/`0x0805A924(0xFFFF)` 经 `0x0805BC24` 从该越界记录读出
  垃圾 class，再用它索引 mode-ring head 表，形成级联越界。

因此该状态没有可执行的原生语义，Python 在真实首写前严格拒绝，不代选 current
head、table[0]，也不恢复 active 位。Unicorn 探针已实测确认
`0x0805D8B4(0)` 返回 `0xFFFF` 且零下层调用，`0x0805B95C(0xFFFF,0x20)` 写到
镜像后的 `0x020159AA`。manual/nondelegated 分支的候选表此时只含 sentinel
`0xFFFF`，没有有效 active root 可选，任何解析结果同样进入上述无守卫 apply tail，
故不改变原生错误判定。

manual focused raw fixture 对同一 `[first,middle,last]` 表显式传入索引 `1`，返回
`middle` 并得到 `[middle,first,last]`；索引 `0` 返回 `first` 且 ring 顺序不变。
两者复用上面第 4 至 7 步的共同 apply tail：只清 selected runtime-B `+0x08 bit
0x0400`、置 selected direct bit、清 outgoing direct bit并重建 selected init entry；
selected 的位置、方向、目标、兵力、readiness、命中、伤害、接触和地形效果不变，
runtime-A、battle global、RNG 与 route-work 不变。Python 未收到显式索引、索引越界
或人工传入 `0xFFFF` 时均在 gameplay 首写前失败；不选第一项、不按评分代选，也不把
不可达的 `0xFFFF` 解释成取消。

父链有两种已经区分的结果：

- `0x0805746C` 的首个 ordinary root mark `0` 若 direct bit `0x20` 非零，会执行上述
  count-one 或显式 manual multi-candidate init 重建；`0x08058064` 下一次重新读
  `0x0803FE9C` 得到被选中的 successor。action-end 在 `0x0805746C` 前发生。
- 后续 `0x08057A20` 无城 ordinary root 若 bit `0x20` 为零，`0x0805AA40` 仍把
  后继变成 fresh head，但 `0x0805DBFC` 在 `0x0805BEA8` 后早退；不 action-end、
  不做 pursuit、不推进 RNG，也不重建 successor init entry。focused 三-root
  fixture 固定中间 root 的这条早退与最后 root 的继续执行。

父级在首个 gameplay write 前用 state copy 预演上述 mark `0`/无城深支；同一预检
dynamic root 在 commit 时改变 selector family 时按 live selector 进入已闭合分支，
trial/commit family 序列与输入消费必须一致。非 head direct-bit20 等未闭合形态失败时，
真实 runtime-A/B、city/battle/init/global、
单位、RNG 与 route-work 均保持不变。

##### `0x0805DAC4 -> 0x0805DD80`：linked root 的可见继任者替换

`0x0805DAC4..0x0805DB20` 共 `0x5C` 字节，SHA-256 为
`5873866dce4e1dbe46d4e5bc28d6201750af8bc313b8b000c17ace2cc90b1bc7`。
完整 BL 顺序为：

```text
0x0805DAD4 -> 0x0805C5DC
0x0805DAE6 -> 0x0805BE20
0x0805DAF8 -> 0x080BFE8C
0x0805DB0A -> 0x0805D770
```

全 ROM direct caller 为 `0x08031622`、`0x0805E66A`、`0x0805F0CA`。
入口 `r0=outgoing_root`，返回 `u16 replacement`。若
`0x0805C5DC(root) != 0 && 0x0805BE20(root) == 0`，调用 manual helper
`0x080BFE8C`；否则调用 automatic/delegated helper `0x0805D770`。两条 helper
都先通过 `0x08040BC0` 按 `root -> linked-next` 顺序得到最多三人的组：

- 只有 root 时返回 `0xFFFF`；调用者不得把它替换为自选人选。
- `root + 一名 member` 时直接返回该唯一 member，不调用 RNG，也不弹选择窗口。
- `root + 两名 member` 的 manual/nondelegated 分支格式化 `0x081F92B4` 与
  `0x081E1A88` 到 `0x0201059C`，再调用 `0x080BFAB8(list+1,2,text,0)`。这个特定
  `1x2` widget 的 input mask 为 `0x30C1`：B/Left/Right 被屏蔽为零并重试，A 接受
  当前 index，Up/Down 在两项之间纵向循环；回调 `0x080BD0F1` 对 `0x1000/0x2000`
  事件恒返零，所以取消和 `0xFFFF` 在该调用形态不可达。
- `root + 两名 member` 的 automatic/delegated 分支进入 `0x0805D770`。

`0x0805D770..0x0805D8B4` 共 `0x144` 字节，SHA-256 为
`138f90324474e358cf038e89e0670dc502cf43b6ae55a7342423bf10956b8a3d`；唯一 caller
是 `0x0805DB0A`，完整 BL 顺序为：

```text
0x0805D786 -> 0x08040BC0
0x0805D7E4 -> 0x08006FC8
0x0805D814 -> 0x0805B528
0x0805D852 -> 0x0802C9E0
0x0805D868 -> 0x0806AC84
```

其中 `0x0805B528(officer)=0x080069D8(officer)` 是 effective leadership。设两名
候选依原链顺序为 `first/second`：

```text
loyalty_gap = abs(loyalty(first) - loyalty(second))

if loyalty_gap <= 9 and min(loyalty(first), loyalty(second)) > 79:
    score = effective_leadership
else:
    score = loyalty

selected = second if score(second) > score(first) else first
```

比较只在严格大于时替换当前 best，所以分数相等保留 first。该 helper 不调用 RNG。
focused fixture 以忠诚 `90/90`、effective leadership `10/80` 固定选择第二名；独立
零候选 fixture 固定返回 `0xFFFF`，并确认 runtime-A/B、current city/battle work、
init、global、RNG 与 route-work 全部不变。

`0x080BFE8C..0x080BFF08` 共 `0x7C` 字节，SHA-256 为
`a8b22fbb126afed009124983cd64f4a6f2bb50fc7ab4d14d99acf9e20cc0328e`；唯一 caller
为 `0x0805DAF8`，三个 BL 为 `0x080BFEA0 -> 0x08040BC0`、
`0x080BFED6 -> 0x0807F5B0`、`0x080BFEE6 -> 0x080BFAB8`。它只在双候选时进入
widget；唯一候选仍直接返回，因此“玩家侧”不等于必定需要 UI。

manual 双候选的下层证据如下：

- `0x080BFAB8..0x080BFE8C` 共 `0x3D4` 字节，SHA-256 为
  `c07cfdf973690aeec0e99d179056bcc82d066cb4a8a3dda633fc6f453fbf66de`；全 ROM direct
  caller 为 `0x0802B0E6/0x0802B232/0x08031DFA/0x080BFEE6`。它在
  `0x080BFE3A` 调 `0x080BFF08`，尾部 `0x080BFE44..0x080BFE78` 将返回 index
  映射成 `officer_list[index]`；generic `index==0xFFFF` 分支虽存在，但不代表本调用
  可取消。
- `0x080BFF08..0x080C07D0` 共 `0x8C8` 字节，SHA-256 为
  `927aedeed3e59e2ca2b7a96ac2815b223a5f8978fd88949a92d0a11afef1ee45`；全 ROM direct
  caller 为 `0x0804D080/0x0804E4BA/0x08050594/0x080552E4/0x080582FC/`
  `0x080BF8EE/0x080BFE3A`。`0x080BFE8C` 传入的最后参数为零，故 chooser
  `+0x3C=0`；`0x080BFF08` 的 `+0x3C & 4` 分支选择 literal `0x30C1`，再由
  `0x080C075A -> 0x080C5E80` 写 descriptor `+0x10`，最终
  `0x080C609C -> 0x080D1804` 读取该 mask。
- callback body `0x080BD0F0..0x080BD250` 共 `0x160` 字节，SHA-256 为
  `07588e49972dd76a16b1224595a9b0ce4116283e839d51f765ee1c75c1e29a91`；它以 odd
  Thumb pointer `0x080BD0F1` 安装而非 BL 直调，末尾 `0x080BD244` 恒返 `0`。
  通用输入执行器的 raw `0x14`-byte descriptor probe 固定
  `[B,A] -> index 0`、`[B,Down,A] -> index 1`；两条均没有 cancel 结果。

因此 Python 只接受显式原生 index `0/1`，分别映射原 linked 顺序的第一/第二 member；
缺少 index、人工 `0xFFFF` 或越界值在任何 gameplay 写入前失败。selector 阶段只产生
原生 UI scratch，不写 runtime-A/B、current city/battle work、battle global、RNG 或
route-work。`0x0805E618` 不比较 sentinel，而是在 `0x0805E66A` 取得返回值后于
`0x0805E682` 直接以 `r0=outgoing_root,r1=replacement,r2=上层控制参数` 调
`0x0805DD80`；本特定双候选分支的 `r1` 不可能是 `0xFFFF`。

`0x0805DD80..0x0805E074` 共 `0x2F4` 字节，SHA-256 为
`976d5d9df06f57c6129bce3606ce4c520cfcfe90a0d482c39aaa6105c6588b9f`。全 ROM
direct caller 为 `0x08031636`、`0x0805E49A`、`0x0805E682`、`0x0805EFAA`、
`0x0805F0DE`。`0x0805E618` 的桥接参数是 `r0=outgoing_root`、
`r1=0x0805DAC4 返回的 replacement`、`r2=上层第二控制参数`；当前严格边界为
`r2=0`。完整 45 个 BL 依执行顺序为：

```text
DDB2 AB40  DDC8 AB40  DDEA AB64  DDFC AB64  DE0C AB64  DE22 AC1C
DE3C A6DC  DE4C AB64  DE5E A6DC  DE6E A738  DE7E A75C  DE8A A7C4
DE9A ACF8  DEA4 AD1C  DEB4 AEE8  DEBE AF0C  DECE AF48  DED8 AF6C
DEE8 B044  DEF2 B070  DF02 B820  DF0C B7DC  DF1A BDD0  DF24 C0DC
DF3A C08C  DF44 C15C  DF5A C10C  DF64 BE20  DF7A BE58  DF84 C290
DF9A C21C  DFA4 C3F0  DFBA C37C  DFC4 C340  DFDA C2CC  DFE6 AD1C
DFF2 AF0C  DFFE AF6C  E008 AA40  E014 A924  E022 AB64  E030 3E078
E038 D0B78  E04C 35E90  E062 DBFC
```

这里的短地址均补 `0x0805`，`3E078/35E90/D0B78` 分别为
`0x0803E078/0x08035E90/0x080D0B78`。持久转换顺序如下：

1. replacement 先从 outgoing 的 linked 链摘除。若还有另一名 member，则其
   `+0x10 linked-root` 改为 replacement，replacement 的 `+0x0E` 指向该 remaining
   member；outgoing 的 `+0x0E` 写 `0xFFFF`。replacement 与 remaining member 的
   runtime-B `+0x08 bit 0x0400` 都清零。
2. outgoing 的 `XY/+0x12 troops/+0x14/+0x15/+0x16 readiness/+0x18` 复制到
   replacement；replacement 自己的 `+0x17` 保留。`0x0805BDD0(selected,1)` 保证
   direct/root bit `0x0008`；outgoing 已置的 action-ended `0x0080`、delegated
   `0x0010`、supply `0x0040`、`0x0800/0x1000/0x2000` 只按置位方向 OR 到
   replacement，不清其原位。该 linked 分支不会立即调用 `0x0805E2E0`，所以 food
   保持原值；供粮责任随 bit 转到 replacement。
3. outgoing 的 troops、`+0x14/+0x15` 在 `0x0805DD80` 内先清零。
   `0x0805AA40(outgoing)` 从 active mode ring 摘除并重置其 init entry，随后
   `0x0805A924(replacement)` 把 replacement 插回同 mode ring，并通过
   `0x080BB178` 写入第一个空 init 槽；该新 entry 的 active halfword 为 `0`。
   `0x0805A924..0x0805AA40` 共 `0x11C` 字节，SHA-256 为
   `14012d1204cf4a73a3da374fc8ea3c01d483c4f248bd464beaf58a8d67a1348e`。
   它在 `0x0805A958` 读取当前 head：空 ring 直接建立 head；非空 ring 先以
   `0x0805A996 -> 0x08009040(replacement)` 和
   `0x0805A9A8 -> 0x0805BEA8(replacement)` 判定。replacement 是所属势力首将或
   已有 direct bit `0x20` 时，在 `0x0805A9C4 -> 0x0803FED0` 写成新 head，并把旧
   head 接到 replacement `+0x0C`；两者都不成立时，`0x0805A9EE -> 0x0805A890`
   逐项走到原链尾，再把 replacement 追加到尾部。因此普通 hidden replacement
   **不会默认抢占既有同 mode successor 的链首**。
4. `0x0805AB64(outgoing,0xFFFF)` 清 outgoing linked-next；
   `0x0803E078(replacement,1)` 把原格 occupancy 从 outgoing 改为 replacement。
   `0x080D0B78(0x020223D8) != 0` 时另调用 `0x08035E90(replacement)` 做 visual
   更新；当前严格 probe 的 cursor object 为零，不能把该 presenter side effect
   写成 gameplay fallback。
5. `*(u16*)0x0200FDD8 == 0` 时调用 `0x0805DBFC(outgoing,r2)`。其输入 ring 已是
   上一步的完整顺序：普通 replacement 位于所有既有 successor 之后；势力首将或
   预先带 bit `0x20` 的 replacement 位于最前。replacement 已由 `0x0805BDD0`
   置 active bit `0x0008`，所以本 linked 分支的 active candidate 表不可能为空。
   outgoing direct bit `0x20` 为零时 DBFC 早退，链顺序保持不变；非零时：

   - active count 恰为 `1`，沿用 `0x0805DC66` 特例，selected 是当前链首而不是
     候选表第 0 项。因此 `[inactive_successor,replacement(active)]` 会把 bit `0x20`
     转给 `inactive_successor`；它仍不 active，init active 也恢复为 `0`。
   - active count 大于 `1` 时，manual/nondelegated 以现有 successor 在前、普通
     replacement 在后的候选表顺序消费显式 `0x080AF594 index`；
     automatic/delegated 以同一顺序进入 `0x0805D8B4` 评分。
   - selected 可以是既有 successor 或 replacement。共同 tail 先置 selected bit
     `0x20`、清 outgoing bit `0x20`，保存 selected init active，再以
     `0x0805AA40 -> 0x0805A924` 把 selected 重插为 head，最后恢复原 active 值。
     未选单位保持相对顺序；若 selected 是 replacement，保存值为初次插入时的 `0`。

   `0x0200FDD8` 门控已闭合。`0x0805E050` 从 literal pool `0x0805E07C`
   读取该 u16；零值沿 `0x0805E058..0x0805E062` 调 `0x0805DBFC`，任意非零值由
   `0x0805E056` 直接跳到 `0x0805E066`。`0x0805DD80` 本身不写回该全局。

   对 `0x0805D000..0x0805F300` 的全部 Thumb literal-load 扫描只找到五个代码引用：

   | 指令 | literal pool | 作用 |
   |---|---|---|
   | `0x0805E050` | `0x0805E07C` | `0x0805DD80` 读取并门控 `0x0805DBFC` |
   | `0x0805E41E` | `0x0805E47C` | `0x0805E3FC` 写 `1` |
   | `0x0805E594` | `0x0805E5A8` | `0x0805E3FC` 写 `0` |
   | `0x0805EF2A` | `0x0805EFB0` | `0x0805EF18` 写 `1` |
   | `0x0805F030` | `0x0805F044` | `0x0805EF18` 写 `0` |

   两个写入者都把它当 caller-owned 瞬时作用域，而不是供粮位或持久 battle state：

   - `0x0805E3FC` 在 `0x0805E41E..0x0805E422` 写 `1`，其 linked replacement
     子支于 `0x0805E49A` 调 `0x0805DD80`，最后在 `0x0805E594..0x0805E598`
     写 `0`；它只有 `0x0805E7F6` 一个 direct caller。
   - `0x0805EF18` 在 `0x0805EF2A..0x0805EF2E` 写 `1`，于 `0x0805EFAA`
     调 `0x0805DD80`，最后在 `0x0805F030..0x0805F034` 写 `0`；它只有
     `0x0805F1F2` 一个 direct caller。`0x0805F198` 先以 `0x08009040(actor)`
     判定势力首将，再选择 `0x0805EF18` 或 sibling `0x0805F0EC`。

   普通 `0x0805E788 -> 0x0805E6D0` direct call 位于 `0x0805E80E`；该 sibling
   路径自身不设置 FDD8，两个已知 owner 也不调用 `0x0805E6D0`。因此不能声称正常
   `0x0805E788` ordinary 路径自然产生 FDD8 非零；但预置 raw 全局后直接进入
   `0x0805E6D0 -> 0x0805DD80` 的函数语义仍由 ROM 明确定义。Python 以显式
   `replacement_scope_0200fdd8_u16` 输入表达这个 caller-owned raw，不把它持久化到
   `GameState`，也不添加猜测性默认分支。

   FDD8 非零时，`0x0805DD80` 在 replacement 摘链、字段复制、`0x0805AA40 ->
   0x0805A924` 初次插入、occupancy 替换和 inactive init entry 建立后跳过整个
   `0x0805DBFC`。因此不调用 `0x08040834`，不打开 manual/automatic selector，
   不进入 `0x0805DCEE`，也不执行 DBFC 的第二次 init 重建；mode ring 严格保持
   初次 `0x0805A924` 的 append/prepend 顺序。outgoing bit `0x20` 在 DD80 内不转移，
   replacement 与既有 successor 都不会凭空获得该位；若外层继续走
   `0x0805E080(outgoing,destination)`，outgoing 最终退场 flags 覆盖会消去原 bit，
   但没有 bit 接收者。FDD8 自身在 DD80 前后不变，由外层 owner 清零。
6. 返回 `0x0805E6D0` 后，`0x0805E080(outgoing,destination_mode)` 才把 outgoing
   追加到 retired ring：XY 写 `FF/FF`，兵力、`+0x14/+0x15/+0x16` 为零，
   `+0x17/+0x18` 保留，最终 flags 为
   `((source_mode+1)<<8)|0x0080`。由于 occupancy 已经是 replacement，
   outgoing 的清格条件不再命中。

原生 Unicorn direct probe 使用 `187 -> 16 -> 17`，显式选择第二 member `17`：
replacement 最终为 `17 -> 16 -> FFFF`，位置、兵力 `1234`、`+0x14/+0x15`
`61/72`、readiness `9` 与 `+0x18=94` 来自 outgoing，`+0x17=33` 保留自身值；
occupancy 从 `187` 改为 `17`，init entry officer 为 `17`、descriptor 为 `0x0A80`、
active 为 `0`。最小 Unicorn 控制窗直接执行 `0x0805E050..0x0805E066`：
`FDD8=0` 恰调用一次 `0x0805DBFC`，`FDD8=1` 与 `0x1234` 均调用零次，三者都不改写
FDD8。完整 `0x0805E6D0` raw probe 中，FDD8 非零时不转 bit `0x20`，但 outgoing
仍由后续 `0x0805E080` 进入 retired mode；FDD8 改为零后 outgoing 的 bit `0x20`
在 DBFC 内清零并转给选中 root。

同一原生 direct probe 加入既有同 mode successor `17`、replacement `16` 后固定：

- outgoing bit `0x20` 清零、successor active 时，初次 `0x0805A924` 结果为
  `17 -> 16 -> FFFF`，head 为 `17`，DBFC 不扫描候选表；
- outgoing bit `0x20` 非零、successor inactive 时，候选表只有 replacement `16`，
  但 `0x0805DC66` 后 bit `0x20` 的接收者和最终 head 都是当前 head `17`；
- outgoing bit `0x20` 非零、successor active 时，候选表顺序为
  `[17,16]`，再按 DBFC 的手动或自动分支选择并进入同一 apply tail。

focused raw fixture 进一步把 inactive successor 的 init active 与 runtime-B active
同时设为零，确认重建后两者仍为零；另以两个既有 active successor 固定候选顺序
`[successor1,successor2,replacement]`，覆盖 automatic 评分、manual index `0`
选择既有 successor、manual index `2` 选择 replacement，以及缺失/`0xFFFF`/越界
index 的全状态零写失败。fixture 预先给两个既有 successor 的 runtime-B `+0x08`
置 bit `0x0400`，确认共同 `0x0805A924` 只清 selected，未选 successor 保持原位。
replacement 是所属势力首将时的独立 fixture 固定 `[replacement,successor]` 前插分支。

Python 严格 apply 接受 direct caller 已证明的 `(r2,r3)` 组合、非势力首将
self-root、一或两名隐藏 member、所有既有同 mode successor 都是可见且
raw/object/unit 镜像一致的
self-root、hidden member 没有 real init entry、显式 FDD8 raw 位于 `0..0xFFFF`。
supply bit `0x0040` 可清零或置位；置位时必须只转给 selected replacement 且 food
零写。FDD8 零值按原生进入 DBFC，任意非零值按原生跳过；
manual/nondelegated 的两名 linked member 必须提供显式原生
`0x080BFF08 index 0/1`；DBFC 有多个 active candidate 时还必须提供独立的
`0x080AF594` 候选表 index，不得默认选择。
成功 fixture 固定 active/retired head、linked root/next、runtime-B 全字段、唯一可见
`BattleUnit` 的 commander 替换、occupancy、唯一 inactive init entry 和 descriptor；
runtime-A、`0x02013500`、伤害/命中/接触/目标、地形效果、RNG 与 route-work 均无写入。
无 linked 候选及缺失/非法 manual index 都不会获得 Python 自创 replacement；focused
apply 另固定手动选择第二 member 后进入同一 `0x0805DD80` tail，转换结果与同一
member 的 automatic 选择一致。既有 successor 的 mode-next、flags 与 init active，
replacement/remaining linked member、occupancy、retired ring、runtime-B changed offsets
及最终 fresh head 都在 focused 差分中逐项固定；runtime-A、battle global、
伤害/命中/接触/目标、地形效果、RNG 与 route-work 不变。

本路径要区分两套 current-city work 链头；二者不是同一数组：

- `0x0803FE9C(mode)` 读取 `0x0200F3EC + mode*2`，即 active mode ring
  `+0x00..+0x0A`。
- `0x0803FF10(mode)` 读取 `0x0200F3EC + 0x1E + mode*2`，即退场/被击破链头。
- active ring 只含每组的可见 root；member 仅通过 root 的 runtime-B `+0x0E`
  相连，初始 runtime-B `+0x0C` 为 `0xFFFF`。

持久状态转换按 member-first、root-last 发生：

1. 每个 member 由 `0x0805E6D0 -> 0x0805AC1C` 从 linked 链摘除，经
   `0x0805E080(member, destination_mode)` 改 mode，再由 `0x0805CF0C` 清理单位。
   member 被追加到退场链尾，readiness 保留；坐标写 `0xFF/0xFF`、兵力和
   runtime-B `+0x14/+0x15` 写零、linked-root 改为自己、linked-next 写
   `0xFFFF`，`+0x08 bit 0x0400` 清零。`+0x17/+0x18` 保留。
2. root 的 `0x0805E3FC` 先以 `0x0805BC24(root)` 取得 source mode，并经
   `0x0805DBA4(source_mode, 10)` 扫 active ring；每个 runtime-B flags
   `bit 0x0008` 的 active root 都由 `0x0805AFA8` 对 `+0x15` 做饱和减 `10`。
   root 兵力非零时走 `0x0805E480`；兵力为零且 `r3=0` 时走
   `0x0805E4E4 -> 0x0805E2E0`。无城 `(0,0)` 边界中，两条分支都在无 linked
   replacement 时执行同一供粮转移，并形成相同的其余持久退场状态；统一 E788
   入口另覆盖 `r2=1` 的 outer/inner B15 前缀和 `r3=1` 的 troop merge。供粮位清零/
   置位、零/正兵力均有独立 raw fixture。
3. `0x0805AA40` 从 active ring 通用摘除 root，并通过
   `0x080BB1E4(root, *(u16*)0x0201CE48)` 重置 battle-init entry；
   `0x0805E080(root, destination_mode)` 改 mode，`0x0805CF0C` 执行同类单位清理，
   但 root 的 `+0x16` 也写零且 readiness 清零。
4. `0x0805C71C` 维护退场链：member 按原 linked 顺序追加到已有链尾；root
   因为是所属势力首将而在最后插到链头。若原链为 `20 -> 21`、组为
   `root -> m1 -> m2`，最终严格为 `root -> 20 -> 21 -> m1 -> m2`。
5. battle-init work 基址为 `0x020221FC`，`0x02022374` 只是其 `+0x178`
   sentinel，不是独立 battle global。`0x0805AA40 -> 0x080BB1E4 ->
   0x080BAF1C -> 0x080BA3E8` 在 `0x080BA404` 写入 `sentinel=root`；22 个真实
   entry 中命中 root 时清 `+0x02/+0x04/+0x08/+0x0A/+0x0C`，保留
   `+0x00/+0x0E`。
6. 当 `*(u16*)0x0201CE70 == 1` 且 actor 当前坐标的 occupancy 仍等于 actor，
   `0x0805CF0C` 把该 occupancy 写成 `0xFFFF`；scene flag 不等于 `1` 时原格保持。
7. `0x0803EDE0(side, 1)` 对 battle work `0x0200F450+0x08` 置完成位：side 0
   为 bit `0x0001`，side 1 为 bit `0x0002`。`0x0803EDE0` 在
   `0x0803EDFC/0x0803EE00` 明确把非零 side 映射为 `2`、零 side 映射为 `1`，
   再于 `0x0803EE12..0x0803EE26` OR 入该字节。本路径不改变 runtime-A、
   `0x02013500`、route-work 或 RNG 状态；`0x0200FDD8` 只出现 `1 -> 0` 的瞬时值。

关键 ROM body SHA-256：

| 区间 | SHA-256 |
|---|---|
| `0x08057A20..0x08057AA8` | `c5c4217c368087d4274edcead35aebdb9ef7b65c53bdf6889c2ebded5a52b2f3` |
| `0x0805E788..0x0805E820` | `48bd88f1a330a1cf32d8dd41e3d42d593b4e5504b6d57633eda13dc579b6bc89` |
| `0x0805E2E0..0x0805E3FC` | `4cdc7fb01e3de269dde351f32f4386470ec89c7544d0b6a6dac5d7959d73e63e` |
| `0x0805E3FC..0x0805E5AC` | `528c9a8b0a2e0638144f89bead9ebecbb6e9a9a0f166001fea5629b0c6447f55` |
| `0x0805E5AC..0x0805E618` | `0c6feef3a6c27a90f1d7cc3bd6da27fc2b06b51e1e21a9b79ddb064e9fd88731` |
| `0x0805E618..0x0805E6D0` | `2568ea818536c355db4962b22249331014c37cab7cf5a2eaa8da9a97f6586cdc` |
| `0x0805E6D0..0x0805E788` | `ace6aa64a64da57ac2c77172c7ced9cbbffbe4e8842ecf9c74c5f9585c276986` |
| `0x0805CF0C..0x0805D044` | `da99143579d8c835ca737f5de116cc14177ebfc297b521f81c2d05095e29835d` |
| `0x0805C71C..0x0805C7F0` | `363ed48d2d32b52b8c51d9c33f2d982b463b5a2daae453a0db003bd8cd5ad798` |
| `0x0805AA40..0x0805AB40` | `99703ea3823d781e97dd638b68b09a3a2d7be6fb802dc3cba6e4da2c78772071` |
| `0x0805A924..0x0805AA40` | `14012d1204cf4a73a3da374fc8ea3c01d483c4f248bd464beaf58a8d67a1348e` |
| `0x0805AC1C..0x0805ACF8` | `09adea92e4120e6f0f1f66f3cd3c5cd60414df783b843d4f174ef62468ecdf1d` |
| `0x080BB1E4..0x080BB24C` | `a8b5b4efe75336d1f2c8156ba46a52b1ac333f998c43311c4eb40001973baba9` |
| `0x0805DBFC..0x0805DD7C` | `5726584c5357939fc8711e5334af2e5376bda436df0919f0592320ac359ad894` |
| `0x0805D8B4..0x0805DAC4` | `81ccdea6574d6541e0fa058eb05b666cb4528fda87dc82dfbfd2b7adca1ebbba` |
| `0x0805D770..0x0805D8B4` | `138f90324474e358cf038e89e0670dc502cf43b6ae55a7342423bf10956b8a3d` |
| `0x0805DAC4..0x0805DB20` | `5873866dce4e1dbe46d4e5bc28d6201750af8bc313b8b000c17ace2cc90b1bc7` |
| `0x0805DD80..0x0805E074` | `976d5d9df06f57c6129bce3606ce4c520cfcfe90a0d482c39aaa6105c6588b9f` |
| `0x0802AFBC..0x0802B3B8` | `d420184f4e7088f72b9f568364b84463dc48151ad54b0cdbe2e04e83871d71b0` |
| `0x0802B360..0x0802B3B8` | `f015bd88ec06ee045b34db0949c85479d83551bc2fdedb6d9577ce9e7e0faa6b` |
| `0x08046C14..0x08046C5C` | `c294ddbcaf93b17a4514c0852ff5b29e37149b6d96a6300e7a9c72423a9bd101` |
| `0x08007C64..0x08007C90` | `a214902d6a3a59c1df59523f80db9e73583c8ab82490878be7facc0c8040afb9` |
| `0x0805FB58..0x0805FBB8` | `f615b33147212f086244902dace445f5b1bdd331b9d27445b228964c029ca16b` |
| `0x0805EED8..0x0805EF18` | `2a345b932e6a82bcfd2c02f30ca843635784782520ec526b5215105f0fd345d0` |
| `0x0805EF18..0x0805F048` | `98150d89bc9e8c2d9dfe36ebe59a5c2dd66aa01e15d22e9116167b216d07939c` |
| `0x0805F048..0x0805F0A8` | `1b84e3e0f273452b259131fc8ac8cc65316f7eab2fdbcc28ff5df4ae5595131b` |
| `0x0805F0A8..0x0805F0EC` | `dc7290d2e69f8a2ae3610891760b2cd1ad5997ed53bb48827db5913f69f4f292` |
| `0x0805F0EC..0x0805F198` | `68d1ded4216ba64a22323061c98029e4ea772dc27f6cce576087b44651cd7a28` |
| `0x0805F198..0x0805F20E` | `2af3c6df3cc9ac73e8f865cff8b9259cd1de9b41b6660b64e97e67500fbad673` |
| `0x080BFE8C..0x080BFF08` | `a8b22fbb126afed009124983cd64f4a6f2bb50fc7ab4d14d99acf9e20cc0328e` |
| `0x080BFAB8..0x080BFE8C` | `c07cfdf973690aeec0e99d179056bcc82d066cb4a8a3dda633fc6f453fbf66de` |
| `0x080BFF08..0x080C07D0` | `927aedeed3e59e2ca2b7a96ac2815b223a5f8978fd88949a92d0a11afef1ee45` |
| `0x080BD0F0..0x080BD250` | `07588e49972dd76a16b1224595a9b0ce4116283e839d51f765ee1c75c1e29a91` |
| `0x0805BF08..0x0805BF44` | `4d0848b5f6cc5e4e618af25bd0049d7532852a8a915c61271d97c7ab34b8f24b` |
| `0x080BB178..0x080BB1E4` | `b2aee11b2d470a461450d6df397ea39b23ba15a812cbca8c340d1f117304f2ea` |
| `0x080BB5F4..0x080BB660` | `741ee9da7ffb4a918d9c75a29e56e904391fa07fa41f8ecc3b21c40f3c1a2325` |

Python 由通用 `_battle_no_city_group_exit_apply_08057a20()` 对 live root 执行
`0x08009040` 分派；force-head 子支复用
`gba_battle_force_head_no_city_group_exit_08057a20()`，ordinary 子支严格按 linked
member-first、root-last 调用既有 `0x0805E6D0/0x0805E5AC/0x0805E618` apply。两支都在
任何真实写入前验证 raw/object/BattleUnit 镜像、linked/active/retired 链、mode、scene
flag 与 side-local food raw；ordinary group 还在 state copy 上预演完整成员顺序。
循环、重叠、缺失镜像或其余未闭合形态均硬失败且零部分写入；bit `0x0040` 本身不再是
拒绝条件。
`battle_gameplay_audit.py` 的 focused fixture 覆盖 mode 0/3、单 root、一个/两个
member、active 链头/中段、既有退场链、scene flag 两值、init entry reset、
其他 active root `+0x15: 0x32 -> 0x28`，并逐项断言 runtime-A、全局、RNG 与
route-work 无变化。`0x0805815C` 中 class `1/2/3/4/5` 无城入口、人工选城/取消及
bit `0x20` 非零时的当前 mode、自动/委任或人控非委任同侧 support、result-byte 父链
已经接入；
`0x08058E28/0x08058330/0x0805899C/0x08058D70/0x080585C0/0x08058BAC`
声明范围也已接入。dynamic→single/tag-`0x0A`/no-city mixed successor 也已接入。
`0x0805E788` direct-caller 参数矩阵、outer `-3/+2`、E2E0 inner `-2/+1`、
`r3=1` troop merge、ordinary/force/member 下层和通常/突撃/一斉/弩射/火矢/発石/
誤撃/落石的击破调用均已接入；高层决斗结果桥也已按显式原生 `0x08046C14` 胜者，
严格分流到 draw、普通 E788 `(1,1)` 或 category-7 alternate 链。普通 self-root
direct-bit20 的稳定行动态可达性与同一 saved-next root 的 live selector-family 漂移均
已在声明范围内闭合；完整战场 COM 仍开放，不能把本局部闭合表述为战争整体完成。
零 active candidate 下游已判定为原生
错误状态（见 DBFC count==0 小节），严格实现在真实首写前拒绝。

---

本文其余未恢复 public label 的局部节点，均已在对应章节以内以“工程别名”形式标明。

---

## 2026-03-18 addendum: exact battle ROM-backed resource loader now live

This addendum records the exact battle pieces that are now implemented from the
GBA ROM instead of Python-side procedural shells.

### Exact resource family now recovered and wired

- `0x08034DB0(dst, offset)`
  - exact decompression wrapper over the battle resource blob at `0x084BA43D`
  - now exposed in live code through `gba_battle_rom.decompress_battle_resource_exact()`
- `0x080474BC()`
  - exact battle-template selector
  - naval: index `4/5`
  - non-naval: prelude `0x1E`, then selected template `0x1C/0x1D`
- `0x08047140()`
  - exact terrain-grid loader
  - live outputs:
    - `0x0200F960` raw layer
    - `0x0200F648` low layer
    - `0x0200F884` high layer
- `0x08033038(kind)`
  - exact weather/wind lock-expiry helper
  - `kind == 0` -> weather lock counter / bit `0x0040`
  - `kind != 0` -> wind lock counter / bit `0x0080`

### Exact constants now fixed in code

- terrain cost table `0x081E3648`
  - `(0x00FF, 3, 4, 4, 5, 5, 3, 5, 7, 3, 3, 5, 0x00FF, 0x00FF, 0x00FF, 4)`
- fixed deployment template `0x081E3780`
  - current ROM payload = 220 little-endian halfwords / 440 bytes
  - nonzero halfwords mark bottom-row odd columns `(1,10)..(19,10)`
- non-naval mirror/template table `0x081E3E9C`
  - halfwords: `0x00D7, 0x0040, 0x00D8, 0x0057, 0x002D, 0x0020`
- exact battle resource offsets from `0x0827E138`
  - index `4  -> 0x4BD1`
  - index `5  -> 0x4E1C`
  - index `0x1C -> 0x9703`
  - index `0x1D -> 0x9B7F`
  - index `0x1E -> 0x9FE5`
  - index `0x1F -> 0xA372`

### Live Python battle path changes

- battle no longer builds a procedural field map in the live path
- `BattleState` now holds the exact selected template payload and the exact
  `raw/low/high` terrain layers
- per-turn environment drift now runs through the traced weather/wind helpers
  instead of the old ad-hoc `30%` random shell
- battle-entry initial environment seeding now records and applies the
  `0x0804D1D4` weather clear/preserve branch: unless `0x02013500 bit 0x20` is
  set, current-city-work weather byte `0x0200F3EC[0x0D]` and weather/wind lock
  bits are cleared; when the bit is set, the weather byte and lock bit are
  preserved. `battle_gameplay_audit.py` covers both branches.
- movement reachability now consumes the exact terrain-cost table over the exact
  low-layer grid instead of hex-distance-only scanning
- initial live unit deployment mirrors `0x08047FCC -> 0x08047F40`:
  `0x08047A58` fixed selector, `0x08047CD4` weighted selector,
  `0x08047EA8` random selector, `0x08047990` grid builder,
  `0x0803DAFC/0x0803DCB4` placement predicates, `0x0802D028`
  distance scoring, and `0x08047770` runtime-B XY write. The fixed template is
  read as 220 halfwords / 440 bytes from `0x081E3780`; city lane terrain uses
  the raw static city `+0x0C..+0x11` slots exposed as `City.static_neighbor_slots`.
  `0x0804822C/0x08049100` deployment bias is initialized with ROM default `1`
  and applies the traced troop, unit-type, food, city-metric, and battle-work
  gates before calling `0x08047F40`.
- 原生候选为空、gate 失败或 command 明确返回失败时按 ladder 继续并最终进入 wait；
  缺失 raw、非法返回类型或 Python 边界异常直接向上抛出，既不执行自造 move/attack，
  也不转换成 wait
- `0x08023050` battle-strategy scratch refresh records the live `0x0200EFB0`
  ratio, side counts, pressure bytes, selected-unit share, and weaker-side
  selector fields before each COM unit strategy run. The current mode-ring input
  is sourced from runtime-B `0x0805A890` mode-next chains, with `0x08040834`
  collector traces recorded in the scratch payload.
- battle-scene COM actions now route through `0x08022FA8` and the five
  `_LAST_WAIT_CHANCE` ladders. The live path records the selected ladder address
  and the wrapper address for `0x08027960`, `0x080266E8`, `0x0802709C`,
  `0x08026A84`, `0x080267EC`, `0x08026944`, `0x08026EC4`, `0x0802542C`,
  `0x08026BA0`, and `0x08027B3C`.
- `0x08026BA0` 的 move-and-contact 主体、`0x08023B54` 共用 argmax、
  `0x080248E4/0x08024A5C/0x08024ACC` 三个 selector、siege-aware
  `0x0802CB60`、`0x08025BC0 -> 0x08030F44` route/apply 桥已经进入可执行路径。
  候选严格沿 `0x020106A8` 预构造顺序，严格大于更新、同分保留首项、零分不选；
  根调度只接受 scratch `0x0200EFBE`，不再寻找最近敌军。focused raw diff 固定
  runtime-B `+0x0A/+0x0B/+0x16/+0x1A` 写入、runtime-A/global 不变与 route-work
  保留；friend-side `0x08026EC4` 双角色 wrapper 也已接入，ROM-anchored battle
  gameplay 当前为 `116/116`。escape `0x08025F30` 也已执行原生
  `0x08023A4C -> 0x0200EFD0 -> 0x080259EC -> 0x08030F44` 链，不再使用压力目标
  距离或 readiness refresh。current-cell `0x080260CC` 也已执行原生 calm/wind row、
  六项完整扫描、入口 readiness 返回、二次投影、`0x08030F44` 和失败后的
  `0x08026944(0)`。shared wrapper 的 flag-1 也已按
  `0x080248E4 -> 一斉 gate/helper/rebuild -> siege -> 0x08025BC0 -> 0x08028CF0`
  原生分流接入；无目标/siege 零写，移动、普通攻击和一斉分别由既有下层拥有
  route、damage、action-end 与 RNG，wrapper 不增加 fallback 或 cleanup。
  自动突击 `0x080267EC -> 0x08024934 -> 0x08023D2C` 也已进入同一路径：
  scorer 使用 exact `0x08071278` clamp 与 head `3/2`，picker 沿既有候选表做
  strict-first argmax，wrapper 按 `EFB8`、move-context、`12*trait` chance、
  `EFC8`、cell-effect、`EFB6/EFB7/F450` 顺序短路，成功后只把
  `FA3C/candidate` 桥接给 `0x0802975C`。玩家手动突击要求显式目标，不复用 COM
  scorer 或生成默认目标。ROM-anchored battle gameplay 当前为 `116/116`。五个
  precontact movement wrapper 及 selector 已接入 `0x08026BA0`，其 route-work、tie/RNG、
  terrain/occupancy/special-map/no-path 与 `0x08030F44` ownership 见本章对应地址节。
- 战场 COM 仍未整体闭合：通用 reachable-cell/route-work 的其余生命周期、撤退、
  HCOM outer tail、决战 continuation 和上层结束语义仍开放。无约束双单位
  TOP/TOP Q09 的零攻击已由 `0x08025BC0` 原生敌邻接数最小化解释：守方从 `(3,2)`
  移到 `(4,2)` 后，后续由 `0x08027B3C` 待机；这不是 friend wrapper 或缺失攻击
  fallback。验证夹具现在显式物化 `0x0803E8EC` bitmap，并同步写入 exact current-city
  work `0x0200F3EC + 0x46..+0x61`，阻断守方五个空邻格并保留唯一敌占接触格，迫使
  selector 原生返回 `0xFF` 后进入既有攻击尾。当前命令用例
  `11/11`、scene actions `30`、attacks `1`、moves `1`、expected `6/6`，manifest
  `23f2984010de6c931b6a36be1858cfd973e868a282230835b655eb8c7e55ccc9`。
- `0x08022FA8` 的 post-precheck dispatch 已按 runtime-B battle class、
  current-work mode side 和 `selected == 0x0200EFBC` 三项精确分流；不再用
  linked-root identity 猜 TOP/ZAKO。root/五条 ladder 的完整 body、BL 与 direct
  caller 已锁定，focused fixture 覆盖三颗 precheck 短路、五类分流、无目标仍进 root、
  异常不执行 action-end，以及 `0x08027B3C` 修门/不修门两条 readiness raw 写回。
- root precheck coverage now includes `0x08022B60 -> 0x08024ACC -> 0x08025F30`
  low-strength move-to-escape, `0x08022B60 -> 0x0802646C` low-strength
  no-escape run-away, `0x08022E78 -> 0x080311A4` current-cell fire clear,
  `0x08022E78 -> 0x080260CC -> 0x08030F44` current-cell relocation,
  `0x080260CC -> 0x08026944(0) -> 0x080248E4/0x08028CF0` executor-failure normal attack,
  `0x08022E78 -> 0x0802646C` current-cell run-away,
  `0x08057AA8 -> 0x08057944 -> 0x0805746C` retreat-city auto-select/apply,
  `0x0805746C -> 0x08057130/0x080571C8 -> 0x081E4A60` pursuit supply-transfer,
  casualty, and post-message tail,
  `0x08058BAC` shared retreat-result apply for waiting officers, prisoners,
  resource transfer, and mode `0/1/2` current-officer retreat,
  `0x08058D70` all-army retreat follow-up through `0x080AC458`,
  `0x08058294`, `0x080585C0`, and `0x08058BAC`,
  `0x08058064` same-mode successor retreat loop within the stable same-owner /
  root-mark-1 boundary plus the terminal different-owner/no-city boundary, the strict automatic/delegated and explicit human/nondelegated `0x08057F54` support runner and
  its result-byte tail, and
  `0x08022EE4 -> 0x08024B18/0x08024C40/0x08024D68 -> 0x08031CA8` targeted
  `寝返り`, including the shared `0x08031D1A` promise-broken runtime-B-only tail;
  all are covered by
  `battle_gameplay_audit.py`.
- unit-target battle COM candidate lists now require a live `BattleUnit`; global
  strategic officer records that are not on the battle map cannot be selected as
  tactic targets.
- GBA war-launch triplet rows now preserve all three
  `0x020220E8.officer_triplets[row][0..2]` members. `0x080B7FAC` linked-root
  semantics are mirrored into runtime-B ownership: row leader is the visible
  `BattleUnit`, every row member points `+0x10` back to the leader, `+0x0E`
  linked-next chains the helpers, and linked-root stat/capability collectors
  select skills from helper members. `battle_gameplay_audit.py` covers packet
  triplet preservation, one visible unit, linked-next chain, combat-power group
  collection, and helper-only skill capability selection.
- 火矢已按 enemy-target slot `3` / out-flag `+0x06` 接入完整 handler：
  `0x0802A8F0 -> 0x0802A06C -> 0x0807104C(8,5) -> 0x0802A764`，之后执行
  击破/存活 tail、`0x0805C194` action-end 和 `rand(3)+1` cost。`0x0805B820`
  读取的 linked-root runtime-B `+0x18` 是 availability capability byte，不因火矢
  扣减。`0x0802A764` 已覆盖天气 `3/4` 零概率 RNG、special-map score、marker
  邻接强制 100、`0x081E3AE2` 地形表、目标格起火、marker 七方向 spread 与 marker
  清除；fixed RNG 和 raw diff 已进入 `battle_gameplay_audit.py`。

### Live Initial Deployment Coverage

The resource-loader gap and live initial XY deployment path are closed for the
current Python battle runtime. `0x08047FCC -> 0x08047F40` now consumes the traced
fixed / weighted / random selector family, the 220-halfword deployment template,
raw city lane slots, runtime-B linked-root rows, and the `0x0804822C/0x08049100`
deployment-bias gate. The `0x080481D0` special probe inside that gate now uses
`0x0804DB74 -> 0x0804D9EC`: linked-root member collection over runtime-A `+0x0C`
bit17, with `0x0200FD60` force-success scratch honored.



---

## Python alignment addendum (2026-04-13)

本轮已把 **製造 family 的 exact submit-side shell** 真接进当前 Python 树，并且把 city-side raw storage 钉到已确认的 GBA 落点：

- `city.manufacture_choice` = **`city+0x58 bits 8..10`**
  - getter / setter = `0x080AA7F4 / 0x080AA828`
- `city.manufacture_count` = **`city+0x4A`**
  - getter / setter = `0x080AA864 / 0x080AA890`

当前代码已接入：

- exact tech gate
- exact 单件金成本公式
- exact 数量上限
- exact 月数公式
- exact submit apply：

```text
city.manufacture_choice = choice
city.manufacture_count  = qty
stamp_task(actor, 5, months)
city_gold              -= total_gold_cost
```

并新增了一个**保守 monthly completion shell**：

- 每月递减 actor 的 kind-5 remaining counter
- remaining 归零时，把 `manufacture_count` 落到对应库存
- 然后清 `manufacture_choice / manufacture_count`

注意：

> 这颗 month-end completion caller **仍不宣称 byte-by-byte exact**；当前只把 city-side submit/raw storage 接成 exact，并提供保守月结算壳。
