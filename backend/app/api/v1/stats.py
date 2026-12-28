"""Statistics: a learner's own, and a teacher's view of their classes."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from pydantic import StringConstraints

from app.api.deps import CurrentUserDep, StatsServiceDep, TeacherDep
from app.exercises.base import Skill
from app.schemas.stats import StatsReport, TestStats
from app.services.stats_service import ALLOWED_DAYS, StatsError, StatsFilters

router = APIRouter(prefix="/stats", tags=["stats"])

#: ``days=0`` means all time.
DaysQuery = Query(30, ge=0, le=365, description="Days to look back over: 7, 30, 90, 365, or 0 for all time.")
DeckQuery = Query(None, max_length=128, description="Only this deck's kanji (and words practised on it).")


def _days(days: int) -> int | None:
    if days == 0:
        return None
    if days not in ALLOWED_DAYS:
        raise _unprocessable(f"Choose a window of {', '.join(map(str, ALLOWED_DAYS))} days, or 0 for all time.")
    return days


def _filters(
    deck_id: str | None = DeckQuery,
    lesson: str | None = Query(None, max_length=64, description="Only this lesson of the deck."),
    mode: str | None = Query(None, max_length=32, description="Only answers in this exercise."),
    skill: Skill | None = Query(None, description="Only answers that trained this skill."),
    source: Literal["practice", "homework", "test", "game"] | None = Query(None, description="Only answers given there."),
    tag: list[Annotated[str, StringConstraints(max_length=128)]] = Query(
        [], max_length=20, description="Only the deck's or the class's words with these tags."
    ),
) -> StatsFilters:
    """What a report is narrowed to."""
    if lesson and not deck_id:
        raise _unprocessable("Choose a deck to see one of its lessons.")
    return StatsFilters(lesson=lesson, mode=mode, skill=skill, source=source, tags=tuple(tag))


FiltersDep = Annotated[StatsFilters, Depends(_filters)]


def _need_decks(filters: StatsFilters, *chosen: str | None) -> None:
    if filters.tags and not any(chosen):
        raise _unprocessable("Tags are of a deck's words: choose a deck, or a class of yours that studies some.")


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=detail)


def _not_found(exc: StatsError) -> HTTPException:
    # Someone else's class, student or test is indistinguishable from a missing one.
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/me", response_model=StatsReport)
async def my_stats(
    user: CurrentUserDep,
    stats: StatsServiceDep,
    filters: FiltersDep,
    days: int = DaysQuery,
    deck_id: str | None = DeckQuery,
    classroom_id: str | None = Query(
        None, max_length=64, description="Only what this class of yours studies. Not with ``deck_id``."
    ),
) -> StatsReport:
    if deck_id and classroom_id:
        raise _unprocessable("Choose a deck or a class, not both.")
    _need_decks(filters, deck_id, classroom_id)
    try:
        return await stats.for_me(user, days=_days(days), deck_id=deck_id, classroom_id=classroom_id, filters=filters)
    except StatsError as exc:
        raise _not_found(exc) from exc


@router.get("/classrooms/{classroom_id}", response_model=StatsReport)
async def classroom_stats(
    classroom_id: str,
    teacher: TeacherDep,
    stats: StatsServiceDep,
    filters: FiltersDep,
    days: int = DaysQuery,
    deck_id: str | None = DeckQuery,
) -> StatsReport:
    _need_decks(filters, deck_id)
    try:
        return await stats.for_classroom(teacher, classroom_id, days=_days(days), deck_id=deck_id, filters=filters)
    except StatsError as exc:
        raise _not_found(exc) from exc


@router.get("/classrooms/{classroom_id}/students/{student_id}", response_model=StatsReport)
async def student_stats(
    classroom_id: str,
    student_id: str,
    teacher: TeacherDep,
    stats: StatsServiceDep,
    filters: FiltersDep,
    days: int = DaysQuery,
    deck_id: str | None = DeckQuery,
) -> StatsReport:
    _need_decks(filters, deck_id)
    try:
        return await stats.for_student(
            teacher, classroom_id, student_id, days=_days(days), deck_id=deck_id, filters=filters
        )
    except StatsError as exc:
        raise _not_found(exc) from exc


@router.get("/tests/{test_id}", response_model=TestStats)
async def test_stats(test_id: str, teacher: TeacherDep, stats: StatsServiceDep) -> TestStats:
    try:
        return await stats.for_test(teacher, test_id)
    except StatsError as exc:
        raise _not_found(exc) from exc
