"""Domain models for study decks.

These are the shapes the services and API work with. The repository layer maps
SQLAlchemy rows onto them, so nothing above the repositories deals with ORM
objects, lazy loading or database identifiers.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class RubySegment(BaseModel):
    """One chunk of a word plus its optional furigana reading."""

    text: str
    ruby: str | None = None


class VocabItem(BaseModel):
    id: str = Field(description="Public id of the vocabulary row (a UUID).")
    deck_id: str = Field(description="Public id of the deck this word is stored in.")
    kanji: str = Field(description="The kanji this vocabulary item belongs to.")
    tango_raw: str = Field(description="Original markup, e.g. '一<いち>年<ねん>生<せい>'.")
    surface: str = Field(description="The word without furigana markup, e.g. '一年生'.")
    reading: str = Field(description="Full kana reading, e.g. 'いちねんせい'.")
    segments: list[RubySegment]
    imi: str = Field(description="Meaning / translation.")


class KanjiEntry(BaseModel):
    kanji: str
    kunyomi: list[str] = []
    onyomi: list[str] = []
    vocab: list[VocabItem] = []


class DeckMeta(BaseModel):
    """Lightweight deck description, used for deck listings."""

    #: Public identifier: the slug for built-in decks, the UUID for custom ones.
    id: str
    #: Database primary key. Never leaves the service layer.
    db_id: uuid.UUID
    title: str
    kanji_count: int
    vocab_count: int
    #: True for anything that is not a shared library deck.
    is_custom: bool = False
    #: Which kind it is: library, personal or custom.
    kind: str = "library"
    #: True when the user who asked owns it. A deck shared with your class is
    #: visible but not yours.
    is_owner: bool = False
    #: For custom decks, the public id of the deck their selections point into.
    source_deck_id: str | None = None

    @property
    def can_edit(self) -> bool:
        """Whether the deck builder can open it.

        Three things have to line up, and conflating them is what let the UI
        offer an Edit button on a classmate's deck: it must be a *custom*
        selection (personal imports own their rows and have nothing to select),
        and it must be *yours*.
        """
        return self.is_owner and self.kind == "custom"


class Deck(BaseModel):
    id: str
    db_id: uuid.UUID
    title: str
    entries: list[KanjiEntry]
    is_custom: bool = False
    kind: str = "library"
    is_owner: bool = False
    source_deck_id: str | None = None

    @property
    def vocab(self) -> list[VocabItem]:
        return [item for entry in self.entries for item in entry.vocab]

    @property
    def meta(self) -> DeckMeta:
        return DeckMeta(
            id=self.id,
            db_id=self.db_id,
            title=self.title,
            kanji_count=len(self.entries),
            vocab_count=len(self.vocab),
            is_custom=self.is_custom,
            kind=self.kind,
            is_owner=self.is_owner,
            source_deck_id=self.source_deck_id,
        )
