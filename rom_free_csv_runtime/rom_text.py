"""Texts that know where they come from: the ROM's text or message, and the words printed into it.

``RomText`` is a ``str`` in every respect; ``pieces`` says what it was put together from.  A piece is a plain ``str``
or a ``Piece``.  The player's log is written from the pieces, and ``localization.rom_text`` finds in them the names
that a player typed, which no language translates.  Nothing of the game reads them.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from typing import Any, NamedTuple

NAMES = ('officer', 'force', 'city', 'item', 'area', 'weapon')
REGISTERED = range(0x125, 0x191)  # the officers of 登録; ``0x08086480`` writes what the player types into their profiles
SLOT = re.compile(r'%%|%[-+ 0-9]*l?[a-z]')


class Piece(NamedTuple):
    """``kind``: ``text`` (``key`` is the address), ``message`` (the number), one of ``NAMES`` (the id),
    ``numbers`` or ``panel`` (the program's own name for values that the ROM shows without a sentence), ``turn`` the
    month and the signs between the rulers whose turns began, ``facts`` what the line changes and does not say.

    ``form`` is the text with its open places, ``words`` what stands in them so far.  A message prints only some of
    the values it is given; ``places`` says for each word which one it is: ``a1`` the first officer, ``a1.city`` his
    city, ``a1.area`` his area, ``c1`` the first city, empty for a number.  A place that a message leaves to its
    caller is the word ``%s`` until the caller fills it.
    The words of ``numbers``, ``panel`` and ``facts`` are pairs of a field of the log and its value.
    ``typed``: ``form`` is what the player typed, or the words of the system, whatever else it may mean in the game.
    The ``form`` of ``numbers`` and ``panel`` is a ``RomText`` when such a name stands in it.
    """

    kind: str
    key: int | str
    form: str
    words: tuple[Any, ...] = ()
    places: tuple[str, ...] = ()
    typed: bool = False

    def slots(self) -> int:
        """How many places are still open."""
        if self.kind == 'message':
            return self.words.count('%s')
        return count_slots(self.form) - len(self.words) if self.kind == 'text' else 0

    def filled(self, words: Iterable[Any]) -> Piece:
        """The next open places get ``words``."""
        if self.kind != 'message':
            return self._replace(words=(*self.words, *words))
        now = list(self.words)
        for word in words:
            now[now.index('%s')] = word
        return self._replace(words=tuple(now))


def count_slots(form: str) -> int:
    return sum(slot != '%%' for slot in SLOT.findall(form)) if '%' in form else 0


def printed(form: str, words: Iterable[Any]) -> str:
    """``form`` with its places filled from the left; places without a word stay open."""
    left = list(words)
    whole = 0 < len(left) == count_slots(form)

    def fill(slot: re.Match[str]) -> str:
        if slot.group() == '%%':
            return '%' if whole else '%%'
        if not left:
            return slot.group()
        word = left.pop(0)
        return word if isinstance(word, str) and slot.group() != '%s' else slot.group() % word

    return SLOT.sub(fill, form)


def pieces_of(text: Any) -> tuple[Any, ...]:
    if isinstance(text, RomText):
        return text.pieces
    return (str(text),) if text != '' else ()


def _merged(pieces: Iterable[Any]) -> list[Any]:
    """Plain words that stand behind each other are one piece."""
    out: list[Any] = []
    for piece in pieces:
        if out and isinstance(piece, str) and isinstance(out[-1], str):
            out[-1] += piece
        elif piece != '':
            out.append(piece)
    return out


def _printed_pieces(form: str, words: Iterable[Any]) -> list[Any]:
    """The pieces of ``printed(form, words)`` with a word for every place; a name stays a name."""
    pieces, left, at = [], iter(words), 0
    for slot in SLOT.finditer(form):
        pieces.append(form[at:slot.start()])
        at = slot.end()
        if slot.group() == '%%':
            pieces.append('%')
            continue
        word = next(left)
        made = printed(slot.group(), (word,))
        if isinstance(word, str) and word:
            before, _word, behind = made.partition(str.__str__(word))
            pieces += (before, *pieces_of(word), behind)
        else:
            pieces.append(made)
    return _merged((*pieces, form[at:]))


def holds_typed(text: Any) -> bool:
    """Whether a name that a player typed stands in the text."""
    return isinstance(text, RomText) and any(
        isinstance(piece, Piece) and (
            piece.typed or holds_typed(piece.form) or piece.kind in ('text', 'message') and any(map(holds_typed, piece.words)))
        for piece in text.pieces)


def _runs(text: Any) -> Iterator[tuple[str, bool]]:
    """The words of the text in their order, and whether a player typed them."""
    if not holds_typed(text):
        yield str.__str__(text), False
        return
    for piece in text.pieces:
        yield from _piece_runs(piece)


def _piece_runs(piece: Any) -> Iterator[tuple[str, bool]]:
    if not isinstance(piece, Piece):
        yield piece, False
    elif piece.typed:
        yield str.__str__(piece.form), True
    elif piece.kind in ('text', 'message') and piece.words:
        for one in _printed_pieces(piece.form, piece.words):
            yield from _piece_runs(one)
    else:
        yield from _runs(piece.form)


def signed(text: Any, sign: Callable[[str], str]) -> str:
    """The text with ``sign(name)`` in the place of every name that a player typed."""
    runs = list(_runs(text))
    if ''.join(words for words, _typed in runs) != text:
        raise ValueError(f'the pieces of {str.__str__(text)!r} are {runs!r}')
    return ''.join(sign(words) if typed and words else words for words, typed in runs)


def typed_places(text: Any) -> list[list[int]]:
    """Where the names that a player typed stand in the text: the first letter of each, and the one behind its last."""
    places, at = [], 0
    for words, typed in _runs(text):
        if typed and words:
            places.append([at, at + len(words)])
        at += len(words)
    return places


def with_typed(text: str, places: Iterable[Iterable[int]]) -> RomText:
    """The text again from what ``typed_places`` said of it."""
    pieces, at = [], 0
    for first, end in places:
        pieces += (text[at:first], *typed_text(text[first:end]).pieces)
        at = end
    return RomText(text, _merged((*pieces, text[at:])))


class RomText(str):
    """A text with its ``pieces``; ``stamp`` says when and where it was shown (``None`` until it is kept)."""

    pieces: tuple[Any, ...]
    stamp: Any

    def __new__(cls, text: str, pieces: Iterable[Any], stamp: Any = None) -> RomText:
        made = str.__new__(cls, text)
        made.pieces = tuple(pieces)
        made.stamp = stamp
        return made

    def __reduce__(self) -> tuple[Any, ...]:
        return RomText, (str.__str__(self), self.pieces, self.stamp)

    def __str__(self) -> str:
        return self

    def __mod__(self, words: Any) -> RomText:
        given = list(words) if isinstance(words, tuple) else [words]
        made = str.__mod__(self, words)
        pieces: list[Any] = []
        for piece in self.pieces:
            count = piece.slots() if isinstance(piece, Piece) else count_slots(piece)
            if count == 0:
                filled = isinstance(piece, Piece) and piece.words
                pieces.append(piece if filled else self._one(piece, lambda text: text.replace('%%', '%')))
                continue
            taken, given = given[:count], given[count:]
            if isinstance(piece, Piece):
                pieces.append(piece.filled(taken))
            else:
                pieces += _printed_pieces(piece, taken)
        return RomText(made, pieces)

    def __add__(self, other: str) -> RomText:
        return RomText(str.__add__(self, other), (*self.pieces, *pieces_of(other)))

    def __radd__(self, other: str) -> RomText:
        return RomText(str.__add__(str(other), self), (*pieces_of(other), *self.pieces))

    @staticmethod
    def _one(piece: Any, change: Callable[[str], str]) -> Any:
        if not isinstance(piece, Piece):
            return change(piece)
        words = piece.words if piece.kind in ('numbers', 'panel', 'facts') else tuple(
            change(word) if isinstance(word, str) else word for word in piece.words)
        return piece._replace(form=change(piece.form), words=words)

    def _with(self, text: str, change: Callable[[str], str]) -> RomText:
        """The same change in the text and in every piece."""
        return RomText(text, (piece for piece in (self._one(piece, change) for piece in self.pieces) if piece != ''))

    def replace(self, old: str, new: str, count: int = -1) -> RomText:
        """Also the way to fill the next open place: ``replace('%s', word, 1)``."""
        made = str.replace(self, old, new, count)
        if old == '%%' or not SLOT.fullmatch(old):
            return self._with(made, lambda text: text.replace(old, new, count))
        pieces, left = [], count
        for piece in self.pieces:
            if isinstance(piece, Piece):
                slots = [slot for slot in SLOT.findall(piece.form) if slot != '%%']
                open_places = ['%s'] * piece.slots() if piece.kind == 'message' else slots[len(piece.words):] if piece.kind == 'text' else []
                while left != 0 and old in open_places:
                    if open_places.pop(0) != old:
                        raise ValueError(f'{str.__str__(self)!r}: a place before {old} is still open')
                    piece = piece.filled((new,))
                    left -= 1
            elif left != 0 and old in piece:
                parts = piece.split(old, left)
                left -= len(parts) - 1
                pieces += _merged((*(one for part in parts[:-1] for one in (part, *pieces_of(new))), parts[-1]))
                continue
            pieces.append(piece)
        return RomText(made, pieces)

    def translate(self, table: Any) -> RomText:
        return self._with(str.translate(self, table), lambda text: text.translate(table))

    def _cut(self, made: str, side: int, chars: str | None) -> RomText:
        """The blanks at the end ``side`` (0 or -1) go from the outer pieces."""
        pieces = list(self.pieces)
        while pieces:
            piece = pieces[side]
            form = piece.form if isinstance(piece, Piece) else piece
            form = form.rstrip(chars) if side else form.lstrip(chars)
            if form:
                pieces[side] = piece._replace(form=form) if isinstance(piece, Piece) else form
                break
            pieces.pop(side)
        return RomText(made, pieces)

    def lstrip(self, chars: str | None = None) -> RomText:
        return self._cut(str.lstrip(self, chars), 0, chars)

    def rstrip(self, chars: str | None = None) -> RomText:
        return self._cut(str.rstrip(self, chars), -1, chars)

    def strip(self, chars: str | None = None) -> RomText:
        return self.lstrip(chars).rstrip(chars)


class RomBytes(bytes):
    """The bytes of ROM texts, each piece with its address (``None`` for other bytes); the decoded text is a ``RomText``."""

    pieces: tuple[tuple[int | None, bytes], ...]

    def __new__(cls, raw: bytes, pieces: Iterable[tuple[int | None, bytes]]) -> RomBytes:
        made = bytes.__new__(cls, raw)
        made.pieces = tuple(pieces)
        return made

    def __reduce__(self) -> tuple[Any, ...]:
        return RomBytes, (bytes(self), self.pieces)

    def _first(self, length: int) -> RomBytes:
        pieces, at = [], 0
        for address, raw in self.pieces:
            if at + len(raw) > length:
                raw = raw[:length - at]
            if raw or address is not None:
                pieces.append((address, raw))
            at += len(raw)
            if at >= length:
                break
        return RomBytes(bytes.__getitem__(self, slice(None, length)), pieces)

    def split(self, sep: bytes | None = None, maxsplit: int = -1) -> list[bytes]:
        parts: list[bytes] = bytes.split(self, sep, maxsplit)
        if sep == b'\x00':
            parts[0] = self._first(len(parts[0]))
        return parts

    def __getitem__(self, place: Any) -> Any:
        if place == slice(None, -1):
            return self._first(len(self) - 1)
        return bytes.__getitem__(self, place)

    def __add__(self, other: bytes) -> RomBytes:
        pieces = other.pieces if isinstance(other, RomBytes) else ((None, bytes(other)),)
        return RomBytes(bytes.__add__(self, other), (*self.pieces, *pieces))

    def decode(self, encoding: str = 'utf-8', errors: str = 'strict') -> RomText:
        pieces: list[Any] = []
        for address, raw in self.pieces:
            words = raw.decode(encoding, errors)
            if address is None:
                pieces += [words] if words else []
            else:
                pieces.append(Piece('text', address, words))
        return RomText(bytes.decode(self, encoding, errors), pieces)


def text_bytes(address: int, raw: bytes) -> RomBytes:
    """The text at ``address`` without its end byte."""
    return RomBytes(raw, ((address, raw),))


def text_from_rom(address: int, text: str) -> RomText:
    text = str.__str__(text)
    return RomText(text, (Piece('text', int(address), text),))


def text_from_message(number: int, form: str, words: tuple[Any, ...] = (), places: tuple[str, ...] = ()) -> RomText:
    """``form`` is the wording the message took, with ``%s`` where it printed a name or a number."""
    return RomText(printed(form, words) if words else form, (Piece('message', int(number), form, words, places),))


def name_text(kind: str, number: int, name: str, typed: bool | None = None) -> RomText:
    """The name of an officer, a force, a city, an item, an area or a weapon.

    A registered officer has the name that the player typed, and the force of such a ruler has it from ``name``. ``typed`` says it when his
    profile is known: later in the game other people take the free numbers of the registered ones.
    """
    if kind not in NAMES:
        raise ValueError(f'no kind of name: {kind}')
    text = str.__str__(name)
    if typed is None:
        typed = kind == 'officer' and int(number) in REGISTERED
    return RomText(text, (Piece(kind, int(number), text, typed=typed or holds_typed(name)),))


def typed_text(words: str) -> RomText:
    """Words that no text of the game holds and no language translates: a name while it is typed, or what the system says."""
    text = str.__str__(words)
    return RomText(text, (Piece('typed', '', text, typed=True),))


def form_text(form: str) -> RomText:
    """The program's own form of a window; ``%`` fills its places and keeps the names that are put there."""
    return RomText(form, (form,))


def filled_text(form: str, words: Iterable[Any]) -> RomText:
    """``printed(form, words)`` with the names in it still names."""
    words = tuple(words)
    return RomText(printed(form, words), _printed_pieces(form, words))


def _form(text: str) -> str:
    return text if holds_typed(text) else str.__str__(text)


def numbers_text(name: str, text: str, **facts: Any) -> RomText:
    """Values that the ROM draws over the units or the map without a sentence."""
    return RomText(str.__str__(text), (Piece('numbers', name, _form(text), tuple(facts.items())),))


def panel_text(name: str, text: str, **facts: Any) -> RomText:
    """A window of values, written as text."""
    return RomText(str.__str__(text), (Piece('panel', name, _form(text), tuple(facts.items())),))


def with_facts(line: str, **facts: Any) -> RomText:
    """The line, and what it changes without saying so."""
    return RomText(str.__str__(line), (*pieces_of(line), Piece('facts', '', '', tuple(facts.items()))))


def join_texts(glue: str, texts: Iterable[str]) -> RomText:
    """``glue.join(texts)`` that keeps the pieces."""
    texts = tuple(texts)
    pieces: list[Any] = []
    for index, text in enumerate(texts):
        if index and glue:
            pieces.append(glue)
        pieces.extend(pieces_of(text))
    return RomText(glue.join(texts), pieces)


def spoken_text(name: str, words: str) -> RomText:
    """What stands in a window with the speaker's name as its title."""
    return join_texts('：', (name, words))


def turn_text(text: str) -> RomText:
    """The month and the rulers whose turns began; the names stay pieces of the line."""
    return RomText(str.__str__(text), (piece if isinstance(piece, Piece) else Piece('turn', 'banner', piece) for piece in pieces_of(text)))


def stamped(line: str, stamp: Any) -> RomText:
    """The line with its date and place."""
    return RomText(str.__str__(line), pieces_of(line), stamp)


def numbered(text: Any, kind: str) -> int:
    """The number behind a name that stands alone."""
    piece, = pieces_of(text)
    if not isinstance(piece, Piece) or piece.kind != kind:
        raise ValueError(f'{str(text)!r} is no name of kind {kind}')
    return int(piece.key)
