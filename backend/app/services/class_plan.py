"""Working out a class's units from the order a deck teaches its kanji in."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from app.db import models
from app.exercises.registry import get_exercise
from app.models.curriculum import Opening
from app.models.deck import Deck, Lesson
from app.models.selection import WordSelection
from app.schemas.curriculum import Pace, PlanRequest
from app.services.curriculum_dates import on_weekdays
from app.steps.exercise import ExerciseSettings, words_asked

MAX_TITLE_LENGTH = 128


class PlanError(ValueError):
    """A plan that cannot be made of this deck."""


@dataclass
class PlannedUnit:
    title: str
    characters: list[str]
    #: The settings of each of its exercises.
    steps: list[dict]
    opens_at: datetime | None = None


def characters_between(deck: Deck, first: str | None, last: str | None) -> list[str]:
    """The kanji it teaches from one to another, both included."""
    order = deck.characters
    for one in (first, last):
        if one is not None and one not in order:
            raise PlanError(f"{one} is not in {deck.title}.")
    start = order.index(first) if first else 0
    end = order.index(last) if last else len(order) - 1
    if start > end:
        raise PlanError("The range ends before it starts.")
    return order[start : end + 1]


def planned_units(deck: Deck, plan: PlanRequest, zone: ZoneInfo, language: str | None) -> list[PlannedUnit]:
    for mode in plan.exercises:
        exercise = get_exercise(mode) if mode else None
        if mode and (exercise is None or not exercise.offline):
            raise PlanError("That exercise does not exist.")
        if exercise is not None and exercise.self_graded:
            raise PlanError("Flash cards are the learner's own, so a class cannot set them.")
    parts = _by_lessons(deck, plan, language) if plan.pace is Pace.lessons else _by_characters(deck, plan)
    parts = parts[: plan.limit]
    dates: list[datetime | None] = [None] * len(parts)
    if plan.opening is Opening.at:
        dates = list(on_weekdays(plan.first_at, plan.weekdays, len(parts), zone))
    return [
        PlannedUnit(title[:MAX_TITLE_LENGTH], characters, _exercises(deck, plan, chosen, characters), opens_at)
        for (title, characters, chosen), opens_at in zip(parts, dates)
    ]


_Part = tuple[str, list[str], WordSelection]


def _wanted(deck: Deck, plan: PlanRequest) -> list[str]:
    order = characters_between(deck, plan.first_character, plan.last_character)
    return order if plan.characters is None else [kanji for kanji in order if kanji in set(plan.characters)]


def _by_lessons(deck: Deck, plan: PlanRequest, language: str | None) -> list[_Part]:
    lessons = deck.lessons
    wanted = set(_wanted(deck, plan))
    if plan.lesson_keys:
        if unknown := set(plan.lesson_keys) - {lesson.key for lesson in lessons}:
            raise PlanError(f"{len(unknown)} of the chosen lessons are not in {deck.title}.")
        lessons = [lesson for lesson in lessons if lesson.key in plan.lesson_keys]
    elif plan.first_character or plan.last_character or plan.characters is not None:
        lessons = [lesson for lesson in lessons if wanted.intersection(lesson.kanji)]
    if not lessons:
        raise PlanError(f"{deck.title} has no lessons to make units from.")

    parts: list[_Part] = []
    for start in range(0, len(lessons), plan.size):
        group = lessons[start : start + plan.size]
        taught = [kanji for lesson in group for kanji in lesson.kanji]
        characters = [kanji for kanji in taught if kanji in wanted]
        # Whole lessons keep up with the course, and have words without kanji.
        chosen = (
            WordSelection(lesson_keys=[lesson.key for lesson in group])
            if characters == taught
            else WordSelection(characters=characters)
        )
        parts.append((_span(_name(group[0], language), _name(group[-1], language)), characters, chosen))
    return parts


def _by_characters(deck: Deck, plan: PlanRequest) -> list[_Part]:
    order = _wanted(deck, plan)
    if plan.lesson_keys:
        taught = {kanji for lesson in deck.lessons if lesson.key in plan.lesson_keys for kanji in lesson.kanji}
        order = [kanji for kanji in order if kanji in taught]
    if not order:
        raise PlanError(f"{deck.title} has no kanji to make units from.")
    groups = [order[start : start + plan.size] for start in range(0, len(order), plan.size)]
    return [(_span(group[0], group[-1]), group, WordSelection(characters=group)) for group in groups]


def _exercises(deck: Deck, plan: PlanRequest, chosen: WordSelection, characters: list[str]) -> list[dict]:
    """The settings of its exercises, as they are stored; none without words to ask."""
    found = []
    for mode in plan.exercises:
        settings = ExerciseSettings(
            **chosen.model_dump(exclude_defaults=True),
            readable_to=characters[-1] if plan.readable and characters else None,
            mode=mode,
        )
        if words_asked(deck, settings):
            found.append(settings.model_dump(mode="json", exclude_defaults=True))
    return found


def _name(lesson: Lesson, language: str | None) -> str:
    return lesson.names.get(language or "") or lesson.name


def _span(first: str, last: str) -> str:
    return first if first == last else f"{first} – {last}"


def unplanned(
    deck: Deck, first: str | None, last: str | None, units: Iterable[models.ClassUnit]
) -> list[str]:
    """The kanji of the range that no unit is about, nor any exercise in one."""
    try:
        wanted = characters_between(deck, first, last)
    except PlanError:
        # The course no longer has an end of the range, so there is none to fill.
        return []
    planned: set[str] = set()
    for unit in units:
        planned.update(unit.characters or ())
        for step in unit.steps:
            if step.deck_id != deck.db_id:
                continue
            chosen = WordSelection.model_validate(step.settings)
            if chosen.characters:
                planned.update(chosen.characters)
            else:
                planned.update(
                    kanji
                    for lesson in deck.lessons
                    if not chosen.lesson_keys or lesson.key in chosen.lesson_keys
                    for kanji in lesson.kanji
                )
    return [kanji for kanji in wanted if kanji not in planned]
