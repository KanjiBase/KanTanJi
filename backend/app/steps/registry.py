"""The kinds of steps there are. Everything that depends on the kind asks here."""

from __future__ import annotations

from app.db import models
from app.steps.base import StepKind
from app.steps.exercise import ExerciseStep
from app.steps.file import FileStep
from app.steps.homework import HomeworkStep
from app.steps.note import NoteStep
from app.steps.reading import ReadingStep
from app.steps.test import TestStep

_KINDS: dict[str, StepKind] = {
    kind.key: kind
    for kind in (ExerciseStep(), ReadingStep(), FileStep(), NoteStep(), HomeworkStep(), TestStep())
}


def get_kind(key: str) -> StepKind | None:
    return _KINDS.get(key)


def step_kinds() -> list[StepKind]:
    return list(_KINDS.values())


def title_of(step: models.Step) -> str:
    """What it is called: by its own title, or by what it refers to."""
    shown = get_kind(step.kind).shown(step)
    return shown["title"] or shown.get("deck_title") or shown.get("file", {}).get("name", "")
