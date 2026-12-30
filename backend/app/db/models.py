"""SQLAlchemy models.

Shape of the data:

* ``Kanji`` is global — one row per character, with its readings. Its data is
  KanjiBase's: only the library sync writes it.
* A content ``Deck`` (library or personal) teaches an ordered list of kanji
  (``DeckKanji``), and each of those pairs owns the vocabulary that deck uses to
  teach it (``VocabItem``). Vocabulary hangs off the deck/kanji pair rather than
  off the kanji, because a different deck may teach the same kanji with
  different words. A personal deck may also carry its own readings and meaning
  for a kanji on that pair; left empty, the shared ``Kanji`` row's apply.
* A deck's words written without kanji live in its *kana section*: one
  ``DeckKanji`` with no kanji.
* A custom ``Deck`` stores *references* into one or more content decks
  (``deck_sources``): whole sections in ``deck_selected_entries`` and single
  words in ``deck_selected_vocab``. It never copies rows, so it cannot drift
  from its sources, and since a custom deck is never a source, references are
  one level deep and cannot loop.
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy import false as sa_false
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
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


class UserRole(str, enum.Enum):
    #: Learns: joins classrooms, practises, hands in homework.
    student = "student"
    #: Teaches: owns classrooms, writes tests, sets homework.
    teacher = "teacher"
    #: Everything a teacher can do, plus publishing to the shared library.
    admin = "admin"


#: Roles allowed to run a classroom.
TEACHING_ROLES = (UserRole.teacher, UserRole.admin)


class AnswerType(str, enum.Enum):
    choice = "choice"
    text = "text"


# --------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------
class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(32), nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role"), nullable=False, default=UserRole.student
    )

    decks: Mapped[list["Deck"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    garden: Mapped["Garden | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    classrooms_taught: Mapped[list["Classroom"]] = relationship(
        back_populates="teacher", cascade="all, delete-orphan"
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
    #: Meaning per language, ``{"cs": ..., "en": ...}``, from KanjiBase. Empty
    #: for kanji that only ever arrived in a JSON deck file.
    meanings: Mapped[dict[str, str]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    #: KanjiBase's tags on the kanji (``jlpt:N5``, ``wk:1``, free tags), from
    #: the library sync. Empty for kanji KanjiBase does not have.
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    #: KanjiBase's notes per language: ``{"cs": [{"label", "text", "format", "significance"}]}``.
    notes: Mapped[dict[str, list[dict]]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )


#: The decks a custom deck draws from, in the order its builder lists them.
#: Only library and personal decks may be sources, and a deck is never its own:
#: both are enforced by a trigger as well as by ``DeckCatalog``. Removing a
#: source drops just this row; a trigger deletes a custom deck left with none.
deck_sources = Table(
    "deck_sources",
    Base.metadata,
    Column("deck_id", Uuid, ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "source_deck_id",
        Uuid,
        ForeignKey("decks.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
    Column("position", Integer, nullable=False, default=0),
    CheckConstraint("deck_id <> source_deck_id", name="not_own_source"),
)

#: Custom deck selection: every word of this section of a source deck (one
#: kanji, or the kana section) is included. A ``DeckKanji`` belongs to exactly
#: one deck, so the same kanji taken from two sources stays two selections.
deck_selected_entries = Table(
    "deck_selected_entries",
    Base.metadata,
    Column("deck_id", Uuid, ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "deck_kanji_id",
        Integer,
        ForeignKey("deck_kanji.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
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

#: A custom deck's own lessons (``deck_lessons`` rows of the custom deck):
#: which lesson each of its kanji is in. Keyed by the shared kanji row, not a
#: source's section, because a custom deck merges a kanji taken from several
#: sources into one entry, and the entry is what sits in a lesson.
deck_lesson_kanji = Table(
    "deck_lesson_kanji",
    Base.metadata,
    Column("deck_id", Uuid, ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True),
    Column("kanji_id", Integer, ForeignKey("kanji.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "lesson_id",
        Integer,
        ForeignKey("deck_lessons.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
)

#: ...and which lesson each of its words without kanji is in: they share one
#: kana section, so each word names its own, as in a personal deck.
deck_lesson_vocab = Table(
    "deck_lesson_vocab",
    Base.metadata,
    Column("deck_id", Uuid, ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "vocab_item_id",
        Uuid,
        ForeignKey("vocab_items.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
    Column(
        "lesson_id",
        Integer,
        ForeignKey("deck_lessons.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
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

    # --- library decks synced from KanjiBase ---
    #: The KanjiBase collection (course) this library deck mirrors.
    kb_collection_id: Mapped[str | None] = mapped_column(String(36), unique=True)
    #: The KanjiBase release and revision the content was last synced from.
    kb_release: Mapped[str | None] = mapped_column(String(64))
    kb_revision_id: Mapped[int | None] = mapped_column(Integer)
    #: The course's name per language, where it has one; ``title`` is the primary's.
    titles: Mapped[dict[str, str]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    #: ``[{"language": "hr", "percent": 62.0}, ...]``: how much of the course has a
    #: meaning in each of KanjiBase's languages, in KanjiBase's order. Also the
    #: list of languages meanings can be shown in.
    coverage: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    #: Set when the course disappears from KanjiBase's catalogue. The deck is
    #: hidden from the list but kept, so custom decks built from it, homework
    #: and the history that points at its words still resolve.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped["User | None"] = relationship(back_populates="decks")

    entries: Mapped[list["DeckKanji"]] = relationship(
        back_populates="deck",
        cascade="all, delete-orphan",
        order_by="DeckKanji.position",
    )
    lessons: Mapped[list["DeckLesson"]] = relationship(
        back_populates="deck",
        cascade="all, delete-orphan",
        order_by="DeckLesson.position",
    )


class DeckLesson(Base):
    """A lesson of a deck: a named, ordered section of its kanji.

    Courses synced from KanjiBase have KanjiBase's lessons; a personal deck may
    be arranged into lessons of its own (a file's ``lesson``, or the deck
    editor). Each kanji belongs to the first lesson that teaches it
    (``DeckKanji.lesson_id``), which is also how KanjiBase counts. A personal
    deck's words without kanji each name their lesson (``VocabItem.lesson_id``),
    since they share one kana section.

    A custom deck may have lessons of its own too, made in the deck builder. Its
    sections are its sources' rows, so what is in each lesson is kept apart, in
    ``deck_lesson_kanji`` and ``deck_lesson_vocab``.
    """

    __tablename__ = "deck_lessons"
    __table_args__ = (UniqueConstraint("deck_id", "key", name="uq_deck_lessons_deck_id_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deck_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("decks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: Stable within its deck (KanjiBase's lesson key, or one the app made for
    #: a personal deck); what homework stores.
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    #: A course's lesson: its name per language, where it has one.
    names: Mapped[dict[str, str]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    deck: Mapped[Deck] = relationship(back_populates="lessons")


class DeckKanji(Base):
    """One kanji as taught by one deck, owning that deck's words for it.

    With no kanji it is the deck's **kana section**: the words written without
    kanji (あっさり). At most one per deck, and only personal decks have one —
    KanjiBase files kana words under an anchor kanji in its courses.
    """

    __tablename__ = "deck_kanji"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deck_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("decks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: Null for the kana section.
    kanji_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("kanji.id", ondelete="RESTRICT"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: The lesson that teaches this kanji, in a deck with lessons. Null otherwise.
    lesson_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("deck_lessons.id", ondelete="SET NULL"), index=True
    )

    # --- this deck's own data for the kanji (personal decks) ---
    #: Readings and meaning this deck gives the kanji. Null means "the shared
    #: kanji row's", which is KanjiBase's — so a deck that takes KanjiBase's data
    #: follows later library syncs. Library decks always leave them null.
    kunyomi: Mapped[list[str] | None] = mapped_column(JSONB)
    onyomi: Mapped[list[str] | None] = mapped_column(JSONB)
    meanings: Mapped[dict[str, str] | None] = mapped_column(JSONB)

    deck: Mapped[Deck] = relationship(back_populates="entries")
    lesson: Mapped["DeckLesson | None"] = relationship(lazy="joined")
    kanji: Mapped[Kanji | None] = relationship(lazy="joined")
    vocab: Mapped[list["VocabItem"]] = relationship(
        back_populates="entry",
        cascade="all, delete-orphan",
        order_by="VocabItem.position",
    )

    __table_args__ = (
        UniqueConstraint("deck_id", "kanji_id", name="uq_deck_kanji_deck_id_kanji_id"),
        # Postgres treats nulls as distinct, so the constraint above does not
        # stop a second kana section; this does.
        Index(
            "uq_deck_kanji_kana_section",
            "deck_id",
            unique=True,
            postgresql_where=kanji_id.is_(None),
        ),
    )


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
    #: The reading was split over the kanji by a guess from their readings, as
    #: the word came with it whole: shown so, until the learner confirms or
    #: corrects it (``app.services.furigana_split``).
    furigana_auto: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false())

    # --- from KanjiBase ---
    #: The KanjiBase word this row mirrors. The row's own id is derived from
    #: it (see ``library_sync.word_row_id``), so it survives every re-sync.
    kb_entity_id: Mapped[str | None] = mapped_column(String(36), index=True)
    #: Meaning per language. ``imi`` holds the primary language's, for
    #: everything that only knows one.
    meanings: Mapped[dict[str, str]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    labels: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    #: Notes per language, as ``Kanji.notes``: KanjiBase's, or in a learner's
    #: deck the fields of an Anki card that no other part of the word took.
    notes: Mapped[dict[str, list[dict]]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    #: ``[{"text": sentence with furigana markup, "translations": {"cs": ...}}]``.
    examples: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    #: KanjiBase's importance level within its course: 0 = every kanji in it is
    #: already taught, 1 = one comes later in the lesson, 2 = in a later lesson
    #: or not in the course. 0 for decks from other sources.
    level: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default="0")
    #: The word's own lesson, overriding its section's: a personal deck's words
    #: without kanji, which share one kana section but not one lesson. Null
    #: means the section's lesson.
    lesson_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("deck_lessons.id", ondelete="SET NULL"), index=True
    )

    entry: Mapped[DeckKanji] = relationship(back_populates="vocab")
    lesson: Mapped["DeckLesson | None"] = relationship(lazy="joined")


# --------------------------------------------------------------------------
# Teaching: classrooms, tests, homework
# --------------------------------------------------------------------------
class Classroom(Base, TimestampMixin):
    """A group of students taught by one teacher."""

    __tablename__ = "classrooms"
    __table_args__ = (
        # One public class to a course.
        Index("uq_classrooms_public_ordering", "ordering_id", unique=True, postgresql_where=text("public")),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    teacher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(96), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    #: Short code students type to join. Unique, and regenerable by the teacher.
    join_code: Mapped[str] = mapped_column(String(12), nullable=False, unique=True, index=True)
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: The language its homework is in unless the teacher says otherwise there.
    #: Null: the one the homework's course is written in.
    meaning_language: Mapped[str | None] = mapped_column(String(16))
    #: The course (or deck of the teacher's) whose order of kanji it follows,
    #: and from which kanji to which; null = from its first, to its last.
    ordering_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("decks.id", ondelete="SET NULL"), index=True
    )
    first_character: Mapped[str | None] = mapped_column(String(2))
    last_character: Mapped[str | None] = mapped_column(String(2))
    #: Made from a course for anyone to join without a code, and gone through
    #: at each learner's own pace (``app.services.public_classes``).
    public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false())

    teacher: Mapped[User] = relationship(back_populates="classrooms_taught")
    ordering: Mapped["Deck | None"] = relationship()
    members: Mapped[list["ClassroomMember"]] = relationship(
        back_populates="classroom", cascade="all, delete-orphan"
    )


class ClassroomMember(Base):
    __tablename__ = "classroom_members"

    classroom_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("classrooms.id", ondelete="CASCADE"), primary_key=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    #: In a public class: the unit they start at. Those before it count as done.
    start_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("class_units.id", ondelete="SET NULL")
    )

    classroom: Mapped[Classroom] = relationship(back_populates="members")
    student: Mapped[User] = relationship(lazy="joined")


#: Which classes a teacher has shared a deck with: everyone in them can see
#: and practise it. A deck can be shared with any number of its owner's
#: classes; deleting the class or the deck drops the link.
deck_classrooms = Table(
    "deck_classrooms",
    Base.metadata,
    Column("deck_id", Uuid, ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "classroom_id",
        Uuid,
        ForeignKey("classrooms.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
    Column("shared_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)


class ClassUnit(Base):
    """One part of a class's curriculum, and when it opens to its students."""

    __tablename__ = "class_units"
    __table_args__ = (
        CheckConstraint("opening IN ('now', 'at', 'later')", name="opening"),
        CheckConstraint("(opening = 'at') = (opens_at IS NOT NULL)", name="opens_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    classroom_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    #: ``app.models.curriculum.Opening``.
    opening: Mapped[str] = mapped_column(String(8), nullable=False)
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    #: The kanji it is about, in the order they are taught; null = not said.
    #: New steps start from them, and they tell what is planned already.
    characters: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))
    #: Of a public class: the lesson of its course it was made from, which a
    #: later sync makes it again from. Null for a unit somebody added.
    lesson_key: Mapped[str | None] = mapped_column(String(64))

    steps: Mapped[list["Step"]] = relationship(
        back_populates="unit", cascade="all, delete-orphan", order_by="Step.position"
    )
    conditions: Mapped[list["UnlockCondition"]] = relationship(
        cascade="all, delete-orphan", foreign_keys="UnlockCondition.unit_id"
    )


class Step(Base):
    """One thing to do or look at, in a unit, in a piece of homework or in a test.

    What each kind keeps, how, and where it may be is said by its module in
    ``app/steps/``. A deck of the teacher's own is also shared with the class
    (``deck_classrooms``), or its students could not open it.
    """

    __tablename__ = "steps"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(unit_id, homework_id, paper_id) = 1 AND (unit_id IS NULL) = (classroom_id IS NULL)",
            name="container",
        ),
        # What a kind refers to has a column. An exercise outlives its deck, and
        # a part of homework its test: what was handed in still counts.
        CheckConstraint(
            "num_nonnulls(deck_id, assignment_id, test_id, file_id) <= 1"
            " AND (deck_id IS NULL OR kind = 'exercise') AND (test_id IS NULL OR kind = 'test')"
            " AND (assignment_id IS NOT NULL) = (kind = 'homework') AND (file_id IS NOT NULL) = (kind = 'file')",
            name="kind",
        ),
        # One unit decides when a class gets a piece of work.
        UniqueConstraint("classroom_id", "assignment_id"),
        UniqueConstraint("classroom_id", "test_id", name="uq_steps_classroom_id_test_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    #: Where it is: one of these three.
    unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("class_units.id", ondelete="CASCADE"), index=True
    )
    homework_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("assignments.id", ondelete="CASCADE"), index=True
    )
    paper_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tests.id", ondelete="CASCADE"), index=True
    )
    #: The unit's class, repeated for the constraints above.
    classroom_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("classrooms.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    #: A key of ``app.steps.registry``.
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Its own; empty for what is called by what it refers to.
    title: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    #: The kind's ``Settings``.
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    deck_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("decks.id", ondelete="SET NULL"), index=True
    )
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("assignments.id", ondelete="CASCADE"), index=True
    )
    test_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tests.id", ondelete="SET NULL"), index=True
    )
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("class_files.id", ondelete="CASCADE"), index=True
    )

    #: Not before this, however long its unit has been open; null = with it.
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Made from the course by the sync of a public class, which may make it
    #: again; one somebody added or changed is theirs and stays.
    generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false())

    conditions: Mapped[list["UnlockCondition"]] = relationship(
        cascade="all, delete-orphan", foreign_keys="UnlockCondition.step_id"
    )
    unit: Mapped["ClassUnit | None"] = relationship(back_populates="steps")
    deck: Mapped["Deck | None"] = relationship()
    assignment: Mapped["Assignment | None"] = relationship(foreign_keys=[assignment_id])
    test: Mapped["Test | None"] = relationship(foreign_keys=[test_id])
    file: Mapped["ClassFile | None"] = relationship()
    #: The teacher's own, of the kind that asks them.
    questions: Mapped[list["TestQuestion"]] = relationship(
        back_populates="step", cascade="all, delete-orphan", passive_deletes=True, order_by="TestQuestion.position"
    )


class StepMark(Base):
    """A student is done with a step that is only looked at (``app/steps/marked.py``)."""

    __tablename__ = "step_marks"

    step_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("steps.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    marked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ClassFile(Base):
    """A file of a class. Its content is stored once however many classes have
    it (``digest``), so the content goes only with the last of its rows."""

    __tablename__ = "class_files"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    classroom_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    digest: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime: Mapped[str] = mapped_column(String(128), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    #: Students have it whatever is open in the plan.
    always_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class UnlockCondition(Base):
    """What a student has to do before a unit or a step opens to them. It goes
    with either end: nothing waits for what no longer exists."""

    __tablename__ = "unlock_conditions"
    __table_args__ = (
        CheckConstraint("num_nonnulls(unit_id, step_id) = 1", name="subject"),
        CheckConstraint("num_nonnulls(needs_unit_id, needs_step_id) = 1", name="needs"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    #: What waits...
    unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("class_units.id", ondelete="CASCADE"), index=True
    )
    step_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("steps.id", ondelete="CASCADE"), index=True
    )
    #: ...and for what.
    needs_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("class_units.id", ondelete="CASCADE"), index=True
    )
    needs_step_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("steps.id", ondelete="CASCADE"), index=True
    )
    #: Enough to have handed it in, passed or not.
    handed_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


#: Which classes a test has been set for. A test with no rows here is a
#: **template**: the teacher keeps it to copy from, and no student can see it.
test_classrooms = Table(
    "test_classrooms",
    Base.metadata,
    Column("test_id", Uuid, ForeignKey("tests.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "classroom_id", Uuid, ForeignKey("classrooms.id", ondelete="CASCADE"), primary_key=True
    ),
)


class Test(Base, TimestampMixin):
    """Questions sat in one go, with what is read or looked at along with them.

    Unlike a deck exercise, the questions are stored rather than generated, so
    the whole class sits exactly the same paper.
    """

    __tablename__ = "tests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    teacher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    #: When students may start it. NULL means "as soon as it is set".
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: The deadline: after it nobody can start the test. An attempt already
    #: under way may still be handed in. NULL means it never closes.
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: How many times a student may hand it in: on the Tests tab, and in each
    #: piece of homework that sets it, counted separately. NULL: no limit.
    max_attempts: Mapped[int | None] = mapped_column(Integer)
    #: When a student may read their paper back (``app.models.classroom.ResultsShown``):
    #: ``on_close``, ``after_last_attempt`` or ``after_submit``. Plain text
    #: rather than a database enum; the API accepts only those three.
    results_shown: Mapped[str] = mapped_column(
        String(24), nullable=False, default="on_close", server_default="on_close"
    )

    classrooms: Mapped[list["Classroom"]] = relationship(secondary=test_classrooms)
    #: What it is made of: questions, and what is looked at with them.
    parts: Mapped[list["Step"]] = relationship(
        foreign_keys="Step.paper_id", cascade="all, delete-orphan", passive_deletes=True, order_by="Step.position"
    )

    @property
    def questions(self) -> list["TestQuestion"]:
        """Of all its parts, in the order they are asked."""
        return [question for part in self.parts for question in part.questions]


class TestQuestion(Base):
    __tablename__ = "test_questions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    #: The part of a test or of homework that asks it.
    step_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("steps.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    answer_type: Mapped[AnswerType] = mapped_column(
        Enum(AnswerType, name="answer_type"), nullable=False, default=AnswerType.choice
    )
    #: What the student is shown — a word, a sentence, anything.
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    #: Optional context printed under the prompt.
    prompt_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    #: The model answer for a typed question, shown to students once the paper
    #: is in. Graded like the reading exercise, so one character off is still
    #: worth half.
    expected_text: Mapped[str | None] = mapped_column(String(128))
    #: The model answer written in kana (学生 → がくせい), also accepted. Worked
    #: out when the test is saved and kept, so grading never changes under a
    #: library update. NULL when the teacher did not ask for it.
    kana_answer: Mapped[str | None] = mapped_column(String(128))
    #: Further accepted answers: ``[{"text": ..., "is_pattern": bool}]``. A
    #: pattern is a regular expression matched against the whole answer.
    accepted_answers: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    points: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)

    step: Mapped["Step"] = relationship(back_populates="questions")
    options: Mapped[list["TestOption"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
        order_by="TestOption.position",
    )


class TestOption(Base):
    __tablename__ = "test_options"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("test_questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: The teacher's note on why this option is wrong, shown to a student once
    #: the paper is in. Empty when there is none.
    note: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")

    question: Mapped[TestQuestion] = relationship(back_populates="options")


class TestSubmission(Base):
    """One attempt at a test sat directly, outside any homework.

    Deliberately separate from `assignment_submissions`: that table answers "how
    is this piece of homework going", which needs a deadline, a pass mark and a
    lateness flag. A test sat from the Tests tab has none of those — it is just
    a score — and bolting it onto the homework table would have meant a row with
    half its columns meaningless.
    """

    __tablename__ = "test_submissions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    test_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    #: The paper as it was sat and marked (``app.services.test_review``), so the
    #: student can read it back. A copy, not a link: editing a test rewrites its
    #: questions. Empty for attempts made before it was kept.
    review: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )

    student: Mapped[User] = relationship(lazy="joined")


#: Which classes a piece of homework is set for. Unlike a test, homework always
#: has at least one: a class deleted from under it takes it along once it is
#: the last (`ClassroomRepository.delete`).
assignment_classrooms = Table(
    "assignment_classrooms",
    Base.metadata,
    Column(
        "assignment_id", Uuid, ForeignKey("assignments.id", ondelete="CASCADE"), primary_key=True
    ),
    Column(
        "classroom_id",
        Uuid,
        ForeignKey("classrooms.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
)


class Assignment(Base, TimestampMixin):
    """Homework: what to do, by when, and how well."""

    __tablename__ = "assignments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    teacher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Fraction of the available points needed to pass, 0..1.
    min_pass_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.6)
    #: ``app.models.classroom.PassRule``: every part has to be passed, or the
    #: average of the parts has to reach the pass mark.
    pass_rule: Mapped[str] = mapped_column(String(8), nullable=False, default="each", server_default="each")
    #: Its parts are done one after another, not in any order.
    in_order: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    classrooms: Mapped[list[Classroom]] = relationship(secondary=assignment_classrooms)
    parts: Mapped[list["Step"]] = relationship(
        foreign_keys="Step.homework_id", cascade="all, delete-orphan", passive_deletes=True, order_by="Step.position"
    )
    submissions: Mapped[list["AssignmentSubmission"]] = relationship(
        back_populates="assignment", cascade="all, delete-orphan"
    )


class AssignmentSubmission(Base):
    """One attempt at one part of a piece of homework.

    Every attempt is kept; a student's standing is the best one, so re-taking a
    test can only help. ``late`` is stamped at submission time rather than
    derived later, because the deadline may be moved afterwards.
    """

    __tablename__ = "assignment_submissions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    assignment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: Null once its part was taken out of the homework: it counts no more.
    step_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("steps.id", ondelete="SET NULL"), index=True
    )
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    pass_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    late: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    #: Done on the device without a connection and handed in by a later sync.
    #: ``submitted_at`` is then the time the device says the work was finished —
    #: a claim, not a measurement — so the teacher is shown which attempts
    #: rest on it.
    completed_offline: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: When the server actually received an offline attempt. Null for online ones.
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: A part that is a test or the teacher's questions: the paper as it was sat
    #: and marked, like ``TestSubmission.review``. Empty for an exercise.
    review: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )

    assignment: Mapped[Assignment] = relationship(back_populates="submissions")
    student: Mapped[User] = relationship(lazy="joined")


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
    #: How rarely it drops from a chest: common, rare, epic or legendary.
    rarity: Mapped[str] = mapped_column(
        String(16), nullable=False, default="common", server_default="common"
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="plants")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")


class Garden(Base):
    __tablename__ = "gardens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    bamboo: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: Which surface the scene is laid out on: dirt, grass, moss or sand.
    ground: Mapped[str] = mapped_column(String(16), nullable=False, default="grass")

    # -- the care mechanic ------------------------------------------------
    # Two columns are enough to answer both "is this garden neglected?" and
    # "how much practice is left before it recovers?", with no clock-driven job
    # and no writing on a read: see `GardenService.care_for`.
    last_practised_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: Finished sessions since the last long gap, saturating at the recovery
    #: target. Below the target means the garden is still coming back.
    care_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # -- streak chests ------------------------------------------------------
    #: Chests earned and not opened yet.
    chests: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    #: Every chest ever earned. Chests owed are recomputed from the practised
    #: days and only the difference is paid, so a day is never paid twice.
    chests_earned: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="garden")
    items: Mapped[list["GardenItem"]] = relationship(
        back_populates="garden", cascade="all, delete-orphan"
    )
    inventory: Mapped[list["GardenInventory"]] = relationship(
        back_populates="garden", cascade="all, delete-orphan"
    )
    owned_chests: Mapped[list["OwnedChest"]] = relationship(
        back_populates="garden", cascade="all, delete-orphan"
    )


class GardenItem(Base):
    """One thing placed in the scene.

    There is no grid: ``x`` and ``y`` are fractions of the scene (0–1), so a
    layout survives being drawn at any size, on any screen. ``z`` is the paint
    order, which is what lets a koi sit on top of a pond.
    """

    __tablename__ = "garden_items"
    __table_args__ = (
        UniqueConstraint("user_id", "client_id", name="uq_garden_items_user_id_client_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    #: The id the device gave an item it placed while offline. Later queued
    #: operations on that item can only name it this way, because the server id
    #: did not exist yet when they were recorded.
    client_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("gardens.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    scale: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    z: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    plant_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("plants.id", ondelete="RESTRICT"), nullable=False
    )
    planted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    #: Placed from the inventory rather than bought: taking it out of the
    #: scene puts it back there instead of refunding bamboo.
    from_inventory: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa_false()
    )

    garden: Mapped[Garden] = relationship(back_populates="items")
    plant: Mapped[Plant] = relationship(lazy="joined")


class GardenInventory(Base):
    """Items someone owns but has not put in the scene: chest drops, so far."""

    __tablename__ = "garden_inventory"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("gardens.user_id", ondelete="CASCADE"), primary_key=True
    )
    plant_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("plants.id", ondelete="RESTRICT"), primary_key=True
    )
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    garden: Mapped[Garden] = relationship(back_populates="inventory")


class OwnedChest(Base):
    """Chests someone has been given and not opened yet, per kind
    (``data/chests.json``): the one given for practice, so far.

    The streak chest is counted on the garden row instead (``Garden.chests``),
    next to the total ever earned that keeps a streak from paying twice.
    ``chest_id`` is not a foreign key: the kinds of chest live in a file.
    """

    __tablename__ = "owned_chests"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("gardens.user_id", ondelete="CASCADE"), primary_key=True
    )
    chest_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    garden: Mapped[Garden] = relationship(back_populates="owned_chests")


class PracticeDay(Base):
    """One learner's streak practice on one of their local days.

    A day counts once it has a perfect practice or enough half-right ones
    (see ``GardenService.record_streak``). Kept per day rather than as a
    running counter because practices played offline arrive late and out of
    order: a late one can still fill in a day that was missing.
    """

    __tablename__ = "practice_days"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    #: The learner's local date, from the offset their device reported.
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    perfect: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qualifying: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: Flash cards rated, which are paid up to a number a day.
    cards: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    #: Karuta rounds finished, which are paid up to a number a day (``app.services.karuta``).
    karuta: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    #: Bamboo games paid, up to ``game_bamboo_per_day`` (``app.services.game_service``).
    game_bamboo: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class ChestDrop(Base):
    """One thing that came out of an opened chest: a garden item or a card.

    A chest that drops several things writes one row for each.
    """

    __tablename__ = "chest_drops"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: The garden item dropped; null for a card.
    plant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("plants.id", ondelete="RESTRICT"), nullable=True
    )
    #: The card dropped (``UserCard.card_id``); null for a garden item.
    card_id: Mapped[str | None] = mapped_column(String(64))
    rarity: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Which kind of chest it came from (``data/chests.json``).
    chest: Mapped[str] = mapped_column(
        String(32), nullable=False, default="streak", server_default="streak"
    )
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class UserCard(Base):
    """Copies of one collectible card at one rarity that a user owns.

    A card (a kanji, for now) is not tied to a rarity: any copy of it can be
    of any rarity, and combining ``card_combine_count`` copies of one rarity
    makes one copy of the next. ``card_id`` names the card in its source
    (``kanji:一``), so new kinds of card need no new table.
    """

    __tablename__ = "user_cards"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    card_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    rarity: Mapped[str] = mapped_column(String(16), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: When the first copy at this rarity arrived.
    first_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class PracticeCardClaim(Base):
    """How many cards of one kanji a learner has claimed for practising it.

    Practice earns a common card of a kanji for every
    ``practice_card_answers`` right answers on words written with it
    (``app.services.practice_cards``). What has been earned is counted from
    ``answer_events`` whenever it is asked for; this row only remembers how
    many of those cards were handed out already, so each is claimed once.
    """

    __tablename__ = "practice_card_claims"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    #: The card (``UserCard.card_id``), ``kanji:一``.
    card_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    claimed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CardSetReward(Base):
    """One tier of one set of cards that has paid its reward
    (``app.services.card_sets``), so it never pays twice."""

    __tablename__ = "card_set_rewards"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    #: ``<course slug>/<lesson key>`` (``CardDefinition.set_key``).
    set_key: Mapped[str] = mapped_column(String(200), primary_key=True)
    #: ``gathered``, ``polished`` or ``mastered``.
    tier: Mapped[str] = mapped_column(String(16), primary_key=True)
    claimed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class CardWish(Base):
    """A wanted card claimed: the card a learner's day wanted, earned by
    practising its words that day (``app.services.card_wish``). Only claims are
    kept; which card a day wants is worked out, never stored."""

    __tablename__ = "card_wishes"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    #: The learner's local date.
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    card_id: Mapped[str] = mapped_column(String(64), nullable=False)
    claimed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


# --------------------------------------------------------------------------
# Offline sync
# --------------------------------------------------------------------------
class SyncReceipt(Base):
    """One operation a device queued offline, as the server dealt with it.

    This table is what makes sync safe to retry. A device that loses the
    response to a sync it sent cannot know which of its operations landed, so it
    simply sends them all again; the server finds each one here by
    ``(user_id, op_id)`` and answers with the stored outcome instead of
    applying it a second time. Without it, a flaky connection would pay out
    bamboo twice.

    Rejected operations are stored too, so a retry is rejected the same way
    rather than given a second chance under different circumstances.
    """

    __tablename__ = "sync_receipts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    #: Generated on the device when the operation was queued.
    op_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    #: ``applied`` or ``rejected``.
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    #: What the device is told about this operation — the same on every replay.
    result: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    #: When the device says it recorded the operation.
    client_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class UserPreference(Base):
    """One thing an account chose in the app (``app.models.preference``)."""

    __tablename__ = "user_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    #: When a device changed it; the newest change wins.
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WordProposalState(str, enum.Enum):
    #: Waiting to be sent.
    queued = "queued"
    #: Under review in KanjiBase.
    open = "open"
    #: KanjiBase has the word; the learner has not said yet whose text to keep.
    accepted = "accepted"
    rejected = "rejected"
    #: Answered: linked, or left as it is.
    settled = "settled"


class WordProposal(Base):
    """A deck's word KanjiBase lacked when it was added, and what became of it there."""

    __tablename__ = "word_proposals"

    vocab_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("vocab_items.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: The word's id in KanjiBase. Ours to choose for a new one, so a proposal
    #: whose answer was lost can be found again.
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    proposal_id: Mapped[int | None] = mapped_column(Integer)
    state: Mapped[WordProposalState] = mapped_column(
        Enum(WordProposalState, name="word_proposal_state", native_enum=False, length=16), nullable=False, index=True
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class FavouriteItem(Base):
    """A word or kanji a learner starred (``app.exercises.items``).

    No foreign key: it names the item in any deck, and outlives them. One whose
    star was taken off stays, so an older change arriving late cannot bring it back.
    """

    __tablename__ = "favourite_items"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    item: Mapped[str] = mapped_column(String(100), primary_key=True)
    starred: Mapped[bool] = mapped_column(Boolean, nullable=False)
    #: When a device changed it; the newest change wins.
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class GameSession(Base):
    """A game's session on the external API: the items dealt, the questions
    asked with their answer keys, and the answers. Paid once, when finished."""

    __tablename__ = "game_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("personal_tokens.id", ondelete="SET NULL")
    )
    app: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: ``app.models.game.GameState``; never sent as it is, it holds the keys.
    state: Mapped[dict] = mapped_column(JSONB, nullable=False)
    #: What finishing paid and changed, sent again to a repeated finish.
    result: Mapped[dict | None] = mapped_column(JSONB)


class PersonalToken(Base):
    """A key an outside app (a game, a script) acts for its owner with, on the
    external API only. Only a hash of the key is kept; it is shown once."""

    __tablename__ = "personal_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    #: Names the app in what it records (``source = "game:<app>"``).
    app: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(32)), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ConnectRequest(Base):
    """A game asking to be connected to an account (the device-code flow): the
    learner approves it by its user code, the game collects its token once."""

    __tablename__ = "connect_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    #: Only a hash: the device code is what collects the token.
    device_code_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    #: Without its dash, upper case.
    user_code: Mapped[str] = mapped_column(String(8), nullable=False, unique=True)
    app: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(32)), nullable=False)
    #: ``pending``, ``approved``, ``denied`` or ``collected``.
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Who approved or denied it.
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    #: The token approving made; its key is set when the game collects it.
    token_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("personal_tokens.id", ondelete="SET NULL")
    )


class GameItem(Base):
    """What an account owns of an app's shop (``data/game-catalogs/<app>.json``)."""

    __tablename__ = "game_items"
    __table_args__ = (UniqueConstraint("user_id", "app", "item", name="uq_game_items_user_id_app_item"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    app: Mapped[str] = mapped_column(String(32), nullable=False)
    item: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class GameReceipt(Base):
    """A purchase or a use, by the id the game gave it: sent again, it gets
    the first result back and changes nothing."""

    __tablename__ = "game_receipts"
    __table_args__ = (
        UniqueConstraint("user_id", "app", "kind", "request_id", name="uq_game_receipts_request"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    app: Mapped[str] = mapped_column(String(32), nullable=False)
    #: ``purchase`` or ``use``.
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    request_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    item: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class GameSave(Base):
    """A game's own save for an account: read by nothing on the server."""

    __tablename__ = "game_saves"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    app: Mapped[str] = mapped_column(String(32), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


# --------------------------------------------------------------------------
# Statistics
# --------------------------------------------------------------------------
class AnswerEvent(Base):
    """One graded answer: the raw material of every statistic.

    Written by ``StatsRecorder`` wherever the server grades — practice synced
    from a device, and each question of a test — and never changed afterwards.
    The word is a snapshot (``word``, ``reading``, ``meaning``) rather than a
    foreign key, because words are replaced by a library resync and decks get
    deleted, and a learner's history should outlive both.
    """

    __tablename__ = "answer_events"
    __table_args__ = (
        CheckConstraint("credit >= 0 AND credit <= 1", name="ck_answer_events_credit"),
        Index("ix_answer_events_user_id_answered_at", "user_id", "answered_at"),
        Index("ix_answer_events_kanji", "kanji", postgresql_using="gin"),
        Index("ix_answer_events_test_id_question_id", "test_id", "question_id"),
        Index("ix_answer_events_user_id_item_skill", "user_id", "item", "skill"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    #: When it was answered: for synced practice, the device's time clamped the
    #: way the sync clamps it; for a test, when the paper was handed in.
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    #: ``practice``, ``homework``, ``test`` or ``game``.
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Which game, for ``source = "game"``.
    app: Mapped[str | None] = mapped_column(String(32))
    #: Groups the answers of one session: the sync operation's id, or a fresh
    #: id per handed-in test.
    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    deck_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("decks.id", ondelete="SET NULL"), index=True
    )
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("assignments.id", ondelete="SET NULL"), index=True
    )
    test_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tests.id", ondelete="SET NULL")
    )
    question_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("test_questions.id", ondelete="SET NULL"), index=True
    )
    #: The exercise's generator key, or ``test``.
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    #: The word asked. No foreign key: the row may be gone by the time anyone
    #: reads this. ``kb_entity_id`` names the same KanjiBase word in any deck.
    vocab_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    kb_entity_id: Mapped[str | None] = mapped_column(String(64))
    #: What the answer was about (``app.exercises.items``), the same in every
    #: deck, and what it trained (``Exercise.skill``). Null for a test.
    item: Mapped[str | None] = mapped_column(Text)
    skill: Mapped[str | None] = mapped_column(String(16))
    #: Whether the learner marked it themselves.
    self_graded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa_false()
    )
    #: ``False``: too weak to tell what is known (a pick between two,
    #: ``app.exercises.evidence``); kept for the statistics, left out of the schedule.
    moves_schedule: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    #: The word (a test: the question's prompt), its reading and its meaning
    #: (a test: the model answer, and the note under the prompt).
    word: Mapped[str] = mapped_column(Text, nullable=False)
    reading: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    meaning: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    #: Every kanji in the word; empty for a word written in kana.
    kanji: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    #: The kanji the mistake falls on. Empty when the answer was right.
    blamed: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    #: The server's grade, 0..1 (½ for one character off).
    credit: Mapped[float] = mapped_column(Float, nullable=False)
    #: What was typed or picked.
    given: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    #: Kinds of mistake (``app.services.mistakes.MISTAKE_KINDS``).
    mistakes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    #: A wrong choice: the word the picked option belongs to.
    confused_with: Mapped[str | None] = mapped_column(Text)


class ItemSchedule(Base):
    """How well a learner knows one item in one skill (``app.services.fsrs``).

    Worked out from ``answer_events`` and ``imported_reviews`` and nothing
    else, so it can be thrown away and made again at any time (``ScheduleService``).
    """

    __tablename__ = "item_schedules"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    #: As in ``AnswerEvent``.
    item: Mapped[str] = mapped_column(Text, primary_key=True)
    skill: Mapped[str] = mapped_column(String(16), primary_key=True)
    stability: Mapped[float] = mapped_column(Float, nullable=False)
    difficulty: Mapped[float] = mapped_column(Float, nullable=False)
    last_reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviews: Mapped[int] = mapped_column(Integer, nullable=False)
    lapses: Mapped[int] = mapped_column(Integer, nullable=False)


class ImportedReview(Base):
    """One review of a card in another program (Anki), as an answer about an item.

    Kept apart from ``answer_events``: it says what the learner knows, so the
    schedule counts it, but it was not practice here, which is what the
    statistics, rewards and streaks are about.
    """

    __tablename__ = "imported_reviews"
    __table_args__ = (Index("ix_imported_reviews_user_id_item_skill", "user_id", "item", "skill"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    #: Anki's id of the review, the same in every export, so importing again adds only what is new.
    review_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    #: As in ``AnswerEvent``.
    item: Mapped[str] = mapped_column(Text, nullable=False)
    skill: Mapped[str] = mapped_column(String(16), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    credit: Mapped[float] = mapped_column(Float, nullable=False)


class ScheduleBuild(Base):
    """With which version of the algorithm a learner's whole schedule was made."""

    __tablename__ = "schedule_builds"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)


class QuizSessionRow(Base):
    """A quiz being taken (``app.models.quiz.QuizSession``), answer key included."""

    __tablename__ = "quiz_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    #: Null for a guest's.
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    state: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
