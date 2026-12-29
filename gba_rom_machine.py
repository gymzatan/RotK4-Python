#!/usr/bin/env python3
"""A console without pictures and sound that runs the code of the local ROM (package ``unicorn``).

Nothing of the game is replaced here, only hardware: memory, DMA that starts at once, the BIOS call CpuSet, the wait for the
picture ``0x080CAF18`` and the flash chip of the cartridge, whose pages ``0x08000610`` and ``0x080CB280`` move as a whole.
A program puts hooks on addresses: it sees the registers there and may answer in the place of the function.
"""
from __future__ import annotations

import bisect
import ctypes
import importlib.util
import struct
from pathlib import Path
from typing import Any, Callable

import gba_local_files
from gba_local_files import ROM_NAME

BASE, CODE_END = 0x08000000, 0x080D1E78
EWRAM, IWRAM, STOP, STACK = 0x02000000, 0x03000000, 0x0BFF0000, 0x03007F00
FLASH_SIZE, FLASH_PAGE = 0x10000, 0x1000
BLANK = b"\xFF" * FLASH_SIZE
R0, R1, R2, R3, LR, PC, SP = 66, 67, 68, 69, 10, 11, 12  # the numbers of ``unicorn.arm_const``
ARGS = (R0, R1, R2, R3)
REGISTERS = (*ARGS, LR, PC)
Hook = Callable[["Machine", list[int]], "int | None"]


def find_rom() -> Path:
    """The ROM of the repository: in its folder or in the folder above."""
    here = Path(__file__).resolve().parent
    for path in (here / ROM_NAME, here.parent / ROM_NAME):
        if path.is_file():
            return path
    raise gba_local_files.rom_missing()


def ready() -> None:
    """The recorders need the ROM and the package ``unicorn``; ``LocalFileMissing`` names what is not there."""
    find_rom()
    if importlib.util.find_spec("unicorn") is None:
        raise gba_local_files.LocalFileMissing("the package unicorn", "python -m pip install unicorn, then without the option -S")


class Code:
    """The calls and the functions of the ROM."""

    def __init__(self, rom: bytes) -> None:
        size = 0x0D8000
        self.halves = struct.unpack(f"<{size // 2}H", rom[:size])
        called = {self.target(at) for at in range(BASE + 0x200, BASE + size - 2, 2)} - {None}
        pushes = {BASE + 2 * at for at in range(0x100, size // 2) if self.halves[at] & 0xFF00 == 0xB500}
        self.starts = sorted({at for at in called if BASE + 0x200 <= at < BASE + size} | pushes)

    def target(self, at: int) -> int | None:
        """Where the BL at ``at`` goes; None when there is none."""
        index = (at - BASE) // 2
        if not 0 <= index < len(self.halves) - 1:
            return None
        first, second = self.halves[index], self.halves[index + 1]
        if first & 0xF800 != 0xF000 or second & 0xF800 != 0xF800:
            return None
        high = first & 0x7FF
        return at + 4 + ((high - ((high & 0x400) << 1)) << 12) + ((second & 0x7FF) << 1)

    def function(self, at: int) -> int:
        """The start of the function that holds ``at``."""
        return self.starts[bisect.bisect_right(self.starts, at) - 1]


def write_blocks(path: Path, ran: dict[str, set[tuple[int, int]]]) -> None:
    """One line for each name, a tab, and the code that ran for it: start:size."""
    path.write_text("".join(f"{name}\t{' '.join(f'{at:08X}:{size:X}' for at, size in sorted(seen))}\n" for name, seen in ran.items()), encoding="utf-8")


class Machine:
    def __init__(self, rom: bytes, seen: set[tuple[int, int]] | None = None) -> None:
        """``seen`` gets start and size of the code that runs; code that a hook leaves out does not run."""
        import unicorn  # only here: the programs of the repository can be imported without the package
        from unicorn.arm_const import UC_CPU_ARM_926

        self.rom, self.code, self.chip = rom, Code(rom), bytearray(BLANK)
        self.hooks: dict[int, Hook] = {}
        self.fault: Exception | None = None
        self.io, self.line = bytearray(0x1000), 0
        self.on_code = unicorn.UC_HOOK_CODE
        mu = self.mu = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB)
        mu.ctl_set_cpu_model(UC_CPU_ARM_926)
        mu.mem_map(BASE, (len(rom) + 0xFFFF) & ~0xFFFF)
        mu.mem_write(BASE, rom)
        self._ewram = ctypes.create_string_buffer(0x40000 + 0x1000)
        start = (ctypes.addressof(self._ewram) + 0xFFF) & ~0xFFF
        for bank in range(64):  # the work memory repeats every 256 KiB
            mu.mem_map_ptr(EWRAM + bank * 0x40000, 0x40000, unicorn.UC_PROT_ALL, start)
        for address, size in ((IWRAM, 0x8000), (0x05000000, 0x1000), (0x06000000, 0x20000), (0x07000000, 0x1000), (STOP, 0x1000)):
            mu.mem_map(address, size)
        mu.mmio_map(0x04000000, 0x1000, self._io_read, None, self._io_write, None)
        mu.mmio_map(0x00000000, 0x4000, lambda *_: 0, None, lambda *_: None, None)  # the ROM reads and writes through null pointers
        mu.mmio_map(0x0E000000, FLASH_SIZE, lambda _mu, at, size, _user: self.chip[at], None, lambda *_: None, None)
        mu.hook_add(unicorn.UC_HOOK_INTR, self._bios)
        mu.hook_add(self.on_code, self._picture, begin=0x080CAF18, end=0x080CAF18)
        self.seen, self.block = seen, (0, 0, False)
        if seen is not None:
            mu.hook_add(unicorn.UC_HOOK_BLOCK, self._runs, begin=BASE, end=CODE_END)
        self.on(0x08000610, self._write_page)
        self.on(0x080CB280, self._read_page)

    # ---- hardware ----------------------------------------------------------------------------------------------------
    def _io_read(self, _mu: Any, offset: int, size: int, _user: Any) -> int:
        if offset == 0x130:
            return 0x3FF  # no key is down
        if offset == 0x006:
            self.line = (self.line + 1) % 228
            return self.line
        return int.from_bytes(self.io[offset:offset + size], "little")

    def _io_write(self, _mu: Any, offset: int, size: int, value: int, _user: Any) -> None:
        self.io[offset:offset + size] = (value & ((1 << (size * 8)) - 1)).to_bytes(size, "little")
        for channel in range(4):
            control = 0xB0 + channel * 12 + 8
            if offset <= control + 3 < offset + size:
                self._dma(channel, control)

    def _holds(self, address: int) -> bool:
        return (EWRAM <= address < IWRAM + 0x8000 or 0x05000000 <= address < 0x05001000 or 0x06000000 <= address < 0x06020000
                or 0x07000000 <= address < 0x07001000 or BASE <= address < BASE + len(self.rom))

    def _dma(self, channel: int, control: int) -> None:
        value = struct.unpack_from("<I", self.io, control)[0]
        if not value >> 31:
            return
        self.io[control + 3] &= 0x7F
        if (value >> 28) & 3:
            return  # started by the picture or the sound
        source, target = struct.unpack_from("<II", self.io, control - 8)
        unit = 4 if value & 0x04000000 else 2
        count = (value & (0xFFFF if channel == 3 else 0x3FFF)) or (0x10000 if channel == 3 else 0x4000)
        steps = (1, -1, 0, 1)
        source_step, target_step = steps[(value >> 23) & 3] * unit, steps[(value >> 21) & 3] * unit
        if not self._holds(source) or not self._holds(target) or target >= BASE:
            return  # a picture that is half prepared, or the sound
        if source_step in (0, unit) and target_step == unit:
            self.write(target, self.read(source, unit * count) if source_step else self.read(source, unit) * count)
            return
        for index in range(count):
            self.write(target + index * target_step, self.read(source + index * source_step, unit))

    def _bios(self, mu: Any, _number: int, _user: Any) -> None:
        at = mu.reg_read(PC) - 2
        number = self.u8(at)
        if number == 0x0B:  # CpuSet
            source, target, control = (mu.reg_read(register) for register in ARGS[:3])
            unit, count = (4 if control & 1 << 26 else 2), control & 0x1FFFFF
            self.write(target, self.read(source, unit) * count if control & 1 << 24 else self.read(source, unit * count))
        elif number != 0x2A:  # the jump list of the sound
            self._stop(RuntimeError(f"BIOS call {number:02X} at {at:08X}"))

    def _picture(self, mu: Any, _address: int, _size: int, _user: Any) -> None:
        mu.reg_write(PC, 0x080003CD)  # the ROM's own handler returns through LR

    def _write_page(self, _machine: "Machine", regs: list[int]) -> int:
        page = regs[0] & 0xFFFF
        self.chip[page * FLASH_PAGE:(page + 1) * FLASH_PAGE] = self.read(regs[1], FLASH_PAGE)
        return 0

    def _read_page(self, _machine: "Machine", regs: list[int]) -> int:
        at = (regs[0] & 0xFFFF) * FLASH_PAGE + regs[1]
        self.write(regs[2], self.chip[at:at + regs[3]])
        return 0

    # ---- hooks -------------------------------------------------------------------------------------------------------
    def on(self, address: int, action: Hook) -> None:
        """``action(machine, [r0..r3])`` runs before the instruction at ``address``; a number goes back to LR as the result."""
        if address not in self.hooks:
            self.mu.hook_add(self.on_code, self._hook, begin=address, end=address)
            self.mu.ctl_flush_tb()  # code that ran already would go on without the hook
        self.hooks[address] = action

    def _hook(self, mu: Any, address: int, _size: int, _user: Any) -> None:
        try:
            result = self.hooks[address](self, [mu.reg_read(register) for register in ARGS])
        except Exception as error:  # unicorn swallows it
            self._stop(error)
            return
        if result is not None:
            mu.reg_write(R0, int(result) & 0xFFFFFFFF)
            mu.reg_write(PC, mu.reg_read(LR))

        if self.seen is not None and self.block[2] and mu.reg_read(PC) & ~1 != address:  # the rest of the block does not run
            at, size, _new = self.block
            if at <= address < at + size:
                self.seen.discard((at, size))
                if address > at:
                    self.seen.add((at, address - at))
                self.block = (0, 0, False)

    def _runs(self, _mu: Any, at: int, size: int, _user: Any) -> None:
        self.block = at, size, (at, size) not in self.seen
        self.seen.add((at, size))

    def _stop(self, error: Exception) -> None:
        self.fault = error
        self.mu.emu_stop()

    def goes_on(self, address: int, result: int) -> None:
        """The code goes on at ``address`` with ``result`` in r0."""
        self.mu.reg_write(R0, result)
        self.mu.reg_write(PC, address | 1)

    # ---- memory ------------------------------------------------------------------------------------------------------
    def write(self, address: int, data: bytes | bytearray) -> None:
        self.mu.mem_write(address, bytes(data))

    def read(self, address: int, size: int) -> bytes:
        return bytes(self.mu.mem_read(address, size))

    def u8(self, address: int) -> int:
        return self.mu.mem_read(address, 1)[0]

    def u16(self, address: int) -> int:
        return int.from_bytes(self.mu.mem_read(address, 2), "little")

    def u32(self, address: int) -> int:
        return int.from_bytes(self.mu.mem_read(address, 4), "little")

    def text(self, address: int, limit: int = 600) -> bytes:
        """A text of the ROM, Shift JIS with some characters of its own."""
        if address >> 24 == IWRAM >> 24:
            limit = min(limit, IWRAM + 0x8000 - address)
        return self.read(address, limit).split(b"\0", 1)[0]

    def lr(self) -> int:
        return self.mu.reg_read(LR) & 0xFFFFFFFE

    def sp(self) -> int:
        return self.mu.reg_read(SP)

    def callers(self, sp: int, limit: int) -> list[int]:
        """The addresses in the stack behind a BL: whoever called, and now and then the rest of an earlier call."""
        found = []
        size = min(0x400, STACK - sp)
        for word in struct.unpack(f"<{size // 4}I", self.read(sp, size // 4 * 4)):
            if word & 1 and self.code.target(word - 5) is not None:
                found.append(word - 1)
                if len(found) == limit:
                    break
        return found

    # ---- running -----------------------------------------------------------------------------------------------------
    def call(self, address: int, *args: int, seconds: float = 0) -> int:
        """Run a function of the ROM to its end, or stop it after so many seconds."""
        for register, value in zip(ARGS, (*args, 0, 0, 0, 0)):
            self.mu.reg_write(register, value)
        self.mu.reg_write(SP, STACK)
        self.mu.reg_write(LR, STOP | 1)
        self.fault = None
        self.mu.emu_start(address | 1, STOP, timeout=int(seconds * 1_000_000))
        if self.fault is not None:
            raise self.fault
        if self.mu.reg_read(PC) & ~1 != STOP:
            raise TimeoutError(f"the ROM does not come back, pc {self.mu.reg_read(PC):08X}")
        return self.mu.reg_read(R0)

    def switch_on(self) -> None:
        """The start of the cartridge: ``0x0800020C`` hardware, ``0x080CBB18`` constructors, ``0x0807F35C`` tables of the game."""
        for address in (0x0800020C, 0x080CBB18, 0x0807F35C):
            self.call(address)
            self.write(0x0200084C, b"\0\0")  # what 0x08000380(0) stores: no sound


if __name__ == "__main__":
    raise SystemExit(gba_local_files.library("gba_rom_machine"))
