"""A test; done once handed in, and in homework once passed."""

from __future__ import annotations

from app.services.answer_release import rule_of
from app.steps.base import Place, StepError, StepKind, one_each


class TestStep(StepKind):
    key = "test"
    places = frozenset({"unit", "homework"})
    graded = True

    async def columns(self, given, place: Place) -> dict:
        row = await place.assessments.get_test(given.test_id or "")
        if place.where == "homework":
            if row is None or row.teacher_id != place.teacher_id:
                raise StepError("Test was not found.")
            if not row.questions:
                raise StepError("That test has no questions yet.")
        elif row is None or all(room.id != place.room.id for room in row.classrooms):
            raise StepError("Only homework and tests set for this class can go into its units.")
        return {"test_id": row.id}

    def gone(self, step) -> str | None:
        if step.test_id is None:
            return "The test this homework set was deleted, so it can no longer be done."
        return None

    def rules(self, step):
        test = step.test
        return (rule_of(test.results_shown), test.max_attempts) if test else None

    def shown(self, step) -> dict:
        if step.test is None:
            return {"title": step.title, "available": False}
        return {"title": step.test.title, "test_id": str(step.test_id), "due_at": step.test.due_at}

    async def progress(self, steps, learners, records) -> dict:
        handed_in = await records.curricula.tests_handed_in(learners, [step.test_id for step in steps if step.test_id])
        return {step.id: one_each(handed_in, step.test_id) for step in steps if step.test_id}

    def copied(self, step, copies) -> dict:
        return {"test_id": copies.get(step.test_id, step.test_id)}

    async def duplicated(self, step, place: Place) -> dict:
        row = await place.assessments.get_test(str(step.test_id))
        copy = await place.assessments.copy_test(
            row, [place.room], {}, available_from=row.available_from, due_at=row.due_at
        )
        return {"test_id": copy.id}
