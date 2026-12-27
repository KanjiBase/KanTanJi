"""What the card collection reads besides the cards themselves."""

from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models


class CardRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def stability_by_character(self, user_id: uuid.UUID) -> dict[str, float]:
        """Per character, how long the user's best memory of it lasts: of the
        kanji itself, or of any word written with it, in any skill.

        A word is named by its KanjiBase id or by its row (``app.exercises.items``);
        its characters come from any row of it, since a word's surface is the
        same in every deck. A word whose rows are all gone counts for nothing.
        """
        schedule = models.ItemSchedule
        rows = await self._session.execute(
            select(schedule.item, func.max(schedule.stability))
            .where(schedule.user_id == user_id)
            .group_by(schedule.item)
        )
        best: dict[str, float] = {}
        words: dict[str, float] = {}
        for item, stability in rows:
            kind, _, key = item.partition(":")
            if kind == "kanji":
                _keep_best(best, key, stability)
            elif kind == "word":
                words[key] = stability
        for key, surface in await self._surfaces(list(words)):
            for character in set(surface):
                _keep_best(best, character, words[key])
        return best

    async def _surfaces(self, keys: list[str]) -> list[tuple[str, str]]:
        """(key, surface) of each word key found, by KanjiBase id or row id."""
        if not keys:
            return []
        vocab = models.VocabItem
        row_ids = [parsed for parsed in map(_as_uuid, keys) if parsed is not None]
        matches = [vocab.kb_entity_id.in_(keys)]
        if row_ids:
            matches.append(vocab.id.in_(row_ids))
        found: dict[str, str] = {}
        for row_id, kb_id, surface in await self._session.execute(
            select(vocab.id, vocab.kb_entity_id, vocab.surface).where(or_(*matches))
        ):
            for key in (kb_id, str(row_id)):
                if key is not None:
                    found.setdefault(key, surface)
        return [(key, found[key]) for key in keys if key in found]


def _keep_best(best: dict[str, float], key: str, stability: float) -> None:
    if stability > best.get(key, -1.0):
        best[key] = stability


def _as_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None
