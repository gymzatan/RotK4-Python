"""Every place where the live game could stop, held against ``docs/STOP_RECORDS.csv``.

A stop is a record with a ``stop_addr`` or a ``NotImplementedError`` in a function that ``run_game.main`` reaches.  The
audit gives each one a class from the source alone:

``question``  the game asks the player; the branch has its answer in the tables of the loop, or a helper takes the branch.
``absent``    the test in front is never true: what it asks for is a place of the memory, which is always there in its full
              length, or a number that went through the ROM's own accessor.
``endless``   a chain in memory leads back to a member; the ROM walks it for ever.
``passed``    the record repeats the stop of a function that was called.
``stated``    the source alone does not prove it: ``docs/STOP_TESTS.csv`` gives for each test that is left the ROM address and
              the reason why it is never true.
``rom``       stated as well: the test can be true, and what the ROM does there hangs on memory that no rule writes.  The ledger has it.
``next``      stated as well: the caller compares the address or the branch and goes on in the ROM's own next function.
``open``      a rule that is still missing, or a test that nobody has explained yet.

``docs/PENDING_MARKS.csv`` does the same for the names in reached functions that say that something is pending, a
placeholder or unsupported: each function that sets one has a row with its names, their class and the reason why no rule
is missing.

A row ``* (function)`` of the tests speaks for every test of that function and says how many they are.  A new stop without a row
fails, a row without a stop fails, a class that the source no longer gives fails, and so does a test without words, words without
their test or a row that speaks for more or fewer tests than it says.

``docs/HANDLERS.csv`` holds every ``except`` of a reached function that neither raises nor hands its error on nor gives a stop: what
it does instead and why that is no missing rule.  A second way to import a module needs no row, but it waits for ``ImportError`` only.
A record that can carry a stop may not be thrown away by a statement of its own, and no walk along a chain ends in silence at a member it has met.

What is ``open`` stands with its address in an item of ``docs/REMAINING_BOUNDARIES.md`` that is not ticked, what is ``rom`` among the tests in
an item of it; every address where the ledger says that the program stops (停在, 停住, 抛出) stands in one of the tables here.
Every item of the ledger, ticked or not, names a file of the repository or an address inside a function of ``docs/ROM_FUNCTION_COVERAGE.csv``,
where its Python owner and its proof stand; and ``docs/TESTING.md`` names every audit of this folder.

``docs/RAISES.csv`` holds every other ``raise`` and every ``assert`` of a reached function: the test in front of it, the error, whether the source
alone proves that it never comes to it (``source``), its class and the reason.  A new one without a row and a row without one
fail.

``argument``  the program itself would have called the function wrongly.
``memory``    the memory would have to hold there what no rule writes; the reason names who writes the place.
``player``    an answer that the question did not offer.
``file``      a file of ``game_data`` or a cartridge image is missing or broken.
``passed``    the stop of a function that was called goes on; it stands in ``docs/STOP_RECORDS.csv`` where it begins.
``endless``   a chain in memory leads back to a member; the ROM walks it for ever.
``rom``       the ROM itself leaves its tables or its memory there: the address and the reason say what it would do.
``open``      the ROM goes on there and the program does not yet: a gap, the ledger has it.
"""
from __future__ import annotations

import argparse
import ast
import collections
import csv
import importlib
import itertools
import re
import sys
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import game_folder
import audit_result
import run_game

TABLE = ROOT / "docs" / "STOP_RECORDS.csv"
COLUMNS = ("module", "function", "stop", "branch", "places", "class", "tests")
TESTS = ROOT / "docs" / "STOP_TESTS.csv"
TEST_COLUMNS = ("test", "tests", "class", "address", "reason")
HANDLERS = ROOT / "docs" / "HANDLERS.csv"
HANDLER_COLUMNS = ("module", "function", "error", "instead", "places", "reason")
LEDGER = ROOT.parent / "docs" / "REMAINING_BOUNDARIES.md"
MARKS = ROOT / "docs" / "PENDING_MARKS.csv"
MARK_COLUMNS = ("module", "function", "marks", "class", "reason")
RAISES = ROOT / "docs" / "RAISES.csv"
RAISE_COLUMNS = ("module", "function", "test", "error", "places", "proved", "class", "address", "reason")
RAISE_CLASSES = ("argument", "memory", "player", "file", "passed", "endless", "rom", "open")
MARK = re.compile(r"pending|placeholder|unsupported|missing(?!_ok)|not_(?:re)?built|not_(?:yet|done|implemented|modeled)|unimplemented|unresolved|unknown|todo|fixme|stub|fallback|approx|guess", re.I)
MARK_CLASSES = ("screen", "wait", "field", "decided")  # a window, text or tile that the command line prints instead; a command that waits for an answer; a cell of a record; false whenever the function returns to a rule
WORST = ("open", "rom", "question", "endless", "next", "stated")  # the class of a stop with several tests left is the first of theirs
FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)
Key = tuple[Any, ...]  # module, function and, in a proof, the call that leads there
Why = frozenset[str]
NEVER: Why = frozenset()
NOTHING: Why = frozenset({"None"})
ANSWER = "the answer of the player"

# The ROM's own accessors: every number gives a record that exists.  ``main`` runs them over all numbers.
ACCESSORS = {("_gba_officer_slot", None): (1, 400)}  # function and place in what it returns
RECORDS = {"get_city": (0, 0x2A), "get_force": (0, 0x18), "get_officer": (1, 400)}
BLOCKS = {"gba_runtime_a_raw_record": 0x14, "gba_runtime_b_raw_record": 0x1C, "gba_profile_raw_record": 0x24, "gba_runtime_raw_record": 0x38}
ROWS = {"officers", "cities", "forces"}  # the lists of the records: an index out of them raises, it gives no None
CELLS = {"memory": 0xFF, "view": 0xFF, "halves": 0xFFFF, "words": 0xFFFFFFFF}
# Never a ValueError for these numbers: ``main`` calls them with all of them.
TOTAL = {"gba_item_effect_value_0805fe94": (range(0x20), range(0x24))}
# The readers of rom_tables give the bytes in the full length that was asked for or end the game with ``RomDataMissing``.
TABLES = {"read", "u8", "u16", "u32", "u16s", "cstring", "message_bank", "field_tiles", "brushwood_cells", "battle_terrain"}
SAME = {"bytes", "bytearray", "memoryview"}
KINDS = {"bytes", "bytearray", "memoryview", "list", "tuple", "Sequence"}
PLAIN = {"int", "len", "bool", "min", "max", "sum", "range", "str", "abs", "set", "dict", "any", "all", "sorted", "list", "tuple", "enumerate", "zip"}


def shown(node: Any) -> str:
    if isinstance(node, tuple):
        return "%s %s" % (node[0], shown(node[-1]))
    return re.sub(r"\s+", " ", ast.unparse(node))


def constant(node: Any) -> Any:
    return node.value if isinstance(node, ast.Constant) else None


def why(*texts: str) -> Why:
    return frozenset(texts)


def single(test: ast.Compare) -> list[ast.Compare]:
    """``a <= b < c`` as ``a <= b`` and ``b < c``."""
    return [ast.Compare(left=left, ops=[op], comparators=[right]) for left, op, right in zip([test.left, *test.comparators], test.ops, test.comparators)]


def places_of(structures: Any) -> tuple[dict[str, tuple[int, int]], dict[str, int], set[str]]:
    """The names of the memory: the numbers a place can hold, the length of a block, the blocks whose cells are halfwords."""
    numbers: dict[str, tuple[int, int]] = {}
    blocks = dict(BLOCKS)
    halves = set()
    for table in (structures.OFFICER_A_FIELDS, structures.OFFICER_B_FIELDS, structures.CITY_FIELDS, structures.FORCE_FIELDS):
        for name, _offset, width, empty in table:
            low, high = numbers.get(name, (0, 0))
            numbers[name] = min(low, 0 if empty is None else -1), max(high, (1 << 8 * width) - 1)
    for name, _address, kind in (*structures.WORK_FIELDS, *structures.ESTIMATE_FIELDS, *structures.BATTLE_FIELDS):
        if isinstance(kind, str):
            numbers[name] = 0, (1 << int(kind[1:])) - 1
        else:
            blocks[name] = min(blocks.get(name, 1 << 20), kind if isinstance(kind, int) else kind[1])
            if isinstance(kind, tuple) and kind[0] == "halves":
                halves.add(name)
    return numbers, blocks, halves


def say(key: Key, text: str) -> Why:
    return frozenset(["%s (%s)" % (text, key[1])])


# ---- what the game reaches ---------------------------------------------------------------------------------------------
class Graph:
    """The functions ``run_game.main`` reaches; every name is resolved in its own module.

    An attribute of something unknown counts for every method of that name and, when the base is a local name or a call,
    for every function of that name.  The text of a ``getattr`` counts like an attribute.
    """

    def __init__(self, sources: Iterable[Path]) -> None:
        self.trees: dict[str, ast.Module] = {}
        self.env: dict[str, dict[str, Any]] = {}
        self.nodes: dict[Key, Any] = {}
        self.methods: dict[str, list[Key]] = collections.defaultdict(list)
        self.functions: dict[str, list[Key]] = collections.defaultdict(list)
        self.values: dict[Key, set[Key]] = {}
        for path in sources:
            self.trees[path.stem] = ast.parse(path.read_text(encoding="utf-8"))
        for module, tree in self.trees.items():
            self._own(module, tree)
        self.changed = {(module, name) for module, tree in self.trees.items() for at in ast.walk(tree) if isinstance(at, ast.Global) for name in at.names}
        self.reached: dict[Key, Any] = {}
        todo = [("run_game", "main")]
        for module, tree in self.trees.items():
            todo += self._import_code(module, tree)
        seen: set[Key] = set()
        while todo:
            item = todo.pop()
            if item in seen:
                continue
            seen.add(item)
            if item in self.values:
                todo += self.values[item]
            elif item in self.nodes:
                self.reached[item] = self.nodes[item]
                todo += self._uses(item[0], self.nodes[item])

    def _module(self, text: str | None) -> str | None:
        last = (text or "").split(".")[-1]
        return next((name for name in (last, last.removeprefix("gba_")) if name in self.trees), None)

    def _import(self, node: Any, env: dict[str, Any]) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if module := self._module(alias.name):
                    env[alias.asname or alias.name.split(".")[0]] = ("mod", module)
            return
        module = self._module(node.module)
        for alias in node.names:
            name = alias.asname or alias.name
            inner = self._module(alias.name) if module is None or node.module in (None, "data", "game") else None
            if inner:
                env[name] = ("mod", inner)
            elif module and alias.name == "*":
                env.setdefault("*", []).append(module)
            elif module:
                env[name] = ("from", module, alias.name)

    @staticmethod
    def _statements(tree: ast.Module) -> Iterable[Any]:
        stack = list(tree.body)[::-1]
        while stack:
            node = stack.pop()
            if isinstance(node, (ast.If, ast.Try, ast.With, ast.For)):
                for field in ("body", "orelse", "finalbody"):
                    stack += list(getattr(node, field, []))[::-1]
                for handler in getattr(node, "handlers", []):
                    stack += handler.body[::-1]
            else:
                yield node

    @staticmethod
    def _statements_of_handlers(tree: ast.Module) -> Iterable[Any]:
        """The handlers around the statements of a module, without what its functions have."""
        stack = list(tree.body)
        while stack:
            node = stack.pop()
            if not isinstance(node, (*FUNCS, ast.Lambda)):
                if isinstance(node, ast.ExceptHandler):
                    yield node
                else:
                    stack += ast.iter_child_nodes(node)

    @staticmethod
    def _targets(node: Any) -> list[str]:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return [name.id for target in targets for name in ast.walk(target) if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)]

    def _own(self, module: str, tree: ast.Module) -> None:
        env = self.env[module] = {}
        for node in self._statements(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self._import(node, env)
            elif isinstance(node, (*FUNCS, ast.ClassDef)):
                env[node.name] = ("def", module, node.name)
                self.nodes[module, node.name] = node
                self.functions[node.name].append((module, node.name))
                for sub in node.body if isinstance(node, ast.ClassDef) else ():
                    if isinstance(sub, FUNCS):
                        self.nodes[module, node.name + "." + sub.name] = sub
                        self.methods[sub.name].append((module, node.name + "." + sub.name))
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                for name in self._targets(node):
                    env[name] = ("value", module, name)

    def _import_code(self, module: str, tree: ast.Module) -> list[Key]:
        """What runs when the module is loaded; a constant counts only when somebody names it."""
        out: set[Key] = set()
        for node in self._statements(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom, *FUNCS, ast.ClassDef)):
                continue
            names = self._targets(node) if isinstance(node, (ast.Assign, ast.AnnAssign)) else []
            if "__all__" in names:
                continue
            if not names:
                out |= self._uses(module, node)
            elif node.value is not None:
                used = self._uses(module, node)
                for name in names:
                    self.values.setdefault((module, "=" + name), set()).update(used)
                for call in ast.walk(node.value):
                    if isinstance(call, ast.Call):
                        out |= self._uses(module, call.func)
        return list(out)

    def resolve(self, module: str, name: str, local: dict[str, Any] | None = None) -> Any:
        entry = (local or {}).get(name) or self.env[module].get(name)
        for _step in range(6):
            if entry is None:
                star = next((star for star in self.env[module].get("*", ()) if name in self.env[star]), None)
                if star is None:
                    return None
                entry, module = self.env[star][name], star
            if entry[0] != "from":
                return entry
            module, name = entry[1], entry[2]
            entry = self.env[module].get(name)
        return None

    def _uses(self, module: str, node: Any) -> set[Key]:
        out: set[Key] = set()
        local: dict[str, Any] = {}
        stored: set[str] = set()
        if isinstance(node, FUNCS):
            stored = {arg.arg for arg in ast.walk(node.args) if isinstance(arg, ast.arg)}
            declared = {name for sub in ast.walk(node) if isinstance(sub, ast.Global) for name in sub.names}
            for sub in ast.walk(node):
                if isinstance(sub, (ast.Import, ast.ImportFrom)):
                    self._import(sub, local)
                elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store) and sub.id not in declared or isinstance(sub, FUNCS) and sub is not node:
                    stored.add(sub.id if isinstance(sub, ast.Name) else sub.name)
        if isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, FUNCS):
                    if sub.name.startswith("__"):
                        out.add((module, node.name + "." + sub.name))
                    for one in sub.decorator_list:
                        out |= self._uses(module, one)
                else:
                    out |= self._uses(module, sub)
            for base in (*node.bases, *node.decorator_list):
                out |= self._uses(module, base)
            return out

        def add(entry: Any) -> None:
            if entry and entry[0] != "mod":
                out.add((entry[1], entry[2] if entry[0] == "def" else "=" + entry[2]))

        def by_name(name: str, loose: bool) -> None:
            out.update(self.methods.get(name, ()))
            if loose:
                out.update(self.functions.get(name, ()))

        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                if sub.id not in stored or sub.id in local:
                    add(self.resolve(module, sub.id, local))
            elif isinstance(sub, ast.Attribute):
                base = sub.value
                if not isinstance(base, ast.Name):
                    by_name(sub.attr, isinstance(base, ast.Call))
                    continue
                entry = None if base.id in stored and base.id not in local else self.resolve(module, base.id, local)
                if entry and entry[0] == "mod":
                    add(self.resolve(entry[1], sub.attr))
                elif entry and entry[0] == "def" and (entry[1], entry[2] + "." + sub.attr) in self.nodes:
                    out.add((entry[1], entry[2] + "." + sub.attr))
                else:
                    by_name(sub.attr, base.id not in ("self", "state") and entry is None)
            elif isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id in ("getattr", "hasattr") and len(sub.args) > 1:
                if isinstance(constant(sub.args[1]), str):
                    by_name(sub.args[1].value, True)
        return out


# ---- what a test in front of a stop can mean ---------------------------------------------------------------------------
class Scope:
    """The bindings of one function."""

    def __init__(self, node: Any) -> None:
        self.node = node
        self.names: dict[str, list[Any]] = collections.defaultdict(list)
        self.local: dict[str, Any] = {}  # what the function itself imports
        self.parents = {child: at for at in ast.walk(node) for child in ast.iter_child_nodes(at)}
        self.args = [arg.arg for arg in (*node.args.posonlyargs, *node.args.args)]
        self.given = {arg.arg for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)}
        defaults = node.args.defaults
        self.defaults = dict(zip(self.args[len(self.args) - len(defaults):], defaults))
        self.defaults |= {arg.arg: value for arg, value in zip(node.args.kwonlyargs, node.args.kw_defaults) if value is not None}
        self.places: dict[int, Any] = {}
        for at in ast.walk(node):
            self.at = at
            if isinstance(at, ast.Assign):
                for target in at.targets:
                    self.bind(target, at.value)
            elif isinstance(at, (ast.AnnAssign, ast.NamedExpr)) and at.value is not None:
                self.bind(at.target, at.value)
            elif isinstance(at, ast.AugAssign):
                self.bind(at.target, ("changed", at))
            elif isinstance(at, (ast.For, ast.comprehension)):
                self.bind(at.target, ("each", at.iter))
            elif isinstance(at, ast.withitem) and at.optional_vars is not None:
                self.bind(at.optional_vars, at.context_expr)

    def bind(self, target: Any, value: Any) -> None:
        if isinstance(target, ast.Name):
            self.names[target.id].append(value)
            if isinstance(self.at, ast.stmt):
                self.places[id(value)] = self.at
        elif isinstance(target, (ast.Tuple, ast.List)):
            whole = isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts)
            for index, one in enumerate(target.elts):
                self.bind(one, value.elts[index] if whole else ("item", index, value))

    def outer(self, at: Any) -> Iterable[tuple[Any, Any]]:
        """The nodes around ``at`` with the child that leads there."""
        while at is not self.node:
            yield self.parents[at], at
            at = self.parents[at]

    def own(self, at: Any) -> bool:
        return not any(isinstance(parent, (*FUNCS, ast.Lambda)) and parent is not self.node for parent, _child in self.outer(at))


class Numbers:
    """All numbers an expression can be, or None when they are not known one by one."""

    def __init__(self, every: Iterable[int] | None) -> None:
        self.every = None if every is None else frozenset(every)
        if self.every is not None and len(self.every) > 1024:
            self.every = None

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Numbers) and self.every == other.every

    def __bool__(self) -> bool:
        return self.every is not None


class Proof:
    """Which tests can be true at all, when every place of the memory is there and every record number is taken as the ROM takes it.

    ``none`` / ``some`` / ``record`` give the reasons why a value may be None or empty / not None / a dict; no reason
    means that it cannot be.  A function is judged with the arguments of the last ``DEPTH`` calls that lead to it; what
    comes from further up is taken from all callers.
    """

    DEPTH = 3

    def __init__(self, graph: Graph, modules: dict[str, Any]) -> None:
        self.graph, self.modules = graph, modules
        self.places, self.blocks, self.halves = places_of(modules["structures"])
        self.scopes: dict[Key, Scope] = {}
        self.done: dict[Any, Any] = {}
        self.before: dict[Any, Any] = {}
        self.calls: dict[Key, list[tuple[Key, ast.Call]]] = collections.defaultdict(list)
        self.loose: set[Key] = set()
        for key, node in graph.reached.items():
            if isinstance(node, FUNCS):
                called = set()
                for at in ast.walk(node):
                    if isinstance(at, ast.Call) and (to := self.target(key, at)):
                        self.calls[to].append((key, at))
                        called.add(at.func)
                for at in ast.walk(node):
                    if isinstance(at, (ast.Name, ast.Attribute)) and isinstance(at.ctx, ast.Load) and at not in called:
                        if to := self.target(key, ast.Call(func=at, args=[], keywords=[])):
                            self.loose.add(to)
                        elif isinstance(at, ast.Attribute):
                            self.loose.update(graph.functions.get(at.attr, ()))
                    elif isinstance(at, ast.Constant) and isinstance(at.value, str):
                        self.loose.update(graph.functions.get(at.value, ()))
        for used in graph.values.values():
            self.loose |= used

    def scope(self, key: Key) -> Scope:
        key = key[:2]
        if key not in self.scopes:
            self.scopes[key] = scope = Scope(self.graph.nodes[key])
            for at in ast.walk(scope.node):
                if isinstance(at, (ast.Import, ast.ImportFrom)):
                    self.graph._import(at, scope.local)
        return self.scopes[key]

    def into(self, key: Key, call: ast.Call) -> Key | None:
        """The function a call means, with the call."""
        to = self.target(key, call)
        if to is None:
            return None
        return (*to, (self.short(key, self.DEPTH - 1), call))

    def short(self, key: Key, depth: int) -> Key:
        """The function with the last ``depth`` calls that led to it."""
        if len(key) == 2 or not depth:
            return key[:2]
        return (*key[:2], (self.short(key[2][0], depth - 1), key[2][1]))

    def target(self, key: Key, call: ast.Call) -> Key | None:
        """The function a call means."""
        func, scope = call.func, self.scope(key)
        entry = None
        if isinstance(func, ast.Name) and func.id not in scope.names and func.id not in scope.given:
            entry = self.graph.resolve(key[0], func.id, scope.local)
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id not in scope.names and func.value.id not in scope.given:
            entry = self.graph.resolve(key[0], func.value.id, scope.local)
            entry = self.graph.resolve(entry[1], func.attr) if entry and entry[0] == "mod" else None
        found = (entry[1], entry[2]) if entry and entry[0] == "def" else None
        return found if isinstance(self.graph.nodes.get(found), FUNCS) else None

    def known(self, mark: Any, start: Any, make: Any) -> Any:
        """``make()`` once per mark and round; a circle takes the value of the round before, first ``start``.  Reasons only grow."""
        if mark not in self.done:
            self.done[mark] = old = self.before.get(mark, start)
            new = make()
            self.done[mark] = old | new if isinstance(new, frozenset) else min(old, new) if mark[0] == "size" else new
        return self.done[mark]

    def settled(self, make: Any) -> Any:
        """``make()`` again and again until no reason is new and no range grows: only then the circles prove what they say."""
        def same(old: Any, new: Any) -> bool:
            if isinstance(new, tuple):
                return old[0] <= new[0] and new[1] <= old[1]
            return bool(old) == bool(new) if isinstance(new, frozenset) else old == new

        for _round in range(12):
            self.done = {}
            out = make()
            if self.done.keys() == self.before.keys() and all(same(self.before[mark], new) for mark, new in self.done.items()):
                return out
            self.before = self.done
        raise RuntimeError("the reasons do not settle")

    def bound(self, key: Key, node: ast.Name) -> tuple[list[Any], bool]:
        """The values a name can have at this place and whether the argument itself is one of them.

        An assignment behind an impossible test gives none; one that every way to the place takes ends the ones in front of
        it; one further down counts only when a loop leads back.
        """
        scope, name = self.scope(key), node.id
        values, given = list(scope.names.get(name, ())), name in scope.given
        if len(values) + given < 2:
            return values, given
        def runs(at: Any) -> bool:
            return self.known(("around", key, id(at)), NEVER, lambda: why("always") if (found := self.around(key, at)) is None else found) != NEVER

        values = [value for value in values if id(value) not in scope.places or runs(scope.places[id(value)])]
        if node not in scope.parents:
            return values, given
        around = list(scope.outer(node))
        own = {child for _parent, child in around}
        loops = [parent for parent, _child in around if isinstance(parent, (ast.For, ast.While))]
        last = None
        for value in values:
            at = scope.places.get(id(value))
            if at is None:
                continue
            if at in own:
                sure = isinstance(at, ast.For) and any(parent is at and child in at.body for parent, child in around)
            else:
                blocks_of = [getattr(scope.parents[at], field, None) for field in ("body", "orelse", "finalbody")]
                sure = at.lineno < node.lineno and any(isinstance(block, list) and at in block and own & set(block) for block in blocks_of)
            if sure and (last is None or at.lineno > last.lineno):
                last = at

        def inside(at: Any, loop: Any) -> bool:
            return at is loop or any(parent is loop for parent, _child in scope.outer(at))

        def comes(at: Any) -> bool:
            if at is last:
                return True
            if at not in own and at.lineno < node.lineno:
                return last is None or at.lineno > last.lineno
            return any(inside(at, loop) and not (last is not None and inside(last, loop)) for loop in loops)

        return [value for value in values if id(value) not in scope.places or comes(scope.places[id(value)])], given and last is None

    def holds(self, key: Key, node: ast.Name) -> Iterable[tuple[Any, bool]]:
        """The tests that lead to the place, as true or false, as far as the name still has the value that was tested."""
        scope = self.scope(key)
        if node not in scope.parents:
            return
        lines = [scope.places[id(value)].lineno for value in scope.names.get(node.id, ()) if id(value) in scope.places]

        def fresh(at: Any) -> bool:
            return not any(at.lineno < line < node.lineno for line in lines)

        for parent, child in scope.outer(node):
            if isinstance(parent, ast.BoolOp):
                for one in parent.values[:parent.values.index(child)]:
                    yield one, isinstance(parent.op, ast.And)
            if isinstance(parent, (ast.If, ast.IfExp, ast.While)) and child is not parent.test and fresh(parent):
                yield parent.test, child in (parent.body if isinstance(parent.body, list) else [parent.body])
            for field in ("body", "orelse", "finalbody"):
                block = getattr(parent, field, None)
                for before in block[:block.index(child)] if isinstance(block, list) and child in block else ():
                    if isinstance(before, ast.If) and not before.orelse and isinstance(before.body[-1], (ast.Return, ast.Raise, ast.Continue, ast.Break)) and fresh(before):
                        yield before.test, False

    def there(self, key: Key, node: ast.Name) -> bool:
        """A test in front has shown that the name is not None."""
        def tells(test: Any, true: bool) -> bool:
            if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                return tells(test.operand, not true)
            if isinstance(test, ast.BoolOp):
                found = [tells(one, true) for one in test.values]
                return any(found) if isinstance(test.op, ast.And) is true else all(found)
            if isinstance(test, ast.Compare) and len(test.ops) == 1 and constant(test.comparators[0]) is None and isinstance(test.comparators[0], ast.Constant):
                return shown(test.left) == node.id and isinstance(test.ops[0], ast.IsNot if true else ast.Is)
            if isinstance(test, ast.Call) and shown(test.func) == "isinstance":
                return true and shown(test.args[0]) == node.id
            return true and isinstance(test, ast.Name) and test.id == node.id
        return any(tells(test, true) for test, true in self.holds(key, node))

    # ---- arguments
    def given(self, key: Key, name: str) -> list[tuple[Key, Any]] | None:
        """What the callers hand over, or None when somebody calls it out of sight."""
        scope = self.scope(key)
        if len(key) == 2 and (key in self.loose or "." in key[1]):
            return None
        if len(key) == 2 and not self.calls[key]:
            return None
        out: list[tuple[Key, Any]] = []
        for caller, call in self.calls[key] if len(key) == 2 else (key[2],):
            if any(isinstance(arg, ast.Starred) for arg in call.args) or any(word.arg is None for word in call.keywords):
                return None
            words = {word.arg: word.value for word in call.keywords}
            place = scope.args.index(name) if name in scope.args else len(call.args)
            if name in words:
                out.append((caller, words[name]))
            elif place < len(call.args):
                out.append((caller, call.args[place]))
            elif name in scope.defaults:
                out.append((key, scope.defaults[name]))
            else:
                return None
        return out

    def through(self, mode: str, key: Key, name: str) -> Why:
        def look() -> Why:
            handed = self.given(key, name)
            if handed is None:
                return why("argument %s of %s" % (name, key[1]))
            return NEVER.union(*(getattr(self, mode)(caller, value) for caller, value in handed))
        return self.known((mode, "argument", key, name), NEVER, look)

    def names(self, mode: str, key: Key, node: ast.Name) -> Why:
        values, given = self.bound(key, node)

        def look() -> Why:
            out = NEVER.union(*(getattr(self, mode)(key, value) for value in values))
            return out | self.through(mode, key, node.id) if given else out
        return self.known((mode, key, node.id, given, *map(id, values)), NEVER, look)

    # ---- None, empty, too short
    def none(self, key: Key, node: Any) -> Why:
        if isinstance(node, tuple):
            return self.part("none", key, node)
        if isinstance(node, ast.Constant):
            return why("None") if node.value is None else NEVER
        if isinstance(node, ast.Name):
            scope = self.scope(key)
            if node.id == "state":
                return NEVER
            if node.id not in scope.names and node.id not in scope.given:
                entry = self.graph.resolve(key[0], node.id, scope.local)
                if entry and (entry[0] != "value" or entry[1:] not in self.graph.changed and getattr(self.modules.get(entry[1]), entry[2], None) is not None):
                    return NEVER
                return why("name " + node.id)
            return NEVER if self.there(key, node) else self.names("none", key, node)
        if isinstance(node, ast.IfExp):
            if re.search(r" is not None|isinstance\(", ast.unparse(node.test)) and self.absent(key, ast.UnaryOp(op=ast.Not(), operand=node.test)) == NEVER:
                return self.none(key, node.body)
            return self.none(key, node.body) | self.none(key, node.orelse)
        if isinstance(node, ast.BoolOp):
            return self.none(key, node.values[0 if isinstance(node.op, ast.Or) else -1])
        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Slice):
                return self.none(key, node.value)
            if self.cell(key, node.value) or isinstance(node.value, ast.Attribute) and node.value.attr in ROWS:
                return NEVER
            return self.part("none", key, ("item", node.slice, node.value))
        if isinstance(node, ast.Attribute):
            return self.attribute(node)
        if isinstance(node, ast.Call):
            return self.call("none", key, node, None)
        return NEVER

    def words(self, key: Key, node: Any) -> set[str]:
        """The texts that the callers hand over for an argument."""
        if not isinstance(node, ast.Name) or node.id not in self.scope(key).given or self.scope(key).names.get(node.id):
            return set()
        handed = self.given(key, node.id)
        out = {constant(value) for _caller, value in handed or ()}
        return out if all(isinstance(value, str) for value in out) else set()

    def attribute(self, node: ast.Attribute) -> Why:
        """A name of the memory is never None; what the state keeps beside it may be."""
        return NEVER if node.attr in self.places or node.attr in self.blocks or node.attr in ROWS | CELLS.keys() else why("attribute " + shown(node)[:50])

    def cell(self, key: Key, node: Any) -> int:
        """The greatest number in a cell of what ``node`` names; 0 when it is no block of the memory."""
        if isinstance(node, ast.Attribute):
            if node.attr in CELLS:
                return CELLS[node.attr]
            return 0 if node.attr not in self.blocks else 0xFFFF if node.attr in self.halves else 0xFF
        if isinstance(node, ast.Name) and (node.id in self.scope(key).names or node.id in self.scope(key).given):
            values, given = self.bound(key, node)

            def look() -> int:
                parts = [(key, value) for value in values]
                if given:
                    handed = self.given(key, node.id)
                    parts += [(key, None)] if handed is None else handed
                found = [self.cell(at, value) for at, value in parts]
                return max(found) if found and all(found) else 0
            return self.known(("cell", key, node.id, given, *map(id, values)), 0, look)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in SAME | {"tuple", "list"} and len(node.args) == 1:
                return self.cell(key, node.args[0])
            return 0xFF if self.is_read(key, node) else 0
        return self.cell(key, node.value) if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice) else 0

    def is_read(self, key: Key, node: ast.Call) -> bool:
        """``state.read(address, size)`` and ``rom_tables.read(address, size)`` give so many bytes."""
        if not isinstance(node.func, ast.Attribute) or node.func.attr != "read" or len(node.args) != 2:
            return False
        to = self.target(key, node)
        return to == ("rom_tables", "read") or to is None and shown(node.func.value).rpartition(".")[2] == "state"

    def lengths(self, key: Key, node: Any) -> frozenset[Any]:
        """Every length a value can have; None among them when it is not known."""
        nothing = frozenset([None])
        if isinstance(node, ast.Attribute):
            return frozenset([self.field(key, node.value, node.attr)]) if node.attr in self.blocks else nothing
        if isinstance(node, ast.Name) and (node.id in self.scope(key).names or node.id in self.scope(key).given):
            values, given = self.bound(key, node)

            def look() -> frozenset[Any]:
                parts = [(key, value) for value in values]
                if given:
                    handed = self.given(key, node.id)
                    parts += [(key, None)] if handed is None else handed
                return frozenset().union(*(self.lengths(at, value) for at, value in parts)) if parts else nothing
            return self.known(("lengths", key, node.id, given, *map(id, values)), frozenset(), look)
        if isinstance(node, ast.Name):
            entry = self.graph.resolve(key[0], node.id)
            value = getattr(self.modules.get(entry[1]), entry[2], None) if entry and entry[0] == "value" else None
            return frozenset([len(value)]) if isinstance(value, (bytes, tuple)) else nothing
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice) and node.slice.upper is not None:
            first, last = self.range(key, node.slice.lower) if node.slice.lower else (0, 0), self.range(key, node.slice.upper)
            whole = self.lengths(key, node.value)
            if None not in whole and first[0] == first[1] >= 0 and last[0] == last[1] and last[1] <= min(whole, default=0):
                return frozenset([last[0] - first[0]])
            return nothing
        if isinstance(node, ast.Call):
            if self.is_read(key, node):
                low, high = self.range(key, node.args[1])
                return frozenset([low]) if low == high else nothing
            if isinstance(node.func, ast.Name) and node.func.id in SAME | {"tuple", "list"} and len(node.args) == 1:
                low, high = self.range(key, node.args[0])
                return frozenset([low]) if low == high else self.lengths(key, node.args[0])
            if (to := self.into(key, node)) is not None:
                return self.known(("lengths of", to), frozenset(), lambda: frozenset().union(*(
                    self.lengths(to, at.value) if at.value is not None else nothing
                    for at in ast.walk(self.scope(to).node) if isinstance(at, ast.Return) and self.scope(to).own(at))) or nothing)
        return nothing

    def part(self, mode: str, key: Key, node: tuple[Any, ...]) -> Why:
        if node[0] == "changed":
            return NEVER if mode != "some" else why("changed")
        if node[0] == "each":
            if mode == "none" and isinstance(node[1], ast.Attribute) or isinstance(node[1], ast.Call) and ast.unparse(node[1].func) == "range":
                return NEVER
            return say(key, "each " + shown(node[1])[:50])
        _item, index, inner = node
        index = index if isinstance(index, int) else constant(index)
        if isinstance(inner, ast.Call):
            return self.call(mode, key, inner, index)
        if isinstance(inner, ast.Name) and isinstance(index, int):
            values = self.scope(key).names.get(inner.id, ())
            if values and inner.id not in self.scope(key).given:
                return NEVER.union(*(
                    getattr(self, mode)(key, value.elts[index]) if isinstance(value, ast.Tuple) and index < len(value.elts) else self.part(mode, key, ("item", index, value))
                    for value in values))
        if isinstance(inner, tuple) and inner[0] == "each":
            return say(key, "each " + shown(inner[1])[:50])
        return say(key, "part of " + shown(inner)[:50])

    def call(self, mode: str, key: Key, node: ast.Call, index: int | None) -> Why:
        func = node.func
        if isinstance(func, ast.Name):
            if func.id in SAME and node.args:
                return self.none(key, node.args[0]) if mode == "none" else why("bytes") if mode == "some" else NEVER
            if func.id in PLAIN:
                return NEVER if mode != "some" else why(func.id)
            if func.id == "getattr" and mode == "halts":
                return why("getattr")
            if func.id == "getattr" and len(node.args) > 1 and (names := self.words(key, node.args[1])):
                return NEVER.union(*(self.call(mode, key, ast.Call(func=func, args=[node.args[0], ast.Constant(value=name), *node.args[2:]], keywords=[]), index) for name in names))
            if func.id == "getattr" and len(node.args) > 1 and isinstance(constant(node.args[1]), str):
                name = node.args[1].value
                if mode != "none":
                    return why("getattr " + name) if mode == "some" else NEVER
                return self.attribute(ast.Attribute(value=node.args[0], attr=name))
        if isinstance(func, ast.Attribute) and mode == "none":
            if self.is_read(key, node):
                return NEVER
            if func.attr in RECORDS and node.args:
                low, high = RECORDS[func.attr]
                first, last = self.range(key, node.args[0])
                return NEVER if low <= first and last <= high else say(key, "%s(%s)" % (func.attr, shown(node.args[0])[:40]))
            if func.attr in ("from_bytes", "fromhex", "to_bytes", "tobytes", "join", "count", "index", "split", "strip", "replace", "format", "encode", "decode"):
                return NEVER
        to = self.into(key, node)
        if to is None:
            return say(key, "call " + shown(func)[:50])
        if to[0] == "rom_tables" and to[1] in TABLES and mode == "none":
            return NEVER
        return self.known((mode, to, index), NEVER, lambda: self.returns(mode, to, index))

    def returns(self, mode: str, to: Key, index: int | None) -> Why:
        """The reasons over all returns: the value has the property, and the place can be reached."""
        scope = self.scope(to)
        if any(isinstance(at, (ast.Yield, ast.YieldFrom)) for at in ast.walk(scope.node)):
            return why("generator " + to[1])
        out = NEVER
        ends = False
        for at in ast.walk(scope.node):
            if not isinstance(at, ast.Return) or not scope.own(at):
                continue
            ends = True
            value = at.value if at.value is not None else ast.Constant(value=None)
            if index is not None:
                if isinstance(value, ast.Tuple):
                    if index >= len(value.elts):
                        continue
                    value = value.elts[index]
                elif isinstance(value, ast.Dict):
                    continue
                else:
                    value = ("item", index, value)
            found = getattr(self, mode)(to, value)
            if found:
                around = self.around(to, at)
                out |= why("None of %s" % to[1]) if around is None and found == NOTHING else found if around is None or found != NOTHING and len(found) <= len(around) else around
        if not ends and mode == "none":
            return why(to[1] + " returns nothing")
        return out

    # ---- a stop that came back
    def some(self, key: Key, node: Any) -> Why:
        if isinstance(node, tuple):
            return self.part("some", key, node)
        if isinstance(node, ast.Constant):
            return NEVER if node.value is None else why("value")
        if isinstance(node, ast.Name):
            return self.names("some", key, node)
        if isinstance(node, ast.IfExp):
            return self.some(key, node.body) | self.some(key, node.orelse)
        if isinstance(node, ast.Call):
            return self.call("some", key, node, None)
        return say(key, "value " + shown(node)[:40])

    def record(self, key: Key, node: Any) -> Why:
        if isinstance(node, tuple):
            return self.part("record", key, node)
        if isinstance(node, (ast.Dict, ast.DictComp)):
            return say(key, "record")
        if isinstance(node, ast.Name):
            return self.names("record", key, node)
        if isinstance(node, ast.IfExp):
            return self.record(key, node.body) | self.record(key, node.orelse)
        if isinstance(node, ast.Call):
            return self.call("record", key, node, None)
        return NEVER

    def false(self, key: Key, node: Any) -> Why:
        """The reasons why a value that came back counts as false."""
        if isinstance(node, ast.Constant):
            return NEVER if node.value else say(key, "false")
        if isinstance(node, (ast.Dict, ast.List, ast.Tuple)) and (node.keys if isinstance(node, ast.Dict) else node.elts):
            return NEVER
        if isinstance(node, (ast.Compare, ast.BoolOp)):
            return self.absent(key, ast.UnaryOp(op=ast.Not(), operand=node))
        return say(key, "not " + shown(node)[:50])

    def halts(self, key: Key, node: Any) -> Why:
        """The reasons why a dict that came back can carry a ``stop_addr``."""
        if isinstance(node, tuple):
            return self.part("halts", key, node)
        if isinstance(node, ast.Dict):
            out = NEVER
            for name, value in zip(node.keys, node.values):
                if constant(name) == "stop_addr" and constant(value) != 0:
                    return say(key, "stop %s" % text_of(value))
                if name is None:
                    out |= self.halts(key, value)
            return out
        if isinstance(node, ast.Name):
            if any(isinstance(at, ast.Assign) and shown(at.targets[0]) == "%s['stop_addr']" % node.id for at in ast.walk(self.scope(key).node)):
                return why("%s['stop_addr']" % node.id)
            return self.names("halts", key, node)
        if isinstance(node, ast.IfExp):
            return self.halts(key, node.body) | self.halts(key, node.orelse)
        if isinstance(node, ast.Call):
            return self.call("halts", key, node, None)
        return NEVER

    # ---- numbers
    def range(self, key: Key, node: Any) -> tuple[float, float]:
        """The least and the greatest number the expression can have."""
        far = (float("-inf"), float("inf"))
        if isinstance(node, tuple):
            if node[0] == "item" and isinstance(node[1], int) and isinstance(node[2], tuple) and node[2][0] == "each" and isinstance(node[2][1], ast.Tuple):
                rows = [row.elts[node[1]] if isinstance(row, ast.Tuple) and node[1] < len(row.elts) else ("other", row) for row in node[2][1].elts]
                ends = [self.range(key, row) for row in rows]
                return min(low for low, _high in ends), max(high for _low, high in ends)
            if node[0] == "each" and isinstance(node[1], ast.Tuple) and node[1].elts:
                ends = [self.range(key, row) for row in node[1].elts]
                return min(low for low, _high in ends), max(high for _low, high in ends)
            if node[0] == "each" and isinstance(node[1], ast.Call) and ast.unparse(node[1].func) == "range" and len(node[1].args) < 3:
                ends = [self.range(key, arg) for arg in node[1].args]
                return (ends[0][0] if len(ends) == 2 else 0, max(0, ends[-1][1] - 1))
            if (values := self.item(key, node)) is not None:
                ends = [self.range(key, value) for value in values]
                return min(low for low, _high in ends), max(high for _low, high in ends)
            if not (node[0] == "item" and isinstance(node[1], int) and isinstance(node[2], ast.Call)):
                return far
        if isinstance(node, ast.Constant):
            return (int(node.value), int(node.value)) if isinstance(node.value, (int, bool)) else far
        if isinstance(node, ast.Name):
            scope = self.scope(key)
            if node.id not in scope.names and node.id not in scope.given:
                entry = self.graph.resolve(key[0], node.id)
                value = getattr(self.modules.get(entry[1]), entry[2], None) if entry and entry[0] == "value" else None
                return (value, value) if isinstance(value, int) else far

            values, given = self.bound(key, node)

            def look() -> tuple[float, float]:
                found = [self.range(key, value) for value in values]
                if given:
                    handed = self.given(key, node.id)
                    found += [far] if handed is None else [self.range(caller, value) for caller, value in handed]
                return (min(low for low, _high in found), max(high for _low, high in found)) if found else far
            return self.narrowed(key, node, self.known(("range", key, node.id, given, *map(id, values)), far, look))
        if isinstance(node, ast.IfExp):
            if re.fullmatch(r"1 if (\w+) == 0 or \1 > 400 else \1", shown(node)):
                return 1, 400
            first, second = self.range(key, node.body), self.range(key, node.orelse)
            return min(first[0], second[0]), max(first[1], second[1])
        if isinstance(node, ast.BinOp):
            (a, b), (c, d) = self.range(key, node.left), self.range(key, node.right)
            if isinstance(node.op, ast.BitAnd):
                if a >= 0 and c == d and c > 0 and int(c) & int(c) + 1 == 0 and b <= c:
                    return a, b
                return 0, min((high for low, high in ((a, b), (c, d)) if low >= 0), default=float("inf"))
            if isinstance(node.op, ast.BitOr) and a >= 0 and c >= 0 and float("inf") not in (b, d):
                return 0, (1 << int(max(b, d)).bit_length()) - 1
            if isinstance(node.op, ast.Add):
                return a + c, b + d
            if isinstance(node.op, ast.Sub):
                return a - d, b - c
            if far in ((a, b), (c, d)) or a < 0 or c < 0:
                return far
            if isinstance(node.op, ast.Mult):
                return a * c, b * d
            if isinstance(node.op, ast.FloorDiv) and c > 0:
                return a // d, b // c
            if isinstance(node.op, ast.Mod) and c > 0:
                return 0, d - 1
            if float("inf") in (b, d) and isinstance(node.op, (ast.LShift, ast.RShift)):
                return 0, float("inf")
            if isinstance(node.op, ast.LShift):
                return int(a) << int(c), int(b) << int(d)
            if isinstance(node.op, ast.RShift):
                return int(a) >> int(d), int(b) >> int(c)
            return far
        if isinstance(node, ast.Subscript) and isinstance(constant(node.slice), int) and isinstance(node.value, ast.Call) and self.target(key, node.value):
            return self.range(key, ("item", node.slice.value, node.value))
        if isinstance(node, ast.Attribute):
            return self.places.get(node.attr, far)
        if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
            if most := self.cell(key, node.value):
                return 0, most
            if isinstance(node.value, ast.Name) and node.value.id not in self.scope(key).names and node.value.id not in self.scope(key).given:
                entry = self.graph.resolve(key[0], node.value.id)
                table = getattr(self.modules.get(entry[1]), entry[2], None) if entry and entry[0] == "value" else None
                if isinstance(table, (bytes, tuple)) and table and all(isinstance(one, int) for one in table):
                    return min(table), max(table)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "int.from_bytes" and node.args:
            part = node.args[0]
            if isinstance(part, ast.Subscript) and isinstance(part.slice, ast.Slice) and part.slice.lower and part.slice.upper:
                low, high = part.slice.lower, part.slice.upper
                if isinstance(high, ast.BinOp) and isinstance(high.op, ast.Add) and ast.unparse(high.left) == ast.unparse(low):
                    width = self.range(key, high.right)[1]
                else:
                    width = self.range(key, high)[1] - self.range(key, low)[0]
                if 0 < width <= 4:
                    return 0, (1 << 8 * int(width)) - 1
            return far
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "int" and node.args:
                return self.range(key, node.args[0])
            if node.func.id == "min" and node.args:
                ends = [self.range(key, arg) for arg in node.args]
                return min(low for low, _high in ends), min(high for _low, high in ends)
            if (node.func.id, None) in ACCESSORS:
                return ACCESSORS[node.func.id, None]
            if node.func.id == "_gba_masked_index_080713a8" and isinstance(mask := constant(node.args[1]), int):
                return 0, mask // (mask & -mask) & 0xFF
        if isinstance(node, ast.Call) or isinstance(node, tuple) and node[0] == "item" and isinstance(node[1], int) and isinstance(node[2], ast.Call):
            call, index = (node[2], node[1]) if isinstance(node, tuple) else (node, None)
            to = self.into(key, call)
            if to and (to[1], index) in ACCESSORS:
                return ACCESSORS[to[1], index]
            return self.known(("range", to, index), far, lambda: self.numbers(to, index)) if to else far
        return far

    def narrowed(self, key: Key, node: ast.Name, ends: tuple[float, float]) -> tuple[float, float]:
        """The range of a name behind the tests that lead to this place."""
        scope, name = self.scope(key), node.id
        if node not in scope.parents:
            return ends
        low, high = ends

        def learn(test: Any, true: bool) -> None:
            nonlocal low, high
            if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                learn(test.operand, not true)
            elif isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And) is true:
                for one in test.values:
                    learn(one, true)
            elif isinstance(test, ast.Compare) and (true or len(test.ops) == 1):
                turned = {ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE, ast.GtE: ast.Lt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
                for left, op, right in zip([test.left, *test.comparators], test.ops, test.comparators):
                    if type(op) not in turned:
                        continue
                    kind = type(op) if true else turned[type(op)]
                    if shown(left) in (name, "int(%s)" % name):
                        (least, most) = self.range(key, right)
                    elif shown(right) in (name, "int(%s)" % name):
                        (least, most) = self.range(key, left)
                        kind = {ast.Lt: ast.Gt, ast.LtE: ast.GtE, ast.Gt: ast.Lt, ast.GtE: ast.LtE}.get(kind, kind)
                    else:
                        continue
                    if kind in (ast.Lt, ast.LtE, ast.Eq):
                        high = min(high, most - (kind is ast.Lt))
                    if kind in (ast.Gt, ast.GtE, ast.Eq):
                        low = max(low, least + (kind is ast.Gt))

        for test, true in self.holds(key, node):
            learn(test, true)
        lines = [scope.places[id(value)].lineno for value in scope.names.get(name, ()) if id(value) in scope.places]
        for parent, child in scope.outer(node):
            for block in (getattr(parent, field, None) for field in ("body", "orelse", "finalbody")):
                for before in block[:block.index(child)] if isinstance(block, list) and child in block else ():
                    found = re.fullmatch(r"if %s > (\d+): %s = (\d+)" % (name, name), shown(before)) if isinstance(before, ast.If) else None
                    if found and not any(before.body[0].lineno < line < node.lineno for line in lines):
                        high = min(high, max(int(found[1]), int(found[2])))
        return (low, high) if low <= high else ends

    def every(self, key: Key, node: Any) -> Numbers:
        """The numbers of the expression one by one."""
        nothing = Numbers(None)

        def all_of(parts: Iterable[Numbers]) -> Numbers:
            found = list(parts)
            return Numbers(itertools.chain(*(one.every for one in found))) if found and all(found) else nothing

        out = nothing
        if isinstance(node, tuple):
            if node[0] == "each" and isinstance(node[1], ast.Tuple) and node[1].elts:
                out = all_of(self.every(key, one) for one in node[1].elts)
            elif node[0] == "item" and isinstance(node[1], int) and isinstance(node[2], tuple) and node[2][0] == "each" and isinstance(node[2][1], ast.Tuple):
                rows = node[2][1].elts
                if all(isinstance(row, ast.Tuple) and node[1] < len(row.elts) for row in rows):
                    out = all_of(self.every(key, row.elts[node[1]]) for row in rows)
        elif isinstance(node, ast.Constant):
            return Numbers([int(node.value)]) if isinstance(node.value, int) else nothing
        elif isinstance(node, ast.IfExp):
            out = all_of((self.every(key, node.body), self.every(key, node.orelse)))
        elif isinstance(node, ast.Call) and shown(node.func) == "int" and node.args:
            return self.every(key, node.args[0])
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.BitAnd, ast.Mult)):
            left, right = self.every(key, node.left), self.every(key, node.right)
            if left and right and len(left.every) * len(right.every) <= 4096:
                do = {ast.Add: int.__add__, ast.Sub: int.__sub__, ast.BitAnd: int.__and__, ast.Mult: int.__mul__}[type(node.op)]
                out = Numbers(do(a, b) for a in left.every for b in right.every)
        elif isinstance(node, ast.Name) and (node.id in self.scope(key).names or node.id in self.scope(key).given):
            values, given = self.bound(key, node)

            def look() -> Numbers:
                parts = [self.every(key, value) for value in values]
                if given:
                    handed = self.given(key, node.id)
                    parts += [nothing] if handed is None else [self.every(caller, value) for caller, value in handed]
                return all_of(parts)
            out = self.known(("every", key, node.id, given, *map(id, values)), nothing, look)
            low, high = self.range(key, node)
            if out:
                return Numbers(one for one in out.every if low <= one <= high)
        if not out:
            low, high = self.range(key, node)
            out = Numbers(range(int(low), int(high) + 1)) if 0 <= high - low < 1024 else nothing
        return out

    def truth(self, key: Key, tests: list[Any]) -> list[set[bool]] | None:
        """For each number of the one name in these tests the answers of all of them; None when it is more than that."""
        names = [at for test in tests for at in ast.walk(test) if isinstance(at, ast.Name)]
        scope = self.scope(key)
        own = [at for at in names if at.id in scope.names or at.id in scope.given]
        if not own or len({at.id for at in own}) != 1:
            return None
        plain = (ast.Compare, ast.BoolOp, ast.UnaryOp, ast.Name, ast.Constant, ast.Tuple, ast.List, ast.Set, ast.expr_context, ast.cmpop, ast.boolop, ast.unaryop)
        if not all(isinstance(at, plain) for test in tests for at in ast.walk(test)):
            return None
        numbers = self.every(key, own[0])
        if not numbers or key[0] not in self.modules:
            return None
        space = vars(self.modules[key[0]])
        try:
            return [{bool(eval(ast.unparse(test), space, {own[0].id: number})) for test in tests} for number in numbers.every]
        except (NameError, TypeError):
            return None

    def item(self, key: Key, node: tuple[Any, ...]) -> list[Any] | None:
        """The values behind ``x`` in ``a, x = y`` when ``y`` is a name."""
        if node[0] != "item" or not isinstance(node[1], int) or not isinstance(node[2], ast.Name):
            return None
        values, given = self.bound(key, node[2])
        if given or not values:
            return None
        return [value.elts[node[1]] if isinstance(value, ast.Tuple) and node[1] < len(value.elts) else ("item", node[1], value) for value in values]

    def numbers(self, to: Key, index: int | None) -> tuple[float, float]:
        scope, found = self.scope(to), []
        for at in ast.walk(scope.node):
            if isinstance(at, ast.Return) and scope.own(at) and at.value is not None:
                value = at.value
                if index is not None:
                    if isinstance(value, ast.Dict) or isinstance(value, ast.Tuple) and index >= len(value.elts):
                        continue
                    value = value.elts[index] if isinstance(value, ast.Tuple) else ("item", index, value)
                if isinstance(value, ast.Constant) and value.value is None or isinstance(value, ast.Dict):
                    continue
                found.append(self.range(to, value))
        return (min(low for low, _high in found), max(high for _low, high in found)) if found else (float("-inf"), float("inf"))

    def size(self, key: Key, node: Any) -> float:
        """The least length of a value that is there."""
        if isinstance(node, ast.Name) and node.id not in self.scope(key).names and node.id not in self.scope(key).given:
            entry = self.graph.resolve(key[0], node.id)
            value = getattr(self.modules.get(entry[1]), entry[2], None) if entry and entry[0] == "value" else None
            return len(value) if hasattr(value, "__len__") else 0
        if isinstance(node, ast.Name):
            scope = self.scope(key)

            values, given = self.bound(key, node)

            def look() -> float:
                found = [self.size(key, value) for value in values]
                if given:
                    handed = self.given(key, node.id)
                    found += [0] if handed is None else [self.size(caller, value) for caller, value in handed]
                return min(found, default=0)
            return self.known(("size", key, node.id, given, *map(id, values)), float("inf"), look)
        if isinstance(node, tuple) and (values := self.item(key, node)) is not None:
            return min(self.size(key, value) for value in values)
        if isinstance(node, ast.BoolOp):
            return self.size(key, node.values[0])
        if isinstance(node, ast.IfExp):
            return self.size(key, node.body) if self.absent(key, ast.UnaryOp(op=ast.Not(), operand=node.test)) == NEVER else min(self.size(key, node.body), self.size(key, node.orelse))
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            whole = self.size(key, node.value)
            first = self.range(key, node.slice.lower)[1] if node.slice.lower else 0
            if node.slice.upper is None:
                return max(0, whole - first)
            if isinstance(node.slice.upper, ast.BinOp) and node.slice.lower and ast.unparse(node.slice.upper.left) == ast.unparse(node.slice.lower) and isinstance(node.slice.upper.op, ast.Add):
                length = self.range(key, node.slice.upper.right)
                return length[0] if first + length[1] <= whole else 0
            last = self.range(key, node.slice.upper)[0]
            return max(0, min(last, whole) - first)
        if isinstance(node, ast.Attribute):
            return self.field(key, node.value, node.attr)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in SAME and node.args:
                low, high = self.range(key, node.args[0])
                return low if low == high else self.size(key, node.args[0])
            if node.func.id == "getattr" and len(node.args) > 1 and (names := self.words(key, node.args[1])):
                return min(self.field(key, node.args[0], name) for name in names)
            if node.func.id == "getattr" and len(node.args) > 1 and isinstance(constant(node.args[1]), str):
                return self.field(key, node.args[0], node.args[1].value)
        if isinstance(node, tuple) and node[0] == "item" and isinstance(node[1], int) and isinstance(node[2], ast.Call) or isinstance(node, ast.Call):
            call, index = (node[2], node[1]) if isinstance(node, tuple) else (node, None)
            if index is None and self.is_read(key, call):
                return max(0, self.range(key, call.args[1])[0])
            to = self.into(key, call)
            return self.known(("size", to, index), float("inf"), lambda: self.returned(to, index)) if to else 0
        return 0

    def field(self, key: Key, base: Any, name: str) -> float:
        if name != "gba_runtime_raw_record":
            return self.blocks.get(name, 0)
        texts = [shown(value) for value in self.scope(key).names.get(base.id, ())] if isinstance(base, ast.Name) else [shown(base)]
        return 0x5C if texts and all(re.search(r"get_city\(|\.cities|_city_by_id_", text) for text in texts) or "city" in getattr(base, "id", "") else 0x38

    def returned(self, to: Key, index: int | None) -> float:
        scope, found = self.scope(to), []
        for at in ast.walk(scope.node):
            if isinstance(at, ast.Return) and scope.own(at) and at.value is not None:
                value = at.value
                if index is not None:
                    if not isinstance(value, ast.Tuple) or index >= len(value.elts):
                        if not isinstance(value, ast.Dict):
                            found.append(self.size(to, ("item", index, value)))
                        continue
                    value = value.elts[index]
                if constant(value) is None and isinstance(value, ast.Constant) or constant(value) == b"":
                    continue
                found.append(self.size(to, value))
        return min(found, default=0)

    # ---- tests
    def absent(self, key: Key, test: Any) -> Why:
        """The reasons why ``test`` can be true although every block is there."""
        if isinstance(test, (ast.Compare, ast.UnaryOp)) and (answers := self.truth(key, [test])) is not None and True not in set().union(*answers):
            return NEVER
        if isinstance(test, ast.BoolOp):
            parts = [self.absent(key, one) for one in test.values]
            return min(parts, key=len) if isinstance(test.op, ast.And) else NEVER.union(*parts)
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            inner = test.operand
            if isinstance(inner, ast.UnaryOp) and isinstance(inner.op, ast.Not):
                return self.absent(key, inner.operand)
            if isinstance(inner, ast.BoolOp):
                turned = ast.BoolOp(op=ast.Or() if isinstance(inner.op, ast.And) else ast.And(), values=[ast.UnaryOp(op=ast.Not(), operand=one) for one in inner.values])
                return self.absent(key, turned)
            if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "isinstance":
                kinds = {ast.unparse(kind) for kind in (inner.args[1].elts if isinstance(inner.args[1], ast.Tuple) else [inner.args[1]])}
                return self.none(key, inner.args[0]) if kinds <= KINDS else why(ANSWER) if kinds == {"int"} else say(key, "not " + shown(inner)[:60])
            if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "hasattr":
                name = str(constant(inner.args[1]))
                return NEVER if shown(inner.args[0]) == "state" and (name in self.places or name in self.blocks) else say(key, "not " + shown(inner)[:60])
            if isinstance(inner, ast.Compare) and len(inner.ops) > 1:
                return NEVER.union(*(self.absent(key, ast.UnaryOp(op=ast.Not(), operand=one)) for one in single(inner)))
            if isinstance(inner, ast.Compare) and len(inner.ops) == 1:
                turned = {ast.IsNot: ast.Is, ast.Is: ast.IsNot, ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE, ast.GtE: ast.Lt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
                if type(inner.ops[0]) in turned:
                    return self.absent(key, ast.Compare(left=inner.left, ops=[turned[type(inner.ops[0])]()], comparators=inner.comparators))
            if isinstance(inner, ast.Call) and ast.unparse(inner.func) == "len":
                return self.none(key, inner.args[0]) if self.size(key, inner.args[0]) > 0 else say(key, shown(test)[:70])
            if isinstance(inner, ast.Name) and self.size(key, inner) > 0:
                return self.none(key, inner)
            if isinstance(inner, ast.Call) and (to := self.into(key, inner)) is not None:
                return self.known(("false", to), NEVER, lambda: self.returns("false", to, None))
            return say(key, shown(test)[:70])
        if isinstance(test, ast.Call) and isinstance(test.func, ast.Name) and test.func.id == "isinstance":
            if ast.unparse(test.args[1]) == "dict":
                return self.record(key, test.args[0])
            if ast.unparse(test.args[1]) == "str" and self.size(key, test.args[0]) > 0:
                return NEVER
        found = re.fullmatch(r"(?:int\()?(\w+)\.get\('stop_addr'(?:, 0)?\)\)?(?: != 0| is not None)?|'stop_addr' in (\w+)", shown(test))
        if found:
            return self.halts(key, next(at for at in ast.walk(test) if isinstance(at, ast.Name) and at.id == (found[1] or found[2])))
        if isinstance(test, ast.Compare) and len(test.ops) == 1:
            left, op, right = test.left, test.ops[0], test.comparators[0]
            nothing = isinstance(right, ast.Constant) and right.value is None
            if isinstance(op, ast.Is) and nothing:
                return self.none(key, left)
            if isinstance(op, ast.IsNot) and nothing:
                return self.some(key, left)
            if isinstance(op, ast.In) and isinstance(left, ast.Constant) and left.value is None and isinstance(right, (ast.Tuple, ast.List)):
                return NEVER.union(*(self.none(key, one) for one in right.elts))
            if isinstance(op, (ast.Gt, ast.GtE)):
                left, op, right = right, ast.Lt() if isinstance(op, ast.Gt) else ast.LtE(), left
            if isinstance(op, (ast.Lt, ast.LtE)):
                if isinstance(left, ast.Call) and ast.unparse(left.func) == "len":
                    gone, least, most = self.none(key, left.args[0]), self.size(key, left.args[0]), self.range(key, right)[1]
                    return gone or (NEVER if (most <= least if isinstance(op, ast.Lt) else most < least) else say(key, "%s with a length of %s and a number up to %s" % (shown(test)[:60], least, most)))
                low, high = self.range(key, left), self.range(key, right)
                if low[0] >= high[1] if isinstance(op, ast.Lt) else low[0] > high[1]:
                    return NEVER
            if isinstance(op, (ast.Eq, ast.NotEq)):
                (least, most), (low_, high_) = self.range(key, left), self.range(key, right)
                if isinstance(op, ast.Eq) and (most < low_ or high_ < least):
                    return NEVER
                if isinstance(left, ast.Call) and shown(left.func) == "len" and low_ == high_:
                    known = self.lengths(key, left.args[0])
                    if None not in known and (known == {low_} if isinstance(op, ast.NotEq) else low_ not in known):
                        return NEVER
        return say(key, shown(test)[:70])

    def around(self, key: Key, at: Any) -> Why | None:
        """The smallest set of reasons among the tests around the place; None when nothing stands around it."""
        scope, found = self.scope(key), []
        for parent, child in scope.outer(at):
            if isinstance(parent, (ast.If, ast.IfExp, ast.While)):
                body = parent.body if isinstance(parent.body, list) else [parent.body]
                rest = parent.orelse if isinstance(parent.orelse, list) else [parent.orelse]
                if child in body:
                    found.append(self.absent(key, parent.test))
                elif child in rest and not isinstance(parent, ast.While):
                    found.append(self.absent(key, ast.UnaryOp(op=ast.Not(), operand=parent.test)))
            elif isinstance(parent, ast.ExceptHandler):
                names = set(re.findall(r"\w+", ast.unparse(parent.type))) if parent.type else {"everything"}
                body = scope.parents[parent].body
                known = names == {"ValueError"}
                found.append(NEVER.union(*(self.fails(key, one) for one in body)) if known else why("except " + " ".join(sorted(names))))
            for field in ("body", "orelse", "finalbody"):
                block = getattr(parent, field, None)
                if isinstance(block, list) and child in block:
                    ends = [before for before in block[:block.index(child)] if isinstance(before, ast.If) and not before.orelse and isinstance(before.body[-1], (ast.Return, ast.Raise, ast.Continue, ast.Break))]
                    if any(self.absent(key, ast.UnaryOp(op=ast.Not(), operand=before.test)) == NEVER for before in ends):
                        return NEVER
                    switches = collections.defaultdict(list)
                    for before in ends:
                        for name in {at.id for at in ast.walk(before.test) if isinstance(at, ast.Name) and (at.id in scope.names or at.id in scope.given)}:
                            switches[name].append(before.test)
                    for tests in switches.values():
                        if len(tests) > 1 and (answers := self.truth(key, tests)) is not None and all(True in one for one in answers):
                            return NEVER
        return min(found, key=len) if found else None

    def fails(self, key: Key, body: Any) -> Why:
        """The reasons why a ``ValueError`` can leave ``body``."""
        scope, out = self.scope(key), NEVER
        for at in ast.walk(body):
            if not isinstance(at, (ast.Raise, ast.Call)) or self.caught(scope, at, body):
                continue
            if isinstance(at, ast.Raise):
                if at.exc is not None and ast.unparse(at.exc).startswith("ValueError") and "diverged" not in ast.unparse(at.exc):
                    around = self.around(key, at)
                    out |= why("raise in " + key[1]) if around is None else around
            elif (to := self.into(key, at)) is not None and to[1] not in TOTAL:
                out |= self.known(("fails", to), NEVER, lambda: self.fails(to, self.scope(to).node))
        return out

    @staticmethod
    def caught(scope: Scope, at: Any, stop: Any) -> bool:
        for parent, child in scope.outer(at):
            if child is stop:
                return False
            if isinstance(parent, ast.Try) and child in parent.body and any(h.type is None or re.search("ValueError|Exception", ast.unparse(h.type)) for h in parent.handlers):
                return True
        return False


# ---- the stops ---------------------------------------------------------------------------------------------------------
def places(graph: Graph) -> Iterable[tuple[Key, Any, Any, Any]]:
    """Every record of a stop: function, node, address, branch."""
    for key, node in graph.reached.items():
        if not isinstance(node, FUNCS):
            continue
        for at in ast.walk(node):
            address = branch = None
            if isinstance(at, ast.Dict):
                fields = {constant(name): value for name, value in zip(at.keys, at.values) if name is not None}
                address, branch = fields.get("stop_addr"), fields.get("branch")
            elif isinstance(at, ast.Raise) and at.exc is not None and "NotImplementedError" in ast.unparse(at.exc):
                address = ast.Constant(value="NotImplementedError")
            elif isinstance(at, ast.Assign) and isinstance(at.targets[0], ast.Subscript) and constant(at.targets[0].slice) == "stop_addr":
                address = at.value
            if address is not None and constant(address) != 0:
                yield key, at, address, branch


def text_of(node: Any) -> str:
    value = constant(node)
    if isinstance(value, int):
        return "%08X" % value
    return "" if node is None else str(value) if value is not None else shown(node)[:120]


def questions(modules: dict[str, Any]) -> set[str]:
    """The branches the loop has an answer for."""
    loop = modules["game_loop"]
    out = {"choice_080c6478", "submenu_080c6478"}
    for name in ("_COMMAND_LISTS_08019658", "_COMMAND_MENUS_08019658", "_COMMAND_MARKS_080AF768", "_COMMAND_CONFIRMS_080B00D8", "_COMMAND_AMOUNTS_080B1064"):
        out |= set(getattr(loop, name))
    return out


def classify(graph: Graph, proof: Proof, asked: set[str]) -> dict[tuple[str, str, str, str], tuple[int, str, str]]:
    """(module, function, stop, branch) -> places, class, reason; class '' is one that needs a word."""
    found: dict[tuple[str, str, str, str], list[tuple[str, str]]] = collections.defaultdict(list)
    for key, at, address, branch in places(graph):
        scope = proof.scope(key)
        tests = [parent for parent, child in scope.outer(at) if isinstance(parent, ast.If) and child in parent.body]
        around = proof.around(key, at)
        if around == NEVER:
            row = "absent", ""
        elif tests and re.search(r"\bin seen", ast.unparse(tests[0].test)):
            row = "endless", ""
        elif re.search(r"stop_addr|pending", ast.unparse(address)) and not isinstance(address, ast.Constant) and not isinstance(address, ast.Name):
            row = "passed", ""
        elif constant(branch) in asked:
            row = "question", ""
        else:
            here = " (%s, %s)" % (key[1], text_of(address))
            row = "", "; ".join(sorted("always" + here if around is None else one + here if one in ("None", ANSWER) or one.startswith(("except ", "state.")) else one for one in around or ("",)))
        found[key[0], key[1], text_of(address), text_of(branch)].append(row)
    out = {}
    for name, rows in found.items():
        kinds = {kind for kind, _reason in rows}
        kind = kinds.pop() if len(kinds) == 1 else "" if "" in kinds else "+".join(sorted(kinds))
        out[name] = len(rows), kind, "; ".join(sorted({one for _kind, reason in rows if reason for one in reason.split("; ")}))
    return out


def refused(graph: Graph, proof: Proof) -> dict[tuple[str, str, str, str], tuple[int, str]]:
    """(module, function, test, error) -> places and ``source`` when the source alone proves that it never comes to it.

    The records of the stops and ``NotImplementedError`` are not among them: ``classify`` has those.
    """
    found: dict[tuple[str, str, str, str], list[bool]] = collections.defaultdict(list)
    for key, node in graph.reached.items():
        if not isinstance(node, FUNCS):
            continue
        scope = proof.scope(key)
        for at in ast.walk(node):
            if isinstance(at, ast.Assert):
                found[key[0], key[1], "not " + shown(at.test)[:196], "AssertionError"].append(False)
                continue
            if not isinstance(at, ast.Raise):
                continue
            error = shown(at.exc)[:200] if at.exc is not None else "again"
            if "NotImplementedError" in error or any(isinstance(one, ast.Dict) and any(constant(name) == "stop_addr" for name in one.keys) for one in ast.walk(at)):
                continue
            test = "always"
            for parent, child in scope.outer(at):
                if isinstance(parent, ast.If):
                    test = ("" if child in parent.body else "not ") + shown(parent.test)
                elif isinstance(parent, ast.ExceptHandler):
                    test = "except " + shown(parent.type)
                elif isinstance(parent, (ast.For, ast.While)):
                    test = "loop"
                else:
                    continue
                break
            found[key[0], key[1], test[:200], error].append(proof.around(key, at) == NEVER)
    return {name: (len(proved), "source" if all(proved) else "") for name, proved in found.items()}


def gathers(node: Any, loop: ast.While, name: str) -> bool:
    """Several chains go into one set and nothing else is done: a member that is met again brings nothing new."""
    heads = [head for head in ast.walk(node) if isinstance(head, ast.For) and loop in head.body]
    return len(heads) == 1 and all(isinstance(one, ast.Assign) or shown(one).startswith(name + ".add(") for one in loop.body) and not any(
        isinstance(one, (ast.Assign, ast.AnnAssign)) and shown(one.targets[0] if isinstance(one, ast.Assign) else one.target) == name for one in ast.walk(heads[0]))


def tells(node: Any, loop: ast.While) -> bool:
    """The function gives back whether the chain came to its end: nobody goes on as if it had."""
    behind = node.body[node.body.index(loop) + 1:] if loop in node.body else []
    first = loop.test.values[0] if isinstance(loop.test, ast.BoolOp) else None
    return len(behind) == 1 and isinstance(behind[0], ast.Return) and isinstance(first, ast.Compare) and isinstance(first.ops[0], ast.NotEq) and (
        shown(behind[0].value) == shown(first).replace(" != ", " == "))


def circles(graph: Graph) -> list[str]:
    """Walks that end in silence at a member they have met: the ROM walks such a chain for ever."""
    faults = []
    for key, node in graph.reached.items():
        if not isinstance(node, FUNCS):
            continue
        met = {shown(at.func.value) for at in ast.walk(node) if isinstance(at, ast.Call) and isinstance(at.func, ast.Attribute) and at.func.attr in ("add", "append")}
        for loop in ast.walk(node):
            for at in ast.walk(loop) if isinstance(loop, ast.While) else ():
                if at is not loop and not (isinstance(at, ast.If) and isinstance(at.body[-1], (ast.Break, ast.Return))):
                    continue
                if any(isinstance(one, ast.Dict) and any(constant(name) == "stop_addr" for name in one.keys) for one in ast.walk(at) if at is not loop):
                    continue
                for test in ast.walk(at.test):
                    if isinstance(test, ast.Compare) and isinstance(test.ops[0], ast.NotIn if at is loop else ast.In) and shown(test.comparators[0]) in met:
                        if at is loop and (gathers(node, loop, shown(test.comparators[0])) or tells(node, loop)):
                            continue
                        faults.append("%s.%s ends a walk in silence where %s" % (*key[:2], shown(at.test)[:120]))
    return sorted(set(faults))


def dropped(graph: Graph, proof: Proof) -> list[str]:
    """Statements that throw away a record which can carry a stop."""
    faults = []
    for key, node in graph.reached.items():
        for at in ast.walk(node) if isinstance(node, FUNCS) else ():
            if isinstance(at, ast.Expr) and isinstance(at.value, ast.Call) and (to := proof.into(key, at.value)) is not None:
                if left := [one for one in sorted(proof.call("halts", key, at.value, None)) if one.startswith("stop ")]:
                    faults.append("%s.%s throws away what %s gives, and it can stop: %s" % (*key[:2], to[1], "; ".join(left)[:200]))
    return faults


def handled(graph: Graph) -> dict[tuple[str, str, str, str], int]:
    """(module, function, error, what it does instead) -> places, for every handler that hides its error."""
    found: collections.Counter[tuple[str, str, str, str]] = collections.Counter()
    nodes = [(key[0], key[1], node) for key, node in graph.reached.items() if isinstance(node, FUNCS)]
    nodes += [(module, "", node) for module, tree in graph.trees.items() for node in graph._statements_of_handlers(tree)]
    for module, name, node in nodes:
        for at in ast.walk(node):
            if isinstance(at, ast.Call) and shown(at.func).rpartition(".")[2] == "suppress":
                found[module, name, ", ".join(map(shown, at.args)), "suppress"] += 1
            if not isinstance(at, ast.ExceptHandler) or any(isinstance(one, ast.Raise) or isinstance(one, ast.Name) and one.id == at.name for one in ast.walk(at)):
                continue
            if any(isinstance(one, ast.Dict) and any(constant(key) == "stop_addr" for key in one.keys) for one in ast.walk(at)):
                continue
            error = shown(at.type) if at.type is not None else "everything"
            loads = [one for one in at.body if isinstance(one, (ast.Import, ast.ImportFrom))]
            rest = [one for one in at.body if one not in loads and not (isinstance(one, ast.Return) and isinstance(one.value, ast.Name))]
            if not (loads and not rest and error in ("ImportError", "ModuleNotFoundError")):
                found[module, name, error, "; ".join(map(shown, at.body))[:200]] += 1
    return dict(found)


def compare_handlers(graph: Graph) -> list[str]:
    """The handlers of the source against their table, both ways."""
    found = handled(graph)
    table = {tuple(row[:4]): (int(row[4]), row[5]) for row in read_rows(HANDLERS, HANDLER_COLUMNS)}
    faults = ["%s: hides an error and has no row" % " | ".join(name) for name in found if name not in table]
    faults += ["%s: the table has a handler that the source does not" % " | ".join(name) for name in table if name not in found]
    faults += ["%s: %d places, the table has %d" % (" | ".join(name), found[name], count) for name, (count, _reason) in table.items() if name in found and count != found[name]]
    return faults + ["%s: the handler has no reason" % " | ".join(name) for name, (_count, reason) in table.items() if not reason]


def compare_ledger(tests: dict[str, tuple[str, str, str]], found: dict[tuple[str, str, str, str], tuple[int, str, str]]) -> list[str]:
    """What is open here against the items of the ledger that are not ticked, and what it says about stops against the tables."""
    text = LEDGER.read_text(encoding="utf-8")
    items = re.split(r"(?m)^(?=- \[[ x]\] |#)", text)
    unticked = "\n".join(item for item in items if item.startswith("- [ ] "))
    raises = read_raises()
    left = {row[3]: " | ".join(name) for name, row in raises.items() if row[2] == "open"}
    left |= {address: one for one, (kind, address, _reason) in tests.items() if kind == "open"}
    faults = ["%s (%s) is open and stands in no open item of the ledger" % (address, one) for address, one in left.items() if address not in unticked]
    faults += ["%s (%s) is left to the ROM and the ledger does not say so" % (address, one) for one, (kind, address, _reason) in tests.items()
               if kind == "rom" and address not in text]
    known = {row[3] for row in raises.values()} | {row[1] for row in tests.values()} | {"0x" + name[2] for name in found}
    technical = LEDGER.with_name("GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md").read_text(encoding="utf-8")
    with LEDGER.with_name("ROM_STOP_COVERAGE.csv").open(encoding="utf-8", newline="") as handle:  # a question without an answer stops as well
        known |= {"0x" + row[column] for row in csv.DictReader(handle) if row["kind"] == "record" for column in ("address", "function")}
    for name, words in (("ledger", text), ("technical document", technical)):
        for said in re.finditer(r"停在 `(0x[0-9A-F]{8})[^`]*`|在 `(0x[0-9A-F]{8})` (?:抛出|停住)", words):
            if (address := said[1] or said[2]) not in known:
                faults.append("%s: the %s says that the program stops there, and no table has it" % (address, name))
    return faults


def compare_items() -> list[str]:
    """Items of the ledger without a file or a ROM function to look at, programs and tables they name that are gone, and audits without a word in TESTING.md."""
    repository = ROOT.parent
    files = {path.name for place in (repository.glob("*"), (repository / "docs").glob("*"), ROOT.rglob("*"), game_folder.GAME.rglob("*")) for path in place}
    with (repository / "docs" / "ROM_FUNCTION_COVERAGE.csv").open(encoding="utf-8", newline="") as handle:
        functions = [(int(row["address"], 16), int(row["size"])) for row in csv.DictReader(handle)]
    faults = []
    for item in re.split(r"(?m)^(?=- \[[ x]\] |#)", LEDGER.read_text(encoding="utf-8")):
        if not item.startswith("- ["):
            continue
        named = set(re.findall(r"\w+\.(?:py|csv|md|jsonl)\b", item))
        inside = any(first <= int(word, 16) < first + size for word in re.findall(r"0x(08[0-9A-F]{6})", item) for first, size in functions)
        faults += ["%s is named in the ledger and is not there" % name for name in sorted(named - files) if name.endswith((".py", ".csv"))]
        if not named & files and not inside:
            faults.append("an item of the ledger names neither a file nor a ROM function: %s" % " ".join(item[6:90].split()))
    told = (repository / "docs" / "TESTING.md").read_text(encoding="utf-8")
    return faults + ["%s stands in no line of docs/TESTING.md" % path.name for path in sorted(ROOT.glob("*_audit.py")) if path.name not in told]


def compare_raises(found: dict[tuple[str, str, str, str], tuple[int, str]], table: dict[tuple[str, ...], tuple[str, ...]]) -> list[str]:
    """The refusals of the source against their table, both ways."""
    faults = ["%s: a raise that the table does not have" % " | ".join(name) for name in found if name not in table]
    faults += ["%s: the table has a raise that the source does not" % " | ".join(name) for name in table if name not in found]
    for name, (number, proved, kind, address, reason) in table.items():
        if name in found and (int(number), proved) != found[name]:
            faults.append("%s: %s, the table has %s" % (" | ".join(name), found[name], (number, proved)))
        if kind not in RAISE_CLASSES or not reason or (kind in ("rom", "endless", "open") or address) and not re.fullmatch(r"0x0[238][0-9A-F]{6}", address):
            faults.append("%s: class, address or reason of the raise is missing" % " | ".join(name))
    return faults


def words(one: str, tests: dict[str, tuple[str, str, str]]) -> str | None:
    """The row of the tests that speaks for a test: its own, or the one of its function."""
    place = re.search(r" \((\w[\w.]*)(?:, [^()]*(?:\([^()]*\))?[^()]*)?\)$", one)
    return next((row for row in (one, "* (%s)" % place[1] if place else one) if row in tests), None)


def judged(found: dict[tuple[str, str, str, str], tuple[int, str, str]], tests: dict[str, tuple[str, str, str]]) -> dict[tuple[str, str, str, str], tuple[int, str, str]]:
    """The same with the class that the words of the tests give to the rows that the source alone does not prove."""
    out = {}
    for name, (count, kind, left) in found.items():
        if not kind:
            kinds = {"open" if (row := words(one, tests)) is None else tests[row][0] for one in left.split("; ")}
            kind = next(one for one in WORST if one in kinds)
        out[name] = count, kind, left
    return out


def marks(graph: Graph) -> dict[tuple[str, str], str]:
    """(module, function) -> the names of what it calls pending, but where it says False."""
    out: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for key, node in graph.reached.items():
        if not isinstance(node, FUNCS):
            continue
        for at in ast.walk(node):
            pairs: list[tuple[Any, Any]] = []
            if isinstance(at, ast.Dict):
                pairs = [(constant(name), value) for name, value in zip(at.keys, at.values) if name is not None]
            elif isinstance(at, ast.Assign):
                pairs = [(constant(target.slice) if isinstance(target, ast.Subscript) else getattr(target, "attr", None), at.value) for target in at.targets]
            elif isinstance(at, ast.keyword):
                pairs = [(at.arg, at.value)]
            for name, value in pairs:
                if isinstance(name, str) and MARK.search(name) and not (isinstance(value, ast.Constant) and not value.value):
                    out[key[0], key[1]].add(name)
    return {name: " ".join(sorted(names)) for name, names in out.items()}


def compare_marks(graph: Graph) -> list[str]:
    """The marks of the source against their table, both ways."""
    found, table = marks(graph), {(row[0], row[1]): tuple(row[2:]) for row in read_rows(MARKS, MARK_COLUMNS)}
    faults = ["%s.%s: calls something pending and has no row (%s)" % (*name, found[name]) for name in found if name not in table]
    faults += ["%s.%s: the table of the marks has a function that sets none" % name for name in table if name not in found]
    for name, (names, kind, reason) in table.items():
        if name in found and names != found[name]:
            faults.append("%s.%s: sets %s, the table has %s" % (*name, found[name], names))
        if kind not in MARK_CLASSES or not reason:
            faults.append("%s.%s: class or reason of the marks is missing" % name)
    return faults


def boot() -> dict[str, Any]:
    """The modules of the runtime by the names of their files."""
    run_game._install_package_shell()
    modules = {}
    for path in game_folder.sources():
        if path.stem != "run_game":
            modules[path.stem] = importlib.import_module(run_game.module_name(path.stem))
    return modules


def read_rows(path: Path, columns: tuple[str, ...]) -> list[list[str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    if tuple(rows[0]) != columns:
        raise ValueError(f"{path.name} has the columns {rows[0]}")
    return rows[1:]


def write_rows(path: Path, columns: tuple[str, ...], rows: Iterable[Iterable[Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows([columns, *sorted(rows)])


def read_table() -> dict[tuple[str, str, str, str], tuple[int, str, str]]:
    return {tuple(row[:4]): (int(row[4]), row[5], row[6]) for row in read_rows(TABLE, COLUMNS)}


def read_raises() -> dict[tuple[str, ...], tuple[str, ...]]:
    return {tuple(row[:4]): tuple(row[4:]) for row in read_rows(RAISES, RAISE_COLUMNS)}


def read_tests() -> dict[str, tuple[str, str, str]]:
    return {row[0]: tuple(row[2:]) for row in read_rows(TESTS, TEST_COLUMNS)}


def spoken(found: dict[tuple[str, str, str, str], tuple[int, str, str]], tests: dict[str, tuple[str, str, str]]) -> dict[str, int]:
    """For how many tests each row speaks."""
    left = {one for _count, _kind, texts in found.values() if texts for one in texts.split("; ")}
    return collections.Counter(row for one in left if (row := words(one, tests)) is not None)


def compare(found: dict[tuple[str, str, str, str], tuple[int, str, str]], table: dict[tuple[str, str, str, str], tuple[int, str, str]], tests: dict[str, tuple[str, str, str]]) -> list[str]:
    """What the source has and the two tables do not, and the other way round."""
    faults = ["%s: a stop that the table does not have (%s %s)" % (" ".join(name), found[name][1], found[name][2]) for name in found if name not in table]
    faults += ["%s: the table has a stop that the source does not" % " ".join(name) for name in table if name not in found]
    for name in found:
        if name in table and found[name] != table[name]:
            faults.append("%s: %s, the table has %s" % (" ".join(name), found[name], table[name]))
    left = {one: words(one, tests) for _count, _kind, texts in found.values() if texts for one in texts.split("; ")}
    faults += ["%s: a test without words" % one for one in sorted(left) if left[one] is None]
    faults += ["%s: words without a test" % one for one in sorted(set(tests) - set(left.values()))]
    counted, said = spoken(found, tests), {row[0]: int(row[1]) for row in read_rows(TESTS, TEST_COLUMNS)}
    faults += ["%s: speaks for %d tests, the row says %d" % (one, counted[one], number) for one, number in said.items() if counted[one] not in (0, number)]
    for one, (kind, address, reason) in tests.items():
        if kind not in WORST or not reason or kind != "question" and not re.fullmatch(r"0x0[238][0-9A-F]{6}", address):
            faults.append("%s: class, address or reason is missing" % one)
    return faults


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="write the table of the stops; the words of the tests are written by hand")
    parser.add_argument("--show", action="store_true", help="print what the source gives")
    args = parser.parse_args(argv)
    sys.setrecursionlimit(20000)
    modules = boot()
    faults = []
    commands = modules["commands"]
    for (name, index), (low, high) in ACCESSORS.items():
        given = [getattr(commands, name)(number) for number in range(0x10000)]
        numbers = {value if index is None else value[index] for value in given}
        if (min(numbers), max(numbers)) != (low, high):
            faults.append("%s gives %d..%d" % (name, min(numbers), max(numbers)))
    for name, numbers in TOTAL.items():
        for given in itertools.product(*numbers):
            getattr(commands, name)(*given)
    graph = Graph(game_folder.sources())
    proof = Proof(graph, modules)
    found, raised, thrown = proof.settled(lambda: (classify(graph, proof, questions(modules)), refused(graph, proof), dropped(graph, proof)))
    if args.show:
        print("\n".join(faults))
        for name, (count, kind, reason) in found.items():
            print("%s | %d | %s | %s" % (" | ".join(name), count, kind or "?", reason))
        print(collections.Counter(kind or "?" for _count, kind, _reason in found.values()), len(found))
        for name, (count, proved) in raised.items():
            print("raise %s | %d | %s" % (" | ".join(name), count, proved))
        return 0
    tests = read_tests()
    found = judged(found, tests)
    if args.write:
        write_rows(TABLE, COLUMNS, (name + row for name, row in found.items()))
        known = read_raises()
        write_rows(RAISES, RAISE_COLUMNS, (name + row + known.get(name, ("",) * 5)[2:] for name, row in raised.items()))
    faults += thrown + compare(found, read_table(), tests) + compare_raises(raised, read_raises()) + compare_marks(graph)
    faults += compare_handlers(graph) + circles(graph) + compare_ledger(tests, found) + compare_items()
    classes = collections.Counter(kind for _count, kind, _left in found.values())
    kinds = collections.Counter(row[2] for row in read_raises().values())
    return audit_result.finish("open_surface_audit", "%d functions, %d stops (%s), %d tests with words, %d functions with marks, %d refusals (%s), %d handlers" % (
        len(graph.reached), len(found), ", ".join("%s %d" % pair for pair in classes.most_common()), len(tests), len(marks(graph)),
        len(raised), ", ".join("%s %d" % pair for pair in kinds.most_common()), len(handled(graph))), (), faults)


if __name__ == "__main__":
    raise SystemExit(main())
