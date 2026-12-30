"""The numbers of the rules beside the numbers in the code of the ROM.

A run shows a number only where it changes what is compared.  This audit reads instead: a function or a table of the runtime
that carries the address of its ROM function in the name (or names it in its text) must hold the numbers of that function, by
their use, in the order of the code.  A function without the address of a ROM function in its name stands also beside the functions of the ROM whose rules call it.

``rom_numbers.csv`` holds the numbers of a function of the ROM in the order of its code, a letter for the use and the number:
``L`` the first number above a limit (``cmp r0, #3; bls``: L4), ``E`` and ``N`` a comparison for equality before a ``beq`` and a
``bne``, ``T`` a comparison of two registers (0 ``beq``, 1 ``bne``, 2 a branch of < or >=, 3 one of <= or >), ``J`` the cases of a jump
table (``J0:6``), ``S`` the bits of a shift, ``F`` a factor, ``A`` an addend, ``M`` a mask, ``K`` a constant that is put into a register, ``O`` place
and size of a load or store (``O12:2``; the whole address where the ROM names it), ``C`` a function that is called and ``P`` the constants that it is handed, ``R`` a
constant that is given back.  ``gba_build_rule_numbers.py`` takes it from the ROM.

``rule_numbers.csv`` holds for every function of the runtime the functions of its callers when its name has no address of a ROM function (``beside``), how many of its numbers and calls stand in the order of the
ROM's code, which places of the ROM's code hold one of them (their count, ``-``, half the CRC-32), how many of its ``==`` and ``!=`` stand in order before the branch
that a compiler makes of them, how many masks only cut to the width of a register or record, and the numbers that do not stand
in the ROM's code or not so often, each with its use (``apart``).  A number may go on: through a small table, a choice, a name or a loop, or into a function whose parameter
is the place in a record, a mask or a limit.  ``ways`` and ``ways_held`` count again, with the uses that a number has there, and a
number of ``apart`` that the ROM's code shows in such a use has a ``*``; one that the code shows in this use, but fewer times than Python asks it, has a ``=``.  The others stand apart from the ROM:
a function may do the work of the functions that its ROM function calls (their numbers are put in where they are called), look after its own records, or refuse numbers that never come.

A changed number is a number that the ROM does not have, or it stands no longer in the order of the ROM.
"""
from __future__ import annotations

import ast
import collections
import csv
import functools
import re
import sys
import zlib
from pathlib import Path
from typing import Any, Iterable, Iterator, NamedTuple

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import game_folder

HERE = Path(__file__).resolve().parent
ROM, RULES = HERE / "rom_numbers.csv", HERE / "rule_numbers.csv"
MODULES = ("commands", "war_command", "army_editor", "roving", "month_events", "schemes", "new_game", "registered_officers", "system_menu", "cartridge_save", "game_loop")
ADDRESS = re.compile(r"(?<![0-9a-fA-F])(08[0-9a-fA-F]{6})(?![0-9a-fA-F])")
BRANCH = {"==": "N", "!=": "E"}  # the branch over the body
ANSWER = re.compile(r"r0|result|return")
WIDTHS = (0xFF, 0xFFFF, 0xFFFFFFFF)  # of the registers and records: written where Python has no width
WORDS = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=", ast.In: "in", ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not"}
PAIRS = {ast.Eq: 1, ast.NotEq: 0, ast.Lt: 2, ast.GtE: 2, ast.LtE: 3, ast.Gt: 3}  # as a compiler that jumps over the body writes them
TURNED = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}
STEPS = {ast.LShift: "shift", ast.RShift: "shift", ast.Mult: "factor", ast.FloorDiv: "divisor", ast.Mod: "rest", ast.Add: "add", ast.Sub: "add",
         ast.BitAnd: "mask", ast.BitOr: "mask", ast.BitXor: "mask"}


class Number(NamedTuple):
    use: str
    value: Any
    line: int
    address: int = 0  # of the function that the number is handed to
    word: str = ""  # of a comparison
    others: tuple[tuple[str, Any, int], ...] = ()  # what the code of the ROM may show instead: use, value, address

    def __str__(self) -> str:
        return f"{self.use} {self.address:08X} {self.value}" if self.address else f"{self.use} {self.value}"


# ---- the text of the runtime ------------------------------------------------------------------------------------------
def modules() -> list[str]:
    return [*MODULES, *sorted(path.stem for path in game_folder.GAME.glob("battle_*.py"))]


def addresses_in(text: str) -> tuple[int, ...]:
    """The addresses of the ROM that a text names; a pointer to a function is odd."""
    return tuple(dict.fromkeys(int(word, 16) & ~1 for word in ADDRESS.findall(text)))


def limit(word: str, value: int, left: bool) -> tuple[str, int]:
    """What a comparison with a number asks: the first number above the limit, or equality.  ``left``: the number stands left."""
    word = TURNED.get(word, word) if left else word
    if word in ("<", ">="):
        return "limit", value
    if word in ("<=", ">"):
        return "limit", value + 1
    return "equal", value


@functools.lru_cache(None)
def parsed(stem: str) -> tuple[ast.Module, str]:
    text = (game_folder.GAME / f"{stem}.py").read_text(encoding="utf-8")
    tree, lines = ast.parse(text), text.split("\n")
    whole = {one.name: one for one in tree.body if isinstance(one, ast.FunctionDef)}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            named = addresses_in(node.name) or node in whole.values() and addresses_in("\n".join(lines[node.lineno - 1:node.end_lineno]))
            node.address = named[-1] if named and (ADDRESS.search(node.name) or len(named) == 1) else 0
    _join(tree, whole)
    return tree, text


def _join(node: ast.AST, held: dict[str, ast.FunctionDef]) -> None:
    """A call by a bare name gets the function that it means (``meant``): one inside the same function, else one of the module."""
    if isinstance(node, ast.FunctionDef):
        held = held | {one.name: one for one in ast.walk(node) if isinstance(one, ast.FunctionDef) and one is not node}
    for one in ast.iter_child_nodes(node):
        if isinstance(one, ast.Call) and isinstance(one.func, ast.Name):
            one.func.meant = held.get(one.func.id)
        _join(one, held)


CAPITALS = re.compile(r"[A-Z][A-Z0-9_]*[A-Z0-9]")
LARGEST = 160  # numbers of a table that is read where a function names it; larger ones are data


def calls_something(node: ast.AST) -> bool:
    return not isinstance(node, ast.Lambda) and (isinstance(node, ast.Call) or any(map(calls_something, ast.iter_child_nodes(node))))


@functools.lru_cache(None)
def constants() -> dict[str, ast.AST]:
    """The numbers and small tables that a module names in capitals, without an address in the name: read where a function names them."""
    out: dict[str, list[ast.AST]] = {}
    for stem in modules():
        for one in parsed(stem)[0].body:
            for target in one.targets if isinstance(one, ast.Assign) else [one.target] if isinstance(one, ast.AnnAssign) and one.value is not None else ():
                if isinstance(target, ast.Name) and CAPITALS.fullmatch(target.id.lstrip("_")) and not any(one in rom() for one in addresses_in(target.id)):
                    count = sum(isinstance(sub, ast.Constant) and type(sub.value) is int for sub in ast.walk(one.value))
                    if 0 < count <= LARGEST and not calls_something(one.value):
                        out.setdefault(target.id, []).append(one.value)
    return {name: rows[0] for name, rows in out.items() if len({ast.dump(row) for row in rows}) == 1}


def constant_of(node: ast.AST) -> ast.AST | None:
    """What stands behind ``NAME`` or ``module.NAME``."""
    name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""
    return constants().get(name) if name and isinstance(node.ctx, ast.Load) else None


def number_in(node: ast.AST) -> int | None:
    if isinstance(node, (ast.Name, ast.Attribute)):
        node = constant_of(node)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = number_in(node.operand)
        return None if value is None else -value
    return node.value if isinstance(node, ast.Constant) and type(node.value) is int else None


def used(node: ast.AST, above: list[ast.AST]) -> Iterator[Number]:
    """The numbers below ``node`` in the order of the text, each with its use; a function inside with an address of its own is left out."""
    value = number_in(node)
    if value is not None:
        yield from _number(node, value, above)
        return
    if (behind := constant_of(node) if isinstance(node, (ast.Name, ast.Attribute)) else None) is not None:
        yield from used(behind, above)
        return
    if isinstance(node, ast.Slice) and (part := piece(node)) is not None:
        yield Number("part", part, node.lower.lineno)
        return
    if isinstance(node, ast.JoinedStr) or isinstance(node, (ast.FunctionDef, ast.ClassDef)) and above and ADDRESS.search(node.name):
        return
    if (size := index_of(node)) is not None:
        above.append(node)
        yield from used(node.left, above)
        above.pop()
        yield Number("size", size, node.lineno)
        return
    rows = list(ast.iter_child_nodes(node))
    if isinstance(node, ast.IfExp):
        rows = [node.test, node.body, node.orelse]
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        rows = [*node.args.defaults, *(one for one in node.args.kw_defaults if one is not None), *node.body]
    elif isinstance(node, (ast.AnnAssign, ast.arg)):
        rows = [one for one in (getattr(node, "target", None), getattr(node, "value", None)) if one is not None]
    if isinstance(node, ast.Compare):
        ends = [node.left, *node.comparators]
        for left, word, right in zip(ends, node.ops, ends[1:]):
            if type(word) in PAIRS and not any(isinstance(one, (ast.Constant, ast.Tuple)) or number_in(one) is not None for one in (left, right)):
                yield Number("pair", PAIRS[type(word)], node.lineno)
    above.append(node)
    target = called_by(node) if isinstance(node, ast.Call) else 0
    if target:  # what is handed stands behind the call, as in the row of the ROM
        found = [number for one in rows for number in used(one, above)]
        yield from (number for number in found if number.address != target)
        yield Number("call", target, node.lineno)
        yield from (number for number in found if number.address == target)
    else:
        for one in rows:
            yield from used(one, above)
    above.pop()


def index_of(node: ast.AST) -> int | None:
    """``address - EWRAM >> 1``, the index of a half, gives 2, ``>> 2`` that of a word 4; None for another shift."""
    if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.RShift) and isinstance(node.right, ast.Constant) and node.right.value in (1, 2)):
        return None
    return 1 << node.right.value if any(isinstance(one, ast.Name) and one.id == "EWRAM" for one in ast.walk(node.left)) else None


def piece(node: ast.Slice) -> str | None:
    """``raw[4:6]``: 4:2, ``raw[at + 4:at + 6]``: +4:2; None for another slice."""
    def split(one: ast.AST | None) -> tuple[str, int] | None:
        if one is None:
            return None
        if (value := number_in(one)) is not None:
            return "", value
        if isinstance(one, ast.BinOp) and isinstance(one.op, ast.Add) and (value := number_in(one.right)) is not None:
            return ast.dump(one.left), value
        return ast.dump(one), 0
    first, last = split(node.lower), split(node.upper)
    if node.step is not None or first is None or last is None or first[0] != last[0]:
        return None
    return f"{'+' if first[0] else ''}{first[1]}:{last[1] - first[1]}"


# the cell next to a cell: 0x0803F7B8 refuses terrain 0, 12 and 13, 0x0803F7F0 does not, 0x0803F660 gets the mode
STEPS_BY_MODE = {0: 0x0803F7B8, 1: 0x0803F7F0}


def called_by(node: ast.Call) -> int:
    """The function of the ROM that a call stands for, else 0; one body serves ``STEPS_BY_MODE``, there the mode names it."""
    name = getattr(node.func, "attr", getattr(node.func, "id", ""))
    if name == "gba_battle_project_neighbor":
        mode = next((word.value for word in node.keywords if word.arg == "mode"), None)
        return STEPS_BY_MODE[0] if mode is None else STEPS_BY_MODE.get(number_in(mode), 0x0803F660)
    named, body = addresses_in(name), body_of(node.func)
    return named[-1] if named else body.address if body is not None else 0


HANDED = {**dict.fromkeys(("offset", "at", "off", "field_offset"), "offset"), **dict.fromkeys(("mask", "bit", "bits", "selector_mask", "capability_mask"), "mask")}


@functools.lru_cache(None)
def bodies() -> dict[str, ast.FunctionDef]:
    """The functions and methods of the modules by their name; none for a name with two forms."""
    out: dict[str, list[ast.FunctionDef]] = {}
    for stem in modules():
        for home in (tree := parsed(stem)[0], *(one for one in tree.body if isinstance(one, ast.ClassDef))):
            for node in home.body:
                if isinstance(node, ast.FunctionDef):
                    out.setdefault(node.name, []).append(node)
    found = {name: rows[0] for name, rows in out.items() if len({(ast.dump(row.args), row.address) for row in rows}) == 1}
    for stem in modules():
        for one in parsed(stem)[0].body:
            if isinstance(one, ast.ImportFrom) and (home := (one.module or "").rpartition(".")[2]) in modules():
                held = {node.name: node for node in parsed(home)[0].body if isinstance(node, ast.FunctionDef)}
                found.update({name.asname: held[name.name] for name in one.names if name.asname and name.name in held})
    return found


def body_of(func: ast.AST) -> ast.FunctionDef | None:
    """The function of the runtime that a call names."""
    return getattr(func, "meant", None) or bodies().get(getattr(func, "attr", getattr(func, "id", "")))


def parameter(node: ast.AST, above: list[ast.AST]) -> tuple[ast.FunctionDef | None, str]:
    """The function and the parameter that get the number."""
    over, word = above[-1] if above else None, ""
    if isinstance(over, ast.keyword):
        over, word = above[-2], over.arg or ""
    if not isinstance(over, ast.Call) or node is over.func:
        return None, ""
    body = body_of(over.func)
    if not word and body is not None and node in over.args:
        names, at = [one.arg for one in body.args.args if one.arg != "self"], over.args.index(node)
        word = names[at] if at < len(names) else ""
    return body, word


def first_use(name: str, bodies_: Iterable[ast.AST]) -> tuple[ast.AST, list[ast.AST]] | None:
    """The first place where a name is read, with what stands around it."""
    def find(one: ast.AST, around: list[ast.AST]) -> tuple[ast.AST, list[ast.AST]] | None:
        if isinstance(one, ast.Name) and one.id == name and isinstance(one.ctx, ast.Load):
            return one, around
        return next((found for below in ast.iter_child_nodes(one) if (found := find(below, [*around, one])) is not None), None)
    return next((found for one in bodies_ if (found := find(one, [])) is not None), None)


def ends_range(node: ast.AST, over: ast.AST | None) -> bool:
    """Is the number the end of a ``range`` that counts upwards?"""
    return isinstance(over, ast.Call) and getattr(over.func, "id", "") == "range" and (
        node is over.args[-1] if len(over.args) < 3 else node is over.args[1] and (number_in(over.args[2]) or 0) > 0)


def walked(node: ast.AST, above: list[ast.AST]) -> tuple[ast.AST, list[ast.AST]] | None:
    """The first use of the name that a loop gives to the number of a row, with what stands around it."""
    place: list[int] = []
    for depth in (2, 3):
        if len(above) <= depth or not isinstance(row := above[1 - depth], (ast.Tuple, ast.List)):
            return None
        below = node if depth == 2 else above[-1]
        place.insert(0, next(at for at, one in enumerate(row.elts) if below in (one, constant_of(one))))
        loop = above[-depth]
        if isinstance(loop, (ast.comprehension, ast.For)) and loop.iter is row:
            break
    else:
        return None
    name = loop.target
    for at in place[1:]:
        if not isinstance(name, ast.Tuple):
            return None
        name = name.elts[at]
    if not isinstance(name, ast.Name):
        return None
    owner = above[-depth - 1] if isinstance(loop, ast.comprehension) else None
    return first_use(name.id, loop.body if owner is None else [*loop.ifs, *([owner.key, owner.value] if isinstance(owner, ast.DictComp) else [owner.elt])])


def goes_to(node: ast.AST, value: int, above: list[ast.AST], deep: int) -> Iterator[Number]:
    """The uses of a number that a choice, a small table or a name hands on."""
    over = above[-1] if above else None
    if deep > 4 or over is None:
        return
    if isinstance(over, ast.Dict) and any(key is node for key in over.keys):
        yield Number("case", value, 0)
    elif isinstance(over, (ast.Dict, ast.Tuple, ast.List)) or isinstance(over, ast.IfExp) and node is not over.test or isinstance(over, ast.Subscript) and node is not over.slice:
        yield from _number(over, value, above[:-1], deep + 1)
    elif isinstance(over, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
        name = over.targets[0] if isinstance(over, ast.Assign) else over.target
        home = next((one for one in reversed(above) if isinstance(one, ast.FunctionDef)), None)
        if isinstance(name, ast.Name) and home is not None and (inside := first_use(name.id, home.body)) is not None:
            yield from _number(*inside[:1], value, inside[1], deep + 1)


def handed_to(node: ast.AST, above: list[ast.AST]) -> int:
    """The address of the function of the ROM that gets the number as an argument, else 0."""
    for over in reversed(above):
        if isinstance(over, ast.Call):
            return called_by(over) if node is not over.func else 0
        if not isinstance(over, ast.keyword) and not (isinstance(over, ast.IfExp) and node is not over.test):
            return 0
        node = over
    return 0


def given_back(node: ast.AST, above: list[ast.AST]) -> bool:
    """Is the number the answer of the function?"""
    for over in reversed(above):
        if isinstance(over, ast.Return):
            return True
        if isinstance(over, ast.Dict):
            key = next((key for key, value in zip(over.keys, over.values) if value is node), None)
            return isinstance(key, ast.Constant) and isinstance(key.value, str) and ANSWER.match(key.value) is not None
        if not (isinstance(over, ast.IfExp) and node is not over.test or isinstance(over, ast.Tuple) and over.elts[0] is node):
            return False
        node = over
    return False


def _number(node: ast.AST, value: int, above: list[ast.AST], deep: int = 0) -> Iterator[Number]:
    over = above[-1] if above else None
    line = getattr(node, "lineno", 0)
    if 0x08000000 <= value < 0x08200000:  # a place of the ROM, a name
        return
    if isinstance(over, (ast.Tuple, ast.List)) and isinstance(node, (ast.Constant, ast.UnaryOp)) and (behind := walked(node, above)) is not None:
        for one in _number(behind[0], value, behind[1], deep):
            yield Number("const", value, line, others=((one.use, one.value, one.address), *one.others))
            return
    if isinstance(over, ast.Compare):
        ends = [over.left, *over.comparators]
        for left, word, right in zip(ends, over.ops, ends[1:]):
            if node is left or node is right:
                yield Number(*limit(WORDS[type(word)], value, node is left), line, word=WORDS[type(word)])
    elif isinstance(over, (ast.Tuple, ast.Set, ast.List)) and len(above) > 1 and isinstance(above[-2], ast.Compare):
        yield Number("case", value, line)
    elif isinstance(over, ast.UnaryOp) and isinstance(over.op, ast.Invert):
        yield Number("mask", value, line)
    elif isinstance(over, ast.BinOp) and type(over.op) in STEPS and not (node is over.left and isinstance(over.op, (ast.LShift, ast.RShift, ast.FloorDiv, ast.Mod))):
        yield Number(STEPS[type(over.op)], value, line)
    elif isinstance(over, ast.AugAssign) and type(over.op) in STEPS:
        yield Number(STEPS[type(over.op)], value, line)
    elif isinstance(over, (ast.Slice, ast.Subscript)):
        yield Number("offset", value, line)
    elif isinstance(over, ast.Call) and getattr(over.func, "id", "") in ("max", "min"):
        yield Number("clamp", value, line, others=(("const", value, 0),))
    elif isinstance(over, ast.Call) and getattr(over.func, "attr", "") in ("split", "replace") and node is over.args[-1]:
        yield Number("cut", value, line)
    elif isinstance(over, ast.Call) and getattr(over.func, "attr", "") == "to_bytes" and node is over.args[0]:
        yield Number("size", value, line)
    elif ends_range(node, over):
        yield Number("const", value, line, others=(("limit", value, 0),))
    elif (address := handed_to(node, above)) or parameter(node, above)[1]:
        body, word = parameter(node, above)
        inside = first_use(word, body.body) if body is not None and word and deep < 3 else None
        one = next(_number(*inside[:1], value, inside[1], deep + 1), None) if inside is not None else None
        others = [("const", value, 0), *([(HANDED[word], value, 0)] if word in HANDED else []), *([(one.use, one.value, one.address), *one.others] if one is not None else [])]
        yield Number("arg" if address else "const", value, line, address, others=tuple(dict.fromkeys(others)))
    elif given_back(node, above):
        yield Number("back", value, line, others=(("const", value, 0),))
    else:
        found = goes_to(node, value, above, deep)
        yield Number("const", value, line, others=tuple(dict.fromkeys(use for one in found for use in ((one.use, one.value, one.address), *one.others))))


def functions(stem: str, tree: ast.Module, text: str) -> Iterator[tuple[str, tuple[int, ...], ast.stmt]]:
    """Every function with the addresses of its name, else with those that its text names; every table of a module with an address in its name."""
    lines = text.split("\n")
    for one in tree.body:
        for target in one.targets if isinstance(one, ast.Assign) else [one.target] if isinstance(one, ast.AnnAssign) and one.value is not None else ():
            if isinstance(target, ast.Name) and (own := addresses_in(target.id)):
                yield f"{stem}:{target.id}", own, one

    def walk(node: ast.AST, name: str, held: tuple[int, ...]) -> Iterator[tuple[str, tuple[int, ...], ast.FunctionDef]]:
        for one in ast.iter_child_nodes(node):
            if isinstance(one, (ast.FunctionDef, ast.ClassDef)):
                own = addresses_in(one.name)
                full = f"{name}.{one.name}" if name else one.name
                if any(getattr(row, "attr", "") == "setter" for row in one.decorator_list):
                    full += ".setter"
                if isinstance(one, ast.FunctionDef) and (own or not isinstance(node, ast.FunctionDef)):
                    if own or held:
                        yield f"{stem}:{full}", own or held, one
                    else:
                        yield f"{stem}:{full}", addresses_in("\n".join(lines[one.lineno - 1:one.end_lineno])), one
                yield from walk(one, full, own or held)
            else:
                yield from walk(one, name, held)
    yield from walk(tree, "", ())


# ---- the code of the ROM ----------------------------------------------------------------------------------------------
@functools.lru_cache(None)
def rom() -> dict[int, tuple[tuple[str, int, int], ...]]:
    """address -> ((letter, number, second number), ...)"""
    out = {}
    with ROM.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            items = []
            for word in row["numbers"].split():
                first, _, second = word[1:].partition(":")
                items.append((word[0], int(first, 16) if word[0] == "C" else int(first), int(second or 0)))
            out[int(row["address"], 16)] = tuple(items)
    return out


def code_of(addresses: Iterable[int], called: frozenset[int], depth: int = 2) -> list[tuple[str, int, int]]:
    """The numbers of these functions in the order of the code; those of a called function where it is called, unless ``called`` names it."""
    out, table = [], rom()
    for address in addresses:
        target = 0
        for item in table.get(address, ()):
            if item[0] == "P":
                out.append(("P", item[1], target))
            elif item[0] != "C":
                out.append(item)
            else:
                target = item[1]
                out.append(item)
                if depth and target not in called:
                    out += code_of((target,), called, depth - 1)
    return out


def fits(use: str, value: Any, address: int, item: tuple[str, int, int]) -> bool:
    letter, number, more = item
    letter = "E" if letter == "N" else letter
    if letter == "T" or use == "pair":
        return letter == "T" and use == "pair" and value == number
    if letter == "C" or use == "call":
        return letter == "C" and use == "call" and value == number
    if use == "size":
        return letter == "O" and value == more
    if letter == "O" and value == number and number >= 0x02000000 and use in ("add", "const", "offset"):  # the whole address of a place in the memory
        return True
    if letter == "O" and use == "part":
        first, _, size = value.partition(":")
        return int(size) == more and (int(first) == number or first == "+0")
    if letter in "JOPR" or use in ("part", "arg", "back"):
        return (letter == "J" and use in ("equal", "case") and number <= value < number + more
                or letter == "O" and use == "offset" and (value == number or value * more == number)
                or (letter == "P" and use == "arg" and address == more or letter == "R" and use == "back") and (value - number) % 0x10000 == 0 and value > -0x8000)
    same = value == number or (value - number) % 0x10000 == 0 and value > -0x8000
    if use == "limit":
        return letter == "L" and same or letter == "E" and number == 0 and value == 1
    if use == "equal":
        return letter == "E" and same or letter == "L" and value == 0 and number == 1
    if use == "clamp":
        return letter == "L" and value in (number, number - 1)
    if use == "case":
        return letter == "E" and same or letter == "L" and value in (number, number - 1)
    if use == "shift":
        return letter == "S" and value == number or letter == "F" and 1 << (value & 31) == number
    if use in ("factor", "divisor"):
        return letter in "FK" and abs(value) == abs(number) or letter == "S" and abs(value) == 1 << number
    if use == "rest":
        return letter == "K" and same or letter == "M" and value == number + 1
    if use == "add":
        return letter == "A" and abs(value) == abs(number) or letter == "K" and (same or value == -number)
    if use == "mask":
        return letter in "MK" and (same or (value + number + 1) % 0x10000 == 0)
    if use == "offset":
        return letter in "AK" and value == number
    return letter in "KA" and same


def in_order(numbers: Iterable[Number], code: list[tuple[str, int, int]], onwards: bool = False) -> tuple[tuple[str, ...], list[Number], list[Number]]:
    """How many of the numbers stand in the code one after the other (the longest row that both have), which places of the code hold one of
    them, how many comparisons for equality stand there in order with their branch, how many masks are only a width; and the numbers that do
    not stand in the code, or not so often, and those of them that do not stand there at all.  ``onwards``: a number also has the uses that it has where it goes."""
    whole = (1 << len(code)) - 1
    row, equal, held, widths, apart, missing, masks, often = whole, whole, 0, 0, [], [], {}, collections.Counter()
    branches = {letter: sum(1 << at for at, item in enumerate(code) if item[0] == letter) for letter in "EN"}
    places: dict[tuple[str, int, int], list[int]] = {}
    for at, item in enumerate(code):
        places.setdefault(item, []).append(at)
    for one in numbers:
        if one.use == "mask" and one.value in WIDTHS or (one.use, one.value) == ("cut", 1):  # split(b"\0", 1): the first part
            widths += 1
            continue
        key = one.use, one.value, one.address, one.others if onwards else ()
        if key not in masks:
            uses = [key[:3], *key[3]]
            masks[key] = sum(1 << at for item, rows in places.items() if any(fits(*use, item) for use in uses) for at in rows)
        found = masks[key]
        often[key] += 1
        if often[key] > found.bit_count() and one.use not in ("call", "pair"):
            apart.append(one)
            if not found:
                missing.append(one)
        if not found:
            continue
        held |= found
        if one.word in BRANCH:
            both = equal & (some := found & branches[BRANCH[one.word]])
            equal = (equal + both | equal - both) & whole if some else equal
        both = row & found
        row = (row + both | row - both) & whole
    places_held = f"{held.bit_count()}-{zlib.crc32(held.to_bytes(len(code) // 8 + 1, 'little')) & 0xFFFF:04x}" if held else "0"
    return (str(len(code) - row.bit_count()), places_held, str(len(code) - equal.bit_count()), str(widths)), apart, missing


class Rule(NamedTuple):
    name: str
    counts: tuple[str, ...]  # in the order of the code, places of the code that are held, equalities with their branch, widths; the first two with the ways of the numbers
    apart: list[str]
    lines: dict[str, int]


def read(name: str, addresses: tuple[int, ...], node: ast.stmt, homes: dict[str, tuple[int, ...]]) -> Rule | None:
    """A function of the runtime beside its functions of the ROM and those of ``homes``; None for a table without a function."""
    own = tuple(dict.fromkeys((*(one for one in addresses if one in rom()), *homes.get(name, ()))))
    if not own and not isinstance(node, ast.FunctionDef):
        return None
    called = frozenset(address for one in ast.walk(node) if isinstance(one, ast.Call) for address in addresses_in(getattr(one.func, "attr", getattr(one.func, "id", ""))))
    numbers, code = list(used(node, [])), code_of(own, called | set(own))
    counts, apart, _missing = in_order(numbers, code)
    ways, still, missing = in_order(numbers, code, True)
    left, gone, words = collections.Counter(map(str, still)), collections.Counter(map(str, missing)), []
    for one in map(str, reversed(apart)):  # the last ones are those that are too many
        words.append(one + "*" if left[one] <= 0 else one if gone[one] > 0 else one + "=")
        gone[one] -= left[one] > 0
        left[one] -= 1
    return Rule(name, counts + ways[:2], words, {word: one.line for word, one in zip(words, reversed(apart))})


def words_of(apart: Iterable[str]) -> str:
    counts = collections.Counter(apart)
    return "; ".join(f"{word} x{many}" if many > 1 else word for word, many in sorted(counts.items()))


def read_module(stem: str, homes: dict[str, tuple[int, ...]]) -> list[Rule]:
    return [rule for name, addresses, node in functions(stem, *parsed(stem)) if (rule := read(name, addresses, node, homes)) is not None]


NOTHING = ("0",) * 6
COUNTS = ("in_order", "held", "equal", "widths", "ways", "ways_held")


def table() -> dict[str, tuple[tuple[str, ...], str]]:
    with RULES.open(encoding="utf-8", newline="") as handle:
        return {row["function"]: (tuple(row[name] for name in COUNTS), row["apart"]) for row in csv.DictReader(handle)}


def table_homes() -> dict[str, tuple[int, ...]]:
    with RULES.open(encoding="utf-8", newline="") as handle:
        return {row["function"]: tuple(int(word, 16) for word in row["beside"].split()) for row in csv.DictReader(handle) if row["beside"]}


def check(rule: Rule, held: dict[str, tuple[tuple[str, ...], str]]) -> list[str]:
    if rule.name not in held and rule.counts == NOTHING and not rule.apart:
        return []
    if rule.name not in held:
        return [f"{rule.name}: {RULES.name} has no such function"]
    counts, apart = held[rule.name]
    bad, known = [], collections.Counter()
    for word in apart.split("; ") if apart else ():
        name, _, many = word.partition(" x")
        known[name] += int(many or 1)
    mine = collections.Counter(rule.apart)
    bad += [f"{rule.name}:{rule.lines[word]}: the ROM function has no number for '{word}', or not so often" for word in mine if mine[word] > known[word]]
    bad += [f"{rule.name}: '{word}' of {RULES.name} is gone" for word in known if known[word] > mine[word]]
    for mine, wanted, what in zip(rule.counts, counts, ("numbers and calls in the order of the ROM's code", "places of the ROM's code held", "equalities with the branch of the ROM", "masks of a width",
                                                         "numbers and calls in the order, with the ways of the numbers", "places held, with the ways of the numbers")):
        if mine != wanted:
            bad.append(f"{rule.name}: {mine} {what}, {RULES.name} says {wanted}")
    return bad


def main() -> int:
    faults: list[str] = []
    held, homes, seen, numbers = table(), table_homes(), set(), 0
    for stem in modules():
        for rule in read_module(stem, homes):
            seen.add(rule.name)
            numbers += int(rule.counts[0])
            faults += check(rule, held)
    faults += [f"{name}: {RULES.name} names a function that is gone" for name in held if name not in seen]
    return audit_result.finish("rule_numbers_audit", f"{len(seen)} functions, {numbers} numbers and calls in the order of the ROM's code", (), faults)


if __name__ == "__main__":
    raise SystemExit(audit_result.ended("rule_numbers_audit", main))
