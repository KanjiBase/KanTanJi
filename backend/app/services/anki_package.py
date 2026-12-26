"""Reading an Anki export: its decks, notes and the reviews of their cards.

An ``.apkg`` (some decks) and a ``.colpkg`` (the whole collection) are both a
ZIP with one SQLite database and the media. Which database depends on the
version: ``collection.anki21b`` is compressed with Zstandard and has its note
types in tables; the older two keep them as JSON. A newer file also carries an
older database that only says to update Anki, so the newest is the one to read.

The file is somebody's upload. It is read as data only: nothing in it runs,
the media stay packed, and what it unpacks to is counted while unpacking.
"""

from __future__ import annotations

import html
import json
import re
import sqlite3
import tempfile
import time
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser
from itertools import islice
from pathlib import Path
from typing import BinaryIO

import zstandard
from anki.notetypes_pb2 import Notetype

#: Newest first.
_DATABASES = ("collection.anki21b", "collection.anki21", "collection.anki2")
#: Separates a deck's name from its parent's (the older format), and a note's fields.
_UNIT = "\x1f"
_CHUNK = 1 << 20

#: Kinds of review that are an answer: learning, review, relearning, and in a
#: filtered deck. The rest are changes of a date by hand.
_ANSWERED = (0, 1, 2, 3)
_REFERENCE = re.compile(r"\{\{([^{}]+)\}\}")
_SOUND = re.compile(r"\[(?:sound|anki):[^\]\[]{0,512}\]")

# What a file made to keep the server busy could have any amount of. Far more
# than people do: the word is at the beginning of a field, and a line of it.
_FIELD_LENGTH = 100_000
_LINES = 50
_LINE_LENGTH = 200
_MOST_NOTES = 200_000
_MOST_CARDS = 500_000
_MOST_REVIEWS = 1_000_000
#: One value in the database: all note types together, in the older format.
_VALUE_LENGTH = 50 * 1024 * 1024
#: Seconds for all of its queries.
_READING_TIME = 30


class AnkiPackageError(ValueError):
    """Not an Anki export this can read."""


@dataclass(slots=True)
class Review:
    #: When, in milliseconds: also its id, the same in every export.
    id: int
    #: 1 again, 2 hard, 3 good, 4 easy.
    ease: int


@dataclass
class NoteType:
    id: int
    name: str
    fields: list[str]
    #: The fields on the front of each kind of card.
    fronts: list[set[str]]


@dataclass
class Note:
    id: int
    guid: str
    type: NoteType
    #: The text of each field, without its HTML.
    fields: dict[str, "Text"]


@dataclass
class Card:
    note: Note
    #: Which of the note's cards.
    place: int
    deck: str
    #: The fields on its front.
    front: set[str]
    reviews: list[Review] = field(default_factory=list)


@dataclass(frozen=True)
class Text:
    """What a field shows, line by line."""

    lines: tuple[str, ...] = ()
    #: With the readings of its ``<ruby>`` in the app's markup, ``食<た>べる``.
    marked: str = ""

    @property
    def flat(self) -> str:
        return " ".join(self.lines)


def read_package(file: BinaryIO, *, max_unpacked: int) -> list[Card]:
    """Every card in an export; ``AnkiPackageError`` when it is none."""
    try:
        with zipfile.ZipFile(file) as archive, tempfile.TemporaryDirectory(prefix="kantanji-anki-") as folder:
            path = Path(folder) / "collection.sqlite"
            _unpack(archive, path, max_unpacked)
            connection = sqlite3.connect(path)
            try:
                return _cards(connection)
            finally:
                connection.close()
    except (zipfile.BadZipFile, zstandard.ZstdError, NotImplementedError, RuntimeError) as exc:
        raise AnkiPackageError("That is not an Anki export (.apkg or .colpkg).") from exc
    except (sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        if isinstance(exc, AnkiPackageError):
            raise
        raise AnkiPackageError("The collection in that file could not be read.") from exc


def _unpack(archive: zipfile.ZipFile, path: Path, limit: int) -> None:
    names = set(archive.namelist())
    name = next((one for one in _DATABASES if one in names), None)
    if name is None:
        raise AnkiPackageError("That is not an Anki export (.apkg or .colpkg).")
    with archive.open(name) as packed, path.open("wb") as out:
        source = zstandard.ZstdDecompressor().stream_reader(packed) if name.endswith("b") else packed
        written = 0
        while chunk := source.read(_CHUNK):
            written += len(chunk)
            if written > limit:
                raise AnkiPackageError("That collection is too large.")
            out.write(chunk)


def _cards(db: sqlite3.Connection) -> list[Card]:
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, _VALUE_LENGTH)
    deadline = time.monotonic() + _READING_TIME
    db.set_progress_handler(lambda: time.monotonic() > deadline, 100_000)
    db.execute("PRAGMA trusted_schema = OFF")
    db.execute("PRAGMA query_only = ON")
    # Anki's order of names, which its indexes ask for.
    db.create_collation("unicase", lambda a, b: (a.casefold() > b.casefold()) - (a.casefold() < b.casefold()))
    tables = _plain_tables(db)
    if not {"col", "notes", "cards", "revlog"} <= tables:
        raise AnkiPackageError("The collection in that file could not be read.")
    types, decks = (_from_tables if "notetypes" in tables else _from_json)(db)

    notes: dict[int, Note] = {}
    for note_id, guid, type_id, fields in _at_most(
        _MOST_NOTES, db.execute("SELECT id, guid, mid, flds FROM notes")
    ):
        kind = types.get(type_id)
        if kind is not None:
            notes[note_id] = Note(
                id=note_id, guid=str(guid), type=kind,
                fields={name: text_of(raw) for name, raw in zip(kind.fields, str(fields).split(_UNIT))},
            )

    cards: dict[int, Card] = {}
    # A card in a filtered deck remembers the one it is from.
    for card_id, note_id, deck_id, home_id, place in _at_most(
        _MOST_CARDS, db.execute("SELECT id, nid, did, odid, ord FROM cards ORDER BY id")
    ):
        note = notes.get(note_id)
        if note is None:
            continue
        fronts = note.type.fronts
        # A cloze note has one template for all its cards.
        front = fronts[place] if place < len(fronts) else fronts[0] if fronts else set()
        cards[card_id] = Card(note=note, place=place, deck=decks.get(home_id or deck_id, "Default"), front=front)
    for review_id, card_id, ease, kind in _at_most(
        _MOST_REVIEWS, db.execute("SELECT id, cid, ease, type FROM revlog ORDER BY id")
    ):
        if card_id in cards and kind in _ANSWERED and 1 <= ease <= 4:
            cards[card_id].reviews.append(Review(id=review_id, ease=ease))
    return list(cards.values())


def _plain_tables(db: sqlite3.Connection) -> set[str]:
    """The names of its tables, when it has only what Anki makes: a view, a
    virtual table or a computed column would run whatever the file says."""
    names = set()
    for kind, name, sql in _at_most(1000, db.execute("SELECT type, name, sql FROM sqlite_master")):
        if kind in ("view", "trigger") or re.match(r"\s*CREATE\s+VIRTUAL", sql or "", re.IGNORECASE):
            raise AnkiPackageError("The collection in that file could not be read.")
        if kind == "table":
            names.add(name)
    for name in names:
        if any(hidden for *_, hidden in db.execute("SELECT * FROM pragma_table_xinfo(?)", (name,))):
            raise AnkiPackageError("The collection in that file could not be read.")
    return names


def _at_most(limit: int, rows: Iterable[tuple]) -> Iterator[tuple]:
    for count, row in enumerate(rows):
        if count == limit:
            raise AnkiPackageError("That collection is too large.")
        yield row


def _from_tables(db: sqlite3.Connection) -> tuple[dict[int, NoteType], dict[int, str]]:
    types = {type_id: NoteType(type_id, name, [], []) for type_id, name in db.execute("SELECT id, name FROM notetypes")}
    for type_id, name in db.execute("SELECT ntid, name FROM fields ORDER BY ntid, ord"):
        if type_id in types:
            types[type_id].fields.append(name)
    for type_id, config in db.execute("SELECT ntid, config FROM templates ORDER BY ntid, ord"):
        if type_id in types:
            types[type_id].fronts.append(_fields_in(Notetype.Template.Config.FromString(config).q_format))
    return types, {deck_id: _deck_name(name) for deck_id, name in db.execute("SELECT id, name FROM decks")}


def _from_json(db: sqlite3.Connection) -> tuple[dict[int, NoteType], dict[int, str]]:
    models, decks = db.execute("SELECT models, decks FROM col").fetchone()
    types = {
        int(type_id): NoteType(
            id=int(type_id),
            name=str(model["name"]),
            fields=[str(one["name"]) for one in sorted(model["flds"], key=lambda one: one["ord"])],
            fronts=[_fields_in(str(one["qfmt"])) for one in sorted(model["tmpls"], key=lambda one: one["ord"])],
        )
        for type_id, model in json.loads(models).items()
    }
    return types, {int(deck_id): _deck_name(str(deck["name"])) for deck_id, deck in json.loads(decks).items()}


def _deck_name(name: str) -> str:
    return name.replace(_UNIT, "::")


def _fields_in(template: str) -> set[str]:
    """The fields a template shows: ``{{furigana:Reading}}`` shows Reading, ``{{#Reading}}`` only asks for it."""
    return {
        reference.split(":")[-1].strip()
        for reference in _REFERENCE.findall(template[:_FIELD_LENGTH])
        if reference.strip()[:1] not in "#^/!"
    }


def text_of(raw: str) -> Text:
    reader = _FieldReader()
    reader.feed(_SOUND.sub(" ", raw[:_FIELD_LENGTH]))
    reader.close()
    return reader.text()


class _FieldReader(HTMLParser):
    """A field's text: without scripts and styles, a line for each block."""

    _BLOCKS = {"br", "div", "p", "li", "ul", "ol", "tr", "table", "hr", "h1", "h2", "h3"}
    _HIDDEN = {"script", "style", "rp"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._plain: list[str] = []
        self._marked: list[str] = []
        self._hidden = 0
        self._ruby = 0

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag in self._HIDDEN:
            self._hidden += 1
        elif tag == "rt":
            self._ruby += 1
            self._marked.append("<")
        elif tag in self._BLOCKS:
            self._break()

    def handle_endtag(self, tag: str) -> None:
        if tag in self._HIDDEN:
            self._hidden = max(0, self._hidden - 1)
        elif tag == "rt" and self._ruby:
            self._ruby -= 1
            self._marked.append(">")
        elif tag in self._BLOCKS:
            self._break()

    def handle_data(self, data: str) -> None:
        if self._hidden:
            return
        # Brackets of the text itself would read as markup.
        self._marked.append(data.replace("<", "").replace(">", ""))
        if not self._ruby:
            self._plain.append(data)

    def _break(self) -> None:
        self._plain.append("\n")
        self._marked.append("\n")

    def text(self) -> Text:
        return Text(lines=tuple(_lines("".join(self._plain))), marked=" ".join(_lines("".join(self._marked))))


def _lines(text: str) -> Iterator[str]:
    lines = (" ".join(line.split()) for line in html.unescape(text).replace("\xa0", " ").split("\n"))
    yield from islice((line[:_LINE_LENGTH] for line in lines if line), _LINES)
