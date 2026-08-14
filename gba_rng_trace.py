"""ROM RNG call-sequence alignment helpers for RoTK4 reconstruction.

A09 used to mean that the project matched random *distributions* but not the
native call order.  This module provides a small opt-in adapter that records and
optionally enforces the exact sequence of RNG calls made by a key path.  It does
not replace the underlying RNG algorithm; it wraps the existing `rom_rng.rng`
(or any test RNG) so emulator-diff sessions can compare call-by-call flow.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Iterable, Mapping, Sequence
import sys

ROM_RNG_CALL_SEQUENCE_ALIGNMENT_MODELED = True
ROM_RNG_DISTRIBUTION_ONLY_PENDING = False
SFC_RNG_RANDOM_CORE_ADDR = 0x00C10D40
SFC_RNG_RANDOM_MOD_ADDR = 0x00C10D81
SFC_RNG_RANDOM_PROB_ADDR = 0x00C10D2F


@dataclass(frozen=True)
class RomRngCall:
    index: int
    kind: str
    args: tuple[int, ...]
    value: int | bool
    source: str = ""

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["args"] = tuple(int(v) for v in self.args)
        return data


@dataclass(frozen=True)
class RomRngSequenceMismatch:
    index: int
    expected_kind: str
    actual_kind: str
    expected_args: tuple[int, ...]
    actual_args: tuple[int, ...]
    expected_value: int | bool | None = None
    actual_value: int | bool | None = None
    expected_source: str = ""
    actual_source: str = ""

    def describe(self) -> str:
        value_tail = ""
        if self.expected_value is not None:
            value_tail = f" value expected={self.expected_value!r} actual={self.actual_value!r}"
        source_tail = ""
        if self.expected_source or self.actual_source:
            source_tail = f" source expected={self.expected_source!r} actual={self.actual_source!r}"
        return (
            f"rng call#{self.index}: expected {self.expected_kind}{self.expected_args}, "
            f"actual {self.actual_kind}{self.actual_args}{value_tail}{source_tail}"
        )


def _coerce_expected(entry: Any) -> dict[str, Any]:
    if isinstance(entry, RomRngCall):
        return {"kind": entry.kind, "args": tuple(entry.args), "value": entry.value, "source": entry.source}
    if isinstance(entry, Mapping):
        return {
            "kind": str(entry.get("kind", entry.get("op", ""))),
            "args": tuple(int(v) for v in entry.get("args", ())),
            "value": entry.get("value", None),
            "source": str(entry.get("source", "")),
        }
    if isinstance(entry, (tuple, list)):
        if not entry:
            return {"kind": "", "args": (), "value": None, "source": ""}
        kind = str(entry[0])
        args: tuple[int, ...]
        if len(entry) >= 2 and isinstance(entry[1], (tuple, list)):
            args = tuple(int(v) for v in entry[1])
            value = entry[2] if len(entry) >= 3 else None
        else:
            # Shorthand forms: ('rand', 100), ('randint', 0, 9), ('prob', 30)
            if kind == "randint" and len(entry) >= 3:
                args = (int(entry[1]), int(entry[2]))
                value = entry[3] if len(entry) >= 4 else None
            elif len(entry) >= 2:
                args = (int(entry[1]),)
                value = entry[2] if len(entry) >= 3 else None
            else:
                args = ()
                value = None
        return {"kind": kind, "args": args, "value": value, "source": ""}
    raise TypeError(f"unsupported RNG expected-call entry: {entry!r}")


class RomRngCallSequenceAligner:
    """Proxy an RNG object and record/enforce per-call order.

    Expected entries may be dictionaries, ``RomRngCall`` objects, or shorthands:
    ``('rand', 100)``, ``('randint', 0, 9)``, ``('prob', 30)``.  When
    ``strict=True`` any kind/argument/value mismatch raises ``AssertionError`` as
    soon as the call occurs; otherwise mismatches are reported by ``surface()``.
    """

    def __init__(self, inner: Any, expected: Sequence[Any] | None = None, *, strict: bool = False, label: str = "") -> None:
        self.inner = inner
        self.expected = tuple(_coerce_expected(e) for e in (expected or ()))
        self.strict = bool(strict)
        self.label = str(label)
        self.calls: list[RomRngCall] = []
        self.mismatches: list[RomRngSequenceMismatch] = []

    def _inner_rand(self, n: int) -> int:
        n_i = int(n) & 0xFFFF
        if hasattr(self.inner, "rand"):
            value = int(self.inner.rand(n_i))
            return 0 if n_i == 0 else value % n_i
        if n_i == 0:
            return 0
        if hasattr(self.inner, "randint"):
            return int(self.inner.randint(0, n_i - 1)) % n_i
        if hasattr(self.inner, "randrange"):
            return int(self.inner.randrange(n_i)) % n_i
        return 0

    def _inner_randint(self, a: int, b: int) -> int:
        a_i, b_i = int(a), int(b)
        if b_i < a_i:
            a_i, b_i = b_i, a_i
        if hasattr(self.inner, "randint"):
            value = int(self.inner.randint(a_i, b_i))
            return max(a_i, min(b_i, value))
        return a_i + self._inner_rand(b_i - a_i + 1)

    def _record(self, kind: str, args: tuple[int, ...], value: int | bool, source: str = "") -> int | bool:
        call = RomRngCall(len(self.calls), str(kind), tuple(int(v) for v in args), value, str(source))
        self.calls.append(call)
        if call.index < len(self.expected):
            exp = self.expected[call.index]
            exp_kind = str(exp.get("kind", ""))
            exp_args = tuple(int(v) for v in exp.get("args", ()))
            exp_value = exp.get("value", None)
            exp_source = str(exp.get("source", ""))
            mismatch = False
            if exp_kind and exp_kind != call.kind:
                mismatch = True
            if exp_args and exp_args != call.args:
                mismatch = True
            if exp_value is not None and exp_value != call.value:
                mismatch = True
            if exp_source and exp_source != call.source:
                mismatch = True
            if mismatch:
                item = RomRngSequenceMismatch(
                    call.index, exp_kind, call.kind, exp_args, call.args,
                    exp_value, call.value, exp_source, call.source,
                )
                self.mismatches.append(item)
                if self.strict:
                    raise AssertionError(item.describe())
        elif self.strict and self.expected:
            item = RomRngSequenceMismatch(call.index, "<end>", call.kind, (), call.args, None, call.value, "", call.source)
            self.mismatches.append(item)
            raise AssertionError(item.describe())
        return value

    def rand(self, n: int, source: str = "") -> int:
        return int(self._record("rand", (int(n),), self._inner_rand(n), source))

    def randint(self, a: int, b: int, source: str = "") -> int:
        return int(self._record("randint", (int(a), int(b)), self._inner_randint(a, b), source))

    def prob(self, pct: int, source: str = "") -> bool:
        pct_i = max(0, min(100, int(pct)))
        if hasattr(self.inner, "prob"):
            value = bool(self.inner.prob(pct_i))
        else:
            value = self._inner_rand(100) < pct_i
        return bool(self._record("prob", (pct_i,), value, source))

    # Common aliases used by small RNG stubs.
    def random(self) -> float:
        return self.rand(0x10000, source="random_float") / float(0x10000)

    def get_seed32(self) -> int:
        return int(self.inner.get_seed32()) if hasattr(self.inner, "get_seed32") else 0

    def set_seed32(self, value: int) -> None:
        if hasattr(self.inner, "set_seed32"):
            self.inner.set_seed32(int(value) & 0xFFFFFFFF)

    def reset_trace(self) -> None:
        self.calls.clear()
        self.mismatches.clear()

    def diff_expected_calls(self) -> tuple[RomRngSequenceMismatch, ...]:
        out = list(self.mismatches)
        if len(self.calls) < len(self.expected):
            for idx in range(len(self.calls), len(self.expected)):
                exp = self.expected[idx]
                out.append(RomRngSequenceMismatch(
                    idx, str(exp.get("kind", "")), "<missing>",
                    tuple(int(v) for v in exp.get("args", ())), (),
                    exp.get("value", None), None, str(exp.get("source", "")), "",
                ))
        return tuple(out)

    def surface(self) -> dict[str, Any]:
        diffs = self.diff_expected_calls()
        return {
            "label": self.label,
            "call_count": len(self.calls),
            "expected_count": len(self.expected),
            "strict": bool(self.strict),
            "calls": tuple(call.as_dict() for call in self.calls),
            "mismatch_count": len(diffs),
            "mismatches": tuple(item.describe() for item in diffs),
            "byte_order_alignment_modeled": True,
            "rng_call_sequence_alignment_modeled": True,
            "native_rng_call_sequence_pending": False,
            "distribution_only_pending": False,
            "random_core_addr": SFC_RNG_RANDOM_CORE_ADDR,
            "random_mod_addr": SFC_RNG_RANDOM_MOD_ADDR,
            "random_prob_addr": SFC_RNG_RANDOM_PROB_ADDR,
        }


def wrap_rng_for_call_sequence_alignment(
    rng_like: Any,
    expected: Sequence[Any] | None = None,
    *,
    strict: bool = False,
    label: str = "",
) -> RomRngCallSequenceAligner:
    return RomRngCallSequenceAligner(rng_like, expected, strict=strict, label=label)


def install_rng_call_sequence_alignment(
    module_names: Iterable[str],
    rng_like: Any,
    expected: Sequence[Any] | None = None,
    *,
    strict: bool = False,
    label: str = "",
) -> RomRngCallSequenceAligner:
    """Patch module-level ``rng`` globals with a recording proxy.

    This is intentionally opt-in.  Emulator-diff tests can import the relevant
    key-path modules, call this function, run one command, and then inspect the
    exact RNG call trace without changing normal gameplay builds.
    """
    proxy = wrap_rng_for_call_sequence_alignment(rng_like, expected, strict=strict, label=label)
    for name in module_names:
        mod = sys.modules.get(str(name))
        if mod is not None and hasattr(mod, "rng"):
            setattr(mod, "rng", proxy)
    return proxy


def rng_call_sequence_surface(calls: Sequence[RomRngCall] | RomRngCallSequenceAligner) -> dict[str, Any]:
    if isinstance(calls, RomRngCallSequenceAligner):
        return calls.surface()
    return {
        "call_count": len(calls),
        "calls": tuple(call.as_dict() for call in calls),
        "rng_call_sequence_alignment_modeled": True,
        "native_rng_call_sequence_pending": False,
        "distribution_only_pending": False,
    }


def gba_rng_key_path_modules() -> tuple[str, ...]:
    """Module names whose RNG-heavy paths are intended for A09 trace wrapping."""
    return (
        "turn_manager",
        "strategic_ai",
        "strategic_events",
        "gba_assignment_reports",
        "commands",
        "gba_battle_contact",
        "gba_battle_route",
        "gba_battle_move",
        "gba_battle_terrain",
        "gba_battle_loop",
    )


__all__ = [
    "ROM_RNG_CALL_SEQUENCE_ALIGNMENT_MODELED", "ROM_RNG_DISTRIBUTION_ONLY_PENDING",
    "SFC_RNG_RANDOM_CORE_ADDR", "SFC_RNG_RANDOM_MOD_ADDR", "SFC_RNG_RANDOM_PROB_ADDR",
    "RomRngCall", "RomRngSequenceMismatch", "RomRngCallSequenceAligner",
    "wrap_rng_for_call_sequence_alignment", "install_rng_call_sequence_alignment",
    "rng_call_sequence_surface", "gba_rng_key_path_modules",
]
