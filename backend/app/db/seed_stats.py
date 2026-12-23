"""Demo statistics: six weeks of made-up practice for a demo class.

Development only (``python -m app.cli seed-stats``). Statistics start empty on a
fresh database — answers are only recorded from the day the feature shipped —
so this fills the statistics pages with something to look at, with patterns
the pages should bring out:

* **Demo student** (the ``demo`` account): good, with a habit of dropping ゛.
* **Bára**: strong; now and then a long vowel too short.
* **Kuba**: weak, misses っ and reads kanji the wrong way — and getting worse
  over the last two weeks.
* **Eliška**: doing fine, but stopped practising twelve days ago.
* **Tomáš**: average, mixes up the readings of a kanji.
* The whole class confuses one pair of words that share a kanji, and one
  lesson of the course is clearly harder than the others.

Every answer is classified by ``app.services.mistakes`` exactly like a real
one. The rows have deterministic attempt ids, so running it again replaces
what it wrote before and leaves real answers alone.
"""

from __future__ import annotations

import random
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.core.security import hash_password
from app.db import models
from app.models.deck import Deck, VocabItem
from app.repositories.classroom_repository import generate_join_code
from app.repositories.deck_repository import DeckRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.services.schedule_service import ScheduleService
from app.services.deck_catalog import DeckCatalog
from app.exercises.base import credit_for
from app.exercises.items import ref_of
from app.exercises.registry import get_exercise
from app.services.kana import contains_kanji, diff_readings, is_typable_reading, normalise_reading, optional_forms
from app.services.mistakes import classify_choice, classify_typed, kanji_of, reading_forms

CLASS_NAME = "Statistics demo"
DAYS = 42
#: Namespace of the attempt ids this seed writes, so a re-run can find them.
NAMESPACE = uuid.UUID("5f0c1d2e-8a4b-4c6d-9e7f-102938475601")


@dataclass
class Persona:
    username: str
    display_name: str
    #: Chance an answer is right.
    skill: float
    #: Chance of practising on a given day.
    diligence: float
    #: The kinds of slip this learner makes, most likely first.
    slips: tuple[str, ...]
    #: Stops practising this many days ago (``None``: still at it).
    stopped: int | None = None
    #: Skill over the last two weeks, if it changed.
    lately: float | None = None


PERSONAS = [
    Persona("", "Demo student", 0.86, 0.75, ("dakuten", "long_vowel")),
    Persona("demo_bara", "Bára", 0.93, 0.8, ("long_vowel", "typo")),
    Persona("demo_kuba", "Kuba", 0.72, 0.6, ("small_tsu", "other_reading"), lately=0.45),
    Persona("demo_eliska", "Eliška", 0.82, 0.7, ("typo", "dakuten"), stopped=12),
    Persona("demo_tomas", "Tomáš", 0.74, 0.55, ("other_reading", "small_tsu", "dakuten")),
]

MODES = (
    ("tango_to_reading", 0.4),
    ("tango_to_imi", 0.25),
    ("imi_to_tango", 0.2),
    ("imi_to_reading", 0.15),
)


async def seed_stats(session: AsyncSession, settings: Settings) -> dict:
    """Write the demo class and its answers. Returns what was done."""
    rng = random.Random(20261110)
    teacher = await _user(session, settings.demo_teacher_username)
    student = await _user(session, settings.demo_username)
    if teacher is None or student is None:
        raise RuntimeError("Seed the demo accounts first (python -m app.cli seed).")

    deck = await _course(session)
    if deck is None:
        raise RuntimeError("No library course with lessons: sync the library first.")

    classroom = await session.scalar(
        select(models.Classroom)
        .where(models.Classroom.teacher_id == teacher.id, models.Classroom.name == CLASS_NAME)
        .options(selectinload(models.Classroom.members))
    )
    if classroom is None:
        classroom = models.Classroom(
            teacher_id=teacher.id,
            name=CLASS_NAME,
            description="Made-up practice, to show the statistics.",
            join_code=generate_join_code(),
        )
        session.add(classroom)
        await session.flush()
        await session.refresh(classroom, ["members"])

    now = datetime.now(timezone.utc)
    joined = now - timedelta(days=DAYS + 2)
    learners: list[tuple[Persona, models.User]] = []
    for persona in PERSONAS:
        user = student if not persona.username else await _user(session, persona.username)
        if user is None:
            user = models.User(
                username=persona.username,
                display_name=persona.display_name,
                password_hash=hash_password(settings.demo_password),
                role=models.UserRole.student,
            )
            session.add(user)
            await session.flush()
        member = next((m for m in classroom.members if m.student_id == user.id), None)
        if member is None:
            session.add(models.ClassroomMember(classroom_id=classroom.id, student_id=user.id, joined_at=joined))
        else:
            member.joined_at = min(member.joined_at, joined)
        learners.append((persona, user))
    await session.flush()

    # Run again: replace what this seed wrote, and nothing else.
    for _, user in learners:
        ids = [_attempt(user.id, day, n) for day in range(DAYS + 1) for n in range(3)]
        await session.execute(delete(models.AnswerEvent).where(models.AnswerEvent.attempt_id.in_(ids)))

    words = [item for item in deck.vocab if item.surface]
    lessons = [lesson.key for lesson in deck.lessons]
    hard = lessons[2] if len(lessons) > 2 else (lessons[0] if lessons else None)
    lesson_of = {entry.kanji: entry.lesson for entry in deck.entries}
    readings = {e.kanji: [*e.onyomi, *e.kunyomi] for e in deck.entries if e.kanji}
    pair = _look_alikes(words)
    early = [w for w in words if lesson_of.get(w.kanji) in set(lessons[:5])] or words

    written = 0
    for persona, user in learners:
        for day in range(DAYS, -1, -1):
            if persona.stopped is not None and day < persona.stopped:
                continue
            if rng.random() > persona.diligence:
                continue
            for n in range(rng.choice((1, 1, 2))):
                mode = _pick_mode(rng)
                at = datetime.combine((now - timedelta(days=day)).date(), time(16, 0), timezone.utc)
                at += timedelta(minutes=rng.randint(0, 240) + 30 * n)
                at = min(at, now)
                attempt = _attempt(user.id, day, n)
                skill = persona.lately if persona.lately is not None and day < 14 else persona.skill
                items = rng.sample(early, k=min(10, len(early)))
                # The class's look-alike pair turns up in most choice exercises.
                if pair and mode in ("tango_to_imi", "imi_to_tango") and rng.random() < 0.7:
                    items = [*pair, *[w for w in items if w.surface not in (pair[0].surface, pair[1].surface)][:8]]
                for item in items:
                    # The answers here are made from the reading itself, so a
                    # word with an optional part, (お)みず, is left out.
                    if mode in ("tango_to_reading", "imi_to_reading") and (
                        not is_typable_reading(item.reading) or optional_forms(item.reading) != [item.reading]
                    ):
                        continue
                    if mode == "tango_to_reading" and not contains_kanji(item.surface):
                        continue
                    chance = skill - (0.4 if lesson_of.get(item.kanji) == hard else 0.0)
                    if pair and item.surface in (pair[0].surface, pair[1].surface) and mode != "tango_to_reading":
                        chance -= 0.45
                    right = rng.random() < chance
                    session.add(
                        _event(user.id, at, attempt, deck, mode, item, right, persona, readings, pair, words, rng)
                    )
                    written += 1
    await session.flush()
    schedules = ScheduleService(ScheduleRepository(session))
    for _, user in learners:
        await schedules.rebuild(user.id)
    return {"classroom": classroom.name, "join_code": classroom.join_code, "answers": written,
            "students": [p.display_name for p, _ in learners], "deck": deck.title}


def _event(
    user_id: uuid.UUID,
    at: datetime,
    attempt: uuid.UUID,
    deck: Deck,
    mode: str,
    item: VocabItem,
    right: bool,
    persona: Persona,
    readings: dict[str, list[str]],
    pair: tuple[VocabItem, VocabItem] | None,
    words: list[VocabItem],
    rng: random.Random,
) -> models.AnswerEvent:
    if mode in ("tango_to_imi", "imi_to_tango"):
        picked = None
        credit = 1.0
        if not right:
            credit = 0.0
            if pair and item.surface == pair[0].surface:
                picked = pair[1]
            elif pair and item.surface == pair[1].surface:
                picked = pair[0]
            else:
                sharing = [w for w in words if w.surface != item.surface and set(kanji_of(w.surface)) & set(kanji_of(item.surface))]
                picked = rng.choice(sharing) if sharing and rng.random() < 0.5 else rng.choice(words)
        classified = classify_choice(
            credit,
            word=item.surface,
            reading=item.reading,
            picked_word=picked.surface if picked else None,
            picked_reading=picked.reading if picked else None,
        )
        given = "" if picked is None else (picked.surface if mode == "imi_to_tango" else picked.imi)
        if right:
            given = item.surface if mode == "imi_to_tango" else item.imi
    else:
        given = item.reading if right else _slip(item, persona.slips, readings, rng)
        distance, _ = diff_readings(normalise_reading(given), item.reading)
        credit = credit_for(distance)
        classified = classify_typed(
            given, item.reading, credit, word=item.surface, segments=item.segments, readings=readings
        )
    return models.AnswerEvent(
        user_id=user_id,
        answered_at=at,
        source="practice",
        attempt_id=attempt,
        deck_id=deck.db_id,
        mode=mode,
        vocab_id=uuid.UUID(item.id),
        kb_entity_id=item.kb_entity_id,
        item=str(ref_of(item)),
        skill=get_exercise(mode).skill,
        word=item.surface,
        reading=item.reading,
        meaning=item.imi,
        kanji=kanji_of(item.surface),
        blamed=classified.blamed,
        credit=credit,
        given=given[:200],
        mistakes=classified.mistakes,
        confused_with=classified.confused_with,
    )


def _slip(item: VocabItem, slips: tuple[str, ...], readings: dict[str, list[str]], rng: random.Random) -> str:
    """A wrong reading of the kind this learner tends to give."""
    reading = item.reading
    for slip in slips:
        if slip == "typo" or rng.random() < 0.15:
            continue
        if slip == "dakuten":
            for index, char in enumerate(reading):
                base = "".join(c for c in unicodedata.normalize("NFD", char) if c not in ("゙", "゚"))
                if base != char:
                    return reading[:index] + unicodedata.normalize("NFC", base) + reading[index + 1 :]
        if slip == "small_tsu" and "っ" in reading:
            return reading.replace("っ", "", 1)
        if slip == "long_vowel":
            for index in range(1, len(reading)):
                if reading[index] in "うい" and reading[index - 1] in "おこそとのほもよろごぞどぼぽょけせてねへめれげぜでべぺ":
                    return reading[:index] + reading[index + 1 :]
        if slip == "other_reading":
            for position, segment in enumerate(item.segments):
                chars = kanji_of(segment.text)
                if len(chars) != 1 or not segment.ruby:
                    continue
                others = sorted(reading_forms(readings.get(chars[0], [])) - {normalise_reading(segment.ruby)})
                if others:
                    other = rng.choice(others)
                    return "".join(
                        other if i == position else normalise_reading(s.ruby or s.text)
                        for i, s in enumerate(item.segments)
                    )
    # A plain typo: one kana swapped for another.
    index = rng.randrange(len(reading))
    return reading[:index] + rng.choice("あいうえおかきくけこさしすせそたちつてと") + reading[index + 1 :]


def _look_alikes(words: list[VocabItem]) -> tuple[VocabItem, VocabItem] | None:
    """Two different words sharing a kanji, the class's favourite mix-up."""
    by_kanji: dict[str, list[VocabItem]] = {}
    for word in words:
        if len(word.surface) == 2 and contains_kanji(word.surface):
            for char in kanji_of(word.surface):
                by_kanji.setdefault(char, []).append(word)
    for char in ("生", "学", "日", "人"):
        options = {w.surface: w for w in by_kanji.get(char, [])}
        if len(options) >= 2:
            first, second = list(options.values())[:2]
            return first, second
    return None


def _pick_mode(rng: random.Random) -> str:
    roll, total = rng.random(), 0.0
    for mode, weight in MODES:
        total += weight
        if roll < total:
            return mode
    return MODES[0][0]


def _attempt(user_id: uuid.UUID, day: int, n: int) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"{user_id}:{day}:{n}")


async def _user(session: AsyncSession, username: str) -> models.User | None:
    return await session.scalar(select(models.User).where(models.User.username == username))


async def _course(session: AsyncSession) -> Deck | None:
    """The first library course with lessons."""
    rows = await session.scalars(
        select(models.Deck)
        .where(models.Deck.kind == models.DeckKind.library, models.Deck.archived_at.is_(None))
        .order_by(models.Deck.created_at)
    )
    catalog = DeckCatalog(session, DeckRepository(session))
    for row in rows:
        deck = await catalog.resolve(row.slug, None)
        if deck is not None and deck.lessons:
            return deck
    return None
