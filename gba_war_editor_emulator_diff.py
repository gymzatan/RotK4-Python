"""GBA《三国志 IV》玩家战前编成 editor 三条尾的 BizHawk 对照。

输入由 ``gba_war_editor_bizhawk_capture.lua`` 产生的 JSONL。脚本只读对照
``0x080B8E10`` 的 cancel / retry / confirm 尾、``0x020220E8`` packet、
``0x020221F8`` scratch、``0x08093C09`` 是否进入 ``0x08093388``，以及
``0x08093E9C`` / ``0x080934EC`` 进言门、``0x02010BD6`` 写观察和
``0x080AF800`` / ``0x080AF594`` 多部队 picker 映射。

没有采集文件时整项留空，按“缺本地文件”的退出码结束；这不是 Python 失败，
也不能勾总账。不得用缺省值补 trace。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

import gba_local_files as _local_files


ROOT = Path(__file__).resolve().parent
DEFAULT_TRACE = ROOT / "_diag" / "war_editor" / "war_editor.jsonl"
EXPECTED_SCHEMA = "rotk4_gba_war_editor_trace"
EXPECTED_ROM_HASH = "8A22032C016F876753EC50CC194E90D9397E297B"

EDITOR_ENTRY = 0x080B8E10
EDITOR_LOOP = 0x080B8E9A
RETRY_WRITE = 0x080B8F40
EDITOR_EPILOGUE = 0x080B910C
CANCEL_SKIP = 0x08093F58
CONTINUE_AFTER = 0x08093F68
RESOURCE_INIT_WRITTEN = 0x08093F90
GOLD_CHOOSER = 0x080940CC
FOOD_CHOOSER = 0x08094164
RAM_REMAINDER_CHOOSER = 0x08093FCE
CATAPULT_REMAINDER_CHOOSER = 0x08094032
SORTIE_CONFIRM_RESULT = 0x08094268
SORTIE_CONFIRM_NO = 0x08094270
LAUNCH_APPLY = 0x08093388
PLAYER_APPLY_CALL = 0x080942BA
PRE_EDITOR_COUNT = 0x08093EAC
PRE_EDITOR_ADVICE = 0x080934EC
PRE_EDITOR_RESULT = 0x08093EC6
PRE_EDITOR_EPILOGUE = 0x08093C00
PRE_EDITOR_ABORT = 0x08093ECE
FOOD_PROMPT = 0x080941D8
WRAM_02010BD6 = 0x02010BD6
FOOD_PROMPT_STORE_PCS = (0x080941C6, 0x080941C8, 0x080941CA)
PICKER_ENTRY = 0x080AF800
PICKER_INDEX_RESULT = 0x080AF870
PICKER_MAPPED = 0x080B8380
PICKER_R1 = 0x20
PICKER_R2 = 0x10
PICKER_TEXT = 0x0201059C


def _write_store_u16(write: Mapping[str, Any]) -> int:
    """Return the halfword `0x080941C6 STRH r1,[r4]` actually commits.

    BizHawk ``on_bus_write`` samples RAM before the store commits, so
    ``value_u16`` can be the previous contents.  At the STRH site the
    source register is ``r1``.
    """
    pc = int(write.get("pc", 0)) & 0xFFFFFFFF
    if pc in FOOD_PROMPT_STORE_PCS and write.get("r1") is not None:
        return int(write.get("r1", 0)) & 0xFFFF
    return int(write.get("value_u16", 0)) & 0xFFFF
CANCEL_SENTINEL = 0xFFFF
SECOND_SENTINEL = 0xFFFE
PACKET_SIZE = 0x48


def _addr(row: Mapping[str, Any]) -> int:
    value = row.get("address", 0)
    if isinstance(value, str):
        return int(value, 0)
    return int(value or 0) & 0xFFFFFFFF


def _u16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 2], "little")


def _decode_packet(hex_text: str) -> dict[str, Any]:
    raw = bytes.fromhex(str(hex_text or ""))
    if len(raw) != PACKET_SIZE:
        raise ValueError(f"0x020220E8 packet must be {PACKET_SIZE} bytes, got {len(raw)}")
    commanders: list[int] = []
    for row in range(5):
        oid = _u16(raw, 0x04 + row * 6)
        if oid != CANCEL_SENTINEL:
            commanders.append(oid)
    flags = int(raw[0])
    expected_editor_ret: int | None
    if flags & 0x20:
        expected_editor_ret = SECOND_SENTINEL
        branch = "flags_bit5_fffe"
    elif flags & 0x01:
        if flags & (0x02 | 0x08 | 0x10):
            expected_editor_ret = SECOND_SENTINEL
            branch = "flags_bit0_with_2_8_10_fffe"
        elif len(commanders) == 1:
            expected_editor_ret = commanders[0]
            branch = "flags_bit0_080b822c_single"
        else:
            expected_editor_ret = None
            branch = "flags_bit0_080b822c_multi"
    else:
        expected_editor_ret = None
        branch = "flags_bit0_clear_0805bea8_scan"
    return {
        "flags": flags,
        "source_city": int(raw[1]),
        "mode_selector": int(raw[2]),
        "commanders": tuple(commanders),
        "confirm_expected_editor_ret": expected_editor_ret,
        "confirm_branch": branch,
    }


def _load_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            text = line.strip()
            if not text:
                continue
            row = json.loads(text)
            if not isinstance(row, dict):
                raise ValueError("war editor trace row is not an object")
            rows.append(row)
    return rows


def classify_sessions(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    sessions: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def close_current() -> None:
        nonlocal current
        if current is None:
            return
        addrs = {int(addr) for addr in current["addresses"]}
        packet = dict(current.get("packet") or {})
        epilogue_r0 = current.get("epilogue_r0")
        retry_pulses = int(current.get("retry_pulses", 0))
        if epilogue_r0 == CANCEL_SENTINEL or CANCEL_SKIP in addrs:
            tail = "cancel"
            applied = LAUNCH_APPLY in addrs or PLAYER_APPLY_CALL in addrs
            editor_returned = True
            editor_ret = CANCEL_SENTINEL
        elif epilogue_r0 is not None:
            tail = "confirm"
            applied = LAUNCH_APPLY in addrs or PLAYER_APPLY_CALL in addrs
            editor_returned = True
            editor_ret = int(epilogue_r0)
        elif retry_pulses:
            tail = "retry"
            applied = LAUNCH_APPLY in addrs or PLAYER_APPLY_CALL in addrs
            editor_returned = False
            editor_ret = None
        else:
            tail = "open"
            applied = LAUNCH_APPLY in addrs or PLAYER_APPLY_CALL in addrs
            editor_returned = False
            editor_ret = None
        expected_ret = packet.get("confirm_expected_editor_ret") if tail == "confirm" else (
            CANCEL_SENTINEL if tail == "cancel" else None
        )
        mismatch: list[str] = []
        if current.get("advice_abort") and tail != "open":
            mismatch.append("0x08093ECE abort still entered editor")
        advice_r0 = current.get("advice_r0")
        if current.get("advice_called") and advice_r0 is not None and int(advice_r0) != 0:
            mismatch.append(f"0x080934EC r0 {advice_r0} entered editor")
        if tail == "retry":
            if int(current.get("scratch_020221f8", 0)) != CANCEL_SENTINEL:
                mismatch.append("retry scratch is not 0xFFFF")
            if applied:
                mismatch.append("retry called 0x08093388")
        elif tail == "cancel":
            if applied:
                mismatch.append("cancel called 0x08093388")
            if CONTINUE_AFTER in addrs:
                mismatch.append("cancel reached 0x08093F68")
        elif tail == "confirm":
            if CANCEL_SKIP in addrs:
                mismatch.append("confirm took 0x08093F58")
            if expected_ret is not None and editor_ret != int(expected_ret):
                mismatch.append(
                    f"confirm editor_ret {editor_ret} != packet-derived {expected_ret}"
                )
            if current.get("apply_r2") is not None and editor_ret != int(current["apply_r2"]):
                mismatch.append(
                    f"0x08093388 r2 {current['apply_r2']} != editor_ret {editor_ret}"
                )
            init = dict(current.get("resource_init") or {})
            if init:
                expected_init = {
                    "carried_gold": 0,
                    "carried_food": 1,
                    "remaining_catapult": 0,
                    "remaining_ram": 0,
                }
                for key, expected in expected_init.items():
                    actual = int(init.get(key, -1))
                    if actual != expected:
                        mismatch.append(f"0x08093F68 {key} {actual} != {expected}")
            elif RESOURCE_INIT_WRITTEN in addrs:
                mismatch.append("0x08093F90 fired without resource_init locals")
            gold_chooser = current.get("gold_chooser")
            if isinstance(gold_chooser, dict):
                if int(gold_chooser.get("current", -1)) != 0:
                    mismatch.append(
                        f"0x080940CC current {gold_chooser.get('current')} != 0"
                    )
            food_chooser = current.get("food_chooser")
            if isinstance(food_chooser, dict):
                if int(food_chooser.get("current", -1)) != 1:
                    mismatch.append(
                        f"0x08094164 current {food_chooser.get('current')} != 1"
                    )
            ram_chooser = current.get("ram_chooser")
            if isinstance(ram_chooser, dict):
                if int(ram_chooser.get("current", -1)) != 0:
                    mismatch.append(
                        f"0x08093FCE current {ram_chooser.get('current')} != 0"
                    )
            catapult_chooser = current.get("catapult_chooser")
            if isinstance(catapult_chooser, dict):
                if int(catapult_chooser.get("current", -1)) != 0:
                    mismatch.append(
                        f"0x08094032 current {catapult_chooser.get('current')} != 0"
                    )
            sortie_r0 = current.get("sortie_confirm_r0")
            if sortie_r0 is not None:
                if int(sortie_r0) == 0:
                    if applied:
                        mismatch.append("0x0801EFE4 No called 0x08093388")
                    if SORTIE_CONFIRM_NO not in addrs:
                        mismatch.append("0x0801EFE4 No missed 0x08094270")
                elif not applied:
                    mismatch.append("0x0801EFE4 Yes missed 0x08093388")
            if FOOD_PROMPT in addrs:
                writes = tuple(current.get("writes_02010bd6") or ())
                store_writes = []
                for write in writes:
                    pc = int(write.get("pc", 0)) & 0xFFFFFFFF
                    if pc < 0x08000000 or pc in FOOD_PROMPT_STORE_PCS:
                        store_writes.append(write)
                if not store_writes:
                    mismatch.append("0x080941D8 without 0x02010BD6 STRH")
                else:
                    prompt = dict(current.get("food_prompt") or {})
                    prompt_val = prompt.get("halfword_02010bd6")
                    store_values = {_write_store_u16(write) for write in store_writes}
                    if prompt_val is not None and (int(prompt_val) & 0xFFFF) not in store_values:
                        mismatch.append(
                            f"0x080941D8 halfword {int(prompt_val) & 0xFFFF} != STRH {sorted(store_values)}"
                        )
            picker_entry = dict(current.get("picker_entry") or {})
            picker_mapped = current.get("picker_mapped_080af800")
            picker_index = current.get("picker_index_080af594")
            if picker_entry:
                if int(picker_entry.get("r1", -1)) != PICKER_R1:
                    mismatch.append(f"0x080AF800 r1 {picker_entry.get('r1')} != {PICKER_R1}")
                if int(picker_entry.get("r2", -1)) != PICKER_R2:
                    mismatch.append(f"0x080AF800 r2 {picker_entry.get('r2')} != {PICKER_R2}")
                if int(picker_entry.get("r3", -1)) != PICKER_TEXT:
                    mismatch.append(f"0x080AF800 r3 {picker_entry.get('r3')} != {PICKER_TEXT:#010x}")
            if picker_mapped is not None:
                if tail == "confirm" and editor_ret != int(picker_mapped):
                    mismatch.append(
                        f"confirm editor_ret {editor_ret} != 0x080AF800 mapped {int(picker_mapped)}"
                    )
                table = [int(value) & 0xFFFF for value in tuple(picker_entry.get("list_u16") or ())]
                if table and table[-1] == CANCEL_SENTINEL:
                    table = table[:-1]
                if not table:
                    table = [int(value) & 0xFFFF for value in tuple(packet.get("commanders") or ())]
                if picker_index is not None and int(picker_index) != CANCEL_SENTINEL:
                    idx = int(picker_index)
                    if idx >= len(table) or table[idx] != int(picker_mapped):
                        mismatch.append(
                            f"0x080AF594 index {idx} -> {table[idx] if idx < len(table) else None} != mapped {int(picker_mapped)}"
                        )
        sessions.append({
            "tail": tail,
            "editor_returned": editor_returned,
            "editor_ret": editor_ret,
            "applied_08093388": applied,
            "expected_editor_ret": expected_ret,
            "retry_pulses": retry_pulses,
            "packet": packet,
            "scratch_020221f8": current.get("scratch_020221f8"),
            "selector_count": current.get("selector_count"),
            "advice_called": bool(current.get("advice_called", False)),
            "advice_r0": current.get("advice_r0"),
            "food_prompt": current.get("food_prompt"),
            "writes_02010bd6": tuple(current.get("writes_02010bd6") or ()),
            "picker_entry": dict(current.get("picker_entry") or {}),
            "picker_index_080af594": current.get("picker_index_080af594"),
            "picker_mapped_080af800": current.get("picker_mapped_080af800"),
            "mismatch": tuple(mismatch),
        })
        current = None

    pending_pre: dict[str, Any] = {}

    def reset_pending() -> None:
        pending_pre.clear()

    def remember_pre_editor(addr: int, row: Mapping[str, Any]) -> None:
        if addr == PRE_EDITOR_COUNT:
            selector = row.get("selector_count") if isinstance(row.get("selector_count"), dict) else {
                "mask": int(row.get("r0", 0)) & 0xFFFF,
                "city": int(row.get("r1", 0)) & 0xFFFF,
            }
            pending_pre["selector_count"] = dict(selector)
        elif addr == PRE_EDITOR_ADVICE:
            pending_pre["advice_called"] = True
        elif addr in (PRE_EDITOR_RESULT, PRE_EDITOR_EPILOGUE):
            result = row.get("advice_result") if isinstance(row.get("advice_result"), dict) else {}
            pending_pre["advice_r0"] = int(result.get("r0", row.get("r0", 0))) & 0xFFFF
            pending_pre["advice_called"] = True
        elif addr == PRE_EDITOR_ABORT:
            pending_pre["advice_abort"] = True

    def copy_pending_into(session: dict[str, Any]) -> None:
        if pending_pre.get("selector_count") is not None:
            session["selector_count"] = dict(pending_pre["selector_count"])
        if pending_pre.get("advice_called"):
            session["advice_called"] = True
        if "advice_r0" in pending_pre:
            session["advice_r0"] = pending_pre["advice_r0"]
        if pending_pre.get("advice_abort"):
            session["advice_abort"] = True
        writes = list(pending_pre.get("writes_02010bd6") or ())
        if writes:
            session["writes_02010bd6"] = list(writes)

    for row in rows:
        if str(row.get("kind", "")) == "header":
            schema = str(row.get("schema", ""))
            if schema and schema != EXPECTED_SCHEMA:
                raise ValueError(f"unexpected war editor schema: {schema}")
            rom_hash = str(row.get("game_hash", "")).upper()
            if rom_hash and rom_hash != EXPECTED_ROM_HASH:
                raise ValueError(f"unexpected ROM hash: {rom_hash}")
            continue
        kind = str(row.get("kind", ""))
        if kind == "wram_write":
            addr = _addr(row)
            if addr == WRAM_02010BD6:
                entry = {
                    "value_u16": int(row.get("value_u16", 0)) & 0xFFFF,
                    "r1": int(row.get("r1", 0)) & 0xFFFF,
                    "pc": int(row.get("pc", 0)) & 0xFFFFFFFF,
                    "lr": int(row.get("lr", 0)) & 0xFFFFFFFF,
                }
                pending_pre.setdefault("writes_02010bd6", []).append(entry)
                if current is not None:
                    current.setdefault("writes_02010bd6", []).append(entry)
            continue
        if kind != "tail":
            continue
        addr = _addr(row)
        remember_pre_editor(addr, row)
        if addr == PRE_EDITOR_ABORT and current is None:
            sessions.append({
                "tail": "advice_abort",
                "editor_returned": False,
                "editor_ret": None,
                "applied_08093388": False,
                "expected_editor_ret": None,
                "retry_pulses": 0,
                "packet": {},
                "scratch_020221f8": None,
                "selector_count": dict(pending_pre.get("selector_count") or {}),
                "advice_called": bool(pending_pre.get("advice_called", False)),
                "advice_r0": pending_pre.get("advice_r0"),
                "food_prompt": None,
                "writes_02010bd6": tuple(pending_pre.get("writes_02010bd6") or ()),
                "mismatch": (),
            })
            reset_pending()
            continue
        if addr == EDITOR_ENTRY:
            close_current()
            current = {
                "addresses": [],
                "packet": None,
                "epilogue_r0": None,
                "apply_r2": None,
                "scratch_020221f8": None,
                "retry_armed": False,
                "retry_pulses": 0,
                "resource_init": None,
                "gold_chooser": None,
                "food_chooser": None,
                "ram_chooser": None,
                "catapult_chooser": None,
                "sortie_confirm_r0": None,
                "food_prompt": None,
                "writes_02010bd6": [],
                "picker_entry": None,
                "picker_index_080af594": None,
                "picker_mapped_080af800": None,
            }
            copy_pending_into(current)
            reset_pending()
        if current is None:
            continue
        current["addresses"].append(addr)
        if addr == RETRY_WRITE:
            current["retry_armed"] = True
        if addr == EDITOR_LOOP and current.get("retry_armed"):
            current["retry_pulses"] = int(current.get("retry_pulses", 0)) + 1
            current["retry_armed"] = False
        packet_row = row.get("packet") if isinstance(row.get("packet"), dict) else {}
        hex_text = str(packet_row.get("packet_020220e8_hex", "") or "")
        if hex_text:
            current["packet"] = _decode_packet(hex_text)
            current["scratch_020221f8"] = int(packet_row.get("scratch_020221f8", 0)) & 0xFFFF
        if addr == EDITOR_EPILOGUE:
            current["epilogue_r0"] = int(row.get("r0", 0)) & 0xFFFF
        if addr == RESOURCE_INIT_WRITTEN and isinstance(row.get("resource_init"), dict):
            current["resource_init"] = dict(row.get("resource_init") or {})
        if addr == GOLD_CHOOSER:
            chooser = row.get("chooser") if isinstance(row.get("chooser"), dict) else {
                "current": int(row.get("r0", 0)) & 0xFFFF,
                "max_value": int(row.get("r1", 0)) & 0xFFFF,
            }
            current["gold_chooser"] = dict(chooser)
        if addr == FOOD_CHOOSER:
            chooser = row.get("chooser") if isinstance(row.get("chooser"), dict) else {
                "current": int(row.get("r0", 0)) & 0xFFFF,
                "max_value": int(row.get("r1", 0)) & 0xFFFF,
            }
            current["food_chooser"] = dict(chooser)
        if addr == RAM_REMAINDER_CHOOSER:
            chooser = row.get("chooser") if isinstance(row.get("chooser"), dict) else {
                "current": int(row.get("r0", 0)) & 0xFFFF,
                "max_value": int(row.get("r1", 0)) & 0xFFFF,
            }
            current["ram_chooser"] = dict(chooser)
        if addr == CATAPULT_REMAINDER_CHOOSER:
            chooser = row.get("chooser") if isinstance(row.get("chooser"), dict) else {
                "current": int(row.get("r0", 0)) & 0xFFFF,
                "max_value": int(row.get("r1", 0)) & 0xFFFF,
            }
            current["catapult_chooser"] = dict(chooser)
        if addr == FOOD_PROMPT:
            prompt = row.get("food_prompt") if isinstance(row.get("food_prompt"), dict) else {
                "carried_food": int(row.get("r0", 0)) & 0xFFFF,
                "halfword_02010bd6": None,
            }
            current["food_prompt"] = dict(prompt)
        if addr == SORTIE_CONFIRM_RESULT:
            current["sortie_confirm_r0"] = int(row.get("r0", 0)) & 0xFFFF
        if addr in (LAUNCH_APPLY, PLAYER_APPLY_CALL):
            current["apply_r2"] = int(row.get("r2", 0)) & 0xFFFF
        if addr == PICKER_ENTRY:
            picker = row.get("picker") if isinstance(row.get("picker"), dict) else {}
            current["picker_entry"] = {
                "r0": int(picker.get("list", row.get("r0", 0))) & 0xFFFFFFFF,
                "r1": int(picker.get("r1", row.get("r1", 0))) & 0xFFFF,
                "r2": int(picker.get("r2", row.get("r2", 0))) & 0xFFFF,
                "r3": int(picker.get("r3", row.get("r3", 0))) & 0xFFFFFFFF,
                "list_u16": tuple(int(value) & 0xFFFF for value in tuple(picker.get("list_u16") or ())),
            }
        if addr == PICKER_INDEX_RESULT:
            index_row = row.get("picker_index") if isinstance(row.get("picker_index"), dict) else {}
            current["picker_index_080af594"] = int(index_row.get("r0", row.get("r0", 0))) & 0xFFFF
        if addr == PICKER_MAPPED:
            mapped_row = row.get("picker_mapped") if isinstance(row.get("picker_mapped"), dict) else {}
            current["picker_mapped_080af800"] = int(mapped_row.get("r0", row.get("r0", 0))) & 0xFFFF
    close_current()
    return sessions


def summarize(sessions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    matched = 0
    mismatched = 0
    by_tail = {"cancel": 0, "retry": 0, "confirm": 0, "open": 0, "advice_abort": 0}
    problems: list[str] = []
    retry_pulses = 0
    picker_hits = 0
    for index, session in enumerate(sessions):
        tail = str(session.get("tail", "open"))
        by_tail[tail] = int(by_tail.get(tail, 0)) + 1
        retry_pulses += int(session.get("retry_pulses", 0) or 0)
        if session.get("picker_mapped_080af800") is not None:
            picker_hits += 1
        mismatch = tuple(session.get("mismatch", ()) or ())
        if mismatch:
            mismatched += 1
            problems.append(f"session {index} {tail}: {'; '.join(mismatch)}")
        elif tail in ("cancel", "retry", "confirm"):
            matched += 1
        elif tail == "advice_abort":
            continue
        else:
            mismatched += 1
            problems.append(f"session {index} did not reach a finished tail")
    return {
        "sessions": len(sessions),
        "matched": matched,
        "mismatched": mismatched,
        "by_tail": by_tail,
        "retry_pulses": retry_pulses,
        "picker_080af800": picker_hits,
        "problems": tuple(problems),
        "ok": (
            mismatched == 0
            and matched > 0
            and by_tail["cancel"]
            and by_tail["confirm"]
            and retry_pulses > 0
        ),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diff 0x080B8E10 editor tails against BizHawk jsonl")
    parser.add_argument("trace", nargs="?", default=str(DEFAULT_TRACE), help="war editor jsonl")
    args = parser.parse_args(list(argv) if argv is not None else None)
    path = Path(args.trace)
    name, recorder = "gba_war_editor_emulator_diff", "gba_war_editor_bizhawk_capture.lua"
    rows = _load_rows(path) if path.is_file() else []
    if not rows:
        return _local_files.finish(name, "", (_local_files.left_out("编成 editor 三条尾的真机对照", _local_files.trace_missing(path, recorder)),), ())
    sessions = classify_sessions(rows)
    summary = summarize(sessions)
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return _local_files.finish(name, f"{len(rows)} 行真机记录", (), () if summary["ok"] else ("真机记录与 Python 不一致，见上面的 JSON",))


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_war_editor_emulator_diff", main))
