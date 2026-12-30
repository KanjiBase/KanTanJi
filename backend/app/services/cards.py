"""Collectible cards: what a card is, and where the cards come from.

A card is identified by ``<kind>:<key>``, for instance ``kanji:一``. A
**source** knows one kind of card: which cards there are to collect (the
*pool*, what a chest can drop) and how to describe any card of its kind, also
one that has left the pool since someone collected it. The collection page,
the chests and the combining all go through :func:`card_sources`, so a new
kind of card (KanjiBase's words, radicals…) is one more source added there,
with no change to the tables or to the rest of the code.

Rarity is not part of a card. Any copy can be of any rarity; ``UserCard``
counts the copies per rarity.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.db.models import DeckKind


@dataclass(frozen=True)
class CardDefinition:
    #: ``<kind>:<key>``, what ``UserCard.card_id`` stores.
    id: str
    kind: str
    #: What the card shows large: the kanji itself, for a kanji card.
    face: str
    #: Meaning per language, as KanjiBase gives it.
    meanings: dict[str, str] = field(default_factory=dict)
    onyomi: list[str] = field(default_factory=list)
    kunyomi: list[str] = field(default_factory=list)
    #: The course it belongs to, for grouping on the page: the first course
    #: that teaches the kanji. ``None`` for a card no longer in any.
    set: str | None = None
    #: Its set, a lesson of that course: ``<course slug>/<lesson key>``, or the
    #: course's slug alone for a course without lessons. A set of cards
    #: collected together pays a reward (``app.services.card_sets``).
    set_key: str | None = None
    #: That lesson's name, and per language where it has one.
    lesson: str | None = None
    lesson_names: dict[str, str] = field(default_factory=dict)
    #: Its place in the pool, for ordering.
    order: int = 0
    #: Still dropping from chests.
    in_pool: bool = True


class CardSource(Protocol):
    """One kind of card."""

    #: The prefix of its card ids.
    kind: str

    async def pool(self) -> list[CardDefinition]:
        """Every card of this kind there is to collect, in order."""
        ...

    async def describe(self, keys: list[str]) -> dict[str, CardDefinition]:
        """These cards (by the part of the id after the kind), also ones that
        have left the pool. Unknown keys are left out."""
        ...


class KanjiBaseCards:
    """A card for every kanji KanjiBase's courses teach.

    The pool is the kanji of the library decks that are not archived, in course
    order: the course synced first, then lesson by lesson. A kanji that leaves
    every course stays in collections: it is described from the shared kanji
    row, which is never deleted.
    """

    kind = "kanji"

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def pool(self) -> list[CardDefinition]:
        stmt = (
            select(models.Kanji, models.Deck.title, models.Deck.slug, models.DeckLesson)
            .join(models.DeckKanji, models.DeckKanji.kanji_id == models.Kanji.id)
            .join(models.Deck, models.Deck.id == models.DeckKanji.deck_id)
            .outerjoin(models.DeckLesson, models.DeckLesson.id == models.DeckKanji.lesson_id)
            .where(models.Deck.kind == DeckKind.library, models.Deck.archived_at.is_(None))
            .order_by(models.Deck.created_at, models.DeckKanji.position)
        )
        cards: dict[str, CardDefinition] = {}
        for kanji, course, slug, lesson in await self._session.execute(stmt):
            if kanji.character not in cards:
                card = self._card(kanji, course, len(cards), True)
                cards[kanji.character] = replace(
                    card,
                    set_key=f"{slug}/{lesson.key}" if lesson else slug,
                    lesson=lesson.name if lesson else None,
                    lesson_names=dict(lesson.names or {}) if lesson else {},
                )
        return list(cards.values())

    async def describe(self, keys: list[str]) -> dict[str, CardDefinition]:
        if not keys:
            return {}
        rows = await self._session.scalars(select(models.Kanji).where(models.Kanji.character.in_(keys)))
        return {row.character: self._card(row, None, 0, False) for row in rows}

    def _card(self, kanji: models.Kanji, course: str | None, order: int, in_pool: bool) -> CardDefinition:
        return CardDefinition(
            id=f"{self.kind}:{kanji.character}",
            kind=self.kind,
            face=kanji.character,
            meanings=dict(kanji.meanings or {}),
            onyomi=list(kanji.onyomi or []),
            kunyomi=list(kanji.kunyomi or []),
            set=course,
            order=order,
            in_pool=in_pool,
        )


def card_sources(session: AsyncSession) -> list[CardSource]:
    """Every kind of card, in the order the collection shows them.

    To add a kind of card: write a class like :class:`KanjiBaseCards` and add
    it here.
    """
    return [KanjiBaseCards(session)]


def split_card_id(card_id: str) -> tuple[str, str] | None:
    """``kanji:一`` → ``("kanji", "一")``; ``None`` for anything malformed."""
    kind, sep, key = card_id.partition(":")
    return (kind, key) if sep and kind and key else None
