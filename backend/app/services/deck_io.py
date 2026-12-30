"""Import and export of decks in the project's JSON format.

Used for personal decks — a learner's own import, and export of any deck.
The shared library does not use it: it is synced from KanjiBase. The format::

    [
      {
        "kanji": "一",
        "kunyomi": "ひと・つ, ひと～",
        "onyomi": "イチ",
        "imi": "jedna",
        "vocab": [{"tango": "一<いち>", "imi": "jedna"}]
      },
      {"kanji": "", "vocab": [{"tango": "あっさり", "imi": "lehce"}]}
    ]

An entry whose ``kanji`` is empty (or ``かな``, as KanjiBase names its block
of kana words) is the deck's **kana section**: the words written without
kanji. At most one per deck.

Optional, everywhere: a word's ``meanings`` per language (``{"cs": ..., "en":
...}``) beside its ``imi``, its ``labels`` (tags), and a ``lesson``. A kanji's
``lesson`` names the lesson that teaches it; the words without kanji name
theirs one by one. Lessons are made in the order they first appear. The deck
editor and the import page send the lessons themselves too (``lessons``), and
then an entry's ``lesson`` is one of their keys rather than a name.

Because the original ``tango`` markup is stored verbatim, export is lossless:
importing an exported deck reproduces the same rows.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import unicodedata

from app.models.deck import Deck
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.kana import contains_kanji

#: How the kana section is named inside a parsed deck. KanjiBase's kana block
#: is exported under this name too, so its documents import as they are.
KANA_SECTION = "かな"


class DeckDocumentError(ValueError):
    """The JSON is not a deck this app can import."""


@dataclass
class ParsedVocab:
    tango_raw: str
    surface: str
    reading: str
    imi: str
    segments: list[dict[str, Any]]
    # --- a word copied from the library (KanjiBase) at import ---
    kb_entity_id: str | None = None
    meanings: dict[str, str] = field(default_factory=dict)
    labels: list[str] = field(default_factory=list)
    #: The word's row id, when a document from the deck editor names it: the
    #: edit then updates that row in place. Imports ignore it.
    id: str | None = None
    #: The word's lesson (a reference into ``ParsedDeck.lessons``). Only the
    #: words without kanji keep one; a kanji's words are in its lesson.
    lesson: str | None = None
    #: Notes per language, as ``VocabItem.notes``: the fields of an Anki card
    #: no other part of the word took. The deck editor leaves them as they are.
    notes: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    #: Its furigana was split over the kanji by a guess (``furigana_split``).
    furigana_auto: bool = False


@dataclass
class ParsedKanji:
    character: str
    kunyomi: list[str] = field(default_factory=list)
    onyomi: list[str] = field(default_factory=list)
    vocab: list[ParsedVocab] = field(default_factory=list)
    #: The kanji's meaning, when the document gives one: per language, or as
    #: one ``imi`` in the library's primary language.
    meanings: dict[str, str] = field(default_factory=dict)
    imi: str = ""
    #: The kana section: words written without kanji. ``character`` is then
    #: ``KANA_SECTION``, which is never stored as a kanji.
    kana: bool = False
    #: The importer chose KanjiBase's readings / meaning for this kanji over
    #: the document's: the deck then keeps none of its own, and follows the
    #: library (``library_match``).
    library_readings: bool = False
    library_meaning: bool = False
    #: The lesson that teaches the kanji (a reference into ``ParsedDeck.lessons``).
    lesson: str | None = None


@dataclass
class ParsedLesson:
    #: How the document refers to it: its name in a file; from the editors, its
    #: key (an existing lesson's, or one the page made up for a new lesson).
    ref: str
    name: str


@dataclass
class ParsedDeck:
    slug: str
    title: str
    entries: list[ParsedKanji]
    #: In order. Empty for a deck in one piece.
    lessons: list[ParsedLesson] = field(default_factory=list)

    @property
    def vocab_count(self) -> int:
        return sum(len(entry.vocab) for entry in self.entries)


def _split_readings(value: Any) -> list[str]:
    """Readings are stored as a comma-separated string in the JSON."""
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


def _meanings(value: Any) -> dict[str, str]:
    """A ``{"cs": ..., "en": ...}`` object, keeping only non-empty strings."""
    if not isinstance(value, dict):
        return {}
    return {str(key): str(text).strip() for key, text in value.items() if str(text or "").strip()}


#: A word's tags: at most this many, each at most this long.
MAX_LABELS = 20
MAX_LABEL_LENGTH = 40


def clean_labels(value: Any) -> list[str]:
    """A word's tags, from a list or a comma-separated string.

    Trimmed, empty ones dropped, each kept once in the order given. Any text is
    a tag; KanjiBase's word labels (``godan``, ``meishi``…) are tags like any
    other.
    """
    if value is None:
        return []
    items = value if isinstance(value, list) else str(value).split(",")
    tags: dict[str, None] = {}
    for item in items:
        tag = " ".join(str(item).split())[:MAX_LABEL_LENGTH]
        if tag:
            tags.setdefault(tag, None)
    return list(tags)[:MAX_LABELS]


#: Lessons one deck may have, and how long a lesson's name may be.
MAX_LESSONS = 200
MAX_LESSON_NAME = 128


def _lesson_name(value: Any) -> str:
    """A lesson's name: any text (or number), trimmed, inner space single."""
    if value is None or isinstance(value, (dict, list, bool)):
        return ""
    return " ".join(str(value).split())[:MAX_LESSON_NAME]


class _Lessons:
    """The lessons a document refers to, collected while it is read.

    Given the lessons (from the editors), references are their keys and an
    unknown one is an error. Without them (a file), references are names, and
    each new name makes the next lesson.
    """

    def __init__(self, given: Any) -> None:
        self.lessons: list[ParsedLesson] = []
        self.fixed = given is not None
        if given is None:
            return
        if not isinstance(given, list):
            raise DeckDocumentError("'lessons' must be a list.")
        for item in given:
            key = str(item.get("key") or "").strip()[:64] if isinstance(item, dict) else ""
            name = _lesson_name(item.get("name")) if isinstance(item, dict) else ""
            if not key or not name:
                raise DeckDocumentError("Every lesson needs a name.")
            if any(lesson.ref == key for lesson in self.lessons):
                raise DeckDocumentError("A lesson is listed twice.")
            self.lessons.append(ParsedLesson(ref=key, name=name))
        self._check_count()

    def ref(self, value: Any) -> str | None:
        if self.fixed:
            key = "" if value is None else str(value).strip()
            if not key:
                return None
            if not any(lesson.ref == key for lesson in self.lessons):
                raise DeckDocumentError("An entry names a lesson that is not in the deck.")
            return key
        name = _lesson_name(value)
        if not name:
            return None
        if not any(lesson.ref == name for lesson in self.lessons):
            self.lessons.append(ParsedLesson(ref=name, name=name))
            self._check_count()
        return name

    def _check_count(self) -> None:
        if len(self.lessons) > MAX_LESSONS:
            raise DeckDocumentError(f"A deck can have at most {MAX_LESSONS} lessons.")


def _join_readings(values: list[str]) -> str:
    return ", ".join(values)


def title_from_slug(slug: str) -> str:
    return slug.replace("_", " ")


# --------------------------------------------------------------------------
# Import
# --------------------------------------------------------------------------
def parse_deck_document(
    raw: Any, *, slug: str, title: str | None = None, lessons: Any = None
) -> ParsedDeck:
    """Validate and normalise a deck document.

    ``lessons`` is the editors' list of ``{key, name}``; without it, entries
    name their lessons and the lessons are made from those names.
    """
    if not isinstance(raw, list):
        raise DeckDocumentError("A deck must be a JSON array of kanji entries.")
    if not raw:
        raise DeckDocumentError("The deck is empty.")

    entries: list[ParsedKanji] = []
    seen: set[str] = set()
    known_lessons = _Lessons(lessons)

    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise DeckDocumentError(f"Entry {index} is not an object.")
        character = str(item.get("kanji") or "").strip()
        kana = character in ("", KANA_SECTION)
        if kana:
            character = KANA_SECTION
        elif not is_kanji_character(character):
            raise DeckDocumentError(
                f"Entry {index}: '{character}' is not a kanji. Leave 'kanji' empty for words "
                "written without kanji."
            )
        if character in seen:
            raise DeckDocumentError(
                "There is more than one section of words without kanji."
                if kana
                else f"Kanji '{character}' appears more than once."
            )
        seen.add(character)

        vocab: list[ParsedVocab] = []
        for raw_vocab in item.get("vocab", []) or []:
            if not isinstance(raw_vocab, dict):
                raise DeckDocumentError(f"A vocab entry of '{character}' is not an object.")
            tango = str(raw_vocab.get("tango", "")).strip()
            imi = str(raw_vocab.get("imi", "")).strip()
            # Optional tags: ``labels`` (as KanjiBase calls them) or ``tags``.
            labels = clean_labels(raw_vocab.get("labels", raw_vocab.get("tags")))
            # Optional meanings per language; ``imi`` falls back to one of them.
            word_meanings = _meanings(raw_vocab.get("meanings"))
            imi = imi or next(iter(word_meanings.values()), "")
            if not tango or not imi:
                continue  # incomplete rows are dropped rather than failing the import
            segments = parse_tango(tango)
            if kana and contains_kanji(surface_of(segments)):
                raise DeckDocumentError(
                    f"'{surface_of(segments)}' is written with kanji, so it belongs under one of "
                    "them, not among the words without kanji."
                )
            vocab.append(
                ParsedVocab(
                    tango_raw=tango,
                    surface=surface_of(segments),
                    reading=reading_of(segments),
                    imi=imi,
                    segments=[segment.model_dump() for segment in segments],
                    labels=labels,
                    meanings=word_meanings,
                    id=str(raw_vocab["id"]) if raw_vocab.get("id") else None,
                    # A kanji's words are in its lesson; a word without kanji names its own.
                    lesson=known_lessons.ref(raw_vocab.get("lesson")) if kana else None,
                )
            )

        entries.append(
            ParsedKanji(
                character=character,
                kunyomi=[] if kana else _split_readings(item.get("kunyomi")),
                onyomi=[] if kana else _split_readings(item.get("onyomi")),
                vocab=vocab,
                kana=kana,
                meanings={} if kana else _meanings(item.get("meanings")),
                imi="" if kana else str(item.get("imi") or "").strip(),
                lesson=None if kana else known_lessons.ref(item.get("lesson")),
            )
        )

    # A lesson nothing is in yet is kept: the editors may add one before filling it.
    parsed = ParsedDeck(
        slug=slug,
        title=title or title_from_slug(slug),
        entries=entries,
        lessons=known_lessons.lessons,
    )
    if parsed.vocab_count == 0:
        raise DeckDocumentError("The deck contains no usable vocabulary.")
    return parsed


def parsed_to_document(parsed: ParsedDeck, *, language: str) -> list[dict[str, Any]]:
    """A parsed deck as a clean document, for the import page to edit.

    The same format the import takes, with every field in one shape: readings
    as lists, the kanji's meaning in ``language`` as ``imi`` (``meanings`` kept
    when the file gave them per language), the kana section as ``""``, and only
    the words that will actually be imported.
    """
    document: list[dict[str, Any]] = []
    for entry in parsed.entries:
        vocab = [
            {
                "tango": item.tango_raw,
                "imi": item.imi,
                "labels": list(item.labels),
                **({"meanings": dict(item.meanings)} if item.meanings else {}),
                **({"lesson": item.lesson} if item.lesson else {}),
            }
            for item in entry.vocab
        ]
        if entry.kana:
            document.append({"kanji": "", "vocab": vocab})
            continue
        imi = entry.meanings.get(language) or entry.imi or next(iter(entry.meanings.values()), "")
        document.append(
            {
                "kanji": entry.character,
                "onyomi": list(entry.onyomi),
                "kunyomi": list(entry.kunyomi),
                "imi": imi,
                **({"meanings": dict(entry.meanings)} if entry.meanings else {}),
                **({"lesson": entry.lesson} if entry.lesson else {}),
                "vocab": vocab,
            }
        )
    return document


def parsed_lessons(parsed: ParsedDeck) -> list[dict[str, str]]:
    """A parsed deck's lessons as ``{key, name}``, the key being how its
    document refers to the lesson (in a file, the lesson's name)."""
    return [{"key": lesson.ref, "name": lesson.name} for lesson in parsed.lessons]


def is_kanji_character(value: str) -> bool:
    """One character that can be a deck's kanji: an ideograph, not kana or Latin.

    Wider than ``kana.is_kanji``, whose ranges miss rarer kanji (𠮟): a file may
    teach any of them.
    """
    if len(value) != 1:
        return False
    code = ord(value)
    if 0x3040 <= code <= 0x30FF or 0x31F0 <= code <= 0x31FF or 0xFF66 <= code <= 0xFF9F:
        return False  # kana
    return unicodedata.category(value) == "Lo"


def deck_to_document(deck: Deck) -> list[dict[str, Any]]:
    """Serialise a deck back into the on-disk JSON format.

    The kana section is written with an empty ``kanji``. Lessons are written
    by name, so importing the file makes the same lessons.
    """
    names = {lesson.key: lesson.name for lesson in deck.lessons}

    def lesson(key: str | None) -> dict[str, str]:
        return {"lesson": names[key]} if key in names else {}

    return [
        {
            "kanji": "" if entry.kana else entry.kanji,
            "kunyomi": _join_readings(entry.kunyomi),
            "onyomi": _join_readings(entry.onyomi),
            **({"meanings": dict(entry.meanings)} if entry.meanings else {}),
            **({} if entry.kana else lesson(entry.lesson)),
            "vocab": [
                {
                    "tango": item.tango_raw,
                    "imi": item.imi,
                    **({"meanings": dict(item.meanings)} if item.meanings else {}),
                    **({"labels": list(item.labels)} if item.labels else {}),
                    **(lesson(entry.lesson_of(item)) if entry.kana else {}),
                }
                for item in entry.vocab
            ],
        }
        for entry in deck.entries
    ]


def deck_to_json(deck: Deck, *, indent: int | None = 2) -> str:
    return json.dumps(deck_to_document(deck), ensure_ascii=False, indent=indent)
