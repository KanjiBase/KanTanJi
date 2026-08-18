"""Domain models for study decks.

A deck file on disk is a list of kanji entries, each holding a list of
vocabulary items (``tango`` = the word, ``imi`` = its meaning). The models below
are the normalised, parsed representation the rest of the app works with.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class RubySegment(BaseModel):
    """One chunk of a word plus its optional furigana reading."""

    text: str
    ruby: str | None = None


class VocabItem(BaseModel):
    id: str
    deck_id: str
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

    id: str
    title: str
    kanji_count: int
    vocab_count: int


class Deck(BaseModel):
    id: str
    title: str
    entries: list[KanjiEntry]

    @property
    def vocab(self) -> list[VocabItem]:
        return [item for entry in self.entries for item in entry.vocab]

    @property
    def meta(self) -> DeckMeta:
        return DeckMeta(
            id=self.id,
            title=self.title,
            kanji_count=len(self.entries),
            vocab_count=len(self.vocab),
        )
