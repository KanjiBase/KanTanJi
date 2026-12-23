"""An exercise on chosen characters or words; done once each word was right."""

from __future__ import annotations

import uuid

from pydantic import ConfigDict, Field

from app.db import models
from app.exercises.base import GeneratorContext
from app.exercises.items import ref_of
from app.exercises.registry import get_exercise
from app.models.deck import Deck, VocabItem
from app.models.selection import WordSelection
from app.repositories.deck_repository import public_id
from app.steps.base import Place, Records, StepError, StepKind, StepProgress


class ExerciseSettings(WordSelection):
    model_config = ConfigDict(extra="forbid")

    #: ``app.exercises``; ``None``: whichever the student likes.
    mode: str | None = Field(default=None, max_length=32)
    #: The exercise's switches that are on.
    options: dict[str, bool] = Field(default_factory=dict, max_length=20)
    #: How many questions at a time (``None``: as many as practice has).
    question_count: int | None = Field(default=None, ge=1, le=100)


def words_asked(deck: Deck, settings: ExerciseSettings) -> list[VocabItem]:
    exercise = get_exercise(settings.mode) if settings.mode else None
    if exercise is None:
        return deck.vocab_in(settings)
    return exercise.pool(deck, GeneratorContext(words=settings))


class ExerciseStep(StepKind[ExerciseSettings]):
    key = "exercise"
    Settings = ExerciseSettings

    async def columns(self, given, place: Place) -> dict:
        settings = ExerciseSettings.model_validate(self.checked_settings(given.settings))
        exercise = get_exercise(settings.mode) if settings.mode else None
        if settings.mode and (exercise is None or not exercise.offline):
            raise StepError("That exercise does not exist.")
        settings.options = {
            key: True for key, on in settings.options.items() if on and exercise and key in exercise.options
        }
        deck = await self._deck(given.deck_id, place)
        if settings.lesson_keys:
            if await place.decks.unknown_lessons(deck, settings.lesson_keys):
                raise StepError(f"Some of the chosen lessons are not in {deck.title}.")
            settings.lesson_keys = list(dict.fromkeys(settings.lesson_keys))
        if settings.characters or settings.word_ids:
            if not words_asked(await place.decks.load(deck), settings):
                raise StepError(f"{deck.title} has no such words.")
        return {
            "title": given.title.strip(),
            "deck_id": deck.id,
            "settings": self.checked_settings(settings.model_dump()),
        }

    async def _deck(self, deck_id: str | None, place: Place) -> models.Deck:
        """A course, or a deck of the teacher's own. A course no longer offered
        is refused unless the class had it already."""
        deck = await place.decks.resolve(deck_id or "")
        if deck is None or not (
            deck.kind is models.DeckKind.library or deck.owner_id == place.room.teacher_id
        ):
            raise StepError("A class can study courses and decks you own.")
        if deck.archived_at is not None and deck.id not in place.kept_decks:
            raise StepError(f"{deck.title} is no longer offered.")
        return deck

    def shown(self, step) -> dict:
        return {
            "title": step.title,
            "deck_id": public_id(step.deck),
            "deck_title": step.deck.title,
            "deck_titles": dict(step.deck.titles or {}),
            "available": step.deck.archived_at is None,
        }

    async def progress(self, steps, learners, records: Records) -> dict[uuid.UUID, StepProgress]:
        """Of the words it asks, wherever they were answered right: in the
        exercise it names, else in any. None for a deck that is gone or has no
        such words."""
        asked = {step.id: words for step in steps if (words := await self._words(step, records))}
        known = await records.curricula.words_known(learners, {ref for words in asked.values() for ref in words})
        progress = {}
        for step in steps:
            if step.id not in asked:
                continue
            words, mode = asked[step.id], self.settings_of(step).mode
            right = {
                one: {ref for ref, by in theirs.items() if mode is None or mode in by} & words.keys()
                for one, theirs in known.items()
            }
            progress[step.id] = StepProgress(
                total=len(words),
                done={one: len(refs) for one, refs in right.items() if refs},
                words=words,
                right=right,
            )
        return progress

    async def _words(self, step: models.Step, records: Records) -> dict[str, str]:
        """Each word it asks (``ref_of``) and its row."""
        deck = await records.deck(step.deck)
        if deck is None:
            return {}
        return {str(ref_of(word)): word.id for word in words_asked(deck, self.settings_of(step))}

    def copied(self, step, copies) -> dict:
        return {**super().copied(step, copies), "deck_id": step.deck_id}
