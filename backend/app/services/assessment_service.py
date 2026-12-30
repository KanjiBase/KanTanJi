"""Tests and homework.

Both are made of parts, which are steps like those of a class's units
(``app.steps``, ``work_parts``). A test is a fixed set of questions sat in one
go, so the whole class sits the same paper. Homework is a set of things to do by
a deadline, each with attempts of its own; when it is passed is worked out from
them (``homework_results``).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.classroom import (
    Assignment,
    AttemptRecord,
    MyResults,
    PassRule,
    ResultsShown,
    SubmissionSummary,
    Test,
    TestForStudent,
    TestForTeacher,
    WorkPart,
)
from app.models.user import User
from app.repositories.assessment_repository import AssessmentRepository, part_to_domain
from app.repositories.classroom_repository import ClassroomRepository, as_uuid
from app.repositories.curriculum_repository import CurriculumRepository
from app.repositories.deck_repository import DeckRepository
from app.schemas.classroom import (
    AnswerPreviewResponse,
    GuessedReadingPublic,
    PartInput,
    PatternProblem,
    SamplePreview,
    TestQuestionInput,
)
from app.services.answer_release import Release, rule_of
from app.services.answer_matching import (
    AcceptedAnswer,
    PatternError,
    compile_pattern,
    grade_typed,
)
from app.services.assessment_error import AssessmentError
from app.services.homework_results import HomeworkResults, is_graded, open_parts
from app.services.kana import contains_kanji, normalise_reading
from app.services.test_review import attempt_of
from app.services.text_analyzer import TextAnalyzer
from app.services.unit_access import UnitAccess
from app.services.work_parts import WorkParts
from app.steps.registry import get_kind, shown, title_of

logger = logging.getLogger(__name__)


class AssessmentService:
    def __init__(
        self,
        session: AsyncSession,
        assessments: AssessmentRepository,
        classrooms: ClassroomRepository,
        decks: DeckRepository,
        curricula: CurriculumRepository,
        access: UnitAccess,
        parts: WorkParts,
        results: HomeworkResults,
    ) -> None:
        self._session = session
        self._assessments = assessments
        self._classrooms = classrooms
        self._decks = decks
        self._curricula = curricula
        self._access = access
        self._parts = parts
        self._results = results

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
        mine = await self._access.opened_to(row, user)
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
        parts: list[PartInput],
        due_at: datetime | None = None,
        max_attempts: int | None = None,
        results_shown: ResultsShown = ResultsShown.on_close,
        unit_id: str | None = None,
    ) -> Test:
        teacher_id = _require_uuid(teacher.id)
        rooms = await self._owned_classrooms(classroom_ids, teacher)
        unit = await self._unit_of(unit_id, rooms)
        _check_window(available_from, due_at, new_deadline=due_at is not None)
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
            await self._curricula.add_step(unit, {"kind": "test", "test_id": test.id})
        await self._check_test_release(test)
        await self._parts.save(test, parts)
        return AssessmentRepository.test_to_domain(await self._owned_test(str(test.id), teacher), include_answers=True)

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
        parts: list[PartInput] | None = None,
        questions: list[TestQuestionInput] | None = None,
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
            parts = _questions_of(test, questions)
        if parts is not None:
            await self._parts.save(test, parts)
        await self._session.flush()
        test = await self._owned_test(test_id, teacher)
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
        closed = await self._access.closed_in([row.id for row in rows], student)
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

        if not await self._access.opened_to(row, student):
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
        if not rows and not await self._access.opened_to(row, student):
            raise AssessmentError("Test was not found.")
        return _my_results(row.title, rows, _test_release(row, len(rows)))

    async def my_assignment_results(
        self, assignment_id: str, student: User, part_id: str | None = None
    ) -> MyResults:
        """A student's own attempts at one part of homework, with their papers
        (kept for a part that is a test or questions)."""
        assignment = await self._assessments.get_assignment(assignment_id)
        if assignment is None:
            raise AssessmentError("Homework was not found.")
        part = _part_of(assignment, part_id)
        rows = await self._assessments.own_assignment_submissions(part.id, _require_uuid(student.id))
        if not rows and not await self._access.opened_to(assignment, student):
            raise AssessmentError("Homework was not found.")
        title = shown(part).title if len(assignment.parts) > 1 else assignment.title
        return _my_results(title or assignment.title, rows, _part_release(assignment, part, len(rows)))

    async def draw_questions(self, teacher: User, deck_id: str, settings: dict) -> list[TestQuestionInput]:
        return await self._parts.draw(_require_uuid(teacher.id), deck_id, settings)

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
        parts: list[PartInput],
        pass_rule: PassRule = PassRule.each,
        in_order: bool = False,
        due_at: datetime | None = None,
        min_pass_rate: float = 0.6,
        unit_id: str | None = None,
    ) -> Assignment:
        rooms = await self._homework_classrooms(classroom_ids, teacher)
        unit = await self._unit_of(unit_id, rooms)
        _check_pass_mark(min_pass_rate)
        if due_at is not None and due_at <= datetime.now(timezone.utc):
            raise AssessmentError("The deadline is already in the past.")

        assignment = await self._assessments.create_assignment(
            rooms,
            teacher_id=_require_uuid(teacher.id),
            title=_clean(title, "Give the homework a title."),
            instructions=instructions.strip(),
            due_at=due_at,
            min_pass_rate=min_pass_rate,
            pass_rule=pass_rule.value,
            in_order=in_order,
        )
        await self._parts.save(assignment, parts)
        if unit is not None:
            await self._curricula.add_step(unit, {"kind": "homework", "assignment_id": assignment.id})
        assignment = await self._owned_assignment(str(assignment.id), teacher)
        await self._check_homework_closes(assignment)
        return await self._decorate([assignment], teacher, is_teacher=True)

    async def update_assignment(
        self,
        assignment_id: str,
        teacher: User,
        *,
        title: str | None = None,
        instructions: str | None = None,
        classroom_ids: list[str] | None = None,
        parts: list[PartInput] | None = None,
        only_part: PartInput | None = None,
        pass_rule: PassRule | None = None,
        in_order: bool | None = None,
        due_at: datetime | None = None,
        clear_due_at: bool = False,
        min_pass_rate: float | None = None,
    ) -> Assignment:
        """Change any part of the homework.

        ``parts`` become its parts. What was handed in for one that stays keeps
        its score: it was marked against what was set at the time.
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
        if only_part is not None:
            if len(assignment.parts) != 1:
                raise AssessmentError("This homework has several parts. Update the app to change it.")
            # In its place, so that what was handed in stays with the homework.
            parts = [only_part.model_copy(update={"id": str(assignment.parts[0].id)})]
        if parts is not None:
            await self._parts.save(assignment, parts)
        if pass_rule is not None:
            assignment.pass_rule = pass_rule.value
        if in_order is not None:
            assignment.in_order = in_order
        if clear_due_at:
            assignment.due_at = None
        elif due_at is not None:
            assignment.due_at = due_at
        if min_pass_rate is not None:
            _check_pass_mark(min_pass_rate)
            assignment.min_pass_rate = min_pass_rate
        await self._session.flush()
        assignment = await self._owned_assignment(assignment_id, teacher)
        await self._check_homework_closes(assignment)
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

    async def _check_homework_closes(self, assignment: models.Assignment) -> None:
        """Homework with a paper that shows its answers on closing needs a
        deadline, that is when it closes, before anybody can start it."""
        if assignment.due_at is not None or await self._unscheduled(assignment.id, assignment.classrooms):
            return
        for part in assignment.parts:
            rules = get_kind(part.kind).rules(part)
            if rules is not None and rules[0] is ResultsShown.on_close:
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
        closed = await self._access.closed_in([item.id for item in assignments], user)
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
        mine = await self._access.opened_to(assignment, user)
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

        summaries = await self._results.of(assignments, None if is_teacher else [_require_uuid(user.id)])

        class_sizes: dict[uuid.UUID, int] = {}
        if is_teacher:
            counts = await self._classrooms.counts(
                list({room.id for item in assignments for room in item.classrooms})
            )
            class_sizes = {key: value[0] for key, value in counts.items()}

        result: list[Assignment] = []
        now = datetime.now(timezone.utc)
        for item in assignments:
            rows = summaries[item.id]
            mine = next(iter(rows), None) if not is_teacher else None
            opened = open_parts(item, mine)
            result.append(
                AssessmentRepository.assignment_to_domain(
                    item,
                    parts=[
                        part_to_domain(part, for_teacher=True, **_limits(part))
                        if is_teacher
                        else _part_for_student(item, part, mine, now, is_open=part.id in opened)
                        for part in item.parts
                    ],
                    my_submission=mine,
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

    # -- helpers ---------------------------------------------------------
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

    async def _owned_classroom(self, classroom_id: str, teacher: User) -> models.Classroom:
        classroom = await self._classrooms.get(classroom_id)
        if classroom is None or str(classroom.teacher_id) != teacher.id:
            raise AssessmentError("Class was not found.")
        return classroom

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
        self, assignment_id: str, student: User, part_id: str | None = None
    ) -> tuple[models.Assignment, models.Step]:
        """Homework, and the part of it an attempt can be filed against. Also
        when its unit is closed by now: the teacher may have moved it after the
        work was done."""
        assignment = await self._assessments.get_assignment(assignment_id)
        if assignment is None or not await self._access.member_of(assignment.classrooms, student):
            raise AssessmentError("Homework was not found.")
        part = _part_of(assignment, part_id)
        # Deleting a deck or a test keeps the homework (and its results) but
        # empties the link: say so, rather than fail on a missing deck.
        if gone := get_kind(part.kind).gone(part):
            raise AssessmentError(gone)
        [mine] = (await self._results.of([assignment], [_require_uuid(student.id)])).values()
        if part.id not in open_parts(assignment, next(iter(mine), None)):
            raise AssessmentError("Finish the parts before this one first.")
        return assignment, part

    async def assignment_for_start(
        self, assignment_id: str, student: User, part_id: str | None = None
    ) -> tuple[models.Assignment, models.Step]:
        """Homework, and the part of it a student may begin an attempt at right now.

        A paper, a test or the teacher's questions, also follows its own rules:
        its limit on attempts, counted for this part, and, when answers are
        shown on closing, no starting after the homework's deadline. A late
        start would come after the answers are out.
        """
        assignment, part = await self.assignment_for_attempt(assignment_id, student, part_id)
        if not await self._access.opened_to(assignment, student):
            raise AssessmentError("Homework was not found.")
        used = await self._assessments.attempt_count(part.id, _require_uuid(student.id))
        release = _part_release(assignment, part, used)
        if release is None:
            return assignment, part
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
        return assignment, part

    async def paper_of(self, part: models.Step) -> tuple[str, list[models.Step], uuid.UUID | None]:
        """What a student sits at a part of homework: its title, the parts of
        the paper, and the test it is, if it is one."""
        if part.test_id is None:
            return part.title, [part], None
        test = await self._assessments.get_test(str(part.test_id))
        if test is None or not test.questions:
            raise AssessmentError("That test is no longer available.")
        return test.title, test.parts, test.id

    async def hand_in_release(
        self, *, student: User, test_id: str | None, assignment_id: str | None, part_id: str | None
    ) -> Release | None:
        """The rules a paper about to be handed in falls under, checked.

        Refuses a paper over the limit (several started side by side, say)
        and one handed in after the answers came out. ``None`` for a session
        that is neither a test nor a paper set as homework.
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
            part = next((one for one in assignment.parts if str(one.id) == part_id), None) if assignment else None
            if part is not None:
                used = await self._assessments.attempt_count(part.id, student_id)
                release = _part_release(assignment, part, used)
        if release is None:
            return None
        _check_attempts_left(release, "test")
        if release.hand_in_closed(datetime.now(timezone.utc)):
            raise AssessmentError(
                "This test has closed and its answers are out, so papers can no longer be handed in."
            )
        return release

    async def record_attempt(
        self,
        assignment: models.Assignment,
        part: models.Step,
        student: User,
        *,
        score: float,
        max_score: float,
        completed_at: datetime | None = None,
        review: list[dict] | None = None,
    ) -> SubmissionSummary:
        """File one attempt at a part; how the student stands on all of it now.

        ``completed_at`` is given for homework done offline: lateness is then
        judged by when the work was finished, not by when the phone next found
        a connection. The attempt is marked as offline so the teacher can see
        which timestamps came from a device rather than from the server.
        """
        now = datetime.now(timezone.utc)
        await self._assessments.record_submission(
            assignment_id=assignment.id,
            step_id=part.id,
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
        [[standing]] = (await self._results.of([assignment], [_require_uuid(student.id)])).values()
        return standing


def _part_of(assignment: models.Assignment, part_id: str | None) -> models.Step:
    """The part named; an app from before there were parts names none, and gets the only one."""
    graded = [part for part in assignment.parts if is_graded(part)]
    if part_id is not None:
        graded = [part for part in graded if str(part.id) == part_id]
        if not graded:
            raise AssessmentError("That part of the homework was not found.")
    if len(graded) != 1:
        raise AssessmentError("This homework has several parts. Update the app to do it.")
    return graded[0]


def _limits(part: models.Step) -> dict:
    rules = get_kind(part.kind).rules(part)
    return {"results_shown": rules[0], "max_attempts": rules[1]} if rules else {}


def _part_for_student(
    assignment: models.Assignment,
    part: models.Step,
    mine: SubmissionSummary | None,
    now: datetime,
    *,
    is_open: bool,
) -> WorkPart:
    if not is_open:
        return WorkPart(id=str(part.id), kind=part.kind, title=title_of(part), is_open=False)
    result = next((one for one in mine.parts if one.step_id == str(part.id)), None) if mine else None
    release = _part_release(assignment, part, result.attempts if result else 0)
    done = {}
    if get_kind(part.kind).can_be_done(part):
        done = {"done": int(result is not None and result.passed), "total": 1}
    return part_to_domain(
        part,
        for_teacher=False,
        result=result,
        release=release.public(now) if release else None,
        **_limits(part),
        **done,
    )


def _questions_of(test: models.Test, questions: list[TestQuestionInput]) -> list[PartInput]:
    """For an app from before there were parts: a test that is only questions."""
    if len(test.parts) > 1 or any(not get_kind(part.kind).asks for part in test.parts):
        raise AssessmentError("This test has several parts. Update the app to change its questions.")
    [part] = test.parts or [None]
    return [
        PartInput(
            id=str(part.id) if part else None,
            kind=part.kind if part else "questions",
            title=part.title if part else "",
            questions=questions,
        )
    ]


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


def _part_release(assignment: models.Assignment, part: models.Step, attempts: int) -> Release | None:
    """A paper set as homework: its own rules, attempts at this part, and the
    homework's deadline. ``None`` for a part that is not a paper."""
    rules = get_kind(part.kind).rules(part)
    return Release(rules[0], rules[1], attempts, assignment.due_at) if rules else None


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
