"""The texts of the program: every key the code can ask for has a row in ``ui_text.csv``, and every row is asked for.  The tables with
translations hold nothing that does not belong in a language: Japanese letters, signs that its writing does not have, open places, keys, codes.

A key stands as a whole constant where it is chosen, also when a variable hands it on to ``t()``: a key put together at
run time could not be checked here and fails. The rows ``native.*`` are found by their Japanese text, not by a key;
``gba_export_rom_tables.py --check`` compares them with the ROM.
"""

from __future__ import annotations

import ast
import csv
import functools
import re
from pathlib import Path

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import game_folder
import run_game
from typing import Iterator

run_game._install_package_shell()
from rotk_game.data import csv_game_data  # noqa: E402


ROOT = Path(__file__).resolve().parent
UI_TEXT = game_folder.GAME / "texts" / "ui_text.csv"
TEXT_COLUMNS = ("chs", "cht", "ja", "en")
NATIVE = "native."
IMPORT = "import."  # what is said while the data are made from the file of the player, which has to be called by its name
KEY = re.compile(r"[a-z][a-z0-9_]*(?:\.[A-Za-z0-9_]+)+")
NO_KEY = re.compile(  # modules, fields, files; texts and messages of the ROM and windows as the log of the player names them
    r"collections\.abc|rotk_game\..*|(?:sight|state|expansion_data)\..*|.*\.(?:csv|gba|jsonl?|md|py|sav|txt)|(?:text|message)\.\d*|panel\.\w+")
PLACE = re.compile(r"\{(\w+)")
KANA = re.compile(r"[\u3040-\u30ff]")
SLOT = re.compile(r"%(?:(\d+)\$)?[-+0 ]*\d*l?([sdu])")
INTERNAL_TEXT = re.compile(
    r"("
    r"\bROM\b|"
    r"0x[0-9A-Fa-f]{4,}|"
    r"\bmodeled\b|\bnative_\w*|\bpending\b|\bruntime\b|\braw\b|"
    r"\bmode[_ ]+[0-9A-Za-z]+|"
    r"\bshell\b|\bwrapper\b|\bselector\b|\bpresenter\b|\bpacket\b|\bfallback\b|"
    r"target_id|officer_id|manual_|stop_reason|post_step|"
    r"area=|report byte|old_report_byte|new_report_byte|report_kind|"
    r"officer#|unit_type|troops_100|"
    r"\u624b\u52a8\u76ee\u6807|\u6b66\u5c06ID|\u6b66\u5c07ID|\u76ee\u6807X|\u76ee\u6807Y|"
    r"\u672a\u5b8c\u6210|\u5c1a\u672a\u5b8c\u6210|incomplete|aborted"
    r")",
    re.IGNORECASE,
)
LETTERS = r"[\u3041-\u30fa\uff66-\uff9f]"  # hiragana and katakana, without ・ and ー
FOREIGN = {"chs": re.compile(LETTERS), "cht": re.compile(LETTERS), "en": re.compile(LETTERS + r"|[\u3400-\u9fff\uff01-\uff5e]")}
CODES = {"chs": "gb2312", "cht": "big5"}  # a sign of the other writing or of the Japanese one stands in neither table
RARE = {"chs": "·—～伷傕啰彧惇旻楙毌濬玠珪祎綝纮覈郃郤釭闿", "cht": "～伷儁嘞坂"}  # and these belong to the language: names and signs
WRITTEN_AS_ONE = {  # the word for the languages, in all of them, and every language under its own name
    "menu.language_multilingual", "language.chs", "language.cht", "language.ja", "language.en"}
SHOWN_SIGNS = {"register.not_on_the_keys": "劉備"}  # an example of what the keyboard has


def _constants(tree: ast.AST) -> Iterator[ast.Constant]:
    """The texts of a source without its docstrings."""
    notes = {id(node.body[0].value) for node in ast.walk(tree)
             if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body and isinstance(node.body[0], ast.Expr)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in notes:
            yield node


@functools.cache
def _tops(module: str) -> set[str]:
    """The names at the top of a module of this folder."""
    path, names = game_folder.source(module), set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body if path.exists() else ():
        names |= {node.name} if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else set()
        for target in node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []:
            names |= {part.id for part in ast.walk(target) if isinstance(part, ast.Name)}
    return names


def _names_the_program(word: str) -> bool:
    """``module.name`` for a name of this folder, or a function of ``int``."""
    module, _dot, name = word.partition(".")
    return hasattr(int, name) if module == "int" else name in _tops(module)


def source_problems(name: str, source: str, rows: dict[str, dict[str, str]]) -> tuple[set[str], list[str]]:
    """The keys one source asks for, and what is wrong with them."""
    tree, asked, problems = ast.parse(source), set(), []
    heads = tuple({key.split(".")[0] + "." for key in rows})
    for node in _constants(tree):
        whole = KEY.fullmatch(node.value) and not NO_KEY.fullmatch(node.value) and not _names_the_program(node.value)
        if node.value in rows:
            asked.add(node.value)
        elif whole:
            problems.append(f"{name}:{node.lineno}: {node.value!r} has no row in {UI_TEXT.name}")
        elif re.fullmatch(r"[A-Za-z0-9_.]+", node.value) and node.value.startswith(heads) and not NO_KEY.fullmatch(node.value):
            problems.append(f"{name}:{node.lineno}: {node.value!r} is a part of a key; write the whole key")
    for node in ast.walk(tree):
        spare = []  # what stands there when the sentence of the ROM is missing
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in ("get", "getattr", "next", "pop"):
            spare = node.args[1:]
        elif isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            spare = node.values[1:]
        problems += [f"{name}:{part.lineno}: {part.value!r} stands in for a missing sentence" for one in spare for part in ast.walk(one)
                     if isinstance(part, ast.Constant) and isinstance(part.value, str) and KANA.search(part.value)]
        if not isinstance(node, ast.Call) or getattr(node.func, "id", getattr(node.func, "attr", "")) != "t" or not node.args:
            continue
        key = node.args[0]
        if any(isinstance(part, (ast.JoinedStr, ast.BinOp)) for part in ast.walk(key)):
            problems.append(f"{name}:{node.lineno}: t() gets a key that is put together")
        if isinstance(key, ast.Constant) and key.value in rows:
            given, wanted = {word.arg for word in node.keywords}, set(PLACE.findall(rows[key.value]["ja"]))
            if given != wanted:
                problems.append(f"{name}:{node.lineno}: {key.value!r} gets {sorted(given)} and holds {sorted(wanted)}")
    return asked, problems


def _signs_of_others(key: str, column: str, text: str) -> str:
    """The signs that the writing of the language does not have."""
    if key in WRITTEN_AS_ONE:
        return ""
    found = "".join(sign.group() for sign in FOREIGN[column].finditer(text))
    for sign in text if column in CODES else "":
        if sign not in RARE[column] + SHOWN_SIGNS.get(key, "") + found and not sign.encode(CODES[column], "ignore"):
            found += sign
    return found


def row_problems(key: str, row: dict[str, str], own: bool = False) -> list[str]:
    """What is wrong with one row by itself; ``own`` is a text of the program, the others are found by their Japanese text."""
    problems = []
    for column in TEXT_COLUMNS:
        text = row[column]
        if not text.strip():
            problems.append(f"{key}:{column}: no text")
        leak = INTERNAL_TEXT.search(text) or (None if text == row["ja"] else KEY.search(text) or re.search(r"\w+_\w+", text))
        if leak:
            problems.append(f"{key}:{column}: {leak.group(0)!r} in {text!r}")
        if column != "ja" and text != row["ja"] and (signs := _signs_of_others(key, column, text)):
            problems.append(f"{key}:{column}: {signs!r} in {text!r}")
        if own:
            if SLOT.search(text):
                problems.append(f"{key}:{column}: {SLOT.search(text).group(0)} in a text of the program")
            if sorted(PLACE.findall(text)) != sorted(PLACE.findall(row["ja"])):
                problems.append(f"{key}:{column}: other places than the Japanese text")
            continue
        kinds, plain = [found.group(2) == "s" for found in SLOT.finditer(row["ja"])], 0
        for found in SLOT.finditer(text):
            at = int(found.group(1)) - 1 if found.group(1) else plain
            plain += not found.group(1)
            if at >= len(kinds) or kinds[at] != (found.group(2) == "s"):
                problems.append(f"{key}:{column}: {found.group(0)} is no slot of the Japanese text")
    return problems


def main() -> int:
    with UI_TEXT.open("r", encoding="utf-8-sig", newline="") as fp:
        table = list(csv.DictReader(fp))
    rows = {row["key"]: row for row in table}
    problems = [f"{UI_TEXT.name}:{fault}" for key, row in rows.items() for fault in row_problems(key, row, not key.startswith(NATIVE))]
    problems += [f"{UI_TEXT.name}:{key}:{column}: names the GBA" for key, row in rows.items() if not key.startswith(IMPORT) for column in TEXT_COLUMNS
                 if re.search(r"\bGBA\b", row[column], re.I)]
    named = 0
    for name, others in (
        ("game_text.csv", [{lang: row[f"text_{lang}"] for lang in TEXT_COLUMNS} for row in csv_game_data.load_reference_texts().values()]),
        ("people_names.csv", list(csv_game_data.read_profile_display_names().values())),
        ("city_names.csv", list(csv_game_data.read_static_city_names().values())),
    ):
        named += len(others)
        problems += [f"{name}:row {number}:{fault}" for number, row in enumerate(others) for fault in row_problems(NATIVE, row)]
    if len(rows) != len(table):
        problems.append(f"{UI_TEXT.name} holds a key twice")
    own = {key: row for key, row in rows.items() if not key.startswith(NATIVE)}
    asked: set[str] = set()
    for path in (*game_folder.sources(), *sorted(ROOT.glob("*_audit.py"))):
        if path == Path(__file__).resolve():
            continue
        keys, wrong = source_problems(path.name, path.read_text(encoding="utf-8"), own)
        problems += wrong
        asked |= set() if path.stem.endswith("_audit") else keys
    problems += [f"{UI_TEXT.name}: no source asks for {key}" for key in sorted(set(own) - asked)]
    return audit_result.finish("player_text_source_audit", f"{len(own)} keys, all asked for; {len(rows) - len(own)} texts and {named} more rows of the game", (), problems)


if __name__ == "__main__":
    raise SystemExit(main())
