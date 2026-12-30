"""Find the kanji in a piece of text and offer furigana for it.

The dictionary is the app's own library: every word the decks teach. The text is
scanned left to right, always taking the longest word that matches at the
current position, so 一年生 is read いちねんせい rather than 一 + 年 + 生.

Anything that does not match a known word falls back to per-character readings
from the kanji table, which is why a reading can be a list of candidates rather
than a single answer: without a morphological analyser there is no way to tell
which on/kun reading a given occurrence takes. Swapping in MeCab/fugashi later
would only change :meth:`TextAnalyzer.analyze`.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Literal

from app.models.deck import RubySegment, VocabItem
from app.repositories.deck_repository import DeckRepository
from app.services.furigana import reading_of, surface_of
from app.services.kana import contains_kanji, is_kanji, to_hiragana

logger = logging.getLogger(__name__)

TokenKind = Literal["word", "kanji", "text"]

#: Longest word we will ever try to match, as a guard on the scan window.
MAX_WORD_LENGTH = 12

#: Some entries list several spellings in one row: 日本、日本 read にほん、にっぽん.
FORM_SEPARATOR = "、"
#: Others mark an optional prefix: (お)水 is written both 水 and お水.
OPTIONAL_OPEN = "("
OPTIONAL_CLOSE = ")"


def _split_forms(segments: list[RubySegment]) -> list[list[RubySegment]]:
    """Split ruby segments at ``、`` into one list per spelling."""
    forms: list[list[RubySegment]] = []
    current: list[RubySegment] = []

    for segment in segments:
        if segment.ruby is not None or FORM_SEPARATOR not in segment.text:
            current.append(segment)
            continue
        head, *rest = segment.text.split(FORM_SEPARATOR)
        if head:
            current.append(RubySegment(text=head))
        forms.append(current)
        for middle in rest[:-1]:
            forms.append([RubySegment(text=middle)] if middle else [])
        current = [RubySegment(text=rest[-1])] if rest[-1] else []

    forms.append(current)
    return [form for form in forms if form]


def _without_optional(segments: list[RubySegment]) -> list[list[RubySegment]] | None:
    """For ``(お)水``, the two ways it actually appears: ``お水`` and ``水``."""
    if not any(seg.ruby is None and OPTIONAL_OPEN in seg.text for seg in segments):
        return None

    kept: list[RubySegment] = []
    dropped: list[RubySegment] = []
    for segment in segments:
        if segment.ruby is not None or OPTIONAL_OPEN not in segment.text:
            kept.append(segment)
            dropped.append(segment)
            continue
        # Plain text only, so removing the group cannot orphan a reading.
        kept.append(RubySegment(text=segment.text.replace(OPTIONAL_OPEN, "").replace(OPTIONAL_CLOSE, "")))
        stripped = re.sub(r"\([^)]*\)", "", segment.text)
        if stripped:
            dropped.append(RubySegment(text=stripped))
    return [form for form in (kept, dropped) if form]


def spellings(item: VocabItem) -> list[tuple[str, str, list[RubySegment]]]:
    """Every way one vocabulary row can appear in running text."""
    return spellings_of(item.segments) or [(item.surface, item.reading, item.segments)]


def spellings_of(segments: list[RubySegment]) -> list[tuple[str, str, list[RubySegment]]]:
    """Each spelling a word's furigana lists: its surface, reading and segments."""
    results: list[tuple[str, str, list[RubySegment]]] = []
    seen: set[str] = set()

    for form in _split_forms(segments):
        variants = _without_optional(form) or [form]
        for variant in variants:
            surface = surface_of(variant)
            if not surface or surface in seen:
                continue
            seen.add(surface)
            results.append((surface, reading_of(variant), variant))

    return results


@dataclass
class ReadingCandidate:
    reading: str
    imi: str | None = None
    vocab_id: str | None = None
    deck_id: str | None = None


@dataclass
class AnalyzedToken:
    kind: TokenKind
    surface: str
    #: Best reading we can offer, or ``None`` when the character is unknown.
    reading: str | None = None
    #: Ruby segments for a matched word, so furigana sits over the right kanji.
    segments: list[RubySegment] = field(default_factory=list)
    #: Other readings this text could take (homographs, on/kun alternatives).
    candidates: list[ReadingCandidate] = field(default_factory=list)
    imi: str | None = None
    #: False for kanji that are not in the library at all.
    known: bool = True


@dataclass
class KanjiSummary:
    character: str
    kunyomi: list[str]
    onyomi: list[str]
    known: bool
    occurrences: int


@dataclass
class AnalysisResult:
    tokens: list[AnalyzedToken]
    kanji: list[KanjiSummary]
    total_kanji: int
    distinct_kanji: int
    unknown_kanji: int
    matched_words: int


@dataclass
class DictionaryEntry:
    """One spelling of one vocabulary row, ready to match against text."""

    reading: str
    segments: list[RubySegment]
    item: VocabItem


@dataclass
class GuessedReading:
    character: str
    reading: str


@dataclass
class KanaForm:
    """A piece of text written entirely in kana, as far as the library knows."""

    #: ``None`` when some kanji's reading is not known at all.
    kana: str | None
    #: Kanji outside any known word: their first listed reading was used, which
    #: may not be the one this text takes.
    guessed: list[GuessedReading] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)


def _bare_reading(reading: str) -> str:
    """``ひと・つ`` → ``ひと``, ``イチ`` → ``いち``: the kanji's own part, in hiragana."""
    stem = reading.split("・")[0]
    return to_hiragana(stem).replace("～", "").replace("-", "").replace(".", "")


class TextAnalyzer:
    def __init__(self, decks: DeckRepository) -> None:
        self._decks = decks
        #: The library index, built on first use. One analyser lives for one
        #: request, so this never goes stale.
        self._index: tuple[dict[str, list[DictionaryEntry]], dict, int] | None = None

    async def _library_index(self) -> tuple[dict[str, list[DictionaryEntry]], dict, int]:
        if self._index is None:
            dictionary = self._build_dictionary(await self._decks.library_vocab())
            readings = await self._decks.kanji_readings()
            longest = max((len(surface) for surface in dictionary), default=0)
            self._index = (dictionary, readings, longest)
        return self._index

    async def kana_form(self, text: str) -> KanaForm:
        """The text written in kana: 学生です → がくせいです.

        Known words take their reading. A kanji outside any known word takes
        its first listed reading, and is reported as a guess. A kanji with no
        reading at all leaves no kana form.
        """
        result = await self.analyze(text)
        parts: list[str] = []
        guessed: list[GuessedReading] = []
        unknown: list[str] = []
        for token in result.tokens:
            if token.kind == "word":
                parts.append(token.reading or "")
            elif token.kind == "kanji":
                reading = _bare_reading(token.reading) if token.reading else ""
                if not token.known or not reading:
                    unknown.append(token.surface)
                else:
                    parts.append(reading)
                    guessed.append(GuessedReading(character=token.surface, reading=reading))
            else:
                parts.append(token.surface)
        if unknown:
            return KanaForm(kana=None, guessed=guessed, unknown=list(dict.fromkeys(unknown)))
        return KanaForm(kana="".join(parts), guessed=guessed)

    async def analyze(self, text: str, language: str | None = None) -> AnalysisResult:
        dictionary, readings, longest = await self._library_index()

        tokens: list[AnalyzedToken] = []
        occurrences: dict[str, int] = {}
        pending_text: list[str] = []
        matched_words = 0
        index = 0

        def flush_text() -> None:
            if pending_text:
                tokens.append(AnalyzedToken(kind="text", surface="".join(pending_text)))
                pending_text.clear()

        while index < len(text):
            match = self._longest_match(text, index, dictionary, longest)
            if match is not None:
                surface, entries = match
                flush_text()
                tokens.append(self._word_token(surface, entries, language))
                matched_words += 1
                for char in surface:
                    if is_kanji(char):
                        occurrences[char] = occurrences.get(char, 0) + 1
                index += len(surface)
                continue

            char = text[index]
            if is_kanji(char):
                flush_text()
                tokens.append(self._kanji_token(char, readings))
                occurrences[char] = occurrences.get(char, 0) + 1
            else:
                pending_text.append(char)
            index += 1

        flush_text()

        summaries = [
            KanjiSummary(
                character=character,
                kunyomi=readings.get(character, ([], []))[0],
                onyomi=readings.get(character, ([], []))[1],
                known=character in readings,
                occurrences=count,
            )
            for character, count in sorted(occurrences.items(), key=lambda pair: -pair[1])
        ]

        return AnalysisResult(
            tokens=tokens,
            kanji=summaries,
            total_kanji=sum(occurrences.values()),
            distinct_kanji=len(occurrences),
            unknown_kanji=sum(1 for item in summaries if not item.known),
            matched_words=matched_words,
        )

    @staticmethod
    def _build_dictionary(vocab: list[VocabItem]) -> dict[str, list[DictionaryEntry]]:
        """Index every spelling of every word, longest-match ready.

        Only spellings containing kanji are indexed — matching a pure-kana word
        would put furigana on kana that needs none.
        """
        dictionary: dict[str, list[DictionaryEntry]] = {}
        for item in vocab:
            for surface, reading, segments in spellings(item):
                if not contains_kanji(surface) or len(surface) > MAX_WORD_LENGTH:
                    continue
                entries = dictionary.setdefault(surface, [])
                if any(entry.reading == reading for entry in entries):
                    continue  # the same word taught by two decks
                entries.append(DictionaryEntry(reading=reading, segments=segments, item=item))
        return dictionary

    @staticmethod
    def _longest_match(
        text: str, index: int, dictionary: dict[str, list[DictionaryEntry]], longest: int
    ) -> tuple[str, list[DictionaryEntry]] | None:
        for length in range(min(longest, len(text) - index), 0, -1):
            candidate = text[index : index + length]
            entries = dictionary.get(candidate)
            if entries:
                return candidate, entries
        return None

    @staticmethod
    def _word_token(
        surface: str, entries: list[DictionaryEntry], language: str | None = None
    ) -> AnalyzedToken:
        primary = entries[0]
        return AnalyzedToken(
            kind="word",
            surface=surface,
            reading=primary.reading,
            segments=primary.segments,
            imi=primary.item.meaning_in(language),
            candidates=[
                ReadingCandidate(
                    reading=entry.reading,
                    imi=entry.item.meaning_in(language),
                    vocab_id=entry.item.id,
                    deck_id=entry.item.deck_id,
                )
                for entry in entries
            ],
            known=True,
        )

    @staticmethod
    def _kanji_token(
        character: str, readings: dict[str, tuple[list[str], list[str]]]
    ) -> AnalyzedToken:
        kunyomi, onyomi = readings.get(character, ([], []))
        known = character in readings
        # With no surrounding word to disambiguate, every listed reading is a
        # candidate; the first is shown and the rest are offered alongside.
        all_readings = [*onyomi, *kunyomi]
        return AnalyzedToken(
            kind="kanji",
            surface=character,
            reading=all_readings[0] if all_readings else None,
            segments=[RubySegment(text=character, ruby=all_readings[0] if all_readings else None)],
            candidates=[ReadingCandidate(reading=value) for value in all_readings],
            known=known,
        )
