"""Cards earned by practising: a common card of a kanji for every
``practice_card_answers`` (10) right answers on words written with it.

Counted from the statistics (``answer_events``) whenever it is asked for, so
nothing has to happen at the moment of answering. Practice done offline earns
its cards once it syncs, and practice that syncs late or out of order counts
all the same. ``practice_card_claims`` only remembers how many of each kanji's
cards were handed out already, so each card is claimed once; claiming adds
them to the collection.

What counts:

* an exercise answered with full credit, practised on its own or as homework.
  Half a point (one character off) does not, and neither does a test's
  question or a flash card, which the learner marks themselves;
* every kanji of the word once: 学生 right counts for 学 and for 生;
* only kanji that are cards (the pool: the kanji KanjiBase's courses teach).
  A kanji that joins the pool later brings its past answers with it, and so
  does a learner's practice from before this existed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db import models
from app.models.garden import Rarity
from app.services.card_service import RARITY_ORDER, CardError, CardService
from app.services.cards import CardDefinition, KanjiBaseCards, split_card_id

#: A test's mode in ``answer_events`` (``quiz_service.TEST_MODE``, not imported:
#: the quiz service imports far more than this needs).
TEST_MODE = "test"
#: Full credit; ½ is one character off.
FULL_CREDIT = 1.0
#: The rarity of a card earned by practice.
RARITY: Rarity = RARITY_ORDER[0]


@dataclass
class ClaimedCard:
    card: CardDefinition
    #: Copies of it claimed at once (a kanji practised for a long time can
    #: have several waiting).
    count: int
    #: The user had no copy of this card at all before.
    new: bool


class PracticeCards:
    def __init__(self, session: AsyncSession, cards: CardService, settings: Settings) -> None:
        self._session = session
        self._cards = cards
        self._settings = settings

    @property
    def every(self) -> int:
        """Right answers per card."""
        return max(1, self._settings.practice_card_answers)

    async def right_answers(self, user_id: uuid.UUID) -> dict[str, int]:
        """Per kanji, the user's right answers on words written with it."""
        kanji = func.unnest(models.AnswerEvent.kanji).label("kanji")
        each = (
            select(kanji)
            .where(
                models.AnswerEvent.user_id == user_id,
                models.AnswerEvent.mode != TEST_MODE,
                models.AnswerEvent.credit >= FULL_CREDIT,
                ~models.AnswerEvent.self_graded,
                # A pick between two proves nothing (app.exercises.evidence).
                models.AnswerEvent.moves_schedule,
            )
            .subquery()
        )
        rows = await self._session.execute(select(each.c.kanji, func.count()).group_by(each.c.kanji))
        return {character: count for character, count in rows}

    async def waiting(self, user_id: str) -> dict[str, int]:
        """Cards earned and not claimed yet, by card id, in the pool's order."""
        owner = _uuid(user_id)
        right = await self.right_answers(owner)
        if not right:
            return {}
        claimed = {
            row.card_id: row.claimed
            for row in await self._session.scalars(
                select(models.PracticeCardClaim).where(models.PracticeCardClaim.user_id == owner)
            )
        }
        out: dict[str, int] = {}
        for card in await self._cards.pool():
            parts = split_card_id(card.id)
            if not parts or parts[0] != KanjiBaseCards.kind:
                continue
            due = right.get(parts[1], 0) // self.every - claimed.get(card.id, 0)
            if due > 0:
                out[card.id] = due
        return out

    async def claim(self, user_id: str) -> list[ClaimedCard]:
        """Every card waiting, added to the collection; nothing when none is."""
        owner = _uuid(user_id)
        # One claim at a time for a user: two sent at once would otherwise
        # both find the same cards waiting and add them twice.
        await self._session.execute(
            select(models.User.id).where(models.User.id == owner).with_for_update()
        )
        waiting = await self.waiting(user_id)
        if not waiting:
            return []
        had = {view.card.id for view in (await self._cards.collection(user_id)).cards if view.copies}
        pool = {card.id: card for card in await self._cards.pool()}
        claimed: list[ClaimedCard] = []
        for card_id, count in waiting.items():
            await self._cards.add(owner, card_id, RARITY, count)
            row = await self._session.get(models.PracticeCardClaim, (owner, card_id))
            if row is None:
                self._session.add(models.PracticeCardClaim(user_id=owner, card_id=card_id, claimed=count))
            else:
                row.claimed += count
            claimed.append(ClaimedCard(pool[card_id], count, new=card_id not in had))
        await self._session.flush()
        return claimed


def _uuid(user_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(user_id))
    except ValueError as exc:
        raise CardError("Not signed in.") from exc
