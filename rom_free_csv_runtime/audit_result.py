"""How every check of this repository ends: good, failed, or good as far as it went.

The cartridge and the files made from it are no part of the repository.  A check that does not find one of them leaves a
part out; that is neither a pass nor a fault.  It names the part, the missing file and what brings the file, and the script
ends with ``EXIT_LEFT_OUT``.  A fault weighs more: a script that finds one ends with ``EXIT_FAILED``, whatever it left out.
A script that checked nothing and left nothing out has failed.  ``run_child`` starts one script from another.
"""
from __future__ import annotations

import os
import signal
import subprocess
import time
import traceback
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Sequence

EXIT_OK = 0
EXIT_FAILED = 1  # 2 is the code of argparse for a wrong command line
EXIT_LEFT_OUT = 3

ROM_NAME = "Sangokushi (Japan).gba"
ROM_HOW = f"put the ROM of your own cartridge as {ROM_NAME!r} into the folder of the repository or the folder above it"
_REPOSITORY = Path(__file__).resolve().parent.parent


class LocalFileMissing(FileNotFoundError):
    """``file`` is no part of the repository and not there; ``how`` says what brings it."""

    def __init__(self, file: str, how: str) -> None:
        super().__init__(f"local file missing: {file}")
        self.file, self.how = file, how


class LeftOut(str):
    """The line of a report for a part that was left out."""

    file: str
    how: str

    def __new__(cls, line: str, file: str = "", how: str = "") -> "LeftOut":
        self = super().__new__(cls, line)
        self.file, self.how = file, how
        return self


def left_out(part: str, missing: LocalFileMissing) -> LeftOut:
    return LeftOut(f"{part}; missing: {missing.file}", missing.file, missing.how)


def finish(name: str, checked: str, left: Sequence[LeftOut], faults: Sequence[str]) -> int:
    """Print the result of the script ``name``; its exit code."""
    if not checked and not left and not faults:
        faults = ("nothing was checked",)
    print(f"{name}: checked: {checked or 'nothing'}")
    for line in faults:
        print(f"{name}: failed: {line}")
    for line in left:
        print(f"{name}: left out: {line}")
    for how in dict.fromkeys(line.how for line in left):
        print(f"{name}: to check it too: {how}")
    if faults:
        print(f"{name}: FAILED faults={len(faults)} left_out={len(left)}")
        return EXIT_FAILED
    if left:
        print(f"{name}: LEFT OUT parts={len(left)}")
        return EXIT_LEFT_OUT
    print(f"{name}: OK")
    return EXIT_OK


def fault_of(error: Exception) -> str:
    """Where a check stopped, the audit's line first, and what it said."""
    frames = traceback.extract_tb(error.__traceback__)
    audits = [frame for frame in frames if frame.filename.endswith("_audit.py")]
    places = dict.fromkeys(f"{Path(frame.filename).name}:{frame.lineno}" for frame in (*audits[-1:], frames[-1]))
    kind = "" if isinstance(error, AssertionError) else f"{type(error).__name__}: "
    return f"{' > '.join(places)}: {kind}{error or frames[-1].line}"


def whole(name: str, part: str, check: Callable[[], str]) -> int:
    """A script that is one check: ``check`` returns what it has checked and raises for a fault."""
    try:
        checked = check()
    except LocalFileMissing as missing:
        return finish(name, "", (left_out(part, missing),), ())
    except Exception as error:
        return finish(name, "", (), (fault_of(error),))
    return finish(name, checked, (), ())


def ended(name: str, script: Callable[[], int]) -> int:
    """The exit code of a script that prints its result itself; whatever stops it before that is its fault."""
    try:
        return script()
    except Exception as error:
        return finish(name, "", (), (fault_of(error),))


def parts(name: str, rows: Iterable[tuple[str, Callable[[], object]]], what: str = "parts") -> int:
    """An audit of many parts, each by itself: a part that fails or lacks a local file does not stop the others."""
    good, left, faults, count = 0, [], [], 0
    for part, check in rows:
        count += 1
        try:
            check()
        except LocalFileMissing as missing:
            left.append(left_out(part, missing))
        except Exception as error:  # a wrong rule may stop the runtime anywhere
            faults.append(f"{part}: {fault_of(error)}")
        else:
            good += 1
            print(f"{part}: OK")
    return finish(name, f"{good} of {count} {what}" if count else "", left, faults)


def _windows(library: str, name: str, *args: Any) -> int:
    """A call of Windows that must succeed."""
    import ctypes

    call = getattr(ctypes.WinDLL(library, use_last_error=True), name)
    call.restype = ctypes.c_void_p
    given = call(*(ctypes.c_void_p(arg) if isinstance(arg, int) or arg is None else arg for arg in args))
    if bool(given) == (library == "ntdll"):  # NTSTATUS 0 is success
        raise ctypes.WinError(ctypes.get_last_error())
    return given or 0


@contextmanager
def _whole_tree(command: Sequence[str], how: dict[str, Any]) -> Iterator[subprocess.Popen[str]]:
    """The running child; at the end nothing that it started is left, also not a process whose own parent is gone."""
    pipes: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "encoding": "utf-8"}
    if os.name != "nt":
        with subprocess.Popen(command, start_new_session=True, **pipes, **how) as child:
            try:
                yield child
            finally:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass  # all of them have ended
        return
    import ctypes

    job = _windows("kernel32", "CreateJobObjectW", None, None)
    try:
        with subprocess.Popen(command, creationflags=0x00000004, **pipes, **how) as child:  # CREATE_SUSPENDED: it starts nothing before it is in the job
            try:
                _windows("kernel32", "AssignProcessToJobObject", job, int(child._handle))
                _windows("ntdll", "NtResumeProcess", int(child._handle))
                yield child
            finally:
                child.kill()
                _windows("kernel32", "TerminateJobObject", job, 1)
                counts = (ctypes.c_uint32 * 12)()  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION; ActiveProcesses is the eleventh word
                while _windows("kernel32", "QueryInformationJobObject", job, 1, counts, 48, None) and counts[10]:
                    time.sleep(0.01)  # an ending process still holds its folder
    finally:
        _windows("kernel32", "CloseHandle", job)


def run_child(command: Sequence[str], seconds: float, **how: Any) -> subprocess.CompletedProcess[str]:
    """What a script says that takes at most ``seconds``; ``subprocess.TimeoutExpired`` when it takes longer.  Its whole process tree ends with it."""
    with _whole_tree(command, how) as child:
        said, wrong = child.communicate(timeout=seconds)
    return subprocess.CompletedProcess(command, child.returncode, said, wrong)


class LocalRom:
    """The ROM of the cartridge, read by the audits that compare its code and its pictures with the sources."""

    def __init__(self) -> None:
        self.places = (_REPOSITORY / ROM_NAME, _REPOSITORY.parent / ROM_NAME)

    def is_file(self) -> bool:
        """True; without the ROM the part that asks is left out."""
        self.read_bytes()
        return True

    def read_bytes(self) -> bytes:
        for place in self.places:
            if place.is_file():
                return place.read_bytes()
        raise LocalFileMissing(ROM_NAME, ROM_HOW)
