"""An exercise on chosen characters or words; done once each word was right, and
in homework once its pass mark was reached."""

from __future__ import annotations

import uuid
from typing import Annotated

from pydantic import ConfigDict, Field

from app.db import models
from app.exercises.base import GeneratorContext
from app.exercises.items import ref_of
from app.exercises.registry import get_exercise
from app.models.deck import Deck, VocabItem
from app.models.selection import WordSelection
from app.repositories.deck_repository import public_id
from app.services.deck_io import clean_labels
from app.steps.base import Place, Records, StepError, StepKind, StepProgress


class ExerciseSettings(WordSelection):
    model_config = ConfigDict(extra="forbid")

    #: ``app.exercises``; ``None``: whichever the student likes.
    mode: str | None = Field(default=None, max_length=32)
    #: The exercise's switches that are on.
    options: dict[str, bool] = Field(default_factory=dict, max_length=20)
    #: How many questions at a time (``None``: as many as practice has).
    question_count: int | None = Field(default=None, ge=1, le=100)
    #: In homework: the languages the teacher allows the meanings in; the
    #: student picks among them. ``None``: any its deck has.
    meaning_languages: list[Annotated[str, Field(max_length=16)]] | None = Field(default=None, min_length=1, max_length=50)

    @property
    def words(self) -> WordSelection:
        return WordSelection.model_validate(self.model_dump(include=set(WordSelection.model_fields)))


def words_asked(deck: Deck, settings: ExerciseSettings) -> list[VocabItem]:
    exercise = get_exercise(settings.mode) if settings.mode else None
    if exercise is None:
        return deck.vocab_in(settings)
    return exercise.pool(deck, GeneratorContext(words=settings))


async def _languages(deck: models.Deck, chosen: list[str] | None, place: Place) -> list[str] | None:
    """The languages allowed, in the deck's order. Unless the teacher chose,
    those of the classes; for a class without one, or with one the deck does
    not have, the deck's first, which its courses are written in.
    ``defaultLanguages`` in the app is the same rule."""
    languages = await place.decks.languages_of(deck)
    if not languages and not chosen:
        return None
    if not chosen:
        chosen = [
            room.meaning_language if room.meaning_language in languages else languages[0] for room in place.rooms
        ] or languages[:1]
    if not set(chosen) <= set(languages):
        raise StepError("That deck has no meanings in one of the chosen languages.")
    return [language for language in languages if language in chosen]


class ExerciseStep(StepKind[ExerciseSettings]):
    key = "exercise"
    Settings = ExerciseSettings
    places = frozenset({"unit", "homework"})
    graded = True

    async def columns(self, given, place: Place) -> dict:
        settings = ExerciseSettings.model_validate(self.checked_settings(given.settings))
        exercise = get_exercise(settings.mode) if settings.mode else None
        if settings.mode and (exercise is None or not exercise.offline):
            raise StepError("That exercise does not exist.")
        if exercise is not None and exercise.self_graded:
            raise StepError("Flash cards are the learner's own, so a class cannot set them.")
        if place.where == "homework":
            if exercise is None:
                raise StepError("Choose the exercise.")
            if not exercise.homework:
                raise StepError("That exercise cannot be set as homework.")
            settings.question_count = settings.question_count or 10
        settings.labels = clean_labels(settings.labels) or None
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
        settings.meaning_languages = (
            await _languages(deck, settings.meaning_languages, place) if place.where == "homework" else None
        )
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
            deck.kind is models.DeckKind.library or deck.owner_id == place.teacher_id
        ):
            raise StepError("A class can study courses and decks you own.")
        if deck.archived_at is not None and deck.id not in place.kept_decks:
            raise StepError(f"{deck.title} is no longer offered.")
        return deck

    def gone(self, step) -> str | None:
        if step.deck_id is None:
            return "The deck this homework practised was deleted, so it can no longer be done."
        return None

    def shown(self, step) -> dict:
        if step.deck is None:
            return {"title": step.title, "available": False}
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
