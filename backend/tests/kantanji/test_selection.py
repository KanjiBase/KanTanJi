"""Which words a choice lets into practice, the same as on the device."""

import json
import uuid

import pytest

from app.core.config import get_settings
from app.models.deck import Deck, KanjiEntry, Lesson, VocabItem
from app.models.selection import WordSelection

FIXTURES = json.loads((get_settings().data_dir / "selection-fixtures.json").read_text(encoding="utf-8"))


def _deck() -> Deck:
    return Deck(
        id="d",
        db_id=uuid.uuid4(),
        title="d",
        lessons=[Lesson(key=one["key"], name=one["key"], kanji=one["kanji"]) for one in FIXTURES["deck"]["lessons"]],
        entries=[
            KanjiEntry(
                kanji=entry["kanji"],
                kana=not entry["kanji"],
                lesson=entry["lesson"],
                vocab=[
                    VocabItem(
                        id=word["surface"], deck_id="d", kanji=entry["kanji"], tango_raw=word["surface"],
                        surface=word["surface"], reading="x", segments=[], imi="x",
                        lesson=word.get("lesson"), level=word.get("level", 0),
                    )
                    for word in entry["words"]
                ],
            )
            for entry in FIXTURES["deck"]["entries"]
        ],
    )


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda case: case["why"])
def test_a_choice_lets_in_these_words(case):
    got = [word.surface for word in _deck().vocab_in(WordSelection(**case["choice"]))]
    assert got == case["words"]


def test_the_same_choice_in_another_order_is_the_same():
    one = WordSelection(lesson_keys=["a", "b"], characters=["一", "二"], labels=[])
    assert one.same_as(WordSelection(lesson_keys=["b", "a"], characters=["二", "一"]))
    assert not one.same_as(WordSelection(lesson_keys=["a", "b"], characters=["一"]))
    assert not one.same_as(one.model_copy(update={"readable_to": "二"}))
    assert not one.same_as(one.model_copy(update={"word_ids": ["1"]}))
