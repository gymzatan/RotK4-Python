"""Runtime localization for the CSV-only CLI build."""

from __future__ import annotations

import csv
import json
import os
import re
from functools import lru_cache
from typing import Any

from . import assets as _assets
from . import expansion_data as _expansion_data
from .rom_text import signed as _signed


LANG_ENV = "ROTK4_LANG"
SUPPORTED_LANGUAGES = ("chs", "cht", "ja", "en")
DEFAULT_LANGUAGE = "chs"
UI_TEXT_PATH = "texts/ui_text.csv"
SETTINGS_PATH = _assets.GAME_DIR.parent / "saves" / "settings.json"  # with the saved game, which the player takes along to a new version
LANGUAGE_NAMES = {"chs": "language.chs", "cht": "language.cht", "ja": "language.ja", "en": "language.en"}


_texts: dict[str, dict[str, str]] = {}


def set_language(language: str) -> str:
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"no texts in the language {language!r}; there are {', '.join(SUPPORTED_LANGUAGES)}")
    os.environ[LANG_ENV] = language
    return language


def get_language() -> str:
    return os.environ[LANG_ENV]


def choose_language(language: str) -> OSError | None:
    """``set_language`` for this game and every later start; what comes back is why the file could not be written."""
    set_language(language)
    fresh = SETTINGS_PATH.with_name(SETTINGS_PATH.name + ".new")
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        fresh.write_text(json.dumps({"language": language}) + "\n", encoding="utf-8")
        os.replace(fresh, SETTINGS_PATH)
    except OSError as error:
        return error
    return None


def saved_language() -> str | None:
    """The language of ``choose_language``, ``None`` before the first choice; a file that names no language raises ``ValueError``."""
    try:
        raw = SETTINGS_PATH.read_bytes()
    except FileNotFoundError:
        return None
    settings = json.loads(raw)
    if not isinstance(settings, dict) or settings.get("language") not in SUPPORTED_LANGUAGES:
        raise ValueError(f"{SETTINGS_PATH} names no language: {settings!r}")
    return settings["language"]


def _own_texts() -> dict[str, dict[str, str]]:
    """The rows of ``ui_text.csv`` by their key."""
    if not _texts:
        with (_assets.GAME_DIR / UI_TEXT_PATH).open("r", encoding="utf-8-sig", newline="") as fp:
            _texts.update((row["key"], {lang: row[lang] for lang in SUPPORTED_LANGUAGES}) for row in csv.DictReader(fp))
    return _texts


def t(key: str, **kwargs: Any) -> str:
    """A text of the program itself; a key or a language that ``ui_text.csv`` does not hold raises ``KeyError``."""
    template = _own_texts()[key][get_language()].replace("\\n", "\n")
    return template.format(**kwargs) if kwargs else template


def language_options() -> list[tuple[str, str]]:
    return [(lang, t(name)) for lang, name in LANGUAGE_NAMES.items()]


def date_label(year: int, month: int) -> str:
    lang = get_language()
    if lang == "en":
        return f"{int(month)}/{int(year)}"
    return f"{int(year)}年{int(month)}月"


def localized_name(one: Any, language: str | None = None) -> str:
    """The name of a city, a person or a force in a language, the chosen one by default."""
    return getattr(one, f"name_{language or get_language()}")


# The sentences, names and menus of the game itself are Japanese in the program.  ``rom_text`` shows them in the
# chosen language: ``game_text.csv`` and the rows ``native.*`` of ``ui_text.csv`` give the pairs, with ``%s``/``%d`` as places
# for names, numbers and other sentences.
NATIVE_KEY = "native."
_SLOT_RE = re.compile(r"%(?:\d+\$)?[-+0 ]*\d*l?([sdu])")
_PARTICLE_RE = re.compile("[\u3001\u304c\u3067\u306e\u3092]")  # 、が で の を: with places only, the frame of any sentence
_READING_RE = re.compile(r"^\s*(?:[\uff65-\uff9f]+\s+)+")  # how a name is read, above the name in the pages of the information command; ・ and blanks may stand in it
_KING_RE = re.compile(r"(?:Lord )?(?<![Tt]he )(King of the \w+)")
_WORD_RE = re.compile("[^\x00-\xff\u3000\uf8f0-\uf8f3]")  # digits, blanks and the bytes 0xA0, 0xFD..0xFF are the same in every language
_TYPED_RE = re.compile("[\U000f0000-\U0010ffff]")  # no text of the game has these letters
_ENDINGS_081E1A78 = range(0x081E1A78, 0x081E1B05)  # ありません, しますか？, しました ...: the ROM writes them behind its sentences
_native: dict[str, tuple[dict[str, str], list[tuple[int, Any, str, str]], dict[str, str | None]]] = {}
_typed_signs: dict[str, str] = {}  # the letter that stands for a name of the player while a text is translated, so that the name is no word of the game
_typed_names: dict[str, str] = {}  # the same the other way round
_shown: dict[tuple[str, str], str] = {}  # what ``rom_text`` has given for a text


def _one_line(text: str, lang: str) -> str:
    """The lines of one box as one line."""
    if lang == "ja":
        text = re.sub(r"(ます|ました|です|ません)(?:[ 　]*\n|(?=よろしいですか))", r"\1。\n", str(text))
    return (" " if lang == "en" else "").join(line.strip() for line in str(text).split("\n") if line.strip())


_WORD_SLOT, _EMPTY_SLOT = "([^\uff1a]+?)", "([^\uff1a]*?)"  # no speaker with his ： stands for a word of a sentence


def _slot_pattern(template: str) -> Any:
    pattern, at = "", 0
    for slot in _SLOT_RE.finditer(template):
        pattern += _loose(template[at:slot.start()]) + (_WORD_SLOT if slot.group(1) == "s" else r"\s*([-\d]+)")
        at = slot.end()
    return re.compile(pattern + _loose(template[at:]), re.DOTALL)


def _loose(literal: str) -> str:
    parts = [re.escape(part) for part in literal.replace("%%", "%").split()]
    ends = (r"\s*" if literal[:1].isspace() else "", r"\s*" if literal[-1:].isspace() else "")
    return ends[0] + r"\s*".join(parts) + ends[1]


def _longest_word(template: str) -> str:
    """The longest part of a format without a place and without a blank: a text without it cannot have this format."""
    return max((word for part in _SLOT_RE.sub("\n", template).split() for word in part.replace("%%", "%").split()), key=len)


@lru_cache(maxsize=None)
def _endings() -> frozenset[str]:
    """The endings of the ROM's sentences.  They are no texts: every sentence with one has a row of its own."""
    from . import csv_game_data as _csv_data
    return frozenset(row["text_ja"] for row in _csv_data.load_reference_texts().values() if int(row["address"], 0) in _ENDINGS_081E1A78)


def _native_table(lang: str) -> tuple[dict[str, str], list[tuple[int, Any, str, str]], dict[str, str | None]]:
    if lang in _native:
        return _native[lang]
    from . import csv_game_data as _csv_data
    rows = [(row["text_ja"], row[f"text_{lang}"]) for row in reversed(_csv_data.load_reference_texts().values())]
    names = [*_csv_data.read_profile_display_names().values(), *_csv_data.read_static_city_names().values()]
    rows += [(name["ja"], name[lang]) for name in names]
    lives = [(life["cht"], life["chs" if lang == "chs" else "cht"]) for life in _expansion_data.data().biographies().values()]  # there is only the Chinese
    rows = [*lives, *((row["ja"], row[lang]) for row in _expansion_data.data().sentences()), *rows]  # what the cartridge says too is translated as there
    rows += [(row["ja"], row[lang]) for key, row in _own_texts().items() if key.startswith(NATIVE_KEY)]
    pairs: dict[str, str] = {}
    for source, target in rows:  # the later ones win
        pairs.pop(source, None)
        pairs[source] = target
    exact: dict[str, str] = {}
    patterns: list[tuple[int, Any, str, str]] = []
    for source, target in pairs.items():
        source, target = source.replace("\\n", "\n").strip(), _one_line(target.replace("\\n", "\n"), lang)
        if not source or not target or source in _endings():
            continue
        if _SLOT_RE.search(source):
            own = "".join(_SLOT_RE.sub("", source).split())
            if own and not _PARTICLE_RE.fullmatch(own):
                patterns.append((len(own), _slot_pattern(source), target, _longest_word(source)))
        elif _WORD_RE.search(source):  # ``_native_lookup`` leaves the rest as it is
            exact["".join(source.split())] = target.replace("%%", "%")
    patterns.reverse()
    patterns.sort(key=lambda row: -row[0])
    for name in names:  # the records hold their names in the chosen language
        exact.setdefault("".join(name[lang].split()), name[lang])
    exact.update((sign, sign) for sign in _typed_names)
    _native[lang] = exact, patterns, {}
    return _native[lang]


@lru_cache(maxsize=None)
def _places_by_sign(lang: str) -> dict[str, list[int]]:
    """Where the formats of ``_native_table`` stand, by the first sign of their longest word."""
    places: dict[str, list[int]] = {}
    for place, row in enumerate(_native_table(lang)[1]):
        places.setdefault(row[3][0], []).append(place)
    return places


def _formats_in(value: str, lang: str) -> list[tuple[int, Any, str, str]]:
    """The formats whose longest word stands in the text, the longest format first."""
    rows, places = _native_table(lang)[1], _places_by_sign(lang)
    found = sorted(place for sign in set(value) for place in places.get(sign, ()))
    return [rows[place] for place in found if rows[place][3] in value]


def _sign_of(name: str) -> str:
    """The letter for a name that a player typed, or for words of the system about a file."""
    if name not in _typed_signs:
        sign = chr(0xF0000 + len(_typed_signs))
        _typed_signs[name], _typed_names[sign] = sign, name
        for exact, _patterns, _seen in _native.values():
            exact[sign] = sign
    return _typed_signs[name]


def _with_names(text: str) -> str:
    """The names again in the place of their letters."""
    return _TYPED_RE.sub(lambda sign: _typed_names[sign.group()], text)


def _fill_slots(target: str, words: list[str]) -> str:
    """``%s`` takes the next word of the sentence, ``%2$s`` the second one."""
    left = iter(words)

    def fill(slot: Any) -> str:
        place = re.match(r"%(\d+)\$", slot.group())
        return next(left) if place is None else words[int(place.group(1)) - 1]

    return _SLOT_RE.sub(fill, target).replace("%%", "%")


def _filled(target: str, words: tuple[str, ...], lang: str) -> str | None:
    """The sentence with its words translated.  An ending stands only in a place that the sentence of the other language leaves out."""
    parts = ["\0" if word.strip() in _endings() else _native_lookup(word, lang) for word in words]
    shown = "\0" if None in parts else _fill_slots(target, parts)
    return None if "\0" in shown else shown


def _titled(sentence: str) -> str:
    """An English sentence in which the title of a tribe's king stands like a name: ``the King of the Qiang``, and without an article when he is addressed."""
    def article(title: Any) -> str:
        first = title.start() == 0
        if first and sentence[title.end():title.end() + 1] in (",", "."):
            return title.group(1)
        return ("The " if first else "the ") + title.group(1)

    return _KING_RE.sub(article, sentence)


def _is_speaker(text: str, exact: dict[str, str]) -> bool:
    """A name before ``：``, also behind an office (``侍中 荀彧``) or the word for an envoy (``使者:荀彧``)."""
    whole = "".join(text.split())
    office = next((word for word in ("使者:", "軍師", "侍中", "将軍", "君主", "太守", "一般") if whole.startswith(word)), "")
    return whole in exact or whole[len(office):] in exact


def _native_lookup(text: str, lang: str) -> str | None:
    """The translation, or ``None`` when a part of the text is not known."""
    exact, _patterns, seen = _native_table(lang)
    value = str(text).strip()
    if value in seen:
        return seen[value]
    if not _WORD_RE.search(value):
        return value
    found = exact.get("".join(value.split()))
    if found is not None:
        seen[value] = found
        return found
    speaker, colon, words = value.partition("：")
    if colon and words.strip() and _is_speaker(speaker, exact):
        name, said = _native_lookup(speaker, lang), _native_lookup(words, lang)
        seen[value] = None if None in (name, said) else f"{name}{': ' if lang == 'en' else colon}{said}"
        return seen[value]
    for _weight, pattern, target, _word in _formats_in(value, lang):
        match = pattern.fullmatch(value)
        found = None if match is None else _filled(target, match.groups(), lang)
        if found is not None:
            seen[value] = _titled(found) if lang == "en" else found
            return seen[value]
    seen[value] = _native_pieces(value, lang)
    return seen[value]


def _native_pieces(value: str, lang: str) -> str | None:
    """Two sentences written behind each other, or a line of words with blanks between them."""
    for cut in range(len(value) - 1, 0, -1):
        head = "".join(value[:cut].split())
        found = _native_table(lang)[0].get(head)
        if found is not None and (len(head) > 1 or head in _typed_names):
            rest = _native_lookup(value[cut:], lang)
            if rest is not None:
                return found + (" " if lang == "en" or value[cut - 1:cut + 1].strip() != value[cut - 1:cut + 1] else "") + rest
    groups = [group.split() for group in re.split(" {2,}", value)]  # two blanks between the units of a line stay
    if len(groups) == 1 == len(groups[0]):
        return None
    parts = [[_native_lookup(word, lang) for word in words] for words in groups]
    return None if any(None in words for words in parts) else "  ".join(map(" ".join, parts))


def _is_page(lines: list[str], lang: str) -> bool:
    """Lines that are texts of their own (a city, an officer, a stock), not one sentence broken into lines."""
    exact, _patterns, _seen = _native_table(lang)
    speaker, colon, _words = lines[0].partition("：")
    if colon and _is_speaker(speaker, exact) or "".join("".join(lines).split()) in exact:
        return False
    if any(_native_lookup(line, lang) is None for line in lines):
        return False
    value = "\n".join(lines).strip()
    whole = [pattern.fullmatch(value) for weight, pattern, _target, _word in _formats_in(value, lang) if weight > 4]
    return all(match is None or any("\n" in part for part in match.groups()) for match in whole)  # a word for a place does not go over lines


def rom_text(text: object) -> str:
    """A sentence, name or menu line of the game in the chosen language; a page of several lines keeps its lines.

    A text that ``game_text.csv`` and ``ui_text.csv`` do not translate as a whole raises ``LookupError``.  A name that a player
    typed stays as he typed it, also when it is a word of the game or the name of somebody else; the pieces of a ``RomText`` tell it.
    """
    lang = get_language()
    if lang == "ja":
        return str.strip(str(text), "\n").replace("^", "・")  # the game's small font has this sign for the middle dot
    value = str.strip(_signed(text, _sign_of), "\n")
    if (lang, value) not in _shown:
        _shown[lang, value] = _translated(_READING_RE.sub("", value), lang)
    return _with_names(_shown[lang, value])


def _native_box(lines: list[str], lang: str) -> str | None:
    """A box with several sentences: one in every line, else the longest one first."""
    single = [_native_lookup(line, lang) for line in lines]
    if None not in single:
        return "\n".join(line[:len(line) - len(line.lstrip())] + known for line, known in zip(lines, single, strict=True))
    for end in range(len(lines) - 1, 0, -1):
        head = _native_lookup("\n".join(lines[:end]), lang)
        rest = None if head is None else _native_lookup("\n".join(lines[end:]), lang) or _native_box(lines[end:], lang)
        if rest is not None:
            return f"{head}\n{rest}"
    return None


@lru_cache(maxsize=None)
def _open_patterns(lang: str) -> list[tuple[Any, str]]:
    """The sentences of ``_native_table`` with places that may be empty."""
    return [(re.compile(pattern.pattern.replace(_WORD_SLOT, _EMPTY_SLOT), re.DOTALL), target) for _weight, pattern, target, _word in _native_table(lang)[1]]


def _native_unnamed(value: str, lang: str) -> str | None:
    """A sentence in which the ROM writes no name, because the army or the city has no ruler."""
    for pattern, target in _open_patterns(lang):
        match = pattern.fullmatch(value.strip())
        found = None if match is None else _filled(target, match.groups(), lang)
        if found is not None:
            return found
    return None


def _columns(line: str, lang: str) -> str:
    """A line of a page: every word by itself, the blanks stay; a line that is a text of its own or has a word that stands only in a sentence
    is that sentence."""
    if "".join(line.split()) in _native_table(lang)[0] or None in [_native_lookup(word, lang) for word in line.split()]:
        return line[:len(line) - len(line.lstrip())] + _native_known(line, lang)
    return re.sub(r"[^\s\u3000]+", lambda word: _native_known(word.group(), lang), line)


def _native_known(text: str, lang: str) -> str:
    found = _native_lookup(text, lang)
    if found is None:
        raise LookupError(f"no translation into {lang} of {_with_names(text)!r}; ui_text.csv needs a row native.* for it")
    return found


def _translated(value: str, lang: str) -> str:
    whole = _native_lookup(value, lang)
    lines = value.split("\n")
    if len(lines) > 1 and _is_page(lines, lang):
        return "\n".join(_columns(line, lang) for line in lines)
    if whole is None:
        whole = _native_box(lines, lang) or _native_unnamed(value, lang) or _native_known(value, lang)
    return whole


def rom_line(text: object) -> str:
    """``rom_text`` on one line, for a question before the input."""
    return _one_line(rom_text(text), get_language())


set_language(os.environ.get(LANG_ENV, DEFAULT_LANGUAGE))


__all__ = [
    "LANG_ENV", "SUPPORTED_LANGUAGES", "DEFAULT_LANGUAGE", "UI_TEXT_PATH", "SETTINGS_PATH",
    "set_language", "get_language", "choose_language", "saved_language", "t", "language_options", "date_label",
    "localized_name", "rom_text", "rom_line",
]
