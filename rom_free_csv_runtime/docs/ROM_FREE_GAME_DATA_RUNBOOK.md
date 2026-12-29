# 三国志 IV 运行包说明入口

- 运行方式、需要的文件、战争和战场的操作、审计命令：[`RUNNING.md`](RUNNING.md)。
- `player_fast_unify` 与 `com_builtin` 的比较方法和报告字段：[`STRATEGY_COMPARISON.md`](STRATEGY_COMPARISON.md)。
- `game_data/` 的权利说明：[`../DISCLAIMER.md`](../DISCLAIMER.md)。

`game_data/` 只含 CSV、TXT 和 JSON 文本，`manifest.json` 登记每个文件的大小和哈希，格式标识为
`asset_format = sangokushi_csv_game_data`。各文件的 ROM 地址和写法见 [`../game_data/README.txt`](../game_data/README.txt)。
数和日文是 ROM 的原值，译文、`ui_text.csv`、`event_texts.csv` 和 `event_messages.csv` 是我们自己的。

改动译文或 `ui_text.csv` 后，在仓库根目录运行 `python -S gba_export_rom_tables.py` 重写 manifest，再在本目录的上一级运行 `python -S csv_game_data_audit.py`。
