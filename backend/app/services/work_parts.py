"""The parts of homework and tests: checked as their teacher gives them, and saved."""

from __future__ import annotations

import random
import uuid
from collections.abc import Sequence


from app.db import models
from app.exercises.base import GeneratedQuestion, GeneratorContext
from app.exercises.registry import get_exercise
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.class_file_repository import ClassFileRepository
from app.repositories.classroom_repository import ClassroomRepository
from app.repositories.deck_repository import DeckRepository
from app.schemas.classroom import AcceptedAnswerInput, PartInput, TestOptionInput, TestQuestionInput
from app.schemas.curriculum import StepInput
from app.services.assessment_error import AssessmentError
from app.services.test_questions import MAX_ANSWER_LENGTH, MAX_QUESTIONS, checked_questions
from app.steps.base import Place, StepError
from app.steps.exercise import ExerciseSettings, ExerciseStep
from app.steps.registry import get_kind

MAX_PARTS = 50
#: Options of a drawn question, the right one included.
CHOICES = 4


class WorkParts:
    def __init__(
        self,
        assessments: AssessmentRepository,
        classrooms: ClassroomRepository,
        decks: DeckRepository,
        files: ClassFileRepository,
    ) -> None:
        self._assessments = assessments
        self._classrooms = classrooms
        self._decks = decks
        self._files = files

    async def save(self, work: models.Test | models.Assignment, given: Sequence[PartInput]) -> None:
        """Make these its parts. One given with the id of a part it has stays
        that part, with what was handed in for it, even as another kind."""
        if len(given) > MAX_PARTS:
            raise AssessmentError(f"There can be at most {MAX_PARTS} parts.")
        own = {str(part.id): part for part in work.parts}
        place = self._place(work.teacher_id, work.classrooms, work)
        parts, asked = [], 0
        for item in given:
            part = own.pop(item.id, None) if item.id else None
            if item.id and part is None:
                raise AssessmentError("The parts have changed since. Load the page again.")
            columns, questions = await self._checked(item, place, part)
            if questions is not None:
                asked += len(questions)
            elif part is not None and get_kind(item.kind).asks:
                asked += len(part.questions)
            parts.append((part, columns, questions))
        if asked > MAX_QUESTIONS:
            raise AssessmentError(f"There can be at most {MAX_QUESTIONS} questions.")
        if place.where == "test":
            if not asked:
                raise AssessmentError("A test needs at least one question.")
        else:
            made = [models.Step(kind=columns["kind"], settings=columns["settings"]) for _, columns, _ in parts]
            if not any(get_kind(part.kind).can_be_done(part) for part in made):
                raise AssessmentError("Homework needs something to do: an exercise, questions, a test, or a part to mark as done.")
        for deck_id in {columns["deck_id"] for _, columns, _ in parts if columns.get("deck_id")}:
            await self._share(deck_id, work.classrooms)
        await self._assessments.save_parts(work, parts)

    async def _checked(
        self, item: PartInput, place: Place, part: models.Step | None
    ) -> tuple[dict, list[dict] | None]:
        kind = get_kind(item.kind)
        if kind is None or place.where not in kind.places:
            raise AssessmentError("That kind of step cannot be a part of this.")
        try:
            columns = await kind.columns(item, place)
        except StepError as exc:
            raise AssessmentError(str(exc)) from exc
        questions = None
        if kind.asks and (item.questions is not None or part is None or part.kind != item.kind):
            questions = await checked_questions([one.model_dump() for one in item.questions or []], self._decks)
        elif part is not None and part.kind != item.kind:
            questions = []
        return {"title": "", "settings": {}, **columns, "kind": kind.key}, questions

    def _place(
        self, teacher_id: uuid.UUID, rooms: list[models.Classroom], work: models.Test | models.Assignment | None = None
    ) -> Place:
        return Place(
            teacher_id,
            rooms,
            self._decks,
            self._assessments,
            self._files,
            frozenset(part.deck_id for part in work.parts if part.deck_id) if work else frozenset(),
            where="test" if isinstance(work, models.Test) else "homework",
        )

    async def _share(self, deck_id: uuid.UUID, rooms: list[models.Classroom]) -> None:
        """A deck of the teacher's own, or its students could not open it."""
        deck = await self._decks.by_id(deck_id)
        if deck.kind is not models.DeckKind.library:
            for room in rooms:
                await self._classrooms.share_deck(room.id, deck.id)

    # -- questions out of a deck -------------------------------------------
    async def draw(self, teacher_id: uuid.UUID, deck_id: str, settings: dict) -> list[TestQuestionInput]:
        """Questions an exercise would ask, for the teacher to keep, change or
        draw again. Nothing is saved."""
        given = StepInput(kind="exercise", deck_id=deck_id, settings=settings)
        try:
            columns = await ExerciseStep().columns(given, self._place(teacher_id, []))
        except StepError as exc:
            raise AssessmentError(str(exc)) from exc
        chosen = ExerciseSettings.model_validate(columns["settings"])
        languages = chosen.meaning_languages
        context = GeneratorContext(
            question_count=chosen.question_count,
            choice_count=CHOICES,
            rng=random.Random(),
            words=chosen.words,
            language=languages[0] if languages else None,
            options=chosen.options,
        )
        deck = await self._decks.load(await self._decks.by_id(columns["deck_id"]))
        drawn = get_exercise(chosen.mode).generate(deck, context)
        if not drawn:
            raise AssessmentError("That deck does not contain enough words for this exercise.")
        return [_written(question) for question in drawn]


def _written(question: GeneratedQuestion) -> TestQuestionInput:
    """A question as its teacher would have written it."""
    prompt = question.prompt_meaning if question.prompt_kind == "meaning" else question.prompt.surface
    if question.answer_type == "choice":
        return TestQuestionInput(
            answer_type="choice",
            prompt=prompt,
            options=[
                TestOptionInput(text=option.text, is_correct=option.id == question.correct_option_id)
                for option in question.options
            ],
        )
    # Other readings of a word written the same are right too.
    others = {reading.reading for reading in question.readings} - {question.expected_text}
    return TestQuestionInput(
        answer_type="text",
        prompt=prompt,
        expected_text=question.expected_text[:MAX_ANSWER_LENGTH],
        accepted_answers=[AcceptedAnswerInput(text=one) for one in sorted(others)],
    )
