"""A piece of homework; done once passed."""

from __future__ import annotations

from app.steps.base import Place, StepError, StepKind, one_each


class HomeworkStep(StepKind):
    key = "homework"

    async def columns(self, given, place: Place) -> dict:
        row = await place.assessments.get_assignment(given.assignment_id or "")
        if row is None or all(room.id != place.room.id for room in row.classrooms):
            raise StepError("Only homework and tests set for this class can go into its units.")
        return {"assignment_id": row.id}

    def shown(self, step) -> dict:
        return {
            "title": step.assignment.title,
            "assignment_id": str(step.assignment_id),
            "due_at": step.assignment.due_at,
        }

    async def progress(self, steps, learners, records) -> dict:
        ids = [step.assignment_id for step in steps]
        passed = await records.curricula.homework_passed(learners, ids)
        handed_in = await records.curricula.homework_handed_in(learners, ids)
        return {step.id: one_each(passed, step.assignment_id, handed_in) for step in steps}

    def copied(self, step, copies) -> dict:
        return {"assignment_id": copies[step.assignment_id]}

    async def duplicated(self, step, place: Place) -> dict:
        row = await place.assessments.get_assignment(str(step.assignment_id))
        copy = await place.assessments.copy_assignment(row, [place.room], due_at=row.due_at, test_id=row.test_id)
        return {"assignment_id": copy.id}
