"""The kanji rows every deck shares."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models


async def ensure_kanji_rows(session: AsyncSession, characters: Iterable[str]) -> dict[str, models.Kanji]:
    """The row of each kanji, adding an empty one where there is none.

    An import or a sync running at the same moment may be adding the same
    kanji: the later one waits for the first and uses its rows. Sorted, so that
    two of them can never wait for each other.
    """
    wanted = sorted(set(characters))
    if not wanted:
        return {}
    stmt = select(models.Kanji).where(models.Kanji.character.in_(wanted))
    rows = {row.character: row for row in await session.scalars(stmt)}
    missing = [character for character in wanted if character not in rows]
    if missing:
        await session.execute(
            insert(models.Kanji)
            .values([{"character": character} for character in missing])
            .on_conflict_do_nothing(index_elements=[models.Kanji.character])
        )
        rows = {row.character: row for row in await session.scalars(stmt)}
    return rows
