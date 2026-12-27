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
_MOST_FIELDS = 100
#: Decks, note types, and their fields and cards.
_MOST_NAMES = 20_000
_NAME_LENGTH = 500
#: Seconds for everything that is done with what one request sent.
_READING_TIME = 60

#: The tables that are read, in either format, and the only statements that may be.
_READ = {"col", "notes", "cards", "revlog", "notetypes", "fields", "templates", "decks"}
_ALLOWED_PRAGMAS = {"table_list", "table_xinfo"}


class AnkiPackageError(ValueError):
    """Not an Anki export this can read."""


class Deadline:
    """How long all of the work on an upload may take, whatever is in it."""

    def __init__(self, seconds: float | None = None) -> None:
        self._end = time.monotonic() + (_READING_TIME if seconds is None else seconds)

    @property
    def passed(self) -> bool:
        return time.monotonic() > self._end

    def check(self) -> None:
        if self.passed:
            raise AnkiPackageError("That collection takes too long to read.")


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
    #: ``marked``, line by line.
    marked_lines: tuple[str, ...] = ()

    @property
    def flat(self) -> str:
        return " ".join(self.lines)


def read_package(file: BinaryIO, *, max_unpacked: int, deadline: Deadline | None = None) -> list[Card]:
    """Every card in an export; ``AnkiPackageError`` when it is none."""
    deadline = deadline or Deadline()
    try:
        with zipfile.ZipFile(file) as archive, tempfile.TemporaryDirectory(prefix="kantanji-anki-") as folder:
            path = Path(folder) / "collection.sqlite"
            _unpack(archive, path, max_unpacked, deadline)
            connection = sqlite3.connect(path)
            # One for every query, closed however it ends: the file is in use until then.
            cursor = connection.cursor()
            try:
                _restrict(connection, deadline)
                return _cards(cursor, deadline)
            finally:
                cursor.close()
                connection.close()
    except (zipfile.BadZipFile, zstandard.ZstdError, NotImplementedError, RuntimeError) as exc:
        raise AnkiPackageError("That is not an Anki export (.apkg or .colpkg).") from exc
    except (sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        if isinstance(exc, AnkiPackageError):
            raise
        raise AnkiPackageError("The collection in that file could not be read.") from exc


def _unpack(archive: zipfile.ZipFile, path: Path, limit: int, deadline: Deadline) -> None:
    names = set(archive.namelist())
    name = next((one for one in _DATABASES if one in names), None)
    if name is None:
        raise AnkiPackageError("That is not an Anki export (.apkg or .colpkg).")
    with archive.open(name) as packed, path.open("wb") as out:
        source = zstandard.ZstdDecompressor().stream_reader(packed) if name.endswith("b") else packed
        written = 0
        while chunk := source.read(_CHUNK):
            deadline.check()
            written += len(chunk)
            if written > limit:
                raise AnkiPackageError("That collection is too large.")
            out.write(chunk)


def _restrict(db: sqlite3.Connection, deadline: Deadline) -> None:
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, _VALUE_LENGTH)
    db.set_progress_handler(lambda: deadline.passed, 100_000)
    db.execute("PRAGMA trusted_schema = OFF")
    db.execute("PRAGMA query_only = ON")
    # Anki's order of names, which its indexes ask for.
    db.create_collation("unicase", lambda a, b: (a.casefold() > b.casefold()) - (a.casefold() < b.casefold()))
    db.set_authorizer(_may)


def _cards(db: sqlite3.Cursor, deadline: Deadline) -> list[Card]:
    tables = _plain_tables(db)
    if not {"col", "notes", "cards", "revlog"} <= tables:
        raise AnkiPackageError("The collection in that file could not be read.")
    types, decks = (_from_tables if "notetypes" in tables else _from_json)(db)
    if any(len(kind.fields) > _MOST_FIELDS or len(kind.fronts) > _MOST_FIELDS for kind in types.values()):
        raise AnkiPackageError("That collection is too large.")

    notes: dict[int, Note] = {}
    for note_id, guid, type_id, fields in _at_most(
        _MOST_NOTES, db.execute("SELECT id, guid, mid, flds FROM notes"), deadline
    ):
        kind = types.get(type_id)
        if kind is not None and len(str(guid)) <= _NAME_LENGTH:
            notes[note_id] = Note(
                id=note_id, guid=str(guid), type=kind,
                fields={name: text_of(raw) for name, raw in zip(kind.fields, str(fields).split(_UNIT, _MOST_FIELDS))},
            )

    cards: dict[int, Card] = {}
    # A card in a filtered deck remembers the one it is from.
    for card_id, note_id, deck_id, home_id, place in _at_most(
        _MOST_CARDS, db.execute("SELECT id, nid, did, odid, ord FROM cards ORDER BY id"), deadline
    ):
        note = notes.get(note_id)
        if note is None:
            continue
        fronts = note.type.fronts
        # A cloze note has one template for all its cards.
        front = fronts[place] if place < len(fronts) else fronts[0] if fronts else set()
        cards[card_id] = Card(note=note, place=place, deck=decks.get(home_id or deck_id, "Default"), front=front)
    for review_id, card_id, ease, kind in _at_most(
        _MOST_REVIEWS, db.execute("SELECT id, cid, ease, type FROM revlog ORDER BY id"), deadline
    ):
        if card_id in cards and kind in _ANSWERED and 1 <= ease <= 4:
            cards[card_id].reviews.append(Review(id=review_id, ease=ease))
    return list(cards.values())


def _may(action: int, first: str | None, second: str | None, _database: str | None, source: str | None) -> int:
    """What SQLite may do while it reads: take columns out of the tables Anki
    has, and nothing on behalf of a view or a trigger (``source``)."""
    allowed = (
        action == sqlite3.SQLITE_SELECT
        or (action == sqlite3.SQLITE_READ and source is None and (first in _READ or str(first).startswith("pragma_")))
        or (action == sqlite3.SQLITE_PRAGMA and first in _ALLOWED_PRAGMAS)
    )
    return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY


def _plain_tables(db: sqlite3.Cursor) -> set[str]:
    """Which of the tables to read it has, and has as plain ones.

    As SQLite understands the file, not as the file describes itself: a view
    or a virtual table under one of these names, or a computed column in one,
    would run what the file says.
    """
    kinds = {name: kind for _, name, kind, *_ in _at_most(1000, db.execute("PRAGMA table_list")) if name in _READ}
    for name, kind in kinds.items():
        columns = db.execute(f"PRAGMA table_xinfo({name})")  # One of `_READ`.
        if kind != "table" or any(hidden for *_, hidden in columns):
            raise AnkiPackageError("The collection in that file could not be read.")
    return set(kinds)


def _at_most(limit: int, rows: Iterable[tuple], deadline: Deadline | None = None) -> Iterator[tuple]:
    for count, row in enumerate(rows):
        if count == limit:
            raise AnkiPackageError("That collection is too large.")
        if deadline is not None:
            deadline.check()
        yield row


def _names(rows: Iterable[tuple]) -> Iterator[tuple[int, str]]:
    return ((number, str(name)[:_NAME_LENGTH]) for number, name in _at_most(_MOST_NAMES, rows))


def _from_tables(db: sqlite3.Cursor) -> tuple[dict[int, NoteType], dict[int, str]]:
    types = {type_id: NoteType(type_id, name, [], []) for type_id, name in _names(db.execute("SELECT id, name FROM notetypes"))}
    for type_id, name in _names(db.execute("SELECT ntid, name FROM fields ORDER BY ntid, ord")):
        if type_id in types:
            types[type_id].fields.append(name)
    for type_id, config in _at_most(
        _MOST_NAMES, db.execute("SELECT ntid, config FROM templates ORDER BY ntid, ord")
    ):
        if type_id in types:
            types[type_id].fronts.append(_fields_in(Notetype.Template.Config.FromString(config).q_format))
    return types, {deck_id: _deck_name(name) for deck_id, name in _names(db.execute("SELECT id, name FROM decks"))}


def _from_json(db: sqlite3.Cursor) -> tuple[dict[int, NoteType], dict[int, str]]:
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
        marked = tuple(_lines("".join(self._marked)))
        return Text(lines=tuple(_lines("".join(self._plain))), marked=" ".join(marked), marked_lines=marked)


def _lines(text: str) -> Iterator[str]:
    lines = (" ".join(line.split()) for line in html.unescape(text).replace("\xa0", " ").split("\n"))
    yield from islice((line[:_LINE_LENGTH] for line in lines if line), _LINES)
