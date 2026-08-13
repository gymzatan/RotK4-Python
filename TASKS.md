# 当前闭合任务清单

本文件是实时任务账本，只描述当前状态，不记录变更历史。每轮实现结束前都必须
更新本文件。

## 每轮必须遵守的流程

开始时：

1. 阅读 `PROJECT_STATUS.md`、`docs/REMAINING_BOUNDARIES.md`、本文件和相关技术文档。
2. 从总账选择一个有共同依赖的连续工作组，不把单个小 helper 当作独立交付。
3. 用该工作组、预期证据、预计修改文件和验证命令替换“当前迭代”。
4. 确认同时启动的作业相互独立。

进行中：

1. 改变行为前先取得 ROM 地址或运行时状态证据。
2. 不添加猜测的 fallback。
3. 除非 ROM 证据证明需要修改，否则保持 RNG 调用次数和顺序。
4. 每个新闭合分支都要有 focused fixture。
5. 实现变化时同步更新相关文档和唯一技术事实源。

结束前：

1. 记录实际通过/失败输出，不记录预期结果。
2. 只有明确验收条件全部满足后，才能把任务移入“已闭合边界”。
3. 删除过时说法，不追加历史。
4. 不留下失真的“进行中”状态。
5. 子系统状态改变时更新 `PROJECT_STATUS.md`。

## 当前迭代

- 本轮连续工作组已闭合特殊势力自动外交 `0x08015E20 -> 0x0800CF40/0x0800D130 ->
  0x0809DCCC -> 0x0809CB98 -> 0x0809CA70 -> 0x080C6478`。范围同时包含公共 COM 的
  显式输入桥、原子化暂停/恢复、shared gameplay/UI result tail、上层 force/month 调度
  阻断及恢复；总账相邻两项已勾选，当前为 `open=121, closed=2, total=123`。
- ROM 直接证据固定 `0x0800D05E/0x0800D060`、`0x0800D334/0x0800D336` 对
  `0x0809DCCC(1)` 的同步 BL，以及 `0x0809CB98 -> 0x0809CA70 -> 0x080C6478`。
  `0x0800D028 -> 0x080A140C(0,0)` 及 `0x0800D030..0x0800D03C` 另固定自动进物的
  前置零结果直接返回：该分支不暂停；只有实际到达 shared UI 才等待输入。shared UI 未
  返回时不提前执行关系、同盟、result-force clear 或 wrapper return。
- 公共 COM 保存 staged scratch/使者/target、outer planner、cadence、city buffer 和 RNG token；
  无输入、部分输入、错误 force 或错误 RNG 均保持原暂停。完整 bundle 先在 state/RNG 副本
  预检，aggregate pending 归零后才提交一次；恢复消费 pre-shared trace，不重跑 wrapper
  prefix、planner、tribe decay、front gate、候选构建或已消耗 RNG。TurnManager 与 GameLoop
  均保存 force-order index，暂停时不推进月。
- 实际验证：low-level atomic tail 与 public/TurnManager/GameLoop focused audit 通过；完整
  `strategic_ai_audit.py` 新增项及之前 `226` 项通过，在第 `227/228` 项仍因既有 exact
  `0x1F8` current-battle work fixture 缺失停止；save/schema `4/4`；source-only 仍为
  py_compile `68/68`、package import `68/68`、entrypoints `14/19`，失败五项未变化。
- 下一连续工作组领取总账相邻的 target-slot/war integration 三项：`0x0800FF0C` 同初态同
  RNG 模拟器逐月差分、`0x0808F630 -> 0x0808E2AC/0x0808F480` 全失败支，以及
  `audit_active_war_slot_launch_decision_0808f1d8` 的 exact `0x1F8` fixture。三项共享 slot
  生产/消费与战争入口依赖，不拆成单个 fixture 或单个 helper 提交。

## 协作仓库状态

- 私有仓库：`https://github.com/gymzatan/RotK-GBA-Decompilation`
- 工作分支：`main`
- 协作者账号为 `madeye`；邀请是否已经接受，以 GitHub 仓库设置中的实时状态为准。
- 当前干净树包含完整选定 Python 重建源码、测试、CSV 数据和当前文档。
- 禁止把旧工作区批量复制进本仓库。

## 开放任务

完整、可勾选且具验收规则的开放任务只维护在
[`docs/REMAINING_BOUNDARIES.md`](docs/REMAINING_BOUNDARIES.md)。任何后续工作必须先从
该总账领取；下列章节仅是当前几个高层工作组的辅助摘要，不能据此省略总账中的战略
非战争 COM、玩家命令、战争结算、runtime/save/RNG、UI/硬件、音频或验证基础设施边界。

### 实现独立城市转属事件与干净日志

状态：direct-caller 分类已闭合；独立事件执行与长期日志开放。

已知证据：

- `0x08092564` 的直接 caller：`0x08012946`、`0x08015338`、
  `0x08092C3A`。
- 第一处属于普通 COM 同归属转移路径，并在 `0x0801256C` 拒绝 owner mismatch。
- 后两处属于玩家/命令/UI 移动路径。
- `0x08010BA4` 通过 `0x08010B08` 排除驻将数小于等于一的异 owner 城，并且
  不能到达 `0x0809ACA0` 的 selector-count-one 城市转属特例。
- `0x080AC004` 其余直接 caller 是 `0x0800997E`、`0x08051FC2`、
  `0x080666DA`、`0x0806712E`、`0x0808B794`、`0x0809AD7E`、
  `0x080A0764`；已分别分类为共享首将插城、旗揚げ、两种周期叛乱、攻方胜利、
  单驻将登用特例和劝告吞并。
- `0x08009924` 的 17 个 direct caller 已按迁移、登用、俘虏、旗揚げ、战后、
  周期事件、剧本设置/读取和外交上层族划分。

所需工作：

- 按各自地址边界实现尚未 Python 化的周期叛乱等独立事件本体。
- 对长时间运行中的每次城市归属转换写入 caller/event 身份明确的干净日志。
- 保持战争结算、放浪、登用、初始化、玩家命令和 COM 调度的事件身份，不把
  非 COM 路径误归为 COM 占领。

禁止方案：

- 没有 ROM 证据，不得在 faithful `allow_war=True` COM 路径中重新启用
  `_decide_neutral_expansion`。

验收条件：

- 每个尚未实现的独立事件有地址级文档和确定性 focused fixture。
- strategic smoke 在合法本地 fixture 齐备时通过。
- 长期玩家日志中的每次城市转属均能映射到已分类事件，不泄漏内部地址。

### 闭合战略目标规划的长期验证

状态：caller、月度 cadence、mask/filter、单势力 planner 调用和 fixed-seed
多年 Python target-slot 结果已闭合；模拟器逐月对比开放。`0x0808937C` 是
scenario random setup，不是 candidate table。

所需工作：

- 与模拟器相同初态、相同 RNG 序列逐月比较 target mode、目标势力和目标城市。

验收条件：

- fixed-seed diagnostics 中的 `slot_first`、`slot_last`、`slot_uniques`、
  `target_modes` 和 `selected_targets` 全部可解释。
- `com_builtin` 中不存在发明的 repointing heuristic。
- 多年运行由已重建 planner 驱动。

### 闭合战场 COM 决策

状态：根 action-class priority、enemy-side `0x08026BA0`、friend-side `0x08026EC4`、
共用候选器、`0x08025BC0` 接敌移动、escape `0x08025F30`、current-cell relocation
`0x080260CC`、shared attack `0x08026944(flag)`、shared auto duel
`0x08026A84 -> 0x08024984 -> 0x08023EC4 -> 0x0802AA98` 和自动突击
`0x080267EC -> 0x08024934 -> 0x08023D2C -> 0x0802975C` 已闭合；其余下层仍使
子系统级开放。

所需工作：

- `SET_TURNTBL -> current-mode auto/delegated runner` 的模式顺序、候选稳定降序、
  skip gate 和 readiness action-end 已闭合；继续闭合其余 `HCOM_SYORI` 外层尾部。
- 保持 `0x08022FA8` 三颗 precheck、class/primary 分流和五条 ladder 的已闭合顺序；
  其余工作按总账的远程/发石、火计与六计略、precontact movement、撤退、HCOM tail、
  决战 continuation 连续工作组收口。
- Q09 的原生脱离接触分支与受阻接触攻击夹具已闭合；不得把它或自动突击、自动单挑、
  shared attack 重新包装成新调查项。
- 每个未勾选工作组统一证明候选、评分、apply、失败、tie-break 和 RNG，不把场景活跃度
  当作 ROM 规则证据。

验收条件：

- 每个 COM action 都带地址支持的 decision trace。
- 固定 snapshot 产生确定性 action sequence。
- tactical regression 覆盖接触、远程、攻城、计略、撤退和无行动状态。
- 已覆盖 fixture 与模拟器比较时，没有无法解释的 action class 或目标差异。

### 完成玩家可见事件日志

状态：子系统级开放。

所需工作：

- 使用 `docs/LOGGING_REQUIREMENTS.md` 的 schema。
- 接入年结、战略、外交、城市、武将、战斗、俘虏和 force lifecycle 的可见
  事件。
- 干净日志只保留 simulation input 与玩家可见输出。
- diagnostics 写入独立 debug artifact。

必须覆盖的事件族：

- 灾害和年度事件。
- 其他势力的同盟、停战、宣战和外交。
- force collapse、继承、君主/武将死亡。
- 俘虏、释放、登用、投降和移动。
- 城市归属和太守变化。
- 战争发起、战场行动、撤退、结果和俘虏处理。
- 定时任务完成和玩家可见报告。

验收条件：

- 每个事件族都有文本和结构化记录 fixture。
- actor 或 target 名称不截断。
- 玩家日志不含内部评分、raw state、Python 字段名或 ROM 地址。
- 一年日志和完整运行日志都通过 log audit。

### 完成通常/上级难度重建

状态：开放。

所需工作：

- 找到 difficulty byte 的每次读取。
- 分类它对经济、训练、命令、战略 COM、战场 COM、事件和呈现的影响。
- 添加固定状态的 paired fixture。

验收条件：

- 每个已知难度分支都有地址文档。
- paired test 显示预期差异，且无关状态保持不变。
- 两种难度生成等价口径的策略矩阵。

### 完成外部自动玩家策略

状态：开放；等待上述 GBA COM 边界稳定后再做。

所需工作：

- 明确并强制执行 player-visible 或 omniscient 信息边界。
- 记录战争评分和每个 policy module。
- 覆盖补给、中立城接收、城市轮换、训练、制造、治水、防御和路线规划。
- 外部决策与 GBA COM trace 必须清楚分离。

验收条件：

- 信息边界有测试。
- 评分输入只进入 debug artifact，不进入玩家日志。
- 所有剧本和初始君主在既定策略下完成，或产生可分类、可复现的失败。

### 运行最终策略比较矩阵

状态：等待 COM、日志、难度和外部策略闭合。

矩阵必须包含：

- 全部剧本。
- 全部初始君主。
- `com_builtin` 与 `player_fast_unify`。
- 通常与上级难度。
- 剧本支持时同时覆盖史实与假想模式。

输出要求：

- 每次运行各有一份 Markdown 和结构化报告。
- 文件名包含剧本、君主、策略、难度和历史模式。
- 汇总胜率、timeout、月份、战斗、行动、城市和事件数量。
- 明确声明外部策略不是 GBA COM。

生成报告属于 release artifact 或本地输出。除非维护者明确选择少量 canonical
fixture，否则不得把完整矩阵提交到源码仓库。

### 闭合剩余 UI 与硬件边界

状态：超出当前战略/战争阶段，仍然开放。

所需工作：

- 输入 callback 和 retry/cancel 状态机。
- tilemap、text-object、OAM、palette、DMA、VRAM 和 frame timing 副作用。
- 注册、启动、存储和 transition 流程。
- emulator differential fixture。

验收条件：

- 每个边界分别闭合，并给出明确 raw-state input。
- 不用 generic presenter fallback 代替未解码状态。

## 已闭合边界

详细范围和排除项以 `PROJECT_STATUS.md` 为准。当前已闭合或局部闭合内容包括：

- shared auto duel 已按 `0x08026A84` wrapper、`0x08024984` picker、
  `0x08023EC4` scorer 和 `0x0802AA98` ratio score helper 连续可执行；玩家目标枚举
  与 COM scorer 分离，RNG 顺序、三段分数门、非相邻 chance/side gate 和显式
  `0x0802AFBC` challenge 输入都有 focused raw fixture。该闭合不代表其余 battle
  command picker 或整个战场 COM 完成。
- `0x0805815C` 以 class `1/2/4/5` 作为 selected actor 的严格路径已逐类闭合；
  no-city 子矩阵对 actor 为/不为所属势力首将均有 fixture，selected-city、support、
  取消与 supply 子矩阵使用 ordinary actor：
  `0x08058EE8 -> 0x0805C558 -> 0x0805815C` 的非零 class 分派、runtime-B
  `+0x1A`、各自 current-city mode head、`0x0803FF80` side、首轮/后继 `r3=0/1`、
  通用 `0x08057A20 -> 0x0805E788 -> 0x08009040` force-head/ordinary no-city apply、人工
  selected-city action-end/`0x080572A0`、同侧 `0x08057F54` support 和 result
  `[5:7]` 均有逐类 raw fixture。force-head 子支另固定
  `0x0805E42E/0x0805E530/0x0805E584/0x0805E590` 的 class/head/side-completion 链。
  class `1/2` 写 `01 02`，class `4/5` 写 `00 02`；
  两类人工取消逐类零写，supply bit `0x0040` 逐类按 class/side 搬运全部 food 并 cap `9999`。
- 共享 strategic COM turn entry。
- force target-field 读取和 force-collapse target cleanup。
- `0x0808E2AC -> 0x08015DEC` target-city resolution。
- `0x0808F100` source-city filtering。
- faithful COM 排除旧 neutral expansion shell。
- 普通 COM 调动 `0x0801A072 -> 0x08012968 -> 0x0801256C -> 0x08012946
  -> 0x08092564` 在 owner mismatch 时拒绝目标，不接收中立/空城。
- 跨归属 COM 登用 `0x08015E20 -> 0x0801621C -> 0x08010BA4` 的候选、邻城、
  携带资源、成功/失败 apply tail 与 action-mark 已闭合；该入口不能到达
  `0x0809ACA0` 的 selector-count-one 城市转属特例。
- `0x080AC004` 的七个 direct caller 与共享 `0x08009924` 的 17 个 direct
  caller 已按真实事件族、参数 bridge 和 early gate 分类；公共 owner-transfer
  状态写入已有确定性差分，但独立上层事件本体不因此视为全部实现。
- `0x0808ACD4` 放浪 flag-raise target selection。
- `0x0808AE54` 放浪 landing selection。
- CITY 四领域 editor 在声明范围内闭合。
- active-war launch gate、formation staging 和 carried-resource initialization
  在声明范围内局部闭合。
- `0x080635F0 -> 0x08062EA0/0x08062F74 -> 0x0801A11C` 月度势力顺序、
  `0x020106A0` 缓存、`0x02013506/0x02013507` resume/order、200 次洗牌 RNG、
  `0x0800FF0C` 外层/嵌套 caller 和 `0x0801A4B8/0x0801A4E0` 进度尾。
- `0x0806202C/0x08062260/0x0806212C/0x08062234` 的参数方向、mask 位和全部
  固定 mask caller。
- fixed-seed 六剧本 36 个月 target-slot 回归已锁定 planner、decision、完整 RNG
  请求序列、slot 写入/消费/清理、载入同步及 owned-officer raw 链不变量；排除项
  是模拟器逐月差分，不是 Python 长期结果。
- `0x08097734 -> 0x080097AC/0x08009640` 战前移出、
  `0x0805EA54 -> 0x08009924` 战后插城，以及攻方胜利
  `0x0808B7C4 -> 0x0805EE54 -> 0x080097AC` 清旧链后
  `0x0808B794 -> 0x080AC004` 转属已进入战斗结算。
- 退却选城 `0x08057AA8 -> 0x080A8724` 的 city record<->table 全量镜像同步已闭合：
  `normalize._mirror_city_records_to_table` 逐城把对象 `gba_runtime_raw_record` 的整条
  0x5C 记录镜像进中央 `gba_city_runtime_table_raw`，在 `repair_state_links` 末尾与
  `gba_war_launch_apply` 战斗场景读表前两处调用。ROM 只有单张 city runtime table
  （`0x080A8188`）；Python 把它拆成对象记录（gameplay 直接改的活跃状态）与中央表两份，
  office-slot setter `0x080A8458/0x080A8408`（含 `0x080097AC` 清空離任軍師 `+0x0C`）和金/粮 op
  只写对象，故活跃列漂移。全量镜像使退却选城逐字节相等检查通过；文件级探针证明实际改写偏移恒为
  office/gold/soldiers 列（`{0x0C,0x0D,0x0E,0x0F,0x12,0x13,0x16,0x17}`），结构列
  （`+0x00`、`+0x02/+0x03`、`+0x18`）从不改动。focused guard
  `audit_war_launch_city_record_table_mirror_sync` 固定 normalize 与 war_launch 两条同步路径，
  并断言 office/gold/soldiers 三列发散都被 re-sync。
- `0x080273A8` appear-bushou（援軍/武将出現）apply 的 battle unit runtime-B 镜像
  物化已闭合：`_battle_ai_materialize_appear_bushou_080273a8` 构造 `BattleUnit` 时按
  投影 `flags1a` 设 `battle_runtime_flags1a`（+0x1A）、按官 `+0x17` 设 `wait_recovery`，
  与主部署物化路径（battle_loop 2500-2560）一致；wait-recovery action-ended 谓词
  `0x0805C15C`（`_battle_ai_linked_root_action_ended_0805c15c`）因此接受 appeared root。
  `audit_battle_ai_appear_bushou_080277e4` 延伸断言 appeared unit 的 `+0x1A`/`+0x17`
  与 decoded 官/shell 一致。`0x080273A8` 多 appearing 官的 mode-ring 整合
  （`0x0803FE9C` 单 head 不变量）也已闭合：`0x080273A8` 在 `0x0802778A` 对物化 root
  调用一次 `0x0805A924(root)`，`_battle_ai_mode_ring_link_appear_0805a924` 按该规则以
  未过滤同 class ring 建链（force head `0x08009040` 或 `+0x1A bit 0x20` `0x0805BEA8`
  前插，否则沿 `0x0805A890(+0x0C)` 尾插）并重写整条链 `+0x0C` 镜像，普通援军尾插使
  `0x0803FE9C` 只有一个 head；`audit_battle_ai_appear_bushou_mode_ring_link_0805a924`
  固定尾插/前插与单 head 不变量。
- officer runtime-B object record、中央表与战略 task 属性的战前镜像同步已闭合：
  剧本物化及 `0x0808937C` setup 写表后由
  `_sync_officer_runtime_b_raw_records_from_table` 把中央表整条 0x1C 字节回灌 object
  缓存；`gba_war_launch_apply` 在战略→战斗边界调用
  `_mirror_officer_runtime_b_to_table`，只从属性刷新表的 `+0x03/+0x04/+0x05` 三列，
  再使 object==table，不重打包 `+0x0C/+0x0E/+0x12/+0x14..+0x1A` battle-transient
  列。`audit_officer_runtime_b_record_table_mirror_0805ad1c` 固定全 officer object/table
  相等、task 列属性写回及 `+0x12` 兵力列保持不变；turn regression 已推进过
  `0x080571C8 -> 0x0805AD1C` 的 record/table preflight。
- `0x080273A8` appear-bushou（援軍/武将出現）apply 的 runtime-B 根字段投影同步
  已闭合：`0x08027724` 经 `0x0805AD1C` 写 `+0x12` 兵力；
  `0x08027746..0x0802777E` 从当前战场城市读取 `0x080A9218` 的 `sanzoku` 和
  `0x080A910C` 的 `toboku`，分别经 `0x0805AF0C/0x0805AF6C` 写 `+0x14/+0x15`。
  `_battle_ai_appear_bushou_write_runtime_b_root_fields_08027724` 在 readiness 与 unit
  构造前同步中央表/object 和投影。focused fixture 固定三字段写入、镜像相等、当前城市
  raw 来源与追击 preflight。
- `0x080588EC` 待機武将退却移城已闭合：`0x08058BAC` 的 `0x0800A9E4(0x10)` 待機列表与
  `0x08026590` MAKE_AWAY（ROM 于 `0x08026622` 调 `0x080588EC`）逐个经 `0x080588EC`
  移城，序列 `0x080097AC` 摘链 → `0x0805CD38` 重置 runtime-B → `0x0805BC70(officer,0)`
  设 battle class 0 → `0x0805A924` 接 mode ring → `0x0805746C` 追击/移城 →
  `0x08009924` 插入目标城战略链。
  `_battle_ai_officer_runtime_reset_0805cd38` 按 `0x0805EA54` 已用的重置字节集把
  `+0x12`→0（并 x/y=FF、mode/linked-next=FFFF、`+0x14/+0x15/+0x16=0`、linked-root=self），
  保留 `unit_soldiers`/`+0x08`/`+0x09`/`+0x17`；`_battle_ai_battle_class_set_0805bc70` 置
  `+0x1A=0x0100`；`_battle_ai_retreat_waiting_officer_apply_080588ec` 组合三者，
  `0x08058BAC` 待機路径与 MAKE_AWAY 统一改用它。预备武将因 `+0x12=0` 追击零损失，战略
  兵力随本人移城。`audit_battle_ai_retreat_waiting_officer_apply_080588ec` 固定战略摘链/
  插链、重置字段、镜像相等、`unit_soldiers` 保留与追击 preflight `+0x12=投影=0`。
  瞬态 `0x0805A924`
  mode-ring 接链对 Python 放置无持久影响（无 `BattleUnit`），未单独投影。
- `0x0802F7B4` local-target dispatch 的 automatic 分支候选来源已限制为**战场占据网格**（仅含部署单位）。
  ROM `0x0200F466` 占据网格由 `0x0803E078(officer, present_flag)` 按 `get_unit_xy(officer)` 逐单位写入（部署/移动驱动），
  只反映当前战斗已部署单位，并每场战斗重建；未部署预备武将永不写入。`0x0802F7B4` 的候选表 `id_list`
  由 `0x0804D724 -> 0x0804D368 -> 0x0804D2F0 -> 0x0803DF98` 逐格从占据网格读取，因此候选恒为已部署单位。
  Python `_occupied_by_xy` 删除对 `state.officers` 的第二个循环后，占据集合恒等于 `battle.units`
  （war_launch materialize + appear-bushou 的部署集），陈旧属性的无 `BattleUnit` 预备武将不再泄漏进候选表，
  消除了 automatic 分支 `requires candidate` 崩溃。`audit_battle_occupancy_deployed_units_only_0802f7b4` 固定了该行为。
- `0x080BAF1C -> 0x080BB660/0x080BB714 -> 0x080BB7C8` 的 sentinel 搜索、
  active set/clear、五 halfword raw summary 写回已接入；`0x0804C818` 的
  readiness-to-active 前缀和 `0x08023354` 共用 active action-end 有 focused fixture。
- `0x0804C818` active-summary 后的 owner-human、`0x0200FD28/0x030C`、
  全委任 timed window、confirm 返回与 linked-root `bit 0x10` 清除已接入；
  `0x08040340/0x0804C088/0x0804AF68/0x0804C3FC` 的玩家选择、整轮结束和
  wrapper 已闭合；`0x0804C00C/0x0804C200` 的主 chooser、lazy widget、五项
  secondary command return bridge、cell activation 与 load-success init-work clear
  已接入；`0x0804BC0C/0x0804BD64/0x0804BD8C` 的 overlay、chooser、empty
  move/gate、occupied return 和 shared tail 也已接入。`0x0804BC54` 的同 root、
  敌方 menu、友军 gate/rebind 控制和 BD8C executable bridge 已闭合；其调用的
  `0x08032EF0/0x0802C85C` 两个 dispatcher 已闭合；2C85C 七个具体 handler 与
  32EF0 的 11 个 primary 顶层 wrapper已可执行，其余普通行动选择仍开放。
- `0x0804BC54..0x0804BD64` 完整 body、17 个 Thumb BL 顺序、三类 target、五个
  friendly reject gate、shared-tail `0/1` 和 return `2` selected-root 写入已闭合；
  focused diff 证明 BC54 自身不改 runtime-A/B、init-work、`0x02013500` 或
  route-work。
- `0x08032EF0` 已校正并闭合为 primary-menu dispatcher，而不是动作 apply 本体：
  唯一 caller、`0x08032B44/0x08032C24/0x08032EF0` 三段 body、两张 11-entry
  table、`8/7` 个 BL、visible mapping、command-1 rebuild 和 saved-LR epilogue
  均有 ROM/raw fixture；cancel 内部值与 handler `r0` 都被覆盖，唯一 caller 下返回
  `0x0804BC7F`。11 个顶层 wrapper 的完整 body/BL/caller/nested table/native return
  与 executable state diff 已固定；开放项收窄为出阵 editor/materialize 和其余
  primary 下层本体。
- `0x08055CBC..0x08056388` 落雷九段主体、BL/direct caller、确认、天气与能力 gate、
  caster、目标 scratch/RNG、gameplay apply、presenter 边界和 saved-LR return 已闭合；
  玩家 raw slot 7 与 COM `0x08027960` 共用 `0x080562D4`。零候选只接受显式陈旧
  `0x020106A8[0]`，不实现 fallback。
- `0x0805A528 -> 0x080CBB34` 的 `降伏勧告/開城/和議` 已接入三条 executable
  handler。21 段 body、逐段 BL、全 ROM caller、使者 10% `rand(100)` gate、
  `0x08071500(0)` 和显式陈旧栈、三套概率、支付、selector `1/5/6`、资源/结果/
  action-end 与 `0x080572A0` 延迟插城边界均有 focused raw diff。取消、拒绝、
  无城市、资源不足和缺失输入不选 fallback。
- `0x08058EE8 -> 0x08057008` 即时撤退已接入 executable handler；
  `0x08057008/0x0805ECA4` 两段完整 body、BL、全部 caller、saved-LR、human/
  nondelegated 确认、root-active mode-ring、单 selected、`0x0805C194` action-end、
  members-first/root-last 的 `0x0805EA54 -> 0x08009924` 战略插城和全状态差分均有
  focused fixture。取消零写，不读取城市/目标 fallback，不结束 mode/round/battle。
- `0x08058EE8 -> 0x08058E28` 已接入严格二级分派：完整 `0x60`-byte body、唯一 caller
  `0x08058F28`、五个 BL、三处 `0x0200FA3C` literal 和 saved-LR return 均已固定。
  class 非零进入已声明的 class `1/2/3/4/5` `0x0805815C` tail；class `0` 按
  runtime-B `+0x1A bit 0x20` 分到
  `0x08058D70/0x08058330`。`0x08058330` 的 `0xA0`-byte body、八个 BL、菜单取消、
  非零选择无候选 presenter return、非零选择有候选到已声明 `0x0805815C`，以及菜单结果
  `0` 的 `0x0805B044 -> 0x0805C194 -> 0x0805ECA4` 已闭合；后者精确清 readiness、
  置 action-end、members-first/root-last 战略结算和战场位置退出，不改 facing、target/
  hit/damage/contact、route-work 或 RNG。`0x08058D70` 的无候选与菜单 `0xFFFF` 取消
  已按零 gameplay 写入执行。菜单非零的 `0x0805899C` 已接入人工/自动选城、显式
  `0x080AF9BC` 返回与独立 bitmap、逐项 `0x080588EC` apply。菜单 `0` 的
  `0x080585C0 -> 0x08058BAC` outer/shared/current-primary 桥也已闭合：
  `0x080BF948` 返回候选城市字节，但
  `0x080585C0` 只转为成功布尔值，不把该城市传给后继；`0x08058BAC` 依次处理全部待机
  武将、俘虏和当前 root，各人工 selector 独立取值。俘虏链 runtime-A/city head、金粮
  city record/table、result bytes、取消零写和父级 RNG 原子预演均有 focused raw diff。
  后继进入人控 non-primary support selector 时消费独立有序输入；缺失或多余输入由
  父级复制预演在首写前拒绝。
- `0x0805EA54` 已按完整 body 接入：九个 direct caller、40 个 BL、
  `0x0805E820/0x0805CD38/0x08041028` 子体 hash、root carried 资源、百人兵/质量/
  七兵科库存、root/member 脱链、`0x08009924` 插城、runtime-B reset、occupancy、
  init-work、位置/朝向/route/global/RNG 差分均有直接证据；高层 post-battle city
  projection 不再误标为该函数。
- `0x08058EE8 -> 0x0805815C -> 0x08057AA8` 的 class `1/2/3/4/5` 人工取消、
  selected-city 与通用无城分支已接入；bit `0x20` 清零路径及 bit `0x20` 非零的
  自动/委任当前 mode、自动同侧 non-primary
  support-ring、result-byte 父链均有
  完整 body、逐 call-site BL、全部 caller、saved-LR、prompt cache、preselector
  tag、selector `0/1`、结果 bytes 和失败零写的 ROM/Unicorn/raw-diff 证据。
  manual preselector/city-selector 两种取消以及选城后的完整一至三项 linked scan
  已接入；saved-next、direct/score mark、inactive `rand(0)`、最终追击标志、最后
  pressure 和第四项写入前拒绝均有证据。mixed `[1,0,1]` 表按 index `2,1,0`
  连续执行 member/root 的 `0x0805EA54/0x0805E788`，全部 raw 状态和 RNG 顺序有
  focused fixture；追击尾的粮草、supply bit、兵力损失均同步 raw table/record 与对象
  投影；单 root chance `0/100` 分别固定 mark `0/1`。manual tag `0x0F`
  中立空城也已从 selector 连续执行到
  `0x08009924 -> 0x080AC004 -> 0x08057424 -> 0x0800947C`：owner/head
  `0xFF/0xFFFF -> 7/187`、force-city 尾追加、可见性网格 `+0x33C: 0 -> 5`、
  neutral/index-2/mark-1/结算前 bit-`0x20` gate、势力首将 early return、runtime-A/B、
  battle/init/route/结果和一次 pursuit RNG 均有 focused 差分。`0x0800947C` 的完整
  body、16 个 BL、8 个 caller 和非首将城头深分支也已固定。异 owner 非空目标固定
  不调用 `0x0800997E`、不改 owner 或双方 force-city chain。同 mode 后续 root 在首
  root mark `1`、有城的后续 root 均为同 owner/class/self-root、自动 selector 由唯一候选、
  首个 tag `0x0A` 或 dynamic metric 选中同 owner 城的范围内已闭合：
  后续 mark `1` 走 settlement，
  最后一颗单 root mark `0` 走 terminal ordinary exit；
  每轮重新读取 `0x0803FE9C` head，后续 `r3=1`，连续保持 RNG 顺序，mode 空后才调用
  严格 `0x08057F54` 并写结果。自动/委任与 human/nondelegated non-primary support
  的有城/取消/无城 apply 已由父级
  连续接入；最后一颗单 root、同 owner successor 的 mark `0` 也已接到 terminal
  ordinary-root tail。`0x0805A924` 证明 active mode ring 按 class 而非 owner 建链；
  最后一颗 different-owner successor 的零候选路径已以 `r3=1` 连续执行
  `0x08057CB8 -> 0x08057A20 -> 0x0805E618`，不 action-end、不 pursuit、不推进 RNG，
  supply 按 successor 自身 class/side 进入 E2E0。dynamic metric 分支每次按 live city raw
  `+0x16` 重选并以最后一个并列最大值胜出；连续 dynamic suffix 要求 nonterminal root
  live mark `1` 且后续仍为 dynamic。三 root fixture 固定预检 city `24`、首 root 后
  `107/105` 改选 city `22`、第一 dynamic 后 `114/105` 再选 city `22`、最终
  `121/105`，fresh heads `[16,179,FFFF]`、`r3=[1,1]`、三次 RNG、结果 `00 02`；
  `0x08058BAC` class-0 current-root 桥复用同一 tail 并写 `01 02`。末 root supply 和
  人工 support 的 `0x080BF7D8(8,0)`、saved-next 继续、linked
  group 的 member-first reverse writeback、mark-0 多后继 `0x080AF594` 及父级原子重放
  已闭合。marks `[0,1,0]` fixture 证明 root 前两名 member 已分别经
  `0x0805E788/0x0805AC1C` 与 `0x0805EA54/0x0805AC1C` 摘链，root `+0x0E=FFFF`，
  不调用 `0x0805DAC4/0x080BFF08`。dynamic 后转 stable/tag-`0x0A`/无城的 mixed
  successor 已闭合：same-owner tag、different-owner 单一中立候选、terminal
  ordinary/force-head no-city、nonterminal ordinary no-city 与 supply 全量转移/饱和均有
  focused fixture；每颗 root 独立读取 fresh head、owner、candidate/tag/metric，不缓存
  target 或 selector family。同一 saved-next root 在 copy-preflight 时为 dynamic、真实
  commit 时转为 single、首项 tag `0x0A` 或 no-city 的三条可达路径也已闭合：
  `0x08058092..0x080580A8` 固定 class-cache 后每轮 fresh head，
  `0x080580BC..0x080580F2` 固定实时 owner/lane/candidate 到 `0x08057AA8` 的桥；single/tag
  分支零 `0x080A8724` 调用，无城分支零 action-end/pursuit/RNG。trial/commit 的 family、
  target、runtime-A/B、城市、结果和 route-work 完全一致；多余 `0x080AF594` index 在真实
  首写前原子拒绝。class `1/2/4/5` focused matrix 已逐类固定 runtime-B class、
  mode head、side、`r3=0/1`、ordinary no-city、selected-city action-end/`0x080572A0`、
  support/result、人工两类取消零写和 supply apply。
- `0x08057AA8 -> 0x08057A20 -> 0x0805E788` 的通用无城 group exit 已在
  `r2=r3=0`、runtime-B `+0x1A bit 0x0040` 清零/置位范围内闭合；每项由
  `0x08009040` live 结果分派 force-head/ordinary lower apply；正兵力 `0x0805E480`、
  零兵力 `0x0805E4E4 -> 0x0805E2E0`、member-first/root-last、
  active/retired 链、runtime-B、init entry/sentinel、occupancy、side bit 与
  runtime-A/global/RNG/route 不变均有原生和 focused 差分。其余上层及排除分支仍开放。
- `0x0805E788` 全 direct-caller 参数与 apply 已闭合：17 个 call site 只出现
  `(r2,r3)=(0,0)/(1,0)/(1,1)`，all nonzero `r2=1`，仅 `0x0802B3A8` 为
  `r3=1`。入口 outer `DBA4/DBD0 -3/+2`、E2E0 inner `-2/+1`、DBFC `-10`
  的顺序已分离验证；DBA4 对零兵 source 仍写，DBD0 对零兵 destination 跳过。
  `0x0805D36C/0x0805D5C8` 的 `30000` cap、百人桶 B15/B14 加权、special
  `{0,5,6}` 与普通兵科 exact→special pass 顺序均有 focused raw fixture。
  通常/突撃/一斉/弩射/火矢/発石/誤撃/落石的击破分支已共用严格 E788 apply，按
  caller 原生 target/actor 检查顺序和对侧 class 更新 active/retired、runtime-B、
  init、occupancy 与 map sweep。高层决斗结果桥也已闭合：`0x08046C14` 返回
  `0xFFFF` 时零退场写；否则按“胜者为第一名则败者为第二名，否则败者为第一名”取败者，
  中间没有兵力读取或零兵判断。败者 category 非 `7` 时调用
  `0x0805E788(loser,winner_class,1,1)`；category `7` 时经
  `0x0805FB58 -> 0x0805F198` alternate 链完成 ordinary/member/force-head 清理，
  不插 ordinary retired ring、不做 `0x08041028` map sweep。严格 dispatcher 要求显式
  原生 `winner_return_08046c14`；缺少时只记录待输入，不从 modeled 决斗结果猜测。
- `0x0805C0DC(actor) -> 0x0805E2E0` resource-carry 已闭合：body SHA-256、十五个 BL、
  六个 direct caller、`r0/r1/r2`、bit 读取/清除时点、source/destination B15 `-2/+1`、
  actor side 全 food subtract、对侧 cap `9999` add、gold 零写、两种玩家可见消息指针均有
  ROM/Unicorn/focused 证据。bit 清零或 food 为零立即零资源写；E2E0 不清 bit。
  ordinary/force-head 无 replacement 分支立即搬粮；linked replacement 分支跳过 E2E0，
  由 `0x0805DD80 -> 0x0805C08C` 把 bit 转给 replacement，food 当下不变。fixture 覆盖
  零/正兵力、support、dynamic/different-owner successor、饱和与 parent copy-preflight。
- 普通非势力首将 root 已按
  `0x0805E788 -> 0x0805E6D0 -> 0x0805E5AC/0x0805E618` 闭合：
  `0x0805A708` root/member 分流、两个 body 的唯一 caller 和完整 BL 顺序、零/正兵、
  `0x0805AA40` active 摘链、`0x0805C71C` retired 插入、runtime-B/init/occupancy、
  不写 battle `+0x08`、action-end 后 root mark-0 apply 以及失败零写均有证据。
  `0x0805DBFC` 的 `0x180`-byte body、20 个 BL、五个 direct caller 和 Unicorn/raw
  差分已固定：bit `0x20` 零时早退但 `0x0805AA40` 已使 head 前移；bit 非零且 active
  count 恰为 `1` 时保留当前 head 而不读取 table[0]，随后置/清 direct bit、清 selected
  runtime-B `+0x08 bit 0x0400`，按 first-empty 重建 init descriptor/active。
  `0x0805746C` mark `0` 与 `0x08057A20` 无城父链分别验证
  action-end/零 action-end、fresh head、零额外 RNG 和 copy-preflight 原子性。
  `0x0805DAC4 -> 0x0805DD80` linked visible replacement 也已闭合：四段 selector/
  apply body、逐 call-site BL、全部 direct caller、automatic/delegated 忠诚/统率
  选择、严格 tie-break、runtime-B linked/field/flag 转换、active/retired head、
  occupancy、inactive init entry、`+0x17` 保留和 bit `0x20` 转移均有 Unicorn/raw
  fixture。无候选返回 `0xFFFF` 且零写，不添加 fallback。ordinary 多 active-root 的
  automatic/delegated 分支也已按 `0x0805D8B4` 闭合：完整 `u16` 评分、伤病扣减、
  strict-greater tie-break、count `0` 返回、中间候选重插为 mode head 和 selected
  bit/init 重建均有 ROM、Unicorn/raw fixture。manual/nondelegated 分支也已按
  `0x0805DC8E -> 0x080AF800` 闭合：候选表末尾 `0xFFFF`、index 映射、UI flags
  `0x11`、input mask `0x00F5`、B 屏蔽重试、A 确认、首项/中间项与 common apply
  均有 ROM/Unicorn/raw fixture；没有 cancel/no-selection fallback。`0x08058064` 父循环
  也已按原生 fresh-head 顺序逐次消费显式 index：`(1,1)` 固定两次提示和
  `[middle,last,first,FFFF]`，state-copy/commit 的提示与 RNG 序列一致，缺失第二项或
  多余第三项均在真实首写前零变化失败。linked 双候选 manual window 也已按
  `0x080BFE8C -> 0x080BFAB8 -> 0x080BFF08` 闭合：mask `0x30C1`、B 屏蔽重试、
  A 确认、Up/Down wrap、callback `0x080BD0F1` 恒返零、index `0/1` 到原链两 member
  的映射、手动第二项进入共同 `0x0805DD80` apply tail，以及缺失/`0xFFFF`/越界输入
  零写失败均有 ROM/raw fixture。既有同 mode successor 的深支也已按
  `0x0805A924 -> 0x0805DBFC` 闭合：普通 replacement 尾追加、势力首将/原 bit20
  前插、候选表包含 active replacement、count-one 保留 current head（可为 inactive）、
  automatic 三候选、manual index `0/2`、selected 为既有 successor/replacement 时的
  bit/init 重建、occupancy/active/retired/linked 链、最终 fresh head，以及非法输入原子
  失败均有 ROM/Unicorn/raw fixture。`0x0200FDD8` 门也已闭合：五个代码 literal
  引用、`0x0805E3FC/0x0805EF18` 两个唯一 `1 -> 0` owner scope、零值调用 DBFC、
  任意非零跳过和 DD80 零全局写入均有 ROM xref/body/最小 Unicorn；raw `1/0x1234`
  fixture 固定初次 A924 ring、零候选/selector/bit20 转移/DBFC init 重建、outgoing
  外层退场与 RNG/route/global 不变。supply-carry 与 direct-caller nonzero `r2/r3`
  下层已闭合；non-head ordinary root 的 bit20-clear 摘链也已固定原 head/predecessor
  保持与 actor retired。17 个 E788 caller 的 actor 来源、8 个 direct bit20 writer、
  B7FAC/A924 producer 顺序和初始/后续部署链已证明 ordinary self-root 在稳定行动态带
  direct bit `0x20` 时必为 mode head；人工 non-head+bit20 在首写前严格拒绝，不实现
  promotion 或 fallback；
  零 active candidate 下游已判定为原生错误状态
  （count==0 时 `0x0805D8B4` 返回 `0xFFFF`，无守卫 `0x0805DCEE` apply tail 经
  `0x0805A68C` 越界写，`0xFFFF` 经 EWRAM 镜像落到 runtime-B 表基址减 2），严格
  实现在真实首写前拒绝。
- `0x08009040` 已闭合为 owner force raw `+0x00` 首将判定，不是 linked-root
  判定；三段 body hash、BL 链和君主/首将分离 fixture 已固定。
- `0x0805BD98/0x0805BDD0/0x08047770` 已闭合 linked-root active-head 的读取、
  set/clear 和部署置位时点；三段完整 body、BL、`0x0805BDD0` 七个 direct caller、
  root/member runtime-B fixture 和 Python 全调用点均已固定。member 继承 root bit，
  `0x0805A708` 才是 linked-root 身份判定。
- `0x0802C85C` enemy-target dispatcher 已闭合：388-byte body、9 个 BL、唯一
  caller、`0x081E361C/0x081E362C` 两张 7-entry table、`0x080CBB3C` thunk、
  outer/inner availability、target sentinel、visible mapping、七个 pointer、寄存器
  bridge 和 saved-LR epilogue 均有 ROM/raw fixture；count-zero、cancel、handler 三类
  退出都返回 `0x0804BCD1`。
- `0x08028CF1/0x08028CF0` enemy-target `通常` handler 已闭合：216-byte body、
  13 个 BL、七个 direct caller、`0x081E362C` table pointer、actor/target 参数、
  严格 RNG、双方互伤、linked-root action-end、linked-member cost、target-first
  击破与 saved-LR return 都有 ROM/Unicorn/raw fixture；slot 0 已接入 2C85C。
- `0x08029BD5/0x0802A539/0x0802A8F1/0x0802975D/0x0802B3B9/0x0802B621`
  六个非常规 handler 已闭合并接入 2C85C：完整 body hash、`24/13/17/1/7/15`
  个 BL、全部 direct caller、`r0=selected/r1=target`、handler `r0=0x0802C9CF`
  和 dispatcher `r0=0x0804BCD1` 均有 ROM fixture。raw diff 覆盖一斉 count
  `0/1/>1`、弩射/火矢/突撃/発石伤害与 action-end、火矢天气及 marker spread、
  一騎接受/拒绝和 init-active refresh；所有路径保持 route-work，且不选择 fallback。
- `0x0804C990/0x0804CA38/0x0804CA7C/0x0804CB40` 的待机恢复与火格处理已闭合：
  函数体、BL、唯一 caller、saved-LR 返回、mode-next/linked-next 遍历、每成员恢复、
  伤兵 cap、兵力归零、runtime-B `+0x12/+0x14/+0x15/+0x1A`、side-local 粮与
  raw mirror 差分均有直接证据；两段零 RNG、零 route-work 写入，并已按
  `0x0804C818 -> mode action -> 0x0804C990 -> 0x0804CB40` 接入每个 mode step。
- `0x0804AE20` battle-result converter 已闭合：328-byte body、六个 BL、五个
  direct caller、下层 predicate/collector body、`0x081E3938` gate-cap table 和
  battle-stage `[5]/[6]=0xFF` 写入窗口均有 ROM hash；Python 按 side-1-first 的
  ruler/ring 短路顺序严格读取 0x1F8/0x64 raw work，只写 `[5]/[6]`，零 RNG、零
  route-work，并接入 `0x08023562`、BC54、BD8C、`0x0804CE30`。selector `4` 只标记
  `0x080506E4` continuation pending。
- `0x08022FA8` 根策略与五条 `_LAST_WAIT_CHANCE` 已在 wrapper-return 边界闭合：
  六段完整 body SHA、逐 call-site BL 与唯一 direct caller 均已固定；前三颗 precheck
  按 `0x08022B60 -> 0x08022E78 -> 0x08022EE4` 短路。`0x0805C598`
  只让 battle class `0/3` 进入 TOP/ZAKO，class `1/2/4/5` 进入 SUP_OTHER；
  TOP/ZAKO 只比较 selected id 与 `0x0200EFBC`，不使用 linked-root identity。
  正常候选/gate/command 返回失败才沿 ladder 继续；缺失 raw、非法返回或 Python 异常
  直接上抛，不转换为 wait。无敌军目标仍进入 root，随后按原生失败链到
  `0x08027B3C`；异常不执行 unit action-end。
- `0x08027B3C` COM wait tail 已闭合：完整 body、三个 BL、11 个 direct caller、
  `0x0802542C -> 可选 0x080323C4 -> 必做 0x0805B070(selected,0)` 顺序均已固定。
  `0x0802542C` 的 `0x08032334`、gate state、single-opponent `0x0803DEA8`
  contact 和一次 `0x08071468(100-gate)` RNG gate 已接入；前置失败零 RNG。最终
  readiness 同步 BattleUnit、officer runtime-B record 与中央表 `+0x16=0`，修门成功
  不追加伪 wait action。
- `0x0804BD8C -> 0x0803090C` 空格移动最终 tail 已闭合：1592-byte body、57 个
  Thumb BL、两个 direct caller、chooser overlay 与 normal executor 各 20 次
  `rand(6)`、direct executor 零 RNG、route score/work/reverse-direction 驻留、
  runtime-A/朝向不变和 linked-root action-end 均有 ROM/raw fixture。`0x08027B3C`
  的完整 caller 集只属于 COM ladder，玩家普通链不存在独立待机 handler。
- `0x0802F7B4` local-target dispatcher 已闭合：496-byte body、13 个 BL、四个
  direct caller、mode-1、human/nondelegated 六项 chooser、取消/重试、兵力阈值、
  later-equal weakest 和三条内部 return 均有 ROM/raw fixture；确认或 chooser 拒绝
  不选默认目标，移动外层仍结束 linked-root action。
- `0x0802BF6C -> 0x0802BDB4 -> 0x0802BB14` clicked-gate path 已闭合：三段
  body、BL/caller、side/tag/gate/range reject、普通/特殊地图、冲车/发石车、严格
  RNG、门值/action-end/cost 和开门 mode `3/0` tails 均有 ROM/raw fixture。
- `0x0805AFA8` 已校正为 `runtime-B +0x15` 饱和减，`0x0805AFEC` 为活单位
  capped-to-100 加法；wrapper 和 `0x080711D4/0x08071238` helper body/BL/hash、
  runtime-B record/table 写回均已固定。

不得把这份列表缩写成“战略 AI 完成”或“战斗完成”。

## 当前验证记录

本轮 ROM-anchored focused 结果：

```text
target planner cadence/candidate masks 0x080635F0/0x0806202C: OK
force target planner 0x0800FF0C: OK
runtime city-buffer tail 0x08019FA8/0x08012968: OK
legacy faithful-COM policy exclusions: OK
alliance candidate head preappend 0x0801AA80: OK
strategic audit: current full entry stops after 225 OK at item 226/227 because active-war fixture lacks exact 0x1F8-byte 0x0200F450 work
strategic smoke: problem_count 0
battle selected/occupied/primary/enemy-menu/seven-handler ROM/body/BL/caller/native-return/raw-diff focused audit: OK
battle 11 primary wrapper complete-body/BL/caller/nested-table/native-return/executable-state-diff focused audit: OK
battle lightning 0x08055CBC..0x08056388 body/BL/caller/RNG/raw-diff/player+COM focused audit: OK
battle ceasefire negotiation 0x08059108..0x0805A528 body/BL/caller/RNG/raw-diff focused audit: OK
battle fire-clear/defection/gate-repair shared action-end focused audit: OK
battle fire-arrow u16/weather/marker-spread ROM/hash/RNG/raw-diff focused audit: OK
battle TAIKI_KAIFUKU/TAIKI_FIRE ROM/body/BL/raw-diff focused audit: OK
battle result 0x0804AE20 ROM/body/BL/caller/raw-diff focused audit: OK
battle empty-cell move 0x0803090C ROM/body/BL/caller/RNG/route/raw-diff focused audit: OK
battle local target 0x0802F7B4 ROM/body/BL/caller/native-return/raw-diff focused audit: OK
battle gate 0x0802BF6C/0x0802BDB4/0x0802BB14 formula/RNG/raw-diff focused audit: OK
battle runtime-B +0x15 0x0805AFA8/0x0805AFEC helper/raw-table focused audit: OK
battle force-head no-city group exit 0x08057A20/0x0805E788 native+raw diff: OK
battle player retreat 0x08057130/0x080571C8/0x080572A0/0x0805746C/0x08057D54/0x08057F54/0x08058064/0x0805815C native+raw diff: OK
battle 0x08057F54 human/nondelegated support BF7D8 `(8,0)` cancel/continue/all-cancel/selected-city + linked marks `[0,1,0]` member-first detach/root +0E FFFF/no 5DAC4-BFF08 + mark-0 AF594 successor index + missing-input real-state atomic reject + parent prompt/RNG replay: OK
battle 0x08057944 lazy live metric order (single/tag0A zero metric reads; 100/100 compare+winner-reload x2; last-equal winner) + 0x08057AA8 zero-candidate no-picker: OK
battle 0x0805DC8E/0x080AF800/0x0805D8B4/0x0805DBFC body/BL/caller/manual-index+B-mask+first+middle/automatic score+tie/common-reinsert/runtime-B/init-first-empty native+raw diff: OK
battle 0x08058064 same-mode marked/ordinary-mark0 terminal+single-successor fresh-head/r3=0,1/RNG/apply/result + supply transfer: OK
battle 0x08058064 consecutive dynamic-metric successors fresh-head 16/179/FFFF + live 100/105→107/105→114/105→121/105 reselection + dynamic→single/tag0A/no-city mixed ordinary/force/nonterminal matrix + r3=1,1 + 0x08058BAC class-0 bridge + supply transfer/cap9999: OK
battle 0x08058064 same saved-next root preflight dynamic→commit single/tag0A/no-city + 0x08058092..A8/0x080580BC..F2 ROM windows + fresh owner/lane/city/tag + zero metric/action-end/RNG + trial/commit match + extra-index atomic reject: OK
battle 0x0805815C class 1/2/4/5 common entry + mode head/side + r3=0,1 + force-head/ordinary no-city 0x08057A20/0x0805E788/0x08009040 + selected-city action-end/0x080572A0 + support/result + cancel zero-write + supply transfer: OK
battle 0x08058064 manual parent prompt indexes [0]/[1,1] + middle/last/first/FFFF fresh-head + state-copy/commit prompt/RNG + missing/extra atomic reject: OK
battle 0x080BFE8C/0x080BFAB8/0x080BFF08/0x080BD0F0 body/BL/caller + mask 0x30C1 + first/second/manual-DD80 apply + invalid-input atomic reject: OK
battle 0x0805DD80/0x0805A924/0x0805DBFC linked replacement + existing successor append/prepend/count-one-inactive-head/automatic+manual candidate order/selected-bit0400-clear/bit+init/fresh-head/raw-diff: OK
battle 0x0200FDD8 literal refs/owner scopes + 0x0805E050 zero/nonzero DBFC gate + raw 0/1/0x1234 linked-replacement ring/bit20/init/retired/RNG/route/global diff: OK
battle 0x08058064 class-keyed different-owner no-city terminal+single-successor/no-action-end/no-pursuit/no-RNG + successor-side supply transfer: OK
battle 0x080BA194 non-siege side-mask 0x0800/0x0C00 descriptor matrix: OK
battle 0x08058064 primary/nonempty-support/result native order + support supply 555/100→0/655: OK
battle 0x0805E2E0 body/BL/direct-callers + bit0/bit1/food0/full-transfer/cap9999 + r2 B15 -2/+1/zero-troop skip + message pointers + linked replacement bit-only transfer: OK
battle player neutral tag-0x0F selector/0x0805EA54/0x08009924/0x080AC004 state diff: OK
battle neutral finalize 0x08057424/0x0800947C ROM/body/BL/caller/raw mirror diff: OK
battle different-owner nonempty 0x0805EA54/0x08009924 no-transfer state diff: OK
battle settlement 0x0805EA54/0x0805E820/0x0805CD38/0x08041028 body/BL/caller/raw diff: OK
battle linked-root active-head 0x0805BD98/0x0805BDD0/0x08047770 body/BL/caller/materialize/raw focused audit: OK
battle 0x0805DBFC count==0 zero-active native-error (0x0805D8B4(0)->0xFFFF, unguarded 0x0805DCEE tail, 0x0805A68C base+id*0x1C OOB, 0xFFFF mirrors to runtime-B table base-2): OK
battle war_launch defender init-work deploy cap (init-work defender entries capped at deploy unit cap 5 == materialized units; mode-ring terminates; regression guard catches buggy 11-slot cap): OK
battle war_launch city record table mirror sync 0x080A8724 (normalize repair_state_links + gba_war_launch_apply both mirror every city object's full 0x5C record into gba_city_runtime_table_raw; office slot +0x0C/+0x0E, gold +0x12, food +0x14, soldiers +0x16 live columns re-synced, structural columns unchanged; retreat-city selector 0x08057AA8 -> 0x080A8724 object==table check passes): OK
battle appear-bushou mode-ring link 0x080273A8 -> 0x0805A924 (materialized root linked once via 0x0805A924: prepend when force-head 0x08009040 or +0x1A bit 0x20 0x0805BEA8, else tail-insert along 0x0805A890 +0x0C; two ordinary reinforcements append to the tail so 0x0803FE9C keeps a single head): OK
battle officer runtime-B record/table mirror 0x0805AD1C (scenario build + 0x0808937C setup sync object<-table full 0x1C; gba_war_launch_apply mirrors task cols +0x03/+0x04/+0x05 from attributes then object==table, leaving battle-transient +0x0C/+0x0E/+0x12/+0x14..+0x1A untouched; troop col +0x12 preserved): OK
battle appear-bushou runtime-B root fields 0x080273A8 -> 0x0805AD1C/0x0805AF0C/0x0805AF6C (0x08027724 writes +0x12 troops; 0x08027746..0x0802777E reads current-city sanzoku/toboku through 0x080A9218/0x080A910C and writes +0x14/+0x15 before readiness/unit construction; table/object and projections match): OK
battle initial-deployment root runtime-B fields 0x080B7FAC -> 0x080B81A6/0x080B81C2..0x080B81EC (second row loop writes visible root +0x12; nonzero-troop roots additionally receive packet +0x3F city_sanzoku at +0x14 and +0x3E city_toboku at +0x15; zero-troop roots and linked members retain reset zeros; readiness reads exact fields): OK
battle waiting-officer retreat 0x080588EC (0x08058BAC 0x0800A9E4(0x10) list + MAKE_AWAY 0x08026590 route through 0x080588EC: 0x080097AC unlink -> 0x0805CD38 reset (+0x12=0, x/y=FF, mode/linked-next=FFFF, +0x14/+0x15/+0x16=0, linked-root=self, unit_soldiers preserved) -> 0x0805BC70(officer,0) class 0 (+0x1A=0x0100) -> transient 0x0805A924 -> 0x0805746C pursuit -> 0x08009924 destination insert; reserve takes no pursuit casualties, strategic chain/city projection and runtime-A/B mirrors remain synchronized): OK
battle occupancy deployed-units-only 0x0802F7B4 (occupancy grid 0x0200F466 written per-unit by 0x0803E078 get_unit_xy is deployment-based; _occupied_by_xy == battle.units; non-deployed reserve with stale battle_runtime_x/y/b12 attributes OR stale runtime-B record is never on the map; gba_battle_local_enemy_list 0x0804D724 never offers a unit-less candidate to the automatic 0x0802F7B4 scan): OK
battle init-work provenance 0x0800020C/0x080474BC/0x080BAE44/0x080BAEFC/0x080BAF68/0x080B7FAC->0x0805A924->0x080BB178 (power-on EWRAM producer; graphics payload separate; exact caller-owned raw; row-root-only first-empty insert; fresh +0x0A preserved; normalize does not synthesize a block): OK
battle current-work provenance 0x0800020C/0x080969F0/0x0804AA38/0x08047578/0x080410C0/0x08040C58/0x08040C7C/0x0803F428/0x08047770 (exact raw ownership, target +0x07, ordinary fresh RNG, mode cache, occupancy reset/replay, tail clear, resume zero RNG, stage transition not initial producer): OK
battle blocked-city restore 0x080AA514/0x080AA790/0x080414EC/0x080476C0/0x0804AA38 (exact 100-byte saved row, all 16 direct restore callers, DMA3 0x80000032, blocked bits 0x0100/0x0200/0x0300, RNG rand(6)/rand(3), mode-ring occupancy rebuild, no deployment replay, unrelated raw zero-write): OK
battle player normal-retreat 0x08058E28/0x08058330/0x0805899C/0x08058D70/0x080585C0/0x08058BAC ROM/control/write/raw focused audit: OK
battle duel result bridge 0x0802B300/0x08046C14/0x08007C64/0x0805F198 draw, ordinary, linked-member and force-head raw matrix: OK
battle non-head direct-bit20 stable-head invariant 0x080B7FAC/0x0805A924/0x0804822C/0x08049100/0x08047FCC/0x08047770 + 17 E788 actor sources + eight 0x0805BF08 writers + zero-troop Unicorn traces + synthetic invalid-state atomic reject: OK
battle root 0x08022FA8 + five ladders full body/BL/direct-callers + class/primary dispatch + precheck short-circuit: OK
battle strict target/command exception propagation + no-target root/action-end + 0x08027B3C wait/repair/readiness raw diff: OK
battle 0x08023B54/0x080248E4/0x08024A5C/0x08024ACC prebuilt candidate order + strict-first argmax + zero-no-select + score/signed-width matrix: OK
battle 0x0802CB60 siege projection + 0x08025BC0/0x08030F44 body/22 BL/3 callers/comparator halfwords + atlas/terrain/friend-enemy/readiness/RNG/route/apply raw diff + 0x08026BA0 ordered move/contact bridge + strict 0x0200EFBE root target: OK
battle 0x08026EC4 friend-mirrored 0x1D8 body + 24 BL + six direct caller/EFBC literals + dual-role branch matrix + no-target runtime-B +0x16 raw diff: OK
battle 0x080259EC/0x08025F30 full bodies + BL/callers/literals + step rejection/random row/frozen direction/readiness/runtime-A/B/global/route-work matrix: OK
battle 0x080260CC relocation + 0x08026944(flag=0/1) shared attack full bodies + BL/callers/literals + calm/wind scan + issei/rebuild/siege/move/normal/return/raw/RNG matrix: OK
battle 0x080267EC/0x08024934/0x08023D2C auto charge full bodies + BL/callers/callback/literals + scorer/picker/short-circuit/apply/manual-target/raw/RNG matrix: OK
battle gameplay audit: 113/113 OK
battle AI regression: OK; command cases=11/11, actions=30 attacks=1 moves=1, expected=6/6, manifest=af9c8be63ed45cf925c3aa08d8915900e64d7fdc84dc03a95905e826939a3e25
battle command-label regression: 34/34 OK
battle command-surface regression: 28/28 OK
battle resource regression: FAILED, local extracted fixture data/battle_terrain_resources/resource_02D.bin missing
target-slot long-run (--target-slots): OK, scenarios=6 months=216 entries=4 expected=4/4; planner=4108 decisions=2140 RNG requests=614049; all five slot/raw/chain invariant counts are 0; manifest=b242a82d0b631aa3bcb341cb176d61e8aa74a94cb6aa823a06ff5e22e15c6be3
all-scenario turn regression (--forbid-rom): OK, scenarios=6 months=72 entries=5 expected=5/5; RNG calls=154471; manifest=4ffc04ef20842a41357684fcbd45f552be34a34570f6e43ffd735e27fd7e14cd
all-scenario full-game regression: FAILED, completed=0/6, max_months=600
tracked Python in-memory compile: 110/110
strategic audit: FAILED after 225 OK; item 226/227 audit_active_war_slot_launch_decision_0808f1d8 lacks exact 0x1F8-byte 0x0200F450 fixture (got 0 bytes); no zero-fill/fallback added
```

当前实际结果：`0x08057F54` manual support BF7D8 取消/继续/全取消/选城、linked group
member-first 摘链后普通 AF594 后继选择、缺失输入原子拒绝，以及 `0x0805815C` 父级提示/RNG
重放、连续 dynamic live 重选、同一 saved-next root 的 preflight dynamic→commit
single/tag-`0x0A`/no-city、dynamic→tag-`0x0A`/single-neutral/terminal 与
nonterminal no-city mixed matrix、`0x08058BAC` class-0 桥、supply 全量转移/饱和和
normal-retreat focused 均为 `OK`；class `1/2/4/5` 的共同入口、mode/side、ordinary
no-city、selected-city、support/result、人工取消和 supply apply 逐类 matrix 也为
`OK`；`0x08057944` 单候选/tag-`0x0A` 零 metric
读取与并列候选 compare/reload 调用顺序为 `OK`；高层决斗 result bridge 的 draw、
  ordinary `(1,1)`、category-7 ordinary/member/force-head raw matrix 为 `OK`；ordinary
  self-root direct-bit20 stable-head invariant 的 caller/writer/deployment/Unicorn matrix 也为
  `OK`；battle gameplay 113 项连续全部通过；war launch matrix `checked=210`；strict
save/schema `4/4`；四语言 interactive flow 与 battle save/load `OK`；tracked Python
  compile `110/110`；package reproducibility `4/4`，zip size `3235585`，SHA-256
  `e7b6f2dd63f3dffd17509d7a4ed812256e3b2343428bdf46718b51262cc53fac`，manifest
  `2ec6cdc8a0c70f84537d58fe1b8e077eccfcb2b96ee5d08bd06a9a96b62784f9`。
Q09 以显式 `0x0803E8EC` 五格约束通过：command cases `11/11`，scene actions `30`，
attacks `1`、moves `1`，action counts 为 defection `1`、attack `1`、move `1`、wait
`27`。无约束夹具的零攻击已由 `0x08025BC0` 敌邻接数低者优先原生分支解释。source-only
为 `14/19`，失败入口为五项；source-entry matrix actual size/hash 为
`2408 / b93833f82776672f86141f55ae6edc04bdef5bbd0e1cb3b4828bc7bb1974f562`。
`battle_init_smoke()` 当前在既有 `city_toboku and city_sanzoku` 必填边界失败；
`battle_contact_smoke()` 当前在既有
`0x0805C194 requires a materialized linked-root id` 边界失败，两者均与当前自动突击
差分不相交。
补充执行的 `battle_ui_audit.py` 在简中 direct-wrapper `fire_stratagem` 稳定失败：同一
夹具单独构造时有 6 个目标，完整脚本在此前连续建战场后为 0 个，属于未隔离全局
RNG/战场生成状态的既有顺序依赖；本轮未修改该目标链，也未添加重置 fallback。
长期战略矩阵仍引用最近一次
已验证 baseline：`--forbid-rom` 六剧本 `72` 个月、`5/5` manifest，
`--target-slots` 六剧本 `216` 个月、`4/4` manifest、五类 invariant 均为 `0`。
`gba_battle_ai_regression.py` 已越过 init-work/current-work/首个 AE20；玩家普通退却的
`0x08058E28` 二级分派、`0x08058330`、selected `0x0805899C` 与 selected 全军
`0x08058D70 -> 0x080585C0 -> 0x08058BAC` 的 outer/shared/current-primary 桥已闭合；
待机子集严格消费
人工 `0x080BF7D8` 选城与 `0x080AF9BC` 返回/bitmap，并逐项执行带战略摘链、runtime-B
重置、追击和目标城插链的 `0x080588EC`。全军路径严格证明 `0x080BF948` 选中城市不向
`0x08058BAC` 传递；等待、俘虏、current-root 三类目标分别读取独立 selector 输入，取消
或缺输入时不默认第一城市，也不改走其他撤退分支。current-root 后的人工 support
逐提示消费独立 BF7D8/AF594 序列，runner 忽略取消返回并沿 saved-next，父级预演确保
缺失或多余输入不留下 primary/support/result 部分写入。

干净协作仓库直接结果：

```text
tracked forbidden files: 0
tracked generated/junk directories: 0
CSV game data audit: OK, entries=32, six scenarios
package manifest regression: OK, scripts=68, expected=4/4; zip_size=3235585; zip_sha256=e7b6f2dd63f3dffd17509d7a4ed812256e3b2343428bdf46718b51262cc53fac; manifest=2ec6cdc8a0c70f84537d58fe1b8e077eccfcb2b96ee5d08bd06a9a96b62784f9
source-only py_compile: 68/68
source-only package import: 68/68
source-only entrypoints: 14/19
war-flow UI audit: FAILED at chs war_launch_result pending marker
  battle_resource_surface.terrain_summary.initial_weather_seed_pending
battle UI audit: FAILED at chs direct-wrapper fire_stratagem (isolated fixture candidates=6; full-order candidates=0)
four-language interactive flow / four-language battle save-load: OK
player/support retreat 0x08057F54/0x0805815C/0x08058E28 focused audit: OK
tracked Python in-memory compile: 110/110
strict save/schema regression: 4/4
package manifest regression: 4/4, scripts=68
```

source-only entrypoint 的当前完整矩阵为 `14/19`，manifest SHA-256 为
`9aaf5d5577b94d04fbb94390a1fef9f8db7e30e7279b77edc4c71f2e41322455`，
synthetic package import 为 `68/68`。失败的五个入口是 `gba_quality_corpus.py`、
`gba_playthrough_regression.py`、`gba_rng_fixture_regression.py`、
`gba_wram_snapshot_corpus.py` 和 `gba_save_payload_corpus.py`；干净仓库不宣称需要本地
ROM 或提取 fixture 的测试在
无 fixture 环境通过，也不添加 fallback 掩盖这些失败。

## 当前禁止的结论

- 战略 COM 已完整重建。
- 战场 COM 已完整重建。
- 所有玩家可见事件已经记录。
- 通常与上级难度已经完全解释。
- 当前策略矩阵满足天下统一验收。
- 局部 helper 闭合等于整个子系统完成。
- 项目已经完整重建整部 GBA ROM。
