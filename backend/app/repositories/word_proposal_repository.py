"""Words suggested to KanjiBase, and giving a deck's word its KanjiBase name."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import NamedTuple

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.db.models import DeckKind, WordProposalState


class Suggested(NamedTuple):
    proposal: models.WordProposal
    word: models.VocabItem


class Waiting(NamedTuple):
    proposal: models.WordProposal
    word: models.VocabItem
    deck_id: uuid.UUID
    deck_title: str


class WordProposalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def flush(self) -> None:
        await self._session.flush()

    async def commit(self) -> None:
        await self._session.commit()

    async def add(self, *, vocab_id: uuid.UUID, user_id: uuid.UUID, entity_id: str, state: WordProposalState) -> None:
        self._session.add(models.WordProposal(vocab_id=vocab_id, user_id=user_id, entity_id=entity_id, state=state))
        await self._session.flush()

    async def of_word(self, vocab_id: uuid.UUID) -> models.WordProposal | None:
        return await self._session.get(models.WordProposal, vocab_id)

    async def in_state(self, *states: WordProposalState) -> list[Suggested]:
        """Oldest first."""
        rows = await self._session.execute(
            select(models.WordProposal, models.VocabItem)
            .join(models.VocabItem, models.VocabItem.id == models.WordProposal.vocab_id)
            .where(models.WordProposal.state.in_(states))
            .order_by(models.WordProposal.created_at, models.WordProposal.vocab_id)
        )
        return [Suggested(*row) for row in rows]

    async def sent_since(self, user_id: uuid.UUID, since: datetime) -> int:
        row = models.WordProposal
        count = select(func.count()).select_from(row).where(row.user_id == user_id, row.sent_at >= since)
        return int(await self._session.scalar(count) or 0)

    async def unsettled(self, user_id: uuid.UUID) -> list[Waiting]:
        rows = await self._session.execute(
            select(models.WordProposal, models.VocabItem, models.Deck.id, models.Deck.title)
            .join(models.VocabItem, models.VocabItem.id == models.WordProposal.vocab_id)
            .join(models.DeckKanji, models.DeckKanji.id == models.VocabItem.deck_kanji_id)
            .join(models.Deck, models.Deck.id == models.DeckKanji.deck_id)
            .where(models.WordProposal.user_id == user_id, models.WordProposal.state != WordProposalState.settled)
            .order_by(models.WordProposal.created_at, models.WordProposal.vocab_id)
        )
        return [Waiting(*row) for row in rows]

    async def own_word(self, user_id: uuid.UUID, vocab_id: uuid.UUID) -> models.VocabItem | None:
        """A word in an imported deck of this user's, locked until the transaction ends."""
        return await self._session.scalar(
            select(models.VocabItem)
            .join(models.DeckKanji, models.DeckKanji.id == models.VocabItem.deck_kanji_id)
            .join(models.Deck, models.Deck.id == models.DeckKanji.deck_id)
            .where(
                models.VocabItem.id == vocab_id,
                models.Deck.owner_id == user_id,
                models.Deck.kind == DeckKind.personal,
            )
            .with_for_update(of=models.VocabItem)
        )

    # -- the word's name in what learners did ----------------------------------
    async def used_names(self, items: list[str]) -> set[str]:
        """Those anybody answered or starred."""
        used: set[str] = set()
        for row in (models.AnswerEvent, models.ImportedReview, models.FavouriteItem):
            used.update(await self._session.scalars(select(row.item).where(row.item.in_(items)).distinct()))
        return used

    async def rename_answers(self, old: str, new: str, entity_id: str | None) -> dict[uuid.UUID, set[str]]:
        """Everybody's answers about ``old``, also those brought from Anki,
        become answers about ``new``, KanjiBase's word if it is one.
        Returns the skills they answered in, per learner."""
        event = models.AnswerEvent
        rows = await self._session.execute(
            update(event).where(event.item == old).values(item=new, kb_entity_id=entity_id).returning(event.user_id, event.skill)
        )
        skills: dict[uuid.UUID, set[str]] = {}
        review = models.ImportedReview
        imported = await self._session.execute(
            update(review).where(review.item == old).values(item=new).returning(review.user_id, review.skill)
        )
        for user_id, skill in [*rows, *imported]:
            skills.setdefault(user_id, set())
            if skill is not None:
                skills[user_id].add(skill)
        return skills

    async def forget_schedules(self, item: str) -> None:
        await self._session.execute(delete(models.ItemSchedule).where(models.ItemSchedule.item == item))

    async def take_stars(self, item: str) -> list[models.FavouriteItem]:
        """Everybody's marks on an item, taken out of the table."""
        rows = list(await self._session.scalars(select(models.FavouriteItem).where(models.FavouriteItem.item == item)))
        for row in rows:
            await self._session.delete(row)
        await self._session.flush()
        return rows
