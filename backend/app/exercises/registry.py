"""The exercises there are. Everything that depends on the exercise asks here."""

from __future__ import annotations

from app.exercises.base import Exercise
from app.exercises.cards import CardMeaning, CardRecall, DrawKanji
from app.exercises.imi_to_reading import ImiToReading
from app.exercises.imi_to_tango import ImiToTango
from app.exercises.tango_to_imi import TangoToImi
from app.exercises.tango_to_reading import TangoToReading
from app.exercises.tango_to_reading_choice import TangoToReadingChoice

_EXERCISES: dict[str, Exercise] = {
    exercise.key: exercise
    for exercise in (
        TangoToImi(), TangoToReading(), ImiToTango(), ImiToReading(), TangoToReadingChoice(),
        CardMeaning(), CardRecall(), DrawKanji(),
    )
}

#: What homework and links from before there was a choice of exercise mean.
DEFAULT_MODE = TangoToImi.key


def get_exercise(key: str) -> Exercise | None:
    return _EXERCISES.get(key)


def available_exercises() -> list[Exercise]:
    return list(_EXERCISES.values())
