"""How alike two words are, so the wrong options look like the right one.

Choosing distractors at random makes a multiple-choice question easy: the
options usually differ so much that you can tell the answer without reading
the word. So candidates are scored by how easily they could be mistaken for the
word asked about, and the best-scoring ones are offered. The strongest signal by
far is a shared kanji (火曜日 among 月曜日, 水曜日, 木曜日). A word with no kanji
(テレビ) gets words written the same way instead: katakana among katakana, kana
among kana, so the script does not give the answer away.

The same rule is ported to ``frontend/src/offline/similarity.ts``, which builds
every practice session on the device. ``data/distractor-fixtures.json`` holds
cases both sides check, so the two cannot drift apart.

A distractor must never be a second right answer, so there is also a guard:
meanings that say (nearly) the same thing, or share one of their senses, are
never offered together.
"""

from __future__ import annotations

import random
import re
import unicodedata
from typing import Callable, Literal, TypeVar

from app.models.deck import VocabItem
from app.services.kana import (
    diff_readings,
    is_kanji,
    is_typable_reading,
    normalise_reading,
    optional_forms,
    to_hiragana,
)

WordType = Literal["verb", "i_adjective", "na_adjective", "noun"]
Script = Literal["kanji", "katakana", "kana"]

#: Score for each kanji the candidate shares with the prompt word...
SHARED_KANJI = 3.0
#: ...for being written the same way: both with kanji, or both without. More
#: than every signal below together, jitter included (1 + 2 + 1 + 1 + 0.5 + 1),
#: so a word written in kana is always offered kana look-alikes while there are
#: any...
SAME_SCRIPT = 6.0
#: ...and, without kanji, for the same kana: katakana with katakana (テレビ,
#: ラジオ), hiragana with hiragana...
SAME_KANA = 1.0
#: ...for being the same kind of word, so grammar does not give it away...
SAME_TYPE = 2.0
#: ...for having as many characters...
SAME_LENGTH = 1.0
#: ...for sounding alike (a reading at most this many edits away)...
CLOSE_READING = 1.0
CLOSE_READING_DISTANCE = 2
#: ...and for coming from the same lesson of a course.
SAME_LESSON = 0.5
#: Random noise added to every score, so near-equal candidates take turns.
JITTER = 1.0

#: Kana a verb's dictionary form ends in (the u-row).
_VERB_ENDINGS = frozenset("うくぐすつぬぶむる")
_VERB_LABELS = frozenset({"ichidan", "godan", "tadoushi", "jidoushi"})

#: Words that carry no meaning of their own in a gloss ("to go out" / "to go in").
_STOPWORDS = frozenset({"to", "a", "an", "the", "of", "se", "si"})
_TOKEN_RE = re.compile(r"[^\W_]+")
#: A note in a gloss, not its meaning: "(formálně)", "[uči]", "(ze stanice, nádraží)".
_NOTE_RE = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
#: Where a gloss lists its senses: "brzy, brzký; rychlý".
_SENSE_SPLIT_RE = re.compile(r"[,;]")
#: Glosses sharing more than this share of their words (notes left out) count
#: as the same meaning. Exactly half is still two meanings: "student prvního
#: ročníku" / "student druhého ročníku".
CLOSE_MEANING_OVERLAP = 0.5


def word_type(item: VocabItem) -> WordType:
    """What kind of word it is: from its KanjiBase labels, else from its ending.

    Labels are often missing, so the ending stands in: a word with kanji that
    ends in an u-row kana is taken for a verb (見る, 書く), one ending in い for
    an い-adjective (大きい). Anything else is a noun, which most words are.
    """
    labels = set(item.labels)
    if labels & _VERB_LABELS:
        return "verb"
    if "i" in labels:
        return "i_adjective"
    if "na" in labels:
        return "na_adjective"
    if labels & {"meishi", "suru"}:
        return "noun"

    surface = item.surface
    if len(surface) >= 2 and any(is_kanji(char) for char in surface):
        if surface[-1] == "い":
            return "i_adjective"
        if surface[-1] in _VERB_ENDINGS:
            return "verb"
    return "noun"


def script(item: VocabItem) -> Script:
    """How the word is written: with kanji, all in katakana, or in kana.

    Katakana words are loanwords (テレビ, カメラ), so they are told apart from
    hiragana words; a word mixing the two counts as kana.
    """
    surface = item.surface
    if any(is_kanji(char) for char in surface):
        return "kanji"
    if surface and to_hiragana(surface) != surface and not any(
        "ぁ" <= char <= "ゖ" for char in surface
    ):
        return "katakana"
    return "kana"


def score(
    candidate: VocabItem,
    prompt: VocabItem,
    lesson_of: Callable[[VocabItem], str | None] = lambda _item: None,
) -> float:
    """How easily ``candidate`` could be mistaken for ``prompt``. Higher = closer."""
    prompt_kanji = {char for char in prompt.surface if is_kanji(char)}
    shared = sum(1 for char in prompt_kanji if char in candidate.surface)

    total = SHARED_KANJI * shared
    candidate_script, prompt_script = script(candidate), script(prompt)
    if (candidate_script == "kanji") == (prompt_script == "kanji"):
        total += SAME_SCRIPT
        if prompt_script != "kanji" and candidate_script == prompt_script:
            total += SAME_KANA
    if word_type(candidate) == word_type(prompt):
        total += SAME_TYPE
    if len(candidate.surface) == len(prompt.surface):
        total += SAME_LENGTH
    if candidate.reading and prompt.reading:
        distance, _ = diff_readings(candidate.reading, prompt.reading)
        if distance <= CLOSE_READING_DISTANCE:
            total += CLOSE_READING
    lesson = lesson_of(prompt)
    if lesson is not None and lesson_of(candidate) == lesson:
        total += SAME_LESSON
    return total


def normalise_meaning(meaning: str) -> str:
    """Key under which two meanings are the same: case and spacing ignored."""
    return " ".join(meaning.lower().split())


def _tokens(meaning: str) -> set[str]:
    words = _TOKEN_RE.findall(unicodedata.normalize("NFC", meaning.lower()))
    meaningful = {word for word in words if word not in _STOPWORDS}
    return meaningful or set(words)


def _without_notes(meaning: str) -> str:
    """The gloss without its notes in () and [], nested ones too.

    "starší bratr [uči]" → "starší bratr". A gloss that is nothing but notes
    is kept as it is.
    """
    text, previous = meaning, None
    while text != previous:
        previous, text = text, _NOTE_RE.sub(" ", text)
    text = " ".join(text.replace("～", " ").replace("~", " ").split())
    return text or meaning


def _senses(meaning: str) -> set[str]:
    """The senses a gloss lists, notes left out: "brzy, brzký; rychlý" → three.

    The notes go first, so a comma inside one, "(ze stanice, nádraží)", splits
    no sense.
    """
    return {
        normalise_meaning(sense)
        for sense in _SENSE_SPLIT_RE.split(_without_notes(meaning))
        if sense.strip()
    }


def meanings_too_close(a: str, b: str) -> bool:
    """Whether two meanings say (nearly) the same thing.

    Then a question offering both would have two right answers: the same word
    listed under two kanji ("silný déšť" / "liják, silný déšť"), one gloss a
    sense of the other ("první" / "jedna, první"), or two near-synonyms that
    share a sense ("účel, cíl" / "cíl, záměr").

    Notes do not tell meanings apart: "starší bratr [uči]" and "starší bratr
    [soto]" are one meaning. Nor do they make meanings alike: "západní východ
    (ze stanice, nádraží)" and "jižní východ (ze stanice, nádraží)" are two.
    """
    if normalise_meaning(a) == normalise_meaning(b):
        return True
    if _senses(a) & _senses(b):
        return True
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    if ta <= tb or tb <= ta:
        return True
    ca, cb = _tokens(_without_notes(a)), _tokens(_without_notes(b))
    return len(ca & cb) / len(ca | cb) > CLOSE_MEANING_OVERLAP


T = TypeVar("T", bound=VocabItem)


def pick_distractors(
    prompt: VocabItem,
    pool: list[T],
    count: int,
    meaning: Callable[[VocabItem], str],
    rng: random.Random | None = None,
    lesson_of: Callable[[VocabItem], str | None] = lambda _item: None,
) -> list[T]:
    """The ``count`` words in ``pool`` most easily mistaken for ``prompt``.

    Never the word itself (by surface: the same word may be listed under each
    of its kanji), never a word meaning (nearly) the same, and never two
    distractors that look or mean alike. ``rng=None`` turns the jitter off,
    which the shared fixtures use.

    "Meaning the same" looks at every listing of a word: 大雨 may be listed
    once as "silný déšť" and once as "liják" — either listing makes it a right
    answer to "silný déšť", and either meaning of the prompt word is right.
    """
    answers = [meaning(prompt)] + [
        meaning(item) for item in pool if item.surface == prompt.surface
    ]
    taken = {prompt.surface} | {
        item.surface
        for item in pool
        if any(meanings_too_close(meaning(item), answer) for answer in answers)
    }
    candidates = [item for item in pool if item.surface not in taken]
    ranked = sorted(
        candidates,
        key=lambda item: score(item, prompt, lesson_of) + (rng.random() * JITTER if rng else 0.0),
        reverse=True,
    )

    picked: list[T] = []
    for item in ranked:
        if len(picked) >= count:
            break
        if any(
            item.surface == other.surface or meanings_too_close(meaning(item), meaning(other))
            for other in picked
        ):
            continue
        picked.append(item)
    return picked


def pick_reading_distractors(
    prompt: VocabItem,
    pool: list[VocabItem],
    count: int,
    right: list[str],
    rng: random.Random | None = None,
    lesson_of: Callable[[VocabItem], str | None] = lambda _item: None,
) -> list[str]:
    """The ``count`` readings in ``pool`` most easily mistaken for ``prompt``'s.

    The nearest in sound first -- one kana, a long vowel or a dakuten away
    (おばさん for おばあさん) -- then those of the words most alike. Never one of
    ``right``, every reading the word may be read as, and each reading once.
    Only readings a learner could type, shown with their optional part.
    ``rng=None`` turns the jitter off, which the shared fixtures use.
    """
    target = optional_forms(prompt.reading)[0]
    ranked = sorted(
        (
            (
                diff_readings(optional_forms(item.reading)[0], target)[0],
                -(score(item, prompt, lesson_of) + (rng.random() * JITTER if rng else 0.0)),
                item.reading,
            )
            for item in pool
            if is_typable_reading(item.reading)
        ),
        key=lambda entry: entry[:2],
    )
    taken = {normalise_reading(form) for reading in right for form in optional_forms(reading)}
    picked: list[str] = []
    for _distance, _score, reading in ranked:
        if len(picked) >= count:
            break
        forms = {normalise_reading(form) for form in optional_forms(reading)}
        if forms & taken:
            continue
        taken |= forms
        picked.append(optional_forms(reading)[0])
    return picked
