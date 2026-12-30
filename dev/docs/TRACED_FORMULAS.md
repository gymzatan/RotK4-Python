# SFC 版的公式

本文只记录从 SFC 版《三国志 IV》的 ROM 追踪出来的公式，供比较。`C1:0D40`、`D3:5EFD` 是 SFC 的 bank:offset 地址。

- 复刻的规则只以 GBA 日版为准，写在技术事实源 `GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`；仓库里没有执行本文公式的模块。
- 不得用本文的公式、概率或候选顺序代替 GBA 的规则。两个版本在许多地方不同：例如 SFC 的俘获是确定性的，GBA 的有随机数。

## 一览

### 战斗与数据
| 项目 | SFC 位置 | 结果 |
|---|---|---|
| 战斗力计算 | CA:9F57 | (base+morale+training)*base/5 |
| 伤害公式 | CA:A362 | 完整pipeline |
| 兵种相克 | CF:B00C | abs(type距离) |
| 命中率 | CA:A362 | 二次权重 |
| 计略成功率 | CA:BDCC | int²×160+war² |
| 六角距离 | CF:B023 | 偏移六角网格 |
| 移动力 | CB:16E8 | 骑兵5/其他3 |
| 士气恢复 | CE:TAIKI_KAIFUKU | 每回合+5 |
| 武将数据 | C9:AB64 | 200人35字节 |
| 城市数据 | CB:B0BC | 43城29字节 |
| 场景城市初始值（人口/民忠/金/兵糧/開発/治水/商業/技術） | scenario_city_init（SFC 提取表） | 8字段写入；技術→tech（base_1B） |
| 技能标志 | C9:53D7 | 9bit |
| 加权比率 | C1:0C42 | 100*a/(a+b) |

### 经济与内政
| 项目 | SFC 位置 | 结果 |
|---|---|---|
| 计略效果详细 | C7:CD59等6函数 | 各函数的常数见 §17 |
| 叛乱判定 | D0:50BC | city status branch + 50%概率 + `100 + random(400)` |
| 阵型加成 | CA:B1A6→CA:A58F | 无独立倍率(=1.0) |
| CITY命令(开发/治水/商业/技术) 月度后台任务 | C9:AB64 相性 record[24]、ID record[20..21] | 见下一节 |

#### CITY命令(内政四项) 的公式

> 说明：这套公式来自社区的**汇编级逆向/实测校验**（GameFAQs 论坛帖）。
> 在日版 Rev1 中：相性 compatibility 字段位于 **C9:AB64 官员记录 record[24]**；官员ID 位于 **record[20..21]**（little-endian）。
> 另外，CITY 月增长存在一个著名的“布尔数组不清零”缺陷（原帖给出地址 7E3374）。

> monthly_cost 的子程序在 Bank C5，约 C5:9E00~C5:9F3B：
> - 常量 `90 (0x005A)` 与 `70 (0x0046)`（numOfficers*90 + 70）
> - 常量 `75 (0x004B)` 与 `÷3`（compatBonus = (75-compatDiff)//3）
> - `LSR×2`（curStat//4）
> baseImprovementRate 分支（Bank C5）：
> - C5:A067~A0BE：用 `C1:F799(arrayPtrShift, shift=1)` 从 `C5:D6F6` 取 `civDiv`（u16 word array）。四项的 civDiv 依次为 `5,4,5,4`（开发/治水/商业/技术）。
> - denom 分支：`if kind==1(治水) denom = curStat + 1 else denom = (curStat//2) + 1`（`CMP #$0001` 后选择除数 1/2，再做 `+1`）。
> - base = `(SUM_POL + (SUM_CIVEXP // civDiv)) // denom`，核心整除均调用 `C1:F3B1(a,b)`。
> - 行动惩罚：C5:A0D5~A12E 逐武将检查 7E:3A8C 标记，执行 `base -= (base >> 2)`（基于“当前 base”递减，等价于每次乘 3/4 向下取整）；主将标记再额外 `base >>= 1`；上限 `min(base,12)` 通过 `D3:031D(minU16)` 实现。

> 月结算主流程的后段直接判定当前城市值是否已达上限，
> 例如 cap=200 的项目存在 `CMP #$00C8`（Bank C5，约 C5:A24B~A262），若当前值==cap，则该项目当月 **直接返回** 并把 cost/growth 视为 0。
> 这意味着：**达上限后不会继续消耗投资金**（投资会停留在项目池里，直到你调整/撤销）。
> 因此 `curStat >= cap` 时该项目当月跳过；应用增长时先取 `growth=min(growth, cap-curStat)`，
> 同步用这个“实际增长量”去累计担当武将的隐藏经验计数器。

- **baseImprovementRate(基础月增长)**
  - 令：`SUM_POL = Σ effectivePolitics`（含道具修正），`SUM_CIVEXP = Σ` 隐藏经验计数器
  - 开发/商业：`base = (SUM_CIVEXP//5 + SUM_POL) // (curStat//2 + 1)`
  - 治水：`base = (SUM_CIVEXP//4 + SUM_POL) // (curStat + 1)`
  - 技术：`base = (SUM_CIVEXP//4 + SUM_POL) // (curStat//2 + 1)`
  - 若担当武将“被标记为执行过其它命令”：`base -= base//4`（每人一次，最多两次）。
  - **额外惩罚**：若**主将(第 1 人)**被标记，则在上述 -25% 叠加后再做一次 `base//=2`。
    - 证据：C5:9F40~A1A7 末段存在对首个标记位(7E:3A8C)的判定，非零则对 base 做一次 LSR（即 /2）。
  - `base = min(base, 12)`
  - 城市对应属性 += base；每名担当武将的隐藏经验计数器 `+= base`

- **monthly_cost(每月消耗投资金)**
  - `numOfficers` = 1 or 2
  - `compatDiff`：相性在 150 环上取距离：`d=abs(a-b); if d>75: d=150-d`
  - 若仅 1 人：视为 `compatDiff = 75`
  - `compatBonus = (75 - compatDiff)//3`
  - `cost = numOfficers*90 + 70 - SUM_POL - compatBonus + curStat//4`

- **投资金(investment)**
  - 每项任务有独立“剩余投资金”池。
  - 若 `investment >= cost`：会执行 `investment -= cost`，并产生增长。
  - 若 `investment < cost`：**不产生增长**，但仍会执行 `investment = max(investment - cost, 0)`（即把剩余投资直接吃光归零）。
    - 证据：C5:A2F2~A32A 的 compare + 跳过 `baseImprovementRate`，以及 C6:723B 内部调用 C1:0BEF 的饱和减法。

### 内政命令
| 项目 | SFC 位置 | 结果 |
|---|---|---|
| 内政命令 gate/参数上限(基础版) | C5:8F86 | base≈`C6:6578` |
| 内政命令花费(技能加成/封顶) | C5:9074 | 技能加成→isqrt/上限 cap；对 cmd_type=0..2，总产量=总费用=unit*param（CB:AAE8 的乘积） |
| 内政回合数/耗时 | C5:9203 | turns 公式见 §11b |
| 年度忠诚调整 | C5:B913→B69D | 人格 7/8 豁免 |
| 奖赏金→忠诚 | C5:B60C→AD08 | 金额只选 tier |

### 人事与战斗
| 项目 | SFC 位置 | 结果 |
|---|---|---|
| 登用成功率 | C5:995D | politics/3 or /9*2 |
| 攻击士气零化 | CA:A58F→D1:735A | 被攻击→morale=0 |
| 编队士气损失 | D1:6E23 | 编队-rand(3)+1 |
| 无暴击系统 | CA bank搜索 | ROM无critical hit |
| 攻击必中 | CB:2B4E→CA:A58F | 无hit check |
| 饱和减法 | C1:0BEF | max(*ptr-val,0) 减法floor=0 |

### 俘虏
| 项目 | SFC 位置 | 结果 |
|---|---|---|
| 攻击胜利→俘获 | D3:5D0D | 全非君主确定性俘获 |
| 防御胜利→俘获 | D3:6472 | post_def < pre_def/2 |
| 君主免俘 | CD:834C | 君主永不被俘 |
| 登用→忠诚=0 | C9:5BBF(0, id) | loyalty=0 |
| 俘获兵力分配 | D3:5E3A | min(300, def/2+rand(def))/count |
| 武将释放 | D0:13B1 | city/force/ruler=$FF |
| 武将配属 | D0:133C | set city/force/ruler |

### 日版 Rev1 与美版指令相同的位置
| 项目 | SFC 位置 | 结果 |
|---|---|---|
| 初期兵数 | C6:8E40 ADC #$03E8 + C6:8E55 LDA #$0014 | 1000 + lead * 20 |
| 施舍忠诚 | C8:59AF ÷10 + C8:59D9 INC + 500常量 | amount//500+1 |
| 征兵粮耗 | D1:5FE2/D2:591C LSR A → D3:031D | actual//2 (向下取整) |

### 其他公式
| 项目 | SFC 位置 | 结果 |
|---|---|---|
| 战斗力(morale+training) | CA:9F57→CA:A112 | (base+morale+training)*base/5 |
| 计略全常数 | C7:CD59等7函数 | 各计略兵损/状态/士气值 |
| 征兵loyalty公式 | C8:2479→C8:2452 | 5-floor(log10(food)) |
| 奖赏完整公式 | C5:B60C→AD08 | tier-based: +10/+3/+4, 10%×2 fail |
| 训练公式 | D0:SET_ENSHOU(4D0E) | rand(0,2)+4, D0:BDA0 chance table |
| RENKAN fire damage | C7:C5F7→D1:741D/7489 | $1000(4096)+$2000(8192) |
| KYOHOU morale loss | C7:D296 | success=5, defection=10, fail=1 |
| DOUSHIUCHI combat | C7:A3B5→CA:A362 | full combat damage via CA:A362 |
| 年度忠诚调整 | C5:B913→B69D | 250=pending, 30%年概率, 人格7/8豁免, 忠→0 |

### 外交与谋略
| 项目 | SFC 位置 | 结果 |
|---|---|---|
| 同盟成功率 | D0:492A→BDBC table | 30%/60%/100% by relation tier |
| 同盟作成/解除 | D1:8A94(flag,f1,f2) | bit flags in $7E3D9E |
| 同盟确认 | D1:8A3E(f1,f2) | bit table lookup |
| 间谍成功率 | D0:BDBC[2]=60% | 60% fixed |
| 煽动成功率 | D0:4A11 PEA $001E | 30% base |
| 破坏成功率 | D0:4A94 PEA $001E | 30% base |
| 破坏被害量 | D0:C1:0D81(6)+4 | random(4..9) |
| 恫喝成功率 | D0:4BEA LSR A | BDA0 table / 2 |
| 和议成功率 | D0:BDBC[4]=30% | 30% base, BDAE modifiers |
| 赠物10%失败 | C5:A8FB PEA $000A | 10% flat fail |
| 概率表BDBC | D0:BDBC(9bytes) | [30,10,60,60,30,100,100,100,100] |
| 概率表BDA0 | D0:BDA0(14bytes) | [30,40,40,25,20,5,0]+[50,60,65,45,40,10,10] |
| 概率表BDAE | D0:BDAE(7bytes) | [25,35,35,20,15,5,0] |
| 概率表BDB5 | D0:BDB5(7bytes) | [0,15,15,0,0,0,0] |

### 战场初始化
| 项目 | SFC 位置 | 结果 |
|---|---|---|
| 初始士气=75 | D3:5EFD LDA #$4B→$7E3C43 | morale=75 |
| 初始训练=75 | D3:5EFD LDA #$4B→$7E3C42 | training=75 |
| 战斗单位初始化 | CF:5354→D1:6737/6769 copy | 从战略地图复制 |
| CF:4776值=坐标 | CF:4776 $0050=X pixel coord | 非属性值 |
| 移动力 | CB:16E8/$0005, CB:16EF/$0003 | 骑兵5/其他3 |
| 骑兵判定 | D1:8F3A→D1:E1F0 bitmap, C9:5B88 | cavalry>=90 (ROM: skill_byte>=90) |
| attack/defense欄 | CA:A362無使用 | vestigial=0 |
| 城门HP | CF:1E44 base=$41+rand(15) | 3段×[65,79] |
| 攻城判定阈值 | C5:BEDC def!=FF+wall+兵>2048 | def!=0xFF AND wall_flag AND soldiers>2048 |

| 地形移动消耗 | D1:E1FC、D1:E246、D1:E290 | 按兵种分类的三张表，不是一个地形对应一个消耗 |

## 各公式

### 1. 战斗力计算 (CA:9F57)
```
输入: unit (battle unit)
步骤 (CA:9F57, assembly lines 25183-25470):
  1. D2:6872(unit) → unit_type (byte: 0=步兵, 1=弓兵, 2=骑兵, 3=水军)
  2. D1:6606(unit) → soldiers
  3. Base computation:
     if unit_type == 0:
       base = C1:070C(soldiers) = isqrt(soldiers)
     else:
       raw = soldiers / 3
       ratio = soldiers / unit_type
       if ratio >= 10000:           # 大军惩罚阈值
         penalty = (ratio - 10000) / 4
         raw -= penalty
       base = isqrt(raw)
  4. formation_mod = morale + training  # D1:6719(offset $14) + D1:674B(offset $15)
  5. combat_power = max(5, (base + formation_mod) * base / 5)

重要发现:
  - Leadership/Martial 不直接进入 combat_power
  - Leadership/Martial → CA:A2E5 的兵种相性修正 (CA:E0CE lookup table)
  - Morale + Training 是主要战力修正因子
  - 兵数超过10000/unit_type时有递减惩罚

常数:
  - $2710 (10000): 递减阈值
  - $0005 (5): 最终除算因子
  - $0005 (5): 最小combat_power
```

### 2. 伤害公式 (CA:A362 完整pipeline)
```
步骤:
  1. atk_value = CA:9F57(0, attacker)    # 攻方战斗力
  2. atk_value = CA:A2E5(atk_value, ...)  # 兵种修正
  3. def_value = CA:9F57(0, defender)      # 守方战斗力
  4. def_value = CA:A2E5(def_value, ...)   # 兵种修正
  5. hit_pct = C1:0C42(def_value, atk_value) & 0xFF  # 100*atk/(atk+def)
  6. miss_pct = 100 - hit_pct
  7. atk_weight = hit_pct * hit_pct       # C1:F299 squaring
  8. def_weight = miss_pct * miss_pct
  9. total_weight = atk_weight + def_weight
  10. attack_type check: $3E,S & $FF == 2 → charge
  11. divisor = 28(0x1C) for charge, 16(0x10) for normal
  12. atk_scaled = atk_soldiers / divisor + 1
  13. def_scaled = def_soldiers >> 4 + 1   # always /16
  14. base_damage = (atk_weight * atk_scaled) / total_weight  # CA:A31D
  15. random_mod = def_scaled * (rand(10) + 5) / 10  # CA:A450
  16. damage = base_damage + random_mod
  17. if naval (D1:6F6C check): damage /= 2
  18. damage = min(damage, def_soldiers)   # cap at defender troops
```

### 3. 兵种相克 (CF:B00C + CA:A2E5 + CA:A21B)
```
CF:B00C(type1, type2):
  return abs(type1 - type2)  # 线性距离, 不是剪刀石头布

CA:A21B: 获取两个单位的type, 调用CF:B00C
CA:A2E5: 用type距离修正combat_value
  type_dist > 0 → 有利方 * (10 + dist) / 10, 不利方 * 10 / (10 + dist)
```

### 4. 移动力 (CB:16E8-16F2)
```
CB:16E8: D1:8F3A检查cavalry bitmask ($7E3DAA vs D1:E1F0表)
  if cavalry_flag: movement = 5 (LDA #$0005)
  else: movement = 3 (LDA #$0003)
```

### 5. 士气恢复 (CE:TAIKI_KAIFUKU → CE:C5AC)
```
PEA $0005 → JSL D1:6944
D1:6944 → 读morale(D1:67FF) + C1:0C06(add_with_cap) + D1:6930(write)
回复量 = 每回合 +5, C1:0A4E($64, $1E, val) → clamp 30-100
```

### 6. 撤退公式 (CB:RUN_AWAY)
```
CB:25DC-2651:
  1. D1:78D0(unit) → 检查条件(若true直接逃跑)
  2. 比较unit与escape_zone($7E46A8)
  3. C9:4D1D(unit) → 读取某stat值
     C9:4D1D内部: C9:4CE5(unit) + D3:7DE4(unit, 1, ...) → 合并值
  4. PEA $005A (=90) → C1:0C26 → chance = max(stat - 90, 0)
     注意: C1:0C26 = *ptr = max(*ptr - value, floor)
  5. C1:0D2F(chance) → chance% 概率检查
  => 逃跑概率 = max(某stat - 90, 0)%
  => C9:4D1D 读取的 stat 字段含义未知。
```

### 7. FIGHT_ENEMY / 一骑讨 (CA:C6A7 → CA:C320)
```
CB:2C63 FIGHT_ENEMY:
  JSL CA:C6A7(target, active_unit)

CA:C6A7:
  1. CA:C320(attacker, defender) → 返回是否发生战斗
  2. if 战斗发生:
     D1:67FF(defender) → 读morale (byte)
     D1:735A(morale, defender) → 减少morale
     遍历城市武将链(D2:5DDD, D1:6315, D1:64EE)
     对每个武将: 检查alive(D1:70ED), 检查morale(D1:67FF)
     存储结果到 $7E46B2

CA:C320 (复杂函数, $24字节栈帧):
  - 迭代unit数组, 读D1:6846(offset $17)
  - 检查defender: D1:7601, D1:70ED
  - 若defender通过检查: 调用C6:CEA3(UI/选择) 或 CA:BEC6(AI选择)
  - 内部调用 C9:5CBD 读取武将stats
  - C9:5CBD: 返回$00和$02两个值
    若某条件成立: $04 = $0190 (=400), 读C9:4AE1(unit)
否则: $00 = $E646, $02 = $00D4（含义未知）
  - CA:BEC6循环: 对每个unit调用CA:BDCC(unit, defender) → 智力比较评分
  - 最终选择最佳对手

结论: 一骑讨系统非常复杂, 深度嵌入UI逻辑, 核心选择用CA:BDCC(智力比较)
```

### 8. MVATK系列 (阵型攻击)
```
MVATK_ENEMYISSEI (CB:2EBC): 一齐攻击
  JSL CA:B1A6(target, active_unit)  → 实际攻击处理

MVATK_ENEMYNORMAL (CB:2F4A): 通常攻击
  JSL CA:A58F(target, active_unit)  → 实际攻击处理

```

### 9. 计略效果 (C7 bank，6 个函数)
```
已知调用链:
  CB:TRICK_ENEMY_RAKURAI  → C7:CD59 → stun(4) + morale减
  CB:TRICK_ENEMY_KYOHOU   → C7:D296 → 虚报(假位置)
  CB:TRICK_ENEMY_DOUSHIUCHI → C7:A3B5 → confuse(2) + morale-1
  CB:TRICK_ENEMY_RAKUSEKI → C7:B686 → 地形伤害
  CB:TRICK_ENEMY_KONRAN   → C7:9E74 → confuse(2) + morale-3 + 兵-2048
  CB:TRICK_ENEMY_RENKAN   → C7:C5F7 → immobilize(3) + morale-1
  CB:TRICK_ENEMY_BASEI    → CA:99BA → D1:735A morale减

C4:62BE(type) = 状态赋予: 2=混乱, 3=连环, 4=麻痹
D1:6E23(N) = morale减N点
D1:73B1 → PEA $0800 → D1:6E9D = 兵力减2048

常数见第 17 节。
```

### 10. 内政命令效果 (C5:8F86)
```
C5:8F86(city_id, cmd_type):
  base = C6:6578(city_id)   # city record byte at +$1B
  switch(cmd_type):
    case 0 (开发):
      C1:F68B(base, 20)         # base < 20?
      if yes: return 0
      return C1:F3B1(base, 5) = base / 5
    case 1 (治水):
      C1:F68B(base, 40)         # base < 40?
      if yes: return 0
      return C1:F3B1(base, 6) = base / 6
    case 2 (商业):
      C1:F68B(base, 60)         # base < 60?
      if yes: return 0
      return C1:F3B1(base, 7) = base / 7
    case 3 (筑城):
      C1:F68B(base, 80)         # base < 80?
      if yes: return 0
      return 1
    case 4 (?):
      C1:F68B(base, 100)        # base < 100?
      if yes: return 0
      return 1

C1:F68B = (a < b) ? 1 : 0
  内部: C1:F73B → Y=0; SEC; A=$00-$04; BCS skip(INY); STY $00
```

### 11. 兵器生产：单位产量/单位费用(技能加成版) (C5:9074)
```
C5:9074(city_id, cmd_type, officer):
  base = C6:6578(city_id)
  # NOTE: C5:9074 内部 **不会** clamp base 到 100；base 直接参与后续计算(0-255)

  # CD:82D9(officer) = check officer runtime flags bit $0200 (D1:CDD9(officer)+$08)
  has_flag = CD:82D9(officer)
  if has_flag:
    bonus = C9:4E35(officer) * 2    # ASL $00 = doubled
  else:
    bonus = C9:4E35(officer)        # raw politics value
  switch(cmd_type):
    case 0 (弩):   if base < 20: return 0
      raw = base / 10 + isqrt(bonus); return min(raw, 35)  # PEA $0023
    case 1 (强弩): if base < 40: return 0
      raw = base / 10 + isqrt(bonus); return min(raw, 45)  # PEA $002D
    case 2 (连弩): if base < 60: return 0
      raw = base / 10 + isqrt(bonus); return min(raw, 50)  # PEA $0032
    case 3 (冲车): if base < 80: return 0
      return 2800 - (base * 4 + bonus)  # $0AF0 - temp
    case 4 (投石): if base < 100: return 0
      return 3000 - (base * 4 + bonus)  # $0BB8 - temp

Callers: CB:A974, CE:95D2 (both call C5:8F86 first as gate check)
Types 3-4 return large values (2000+) → likely cost/duration, not increase amount
C1:0DA2 = min(a, b), C1:070C = isqrt(n)
```

### 11b. 兵器生产回合数 (C5:9203)
```
C5:9203(city_id, cmd_type, param):
  base = C6:6578(city_id)
  effectiveness = C5:8F86(city_id, cmd_type)  # basic gate check value
  switch(cmd_type):
    case 0,1,2: turns = C1:0A4E(effectiveness, 1, param) + 1
      → turns = clamp(param, 1, effectiveness) + 1
    case 3 (冲车):
      if base < 80: turns = 255
      else turns = 17 - (base // 14)
    case 4 (投石):
      if base < 100: turns = 255
      else turns = 17 - (base // 18)

Callers: CB:AB17, CE:9615
```

### 12. 登用成功率 (C5:995D → C9:4E35 → C1:0D2F)
```
C5:995D(recruiter_or_target):
  1. Initial gate: C1:0D2F probability check (may fail immediately)
  2. CD:82D9(officer) → C9:59BE → check bit $0200 at D1:CDD9 offset $08
  3. C9:4E35(officer) → effective politics (C9:4E22 offset $21 + D3:7DE4 modifier)

  if CD:82D9 flag set (high 义理/loyalty trait):
    probability = (politics / 9) * 2  # C1:F3B1($00/$04=9), ASL A
  else:
    probability = politics / 3         # C1:F3B1($00/$04=3)

  4. C1:0D2F(probability) → random(100) < probability → success/failure

C9 attribute offset mapping (via C9:4AE1 ROM record pointer):
  $1E (30) = Leadership (C9:4C26)
  $1F (31) = Martial    (C9:4CD2)
  $20 (32) = Intelligence (C9:4D5C)
  $21 (33) = Politics   (C9:4E22)
  $22 (34) = Charm      (C9:4DAE)
```

### 14. 地形防御

```
CA:A362 主伤害流水线与 CA/CF bank 的搜索结果：
- CA:A362 内未发现任何 "DEF - terrain_bonus" 一类的地形减伤步骤
- 没有用于减伤的独立地形防御表

```

### 15. 阵型攻击 (CA:B1A6)
```
CA:B1A6 MVATK_ENEMYISSEI:
  1. CA:AE60 → D3:6AF1 → 阵型有效性检查
  2. if result == 1:
       JSL CA:A58F          # 和普通攻击调用同一函数
     → 无独立伤害倍率 = 1.0x
  3. if result != 1:
       跳过攻击

CA:A58F MVATK_ENEMYNORMAL:
  PEA $0000, PEA $0000, PEA $0001  # 相同参数
  JSL CA:A362                        # 主伤害函数
  D1:67FF(defender) → read morale M
  D1:735A(M, defender) → C1:0BEF(M, 0, &M) → max(M-M, 0) = 0  ← 士气归零！
  PEA $0003 → C1:0D81(3) → +1 → D1:6E23(1-3, defender)  ← 编队士气-[1-3]
  C4:152F → post-combat checks
  D1:6606(defender) → if soldiers==0: death/capture
```

### 16. 攻击士气系统 (CA:A58F)
```
CB:ATACK_ENEMY_NORMAL (CB:2B4E):
  1. D1:6F6C(unit) → naval check (if true → abort attack)
  2. JSL CA:A58F(target, active_unit) → 直接调用, 无HIT CHECK

CA:A58F post-damage flow:
  1. JSL CA:A362 → damage (always produces positive damage)
  2. D1:67FF(defender) → read current morale M (byte, AND #$00FF)
  3. D1:735A(M, defender):
       D1:67FF(unit) → read morale again → local
       C1:0BEF(M, 0, &local) → local = max(local - M, 0) = 0
       D1:6824(0, unit) → write morale = 0
       D1:730E(1, unit) → set "was hit" flag
     → 结论: 被攻击后士气必定归零
  4. PEA $0003 → C1:0D81(3) → [0,1,2] → INC → [1,2,3]
     D1:6E23(1-3, defender) → 编队成员士气 -[1-3]

C1:0BEF :
  LDA [$0C]      ; *ptr (current value)
  SBC $08,S      ; subtract parameter
  BCS ok         ; if no borrow: result >= 0
  LDA #$0000     ; floor at 0
ok:
  STA [$0C]      ; write back
  → *ptr = max(*ptr - value, 0)

重要结论:
  - ROM攻击无"miss" (CB:2B4E无条件分支)
  - ROM无暴击(critical) (CA bank全体搜索: "critical"/"会心"无匹配)
  - 攻击方无士气变动 (CA/CB bank无D1:6944调用)
  - 防御方: 士气→0 (D1:735A) + 编队成员 -[1-3] (D1:6E23)
  - 士气恢复: CE:TAIKI_KAIFUKU → +5/turn, clamp [30,100]
  - 士气作为"眩晕计时器"运作: 被攻击→0→每回合+5恢复
```

### 17. 计略效果详细常数 (C7 bank 7 个函数)
```
兵损常数 (D1 bank):
  D1:73B1 → PEA $0800 = 2048 (标准计略兵损)
  D1:741D → PEA $1000 = 4096 (火计兵损)
  D1:7489 → PEA $2000 = 8192 (大火计兵损)

各计略效果:
  C7:CD59 RAKURAI(落雷):
    - D1:735A → 士气=0
    - C4:62BE(4) → stun
    - chains to adjacent units via C7:CC39/C7:CB1F
    - CB1F: threshold $005A(90) for instant death check

  C7:9E74 KONRAN(混乱):
    - C4:62BE(2) → confusion
    - D1:735A → 士气=0
    - if adjacent ally found (C7:9CEC):
        D1:73B1(1) → $0800=2048兵损
        D1:6E23(3) → 编队士气-3
        D1:677D(2) → action pts=2
        D1:67B5(3) → move flag=3
    - if no adjacent:
        D1:6E23(1) → 编队士气-1

  C7:A3B5 DOUSHIUCHI(同士討):
    - C4:62BE(2) → confusion
    - D1:735A → 士气=0
    - if adjacent ally found (C7:A252):
        CA:A362(3, adj_unit, attacker) → 战斗计算伤害
        D1:6E23(3) → 编队士气-3
        random(5) targets (PEA $0005→C1:0D81)
    - if no adjacent:
        D1:6E23(1) → 编队士气-1

  C7:C5F7 RENKAN(连环):
    - C4:62BE(3) → chain/immobilize
    - D1:735A → 士气=0
    - if chain target found (C7:C468):
        D1:741D(1) → $1000=4096 fire damage
        D1:7489(1) → $2000=8192 chain spread
        Each linked unit also: D1:7489 → $2000=8192
        D1:6E23(3) → 编队士气-3
        D1:67B5(4) → move flag=4
        D1:677D(3) → action pts=3
    - if no chain target:
        D1:6E23(1) → 编队士气-1

  C7:B686 RAKUSEKI(落石):
    - D1:735A → 士气=0
    - 纯粹士气攻击(无兵损、无状态效果)
    - terrain aware: checks 7E:45D0 for terrain type

  C7:D296 KYOHOU(虚报):
    - D1:735A → 士气=0
    - D1:7601 defection check:
      - 10% chance (PEA $000A→C1:0D2F) → D1:6E23(10) heavy morale
      - normal success → D1:6E23(5)
      - fail path → D1:6E23(1)
    - intelligence/10 + morale/3 used in calculation

  CA:99BA BASEI(罵声):
    - D1:735A → 士气=0
    - 纯粹士气攻击(无兵损、无状态效果)
    - simplest stratagem

状态效果代码 (C4:62BE param):
  2 = confusion (混乱)
  3 = chain/immobilize (定身)
  4 = stun (麻痹)
```

### 18. 征兵忠诚度公式 (C8:2479)
```
C8:2420 入口:
  city[$12] = param1 ($0A,S)     ; stored at C8:242E
  city[$14] = param2 ($0C,S)     ; stored at C8:243C
  local = city[$14]              ; C8:243E-2440
  city[$18] = 0                  ; C8:244A-2450

C8:2452 loop (digit count):
  city[$18]++                    ; INC A at C8:245F
  local = local / 10             ; C1:F3B1 with $04=$000A
  if local == 0: exit            ; BEQ at C8:2475
  else: loop                     ; BRA at C8:2477

C8:2479 忠诚度低下:
  loyalty_drop = 5 - city[$18]   ; SEC; LDA #$0005; SBC [$0C],Y where Y=$18
  city[$1A] = loyalty_drop       ; STA [$0C],Y where Y=$1A

结果 (counter = digit_count, NOT floor(log10)):
  value=0:        counter=0, drop=5
  value 1-9:      counter=1, drop=4
  value 10-99:    counter=2, drop=3
  value 100-999:  counter=3, drop=2
  value 1K-9K:    counter=4, drop=1
  value 10K+:     counter=5, drop=0

常数: base=5($0005), divisor=10($000A)
  注意: 被除数使用 city[$14] 字段。
```

### 19. 奖赏完整公式 (C5:B60C→AD08)
```
C5:B60C → C5:A8D3 (选择/验证) → C5:AD08 (应用)

1. 10% random failure (C1:0D2F(10)) → 报酬失败

2. D7B8[tier] dispatch table (12 entries, 4-byte stride):
   [0, 8, 2, 4, 4, 0, 1, 16, 32, 64, 128, 256]
   D7B8==0 (tier 0,5) → 忠诚路径
   D7B8!=0 (tier 1-4,6-11) → 物品报酬 (attr $30)

3. 忠诚路径 (C5:AE18):
   a. 10% random failure → 报酬失败
   b. Primary: C5:AAF7(attr=$20, gain=10, max=255) → +10忠诚 (关系检查)
   c. Fallback: C5:A6B5(attr=$20, gain=D7A0[tier], charm_check, max=100)
      D7A0 table: [3,0,3,3,3,4,3,2,2,2,2,2]
      tier 0 → +3, tier 5 → +4
   d. Last resort: C5:A6B5(relaxed, max=42)

4. 验证 (C5:A9D0): charm>=80($0050), base=5($0005), max=100($0064)

重要: 金额不与忠诚直接成比例! 仅用于Tier选择
```

### 20. 年度忠诚调整 (C5:B913→B69D)
```
CE:853E 年度处理第5子程序 → JSL C5:B913

C5:B913 循环 (officer_id = 1 to 400):
  1. C9:50ED(id) → 性格低四位 (0-15, record_17B offset $0D & $0F)
  2. 性格==7 or ==8 → 跳过 (安定忠诚, 无需调整)
  3. C9:5BAC(id) → 当前忠诚 (record_27B offset $06, byte)
  4. 忠诚 != 250 → 跳过 (仅处理250=$FA=未设定标记)
  5. C1:0D2F(30) → 30%概率门
  6. C5:B69D(id) → 忠诚重分配:
     a. 9槽位缓冲区初始化 ($FF=空)
     b. C5:D87F 表 (9条目, 1B stride) 读取
     c. C9:6623 → 同势力过滤
     d. 从有效条目中随机选择
     e. C9:675D(selected, id, mode=1) → 武将配置
     f. C9:5BBF(id, 0) → 忠诚=0
     g. CD:835D → 君主检查 → 离反消息表示

WRAM表:
  Table A: $7E:73A1 (17B records, D1:CDAB) → 性格/先天数据
  Table B: $7E:8E27 (27B records, D1:CDD9) → 当前状态/忠诚

重要发现: 忠诚250不是"最高忠诚"而是"未设定标记"
  新登用武将 → 忠诚=250 → 每年30%概率忠诚重设为0
  性格7/8 = 安定型 → 不受年度调整影响
```

### 21. 训练公式 (D0:SET_ENSHOU D0:4D0E)
```
D0:4D0E SET_ENSHOU (演习):
  1. D1:9284 → initialize drill session
  2. D0:486E → load parameters from D0:BDBC table

D0:49E7 per-officer training:
  Normal: increase = C1:0D81(100,3) + 4 = random(0,2) + 4 = [4,5,6]
  Special: scaled by 30 (PEA $001E)
  COM: increase >>= 1 (halved, LSR A at D0:4BE4)

训练概率表 D0:BDA0:
  [30, 40, 40, 25, 20, 5, 0] (%, indexed by stat_level=stat//15)

D0:BD90 skill table (training type → stat index):
  0:FF, 1:00(Lead), 2:01(War), 3:03(Int), 4:04(Pol), 5:05(Cha), 6:02(Martial)

D1:9431 success check uses lookup tables:
  D1:E1FC: stat increase probability modifiers (40 entries)
  D1:E246: training threshold non-special (37 entries)
  D1:E290: training threshold special ability (37 entries)

常数:
  base increase: [4,5,6] (random(0,2)+4)
  minor increase: 1 (stats 0-2)
  major increase: 2 (stats 3+)
  max stats trained: 8 (scenario 0) or 3 (other scenarios)
  training flag: 1 (D1:93AE)
```

---

## C1 运行时库

| 地址 | 签名 | 功能 |
|------|------|------|
| C1:070C | isqrt(n) | 整数平方根 (用SNES硬件乘法器$4204/$4206) |
| C1:0A4E | clamp(max, min, val) | 限制范围 (无随机) |
| C1:0BEF | math_func(?) | D1:7376调用的数学函数 |
| C1:0C06 | add_cap(val, max, ptr) | *ptr = min(*ptr + val, max) (8位加法+上限) |
| C1:0C26 | sub_floor(val, floor, ptr) | *ptr = max(*ptr - val, floor) (8位减法+下限) |
| C1:0C42 | ratio(a, b) | 100*a/(a+b) → 返回0-100 |
| C1:0D2F | prob(N) | N%概率: 内部random(100) < N |
| C1:0D40 | lcg_next() | seed = seed * 0x41C64E6D + 0x3039 |
| C1:0D81 | random(N) | 返回 [0, N-1] 的随机数 |
| C1:F2E5 | mul32(a, b) | 32位乘法 → $00-$03 |
| C1:F299 | mul16(a, b) | 16位乘法 → $00-$03 |
| C1:F3B1 | div16(a, b) | 16位除法 → $00=商, $02=余 |
| C1:F61A | is_nonzero16(x) | x!=0→1, x==0→0 |
| C1:F620 | is_nonzero32(x) | (x:x+2)!=0→1, ==0→0 |
| C1:F62A | is_zero16(x) | x==0→1, x!=0→0 |
| C1:F630 | is_zero32(x) | (x:x+2)==0→1, !=0→0 |
| C1:F63A | eq16(a, b) | $00==$04→1, else 0 |
| C1:F654 | ne16(a, b) | $00!=$04→1, else 0 |
| C1:F65C | ne32(a, b) | 32-bit not-equal |
| C1:F68B | lt_u16(a, b) | $00<$04→1 (unsigned) |
| C1:F6BF | gt_u16(a, b) | $00>$04→1 (unsigned) |
| C1:F6F3 | ge_u16_rev(a, b) | $04>=$00→1 |
| C1:F727 | gte_u16(a, b) | $00>=$04→1, else 0 |
| C1:F781 | array_ptr_signed(idx, stride, base, bank) | base + idx*stride (signed) |
| C1:F799 | arrayPtrShift(idx, shift, base, bank) | base + idx*(1<<shift) (unsigned) |
| C1:F7B1 | callee_save(n) | Save dp $24-$2E (n words) to stack |
| C1:F7CC | callee_restore(n) | Restore dp from stack + cleanup |

---

## D1 对象系统

D1 bank 是核心计算引擎。每个D1:6xxx函数访问对象结构的固定偏移:

| 地址 | 功能 | 对象偏移 |
|------|------|---------|
| D1:6231 | 读取对象双字段 | 参数化 |
| D1:6315 | 获取城市武将链首 | chain head |
| D1:61CF | 对象查找/转换 | - |
| D1:620B | 读取某值 | - |
| D1:621E | 读取某值 | - |
| D1:64EE | 获取链下一个 | next ptr |
| D1:6606 | 读城市/单位兵力 | offset $12 |
| D1:6621 | 清零城市属性 | - |
| D1:6648 | 写城市数值 | - |
| D1:67FF | 读morale | offset $16 |
| D1:6824 | 写属性 | offset $17 |
| D1:6846 | 读属性 | offset $17 |
| D1:6930 | 写morale | - |
| D1:6944 | 增加morale(+param) | D1:67FF→C1:0C06→D1:6930 |
| D1:6E23 | morale减N点 | - |
| D1:6E9D | 兵力减(param) | - |
| D1:6F5A | 某检查 | - |
| D1:6F6C | naval检查 | - |
| D1:6FDE | 某属性读 | - |
| D1:7077 | 读单位属性 | - |
| D1:70ED | alive检查 | - |
| D1:7139 | 某检查 | - |
| D1:72F6 | 死亡检查 | - |
| D1:730E | 设置操作(param=1) | - |
| D1:733B | 战斗中检查 | - |
| D1:735A | 减少morale(taunt) | - |
| D1:739B | morale>0检查 | - |
| D1:73B1 | PEA $0800→D1:6E9D | 兵-2048 |
| D1:7514 | 某属性读 | - |
| D1:7543 | unit type读取 | - |
| D1:7601 | 某检查 | - |
| D1:7614 | 消防属性 | - |
| D1:78D0 | 撤退条件检查 | - |
| D1:7C47 | 设某属性 | - |
| D1:7C7C | 读某属性 | - |
| D1:7D11 | 设某属性 | - |
| D1:8120 | LDA #$0014(=20) | - |
| D1:8EF7 | 某检查 | - |
| D1:8F3A | cavalry bitmask check | $7E3DAA vs D1:E1F0表 |
| D1:9585 | 某计算 | - |
| D1:C414 | 存储到RAM | - |
| D1:C5B4 | 某处理 | - |
| D1:CE8B | 对象指针解析 | - |

---

## 经济系统 (CE:853E 年度处理)

### 核心发现: 经济是年度处理,不是每回合!
CE:853E 年度入口 (从 D3:41B6 调用):
```
JSL CE:732F  → (1) 每城年度循环: 开发率/土地率/食物生产/收获标志
JSL CE:7620  → (2) 登用/埋伏 报告链 (年度事件 + 金额输入UI, 非税收)
JSL CE:7E36  → (3) 武将年度处理 (忠诚/技能/状态变化, 循环1-399)
JSL CE:8505  → (4) D3:77A0(4)+D3:77A0(5) → 条件处理
JSL C5:B913  → (5) 人事年度更新
JSL CE:8160  → (6) 年度调整A
JSL CE:8387  → (7) 年度调整B
JSL CE:83DC  → (8) 年度调整C
JSL D3:8E7C  → (9) 数据年度更新
```

### CE:732F 每城年度循环 (city 0 to 42)
对每个城市依次调用4个子函数:

#### CE:6C1D - 开发率设定
```
城市运行时结构体偏移 (via D1:CE0C 指针解析):
  $2A = 开发年度基准率 (8-bit, 通过C6:6D6C设置)
  $2B = 辅助率 (8-bit, 通过C6:6E44设置)

正常路径 (无灾害 $7E6E2E bit6 = 0):
  delta = C1:0D81(3) = random(0, 3)
  coin = C1:0D81(2) = random(0, 2) → 50/50
  if coin != 0:
    $2A = 13 + delta → [13, 14, 15, 16]
  else:
    $2A = 13 - delta → [10, 11, 12, 13]

  delta2 = C1:0D81(3) = random(0, 3)
  coin2 = C1:0D81(2)
  if coin2 != 0:
    $2B = 6 + delta2 → [6, 7, 8, 9]
  else:
    $2B = 6 - delta2 → [3, 4, 5, 6]

灾害路径 ($7E6E2E bit6 = 1):
  delta = C1:0D81(4) = random(0, 4)
  coin → 加或减到 $2A (通过 C6:6D8A 加 / C6:6DC0 减)
  然后检查: 当前值($2A via C6:6D56) 与 9 比较
    if $2A < 9: C6:6D6C(9, city) → 下限9
    elif $2A >= 30: C6:6D6C(30, city) → 上限30
  类似处理 $2B
```

#### CE:6E71 - 土地/人口率设定
```
$2C = 土地评级 (8-bit, 通过C6:6F11设置, C6:6EFB读取)
$2D = 人口评级 (8-bit, 通过C6:6FDE设置)

正常路径:
  delta = C1:0D81(6) = random(0, 6)
  coin = C1:0D81(2)
  if coin: $2C = 25 + delta → [25..31]
  else:    $2C = 25 - delta → [19..25]
  C6:6F11(result, city) → 设置offset $2C

  delta2 = C1:0D81(6)
  coin2 = C1:0D81(2)
  if coin2: $2D = 35 + delta2 → [35..41]
  else:     $2D = 35 - delta2 → [29..35]
  C6:6FDE(result, city) → 设置offset $2D
```

#### CE:70C5 - 食物生产
```
$2E = 食物评级 (8-bit, C6:7095读, C6:70AB写)
$4D = 食物产量 (16-bit, C6:75DE写)

Step 1 - 设置食物评级:
  正常路径:
    delta = C1:0D81(6) = random(0, 6)
    coin = C1:0D81(2)
    if coin: food_rating = 15 + delta → [15..21]
    else:    food_rating = 15 - delta → [9..15]
    C6:70AB(food_rating, city)

Step 2 - Clamp食物评级 (CE:71A1-71CC):
  current = C6:7095(city)
  if current < 10 ($000A): C6:70AB(10, city) → 下限10
  if current >= 30 ($001E): C6:70AB(30, city) → 上限30
  → 最终范围: [10..21] (正常), [10..30] (考虑前年残留)

Step 3 - CE:71D0 计算产量:
  food_rating = C6:7095(city)
  SEC; LDA food_rating; SBC #$0002 → food_rating - 2
  STA $04; LDA #$000A; JSL C1:F299 → (food_rating - 2) * 10
  STA temp
  PEA $0063; JSL C1:0D81 → random(0, 99)
  CLC; ADC temp → food_produced = (food_rating - 2) * 10 + random(0, 99)

  产量范围: (10-2)*10+0=80 到 (30-2)*10+99=379
  C6:75DE(food_produced, city) → 写入offset $4D
```

#### CE:720D - 收获标志设定
```
$53 = 收获标志位 (16-bit, C6:771E = ORA设置)
3个指针表 (每表4个16位条目):
  Table A at CE:D5DD: [$2000, $1000, $4000, $8000] → 成功时OR进$53的标志
  Table B at CE:D5E5: [$0002, $0001, $0004, $0008] → 次要条件检查
  Table C at CE:D5ED: [$0020, $0010, $0040, $0080] → 首要条件检查

harvest_base = C6:649A(city) / 5 + 15 = commerce / 5 + 15
  → 范围: commerce 0→15, commerce 200→55

4轮循环 (i=0 to 3):
  1. flag_C = Table_C[i]; C6:7BD2(flag_C, city) → 检查$53是否有此位
     C1:F62A → NOT → 如果位已设则跳过
  2. 如果位未设: flag_B = Table_B[i]; C6:7BD2(flag_B, city) → 检查次要条件
     C1:F62A → NOT → 如果次要条件不满足则跳过
  3. 如果通过: C1:0D2F(harvest_base) → 概率检查 (harvest_base%)
  4. 成功: C6:771E(Table_A[i], city) → OR标志位进$53

保底 (CE:72F6-7323): 如果4轮全部失败:
  随机选一个Table_A条目(C1:0D81(4)) → 强制设置该标志

含义: 每个城市每年至少获得1个收获标志(最多4个), 商业越高成功率越大
```

### CE:7620 - 登用 / 埋伏 报告链

CE:7620 是年度事件/报告处理，不是城市税收或自动收入公式。

在 CE:73A4 所引用的字符串附近（如 CE:D5F5）可以直接解出 Shift-JIS 文本，例如：

- `"%s様、\nこの者を登用%s"`（主公/大人，这个人要不要登用…）
- `"埋伏先から戻ってきました"`（从埋伏地点回来了）
- `"%sで埋伏中の\n%sからの報告です"`（来自在某地埋伏中的某人的报告）

因此 CE:7620/CE:73A4 应视为 **年度事件/报告处理（登用询问 + 埋伏相关对话）**。

```
循环城市 (0 to 42):
  C6:77EF(city) → 检查城市条件 (true → 跳过)
  C6:5D05(city) → 获取城市首个武将ID → officer_id

  循环武将链 (通过 C9:4B8E 取 next_officer):
    C1:F63A(officer_id, -1) → officer_id == $FFFF ? (是→结束/跳过)
    C6:780F(city) → 分支模式 (事件/报告的不同路径)

    模式A (C6:780F返回true):
      CE:7524(officer) → 生成“可用条目”列表
        - 内循环 0..20（最多21个槽位）
        - 通过 D2:81C1 / D1:D651 / CD:8389 等检查筛选
        - 将条目编号写入 WRAM 列表 7E:5B93
        - 返回数量 count（$00）

      50%概率 (C1:0D81(2)) → 选中一个条目 → CE:73A4(条目, officer)

    模式B (C6:780F返回false):
      - 以 C6:6203(city) 取 city[$17]（字段含义未知），然后 cmp value_table
      - CD:82BF / C9:507F / CD:ACFC / CD:8389 等组合条件 + 概率
      - 命中后同样调用 CE:73A4

CE:73A4:
  - 构建对话/窗口（C3:*）
  - 调用数值输入UI：C8:7F60(..., $0FA0=4000)
    *该例程是“输入/确认”，不是经济公式*
  - 后续效果由更深层例程处理（CD:913E / CD:92F5 等）
```

CE:7620 不增加税收或武将税；城市金收入来自 CE:720D 收获标志。

### 武将状态恢复 (CE:C5CA)
```
recovery = min(current + 30, 100) — 上限100
```

### 叛乱 (D0:50BC)
```
条件: 低忠诚 AND 低开发 AND 兵力 >= 1000
概率: 50% (PEA $0032 → C1:0D2F)
叛军 = 100 + random(0..399) → 范围[100, 499]
```

### 随机事件概率 (D0:52B4)
```
30% 主要季节事件 (C1:0D2F($001E))
20% 治水衰减 (C1:0D2F($0014))
30% 干旱 (C1:0D2F($001E))
20% 疫病 (C1:0D2F($0014))
25% 丰收奖励 (C1:0D2F($0019))
```

### C6 城市运行时结构体偏移表
```
Offset | Size  | Read      | Write     | Add       | 字段
$17    | 8-bit | C6:6203   | C6:6235   | -         | 城防(攻城判定用; 0xFF=无城墙?)
$18    | 8-bit | C6:62DE   | C6:62F4   | -         | 开发(development)
$19    | 8-bit | C6:63BC   | C6:63D2   | -         | 治水(flood_control)
$1A    | 8-bit | C6:649A   | C6:64B0   | -         | 商业(commerce)
$1B    | 8-bit | C6:6578   | C6:660D   | -         | 技术/内政 base (tech)
$2A    | 8-bit | C6:6D56   | C6:6D6C   | C6:6D8A   | 年度开发基准率
$2B    | 8-bit | -         | C6:6E44   | C6:6E62   | 年度辅助率
$2C    | 8-bit | C6:6EFB   | C6:6F11   | C6:6F2F   | 土地评级
$2D    | 8-bit | -         | C6:6FDE   | C6:6FFC   | 人口评级
$2E    | 8-bit | C6:7095   | C6:70AB   | C6:70C9   | 食物评级
$4D    | 16bit | -         | C6:75DE   | C6:75F1   | 食物产量
$53    | 16bit | C6:774F   | C6:771E(OR)| C6:7733(AND)| 收获标志位
```

### D0 debug符号
```
D0:4D0E dbg_SET_ENSHOU    → 设置援军表
D0:603B dbg_TAIKI_HAIC    → 每回合配置处理
D0:604F dbg_ENGUN_HAIC    → 援军配置处理
D0:BFB8 str_EVERYTURN2    → "EVERYTURN2"字符串
```

---

## 随机事件 (D0:52B4)
```
D0:52B4 (EVERYTURN2子函数) - 全部6个事件，均为负面衰减:

  Event 1 (D0:52C0): 30% 人口衰减
    C1:0D2F($001E) = 30%概率
    条件: population >= $01F4 (500)
    效果: pop -= C1:070C(isqrt(pop)) / 5   [C6:5EAC offset $0F]

  Event 2 (D0:5313): 20% 秩序衰减
    C1:0D2F($0014) = 20%概率
    效果: loyalty/order -= 1               [C6:67C9]

  Event 3 (D0:5330): 30% 农业衰减
    C1:0D2F($001E) = 30%概率
    效果: agriculture(development) -= 1    [C6:6373 offset $18]

  Event 4 (D0:534D): 20% 治水衰减
    C1:0D2F($0014) = 20%概率
    效果: flood_control -= 1               [C6:6451 offset $19]

  Event 5 (D0:536A): 100% 商业衰减 (每回合无条件)
    无概率检查，直接执行
    效果: commerce -= 1                    [C6:652F offset $1A]

  Event 6 (D0:537B): 25% 技术/内政基础衰减
    C1:0D2F($0019) = 25%概率
    效果: tech/base -= 1                   [C6:660D offset $1B]

  重要: 无任何正面事件(无祥瑞/丰收/通商)。
  所有事件均为城市属性的自然衰减机制。
  不主动建设的城市会逐渐衰败。
```

---

## 战斗 AI

### 22. 战斗AI撤退 (CB:25DC RUN_AWAY)
```
CB:25DC LCB_25DC:
  1. D1:78D0(active_unit) → forced retreat flag
     if true → immediate retreat (dbg_RUN_AWAY_2695)

  2. LDA $7E46A8 → compare with active unit
     C1:F63A equality check → escape zone proximity

  3. If not at escape zone:
     C9:4D1D(unit) → composite_stat (martial + int modifier)
     PEA $005A (=90)
     PEA $0000
     C1:0C26(90, 0, &stat) → stat = max(stat - 90, 0)
     stat AND #$00FF → retreat_chance%

  4. C1:0D2F(retreat_chance) → probability check
     success → dbg_RUN_AWAY_2653:
       D1:67FF(unit) → read morale
       D1:735A(morale, unit) → set morale to 0
       CF:6B09(0, unit) → post-retreat processing
     fail → return 0 (no retreat)

retreat_chance = max(composite_stat - 90, 0)%
```

### 23. 战斗AI计略选择连锁 (CB:B710-B878)
```
顺序连锁 (fallback chain, NOT score-based):
  1. RAKURAI (CB:39F2) → target via CB:12E5 → C7:CD59
  2. KYOHOU  (CB:3A25) → same target → C7:D296
  3. DOUSHIUCHI (CB:3A5C) → target via CB:11BF → C7:A3B5
  4. RAKUSEKI (CB:3A9B) → target via CB:13AE → C7:B686
  5. KONRAN  (CB:3AD5) → target via CB:1283 → C7:9E74
  6. RENKAN  (CB:3B0C) → target via CB:1338 → C7:C5F7
  7. BASEI   (CB:3B43) → target via CB:1338 → CA:99BA

各target finder共通模式:
  1. C7:xxxx(unit) → check pre-condition (terrain/weather/type)
     if fail → return $FFFF (no target)
  2. D1:7223(target) → intelligence-like value
  3. value * 7 + 5 → initial_probability%
     C1:0D2F(initial_prob) → if fail → return $FFFF
  4. CB:1108(target, threshold) → success rate check
     threshold = $005A(90) for some, $0078(120) for others
  5. CB:0133(func_table_ptr) → dispatch to execution
```

### 24. 计略成功率检查 (CB:1108)
```
CB:1108(target_unit, threshold):
  1. D1:7180(target) → target_stat (AND #$00FF, 0-255)
     store at $7E29C5

  2. C1:F727(target_stat, $0046=70):
     if target_stat >= 70 → skip to LCB_1156 (auto-proceed)

  3. If target_stat < 70:
     D1:7223(target) → int_value
     int_value <<= 2 (ASL x2 = *4)
     score = target_stat + int_value * 4
     abort_chance = 100 - score  (SEC; LDA #$0064; SBC)
     C1:0D2F(abort_chance) → if success → abort (STZ $00; RTL)
     if fail → proceed to LCB_1156

  4. LCB_1156: Continue with stratagem execution
     D1:6B03(target) + 7 → distance adjustment
     D1:7223(target) → intelligence comparison
     subtract and compare

常数:
  $0046 = 70 (auto-proceed threshold)
  $0064 = 100 (probability base)
  $0007 = 7 (multiply factor in target finder)
  $0005 = 5 (addend in probability)
```

### 25. SFC战略AI攻击概率 (D0:5878)
```
D0:5878 LD0_5878 (within TAIKI_HAIC dispatch):
  LDA $7E3E00      → num_forces (incremented at CE:C948 per force)
  DEC A; DEC A; DEC A → num_forces - 3
  STA $00
  LDA #$0005; STA $04
  JSL C1:F299       → $00 = (num_forces - 3) * 5
  CLC
  LDA #$0014 (=20)
  ADC $00            → attack_chance = 20 + (num_forces - 3) * 5
  STA $03,S
  PHA
  JSL C1:0D2F       → probability check
  → if success: JSL D2:5CFE (execute attack)

Formula: attack_chance% = 20 + (num_forces - 3) * 5
  3 forces: 20%
  4 forces: 25%
  5 forces: 30%
  6 forces: 35%
  7 forces: 40%
  8 forces: 45%

D0:BE59 decision table (4 entries, 1-byte stride):
  [0x01, 0x00, 0x02, 0x00] → action type codes for D2 dispatch
```

## 主要函数入口

### 经济系统
- **年度经济入口**: CE:853E (从D3:41B6调用, 年初处理)
- **食物生产**: CE:70C5 + CE:71D0 → (food_rating-2)*10+rand(0,99)
- **收获标志**: CE:720D → commerce/5+15, 4轮概率
- **登用/埋伏 报告链**: CE:7620 → CE:73A4 → C8:7F60(上限4000) + CD:913E/CD:92F5
- **年度率波动**: CE:6C1D($2A=13±3,$2B=6±3), CE:6E71($2C=25±6,$2D=35±6)

### 内政命令 (C5 bank)
- C5:8F86: 5类型 gate/effectiveness（base = C6:6578(city_id) 读取 city[$1B]；base/5~7 或固定 1）
- C5:9074: 技能加成版（raw = base/10 + isqrt(bonus), cap 35/45/50；bonus = C9:4E35(officer)；has_skill 时 bonus×2）
- C1:F68B: less_than比较 ($00<$04→1, ≥→0)

### 人事命令 (C5 bank，C 编译的 BRK 调用)
- 没有 debug 符号名
- C5:99xx-9Axx区域有C1:0D2F概率检查+C9:4E35属性读取

### 军事命令 (C8 bank，C 编译)
- C8:1994: **0-9数字位循环(含借位/进位) + UI写入**
  - 证据：在C8:19D5加载#$0009作比较，上溢时回到0；另一路在0时回到9（典型数字输入递增/递减）
  - 作用：用于数量输入UI（如征兵/调度等），并非战斗或训练数值本身
- C8:2D73: 被CA:C320(一骑讨)调用
- C8:0A6B: 被CA:C515调用
- C8:7F60: 被CA:C598调用
- 征兵的已知入口是 C8:5940。

### CA bank 攻击包装器
- CA:A58F: MVATK_ENEMYNORMAL → PEA 0,0,1 + JSL CA:A362
- CA:B1A6: MVATK_ENEMYISSEI → CA:AE60检查 + 直接调用CA:A58F (无独立倍率)

---

## 命令与年度处理一览

### 战斗
- 士气：被攻击一方的 morale 归零（`D1:735A`），编队再减 `rand(3)+1`（`D1:6E23`），攻击方不变；没有 miss（`CB:2B4E` 直接调用 `CA:A58F`）、没有暴击、
  没有地形防御减算，阵型没有独立倍率，相克取 `abs(type 距离)`。
- 初始士气与训练都是 75（`D3:5EFD`），`CF:5354` 从战略地图复制到战斗单位；`CA:A362` 使用 combat_power，不用 attack/defense 栏。
- 移动力：骑兵 5（`CB:16E8`），其他 3（`CB:16EF`）；骑兵判定 `D1:8F3A` 查位图 `D1:E1F0`，skill_byte 不小于 90。
- 待机 `CB:3B6A` 经 `D1:6824(0, unit)` 清 offset `$16`，不清 `$17`；`CB:14AA` 的恢复概率为 `(100 - leadership)%`，成功时 `CA:9379` 把 morale 归零。
- 状态是数值计数器：`D1:6930` 写入 50，只在战斗中递减（`CA:6CAD` 减 `(iter+1)*7`，`CA:B88E/B8C8/B913` 减 `value*5`），没有每回合的自动递减；
  `CA:BDCC` 以 `100*atkStatus/(atkStatus+defStatus)` 影响战斗，`CA:C28B` 在 status 非零时阻止或修改攻击。
- 連環火伤一次性 `4096+8192`，没有持续伤害。城门 HP 三段，每段 `65+rand(15)`（`CF:1E44`）；攻城判定 `C5:BEDC` 要求 def 不为 `$FF`、wall_flag 非零、士兵大于 2048。

### 命令公式
```python
# develop/commerce/flood_ctrl/fortify: C5:8F86/C5:9074/C5:9203（base=city[$1B] via C6:6578, bonus=C9:4E35, turns=clamp(param,...)+1），见 §10-11b
# recruit:    C5:995D → politics/3 or (politics/9)*2, C5:B801→C9:5BBF(0,id)→loyalty=0
# conscript:  loyalty_drop = 5 - digit_count(value) (C8:2479)
# conscript: food_cost = actual // 2 (D1:5FE2/D2:591C LSR A, 日版美版指令相同)
# train:      D0:SET_ENSHOU → chance=[30,40,40,25,20,5,0], increase=rand(0,2)+4
# reward:     C5:B60C→AD08, tier-based: +10(charm>=80) or +3(fallback), 10%×2 fail
# give_food: loyalty_gain = amount//500+1 (C8:59AF ÷10 + C8:59D9 INC, 日版美版指令相同)
# alliance:   D0:6AB0→C5:BE95, relations/30+charm/20%, +5 relation
# trade:      D0:6AB0→C5:C413, charm>=50?charm/5:0 gold, +3 relation
# threaten:   D0:6AB0→C5:CB2B, (martial+leadership)/2, 3-tier
# spy:        C5:D5FD, intelligence/2 + 30%, expose intel/pop/soldiers
# incite:     C5:D8C2, intelligence/3%, loyalty_drop=rand(0,14)+1
# sabotage:   C5:DB5C, intelligence/4+10%, development-=rand(0,4)+1
# peace:      C5:C81E, relations>=-20? +10 relation, 50% base
# gift_officer: C5:CE58, charm/3+20%, loyalty-=rand(0,9)+5=[5,14]
# N/A harvest:   NOT a ROM command - CE:70C5/71D0 is automatic annual processing
```

### 年度与回合公式
```python
# 年度经济: CE:853E
# 每回合: morale+5, food_consumption
# 叛乱: D0:50BC, 50%, [100,499]
# 随机事件: D0:52B4  - 6个事件全为负面衰减:
#    30% pop -= isqrt(pop)/5 (C6:5EAC)
#    20% loyalty -1 (C6:67C9)
#    30% development -1 (C6:6373)
#    20% flood_control -1 (C6:6451)
#    100% commerce -1 (C6:652F, 每回合无条件!)
#    25% tech -1 (C6:660D)
# COM俘虏: D3:6589→D3:6643 COM势力全部释放, 不登用
```

---

### 15. 战场初始化参数 (D3/C9/CF bank)

#### 初始士气 = 训练 = 75 (D3:5EFD)
```assembly
; D3:5EFB → D3:5EFD: Default initialization for battle units
D3:5EFD: LDA #$4B         ; 75
D3:5EFF: STA $7E3C42      ; training = 75
D3:5F03: LDA $7E3C42      ; reload 75
D3:5F07: STA $7E3C43      ; morale = 75
; Then calls D3:5C4F (display setup) and C9:24F0 (unit init)
```

#### 战斗单位写入 (C9:27C5)
```assembly
; C9:24F0 iterates units, for each active unit:
C9:27BA: LDA $7E3C43      ; read morale global (=75)
C9:27C5: JSL $D16737       ; D1:6737(unit, morale) → write to offset $14
C9:27CB: LDA $7E3C42       ; read training global (=75)
C9:27D6: JSL $D16769       ; D1:6769(unit, training) → write to offset $15
```

#### 战略地图复制 (CF:5354)
```assembly
; CF:5354: 从战略地图复制属性到战斗单位
morale = D1_6719(source)    ; 读取战略地图士气 (offset $14)
D1_6737(battle_unit, morale) ; 写入战斗单位
training = D1_674B(source)   ; 读取战略地图训练 (offset $15)
D1_6769(battle_unit, training) ; 写入战斗单位
```
**战斗单位从战略地图继承士气/训练值。**

#### CF:4776 = 精灵坐标 (非属性值!)
```assembly
; CF:4751-483F: 单位精灵的地图放置位置
; 这些是像素X/Y坐标, 由C0:8003系统API(图块渲染)使用
; 野战: 攻方X=80, 守方X=112, Y=79
; 攻城: 攻方X=idx*2+64, 守方X=min(idx*2+96,106), Y=79
```

#### CF:2672 = 城防初始化 (非单位士气)
```assembly
; CF:2672: 守方驻防初始化 (从CF:3385战斗中调用)
CF:2678: LDA #$0014  ; $01,S = 20 (征兵基础)
CF:267D: LDA #$002D  ; $03,S = 45 (阈值)
CF:2682: LDA #$004B  ; $05,S = 75 (CF:1E44的基础值)
; CF:1E44写入城市结构体偏移$28-$2E (粮草/攻击/防御/城墙)
; 不是单位士气! 每项=75+random(0..14), 受城市属性上限限制
; 65%跳过概率 (CF:2698 prob(65) → 提前返回)
```

#### 移动力 (CB:16E8)
```assembly
CB:16E0: JSL $D18F3A  ; D1:8F3A读取$7E3DAA技能字节, >>3, 查D1:E1F0表
CB:16E6: BEQ LCB_16EF ; 非骑兵
CB:16E8: LDA #$0005   ; 骑兵 → 5格移动力
CB:16EF: LDA #$0003   ; 其他 → 3格移动力
```

#### 地形移动消耗 (D1:9431 - 复杂系统)
ROM使用3个按兵种分类的地形消耗表: D1:E1FC, D1:E246, D1:E290。
不是一个地形对应一个消耗的简单映射。

#### 骑兵判定 (D1:8F3A)
```assembly
; D1:8F3A: is_cavalry() 函数
; 1. D1:8EF7 水军检查: $7E3DAE != 0 → 返回0 (水军不是骑兵)
; 2. 读取 skill_byte = $7E3DAA & 0xFF
; 3. 位图测试: D1:E1F0[skill_byte/8] & (0x80 >> skill_byte%8)
; C9:5B88推导: skill_byte = 100 - 5*(record[8]&7)
;   等级0→100, 1→95, 2→90 = 骑兵
;   等级3→85, 4→80, 5→75, 6→70, 7→65 = 非骑兵
; 阈值: skill_byte >= 90 → 骑兵
```

#### 攻城判定 (C5:BEDC)
```assembly
; C5:BEDC: 守方城市攻城战判定
; 1. C6:6203(city) → defense_level (偏移 $17)
;    CMP #$00FF → 若defense_level == $FF: 返回0 (无城墙)
; 2. 读取 $7E:6E4B + city_id → 城墙标志字节
;    C1:F61A → 若wall_flag == 0: 返回0 (城墙不存在)
; 3. C6:7705(city) vs PEA $0800 → 兵力 > 2048
;    若兵力 <= 2048: 返回0 (驻防不足)
; 三项全通过 → 返回1 (攻城战)
```

#### 城门HP (CF:1E44)
```assembly
; CF:27DE: PEA $0041 → CF:1E44(base=65)
; CF:1E44: value = base + random(15) = [65, 79] 每段
; 写入5个结构体偏移: $28, $2A, $2C (HP), $2E, $30 (耐久)
; 3段HP之和 = [195, 237]
```

---

## 各 bank 的内容

| bank | 内容 |
|---|---|
| C0 | 系统、解压 |
| C1 | C 运行时库 |
| C4、C5、C8 | 内政、人事、军事命令 |
| C7、D2 | 计略效果、动画、单位信息 |
| C9 | 武将数据与读取 |
| CA、CB、CF | 攻击计算、战斗 AI、战斗机制 |
| CE、D0 | 主循环与年度经济、每回合处理与外交 |
| D1 | 单位字段的读写与计算 |
| D3 | 战斗初始化、俘虏 |

### 26. 俘虏系统 (D3/D0/C9 bank)

#### 攻击胜利时: D3:5D0D (全非君主确定性俘获)
```
D3:5D0D(city, attacking_force):
  1. CD:9907($7E:5845, city, $0400) → 生成防御武将列表
  2. 循环 ($7E:5845, 最多5人):
     a. CD:834C(officer_id) → 君主检查
     b. 君主 → 跳过 (永不被俘)
     c. 非君主 → $7E:3C09[count] = officer_id → 俘获
  3. D3:5E3A: 兵力分配
     city_defense = C6:5FEC(city)
     soldiers = min(300, defense/2 + random(0, defense-1)) / capture_count
     unit_type = random(0, 3) 每人
  4. D3:5EFB: $7E:3C42 = $4B (俘获模式标志)
     C9:24F0 → 将俘获武将分配到战斗单位

结论: 攻击方胜利 → 全部非君主防御武将被确定性俘获
      无随机要素 (C1:0D2F/C1:0D81 未使用)
```

#### 防御胜利时: D3:6472 (基于伤害判定)
```
D3:6472(pre_battle_defense, city, loser_slot, attacker):
  post_defense = C6:5FEC(loser_slot)
  half_pre = pre_battle_defense / 2    ; LSR A
  captured = C1:F68B(post_defense, half_pre)  ; lt_u16: post < pre/2?

  俘获条件: post_battle_defense < pre_battle_defense / 2
  → 战斗中防御减少50%以上 → 俘获
  → 减少不到50% → 逃走
  → 确定性判定 (非随机)
```

#### 登用菜单: D3:632B / C8:2D39
```
D3:632B(tier, city, attacker):
  C8:2D39(menu_id, 3, $7E:5745) → 显示登用/释放菜单
  menu_id = $0B (tier > 1) 或 $0A (tier <= 1)

登用: C9:675D(1, officer_id, city) → 配属
      C9:5BBF(0, officer_id) → 忠诚=0   始终忠诚0

释放: D0:13B1(officer) → city=$FF, force=$FF, ruler=$FF
```

---
