"""The player's log: what the game showed and what was answered, one JSON object per line.

A record is made from the pieces of a shown line (``rom_text``). ``event_texts.csv`` and ``event_messages.csv`` say which event
a text tells and who stands in its places; ``render`` puts the line together again from the record alone, in any language.
A line whose origin is lost, a text without a row and a place that is still open raise ``ValueError``.

``dev/docs/LOGGING_REQUIREMENTS.md`` names the fields. Nothing of the game reads this module, and it only reads the game.
"""

from __future__ import annotations

import json
import re
from bisect import bisect_right
from collections.abc import Iterable, Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from ..data import csv_game_data, rom_tables
from ..data.localization import get_language, rom_line, rom_text, set_language, t
from ..data.rom_text import NAMES, Piece, RomText, filled_text, join_texts, name_text, pieces_of, typed_places, typed_text, with_typed
from . import commands, new_game

NOBODY = 0xFF
CITIES = 43
READ_IT, NOT_READ = 0x080EADD4, 0x080EAC7C  # the saved game is to be read; it could not be read
LEAVE = {0x080EAB14: False, 0x080EAB34: True}  # the player leaves and sees the title: the question, and the answer that does it
GLUE = re.compile(r"[\s\d：、,()（）/\-　…・:%x×!！?？*]*")  # what the program itself may write between two texts
WEAK = frozenset(("general", "label", "system", "name", "internal"))  # a line with another text is told by that one
OWN_KEYS = frozenset((  # the lines of the log that the game does not show, in ``ui_text.csv``
    "log.begin", "log.begin_expansion", "log.date", "log.turn", "log.battle_begins", "log.battle_ends", "log.owner", "log.founded", "log.empty",
    "log.unified", "log.left", "log.defeat", "log.nobody",
))
PANELS = {  # the event a window of values belongs to; the numbers over the units are of the battle
    **dict.fromkeys(("battle_day", "battle_attacker", "battle_defender", "battle_unit", "battle_wind", "battle_weather", "duel_life", "duel_war",
                     "duel_order", "duel_score", "duel_question", "cities_in_reach", "pits"), "battle"),
    **dict.fromkeys(("engines_left", "engine_units", "army", "army_seats", "army_stocks", "besieged_city", "war_page"), "war"),
    **dict.fromkeys(("negotiation", "terms"), "diplomacy"),
    **dict.fromkeys(("train", "conscript", "manufacture", "merchant", "city_work", "city_policy", "city_stores", "city_goods"), "works"),
    **dict.fromkeys(("reward", "alms", "gold", "treasure", "officer_page"), "officer"),
    **dict.fromkeys(("city_page", "city_window", "event_cities", "place"), "city"),
    **dict.fromkeys(("force_without_city",), "wandering"),
    **dict.fromkeys(("banner", "saved_game", "cartridge_error", "editing"), "system"),
    **dict.fromkeys(("league",), "special"),
}
HEADINGS = frozenset((  # the program's own words over the menus that the ROM shows as pictures or without a heading
    "コマンド", "軍事", "人事", "内政", "商人", "計略", "外交", "君主", "情報", "訪問", "機能", "イベント", "都市", "武将", "委任", "担当", "任命",
    "処分", "流言", "焼討", "諜報", "停戦", "選択", "評定", "地図", "助言",
))
FIELDS = {
    ("actor", "force"): "actor_force_id", ("actor", "officer"): "actor_officer_id", ("actor", "city"): "city_id",
    ("target", "force"): "target_force_id", ("target", "officer"): "target_officer_id", ("target", "city"): "target_city_id",
    ("city", "city"): "city_id", ("target_city", "city"): "target_city_id",
}


_encoded = json.JSONEncoder(ensure_ascii=False).encode


class Event(NamedTuple):
    """A row of the two tables; ``form`` is the Japanese of a text, a message has one of its own for every wording."""

    key: str
    family: str
    roles: tuple[str, ...]
    result: str
    form: str | None


@lru_cache(maxsize=1)
def _tables() -> tuple[dict[int, Event], dict[str, str], list[int], list[tuple[int, str, dict[str, str], str]]]:
    japanese = {
        number: row["text_ja"].replace("\\\\", "\0").replace("\\n", "\n").replace("\\x1B", "\x1b").replace("\0", "\\")
        for number, row in csv_game_data.load_reference_texts().items()
    }
    text_rows, message_rows = csv_game_data.load_event_rows()
    texts, forms = {}, {}
    for row in text_rows:
        key = f"text.{row['string_id']}" if row["string_id"] else ""
        form = japanese[int(row["string_id"])] if key else None
        texts[int(row["address"], 16)] = Event(key, row["family"], tuple(row["roles"].split()), row["result"], form)
        if form is not None:
            forms[key] = form
    messages = [
        (int(row["last"]), row["family"], dict(word.split("=") for word in row["roles"].split()), row["result"]) for row in message_rows
    ]
    return texts, forms, [int(row["first"]) for row in message_rows], messages


def _event(piece: Piece) -> Event:
    texts, _forms, firsts, messages = _tables()
    if piece.kind == "text":
        if piece.key not in texts:
            raise ValueError(f"event_texts.csv has no row for the text 0x{piece.key:08X}")
        return texts[piece.key]
    number = piece.key
    last, family, roles, result = messages[bisect_right(firsts, number) - 1]
    if number > last:
        raise ValueError(f"event_messages.csv has no row for the message 0x{number:04X}")
    return Event(f"message.{number}", family, tuple(roles.get(place, "-") for place in piece.places), result, None)


# ---- a line as parts -----------------------------------------------------------------------------------------------
def _parts(text: Any) -> list[Any]:
    return [part for part in map(_part, pieces_of(text)) if part is not None]


def _part(piece: Any) -> Any:
    """A sign between texts as it is; a name with its number; a text with its key, its words and, where the table has another one, its wording."""
    if not isinstance(piece, Piece):
        if not GLUE.fullmatch(piece):
            raise ValueError(f"nobody knows where {piece!r} comes from")
        return piece
    if piece.kind in NAMES:
        return {piece.kind: piece.key, "name": piece.form, **({"typed": True} if piece.typed else {})}
    if piece.kind == "facts":
        return None
    if piece.kind not in ("text", "message"):
        typed = typed_places(piece.form)
        return {"text_key": f"{piece.kind}.{piece.key}", "wording": str.__str__(piece.form), **({"typed": typed} if typed else {})}
    event = _event(piece)
    if not event.key:
        if not GLUE.fullmatch(piece.form):
            raise ValueError(f"the text 0x{piece.key:08X} has no number in game_text.csv")
        return piece.form
    roles = [role for role in event.roles if not role.startswith("^")]
    if piece.slots() or len(piece.words) != len(roles):
        raise ValueError(f"{event.key}: {len(piece.words)} words for {len(roles)} places of {piece.form!r}")
    part: dict[str, Any] = {"text_key": event.key}
    if piece.form != event.form:
        part["wording"] = piece.form
    if roles:
        part["args"] = [_argument(word, role) for word, role in zip(piece.words, roles)]
    return part


def _name(name: str) -> Any:
    """The part for a name alone."""
    piece, = pieces_of(name)
    return _part(piece)


def _argument(word: Any, role: str) -> Any:
    if not isinstance(word, str):
        return word
    parts = _parts(word)
    if not parts:
        return ""
    value = parts[0] if len(parts) == 1 else {"parts": parts}
    return {**value, "role": role} if isinstance(value, dict) and role != "-" else value


def japanese(part: Any) -> str:
    """The Japanese of a part, or of a whole record, from what stands in it; a name that a player typed is one again."""
    if not isinstance(part, dict):
        return str(part)
    speaker = japanese(part["speaker"]) + "：" if "speaker" in part else ""
    if "name" in part:
        return typed_text(part["name"]) if "typed" in part else part["name"]
    if "parts" in part:
        return speaker + join_texts("", map(japanese, part["parts"]))
    form = part["wording"] if "wording" in part else _tables()[1][part["text_key"]]
    if "typed" in part:
        form = with_typed(form, part["typed"])
    words = [japanese(word) if isinstance(word, dict) else word for word in part.get("args", ())]
    return speaker + (filled_text(form, words) if words else form)


def render(record: dict[str, Any]) -> str:
    """The text of a record in the present language."""
    key = record.get("text_key", "")
    if key in OWN_KEYS:
        return t(key, **{name: _own_word(word) for name, word in record["args"].items()})
    return _in_language(record["kind"], japanese(record))


def _in_language(kind: str, text: str) -> str:
    return rom_text(text) if kind == "panel" else rom_line(text)


def _own_word(word: Any) -> str:
    """A word in a line ``log.*``; several names stand in ``parts``."""
    if isinstance(word, dict) and "parts" in word:
        return t("list.separator").join(rom_line(japanese(part)) for part in word["parts"] if isinstance(part, dict))
    if isinstance(word, dict) and word.get("text_key") in OWN_KEYS:
        return t(word["text_key"])
    return rom_line(japanese(word))


# ---- what a line tells ---------------------------------------------------------------------------------------------
class _Told:
    """Who, whom, where and how much, collected from the pieces of one line; the first word for a field stays."""

    def __init__(self) -> None:
        self.fields: dict[str, Any] = {}
        self.amounts: dict[str, Any] = {}
        self.texts: list[Event] = []
        self.results: list[str] = []
        self.kinds: set[str] = set()

    def name(self, role: str, piece: Piece) -> None:
        if (role, piece.kind) in FIELDS:
            self.fields.setdefault(FIELDS[role, piece.kind], piece.key)

    def words(self, pieces: Iterable[Any]) -> None:
        """The pieces of the line in their order; a role with ``^`` belongs to the names that stand before its text."""
        before: list[Piece] = []
        for piece in pieces:
            if not isinstance(piece, Piece):
                continue
            self.kinds.add(piece.kind)
            if piece.kind in NAMES:
                before.append(piece)
            elif piece.kind in ("numbers", "panel", "facts"):
                for field, value in piece.words:
                    if field == "amounts":
                        self.amounts.update(value)
                    else:
                        self.fields.setdefault(field, value)
            elif piece.kind != "turn":
                event = _event(piece)
                self.texts.append(event)
                roles = [role for role in event.roles if not role.startswith("^")]
                if len(roles) < len(event.roles):
                    for name in before:
                        self.name(event.roles[0][1:], name)
                    before.clear()
                for word, role in zip(piece.words, roles):
                    self.word(word, role)

    def word(self, word: Any, role: str) -> None:
        if role.startswith("amount."):
            name, _times, hundred = role[7:].partition("*")
            self.amounts.setdefault(name, int(word) * int(hundred or 1))
            return
        for piece in _inside(word):
            if piece.kind in NAMES:
                self.name(role, piece)
            elif piece.kind in ("text", "message"):
                self.results.append(_event(piece).result)

    def main(self) -> Event | None:
        """The text that says what happened: the first one of an event, else the first one."""
        return next((event for event in self.texts if event.key and event.family not in WEAK), next((event for event in self.texts if event.key), None))


def _inside(word: Any) -> Iterator[Piece]:
    for piece in pieces_of(word) if isinstance(word, str) else ():
        if isinstance(piece, Piece):
            yield piece


def _addresses(line: Any) -> list[int]:
    return [piece.key for piece in pieces_of(line) if isinstance(piece, Piece) and piece.kind == "text"]


def _dated(kind: str, stamp: tuple[int, int, int | None, tuple[int, int, int] | None]) -> dict[str, Any]:
    year, month, _force, battle = stamp
    record: dict[str, Any] = {"kind": kind, "event_type": "", "visibility": "player", "year": year, "month": month}
    if battle is not None:
        city, day, army = battle
        record.update(turn=day, battle={"city_id": city, "side": "defender" if army < 3 else "attacker"})
    return record


def _own(kind: str, event_type: str, stamp: Any, key: str, args: dict[str, Any], **fields: Any) -> dict[str, Any]:
    """A record of the program's own words, ``log.*`` of ``ui_text.csv``."""
    record = {**_dated(kind, stamp), "event_type": event_type, **fields, "text_key": key, "args": args}
    return {**record, "text": render(record)}


def record_of(line: str, stamp: Any, asked: bool = False) -> dict[str, Any]:
    """One shown line, or the words of a question; ``stamp`` as ``commands._gba_line_stamp`` gives it."""
    pieces = [piece for piece in pieces_of(line) if piece != ""]
    told, cut = _Told(), pieces.index("：") if "：" in pieces else 0
    speaker, said = pieces[:cut], pieces[cut + 1:] if cut else pieces
    if cut:
        for piece in reversed(speaker):
            if isinstance(piece, Piece) and piece.kind in ("officer", "force"):
                told.name("actor", piece)
                break
    told.words(said)
    kind = "ask" if asked else "panel" if "panel" in told.kinds else "numbers" if "numbers" in told.kinds else "say"
    record, main = _dated(kind, stamp), told.main()
    if main is not None:
        record["event_type"] = main.family
    elif asked:  # the heading of a menu is a name
        record["event_type"] = "system" if stamp[3] is None else "battle"
    elif kind == "say":
        raise ValueError(f"the line {str.__str__(line)!r} holds no text")
    else:
        record["event_type"] = "battle" if kind == "numbers" else PANELS[next(str(piece.key) for piece in said if isinstance(piece, Piece) and piece.kind == "panel")]
    if stamp[2] is not None and stamp[3] is None:
        told.fields.setdefault("actor_force_id", stamp[2])
    elif stamp[3] is not None:
        told.fields.setdefault("city_id", stamp[3][0])
    record.update(told.fields)
    if told.amounts:
        record["amounts"] = told.amounts
    result = main.result if main is not None and main.result else next(filter(None, (*(event.result for event in told.texts), *told.results)), "")
    if result:
        record["result"] = result
    if cut:
        parts = [_part(piece) for piece in speaker]
        record["speaker"] = parts[0] if len(parts) == 1 else {"parts": parts}
    parts = _parts(RomText("", said))
    if len(parts) == 1 and "text_key" in parts[0]:
        record.update(parts[0])
    else:
        if main is not None:
            record["text_key"] = main.key
        record["parts"] = parts
    text = japanese(record)
    if text != str.__str__(line):
        raise ValueError(f"{str.__str__(line)!r} comes back as {text!r}")
    record["text"] = _in_language(kind, text)
    return record


def _turns(line: str, stamp: Any) -> list[dict[str, Any]]:
    """The banner ``0x0806D138``: one record for every ruler whose turn began."""
    records = []
    for piece in pieces_of(line):
        if isinstance(piece, Piece) and piece.kind == "officer":
            args = {"year": stamp[0], "month": stamp[1], "ruler": _part(piece)}
            records.append(_own("turn", "calendar", (*stamp[:2], None, None), "log.turn", args, actor_officer_id=piece.key))
        elif isinstance(piece, Piece) and piece.kind == "facts":
            records[-1].update(piece.words)
    return records


# ---- the lines of a stop, and its question -------------------------------------------------------------------------
def shown_lines(state: Any, detail: dict[str, Any]) -> list[str]:
    """What the native boxes said since the last question, each sentence once, in the order of the screen."""
    lines = [*(detail.get("cli_lines_08062ea0") or ()), *commands._gba_take_month_lines(state), *(detail.get("cli_0809d490") or ())]
    boxes = [str(line) for line in detail.get("cli_lines_080b1540") or ()]
    for key in ("cli_080b1540", "cli_08091250", "cli_080a5fe8"):
        if detail.get(key) and str(detail[key]) not in boxes:
            boxes.append(str(detail[key]))
    return [*lines, *boxes]


class Question(NamedTuple):
    """What a stop asks: ``before`` stands on the screen beside it; ``rows`` are the (answer, text) pairs of a list or a menu,
    ``closed`` the answers among them that the screen shows without their being open to choice.

    ``way`` says how it is answered: ``row``, ``rows`` (several, marked), ``yes_no``, ``amount`` or ``cell`` (of the map ``field``).
    """

    way: str
    text: str
    title: str = ""
    rows: tuple[tuple[Any, str], ...] = ()
    closed: tuple[Any, ...] = ()
    before: tuple[str, ...] = ()
    low: int | None = None
    high: int | None = None
    field: tuple[str, ...] = ()


def _answered(question: Question, answer: Any) -> Any:
    """The answer in the words of the screen; ``None`` is the way back."""
    if question.way == "yes_no":
        return bool(answer)
    names = dict(question.rows)
    if question.way == "rows":
        marked = (answer,) if isinstance(answer, int) else tuple(answer)
        return [rom_line(names[row]) for row in marked] if 0xFFFF not in marked else None
    if question.way == "amount":
        return answer if answer != 0xFFFF else None
    if answer in names:
        return rom_line(names[answer])
    if question.way == "cell" and answer < 0xFFFE:
        return [answer % 20, answer // 20]
    if answer not in (0xFF, 0xFFFF, 1):  # 1 closes the pages 0x080010CC
        raise ValueError(f"{question.text!r} has no row {answer!r}")
    return None


def question_record(question: Question, answer: Any, stamp: Any) -> dict[str, Any]:
    if set(question.closed) - dict(question.rows).keys():
        raise ValueError(f"{question.text!r} has no rows {question.closed!r} to close")
    if isinstance(question.text, RomText):
        record = record_of(question.text, stamp, asked=True)
        text = record.pop("text")
    else:
        if question.text not in HEADINGS:
            raise ValueError(f"nobody knows where {question.text!r} comes from")
        record, text = _dated("ask", stamp), rom_line(question.text)
        record["event_type"] = "system" if stamp[3] is None else "battle"
    if question.title:
        record["title"] = rom_line(question.title)
    record["text"] = text
    if question.rows:
        record["rows"] = [rom_line(name) for _row, name in question.rows]
    if question.closed:
        record["closed"] = [rom_line(name) for row, name in question.rows if row in question.closed]
    if question.low is not None:
        record.update(low=question.low, high=question.high)
    if question.field:
        record["map"] = list(question.field)
    return {**record, "answer": _answered(question, answer)}


# ---- the file ------------------------------------------------------------------------------------------------------
class PlayLog:
    """The player's file. It is written as the game goes on; a game that is put away and goes on later goes on in its file, whose place
    ``path`` has to be named again: what is put away holds no folder of the machine."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.size = self.path.stat().st_size if self.path.is_file() else 0  # another game stands in the file already
        self.date: tuple[int, int] | None = None
        self.battle: tuple[int, int, int | None, Any] | None = None
        self.owners: tuple[list[int], dict[int, int]] | None = None  # who holds each city, and who rules each force
        self.months: list[tuple[tuple[int, int], dict[str, Any] | None, list[dict[str, Any]]]] = []  # begun, and not yet written
        self.unified = self.left = False
        self.opening = True  # the next thing it hears is the first one of a game
        self.begun = False
        self._file: Any = None

    def __getstate__(self) -> dict[str, Any]:
        self.close()
        return {**self.__dict__, "path": None, "_file": None}

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None

    def _write(self, records: Iterable[dict[str, Any]]) -> None:
        data = "".join(_encoded(record) + "\n" for record in records).encode("utf-8")
        if not data:
            return
        if self._file is None:
            self._file = self.path.open("r+b" if self.path.is_file() else "w+b")
            if self._file.seek(0, 2) < self.size:
                raise ValueError(f"{self.path.name} is shorter than the log of the game that goes on")
            self._file.truncate(self.size)  # what came after the moment at which the game was put away
            self._file.seek(self.size)
        self._file.write(data)
        self._file.flush()
        self.size += len(data)

    def _begin(self, state: Any, stamp: Any) -> dict[str, Any]:
        """A game begins or goes on from the cartridge: the scenario, who plays, the mode and the level."""
        flags = state.runtime_flags_02013500
        words = [new_game.scenario_title(state), *(
            commands._gba_ruler_text(address) for address in (0x080F0BB0 if flags & 0x10 else 0x080F0BB8, 0x080EACAC if flags & 0x600000 else 0x080EACB4))]
        rulers: list[Any] = []
        for force in range(25):
            if commands._gba_human_byte_0201351d(state, force):
                rulers += [*(["、"] if rulers else []), _name(commands._gba_force_name_08061ccc(state, force))]
        if not rulers:
            rulers = [{"text_key": "log.nobody"}]
        scenario, mode, level = ({"wording": str.__str__(word)} for word in words)
        self.date = self.battle = self.owners = None
        self.opening = self.unified = self.left = False
        self.begun = True
        return _own(
            "begin", "calendar", (*stamp[:2], None, None), "log.begin_expansion" if state.expansion else "log.begin",
            {"scenario": scenario, "rulers": rulers[0] if len(rulers) == 1 else {"parts": rulers}, "mode": mode, "level": level},
        )

    def month_begins(self, state: Any) -> None:
        """``0x08062F34`` draws the date. What the map shows otherwise by now belongs to the month that is over; lines that were kept before
        may not have been heard yet, so that the month waits for them."""
        year, month = commands._gba_line_stamp(state)[:2]
        begin = self._begin(state, (year, month)) if self.opening else None
        before = (year, month - 1) if month > 1 else (year - 1, 12)
        self.months.append(((year, month), begin, self._owners(state, before)))

    def _months(self, until: tuple[int, int] | None = None) -> Iterator[dict[str, Any]]:
        """The months that have begun, up to the one in which the next line was said."""
        while self.months and (until is None or self.months[0][0] <= until):
            date, begin, owners = self.months.pop(0)
            if begin is not None:
                yield begin
            if owners:
                yield from self._moment((owners[0]["year"], owners[0]["month"], None, None))
                yield from owners
            yield from self._moment((*date, None, None))

    def hear(self, state: Any, lines: Iterable[str]) -> None:
        """Lines the game has shown, and whose city is marked otherwise since the last look at the map."""
        self._write(self._heard(state, lines))

    def _heard(self, state: Any, lines: Iterable[str], asked: bool = False) -> list[dict[str, Any]]:
        """The records of lines; ``asked``: a question follows."""
        records: list[dict[str, Any]] = []
        lines = [(line, line.stamp or commands._gba_line_stamp(state)) for line in lines if line]
        if self.begun and any(NOT_READ in _addresses(line) for line, _stamp in lines):
            self.opening = False
        if self.opening and (lines or asked):
            records.append(self._begin(state, lines[0][1] if lines else commands._gba_line_stamp(state)))
        for line, stamp in lines:
            records += self._months(stamp[:2])
            records += self._moment(stamp)
            if any(isinstance(piece, Piece) and piece.kind == "turn" for piece in pieces_of(line)):
                records += _turns(line, stamp)
            else:
                record = record_of(line, stamp)
                self.unified = self.unified or record.get("result") == "unified"
                records.append(record)
        records += self._months()
        now = commands._gba_line_stamp(state)
        looked = asked and self.owners is not None  # with the lines of this stop, which are heard before its question
        if not (self.opening or looked) and (owners := self._owners(state, now[:2])):  # a game that has not begun here has no change yet
            records += [*self._moment(now), *owners]
        return records

    def ask(self, state: Any, question: Question, answer: Any) -> None:
        """A question of the game and its answer; call it before the game goes on."""
        records, stamp = self._heard(state, question.before, asked=True), commands._gba_line_stamp(state)
        self._write([*records, *self._moment(stamp), question_record(question, answer, stamp)])
        for address in _addresses(question.text):
            if address == READ_IT:
                self.opening = bool(answer)
            elif address in LEAVE:
                self.left = bool(answer) == LEAVE[address]

    def end(self, state: Any) -> None:
        """The game is over (``0x0807F47E``): one ruler has united the country, the player leaves, or nobody is left to play."""
        key = "log.unified" if self.unified else "log.left" if self.left else "log.defeat"
        self._write([_own("end", "force", (*commands._gba_line_stamp(state)[:2], None, None), key, {}, result=key.partition(".")[2])])
        self.opening = True
        self.close()

    def _moment(self, stamp: Any) -> Iterator[dict[str, Any]]:
        """A new month, and a battle that begins or ends, in front of what is told then."""
        at, place = tuple(stamp[:2]), None if stamp[3] is None else stamp[3][0]
        if self.battle is not None and (place != self.battle[3][0] or at != self.date):
            yield self._fight("log.battle_ends", self.battle)
            self.battle = None
        if at != self.date:
            self.date = at
            yield _own("date", "calendar", (*at, None, None), "log.date", {"year": at[0], "month": at[1]})
        if place is not None:
            if self.battle is None:
                yield self._fight("log.battle_begins", stamp)
            self.battle = stamp

    @staticmethod
    def _fight(key: str, stamp: Any) -> dict[str, Any]:
        city = stamp[3][0]
        name = {"city": city, "name": str.__str__(commands._gba_city_name_shift_jis_080aa960(city))}
        return _own("battle", "battle", stamp, key, {"city": name}, city_id=city)

    def _owners(self, state: Any, date: tuple[int, int]) -> list[dict[str, Any]]:
        """The cities that have changed hands since the last look, in the month ``date``."""
        owners = {city.id: city.gba_runtime_raw_record[0x18] for city in state.cities}  # 0x080A8960
        now = [owners[city] for city in range(CITIES)]
        rulers = {force: commands.gba_force_valid_word_080609b0(state, force) for force in set(now) - {NOBODY}}
        before, self.owners = self.owners, (now, rulers)
        if before is None or before[0] == now:
            return []
        stamp, records = (*date, None, None), []
        names = {**before[1], **rulers}  # a force that is gone keeps the ruler it had
        for city, (old, new) in enumerate(zip(before[0], now)):
            if old == new:
                continue
            args: dict[str, Any] = {"city": {"city": city, "name": str.__str__(commands._gba_city_name_shift_jis_080aa960(city))}}
            fields: dict[str, Any] = {"city_id": city}
            for name, field, force in (("old", "target_force_id", old), ("new", "actor_force_id", new)):
                if force != NOBODY:
                    args[name] = _name(name_text("force", force, commands._gba_officer_cli_name_08008034(state, names[force])))
                    fields[field] = force
            key = "log.founded" if old == NOBODY else "log.empty" if new == NOBODY else "log.owner"
            records.append(_own("owner", "city", stamp, key, args, **fields))
        return records


def read_records(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8", newline="\n") as handle:
        return [json.loads(line) for line in handle]


def report(records: Iterable[dict[str, Any]]) -> str:
    """The log to read: a heading for every game and every month, then what was shown, asked and answered."""
    lines: list[str] = []
    for record in records:
        text = record["text"].replace("\n", " / ")
        if record["kind"] in ("begin", "date"):
            lines += [*([""] if lines and lines[-1] else []), f"{'#' if record['kind'] == 'begin' else '##'} {text}", ""]
        elif record["kind"] == "ask":
            answer = record["answer"]
            if isinstance(answer, bool):
                answer = t("log.yes" if answer else "log.no")
            shown = t("log.back") if answer is None else "、".join(map(str, answer)) if isinstance(answer, list) else str(answer)
            lines.append(f"- [{t('log.asked')}] {text} → {shown}")
        else:
            lines.append(f"- {text}")
    return "\n".join(lines) + "\n"


__all__ = [
    "PlayLog", "Question", "japanese", "question_record", "read_records", "record_of", "render", "report", "shown_lines",
]
