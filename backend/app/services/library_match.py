"""Matching an import against the library, and taking KanjiBase's data into it.

When a learner imports a deck of their own, every kanji in it that the synced
library also teaches is compared with the library's — which is KanjiBase's,
released and reviewed. The import page shows each of them, the file's data
beside KanjiBase's, and the learner decides what to take:

* **readings** — KanjiBase's on- and kun-readings instead of the file's;
* **meaning** — KanjiBase's meaning instead of the file's;
* **words** — KanjiBase's words for that kanji that the file does not have,
  all of them or some.

Taking the readings or the meaning stores *nothing* on the deck, so it shows
the shared kanji row's data and follows later library syncs. Taken words are
copied into the deck, carrying their KanjiBase id, every language's meanings and
labels. Keeping the file's data is the default for anything not chosen.

The match is computed from the database both for the preview and again when
the import is committed, so nothing the client sends back is trusted as data:
a choice only says *which* of the server's own matches to apply.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field

from app.repositories.deck_repository import DeckRepository
from app.services.deck_io import ParsedDeck, ParsedVocab


@dataclass
class ExtraWord:
    """A library word for the kanji that the file does not have."""

    kb_entity_id: str
    tango_raw: str
    surface: str
    reading: str
    imi: str
    meanings: dict[str, str]
    labels: list[str]
    segments: list[dict]


@dataclass
class KanjiMatch:
    kanji: str
    courses: list[str]
    library_kunyomi: list[str]
    library_onyomi: list[str]
    library_meanings: dict[str, str]
    file_kunyomi: list[str]
    file_onyomi: list[str]
    #: The file's meaning for the kanji, in the primary language ("" = none).
    file_meaning: str
    #: The file gives readings, and they are not the library's.
    readings_differ: bool
    #: The file gives a meaning, and it is not the library's.
    meaning_differs: bool
    extra_words: list[ExtraWord] = field(default_factory=list)

    @property
    def has_choice(self) -> bool:
        """Whether there is anything for the learner to decide."""
        return self.readings_differ or self.meaning_differs or bool(self.extra_words)


@dataclass
class KanjiChoiceInput:
    """What the learner takes from KanjiBase for one kanji."""

    kanji: str
    readings: bool = False
    meaning: bool = False
    #: ``True`` for every extra word, or the KanjiBase ids of some of them.
    words: bool | list[str] = False


async def match_library(
    decks: DeckRepository, parsed: ParsedDeck, *, language: str
) -> tuple[list[KanjiMatch], int]:
    """The kanji of ``parsed`` the library also teaches, and how they compare.

    Returns every match, in the document's order — the same data as the file's
    included, so the page can show what KanjiBase has for each — and how many of
    them have nothing to decide (the same data, no new words).
    """
    entries = [entry for entry in parsed.entries if not entry.kana]
    library = await decks.library_kanji([entry.character for entry in entries])
    # A word the file has anywhere — under any kanji — is not "missing".
    in_file = {(item.surface, item.reading) for entry in parsed.entries for item in entry.vocab}

    matches: list[KanjiMatch] = []
    unchanged = 0
    for entry in entries:
        known = library.get(entry.character)
        if known is None:
            continue
        file_meaning = (entry.meanings.get(language) if entry.meanings else None) or entry.imi or (
            next(iter(entry.meanings.values()), "") if entry.meanings else ""
        )
        library_meaning = known.meanings.get(language) or next(iter(known.meanings.values()), "")
        file_readings = bool(entry.kunyomi or entry.onyomi)
        match = KanjiMatch(
            kanji=entry.character,
            courses=list(known.courses),
            library_kunyomi=known.kunyomi,
            library_onyomi=known.onyomi,
            library_meanings=known.meanings,
            file_kunyomi=list(entry.kunyomi),
            file_onyomi=list(entry.onyomi),
            file_meaning=file_meaning,
            readings_differ=file_readings
            and (
                _reading_set(entry.kunyomi) != _reading_set(known.kunyomi)
                or _reading_set(entry.onyomi) != _reading_set(known.onyomi)
            ),
            meaning_differs=bool(file_meaning)
            and bool(library_meaning)
            and _text(file_meaning) != _text(library_meaning),
            extra_words=[
                ExtraWord(
                    kb_entity_id=word.kb_entity_id or str(word.id),
                    tango_raw=word.tango_raw,
                    surface=word.surface,
                    reading=word.reading,
                    # A copy lives in a personal deck, where a word needs a
                    # meaning: any language's, if the primary has none.
                    imi=(word.meanings or {}).get(language) or word.imi or next(iter((word.meanings or {}).values()), ""),
                    meanings=dict(word.meanings or {}),
                    labels=list(word.labels or []),
                    segments=list(word.segments or []),
                )
                for word in known.words
                if (word.surface, word.reading) not in in_file
            ],
        )
        matches.append(match)
        if not match.has_choice:
            unchanged += 1
    return matches, unchanged


def apply_choices(
    parsed: ParsedDeck, matches: list[KanjiMatch], choices: list[KanjiChoiceInput]
) -> int:
    """Take KanjiBase's data into ``parsed`` as chosen. Returns the words added.

    Taking the readings or the meaning works for any matched kanji, also where
    the file's are the same or missing: the deck then follows KanjiBase's from
    now on, instead of keeping a copy. A choice for a kanji with no match is
    ignored, and so is a word id the match does not offer.
    """
    by_kanji = {match.kanji: match for match in matches}
    by_entry = {entry.character: entry for entry in parsed.entries if not entry.kana}
    added = 0
    for choice in choices:
        match = by_kanji.get(choice.kanji)
        entry = by_entry.get(choice.kanji)
        if match is None or entry is None:
            continue
        if choice.readings:
            entry.library_readings = True
        if choice.meaning:
            entry.library_meaning = True
        if choice.words is True:
            wanted = match.extra_words
        elif isinstance(choice.words, list):
            ids = set(choice.words)
            wanted = [word for word in match.extra_words if word.kb_entity_id in ids]
        else:
            wanted = []
        for word in wanted:
            entry.vocab.append(
                ParsedVocab(
                    tango_raw=word.tango_raw,
                    surface=word.surface,
                    reading=word.reading,
                    imi=word.imi,
                    segments=word.segments,
                    kb_entity_id=word.kb_entity_id,
                    meanings=word.meanings,
                    labels=word.labels,
                )
            )
            added += 1
    return added


def _reading_set(readings: list[str]) -> set[str]:
    """Readings compared as a set: spacing, ``.``/``・`` and ``~``/``～`` alike."""
    return {
        "".join(unicodedata.normalize("NFKC", reading).split()).replace(".", "・").replace("~", "～")
        for reading in readings
        if reading.strip()
    }


def _text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())
