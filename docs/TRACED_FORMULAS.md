# 三国志IV SFC ROM追踪公式 - 完整记录

## 对齐说明（重要）

本文件同时记录「ROM 追踪结果」与「Python 端是否已对齐」两件事。为了避免“公式写在文档里但程序不按它跑”，这里约定：

- ✅ 已对齐：Python 端已实现该 ROM 路径的主要数值逻辑（边界/取整/上限/下限一致）。依赖 ROM RNG 的路径由 `rom_rng.py` 与 fixture 校验随机分布/调用面。
- 🟡 部分对齐：已追踪 + Python 已实现，但仍存在已知精度差异（常见：逐帧 UI/输入节奏、调用方参数来源、BRK barrier 只能表驱动/替代实现）。
- ❌ 不对齐：ROM 已追踪，且已确认当前 Python 实现与 ROM 不一致（需要改代码而不是补文档）。

### 当前主要精度差异项

1. ROM RNG：`C1:0D40 / C1:0D81 / C1:0D2F` 已追踪并接入 `rom_rng.py`；strict audit 覆盖 A09 调用序列适配器、期望调用 fixture 与主要随机路径。逐帧输入/动画节奏仍作为外部质量 fixture，不重新打开玩法边界。
2. 内政多回合：`C5:9203` 的 turns 公式已追踪；Python 已实现 **CityTask 三段式**（录入→耗时→结算）与 turns 计算，并接入日数预算。掌机游标/手柄状态机属于 UI 精度项。
3. 内政效果：`C5:8F86 / C5:9074` 已追踪；Python 已在 `commands.py` 通过 `gba_city_policy_editor_state_machine`、CITY policy domains 与 `cmd_fortify/cmd_build_catapult` 接入。剩余差异集中在逐帧 UI/输入 cadence 与外部 emulator-diff fixture。

## 追踪状态总览

### 已完成追踪并更新Python ✅
| 项目 | ROM来源 | Python文件 | 状态 |
|------|---------|-----------|------|
| 战斗力计算 | CA:9F57 | combat.py:_get_combat_value | ✅ (base+morale+training)*base/5 |
| 伤害公式 | CA:A362 | combat.py:calculate_base_damage | ✅ 完整pipeline |
| 兵种相克 | CF:B00C | combat.py:_get_type_advantage | ✅ abs(type距离) |
| 命中率 | CA:A362 | combat.py:calculate_hit_rate | ✅ 二次权重 |
| 计略成功率 | CA:BDCC | combat.py:calculate_stratagem_success | ✅ int²×160+war² |
| 六角距离 | CF:B023 | combat.py:hex_distance | ✅ 偏移六角网格 |
| 移动力 | CB:16E8 | battle_engine.py:_calc_movement | ✅ 骑兵5/其他3 |
| 士气恢复 | CE:TAIKI_KAIFUKU | turn_manager.py | ✅ 每回合+5 |
| 武将数据 | C9:AB64 | rom_officers.py | ✅ 200人35字节 |
| 城市数据 | CB:B0BC | scenario_data.py | ✅ 43城29字节 |
| 场景城市初始值（人口/民忠/金/兵糧/開発/治水/商業/技術） | scenario_city_init（SFC 提取表） | scenario_data.py | ✅ 8字段写入；技術→tech（base_1B） |
| 技能标志 | C9:53D7 | constants.py | ✅ 9bit |
| 加权比率 | C1:0C42 | combat.py:_weighted_ratio | ✅ 100*a/(a+b) |
| 战略势力行动顺序 | 080635F0→08062F74→0801A11C | turn_manager.py:_generate_force_order / strategic_ai.py | 已按 0x02013507 势力表、100 轮双随机交换、0x02013506 resume index 实现 |
| GBA 战场 COM precontact movement | `0x080254C4/0x080255E8/0x08025738/0x0802583C/0x08025968`；selector `0x0802D2E4/0x0802D488/0x0802D6A0/0x0802D8A0/0x0802DAB4` | `rom_free_csv_runtime/battle_loop.py` / `battle_gameplay_audit.py` | ✅ 五个 wrapper 的 row-major 候选、terrain/occupancy/battle-side/capability/height/projection、无目标/无路径、strict tie 与 RNG 已接入；`0x0802DAB4` 拒绝格清 route `0`，接受格覆盖 `2*score + rand(3)`，再 strict-max 取首项；成功委托 `0x08030F44`，失败不补攻击/待机 |
| GBA profile 姓名/读音/五维 | 0x082095C0, stride 0x24；scenario officer runtime-A 0x20D6B8, 6×400×0x14 | gba_profile_runtime.py / gba_officer_runtime.py / scenario_data.py | ✅ CP932+gaiji 姓名；每剧本 runtime officer slot 先经 runtime-A `profile_index` 映射，再 hydrate 真实 profile 到可玩武将 |
| GBA 剧本 header / 显示年月 | header 0x21C34C, 6×0xA4；剧本选择文本 0x0F018C | scenario_data.py | ✅ raw header 为 189/11, 194/10, 201/9, 208/8, 221/3, 235/1；实际开局按剧本文本 +1 月：189/12, 194/11, 201/10, 208/9, 221/4, 235/2 |
| GBA 提取素材包 | ROM 数据表/文本/字库/音频/战斗图形资源 | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_assets.py / scenario_data.py / gba_battle_rom.py / gba_text_message_regression.py / gba_battle_resource_regression.py | ✅ 可提取到 `gba_extracted_assets/`，提取入口会重建素材目录以避免旧文件残留；`README.txt`、`graphics/README.txt`、`font/README.txt`、`text/README.txt`、`data/README.txt`、`audio/README.txt` 会直接说明哪些 PNG/BMP、MIDI/WAV、TXT/TSV/JSON 是通用可读文件，哪些 `.bin/.4bpp/.bgr555/.bgmap/.gba_wave/.pcm8s/.portrait` 是 runtime parity raw 数据；存在 manifest 时剧本核心数据、每剧本 city/force/officer runtime-A 原始表、带城名/武将名/势力初始归属的可读 JSON、profile/static/search 表、文本窗口、font-glyph code 窗口、ROM 指针引用的 1415 条 CP932/ASCII 字符串、92 组连续字符串指针表、17 组二次引用 ROM 指针表、26 个二次 ROM 指针表目标块、7 组二级数据指针表与 153 个目标块、音频 song table/header/track/tone bank、战斗模板、指令标签、40 个 battle resource 及其原始 KOEI-LZ 压缩流、147 个 compact/direct 战场 terrain/visual 解压资源、272 个去重后的战场 terrain resource 原始块及其原始 KOEI-LZ 压缩流、147 组地形 raw/low/high 层、131 张完整背景图、16 张 220-byte visual-layer 可视图、城市信息页 13 个 4bpp 资源、城市信息页 4 组 BGR555 palette、592 个脸谱头像块及各自 BGR555 palette、25 个嵌入 palette 的 native 4bpp 图块资源、9 组代码加载的 native pointer table、195 张按 screen-map 还原的 native 背景图、24 张按显式 tilemap 还原的 native 原生尺寸背景/局部图（`0x08285430` 的 23 张，以及 `0x0823BB00` resource 06/07 按 `0x0823BB20` palette 精确还原的 1 张）、15 组静态 `0x080014C4` BG tilemap-copy 源数据、119 个静态解析到的 native direct load 源素材、41 组 code/table referenced BGR555 palette（含低地址 `0x0827FDC8..0x0827FFC8` palette blocks 与 `0x08280B48` 的 192 色 palette block，且跳过 direct-load 已覆盖 palette），以及 `0x0827A034` 容器内 2 个 tilemap 指针和 `0x0827A03C` 起的 17 组 64 色 BGR555 palette chunk、`0x08246C08` 引用 4bpp 指针表的 152 个线性 tile 资源、battle setup 5 组 BGR555 palette、战场数字字形 11 个 8×8 4bpp glyph、`0x0827DD28` 指针表的 10 个独立 4bpp 图形资源和 1 个 native 表复用资源、`0x081E24A4 / 0x081F77D8` 变长 BGR555 palette 指针表的 77 项 palette block 直接从素材目录读取；`--common-formats` 额外导出按游戏内部 tile/screen-map 布局与原生 BGR555 palette 渲染的 BMP/PNG 图像，battle command label 额外生成 30 张标签总览 contact sheet，battle resource `resource_25` 按 `10×6 tiles / 80×48` 导出 tile-index/palette-bank 可视图，并用 resource `0x21` 的 command-label atlas、tile base `0xD0` 和 `0x08280748` OBJ palette bank 10 渲染出原尺寸彩色 PNG/BMP 与 4 倍可读图，272 个去重后的 battle terrain resource 本体也会按原生结构导出：184 个 20×11 byte-grid 放大为 `160×88`，88 个 10×11 4bpp background 用战斗 BG palette 输出为 `80×88`，147 组 terrain raw/low/high 层和 16 个小 visual-layer payload 按战场格子每格 8×8 放大成 `160×88`，战场数字 glyph 按 ROM 加载的 32 色 palette 拆成两组 16 色窗口导出单字、原尺寸总览和 4 倍可读总览，`0x0827DD28` 图形按同一 palette 拆成两组 16 色窗口导出单图，所有已知和 code/table referenced BGR555 palette 额外写出精确 swatch PNG/BMP/PGM，`0x0827A034` palette container 会把前 2 个 tilemap 指针单独保存，并把 `0x0827A03C..0x0827A8BC` 拆成 17 张 64 色 swatch，`0x081E24A4 / 0x081F77D8` 的变长 BGR555 block 按 16/240/256 色分别写出 swatch PNG/BMP/PGM，native/direct 线性 tile 与 `0x08246C08` 引用 4bpp 指针表资源会按已确认的游戏内部布局输出；其中 `0x08261714`、`0x08262714` 及 `native_tile_table_08263714` 的 resource 08/09 按游戏的 `16×1` 个 `2×4` tile 大块输出为 `256×32`，`native_bg_table_08285430` 中实为 4bpp tile + BG map 的资源按显式配对导出，30×35 map 输出 `240×280`，15×6 map 输出 `120×48`，9×5 map 输出 `72×40`，native pointer table 的单独 tile sheet 也会生成同名 PNG/BMP；`native_bg_table_0828633c` 是 55 指针表，27 组 4bpp tile + `30×20×2` map 会用两套 BGR555 palette 输出 54 张 `240×160` screen 图；`0x0826524C` 表中代码通过 `0x080014C4` 复制的局部 tilemap 另按 `30×6` / `20×6` tiles 与 palette bank 7 导出 display_maps PNG/BMP；所有静态 ROM 来源的 `0x080014C4` copy 另输出 raw `.bgmap.bin`、tile-index/palette-bank 可视图，4 组静态 render spec 的 tile source 也会单独导出 `.4bpp.bin`、原尺寸 tile sheet 和 4 倍可读 PNG/BMP/PGM，已能配回 tile/palette 的 `0x0822B940`、`0x0823B650`、`0x08247188`、`0x08248608` 会额外渲染为游戏像素尺寸 PNG/BMP，direct tile/memcpy 源地址若精确命中 city-info、native tile pointer table，或已由静态 tilemap render spec 证明 tile/palette 配对，会额外输出对应原生 palette 的 PNG/BMP 变体，文字额外生成 UTF-8 `.txt`、JSON 与 TSV 索引，63 首 Standard MIDI (`audio/midi/*.mid`) 和逐曲摘要会被 smoke 验证 MThd/MTrk、format、division 与 track 数，另保留 `audio/m4a_native/*.m4a` GBA M4A/Sappy 原生序列副本；tone bank 内 72 个 DirectSound wave 指针也会导出为原始 GBA wave、signed PCM、逐样本 JSON 和普通 WAV (`audio/samples/*.wav`)；`python -S gba_asset_common_format_audit.py` 会快速检查当前素材包的 manifest 自哈希、每个条目的文件存在性/大小/SHA256、无重复路径、无未索引素材文件、README 导览、PNG/BMP/PGM/MIDI/WAV/text 结构、manifest 尺寸一致性、PGM→PNG/BMP 覆盖，并逐项比对带 BGR555 元数据的 PNG PLTE / BMP palette 哈希；所有 `_x2.png` / `_x4.png` 还必须有同名基础 PNG，且逐像素严格等于 2 倍或 4 倍放大。审计还会解码代表性总览 PNG 像素并检查非空/非全同色，扫描所有 PNG/BMP 的单色图是否按最终显示颜色落在显式允许类别，逐 track 解析 MIDI 事件流并对齐 note/duration 摘要，检查 WAV 波形不是单值静音 |
| GBA BMP/PNG 通用格式一致性 | manifest 中所有同名 `.bmp` / `.png` 图像 | gba_asset_common_format_audit.py | ✅ 快速审计会解码所有 BMP，并和同名 PNG 逐像素比对底层 RGB；PNG 的透明 alpha 不参与这项比较，因为 BMP 没有 alpha 通道。该检查能直接发现 BMP BGR/RGB 通道错置、palette 写错、行顺序倒置或 BMP/PNG 内容不同步的问题。 |
| GBA 资产包完整审计入口 | `gba_extracted_assets/manifest.json`、ROM 来源入口、未归属 ROM 指针目标 | gba_asset_full_audit.py / gba_asset_common_format_audit.py / gba_asset_source_coverage_audit.py / gba_asset_unclassified_scan.py | ✅ `python -S gba_asset_full_audit.py` 是当前素材包完整门禁：先跑通用格式审计，再跑 ROM 来源覆盖审计，最后重新生成 `gba_extracted_assets/audits/unclassified_rom_sources.json/.tsv` 并硬性要求高置信未提取目标为 0；低置信类别也只能落在当前已审计的四类上，且数量不能超过已审计上限（36 个空白/擦除区、241 个已提取非指针 payload 内偶然值、25 个 Thumb code pointer 值、16 个未对齐值）。完整门禁还会额外从 `0x08000000` 探测整段 ROM 指针目标，用来证明 `0x080D0000` 之前的代码/跳转表区域没有把高置信候选漏进素材区；当前低地址探测为 2232 个未归属目标，高置信为 0，分类为 401 个 low-ROM code/literal、42 个 low-ROM code pointer table、470 个 Thumb code pointer 值、1152 个已提取非指针 payload 内偶然值、131 个未对齐值和 36 个空白/擦除区。来源覆盖审计还要求核心 raw 数据表的 `source_addr/source_offset/byte_count` 与 ROM 原区间逐字节一致，要求战场解压资源、战场背景 payload 和地形 raw/low/high 层记录并校验 compressed/derived provenance，并要求 KOEI-LZ 压缩 blob 无空洞：terrain 压缩流合并后正好覆盖 `0x084A2442..0x084BA43D` 共 98299 字节，battle 压缩流合并后正好覆盖 `0x084BA43D..0x084C6120` 共 48355 字节。当前重建后的素材包 `entries=41066`，完整审计通过，`manifest_sha256=75e53fd4615b8e026e8ee398fe6633fed5ee73cc8d5ba98e9fe43001ed680eab`。 |
| GBA native direct memcpy 可读数据 | `0x08000ECC` 固定实参 direct memcpy | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 除原始 `.bin` 外，已确认的数据型 memcpy payload 会导出通用格式：`0x081E1718` 写为 `SAN_AGB` UTF-8 txt，`0x081E2E40` 的 `7×6` battle direction-priority atlas 写为 TSV 和 `96×112` 矩阵 PNG/BMP/PGM，`0x0823BC20` 与 `0x08247B78` 写为 u16le TSV；快速审计固定检查 kind 数量、atlas 尺寸、signature 文本和 TSV 表头。 |
| GBA native direct 小图可读放大 | `0x080013C8` direct tile-load；`0x08000ECC` direct memcpy 中的 4bpp tile payload | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ direct tile/memcpy 的基础图仍按游戏内部行宽和 tile 顺序输出；任一轴小于等于 96 像素且不是单色的可视图会额外写出 4 倍 `_x4` PNG/BMP/PGM，exact-palette 变体也会写出 4 倍 `_x4` PNG/BMP。当前快速审计固定要求 32 组 direct tile x4、18 组 direct memcpy x4、49 组 direct tile exact-palette x4 与 38 组 direct memcpy exact-palette x4；其中 `0x0823F348/0x0823F328`、`0x0827C0E4/0x0827C0C4`、`0x0827DD94/0x0827DD54` 这三组 ROM 内紧邻的 direct tile + BGR555 palette 会额外输出彩色 PNG/BMP，`0x0827DD54` 按两个 16 色 window 分开；`0x0827F7E8..0x0827F928` 的 11 个战场数字 glyph direct memcpy 命中会按 `0x0827DD54` 两组 palette window 输出彩色 PNG/BMP 与 `_x4`，并检查代表性尺寸如 `src_0823F348_count_016_x4.png` = `512×32`、`src_0827EC38_count_064_x4.png` = `512×128`、`src_0826512C_count_009_native_tile_table_0826524c_palette_08265260_x4.png` = `512×32`。 |
| GBA native BG screen map 可视化 | 七组 native BG pointer table 中的 1200 字节 map payload；`0x0826524C` 局部 map payload；`0x08285430` / `0x0823BB00` 显式 tile/map 配对 | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 71 个 `30×20×2` BG screen-entry map 除 raw `.bin` 外，会按游戏内部 `30×20 tiles / 240×160` 导出 tile-index 与 palette-bank PNG/BMP/PGM；`native_tile_table_0826524c` 的 raw map `resource_01/resource_03` 也分别按 `20×6 / 30×6` tiles 导出同类可视图。`native_bg_table_08285430` 另按显式配对导出 23 张原生尺寸 screen 图：30×35 tiles 为 `240×280`，15×6 tiles 为 `120×48`，9×5 tiles 为 `72×40`；`native_bg_table_0823bb00` resource 06/07 另按代码加载的 `0x0823BB20` palette 显式导出 1 张 `240×160` screen 图，并禁止再用不匹配的 table-wide palette 输出该 pair；其中非 1200 字节 map 也有 tile-index 与 palette-bank 可视图；`native_bg_table_0828633c` 另覆盖 27 组 4bpp tile + `30×20×2` map，并用两套 BGR555 palette 输出 54 张 `240×160` screen 图。快速审计固定检查每张表的 map 数、metadata、代表性 PNG 尺寸和 common path。 |
| GBA `0x08263714` 小 BG map | `native_tile_table_08263714` 的 140/280 字节 screen-entry payload | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 24 个小块按显式 resource id 布局导出：140 字节块为 `10×7 tiles / 80×56`，280 字节块为 `20×7 tiles / 160×56`；每项都有 tile-index 与 palette-bank PNG/BMP/PGM。快速审计固定检查 24 项 metadata、代表性尺寸和 common path，asset smoke 检查 `resource_11_tile_indices.png`。 |
| GBA native `2×4` metatile 横条 | `native_tile_table_08263714` resource 08/09；direct loads `0x08261714/0x08262714/0x0825D714/0x0825F714` | gba_extract_assets.py / gba_asset_common_format_audit.py | ✅ 这些资源按游戏内部 `16×1` 个 `2×4` tile 大块还原，不再把 raw tile 流简单按 32 列铺平，也不再形成 `8×2` 浏览矩阵；输出仍为 `256×32`，但 tile 顺序是每 8 个 tile 先组成一个 `2×4` metatile，再横向排列 16 个。native pointer table 中任一轴小于等于 96 像素且非单色的 tile sheet 额外写出 `_x4` PNG/BMP/PGM，带原生 palette 的小 tile sheet 也写出 `_x4` PNG/BMP；当前审计固定要求 52 张 native pointer tile-sheet `_x4` PNG 和 73 张 palette tile-sheet `_x4` PNG。快速审计会从 raw 4bpp 重新还原该布局并逐像素比对 PGM，同时检查 `metatile_columns=16`、`metatile_rows=1`、`display_layout_role=game_internal_16x1_metatile_strip` 和代表性 `_x4` 尺寸。 |
| GBA 主文本字库 | `0x080B2B84 -> 0x080B219C -> 0x080B20EC`，glyph table `0x081E5EAC`，code table `0x081F584C` | gba_extract_assets.py / gba_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ `0x081E5EAC` 到 `0x081F584C` 正好是 `0x07CD` 个 `0x20` 字节 8×8/4bpp glyph；`0x081F584C` 编码表同样为 `0x07CD` 项并保持有序，后接 `0xFFFF` 哨兵；运行时 `gba_main_text_glyph_lookup_080b20ec` 已按 ROM `0x080B20EC` 二分查表语义执行首项、末项、哨兵和缺失项；`gba_main_text_glyph_writer_080b219c` 已覆盖 `0x080B219C` 的 lookup 调用、`glyph_id * 0x20 + 0x081E5EAC` 字形定位、32 字节 glyph 到 `0x02021E78` 的 bit 展开、`0x02022078` transfer flag 两条分支在显式 raw 状态下的写回：zero-flag 分支执行 `0x080013C8 -> 0x08002698` 并把展开 glyph raw 写入 VRAM，nonzero 分支把展开 glyph raw 写入 `0x0201DD74 + ((tile - dest) << 1)`，并已覆盖 config>2 时 tile attribute 加 `0x1000`、四个连续输出 halfword 写入，以及 `0x080B2A14(text_object,4)` 对 `text_object+0` 的递进/按 `text_object+4` wrap；`gba_text_object_char_write_080b2648` 已覆盖 `0x080B2648` 的 `0x0201DD72` control word mode 1/2 分支，mode 2 digit/upper-hex selector 经 `0x080B25F0` 写 config 后清零，mode 0 入口 `gba_text_object_cursor_wrap_080b2084` 已覆盖 `0x080B2084` 的 signed cursor x/y wrap、line-step advance 和 y-overflow return，`gba_text_object_char_write_mode0_dispatch_080b270e` 已覆盖 `0x08/0x09/0x0A/0x0D/0x1B` 控制码，`gba_text_object_halfwidth_glyph_writer_080b2504` 已覆盖 `0xA5..0xDF -> 0x80..0xBA` 和范围外写 0，`gba_text_object_ascii_glyph_writer_080b2440` 已覆盖 `0x080B2440` 的 `0x20..0x5F` 低字节范围门、`0x0806C07C`/`0x081F71E0` 20 字节表查找、`floor(config / 3)` 分组、space/table-miss 零值、`s16(config)>2` 时 base 加 `0x1000`、以及 `(base, base+1)`/range-miss `(0,0)` 输出 pair，`gba_text_object_render_update_080b4654` 已覆盖 `0x080D0E68` pair-store trace、`0x080D1460` rect store、`0x080B1F7C` 按 `0x02022078` 分支的 shadow tile-source 写入、`0x080014C4` call plan，以及显式 output/BG cache/VRAM raw 下的 `0x080014C4 -> 0x08002978 -> 0x0800437C` 目标 VRAM raw 写回，`gba_text_object_mode0_post_writer_cursor_advance` 已覆盖 render 后 `0x080B2786` double-byte cursor_x +2 与 `0x080B2986` half-width/ASCII cursor_x +1，mode0 double-byte handoff 现在可在显式 raw glyph/code/scene/transfer 状态下执行到 `0x080B219C`→render→post-cursor，mode0 ASCII/half-width handoff 也可在显式 transfer raw 状态下执行到 `0x080B2440`/`0x080B2504`→render→post-cursor；缺 raw state 与完整 native frame integration 仍为 native boundary，text clear/flush 的 raw scratch/VRAM 物化已覆盖；`gba_format_emit_sjis_chunk_capped_080b2b84` 已覆盖 `0x080B2B84` 的 ASCII/half-width/SJIS 双字节解析、tab count 公式、cap-blocked 双字节退出、invalid lead 退出和 `0x080CBB38` writer-callback 调用计划；当 writer descriptor callback 为 `0x080B2648` 且提供显式 text-object 与 `0x0201DD72` raw 状态时，会执行 `0x080CBB38 -> 0x080B2648` callback 并写回 text-object/control-word 副作用；若同时提供 glyph/code/scene/transfer/BG/VRAM raw 状态，还会继续进入外层 `0x080B2648` mode0 writer/render 路径；其他 callback target 和完整 frame/UI 集成仍为 native boundary；`gba_format_parse_flags_080b2dc4`/`gba_format_parse_width_080b2f24`/`gba_format_parse_precision_080b2fa8`/`gba_format_parse_length_080b2ff0` 已覆盖 `0x080B3578` format-loop 前置 parser helpers：flags `-/+/#/0/空格`、width digits/`*=-1`、optional `.precision` 复用 width parser、以及单字节 `h/l` length modifier；`gba_format_vprintf_sjis_core_plan_080b3578` 已覆盖 `0x080B3578` 的 literal buffer `0x02021D78`、pre-percent/final `0x080B2B84` flush、`%%` 字面 percent、parser helper 调用顺序、`*` width/precision vararg 消费、`%X/%d/%i/%o/%u/%x` 到 `0x080B3220`、`%s` 到 `0x080B3498`、`%c` 到 `0x080CBB38` 的 conversion dispatch plan；在显式 text-object/writer-descriptor/`0x0201DD72` raw 状态下，literal flush 会执行 `0x080B2B84` 并写回 text-object/control-word，`%c` 会执行 `0x080CBB38 -> 0x080B2648`，整数 conversion 会执行 `0x080B3220` 并按 lower emit phase 顺序写回 raw 状态，若同时提供 glyph/code/scene/transfer/BG/VRAM raw state 还能继续进入外层 mode0 writer/render；`%s` 在调用方提供 vararg 地址对应 raw 字符串时会执行 `0x080B3498`，缺 raw 字符串时保留为显式 native boundary；未支持 conversion 只记录 ROM unsupported branch；`gba_format_to_buffer_wrapper_080b4fec` 已覆盖 `0x080B4FEC` 的 `text_object+0x20` output-buffer pointer 生命周期、非零 outbuf 首字节清零、保存的原始 `r2` format 指针、`r7+0x18` 指向保存原始 `r3` 的 vararg pointer、`0x080B5014 -> 0x080B3578` core call，以及 21 个 whole-ROM direct BL caller 集合；`gba_format_itoa_radix_recursive_080b303c` 已覆盖 `0x080B303C` 的 signed quotient/remainder 递归 digit builder、hex 大小写偏移、返回指针和终止符写入；`gba_format_print_integer_080b3220` 已覆盖 `0x080B3220` 的 sign/prefix flags、width/precision、left/zero/space padding 和 `0x080B315C`/`0x080B3104`/`0x080B31D4` emit phase order；`gba_format_prefix_emit_080b315c` 已覆盖 sign byte 和 `flags&0x20` hex-prefix callback call plan，`gba_format_zeroes_then_chunk_080b3104` 已覆盖 signed zero-count loop 以及尾部 `0x080B2B84(context, chunk, 0x7FFF)`，`gba_format_pad_repeat_080b31d4` 已覆盖 signed count pad-char callback loop；三者在显式 text-object/`0x0201DD72` raw state 下均可执行 `0x080CBB38 -> 0x080B2648` callback trace 并写回 text-object/control-word；若同时提供 glyph/code/scene/transfer/BG/VRAM raw state，也可继续进入外层 `0x080B2648` mode0 writer/render 路径；`gba_format_print_string_080b3498` 已覆盖 `0x080B3498` 的 strlen/precision、visible-length cap、left/right alignment、zero/space padding 和 `0x080B2B84`/decoded `0x080B31D4` phase order。提取器导出原始 glyph table、u16 code table、1997 个单字 raw/PGM/BMP/PNG、JSON/TSV 索引、`256×504` 原尺寸总览和 `1024×2016` 4倍可读总览；除空白 glyph 0 外，1996 个单字也各自写出 `_x4` PGM/BMP/PNG（8×8 放大为 32×32），所以单文件本身也能直接辨认。当前 1945 项为普通 CP932、52 项为 GBA gaiji，全部有 `decoded_text`；`gba_assets.py` 可直接读取三份主字库资产，快速审计固定检查表大小、首尾 code、代表性 PNG、代表性 `_x4` 和总览尺寸，并将总览按 glyph id 32 列 row-major 逐格比对到 1997 张单字 PNG，确认最后空白格为黑底，`contact_sheet_x4.png` 为严格 4 倍像素放大。 |
| GBA 战场数字字形 | `0x08021682` palette load，glyph table `0x0827F7E8`，palette `0x0827DD54` | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 11 个 `0x20` 字节 8×8/4bpp glyph 会按两组 16 色 BGR555 palette window 输出单字 PNG/BMP/PGM；除单色 glyph 04 外，每个 palette window 单字还写出 `32×32` `_x4` PNG/BMP/PGM。另保留两组原尺寸 `88×8` 总览和 `352×32` 4 倍总览；快速审计逐格比对两套原尺寸总览和 11 张单字 PNG，确认总览 `_x4` 与非单色单字 `_x4` 都是严格 4 倍像素放大，且单色 glyph 04 不写无意义 `_x4`。 |
| GBA 战斗指令标签 | battle command label atlas，battle setup OBJ palette `0x1A0` | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 30 张 `24×24` 标签按原生 BGR555 OBJ palette 输出 PNG/BMP/PGM，并额外输出 `96×96` `_x4` PNG/BMP/PGM；同时保留 `120×144` 全标签总览；battle resource `resource_21` 也会在 `graphics/battle_resources/command_label_atlas/` 下输出同一 palette 的 `120×144` 彩色 contact 图和 `480×576` `_x4` 可读图，并在 `graphics/battle_resources/tile_sheets/` 下输出完整 `128×136` atlas 的 `resource_21_battle_setup_obj_palette_0x1a0.png/.bmp`。快速审计逐格比对全标签总览和 30 张单图，并确认每张 `_x4` 与 resource_21 contact `_x4` 都是严格像素放大；strict smoke 固定检查代表性单图 `_x4` 与总览尺寸。 |
| GBA 音频通用格式索引 | M4A/Sappy song table、tone bank、DirectSound wave sample | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 63 首歌保留原始 song header/track event stream，并导出 Standard MIDI；72 个 DirectSound wave 指针保留 GBA wave/PCM，并导出普通 WAV。`audio/README.txt` 在音频根目录明确列出可播放的 `audio/midi/song_XX.mid`、`audio/samples/sample_XX_XXXXXXXX.wav`，并把 `audio/songs/*.bin`、`audio/m4a_native/*.m4a`、tone bank、GBA wave/PCM 标为 native/raw engine data；`audio/m4a_native/*.m4a` 是 GBA M4A/Sappy 原生序列副本，不是 MPEG-4/AAC 播放器文件，也不计入通用可播放音频数量。音频目录另写 `audio/song_table.tsv`、`audio/samples.tsv`、`audio/tone_banks.tsv`、`audio/tone_bank_voices.tsv`，直接列出 MIDI/WAV/native 路径、track 数、note 数、采样率、loop、tone voice 与 sample 绑定；快速审计固定检查 README 提示、四个 TSV 的 kind 和行数，并逐项交叉验证每首歌的 header/track raw、native M4A 副本、MIDI、MIDI summary，每个 sample 的 GBA wave、PCM、WAV、sample JSON，以及 tone-bank voice 到 sample/WAV 的引用一致性；strict smoke 检查表头与行数。 |
| GBA 脸谱头像总览 | face code table `0x08219DDC`，face resource pointer table `0x08280CC8`，592 个 `0x3E0` 字节头像块 | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 每个头像块继续按自身 16 色 BGR555 palette 导出 `40×48` PNG/BMP/PGM；除最终显示为单色的 face 591 外，其余 591 张额外导出 `160×192` 的 `_x4` PNG/BMP/PGM，单独打开也能看清；另生成 truecolor 总览 `graphics/face_portraits/contact_sheet.png` (`1280×912`) 和 2 倍总览 `contact_sheet_x2.png` (`2560×1824`)，每个头像在拼图前按自己的原生 palette 渲染。总览按 face index 32 列 row-major 排列，最后一行空格必须为黑底；快速审计固定检查单图、`_x4`、两个总览尺寸和 kind 计数，并把 592 个总览格逐像素比对到对应 `face_NNN.png`，同时确认 `contact_sheet_x2.png` 是严格 2 倍像素放大，strict smoke 检查索引、代表性 `_x4` 和 x2 PNG 尺寸。 |
| GBA 城市信息页图形总览 | city-info asset table `0x08272380` 与 4 套 BGR555 palette `0x082723B4` | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 13 个 city-info 4bpp 资源继续按原生 tile 宽高导出，每个资源使用 4 套 palette 写出 PNG/BMP；`0x2000` 字节大页拆成两张游戏显示页，每页按内部 `16×1` 个 `2×4 tiles` 大块顺序导出为 `256×32`，文件名为 `resource_XX_page_00/01_palette_YY.png`，不再把两页拼成 `256×64`；这些大页和 resource 06..12 的短条带都会为每套 palette 额外写出 `_x4` PNG/BMP，`256×32` 放大为 `1024×128`，`128×8` 放大为 `512×32`，`128×16` 放大为 `512×64`；另生成 truecolor 总览 `graphics/city_info/contact_sheet.png` (`4864×128`) 和 2 倍总览 `contact_sheet_x2.png` (`9728×256`)。总览按 19 个游戏显示页列、4 行 palette 排列，每格 `256×32`，短条带不拉伸；快速审计逐像素检查 6 个大页的 12 张 PGM 与实际 palette PNG 都是 `16×1` 游戏页顺序、总览图每个 palette/display-page 格子与对应单图完全一致、2 倍总览只是像素放大、76 个 `_x4` 路径和代表性尺寸，strict smoke 固定检查索引与尺寸。 |
| GBA 大批图形素材总览 | battle resources / battle terrain / native embedded 4bpp / referenced 4bpp pointer tables | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ `--common-formats` 会额外生成可直接浏览的总览 PNG/BMP/PGM：39 个 battle resource tile sheet 固定格总览 `1024×1360`，其中 35 个任一轴小于等于 96 像素且非单色的 tile sheet 额外写出 `_x4` PNG/BMP/PGM；131 张完整战场背景除单图外额外写出 `_x4`，总览 `960×968`；16 张 visual-layer 除单图外额外写出 `_x4`，总览 `640×352`；compact/direct 的 raw/low/high 地形层每张都额外写出 `_x4`，并分别总览为 `1280×616` 与 `1280×1056`；184 个 terrain byte-grid 每项额外写出 `_x4`，总览 `1280×2024`；88 个 terrain 4bpp background 每项额外写出 `_x4`，总览 `880×704`；25 个 native embedded palette 小图按各自 palette 渲染为 `200×200` truecolor 总览，快速审计按 resource id 5 列 row-major 逐格比对到对应单图；`0x08246C08` 的 152 个 referenced 4bpp 资源以 `128×128` 固定单元格生成 `2048×1280` 总览，并额外输出 2 倍浏览总览 `4096×2560`；`0x0827DD28` 的 10 个 referenced battle 4bpp 资源按两组 palette window 生成 `1280×256` truecolor 总览，排列为 palette-window 行、resource-id 列，9 个小图和对应 18 张 palette 图额外写出 `_x4` PNG/BMP。快速审计固定检查 kind、索引、数量和代表性尺寸，并额外扫描所有小 PNG：除显式允许的单色/空白图外，任一轴小于等于 96 像素的单图都必须有同名 `_x4`；battle resource tile sheet 总览会按 resource id 8 列 row-major 逐格比对到对应单图，最后空白格必须为黑底；战场完整背景、visual-layer、compact/direct raw/low/high 地形层、terrain byte-grid 和 terrain 4bpp background 总览都会按各自索引顺序逐格比对到对应单图，最后空白格必须为黑底；`0x08246C08` 总览会按 resource id 16 列 row-major 逐格比对到对应单图，最后 8 个空白格必须为黑底，`contact_sheet_x2.png` 必须是严格 2 倍像素放大；`0x0827DD28` 总览会逐格比对每个 palette window/resource 单图，确保总览不是把不同 palette 或资源错排成浏览矩阵。strict smoke 固定检查代表性新增 `_x4` PNG 尺寸。 |
| GBA native embedded 4bpp 小图 | embedded table `0x08281608`，25 个自带 palette 的 5×5 tile 资源 | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 每个资源按自身 BGR555 palette 输出 `40×40` PNG/BMP/PGM；除最终显示为单色的 resource 24 外，其余 24 项额外写出 `160×160` `_x4` PNG/BMP/PGM；`resources.json` 记录原图和 `_x4` 路径。快速审计固定检查 24 个 `_x4` kind 计数、索引路径和代表性尺寸，strict smoke 检查 resource 00 的 `_x4` PNG。 |
| GBA `0x08246C08` referenced 4bpp 小图可读放大 | `0x08246C08` 152 项 4bpp resource pointer table | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 每个资源仍按已确认的 `16` tile VRAM 行宽输出基础 PGM/BMP/PNG；其中 151 个任一轴小于等于 96 像素且非单色的条带会额外写出 `_x4` PNG/BMP/PGM，例如 `resource_036_src_083BAF5C.png` 保持 `128×8`，`resource_036_src_083BAF5C_x4.png` 为 `512×32`；`resource_151_src_083C1D5C` 与 `0x0827DD28` 战场 4bpp resource 00 共用源地址，因此还会用 `0x0827DD54` 的两组 16 色 palette window 输出 `*_battle_palette_window_00/01.png` 和 BMP。总览图按 resource id 16 列 row-major 固定单元格输出，快速审计逐格比对 152 个资源格与对应 PNG、8 个空白格与黑底、以及 2 倍总览的严格像素放大；同时固定检查 x4 kind 计数、索引中的 `readable_x4_paths` 和代表性尺寸，strict smoke 检查 `resource_036` 的 x4 PNG。 |
| GBA 文本窗口通用格式 | `gba_text_message_regression.py` 中已知 CP932/u16/raw/code 文本窗口 | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 已知 19 个 CP932 text window 除原始 `.bin` 和 `text_windows.json` 外，会写出同名 UTF-8 `.txt`；`advice_message_id_table` 会写出同名 `.tsv`；8 个 code-head window 会写出 Thumb halfword TSV，2 个 raw pointer/data window 会写出逐字节 TSV；`font/windows` 下重复用于字库逻辑的 4 个 font-glyph code window 也会写出 halfword TSV。快速审计和 asset smoke 固定检查代表性 TXT/TSV 内容、表头和行数。 |
| GBA 数据表通用格式 | profile/static city/scenario/battle/search 结构化表 | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_strict_verify.py | ✅ 运行时仍保留原始 `.bin`，同时导出 29 个 TSV：profile、static city、scenario headers、battle terrain cost、deployment template、non-naval mirror、battle resource offset、`0x080474BC` battle template payload summary/bytes、battle terrain resource offset、search area city table，以及六个剧本各自 city/force/officer 初始表。TSV 使用已有 decoder 字段，包含城名、武将名、势力归属、资源数值和链表关系；battle template payload 逐字节 TSV 固定覆盖 resource `0x04/0x05/0x1C/0x1D/0x1E/0x1F` 共 13440 字节；快速审计固定检查行数与代表性内容。 |
| GBA code/table referenced data candidates | ROM pointer scan 中确认需要正式覆盖的小数据段 | gba_extract_assets.py / gba_asset_common_format_audit.py / gba_asset_source_coverage_audit.py | ✅ `data/referenced_data_candidates/` 包含 134 段 code/table referenced data candidate，共 82440 字节；每段保留 raw `.bin`、逐字节 TSV、u16le TSV、u32le TSV，并由 `data/referenced_data_candidates.json` 记录来源地址、结束地址、长度、引用源和数据角色。另有 `data/referenced_pointer_table_targets/` 的 26 个二次 ROM 指针表目标块，以及 `data/referenced_data_pointer_tables/`、`data/referenced_data_pointer_table_targets/` 的 7 张二级数据指针表和 153 个目标块。快速审计固定检查这些 raw/TSV/JSON 索引，来源覆盖审计固定比对范围、表地址、指针数量和目标边界。 |
| GBA raw 素材覆盖审计 | manifest 中所有原始 `.bin/.4bpp/.bgr555/.pcm8s/.gba_wave/.portrait/.u16le/.bgmap` 条目 | gba_asset_common_format_audit.py | ✅ 快速审计包含 `RAW_KIND_COVERAGE` 合同：当前 87 类 raw kind 都必须登记，并为每类指定足够的 PNG/BMP/PGM、MIDI/WAV、TXT/TSV 或 JSON 索引证据；direct tile/memcpy 和 native pointer table 里已能配回代码 palette 的资源，其 exact palette PNG 与可读 `_x4` 变体也属于合同必需项。PNG/BMP 还必须落入三类之一：精确 GBA BGR555 palette、由已知 BGR555 palette 渲染的 RGB888 总览、或显式允许的灰度索引可视化 kind；灰度图必须带 palette_role 说明没有固定显示 palette。PGM 必须有同名 PNG/BMP；只有 city-info 13 个基础 PGM 和 `native_tile_table_0826524c` 的 2 个 display map PGM 可以用显式登记的 palette PNG/BMP 变体替代同名图。所有 28618 个 PGM/PNG/BMP 图像条目都必须在 manifest metadata 中声明 width/height，并由快速审计读取实际文件头逐项比对尺寸。快速审计还会递归读取 manifest 中的 1398 个 JSON 索引，固定检查其中 38797 个非空素材路径引用全部登记在 manifest 且磁盘文件存在；同时读取所有 TSV 索引中的 `path/paths/*_path/*_paths` 字段，固定检查 14634 个非空素材路径引用全部登记且存在，防止资源索引指向缺失或未登记的 raw/common-format 文件。若新增 raw kind 没登记、已有 raw kind 缺少通用格式证据、调色板分类未登记、索引路径断链、或覆盖合同与 manifest 脱节，`python -S gba_asset_common_format_audit.py` 会失败。 |
| GBA ROM 来源覆盖审计 | 已识别 ROM 指针表、代码加载点、音频表、战场资源索引 | gba_asset_source_coverage_audit.py | ✅ `python -S gba_asset_source_coverage_audit.py` 会读取 ROM 和当前素材目录，反向比对 1415 条引用文字、92 组字符串指针表、17 组二次 ROM 指针表、26 个二次 ROM 指针表目标块、7 组二级数据指针表、153 个二级数据指针表目标块、主文字 glyph、战场数字 glyph、63 首 song header/track、2 个 tone bank、72 个 DirectSound sample、119 个 native direct load、15 个 tilemap copy、9 组 native pointer table、face/city-info/referenced 4bpp/BGR555 palette 指针、6 个 city-info 大页显示布局、134 段 code/table referenced data candidate、40 个 battle resource 及其原始 KOEI-LZ 压缩流、147 个战场地图和 272 个 terrain resource 索引及其原始 KOEI-LZ 压缩流。profile、static city、scenario header、搜索区域、战斗模板，以及 6 个剧本的 city/force/officer runtime-A 原始表都会校验 manifest source metadata，并把导出 `.bin` 与 ROM 对应区间逐字节比对；40 个 battle resource 解压 payload、battle command label atlas、272 个 battle terrain 解压 payload、147 个 battle background payload 和 147 组 terrain raw/low/high 层都会校验 compressed/derived provenance，不把派生 `.bin` 误标成 ROM 连续切片。审计会合并所有已导出的压缩流 ROM 区间，固定要求 terrain blob 覆盖 `0x084A2442..0x084BA43D`、battle blob 覆盖 `0x084BA43D..0x084C6120`，防止 blob 中间存在未索引压缩素材。该审计证明 extractor 当前已识别的 ROM 来源入口都进入了素材包索引；当前 `checks=2423`。 |
| GBA 未归属 ROM 来源扫描 | manifest 覆盖区间之外的 ROM 指针目标 | gba_asset_unclassified_scan.py | ✅ `python -S gba_asset_unclassified_scan.py` 会生成 `gba_extracted_assets/audits/unclassified_rom_sources.json/.tsv`，列出 `0x080D0000` 之后仍未落入 manifest 覆盖范围的 ROM 指针目标，并按空白区、已提取非指针 payload 内偶然值、Thumb code pointer 值、未对齐值等低置信类别分类。覆盖模型只使用真实 raw 源文件范围，并在报告中附 source contexts，避免 PNG/PGM/JSON 预览文件大小误覆盖 ROM 空间。当前严格报告是 318 个未归属唯一目标，高置信 review 队列为 0；分类为 241 个已提取非指针 payload 内部值、25 个 Thumb code pointer 值、16 个未对齐值、36 个空白/擦除区。 |
| 资产包离线游戏入口 | `gba_extracted_assets/manifest.json` | game_loop.py / turn_manager.py / gba_strict_verify.py | ✅ 禁止 ROM loader 后可从标题菜单进入真实剧本 0、选择势力、完成一个月回合，执行真实剧本手动 `戦争` 到战后战略写回，并以资产包驱动全剧本 12 个月全 COM 年度回归；147 个战场地图资源聚合回归也确认无需 ROM。完整完局回归仍是单独待封口 gate，不能作为当前通过项。 |
| GBA strict 总门禁 | root/runtime 实现、素材包、回归 fixture、post-boundary ledger | gba_strict_verify.py | ✅ 当前 smoke 覆盖 root runtime codec/profile/snapshot、严格存档、命令面、战斗地形/初始化/移动/接触/场景主循环、COM 战略、GameLoop、真实剧本、资产抽取、年度处理、外交/内政/市场、RNG、quality corpus、全剧本 turn 年度 fixture、WRAM/save/text/battle AI/visual-OAM/performance/package/manual parity/emulator diff ledger。strict verifier 在 root 回归导入前重置 root/runtime import 状态，避免 runtime package shell 把 `rom_free_csv_runtime` 显示模块泄漏为 root `gba_*` 回归模块。600 个月 outcome 已按确定性条目通过，剩余的是与同初态、同 RNG 的 ROM 长期 parity，不要求内置 COM 按期统一。 |
| GBA 真实剧本一年游玩日志 | `scenario_data.build_scenario(5)` / 资产包 | gba_one_year_play_log.py / commands.py / turn_manager.py / gba_battle_rom.py | ✅ `python -S gba_one_year_play_log.py --forbid-rom --out play_logs/gba_one_year_play_log.json` 禁止 ROM loader 后运行剧本 5、玩家势力 0，从 235 年 2 月到 236 年 2 月完整推进 12 个月；日志记录每月开始/结束、26 个玩家动作、COM 月度处理、最终 snapshot/RNG hash，并覆盖城政策四项、交易、市场买卖、开发、治水、筑城、施米、征兵、训练、制造、投石车建造、战争发起和 battle scene；`battle_scene_logs` 额外记录每场战斗的逐回合移动/待机/攻击、坐标、武将名、伤亡、剩余兵力、胜负原因和战后结算 |
| GBA 真实剧本全 COM 年度回归 | `scenario_data.build_scenario()` 六剧本 | gba_turn_regression.py / turn_manager.py | ✅ 六个真实 GBA 剧本各跑 12 个月、全活跃势力交给 COM、每剧本跨一次年度处理并锁定 snapshot/RNG 摘要；`forbid_rom=True` 时可验证资产包存在时不读 ROM |
| GBA 真实剧本全 COM 完局回归 | `scenario_data.build_scenario()` 六剧本 | gba_turn_regression.py --full-game --forbid-rom / turn_manager.py / strategic_ai.py | 待封口：去掉旧 neutral/redeploy 兼容 fallback 和合成年寿字段后，当前 ROM-backed COM 主路径不会在 600 个月内稳定统一全部 43 城。whole-ROM BL xref 显示 `08092564` 只有 `08012946`、`08015338`、`08092C3A` 三个 caller；当前 COM 已接入的 `08012946` 来自 `0801256C` 同势力城市调动，后二者属于命令/UI移动链。`080AC004` 的七个 direct caller 已分类为共享首将插入无主空城、旗揚げ、两种周期叛乱、攻方胜利、单驻将登用特例和劝告吞并；没有一条可改写为普通 COM 通用中立城 fallback。该 gate 继续暴露 target planner、战争选择、独立事件和战场 COM 差距，不能用旧 fallback 结果作为通过证据。 |
| GBA 剩余边界证明链 | `docs/REMAINING_BOUNDARIES.md`、manual parity、emulator diff、package manifest | gba_post_boundary_audit.py / gba_manual_parity_regression.py / gba_emulator_diff_ledger.py / gba_package_manifest_regression.py | 当前总账为开放 `92`、已闭合 `35`、总计 `127`，不能以空 CSV、`boundary_count=0` 或旧 post-boundary 文案证明整部 ROM 已闭合。战争之外的 faithful 公共 COM 主链、target-slot 消费/失败链、同初态同 RNG 逐月差分、exact current-battle work fixture、五个城市转属事件、季度根、一月年度根和月度固定尾已闭合，不再重列。当前战略开放项是其余年度事件、势力生命周期与长期 ROM parity；战场开放项是通用 route-work 生命周期、撤退、HCOM/决战/结束语义，并继续覆盖战争结算、玩家命令、日志、难度、UI/硬件/音频、真实 WRAM/save/RNG corpus 和最终矩阵。内置 `com_builtin` 只要求与 ROM 同初态同 RNG 一致，不要求按期统一。 |

### 已完成追踪并更新Python ✅ (经济/内政)
| 项目 | ROM来源 | Python文件 | 状态 |
|------|---------|-----------|------|
| 计略效果详细 | C7:CD59等6函数 | combat.py | ✅ 已更新 |
| 经济系统(年度) | CE:853E系列 | turn_manager.py | ✅ _annual_economy() |

| 战斗火状态处理 | GBA `0x0804CB40` | battle_loop.py / turn_manager.py | `TAIKI_FIRE` 是战斗单位链 subrunner；战略月度 `TurnManager.fire_check()` 不执行城市火灾扣兵 |
| 人口增长 | CE:857F | turn_manager.py | ✅ _annual_economy() |
| 农业/开发增长 | CE:6C1D/70C5 | turn_manager.py | ✅ _annual_economy() |
| 收获收入 | CE:720D | turn_manager.py | ✅ _annual_economy() |
| 叛乱判定 | D0:50BC | turn_manager.py / strategic_events.py | ✅ city status branch + 50%概率 + `100 + random(400)`，并接入 EVERYTURN2 |
| 随机事件概率 | D0:52B4 | turn_manager.py | ✅ _everyturn2() |
| 武将状态恢复 | CE:C5CA | turn_manager.py | ✅ _standby_recovery() |
| 阵型加成 | CA:B1A6→CA:A58F | combat.py | ✅ 无独立倍率(=1.0) |


| CITY命令(开发/治水/商业/技术) 月度后台任务 | ROM字段确认(C9:AB64相性record[24]/ID=record[20..21]) + 社区汇编级逆向(含 7E3374 标记Bug) | turn_manager.py + commands.py + game_loop.py | ✅ 已实现并对齐公式；仍待本仓库逐条trace（可选） |

#### CITY命令(内政四项) 公式记录（社区逆向=汇编级；已验证ROM字段）

> 说明：这套公式来自社区的**汇编级逆向/实测校验**（GameFAQs 论坛帖），并已在 Python 端实现。
> 我们已在本 ROM（日版 Rev1）中确认：相性 compatibility 字段位于 **C9:AB64 官员记录 record[24]**；官员ID 位于 **record[20..21]**（little-endian）。
> 另外，CITY 月增长存在一个著名的“布尔数组不清零”缺陷（原帖给出地址 7E3374）。
> **本项目选择修复该缺陷**：仍用 `Officer.citydev_action_flag` 作为“本月已行动”标记，
> 但在每月 CITY 结算后会清零，因此只影响当月，不会造成长期效率下降。

> ✅ 额外 ROM 侧验证：已在日版 Rev1 ROM 中定位到 monthly_cost 对应子程序（Bank C5，约 C5:9E00~C5:9F3B），可直接观察到：
> - 常量 `90 (0x005A)` 与 `70 (0x0046)`（num_officers*90 + 70）
> - 常量 `75 (0x004B)` 与 `÷3`（compat_bonus = (75-compat_diff)//3）
> - `LSR×2`（cur_stat//4）
> ✅ 追加 ROM 侧 trace（base_improvement_rate 分支，Bank C5）：
> - C5:A067~A0BE：用 `C1:F799(array_ptr_shift, shift=1)` 从 `C5:D6F6` 取 `civ_div`（u16 word array）。四项的 civ_div 依次为 `5,4,5,4`（开发/治水/商业/技术），对应 Python 端的 `//5,//4,//5,//4`。
> - denom 分支：`if kind==1(治水) denom = cur_stat + 1 else denom = (cur_stat//2) + 1`（可见 `CMP #$0001` 后选择除数 1/2，再做 `+1`）。
> - base = `(SUM_POL + (SUM_CIVEXP // civ_div)) // denom`，核心整除均调用 `C1:F3B1(a,b)`。
> - 行动惩罚：C5:A0D5~A12E 逐武将检查 7E:3A8C 标记，执行 `base -= (base >> 2)`（基于“当前 base”递减，等价于每次乘 3/4 向下取整）；主将标记再额外 `base >>= 1`；上限 `min(base,12)` 通过 `D3:031D(min_u16)` 实现。

> ✅ 进一步 ROM 侧验证（补完 room_to_cap/达上限行为）：在月结算主流程的后段可观察到对“当前城市值是否已达上限”的直接判定，
> 例如 cap=200 的项目存在 `CMP #$00C8`（Bank C5，约 C5:A24B~A262），若当前值==cap，则该项目当月 **直接返回** 并把 cost/growth 视为 0。
> 这意味着：**达上限后不会继续消耗投资金**（投资会停留在项目池里，直到你调整/撤销）。
> 因此 Python 侧在 `process_city_policy_tasks()` 里需先做 `if cur_stat >= cap: continue`，并且在应用增长时需先 `growth=min(growth, cap-cur_stat)`，
> 同步用这个“实际增长量”去累计 `civil_experience`。


- **base_improvement_rate(基础月增长)**
  - 令：`SUM_POL = Σ effective_politics`（含道具修正），`SUM_CIVEXP = Σ civil_experience`（隐藏经验计数器）
  - 开发/商业：`base = (SUM_CIVEXP//5 + SUM_POL) // (cur_stat//2 + 1)`
  - 治水：`base = (SUM_CIVEXP//4 + SUM_POL) // (cur_stat + 1)`
  - 技术：`base = (SUM_CIVEXP//4 + SUM_POL) // (cur_stat//2 + 1)`
  - 若担当武将“被标记为执行过其它命令”：`base -= base//4`（每人一次，最多两次）。
    - 注：原作此标记数组疑似未在月结算前清零（Bug），导致标记会长期残留；本项目在每月 CITY 结算后清零以修复。
  - **额外惩罚（ROM-TRACED）**：若**主将(第 1 人)**被标记，则在上述 -25% 叠加后再做一次 `base//=2`。
    - 证据：C5:9F40~A1A7 末段存在对首个标记位(7E:3A8C)的判定，非零则对 base 做一次 LSR（即 /2）。
  - `base = min(base, 12)`
  - 城市对应属性 += base；每名担当武将 `civil_experience += base`

- **monthly_cost(每月消耗投资金)**
  - `num_officers` = 1 or 2
  - `compat_diff`：相性在 150 环上取距离：`d=abs(a-b); if d>75: d=150-d`
  - 若仅 1 人：视为 `compat_diff = 75`
  - `compat_bonus = (75 - compat_diff)//3`
  - `cost = num_officers*90 + 70 - SUM_POL - compat_bonus + cur_stat//4`

- **投资金(investment)**
  - 每项任务有独立“剩余投资金”池。
  - 若 `investment >= cost`：会执行 `investment -= cost`，并产生增长。
  - 若 `investment < cost`：**不产生增长**，但仍会执行 `investment = max(investment - cost, 0)`（即把剩余投资直接吃光归零）。
    - 证据：C5:A2F2~A32A 的 compare + 跳过 `base_improvement_rate`，以及 C6:723B 内部调用 C1:0BEF 的饱和减法。


### 已追踪的剩余精度/验证项
| 项目 | ROM来源 | 状态 |
|------|---------|------|
| ROM RNG(random/prob) | C1:0D40/0D81/0D2F | ✅ 已接入 `rom_rng.py`（随机分布对齐；不追求逐调用对齐） |
| 内政命令 gate/参数上限(基础版) | C5:8F86 | ✅ 已实现并接入 `cmd_*`：base≈`C6:6578`(见 `get_domestic_base()`)，max_param≈`_domestic_effectiveness()`；仍受 RNG 未对齐影响 |
| 内政命令花费(技能加成/封顶) | C5:9074 | ✅ 已实现并接入 `cmd_*`：技能加成→isqrt/上限 cap（见 `_domestic_effect_amount()`；该函数名保留历史，但语义更接近“单位产量/费用”；对 cmd_type=0..2，总产量=总费用=unit*param（CB:AAE8 的乘积））；仍受 RNG 未对齐影响 |
| 内政回合数/耗时 | C5:9203 | 🟡 已实现 turns 公式与 CityTask（录入→耗时→结算）；但 Force.turn_days_used 的“每月30天预算”与 UI 输入/游标状态机尚未逐指令/逐字节复刻 |
| “训练计数器”(其实是UI数字位滚动) | C8:1994 | 🟡 已确认用途；CLI 不复刻手柄滚动/进借位状态机（UI-only） |
| 年度忠诚调整 | C5:B913→B69D | 🟡 逻辑已实现（人格=7/8豁免已修正），但仍受 RNG 未对齐影响 |
| 奖赏金→忠诚 | C5:B60C→AD08 | 🟡 逻辑已实现，但仍受 RNG 未对齐影响 |

### 已追踪并更新Python ✅ (人事/战斗)
| 项目 | ROM来源 | Python文件 | 状态 |
|------|---------|-----------|------|
| 登用成功率 | C5:995D | commands.py:cmd_recruit | ✅ politics/3 or /9*2 |
| 一骑讨公式 | C4:BE60 | battle_engine.py:_execute_duel | ✅ martial+int/4, cap 220, 5 rounds |
| 攻击士气零化 | CA:A58F→D1:735A | combat.py:execute_attack | ✅ 被攻击→morale=0 |
| 编队士气损失 | D1:6E23 | battle_engine.py:_apply_combat_result | ✅ 编队-rand(3)+1 |
| 无暴击系统 | CA bank搜索 | combat.py | ✅ ROM无critical hit |
| 攻击必中 | CB:2B4E→CA:A58F | combat.py:execute_attack | ✅ 无hit check |
| C1:0BEF确认 | C1:0BEF | combat.py | ✅ max(*ptr-val,0) 减法floor=0 |

### 俘虏系统 ✅ (D3/D0/C9 bank 完全追踪)
| 项目 | ROM来源 | Python文件 | 状态 |
|------|---------|-----------|------|
| 攻击胜利→俘获 | D3:5D0D | game_loop.py:_capture_city | ✅ 全非君主确定性俘获 |
| 防御胜利→俘获 | D3:6472 | game_loop.py:_capture_defeated_attackers | ✅ post_def < pre_def/2 |
| 君主免俘 | CD:834C | game_loop.py:_capture_city | ✅ 君主永不被俘 |
| 登用→忠诚=0 | C9:5BBF(0, id) | game_loop.py:_officer_capture_menu | ✅ loyalty=0 |
| 俘获兵力分配 | D3:5E3A | game_loop.py:_officer_capture_menu | ✅ min(300, def/2+rand(def))/count |
| 武将释放 | D0:13B1 | game_loop.py:_officer_capture_menu | ✅ city/force/ruler=$FF |
| 武将配属 | D0:133C | game_loop.py:_officer_capture_menu | ✅ set city/force/ruler |

### 指令指纹确认 ✅ (日版Rev1+美版双重验证)
| 项目 | ROM来源 | Python文件 | 状态 |
|------|---------|-----------|------|
| 初期兵数 | C6:8E40 ADC #$03E8 + C6:8E55 LDA #$0014 | scenario_data.py | ✅ 1000 + lead * 20 |
| 施舍忠诚 | C8:59AF ÷10 + C8:59D9 INC + 500常量 | commands.py:cmd_give_food | ✅ amount//500+1 |
| 征兵粮耗 | D1:5FE2/D2:591C LSR A → D3:031D | commands.py:cmd_conscript | ✅ actual//2 (向下取整) |

### 新追踪完成 ✅ (2026-02-13 batch update)
| 项目 | ROM来源 | Python文件 | 状态 |
|------|---------|-----------|------|
| 战斗力(morale+training) | CA:9F57→CA:A112 | combat.py:_get_combat_value | ✅ (base+morale+training)*base/5 |
| 计略全常数 | C7:CD59等7函数 | combat.py:STRATAGEM_TABLE | ✅ 各计略兵损/状态/士气值 |
| 征兵loyalty公式 | C8:2479→C8:2452 | commands.py:cmd_conscript | ✅ 5-floor(log10(food)) |
| 奖赏完整公式 | C5:B60C→AD08 | commands.py:cmd_reward | ✅ tier-based: +10/+3/+4, 10%×2 fail |
| 训练公式 | D0:SET_ENSHOU(4D0E) | commands.py:cmd_train | ✅ rand(0,2)+4, D0:BDA0 chance table |
| RENKAN fire damage | C7:C5F7→D1:741D/7489 | combat.py | ✅ $1000(4096)+$2000(8192) |
| KYOHOU morale loss | C7:D296 | combat.py | ✅ success=5, defection=10, fail=1 |
| DOUSHIUCHI combat | C7:A3B5→CA:A362 | combat.py | ✅ full combat damage via CA:A362 |
| 年度忠诚调整 | C5:B913→B69D | turn_manager.py | ✅ 250=pending, 30%年概率, 人格7/8豁免, 忠→0 |

### 外交/谋略公式 ✅ (D0/D1 bank, 概率表追踪完成)
| 项目 | ROM来源 | Python文件 | 状态 |
|------|---------|-----------|------|
| 同盟成功率 | D0:492A→BDBC table | commands.py:cmd_alliance | ✅ 30%/60%/100% by relation tier |
| 同盟作成/解除 | D1:8A94(flag,f1,f2) | commands.py:cmd_alliance | ✅ bit flags in $7E3D9E |
| 同盟确认 | D1:8A3E(f1,f2) | commands.py:cmd_alliance | ✅ bit table lookup |
| 间谍成功率 | D0:BDBC[2]=60% | commands.py:cmd_spy | ✅ 60% fixed |
| 煽动成功率 | D0:4A11 PEA $001E | commands.py:cmd_incite | ✅ 30% base |
| 破坏成功率 | D0:4A94 PEA $001E | commands.py:cmd_sabotage | ✅ 30% base |
| 破坏被害量 | D0:C1:0D81(6)+4 | commands.py:cmd_sabotage | ✅ random(4..9) |
| 恫喝成功率 | D0:4BEA LSR A | commands.py:cmd_threaten | ✅ BDA0 table / 2 |
| 和议成功率 | D0:BDBC[4]=30% | commands.py:cmd_peace | ✅ 30% base, BDAE modifiers |
| 赠物10%失败 | C5:A8FB PEA $000A | commands.py:cmd_gift_officer | ✅ 10% flat fail |
| 概率表BDBC | D0:BDBC(9bytes) | commands.py | ✅ [30,10,60,60,30,100,100,100,100] |
| 概率表BDA0 | D0:BDA0(14bytes) | commands.py | ✅ [30,40,40,25,20,5,0]+[50,60,65,45,40,10,10] |
| 概率表BDAE | D0:BDAE(7bytes) | commands.py | ✅ [25,35,35,20,15,5,0] |
| 概率表BDB5 | D0:BDB5(7bytes) | commands.py | ✅ [0,15,15,0,0,0,0] |
| D1:8C88 技能指数 | D1:8C88→$7E414C | N/A | ✅ low nibble of force[offset] |

### AI逻辑 ✅ (CB/D0 bank 追踪完成)
| 项目 | 已知信息 | Python文件 | 状态 |
|------|---------|-----------|--------|
| 地形防御加成 | CA:A362无terrain减算 | battle_engine.py | ✅ 确认:无此机制,已删除 |
| SFC AI战略攻击概率 | D0:5878: 20+(forces-3)*5% | strategic_ai.py | ✅ SFC公式，不用于GBA COM主动战争 |
| GBA COM战争/同盟上层 | 0800FF0C→08019BDE→0808F630→mode0:0808E2AC→0808F528→0808E2F0→0808F1D8 / mode1:0808F480→0808E2F0→0808F064 | strategic_ai.py | `0800FF0C` 已按 `08061D6C`、`08061604`、准确返回语义的 `0800DCEC`、`08062D18` priority target，以及 `080D0658/0806252C/08062BE8` relation scan 复刻；relation-scan 候选要求 raw `force+0x2A != FF`。`08019BDE` 的 `08071468(1E)` miss 不进入 selector；`0808F630` 先写 `0201C248`，在 any-war gate 后才清 `0201C246/C247`，按 `+09/+08` 槽和可选 `rand(2)` 写目标。active/alliance child 成功后都经 shared `0808E2F0`，后者按顺序物化 10-byte `0201C23A` 与 2-byte `0201C244`，失败保留 partial scratch。两次相同初态 BizHawk 差分覆盖 27 planner/56 RNG/21 势力双槽且 mismatch=0；六剧本 216 个月长回归为 4238 planner、2129 decisions、436510 RNG，raw mismatch、stale slot 和链异常均为 0。`080130DC(mode=3)` 是 `08015C50` 的战争规划 candidate table；`0808937C` 是 scenario random setup，不是 COM 候选表。 |

`StrategicAI` 还固定审计了 `0x0801A3A2..0x0801A4B8` upper COM turn call window：
`0806DB40, 08019FA8, 0806DC00, 08019FA8, 080623BC, 08018EE8, 08019B4C, 08018F74, 080AC4E4, 080C152C`。
当前 runtime 把其中的 `08019FA8` profile/auto-diplomacy prefix 与
`0800FC0C -> 0800FF0C -> 08012968` city-buffer path、
显式 caller-buffer 输入的 `0801A084..0801A108` inline city-command loop、
`08019B4C -> 0808F630`，以及 `0801A470` post-unification tail 作为可执行 ROM
surface 接入；该 tail 先运行 `080AC4E4`，统一成功时置 `02013500` word bit
`0x00040000` 并清 `0201069C/0201069E`，未统一时写 `02013500+0x584 = 0xFF`，
按当前 force work `+0x32` 条件调用 `080C152C(current_force, 1)`，然后递增
`02013500+0x06`；
`0806DB40` 已闭合为 UI random asset setup helper：`02010DAA` 非零时立即返回；为零时调用
`08071500(6)`，按 `081F74C4` tile 表计算 `*(0823F320) + table[random] << 9`，
依次执行 `080013C8`、`08001368`、`08001630`、`08001B44`、`08001BA4`，并把
`02010DAA` 置为 1；
`0806DC00` 已闭合为 `02010DAA` UI flag-clear helper：flag 为 0 时立即返回；
非 0 时调用 `080015B0(0x1B, 1)`、`08001BA4(2, 1)` 并清零该 flag；
`080623BC` 已闭合为 current-city selector：先尝试 `08062344(force)`，该城未被
`080AA790(city)` 阻塞时直接返回；否则从 `08060A40(force)` 的城链头开始，经
`080A821C(city)` 前进，直到找到 `080AA790(city)==0` 的城市或遇到 `0xFF`；
`080AC4E4` 已闭合为 all-cities same-owner check：扫描 city byte `0..0x2A`，
任一 `080AA7C8(city)` invalid 或 `080AA790(city)` blocked 即返回 0，所有
`080A8960(city)` owner 都等于首个有效 owner 时返回 1；
`08018F74` 已解码为 special-force selector branch：先要求 `08070B9C` 找到有效异民族/特殊势力，
再以 `0807F5F0() & 0x08` 为输入门；`08062234 -> 0806212C` 用 mask `0` 扫描
`0..0x14` 中 `080609B0(force) != 0xFFFF` 的有效 force，写 selector buffer 和 `0xFF`
sentinel；`080AFB44(buffer, 0, 0201059C)` 返回 `0xFF` 时取消，否则写
`*(0201351D + selected_force) = 1`，调用 `08061B4C` 重建 force summary，记录
`080C1648` selector-refresh wrapper，并以 `0806E2F0(0)` 收尾；`080C1648`
已闭合为 index `0..0x14` 循环，每行调用 `080C152C(index, 1)`，其中
`080C152C` 已执行 row/city scan：row `>0x14` 直接返回，city `0..0x2A`
逐项扫描，special force row 在 `080A8960(city)==row` 时写
`020136F7 + row*0x2B + city = 5`，放浪 pending row 对
`08061110(row)` 写 `5`、其他 city 写 `0`，普通 row 可在 runtime state
齐备时执行 `080C126C(row, city, mode)`；旗揚げ选城 `0808ACD4`
只在原地、相邻同势力城和相邻无主城之间选择，不执行全地图无主城 fallback；
`0808AE54` 是武将级放浪/落脚 fallback selector：从 base city 和 `080AAACC`
邻城槽构造两池，先在 owner 不等于 subject force 的池里用 `08071500(count)`
随机取，若该池为空再从全部扫描池随机取，两池均空时才 `08071500(0x2B)`；
`08051F80` 消费 force `+0x2A..+0x34` payload 后通过 `080AC004`
转移/确认目标城 owner，并用 `080A85C4/080A86A4/080A87C4`
把金/粮/兵加入目标城、用 `080A9244/080A9130` 写山贼/土木；同时沿 force 首将的
live runtime-A 链逐名执行 `08009924` 安置武将，逐字段清空 pending payload，并只在
成功支记录 `force_flag_raised`；`080ACC44(city)` 已闭合为
ROM city-to-area 表扫描：从 `081F6D4D + row*0x14` 的 8 个 row 中逐行比较前
7 个 city byte，命中返回 row，扫完 row 7 仍未命中返回 `0xFF`；`080C126C`
已闭合自身评分与写 grid byte 的控制流：通过已闭合 `080ACC44(city)` 与
已闭合 `0801B220(row, area, 1)` 取得当前 assignment；`0801B220` 从
`08060A40(row)` 当前城出发，经 `080AC238` 同势力 city list、
`0800A9A0(..., 0x0200, 6/7, 0, dst)` 候选和 `0801B194` predicate 选择
第一个命中武将；predicate 排除 `08009040` 所属势力首将，按 mode 检查
runtime-A flag1/flag2，并比较 `08006EBC(officer)` assigned area。已有 assigned officer 时用 `08006DC8`、`080AC57C`、
已闭合 `0801C6F8`/`0801C6A4`、`08006D3C`、`08008F78` 与 `08071194` 计算当前任务
bucket，再把已闭合 `0800C004(city, row, out)` 候选列表中各
`08007CF4(officer)-1` 的最大值合并；`0800C004` 先拼接
`0800A9E4(0x10, city, dst)` 与 `0800A9E4(0x40, city, dst+count*2)` 两段候选，
row 不是 `0xFF` 时用 `0800BFB4(officer, row)` 过滤，row 是 `0xFF` 时用
`08008F24(officer)` 过滤，写入 `0xFFFF` sentinel，并通过
`0800BE30(out, 2, 0)` 排序；`08008B60` 的 mode `2` 分派到 `08006BAC`
effective intelligence。`08007CF4(officer)` 已闭合为通过
`0800680C(officer)` 读取 runtime-B halfword `+0x08`，再计算
`080713A8(value, 0x70)`。最终经 `0806ACB8` 取最大；
`mode==0` 时还与既有 grid byte 再取最大，最终写
`020136F7 + row*0x2B + city`。`0800744C` 已闭合为通过 `0800680C(officer)`
读取 runtime-B byte `+0x04`；`0801C6A4` 在 `080073D8(officer, kind)` 命中后
返回该 byte 低 nibble，`0801C6F8` 返回高 nibble；
`08018EE8` 已解码为 call-plan surface：本地保存 `(city_byte, mode_halfword)`，`mode==0` 时调用
`080B60D0(02013400, 0x16)` 后调用 `0806DD78(city)`；`mode!=0` 时读取 signed `02010DA4`，
非零走 `0806DD78(city)`，零值先执行已闭合的 `080AAB60(city,&x,&y)`：city byte `0..0x2A`
读取 `081F6EE4 + city*4`，写 x=`raw_x-0x10`、y=`raw_y+0x18`，超界写零；随后执行已闭合的 `0806D46C(x,y)`，
将低 halfword 写入 `020110FA`/`020110FC`，再走 `0806E2F0(0)`、
`08070DA0(*(u8*)0201069C)`。`0806DD78` 已解码到其嵌套 `080AAB60(city,&x,&y)` 调用和 signed x/y
转发到可执行 `0806D4A0` 为止；`0806D4A0` 使用的 `080710D8` weighted-average helper 已闭合为
通过 `080CBB6C` signed quotient helper 执行
`(first_value*first_weight + second_value*second_weight)/(first_weight+second_weight)`；
该 helper 已按 194 个直接 caller 审计，普通路径向零截断，除数为零时从 wrapper 调用
`080CBC00` 返回桩后返回 0；同组 `080CBEE0` signed remainder helper 已按 63 个直接 caller
审计，普通路径使用同一向零截断 quotient 语义，除数为零时也经同一 wrapper 返回 0；
`0806D2F0` coordinate-step helper 已闭合 direction `0..8` 路径：
通过已闭合 `080CC028` unsigned remainder helper 计算 `direction % 3`（含除零路径调用四 caller 的
no-register-write 返回桩 `080CBC00` 后由 caller 返回 0），
读取显式 `020110FA/FC`，按 `081F7490/081F74A2` 方向表和原生边界 gate 决定 x/y 步进，循环 8 次写回并调用
`08001214`/`080012EC`；同组 `080CBFB0` unsigned quotient helper 已闭合并审计 239 个直接 caller，
其 zero-denominator 分支按 ROM 直接返回 numerator register 原值；`0806D4A0` 已闭合 no-op、diagonal interpolation、vertical、horizontal 四类路径；
`0806E2F0` 已闭合本路径使用的 no-op 分支（`02010DA4==0` 且 mode `0`），active UI refresh 分支保留为
call-plan surface；`08070DA0` 已闭合到 `08070B9C` special-force scan、scan/direct force-summary
选择、`08061630` force runtime `+0x04` bit6 gate、分数阈值 `0/1/1001/5001/10001 -> 0x26..0x2A`
和 `080B6004(020133FC, message_id, 1)` text-packet wrapper；`080B6004` 调用的
`08000C60(state_byte, 0)` 已闭合 out-of-range reset、current-state unchanged、current-state changed
三类 `0200D851` 分支；`08000B6C` reset helper 已通过 `08107D54` handler-index 表和
`08107C88` handler-record 表闭合；嵌套的 `080C9AA4` activate、`080C9B70` reset、
`080C9C3C` prepare handler-table wrapper 已闭合；`080C9A00` prepare apply helper 在显式
handler raw 输入下已闭合；`080CA2BC` reset apply helper 已闭合 signature gate、handler flag
写入和 item loop；`080C9678` reset-item helper 已闭合 inactive、empty-list、linked-list
no-callback 路径，动态 `080C9668` `BX r3` trampoline 已记录 callback target、Thumb entry
和 argument；动态 callback target body 仍是显式边界；`080CA1D8` activate
apply helper 已闭合 signature gate、guard、handler 写入、item activation loop 和 `080C9678`
no-callback 路径；`080C9FBC(row_flags)` tail helper 已闭合 signature gate、work/IO flag
写入；嵌套 `080CA0A8` 已闭合 signature-window gate、work word/DMA control 设置，并执行
BIOS `CpuSet` wrapper `080CAF14`：显式 destination raw 齐全时，用 stack-zero
source、`work+0x350` destination 和 control word `0x05000318` 清零目标范围；`080C9F18`
已闭合 `081076EC` halfword table、四次 `080CBB6C` signed quotient、timer register 写入、
`080CA124` restore helper 和显式 VCOUNT sequence 驱动的两段等待 loop；active `0806E2F0`
lower UI/helper 副作用和 live upper-turn 接入仍是边界。
`0801A3A2..0801A4B8` 直接 callee 列表已无显式未解项，post-unification tail 已接入
`080AC4E4` 与条件 `080C152C(current_force, 1)`；lower UI/native subcall 和更外层
non-war policy 仍是边界。`08019FA8..0801A120` direct-callee surface 已审计并写入
runtime trace；`08011BE8..08011C54` 已闭合为 resource-balance dispatch shell，
它读取 `0201069C` 当前势力、两次调用 `080615D0` 特殊势力 gate、两次调用
`0801A930` precheck，并按 ROM 分派到仍为下层边界的
`08011838/080109B0/080106BC/08011568` child body；`08011C54..08011ECC`
已闭合为 resource-balance score helper，供 `08012B74` 第二城市缓冲资源转移 pass 调用。
`08018798..08018EE8` 已识别为大块 COM city-command planner，直接调用
command apply target `08098B84`、`080942D4`、`08098CD0`、`08098D68`、`080947F4`。
`08018798` 前缀已闭合为可执行 surface：先读取当前 force byte `0201069C` 并调用
`0800DCEC(force, 3)`，返回 `0` 时经 `08018E96` planner epilogue 早退；继续时读取
当前 city byte `020101B8`、民忠 `080A8FE8(city)` 和 head officer `0201069E` 的
`0800837C` profile，民忠不低于 `80-profile` 时通过 `0800DC88(city, FF, 10, FF, 1,
020106A8)` 取一名候选武将，候选存在时先尝试 `08016AD0` 粮资源 branch，返回 `0`
才尝试 `08016DF4` 金资源 branch。无论是否走资源分支，随后执行已闭合的
`080180D8(city)` CITY-policy branch，再调用 `0801A8D0(city)`；`0801A8D0` 非零时
经 `08018E96` 早退，返回 `0` 时继续进入后续已闭合 stages。审计锁定该前缀的
BL 顺序、`0201069C`/`020101B8`/`0201069E`/`020106A8` literal、gate 早退样例和
city-policy 后继续样例。`0801886C..08018C5C` food-loyalty/conscript stage 也已闭合：
它按 ROM 参数调用 `0800DC88(city, 4, 10, FF, 400, 020106A8)` 建立候选表，
再调用 `08017D30(city, count, 020106A8)`，随后执行已闭合的
`08018896..08018A60` 初始征兵量和 `08018A70..08018C5C` 征兵分支；审计锁定
该 stage 的 BL window、`020106A8`/`0201069E`/`0200E890` literal、非零初始量进入
`08018A70` 样例和初始量为零跳到 `08018C5C` 的样例。`08018C5C..08018D5C`
food-loyalty/sanzoku stage 已闭合：它再次调用
`0800DC88(city, 4, 10, FF, 400, 020106A8)` 和
`08017D30(city, count, 020106A8)`，然后读取 resident count `080ACA08(city)`、
shared gate core `0800DEB0(city)`、山贼值 `080A9218(city)`，用
`08071590`、`0806ACB8`、`0806AC84` 算出山贼任务候选上限。`08071468(sanzoku)`
返回非零时继续到 `08018D5C`；返回零时先过 `08098CD0(city)`，再调用
`0800DC88(city, 1, 0x1000, FF, limit, 020106A8)` 选择候选，并用
`08071500(3)` 与候选数比较；候选数未小于随机值时执行 `08017AC4` 山贼 timed-task
branch 并跳到 `08018E2A`。审计锁定该 stage 的 BL window、两个 `020106A8`
literal、概率跳过样例和进入 `08017AC4` 的样例。`08018D5C..08018E2A`
manufacture/weapon stage 已闭合：它使用上一 stage 在本地变量中保存的山贼值，
而不是重新读取城市山贼值。制造分支先过 `0800DFA4(city)`，再调用
`08071468(sanzoku >> 1)`、`08098D68(city)` 和
`0800DC88(city, 3, 0x1000, 0x15, 1, 020106A8)`；候选非零时取
`020106A8[0]` 调用 `08017670(city, actor)`，随后跳到 `08018E2A`。未进入制造
分支时继续武器补充分支：先过 `0800DFA4(city)`，再调用
`08071468(sanzoku >> 1)` 和 `0800DC88(city, FF, 0x10, FF, 1, 020106A8)`；
候选非零时取 `020106A8[0]` 调用 `08017308(city, actor)`，然后继续
`08018E2A`。审计锁定该 stage 的 BL window、两个 `020106A8` literal、制造分支
样例、武器补充分支样例，以及 `08008B60(mode=0x15)` 的候选排序依赖。
`08018E2A..08018E96` final delegate stage 已闭合：先调用 `08098CD0(city)`，
返回 `0` 时经 `08018E96` epilogue 结束；否则读取 `080A9218(city)`，山贼值大于
`99` 时同样结束。山贼值不大于 `99` 时调用
`0800DC88(city, 1, 0x10, FF, 10, 020106A8)` 选择候选；候选数为 `0` 时结束，
候选非零时通过 `0806AF04(02010A10, count, 1)` 填 marker，再调用
`080947F4(city, 020106A8, 02010A10, 1)`，最终经 `08018E96` epilogue 返回。
`0806AF04` 只覆盖 marker buffer 的前 `count` 个 byte；`count` 之后的既有 tail
逐字节保留，不是整块清零或重建。
审计锁定该 stage 的 BL window、`020106A8`/`02010A10` literal、validator 早退样例
和进入 `080947F4` 的样例。
资源 target helper `080164D8` 与 `08016694` 已闭合为可执行 surface：
`080164D8` 用 metric C/A 差值、剧本月份跨度、city report weight sum、
`0200E890` row `+0x08`、输入差值、city-valid-head profile scaling 和
`080AAD4C(0x10)` 计算金目标；`08016694` 用 metric D/B 差值、
`080CBEE0(18-month, 12)`、民忠缺口、输入差值、city-valid-head profile scaling、
`0200E890` row `+0x08` 和 `080AAD4C(0x11)` 计算粮目标。资源差值 wrapper
`08016890`、`080168E0`、`08016920`、`08016970`、`080169B0`、`08016A00`、
`08016A40`、`08016A90` 也已使用这些 decoded target helpers 闭合为可执行 surface。
`08016890` 执行
`max(080164D8(city,arg1,arg2) - city_gold, 0)`，`080168E0` 先读取
`080A8724` city soldiers 再转发到 `08016890`；`08016920` 执行
`max(08016694(city,arg1,arg2) - city_food, 0)`，`08016970` 先读取 soldiers
再转发到 `08016920`；`080169B0` 执行
`max(city_gold - 080164D8(city,arg1,arg2), 0)`，`08016A00` 先读取 soldiers
再转发到 `080169B0`；`08016A40` 执行
`max(city_food - 08016694(city,arg1,arg2), 0)`，`08016A90` 先读取 soldiers
再转发到 `08016A40`。这些 target helper 与 wrapper 的 BL window、可控样例和差值方向
已由 `strategic_ai_audit` 锁定。
资源 trade branch `08016AD0` 与 `08016DF4` 也已闭合为可执行 surface。`08016AD0`
按 ROM 顺序选择权重：`08070CE4` 非零时固定为 `9`，否则读取 city runtime byte
`+0x2D`；随后计算粮需求、metric D/B 粮需求、金盈余、metric C/A 金盈余、金需求，
用 `080CBB6C` 做 `0xFFFF / weight` 饱和乘法，用 `0806ACB8`/`0806AC84` 做
max/min 限制，再受 city `+0x56 & 0x1000` 和 `080AA214` 的
static-unlimited/runtime `+0x4E` quota 限制。最终金额除以权重得到金成本；若
`0800DE48(city)` 为真则金额必须大于 `0x01F3`，否则只要求金额大于零。apply 分支执行
`080A8608` 扣金、`080A86A4` 加粮、`080AA298` 扣 `+0x4E` quota，并通过
`08008EB0` 设置执行武将 runtime-A `0x4000` 行动标记。`08016DF4` 是对称的金资源
branch：`08070CE4` 非零时权重为 `9`，否则读取 city runtime byte `+0x2C`；它计算金需求、
metric C/A 金需求、粮盈余、metric D/B 粮盈余、粮需求，经同样的 max/min 链和
city `+0x56 & 0x2000`、`080AA154` static-unlimited/runtime `+0x4C` quota 限制；
最终金额除以权重得到金增加量，`0800DDF8(city)` 为真时同样要求金额大于 `0x01F3`。
apply 分支执行 `080A86E8` 扣粮、`080A85C4` 加金、`080AA1D8` 扣 `+0x4C` quota，
并设置执行武将行动标记。审计锁定两个 branch 的完整 BL window、byte/quota getter 分支、
skip 样例和 apply 后的金/粮/quota/武将状态写回。
征兵路径中的 `08018896..08018A60` 初始金额 sequence 已闭合为可执行 surface：按
ROM 顺序执行 resource gate、治安/民忠随机 gate、`0200E890` row `+0x08` need selector、
soldier-need 或 soldier-floor 分支、profile jitter、`080086B0 -> 080710A0`
profile scaling。`08098B84` validator 已闭合为可执行 surface：执行月内城 flag `0400`、
金粮下限、驻兵与人口、人口下限 gate；失败时的 `0807F5B0`/`08018EC4` 文字/窗口调用和
`080B15D0` selected-special tail 仍记录为 native call-plan boundary。共享的
`08098CD0` city soldier/selector validator 也已闭合：检查 `080A8724` 兵数，
通过 `080ABC34` 处理 selected-special 提示，并执行
`080D0F70(0210, city, 4) -> 0800AA24` selector count；其 `080B1590` 和
`080B1540` message presenter 仍记录为 native call-plan boundary。共享的
`08098D68` city selector/detail validator 也已闭合：执行
`080D0F70(0210, city, 5) -> 0800AA24` 和 `080ABC34` gate；selected-special
message 路径会执行 `080AA7F4` city `+0x58` masked index 与 `080AA864`
city `+0x4A`，而 `0807F5B0`、`0807F574`、`08018EC4`、`080B1540` 仍记录为
native call-plan boundary。`08018798` 的 `08018E96` 是 planner epilogue
return label，不是 text-work copy wrapper。共享 text-work wrapper `08018EA0`
与 `08018EC4` 在提供显式 source c-string 时已闭合：`08018EA0` 执行
`0806AB70(0201059C, src)` 的 NUL 结尾 copy，`08018EC4` 执行
`0806ABB0(0201059C, src)` 的 NUL 结尾 append；其上游文字生成和 presenter
仍是显式 UI/data 边界。`080947F4` apply shell 也已闭合：遍历 `020106A8`
halfword 候选表直到 `FFFF`，读取并行 `02010A10` marker；marker 非零时执行
`0801C87C(officer, 4, mode)`，其下层按 ROM 顺序执行 `08008EB0` 置
runtime-A `+0x10` 的 `4000` 位、`0800727C` 写 runtime-B `+0x03` 任务 kind
位域、`08007470` 写 runtime-B `+0x04` 月份字段、`08007A0C` 再置 `1000` 位。
`08006EFC/0800727C/08007470` 同时写 officer object record 和 live
`020159C8 + (officer-1)*1C` central runtime-B table；只写 object mirror 不成立。
`0800727C` 的普通 kind 位域写入使用 `08071354` 规则：先清 mask，再用
`value * lowbit(mask)` 对齐写入；`0801C87C` 的月份字段为
`value | ((value << 4) & 00F0)`。循环结束后 `080947F4` 执行
`080AA638(city, 2)`，即 city runtime `+0x58 |= 2`。随后
`08018A70..08018C5C` 金额封顶/应用 sequence 也已闭合：执行
`isqrt(min(population, 30000))`、`(population-soldiers)//2`、`population-500`、
people-loyalty floor、气候/特殊势力 divisor、`0800F1F4/0800F278` report-value quotient
封顶；在 `execute_apply=True` 且金额 `>19` 时会执行
`080942D4(city, 020106A8[0], amount, max_amount)`，而不是只记录调用计划。
`080942D4` 执行两次 `08071500(10)+6` 随机种子、经 `080CBB6C/080A90B4`
扣民忠、经 `080710D8` 回写 sanzoku/toboku、用 floor-at-zero helper 扣金粮人口、
按静态城上限增加驻兵并同步 force summary；尾部设置执行武将 runtime-A `4000`
位和 city runtime `+56 |= 0400`。selected-special completion 分支按
`080AA960 -> 080A8724 -> 0807F5B0 -> 080B1540` 使用 reference text
`865/1311` 与 `0201059C` 生成同格式 `strategic_conscript_completed` 玩家可见事件，
该 exact 完成提示已闭合；其他 validator/detail presenter 仍按各自边界处理。
resource trade branch 所依赖的 lower resource setter 已闭合：`080A85C4` 对 city
runtime `+0x12` 金执行 `08071148` capped add，上限取 `080FA2BC+0x12 = 50000`；
`080A8608` 对金执行 `08071194` floor-at-zero subtract；`080A86A4` 对 `+0x14` 粮执行
capped add，上限取 `080FA2BC+0x14 = 50000`；`080A86E8` 对粮执行 floor-at-zero subtract；
`080AA1D8` 与 `080AA298` 分别对 city runtime `+0x4C`、`+0x4E` 执行
`08071194` floor-at-zero subtract。
`08017D30` food-loyalty branch 已闭合为可执行 surface：它读取 head officer
`0201069E`、经 `0800837C` 计算民忠阈值，低民忠路径用 `080AB754/080AB540`
report metric 与 city food 计算投入，其他路径用 city soldiers 和 `0800F278` 计算投入；
金额大于 2000 时固定为 1000，否则执行 `amount//10 + 08071500(amount>>2)`；
随后用执行武将魅力、head 魅力、`isqrt(population)`、气候/特殊势力 divisor、民忠缺口和
`0807104C/080710A0` 计算可投入上限与民忠增量。增量大于 1 时，它按 ROM 顺序执行
`08071148` capped loyalty add、`08008EB0` 行动标记、`080A86E8` 扣粮和
`080A900C` city people-loyalty setter；增量不足时可转入尾部候选武将的
`08016AD0` 粮资源 branch。`080A900C` setter 直接写 city runtime byte `+0x1E`，
再通过 `080AB080(city, 0x0011)` 清 city report/cache flag。
`080180D8` CITY-policy branch 已闭合为可执行 surface，包含 `0200E2D8`
stride `0x22` work table、`020106A8` candidate buffer、`0800B3D5`
candidate sort callback、`0801D934` policy cost helper、已闭合的
`080A9E70` policy halfword getter、`080A9F98` officer-slot getter、
`080A9FDC` officer-slot setter、`080AA070` officer-slot clear/refund helper
和 `080A9EA8` policy halfword setter。
`08018798` 前缀、`0801886C..08018C5C` stage、`08018C5C..08018D5C` stage、`08018D5C..08018E2A` stage 和 `08018E2A..08018E96` stage 已 executable；`08018798` 主体已闭合到 epilogue。
`0801A084..0801A108` 是 `08019FA8` 内联 city-command loop，当前已按显式 caller
`r7` byte buffer 闭合：循环读 city byte 直到 `0xFF` sentinel，依次调用
`080ABC34(city)`、`080AA790(city)`、`080AA7C8(city)` gate；通过后写
`020101B8=city`，执行 `0806D138(3)` arg-3 early-return view helper，
调用 `08018798` planner，然后继续下一个 buffer byte；遇到 sentinel 后写
`020101B8=0xFF` 并再次记录 `0806D138(3)`。上层 buffer build
`0801A2B2..0801A2C8` 已闭合为 `0201069C -> 08060A40 -> 080AC238(1, head_city, r7)`，
负责写入 city bytes 和 `0xFF` sentinel；live executor 已把该 build surface 接入
`0801A084` loop，并在 trace 中单独记录 `0806D138(3)` early-return helper。
`0806D138` non-3 分支的控制流和 call-plan 也已解码：固定
`08000ECC`、`0802179C`、`08021C84`、已解码 `08008070 -> 08021C00`、
八次 `0806AF2C` tile repack、`080013C8` 和 `080015DC`；提供显式 raw
buffer 时会执行 `02030000 -> 02030400` 的 0x400-byte repack。`08008070`
会按 ROM 的 8-byte padding 规则把显式 source name c-string 居中写入
`0200DF38`；底层 VRAM/render side effects、source c-string 物化和后续
`08021C00` text draw 仍保持显式。
`build_scenario()` 会初始化本路径需要的 RAM work mirror：
`0201A9A4` saved city-work table、`0201C44C` city-flag table、`080AAB0C` city
contact matrix 和 `0200FE8C` force-summary table；其中 `080AAB0C` 由静态
`080AAACC` 邻接槽生成，供 `0806270C` 重建 force contact bit0。更大 upper COM turn 中的
`08012968` 已从建模的 `08019FA8` tail 接入执行：先执行 `08061B4C` force-summary
rebuild，物化 `0800FC0C -> 0200E890` city-category work table，运行 `0800FF0C`
target planner，然后进入 `08012968` city-buffer dispatch。该 dispatch 以特殊势力、
`0806180C` 城数、`08071500(5)`、已解码 `0801A930` 和 `0800DCEC(force, 3)`
依次作为 gate；`0801A930` 通过
`08060A40`/`080A821C` 遍历势力城市链，并调用已解码 `0801A8D0(city)`；
`0801A8D0` 通过 `080A827C`/`08006880` 遍历城内 officer 链，遇到任何
`08008E84(officer)==0` 的武将即返回 `0`，全链 sentinel 后返回 `1`。通过后必须读取
上游 `0800FC0C` 已物化的 exact `0200E890`；缺失即拒绝，不生成零表。随后扫描 city
byte `0..0x2A`，用 `080A8960` 匹配当前 force、`080AA790` 排除 blocked 城，生成本地
city buffer 和 `0xFF` sentinel，并对 43 城全部执行 `080AC5C4` score 写入。
`080AC954` 使用刚生成的 `0201C708` halfword 表，写
`0x0201059A = 0xFFFF`，经 `080CBB38` 调 `080AC604` 取每城 halfword 到
`0x020101BA`，mode `0` 调 `080AC62C` 降序，非零 mode 调 `080AC7C0` 升序；
`080AC5C4` 按 `08012968` 的当前城行执行 score-table 写入：入选城写
`(((row+0x0A) << 8) + 4 - (row+0x08)) & 0xFFFF` 到 `0x0201C708[city]`，
被排除城写 `0`；排序后逐城无条件调用 `0801256C`，旧的预制 sorted buffer/
score table 注入口已经删除。`0801256C` 已解码为 per-city COM transfer planning
surface：先以 `080D058C(0x20, city)` 和 `08071500(4)` gate 决定是否继续，
再经 `080AAACC`、`080A8960`、`080AA790` 和已解码的 `080ABC34` selected-special-force gate
扫描同势力未阻塞邻城；`080ABC34` 读取 `0201351D+owner`，标记非零时再调用
`080AA514(owner, 0x0800)`，返回非零会排除该邻城；其余候选用 metric、row10、`080ABA80` pressure 和 `08071500(2)` tie-break
选择目标邻城；随后调用已解码的 `0800DC88` wrapper，经 `0801AA80` 构造候选并
交给 `0800DB3C` selector；其中 `0xFF` 分支会用 `0800BEF4` + callback
`0800B1E5` 升序排序，limit 截断时写 ROM sentinel，并返回
`0806AC84(limit, count)`。随后 `0801256C` 对该候选 buffer 再调
`0800BEF4`，callback 为 `0800B291`，按 `0806AC84` 截断并写 `0xFFFF`
sentinel，再经 `0806AF04` 把 `02010A10` marker table 填为 1，并记录
`08011ECC(city, selected, 0)`。`08011ECC` 已按 ROM 执行：先清
`0200EA94`，拒绝 `0xFF` 或同城输入，读取 `0200E890` row `+0x08`
选择分支，在 packet `+0x0A/+0x0C/+0x0E/+0x12/+0x14/+0x16/+0x18/+0x1A/+0x1B`
写金、粮、兵、弩、强弩、军马、连弩、发石车、冲车，并仅在金 `>100`、
粮 `>200` 或兵 `>20` 时返回 1。随后
`08092564(target, 020106A8, 02010A10, 0, 0)` 执行 marker-gated officer
movement、`0x4000` 行动标记/task byte 清理、俘虏 marker tail，以及
`08095664/08095734/08095880` packet 扣除/加入/清空。
因此 `_decide_reward/_decide_redeploy/_decide_neutral_expansion/_decide_build/_decide_conscript/_decide_train/_decide_city_policy`
属于 Python 策略 surface，不是原版 GBA COM 非战争分支。
| GBA战场COM行动 | 08047F40 初始部署；08022FA8→root precheck→五条_LAST_WAIT_CHANCE；08026BA0/08027B3C | battle_loop.py / battle_contact.py / battle_gameplay_audit.py / gba_battle_ai_regression.py | 已接入 08047F40 初始 live XY 调度（08047A58 fixed / 08047CD4 weighted / 08047EA8 random）、08047990 grid builder、0803DAFC/0803DCB4 placement predicate、0802D028 距离评分、081E3780 的 220 halfword/440 byte fixed template、080AAACC city raw neighbor slots 到 battle lane terrain 的映射、0804822C/08049100 部署偏置默认值与门控；080481D0 特殊探测已接入 0804DB74/0804D9EC linked-root 成员 collector、runtime-A +0x0C bit17 和 0x0200FD60 force-success scratch；已接入 08023050 battle-strategy scratch refresh 记录、0803FE9C/0805A890 runtime-B mode ring、08040834 mode collector、root ladder 分流、五条_LAST_WAIT_CHANCE显式条件顺序、08022B60→08024ACC→08025F30低兵力压力逃离、08022B60→0802646C低兵力无逃格撤出、08022E78→080311A4当前格消火、08022E78→080260CC→08030F44当前格 relocation、08022E78→0802646C current-cell RUN_AWAY、0802646C→0805CAA8退却候选城 predicate、08057AA8→08057944→0805746C退却目标城选择/写回、0805746C→08057130/080571C8→081E4A60 追击粮草转移/伤亡/消息尾巴、08058BAC shared retreat-result apply（待机武将、俘虏转移、资源搬运、mode 0/1/2 current-officer 退却）、08058D70 全军退却外层控制（无候选、取消、待机武将子集与全军 apply 已执行；080585C0 只返回 BF948 成功布尔值，后续三类目标独立选择）、08057F54 same-side non-primary ring retreat、最终武力随机自退、08022EE4→08024B18/08024C40/08024D68→08031CA8 targeted 寝返り三段 picker、08027960计略顺序、0x020220E8三将row与080B7FAC linked-root +0x10/+0x0E materialization、080B817C..080B81EC 的 root-only +0x12 兵力与非零兵 root packet +0x3F/+0x3E→runtime-B +0x14/+0x15、080273A8 援军当前城市 sanzoku/toboku→+0x14/+0x15、linked-root stat/capability member collector、火矢 menu index 3 / out_flags+0x06 / 0805B820 linked-root +0x18 capability byte / 0802A8F1→0802A764→0802A674 fire-bit tail（+0x18不递减，消耗行动cost）、远程/火计/单挑/突击/齐攻/诈降/修复 wrapper、move-and-contact、wait tail；battle_gameplay_audit 覆盖 080B9EC8/08034270/0802F7B4/08028CF0/0803090C/08022FA8/08022B60/08022E78/08022EE4/08031CA8/08058BAC/08058D70/08058E28/08058330 等 ROM anchor 与对应已声明 live behavior，并覆盖 0802A539/0802B621/08029BD5/0802975D/0802A8F1/080323C4/08032A94/08032238/08056BE4/080538C0/08053170/08055C30/08055084/08053E04/0802B3B9 等战术命令 wrapper anchor，08030194/0802FFD0/080300E0/0802E2A4/0805A7C4/080BB390/0802E7E4/0802E420/0802F9A4/0803F7B8/0803F660 等移动/路线 anchor，08047F40/08047FCC/0804822C/08049100/08047A58/08047CD4/08047EA8/08047990/0803DAFC/0803DCB4/080474F0/080BAEFC/080BAF68/080BA194/0805A6B8/0805AB40/0805BC24 等部署/初始化/runtime-B anchor，0804D1D4/08033100/080331C0/08033038/080551F0/080553BC/08055698/08023C08/08023A4C 等天气/风向/锁定/方向优先级 anchor，以及 08093388/080A8960/08006F48/080AC36C/080AA7C8/080585C0/080583D0/080588EC/08058760/08058B30/080411FC/080572A0/0800A9E4/080AC090/080A8564/080A86E8 等结算/退却/资源迁移 anchor；单位目标只枚举 live BattleUnit |
| GBA战场COM current-cell relocation | 08022E78→080260CC→08030F44；失败时 08026944(0) | battle_loop.py / battle_gameplay_audit.py | 080260CC 的 0x1C8 body、14 BL、唯一 caller 与九个 literal 已固定；calm 随机 row0、wind 使用 row1..6，六方向全部扫描并只保存首个通过项。无候选返回入口 linked-root readiness 低字节，只有该值为 FF 时 08022E78 才继续 RUN_AWAY；有候选二次投影，08030F44 返回零才调用 08026944(0)，最终返回零。flag0 已按 080248E4 预构造候选→siege reject→ATACK_ENEMY_NORMAL→08028CF0 闭合；flag1 仍开放。 |
| GBA战场COM ladder helpers | 08022FA8；0802231C/08022570/080227EC/080228F8/08022A7C；08027B3C | battle_loop.py / battle_gameplay_audit.py | root 三颗 precheck 与五 ladder 的完整 body/BL/direct caller 已固定；0805C598 以 battle class 0/3 对 1/2/4/5 分流，TOP/ZAKO 只比较 selected 与 0200EFBC，不按 linked-root identity；候选/gate/command 原生失败才继续，Python boundary 异常上抛，无目标仍进 root；DEF_TOP、DEF_ZAKO、OFF_TOP、OFF_ZAKO、SUP_OTHER 按 ROM 条件顺序接入，并覆盖 080277E4 APPEAR_BUSHOU、08026590 MAKE_AWAY、08071468 严格随机门、0805B4A4 linked hidden-trait、080248E4 弱邻接目标、08024A5C 强目标、08040674 weighted mode average；08027B3C 按 0802542C→可选 080323C4→必做 0805B070 同步 +0x16 readiness，repair 成功不追加 wait |
| GBA玩家 `通常` 攻击 apply | 0802C85C slot0→08028CF0→08028990/0805C194/0805B88C/0805E788 | battle_loop.py / battle_contact.py / battle_gameplay_audit.py | 08028CF0 的 216-byte body、13 个 BL、七个 direct caller、081E362C odd Thumb pointer 与 saved-LR epilogue 已固定；严格 RNG 顺序执行双方互伤、linked-root action-end、linked-member cost 和 target-first 击破分支，双方同时归零时 target 分支优先；runtime-B raw 只在已证实的 `+0x07/+0x12/+0x14/+0x15/+0x16/+0x1A` 字段变化，runtime-A、battle global、位置、朝向和 route-work 不变；2C85C 与 32EF0 都由自身 epilogue 覆盖 handler `r0`，分别向唯一 caller 返回 `0804BCD1/0804BC7F` |
| GBA玩家移动后可选接触 | 0803090C→0804D724/0804D658→0802F7B4→08028CF0 | battle_move.py / battle_contact.py / battle_loop.py / battle_gameplay_audit.py | 0802F7B4 的 496-byte body、13 个 BL、四个 direct caller 已固定；mode 1 直取首项，human/nondelegated 分支用 080BCC28 核对前六项并保留 cancel/retry，automatic 分支先以兵力 `>0x05DC` 为 gate，再按前 `mode` 项选 later-equal weakest；三条内部 Thumb return 为 0802F7E1/0802F8B1/0802F99B，外层返回仍归 saved LR。0803090C 只有在 local target 非空、readiness 非零且非 siege 时请求显式 080B0108；拒绝或 chooser cancel 不攻击、不选 fallback，移动外层仍以 0805C194 结束动作 |
| GBA玩家点击城门攻击 | 0804BD8C→0802BF6C→0802BDB4→0802BB14→0802B800/0802B858 | battle_loop.py / battle_contact.py / battle_gameplay_audit.py | side 0、非 0x0D、门值零、actor tag 0x0F 和范围失败原样返回 0 且零 RNG/零写；ordinary damage 为 normal `power//3000+rand(3)+1` 或 special `power//2000+rand(3)+2`，发石车/冲车按 u16 seed、divisor 8/4、rand(2) 后加倍，随后固定 rand(3)+1 cost。门归零后 mode 3 linked root 的 runtime-B +0x15 加 15 cap100，mode 0 root 减去旧值右移一位；0805AFA8 已固定为经 08071238 饱和减，0805AFEC 为活单位经 080711D4 capped-to-100 加法。主体/开门/helper body、BL、caller 和 raw diff 均有 ROM fixture |
| GBA玩家停战谈判 | 0805A528→080CBB34→08059654/08059C64/0805A244 | battle_loop.py / battle_gameplay_audit.py | `降伏勧告/開城/和議` 三条 executable handler 已按 21 段 ROM body、逐段 BL、全 ROM caller 和 081E4B48/081E4B50 表闭合；08059108 先以 08071468(10) 消耗一次 rand(100)，命中后才以 08071500(count) 选自动使者，count=0 不推进 RNG并读取显式陈旧栈 halfword；三套接受公式、支付、selector 1/5/6、资源 cap9999、runtime-B action-end/bit8、结果字节 01 03/01 02/00 06 与 080572A0 延迟战略插城边界均有 raw diff。取消、拒绝、无城市、资源不足和缺失输入不走 fallback |
| GBA玩家即时撤退 | 08058EE8→08057008→0805C194/0805ECA4→0805EA54→08009924 | battle_loop.py / battle_gameplay_audit.py | current-city work +0x10 非零、0805C558(selected,0) 非零且 battle class 为 0 时进入；human/nondelegated 才读取 B0108 确认，取消零写。selected runtime-B `+1A bit20` 非零时遍历 0200F450[2] 当前 mode ring，否则只处理 0200FA3C selected；每个 root 先清 readiness 并置 action-ended，ECA4 再按 linked member 先、root 后执行完整 5EA54。5EA54 清 active occupancy/坐标、回灌 root 粮金、按 `q=兵力//100` 换算城市兵力/质量/兵装、脱离 active/linked 链、09924 插战略链、CD38 reset、C10C action-ended、41028 地形扫描；不改朝向、target/hit/damage/contact、battle global、route 或 RNG，不直接结束 mode/round/battle |
| GBA玩家退却入口 | 08058EE8→08058E28/08057008/0805815C | battle_loop.py / strategic_ai.py / battle_gameplay_audit.py | 58E28 的 class/bit20 分派、58330 菜单、57008 即时撤退、58D70/5899C/585C0→58BAC outer/shared/current-primary，以及 5815C class1..5 primary→support→result 已在声明范围内闭合。manual 两类取消零写；class1/2 写结果 `01 02`，class4/5 写 `00 02`。5746C 最多三项 linked scan、572A0 逆序 apply、tag0F 中立空城、same-mode successor、DBFC manual/automatic 重建、57944 live dynamic metric、mixed successor、different-owner no-city、57F54 human/nondelegated support 与 parent copy-preflight 均有 ROM/raw/RNG fixture。supply bit0040 不再拒绝：无 replacement 时 E2E0 将 actor side 全部 food 转给对侧、cap9999；linked replacement 只转 bit、food 不变；support fixture 固定 `555/100→0/655`。同一预检 dynamic root 在 commit 时会按 fresh head 与实时 owner/lane/city/tag 重新分派；dynamic→single/tag0A/no-city、零 metric/零 action-end 分支和多余 index 原子拒绝均有 focused raw fixture。 |
| GBA无可选退却城市的势力首将整组退场 | 08057AA8→08057A20→0805E788→0805E6D0/0805E3FC | battle_loop.py / battle_init.py / battle_gameplay_audit.py | 无城 caller 固定 `r2=r3=0`；root 为 `08009040` 所属势力首将时正兵力走 E480，零兵力走 E4E4，无 linked replacement 时两支都调用 E2E0。57A20 按 linked-next 对 member-first、root-last 调 E788；member 经 AC1C 摘链并追加退场链尾，root 经 AA40 从 active ring 摘除并在最后插到退场链头。CF0C 清坐标/兵力/指定 raw 字段，root 清 readiness、member 保留；DBA4/AFA8 对 source-mode 中 bit8 active root 的 `+15` 饱和减10；BB1E4 重置 init entry 并写 sentinel；scene70 等于1时清 occupancy，3EDE0 写 side completion。bit0040 清零/置位、mode0/3、零/正兵力、linked group、scene gate及 runtime-A/global/RNG/route 边界均有 ROM/Unicorn/fixture；E2E0 将来源 side 全部 food 转给对侧、cap9999。E788 nonzero direct-caller apply 另由统一入口闭合。 |
| GBA退场供粮转移 | 0805C0DC→0805E2E0→0803DAB0/0803DA58 | battle_loop.py / battle_gameplay_audit.py | `r0=actor,r1=destination_mode,r2=control`；bit0040 清零立即返回，置位且 r2 非零时 source/destination active、非零兵力 root 的 B15 分别饱和 `-2/+1`，随后 actor side 全部 food 转到对侧并 cap9999，不搬 gold、不清 bit、不耗 RNG、不写 route。六个 direct caller、十五个 BL、body hash、零/正 food、饱和、两种消息指针均固定。E618/E3FC 的 linked replacement 子支跳过 E2E0，由 DD80→C08C 把 bit 转给 replacement，food 当下不变。 |
| GBA普通非势力首将 root 退场及同 mode/linked 后继 | 0805746C→080572A0→0805E788→0805E6D0→0805E5AC/0805E618→0805DAC4/0805DD80/0805DBFC | battle_loop.py / battle_init.py / battle_gameplay_audit.py | E788 direct caller 的 `(0,0)/(1,0)/(1,1)` 已闭合；A708 区分 member/root，零兵走 E5AC，正兵或 r3 非零走 E618。AA40 可从 active ring 任意位置摘除 outgoing；non-head bit20-clear 形态保留原 head 并让 predecessor 跳过 actor。17 个 E788 caller 的 actor 来源、8 个 BF08 writer、B7FAC/A924 producer 顺序和 4822C/49100→47FCC→47770 部署链证明 ordinary self-root 在稳定行动态带 direct bit20 时必为 mode head；人工 non-head+bit20 在首写前严格拒绝，不实现 promotion/fallback。DBFC 的 bit20 gate、automatic D8B4 评分、manual AF594/AF800、DCEE bit/init apply、三 root 重排、父级逐次 index 与 count0 原生越界错误均有 ROM/Unicorn/raw fixture。linked 分支的 DAC4/DD80/BFE8C/BFAB8/BFF08 已闭合：replacement 接管 XY/兵力/b14/b15/readiness/b18，保留 b17并重挂 member/occupancy/init；outgoing bit0040 只经 DF24→C08C 转给 replacement，food 当下不变且不调用 E2E0。无 replacement 时 E2E0 全量搬 food、cap9999。FDD8 零值调用 DBFC、任意非零跳过；D36C/D5C8 固定 cap30000、百人桶质量加权和兵科 pass。ordinary retired、raw mirrors、runtime-A/global/RNG/route 与 force-head side-bit 差异均有 focused diff；高层决斗结果桥已按显式原生 `0x08046C14` 胜者分流到 draw、E788 `(1,1)` 或 category-7 alternate。 |
| GBA高层决斗结果桥 | 0802AFBC→08046C14→0802B300→08007C64→0805FB58/0805F198 或 0805E788 | battle_contact.py / battle_loop.py / battle_gameplay_audit.py | `0x08046C14` 返回 `0xFFFF` 时零 apply；有胜者时 loser 取另一名参战者，桥接段不读取或判断兵力。loser 非 category 7 时调用 E788 `(loser, winner_class, 1, 1)`；category 7 时先经 FB58 道具转移，再走 F198 alternate：普通 linked root/member 与无 linked root、force-head 的属性/链表/runtime-A/global 写回均有 focused diff。底层 `0x08046AD8` 决斗计算仍未复刻，因此 Python 要求调用者显式提供原生 winner，不从文本或战力猜测。 |
| GBA同侧 non-primary support 退却 | 0805815C→08058064→08057F54→08057AA8→0805746C/08057A20 | battle_loop.py / battle_gameplay_audit.py | mode0..5、side 过滤、跳过0/3、saved-next、active gate、ignored selector return、自动/委任与 human/nondelegated BF7D8 `(8,0)` 都有 body/caller/probe。ordinary mark0 多 successor 消费 AF594；linked group `[0,1,0]` 由 572A0 先写 member，root apply 前 `+0x0E=FFFF`，故本 caller 不进 DAC4/BFF08。父级按 primary→support→result 做全链 copy-preflight，并保持 fresh-head、dynamic target、manual input 与 RNG 重放一致。supply bit0040 以 fixture 固定 food `555/100→0/655`、完整 support/result、RNG/route 不变；resource-carry 和同一 saved-next root 的 preflight/commit live family 重分派均已闭合，后者覆盖 dynamic→single/tag0A/no-city、实时 DBFC successor promotion 及多余输入零写拒绝；旧 broad city-id projection 不属于 faithful 路径。 |
| GBA战场移动 direct path | 0802FFD0→080300E0→08030194→0805C194 | battle_move.py / battle_gameplay_audit.py / battle_ui_audit.py | 0802FFD0 覆盖 0803E8EC cell-bit block、0803E028 occupied-cell、0803EFBC current-map gate、0804D92C/0804D9A0 target/selected gates、0803EEA8 gate-state 和 0805BD6C selected busy gate；080300E0 对 direct target 先于 route score/readiness 返回可达；08030194 写回坐标且不进入 route-walk post-step contact，成功尾部仍以 0805C194 清空 linked-root readiness 并置 action-ended bit；Python 同步 runtime-B raw `+0x0A/+0x0B/+0x16/+0x1A` |
| GBA战场落石 | 08053E04→08053B04/08053D1C→08054A1C→080549A0 | battle_contact.py / battle_gameplay_audit.py / battle_ui_audit.py | 08053E04 availability 清 0200FD90[6]，要求 runtime-B +0x12 > 0x03E7，要求 0804DD94 capable-member helper；08053B04 在 0803F000()==0、actor tag 3..5、0803F7B8 第一空格 terrain 3..5、0805C4A4/0803EDA0 高度差 1..3 且存在第二段 downhill 时写 branch-value 2；08053D1C 在 0803F000()!=0、actor tag 0x0A、dir 3..5、0803F7F0 rolling terrain {0x0C,0x0D,0x0F} 且第一格空时写 branch-value 1；08054A1C 按 dir-1 读取 scratch；08053954 作为 prompt marker builder 保留；低兵力和 branch1/branch2 审计均覆盖 |
| AI撤退概率 | CB:25DC: max(stat-90,0)% | battle_ai.py | ✅ $005A threshold |
| AI计略选择 | CB:B710-B878: 顺序连锁 | battle_ai.py | ✅ 7种fallback chain |
| AI计略概率 | CB:11D1: D1:7223*7+5% | battle_ai.py | ✅ initial prob |
| AI計略成功阈值 | CB:1108: stat>=70 auto | battle_ai.py | ✅ $0046 threshold |

### 战场初始化 (CF/D3/C9 bank) ✅ 追踪完成
| 项目 | ROM来源 | Python文件 | 状态 |
|------|---------|-----------|------|
| 初始士气=75 | D3:5EFD LDA #$4B→$7E3C43 | battle_engine.py | ✅ morale=75 |
| 初始训练=75 | D3:5EFD LDA #$4B→$7E3C42 | battle_engine.py | ✅ training=75 |
| 战斗单位初始化 | CF:5354→D1:6737/6769 copy | battle_engine.py | ✅ 从战略地图复制 |
| CF:4776值=坐标 | CF:4776 $0050=X pixel coord | docs/trace_CF_battle_init.md | ✅ 非属性值 |
| 移动力(已确认) | CB:16E8/$0005, CB:16EF/$0003 | battle_engine.py | ✅ 骑兵5/其他3 |
| 骑兵判定 | D1:8F3A→D1:E1F0 bitmap, C9:5B88 | battle_engine.py | ✅ cavalry>=90 (ROM: skill_byte>=90) |
| GBA战场天气/风向环境 | 0804D1D4 / 08033100 / 080331C0 / 08033038 / 02013500 bit0x20 / 0200F3EC+0x0D / 0200F450+3/+4 | commands.py / battle_gameplay_audit.py | ✅ 初始 seed 未设置 preserve bit 时清天气 byte 与天气/风向 lock bits，设置 preserve bit 时保留天气 byte 与 lock bit；自然天气按 081E3AF8 阈值漂移，自然风向按 081E3B35/081E3B11 阈值漂移；lock-expiry 计数递增、按计数概率解锁，未解锁时跳过自然漂移；direction priority 按无风 row0、其余 wind_dir+1 选择；这些分支均有 ROM anchor 与 live behavior 审计 |
| 地形移动消耗表 | D1:E1FC/E246/E290 (3 tables) | combat.py (dead code) | ⚠️ 非简单映射 |
| attack/defense欄 | CA:A362無使用 | battle_engine.py | ✅ vestigial=0 |
| 城门HP | CF:1E44 base=$41+rand(15) | battle_engine.py | ✅ 3段×[65,79] |
| 攻城判定阈值 | C5:BEDC def!=FF+wall+兵>2048 | battle_engine.py | 🟡 def!=0xFF AND wall_flag AND soldiers>2048（wall_flag 已建模） |

---

## 已追踪公式详细

### 1. 战斗力计算 (CA:9F57) ★全面更新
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

### 6. 撤退公式 (CB:RUN_AWAY 部分追踪)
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
  => C9:4D1D 读取的 stat 字段含义未确认（需继续 trace；此处仅记录其参与撤退概率计算）。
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
否则: $00 = $E646, $02 = $00D4（含义未确认，需要继续 trace 调用方/写入方）
  - CA:BEC6循环: 对每个unit调用CA:BDCC(unit, defender) → 智力比较评分
  - 最终选择最佳对手

结论: 一骑讨系统非常复杂, 深度嵌入UI逻辑, 核心选择用CA:BDCC(智力比较)
combat resolution 入口尚未确认（需要继续 trace：C6:CEA3 / C8:7F60）
```

### 8. MVATK系列 (阵型攻击)
```
MVATK_ENEMYISSEI (CB:2EBC): 一齐攻击
  JSL CA:B1A6(target, active_unit)  → 实际攻击处理

MVATK_ENEMYNORMAL (CB:2F4A): 通常攻击
  JSL CA:A58F(target, active_unit)  → 实际攻击处理

关键: 阵型加成逻辑应在 CA:B1A6 和 CA:A58F 中
CA:A58F 与 CA:A362 的关系尚未确认（需继续 trace；D0:4CE7 多处调用）
```

### 9. 计略效果 (C7 bank - ✅ 已追踪6函数)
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

需追踪: C7:CD59/D296/A3B5/B686/9E74/C5F7 的具体常数和伤害量
```

### 10. 内政命令效果 (C5:8F86 完全追踪)
```
C5:8F86(city_id, cmd_type):
  base = C6:6578(city_id)   # city record byte at +$1B (see docs/trace_scenario_data.md)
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

对齐状态：
- ROM：✅
- Python：✅ 当前 `sangokushi4_py/game/commands.py:get_domestic_base()` 读取 `city.tech` 作为 base（对应 `C6:6578(city_id)` 的 city[$1B]）。

### 11. 兵器生产：单位产量/单位费用(技能加成版) (C5:9074 完全追踪)
```
C5:9074(city_id, cmd_type, officer):
  base = C6:6578(city_id)
  # NOTE: C5:9074 内部 **不会** clamp base 到 100；base 直接参与后续计算(0-255)

  # CD:82D9(officer) = check officer runtime flags bit $0200 (D1:CDD9(officer)+$08)
  # 该 bit 在我们的模型里命名为 high_giri（历史上也被误当成“技能”）。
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
Python: commands.py:_domestic_effect_amount() + _cd82d9_flag() (build tasks)
```

对齐状态：
- ROM：✅
- Python：✅ 已接入（在“兵器生产/建造”任务里按 ROM 链路一次性计算 unit/cost 并写入 task）

### 11b. 兵器生产回合数 (C5:9203 完全追踪)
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
Python (CLI): uses per-city monthly time budget; see game/commands.py + game/game_loop.py
Note: param 为玩家输入；CLI 采用显式输入值。ROM 的游标/重掷流程尚未复刻。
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

Python: commands.py:cmd_recruit() uses recruiter politics with loyalty_base flag
```

### 13. 一骑讨 (C4:BE60 完全追踪)
```
C4:BE60(officer1, officer2):
  1. Setup: init $7E4620-$7E464D duel state buffer
  2. Stat extraction:
     stat_a = C9:4D1D(officer1) = martial + intelligence modifier
     stat_b = C9:4D1D(officer2) = martial + intelligence modifier
  3. Cap at 220: C1:0B16(stat, $00DC)
     stat_a = min(stat_a, 220), stat_b = min(stat_b, 220)
  4. Combat loop (5 rounds, C4:BF0E-BFD4):
     Each round via C4:BDDD:
       damage = probabilistic based on 100*stat/(stat_a+stat_b)
       C1:F68B probability check
       Type 2 officers get +16 ($0010) morale bonus
     Accumulate morale ratio over 5 rounds
  5. Winner: higher accumulated ratio ($7E4630 vs $7E4644)
  6. Loser: morale reduced, troops halved

Python: battle_engine.py:_execute_duel() uses martial+int/4, cap 220, 5 rounds
```

### 14. 地形防御

```
结论（基于已追踪的 CA:A362 主伤害流水线 + CA/CF bank 交叉搜索）：
- CA:A362 内未发现任何 "DEF - terrain_bonus" 一类的地形减伤步骤
- 目前也未定位到用于减伤的独立地形防御表

因此：Python 侧不应自行引入 terrain_def_bonus（除非后续在 ROM 中找到明确证据）。
```

### 15. 阵型攻击 (CA:B1A6 追踪)
```
CA:B1A6 MVATK_ENEMYISSEI:
  1. CA:AE60 → D3:6AF1 → 阵型有效性检查
  2. if result == 1:
       JSL CA:A58F          # 和普通攻击调用同一函数
     → 无独立伤害倍率 = 1.0x
  3. if result != 1:
       跳过攻击

CA:A58F MVATK_ENEMYNORMAL (完全追踪):
  PEA $0000, PEA $0000, PEA $0001  # 相同参数
  JSL CA:A362                        # 主伤害函数
  D1:67FF(defender) → read morale M
  D1:735A(M, defender) → C1:0BEF(M, 0, &M) → max(M-M, 0) = 0  ← 士气归零！
  PEA $0003 → C1:0D81(3) → +1 → D1:6E23(1-3, defender)  ← 编队士气-[1-3]
  C4:152F → post-combat checks
  D1:6606(defender) → if soldiers==0: death/capture
```

### 16. 攻击士气系统 (CA:A58F 完全追踪) ★重大发现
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

C1:0BEF 完全追踪:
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

### 17. 计略效果详细常数 (C7 bank 全7函数追踪) ★2026-02-13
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

### 18. 征兵忠诚度公式 (C8:2479 追踪) ★2026-02-13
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
  注意: 被除数使用 city[$14] 字段；字段含义需要以 C6 城市结构追踪为准。
```

### 19. 奖赏完整公式 (C5:B60C→AD08 追踪) ★2026-02-13 完全版
```
完全追踪: docs/trace_C5_reward.md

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

Python: cmd_reward() → charm>=80: +10, charm<80: +3, 10%×2 failure
重要: 金额不与忠诚直接成比例! 仅用于Tier选择
```

### 20. 年度忠诚调整 (C5:B913→B69D 完全追踪) ★2026-02-13
```
完全追踪: docs/trace_C5_loyalty.md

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

### 21. 训练公式 (D0:SET_ENSHOU D0:4D0E 追踪) ★2026-02-13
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

## C1 运行时库 (已确认)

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
| C1:F799 | array_ptr_shift(idx, shift, base, bank) | base + idx*(1<<shift) (unsigned) |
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

#### CE:6C1D - 开发率设定 [ROM-EXACT]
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

#### CE:6E71 - 土地/人口率设定 [ROM-EXACT]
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

#### CE:70C5 - 食物生产 [ROM-EXACT]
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

#### CE:720D - 收获标志设定 [ROM-EXACT]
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

### CE:7620 - 登用 / 埋伏 报告链 [ROM-TRACED 结构]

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
  Python实现: 使用 C6:6203(city) 取 city[$17]（字段含义未确认），然后 cmp value_table
      - CD:82BF / C9:507F / CD:ACFC / CD:8389 等组合条件 + 概率
      - 命中后同样调用 CE:73A4

CE:73A4:
  - 构建对话/窗口（C3:*）
  - 调用数值输入UI：C8:7F60(..., $0FA0=4000)
    *该例程是“输入/确认”，不是经济公式*
  - 后续效果由更深层例程处理（CD:913E / CD:92F5 等）
```

Python 实现：

- `turn_manager.everyturn()` 在年初运行 CE:732F 城市经济后调用 `_gba_annual_reports_officers_and_events()`。
- `gba_annual.process_ce7620_annual_reports()` 输出带原生地址锚点的年度报告/offer packet，并执行已建模的登用、埋伏写回。
- `_annual_economy()` 不为 CE:7620 增加税收或武将税；城市金收入来自 CE:720D 收获标志。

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

## 随机事件 (D0:52B4 完全追踪 ✅)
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

当前 Python 的 `TurnManager.everyturn2()` 在负面随机事件前会同步势力城市链：

- `cleanup_cityless_force_runtimes()` 以城市实际 owner 为准重建 `Force.cities`、`head_city_id`、`capital_city_id`。
- 无城且没有 GBA 放浪 pending city 的势力会清空 head/capital/ruler/target descriptor、联盟/战争/通商引用和在职武将列表。
- `TurnManager.process_turn()` 在生成行动表前和月末事件后还会清理有城但无活动在职武将的势力：城市转为中立，势力 head/capital/ruler/target descriptor 与外交引用同步清空。
- 俘虏不作为在职武将清理；俘虏仍保留原 `force_id`，由 city `+0x08` captive overlay / 捕虏外交链处理。
- `process_turn()` 在 `advance_month()` 后复位 `Officer.has_acted` 与 `Force.turn_days_used`，普通行动留下的 runtime-A `0x4000` 通过已解码的 `0x08007A70` clear helper 清除，并同步 `Officer.item_flags`、单武将 runtime-A raw record 和 live `0x02013A88` 表；带 `0x8000` assignment、`0x1000` timed-task、`0x0100` strategy guard 或非零 `status_b04` 的记录保留忙碌状态，使全 COM 运行与 `GameLoop._end_of_turn()` 的每月行动预算一致。

---

## 战斗火状态处理 (GBA `0x0804CB40 = TAIKI_FIRE`)
```
processed = 0
0x08070924("TAIKI_FIRE")

current = 0x0803FE9C(0x0200F450[2])
while current != 0xFFFF:
    next_mode = 0x0805A890(current)
    if 0x0805C614(current) != 0 and 0x0805C15C(current) == 0:
        0x0804CA7C(current)
        processed = 1
    current = next_mode

# processed 仅为局部观测量
# 0x0804CBD0 pop {r0}; 0x0804CBD2 bx r0
```

`0x0804CA7C(unit)` 处理的是战斗 runtime-B `+0x12/+0x14/+0x15`
火状态族，并可经 `0x0804CA38(mode_or_class)` 衰减共享火状态。这个
GBA 流程不遍历战略城市，不读取城市治水作为月度火灾触发条件，也不在战略
月处理中扣除驻军兵力。

`processed` 不会装回 `r0`。函数 epilogue 把保存的 LR 装入 `r0` 后直接跳回；
唯一 caller `0x0804CE2C` 下的返回值是 Thumb return `0x0804CE31`，不能作为
“是否处理过火格”的业务返回。`0x0804CA7C` 的兵力扣减量为
`500 + floor(runtimeB_12 * 35 / 100)`；扣减后不大于 99 时清零
`+0x12/+0x14/+0x15`，否则携粮单位把 side-local food 的
`floor(30%)` 做 capped subtract。

---

## AI系统追踪详细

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

Python 实现：`strategic_attack_probability_d0_5878()` 只保留为 SFC
追踪公式。GBA COM 主动战争不走这个概率门。

GBA 主动战争入口：

```text
0x0808F630 upper selector
  -> target_mode 0: 0x0808F528 active-war gate -> 0x0808F1D8 active-war launch builder
  -> target_mode 1: 0x0808F480 alliance gate -> 0x0808F064 alliance proposal branch

force+0x08 = COM alliance proposal target force slot
force+0x09 = COM active attack target force slot
force+0x02 = current/head city
```

`execute_strategic_com_turn(... allow_war=True)` 在提供 ROM RNG 时，先进入
建模的 `0x08019FA8` caller。`0x02013500 bit 0x20` 只控制是否运行
`0x08015E20` 已确认前半：写 `0x0200E26C=0xFF` 和
`0x0200E26E..0x0200E276` 五个 profile 系数，扫描 `0x0200E278` 异民族记录并按
`relation/2` 概率降低异民族对当前势力的关系；若 `force+0x09` 指向仍有同盟期限的目标，
则执行 `0x0809FAF4` 破弃同盟低层副作用，并在原关系值 `<=59` 时按
`0x0809F850(source, target, 0, 0)` 沿 source force 的 owned-city 链下调城
`+0x1E` 民忠、`+0x1F` 土木和非 head officer 的 runtime-A `+0x08` 忠诚：
民忠 delta 为 `floor((60-relation)/5)`，土木/武将忠诚 delta 为
`floor((60-relation)/4)`，写回同步 Python 字段与 raw mirror。随后建模的
`0x08019FA8` tail 会运行 `0x08061B4C` force-summary rebuild、物化
`0x0800FC0C -> 0x0200E890`、执行 `0x0800FF0C` force target planner，并进入
`0x08012968` city-buffer dispatch；通过 ROM gate 时该 dispatch 会继续执行
`0x0801256C -> 0x08011ECC -> 0x08092564` 自动城市转移。之后再经 `0x08019B4C` 的 `0x08019BDE` gate
一次性进入 `0x0808F630` 选择器；该 selector 不在 Python 本地动作循环中重复尝试。ROM 中
`0x08060AAC(force, value)` 写同盟目标槽
`+0x08`，`0x08060AFC(force, value)` 写主动攻击目标槽 `+0x09`。直接 BL 调用点显示
`0x08060AAC` 只由 `0x08010120/0x080103A2` 调用，`0x08060AFC` 只由
`0x0801012E/0x080659D4/0x080897FA/0x0809FC5A` 调用；其中 `0x080897FA` 位于
`0x0808937C`。`0x0808937C` 受 `*(0x02013500) & 0x10` 控制，是 scenario random
setup：它初始化/洗牌 `0x0201BA70/0x0201BB07/0x0201BB17` runtime mapping table，
并在该 setup path 写随机关系和攻击槽；`0x0808937C..0x08089820` 的 BL 目标序列已审计，
其中 kind `7` 武将走 ROM 跳过分支，不写 profile/runtime 随机场。runtime-A 低层基元中，
`0x08006DFC` 已按 raw `+0x09` lane-byte setter 复刻，`0x08006880/0x080068A4/0x08006854`
已按 raw `+0x00` next-officer halfword getter/setter/clear 复刻；`0x08007AF4/0x08007B34/0x08007B58`
已按 runtime-B raw `+0x08` flag word set/get/clear 复刻，`0x08007B9C -> 0x080079CC`
已按 runtime-A raw `+0x10 bit 0x0100` test 复刻。`0x08009AF8/0x08009B8C` remove wrapper
已执行 `0x080093C8`，可从 city `+0x04/+0x06` 链摘除目标武将、清目标 runtime-A
`+0x00` next，并设置 runtime-B `+0x08 bit 0x0400`；配套 insert wrapper
`0x08009B28/0x08009BBC` 已执行 `0x080092FC`，按显式提供的 `0x08009040`
分支结果选择插头或插尾，清 runtime-B `+0x08 bit 0x0400`，并执行 wrapper-specific
runtime-A `+0x10`、lane 和 owner-byte 写入。scenario setup 在随机化前持有
city-runtime 与 officer runtime-B raw table mirror；kind `5` 走
`0x08006DC8 -> 0x08009AF8 -> 0x08009B28`，kind `6` 走
`0x08006DC8 -> 0x08009B8C -> 0x08009BBC -> 0x08006DFC`。`0x08009040`
按 runtime-A owner byte 和 force raw `+0x00` head-officer word 求值；更新后的
city/runtime-B raw mirror 会写回 `GameState`，已物化的 city/officer 从 raw table hydrate。
`0x0801012E` 位于 `0x0800FF0C` force target planner；该 planner 的全部直接
caller 是 `0x0801A2AE` 与 `0x0801A06E`。月度根 `0x080635F0` 在 fresh 分支
调用 `0x08062EA0`，其 `0x08064ECC` tail 以 `(mask=0x20, excluded=0xFF)`
刷新 `0x020106A0`，随后 `0x08062F74` 生成 `0x02013507` 势力表并执行 100 轮、
每轮两次 `0x08071500(count)` 的交换；resume 分支从 `0x02013506` 继续。
`0x0801A11C` 对每个有效、非放浪且有本城的普通势力先到达外层
`0x0801A2AE`，再经 `0x08019FA8 -> 0x0801A06E` 到达嵌套调用；特殊势力和
已确认 UI early-return 只执行外层调用。每个完成或跳过分支在 `0x0801A4B8`
增加索引，指向 `0xFF` 后由 `0x0801A4E0` 清当前势力 work。

`0x0800FF0C..0x080103A8` 的直接 BL 序列、
关键 `0x0201069C` scratch literal、`0x08070F40` 的 global/header/table literal、
early gate 与 scan gate 半字均已由 ROM 审计固定。该 planner 先经 `0x08062D18`
优先目标分支，再经 `0x0806252C`/`0x02010BD8` 矩阵 gate 和 `0x08062BE8` 关系评分扫描正常势力后写
`force+0x09`。Python runtime 已保存 `0x02010BD8` 21×21 raw matrix，并复刻
`0x0806252C/0x0806258C/0x0806264C/0x0806270C` bit0 接触矩阵路径，以及
bit1 matrix family：`0x080627F8` 目标/整行扫描、`0x080628BC/0x080629BC`
双向 set/clear 且保留 bit0、`0x080AB1AC(force, 0x20)` dirty-mark 侧调用记录。
scenario build 会从静态 `0x080AAACC` city neighbor slots 物化 live `0x080AAB0C`
city contact matrix；因此 `0x0806270C` 的 bit0 重建扫描使用 ROM 形态的 city
contact table，而不是 Python 临时邻接判断。
Python runtime 也已复刻 `0x0804140C` city-summary cache rebuild：从 raw
`0x0201A9A4` saved city-work table 读取阻塞城的 `0x0200F3EC` block，经
`0x08041268` 写 `0x0200F72C` row，非阻塞城经 `0x0804139C` 写 sentinel row，
最后调用 `0x08062ABC` 重建 bit1 contact flags；也已复刻 `0x08061B4C` force
summary rebuild helper：它先运行 bit0 与 city-summary cache rebuild，清空
`0x0200FE8C`，扫描 raw `0x02013A88` runtime-A table 并排除 `0x08007CBC`
status 7/8，经 `0x080AB080(city, 0x003F)` 清 `0x0201C44C` city flag table，
再把武将数×20、城市数×100、城市兵士合计累加到 force runtime `+0x0C`。
scenario build 在把每剧本 officer runtime-A 原始表装入 live `0x02013A88`
前，会将整条全零 padding 记录的 owner byte `+0x0A` 物化为 `0xFF`，
非零记录保持逐字节不改；因此 `0x08006F48` 在 summary scan 中不会把
ROM padding 当作 force 0 武将。
也已复刻 `0x08061A08` force `+0x0C` composite-summary getter 和 `0x08062D18`
优先目标 selector：它按正常势力的最高/次高 summary 排名，排除自身最高，再用关系值与
君主 hidden trait slot0/slot1 算出的 ROM 阈值判断差距是否足够。
`execute_strategic_com_turn(... allow_war=True)` 在提供 ROM RNG 时先执行
`0x0801A2AE` 外层 `0x0800FF0C`，再按 `0x08019FA8` 分支运行
`0x08015E20` 与 `0x0801A06E` 嵌套 planner。`0x0800DCEC` 读取已由月度路径
写入的 `0x020106A0`，不会在每次调用时重算；special force、count `<=9`、
`officer_rank > 0x08071500(3)` 或第二个 `0x08071500(arg)==0` 都返回 `1`，caller
继续 planner；只有 `officer_rank <= first_roll` 且第二次结果非零时返回 `0`，由
`0x0800FFD8` 提前结束。rank 读取 runtime-A `+0x12` index，并按
`0x08219A40[index]&3` 与 `0x01CD/0x023A` 两个边界转换。`0x08071498` 使用完整
32 位 LCG，返回 `(seed>>16)&0x7FFF`；`0x08071500(0)` 不推进。attack-target 已确认分支通过
`0x08061D6C`、`0x08061604`、`0x0800DCEC` gate，执行 `0x08062D18` priority
target 分支，或先经 `0x080D0658` relation-scan gate（ROM 中
`0x0800DE98` 返回 `0`，因此该 gate 允许扫描），再经
`0x0806252C`/`0x08062BE8` 扫描 raw `force+0x2A != 0xFF` 的正常势力后写
`force+0x09`；
如果新攻击目标等于 `force+0x08`，则经 `0x08060AAC` 清掉同盟目标槽。`0x0800FF0C`
后半的同盟目标子规划也已实现为严格分支：`0x08070F40` 读取 `0x02013500+5`、
`0x0201345C` 和 ROM 表 `0x081F7538`，early gate 使用 `0x08071590` 与
`0x08071468`，未提前清槽时按 `0x08061D6C`、`0x08061604`、`0x08062344`、
`0x080627F8`、`0x08060AD8`、`0x08062BE8`、`0x0806252C`、`0x080615D0`、
`0x08061A08`、`0x08061DA0` 条件和评分写 `force+0x08`。`0x08015E20` 中
`0x0800D130` 自动同盟包装已接入前置分流：当前势力 head-officer city 必须通过
`0x08062344`；target->current 关系 `<=59` 时进入自动同盟 packet；关系更差时要求
target summary 不小于 current summary 的一半，并且一到两次
`0x08071468(current->target relation)` 未命中后才委托 `0x0800CF40` 自动进物。
`0x0800D130`/`0x0800CF40` 已接入初始 scratch staging：按 ROM 写
`0x0200EA94+0x28` command marker、`+0x01` target force、`+0x00` target
head-officer city；`0x0800DBC8` 记录从 `0x08060A40` head city 出发、沿 `0x080A821C`
owned-city 链逐城调用已建模的 `0x0801AA80(city, 0x10, 0x12, dst)`。
该 surface 在原 selector 的 `0x3000` 两位均未设置、owner 主将所在城等于当前城且
`0x08008E84(head)==0` 时先写入主将；这一步不检查 kind capability。随后把 selector
扩成 `0x1030`，并只对 city-chain 候选要求 runtime-A capability bit `0x0001`；ROM
不在主将与 city-chain 两段之间去重。随后把写入 `0x020106A8` 前的 halfword 候选表作为
pre-sort buffer 保存。
`0x0800DB3C` 已接入该 wrapper 的 `0x0800BE30(list, mode=3, flag=0)`：
`0x0800DBC8` 把 `r0=3` 作为 `0x0800DB3C` sort selector，把 `r3=1`
作为 selector limit；`0x08008B60(mode=3)` 分发到 `0x08006D3C`
effective politics，`0x0800BAD0` 按分数降序稳定排序，再执行
`min(1, count)` 截断。提供 ROM RNG 时，非空且目标为普通势力的
自动外交 packet 会把 `0x0800DB3C` 选出的候选写入 `0x0200EA94+0x08`，通过
`0x0800FC0C` row helper materialize `0x0200E890` category/report work 区，
然后执行普通目标 wrapper 路径：`0x080A0C98`、ROM 分支到达时的
`0x080A140C`、`0x0809C488(0)`，以及关系/同盟尾部；提供显式
special-force 目标也先执行 wrapper prefix。自动进物的 `0x0800D028 ->
0x080A140C(0,0)` 返回零时，`0x0800D030..0x0800D03C` 清 result-force 并直接返回
`0`，不会请求 UI 输入；非零时才到 `0x0809DCCC(1)`，并在共享调用同步返回后进入同一套
关系/同盟尾部。auto wrapper 会传播嵌套 `0x0809DCCC` UI pending state：显式
`0x0809CB98` 输入只关闭该 special-result 子路径，aggregate 完全闭合还需要显式
shared-core presenter/tail 输入；未提供显式 `rng_obj` 时使用下层 `0x08071500` helpers
共享的模块 ROM RNG。公共 COM 已把真实输入桥接为 prefix 后 scratch/RNG continuation：
缺输入时停止同一势力与月份，重复轮询不耗 RNG，完整输入经副本预检后消费 pre-shared
trace，从共享调用继续而不重放 prefix、planner 或候选构建。其后
selector/result negotiation path 的
`0x080A0C98` result setup 已可执行：mode
`0/1/2/6/default` 读取 `0x0200EA94+0x01/+0x08/+0x1D`，按 ROM
关系/政治/随机公式计算结果，并执行 `0x08062D18` priority target 与
`0x080615D0` special-force 尾部调整；surface 继续审计 scratch 字段、mode
cases、BL 目标、`0x0200EA94` literal 和分支半字。后续
`0x080A140C` 也已固定为 ROM 审计 surface，覆盖完整
`0x080A140C..0x080A1854` 函数范围、BL 目标、scratch/result-byte
literal、`0x081F8528/0x081F8532` 表 literal、分支半字与返回序列；
其内部 `0x080A13C4` helper 已闭合为可执行 scratch 读取并委托
`0x080A0F84`。共享谈判结果链路已闭合到可执行 wrapper：`0x0809CE94`
分派普通势力 `0x0809C860` 与 special-force `0x0809CB98` 分支，`0x0809D490`
写入 selected-officer scratch、执行 result-code/retry/message selector，并按 ROM
语义返回 `1 iff final result code == 0 else 0`。`0x0809DCCC` wrapper 读取
`0x0200EA94+0x08`，通过 `0x080D0850(local+0x18)` 初始化本地 packet，
记录 `0x08009000(selected)`、`0x080609B0(target force)`、scratch
`+0x0E/+0x10` 与 pre-result `0x08009040(selected)` mirrors，委托
`0x0809D490` 后按 ROM gate 执行 post-result tail：`0x08009070(selected)`
为零或 command marker `7` 时直接返回，否则显式 `0x02010DA4` 选择非零
label-draw tail 或 zero profile-text tail；两条 tail 都使用已审计的
`0x081E1DB4` command/result message table 与 `0x0807732C` text-render
wrapper。非零 tail 现在把该 text-render trace 接入 lower call row；显式
scale/input/RNG state 可关闭 `0x0807F768(3)` timing row；显式 local-frame、
label-work、tile-work、render-core、tile-load 与逐行 label-helper raw state
可关闭中间 `0x08021D08` label-draw row，缺这些 raw 输入时该 row 仍保持
pending。非零 tail 对显式 `0x0202261C`
packet 执行 `0x080C8A68`：
packet `+0` 为零直接返回，非零时按 ROM 顺序执行 `0x0806DB24`、
`0x080015B0(0x1B, 0x14)`、`0x080C83C4` 与 `0x08070140(0)`。
`0x0806DB24` 包装 `0x080015B0(0x2F, 0x04)` 与 `0x08001BA4(2, 1)`；
`0x080C83C4` 读取显式 `0x0202263C`，zero state 直接返回，nonzero state
调用 `0x080015B0(0x17, 0x04)` 后清零该 halfword。非零 tail 还执行
`0x0806EB64` text/frame wrapper：从
`(0, 2, 0x1E, 0x0B, selected, text_ptr, tail_arg2)` 写本地 halfwords，
两条分支都调用 `0x080082AC(selected)`；`text_ptr` 为零时额外调用
`0x08008070(selected)`，再把 `(0, 2, 0x1E, 0x0B)` 与 stack
`(profile, centered-name-buffer-or-text-ptr, tail_arg2)` 转发给下层
`0x0806E8A0` frame helper。`0x0806E8A0` 已解码为 `0x0806FA9C` 与条件
`0x0806E76C` 的 wrapper：先以 `(arg0+1, arg1+1, profile, tail_arg2)` 和
stack `1` 调用 `0x0806FA9C`；text pointer 非零时，再以 pixel coordinate
`((arg0+1)<<3, ((arg1+7)<<3)+4)`、text pointer、`tail_arg2` 调用
`0x0806E76C`。`0x0806FA9C` 现在执行 ROM preview painter wrapper：通过
`0x0806FA08` 刷新 profile asset cache，读取显式 `0x02010DA4` 后分支；
nonzero-control 路径执行 `0x080013C8`、`0x08001368` 与重复
`0x08001630` 的 BG/OAM descriptor sequence，zero-control 路径执行
`0x080B3BD8`、`0x080013C8`、`0x0806B1E0`、`0x08001368` 与
`0x080014C4` 的 text-object/tilemap sequence。`0x0806E76C` 现在执行
short-text tile strip wrapper：从 `0x0827FB48` seed `0x02030000`，通过
`0x0806AC00` 计算 text length，写 render mode `2`，把 text tile call-plan
转给 `0x08021C84`，再调用 `0x080013C8` 与 `0x080015DC`。Raw
DMA/VRAM/render materialization 仍需要显式 buffers。非零 tail 在显式
`0x020110F8` 下执行 no-BL `0x0806E6DC`/`0x0806E720` display-flag staging
pair：前者将 zero flag 置一，后者在 label-draw sequence 后清除 nonzero
flag。非零 tail 还执行 `0x0806ED88` cleanup wrapper：固定调用
`0x08070140(0)` 与
`0x0802225C(0)`，并在显式 `0x02010DA4` 为非零时调用
`0x080015B0(0x30, 0x08)`；嵌套 `0x08070140` 读取同一 control halfword，
zero control 直接返回，nonzero control 对 selector argument zero 调用
`0x080015B0(0, 0x0F)`，对 nonzero selector argument 调用
`0x080015B0(0x1B, 0x0F)`。zero tail 执行 `0x0806EC30` profile-text
wrapper：配置并设置 `0x0201CE48` text object 光标，调用
`0x080082AC(selected)`，把 `(local+0x18, 0, 2, 0x1E)` 与 stack
`(0x0B, selected, fallback_text, 0)` 转发给 `0x0806E940`，随后 clear text
object，经 `0x08008034` 取得 selected officer name，用 `0x080B2B84` 以
`0x7FFF` cap 发出该名称，再 flush。`0x0806E940` 配置同一 text object，经
`0x080C8B64` staging selector window，经 `0x0806CD60` 绘制 ROM message
window，调用 `0x0806FA9C(arg0+1, arg1+1, profile, tail_arg2; stack 0)`，并在
`fallback_text` 非零时执行 clear、已解码 `0x080B2C84` 与 flush。
`0x080B2C84` 设置 text-object cursor，应用 config `(arg3, 0, 4)`，再通过
`0x080B2B84` 以 cap `0x7FFF` 发出传入 text pointer；当显式提供 text-object、
writer descriptor、text、control-word 与 transfer raw state 时会继续物化
writer callback 副作用。外层 zero tail 会继续传播这些 profile-text 显式输入；
当提供 text-object、lower-frame、name-pointer/name-chunk 与 clear/flush transfer
traces 时，`0x0806EC30` 不再保留 `native_profile_text_wrapper_pending`。zero tail 也接入了 `0x0806CC84`、`0x0806CC1C`、
`0x0806F2CC` 与 `0x0807F768` 的 executable traces：显式
`0x02010DA6`/`0x02010DA4`、BG/VRAM/display-cache 与 work-state 输入可关闭
menu tilemap refresh；显式 signed `0x02010DA6` 可关闭 refresh wrapper，显式
frame/text-object/raw state 可关闭 frame-apply side effects，显式 `0x02013500`
scale byte 加 input/RNG traces 可关闭 timing wait。zero tail
暴露 `0x0806EDB8` 作为 one-call wrapper，显式 selector packet/presenter
state 会委托到已解码的 `0x080C8CDC(packet)` choice-presenter path；active choice
在显式 BG、source-A/source-B 与 VRAM raw state 下会关闭嵌套 tilemap transfer
pending flag。zero-control 与 nonzero-control tail 的 aggregate pending 会跟随
lower-call pending state；当 result presenter 与所有 tail lower rows 都提供显式
materialization inputs 时，外层 `0x0809DCCC` 会关闭 `native_ui_tail_pending` 与
`native_ui_state_pending`。剩余 UI 绘制与 DMA side effects 是显式 materialization
inputs，不再是 remaining-boundary row。手动外交 handler 表
`0x081F84B4` 已审计为同盟、共同、進物、勧告、破棄、捕虏、要請七个
Thumb handler 的 marker 顺序 `0..6`，因此 `0x0200EA94+0x28` 的已确认
手动 marker 包括 `勧告=3`、`捕虏=5`、`要請=6`。手动外交分派器在写入
该 marker 前调用 `0x08095880` 和 `0x0809FE40`；当前 reset helper 已复刻
`0x0200EA94+0x04/+0x06/+0x08 = 0xFFFF`、payload/cap 字段清零、以及
`+0x1D/+0x1E = 0xFF` 的初始 scratch 形状。進物 command 已新增
`gba_present_native_negotiation_packet_0809dccc`：显式 staging command marker
`2`、target force/head-city、selected officer，并通过 `0x0809FCF0` 对 gift code
`0..8` 的独立可用性扫描确认 selected item；`0x0200E278` 是四条特殊势力/异民族
`0x18`-byte 记录，不是礼物持有者表。随后依次运行已解码的
`0x080A0C98`、`0x080A140C` 与 `0x0809DCCC`；`0x0809E63C`
present apply core 已可在显式 scratch 下执行同一 prep/result 序列，成功时按
`payload=0x080A0F84(branch, threshold, 0)`、
`delta=(0x08070FB0(payload)>>2)+0x08071500(4)+2` 后调用 `0x08060BB4`
写回关系，失败时仅保留
`0x0809B820` text presenter 为 UI 边界；`cmd_gba_present` 默认成功/失败
判定已使用 native packet，完整手动 `0x0809E6D4` 目标势力 selector UI
仍保留为独立边界。捕虏 command 已新增
`gba_prisoner_native_negotiation_packet_0809dccc`：显式 staging command marker
`5`、`0x0200EA94+0x04/+0x06/+0x0A`、`0x0201069C+0/+1/+6`，再依次运行
已解码的 `0x080A0C98`、`0x080A140C` 与 `0x0809DCCC`；审计确认
`0x0809EDC0` 在 `0x0809F14A` 调 `0x0809DA84`、在 `0x0809F17A` 调
`0x0809DCCC`，`cmd_gba_prisoner_return` 默认成功/失败判定已使用该 packet。
勧告 command 已新增 `gba_recommend_native_negotiation_packet_0809dccc`：
记录显式 `0x080A0C08` envoy selector 结果并写入 `0x0200EA94+0x08`，
按 ROM 顺序执行 `0x0809C488(0)` prompt-result check 和 `0x0809DCCC(1)`；
`cmd_gba_recommend_surrender` 默认成功/失败判定已使用该 packet，`0x0801EFE4`
presenter 与完整 target/envoy UI staging 仍保留为显式边界。
手动要請的 `0x0809F36C` 目标城 builder 已固定为
只扫描 `0x0200E278 record+0x0C` 的九个 city-id byte，遇到 `0xFF` 或无合格城市
即返回空，不再扩展为全地图候选。`cmd_gba_request_tribe_invasion` 的直接调用也会拒绝
不在该候选表内的目标城。要請 command 已新增
`gba_request_native_negotiation_packet_0809dccc`：显式 staging command marker
`6`、special-force slot、目标城、目标城所有者、selected officer，以及
`0x0201069C+0/+1` force byte，再依次运行已解码的 `0x080A0C98`、
`0x080A140C` 与 `0x0809DCCC`。由于要請目标是 special-force slot，结果路径进入
`0x0809CB98`；`cmd_gba_request_tribe_invasion` 需要显式
`0x0809CA70/0x080A02C0` native UI 返回值、脚本化 selector-runner 输入或显式测试 override，不再回退到旧的
高层评分模型。`cmd_gba_present`、`cmd_gba_prisoner_return`、
`cmd_gba_recommend_surrender` 与 `cmd_gba_request_tribe_invasion` 都可接收
显式 `rng_obj` 作为 ROM RNG 输入；未提供时才使用模块级 ROM RNG，不引入兼容随机
回退。
`0x0809CB98` special-force
结果码分支的 ROM 可见控制流也已可执行：它通过 `0x0809CA70` 菜单 wrapper
准备菜单 surface，其中 `0x080D078C` 和 `0x080D0F4C` 已闭合为 packet
`+0x08/+0x12` low-u16 字段写入，再进入已解码的 `0x080C6478` selector
wrapper，可消费显式 `0x080C609C` runner 返回，也可执行 `0x080C609C`
scripted-input runner；`0x0806C8A4` 已闭合为固定调用
`0x080015B0(0x0F, 0x01)` 的 scene-copy wrapper；`0x080015B0` 已闭合为
low-u16 参数 staging 后调用已解码并可执行的 `0x08002BAC` descriptor
scratch clear；`0x08004944` 已闭合为固定调用 `0x08002BAC(0, 0x80)` 的
128-record descriptor scratch reset；`0x0800495C` 已闭合为 display reset
链，执行 VRAM/palette fixed-source DMA 清零、palette[0] 写 `0x7FFF`、
`0x0800474C`/`0x080048CC` display cache clears；`0x08000360` 已闭合为
读取 `0x04000006` 的 VCOUNT u16 getter；`0x080004AC`/`0x080004C8` 已闭合为
把 Thumb pointer `0x080001D1` 写入 `0x02000840/0x02000844` 的 startup
callback-slot setters；`0x0800046C`/`0x0800048C` 已闭合为对同两格的通用
r0 word-store wrappers，并接入 `0x0809CA70` 与 `0x080A01A0` 菜单 setup traces；
selector-packet
writer/accessor surface 已包含 `0x080D0850/0x080D0868` 经 `0x080D0888` 的
packet/pair pointer touch、`0x080D17C8` 对 packet `+0x0C/+0x10` 的 word
写入，以及 `0x080D17F0/0x080D1804/0x080D1818/0x080D182C/0x080D1840`
的 raw halfword/copy 读取，`0x080010CC -> 0x08002104` 已闭合为
`0x0200DCE0/DCE4/DCE8/DCDC` input-cache repeat gate；`0x08005234`
已闭合为从 `KEYINPUT` `0x04000130` 写入 `0x0200DCE0` current input 和
`0x0200DCE2` new-edge input 的 controller sampler；`0x080051F0`
已闭合为 DMA0 restore：读取 `0x0200DCA4/+0x04/+0x08` 的
source/dest/control word，只有 control bit31 置位时才写
`0x040000B0/B4/B8`；`0x080049E8` 已闭合为 display IO sync：从
`0x0200DC54..0x0200DCA2` 读取显示缓存，`0x0200DC54 != 0` 时
`DISPCNT = 0x0200DC56 & 0x80FF`、否则直接写 `0x0200DC56`，并把
`0x0200DF28/+2` 作为 BG offset 的 x/y 偏移写入 `0x04000010..1E`；
`0x080051C0`/`0x080051D8` 已闭合为 `0x080052B8` 使用的固定 display
sync call-sequence wrapper：前者依次调用 `0x08004EE4`/`0x08005058`，后者
依次调用 `0x08004C04`/`0x08004D90`；这四个下层 display materializer
也已闭合为显式 raw-state 执行路径：`0x08004C04`/`0x08004D90` 扫描
active bit 并写 DMA0/DMA3 register trace，`0x08004EE4`/`0x08005058`
推进 active counter/bit 并对 `0x0200D854` descriptor scratch 执行 XOR 写回；
`0x08001128`/`0x08001154`
与 `0x080021C8`/`0x08002234` 已闭合为 work halfword slot 读写器，slot 0
映射 `0x0200DC56`，slot 1..4 映射 `0x0200DC58 + 2 * (slot - 1)`；
`0x0800117C`/`0x08002288` 已闭合为 signed-delta work 字段写入器：
delta 为 0 清 `0x0200DC9E/DCA2`，delta 为正写 `base|0x80` 与 magnitude，
delta 为负写 `base|0xC0` 与 `-delta`；`0x080011EC`/`0x08002344` 已闭合为
slot 0 bitfield 更新器，公式为 `(slot0 & 0xE0FF) | ((value << 8) & 0xFFFF)`，
且 `0x080011EC` 的第二参数只暂存、不参与下层调用；`0x08001214`/`0x08002388`
已闭合为 pair table 写入器，在 `0x0200DC60 + index * 4` 写两个 signed halfword；
`0x0800124C`/`0x080023F4` 已闭合为对应读取器，从同一 pair table 读取两个
halfword 并写入传入的两个目标指针；`0x08001274` 已闭合为五个 low-u16
实参的本地栈 packet staging helper，无全局写入；`0x080012A4`/`0x08002484`
已闭合为 word-pair table 写入器，`0x080012A4` 固定调用 `0x08002484(2, ...)`
并忽略第五参数，`0x08002484` 写入地址为 `0x0200DC70 + (index - 2) * 0x10`；
`0x080012EC`/`0x080024F8` 已闭合为同一 record 的 shifted-word 写入器，
在偏移 `+8/+12` 写入 signed halfword 左移 8 位后的 32-bit 值；
随后执行 command-7 金粮检查、result-2
`0x080A02C0` selector-check、result-3 `0x0809C770` 消息路径和 result-4
报告循环。`0x0809CA70` 的菜单 setup/分支控制流已审计。要請 wrapper staging 已新增
`gba_request_manual_wrapper_staging_0809f590`：按 ROM 顺序扫描 `0x0200E278`
四条 record、执行 `0x080AFB44 -> 0x080C4FB4` 异民族 selector wrapper，并通过已解码
`0x080C4C14` list/index core 执行 `0x080C3834` list-runner wrapper，再经
`0x080C6478` 和 scripted `0x080C609C` input runner、运行 `0x0809F36C` 构造 `0x020109CA`
目标城 buffer、消费最终 `0x0801BBBC` 目标城 selector 返回或执行 decoded
`0x0801BBBC -> 0x080C6478` selector wrapper，将 selector result 先经
`0x081E1EF0` 表转成 1-based city byte，再减一并验证该 city id 是否存在于
`0x020109CA` buffer；`0x0801B394` 已按 `0x081E1EF0` 低字节表闭合为 city byte 到
selector index 的查找，`0x0801B415` callback 已闭合 accept、边界移动复位和
table-driven 清除/绘制分支，redraw 会执行 `0x080015DC -> 0x08002C3C`
render-rect wrapper，显式 render-core raw 输入可经直接 callback 与
`0x080C609C` callback dispatch 下传，空格子分支可物化 render rectangle 并清除
render side-effect pending；显式 city-label draw raw 输入同样可经直接
`0x0801B415` 和 `0x080C609C` callback dispatch 下传，因此完整 selector path
可以物化 label-draw 前段的 local frame、label work 与 tile-work buffers；
传给 `0x08021D08` 的显式 render-core target/source raw 也会闭合该 label draw
末尾 `0x080015DC -> 0x08002C3C` render-rect pending；
逐行显式 `0x08021C84` 输入会物化 label-tile helper 调用、回写共享
`0x02031800` label-work raw，并可和显式 `0x080013C8` VRAM/source raw 一起清除
`0x08021D08` 自身的 aggregate side-effect pending；
城市标签绘制会先执行 `0x080AA960(city)` 指针 helper，再进入 `0x08021D08`
label-draw call-plan；该 call-plan 暴露
`0x08021D08..0x08022250` 的 BL 序列，并在显式提供 local-frame/text/tile-work
raw 时执行已解码标签布局路径：`0x0802179C(1)` 写 `0x0200EFAA` 半字，
`0x0806AB70(frame+0x14, text)` 复制 NUL 终止标签文本，
`0x0806ACEC(frame+0x7C, text)` 计算行数和最大宽度，
`0x0806AC84(width, 0x16)` 把 capped width 写入 `frame+0x7A`，
`0x08001024(0x02030000, 0, 0x3000)` 清空 tile work buffer；随后计算
`frame+0x0C = 0x02031800 + (((3 - line_count) * 3) << 8)`，显式提供
source/destination raw 时执行首个
`0x08000ECC(0x0827F7E8, frame+0x0C, 0x20)` frame-tile copy，再把
`frame+0x0C` 推进 `0x20` 并清 `frame+0x7E`，接着 `0x08021DCA`
按 `min(max_width, 0x16)` 次把 `0x0827F808` 复制到 top-repeat tile slots，
`0x08021DF6` 复制 top-right tile source `0x0827F828`，再按
`(0x16 - min(max_width, 0x16)) << 5` 推进 `frame+0x0C` 并清
`frame+0x80`；随后用 `0x0827F848/0x0827F868/0x0827F888` 绘制
`line_count * 2` 个 middle rows，用
`0x0827F8A8/0x0827F8C8/0x0827F8E8` 绘制 bottom row，再按 `arg3`
选择 `0x0827F908` 或 `0x0827F928` marker。文本会被逐行切到
`frame+0x14` 的 NUL 终止暂存串，并以 descriptor `0x081E2E28`、
`x=1`、`y=((line_index * 2) - (line_count - 3) + 1) & 0xffff` 调用
`0x08021C84`；该 descriptor 指向 `0x02031800` 且 stride 为 `24`，
因此显式逐行 helper 输入会在最终 staging 前把 bitblit 结果写回 label-work。
最终 staging 会把 `0x02031800` 中 striped rows 的两组
`6 x 4`、每块 `0x80` 字节复制到 `0x02030000`，调用
`0x080013C8(4, stack_arg0 == 0 ? 0 : 0x280, 0xC0, 0x02030000)`，
必要时改写 `frame+0`，再进入
`0x080015DC(stack_arg0*12+0x38, x*8, y*8, 6, 2,
0x081F76C4+stack_arg0*24, 0x80000000)`。该路径的 ROM literal 锚定
label work 指针 `0x02031800`、tile work 指针 `0x02030000`、tile sources
`0x0827F7E8..0x0827F928`、text descriptor `0x081E2E28` 和 render table
`0x081F76C4`。其嵌套 `0x08021C84`
label-tile helper call-plan 暴露 `0x080B4FB8 -> 0x080B3578`
输出 buffer 格式化 wrapper，显式提供 frame/output 状态时可执行 text-object
`+0x20` buffer 指针生命周期，并把本地格式化字符串 `frame+0x08` 传给
`0x080219E0`。`0x080219E0` buffer-width helper call-plan 在提供
`0x0200EFA8` count 和 shared raw memory 时执行两次
`0x0806AFDC` overlap-safe halfword memmove；同族 `0x08021B7C/0x08021C00`
包装函数走 `0x08021910` 路径：对 `frame+0x08` 运行 setup/parse，然后循环
`count << 3` 字节，把每个 source byte 展开为
`dest[i] |= source[i] >> 4; dest[i+8] = source[i] << 4`。这些包装函数的
tile row offset 公式是 `((arg2 * *(u16 *)(arg0+4)) + arg1) << 5`。
`0x0802175C` 文本 setup helper
执行 `0x0806AC00(text_ptr)`，把长度写入 `0x0200EFA8`，并在提供显式 raw buffer
时通过 `0x080010A0(..., 0, 0x84)` 依次清空 `0x0200ED98` 和 `0x0200EEA0`。
`0x080217BC` parse helper 已执行 ROM label glyph 展开：ASCII/control byte
使用 `0x081E2A28` 的 16-byte glyph，越界 byte 映射为空格；首字节
`0x80..0x9F` 与下一 byte 组合后经 `0x080B20EC` 查 `0x081E5EAC`
32-byte 主字库；两半 glyph 通过 `0x08000ECC` 写入 `0x0200EB98` 与
`0x0200EC98`；无效高字节 `0xA0..0xFF` 保留 ROM `0x080217F6` 自旋陷阱。
`0x08021A38` label-tile bitblit helper 已可执行：显式提供 tile descriptor、
label buffers、`0x0200EFA8/0x0200EFAA` 和 tile 目标 raw 时，它按
`(count + 1) << 3` 字节循环读取 `0x0200ED98/0x0200EEA0`，从 `0x80`
向下测试位，用左移的 `0x0F` mask 清位，再 OR 左移的 `0x0200EFAA`
pattern，最后写回两路目标 tile-row word。底层 `0x08002C3C` render core 在显式
提供 `0x0200D854` 目标 raw 与 source halfword raw 时可执行；否则该 raw
materialization 仍保持显式边界。底层 frame 副作用仍显式保留。
空格子清标签会执行 `0x0802225C -> 0x080015B0(scene, 0x0C)`；
执行相邻
`0x0801BBA8 -> 0x080015B0(0x54, 0x2B)` target-selector close wrapper，并写入
`0x0200EA94+0x01/+0x02/+0x03`；`0x080C3978` list-runner callback 的 event `0`
setup-return、event `1` accept/no-op 和 movement/page 分支已通过 `0x080C609C`
decoded callback 执行，并写回 pending row 与 page-offset 字段；`0x080C33C8`
redraw helper 已审计 BL 目标序列、字面量和 page metric 公式；仍开放的是更底层
text-object、VRAM、presenter/frame 副作用集成，而不是旧评分替代；
進物、捕虏、勧告、要請命令均已切换到显式 native packet 的结果判定、显式 native UI
返回值或脚本化 selector-runner 输入边界；其中進物还额外闭合了 `0x0809E6D4` 对 `0x020109F6`
selector buffer 的非 UI 扫描：对四条 `0x0200E278` 记录读取 `record+0x06`，
非零时写入 record-local 目标值 `0x15..0x18`，随后追加 `0xFF` terminator，并按
`0x0809FCF0(code, 1, current_city)` 扫描 code `0..8` 到首个可用项；
`0x08062344` 目标君主所在城以及尾调 `0x0809E63C` 的 ROM 调用形状也已固定；
目标势力选择调用已解码为 `0x080AFB44(0x020109F6, 0, 0x0201059C)`，可沿
`0x080C4FB4 -> 0x080C4C14 -> 0x080C3834 -> 0x080C6478 -> 0x080C609C`
消费脚本化 `0x080010CC` 输入；`0x0809E82C` 已覆盖显式 `0x080AFB44`
返回或下层 selector 输入下的 cancel 返回 `0`、非候选 guard，以及选中目标时写
`0x0200EA94+1`、写 `0x08062344(target)` 到 `+0` 并进入 `0x0809E63C`
的路径；更大的 render/frame UI 副作用仍保持显式边界。
`0x0809C488(0)` result-check 已闭合为可执行路径：
读取 `0x0200EA94+0x1D/+0x20/+0x26/+0x28`、`0x0200EA94+0x08` 和
`0x0201069C`，返回码仅 `0`、`5`、`0xFF`，precheck 依赖已闭合到
`0x080A095C` mode-3 helper。`0x0809C860(mode)` 普通势力结果码生成器已闭合：
读取 `0x0201069C/+1` 与 `0x0200EA94+0x28`，按
`0x08062BE8/0x080CBFB0/0x08071468` 的关系商数随机门、`0x0809BEE8`、
`0x0809BB38`、`0x0809C08C` 的 precheck 链，以及 result code `2` 的
`0x080A140C(mode+1, 1)` retry gate 生成结果；可选消息路径保留
`0x0809C770` 的 RNG 消耗和 `0x081E1DF4` 8x6 text-id 表；实际 optional-message
packet 会清掉 selector pending，并附带已解码的 `0x080B5BAC`
text-presenter BL/literal call plan；共享 text-object tile-span helper
`0x080B29A8 -> 0x080B3C2C` 已可在显式 text-object raw 与 `0x0201CE6E`
halfword 下执行，按 `dest + start*4`、`dest + start*4`、
`dest + end*4 + 1` 写入 `+0/+2/+4` 三个 tile halfword；更大的
presenter frame/UI 副作用仍为 native pending。共享 text-presenter trace
把 decoded control flow、text-object materialization、frame side-effect 三类
pending 拆成独立 aggregate，并用它们计算 `native_text_presenter_pending`。
共享 text-presenter surface 已把 `0x080B510C` 闭合为
`0x020220B0 -> 0x080C8CDC` choice-refresh wrapper，并在调用方提供显式
packet raw 与 `0x02022640` 时执行 lower presenter；在显式 BG
mode/control、VRAM raw 与两段 source-buffer raw 都提供时，`0x080C8CDC`
会继续执行两次 `0x08001528` VRAM-to-source tilemap transfer，并返回
materialized 的 `0x02022648` 与 `0x02022E48` source-buffer mirror。
`0x080B54D8` 已闭合为 `u16(0x53 + 15*u32(2-index))` scene-copy selector，
调用 `0x080015B0(arg0, 0x0F)`；`0x080015B0` 已闭合为 low-u16 参数
staging 后调用已解码并可执行的 `0x08002BAC` descriptor scratch clear。
`0x08070A30` 已闭合为 display-prep helper：`slot <= 3` 时通过
`0x08002234(slot)` 读取 work slot，`mode == 1` 时设置 bit `0x0080`，
否则清除此 bit，再通过 `0x080021C8(slot, value)` 写回；`slot > 3` 直接
返回。调用方提供显式 work-slot state 时，该 helper 可执行物化。
`0x080B5130` 已闭合为 diplomacy asset refresh 控制流：提供显式 work-slot
state 时先执行 `0x08070A30(2, 1)` display-prep subcall，再按
`mode_u16 == 2` 分支读取 `0x08281F98` 指针表。默认分支取 tile source
`0x082B4DBC`、tilemap source
`0x082BA6FC`、palette source `0x08281B98/0x08281BD8`；mode 2 分支取
`0x082BABAC`、`0x082C04EC`、`0x08281C98/0x08281CD8`。两条分支都按 ROM
公式 `unit_count = u16(((tilemap_source - tile_source) + 0x3F if negative
else delta) >> 6)` 得到 `0x0165`，随后调用
`0x08002698(2, 0x40, unit_count, 1, tile_source)`、
`0x080014C4(2, 0, 0, 0, 0x1E, 0x14, tilemap_source)`、
`0x08001368(0x60, 0x20, palette_a)` 与
`0x08001368(0xA0, 0x60, palette_b)`；提供显式 BG、VRAM、palette raw
state 时会清掉 DMA 与 asset refresh aggregate pending，缺 raw state 时保留
lower transfer boundary。
`0x080B52C8` 已闭合为 diplomacy text BG-frame helper：先读取显式
`0x020220A8 + selector*2`，值为 `0xFFFF` 时直接返回；否则计算
`local_0x28=u16((selector+3)<<12)`、`local_0x24=u16(selector*30)`、
`local_0x26=u16(0x54+15*(2-selector))`、
`local_0x32=u16(local_0x24+local_0x28+0x0800)`，再从 `0x081F918C`
取 selector 坐标。它调用 `0x080013C8(4, 0x340, 0x40, 0x0827EC38)`，
随后一次 `0x08001630(local_0x26-1, coord_x-8, coord_y-8, 0x0B40,
0xC0000000)`，并循环 `i=0..5` 执行
`0x08001630(local_0x26+2*i, coord_x, coord_y, local_0x32+5*i,
0x40004000)` 与 `0x08001630(local_0x26+2*i+1, coord_x+0x20,
coord_y, local_0x32+5*i+4, 0)`；提供显式 tile-source、BG、VRAM raw state
时会清掉 lower DMA pending，缺 raw state 时保留 lower transfer boundary。
`0x080B521C` 已闭合为三项 profile
tile/palette loader：从显式 halfword list 最多扫描 3 项，遇 `0xFFFF`
停止；每项先调用 `0x080082AC(officer_id)` 得 profile value，再经
`0x0806FA08(profile)` 比较/写回 cache halfword `0x0201059A`，cache miss
时执行 `0x0806F9A4(profile)`：先经 `0x0806F8EC` 在 `0x08219DDC`
face-code 表中二分得到 face index，再从 `0x08280CC8` 读取资源指针，
通过 `0x08000ECC` 把 `0x3E0` 字节复制到 `0x020101BA`；随后调用
`0x080013C8(4, u16(i*30), 0x1E, 0x020101DA)` 和
`0x08001368(u16(0x130+i*16), 0x10, 0x020101BA)`。`0x0806CC2C`
已闭合为读取显式 signed `0x02010DA6`：零值直接清零返回，非零时
`i=0..0x10` 共 17 次调用 `0x0800117C(delta)` 与 `0x08001950(2)`，
最后写 `0x02010DA6=0`。`0x0806B6FC` 已闭合为读取显式 signed
`0x02010DA4`，非零取 tile dest `0x180`，零值取 `0`，然后调用
`0x080013C8(1, dest, 0x19, *(u32*)0x0827F438)`。`0x080B58B4`
按 ROM 顺序执行 `0x0806CC2C`、`0x080B54D8(0/1/2)`、`0x0806B6FC`，
其入口 `r0` 只保存不使用。`0x080B5738` 已闭合为 special-result packet
stage：显式 packet raw 先把 `+0/+2/+4` 设为 `0xFFFF`，`+6` 写 selector；
从 `0x0200EA94+0x08` 取 selected officer 写 `+0`，从显式 ROM stack byte
走 `0x08061D44` 决定是否读取 city runtime；普通分支先取
`0x080A8434(city)`，若为 `0xFFFF` 再取 `0x080A83E4(city)`，写 packet `+4`。
随后 `0x08006F48(selected)` 与 `0x08061604(owner force)` 决定 packet `+2`：
status gate 非零时用 `0x080ABD14(city)`，否则用 `0x080609B0(local force)`。
最后把 packet `+0/+2/+4` 写入 `0x020220A8` 三项，调用 `0x080B521C`，
并可在显式提供 presenter helper 结果时附带已解码的 `0x080B550C(packet)`
text-presenter call plan：它先执行 `0x080B5130(packet+6)` 资产刷新，经
`0x08006F48` 读取 packet owner force，根据 `0x0200EA94+0x28` marker
选择 `0x080FCB9C..0x080FCBF4` 与 `0x081F9198` 中的 ROM 文本模板，
再执行 `0x080B52C8(1/0)`，先通过 `0x080B3B64` 处理首段文本，再通过
`0x08061CCC`、`0x08009040`、`0x08008034`、`0x080B3B38` 生成 force/actor
文本尾部；`0x08061CCC(force)`
已按 ROM 闭合为 `force == 0xFF ? 0xFFFF : 0x080609B0(force)`，
再调用 `0x08008034(valid officer)`，在提供 state 或显式
valid-word/runtime-A raw 时可执行；`0x080AA960(city)` 已闭合为 city id
`0..0x2A` 时调用 `0x080A81C0(city)` 并返回
`0x0821C724 + city*0x20`，否则返回 `0x081E1B10`；`0x08009040(officer)`
已闭合为 `0x08009000(officer) == officer`。`0x08009000` 先经
`0x08006F48` 取 owner force，再由 `0x080609B0` 读取 force raw `+0x00`
首将；它不是 linked-root 判定。三段 body SHA-256 为
`d3e4ae0739f934c14a315ad16b44daa7c4730356729100d0a6efba06a6d41be5`、
`ba53189551be0a97f6a949830fdd480f155ffb0bf356ad2a7e0c0106e6cbe4be`、
`ca5f8d94cbf2e51cd767c12a1789dbe1c6009fe00585772d623fa4c7231fa9d7`；
在提供 state 或显式 `0x08009000` 结果时返回 1/0；`0x080B29A8` tile-span、`0x080B25F0` config、
`0x080B2568` cursor、`0x080B2A60` clear、`0x080B2AC0` flush 已在该
presenter 内接入，显式提供 `0x0201CE48` text-object raw 与 `0x02022078`
transfer flag 时会执行并写回 raw state；首段文本的 `0x080B3B64` cursor
设置与参数转发也会在显式 text-object raw 下执行；force/actor 段的
`0x080B3B38` call row 会从 call-site 指令记录 ROM 已证明的 r1 tail prefix，
并拒绝与该 prefix 冲突的显式 tail，r2/r3 tail words 仍按 call-site 显式
提供；`0x080B3B38`/`0x080B3B64`/`0x080B3ACC`/`0x080B3AF4` 可在提供显式
format c-string raw 时进入已解码的 `0x080B3578` format-core dispatch，也仍支持
显式 core result 输入；缺 writer descriptor/control/text raw 的 callback/render
materialization、缺 raw buffer 的 transfer materialization、未显式提供的其他 helper 结果及更底层
frame/raw graphics 副作用仍是 native 边界。共享
text-presenter call plan 还会在显式提供 `0x02013500` scale byte、
`0x080010CC` input results 或 input-cache states、以及 `0x08071500(1)`
results 时，为三个 `arg=3` 等待调用附带可执行的
`0x0807F768 -> 0x0807F6FC` timing trace；缺少这些值时，只有该 timing
子调用保持显式 pending，presenter frame/UI 副作用仍为 native pending。
`0x08070F34` 已闭合为无下层 BL 的 post-apply return-address trampoline；
`0x080C6994` 已闭合为 scene-mode tail config，并在 frame-apply status 输出
显式时接入 trace：调用两次 `0x080D0888`，把两个 signed coordinate pair
规范成 min/max，再通过两次 `0x080D0E68` 写回 8-byte rect。共享
officer display-name pointer helper `0x08008034` 已可执行：id `0` 或 `>400`
返回 `0x081E1B10`；有效 id 调用 `0x08006728`，后者读取 runtime-A `+0x12`
并选择 static name table `0x082095C0 + id*0x24`、runtime name table
`0x0201597C + id*0x24`，或在 selector 超过 `0x023A` 时返回 static table
base `0x082095C0`。centered officer-name buffer helper `0x08008070` 也已
可执行：除 officer argument 为 `0xFFFF` 的 invalid-name path 外，它复用
`0x08006728` 取得 source pointer，并把显式 source c-string 居中写入
`0x0200DF38` 后返回该 buffer pointer。
`0x08004944` 已闭合为固定 `0x08002BAC(0, 0x80)` 全量 scratch reset；
`0x0800495C` 已闭合为包含 `0x0800474C`/`0x080048CC` cache clear、
VRAM/palette DMA clear 与 palette[0] `0x7FFF` 写入的 display reset；
`0x08000360` 已闭合为 VCOUNT u16 getter；`0x08000380`
已闭合为写 `0x0200084C` 的 startup mode switch，并保留固定 lower-call plan；
`0x080004AC`/`0x080004C8`
已闭合为 startup callback-slot setters；`0x0800046C`/`0x0800048C`
已闭合为 startup callback-slot generic stores；
`0x080004E4`/`0x08000564` 已闭合为 startup work-pointer helpers，公式为
`base + (u16(index) << 12) + u16(offset)`，base 分别为 `0x02000850` 与
`0x0200B850`；`0x0800051C`/`0x08000540` 与
`0x0800059C`/`0x080005C0` 已闭合为固定 wrapper；
`0x080005E4` 已闭合为下层 `0x080CB280` block-read staging wrapper；
`0x08000660`/`0x080006D8` 已闭合为读取后比较 `0x081E1718`
`SAN_AGB` 前 7 字节的 signature checks；`0x08000750`/`0x080007C8`
已闭合为 A/B 区间 byte-sum checksum；`0x08000794`/`0x0800080C`
在提供显式 raw memory 时写入 checksum，并经已闭合的 `0x08000ECC`
byte/DMA3 copy helper 复制 8 字节 signature；写回 trace 会附带实际
`signature_copy_trace`；`0x08000ECC` 在 count/source/dest 任一为奇数时执行
byte loop，否则转调已闭合的 `0x08001FA0` DMA3 halfword-copy setup；
`0x08000610` 已闭合为 `0x080CBB3C`/`0x080CB32C` 两段 lower return
驱动的 storage-status wrapper；`0x080CBB3C` 已按 ROM 全局 `BX r3`
间接调用 thunk 建模，入口 halfword `0x4718`、NOP `0x46C0`、无下层 BL、
22 个直接 BL caller，startup storage check 只是其中 `0x0800062A` 调用点；
`0x08000840` 已闭合为固定
`0x080005E4(0, 0, dest, 0x10)` header-read wrapper；
`0x0800085C`/`0x08000904` 已闭合为 A/B startup block verification wrappers，
在提供 signature raw、checksum-region raw 与 stored checksum word 时执行返回码：
signature 失败返回 `1`，checksum 不一致返回 `2`，成功返回 `0`；
`0x080009B4`/`0x08000A68` 已闭合为 A/B startup block writeback wrappers，
先执行 checksum/signature 写回，再对每页调用 `0x08000610`，每页最多重试
5 次；全部写回成功返回 `1`，重试耗尽返回 `0`；
`0x08000B20`/`0x08000B38`/`0x08000CB8`/`0x08000CD4`
已闭合为 startup state helpers：低 u16 参数 staging、`0x0200D850/D851/D852`
初始化、`0x0200D851` 读取，以及固定返回 `1`；
`0x08000DB0`/`0x08000DDC`/`0x08000DFC` 也已闭合为
`0x0200D852` next-state transition helpers：in-range pending byte flush/reset、
显式 reset wrapper，以及 in-range set/activate wrapper；
`0x080B5084`
已闭合为 selector-index window-pair helper，经 `0x080D0E68` 对 index `0`
写入 `(0, 9)`，否则写入 `(6, 3)`；`0x080B50C4` 已闭合为
`0x020220B0 -> 0x080C8B64(packet, pair, 0x18, stack 0x06)` window-setup wrapper；
调用方提供显式 `0x020220B0`、`0x02022640` 和 `0x02022648` 状态时会执行下层
`0x080C8B64`，否则保留该下层调用为显式状态边界。下层 `0x080C7850` two-pair packet initializer 已通过
`0x080D0888/0x080D0E68` 执行；`0x080C8B64` 在调用方提供显式全局状态时已执行
ROM 的 zero-area、capacity、packet 写入、`0x02022640/0x02022648` 更新与
`0x08001528` tilemap-copy staging 分支；`0x080C8CA8` 也已闭合为读取四个
u16 extent packet 后转调 `0x080C8B64` 的 wrapper，并保留 ROM 的 s16 返回归一；
当两次 `0x08001528` 均由显式 BG/VRAM/source raw buffers 物化时，
`0x080C8B64` 的 aggregate tilemap-transfer pending 同步关闭；实际 BG/VRAM
raw transfer 仍受既有 tilemap-copy raw 输入边界约束。`0x0809CB98`
special-force 结果码分支的控制流已审计并接入 `0x0809CE94`，`0x0809CA70`
choice helper 也执行菜单 setup：显式提供 packet raw 时，`0x080C5E80`
会按 ROM 布局写出 `0x14` 字节 selector/menu packet；随后经 `0x080C6478`
委托显式 `0x080C609C` 返回或 scripted-input runner；`0x080C609C` 的
`0x080C5FD0` setup dependency 已闭合为 ROM 六 halfword selector callback-packet
初始化 helper，唯一直接 BL caller 为 `0x080C6110`，且无下层 BL；`0x080CBB34`
已按 ROM 全局 `BX r1` 间接调用 thunk 建模，入口 halfword `0x4708`、NOP
`0x46C0`、无下层 BL、29 个直接 BL caller，`0x080C609C` 的
`0x080C611A/0x080C62C6/0x080C6426` 只是其中三个 selector callback
dispatch 调用点；selector trace 会记录 `thunk_trace_080cbb34`，已解码
callback 会关闭 callback pending，仅外部提供 callback result 时仍标记回调体
pending；相邻 `0x080CBB40` 已按 ROM 全局 `BX r4` 间接调用 thunk 建模，
入口 halfword `0x4720`、NOP `0x46C0`、无下层 BL、20 个直接 BL caller，
callback 目标仍由各调用点显式提供；表头 `0x080CBB30` 已按 `BX r0`
建模，16 个直接 BL caller，入口 halfword `0x4700`、NOP `0x46C0`；
`0x080CBB44`/`0x080CBB48`/`0x080CBB4C`
也已分别按 `BX r5`/`BX r6`/`BX r7` 间接调用 thunk 建模，直接 caller
数量为 6/1/1，均无下层 BL，callback 目标保持显式边界；表尾
`0x080CBB50..0x080CBB68` 已按 `BX r8..r14` 零 caller thunk 表项建模并审计半字与无下层 BL；`0x080CFD14` 已按 ROM 本地 byte-copy helper
执行，调用方提供显式 local stack raw 时，`0x080C6478` 会物化
`r7+0x24 -> r7+0x04` 的 `0x14` 字节 packet copy，并保留 ROM 的 16-byte
块、4-byte 块、尾部 byte copy 顺序；其中 special-choice callback `0x0809CA04`
/ pointer `0x0809CA05` 已解码为写本地 `0x0146`、调用
`0x080D0850(local+0x24)`、A 键直接返回、非 A 事件按 selector state 计算
坐标并执行 `0x0806C86C -> 0x08001630 -> 0x08002E18` BG descriptor
materialize，使用 ROM tile attr `0x081F7230 = 0x25D0` 与 flags
`0x80004000`；通用 selector redraw callback `0x0806C8B8` / pointer
`0x0806C8B9` 也已接入同一 runner，它在 ROM 中仅通过 callback pointer 引用，
非 A 事件执行同一 `0x0806C86C` redraw 路径；菜单 setup 通过已解码的
`0x0806C8A4` 固定
scene-copy wrapper 执行 `0x080015B0(0x0F, 0x01) -> 0x08002BAC`
descriptor scratch clear；下层 `0x0806B1E0` halfword sequence helper 已按
ROM 的 decrement-before-write 计数循环实现，并审计十个直接 caller；下层
`0x0806B244` halfword rectangle stream-copy helper 也已实现为无下层 BL 的
32-halfword 行宽矩形复制，并审计四个直接 caller；固定 tile-source
矩形复制 helper `0x0806B320` 也已闭合为无下层 BL 的
`0x0201D572 + y * 0x40 + x * 2` 写入，并审计两个直接 caller；这些只是
UI/tilemap 下层依赖；反向 byte-copy helper `0x08000F6C` 与 memmove wrapper
`0x0806AF2C` 也已闭合，前者在 odd/alignment 分支执行 ROM 反向 byte loop、
aligned 分支转调 `0x08001FFC`，后者按 `source > dest` 选择 `0x08000ECC`
否则选择 `0x08000F6C`；它们关闭 `0x0806B3FC` 的下层 copy 依赖，
`0x0806B3FC` tile/font transfer 入口在显式 raw state 齐全时可执行：它解码
`0x0806B3FC..0x0806B6FC` halfword triplet 循环，读取 `0x08246C98` 与
`0x02011120`，执行 `0x08000ECC -> 0x0806B1E0 -> 0x0806B320` 循环体，并覆盖
low tile-load、`0x0100..0x02FF` transfer-buffer copy、remaining tile-load 三个
ROM tail 分支；未提供显式 raw buffers 的静态 surface 仍保持 data-table
materialization pending，`0x0806C908` upper menu/tilemap setup 已有
`0x0806C908..0x0806CB34` ROM boundary surface，覆盖六个 lower BL、相关
`0x02010DA8`/`0x02010DA4`/`0x081F7234`/`0x08246C08`/`0x0201CE72`
literal 和直接 caller 集；显式提供 tile-attr table、pointer table、tile asset
bytes、`0x0201CE72` shadow buffer、BG control/mode 和 VRAM raw state 时，
`gba_menu_tilemap_setup_0806c908` 会执行 sentinel 分支、tile load、初始
VRAM-to-source tilemap copy、`floor(entry[4]/3)` 个 3x2 patch 循环和最终
source-to-VRAM tilemap copy；未提供这些 raw buffers 的静态 surface 仍保持
raw VRAM/menu-state pending；
通过显式 `0x080010CC` 输入或输入缓存实际执行的
scripted runner 会清掉 `native_input_state_pending`，并经 `0x080C6478`
传播到 `0x0809CA70`，未提供原生帧/输入状态的静态 surface 仍保持 pending；
`0x0809CB98` 在提供显式 choice result 或脚本化 `0x080C609C`
selector-runner 输入时，实际执行包会清掉 native choice/UI 与
special-result-code pending 标记，并由 `0x0809CE94` 传播到 helper 执行的
special 分支；command-7 result-4
报告循环会在 `0x0809CDA4` call site 附带已解码的 `0x080B5D5C`
text-setup BL/literal call plan；显式提供 text-object、`0x0200EA94`、
transfer flag/buffers、BG state、VRAM 和 scene-core 结果时，command-7
marker-zero 路径会执行 config 保存/恢复、clear/flush transfers 和第一段
formatted text setup；marker 非零分支会在显式 BG/VRAM raw state 下执行
`0x08001440 -> 0x08002850` native BG tilemap-fill wrapper/core，并在显式提供
`0x02013500` scale byte、`0x080010CC` input results 或 input-cache states、
以及 `0x08071500(1)` results 时执行 `0x0807F768 -> 0x0807F6FC` timing
loop；缺少这些 timing/input 值时仍把 `0x0807F768` 调用保持为显式 pending。
`0x0809CE94` result-code message trace 已读取确切 `0x081E1D44` 8x4
halfword text-id 表，实际 packet 会清掉 message selector pending，并在
command-7 非 special marker 路径附带已解码的 `0x080B5D5C` text-setup
trace，再附带 `0x080B59DC` text-presenter BL/literal call plan；`0x0809CE94`
以及外层 `0x0809D490`/`0x0809DCCC` result path 会把显式 result-code
`0x080B59DC` presenter 输入传播到 text render、`0x0806ACEC` 与
frame-apply helper trace；其下游
`0x080A12B4` helper 的控制流已可审计，覆盖 mode-2 `0x0809FCF0` 门、
`0x080B0138` confirm 返回、`0x080B00D8` 主 prompt、`0x080A128C` prompt
wrapper，以及 `0x080A02C0` selector-check 循环；当显式 native/UI 返回或
decoded `0x080A02C0` selector-check 输入齐全时，
实际执行结果包会清掉 selector-check、UI state machine 与 native helper pending 标记。
`0x080A02C0` 已执行
ROM 可见控制流、闭合的 `0x080ABCD4/0x0809FCF0` helper 与
`0x0200EA94+0x1D/+0x20` scratch 写入；其实际执行包会为本次显式返回清掉
choice/value helper、UI state machine 与 native selector-check pending 标记，
但静态 surface 仍保留完整 value helper/UI/native 边界 pending。`0x0809FE84` 已执行 choice
switch、金粮读取、choice 1 的 `min(food, 0xC350)` selector cap、choice
`2..7` 的 direct city-report callback、choice 8 的 city-owner/valid-head
读取与 sentinel 映射；其实际执行包会为已供应的 lower UI 返回清掉 numeric/item
selector 与 native value-helper pending 标记。`0x0801AD30..0x0801B000` numeric selector wrappers
已执行 text/presenter setup 与 `0x080B1064` numeric-input call surface，且
`0x0809FE84`/`0x080A02C0` 可把 decoded numeric-input state 直接透传到该
wrapper，而不只消耗预置 numeric result；其中
`0x080B0FDC` accept/cancel loop 已可用 scripted `0x080010CC` input 与已解码
`0x080B0768` 五字节十进制 parser 执行 ROM 上下限检查、accept sound/cancel
sentinel、out-of-range retry，并通过已解码 `0x080B07D4` 十进制 digit writer
、`0x080B087C`/`0x080B09AC` up/down digit editing 与 `0x080B0EA4`
directional key-update 分支更新 numeric packet；`0x080B0BC4` 已闭合为根据
`packet+0x1A` 选择显示 digit 并 dispatch `0x080B0AA4` draw、
`0x080B25F0` config、`0x080B2A60` clear 和 `0x080B2AC0` flush 的 wrapper；
`0x080B2A60` 已闭合为检查 `*(u16*)0x02022078`，flag 非 0 时跳过，
flag 为 0 时按 ROM 参数调用 `0x08001528`、`0x08001404` 并写 flag `1`；
`0x080B2AC0` 已闭合为 flag 为 0 时跳过，flag 非 0 时按 ROM 参数调用
`0x080013C8`、`0x080014C4` 并写 flag `0`，两者共同使用
`0x0201CE6E`、`0x0201DD74`、`0x0201D572` 和 `0x400` 大小；显式提供
scratch 与 VRAM raw buffer 时，clear 会把 VRAM 中的 tilemap/tile 数据分别
物化到 `0x0201D572` 与 `0x0201DD74`，flush 会按 ROM 顺序先把 `0x0201DD74`
写入 VRAM，再把 `0x0201D572` tilemap 写入同一 VRAM raw；下层
`0x080013C8`、`0x08001404`、`0x080014C4`、`0x08001528` wrapper 已闭合为
ROM halfword staging 以及对 `0x08002698`、`0x0800275C`、`0x08002978`、
`0x08002A80` 的 core call/stack 参数转发；`0x08003FAC` 与 `0x08003FD8`
已闭合为 BG-control cache 读取与 tile VRAM 地址公式，`0x08002698` /
`0x0800275C` 已闭合到 `0x040000D4/D8/DC` 的 DMA3 register 写入，并在显式
raw source/VRAM buffer 下闭合 DMA halfword-copy 物化；
`0x08003F5C` 已闭合为 BG screen-layout gate，`0x08004058` 已闭合为
nonregular BG row stride 选择，`0x080040B8` 已闭合为 packed descriptor
dimension pair 查表：`size_selector=(word & 0xC000)>>14`，
`table_index=(word>>30)&3`，并从 `0x081E1720` / `0x081E1728`
写出两个 halfword 目标值；`0x080041C0` 已闭合为 tilemap rectangle-fill：
regular layout 写入地址为 `screen_base + start_x * 2 + y * 0x40`，
nonregular layout 先调用 `0x08004058(layout_mode)` 得到 stride，再按
`screen_base + ((start_x >> 1) * 2) + y * stride` 写入，并以
`fill_value | ((fill_value << 8) & 0xffff)` 作为每个 halfword 值、每两个
tile 写一个 halfword；显式 VRAM raw buffer 下会物化写回；
`0x08002978` / `0x08002A80`
已闭合为 screen-base 计算并 dispatch 到 `0x0800437C` / `0x08004558`；
`0x0800437C` / `0x08004558` tilemap-copy loops 已闭合为 regular 与
nonregular BG layout 下的 row/entry halfword-copy，并可在显式 raw
输入下物化复制值与目标 raw buffer 写回；
`0x080B0AA4`
已闭合为显式 `0x080B3BD8` scene-active 结果、其 `0x0201CE70` 源 word
或 `0x080B1ED4` scene mode 下的 per-digit wrapper，包含文本对象状态保存/恢复、
坐标公式、char code 和 `0x08001630` dispatch 参数；`0x080B1ED4` 已闭合为
写入 `0x0201CE70` 的 scene-mode 来源入口，包含 mode `0..4` jump table 与
`mode > 4` 默认清零路径；`0x080B3BD8` 已闭合为直接读取
`*(u16*)0x0201CE70`；`0x080B3D18` 已闭合为返回 `text_object+0x0C`
state 区指针，`0x080B3D2C` 已闭合为把两个 word 恢复到
`text_object+0x0C/+0x10`；`0x080B2568` 已闭合为读取
`0x0201CE68/+2` 原点并写入 `text_object+0x08/+0x0A` cursor 字段，
`0x080B25F0` 已闭合为通过 `0x081F9172[arg1 & 7]` 写入
`text_object+0x16` config 字段；`0x080B3E4C` 已闭合为从
`text_object+0x16+(s16(index)*2)` 读取 signed halfword 的 config-slot getter，
并审计其 6 个 direct ROM BL caller；`0x080B2648` 已闭合到 `0x0201DD72`
char-write control gate 的 mode 1/2：mode 1 对 `0x42..0x43` 置 2、其它
code 清零，mode 2 对 digit / upper-hex selector 调用 `0x080B25F0` 后清零；
mode 0 入口的 `0x080B2084` cursor wrap helper 已闭合：signed
`cursor_x > text_object+0x10` 时 x 回到 `+0x0C` 且 y 加 `+0x14`，signed
`cursor_y > text_object+0x12` 时 y 回到 `+0x0E` 并返回 1；mode 0
control-code dispatch 已闭合 backspace `0x08`、tab `0x09`、newline
`0x0A`、carriage return `0x0D` 和 escape/control introducer `0x1B`；
`0x080B2504` half-width glyph-id writer 已闭合为 `0xA5..0xDF -> 0x80..0xBA`
并在范围外写 0；ASCII writer `0x080B2440` 已闭合：`0x0806C07C`
扫描 `0x081F71E0` 的 20 字节表（`0-9`、`-/:()^_[]`, `0x5C`），使用
`floor(config / 3)`，space 或表 miss 返回 0，随后 `0x080B2440` 写
`(base, base + 1)`，且 `s16(text_object+0x16) > 2` 时对 `base` 加
`0x1000`，范围 miss 写 `(0, 0)`；`0x080D0E68` pair-store 已给
double-byte `(2,2)`、half-width `(1,1)` 和 ASCII `(1,2)` extent call
生成可执行 trace；`0x080B4654` render-update wrapper 已闭合为读取
cursor/extent pair，调用 `0x080D1460` 生成 `(x,y,width,height)` rect，再由
`0x080B1F7C` 按 `0x02022078` 分支：非零时按 32 halfword 行 pitch 把
输出 halfword 写入 `0x0201D572` shadow tile-source，零值时计划直接调用
`0x080014C4` tilemap-copy，并在显式 output、BG cache 与 VRAM raw buffer
下执行到 `0x08002978` / `0x0800437C` 且写回目标 VRAM raw；post-render cursor advance 也已闭合：
double-byte 路径 `0x080B2786` 对 `text_object+0x08` 加 2，half-width/ASCII
路径 `0x080B2986` 对 `text_object+0x08` 加 1；`0x080B219C`
main glyph writer 的 `0x02022078` 两条 transfer 分支已在显式 raw 状态下闭合：
zero-flag 分支执行 `0x080013C8 -> 0x08002698` 并把展开 glyph raw 写回 VRAM，
nonzero 分支通过已闭合的 `0x08000ECC -> 0x08001FA0` direct-copy trace
把展开 glyph raw 写入 `0x0201DD74 + ((tile - dest) << 1)`；
double-byte writer handoff 可在显式 glyph/code/scene/transfer raw 状态下执行到
`0x080B219C` -> render -> post-cursor，ASCII/half-width handoff 可在显式 transfer raw 状态下执行到
`0x080B2440`/`0x080B2504` -> render -> post-cursor；缺 raw state 与完整
native frame integration 仍是 native boundary；`0x080B3B38` 已闭合为全局 text-object
formatter wrapper，按 ROM 把原始 `r0` 作为 format 指针、把原始
`r1/r2/r3...` 作为 varargs 转发到 `0x080B3578`；`0x080B3ACC`、
`0x080B3AF4`、`0x080B3B64` 也已闭合为同组 formatter wrapper，其中
`0x080B3AF4/0x080B3B64` 先执行 `0x080B2568` cursor 写入再调用 core；
`0x080B3578` format-loop 调度计划已闭合为 `gba_format_vprintf_sjis_core_plan_080b3578`：
literal 扫描缓冲到 `0x02021D78`，遇到 `%` 前和末尾按 ROM call site
调用 `0x080B2B84`，`%%` 回填字面 `%`，随后按
`flags -> width -> precision -> length -> conversion` 顺序执行 parser helper；
`*` width/precision 会消耗显式 vararg，`%X/%d/%i/%o/%u/%x` 计划调用
`0x080B3220`，`%s` 计划调用 `0x080B3498`，`%c` 经 `0x080CBB38`
进入 writer callback。`0x080CBB38` 已闭合为 28 个直接 caller 的 no-BL
`BX r2` 间接调用 thunk：thunk 本身清 `native_thunk_pending`，未知 callback
target 仍保持显式 pending；只有调用方提供 callback trace 时才记录该 target
的执行结果。不支持的 conversion 只记录 ROM unsupported branch。
当调用方提供显式 text-object/writer-descriptor/`0x0201DD72` raw 状态时，
literal flush 会执行 `0x080B2B84` 并写回 text-object/control-word；
`%c` 会经 `0x080CBB38 -> 0x080B2648` 执行。若同时提供
glyph/code/scene/transfer/BG/VRAM raw 状态，这些 callback 还能继续进入
已解码的 mode0 writer/render 路径。整数 conversion 会执行 `0x080B3220`
并按 `0x080B315C`/`0x080B3104`/`0x080B31D4` phase 顺序写回 raw 状态；
`%s` 在调用方同时提供 vararg 地址对应的 raw 字符串时会执行 `0x080B3498`，
缺 raw 字符串时仍保留为显式 native boundary。
`0x080B315C`、`0x080B3104`、`0x080B31D4` 这层 lower formatter emit helper
也已闭合到 callback call-plan 粒度：`0x080B315C` 发出 sign byte 和可选
`0x58 + case_offset` hex-prefix 字符，`0x080B3104` 先按 signed zero-count
循环发出 `'0'` 再调用 `0x080B2B84(context, chunk, 0x7FFF)`，`0x080B31D4`
按 signed count 循环发出指定 pad char；在调用方提供显式 text-object raw
和 writer descriptor raw 时，`0x080B3220` / `0x080B3498` 的 phase 里会挂上
这些 helper trace。`0x080B31D4`/`0x080B315C`/`0x080B3104` 的直接 callback
循环现在和 `0x080B2B84` 一样：当 writer descriptor callback 为 `0x080B2648`
且调用方提供显式 text-object/`0x0201DD72` raw 状态时，会执行 callback trace
并写回 text-object/control-word 副作用；当调用方同时提供 glyph/code/scene/transfer/BG/VRAM
raw 状态时，也会继续进入外层 `0x080B2648` mode0 writer/render 路径。
`0x080B3104` 会显式记录并复用 zero callback 后的
`text_object_after_zero_callbacks_raw`，作为后续 `0x080B2B84` chunk emit 的
输入 raw 状态。
unsupported callback target 和完整 frame/UI memory integration 仍是 native boundary。
`0x080B4FEC` format-to-buffer wrapper 已闭合为
`gba_format_to_buffer_wrapper_080b4fec`：它按 ROM 写入 `text_object+0x20`
output-buffer pointer，非零 outbuf 时清首字节，使用保存的原始 `r2` 作为
format pointer、`r7+0x18` 作为指向保存原始 `r3` 的 vararg pointer 调用
`0x080B3578`，返回前再清 `text_object+0x20`。当调用方提供显式
text-object/writer-descriptor/`0x0201DD72` raw 状态时，wrapper 会把写入
output-buffer pointer 后的 staged text-object raw 转发给 `0x080B3578`，并从
core 返回的 raw 状态清 `text_object+0x20`；当前只物化 ROM wrapper 的
`outbuf[0]` clear，完整 output-buffer 内容写入仍属于 wider text-object/frame
integration boundary。审计固定了
`0x080B5014 -> 0x080B3578`、关键 halfword anchor 和 21 个 direct BL caller。
`0x080B3BAC` 已闭合为清零 `0x0201CE68` 原点，
`0x080B3BF4/0x080B3C10` 已闭合为读写 `0x0201CE6C`，`0x080B3C5C`
已闭合为写入 `0x0201CE6E`；`0x080B1C80` origin-clear tail 已闭合为
写入 packed literal、通过 `0x080D0B8C` 清零 pair、调用 config，并更新
`0x0201CE6C/0x0201CE6E`，`0x080D0888` 与 `0x080D0E48` 已闭合为
pointer-forwarding helper；
`0x0801C5A4` choice-8 selector wrapper 已通过 `0x0805FBB8` 构造 item-slot
候选列表、通过 `0x0805F87C` 映射 display pointer，并把最终 row 选择委托给
已闭合的 `0x0801C518` UI wrapper；其下层 `0x0801C450` row-choice wrapper
已执行 ROM call order 和返回公式：`0x080C6478` 取消时返回 `0xFFFF`，
否则返回 `selector_result + 6 * 0x080D07F4(work)`；`0x080D07D0/0x080D07F4/0x080D0808`
已解码并审计为 item-selector work page setter、page getter、total-count getter，
`0x080D0830` 已解码并审计为 item-selector work `+0x0C/+0x10` word writer，
`0x080D081C` 已解码并审计为 list setup/redraw 共享的 extent copy helper。
`0x080A01A0` choice wrapper 已执行
ROM menu setup，通过已解码的 `0x080C6478` selector wrapper 取得最终 row
选择，包含已解码的 `0x0806C8A4 -> 0x080015B0(0x0F, 0x01)` 固定
scene-copy wrapper，以及可执行的 `0x080015B0 -> 0x08002BAC` descriptor
scratch clear；`0x08004944 -> 0x08002BAC(0, 0x80)` 全量 scratch reset 也已
可执行；`0x0800495C` display reset 链也已执行到
`0x0800474C`/`0x080048CC` cache clear、VRAM/palette DMA clear 与 palette[0]
写入；`0x08000360` 已执行 `0x04000006` VCOUNT u16 读取；
`0x0800046C`/`0x0800048C` 与 `0x080004AC`/`0x080004C8` 已执行
`0x02000840/0x02000844` callback-slot 写入，
并可运行已解码的 `0x080C8CDC` presenter/tilemap-copy wrapper；
`0x080C609C` scripted-input runner 已可直接 dispatch 已解码的
`0x0801BED9` item-selector callback，执行 ROM work-count/page 读取、page
写回、row clamp/wrap 以及 redraw call trace，并把 callback-mutated work
bytes 提供给 `0x0801C450` 计算页偏移；当 `0x0801C450` runner trace 已提供或已执行时，
`0x0801C5A4` 会同步清掉顶层 item UI runner pending 标记；通过显式
`0x080010CC` 输入结果或输入缓存构造的 `0x080C609C` 实际 packet
也会清掉 `native_input_state_pending`，其状态会向上传播到 `0x080C6478`、
`0x080C3834` 与 `0x0809CA70`；`0x080C5FD0` 已按 ROM 写出
`+0/+2/+4/+6/+8/+0x0A` 六个 halfword selector callback packet 字段，并审计其
唯一直接 caller `0x080C6110`；`0x080B1064` packet setup 已执行
已解码的 `0x080D1340` packet layout 写入与 `0x080B0DB0` numeric packet
初始化，并覆盖 initial 不小于 max 时的 direct min-return 分支；`0x08001630`
已执行 wrapper 参数重排，`0x08002E18` 已执行 `0x0200D854 + slot*8`
descriptor scratch 写入，`0x08001758`/`0x0800339C` 已执行同一 descriptor
scratch 的 x 低 9 位与 y 低 8 位读回并写入调用方目标指针，
`0x08001780`/`0x080033EC` 已执行连续 descriptor 记录的有符号 x/y delta
平移，并在 `(x=0x180, y=0xD8)` sentinel 处停止，
`0x080017C8`、`0x080017DC`、`0x08001814`、`0x0800182C` 与
`0x08001844` 已执行为本地返回/参数 staging helper，固定返回值或保留
`r0` 返回值且无全局写入，
`0x0800187C`/`0x08003658` 与 `0x080018D0`/`0x08003734` 已执行
`0x0200DC56` work-slot0 的 bit-clear helper，`0x08001970`/`0x08003880`
与 `0x08001998`/`0x080038B8` 已执行 `0x0200DCD4` timer raw word
访问器，`0x08001950`/`0x0800383C` 已执行 wait-loop call plan 并把
`0x08004734` 固定为 `0x080CAF18(1, 1)` native call，
`0x080018EC`、`0x0800190C`、`0x0800192C`、`0x080019C0`、
`0x080019EC`、`0x08001A10` 与 `0x08001A30` 已执行为无全局写入的
local staging helper，覆盖两半字、三半字、word/halfword 混合与六半字
packet shape，并保留 ROM 的返回寄存器语义，
`0x08001A6C` 已执行 startup callback slot0 分支 wrapper：mode `1`
调用 `0x0800046C(value)`，其余 mode 调用固定 setter `0x080004AC`；
`0x08001A9C`、`0x08001ACC`、`0x08001AF0` 与 `0x08001B20` 已执行为
无全局写入的 local staging helper，
`0x08001B44`/`0x08003944` 已执行 `0x0200DD6C + index*0x10`
display record 写入，`0x08001BA4`/`0x08003A54` 已执行 `0x0200DF1E`
flag bitfield 的 set/clear/no-write 分支，
`0x08001BD8`/`0x08003ADC` 已执行 `0x0200DDEC` primary display packet
写入与 `0x0200DF20` active flag 更新，`0x08001C24`/`0x08003B90`
已执行 `0x0200DCEC + index*0x10` list record 写入，
`0x08001C74`/`0x08003C84` 已执行 `0x0200DF1C` flag bitfield
set/clear 分支与 mode `3` 的 `0x0200DCEC + index*0x10 + 0x0C`
raw-backed halfword 读取，
`0x08001CA8`/`0x08003D28` 已执行 `0x0200DE7C + index*0x14`
transfer record 写入，其中 bg id `<=3` 路径调用已闭合的 `0x08003FD8`
BG tile address helper，bg id `>3` 路径使用 `0x06010000 + (tile << 5)`；
`0x08001D10`/`0x08003EB4` 已执行 `0x0200DF24` flag bitfield
set/clear 分支与 mode `3` 的 `0x0200DE7C + index*0x14 + 0x0E`
raw-backed halfword 读取，
`0x08004944` 已执行 `0x08002BAC(0, 0x80)` 全量
scratch reset，`0x0800495C` 已执行 display cache reset、VRAM/palette DMA
clear 与 palette[0] `0x7FFF` 写入，`0x08000ECC`/`0x08001FA0`
已执行 direct byte-copy 与 aligned DMA3 halfword-copy helper surface，
`0x08001FFC` 已执行低 u16 wrapper，`0x08005A20` 已执行固定 0x4000-byte
`dest, source` copy wrapper，`0x08001024` 已执行 direct byte-fill helper，
按 ROM 在 count/dest 未对齐时 byte loop，否则转调已闭合的 `0x08002028`
DMA3 halfword-fill setup helper，`0x080010A0` 已执行 low-u16 wrapper，
转调已闭合的 `0x080020A8` DMA3 fixed-source halfword-pattern fill helper，
且 `0x080020A8` 的 count 按半字数量计，
`0x0806AC00` 已执行 NUL-terminated byte strlen，并按 ROM 只返回低 16 位长度，
`0x08001334`/`0x08002570` 已执行 palette fixed-source halfword fill helper，
参数为 `index, count, value`，`0x08001368`/`0x080025D8` 已执行 palette
halfword copy helper，参数为 `index, count, source` 且 source 保留 32 位地址，
`0x08000360` 已执行 VCOUNT u16 getter，
`0x08000380` 已执行 startup mode switch；`0x0800046C`/`0x0800048C` 与
`0x080004AC`/`0x080004C8` 已执行 startup
callback-slot 写入，`0x080004E4`/`0x08000564` 已执行 startup work-pointer
公式 `base + (u16(index) << 12) + u16(offset)`，并闭合固定 wrapper
`0x0800051C`/`0x08000540` 与 `0x0800059C`/`0x080005C0`；
`0x080005E4` 已执行 block-read staging，`0x08000660`/`0x080006D8`
已执行 `SAN_AGB` signature checks，`0x08000750`/`0x080007C8`
与 `0x08000794`/`0x0800080C` 已执行 checksum/signature 写入 surface；
`0x08000610` 与 `0x08000840` 已执行 storage-status/header-read wrapper surface；
`0x0800085C`/`0x08000904` 已执行 A/B block verify wrapper surface；
`0x080009B4`/`0x08000A68` 已执行 A/B block writeback wrapper surface；
`0x08000B20`/`0x08000B38`/`0x08000CB8`/`0x08000CD4`
已执行 startup state helper surface；
`0x08000DB0`/`0x08000DDC`/`0x08000DFC` 已执行
`0x0200D852` next-state transition helper surface；
仍未闭合的是 `0x0201CE48` 更外层 text-object
渲染 effects、native frame memory integration 与原生 UI state machine。
`0x0809D138` 已闭合为 result code `5` 判定，
`0x0809CFB4` 已闭合为 `0x081E1D84` 外交结果消息 id table selector；
其实际 packet 会清掉 message-selector pending 并附带 `0x080B58DC`
text-presenter BL/literal call plan，
`0x0809CFB4`、`0x0809D490` 与 `0x0809DCCC` 会传播显式 `0x080B58DC`
presenter 输入到 text render、`0x0806ACEC` 与 frame-apply helper trace。
`0x0809D050(result, mode_arg)` 的普通分支已闭合：读取
`0x0200EA94+0x28` command marker 与 `0x0201069C` result-force byte，
result code `2` 时调用 `0x0809C488(1)`，本地结果仍为 `0xFF` 时调用
`0x080A140C((mode_arg + 1) & 0xffff, 0)`，并把 payload selector 成功映射为
结果 `2`、失败映射为结果 `1`；其 retry message table 固定为
`0x081E1D14` 的 8x3 halfword 表；实际 retry message packet 会清掉
table-selector pending，并在结果为 `2` 时附带 `0x080B5E14` text-setup 与
`0x080B58DC` text-presenter BL/literal call plan；`0x0809D050` 以及外层
`0x0809D490`/`0x0809DCCC` retry loop 会传播显式 retry-message `0x080B58DC`
presenter 输入到 text render、`0x0806ACEC` 与 frame-apply helper trace。
`0x080B5E14` 已暴露
`0x08008034(officer)` 与 `0x0805F87C(item)` 两个可执行 name-pointer helper，
其中 `0x0805F87C` 按 `0x0805F850(slot) + 4` 建模，底层使用固定
`0x082197C0` item record table。special-force 分支在提供显式
native/UI 返回、脚本化 selector-runner 输入或 decoded selector-check 输入时可通过 `0x080A12B4` 控制流
helper 执行；实际 `0x0809D050` 结果包会传播该 helper 状态，使该次
special 分支不再标 pending，但静态 surface 仍等待完整 UI/frame/text-object
state machine 复刻。
`0x0809BB38` 已闭合为 mode `0/1/5`
precheck，其中 `0x0809B844` 已闭合为五项 effective stat 降序组合 helper，
`0x0809B9FC` 已闭合为 mode 5 stat-blend 比较 helper；`0x08060A88`、
`0x08061170`、`0x08061250`、`0x08061A08`、`0x0806252C`、`0x08071468`
和 `0x0809BDE4` 已闭合为可执行 raw getter / matrix gate / RNG gate /
resource precheck helper。`0x0809BEE8`
已闭合为三字节参数 precheck，mode `0/1/2/6` 分别走关系/同盟随机门、
硬通过、`0x080A0F84` 进物阈值比较、force `+0x23` 与 city-selector 门；
其中 `0x08060EFC`、`0x08061D44`、`0x08060C44`、`0x080A8434`、
`0x08060AD8`、`0x08061DA0`、`0x08060B34/0x08062BE8` 和 `0x080A0F84`
已闭合为 raw-record getter/gate、关系评分 helper 与 present payload value helper。
`0x0809C08C` 已闭合为 mode `0/1/2/4/5/6/7` precheck，包含
`0x08070FB0` 整数平方根、`0x08071194` capped subtract、
`0x080CBB6C` signed quotient，以及 mode 7 对 `0x0200EA94+0x1C` 的 marker 写入；
mode `3` 委托可执行的 `0x080A095C` helper。
`0x080A095C` 读取 `0x0200EA94+0x08` selected envoy，
经 source/target head city、`0x080AC2FC(1, city)`、`0x080AC458(4, city)`、
contact bit0、force summary、relation、selected-envoy politics 和 profile distance
逐层判定；`0x080082AC`、`0x080A0888`、`0x080AC2FC`、`0x080AC458` 已闭合为
profile halfword getter、邻接势力强度累计、全城 selector count 和邻城 selector count。
`0x080A10DC` 已闭合为
可执行 switch：case 0/1 分别返回金/粮的请求上限，case 2/3/5 使用
ROM 表 `0x081F8514=(15,25,35,20,2500,3500)` 和
`0x081F8520=(20,21,255,19,0,0)` 计算
`min(arg2 // ratioA[index] + 1, report_level(city, ratioB[index]) 或其半值)`；
case 4 与大于 5 的值进入 ROM sentinel，在 Python 中显式拒绝。
其中 `0x080A8564/0x080A8644/0x080A8724` 已闭合为 city raw record
`+0x12/+0x14/+0x16` halfword getter；`0x0800F1F4/0x0800F278` 已固定为
调用 `0x08071590(a,b)=max(0,a-b)` 的外层公式，`0x080AAC68` 已固定为
selector/table surface，其中 `0x080A9E70` runtime-halfword branch 已闭合为
city raw record `+0x32/+0x34/+0x36/+0x38` halfword getter，`0x080AA710`
flag-param branch 已闭合为 city raw record `+0x56` bit test，`0x081F8758`
direct callback branch 已闭合为固定 offset/width 的 city raw record getter 表。
`0x0800F1F4/0x0800F278` 的 report-value helper 链已闭合到可执行分支体：
外层分别返回 `max(0, city_gold - 0x0800E828(...))` 和
`max(0, city_food - 0x0800EA60(...))`，内部 `0x0800E828/0x0800EA60` 及共享
`0x0800E4F4/0x0800E340` 按 ROM 的 `0x0200E890` work row、`0x0201345C`
剧本年月、report-cache metrics、profile coefficient 和默认值表执行；调用方仍必须先按
ROM 调用路径 materialize `0x0200E890` scratch。`0x0800EA2C` 与 `0x0800ECA0`
已作为独立 wrapper 拆出并闭合：两者先读取 `0x080A8724(city)` 当前兵士，
再分别调用 `0x0800E828(city, soldiers, 0)` 和
`0x0800EA60(city, soldiers, 0)`。当前记录已固定普通目标调用形状：自动进物走
`0x080A0C98(2)`，要求 `0x080A140C(0, 0)` 返回非零，再走
`0x0809C488(0)`；成功时以
`(isqrt(0x080A0F84(...)) >> 2) + 0x08071500(4) + 2` 计算关系改善量并调用
`0x08060BB4(target, current, delta)`，失败时调用
`0x08060B68(target, current, 5)`。自动同盟走 `0x080A0C98(0)`、
`0x08071500(2)`、条件性的 `0x080A140C(0, 0)`、`0x0809C488(0)`；
成功时调用 `0x0809FC68(..., arg3=1)`，失败时调用
`0x08060B68(target, current, 5)`。`0x0809FC68` 成功同盟落账已由共享 helper
建模：写对称 `12 * years | 0x80` 同盟期限 byte，通过 `0x08060BB4` 双向改善
20 点关系，并双向调用 `0x0809FC28` 清理指向新同盟对象的 `force+0x09` 主动攻击槽。
special-force 失败尾部仍保留额外条件分支 `0x08060B68(..., arg2=20)`，并绑定在
UI 依赖 special result path 上。已执行的普通目标 result path 最后向
`0x0201069C` 写 `0xFF`。普通剧本构建已按
`0x08086D6C` 初始化 `0x02013500` raw mirror：从
`game_data/runtime/global_02013500_template.csv` 读取素材化的 ROM `0x08219238` 模板、
恢复 flags word 与 `+0x04`、写 `+0x05` 1-based 剧本号，并在已建模 runtime
flags 改变时同步 raw word；`0x0201345C` 年月同步到
`GameState.current_year/current_month`。
`0x080659D4` 位于 `0x080658D4` 势力退场/清理
函数，写 `0xFF` 清掉指向退场势力的旧 attack slot；runtime 退场清理会同步 force
raw mirror 中匹配退场势力的 `force+0x08/+0x09` COM 目标槽，避免后续 selector
读到已退场势力。`0x0809FC5A` 位于
`0x0809FC28`，只在已有 `force+0x09` 指向同盟对象时写 `0xFF` 清槽。当前 runtime 在 `build_scenario()` 中执行 identity table
初始化；选择 `kasou` 时通过 `configure_gba_scenario_history_mode_0808937c()` 设置
`0x02013500 bit 0x10`，按 ROM 顺序遍历 1..400 武将消耗 RNG，写入完整
`gba_officer_runtime_a_table_raw`、`gba_profile_table_raw` 和
`gba_custom_profile_table_raw` raw bank：runtime-A `+0x10 mask 0x0070`、profile
`+0x18`、profile `+0x1A mask 0xF000/0x0F00` 和 hidden trait
`+0x1C mask 0x0038/0x01C0/0x0E00`；kind `7` 武将按 ROM 分支跳过这些随机场写入。随后洗牌
`0x0201BA70/0x0201BB07/0x0201BB17`，再写 `0x08060BFC` directed relations 和
`0x08060AFC` COM attack slots。kind `5/6` special lane 写入通过 decoded
`0x08006DFC` raw setter 落到 runtime-A `+0x09`；其相关底层 flag helpers 已闭合到
runtime-B `+0x08` 和 runtime-A `+0x10` 的原始字节。已物化到 Python 的 Officer 会从这些 raw bank
同步；尚未物化的武将不会凭空创建对象，但对应 raw row 会保留下来，后续表洗牌、关系和
攻击槽也保持同一 RNG 顺序。关系 helper `0x08060B34` / `0x08062BE8` 可从
force raw `+0x0E..+0x22` fallback 读取，`0x08060B68` / `0x08060BB4` 会把
`Force.directed_relations` 改动同步回同一 raw 区间。

当已有 `force+0x09` 被 `0x0808F630` 选中时，战争槽目标必须通过
`0x0808E2AC -> 0x08015DEC/0x08015C50` 目标城解析；该解析先沿当前势力
owned-city 链扫描源城，要求源城 `0x080130DC(mode=3)` planning 候选计数非零，
再通过 `0x080AAACC` 邻接表寻找并用 `0x08015694` 评分目标势力城市；核心
`0x08015C50` 将 best score 初始化为 0，只有新分数严格高于 best 时才更新目标，
因此 0 分邻城不会被选为解析结果。解析成功后才进入
`0x0808F528`，要求 `0x0806202C(mask=0x30)`、双方非同盟、非既战；
随后 `0x0808F100` 过滤源城候选，包括 `0x080A8724(city) != 0`、非阻塞源城和非空
owned-officer 链，随后检查关系 `0x08062BE8 > 0x31`；关系通过后还会扫描
`0x0808F100` 源城列表，要求最大 `0x080A8724(source_city) > 0x31`。同盟槽要求关系 `<= 0x32` 且
`0x0801AA80(target_city=0x0201C248, selector=0x10, kind=0x12)` 能从当前 head city
产出使者。准确 child 落点为 `0x0808F7B0 -> 0x0808F480`、
`0x0808F7C6 -> 0x0808F528`，两支成功后共同经 `0x0808F7E2 -> 0x0808E2F0`；
该 helper 物化 `0x0201C23A` 10-byte packet 与 `0x0201C244` 2-byte UI packet，
并按 current-city count、selected officer、related count 和 third-force selector 逐层失败，
partial write 不回滚。只有 common gate 通过后才进入 `0x0808F064` 或 `0x0808F1D8`。进入
`0x0808F630` 之前，caller path 的 `0x08019BDE` 会先调用
`0x08071468(0x1E)`；每个 COM force turn 只尝试一次，未命中时不读取 `+0x08/+0x09`。RNG 消耗保留在
`0x08019BDE`、`0x0808F630` 的两槽分流和后续 launch 路径。

`StrategicAI._decide_war()` 对应 GBA 路径：`0x0808F630` 读取
`force+0x09` 主动攻击目标势力槽和 `force+0x08` 同盟提案目标势力槽；
但在进入 selector 前先按 caller `0x08019BDE` 执行 `0x08071468(0x1E)` 随机门；
未命中时直接返回。
两槽同时存在时调用 `0x08071500(2)`，roll `0` 选 `+0x09`，roll `1` 选
`+0x08`。target_mode `0` 走 `0x0808F528` active-war gate：执行
`0x0808E2AC -> 0x08015DEC/0x08015C50` 目标城解析；若解析返回 `0xFF`，active
branch 在进入 `0x0808F528` 前返回。解析成功后执行
`0x08062260(current_force, 0x30) > 1`，其中 `0x0806202C` 对 `mask=0x30`
要求候选势力有效、未同盟且没有 `0x08061604` 放浪 pending city；随后检查
同盟/战争标志、`0x0808F100` 源城候选、关系门槛；通过后进入
`0x0808F1D8`。
target_mode `1` 走 `0x0808F480` alliance gate：共享
`0x08062260(..., 0x30) > 1`、同盟、存活和战争标志 gate，但关系要求
`0x08062BE8 <= 0x32`，并要求
`0x0801AA80(target_city=0x0201C248, selector=0x10, kind=0x12)` 至少产出一名
同盟使者候选武将；`0x0201C248` 在上层已写为当前势力 head city。该 gate 通过后进入
`0x0808F064`。runtime 将该
分支作为 `StrategicAction.ALLIANCE` 执行，语义对应
`0x0809DF74 -> 0x0809DA84 -> 0x0809DCCC`，同盟成功时由 `0x0809FC68`
写入对称 `12 * years | 0x80` 同盟期限 byte，经 `0x08060BB4` 双向改善
20 点关系，并双向调用 `0x0809FC28` 清掉指向新同盟对象的
`force+0x09` COM active attack target slot；target_mode `1` 不进入 `0x08093388` 战争 launch
packet。
目标城解析沿 force `+0x02` 的 owned-city 链扫描，每座源城先跑
`0x080130DC(source, buffer, mode=3, max=10, threshold)` 候选计数；`threshold`
由 `0x08013080(0x0201069E)` 计算，即 `((hidden_slot1 + hidden_slot2 + 7 -
hidden_slot0) * 4) + 10`。该计数使用 `0x0800A9E4/0x0800A5CC` 的 `0x20` 或
`0x1020` selector；`0x0800A5CC` 有独立 capability mask 和 selector mask，先从
`0x0001` 到 `0x8000` 遍历 capability mask 中的每个 bit，并要求
`0x08007518(officer, bit)` 在 runtime-A `+0x0C` 找到该 capability bit，随后才按
selector mask 执行 `0x08008E84` 排除、所属势力首将排除、runtime
`0x0100` 排除、`0x10` 直接接受和低 4 位 profile category 匹配。`0x08008E84`
按 ROM 的 `0x080079CC(officer, 0x4000)` 读取 runtime-A status word；live raw
record 已物化时以 raw 为准，`item_flags` 只作为无 raw 合成对象的镜像。COM 同盟 gate 的
`0x0801AA80(city, selector=0x10, kind=0x12, dst=0x020106A8)` 先在 selector
`0x3000` gate、`0x08062344(owner)==city` 和 `0x08008E84(head)==0` 同时满足时
预加入 owner 主将；随后才把 selector 扩成 `0x1030`，并把 kind `0x12` 转成仅用于
city-chain 候选的 capability bit `0x0001`，合并表不去重并经 `0x0800BE30` 稳定排序。
因为 `mode != 0` 分支还会按 `min(count, max(resident_count - 1, 0))`
截断，COM 的前线调动/接收空城逻辑不会从有敌邻且有兵源或可征兵的城市抽到
少于两名武将；只有一名 resident 的源城在该战争规划计数中返回 0。
候选目标城经 `0x08015694` 形态评分后，目标解析只保留严格高于当前 best 的正分结果，
其中百分比缩放调用 `0x080710A0`；该 helper 先把两个输入按 halfword
传给 `0x0807104C(value, percent, 100)`，再返回低 16 位结果。
source-shape 加成中的 `0x0800DAE8` 按 `0x081E4E2A` 表长 clamp 后读取
`0x081E4E2C`，`0x0800DAAC` 则按 Thumb `mul` 保留 low32 乘积，再经
`0x080CBB6C(product, 0xFFFF)` 有符号除法后返回低 16 位。
shape 加成使用 `0x08071544`，即 `value + min(0xFFFF - value, addend)` 的
low-u16 饱和加法。
target-shape 权重位于 `0x08015B52`：`candidate_count * row0 * 10` 经
`0x080CBB6C` 除以 category row sum，结果用 `0x0806AC84` 封顶 100，再读取
`0x080A8EC4` city class，返回 `(weight + city_class * 25 + 25) >> 1`。
再用 `0x0808F100` 过滤最终源城候选；active gate 继续要求最强源城
`0x080A8724 > 49`。源城过滤使用 `0x080AA790(city)` 的
city+0x56 `0x0300` 阻塞位、`0x080A8724(city)` 兵士字段，以及
`0x080D058C(0x20, city)` 的 owned-officer 链计数。

`0x0808F1D8` 的多源城选择子调用 `0x080AFA4C -> 0x080C50D8` 已按 COM
自动确认路径接入：`0x080C3C20(0)` 清空 selector cursor，初始 index 保持
`0`，`0x080C50D8` 返回 `list[0]`。`0x08096CC0(mode=3)` 的主动战争 packet
构建已接入：packet flags 为 `0x49`，officer cap 为 `10`，unit cap 为 `5`，
candidate list 由 `0x08096738` 构造。`0x08096738` 先调用
`0x0800A9E4(0x20, city, list)`，再跳过 `0x08009040(officer) != 0` 的
所属势力 raw `+0x00` 首将，以及 `0x08007B9C(officer) != 0` 的 runtime `0x0100`
条目，最后写入 `0xFFFF` 终止。`0x080B8E10` 的 mode 3 编成使用 COM
auto-row 表面：commander cells `0,3,6,9,12` 按 candidate-list 顺序填入，
每个 troop row 选择 numeric maximum，formation editor 只接受与这些 auto
rows 完全一致的 mode 3 rows，并逐步记录 `0x080C609C -> 0x080C6478`
selector、`0x080010CC(0, 0x0F, input_mode)` input wrapper、`0x08002104`
repeat gate、以及 `0x0200DCE0/DCE2/DCE4/DCE8/DCDC` 输入缓存字段；其中
`0x080010CC/0x08002104` 按 ROM halfword/word cache 分支执行，方向键和确认键按
GBA raw key 位记录。commander selector `0x080B87DC`、callback `0x080B673C`、
officer write helper `0x080B8424`、commander cells `0,3,6,9,12`、confirm
cell `0x0F`；troop selector `0x080B8BD4`、callback `0x080B6888`、逐 row
确认兵数 cell、troop numeric input `0x080B7288 -> 0x080B1064` 选择 row
最大值，最后确认 row `col=2` 的 done gate `0x080B7068`。这些 raw-key
selector input 和 row input 状态都会写入 launch packet。
`0x080B8E10` 返回后的携行资源初始化为金 `0`、粮 `1`、投石车 `0`、冲车
`0`，该资源块没有 ROM RNG 调用；mode 3 成功确认的 editor return 为
`0xFFFE`。当前 runtime 由 `gba_war_formation_editor_state_machine()` 闭合
mode 3 editor states、auto-row gate 与 0x48-byte prebattle packet，
`strategic_ai_audit.py` 覆盖候选过滤、selector raw-key/input cache 地址记录、
numeric input、done gate、auto-row 篡改拒绝和 `0xFFFE` 返回。

`0x08093388` launch wrapper 的 packet `halfA` 是 `reinforcement_flag`，
它只决定尾段走 `0x080930C0` 还是 `0x080932F0`，不能等同于
`current_city_work[0x10]`。`0x080932F0` reinforcement/support tail 中，
若目标城仍非本势力且 `current_city_work[0x10] == 0`，会设置
`0x02013500 bit 0x00020000` 并进入 immediate battle handoff；若
`current_city_work[0x10] != 0`，只走迎击消息/返回，不进入战场。
`war_launch_matrix_audit.py` 覆盖 `reinforcement=True` 下 mode flag `0/1`
的立即接战分裂。进入 immediate battle handoff 后，默认只 materialize
active battlefield 并返回 `battle_scene_ready=True`，供玩家手动或恢复指挥；
只有 COM/自动结算调用显式传入 `auto_resolve_battle=True` 时，才进入
`gba_battle_scene_main_loop()`，非 `unresolved` 结果会立即应用 strategic
settlement，并清空 `state.battle` 与 raw `0x02013500 bit 0x00020000`。
胜负已确定时还在结果封包前执行 `0x0804E304 -> 0x080BAE44(0x020221FC)`：
22 条 init-work entry 先经 `0x080BA914` 条件清 `+0x0C`，再经 `0x080BA990`
清 `+0x02/+0x04/+0x08/+0x0A`，最后清 sentinel 与 8-byte header；entry
`+0x00/+0x0E` 保留。实现严格读取 `0x0201CE48` scene state 和双方 exact raw mirror，
不合成缺失 block；这条 lifecycle 清理消除了连续战斗中 `0x080BB178` 表耗尽。
`war_flow_ui_audit.py` 覆盖完整玩家出征入口、auto-resolved launch result、
deferred return 的 init-work 写回，以及军事菜单恢复未决战场的 UI 输出。

---

## 关键汇编函数入口 (大部分已追踪)

### 经济系统 ⚠️ 部分已追踪
- **年度经济入口**: CE:853E (从D3:41B6调用, 年初处理)
- **食物生产**: CE:70C5 + CE:71D0 → (food_rating-2)*10+rand(0,99) [ROM-EXACT]
- **收获标志**: CE:720D → commerce/5+15, 4轮概率 [ROM-EXACT]
- **登用/埋伏 报告链**: CE:7620 → CE:73A4 → C8:7F60(上限4000) + CD:913E/CD:92F5 [ROM-TRACED结构]
  - Python 由 `gba_annual.process_ce7620_annual_reports()` 建模，不进入年度税收或自动收入公式。
- **年度率波动**: CE:6C1D($2A=13±3,$2B=6±3), CE:6E71($2C=25±6,$2D=35±6) [ROM-EXACT]

### 内政命令 (C5 bank) ✅ ROM已追踪；Python 已对齐(内政费用/时间/结算)
- C5:8F86: 5类型 gate/effectiveness（base = C6:6578(city_id) 读取 city[$1B]；base/5~7 或固定 1）
- C5:9074: 技能加成版（raw = base/10 + isqrt(bonus), cap 35/45/50；bonus = C9:4E35(officer)；has_skill 时 bonus×2）
- C1:F68B: less_than比较 ($00<$04→1, ≥→0)

### 人事命令 (C5 bank) ⚠️ C-compiled BRK code
- 无debug符号名, 全部C编译BRK调用规约
- C5:99xx-9Axx区域有C1:0D2F概率检查+C9:4E35属性读取
- 手动追踪极困难, 需要CPU仿真器trace

### 军事命令 (C8 bank) ⚠️ C-compiled
- C8:1994: **0-9数字位循环(含借位/进位) + UI写入**
  - 证据：在C8:19D5加载#$0009作比较，上溢时回到0；另一路在0时回到9（典型数字输入递增/递减）
  - 作用：用于数量输入UI（如征兵/调度等），并非战斗或训练数值本身
- C8:2D73: 被CA:C320(一骑讨)调用
- C8:0A6B: 被CA:C515调用
- C8:7F60: 被CA:C598调用
- 征兵：除 C8:5940 之外的入口尚未定位（需要继续 trace C8 bank）。

### CA bank 攻击包装器 (✅ 已追踪)
- CA:A58F: MVATK_ENEMYNORMAL → PEA 0,0,1 + JSL CA:A362
- CA:B1A6: MVATK_ENEMYISSEI → CA:AE60检查 + 直接调用CA:A58F (无独立倍率)

---

## Python仍估算值 (需替换为ROM精确值)

### battle_engine.py
```python
# ✅ TERRAIN_DEF_BONUS: CA:A362 damage pipeline中无terrain defense减算, 已删除
# ✅ UNIT_TYPE_BONUS: 已删除, abs(type距离)由combat.py处理
# ✅ 所有战斗计算均ROM精确
```

### combat.py
```python
# ✅ 阵型加成 → ROM确认无独立倍率 (=1.0)
# ✅ 暴击率 → ROM确认无此机制 (CA bank全体搜索无匹配)
# ✅ 士气变化 → ROM完全追踪:
#    攻击: 防御方morale→0 (D1:735A), 编队-[1-3] (D1:6E23)
#    攻击方: 无变化 (CA/CB无D1:6944调用)
#    miss: 无此机制 (CB:2B4E直接调用CA:A58F, 无hit check)
```

### commands.py
```python
# ❌ develop/commerce/flood_ctrl/fortify:
#    ROM: C5:8F86/C5:9074/C5:9203（base=city[$1B] via C6:6578, bonus=C9:4E35, turns=clamp(param,...)+1）
#    Python: 当前未对齐（见本文“全局未对齐项”与 §10-11b）
# ✅ recruit:    C5:995D → politics/3 or (politics/9)*2, C5:B801→C9:5BBF(0,id)→loyalty=0
# ✅ conscript:  loyalty_drop = 5 - digit_count(value) (C8:2479)
# ✅ conscript: food_cost = actual // 2 (D1:5FE2/D2:591C LSR A, 日版美版指令指纹确认)
# ✅ train:      D0:SET_ENSHOU → chance=[30,40,40,25,20,5,0], increase=rand(0,2)+4
# ✅ reward:     C5:B60C→AD08, tier-based: +10(charm>=80) or +3(fallback), 10%×2 fail
# ✅ give_food: loyalty_gain = amount//500+1 (C8:59AF ÷10 + C8:59D9 INC, 日版美版指令指纹确认)
# ✅ alliance:   D0:6AB0→C5:BE95, relations/30+charm/20%, +5 relation (ROM-traced batch3)
# ✅ trade:      D0:6AB0→C5:C413, charm>=50?charm/5:0 gold, +3 relation (ROM-traced batch3)
# ✅ threaten:   D0:6AB0→C5:CB2B, (martial+leadership)/2, 3-tier (ROM-traced batch3)
# ✅ spy:        C5:D5FD, intelligence/2 + 30%, expose intel/pop/soldiers (ROM-traced batch3)
# ✅ incite:     C5:D8C2, intelligence/3%, loyalty_drop=rand(0,14)+1 (ROM-traced batch3)
# ✅ sabotage:   C5:DB5C, intelligence/4+10%, development-=rand(0,4)+1 (ROM-traced batch3)
# ✅ peace:      C5:C81E, relations>=-20? +10 relation, 50% base (ROM-traced batch3)
# ✅ gift_officer: C5:CE58, charm/3+20%, loyalty-=rand(0,9)+5=[5,14] (ROM-traced batch3, code updated)
# N/A harvest:   NOT a ROM command - CE:70C5/71D0 is automatic annual processing
```

### turn_manager.py (✅ 全部已更新)
```python
# ✅ 年度经济: _annual_economy() based on CE:853E
# ✅ 每回合: morale+5, food_consumption
# ✅ 叛乱: D0:50BC, 50%, [100,499]
# ✅ 随机事件: D0:52B4 完全追踪 - 6个事件全为负面衰减:
#    30% pop -= isqrt(pop)/5 (C6:5EAC)
#    20% loyalty -1 (C6:67C9)
#    30% development -1 (C6:6373)
#    20% flood_control -1 (C6:6451)
#    100% commerce -1 (C6:652F, 每回合无条件!)
#    25% tech -1 (C6:660D)
# ✅ COM俘虏: D3:6589→D3:6643 COM势力全部释放, 不登用
```

### battle_engine.py (✅ ROM追踪完成, 部分待追踪)
```python
# ✅ 初始士气=75, 训练=75: D3:5EFD LDA #$4B→$7E3C42/$7E3C43
# ✅ 战斗单位: CF:5354 从战略地图复制士气/训练到战斗单位
# ✅ CF:4776值=坐标: $0050(80)=攻方X像素坐标, 非属性值
# ✅ attack/defense栏: 遗留字段 (CA:A362使用combat_power, 不用这些)
# ✅ 移动力: CB:16E8(骑兵=5), CB:16EF(其他=3)
# ✅ 战斗中每回合士气恢复: ROM无此机制 (D1:6944仅战略TAIKI_KAIFUKU调用)
#    Python +1/turn是可玩性添加, 已标注non-ROM
# ✅ 待机命令: CB:3B6A → D1:6824(0,unit) 清除offset $16(state byte), 不清$17(status counter)
#    CB:14AA recovery概率 = (100-leadership)%, 成功→CA:9379清零morale
#    Python +2 morale是可玩性添加, 已标注non-ROM
# ✅ 蓄力/冲锋计数: ROM无独立蓄力系统, Python添加用于可玩性
# ✅ 状态效果系统: ROM使用数值计数器(初始50), 仅通过战斗递减(每击中-7N或-5N)
#    - 状态设置: D1:6930写入$0032(50)到offset $17
#    - 状态递减: CA:6CAD (iter+1)*7, CA:B88E/B8C8/B913 value*5
#    - 无每回合自动递减! 状态持续直到战斗中被打
#    - CA:BDCC: status_ratio = 100*atk_status/(atk_status+def_status) 影响战斗
#    - CA:C28B: status!=0时阻止/修改攻击
#    - C4:62BE纯视觉动画(type 2=混乱, 3=连锁, 4=麻痹)
#    - Python布尔标志+自动清除是可玩性简化, 已标注non-ROM
# ✅ RENKAN火伤: 一次性4096+8192=12288兵损, 无每回合持续伤害
#    Python毒伤DoT是可玩性添加, 已标注non-ROM
# ✅ 俘虏处理: D3:5D0D(攻击胜利→全非君主俘获), D3:6472(防御胜利→defense<pre/2), C9:5BBF(loyalty=0)
# ✅ 城门HP: CF:1E44 base=$41(65)+rand(15), 3段HP → 合计 [195, 237]
# ✅ 攻城判定: C5:BEDC def!=$FF + wall_flag!=0 + soldiers>$0800(2048)
#    Python: 已对齐 $FF sentinel + soldiers 阈值；wall_flag：已建模（City.wall_flag），默认=1（若 defense_level==0xFF 则=0）
# ✅ 骑兵判定: D1:8F3A→D1:E1F0 bitmap, cavalry>=90 (ROM: skill_byte>=90)
```

---

### 15. 战场初始化参数 (D3/C9/CF bank) ★全面更新

#### 初始士气 = 训练 = 75 (D3:5EFD 已确认)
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
Python 端在 `Officer.morale/training` 与 `BattleUnit.morale/training` 中保留战略/战斗镜像，战斗启动会从参战武将复制；缺失来源时才使用 ROM 默认值 75。

#### CF:4776 = 精灵坐标 (非属性值!)
```assembly
; CF:4751-483F: 单位精灵的地图放置位置
; 这些是像素X/Y坐标, 由C0:8003系统API(图块渲染)使用
; 野战: 攻方X=80, 守方X=112, Y=79
; 攻城: 攻方X=idx*2+64, 守方X=min(idx*2+96,106), Y=79
; Misidentified as morale/training in previous session - CORRECTED.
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

#### 移动力 (CB:16E8 已确认)
```assembly
CB:16E0: JSL $D18F3A  ; D1:8F3A读取$7E3DAA技能字节, >>3, 查D1:E1F0表
CB:16E6: BEQ LCB_16EF ; 非骑兵
CB:16E8: LDA #$0005   ; 骑兵 → 5格移动力
CB:16EF: LDA #$0003   ; 其他 → 3格移动力
```

#### 地形移动消耗 (D1:9431 - 复杂系统)
ROM使用3个按兵种分类的地形消耗表: D1:E1FC, D1:E246, D1:E290。
非简单地形→消耗映射。Python简化为六角距离比较。
`calculate_movement_cost()` 在combat.py中是死代码(从未调用)。

#### 骑兵判定 (D1:8F3A 已确认)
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
详见 docs/trace_D1_cavalry.md

#### 攻城判定 (C5:BEDC 已确认)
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
详见 docs/trace_siege_gate.md

#### 城门HP (CF:1E44 已确认)
```assembly
; CF:27DE: PEA $0041 → CF:1E44(base=65)
; CF:1E44: value = base + random(15) = [65, 79] 每段
; 写入5个结构体偏移: $28, $2A, $2C (HP), $2E, $30 (耐久)
; Python: 3段HP之和 = [195, 237]
```

#### 剩余未对齐项
- 地形移动消耗: D1:E1FC/E246/E290 表 (复杂, Python中为死代码)

---

## 汇编文件路径
```
src/system/bank_C0.asm      ← 系统/API/解压
src/game/bank_C1.asm        ← C运行时库 (已充分追踪)
src/game/bank_CE.asm        ← 主循环/TAIKI系列/年度经济 (已追踪)
src/logic/bank_C4.asm       ← 内政命令 (BRK-compiled, 一骑讨已追踪)
src/logic/bank_C5.asm       ← 人事命令 (大部分已追踪: 登用/奖赏/外交/计略)
src/logic/bank_C8.asm       ← 军事命令 (征兵loyalty已追踪, food_cost未追踪)
src/logic/bank_C9.asm       ← 武将数据/读取器 (已追踪)
src/logic/bank_CA.asm       ← 攻击计算 (已追踪)
src/battle/bank_CB.asm      ← 战斗AI (38函数, 退却/计略chain已追踪)
src/battle/bank_CF.asm      ← 战斗机制 (兵种相克/六角距离/初始化已追踪, 部分C-compiled)
src/logic/bank_D0.asm       ← EVERYTURN/战略AI/外交 (已追踪)
src/calc/bank_D1.asm        ← 核心计算引擎 (已追踪)
src/graphics/bank_C7.asm    ← 计略效果 (6函数已追踪)
src/graphics/bank_D2.asm    ← 动画/单位信息
src/data_proc/bank_D3.asm   ← 战斗初始化/俘虏处理 (D3:5D0D/6472/632B已追踪)
```

---

### 26. 俘虏系统 (D3/D0/C9 bank) ★完全追踪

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
      C9:5BBF(0, officer_id) → 忠诚=0  ★重要: 始终忠诚0

释放: D0:13B1(officer) → city=$FF, force=$FF, ruler=$FF
```

#### Python实现 (game_loop.py)
```python
# _capture_city(): 依照D3:5D0D
#   - 全非君主defender → 确定性俘获
#   - 君主 → off.force_id=-1, is_captured=False (逃走)
#   - 登用: loyalty=0 (C9:5BBF)
#   - 兵力: min(300, defense/2 + rand(defense)) (D3:5E3A)

# _capture_defeated_attackers(): 依照D3:6472
#   - 条件: post_def_soldiers < pre_def_soldiers // 2
#   - 仅处理兵=0的攻击武将
#   - 跳过君主

# _officer_capture_menu(): 依照D3:632B
#   - COM: 40%登用 (⚠️待追踪COM路径), loyalty=0
#   - 玩家: 登用/释放选择, loyalty=0
```
详细追踪: docs/trace_capture_system.md



---

### 27. GBA COM 武器补充量 helper 与选择分支 (`0x08017100`/`0x080171A0`/`0x08017254`/`0x08017308`)

这些函数是 `0x08018798` COM 城市命令规划器的武器补充路径。`0x08017100`、`0x080171A0`、`0x08017254` 计算马、弩、强弩可补充量；`0x08017308` 对三者评分、排序并执行补充写回。`0x08018798` 已有 composite surface 串联前缀、各 stage 和 final delegate 到 `0x08018E96` epilogue；`0x0801A2B2` 已闭合该本地 buffer 的 ROM 物化来源，live 非战争 COM executor 已把该 buffer-build surface 接到 `0x0801A084` loop；`0x0200E2D8` policy/resource work 的上游写入已通过 `0x0800FF4A -> 0x0800F2FC -> 0x080607BC` 闭合，并使用 `0x080605DC` 初始化的 `0x08228D34` 权重表。

通用计算:
```
gold_available = 0x0800F244(city)
buyable_by_gold = (gold_available >> 1) / price   ; 0x080CBFB0
return min(quota, buyable_by_gold, need)          ; 0x0806AC84
```

马 `0x08017100`:
```
if 0x080AA514(city, 0x4000) != 0:
  quota = 0x080AA2D4(city)
else:
  quota = 0

0x080AA2D4(city):
  if static_city[city].flags_1c & 0x40:
    return 0xFFFF
  return city_runtime[city].u16_50

price = city_runtime[city].u8_30    ; 0x080A9D48
need = 0x0800F014(city)
```

弩 `0x080171A0`:
```
if 0x080AA7F4(city) == 0:
  return 0

if 0x080AA514(city, 0x8000) != 0:
  quota = 0x080AA394(city)
else:
  quota = 0

0x080AA394(city):
  if static_city[city].flags_1c & 0x80:
    return 0xFFFF
  return city_runtime[city].u16_52

price = city_runtime[city].u8_2e    ; 0x080A9AF8
need = 0x0800F050(city)
```

强弩 `0x08017254`:
```
if 0x080AA7F4(city) == 1:
  return 0

if 0x080AA514(city, 0x8000) != 0:
  quota = 0x080AA454(city)
else:
  quota = 0

0x080AA454(city):
  if static_city[city].flags_1c & 0x80:
    return 0xFFFF
  return city_runtime[city].u16_54

price = city_runtime[city].u8_2f    ; 0x080A9C20
need = 0x0800F08C(city)
```

Python surface:
```
gba_strategic_com_horse_supply_amount_surface_08017100
gba_strategic_com_xbow_supply_amount_surface_080171a0
gba_strategic_com_strong_xbow_supply_amount_surface_08017254
gba_strategic_com_weapon_supply_branch_surface_08017308
```

选择分支 `0x08017308`:
```
amount[0] = 0x08017100(city)    ; horse amount
amount[1] = 0x080171A0(city)    ; crossbow helper amount
amount[2] = 0x08017254(city)    ; strong-crossbow helper amount

weight = [2, 1, 3]              ; table 0x081E1A54
score[i] = u16(amount[i] * weight[i])

order = [0, 1, 2]
for i in 0..1:
  for j in i+1..2:
    if score[order[i]] <= score[order[j]]:
      swap(order[i], order[j])

selected = order[0]
final_amount = 0x080CBFB0(score[selected], weight[selected])
threshold = 0x0806AC84(final_amount, 0x14)
if final_amount < threshold:
  return 0
```

写回:
```
selected 0:
  city.u16_26 += final_amount      ; 0x080A9820
  city.u16_50 -= final_amount      ; 0x080AA358
  gold -= final_amount * u8_30     ; 0x080A9D48 price, 0x080A8608 subtract

selected 1:
  city.u16_24 += final_amount      ; 0x080A9470
  city.u16_54 -= final_amount      ; 0x080AA4D8
  gold -= final_amount * u8_2e     ; 0x080A9AF8 price, 0x080A8608 subtract

selected 2:
  city.u16_22 += final_amount      ; 0x080A9390
  city.u16_52 -= final_amount      ; 0x080AA418
  gold -= final_amount * u8_2f     ; 0x080A9C20 price, 0x080A8608 subtract

0x08008EB0(actor)                 ; set action flag
return 1
```

### 29. GBA 武将属性合计 helper (`0x0800AD5C`)

这个 helper 由 COM 城市命令路径的若干分支复用。它不扫描 `0xFFFF` sentinel，而是只读取调用者传入的 `count` 个 halfword 武将编号；每个武将的得分通过 `0x08008B60(officer, attr_index)` 分发表计算，累计值按 halfword 截断返回。

执行式:
```
total = 0
for i in 0..count-1:
  officer = officer_list[i]
  score = 0x08008B60(officer, attr_index)
  total = u16(total + score)
return total
```

`0x08008B60` 已复刻的属性模式:
```
0x00..0x04 -> effective leadership/martial/intelligence/politics/charm
0x05       -> runtime-A loyalty
0x06       -> officer status category
0x07/0x08  -> runtime-B task-kind high/low nibble transform
0x09       -> profile +0x18 index through 0x0201BA70
0x0A/0x0B  -> profile table values
0x0C       -> runtime-A status bits 4..6
0x0D..0x0F -> three hidden-profile values
0x10       -> ROM age formula, including five special profile values and extended officers
0x11       -> profile +0x14 halfword
0x12..0x29 -> runtime-A capability/item-effect modes
0x2A/0x2B  -> female/male predicate
0x2C       -> profile +0x16 halfword
0x2D       -> runtime-A capability bit 28
0x2E       -> runtime-A status bit 0x80
0x2F/0x30/0x31 -> city lane / owner force / assigned area
other      -> 0
```

ROM 分派证据为 low table `0x081E179C`（`0x00..0x10`）、high table
`0x081E17E0`（`0x11..0x2E`）和三个 direct branch
`0x2F -> 0x08006DC8`、`0x30 -> 0x08006F48`、`0x31 -> 0x08006EBC`。
focused fixture 对 `0x00..0x31` 每个 mode 和越界零返回逐项断言；缺 raw/profile/work
输入时直接拒绝，不生成属性默认值。

`0x0805FF2C` 是已闭合的 item-effect scan；它先读 `0x080074AC(officer)` 物品
bitfield，扫描 32 个 item slot，通过 `0x0805F9A8` 判断持有，再用
`0x0805FE94(slot, stat)` 取最大效果值。当前 ROM item 表对 stat `0x22/0x23`
返回 0，但 `0x08008B60` 的 mode `0x22/0x23` 会照 ROM 路径执行这个 scan。

Python surface:
```
gba_officer_attr_sum_surface_0800ad5c
```

### 30. GBA COM sanzoku timed-task 分支 (`0x08017AC4`)

这个函数是 `0x08018798` COM 城市命令规划器的 sanzoku 相关任务路径。它不直接改写城市 sanzoku 数值，而是估算参与武将数和任务月数，然后通过 `0x080947F4(city, officer_list, 0x02010A10, mode)` 给候选武将盖 timed task。

入口与早退:
```
city = arg0
count = arg1
officer_list = arg2

soldiers = 0x080A8724(city)
sanzoku = 0x080A9218(city)

if soldiers == 0:
  return 0
if sanzoku > 99:
  return 0
```

气候/特殊势力修正:
```
weight = 1
if s16(0x08070CE4()) == 2:
  if 0x080ABC04(city) == 0:
    weight = 2

soldier_scale = 0x08070FB0(soldiers)
```

武将数递减:
```
base = (0x0800AD5C(count, 1, officer_list)
      + 0x0800AD5C(count, 0, officer_list)) // 10

while count > 1:
  score = ((base + count * 3) // soldier_scale) * weight
  if score <= 17:
    break
  count -= 1
  base = (0x0800AD5C(count, 1, officer_list)
        + 0x0800AD5C(count, 0, officer_list)) // 10
```

任务月数估算:
```
max_months = 12 if 0x0800DFA4(city) != 0 else 3
month = 0
last_gain = 0

while sanzoku <= 99 and month < max_months:
  gain = min((((base + month * count) // soldier_scale) + 1) * weight, 17)
  sanzoku = u16(sanzoku + gain)
  last_gain = gain
  month += 1

if month == max_months and last_gain <= 2:
  month = 1
```

写回/任务调度:
```
0x0806AF04(0x02010A10, count, 1)
officer_list[count] = 0xFFFF
0x080947F4(city, officer_list, 0x02010A10, u8(month))
return 1
```

Python surface:
```
gba_strategic_com_sanzoku_task_branch_surface_08017ac4
```

### 30b. GBA COM food-loyalty 分支 (`0x08017D30`)

这个函数是 `0x08018798` COM 城市命令规划器的粮食投入/民忠修正路径。它会在投入有效时直接扣城市粮、提高 city runtime byte `+0x1E` 民忠，并给执行武将设置行动标记；若民忠路径收益不足，且存在可用尾部候选武将，则会转入 `0x08016AD0` 粮资源 branch。

入口与阈值:
```
city = arg0
count = arg1
officer_list = arg2

head = [0x0201069E]
profile_value = 0x0800837C(head)
loyalty_threshold = u16(80 - profile_value)
loyalty = 0x080A8FE8(city)
```

基础投入金额:
```
for each candidate officer:
  if loyalty < loyalty_threshold:
    metric_d = 0x080AB754(city)
    metric_b = 0x080AB540(city)
    food = 0x080A8644(city)
    metric_delta = 0x08071590(metric_d, metric_b)
    amount = 0x08071590(food, metric_delta)
  else:
    soldiers = 0x080A8724(city)
    amount = 0x0800F278(city, soldiers, 1)

  if amount > 2000:
    amount = 1000
  else:
    amount = amount // 10 + 0x08071500(amount >> 2)
```

民忠增量与投入上限:
```
actor_charm = 0x08006C64(actor)
head_charm = 0x08006C64(head)
charm_floor = max(actor_charm + (head_charm >> 2), 1)

population_score = 6 * isqrt(population) + 1
climate_divisor = 5 if s16(0x08070CE4()) == 2 and 0x080ABC04(city) == 0 else 10

loyalty_gap = max(80 - loyalty, 0)
scaled_population = u16(population_score * (100 // climate_divisor))
amount_limit = 0x0807104C(loyalty_gap, scaled_population, charm_floor)
amount = min(amount, amount_limit)

loyalty_gain_scaled = 0x080710A0(u16(amount * climate_divisor), charm_floor)
loyalty_gain = loyalty_gain_scaled // population_score
```

写回:
```
if loyalty_gain > 1:
  new_loyalty = 0x08071148(loyalty, loyalty_gain, 80)
  0x08008EB0(actor)
  0x080A86E8(city, amount)
  0x080A900C(city, new_loyalty)
  return 1

if loyalty < loyalty_threshold and tail candidate exists and tail is actionable:
  0x08016AD0(city, tail_actor, 0x0800E4F4(...))
  return result

return 0
```

`0x080A900C(city, value)` 是本路径的 city people-loyalty setter：先经 `0x080A8188(city)` 取 city runtime 指针，直接写 byte `+0x1E = value`，再执行 `0x080AB080(city, 0x0011)` 清对应 report/cache flag。

Python surface:
```
gba_strategic_com_food_loyalty_branch_surface_08017d30
gba_city_people_loyalty_setter_surface_080a900c
```

### 31. GBA COM 城市政策 branch/setter 与月度费用 helper (`0x080180D8` / `0x080A9EA8` / `0x0801D934`)

`0x080180D8..0x08018798` 属于 `0x08018798` COM 城市命令规划器的城市政策相关子路径。当前 Python surface 已锁定它的 BL window、关键 RAM/literal 和下层 helper 连接；相关低层 getter/setter/clear helper、候选排序 callback 和 branch body 选择/执行逻辑均已闭合。

已确认的 branch 数据面：
```
0x0200E2D8 city-policy work table, stride 0x22
0x0201069C current force byte
0x020106A8 candidate officer halfword buffer
0x0800B3D5 candidate sort callback pointer
0x0801D934 city-policy monthly cost helper
0x080A9E70 city-policy runtime field getter
0x080A9F98 city-policy officer slot getter
0x080A9FDC city-policy officer slot setter
0x080AA070 city-policy officer slot clear/refund helper
0x080A9EA8 city-policy runtime field setter
```

`0x080A9E70(city, domain)` 读取 `city_runtime + 0x32 + domain * 2` 的 halfword。`0x080A9F98(city, domain, slot)` 读取 `city_runtime + 0x3A + domain * 4 + slot * 2` 的 halfword。

`0x080A9FDC(city, domain, slot, officer)` 是已闭合的 lower setter：它先经 `0x080A8188(city)` 取 city runtime 指针，再定位 `city_runtime + 0x3A + domain * 4 + slot * 2` 的 halfword 槽。槽内旧值不是 `0xFFFF` 时，先执行 `0x0800727C(old_officer, 0xF0)`；随后执行 `0x0800727C(officer, domain)`，最后把新 `officer` 写入该 halfword 槽。

`0x080AA070(city, domain, slot)` 是已闭合的 lower clear/refund helper：它读取同一 officer slot，旧值不是 `0xFFFF` 时执行 `0x0800727C(old_officer, 0xF0)`；若清的是 slot 0 且 slot 1 非空，则把 slot 1 前移到 slot 0，再清 slot 1。两个 slot 都为 `0xFFFF` 后，它通过 `0x080A9E70` 读取当前 policy halfword，经 `0x080A85C4(city, value)` 返还为城市金，再调用 `0x080A9EA8(city, domain, 0)` 清 policy halfword。

`0x080A9EA8(city, domain, value)` 是已闭合的 lower setter：它先经 `0x080A8188(city)` 取 city runtime 指针，然后把 `value` 以 little-endian halfword 写入 `city_runtime + 0x32 + domain * 2`。它是直接半字写入，不做 mask 合成。

`0x0801D934` 根据政策类别读取当前城市数值，扫描候选武将列表，累加 runtime-B 进度字节，并用政治合计、前两名武将相性距离和当前政策值计算本月费用。

`0x0800B3D4` / Thumb callback pointer `0x0800B3D5` 是本 branch 对
`0x0800BEF4(0x020106A8, 0x0800B3D5, 0)` 使用的候选排序评分函数：
```
score = u16(0x08006D3C(officer) + 0x08007E4C(officer))

if 0x08008E84(officer) != 0:
  score = u16(score - (score >> 2))

return score
```
排序为降序，分数相同时保持原候选顺序。

`0x080180D8(city)` 执行顺序：
```
work[0..3] = halfwords from 0x0200E2D8 + city * 0x22 + {8,10,12,14}

for domain in 0..3:
  0x080AA070(city, domain, 1)
  0x080AA070(city, domain, 0)

base_value = 0x0800E4F4(city)
soldiers = 0x080A8724(city)
```

随后按 ROM gate 调整四个政策 work 值：金预测不足时提高商业优先，粮预测不足时提高开发/治水优先，仅一城势力提高商业和开发优先，城市 class 为 3 且 `0x0200E890+city*0x0C+8 == 0` 时提高技术优先。四类政策分数分别受城市当前值 cap 限制：开发/商业/技术当前值大于 `199` 时分数为 `0`，治水当前值大于 `99` 时分数为 `0`。

分数排序后，branch 构造 `0x020106A8` 候选武将表，调用 `0x0800BEF4`
加 `0x0800B3D5` 降序排序，然后计算金剩余
`0x080169B0(city, soldiers, 0x10)`。每个非零政策分数最多取两个候选武将：
```
monthly = 0x0801D934(city, domain, selected_officers + [0xFFFF])
investment = u16(monthly + min(gold_surplus // 10, 100)
                 + 0x08071500(min(gold_surplus >> 2, 1000)))

resource = 0x080A8564(city) if score > 0xFFFD else gold_surplus

if investment < resource:
  0x080A9EA8(city, domain, investment)
  0x080A8608(city, investment)
  gold_surplus = 0x08071590(gold_surplus, investment)
  advance candidate pointer by selected count
else:
  0x080AA070(city, domain, 1)
  0x080AA070(city, domain, 0)
```
候选为 `0xFFFF` 时跳过该政策；投资失败不会推进候选指针。

政策类别表 `0x081E2374`:
```
0 -> 0x080A8A34(city)   ; city_runtime.u8_19 development
1 -> 0x080A8B58(city)   ; city_runtime.u8_1a flood control
2 -> 0x080A8C7C(city)   ; city_runtime.u8_1b commerce
3 -> 0x080A8DA0(city)   ; city_runtime.u8_1c tech
```

候选扫描:
```
count = number of halfwords before 0xFFFF
progress_sum = 0

for each officer before 0xFFFF:
  progress_sum = u16(progress_sum + 0x08007E4C(officer))
```

`0x08007E4C(officer)` 读取 officer runtime-B byte `+0x06`。`progress_sum` 在本 helper 中会被计算，但不会进入最终返回值。

费用公式:
```
current = getter_table[domain](city)

if count > 1:
  pair_metric = 0x080090AC(officer_list[0], officer_list[1])
else:
  pair_metric = 75

politics_sum = 0x0800AD5C(count, 3, officer_list)
compat_term = 0x080CBB6C(75 - pair_metric, 3)

return u16(count * 90 + 70 - politics_sum - compat_term + (current >> 2))
```

Python surface:
```
gba_strategic_com_city_policy_branch_call_window_surface_080180d8
gba_strategic_com_city_policy_branch_surface_080180d8
gba_strategic_com_city_policy_field_getter_surface_080a9e70
gba_strategic_com_city_policy_officer_slot_getter_surface_080a9f98
gba_strategic_com_city_policy_officer_slot_setter_surface_080a9fdc
gba_strategic_com_city_policy_officer_slot_clear_surface_080aa070
gba_strategic_com_city_policy_field_setter_surface_080a9ea8
gba_strategic_com_policy_monthly_cost_surface_0801d934
```

### 32. GBA COM 资源平衡分派壳体 (`0x08011BE8`)

这个短函数属于 `0x08019FA8..0x0801A120` direct-callee surface。当前已闭合的是
ROM 分派控制流本身；`0x080106BC` 已执行到 area-task helper，
`0x080109B0` 已执行到 child-B scan shell，`0x08011568` 已执行到 bitmask
shell，`0x08011838` 已执行为 prisoner-return/exchange packet：它通过
`0x0800DBC8` 构造使者候选，通过 `0x080117E4` 选择目标势力，通过
`0x08095880`/`0x0809FE40` 重置 `0x0200EA94`，再用 `0x080116A4` 与
`0x08011744` 选择返还/交换俘虏，写入 packet 字段，执行 `0x080A0C98(5)`，
非特殊目标用 `0x0809C488(0) == 0` 判定成功，特殊势力谈判通过已建模的
`0x0809DCCC(1)` packet 记录 UI pending trace，并落地 `0x08060BB4`/`0x08060B68` 关系尾。
`0x080109B0` 的本地随机武将 selector
`0x08010814`、邻城目标 helper `0x08010B08`、招募 helper `0x080108DC`、招募解析核心
`0x0809A560`、以及 mole 概率 helper `0x0800C244(target)`
已闭合为可执行 surface；recruit-used 迁移 wrapper
`0x0800A2AC -> 0x0800A0BC` 的 mode `0/1/3` 路径已执行到
`0x08009640`/`0x08009AF8`/`0x08009C04` 移除、owner/loyalty/runtime-B 清理、
以及 `0x08009924` 城市插入；mode `0` 包含 `0x08009590` 链头职类替代选择。
`0x08009F88` 的 mode `0` 分数为
`min(u16(100 - ((loyalty >> 2) + profile_distance)), 100)`，mode `1/2/3` 为
`min(u16(100 - ((profile_distance + 20) // 2)), 100)`；ROM jump table
`0x08009FE8..0x08009FF4` 分别指向 `0x0800A004/0x0800A020/0x0800A020/0x0800A020`。
当前 wrapper 未授权 mode
`2`，Python 明确拒绝。资源平衡 child path 中的本地俘虏随机
selector helper 也已闭合：`0x080116A4` 和 `0x08011744` 从城市链俘虏候选表
`0x020106A8` 选择武将，`0x080117E4` 从 `0x020109F6` 选择候选势力。

分派顺序:
```
force = *(u8*)0x0201069C

if 0x080615D0(force) == 0:
  0x08011838()

if 0x0801A930(force) == 0:
  0x080109B0()

if 0x0801A930(force) == 0:
  0x080106BC()

if 0x080615D0(force) == 0:
  0x08011568()

return
```

`0x080615D0` 是特殊势力 gate，普通势力会走前后两个非特殊子调用。
`0x0801A930` 被 ROM 连续调用两次；两个结果分别控制
`0x080109B0` 和 `0x080106BC`。Python surface 保留两次 precheck 的独立
trace，测试中也允许显式注入两个结果以锁定分支组合。`0x080106BC`
已经可执行：先用 `0x08061704`、`0x0806180C`、`0x0806AC84` 计算
`90/50/10` 阈值，再沿当前势力城市链过滤 `0xFF`、selected-special
和 blocked 城市，按居民数、`0x08071468(threshold)`、以及
`0x0200E2D8 + city*0x22 + 0x12` 决定是否进入 `0x0801055C(city)`。
`0x0801055C` 通过 `0x0800DC88` 选候选武将，通过
`0x0801B220(current_force, area, 0)` 找空区域，经 `0x08071500` 选择区域
和 `3..7` 的任务月数，最后执行 `0x08008EB0`、`0x0801C87C(officer,7,month)`
和 `0x08006EFC(officer, area)`。
`0x08010814(city, alternate_city, selector_flag)` 也已闭合为可执行 helper：
selector flag 非零时调用 `0x0800A9E4(0x000F, alternate_city, 0x020106A8)`，
selector flag 为零时依次追加 `0x0800A9E4(0x0040, city, 0x020106A8)` 和
`0x0800A9E4(0x0080, city, 0x020106A8)`；候选为空返回 `0xFFFF`，否则经
`0x08071500(count)` 选择 `0x020106A8` 中的候选，并用 `0x08009040` 拒绝
所属势力 raw `+0x00` 首将。
`0x080109B0()` 已闭合为可执行 scan shell：先按 ROM 公式计算 `90/50/10`
阈值，其中第一段使用 `row0 < min(city_count, 5) * 2`，然后从
`0x08060A40(current_force)` 开始沿 `0x080A821C(city)` 扫当前势力城市链。每座城依次
经过 `0x080ABC34` selected-special gate、`0x080AA790` blocked gate、
`0x080ACA08(city) > 1` 居民 gate、低居民分支的 `0x08071468(threshold)`、
主分支的 `0x08071468(threshold)`、以及
`0x0200E2D8 + city*0x22 + 0x12 > 0x2000` work gate；命中后调用
`0x080108DC(city)`。该调用不再由 Python 测试开关控制；live caller
`0x08011C14` 到达此分支时必定执行 helper，显式 helper result 只用于 isolated fixture。
`0x080108DC(city)` 已闭合为招募 helper shell：先通过
`0x08010814(city, city, 0)` 选 actor，再通过
`0x0800DC88(city, 3, 0x10, 0x14, 1, 0x020106A8)` 建 target 候选；任一为空返回
`0`。`0x0809A560(target, actor, 0, 0, 0)` 默认执行已闭合招募解析核心：
`path_flag == 0` 时先检查目标 `0x08008F24` 策略/mole 标志，命中后按
`0x08007110(target)` 与 `0x08006F48(actor)` 同势力、`0x08009070(actor)` 特殊势力、
或已闭合 `0x0800C244(target)` 概率分支决定成功；非 mole 分支先测
`0x0800BFB4(target, actor_force)`，再经 `0x080071E0` 与 `0x0809A398` hard-fail gate，
最后用 `0x08099F5C` 分数、`0x08008F78` bonus、`0x08071148` 封顶和
`0x08071468` 随机判定。`0x0800C244(target)` 先取
`0x08006DC8(target)` 目标城和 `0x08070CE4()` climate；climate 为 `2` 时扫描
`0x080A827C(city) -> 0x08006880(officer)` 城市武将链，若发现
`0x08008F24(officer)` 且 `0x08007110(officer)` 等于目标所属
`0x08006F48(target)`，立即返回 `0`；否则用 `0x080ABCD4`/`0x080ABD14` 的
有效君主/代表武将智力、城市 runtime `+0x0C` 武将智力、`+0x0E` 武将政治，经
`0x0806ACB8` 求支援分。climate 非 `2` 时用有效君主智力经
`0x080710A0(value, 0x50)` 得支援分。随后取 `0x0800B004(target, 0)` 的目标
max5 分和 `0x0800827C(target)` profile family：family 非零或 max5 大于 `0x59`
时返回 `0x08071590(100, max(support, max5))`；max5 大于 `0x4F` 时返回
`0x08071590(100, 0x080710A0(support, max5))`；否则返回
`0x08071590(max5, support >> 1)`。解析结果为 `0` 时通过
`0x08008EB0(target)` 标记目标并返回 `1`；
非零结果则按 `0x08007C38(actor)` 选择 `0x0800A2AC(actor, city, mode)` 的 mode
`3` 或 `1`；这两条 recruit-used 迁移路径直接执行 `0x0800A2AC -> 0x0800A0BC`。
`0x08010B08(city)` 也已闭合为可执行 helper：依次扫描六个
`0x080AAACC(city, slot)` 邻城槽，跳过 `0xFF`、`0x080AA7C8` 判定为无效的
城市、`0x080A8960` 判定为同势力的城市，以及 `0x080ACA08` 居民数不大于
`1` 的城市；命中时返回第一个邻城 ID，没有命中则返回 `0xFF`。
跨归属 COM 入口 `0x08015E20 -> 0x0801621C -> 0x08010BA4` 也已闭合：它先从
本城候选取得发起武将和 current city，再由 `0x08010B08` 选择异 owner 且驻将数
大于一的邻城，由 `0x08010814(current, selected, 1)` 选择邻城被登用武将，按
`min(0x0800F244(current) >> 1, 1000)` 取携金上限，并调用
`0x0809A560(本城发起武将, 邻城被登用武将, mode, 1, carry_gold)`。成功时调用
`0x0809ACA0(selected, 邻城被登用武将, current)`、扣本城金并做 bitmask；失败时
跳过三者，但两者最终都 action-mark 本城发起武将并返回 `1`。`0x0809ACA0` 的
城市转属特例要求 selected city selector count 等于一，与 `0x08010B08` 的驻将数
大于一 gate 互斥，因此该 COM 入口只迁移武将，不取得该城。

城市 owner 公共写入 `0x080AC004(city, new_owner)` 已闭合到完整 direct-caller
surface。公共顺序是 `0x080A8960` 取旧 owner；有效旧 owner 经 `0x080ABFA4`
移除旧势力城市链；再经 `0x080ABFD4` 追加新势力城市链、`0x080A8990` 写 city
`+0x18`、`0x080AA5A4(city, 0x0800)` 清 `+0x56`，最后对旧/新 owner 各调用一次
`0x080C0F04(owner, city, 1)`。七个 direct caller 为：

- `0x0800997E`：共享 `0x08009924(city, officer)` 首将插入无主空城分支；先要求
  `0x080A827C(city) == 0xFFFF` 与 `0x080AA7C8(city) != 0`，new owner 来自
  `0x08006F48(officer)`。`0x08009924` 的 17 个 direct caller 分属武将迁移、
  登用、俘虏逃亡/交换、旗揚げ、战后安置、周期事件、剧本设置/读取和俘虏外交。
- `0x08051FC2`：旗揚げ pending city，new owner 为 `0x0201069C` 当前势力。
- `0x080666DA`：周期叛乱立即独立；city 为 `0x08066680` arg0，new owner 为
  `0x020109F6[0]` 经 local `+0x14`。
- `0x0806712E`：周期叛乱战斗胜利；city 来自
  `0x08006DC8(rebellious_officer)`，new owner 为 `0x020109F6[0]` 经 local
  `+0x34`；失败文本进入逃亡分支且不调用 `0x080AC004`。
- `0x0808B794`：战后 `0x0200F450[5] == 1` 的 mode-3 攻方胜利；city/new owner
  分别从 `0x0201C201/0x0201C1FC` 取得，二者由 `0x0808DA40` 按 battle result
  staging。守方胜利不转属。
- `0x0809AD7E`：`0x0809ACA0` 的旧 `0x0100`、selector-count-one 登用特例；
  new owner 为 `0x080A8960(current_city)`。此分支在 `0x08010BA4` COM 入口因
  目标驻将数大于一而不可达。
- `0x080A0764`：`0x0809E87C -> 0x080A0560` 劝告成功后的逐城吞并 apply。

`gba_city_owner_transfer_caller_families_surface_080ac004()` 固定上述地址、参数、
gate 与事件身份；五个共享上层 apply 现在也已可执行。focused audit 固定七个 caller、
共享 `0x08009924` 的 17 个 caller、上层 xref、函数体哈希、叛乱文本，以及下列
状态/RNG 规则：

- `0x08051F80` 沿 force 首将的 live `0x08006880` 链逐名调用 `0x08009924`，再消费
  `force+0x2A..+0x34` 金、粮、兵、山贼、土木 payload；各字段写回后清零，只在
  成功支生成 `force_flag_raised`。
- `0x08066944` 先由 `0x08062234(mask=1)` 要求空闲势力槽，再按城市扫描首将。
  `status & 0x0400` 是 forced 候选；普通候选要求 profile `0x0800837C > 10`、
  忠诚 `<=69`、profile `0x080082F4 <= 9`，随后消费 `rand(2)` 并以
  `(roll+1)*profile+20` 进入 `0x08071468`。`0x08066BBC` 固定做 100 次交换，
  每次两个 `rand(43)`，`0x08066C54` 取洗牌序的第一名并执行 `0x08066680`。
- `0x08067474` 只枚举每城首将之后、`status & 0x0400` 且无 strategy flag 的武将；
  `0x080675AC` 用一次 `rand(candidate_count)` 选择。`0x08066D8C` 以 rebel/defender
  统率和按魅力分得的兵力判断胜负：
  `rebel_share=muldiv(city_soldiers,rebel_charm,total_charm)`，
  `defender_share=city_soldiers-rebel_share`，仅当 rebel_share 和 rebel leadership
  分别不小于守方时胜利。胜利转属城市并把民忠乘 `75%`；失败不改 owner，把土木和
  民忠各乘 `85%`，叛军沿相邻城逃亡。开始、胜利和原作有文本的失败支分别生成
  `periodic_rebellion_battle_started/result`。
- `0x0809ACA0` 只在旧状态 `0x0100` 且原城 selector count 等于一时连同城市转属，
  实际转属才生成 `recruit_single_resident_city_transfer`。
- `0x080A0560` 从目标势力首城开始，在变更前保存 `0x080A821C(city)`；每城先清俘虏链，
  再沿 live 武将链处理间谍/type/item/runtime-B/owner。每名武将严格消费一次
  `rand(20)`，忠诚写为
  `u16(100-rand20-(isqrt(profile_distance*90)>>1))`，且所有 mutation 后才读取下一
  武将。四领域、每领域两个 policy slot 按 `0x080A9F98 -> 0x080AA070` 顺序清除；
  slot-0 清除会把 slot-1 压入 slot-0，所以 `[A,B]` 变成 `[B,FFFF]`。逐城执行
  `0x080AC004` 后由 `0x080658D4` 退场目标势力；ROM 不在此尾部做猜测的全表关系、
  同盟或贸易清理。

季度入口为 `0x08062F3C -> 0x08062F52`，门是 `current_month % 3 == 1`；
`0x08069A9C` 在 `0x0806632C` prepass、两种叛乱后顺序调用十四个事件 helper：
`0x080678E8/0x08067D28/0x08067D98/0x08068370/0x080687FC/0x08068B30/
0x08068F6C/0x08069000/0x080691B0/0x080692FC/0x08069344/0x080695C8/
0x08069644/0x080699F8`。完整根链已经接入生产月循环并整体替换旧 SFC 月度事件 pass；
玩家继承人/太守选择必须显式提供，不能用默认选择改变原始事件顺序或 RNG 消耗。

季度根的可执行公式与状态转换：

- `0x0806632C -> 0x080662C8 -> 0x08065C78` 依次扫描每城 slot-5、slot-6、俘虏、
  在职链，再扫描放浪势力和特殊势力尾链；每项先保存 live next。寿命系数取 runtime-A
  `+0x10 bits 4..6`，阈值 `35 + 5*coefficient`，达到阈值后概率为
  `5*(age-threshold)+5`；大于 `100` 直接命中且不耗 RNG，等于 `100` 仍调用
  `0x08071468(100)`。`0x08066010` 的死亡分支统一调用 `0x0800A2F0`；已安置武将先经
  `0x0800A408 -> 0x08009640` 从城市链摘除，势力首将再经
  `0x0800A42E -> 0x08065A9C` 继承，最后 `0x0800A456 -> 0x08007210` 写 type `7`。
  玩家选择由 caller 显式提供，COM 取稳定降序评分首项，无继承人时按原分支中立化/退场。
- `0x080678E8` 对有主、非 blocked、民忠不高于 `59` 的城市以
  `(100-loyalty)//2` 判定，43 城工作表固定做 100 次双随机交换，最多处理 5 城。民忠
  减半、兵减 `1/10`、人口大于 499 时变为 `population*95//100+1`，开发/商业分别乘
  `(80+rand(10))%`。
- `0x08067D28` 只扫描城首将之后的在职链；年龄大于 44、无伤、状态合格且势力有效的
  武将以 1% 入候选，固定洗牌后最多 10 人，各写 `rand(7)+1` 伤病。
- 疫病概率表 `0x081F6A22=(10,15,15,25)`；旧疫病城按每邻城 50% 传播后清源 flag，
  无旧疫病时命中季度概率后重复扫描直至产生 1..3 个初发城。城市资源和武将伤病按
  `0x08067EF8` 顺序写回；`0x08067D98` 仅第一季度清 flag `0x0001`。
- 蝗灾资源系数表 `0x081F6A2A=(85,80,75)`，入口概率表
  `0x081F6B0C=(15,20,30,0)`；旧灾城从原邻接表随机传播并清源 flag，末季度跳过。
  开发乘 `(factor+rand(5))%`、民忠乘 `(90+rand(5))%`，非 blocked 城粮乘 factor。
- 台风只在第二季度且 `0x08071468(75)` 未命中时发生：从 `rand(43)` 起沿原邻接表最多
  10 步，拒绝已带 `0x0008` 的邻城时仍按原邻接数重复取模，第 6 步起每步再判 50%。
  台风按治水值降低开发/商业/技术/人口/兵；势力名模板 `467/468` 由
  `0x0806AC00` 的原 ROM 名称字节长度 `<=7` 分流。
- 洪水同在第二季度；已有台风 flag 时入口阈值 20，否则 40。`rand(8)` 选择
  `0x081F6B4C` 八个区域之一，按 `0x08068BDC` 和治水值降低开发/商业/技术/人口/兵，
  再以 `flood_control*(85+rand(5))//100` 写治水。
- 七月丰收先清 `0x020101B0`，`0x08071468(65)` 未命中才置 latch；对无灾害 flag
  `0x000E` 的城市固定洗牌，每轮逐城判 20%，一轮命中超过 4 城才结束，并为命中城写
  flag `0x0040`、卖价 `15+rand(3)`、买价 `7+rand(3)`。歉收仅在 latch 为零且
  `0x08071468(80)` 未命中时执行，重复扫描直到至少一城命中，写 flag `0x0080`、卖价
  `11-rand(3)`、买价 `3-rand(3)`。
- `0x080692FC` 在第三季度清 `0x000C`，`0x08069344` 在第四季度清 `0x00C2`。
  `0x080695C8` 对非君主城首将魅力大于 84、民忠大于 80 的城市固定洗牌并逐城判 12%，
  首个命中城增加兵 `rand(6)+5`、粮/金各为兵的两倍、土木 `rand(5)+5`、山贼
  `rand(4)+3`。
- `0x08069644` 只在第三季度结算粮收/消耗；丰收/歉收 flag 分别把收入变成 `3/2` 或
  `1/2`。粮不足时清粮、按缺口 `//10` 减兵，并沿 live 在职链处理忠诚和 20% 出奔；
  没有默认资源补足或默认逃亡目标。`0x080699F8` 刷新 `0x0200E278` 四条特殊势力记录，
  只对 `record+0x06 != 0` 的势力逐普通势力消费 `rand(4)`，关系增加
  `rand(4)+0x08070CE4` 并封顶 100。

一月年度根为 `0x08062F5E -> 0x0806AA30`，且在同月季度根之后执行。六段固定顺序是
`0x08069AF4/0x08069E2C/0x08069E94/0x0806A790/0x0806A920/0x0806A9D4`：
薪俸不足扣兵并沿 live owned 链扣忠诚/判 20% 出奔；43 城人口各增 `2..4%`、封顶
`30000`；eligible 武将仕官计数加一；按 `0x081F6D10/0x081F6D28` 六剧本表处理
`(296,235,200,160,114,60)` 条登场记录；仕官计数可被 3 整除者忠诚增加 `1..2`；有效城
民忠增加 `1..2`、封顶 100 并清 `0x0011` flag。完整公式、模板和失败支以唯一事实源
第 7.7 节为准。每月固定尾 `0x0807EFDC` 已按第 7.8 节闭合为徐庶/三顾茅庐、貂蝉、
洛阳皇帝与反董卓联合四组特殊事件；它不执行通用税收或粮收。
`0x08011568` 已闭合为 child-D shell：读取 `0x0201069E` 后通过
`0x080085C0(head, 0x32)` 计算入口概率，并用 `0x08071468` gate；命中后
扫描武将 id `1..400`，逐个执行 `0x08006F48`、`0x080071E0`、
`0x08007CBC`、以及已解码的 `0x08007C38` 状态 `0x0200` gate，合格者
执行 `0x080103B4(officer)` 并 OR 入返回 bitmask。随后调用已解码的
`0x0801115C` force-bitmask shell，再从 `0x08060A40(current_force)` 开始沿
`0x080A821C(city)` 扫当前势力城市链，OR 入显式 `0x080113C0(city)`
bitmask。`0x08010D40` 已闭合为道具选择器：读取 `0x0201069E` 主武将，
跳过 `0x0201345C+0x0E+slot*4` 字节为 `1` 的道具槽，通过 `0x0805F9A8`
测试主武将是否持有该槽位，从 `0x082197C0` 读取 20 字节道具记录，对
`0/1/2`、`4`、`5` 三类各保留一个代表槽位，只把同类重复道具加入候选表；
没有重复候选时返回 `0xFFFF`，否则返回 `candidates[0x08071500(count)]`。
`0x08010ED8` 已闭合为目标武将选择器：无效道具槽返回 `0xFFFF`，否则扫描同势力
武将，经 owner/summary/status gates 过滤，再按道具类型用 ROM mask 排除已持有同组
道具者；`0/1/2` 类按智力排序且需大于 `0x4F`，`4` 类按武力排序且需大于
`0x4F`，`5` 类按统率+武力排序且需大于 `0xA9`。`0x0801115C` 可执行该道具
选择器和目标武将选择器，也可接受显式选择结果：任一选择器返回 `0xFFFF` 则返回
`0`；否则执行 `0x0805FAF8(item, officer)`，读取 `0x0805FE94(item, 5)`，
经 `0x08007028(officer, delta)` 增加忠诚，再经 `0x08007A0C(officer,
0x8000)` 置 runtime-A 状态位并返回 `1`。`0x080103B4` 已闭合：它依次测试
`0x0800C158`、`0x0800C1AC`、`0x0800C1F0` 三个谓词，经 `0x08071500`
阈值分支后通过 `0x08007210` 写 runtime-A 类型 `2`、`3`、`1`，必要时写城市
runtime `+0x0C`/`+0x0E`，并经 `0x08007028` 增加忠诚。`0x080113C0`
已闭合为可执行 helper：它调用 `0x080111E8(city, 0x020106A8)`，其中本地
`0x0809B6D0` 会物化 `0x0800A9E4(0x10, city)` 候选，并拒绝哨兵、
`0x08009040` 所属势力 raw `+0x00` 首将和 runtime-A `0x4000`；随后按 mode `5`
排序，并应用 `0x08071500` 限制和 `0x080085FC`/`0x08006FC8` 忠诚门槛。
`0x080113C0` 再从 `0x0800F244`、`0x080CBFB0`、`0x0806AC84`、
`0x08071500` 计算每个候选的花费，用 `0x080ABCD4`/`0x080ABD14`
魅力和 `0x080090AC` profile 距离推导忠诚增量，只对 `0x02010A10`
标记的条目执行 `0x08007028` 与 `0x08007A0C(0x4000)`，并经
`0x080A8608` 扣除城市金。缺少必需的 `0x02010A10` marker mirror 时，
Python trace 保留 pending native block 且不伪造 `return_value`。

Python surface:
```
gba_strategic_com_city_resource_balance_dispatch_surface_08011be8
```

### 32a. GBA COM 俘虏候选武将随机选择 helpers (`0x080116A4` / `0x08011744`)

这两个 helper 都接收持有俘虏的势力作为 `arg0`，沿该势力城市链扫描俘虏，
把候选武将 halfword ID 写入 `0x020106A8`，没有候选时返回 `0xFFFF`，
有候选时通过 `0x08071500(count)` 随机返回一个候选武将 ID。

两者的差异只在目标俘虏所属势力来源：

```
0x080116A4: prisoner_force = *(u8*)0x0201069C
0x08011744: prisoner_force = *(u8*)(0x0200EA94 + 1)
```

共享控制流:
```
city = 0x08060A40(holder_force)
count = 0

while city != 0xFF:
  count += 0x0809EBB8(city, prisoner_force, 0x020106A8 + count * 2)
  city = 0x080A821C(city)

if count == 0:
  return 0xFFFF

index = 0x08071500(count)
return *(u16*)(0x020106A8 + index * 2)
```

已锁定 ROM 细节:
```
0x080116A4 BL window:
  0x080116B4 -> 0x08060A40
  0x080116E2 -> 0x0809EBB8
  0x080116F6 -> 0x080A821C
  0x08011720 -> 0x08071500

0x08011744 BL window:
  0x08011754 -> 0x08060A40
  0x08011782 -> 0x0809EBB8
  0x08011796 -> 0x080A821C
  0x080117C0 -> 0x08071500

literals:
  0x08011700 -> 0x0201069C
  0x08011704 -> 0x020106A8
  0x08011714 -> 0x0000FFFF
  0x08011734 -> 0x020106A8
  0x080117A0 -> 0x0200EA94
  0x080117A4 -> 0x020106A8
  0x080117B4 -> 0x0000FFFF
  0x080117D4 -> 0x020106A8
```

Python surfaces:
```
gba_strategic_com_prisoner_current_force_random_officer_selector_surface_080116a4
gba_strategic_com_prisoner_packet_force_random_officer_selector_surface_08011744
```

### 32b. GBA COM 俘虏候选势力随机选择 helper (`0x080117E4`)

这个 helper 被 `0x08011BE8` 的资源平衡 child path 调用，用于从
`0x0809EC70(current_force, 0x020109F6)` 写出的候选势力 byte buffer 中随机取一个目标势力。

控制流:
```
current_force = arg0
count = 0x0809EC70(current_force, 0x020109F6)

if count == 0:
  return 0xFF

index = 0x08071500(count)
return *(u8*)(0x020109F6 + index)
```

已锁定 ROM 细节:
```
BL window:
  0x080117F8 -> 0x0809EC70
  0x08011818 -> 0x08071500

literals:
  0x0801180C -> 0x020109F6
  0x08011828 -> 0x020109F6
```

Python surface:
```
gba_strategic_com_prisoner_force_random_selector_surface_080117e4
```

### 33. GBA COM 资源平衡评分 helper (`0x08011C54`)

这个 helper 由 `0x08012B74` 城市缓冲排序/评分路径调用。它不执行资源写回，
只从城市当前兵、金、粮和 `0x0200E890` city-category work row 计算一对
positive/negative 分数，再通过 ROM halfword 表映射为返回值。

兵力分支:
```
positive = 0
negative = 0

soldiers = 0x080A8724(city)
row8 = *(u16*)(0x0200E890 + city * 0x0C + 0x08)

if row8 == 0:
  positive = u16(positive + soldiers)
else:
  soldier_floor = 0x0800E77C(city)
  shared_target = 0x0800E4F4(city)

  if soldiers > shared_target:
    positive = u16(positive + soldiers - shared_target)
  elif soldiers > soldier_floor:
    negative = u16(negative + asr32(shared_target - soldiers, 2))
  else:
    negative = u16(
      negative
      + (soldier_floor - soldiers)
      + asr32(shared_target - soldier_floor, 2)
    )
```

金粮分支:
```
gold = 0x080A8564(city)
gold_target = 0x0800EA2C(city)

if gold > gold_target:
  positive = u16(positive + asr32(gold - gold_target, 2))
else:
  negative = u16(negative + asr32(gold_target - gold, 2))

food = 0x080A8644(city)
food_target = 0x0800ECA0(city)

if food > food_target:
  positive = u16(positive + 0x080CBB6C(food - food_target, 0x14))
else:
  negative = u16(negative + 0x080CBB6C(food_target - food, 0x14))
```

表映射与返回:
```
limit = *(u16*)0x081E4E2A       ; 0x0800
table = 0x081E4E2C              ; 0x0800 halfwords

map(score):
  index = score if score < limit else limit - 1
  return u16(*(u16*)(table + index * 2) + 0x8000)

positive_mapped = map(positive)
negative_mapped = map(negative)

return u16(positive_mapped - (negative_mapped + 0x8000))
```

Python surface:
```
gba_strategic_com_resource_balance_score_helper_surface_08011c54
```

### 34. GBA COM 第二城市缓冲资源转移 pass (`0x08012B74`)

这个函数是 `0x08019FA8..0x0801A120` direct-callee surface 中的第二个
city-buffer pass。它不选择玩家策略，而是按 ROM gate、城市扫描、资源评分、
排序、搬运包和直接资源写回执行一次或多次城市间资源重分配。

前置 gate:
```
force = *(u8*)0x0201069C

city_count = 0x0806180C(force)
if city_count <= 1:
  return

if city_count < 0x08071500(5):
  return

if 0x0801A930(force) != 0:
  return

if 0x0800DCEC(force, 3) == 0:
  return
```

城市扫描与评分:
```
local = []
score_table = 0x0201C708

for city in 0..0x2A:
  if 0x080A8960(city) == force and 0x080AA790(city) == 0:
    local.append(city)
    score = 0x08011C54(city)
    0x080AC5C4(city, score)
  else:
    0x080AC5C4(city, 0)

if len(local) <= 1:
  return
```

循环次数:
```
half_count = len(local) >> 1
row0 = 0x08061704(force)          ; *(u16*)(0x0200FE8C + force*0x10 + 0)
limit = 0x0806AC84(half_count, 0x080CBFB0(row0, 10))
```

每次转移:
```
for i in 0..limit-1:
  0x080AC954(local, 0x080AC605, 0)     ; score descending
  target = local[len(local)-1]
  if s16(0x080AC604(target)) < 0:
    return

  source = 0xFF
  for candidate in local:
    if candidate == target:
      continue
    if 0x080ABC34(candidate) != 0:
      continue
    if 0x08011ECC(candidate, target, 0) != 0:
      source = candidate
      break

  if source == 0xFF:
    return

  if 0x08070CE4() <= 1:
    if 0x0800DC88(source, 0xFF, 0x10, 0xFF, 1, 0x020106A8) == 0:
      return
    0x08008EB0(*(u16*)0x020106A8)

  0x08095664(source)
  0x08095734(target)
  0x08095880()

  0x080AC5C4(source, 0x08011C54(source))
  0x080AC5C4(target, 0x08011C54(target))
```

`0x08012B74` 直接调用 `0x08095664/0x08095734/0x08095880`，不是通过
`0x08092564` 的 marker-gated officer move shell。Python surface 在执行这三个
写回 helper 后同步 city runtime raw 字段，保证后续 `0x08011C54` 重新评分读到的
金、粮、兵和兵器数量与对象属性一致。

Python surface:
```
gba_strategic_com_city_buffer_second_dispatch_surface_08012b74
```

### 28. GBA COM 制造选择分支 (`0x08017670`)

这个函数是 `0x08018798` COM 城市命令规划器的制造路径。它不使用外部自动玩家策略；它按 GBA ROM 的科技门槛、需求 helper、评分表、工期和写回 helper 执行。

科技门槛:
```
tech = 0x080A8DA0(city)           ; city_runtime.u8_1c

enabled choices:
  tech >= 20   -> 弩
  tech >= 40   -> 强弩
  tech >= 60   -> 连弩
  tech >= 80   -> 冲车
  tech >= 100  -> 投石车

if enabled_count == 0:
  return 0
```

需求与评分:
```
need[0] = 0x0800F050(city)        ; 弩
need[1] = 0x0800F08C(city)        ; 强弩
need[2] = 0x0800F0C8(city)        ; 连弩
need[3] = 0x0800F140(city)        ; 冲车
need[4] = 0x0800F104(city)        ; 投石车

weight = [1, 2, 20, 500, 1000]    ; table 0x081E1A5A
score[i] = u16(need[i] * weight[i])

order = [0, 1, 2, 3, 4][:enabled_count]
for i in 0..enabled_count-2:
  for j in i+1..enabled_count-1:
    if score[order[i]] <= score[order[j]]:
      swap(order[i], order[j])

selected = order[0]
selected_need = 0x080CBFB0(score[selected], weight[selected])
```

数量、费用、工期:
```
capacity = 0x0801CC20(city, selected_choice)
unit_cost = 0x0801CCF8(city, selected_choice, actor)

if unit_cost == 0:
  amount = 0
else:
  gold_available = 0x0800F244(city)
  buyable = 0x080CBFB0(gold_available >> 1, unit_cost)
  amount = 0x0806AC84(selected_need, buyable)

months_initial = 0x0801CE9C(city, selected_choice, amount)

if selected <= 2:
  threshold = 0x0806AC84(selected_need, 20)
  if amount < threshold:
    return 0
  gold_cost = u16(unit_cost * amount)
  months = 0x0807104C(amount, 1, capacity) + 1
else:
  if amount <= 0:
    return 0
  gold_cost = unit_cost
  months = months_initial
```

写回:
```
0x080AA828(city, selected)         ; city_runtime.u16_58 bits 0x0700
0x080AA890(city, amount)           ; city_runtime.u16_4a
0x0801C87C(actor, 5, months)       ; timed manufacture task
0x080A8608(city, gold_cost)        ; gold subtract
return 1
```
