"""Keeping what was learned about a word when its name changes.

``exercises.items.ref_of`` names a word by its KanjiBase id once it has one, and
by its row until then. Linking a word to KanjiBase therefore renames it in
everything that names items: without this, progress on it would start over.
"""

from __future__ import annotations

from app.repositories.favourite_repository import FavouriteRepository
from app.repositories.word_proposal_repository import WordProposalRepository
from app.services.schedule_service import ScheduleService


class ItemNames:
    def __init__(
        self, words: WordProposalRepository, schedules: ScheduleService, favourites: FavouriteRepository
    ) -> None:
        self._words = words
        self._schedules = schedules
        self._favourites = favourites

    async def linked(self, word_id: str, entity_id: str) -> None:
        """For everybody who practised or starred the word, not only its owner."""
        old, new = f"word:{word_id}", f"word:{entity_id}"
        skills = await self._words.rename_answers(old, new, entity_id)
        await self._words.forget_schedules(old)
        # Worked out again from the answers, which may include some given in a course.
        for user_id, answered in sorted(skills.items()):
            await self._schedules.answered(user_id, {(new, skill) for skill in answered})
        for star in await self._words.take_stars(old):
            await self._favourites.set_if_newer(star.user_id, new, star.starred, star.changed_at)
