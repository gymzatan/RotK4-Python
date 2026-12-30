"""The scenario tables of the officers: runtime-A records of 0x14 bytes, officer ids 1 to 400."""

from __future__ import annotations

import gba_assets as _assets
import gba_local_files as _local_files

GBA_OFFICER_RUNTIME_A_STRIDE = 0x14

GBA_OFFICER_RUNTIME_ID_MIN = 1
GBA_OFFICER_RUNTIME_ID_MAX = 400
GBA_OFFICER_RUNTIME_COUNT = GBA_OFFICER_RUNTIME_ID_MAX - GBA_OFFICER_RUNTIME_ID_MIN + 1
GBA_OFFICER_RUNTIME_A_TABLE_SIZE = GBA_OFFICER_RUNTIME_COUNT * GBA_OFFICER_RUNTIME_A_STRIDE

GBA_SCENARIO_COUNT = 6
GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_OFFSET = 0x0020D6B8
GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE = GBA_OFFICER_RUNTIME_A_TABLE_SIZE


# ---------------------------------------------------------------------------
# Fixed-width helpers
# ---------------------------------------------------------------------------


def _read_u8(buf: bytes | bytearray, off: int) -> int:
    return int(buf[int(off)]) & 0xFF


def _read_u16(buf: bytes | bytearray, off: int) -> int:
    off = int(off)
    return int(buf[off]) | (int(buf[off + 1]) << 8)


def _read_u32(buf: bytes | bytearray, off: int) -> int:
    off = int(off)
    return (
        int(buf[off])
        | (int(buf[off + 1]) << 8)
        | (int(buf[off + 2]) << 16)
        | (int(buf[off + 3]) << 24)
    )


# ---------------------------------------------------------------------------
# Runtime-A pack / decode / hydrate / diff
# ---------------------------------------------------------------------------


def decode_gba_officer_runtime_a_record(record: bytes | bytearray) -> dict[str, int | bytes]:
    if len(record) < GBA_OFFICER_RUNTIME_A_STRIDE:
        raise ValueError(f"runtime-A record must be at least 0x14 bytes, got {len(record)}")
    rec = bytes(record[:GBA_OFFICER_RUNTIME_A_STRIDE])
    return {
        "raw": rec,
        "next_officer_id": _read_u16(rec, 0x00),
        "loyalty": _read_u8(rec, 0x08),
        "gba_runtime_a_capability_flags": _read_u32(rec, 0x0C),
        "item_flags": _read_u16(rec, 0x10),
        "gba_profile_index": _read_u16(rec, 0x12),
    }


# ---------------------------------------------------------------------------
# Table-level helpers
# ---------------------------------------------------------------------------


def decode_gba_officer_runtime_a_table(
    raw_table: bytes | bytearray,
    *,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
    count: int = GBA_OFFICER_RUNTIME_COUNT,
) -> list[dict[str, int | bytes]]:
    raw = bytes(raw_table)
    need = int(count) * GBA_OFFICER_RUNTIME_A_STRIDE
    if len(raw) < need:
        raise ValueError(f"runtime-A table too short: need {need}, got {len(raw)}")
    out: list[dict[str, int | bytes]] = []
    for index, oid in enumerate(range(int(first_id), int(first_id) + int(count))):
        start = index * GBA_OFFICER_RUNTIME_A_STRIDE
        d = decode_gba_officer_runtime_a_record(raw[start:start + GBA_OFFICER_RUNTIME_A_STRIDE])
        d["officer_id"] = int(oid)
        out.append(d)
    return out


def extract_gba_scenario_officer_runtime_a_table(scenario_id: int, *, rom: bytes | None = None) -> bytes:
    scenario_id = int(scenario_id)
    if not 0 <= scenario_id < GBA_SCENARIO_COUNT:
        raise ValueError(f"scenario_id must be 0..{GBA_SCENARIO_COUNT - 1}, got {scenario_id}")
    if rom is None and _assets is not None:
        table = _assets.read_scenario_officer_runtime_a_table(scenario_id)
        if table is not None:
            if len(table) < GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE:
                raise ValueError("extracted scenario officer runtime-A table is truncated")
            return bytes(table[:GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE])
    if rom is None:
        raise _local_files.pack_missing()
    start = GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_OFFSET + scenario_id * GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE
    end = start + GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE
    if end > len(rom):
        raise ValueError("ROM image is too small for requested scenario officer runtime-A table")
    return bytes(rom[start:end])


__all__ = [
    "GBA_OFFICER_RUNTIME_A_STRIDE",
    "GBA_OFFICER_RUNTIME_ID_MIN",
    "GBA_OFFICER_RUNTIME_ID_MAX",
    "GBA_OFFICER_RUNTIME_COUNT",
    "GBA_OFFICER_RUNTIME_A_TABLE_SIZE",
    "GBA_SCENARIO_COUNT",
    "GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_OFFSET",
    "GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE",
    "decode_gba_officer_runtime_a_record",
    "extract_gba_scenario_officer_runtime_a_table",
    "decode_gba_officer_runtime_a_table",
]


if __name__ == "__main__":
    raise SystemExit(_local_files.library("gba_officer_runtime"))
