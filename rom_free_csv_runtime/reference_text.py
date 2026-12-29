"""Reference text table helpers for the CSV-only runtime."""

from __future__ import annotations

import re


REFERENCE_TEXT_PATH = "game_text.csv"

REFERENCE_TEXT_FIELDNAMES = (
    "string_id",
    "address",
    "text_ja",
    "text_chs",
    "text_cht",
    "text_en",
)

_FORMAT_RE = re.compile(r"%(?:[-+ 0#]*\d*(?:\.\d+)?)?[A-Za-z%]")
_CONTROL_RE = re.compile(r"(?:\x1b|\\x1B)[A-Za-z0-9]{0,2}|\\n")


def format_signature(text: str) -> str:
    return " ".join(_FORMAT_RE.findall(str(text or "")))


def control_signature(text: str) -> str:
    return " ".join(_CONTROL_RE.findall(str(text or "")))


__all__ = [
    "REFERENCE_TEXT_PATH",
    "REFERENCE_TEXT_FIELDNAMES",
    "format_signature",
    "control_signature",
]
