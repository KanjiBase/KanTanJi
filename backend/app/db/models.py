"""SQLAlchemy models.

Shape of the data:

* ``Kanji`` is global — one row per character, with its readings.
* A built-in ``Deck`` teaches an ordered list of kanji (``DeckKanji``), and each
  of those pairs owns the vocabulary that deck uses to teach it (``VocabItem``).
  Vocabulary hangs off the deck/kanji pair rather than off the kanji, because a
  different deck may teach the same kanji with different words.
* A custom ``Deck`` stores *references* into its source deck: whole kanji in
  ``deck_selected_kanji`` and individual words in ``deck_selected_vocab``. It
  never copies rows, so it cannot drift from the source.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utcnow


class DeckKind(str, enum.Enum):
    #: Ships with the app or was imported by an administrator through the CLI.
    #: Owns its kanji and vocabulary rows, and everyone can see it.
    library = "library"
    #: Imported by a learner from their own JSON. Owns its rows like a library
    #: deck, but only its owner can see it.
    personal = "personal"
    #: A selection of kanji and words out of another deck. Owns nothing.
    custom = "custom"


#: Deck kinds that own vocabulary rows rather than referencing someone else's.
CONTENT_KINDS = (DeckKind.library, DeckKind.personal)


# --------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------
class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(32), nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)

    decks: Mapped[list["Deck"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    garden: Mapped["Garden | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )

    __table_args__ = (
        # Usernames are compared case-insensitively, so uniqueness must be too.
        Index("uq_users_username_lower", func.lower(username), unique=True),
    )


# --------------------------------------------------------------------------
# Kanji and decks
# --------------------------------------------------------------------------
class Kanji(Base):
    __tablename__ = "kanji"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    character: Mapped[str] = mapped_column(String(8), nullable=False, unique=True, index=True)
    kunyomi: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    onyomi: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)


#: Custom deck selection: every word belonging to this kanji is included.
deck_selected_kanji = Table(
    "deck_selected_kanji",
    Base.metadata,
    Column("deck_id", Uuid, ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True),
    Column("kanji_id", Integer, ForeignKey("kanji.id", ondelete="CASCADE"), primary_key=True),
)

#: Custom deck selection: these individual words are included.
deck_selected_vocab = Table(
    "deck_selected_vocab",
    Base.metadata,
    Column("deck_id", Uuid, ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "vocab_item_id", Uuid, ForeignKey("vocab_items.id", ondelete="CASCADE"), primary_key=True
    ),
)


class Deck(Base, TimestampMixin):
    __tablename__ = "decks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    #: Stable human-readable id for built-in decks (the JSON file name).
    slug: Mapped[str | None] = mapped_column(String(128), unique=True)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[DeckKind] = mapped_column(
        Enum(DeckKind, name="deck_kind"), nullable=False, default=DeckKind.library
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    source_deck_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("decks.id", ondelete="CASCADE"), index=True
    )

    owner: Mapped["User | None"] = relationship(back_populates="decks")
    source_deck: Mapped["Deck | None"] = relationship(remote_side=[id])

    entries: Mapped[list["DeckKanji"]] = relationship(
        back_populates="deck",
        cascade="all, delete-orphan",
        order_by="DeckKanji.position",
    )
    selected_kanji: Mapped[list[Kanji]] = relationship(secondary=deck_selected_kanji)
    selected_vocab: Mapped[list["VocabItem"]] = relationship(secondary=deck_selected_vocab)


class DeckKanji(Base):
    """One kanji as taught by one deck, owning that deck's words for it."""

    __tablename__ = "deck_kanji"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deck_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("decks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kanji_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("kanji.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    deck: Mapped[Deck] = relationship(back_populates="entries")
    kanji: Mapped[Kanji] = relationship(lazy="joined")
    vocab: Mapped[list["VocabItem"]] = relationship(
        back_populates="entry",
        cascade="all, delete-orphan",
        order_by="VocabItem.position",
    )

    __table_args__ = (UniqueConstraint("deck_id", "kanji_id", name="uq_deck_kanji_deck_id_kanji_id"),)


class VocabItem(Base):
    __tablename__ = "vocab_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    deck_kanji_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("deck_kanji.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    #: Original furigana markup, e.g. ``一<いち>年<ねん>生<せい>``.
    tango_raw: Mapped[str] = mapped_column(Text, nullable=False)
    #: The word as written, e.g. ``一年生``. Indexed: the text analyser looks
    #: words up by this column.
    surface: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reading: Mapped[str] = mapped_column(String(128), nullable=False)
    imi: Mapped[str] = mapped_column(Text, nullable=False)
    #: Parsed ruby segments: ``[{"text": "一", "ruby": "いち"}, ...]``.
    segments: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)

    entry: Mapped[DeckKanji] = relationship(back_populates="vocab")


# --------------------------------------------------------------------------
# Garden
# --------------------------------------------------------------------------
class Plant(Base):
    __tablename__ = "plants"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    name_ja: Mapped[str] = mapped_column(String(64), nullable=False)
    emoji: Mapped[str] = mapped_column(String(16), nullable=False)
    cost: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="plants")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")


class Garden(Base):
    __tablename__ = "gardens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    bamboo: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="garden")
    tiles: Mapped[list["GardenTile"]] = relationship(
        back_populates="garden", cascade="all, delete-orphan"
    )


class GardenTile(Base):
    __tablename__ = "garden_tiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("gardens.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    x: Mapped[int] = mapped_column(Integer, nullable=False)
    y: Mapped[int] = mapped_column(Integer, nullable=False)
    plant_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("plants.id", ondelete="RESTRICT"), nullable=False
    )
    planted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    garden: Mapped[Garden] = relationship(back_populates="tiles")
    plant: Mapped[Plant] = relationship(lazy="joined")

    __table_args__ = (
        UniqueConstraint("user_id", "x", "y", name="uq_garden_tiles_user_id_x_y"),
    )
