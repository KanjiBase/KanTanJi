"""Teacher-written tests and homework.

A test is a fixed set of questions, so the whole class sits the same paper. An
assignment wraps either a test or a deck exercise with a deadline and a pass
mark, and records every attempt a student makes.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.exercises.registry import get_exercise
from app.models.classroom import (
    Assignment,
    AssignmentKind,
    AttemptRecord,
    MyResults,
    ResultsShown,
    SubmissionSummary,
    Test,
    TestForStudent,
    TestForTeacher,
)
from app.models.curriculum import UnitItemKind
from app.models.user import User
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.classroom_repository import ClassroomRepository, as_uuid
from app.repositories.curriculum_repository import CurriculumRepository
from app.repositories.deck_repository import DeckRepository
from app.schemas.classroom import (
    AnswerPreviewResponse,
    GuessedReadingPublic,
    PatternProblem,
    SamplePreview,
)
from app.services.answer_release import Release, rule_of
from app.services.answer_matching import (
    MAX_ACCEPTED_ANSWERS,
    AcceptedAnswer,
    PatternError,
    compile_pattern,
    grade_typed,
)
from app.services.deck_io import clean_labels
from app.services.kana import contains_kanji, normalise_reading
from app.services.test_review import attempt_of
from app.services.text_analyzer import TextAnalyzer

logger = logging.getLogger(__name__)

MAX_QUESTIONS_PER_TEST = 100
#: The answer columns are String(128).
MAX_ANSWER_LENGTH = 128


class AssessmentError(Exception):
    """Raised when a test or assignment cannot be created, changed or taken."""


class AssessmentService:
    def __init__(
        self,
        session: AsyncSession,
        assessments: AssessmentRepository,
        classrooms: ClassroomRepository,
        decks: DeckRepository,
        curricula: CurriculumRepository,
    ) -> None:
        self._session = session
        self._assessments = assessments
        self._classrooms = classrooms
        self._decks = decks
        self._curricula = curricula

    # ==================================================================
    # Tests
    # ==================================================================
    async def list_tests(self, teacher: User) -> list[TestForTeacher]:
        """The teacher's own tests, each with how their classes are doing.

        Decorated the same way homework is: one query for every result across
        every test, and one for class sizes, rather than a pair per test.
        """
        teacher_id = _require_uuid(teacher.id)
        rows = await self._assessments.tests_for_teacher(teacher_id)
        results = await self._assessments.test_summaries([row.id for row in rows])

        # Class sizes, for "4 of 12 have sat this".
        classroom_ids = {room.id for row in rows for room in row.classrooms}
        member_counts = await self._classrooms.counts(list(classroom_ids))

        tests: list[TestForTeacher] = []
        for row in rows:
            base = AssessmentRepository.test_to_domain(row, include_answers=True)
            sat = results.get(row.id, [])
            tests.append(
                TestForTeacher(
                    **base.model_dump(),
                    results=sat,
                    # A test can be set for several classes, so the cohort is
                    # the sum of them. Overlapping membership would double-count,
                    # which is why this is "places", not "people".
                    class_size=sum(
                        member_counts.get(room.id, (0, 0))[0] for room in row.classrooms
                    ),
                    sat_count=len(sat),
                )
            )
        return tests

    async def get_test(self, test_id: str, user: User) -> Test:
        row = await self._assessments.get_test(test_id)
        if row is None:
            raise AssessmentError("Test was not found.")
        if str(row.teacher_id) == user.id:
            return AssessmentRepository.test_to_domain(row, include_answers=True)
        # A student may only see a test their class has been set, and never its
        # answer key. A template belongs to no class, so nobody else sees it.
        mine = await self._opened_to(row, user)
        if mine:
            return AssessmentRepository.test_to_domain(
                row, include_answers=False, visible_classrooms=mine
            )
        raise AssessmentError("Test was not found.")

    async def create_test(
        self,
        teacher: User,
        *,
        title: str,
        description: str,
        classroom_ids: list[str],
        available_from: datetime | None,
        questions: list[dict],
        due_at: datetime | None = None,
        max_attempts: int | None = None,
        results_shown: ResultsShown = ResultsShown.on_close,
        unit_id: str | None = None,
    ) -> Test:
        teacher_id = _require_uuid(teacher.id)
        rooms = await self._owned_classrooms(classroom_ids, teacher)
        unit = await self._unit_of(unit_id, rooms)
        _check_window(available_from, due_at, new_deadline=due_at is not None)
        validated = await self._validate_questions(questions)

        test = await self._assessments.create_test(
            teacher_id=teacher_id,
            title=_clean(title, "Give the test a title."),
            description=description.strip(),
            available_from=available_from,
            due_at=due_at,
            max_attempts=max_attempts,
            results_shown=results_shown.value,
        )
        await self._assessments.set_test_classrooms(test, rooms)
        if unit is not None:
            await self._curricula.add_item(unit, {"kind": UnitItemKind.test.value, "test_id": test.id})
        await self._check_test_release(test)
        test = await self._assessments.replace_questions(test, validated)
        return AssessmentRepository.test_to_domain(test, include_answers=True)

    async def update_test(
        self,
        test_id: str,
        teacher: User,
        *,
        title: str | None = None,
        description: str | None = None,
        classroom_ids: list[str] | None = None,
        available_from: datetime | None = None,
        clear_available_from: bool = False,
        due_at: datetime | None = None,
        clear_due_at: bool = False,
        max_attempts: int | None = None,
        clear_max_attempts: bool = False,
        results_shown: ResultsShown | None = None,
        questions: list[dict] | None = None,
    ) -> Test:
        test = await self._owned_test(test_id, teacher)
        if title is not None:
            test.title = _clean(title, "Give the test a title.")
        if description is not None:
            test.description = description.strip()
        if classroom_ids is not None:
            # An empty list is meaningful: it turns the test back into a template.
            await self._assessments.set_test_classrooms(
                test, await self._owned_classrooms(classroom_ids, teacher)
            )
            await self._curricula.keep_classes(test.id, [room.id for room in test.classrooms])
        if clear_available_from:
            test.available_from = None
        elif available_from is not None:
            test.available_from = available_from
        moved = False
        if clear_due_at:
            test.due_at = None
        elif due_at is not None:
            moved = due_at != test.due_at
            test.due_at = due_at
        # A deadline left as it was may well be past by now; only a new one
        # has to be in the future.
        _check_window(test.available_from, test.due_at, new_deadline=moved)
        if clear_max_attempts:
            test.max_attempts = None
        elif max_attempts is not None:
            test.max_attempts = max_attempts
        if results_shown is not None:
            test.results_shown = results_shown.value
        await self._check_test_release(test)
        if rule_of(test.results_shown) is ResultsShown.on_close:
            # Homework closes at its own deadline: one without never would.
            for homework in await self._assessments.homework_without_deadline(test.id):
                if await self._unscheduled(homework.id, homework.classrooms):
                    continue
                raise AssessmentError(
                    f"The homework “{homework.title}” sets this test and has no deadline, "
                    "so answers shown on closing would never come out. Give the homework "
                    "a deadline, or choose another time to show answers."
                )
        if questions is not None:
            test = await self._assessments.replace_questions(
                test, await self._validate_questions(questions)
            )
        await self._session.flush()
        return AssessmentRepository.test_to_domain(test, include_answers=True)

    async def delete_test(self, test_id: str, teacher: User) -> None:
        await self._assessments.delete_test(await self._owned_test(test_id, teacher))

    # -- sitting a test directly (outside homework) ----------------------
    async def list_tests_for_student(self, student: User) -> list[TestForStudent]:
        """Every test set for a class this student is in.

        Templates have no class, so they never appear here — which is the whole
        point of modelling "template" as "no classrooms" rather than as a flag.
        """
        student_id = _require_uuid(student.id)
        classroom_ids = await self._classrooms.member_classroom_ids(student_id)
        rows = await self._assessments.tests_for_classrooms(classroom_ids)
        results = await self._assessments.test_results_for(
            student_id, [row.id for row in rows]
        )

        now = datetime.now(timezone.utc)
        closed = await self._curricula.closed_in([row.id for row in rows], now)
        tests: list[TestForStudent] = []
        for row in rows:
            mine = {room.id for room in row.classrooms} & set(classroom_ids) - closed.get(row.id, set())
            if not mine:
                continue
            # The answer key never leaves the server for a student, open or not.
            base = AssessmentRepository.test_to_domain(
                row, include_answers=False, visible_classrooms=mine
            )
            best, attempts = results.get(row.id, (None, 0))
            tests.append(
                TestForStudent(
                    **base.model_dump(),
                    is_open=base.is_open_at(now),
                    is_closed=base.is_closed_at(now),
                    best_score=best,
                    attempts=attempts,
                    release=_test_release(row, attempts).public(now),
                )
            )
        return tests

    async def test_for_attempt(self, test_id: str, student: User) -> models.Test:
        """The test a student is allowed to start right now."""
        row = await self._assessments.get_test(test_id)
        if row is None:
            raise AssessmentError("Test was not found.")

        if not await self._opened_to(row, student):
            raise AssessmentError("Test was not found.")

        # Enforced here rather than only in the UI: knowing a test's id must not
        # be enough to read the questions before it opens, or after it closes.
        now = datetime.now(timezone.utc)
        if row.available_from is not None and now < row.available_from:
            raise AssessmentError("This test has not opened yet.")
        if row.due_at is not None and now >= row.due_at:
            raise AssessmentError("This test has closed.")
        if not row.questions:
            raise AssessmentError("That test is no longer available.")
        used = await self._assessments.test_attempt_count(row.id, _require_uuid(student.id))
        _check_attempts_left(_test_release(row, used), "test")
        return row

    async def test_attempts(
        self, test_id: str, teacher: User, student_id: str
    ) -> list[AttemptRecord]:
        """Every time one student sat one of this teacher's tests."""
        test = await self._owned_test(test_id, teacher)
        student = as_uuid(student_id)
        if student is None:
            return []
        return await self._assessments.test_attempts(test.id, student)

    async def record_test_attempt(
        self,
        test_id: str,
        student: User,
        *,
        score: float,
        max_score: float,
        review: list[dict] | None = None,
    ) -> None:
        parsed = as_uuid(test_id)
        if parsed is None:
            return
        await self._assessments.record_test_submission(
            test_id=parsed,
            student_id=_require_uuid(student.id),
            score=score,
            max_score=max_score,
            review=review,
        )

    async def my_test_results(self, test_id: str, student: User) -> MyResults:
        """A student's own attempts at a test sat directly, with their papers.

        Their own answers, so being in one of the test's classes is not asked
        for once they have sat it: leaving the class does not take them away.
        """
        row = await self._assessments.get_test(test_id)
        if row is None:
            raise AssessmentError("Test was not found.")
        rows = await self._assessments.own_test_submissions(row.id, _require_uuid(student.id))
        if not rows and not await self._opened_to(row, student):
            raise AssessmentError("Test was not found.")
        return _my_results(row.title, rows, _test_release(row, len(rows)))

    async def my_assignment_results(self, assignment_id: str, student: User) -> MyResults:
        """A student's own attempts at a piece of homework, with their papers
        (kept for homework that sets a test)."""
        assignment = await self._assessments.get_assignment(assignment_id)
        if assignment is None:
            raise AssessmentError("Homework was not found.")
        rows = await self._assessments.own_assignment_submissions(
            assignment.id, _require_uuid(student.id)
        )
        if not rows and not await self._opened_to(assignment, student):
            raise AssessmentError("Homework was not found.")
        release = (
            _homework_release(assignment, assignment.test, len(rows))
            if assignment.test is not None
            else None
        )
        return _my_results(assignment.title, rows, release)

    async def _validate_questions(self, questions: list[dict]) -> list[dict]:
        if not questions:
            raise AssessmentError("A test needs at least one question.")
        if len(questions) > MAX_QUESTIONS_PER_TEST:
            raise AssessmentError(f"A test can hold at most {MAX_QUESTIONS_PER_TEST} questions.")

        # One analyser for the whole paper, so the library is indexed once.
        analyzer = TextAnalyzer(self._decks)
        for index, item in enumerate(questions, start=1):
            prompt = (item.get("prompt") or "").strip()
            if not prompt:
                raise AssessmentError(f"Question {index} has no prompt.")
            item["prompt"] = prompt

            if float(item.get("points", 1.0)) <= 0:
                raise AssessmentError(f"Question {index} must be worth more than zero points.")

            if item.get("answer_type") == "text":
                expected = (item.get("expected_text") or "").strip()
                if not expected:
                    raise AssessmentError(f"Question {index} needs an expected answer.")
                if len(expected) > MAX_ANSWER_LENGTH:
                    raise AssessmentError(
                        f"Question {index}: the answer can be at most {MAX_ANSWER_LENGTH} characters."
                    )
                item["expected_text"] = expected
                item["accepted_answers"] = _validate_accepted(index, item.get("accepted_answers"))
                item["kana_answer"] = await _kana_answer(index, item, expected, analyzer)
                item["options"] = []
            else:
                options = [o for o in item.get("options", []) if (o.get("text") or "").strip()]
                if len(options) < 2:
                    raise AssessmentError(f"Question {index} needs at least two options.")
                if not any(o.get("is_correct") for o in options):
                    raise AssessmentError(f"Question {index} has no correct option marked.")
                item["options"] = options
                item["expected_text"] = None
                item["kana_answer"] = None
                item["accepted_answers"] = []
        return questions

    async def preview_answer(
        self,
        *,
        expected_text: str,
        accept_kana: bool,
        kana_answer: str | None,
        accepted_answers: list[dict],
        sample: str | None,
    ) -> AnswerPreviewResponse:
        """What a typed question being written would accept.

        Uses the very functions that grade a handed-in paper, so the answer a
        teacher tries here scores exactly as a student's would.
        """
        expected = expected_text.strip()
        has_kanji = contains_kanji(expected)

        form = None
        if accept_kana and has_kanji:
            form = await TextAnalyzer(self._decks).kana_form(expected)

        accepted: list[AcceptedAnswer] = []
        problems: list[PatternProblem] = []
        for position, row in enumerate(accepted_answers):
            text = (row.get("text") or "").strip()
            if not text:
                continue
            if row.get("is_pattern"):
                try:
                    compile_pattern(text)
                except PatternError as exc:
                    problems.append(PatternProblem(index=position, message=_sentence(str(exc))))
                    continue
            # Kept in the editor's numbering, so a match names the right row.
            accepted.append(AcceptedAnswer(text=text, is_pattern=bool(row.get("is_pattern"))))

        result = None
        if sample is not None and normalise_reading(sample) and expected:
            kana = None
            if accept_kana and has_kanji:
                kana = (kana_answer or "").strip() or (form.kana if form else None)
            positions = [
                position
                for position, row in enumerate(accepted_answers)
                if (row.get("text") or "").strip()
                and not any(problem.index == position for problem in problems)
            ]
            grade = grade_typed(sample, expected, kana=kana, accepted=accepted)
            result = SamplePreview(
                credit=grade.credit,
                matched_by=grade.matched_by,
                matched_index=(
                    positions[grade.matched_index] if grade.matched_index is not None else None
                ),
                compared_with=grade.compared_with,
            )

        return AnswerPreviewResponse(
            has_kanji=has_kanji,
            kana_form=form.kana if form else None,
            guessed=[
                GuessedReadingPublic(character=item.character, reading=item.reading)
                for item in (form.guessed if form else [])
            ],
            unknown=form.unknown if form else [],
            pattern_problems=problems,
            sample=result,
        )

    # ==================================================================
    # Assignments
    # ==================================================================
    async def create_assignment(
        self,
        classroom_ids: list[str],
        teacher: User,
        *,
        title: str,
        instructions: str,
        kind: AssignmentKind,
        deck_id: str | None = None,
        mode: str | None = None,
        question_count: int | None = None,
        lesson_keys: list[str] | None = None,
        max_level: int | None = None,
        labels: list[str] | None = None,
        meaning_languages: list[str] | None = None,
        test_id: str | None = None,
        due_at: datetime | None = None,
        min_pass_rate: float = 0.6,
        unit_id: str | None = None,
    ) -> Assignment:
        rooms = await self._homework_classrooms(classroom_ids, teacher)
        unit = await self._unit_of(unit_id, rooms)
        _check_pass_mark(min_pass_rate)
        if due_at is not None and due_at <= datetime.now(timezone.utc):
            raise AssessmentError("The deadline is already in the past.")

        fields: dict = {
            "teacher_id": _require_uuid(teacher.id),
            "title": _clean(title, "Give the homework a title."),
            "instructions": instructions.strip(),
            "due_at": due_at,
            "min_pass_rate": min_pass_rate,
        }
        fields.update(
            await self._exercise(
                teacher,
                rooms=rooms,
                kind=kind,
                deck_id=deck_id,
                mode=mode,
                question_count=question_count,
                lesson_keys=lesson_keys,
                max_level=max_level,
                labels=labels,
                meaning_languages=meaning_languages,
                test_id=test_id,
            )
        )
        assignment = await self._assessments.create_assignment(rooms, **fields)
        if unit is not None:
            await self._curricula.add_item(
                unit, {"kind": UnitItemKind.homework.value, "assignment_id": assignment.id}
            )
        await self._check_homework_closes(assignment)
        # Loaded explicitly: a lazy load is not allowed on the async session.
        await self._session.refresh(assignment, ["test"])
        return await self._decorate([assignment], teacher, is_teacher=True)

    async def update_assignment(
        self,
        assignment_id: str,
        teacher: User,
        *,
        title: str | None = None,
        instructions: str | None = None,
        classroom_ids: list[str] | None = None,
        kind: AssignmentKind | None = None,
        deck_id: str | None = None,
        mode: str | None = None,
        question_count: int | None = None,
        lesson_keys: list[str] | None = None,
        max_level: int | None = None,
        labels: list[str] | None = None,
        meaning_languages: list[str] | None = None,
        test_id: str | None = None,
        due_at: datetime | None = None,
        clear_due_at: bool = False,
        min_pass_rate: float | None = None,
    ) -> Assignment:
        """Change any part of the homework.

        Giving ``kind`` replaces the whole exercise — deck, exercise type,
        lessons and length, or the test — with the fields sent alongside it,
        exactly as creating it would. Attempts already handed in keep their
        scores: they were marked against what was set at the time.
        """
        assignment = await self._owned_assignment(assignment_id, teacher)
        if title is not None:
            assignment.title = _clean(title, "Give the homework a title.")
        if instructions is not None:
            assignment.instructions = instructions.strip()
        if classroom_ids is not None:
            await self._assessments.set_assignment_classrooms(
                assignment, await self._homework_classrooms(classroom_ids, teacher)
            )
            await self._curricula.keep_classes(assignment.id, [room.id for room in assignment.classrooms])
        if kind is not None:
            exercise = await self._exercise(
                teacher,
                rooms=assignment.classrooms,
                kind=kind,
                deck_id=deck_id,
                mode=mode,
                question_count=question_count,
                lesson_keys=lesson_keys,
                max_level=max_level,
                labels=labels,
                meaning_languages=meaning_languages,
                test_id=test_id,
            )
            for name, value in exercise.items():
                setattr(assignment, name, value)
        if clear_due_at:
            assignment.due_at = None
        elif due_at is not None:
            assignment.due_at = due_at
        if min_pass_rate is not None:
            _check_pass_mark(min_pass_rate)
            assignment.min_pass_rate = min_pass_rate
        await self._check_homework_closes(assignment)
        await self._session.flush()
        # The test is a relationship: re-read it, or a changed `test_id` would
        # still carry the old title.
        await self._session.refresh(assignment, ["test"])
        return await self._decorate([assignment], teacher, is_teacher=True)

    async def assignment_attempts(
        self, assignment_id: str, teacher: User, student_id: str
    ) -> list[AttemptRecord]:
        """Every attempt one student made at one of this teacher's homework."""
        assignment = await self._owned_assignment(assignment_id, teacher)
        student = as_uuid(student_id)
        if student is None:
            return []
        return await self._assessments.attempts(assignment.id, student)

    async def _exercise(
        self,
        teacher: User,
        *,
        rooms: list[models.Classroom],
        kind: AssignmentKind,
        deck_id: str | None,
        mode: str | None,
        question_count: int | None,
        lesson_keys: list[str] | None,
        max_level: int | None,
        labels: list[str] | None,
        meaning_languages: list[str] | None,
        test_id: str | None,
    ) -> dict:
        """The columns that say what the homework is, checked.

        Every one of them is returned, the other kind's as ``None``, so turning
        deck homework into a test (or back) leaves nothing stale behind.
        """
        if kind is AssignmentKind.deck_practice:
            deck = await self._decks.resolve(deck_id or "")
            if deck is None:
                raise AssessmentError("Choose a deck for this homework.")
            exercise = get_exercise(mode or "")
            if exercise is None:
                raise AssessmentError(f"Unknown exercise type '{mode}'.")
            if not exercise.homework:
                raise AssessmentError("That exercise cannot be set as homework.")
            return {
                "kind": models.AssignmentKind.deck_practice,
                "deck_id": deck.id,
                "mode": mode,
                "question_count": max(1, int(question_count or 10)),
                "lesson_keys": await self._lesson_keys(deck, lesson_keys),
                "max_level": max_level,
                "labels": clean_labels(labels) or None,
                "meaning_languages": await self._meaning_languages(deck, meaning_languages, rooms),
                "test_id": None,
            }
        test = await self._owned_test(test_id or "", teacher)
        if not test.questions:
            raise AssessmentError("That test has no questions yet.")
        return {
            "kind": models.AssignmentKind.test,
            "deck_id": None,
            "mode": None,
            "question_count": None,
            "lesson_keys": None,
            "max_level": None,
            "labels": None,
            "meaning_languages": None,
            "test_id": test.id,
        }

    async def _check_homework_closes(self, assignment: models.Assignment) -> None:
        """Homework setting a test that shows answers on closing needs a
        deadline, that is when it closes, before anybody can start it."""
        if assignment.test_id is None or assignment.due_at is not None:
            return
        if await self._unscheduled(assignment.id, assignment.classrooms):
            return
        test = await self._assessments.get_test(str(assignment.test_id))
        if test is not None and rule_of(test.results_shown) is ResultsShown.on_close:
            raise AssessmentError(
                "This test shows students their answers when it closes, so the homework "
                "needs a deadline. Set one, or change when the test shows answers."
            )

    async def _homework_classrooms(
        self, classroom_ids: list[str], teacher: User
    ) -> list[models.Classroom]:
        rooms = await self._owned_classrooms(classroom_ids, teacher)
        if not rooms:
            raise AssessmentError("Choose at least one class for this homework.")
        return rooms

    async def delete_assignment(self, assignment_id: str, teacher: User) -> None:
        await self._assessments.delete_assignment(
            await self._owned_assignment(assignment_id, teacher)
        )

    async def list_assignments(
        self, user: User, *, classroom_id: str | None = None
    ) -> list[Assignment]:
        """Homework of the classes the user teaches, with everybody's results, and
        of those they joined, with only their own. A teacher may have both."""
        user_id = _require_uuid(user.id)
        taught = (
            {row.id for row in await self._classrooms.for_teacher(user_id)} if user.can_teach else set()
        )
        joined = set(await self._classrooms.member_classroom_ids(user_id))
        if classroom_id is not None:
            wanted = {as_uuid(classroom_id)}
            taught, joined = taught & wanted, joined & wanted

        assignments = await self._assessments.for_classrooms([*taught, *joined])
        closed = await self._curricula.closed_in(
            [item.id for item in assignments], datetime.now(timezone.utc)
        )
        opened = {
            item.id: {room.id for room in item.classrooms} & joined - closed.get(item.id, set())
            for item in assignments
        }
        # Homework is only ever set for its author's own classes, so it is
        # either the user's own or set for them, never both.
        own = [item for item in assignments if any(room.id in taught for room in item.classrooms)]
        received = [item for item in assignments if item not in own and opened[item.id]]
        decorated = {
            item.id: item
            for item in [
                *await self._decorate_many(own, user, is_teacher=True),
                *await self._decorate_many(received, user, is_teacher=False, visible=opened),
            ]
        }
        return [decorated[str(item.id)] for item in assignments if str(item.id) in decorated]

    async def get_assignment(self, assignment_id: str, user: User) -> Assignment:
        assignment = await self._assessments.get_assignment(assignment_id)
        if assignment is None:
            raise AssessmentError("Homework was not found.")
        if str(assignment.teacher_id) == user.id:
            return await self._decorate([assignment], user, is_teacher=True)
        mine = await self._opened_to(assignment, user)
        if not mine:
            raise AssessmentError("Homework was not found.")
        return await self._decorate([assignment], user, is_teacher=False, visible={assignment.id: mine})

    # -- results ---------------------------------------------------------
    async def _decorate(
        self,
        assignments: list[models.Assignment],
        user: User,
        *,
        is_teacher: bool,
        visible: dict[uuid.UUID, set[uuid.UUID]] | None = None,
    ) -> Assignment:
        decorated = await self._decorate_many(
            assignments, user, is_teacher=is_teacher, visible=visible
        )
        return decorated[0]

    async def _decorate_many(
        self,
        assignments: list[models.Assignment],
        user: User,
        *,
        is_teacher: bool,
        visible: dict[uuid.UUID, set[uuid.UUID]] | None = None,
    ) -> list[Assignment]:
        """``visible``: for a student, the classes that gave them each homework —
        the only ones named."""
        if not assignments:
            return []

        ids = [item.id for item in assignments]
        user_id = _require_uuid(user.id)
        summaries = await self._assessments.summaries(
            ids, student_id=None if is_teacher else user_id
        )

        class_sizes: dict[uuid.UUID, int] = {}
        if is_teacher:
            counts = await self._classrooms.counts(
                list({room.id for item in assignments for room in item.classrooms})
            )
            class_sizes = {key: value[0] for key, value in counts.items()}

        decks = await self._decks_of(assignments)

        result: list[Assignment] = []
        now = datetime.now(timezone.utc)
        for item in assignments:
            rows = summaries.get(item.id, [])
            mine = next((r for r in rows if r.student_id == user.id), None)
            release = (
                _homework_release(item, item.test, mine.attempts if mine else 0).public(now)
                if not is_teacher and item.test is not None
                else None
            )
            result.append(
                AssessmentRepository.assignment_to_domain(
                    item,
                    deck=decks.get(item.deck_id) if item.deck_id else None,
                    my_submission=None if is_teacher else mine,
                    release=release,
                    submissions=rows if is_teacher else None,
                    # Summed over the classes, as for tests: places, not people.
                    class_size=(
                        sum(class_sizes.get(room.id, 0) for room in item.classrooms)
                        if is_teacher
                        else None
                    ),
                    visible_classrooms=visible[item.id] if visible is not None else None,
                )
            )
        return result

    async def _decks_of(
        self, assignments: list[models.Assignment]
    ) -> dict[uuid.UUID, models.Deck]:
        """Every deck these assignments practise."""
        deck_ids = {item.deck_id for item in assignments if item.deck_id}
        decks: dict[uuid.UUID, models.Deck] = {}
        for deck_id in deck_ids:
            row = await self._session.get(models.Deck, deck_id)
            if row is not None:
                decks[deck_id] = row
        return decks

    # -- helpers ---------------------------------------------------------
    async def _lesson_keys(self, deck: models.Deck, keys: list[str] | None) -> list[str] | None:
        """Check the chosen lessons exist in the deck. Empty means "all"."""
        if not keys:
            return None
        if await self._decks.unknown_lessons(deck, keys):
            raise AssessmentError("Some of the chosen lessons are not in that deck.")
        return list(dict.fromkeys(keys))

    async def _meaning_languages(
        self, deck: models.Deck, chosen: list[str] | None, rooms: list[models.Classroom]
    ) -> list[str] | None:
        """The languages allowed, in the deck's order. Unless the teacher chose,
        those of the classes; for a class without one, or with one the deck does
        not have, the deck's first, which its courses are written in.
        ``defaultLanguages`` in the app's homework editor is the same rule."""
        languages = await self._decks.languages_of(deck)
        if not languages and not chosen:
            return None
        if not chosen:
            chosen = [
                room.meaning_language if room.meaning_language in languages else languages[0]
                for room in rooms
            ]
        if not set(chosen) <= set(languages):
            raise AssessmentError("That deck has no meanings in one of the chosen languages.")
        return [language for language in languages if language in chosen]

    async def _member_of(
        self, rooms: list[models.Classroom], user: User
    ) -> set[uuid.UUID]:
        """Which of these classes the user is in."""
        return {room.id for room in rooms if await self._is_member(room.id, user)}

    async def _opened_to(
        self, work: models.Assignment | models.Test, user: User
    ) -> set[uuid.UUID]:
        """The user's classes that have this homework or test by now: one whose
        curriculum has not reached it does not count."""
        closed = await self._curricula.closed_in([work.id], datetime.now(timezone.utc))
        return await self._member_of(work.classrooms, user) - closed.get(work.id, set())

    async def _unscheduled(self, work_id: uuid.UUID, rooms: list[models.Classroom]) -> bool:
        """Whether in every class it waits in a unit that has no date yet."""
        return bool(rooms) and {room.id for room in rooms} <= await self._curricula.unscheduled_in(work_id)

    async def _unit_of(
        self, unit_id: str | None, rooms: list[models.Classroom]
    ) -> models.ClassUnit | None:
        if unit_id is None:
            return None
        unit = await self._curricula.get_unit(unit_id)
        if unit is None or all(room.id != unit.classroom_id for room in rooms):
            raise AssessmentError("Unit was not found.")
        return unit

    async def _check_test_release(self, test: models.Test) -> None:
        _check_release(
            rule_of(test.results_shown),
            test.max_attempts,
            test.due_at,
            unsat=not test.classrooms or await self._unscheduled(test.id, test.classrooms),
        )

    async def _is_member(self, classroom_id: uuid.UUID | None, user: User) -> bool:
        student_id = as_uuid(user.id)
        if classroom_id is None or student_id is None:
            return False
        return await self._classrooms.is_member(classroom_id, student_id)

    async def _owned_classroom(self, classroom_id: str, teacher: User) -> models.Classroom:
        classroom = await self._classrooms.get(classroom_id)
        if classroom is None or str(classroom.teacher_id) != teacher.id:
            raise AssessmentError("Class was not found.")
        return classroom

    async def _owned_classroom_id(
        self, classroom_id: str | None, teacher: User
    ) -> uuid.UUID | None:
        if not classroom_id:
            return None
        return (await self._owned_classroom(classroom_id, teacher)).id

    async def _owned_classrooms(
        self, classroom_ids: list[str], teacher: User
    ) -> list[models.Classroom]:
        """Resolve every id, refusing any class this teacher does not own.

        Checked one at a time rather than with a single `IN` query because a
        teacher naming someone else's class should be told so, not silently
        given a shorter list than they asked for.
        """
        rooms: list[models.Classroom] = []
        seen: set[uuid.UUID] = set()
        for classroom_id in classroom_ids:
            room = await self._owned_classroom(classroom_id, teacher)
            if room.id not in seen:
                seen.add(room.id)
                rooms.append(room)
        return rooms

    async def _owned_test(self, test_id: str, teacher: User) -> models.Test:
        test = await self._assessments.get_test(test_id)
        if test is None or str(test.teacher_id) != teacher.id:
            raise AssessmentError("Test was not found.")
        return test

    async def _owned_assignment(self, assignment_id: str, teacher: User) -> models.Assignment:
        assignment = await self._assessments.get_assignment(assignment_id)
        if assignment is None or str(assignment.teacher_id) != teacher.id:
            raise AssessmentError("Homework was not found.")
        return assignment

    # ==================================================================
    # Taking an assignment
    # ==================================================================
    async def assignment_for_attempt(
        self, assignment_id: str, student: User
    ) -> models.Assignment:
        """Homework an attempt can be filed against. Also when its unit is closed
        by now: the teacher may have moved it after the work was done."""
        assignment = await self._assessments.get_assignment(assignment_id)
        if assignment is None:
            raise AssessmentError("Homework was not found.")
        if not await self._member_of(assignment.classrooms, student):
            raise AssessmentError("Homework was not found.")
        # Deleting a deck or a test keeps the homework (and its results) but
        # empties the link: say so, rather than fail on a missing deck.
        if assignment.kind is models.AssignmentKind.deck_practice and assignment.deck_id is None:
            raise AssessmentError("The deck this homework practised was deleted, so it can no longer be done.")
        if assignment.kind is models.AssignmentKind.test and assignment.test_id is None:
            raise AssessmentError("The test this homework set was deleted, so it can no longer be done.")
        return assignment

    async def assignment_for_start(
        self, assignment_id: str, student: User
    ) -> models.Assignment:
        """Homework a student may begin an attempt at right now.

        Homework that sets a test also follows the test's rules: its limit on
        attempts, counted for this homework, and, when answers are shown on
        closing, no starting after the homework's deadline. A late start
        would come after the answers are out.
        """
        assignment = await self.assignment_for_attempt(assignment_id, student)
        if not await self._opened_to(assignment, student):
            raise AssessmentError("Homework was not found.")
        if assignment.kind is not models.AssignmentKind.test or assignment.test is None:
            return assignment
        used = await self._assessments.attempt_count(assignment.id, _require_uuid(student.id))
        release = _homework_release(assignment, assignment.test, used)
        _check_attempts_left(release, "homework")
        now = datetime.now(timezone.utc)
        if (
            release.rule is ResultsShown.on_close
            and assignment.due_at is not None
            and now >= assignment.due_at
        ):
            raise AssessmentError(
                "This homework has closed: its answers are shown after the deadline, "
                "so it cannot be started late."
            )
        return assignment

    async def hand_in_release(
        self, *, student: User, test_id: str | None, assignment_id: str | None
    ) -> Release | None:
        """The rules a paper about to be handed in falls under, checked.

        Refuses a paper over the limit (several started side by side, say)
        and one handed in after the answers came out. ``None`` for a session
        that is neither a test nor homework that sets one.
        """
        student_id = _require_uuid(student.id)
        release: Release | None = None
        if test_id:
            test = await self._assessments.get_test(test_id)
            if test is not None:
                used = await self._assessments.test_attempt_count(test.id, student_id)
                release = _test_release(test, used)
        elif assignment_id:
            assignment = await self._assessments.get_assignment(assignment_id)
            if assignment is not None and assignment.test is not None:
                used = await self._assessments.attempt_count(assignment.id, student_id)
                release = _homework_release(assignment, assignment.test, used)
        if release is None:
            return None
        _check_attempts_left(release, "test")
        if release.hand_in_closed(datetime.now(timezone.utc)):
            raise AssessmentError(
                "This test has closed and its answers are out, so papers can no longer be handed in."
            )
        return release

    async def load_test_questions(self, test_id: uuid.UUID) -> models.Test:
        test = await self._assessments.get_test(str(test_id))
        if test is None or not test.questions:
            raise AssessmentError("That test is no longer available.")
        return test

    async def record_attempt(
        self,
        assignment: models.Assignment,
        student: User,
        *,
        score: float,
        max_score: float,
        completed_at: datetime | None = None,
        review: list[dict] | None = None,
    ) -> SubmissionSummary:
        """File one attempt.

        ``completed_at`` is given for homework done offline: lateness is then
        judged by when the work was finished, not by when the phone next found
        a connection. The attempt is marked as offline so the teacher can see
        which timestamps came from a device rather than from the server.
        """
        now = datetime.now(timezone.utc)
        submission = await self._assessments.record_submission(
            assignment_id=assignment.id,
            student_id=_require_uuid(student.id),
            score=score,
            max_score=max_score,
            min_pass_rate=assignment.min_pass_rate,
            due_at=assignment.due_at,
            submitted_at=completed_at or now,
            completed_offline=completed_at is not None,
            synced_at=now if completed_at is not None else None,
            review=review,
        )
        attempts = await self._assessments.attempt_count(
            assignment.id, _require_uuid(student.id)
        )
        return SubmissionSummary(
            student_id=student.id,
            display_name=student.display_name,
            attempts=attempts,
            best_score=submission.score,
            max_score=submission.max_score,
            best_pass_rate=submission.pass_rate,
            passed=submission.passed,
            last_submitted_at=submission.submitted_at,
            late=submission.late,
            offline=submission.completed_offline,
        )


def _check_release(
    rule: ResultsShown, max_attempts: int | None, due_at: datetime | None, *, unsat: bool
) -> None:
    """When answers are shown has to be a time that comes.

    ``unsat``: nobody can sit it yet, so it needs no deadline. A template's copy
    is checked when it is saved, a unit without a date when it gets one.
    """
    if rule is ResultsShown.after_last_attempt and max_attempts is None:
        raise AssessmentError(
            "Answers shown after the last attempt need a limit on attempts. Set one, "
            "or choose another time to show answers."
        )
    if rule is ResultsShown.on_close and due_at is None and not unsat:
        raise AssessmentError(
            "Answers are shown when the test closes, but it has no deadline. Set a "
            "deadline, or choose another time to show answers."
        )


def _test_release(test: models.Test, attempts: int) -> Release:
    """A test sat on the Tests tab: it closes at its own deadline."""
    return Release(rule_of(test.results_shown), test.max_attempts, attempts, test.due_at)


def _homework_release(
    assignment: models.Assignment, test: models.Test, attempts: int
) -> Release:
    """A test set as homework: the test's rules, the homework's attempts and deadline."""
    return Release(rule_of(test.results_shown), test.max_attempts, attempts, assignment.due_at)


def _check_attempts_left(release: Release, what: str) -> None:
    if release.attempts_left == 0:
        count = release.max_attempts
        raise AssessmentError(
            f"You have used all {count} attempt{'s' if count != 1 else ''} at this {what}."
        )


def _my_results(
    title: str,
    rows: list[models.TestSubmission] | list[models.AssignmentSubmission],
    release: Release | None,
) -> MyResults:
    """Own attempts, with their papers only once the answers are out."""
    now = datetime.now(timezone.utc)
    shown = release is None or release.shown(now)
    attempts = [attempt_of(item) for item in rows]
    if not shown:
        attempts = [attempt.model_copy(update={"questions": []}) for attempt in attempts]
    return MyResults(
        title=title,
        attempts=attempts,
        release=release.public(now) if release is not None else None,
    )


def _check_pass_mark(rate: float) -> None:
    if not 0.0 <= rate <= 1.0:
        raise AssessmentError("The pass mark must be between 0% and 100%.")


def _check_window(
    available_from: datetime | None, due_at: datetime | None, *, new_deadline: bool
) -> None:
    """A test's deadline comes after it opens, and a newly set one is ahead."""
    if due_at is None:
        return
    if new_deadline and due_at <= datetime.now(timezone.utc):
        raise AssessmentError("The deadline is already in the past.")
    if available_from is not None and due_at <= available_from:
        raise AssessmentError("The deadline must be after the test opens.")


def _sentence(message: str) -> str:
    return message[:1].upper() + message[1:] + "."


def _validate_accepted(index: int, rows: list[dict] | None) -> list[dict]:
    """The extra answers of question ``index``: trimmed, checked, deduplicated."""
    accepted: list[dict] = []
    seen: set[tuple[bool, str]] = set()
    for row_number, row in enumerate(rows or [], start=1):
        text = (row.get("text") or "").strip()
        if not text:
            continue  # the editor's spare row
        is_pattern = bool(row.get("is_pattern"))
        if is_pattern:
            try:
                compile_pattern(text)
            except PatternError as exc:
                raise AssessmentError(f"Question {index}, answer {row_number}: {exc}.") from exc
            key = (True, text)
        else:
            if len(text) > MAX_ANSWER_LENGTH:
                raise AssessmentError(
                    f"Question {index}, answer {row_number}: "
                    f"an answer can be at most {MAX_ANSWER_LENGTH} characters."
                )
            key = (False, normalise_reading(text))
            if not key[1]:
                continue
        if key in seen:
            continue
        seen.add(key)
        accepted.append({"text": text, "is_pattern": is_pattern})

    if len(accepted) > MAX_ACCEPTED_ANSWERS:
        raise AssessmentError(
            f"Question {index} can accept at most {MAX_ACCEPTED_ANSWERS} further answers."
        )
    return accepted


async def _kana_answer(
    index: int, item: dict, expected: str, analyzer: TextAnalyzer
) -> str | None:
    """The model answer in kana, when the teacher asked for it to be accepted.

    Kept as typed when the teacher wrote it, worked out from the library when
    they left it empty. A model answer with no kanji has no other form.
    """
    if not item.get("accept_kana") or not contains_kanji(expected):
        return None
    typed = (item.get("kana_answer") or "").strip()
    if typed:
        if contains_kanji(typed):
            raise AssessmentError(f"Question {index}: write the kana form without kanji.")
        if len(typed) > MAX_ANSWER_LENGTH:
            raise AssessmentError(
                f"Question {index}: the kana form can be at most {MAX_ANSWER_LENGTH} characters."
            )
        return typed
    form = await analyzer.kana_form(expected)
    if form.kana is None:
        raise AssessmentError(
            f"Question {index}: the reading of {'、'.join(form.unknown)} is not known; "
            "type the kana form."
        )
    return form.kana[:MAX_ANSWER_LENGTH]


def _clean(value: str, message: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise AssessmentError(message)
    return cleaned[:128]


def _require_uuid(value: str) -> uuid.UUID:
    parsed = as_uuid(value)
    if parsed is None:
        raise AssessmentError("Not signed in.")
    return parsed
