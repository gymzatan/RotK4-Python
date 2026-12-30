"""The terminal: heading lines, menus, yes or no, and messages.  ``game_loop`` asks and prints through it."""

import os
import sys
from typing import Sequence

from ..data.localization import rom_line, rom_text, t


# Ensure UTF-8 output on Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')


def clear_screen():
    """Clear terminal screen."""
    os.system('cls' if os.name == 'nt' else 'clear')


def print_header(title: str, width: int = 60):
    """Print a decorated header."""
    print('=' * width)
    padding = (width - len(title) - 2) // 2
    print(f"{'=' * padding} {title} {'=' * padding}")
    print('=' * width)


def print_separator(char: str = '-', width: int = 60):
    print(char * width)


# ============================================================
# Menu Display
# ============================================================


def display_menu(title: str, options: list[tuple[str, str]], show_back: bool = True, header: str = '', sort: str = '', picture: Sequence[str] = ()) -> str:
    """Display a numbered menu and get user choice.

    options: list of (key, display_text) tuples; header: the names of the columns, when the texts are a table;
    sort: the name of the key s, which sorts the table; picture: lines in which the options stand with their numbers, in the place of the list.
    Returns the selected key, or 'sort'.
    """
    print()
    if title:  # the icon menus 0x080BF360 of a battle have none
        print(f"  [{title}]")
    print_separator('-', 40)
    if header:
        print(f"      {header}")

    for line in picture or [f"{i:>2}. {text}" if header else f"{i}. {text}" for i, (_key, text) in enumerate(options, 1)]:
        print(f"  {line}".rstrip() if picture else f"  {line}")

    if show_back:
        print(f"  0. {t('menu.back')}")
    if sort:
        print(f"  s. {sort}")

    print()

    while True:
        try:
            choice = input(f"  {t('menu.choice_prompt')}> ").strip()
            if not choice:
                continue
            if choice == '0' and show_back:
                return 'back'
            if sort and choice.lower() == 's':
                return 'sort'
            idx = int(choice) - 1
            if 0 <= idx < len(options):
                return options[idx][0]
        except ValueError:
            pass
        print(f"  {t('menu.invalid_choice')}")


def confirm(prompt: str | None = None) -> bool:
    """Ask for yes/no confirmation."""
    prompt_text = prompt if prompt is not None else t("confirm.default_prompt")
    while True:
        choice = input(f"  {prompt_text} ({t('confirm.suffix')}) > ").strip().lower()
        if choice in ('y', 'yes', '是', '是的', 'はい', ''):
            return True
        if choice in ('n', 'no', '否', '不是', 'いいえ'):
            return False
        print(f"  {t('confirm.wrong')}")


def display_rom_menu(title: str, options: list[tuple[str, str]], show_back: bool = True) -> str:
    """``display_menu`` for a menu of the game itself, in the chosen language."""
    return display_menu(rom_line(title), [(key, rom_line(text)) for key, text in options], show_back)


def confirm_rom(prompt: str) -> bool:
    """``confirm`` for a question of the game itself, in the chosen language."""
    return confirm(rom_line(prompt))


def wait_for_key(prompt: str | None = None):
    """Wait for user to press Enter."""
    input(f"  {prompt if prompt is not None else t('common.press_enter')}")


def display_message(msg: str):
    """Display a text of the program itself."""
    print(f"\n  >>> {msg}")


def display_rom_message(msg: str):
    """Display a sentence or a page of the game itself, in the chosen language."""
    print("\n  >>> " + rom_text(msg).replace("\n", "\n      "))
