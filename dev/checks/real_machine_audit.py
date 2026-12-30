"""Games that were played on the real machine with keys, played again here with the same answers.

``real_machine_games.csv`` was recorded: BizHawk ran the ROM from its title, a program pressed the keys (strategy commands,
wars, battles on the map, saving and loading in the middle of a game) and wrote down what the machine did.  The table holds
only numbers: which game is begun, the answers in the form the runtime takes them, and what has to come out.  The audit reads
neither the ROM nor anything of the emulator.

Compared at every question and at every mark of the main loop: how many random numbers the rules have drawn, the CRC of all
of them (bound and seed of each), and the seed.  At the questions also what the player can choose from (``offer``), at the marks
the CRC of the sections of the memory that a saved game holds, and after every save the CRC of the 64 KiB of the cartridge.
Every question is shown in the other languages too, with the sentences before it (``panel_text_audit.unshown``).

A question is open until the player answers it, and the menus draw a number in every frame.  How long he takes is no rule of
the game: the table gives the seed with which the machine leaves the question (``after``).  A row ``wait`` gives it for the
other places where a key of the player or the speed of the processor decides how many numbers are drawn: a message that waits
for a key, a picture of the month that a key ends.  Left out of the CRC are only the draws with the bound 1, those of such a
picture, and those of the moving city behind an open menu (``0x08091540``), which the terminal does not have.

The rows of a game, in the order of the game:

``title``     a new game: scenario, level, mode, rulers of the players
              the machine's first known seed is the one of the first draw of a rule: in the setup of a game 仮想, else behind the
              sentence of the start ``0x08089C9E``, which draws while it waits; the row ``wait`` behind it gives that seed
``load``      the last save of another game is loaded at the title
``wait``      behind ``draws`` numbers the machine goes on with this seed
``sort``      SELECT sorts the officer list of the next question by this line of its menu, as the terminal does it
``ask``       the runtime asks at the address ``where`` and gets ``value``: a number, some numbers, or fields of the state;
              ``offer`` is ``low:high`` of an amount, or how many officers or cities stand in the list and the CRC of their
              numbers in the order of the screen; it is empty where the recording does not tell
``turns`` ..  a mark of the main loop
``saved``     the game was written to the cartridge
``end``       the last row of a game; ``draws`` is the number of its rows, ``value`` the number of games in the table
"""
from __future__ import annotations

import argparse
import csv
import importlib
import sys
import tempfile
import zlib
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, NamedTuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import audit_result
import run_game

run_game._install_package_shell()
player = importlib.import_module(f"{run_game.PKG}.data.auto_player_strategy")
battle_scene = importlib.import_module(f"{run_game.PKG}.data.battle_scene")
cartridge_save = importlib.import_module(f"{run_game.PKG}.data.cartridge_save")
game_loop = importlib.import_module(f"{run_game.PKG}.game.game_loop")
rom_rng = importlib.import_module(f"{run_game.PKG}.data.rom_rng")
scenario_data = importlib.import_module(f"{run_game.PKG}.data.scenario_data")
system_menu = importlib.import_module(f"{run_game.PKG}.game.system_menu")
commands = player.commands
panels = importlib.import_module("panel_text_audit")

TABLE = ROOT / "real_machine_games.csv"
MARKS = {  # mark: the function before which it stands
    "turns": "_gba_open_actor_0801a11c",
    "turns over": "_gba_post_turn_0807f508",
    "month": "_gba_city_mark_0807f0e4",
    "loop": "_gba_special_window_0806357c",
}
KNOWN: set[str] = set()  # the texts that were shown in every language
BATTLES = {"battle over": "battle_0807f1a4", "month battle over": "battle_month_0807f038"}  # the function behind which it stands


class Row(NamedTuple):
    game: str
    what: str
    where: str
    value: str
    draws: int  # every number the runtime has drawn
    seed: str
    after: str
    rules: int  # numbers in the CRC
    crc: str
    memory: str
    offer: str


class Reached(Exception):
    """The recording ends here."""


class Apart(AssertionError):
    """The runtime does something else than the machine."""


def games() -> dict[str, list[Row]]:
    found: dict[str, list[Row]] = {}
    with TABLE.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            line = Row(row["game"], row["what"], row["where"], row["value"], int(row["draws"] or 0), row["seed"], row["after"], int(row["rules"] or 0), row["crc"], row["memory"], row["offer"])
            found.setdefault(line.game, []).append(line)
    if not found:
        raise SystemExit(f"{TABLE.name} holds no game")
    for name, rows in found.items():
        last = rows.pop()
        if last.what != "end" or last.draws != len(rows) + 1 or int(last.value) != len(found):
            raise SystemExit(f"{TABLE.name} is not whole: {name}")
    return found


def memory_crc(state: Any) -> str:
    crc = 0
    for _offset, address, size in cartridge_save.SECTIONS:
        crc = zlib.crc32(state.read(address, size), crc)
    return f"{crc:08X}"


def offer_of(detail: dict[str, Any]) -> str:
    """What the player can choose from: the limits of an amount, the cities, or the officers in the order of the screen."""
    branch = str(detail.get("branch", ""))
    if branch in game_loop._COMMAND_AMOUNTS_080B1064:
        _prompt, low, high, _attribute = game_loop._COMMAND_AMOUNTS_080B1064[branch]
        return f"{low}:{detail[high] if isinstance(high, str) else high}"
    if branch == "player_amount_080b1064":
        return f"{detail['low_080b1064']}:{detail['high_080b1064']}"
    if branch in game_loop._COMMAND_LISTS_08019658:
        key = game_loop._COMMAND_LISTS_08019658[branch][2]
    elif branch in game_loop._COMMAND_MARKS_080AF768:
        key = "picker_rows_080af768"
    else:
        key = "picker_rows_" + branch.rsplit("_", 1)[-1]
    if key not in detail or not key.endswith(("0801bbbc", "080af800", "080af768")):
        return ""
    rows = [dict(row) for row in detail[key]]
    if key.endswith("0801bbbc"):
        numbers = [row["city"] for row in rows]
    else:
        order = detail["order_080af594"]
        if sorted(order) != list(range(len(rows))):
            return f"{len(rows)} officers in the order {order}"
        numbers = [rows[at]["id"] for at in order]
    return f"{len(numbers)} {zlib.crc32(b''.join(number.to_bytes(2, 'little') for number in numbers)):08X}"


def value_of(text: str) -> int | tuple[int, ...]:
    """``7`` is a number, ``(3 5)`` are some numbers."""
    return tuple(int(word) for word in text[1:-1].split()) if text.startswith("(") else int(text)


class Beside:
    """One recorded game beside the runtime: each draw, question and mark takes its rows from the front of the table."""

    def __init__(self, rows: list[Row]) -> None:
        self.rows = rows
        self.at = 0
        self.state: Any = None
        self.draws = self.rules = self.crc = 0
        self.started = self.picture = self.fighting = False
        self.questions = self.offers = self.marks = self.saves = 0

    def apart(self, words: str) -> Apart:
        return Apart(f"{self.rows[0].game}, row {self.at + 1}, after {self.draws} draws: {words}")

    def seed(self) -> str:
        return f"{self.state.gba_rng_seed_word_020111bc:08X}"

    def waits(self) -> None:
        while self.at < len(self.rows) and self.rows[self.at].what == "wait" and self.rows[self.at].draws == self.draws:
            self.state.gba_rng_seed_word_020111bc = int(self.rows[self.at].seed, 16)
            self.at += 1

    def drawn(self, bound: int) -> None:
        bound = bound & 0xFFFF
        if bound == 0 or self.state is None:
            return
        self.waits()
        if bound > 1 and not self.picture:
            self.crc = zlib.crc32(bound.to_bytes(2, "little") + bytes.fromhex(self.seed()), self.crc)
            self.rules += 1
        self.draws += 1

    def take(self, what: str, where: str = "") -> Row:
        """The next row must be this one, with the same draws behind it."""
        self.waits()
        if self.at >= len(self.rows):
            raise Reached
        row = self.rows[self.at]
        if (row.what, row.where) != (what, where):
            raise self.apart(f"the runtime is at {what} {where}, the machine at {row.what} {row.where}")
        seen = (self.draws, self.rules, f"{self.crc:08X}", self.seed())
        if not row.crc:  # the 300 ticks of 0x0804C594 are no question of the machine: it has no count there
            seen = (seen[0], row.rules, row.crc, seen[3])
        if seen != (row.draws, row.rules, row.crc, row.seed):
            raise self.apart(f"{what} {where}: draws, draws of the rules, their CRC and the seed are {seen}, on the machine {(row.draws, row.rules, row.crc, row.seed)}")
        self.at += 1
        return row

    def answer(self, detail: dict[str, Any], menu: bool = True) -> int | tuple[int, ...] | None:
        """A question of the runtime; the fields of the state are set, a plain answer is returned."""
        if unshown := panels.unshown(self.state, detail, menu, KNOWN):
            raise self.apart(f"the command line cannot show the question at {int(detail.get('stop_addr', 0)):08X}: {unshown}")
        self.waits()
        offer = offer_of(detail)
        while self.at < len(self.rows) and self.rows[self.at].what == "sort":
            commands.gba_list_sort_080aec0c(self.state, int(self.rows[self.at].value))
            self.at += 1
        row = self.take("ask", f"{detail.get('stop_addr', 0):08X}")
        if row.offer and row.offer != offer:
            self.at -= 1
            raise self.apart(f"{row.where} offers {offer or 'nothing'}, on the machine {row.offer}")
        self.offers += row.offer != ""
        self.questions += 1
        self.state.gba_rng_seed_word_020111bc = int(row.after, 16)
        if "=" not in row.value:
            return value_of(row.value)
        for pair in row.value.split(";"):
            name, value = pair.split("=")
            setattr(self.state, name, value_of(value))
        return None

    def asked(self, detail: dict[str, Any]) -> int | tuple[int, ...]:
        """A question in the middle of a command: it wants a value, also where the answer lies in the state (0x080939DA)."""
        value = self.answer(detail, False)
        return 1 if value is None else value

    def mark(self, what: str, memory: Callable[[], str] | None = None) -> None:
        if what == "turns":
            self.started = True
        if not self.started:
            return
        row = self.take(what)
        found = memory_crc(self.state) if memory is None else memory()
        if found != row.memory:
            raise self.apart(f"{what}: the CRC of the {'memory' if memory is None else 'cartridge'} is {found}, on the machine {row.memory}")
        self.marks += 1
        if self.at >= len(self.rows):
            raise Reached


@contextmanager
def watched(beside: Beside) -> Iterator[None]:
    """The functions through which every draw, turn, month, battle and save goes."""
    kept: list[tuple[Any, str, Any]] = []

    def put(owner: Any, name: str, make: Callable[[Any], Any]) -> None:
        kept.append((owner, name, getattr(owner, name)))
        setattr(owner, name, make(kept[-1][2]))

    def advance(real: Any) -> Any:
        def drawn(state: Any, bound: int) -> Any:
            beside.drawn(bound)
            return real(state, bound)
        return drawn

    def before(what: str) -> Callable[[Any], Any]:
        def make(real: Any) -> Any:
            def marked(state: Any, *args: Any, **more: Any) -> Any:
                beside.mark(what)
                return real(state, *args, **more)
            return marked
        return make

    def battle(what: str) -> Callable[[Any], Any]:
        def make(real: Any) -> Any:
            def fought(state: Any, word: int) -> Any:
                if beside.fighting:
                    return real(state, word)
                beside.fighting = True
                try:
                    result = real(state, word)
                finally:
                    beside.fighting = False
                beside.mark(what)
                return result
            return fought
        return make

    def picture(real: Any) -> Any:
        def shown(*args: Any, **more: Any) -> Any:
            beside.picture = True
            try:
                return real(*args, **more)
            finally:
                beside.picture = False
        return shown

    def saved(real: Any) -> Any:
        def written(state: Any, *more: Any) -> Any:
            result = real(state, *more)
            beside.mark("saved", lambda: f"{zlib.crc32(bytes(cartridge_save.inserted().pages)):08X}")
            beside.saves += 1
            return result
        return written

    put(commands, "_gba_rng_advance_08071500", advance)
    put(rom_rng.RomRng, "rand", advance)
    put(commands, "_gba_season_summary_080215ec", picture)
    for what, name in MARKS.items():
        put(commands, name, before(what))
    for what, name in BATTLES.items():
        put(battle_scene, name, battle(what))
    put(cartridge_save, "collect_08075214", saved)
    try:
        yield
    finally:
        for owner, name, real in reversed(kept):
            setattr(owner, name, real)


def begin(rows: list[Row], beside: Beside) -> Any:
    """The title: a new game, or the game on the cartridge.  The result is the runtime's first stop."""
    first = rows[0]
    beside.at = 1
    if first.what == "load":
        state = beside.state = cartridge_save.boot_state()
        cartridge_save.title_08089c3c(state)
        state.gba_rng_seed_word_020111bc = int(first.seed, 16)
        beside.started = True
        game = player.NativeGame(state, console=beside.asked)

        def load(state: Any) -> dict[str, Any]:
            if system_menu.load_08075f0c(state) == 0:
                raise beside.apart("the title does not load the game")
            return commands.gba_loaded_game_resume_0807f4ac(state)
        game._go(load)
        return game
    scenario, level, mode, *rulers = first.value.split()
    state = beside.state = cartridge_save.boot_state()
    cartridge_save.title_08089c3c(state)
    scenario_data.load_scenario_08086d6c(state, int(scenario))
    state.gba_rng_seed_word_020111bc = int(first.seed, 16)
    game = player.NativeGame(state, console=beside.asked)
    game.start(tuple(int(ruler) for ruler in rulers), difficulty=level, history_mode=mode)
    game.resume()
    return game


def play(rows: list[Row]) -> str:
    """Play one recorded game on the cartridge that is inserted; the result is what was compared."""
    beside = Beside(rows)
    with watched(beside):
        try:
            game = begin(rows, beside)
            while True:
                stop = game.detail
                if beside.answer(stop) is not None:
                    raise beside.apart(f"{game.branch} waits for a field of the state")
                game.resume()
        except Reached:
            pass
    if beside.at != len(rows):
        raise beside.apart("the runtime stops before the end")
    return f"{beside.questions} questions, {beside.offers} lists and amounts, {beside.marks} marks, {beside.saves} saves, {beside.rules} draws of the rules"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--games", nargs="*", help="names of recorded games; all without it")
    args = parser.parse_args()
    recorded = games()
    wanted = args.games or list(recorded)
    good, faults = 0, [f"{name}: no game has this name" for name in wanted if name not in recorded]
    wanted = [name for name in wanted if name in recorded]
    with tempfile.TemporaryDirectory() as folder:
        cartridges: dict[str, Path] = {}
        for name, rows in recorded.items():
            used = name in wanted or any(recorded[other][0].what == "load" and recorded[other][0].where == name for other in wanted)
            if not used:
                continue
            path = cartridges[name] = Path(folder) / f"{name}.sav"
            try:
                if rows[0].what == "load":
                    path.write_bytes(cartridges[rows[0].where].read_bytes())
                cartridge_save.insert(cartridge_save.Cartridge(path))
                print(f"{name}: {play(rows)}")
                good += 1
            except Exception as error:  # noqa: BLE001
                faults.append(f"{name}: {audit_result.fault_of(error)}")
            finally:
                cartridge_save.insert(None)
    return audit_result.finish("real_machine_audit", f"{good} games like on the real machine", (), faults)


if __name__ == "__main__":
    raise SystemExit(main())
