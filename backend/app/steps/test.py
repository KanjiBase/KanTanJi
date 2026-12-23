"""A test; done once handed in."""

from __future__ import annotations

from app.steps.base import Place, StepError, StepKind, one_each


class TestStep(StepKind):
    key = "test"

    async def columns(self, given, place: Place) -> dict:
        row = await place.assessments.get_test(given.test_id or "")
        if row is None or all(room.id != place.room.id for room in row.classrooms):
            raise StepError("Only homework and tests set for this class can go into its units.")
        return {"test_id": row.id}

    def shown(self, step) -> dict:
        return {"title": step.test.title, "test_id": str(step.test_id), "due_at": step.test.due_at}

    async def progress(self, steps, learners, records) -> dict:
        handed_in = await records.curricula.tests_handed_in(learners, [step.test_id for step in steps])
        return {step.id: one_each(handed_in, step.test_id) for step in steps}

    def copied(self, step, copies) -> dict:
        return {"test_id": copies[step.test_id]}

    async def duplicated(self, step, place: Place) -> dict:
        row = await place.assessments.get_test(str(step.test_id))
        copy = await place.assessments.copy_test(
            row, [place.room], available_from=row.available_from, due_at=row.due_at
        )
        return {"test_id": copy.id}
