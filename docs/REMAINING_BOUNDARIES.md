# 整部 ROM 重建剩余边界总账

本文是整个 GBA《三国志 IV》Python 重建项目的唯一剩余边界总账。技术结论仍以
[`GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md`](GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md)
为唯一事实源；本文只负责把仍缺证据、实现、集成或验证的工作完整登记出来。

## 使用规则

- 任何实现、ROM 调查、fixture 修复或验证工作，开始前都必须属于下面一个未勾选项。
- 新发现若只是既有边界的下层 caller、callee、失败支或 raw 字段，直接登记为该项的子项，
  不另起计划外工作。下面十二个工作域连同“全 ROM 覆盖与未知边界消除”构成封闭上位集合；
  尚未分类的地址也先归入覆盖审计，不能游离在总账之外。
- 只有新证据证明当前分类错误时，才可以先修正本文、`TASKS.md` 和事实源，再开始实现；
  这属于总账分类修正，不是临时增加一个计划外工作包。
- 一个边界只有同时具备 ROM/运行时证据、Python 实现、focused test、相关广泛回归、
  事实源和状态文档更新，才可勾选。
- 缺少本地 ROM、提取素材或模拟器 capture 时保持未勾选并写明前置条件；不得添加
  默认值、空 fixture、跳过或 fallback。
- 地址 helper 的局部闭合不能自动勾选其上层 planner、状态机、presenter 或完整子系统。
- 每次连续处理一个有共同依赖的工作组；在工作组闭合时统一跑广泛回归、整理文档和提交，
  不为单个小 helper 重复打包。
- 旧 `post_boundary`、`boundary_count=0`、`95-item boundary inventory closed` 等口径与
  当前事实冲突，不能作为完成证明。
- 全部质量 manifest、严格验证、source-only、性能、存档、打包和差分入口必须读取本文的
  当前开放计数；可复现源码包必须携带本文，不能复制一份独立的数字或空清单。

## 当前台账快照

当前共有 `95` 个开放验收项、`32` 个已闭合验收项。它们覆盖全部**已知**缺口；其中“全 ROM 覆盖与未知边界
消除”的六项是完整性门禁，在它们归零以前，不把这份已知清单误称为已经数学穷尽 ROM。

| 工作域 | 开放项 |
|---|---:|
| 战略 COM 与势力生命周期 | 3 |
| 年度、月度事件与玩家战略命令 | 13 |
| 战争入口、战前与战后结算 | 6 |
| 玩家战场行动与 local-war 状态机 | 6 |
| 战场 COM | 10 |
| 玩家可见事件日志 | 13 |
| 通常与上级难度 | 4 |
| UI、presenter、输入与 GBA 硬件副作用 | 12 |
| Runtime 结构、存档、RNG 与素材验证 | 9 |
| 外部自动玩家与最终策略矩阵 | 6 |
| 当前验证基础设施红项 | 7 |
| 全 ROM 覆盖与未知边界消除 | 6 |

`gba_post_boundary_audit.py` 直接解析下面的复选项并校验章节、重复项和总数；任何增删都
必须同时替换本快照和 `TASKS.md` 的当前状态。

## 收敛工作组

后续工作只从下列连续工作组领取，不再临时挑一个小 helper 作为独立交付：

- **覆盖与总账门禁**：先让源码 pending、验证红项、ROM 函数/表/global 覆盖和本文双向
  可审计，保证新发现只能成为已有边界的下层证据，而不是计划外工作。
- **战略 COM 与势力生命周期**：自动外交、target-slot 模拟器差分、战争/同盟选择、
  独立事件、继承和统一状态机作为同一上游依赖组。
- **年度事件与玩家战略命令**：先闭合 gameplay 与 timed-task，再接统一玩家可见日志；
  presenter 和硬件副作用留在 UI 工作组。
- **战争连续链**：从战争失败/延迟清理、战前 raw 来源、战场初始化、玩家/COM 行动、
  battle/round/mode 结束到 `BattleResult` 回灌连续验收。
- **战场 COM**：按远程攻击、计略 picker、移动/撤退、outer tail/决战四个共享依赖组推进，
  每组统一验证候选、tie、RNG、失败继续和 apply ownership。
- **runtime/save/RNG 与 UI/硬件/音频**：在 gameplay owner 明确后闭合 raw mirror、存档中间态、
  输入、presenter、DMA/VRAM/OAM、帧时序和音频。
- **难度、外部自动玩家与最终矩阵**：只能消费前面已闭合的行为，不得反向引入 fallback。

已由 ROM 锚点、可执行公共入口和 focused audit 证明闭合的
`0x0801A3A2 -> 0x08019FA8 -> 0x08012968/0x08012B74/0x08011BE8 ->
0x0801A084 -> 0x08018798` 非战争 COM 主链不在剩余清单中；legacy
`StrategicAI._decide_*` 仅保留兼容 surface，faithful 公共 COM 路径不调用其中的非战争
policy。不得再次把这条已闭合链登记为调查目标。

## 统一验收字段

每个勾选项的完成记录必须能够回答：

- ROM 地址、完整函数体或表项范围是什么。
- direct caller/callee、参数、返回值和短路顺序是什么。
- runtime-A、runtime-B、city/force/global/battle work、route-work、RNG 分别怎样变化。
- 无候选、无路径、资源不足、取消和失败时执行哪条原生分支。
- 玩家、COM、委任和特殊势力是否共用 apply tail。
- focused fixture 与模拟器/Unicorn/内存前后差分证明了什么。
- 哪些广泛回归实际通过，哪些外部前置条件仍然存在。

## 源码开放面与总账归属

这张表把当前源码中所有字面 `pending=True` 和显式 `NotImplementedError` 的实际 owner
映射到下面的父验收项。它们不是额外的 39 个工作包：同一父项下的 marker 必须随共享
依赖一起闭合。`gba_post_boundary_audit.py` 会扫描非测试源码并核对这张表；新增未登记
owner、删除实现后遗留的过时 owner，都会使审计失败。当前基线为 `80` 个 marker、`39`
个 owner，其中 `74` 个为字面 pending，`6` 个为显式未实现守卫。

| 总账父边界 | 当前源码 owner |
|---|---|
| 玩家普通移动、接触与 apply-tail | `gba_battle_move.py::GbaBattleMoveResult` |
| 战争入口的 current-city/raw map 来源 | `gba_battle_rom.py::GbaBattleResourceSurface` |
| 战场 scene、presenter、battle result 与上层结算 | `structures.py::BattleState`、`structures.py::GbaWarLaunchRecord` |
| 外交 gameplay、结果选择与 shared negotiation presenter | `rom_free_csv_runtime/commands.py::gba_diplomacy_text_presenter_call_plan`、`rom_free_csv_runtime/commands.py::gba_diplomacy_profile_triplet_load_080b521c`、`rom_free_csv_runtime/commands.py::gba_diplomacy_result_code_selector_0809ce94`、`rom_free_csv_runtime/commands.py::gba_diplomacy_special_nonzero_tail_text_wrapper_0806eb64`、`rom_free_csv_runtime/commands.py::gba_shared_negotiation_profile_text_wrapper_0806ec30`、`rom_free_csv_runtime/commands.py::gba_diplomacy_result_retry_selector_0809d050` |
| 通用 tilemap、文字、glyph、formatter、profile/name 与硬件副作用 | `rom_free_csv_runtime/commands.py::append_work_delta`、`rom_free_csv_runtime/commands.py::append_display_flag`、`rom_free_csv_runtime/commands.py::append_tilemap_fill`、`rom_free_csv_runtime/commands.py::gba_menu_tilemap_refresh_0806cc84`、`rom_free_csv_runtime/commands.py::gba_tile_font_transfer_0806b3fc`、`rom_free_csv_runtime/commands.py::gba_menu_tilemap_setup_0806c908`、`rom_free_csv_runtime/commands.py::gba_text_object_char_write_mode0_dispatch_080b270e`、`rom_free_csv_runtime/commands.py::gba_main_text_glyph_writer_080b219c`、`rom_free_csv_runtime/commands.py::gba_format_to_buffer_wrapper_080b4fec`、`rom_free_csv_runtime/commands.py::gba_format_to_buffer_va_ptr_wrapper_080b4fb8`、`rom_free_csv_runtime/commands.py::gba_officer_centered_name_buffer_08008070` |
| 标题/启动 current-state、切换和 I/O tail | `rom_free_csv_runtime/commands.py::gba_startup_state_activate_tail_io_080ca0a8`、`rom_free_csv_runtime/commands.py::gba_startup_state_activate_tail_lower_080c9f18`、`rom_free_csv_runtime/commands.py::gba_startup_state_current_reset_08000b6c`、`rom_free_csv_runtime/commands.py::gba_startup_state_current_switch_08000c60` |
| 通用 selector、城市标签、翻页 callback、重试与输入/presenter | `rom_free_csv_runtime/commands.py::gba_request_target_city_selector_label_parse_helper_call_plan_080217bc`、`rom_free_csv_runtime/commands.py::gba_request_target_city_selector_label_nibble_expand_helper_call_plan_08021910`、`rom_free_csv_runtime/commands.py::gba_request_target_city_selector_label_buffer_width_helper_call_plan_080219e0`、`rom_free_csv_runtime/commands.py::gba_request_target_city_selector_label_tile_direct_nibble_helper_call_plan_08021b40`、`rom_free_csv_runtime/commands.py::_gba_request_target_city_selector_label_tile_format_nibble_helper_call_plan`、`rom_free_csv_runtime/commands.py::gba_request_target_city_selector_label_tile_helper_call_plan_08021c84`、`rom_free_csv_runtime/commands.py::gba_request_target_city_selector_city_label_draw_call_plan_08021d08`、`rom_free_csv_runtime/commands.py::gba_selector_list_page_step_080c32f4`、`rom_free_csv_runtime/commands.py::gba_selector_list_runner_callback_080c3978`、`rom_free_csv_runtime/commands.py::gba_request_target_city_selector_invalid_selection_retry_0801be88` |
| 人事 apply 与通用未授权 callback/prefix surface | `rom_free_csv_runtime/strategic_ai.py::gba_recruit_apply_tail_surface_0809aca0`、`rom_free_csv_runtime/strategic_ai.py::gba_strategic_com_city_command_planner_prefix_surface_08018798`、`rom_free_csv_runtime/strategic_ai.py::gba_strategic_com_candidate_select_surface_0800db3c`、`rom_free_csv_runtime/strategic_ai.py::gba_strategic_com_city_buffer_sort_surface_080ac954` |

条件变量以 `True` 起步不一定代表可达玩法分支尚未实现：有些会在得到 exact raw 或
下层 trace 后转为 `False`。但在完整 caller/mode 可达性证明之前，它仍必须归属父边界；
不能以“正常 fixture 没触发”为由从总账移除。

## 战略 COM 与势力生命周期

### 自动外交与战争目标

- [x] 闭合 `0x08015E20 -> 0x0800CF40/0x0800D130 -> 0x0809DCCC ->
  0x0809CB98` **特殊势力目标**的自动外交：证明真实调用是同步等待 `0x0809CA70 ->
  0x080C6478` 输入还是由上层状态驱动，接入公共 COM 的暂停/恢复、结果、失败和
  post-result tail。普通势力目标的候选、排序、结果和关系/同盟尾已经闭合，不重查。
- [x] 闭合上述特殊势力自动外交所复用的 `0x0809DCCC` shared negotiation gameplay/UI
  状态桥；缺真实 selector/presenter 状态时只能保持显式暂停，不得预选结果或把 apply
  标成已完成。
- [x] 对 `0x0800FF0C` target planner 做同初态、同 RNG 的模拟器逐月差分，逐项比较
  target mode、目标势力、目标城市、slot 写入/消费和 RNG 调用。
- [x] 闭合 target-slot 到 `0x0808F630 -> 0x0808E2AC/0x0808F480` 的完整战争/同盟
  选择与所有失败分支；不得发明 repointing heuristic。
- [x] 补齐 `audit_active_war_slot_launch_decision_0808f1d8` 所需 exact `0x1F8`
  current-battle work fixture，并使 ROM-anchored strategic audit 走完全部项目。
- [x] 闭合已执行非战争 COM 主链仍暴露的条件 helper、callback 和 mode：
  `0x080109B0`、`0x08018798`、`0x080942D4`、`0x0800DB3C`、`0x080AC954`、
  `0x080C152C`、`0x08012968`、`0x08008B60`；逐项证明可达输入、返回和 mutation，
  或以完整 xref/caller 证据证明静态不可达。不得把这项误写成已闭合主调度链整体重开。

### 中立城、独立事件与势力生命周期

- [x] 闭合 `0x08051FC2` 旗扬事件的触发、pending payload、武将安置、城市转属和日志，
  不只复用已闭合的 owner apply。
- [x] 实现 `0x080666DA` 周期叛乱的完整触发、即时独立、资源/武将变化和失败分支。
- [x] 实现 `0x0806712E` 周期叛乱的战争、胜负、逃脱、城市/势力结果和 RNG。
- [x] 闭合 `0x0809AD7E` 单驻将登用导致城市转属的全部资格、apply 和失败分支。
- [x] 闭合 `0x080A0764` 劝告吞并的城市、势力、武将、关系和结果转换。
- [ ] 闭合无活动在职武将势力的崩溃、中立化或继承语义；替换当前
  `_collapse_officerless_forces()` 未处理城市转属的边界。
- [ ] 闭合君主死亡、继承人选择、继承失败、放浪、再起、势力灭亡和统一/game-over
  的连续状态机。季度 `0x0806632C -> 0x08065C78/0x08066010/0x08065A9C` 已闭合
  城市四条武将链、放浪势力链、特殊势力尾链、死亡概率、太守替换和继承 apply；剩余项是
  其他入口与完整崩溃/再起/统一连续语义，不得重复登记季度子链。
- [ ] 闭合六剧本 600 个月 outcome 的 ROM parity：当前 Python 回归为
  `completed=0/6`、summary/trace/snapshot/RNG `0/5`，第 4 个剧本输出为
  `0` 个有主城市、`43` 个中立城市，因尚无 ROM 长期对照而不接受为新基线。下一步用
  相同剧本初态、玩家方也由内置 COM 控制、相同 RNG 输入做原版
  模拟器长期对照。若原版同样长期停滞，则把结果记录为
  原生 COM 能力边界并按复刻一致性闭合，不得强迫 `com_builtin` 达到
  `player_fast_unify` 的统一目标；若原版与 Python 分歧，再沿首次状态差分定位遗漏路径。
  两种情况下都不得恢复 guessed neutral claim 或添加兼容 fallback。

## 年度、月度事件与玩家战略命令

### 年度和定时系统

- [x] 闭合并接入季度 gate `0x08062F3C -> 0x08062F52 -> 0x08069A9C`：按原生顺序执行
  `0x0806632C`、两条叛乱 dispatcher 和十四个后续 event helper，保持 RNG、raw/object
  写回、玩家选择、可见文本与失败支；live `TurnManager` 不再执行旧 SFC 月度事件 pass。
- [x] 闭合一月年度根 `0x08062F5E -> 0x0806AA30`：严格按
  `0x08069AF4/0x08069E2C/0x08069E94/0x0806A790/0x0806A920/0x0806A9D4`
  执行薪俸、人口、仕官计数、登场、忠诚和民忠；六剧本登场表、400 槽 runtime 模板、
  失败支、RNG、raw/object/global 写回和可见消息均有 ROM audit 与长期回归。
- [x] 逐地址闭合每月固定尾 `0x08062F62 -> 0x0807EFDC`：四组特殊事件的日期、profile
  表、玩家选择、RNG、runtime/global 写回、失败支、可见结果和 live 调用顺序均有 ROM
  audit、focused fixture 与长期回归；不得把该 root 误写为通用税收或粮收结算。
- [ ] 闭合一月根以外的年度经济、税收、粮收、灾害和其他特殊事件的触发顺序、RNG、
  mutation 与可见结果；不得把已闭合的季度根、一月年度根、固定尾、死亡预处理或叛乱链
  重复登记。
- [ ] 闭合武将年龄、死亡、出奔、反叛、忠诚和身份变化的年度/月度状态机。
- [ ] 闭合开发、治水、商业、技术、训练、制造、密侦等 timed-task 的启动、逐月推进、
  中断、完成和 presenter 结果。
- [ ] 闭合商人/市场首月 seed、出现/消失和全部月度可见报告。

### 玩家战略命令的 gameplay 边界

- [ ] 人事：搜索、登用、褒美、施舍的全部候选、公式、取消、失败、apply 和行动日语义。
- [ ] 商人：米卖、米买、弩、强弩、军马的 availability、数值输入、价格、库存和 apply。
- [ ] 计略：埋伏、作敌、驱虎、流言、烧讨、谍报的目标、成功率、RNG、结果和失败支。
- [ ] 外交：同盟、共同、进物、劝告、破弃、俘虏、请求的普通/特殊势力结果、支付、
  关系、期限和失败支。
- [ ] 君主：处分、任命、放浪、委任、本国、属领的资格、选择、提交和生命周期影响。
- [ ] 情报：城市/势力/武将 viewer、筛选、排序、L/R 切换和信息可见性。
- [ ] 助言/访问：月度 gate、消息选择、item/aid family、apply 和重复访问语义。
- [ ] 军事非战争：移动、输送、征兵、训练、制造、密侦的候选、资源、任务和失败支。
- [ ] 对上述命令逐 family 清除调用者必须注入 native result 才能完成 gameplay 的集成缺口；
  UI/硬件副作用在后面的呈现工作组单独验收。

## 战争入口、战前与战后结算

- [ ] 闭合玩家模式的 `0x080B8E10` 战前编成 editor 输入、取消/重试、队列、资源和
  packet apply；mode 3 COM auto-row、raw-key/input cache 和 `0x48` packet 已闭合，不重查。
- [ ] 查明并实现初始天气 seed 的原生生产者，清除
  `battle_resource_surface.terrain_summary.initial_weather_seed_pending`，不得填默认天气。
- [ ] 为 battle init 提供原生 `city_toboku/city_sanzoku`，并证明 `0x020220E8`、
  current-city work、current-battle work 和 runtime-B 初始镜像一致。
- [x] 闭合 `0x080BB178` init-work root 插入表的容量、linked grouping 与原生失败分支；
  表内 22 个 real entry 只为 row root 做首空插入，战后由
  `0x0804E304 -> 0x080BAE44(0x020221FC)` 按原生字段清理，因此连续战争不再耗尽；
  不截断部署、不合成缺失 block，也不把整块默认清零。
- [ ] 闭合战争失败、撤回、延迟状态失效和 active-war resume 的原始清理分支。
- [ ] 闭合战后俘虏、登用、释放、逃脱、死亡、迁移和 linked group 的全部上层命运分支。
- [ ] 闭合 `BattleResult` 到城市 owner、force city chain、武将链、资源和外交状态的完整
  回灌；已闭合的 `0x0808B794/0x080AC004` 局部 apply 不代替上层结算。

## 玩家战场行动与 local-war 状态机

- [ ] 闭合 `0x0804B7F4` 出阵 editor/materialize：候选、格位、mode ring、runtime-B、
  init-work、occupancy、取消和失败。
- [ ] 对 `0x08032EF0` 的 11 个 primary family（计略、退却、停战、消火、寝返、修复、
  罵声、情报、委任、陷阱、出阵）逐项闭合 top wrapper 以下的结果本体、返回值和 apply；
  已闭合的 dispatcher/顶层 wrapper 不重复调查。
- [ ] 对普通攻击、移动、待机和接触后的 attack prompt 做玩家/委任/COM 共用 apply-tail
  对照，固定 readiness、action-end、位置、朝向、目标、命中、伤害、接触和 route 清理。
- [ ] 闭合移动中途接触 UI 时点、取消/确认、可继续移动与 action 消耗的模拟器差分。
- [ ] 闭合玩家计略和工程各下层 handler 的失败是否耗费行动、资源和 RNG。
- [ ] 闭合战场存档/读取后当前选择、菜单层、route-work、RNG、round/mode 的连续恢复。

## 战场 COM

### 攻击和目标选择

- [x] 闭合发石 `0x08024898 -> 0x08026638` 的 eligible list、scorer、tie、RNG、
  wrapper 参数和失败返回：只扫预建 `0x020106A8`，先写 28-byte cell bitset，按
  `u16(troops+10)` 严格首个最大值；gate-assault 优先，发石 wrapper 自身没有弩兵的
  chance(30)，海战 availability 失败不改选命令。
- [x] 闭合弩射/火矢 `0x0802484C -> 0x080266E8` 的 eligible list、射程、地形、
  scorer、tie、RNG、apply 和失败返回：`0x08071468(30)` 的 `rand(100)<30` 先返回失败，
  其余路径按 `0x0804E200 -> 0x08023C54` 和 `0x0802C31C` 分流普通弩射/火矢；无正分只
  保留 bitset 写入，不 action-end、不清 route-work。
- [x] 对普通攻击、一斉、自动突击、自动单挑、攻门的已闭合 apply 链完成 root-ladder
  integration parity：根梯 BL 顺序、wrapper direct caller、候选失败继续与 action consume
  short-circuit 已由 ROM audit 和各 focused fixture 联合固定，未重做已闭合 scorer。
- [x] 所有攻击 picker 的兵力、士气、训练、状态、能力、射程、地形输入及整数宽度已在
  normal/一斉/突撃/一騎/攻门/弩射/火矢/発石各自 callback 与 availability 范围内固定；
  共享 `0x08023B54` 使用 `u16` score、`0xEA60` 累计 cap、严格大于更新、同分首项、零分不选。

### 火计和计略 picker

- [x] 闭合火计 `0x08024EC8/0x08024454 -> 0x0802709C(mode)` 的 mode 分支、
  cell 候选、方向 atlas、score、tie、RNG、失败和 apply。
- [x] 闭合伪报 `0x080251FC` 与 callback `0x08024728`。
- [x] 闭合同士讨 `0x08025028` 与 callback `0x080246A0`。
- [x] 闭合落石 `0x08025340` 的地图/方向候选、score 和 apply。
- [x] 闭合混乱 `0x080250C4` 与 callback `0x080245E0`。
- [x] 闭合连环 `0x08025160` 与 callback `0x08024640`。
- [x] 闭合挑衅 `0x0802528C` 与 callback `0x080247B8`。
- [x] 闭合六个 picker 共用 scorer `0x08024550`、`0x08024F50` prefilter 的参数桥、
  candidate order、tie 和失败继续；移除 generic target-builder/entry-gate 代替物。

### 移动、撤退和结束语义

- [ ] 闭合 reachable-cell candidate construction 与 route-score work 的生产、消费和清理。
- [ ] 逐项闭合 `0x080254C4/0x080255E8/0x08025738/0x0802583C/0x08025968`
  五个 precontact movement wrapper 及其 objective/distance/reachable-cell selector。
- [ ] 固定上述移动家族对火、陷阱、门、墙、occupancy、特殊地形和无路径的原始分支。
- [ ] 固定各移动 wrapper 自己的 destination tie-break 与 RNG；不得外推 `0x08025BC0`。
- [ ] 闭合 `0x0802646C` 撤退资格、trigger、目标城市/无城市、成功/失败和 action 消耗。
- [ ] 闭合无合法行动时的 wait、失败行动是否继续 ladder、以及 ROM 明确存在的 class 间
  fallback；不得自行补救。
- [ ] 闭合 `0x08023780` 后仍开放的 HCOM outer tail、mode 结束、side switch 和 mode 重建。
- [ ] 闭合 `0x080506E4` 决战 continuation、selector `4`、结果 presenter、round/battle end。
- [ ] 固定 day/round termination、天气/火/状态 tick 与 battle settlement 的准确时点。
- [ ] 对整个战场 COM trace 验证 RNG 调用次数和顺序，并用模拟器 action sequence 对比
  接触、远程、攻城、计略、撤退和无行动状态。

## 玩家可见事件日志

- [ ] 建立统一结构化 schema、optional field 规则、localization key 和完整文本 renderer。
- [ ] 覆盖月/年切换、回合开始/结束和年度报告。
- [ ] 覆盖内政、训练、制造、密侦、商人和市场等定时完成消息。
- [ ] 覆盖灾害、丰歉和年度特殊事件。
- [ ] 覆盖同盟、停战、宣战、赠礼、交易、请求、俘虏外交和其他势力消息。
- [ ] 覆盖势力建立、崩溃、继承、放浪、再起、统一和 game-over。
- [ ] 覆盖武将发现、推荐、登用、移动、俘虏、释放、交换、逃脱、反叛、投降和死亡。
- [ ] 覆盖城市归属、中立化、空城接收、太守/本城变化和可见运输。
- [ ] 覆盖战争发起、双方编成和携带资源。
- [ ] 覆盖所有战场行动、成功/失败、持续效果、撤退、单挑、胜负和结束。
- [ ] 覆盖战后兵力、城市、俘虏、武将命运和势力崩溃。
- [ ] 建立玩家日志与诊断 trace 的强制隔离及禁止 pattern audit。
- [ ] 一年运行和一次完整统一/灭亡运行的日志都能无截断解析并通过事件族覆盖审计。

## 通常与上级难度

- [ ] 完成 difficulty byte 的全 ROM xref，列出每次读取、比较值和调用上下文。
- [ ] 闭合经济、训练、命令、战略 COM、战场 COM、事件和呈现的所有难度分支。
- [ ] 为每个难度分支建立相同初态/相同 RNG 的 paired fixture，证明相关差异和无关状态不变。
- [ ] 两种难度使用同一口径进入最终策略矩阵。

## UI、presenter、输入与 GBA 硬件副作用

- [ ] 闭合 controller sample、按键边沿、长按 repeat、debounce、retry/cancel 和 frame input loop。
- [ ] 闭合通用 selector、列表、城市/势力/武将 picker 和 numeric input 状态机。
- [ ] 闭合 text-object、CP932 formatter、glyph writer、字符串/整数格式化和消息窗口 pacing。
- [ ] 闭合 tilemap、BG/OBJ、OAM、palette、DMA、VRAM、display I/O cache 和 VBlank/frame timing。
- [ ] 闭合标题、新游戏设置、剧本/君主选择、启动菜单和全部 transition effect。
- [ ] 闭合新君主/新武将注册、修正、能力点、年龄、性别、头像、关系、隐藏字段和清档 hotkey。
- [ ] 闭合 START save/load、SRAM slot、错误提示、secondary persistent bank 和 storage presentation。
- [ ] 闭合 SELECT 切城、本国 quick-jump、主菜单地图、情报 viewer 和各命令 presenter。
- [ ] 闭合外交/计略复杂文本、profile frame、choice redraw 和 shared negotiation UI tail。
- [ ] 闭合战场命令菜单、编成/出阵、攻击/计略动画、天气/火、单挑、结算 popup 和 side switch。
- [ ] 闭合 BGM/SFX 触发、曲目切换、音量/声部/采样播放和帧时序；素材提取已闭合不等于
  runtime 音频呈现闭合。
- [ ] 为逻辑可见 UI、输入、视觉和音频状态建立模拟器 differential fixture；不得把所有差异
  预先分类为 cosmetic。

## Runtime 结构、存档、RNG 与素材验证

- [ ] 完成所有 gameplay-relevant runtime structure 的 owner、生命周期和 raw mirror 清单，
  包括尚未纳入 model 的 transient work area。
- [ ] 对 object record、central table、packet、current-city/current-battle work 的每次跨层复制
  建立一致性检查，消除只在局部 helper 成立的镜像假设。
- [ ] 闭合 SRAM backend、slot header/footer/checksum/signature、main/secondary bank 的原生读写和错误支。
- [ ] 闭合所有可存档时点的 encode/decode/re-encode，包括战略中间态、未决战争和战场中间态。
- [ ] 导入真实模拟器 WRAM staged snapshot corpus，逐 section hydrate/repack/diff。
- [ ] 导入真实 manual-slot save/staged payload corpus，验证 strict save 与原生 payload 双向转换。
- [ ] 导入关键路径模拟器 RNG call stream，验证 call kind、参数、值、次数和顺序。
- [ ] 补齐本地 `resource_02D.bin` 或由合法本地素材包生成该 fixture，使 battle resource
  regression 在不提交二进制素材的前提下通过。
- [ ] 维持素材 common-format、source-coverage、unclassified scan 的完整门禁；任何新高置信
  未归属 ROM source 必须先登记到本总账再调查。

## 外部自动玩家与最终策略矩阵

- [ ] 为 `player_fast_unify` 选择并强制执行 player-visible 或 omniscient 信息边界。
- [ ] 闭合前线补给、空城接收、轮换、训练、制造、治水、防御和统一路线 planning module，
  并记录每个评分输入和失败原因。
- [ ] 保证外部策略评分只进入诊断输出，不进入玩家日志，也不替代 GBA COM。
- [ ] 运行全部剧本、全部初始君主、`com_builtin`/`player_fast_unify`、通常/上级、
  史实/假想适用组合的最终矩阵。
- [ ] 每次运行明确分类 victory、elimination、timeout、world unification、player-ruler
  unification，并记录 seed/continuation、月份、战斗、行动、城市和事件数量。
- [ ] 对所有未统一、被消灭或 timeout 组合给出可复现分类。`com_builtin` 只要求与同初态、
  同 RNG 的 ROM 决策/状态/RNG 一致，不要求按期统一；`player_fast_unify` 另按外部策略目标
  评估。不能用调高月份或兼容 fallback 隐藏真正的状态差分。

## 当前验证基础设施红项

- [x] 修复 `battle_ui_audit.py` 火计 fixture 的全局 RNG/战场生成状态隔离：专用夹具固定为
  `0x08054B10` 允许的天气，不改变火计 apply 自身的 RNG 次数与顺序；四语言 UI 与交互
  战斗审计均通过。
- [ ] 在原生天气 seed 闭合后使 `war_flow_ui_audit.py` 四语言战争入口通过。
- [ ] 为 `battle_init_smoke()` 提供 exact `city_toboku/city_sanzoku`。
- [ ] 为 `battle_contact_smoke()` 提供 `0x0805C194` 所需 materialized linked-root id。
- [ ] 为 `0x0801256C` dispatch audit 提供本地提取的
  `range_122_src_08219238_u16le.tsv`，不提交私人路径或 ROM 数据。
- [x] 收口 source-only `gba_playthrough_regression.py` 两个已漂移的确定性 hash，先解释状态差异。
- [x] 收口 source-only `gba_rng_fixture_regression.py` 的 CLI playthrough RNG fixture hash。
- [x] 收口 source-only `gba_wram_snapshot_corpus.py` 两个 synthetic payload/ledger hash。
- [x] 收口 source-only `gba_save_payload_corpus.py` strict-save size 和三个 synthetic/cross-format
  payload hash，先确认 schema/state 真实差异。
- [ ] 为 `gba_quality_corpus.py` 提供合法本地 `resource_02D.bin` 并使完整质量入口通过；
  source-only matrix 已为 `19/19`，quality corpus 的资产连带红项不得重复算成新的玩法边界。
- [ ] 使 `gba_strict_verify.py` 在合法本地 fixture 齐备时完整跑完并记录最终结果，不能用
  focused smoke 代替全套验证。
- [ ] 建立“源码中的 gameplay placeholder/pending surface 必须映射到本总账”的审计；
  当前扫描到 `strategic_ai.py` 和 `commands.py` 中仍有大量条件性 pending，不能把条件分支
  与真实开放项混为一谈，也不能让真实开放项游离在清单之外。

## 全 ROM 覆盖与未知边界消除

- [ ] 建立日版 ROM 可执行区的完整函数清单和地址覆盖图，分类 direct BL、tail call、
  jump table、Thumb function pointer、callback thunk、IRQ/VBlank 和无法归属的代码区。
- [ ] 将每个已识别函数映射为“已闭合事实源条目”“本总账未勾选项的下层”“纯数据/
  presenter/硬件 helper”或“待分类”；待分类计数必须归零，不能仅以现有 Python export
  数量代替 ROM 覆盖率。
- [ ] 建立所有 gameplay-relevant ROM 表、字符串分派表、函数指针表、runtime global、
  SRAM 区和硬件寄存器访问的生产者/消费者清单，并映射到事实源或本总账。
- [ ] 将 Python public entry、地址 helper、条件性 pending/placeholder、审计 manifest 和总账
  做双向检查：源码不得存在未登记开放面，总账也不得存在没有 owner/证据入口的孤立项。
- [ ] 复核六剧本可达路径与静态不可达路径，证明没有因当前策略、fixture 或菜单覆盖不足而
  漏掉事件、命令、特殊势力、战斗 mode 或 presenter family。
- [ ] 只有上述覆盖审计归零后，后续新发现才可被判定为旧分类错误；必须先修正总账和事实源，
  不能把它作为计划外工作直接实现。

## 整体完成条件

只有同时满足以下条件，才可以宣布整部 ROM 重建完成：

- 本文没有未勾选项，也没有未登记的 gameplay/presenter/verification pending surface。
- 全 ROM 函数、间接调用、数据表、global、SRAM 和硬件访问覆盖审计没有待分类项。
- 事实源中不存在与实现冲突的公式、状态转换或完成声明。
- 六剧本长期运行、完整战争、存取档、玩家日志、难度 paired fixture 和模拟器差分通过。
- 最终策略矩阵覆盖全部声明组合，失败均可解释且不依赖 fallback。
- 仓库在干净 clone 中可复现，禁入文件、私人路径、ROM、提取素材和生成诊断均为零。
