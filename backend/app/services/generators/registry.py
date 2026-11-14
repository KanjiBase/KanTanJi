"""Registry of available exercise types."""

from __future__ import annotations

from app.services.generators.base import QuestionGenerator
from app.services.generators.imi_to_reading import ImiToReadingGenerator
from app.services.generators.imi_to_tango import ImiToTangoGenerator
from app.services.generators.tango_to_imi import TangoToImiGenerator
from app.services.generators.tango_to_reading import TangoToReadingGenerator

_GENERATORS: dict[str, QuestionGenerator] = {}


def register(generator: QuestionGenerator) -> QuestionGenerator:
    _GENERATORS[generator.key] = generator
    return generator


register(TangoToImiGenerator())
register(TangoToReadingGenerator())
register(ImiToTangoGenerator())
register(ImiToReadingGenerator())

DEFAULT_MODE = TangoToImiGenerator.key


def get_generator(key: str) -> QuestionGenerator | None:
    return _GENERATORS.get(key)


def available_generators() -> list[QuestionGenerator]:
    return list(_GENERATORS.values())
