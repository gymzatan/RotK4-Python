"""The cartridge's flash and the saved game in it: ``0x080004E4..0x08000B20``, ``0x08075124..0x080757EB``.

Pages 0..10 hold the game (buffer ``0x02000850``), pages 11..12 the registered people (buffer ``0x0200B850``).
"""

from __future__ import annotations

import os
from pathlib import Path

from ..game import commands as c
from . import battle_records, csv_game_data, expansion_data, rom_tables, scenario_data
from .structures import CHANGED_PEOPLE, CHANGED_PROFILE, PROGRESS, WATER_MARGIN_PROFILES, GameState, is_expansion

PAGE_SIZE, PAGE_COUNT = 0x1000, 16
FLASH_SIZE = PAGE_SIZE * PAGE_COUNT
SAVE_PATH = Path(__file__).resolve().parent.parent / 'saves' / 'sangokushi4.sav'  # beside play.py
SIGNATURE_081E1718 = b'SAN_AGB\0'
_CHECKSUM, _SIGNATURE = 0xFF4, 0xFF8
MAIN_PAGES, SECONDARY_PAGES = range(0, 11), range(11, 13)
MAIN_BUFFER_SIZE, SECONDARY_BUFFER_SIZE = len(MAIN_PAGES) * PAGE_SIZE, len(SECONDARY_PAGES) * PAGE_SIZE
NONE = 0xFFFF


# ---- the chip -------------------------------------------------------------------------------------------------------
class Cartridge:
    """The flash chip, kept in one file of 64 KiB. Without a file the chip is erased."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.pages = self._stored()
        self._on_file = bytes(self.pages)

    def _stored(self) -> bytearray:
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            return bytearray(b'\xff' * FLASH_SIZE)
        if len(raw) != FLASH_SIZE:
            raise ValueError(f'{self.path} is no cartridge image: {len(raw)} bytes instead of {FLASH_SIZE}')
        return bytearray(raw)

    def read(self, page: int, offset: int, size: int) -> bytes:
        """``0x080005E4``."""
        start = page * PAGE_SIZE + offset
        if not (0 <= page < PAGE_COUNT and 0 <= offset and 0 <= size and start + size <= FLASH_SIZE):
            raise ValueError(f'0x080005E4 reads outside the flash: page {page} offset {offset:#x} size {size:#x}')
        return bytes(self.pages[start:start + size])

    def write(self, page: int, data: bytes) -> None:
        """``0x08000610``: one whole page."""
        if not 0 <= page < PAGE_COUNT or len(data) != PAGE_SIZE:
            raise ValueError(f'0x08000610 writes page {page} with {len(data):#x} bytes')
        self.pages[page * PAGE_SIZE:(page + 1) * PAGE_SIZE] = data

    def flush(self) -> None:
        """Replace the file as a whole. After a failure the chip holds what the file holds."""
        fresh = self.path.with_name(self.path.name + '.new')
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fresh.write_bytes(self.pages)
            os.replace(fresh, self.path)
        except OSError:
            self.pages = bytearray(self._on_file)
            raise
        self._on_file = bytes(self.pages)


_inserted: Cartridge | None = None


def insert(cartridge: Cartridge | None) -> None:
    """The cartridge that every function of this module reads and writes."""
    global _inserted
    _inserted = cartridge


def inserted() -> Cartridge:
    if _inserted is None:
        raise RuntimeError('no cartridge is inserted: 0x0E000000')
    return _inserted


# ---- the two banks --------------------------------------------------------------------------------------------------
def _signed(pages: range) -> int:
    return int(inserted().read(pages[-1], _SIGNATURE, 8)[:7] == SIGNATURE_081E1718[:7])


def has_main_08000660() -> int:
    return _signed(MAIN_PAGES)


def summary_08000840() -> bytes:
    """The 16 bytes that name the saved game. The ROM does not test here whether there is one."""
    return inserted().read(0, 0, 0x10)


def saved_ruler() -> tuple[int, bytes, bool] | None:
    """The ruler whose turn it is in the saved game, his name, which ``0x08075214`` put into the summary, and whether the player typed it; None
    when it cannot be read.

    The byte ``0x0201069C`` is not saved: ``0x0801A186`` takes it again from the list, ``0x0801A67A`` for a ruler without a city.
    """
    unread, work = _read(MAIN_PAGES)
    if unread or work is None:
        return None
    place = {address: offset for offset, address, _size in SECTIONS}
    flags = place[0x02013500]
    force = work[flags + 0x57E] if work[flags] & 0x80 else work[flags + 7 + work[flags + 6]]
    at = place[0x020194FC] + 0x38 * (force if force <= 0x18 else 0)  # 0x08060978
    officer = int.from_bytes(work[at:at + 2], 'little')
    if not 1 <= officer <= 400:
        return None
    at = place[0x02013A88] + 0x14 * (officer - 1) + 0x12
    selector = int.from_bytes(work[at:at + 2], 'little')  # 0x08006728
    if is_expansion(work[flags:]):
        selector &= ~CHANGED_PROFILE
    typed = selector - c.GBA_OFFICER_NAME_SELECTOR_RUNTIME_MIN
    if typed < 0:
        names, at = csv_game_data.read_profile_table_082095c0(), 0x24 * selector
    elif selector >= WATER_MARGIN_PROFILES:
        names, at = expansion_data.data().water_margin()[selector - WATER_MARGIN_PROFILES].profile, 0
    else:
        names, at = work, place[0x02019A74] + 0x24 * typed
    return officer, bytes(names[at:at + 9]).split(b'\0', 1)[0], names is work


def _sealed(work: bytes) -> bytes:
    """``0x08000794`` and ``0x0800080C``: the sum of all bytes before it, then the signature."""
    end = len(work) - PAGE_SIZE + _CHECKSUM
    return work[:end] + (sum(work[:end]) & 0xFFFFFFFF).to_bytes(4, 'little') + SIGNATURE_081E1718


def _read(pages: range) -> tuple[int, bytes | None]:
    if not _signed(pages):
        return 1, None
    work = b''.join(inserted().read(page, 0, PAGE_SIZE) for page in pages)
    end = len(work) - PAGE_SIZE + _CHECKSUM
    return (0 if int.from_bytes(work[end:end + 4], 'little') == sum(work[:end]) & 0xFFFFFFFF else 2), work


def _write(pages: range, work: bytes) -> OSError | None:
    chip = inserted()
    for index, page in enumerate(pages):
        chip.write(page, work[index * PAGE_SIZE:(index + 1) * PAGE_SIZE])
    try:
        chip.flush()
    except OSError as error:
        return error
    return None


def read_main_0800085c(state: GameState) -> int:
    """0 read, 1 no saved game, 2 wrong checksum; with 2 the buffer holds the bad bytes."""
    result, work = _read(MAIN_PAGES)
    if work is not None:
        state.gba_save_work_02000850_raw = work
    return result


def read_secondary_08000904(state: GameState) -> int:
    result, work = _read(SECONDARY_PAGES)
    if work is not None:
        state.gba_save_work_0200b850_raw = work
    return result


def write_main_080009b4(state: GameState) -> OSError | None:
    """The result is what the system said; the ROM's 1 is None."""
    state.gba_save_work_02000850_raw = _sealed(state.gba_save_work_02000850_raw)
    return _write(MAIN_PAGES, state.gba_save_work_02000850_raw)


def write_secondary_08000a68(state: GameState) -> OSError | None:
    state.gba_save_work_0200b850_raw = _sealed(state.gba_save_work_0200b850_raw)
    return _write(SECONDARY_PAGES, state.gba_save_work_0200b850_raw)


# The registered people in the second bank: offset, address, size.
_PEOPLE = ((0x0000, 0x02019A74, 0x0F30), (0x0F30, 0x0201BB20, 0x01B0), (0x10E0, 0x0201BCD0, 0x00D8))


def read_people_08075540(state: GameState) -> int:
    """The title takes the registered people from the cartridge; 0 when there are none, and the memory stays as it is."""
    if read_secondary_08000904(state) != 0:
        return 0
    for offset, address, size in _PEOPLE:
        state.write(address, state.gba_save_work_0200b850_raw[offset:offset + size])
    return 1


def title_08089c3c(state: GameState) -> int:
    """The title reads the registered people."""
    return read_people_08075540(state)


def write_people_080751ac(state: GameState) -> OSError | None:
    for offset, address, size in _PEOPLE:
        state.write(0x0200B850 + offset, state.read(address, size))
    return write_secondary_08000a68(state)


# ---- the sections of the saved game ---------------------------------------------------------------------------------
# offset in the buffer, address, size
SECTIONS: tuple[tuple[int, int, int], ...] = (
    (0x0010, 0x0201345C, 0x00A4),
    (0x00B4, 0x02018588, 0x0F74),
    (0x1028, 0x020194FC, 0x0578),
    (0x15A0, 0x02013A88, 0x1F40),
    (0x34E0, 0x020159C8, 0x2BC0),
    (0x60A0, 0x02013500, 0x0588),
    (0x6628, 0x02019A74, 0x0F30),
    (0x7558, 0x0201A9A4, 0x10CC),
    (0x8624, 0x0201BA70, 0x0097),
    (0x86BB, 0x0201BB07, 0x0010),
    (0x86CB, 0x0201BB17, 0x0008),
    (0x86D3, 0x0200F3EC, 0x0064),
    (0x8737, 0x0200F450, 0x01F8),
    (0x892F, 0x0200F648, 0x00DC),
    (0x8A0B, 0x0200F724, 0x0007),
    (0x8A12, 0x0200F72B, 0x0001),
)


# ---- the save -------------------------------------------------------------------------------------------------------
def _battle_name_08075124(field: int, terrain: int, city: int) -> bytes:
    if field and terrain <= 0x1C:
        return c._gba_rom_cstring(rom_tables.u32(0x081E396C + terrain * 4))[:-1]
    name = c._gba_city_name_080aa960(city)
    return name + c._gba_rom_cstring(0x080EAB9C)[:-1] if field else name


def _summary(state: GameState) -> bytes:
    """The 16 bytes on the stack of ``0x08075214``."""
    header, work, city = state.gba_scenario_header_raw, battle_records.city_work(state), battle_records.city_0200f457(state)
    fighting = state.gba_word_020106a4 != 0x4000
    if fighting:
        name = _battle_name_08075124(work[0x10], work[0x0C], city)
    else:
        force = state.gba_strategic_com_current_force_byte_0201069c
        name = c._gba_message_officer_name_08008034(state, c.gba_force_valid_word_080609b0(state, force))
    if len(name) < 2:
        raise ValueError('0x08075316: behind a name of less than two bytes the summary shows the stack pointer')
    # Behind the name stands what 0x080B6044 left on the stack: the high half of its r7 and its return address 0x080B60A2.
    left = bytes(3) + b'\x00\x03' + (0x080B60A3).to_bytes(4, 'little')
    text = name + b'\0'
    return (
        header[:3]
        + bytes((fighting * (0x80 | (0x40 if work[0x10] else 0)), city if fighting else 0, state.gba_global_02013500_raw[5], c._gba_global_climate_08070ce4(state)))
        + text[:9] + left[len(text):]
    )


def collect_08075214(state: GameState) -> OSError | None:
    """Write the game into the cartridge. The sentence ``0x080EABBC`` is the caller's; the result is the system's error."""
    force = state.gba_strategic_com_current_force_byte_0201069c
    state.runtime_flags_02013500 |= (0x80 if c.gba_force_status_gate_08061604(state, force) else 0) | state.gba_word_020106a4
    state.write(0x02000850, _summary(state))
    for offset, address, size in SECTIONS:
        state.write(0x02000850 + offset, state.read(address, size))
    if state.expansion:
        offset, address, size = CHANGED_PEOPLE
        state.write(0x02000850 + offset, state.read(address, size))
    error = write_main_080009b4(state)
    state.runtime_flags_02013500 &= ~0x80 & 0xFFFF8FFF
    return error


# ---- the load -------------------------------------------------------------------------------------------------------
# What the program keeps beside the memory and does not forget: the lines on the screen.
_STAYS = frozenset(('gba_month_lines_08062ea0',))


def forget_progress(state: GameState) -> None:
    """A game begins or goes on in this memory: what only this program keeps about commands under way and results of the game before goes."""
    for name in PROGRESS:
        if name not in _STAYS:
            setattr(state, name, None)


def restore_080755cc(state: GameState) -> None:
    """Lay the saved game of the buffer ``0x02000850`` over the running one."""
    work = state.gba_save_work_02000850_raw
    forget_progress(state)
    for offset, address, size in SECTIONS:
        state.write(address, work[offset:offset + size])
    if state.expansion:
        offset, address, size = CHANGED_PEOPLE
        state.write(address, work[offset:offset + size])
    state.gba_global_0201069e = NONE
    c._gba_store_current_city_020101b8(state, 0xFF)
    c._gba_rebuild_force_summary_08061b4c(state)
    c.gba_selector_refresh_080c1648(state)
    c._gba_rebuild_wars_08062abc(state)
    word = state.runtime_flags_02013500 | 0x20
    if word & 0x7000 <= 0x3FFF:
        word = word & 0xFFFF8FFF | 0x4000
    state.runtime_flags_02013500 = word
    state.gba_present_shared_record_table_0200e278_raw = scenario_data.GBA_SPECIAL_FORCE_RECORD_TABLE_081E1B2C


# ---- the machine behind the title -----------------------------------------------------------------------------------
def boot_state() -> GameState:
    """The memory of the ROM when the title starts, before any game: ``0x0800020C``, ``0x080CBB18``, ``0x0807F35C``."""
    state = scenario_data.power_on_0800020c()
    scenario_data.title_global_08089ad8(state, csv_game_data.read_global_runtime_template_02013500())
    state.write(0x02013A88 + 292 * 0x14, b''.join(
        scenario_data.GBA_REGISTERED_EMPTY_OFFICER_0201BDBC + (0x1CE + index).to_bytes(2, 'little') for index in range(0x6C)))
    return state


__all__ = [
    'Cartridge', 'SAVE_PATH', 'SECTIONS', 'boot_state', 'collect_08075214', 'forget_progress', 'has_main_08000660', 'insert', 'inserted',
    'read_main_0800085c', 'read_people_08075540', 'read_secondary_08000904', 'restore_080755cc', 'summary_08000840', 'title_08089c3c', 'write_main_080009b4',
    'write_people_080751ac', 'write_secondary_08000a68',
]
