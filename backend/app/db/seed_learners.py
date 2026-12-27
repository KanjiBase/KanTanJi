"""Demo learners, each at another point of a guided class.

Development only (``python -m app.cli seed-learners``), to try the guided
classes (``app.services.public_classes``) without working through one first.
Every account has the demo student's password. Running it again puts each
account back where it is said to be here: its classes, start, checkpoints and
choices are made again; anything else it has is left alone.

* ``learner_new`` — has chosen nothing: asked for an order on first visit.
* ``learner_order`` — follows the first course on their own, in no class.
* ``learner_guided`` — in the first course's guided class, at its first unit.
* ``learner_passed`` — passed the first two checkpoints: at the third unit.
* ``learner_placed`` — chose to start at the fourth unit.
* ``learner_other`` — follows the second course on their own, but has entered
  the first course's guided class: told the class follows another order. Made
  only when there are two courses.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import hash_password
from app.db import models
from app.models.preference import check_preference
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.curriculum_repository import CurriculumRepository
from app.repositories.deck_repository import public_id
from app.repositories.preference_repository import PreferenceRepository
from app.services.public_classes import PublicClasses

#: The choices this seed makes; others an account has are kept.
CHOICES = ("order", "activeDecks", "focus")


@dataclass
class Learner:
    username: str
    display_name: str
    #: Which course they follow on their own (0 the first, 1 the second); None: none chosen.
    order: int | None = None
    #: In the first course's guided class, and entered it.
    guided: bool = False
    #: Checkpoints passed, from the first unit on.
    passed: int = 0
    #: The unit they start at, counted from 0; None: the first.
    start: int | None = None
    #: How many courses the library needs for it.
    needs: int = 1


LEARNERS = (
    Learner("learner_new", "Nová"),
    Learner("learner_order", "Ondra", order=0),
    Learner("learner_guided", "Gábina", order=0, guided=True),
    Learner("learner_passed", "Petr", order=0, guided=True, passed=2),
    Learner("learner_placed", "Pavla", order=0, guided=True, start=3),
    Learner("learner_other", "Olga", order=1, guided=True, needs=2),
)


async def seed_learners(
    session: AsyncSession, settings: Settings, courses: list[models.Deck] | None = None
) -> dict:
    """Make the accounts and put each where it belongs. Returns what was done.
    ``courses``: the first and second course; the library's oldest by default."""
    if not settings.seed_demo_user:
        raise RuntimeError("Demo accounts are off here (KANTANJI_SEED_DEMO_USER), so no demo learners either.")
    courses = courses or list(
        await session.scalars(
            select(models.Deck)
            .join(models.DeckLesson, models.DeckLesson.deck_id == models.Deck.id)
            .where(models.Deck.kind == models.DeckKind.library, models.Deck.archived_at.is_(None))
            .group_by(models.Deck.id)
            .order_by(models.Deck.created_at)
        )
    )
    if not courses:
        raise RuntimeError("No library course with lessons: sync the library first.")

    public = PublicClasses.of(session)
    await public.sync(courses[0])
    room = await session.scalar(
        select(models.Classroom).where(models.Classroom.public, models.Classroom.ordering_id == courses[0].id)
    )
    units = await CurriculumRepository(session).units(room.id) if room else []
    made, skipped = [], []
    for learner in LEARNERS:
        if len(courses) < learner.needs:
            skipped.append(learner.username)
            continue
        user = await _account(session, learner, settings)
        await _reset(session, user)
        if learner.guided:
            session.add(
                models.ClassroomMember(
                    classroom_id=room.id,
                    student_id=user.id,
                    start_unit_id=units[learner.start].id if learner.start is not None and learner.start < len(units) else None,
                )
            )
            await session.flush()
            await _pass(session, user, units[: learner.passed])
        await _choose(session, user, learner, courses, room)
        made.append(learner.username)
    return {"classroom": room.name if room else None, "learners": made, "skipped": skipped}


async def _account(session: AsyncSession, learner: Learner, settings: Settings) -> models.User:
    user = await session.scalar(select(models.User).where(models.User.username == learner.username))
    if user is None:
        user = models.User(
            username=learner.username,
            display_name=learner.display_name,
            password_hash=hash_password(settings.demo_password),
            role=models.UserRole.student,
        )
        session.add(user)
        await session.flush()
    return user


async def _reset(session: AsyncSession, user: models.User) -> None:
    """Out of every guided class, without their checkpoints, and without the choices made here."""
    public = select(models.Classroom.id).where(models.Classroom.public)
    homework = select(models.assignment_classrooms.c.assignment_id).where(
        models.assignment_classrooms.c.classroom_id.in_(public)
    )
    await session.execute(
        delete(models.AssignmentSubmission).where(
            models.AssignmentSubmission.student_id == user.id,
            models.AssignmentSubmission.assignment_id.in_(homework),
        )
    )
    await session.execute(
        delete(models.ClassroomMember).where(
            models.ClassroomMember.classroom_id.in_(public), models.ClassroomMember.student_id == user.id
        )
    )
    await session.execute(
        delete(models.UserPreference).where(
            models.UserPreference.user_id == user.id, models.UserPreference.key.in_(CHOICES)
        )
    )


async def _pass(session: AsyncSession, user: models.User, units: list[models.ClassUnit]) -> None:
    """Every part of these units' checkpoints, handed in all right."""
    assessments = AssessmentRepository(session)
    now = datetime.now(timezone.utc)
    for unit in units:
        for step in unit.steps:
            if not (step.generated and step.assignment is not None):
                continue
            for part in step.assignment.parts:
                count = float(part.settings.get("question_count") or 10)
                await assessments.record_submission(
                    assignment_id=step.assignment.id,
                    step_id=part.id,
                    student_id=user.id,
                    score=count,
                    max_score=count,
                    min_pass_rate=step.assignment.min_pass_rate,
                    due_at=None,
                    submitted_at=now,
                )


async def _choose(
    session: AsyncSession,
    user: models.User,
    learner: Learner,
    courses: list[models.Deck],
    room: models.Classroom | None,
) -> None:
    store = PreferenceRepository(session)
    now = datetime.now(timezone.utc)

    async def choose(key: str, value: dict) -> None:
        await store.set_if_newer(user.id, key, check_preference(key, value), now)

    if learner.order is not None:
        course = courses[learner.order]
        first = await session.scalar(
            select(models.DeckLesson.key).where(models.DeckLesson.deck_id == course.id).order_by(models.DeckLesson.position)
        )
        await choose("order", {"deck_id": public_id(course), "start": None})
        await choose("activeDecks", {"decks": [{"deck_id": public_id(course), "lesson": first}]})
    if learner.guided and room is not None:
        await choose("focus", {"classroom_id": str(room.id)})

