"""The reading of a learner's word over each of its kanji, where it came whole.

A deck from Anki or a file often gives a reading for a run of kanji at once
(``<自分><じぶん>``, or ``自分`` + ``じぶん``), which puts no furigana over a single
kanji. KanjiBase's aligner splits it: by the dictionary when it knows the
word, else by the only way the kanji's own readings fit. A split taken from
the dictionary is the word's; one from the kanji's readings is a guess, which
the word keeps a mark of (``furigana_auto``) until the learner confirms or
corrects it.
"""

from __future__ import annotations

from dataclasses import dataclass

from kanjibase.core.config import get_settings as kanjibase_settings
from kanjibase.external.alignment import align_markup
from kanjibase.external.reference import ReferenceData, get_reference

from app.services.deck_io import ParsedDeck, ParsedVocab
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.kana import is_kanji


@dataclass(frozen=True)
class Split:
    tango: str
    #: The split is a guess from the kanji's readings, for the learner to confirm.
    guessed: bool


def reference() -> ReferenceData:
    settings = kanjibase_settings()
    return get_reference(settings.data_dir, settings.primary_language)


def split_runs(tango: str, dictionary: ReferenceData) -> Split:
    """``tango`` with each run of kanji read whole split over its kanji, where that can be done."""
    segments = parse_tango(tango)
    whole = [one for one in segments if one.ruby and len(one.text) > 1 and all(map(is_kanji, one.text))]
    if not whole:
        return Split(tango, guessed=False)
    markup, sure = align_markup(surface_of(segments), reading_of(segments), dictionary)
    if markup is None:
        return Split(tango, guessed=False)
    finer = parse_tango(markup)
    if sum(1 for one in finer if one.ruby) <= sum(1 for one in segments if one.ruby):
        return Split(tango, guessed=False)
    return Split(markup, guessed=not sure)


def split_word(word: ParsedVocab, dictionary: ReferenceData) -> None:
    """A learner's word as it is kept: its runs split, and marked when that was a guess.
    A word copied from KanjiBase keeps KanjiBase's furigana."""
    if word.kb_entity_id:
        return
    split = split_runs(word.tango_raw, dictionary)
    if split.tango == word.tango_raw:
        return
    word.tango_raw = split.tango
    word.segments = [segment.model_dump() for segment in parse_tango(split.tango)]
    word.furigana_auto = split.guessed


def split_deck(parsed: ParsedDeck, dictionary: ReferenceData) -> None:
    for entry in parsed.entries:
        for word in entry.vocab:
            split_word(word, dictionary)
