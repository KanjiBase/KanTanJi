"""Single words from KanjiBase itself.

The synced library holds only what a course teaches. A word KanjiBase has
outside any course, such as one just accepted from a learner, is found here.
"""

from __future__ import annotations

from typing import Any

from app.core.config import Settings
from app.models.word import DictionaryReading, KanjiBaseWord, WordLookup
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.kana import normalise_reading, to_hiragana
from app.services.library_sync import KanjiBaseClient
from app.services.text_analyzer import spellings_of

#: A learner is waiting for these, unlike the library sync.
TIMEOUT_SECONDS = 5.0
MAX_WORDS = 20


def client_for(settings: Settings, *, timeout: float = TIMEOUT_SECONDS) -> KanjiBaseClient:
    return KanjiBaseClient(settings.kanjibase_url, timeout=timeout)


def word_from(entity: dict[str, Any], *, query: str | None = None) -> KanjiBaseWord:
    """A word of KanjiBase's ``/entities`` as a deck would hold it."""
    data = entity["data"]
    segments = parse_tango(data["tango"])
    return KanjiBaseWord(
        kb_entity_id=entity["id"],
        tango=data["tango"],
        surface=surface_of(segments),
        reading=reading_of(segments),
        segments=segments,
        meanings=dict(data.get("meaning") or {}),
        labels=list(dict.fromkeys([*(data.get("labels") or []), *(data.get("tags") or [])])),
        exact=query is not None
        and any(
            query == surface or _kana(query) == _kana(reading)
            for surface, reading, _ in spellings_of(segments)
        ),
    )


async def lookup(client: KanjiBaseClient, query: str) -> WordLookup:
    """What KanjiBase has for a word: written, read or meaning what was asked."""
    words: dict[tuple[str, str], KanjiBaseWord] = {}
    for entity in await client.search_words(query, limit=MAX_WORDS):
        word = word_from(entity, query=query)
        # KanjiBase lists a word under each of its kanji: to a learner it is one.
        words.setdefault((word.surface, word.reading), word)
    return WordLookup(
        words=sorted(words.values(), key=lambda word: not word.exact),
        readings=[
            DictionaryReading(reading=one["reading"], tango=one["furigana"])
            for one in await client.readings(query)
        ],
    )


async def find(client: KanjiBaseClient, entity_id: str) -> KanjiBaseWord | None:
    return (await find_all(client, [entity_id])).get(entity_id)


async def find_all(client: KanjiBaseClient, entity_ids: list[str]) -> dict[str, KanjiBaseWord]:
    """Those KanjiBase has, by id."""
    return {entity["id"]: word_from(entity) for entity in await client.words(entity_ids)}


def _kana(text: str) -> str:
    return to_hiragana(normalise_reading(text))
