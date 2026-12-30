"""The command line with somebody at its keys: the audits let ``game_loop`` ask a question again and type what the player of the ROM answered."""
from __future__ import annotations

import builtins
import contextlib
import importlib
import io
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from typing import Any

import game_data_ready  # the folder of the game on the path, and its data there
import recorded_games as table
import run_game

run_game._install_package_shell()
game_loop = importlib.import_module(f"{run_game.PKG}.game.game_loop")
display = importlib.import_module(f"{run_game.PKG}.ui.display")
MENU, MESSAGE = display.display_menu, display.display_rom_message
ROWS = re.compile(r"(?m)^ *\d+\. ")  # the command line sets a number in front of each row of a menu


class CommandLine:
    """``game_loop`` in the place of the player's terminal: what it prints is kept, and ``keys`` are typed."""

    def __init__(self) -> None:
        self.game = game_loop.SangokushiGame()
        self.keys: list[int | str] = []  # a number is a row of the menu that is open, a text is typed as it stands
        self.rows: list[str] | None = None
        self.paper = io.StringIO()

    def menu(self, title: str, options: list[tuple[str, str]], *more: Any, **look: Any) -> str:
        """In the place of ``display_menu``."""
        self.rows = [key for key, _text in options]
        return MENU(title, options, *more, **look)

    def typed(self, prompt: object = "") -> str:
        """In the place of ``input``."""
        self.paper.write(str(prompt))
        rows, self.rows = self.rows, None
        if not self.keys:
            raise AssertionError(f"the command line asks once more: {self.paper.getvalue()[-300:]!r}")
        key = self.keys.pop(0)
        if rows is not None and str(key) in rows:
            return str(rows.index(str(key)) + 1)
        return key if isinstance(key, str) else "0"

    @contextlib.contextmanager
    def in_place(self) -> Iterator[None]:
        places = ((display, "display_menu", self.menu), (game_loop, "display_menu", self.menu), (game_loop, "display_rom_message", MESSAGE), (builtins, "input", self.typed))
        plain = [getattr(owner, name) for owner, name, _mine in places]
        for owner, name, mine in places:
            setattr(owner, name, mine)
        try:
            yield
        finally:
            for (owner, name, _mine), before in zip(places, plain):
                setattr(owner, name, before)

    def asks(self, question: Callable[[Any], Any], detail: Any, keys: Iterable[int | str]) -> tuple[Any, str]:
        """What a method of ``game_loop`` answers to these keys, and what it has printed."""
        self.keys, self.rows, self.paper = [*keys], None, io.StringIO()
        with self.in_place(), contextlib.redirect_stdout(self.paper):
            answer = question(detail)
        if self.keys:
            raise AssertionError(f"the command line does not wait for {self.keys}")
        return answer, self.paper.getvalue().replace("  >>> ", "")


def numbers_of(words: Iterable[str]) -> list[str]:
    """The numbers among the words of ``recorded_games.screen_words``, and the line that stands where a number is not known."""
    return [word for word in words if word.isdigit() or word == "-"]


class Printed:
    """What the command line has printed, to look for the words of a screen in it."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.told = table.Told([text])
        self.plain = table.Told([text.replace("。", "")])  # the command line sets a full stop where the box of the ROM has a new line
        self.line = numbers_of(table.screen_words(ROWS.sub("", text)))
        self.numbers = Counter(self.line)

    def has(self, said: object) -> bool:
        """A question or another whole text."""
        letters = table.letters_of(str(said or "").replace("。", ""))
        return not letters or bool(self.plain.count(table.sentence_word(letters)))

    def count(self, word: str) -> int:
        """How often a word of ``recorded_games.screen_words`` stands there."""
        return self.numbers[word] if word.isdigit() or word == "-" else self.told.count(word)

    def in_a_row(self, numbers: list[str], apart: bool) -> bool:
        """Whether these numbers stand there one behind the other; ``apart``: with other numbers between them."""
        if apart:
            rest = iter(self.line)
            return all(number in rest for number in numbers)
        return any(self.line[at:at + len(numbers)] == numbers for at in range(len(self.line) - len(numbers) + 1))

    def out_of_order(self, words: Iterable[str]) -> str:
        """The first of these sentences that does not stand behind the one before it."""
        begin = 0
        for word in words:
            place = self.told.find(word, begin)
            if place < 0:
                return word
            begin = place + int(word.split("-")[0], 36)
        return ""
