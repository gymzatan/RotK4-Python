"""The game runs without the ROM: what its modules name, which files they open, and games of a random player.

    python rom_free_audit.py                     the sources, four months of all six scenarios and of two of the expansion, a whole year
    python rom_free_audit.py --game 1 7 13       one game: scenario, seed, months

Every game is a process of its own with an empty cartridge of its own. Its modules may open the files of ``game_data``
and this cartridge and nothing else, and no rule may ask for an address that ``game_data/rom_tables`` does not hold.
"""

from __future__ import annotations

import argparse
import ast
import builtins
import io
import json
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
from typing import Any, Callable, Sequence

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import game_folder

ROOT = pathlib.Path(__file__).resolve().parent
OWN = (game_folder.GAME / "texts", game_folder.GAME / "expansion")  # they come with the program
ROM_NAMES = re.compile(r"\.gba\b|gba_extracted_assets|load_gba_rom|audit_result", re.I)
GAMES = tuple((scenario, 1, 4) for scenario in (*range(6), 7, 8)) + ((0, 2, 13),)  # in 6 nobody but a new ruler can be chosen
INPUTS_PER_MONTH = 5000
GAME_SECONDS = 600  # a game takes less than 20


def audit_sources() -> int:
    """No module of the game names a ROM file, its loader, the extracted assets or ``audit_result`` of the audits; ``run_game`` names them to forbid them."""
    problems, modules = [], 0
    for path in game_folder.sources():
        if path.stem in ("run_game", "audit_result"):
            continue
        modules += 1
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            word = node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) and "\n" not in node.value else (
                node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else node.module if isinstance(node, ast.ImportFrom)
                else getattr(node, "name", None))
            if isinstance(word, str) and ROM_NAMES.search(word):
                problems.append(f"{path.name}:{getattr(node, 'lineno', 0)} names {word!r}")
    if problems:
        raise AssertionError("\n".join(problems))
    return modules


def _top_names(tree: ast.Module) -> set[str]:
    """The names that a module defines, or takes from another one, outside of functions and classes."""
    names: set[str] = set()
    todo: list[ast.stmt] = list(tree.body)
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= {(alias.asname or alias.name).split(".")[0] for alias in node.names}
        else:
            names |= {part.id for part in ast.walk(node) if isinstance(part, ast.Name) and isinstance(part.ctx, ast.Store)}
            todo += [part for part in ast.iter_child_nodes(node) if isinstance(part, ast.stmt)]
    return names


def audit_imports(module_name: Callable[[str], str], sources: dict[str, str]) -> int:
    """Each module asks for the others by the one name that ``run_game`` gives them and for what they have, and never on trial."""
    trees = {stem: ast.parse(source) for stem, source in sources.items()}
    tops = {stem: _top_names(tree) for stem, tree in trees.items()}
    problems, count = [], 0
    for stem, tree in trees.items():
        package = module_name(stem).split(".")[:-1]
        for node in ast.walk(tree):
            if isinstance(node, ast.Try) and node.handlers and any(isinstance(part, (ast.Import, ast.ImportFrom)) for line in node.body for part in ast.walk(line)):
                problems.append(f"{stem}.py:{node.lineno}: an import on trial")
            if isinstance(node, ast.Call) and node.args and getattr(node.func, "attr", "") == "import_module":
                parts = getattr(node.args[0], "values", [node.args[0]])  # f"{PKG}.data.commands"
                name = "".join(part.value if isinstance(part, ast.Constant) else package[0] for part in parts)
                if name.startswith(package[0] + "."):
                    count += 1
                    if name.split(".")[-1] not in tops or module_name(name.split(".")[-1]) != name:
                        problems.append(f"{stem}.py:{node.lineno}: no module is called {name}")
            if not isinstance(node, ast.ImportFrom):
                continue
            target = ".".join([*package[:len(package) + 1 - node.level], *filter(None, [node.module])] if node.level else [node.module or ""])
            if target.split(".")[0] != package[0]:
                continue
            for alias in node.names:
                count += 1
                whole = target.count(".") == 1  # from .. import commands
                name = f"{target}.{alias.name}" if whole else target
                asked = name.split(".")[-1]
                if asked not in tops or module_name(asked) != name:
                    problems.append(f"{stem}.py:{node.lineno}: no module is called {name}")
                elif not whole and alias.name not in tops[asked]:
                    problems.append(f"{stem}.py:{node.lineno}: {name} has no {alias.name}")
    if problems:
        raise AssertionError("\n".join(problems))
    return count


class _Enough(BaseException):
    """The months of this game are over."""


class _Player:
    """Reads the screen and types: a random row, amount or cell; after 300 answers in a month it goes back and rests."""

    def __init__(self, words: dict[str, str], seed: str) -> None:
        self.words, self.random = words, random.Random(seed)
        self.rows: list[tuple[str, str]] = []
        self.cells: list[str] = []
        self.month, self.started, self.battlefield, self.fought = 0, False, 0, 0

    def _menu(self, text: str) -> str:
        rows = re.findall(r"^ {2,3}(\d+)\. (.*)$", text, re.M)
        self.rows = rows or self.rows
        head = (re.findall(r"^  \[(.*)\]$", text, re.M) or [""])[-1]
        ends = [number for number, row in self.rows if row.strip().endswith("決定")]
        if not self.started:
            if head.startswith("君主を選択"):
                if any(row.strip().startswith("*") for _number, row in self.rows):
                    return ends[0]
                return self.random.choice([number for number, row in self.rows if number != "0" and not re.search("ページ|決定|新君主", row)])
            return self.random.choice([number for number, _row in self.rows if number != "0"])
        rows = [(number, row) for number, row in self.rows if number != "0" and "終了" not in row]  # 終了 gives the force away, then nobody is asked
        if head == "コマンド":
            rest = [number for number, row in rows if "休養" in row]
            if rest and (self.month > 300 or self.random.random() < 0.08):
                return rest[0]
            if self.random.random() < 0.3:  # war is behind the first row
                return rows[0][0]
        if head == "軍事" and self.random.random() < 0.7:
            return next((number for number, row in rows if "戦争" in row), "0")
        delegate = [number for number, row in rows if "委任" in row]
        if delegate and self.battlefield > 150:
            return delegate[0]
        if ends and self.random.random() < 0.4:
            return ends[0]
        return "0" if not rows or self.random.random() < (0.5 if self.month > 300 else 0.08) else self.random.choice(rows)[0]

    def answer(self, prompt: str, text: str) -> str:
        self.month += 1
        amounts = re.search(r"\((\d+)-(\d+), (\S+?)=", prompt)
        if amounts:
            return str(self.random.choice((int(amounts[1]), int(amounts[2]), self.random.randint(int(amounts[1]), int(amounts[2])))))
        if re.search(r"y=.*n=", prompt):
            return "y" if not self.started or self.random.random() < 0.8 else "n"
        if self.words["cell"] in prompt:
            self.battlefield += 1
            self.fought += 1
            told = text.rsplit(">>>", 1)
            asked_again = len(told) == 1
            if not asked_again:
                self.cells = re.findall(r"(?<![\d,])\d{1,2},\d{1,2}(?![\d,])", told[1])
            if "0=" in prompt and (asked_again or not self.cells or self.random.random() < 0.1):
                return "0"
            return self.random.choice(self.cells or ["%d,%d" % (self.random.randrange(20), self.random.randrange(11))])
        if self.words["choice"] in prompt:
            return self._menu(text)
        return ""


def play(scenario: int, seed: int, months: int) -> dict[str, Any]:
    """Games from the title in this process until one of them has lasted for the months; a fallen ruler begins another."""
    with tempfile.TemporaryDirectory() as folder:
        return _play(scenario, seed, months, pathlib.Path(folder).resolve())


def _play(scenario: int, seed: int, months: int, folder: pathlib.Path) -> dict[str, Any]:
    os.environ["ROTK4_LANG"] = "ja"
    import assets
    import run_game

    data = assets.default_asset_dir()
    os.environ[assets.GBA_ASSET_DIR_ENV] = str(data)
    opened: set[str] = set()

    def note(event: str, args: tuple[Any, ...]) -> None:
        if event != "open" or not isinstance(args[0], (str, bytes, os.PathLike)):
            return
        frame = sys._getframe(1)
        while frame is not None:
            source = pathlib.PurePath(frame.f_code.co_filename)
            if source.parent in (ROOT, game_folder.GAME):
                if source.stem not in ("rom_free_audit", "run_game"):
                    opened.add(os.path.abspath(os.fsdecode(args[0])))
                return
            frame = frame.f_back

    sys.addaudithook(note)  # before the guard: a module may catch its refusal and go on without the file
    run_game._install_rom_forbid_hooks()
    run_game._validate_game_data_pack(data)
    run_game._install_package_shell()
    import importlib

    loop = importlib.import_module("rotk_game.game.game_loop")
    reader = importlib.import_module("rotk_game.data.rom_tables")
    loop.cartridge_save.SAVE_PATH = folder / "audit.sav"
    importlib.import_module("rotk_game.data.localization").SETTINGS_PATH = folder / "settings.json"
    game = loop.SangokushiGame()
    player = _Player({"cell": loop.t("fieldmap.prompt"), "choice": loop.t("menu.choice_prompt")}, f"{scenario} {seed}")
    screen, out, os_system = io.StringIO(), sys.stdout, os.system
    seen: list[tuple[int, int]] = []
    asked, from_title, games, said = 0, 0, 0, ""
    saves = 0
    flush = loop.cartridge_save.Cartridge.flush

    def flushed(self: Any) -> None:
        nonlocal saves
        saves += 1
        flush(self)

    loop.cartridge_save.Cartridge.flush = flushed

    def typed(prompt: object = "") -> str:
        nonlocal asked, from_title, games, said
        text = screen.getvalue()
        screen.seek(0)
        screen.truncate()
        said = (said + text)[-2000:]
        asked += 1
        if asked > INPUTS_PER_MONTH * months:
            raise _Enough
        from_title += 1
        if f"  [{loop.t('menu.main')}]\n" in text:
            player.started, from_title = False, 1
            seen.clear()
            games += 1
            return "1"
        if from_title == 2:
            return "1" if scenario < 6 else "2"  # the scenarios behind the six of the cartridge are those of the expansion
        if from_title == 3:
            return str(scenario + 1)
        if player.started:
            header = bytes(game.state.gba_scenario_header_raw)
            now = (int.from_bytes(header[:2], "little"), header[2])
            if not seen or seen[-1] != now:
                seen.append(now)
                player.month = player.battlefield = 0
        if len(seen) > months:
            raise _Enough
        return player.answer(str(prompt), text)

    resume = game._resume_new_game_08089c9c

    def begun() -> Any:
        player.started = True
        return resume()

    game._resume_new_game_08089c9c = begun
    real_input = builtins.input
    builtins.input, sys.stdout, os.system = typed, screen, lambda _command: 0
    try:
        game.run()
    except _Enough:
        pass
    finally:
        builtins.input, sys.stdout, os.system = real_input, out, os_system
        loop.cartridge_save.insert(None)
    files = {name for name in opened if pathlib.Path(name).is_relative_to(data) or pathlib.Path(name).resolve().is_relative_to(folder)}
    python = [name for name in opened if name.endswith((".py", ".pyc")) or pathlib.Path(name).is_relative_to(sys.base_prefix)]
    done = len(seen) > months
    return {
        "scenario": scenario, "seed": seed, "months": len(seen) - done, "done": done, "games": games, "inputs": asked,
        "battlefield": player.fought, "saves": saves, "missing": {f"0x{address:08X}": length for address, length in sorted(reader.MISSING.items())},
        "files": sum(pathlib.Path(name).is_relative_to(data) for name in files), "outside": sorted(name for name in opened - files - set(python) if pathlib.Path(name).parent not in OWN), "said": "" if done else said[-400:],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The game runs without the ROM")
    parser.add_argument("--game", nargs=3, type=int, metavar=("SCENARIO", "SEED", "MONTHS"))
    args = parser.parse_args(argv)
    if args.game:
        result = play(*args.game)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    import run_game

    run_game._install_package_shell()
    faults: list[str] = []
    modules = names = fought = saved = 0
    try:
        modules = audit_sources()
        sources = {path.stem: path.read_text(encoding="utf-8") for path in game_folder.sources() if path.stem != "run_game"}
        names = audit_imports(run_game.module_name, sources)
    except AssertionError as error:
        faults += str(error).splitlines()
    for scenario, seed, months in GAMES:
        try:
            done = audit_result.run_child([sys.executable, "-B", str(ROOT / "rom_free_audit.py"), "--game", str(scenario), str(seed), str(months)],
                                          GAME_SECONDS, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        except subprocess.TimeoutExpired:
            faults.append(f"scenario {scenario} seed {seed}: ended after {GAME_SECONDS} s")
            continue
        if done.returncode:
            faults.append(f"scenario {scenario} seed {seed}: {(done.stderr.strip().splitlines() or ['no words'])[-1]}")
            continue
        result = json.loads(done.stdout.splitlines()[-1])
        good = result["done"] and not result["missing"] and not result["outside"]
        if not good:
            faults.append(f"scenario {scenario} seed {seed}: {result}")
        fought += result["battlefield"]
        saved += result["saves"]
        print(f"scenario {scenario} seed {seed}: {result['months']} months, {result['games']} games, {result['inputs']} inputs, "
              f"{result['battlefield']} on the battlefield, {result['saves']} saves, {result['files']} files of game_data", flush=True)
    faults += [words for words, seen in (("no game reached a battlefield", fought), ("no game was saved", saved)) if not seen]
    return audit_result.finish("rom_free_audit", f"{modules} modules name no ROM, {names} names are asked for in one way, {len(GAMES)} games", (), faults)


if __name__ == "__main__":
    raise SystemExit(main())
