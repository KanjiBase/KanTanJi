"""Question generation contract.

A generator turns a deck into a list of questions. Adding a new exercise type
means writing one class here and registering it in ``registry.py``; nothing else
in the app changes.

Two answer types are supported:

``choice``
    The learner picks one of several options (see ``TangoToImiGenerator``).
``text``
    The learner types the answer, which is graded against ``expected_text``
    (see ``TangoToReadingGenerator``).
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, ClassVar, Literal, Protocol, runtime_checkable

from app.models.deck import Deck, RubySegment, VocabItem
from app.services.kana import DiffCell

if TYPE_CHECKING:  # answer_matching imports this module
    from app.services.answer_matching import AcceptedAnswer, WordReading

AnswerType = Literal["choice", "text"]

#: Full credit, and the partial credit given when the answer is one character off.
FULL_CREDIT = 1.0
PARTIAL_CREDIT = 0.5


def credit_for(distance: int) -> float:
    """Credit for a typed reading that is ``distance`` edits from the answer.

    Exactly one character off -- a substitution, a missing kana or one too many
    -- still earns half a point. Shared by live grading and by the re-grading of
    sessions a device played offline, so the two cannot disagree.
    """
    return FULL_CREDIT if distance == 0 else PARTIAL_CREDIT if distance == 1 else 0.0


@dataclass
class QuestionOption:
    id: str
    text: str
    #: Furigana for an option that is a Japanese word (meaning → word), shown
    #: once the question has been answered.
    segments: list[RubySegment] | None = None
    #: A teacher's test: why this option is wrong. Server-side only until the
    #: paper is in (``OptionPublic`` has no such field).
    note: str = ""


@dataclass
class GeneratedQuestion:
    """A question, its answer key (which stays server-side) and its answer state."""

    id: str
    prompt: VocabItem
    answer_type: AnswerType = "choice"
    #: What the learner is shown: the word (``word``), or only its meaning
    #: (``meaning``, for meaning → word), in which case the word is the answer
    #: and must stay hidden.
    prompt_kind: Literal["word", "meaning"] = "word"
    #: The meaning shown, for a ``meaning`` prompt.
    prompt_meaning: str | None = None

    # choice questions
    options: list[QuestionOption] = field(default_factory=list)
    correct_option_id: str | None = None

    # text questions
    expected_text: str | None = None
    #: A teacher's typed question may accept more than the model answer: its
    #: kana form, and further answers, plain or regular expressions.
    kana_answer: str | None = None
    accepted_answers: list[AcceptedAnswer] = field(default_factory=list)
    #: How the answer is typed: ``kana`` turns romaji into kana as you type;
    #: ``text`` is a plain box, for answers in Latin letters.
    typed_input: Literal["kana", "text"] = "kana"
    #: Word → reading, for a word written the same as another in the deck:
    #: every reading, the word's own first (十分: じゅっぷん, じゅうぶん). All
    #: are right, and all are shown once it is answered. Empty otherwise.
    readings: list[WordReading] = field(default_factory=list)

    #: What the question is worth. Generated exercises use 1; a teacher can
    #: weight the questions in a hand-written test.
    points: float = 1.0

    # answer state
    answered: bool = False
    answered_option_id: str | None = None
    answered_text: str | None = None
    #: How well it was answered, independent of weighting: 1, 0.5 or 0.
    credit: float = 0.0
    diff: list[DiffCell] = field(default_factory=list)
    #: The right answer shown after a typed answer is graded: the accepted
    #: form it was compared with. ``None`` means the model answer.
    shown_answer: str | None = None

    @property
    def score(self) -> float:
        """Credit scaled by what the question is worth."""
        return self.credit * self.points

    @property
    def is_answered(self) -> bool:
        return self.answered

    @property
    def is_correct(self) -> bool:
        return self.credit >= FULL_CREDIT

    @property
    def is_partially_correct(self) -> bool:
        return 0 < self.credit < FULL_CREDIT


@dataclass
class GeneratorContext:
    """Everything a generator needs beyond the deck itself."""

    question_count: int
    choice_count: int
    rng: random.Random = field(default_factory=random.Random)
    #: Course decks: draw only from these lessons (``None`` = all of them)...
    lesson_keys: list[str] | None = None
    #: ...and only words up to this importance level (``None`` = every word).
    max_level: int | None = None
    #: Which language's meaning to ask with. ``None`` = the primary one.
    language: str | None = None
    #: Only words with at least one of these tags (``None`` = any word).
    labels: list[str] | None = None
    #: Meaning → word, written: a word written with kanji must be typed with
    #: them (its reading no longer counts). Words without kanji are unaffected.
    require_kanji: bool = False


@runtime_checkable
class QuestionGenerator(Protocol):
    key: ClassVar[str]
    label: ClassVar[str]
    description: ClassVar[str]
    answer_type: ClassVar[AnswerType]

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]: ...


def new_question_id() -> str:
    return uuid.uuid4().hex[:12]


def usable_vocab(deck: Deck, context: GeneratorContext | None = None) -> list[VocabItem]:
    """The words an exercise may ask about.

    The same rule the device applies (``deckVocab`` in
    ``frontend/src/offline/generators.ts``) and the one synced sessions are
    re-graded against (``sync_service._eligible``): within the chosen lessons
    and importance level, and with a meaning in the chosen language.
    """
    language = context.language if context else None
    pool = deck.vocab_in(context.lesson_keys, context.max_level, context.labels) if context else deck.vocab
    return [item for item in pool if item.meaning_in(language) and item.surface]


def lesson_lookup(deck: Deck) -> Callable[[VocabItem], str | None]:
    """Which lesson each word is taught in (``None`` in a deck without lessons)."""
    lessons = {item.id: entry.lesson_of(item) for entry in deck.entries for item in entry.vocab}
    return lambda item: lessons.get(item.id)
