"""The map of the country in letters: the 43 cities where ``0x0821C724`` places them (``+0x1A`` from the west, ``+0x1B`` from the north).

The command ``地図`` (``0x080190DC``) prints it; the number of a city is what the player types.
"""
from __future__ import annotations

import unicodedata
from typing import Iterable

WIDTH, HEIGHT = 100, 28


def columns(text: str) -> int:
    """The columns of the terminal that the text takes."""
    return sum(2 if unicodedata.east_asian_width(char) in 'WF' else 1 for char in text)


def map_lines(cities: Iterable[tuple[int, int, str]]) -> list[str]:
    """``(x, y, label)`` of every city.  A label that would touch another goes to the nearest free place; a row counts as three columns."""
    cities = sorted(cities, key=lambda city: (city[1], city[0]))
    west, east = min(x for x, _y, _label in cities), max(x for x, _y, _label in cities)
    north, south = cities[0][1], cities[-1][1]
    rows: list[list[tuple[int, int, str]]] = [[] for _ in range(HEIGHT)]  # first column, the one behind the last, label
    for x, y, label in cities:
        size = columns(label)
        last = WIDTH - size
        wish, line = (x - west) * last / (east - west), (y - north) * (HEIGHT - 1) / (south - north)
        places = []
        for at, row in enumerate(rows):
            starts = {round(wish), *(start - 1 - size for start, _end, _label in row), *(end + 1 for _start, end, _label in row)}
            places += [(abs(start - wish) + 3 * abs(at - line), at, start) for start in starts if 0 <= start <= last
                       and all(start + size < left or right < start for left, right, _label in row)]
        _far, at, start = min(places)
        rows[at].append((start, start + size, label))
    lines = []
    for row in rows:
        line = ''
        for start, _end, label in sorted(row):
            line += ' ' * (start - columns(line)) + label
        lines.append(line)
    return lines
