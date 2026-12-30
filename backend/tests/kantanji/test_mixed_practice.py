"""A practice session of several decks and exercises, and what names its words.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.exercises import registry
from app.exercises.base import Exercise, GeneratedQuestion, Grade, new_question_id, usable_vocab
from app.services.mistakes import Classified

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

#: Deck, then surface, reading and meaning. 山 is the same KanjiBase word in both.
DECKS = {
    "first": [("山", "やま", "hora"), ("川", "かわ", "řeka"), ("空", "そら", "obloha")],
    "second": [("山", "やま", "hora"), ("火", "ひ", "oheň")],
}


@pytest.fixture
async def decks(api):
    """Two library decks: each one's slug and row id, and its words' row ids."""
    from sqlalchemy import delete, select

    from app.db import models
    from app.db.session import session_scope

    made, kb = {}, {}
    async with session_scope() as session:
        for name, words in DECKS.items():
            slug = f"mixed-{name}-{uuid.uuid4().hex[:8]}"
            deck = models.Deck(
                slug=slug, title=name, titles={"cs": name}, kind=models.DeckKind.library,
                coverage=[{"language": "cs", "percent": 100}],
            )
            session.add(deck)
            await session.flush()
            ids = {}
            for position, (surface, reading, meaning) in enumerate(words):
                kanji = await session.scalar(select(models.Kanji).where(models.Kanji.character == surface))
                if kanji is None:
                    kanji = models.Kanji(character=surface)
                    session.add(kanji)
                    await session.flush()
                entry = models.DeckKanji(deck_id=deck.id, kanji_id=kanji.id, position=position)
                session.add(entry)
                await session.flush()
                word = models.VocabItem(
                    deck_kanji_id=entry.id, position=0, tango_raw=surface, surface=surface, reading=reading,
                    imi=meaning, meanings={"cs": meaning}, segments=[{"text": surface, "ruby": reading}],
                    kb_entity_id=kb.setdefault(surface, str(uuid.uuid4())),
                )
                session.add(word)
                await session.flush()
                ids[surface] = str(word.id)
            made[name] = {"slug": slug, "id": deck.id, "ids": ids}
    yield {**made, "kb": kb}
    async with session_scope() as session:
        await session.execute(delete(models.Deck).where(models.Deck.id.in_([d["id"] for d in (made["first"], made["second"])])))


def _operation(answers: list[dict], **fields) -> dict:
    now = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    return {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "meaning_language": "cs",
        "started_at": now, "completed_at": now, "answers": answers, **fields,
    }


async def _sync(api, auth, operation: dict) -> dict:
    response = await api.post("/sync", json={"operations": [operation]}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["results"][0]


async def _events(operation: dict) -> list:
    from sqlalchemy import select

    from app.db import models
    from app.db.session import session_scope

    async with session_scope() as session:
        rows = await session.scalars(
            select(models.AnswerEvent)
            .where(models.AnswerEvent.attempt_id == uuid.UUID(operation["op_id"]))
            .order_by(models.AnswerEvent.id)
        )
        return list(rows)


def _mixed(decks: dict) -> dict:
    first, second, kb = decks["first"], decks["second"], decks["kb"]
    return _operation(
        [
            {"deck_id": first["slug"], "mode": "tango_to_imi", "item": f"word:{kb['山']}", "chosen_meaning": "hora"},
            {"deck_id": second["slug"], "mode": "tango_to_reading", "item": f"word:{kb['山']}", "text": "やま"},
            {"deck_id": second["slug"], "mode": "imi_to_tango", "vocab_id": second["ids"]["火"], "chosen_word": "山"},
            {"deck_id": first["slug"], "mode": "imi_to_reading", "vocab_id": first["ids"]["川"],
             "item": f"word:{kb['川']}", "text": "川"},
        ],
        decks=[{"deck_id": first["slug"]}, {"deck_id": second["slug"]}],
        options={"require_kanji": True},
    )


async def test_a_session_mixes_decks_and_exercises(api, decks, classroom):
    operation = _mixed(decks)
    result = await _sync(api, classroom["student"], operation)
    assert result["status"] == "applied", result
    assert (result["score"], result["max_score"]) == (3.0, 4.0)

    kb, first, second = decks["kb"], decks["first"]["id"], decks["second"]["id"]
    assert [(e.deck_id, e.mode, e.item, e.skill, e.credit) for e in await _events(operation)] == [
        (first, "tango_to_imi", f"word:{kb['山']}", "meaning", 1.0),
        (second, "tango_to_reading", f"word:{kb['山']}", "reading", 1.0),
        (second, "imi_to_tango", f"word:{kb['火']}", "recall", 0.0),
        (first, "imi_to_reading", f"word:{kb['川']}", "recall", 1.0),
    ]


async def test_a_session_sent_again_counts_once(api, decks, classroom):
    operation = _mixed(decks)
    once = await _sync(api, classroom["student"], operation)
    again = await _sync(api, classroom["student"], operation)
    assert again == {**once, "replayed": True}
    assert len(await _events(operation)) == 4


async def test_the_general_form_pays_what_the_short_one_does(api, decks, register):
    deck, typed = decks["first"], ("山", "川", "そら")
    answers = [
        {"vocab_id": deck["ids"][surface], "text": text} for surface, text in zip("山川空", typed)
    ]
    short = _operation(answers, deck_id=deck["slug"], mode="imi_to_reading", require_kanji=True)
    general = _operation(
        [{**answer, "deck_id": deck["slug"], "mode": "imi_to_reading"} for answer in answers],
        decks=[{"deck_id": deck["slug"]}], options={"require_kanji": True},
    )
    results = [await _sync(api, await register("student"), op) for op in (short, general)]
    assert results[0]["status"] == "applied" and results[0]["score"] == 2.0, results
    assert results[0]["bamboo_awarded"] > 0
    for result in results:
        del result["op_id"]
    assert results[0] == results[1]


def _change(**answer):
    return lambda op, decks: op["answers"][0].update(answer)


REJECTED = {
    "a deck it does not list": lambda op, decks: op["decks"].pop(),
    "a deck listed twice": lambda op, decks: op["decks"].append({"deck_id": str(decks["first"]["id"])}),
    "a deck there is not": lambda op, decks: op["decks"].append({"deck_id": "no-such-deck"}),
    "an unknown exercise": _change(mode="no_such_exercise"),
    "no exercise": _change(mode=None),
    "a kind of item the exercise does not ask": _change(item="kanji:山"),
    "an item that is none": _change(item="山"),
    "an item the deck does not have": _change(item=f"word:{uuid.uuid4()}"),
    "a word outside the part of the deck": lambda op, decks: op["decks"][0].update(labels=["no-such-tag"]),
    "a row and an item that disagree": lambda op, decks: op["answers"][0].update(vocab_id=decks["first"]["ids"]["川"]),
    "neither a row nor an item": _change(item=None),
    "the same word twice": lambda op, decks: op["answers"].append(dict(op["answers"][0])),
    "the same item from two decks": lambda op, decks: op["answers"].append(
        {**op["answers"][0], "deck_id": decks["second"]["slug"]}
    ),
}


@pytest.mark.parametrize("change", REJECTED.values(), ids=REJECTED.keys())
async def test_a_session_that_does_not_add_up_is_refused_whole(api, decks, classroom, change):
    operation = _mixed(decks)
    change(operation, decks)
    result = await _sync(api, classroom["student"], operation)
    assert result["status"] == "rejected" and result["reason"], result
    assert result["bamboo_awarded"] == 0
    assert await _events(operation) == []


async def test_a_word_may_go_by_its_row(api, decks, classroom):
    """A copy of the deck from before the word had a KanjiBase id."""
    deck = decks["first"]
    row = deck["ids"]["山"]
    operation = _operation(
        [{"item": f"word:{row}", "vocab_id": row, "text": "やま"}], deck_id=deck["slug"], mode="tango_to_reading"
    )
    assert (await _sync(api, classroom["student"], operation))["status"] == "applied"
    [event] = await _events(operation)
    assert event.item == f"word:{decks['kb']['山']}", "stored under the name the server knows"


async def test_homework_is_one_deck_and_one_exercise(api, decks, classroom):
    first, second = decks["first"], decks["second"]
    made = await api.post(
        "/assignments",
        json={"title": "Homework", "kind": "deck_practice", "classroom_ids": [classroom["id"]],
              "deck_id": first["slug"], "mode": "tango_to_reading", "question_count": 10},
        headers=classroom["teacher"],
    )
    assert made.status_code == 201, made.text
    part = {"deck_id": first["slug"], "mode": "tango_to_reading"}
    whole = [{**part, "vocab_id": first["ids"][s], "text": r} for s, r, _ in DECKS["first"]]
    listed = [{"deck_id": first["slug"]}]

    def attempt(answers, listed):
        return _operation(answers, decks=listed, assignment_id=made.json()["id"])

    other_exercise = [*whole[:2], {**whole[2], "mode": "imi_to_reading"}]
    other_deck = [*whole[:2], {**part, "deck_id": second["slug"], "vocab_id": second["ids"]["火"], "text": "ひ"}]
    both = [*listed, {"deck_id": second["slug"]}]
    for answers, parts in ((other_exercise, listed), (other_deck, both), (whole, both)):
        result = await _sync(api, classroom["student"], attempt(answers, parts))
        assert result["status"] == "rejected" and "one deck and one exercise" in result["reason"], result
    result = await _sync(api, classroom["student"], attempt(whole, listed))
    assert result["status"] == "applied" and result["submission"], result


class Echo(Exercise):
    """Type the word you see: what a new exercise has to bring, and nothing else."""

    key = "echo"
    label = "Echo"
    description = "Type the word"
    answer_type = "text"
    skill = "writing"
    expected_field = "word"

    def pool(self, deck, context):
        return usable_vocab(deck, context)

    def generate(self, deck, context):
        return [
            GeneratedQuestion(id=new_question_id(), prompt=item, answer_type="text", expected_text=item.surface)
            for item in self.pool(deck, context)[: context.question_count]
        ]

    def grade(self, item, answer, scope):
        return Grade(1.0 if answer.text == item.surface else 0.0, item.surface)

    def classify(self, item, answer, grade, scope):
        return answer.text or "", Classified()


async def test_a_new_exercise_needs_only_its_module_and_a_line(api, decks, classroom, monkeypatch):
    monkeypatch.setitem(registry._EXERCISES, Echo.key, Echo())
    deck = decks["first"]

    modes = (await api.get("/quiz/modes")).json()["modes"]
    assert modes[-1]["key"] == "echo" and modes[-1]["skill"] == "writing"

    played = await api.post("/quiz/sessions", json={"deck_id": deck["slug"], "mode": "echo", "question_count": 3})
    assert played.status_code == 201 and len(played.json()["questions"]) == 3, played.text

    operation = _operation(
        [{"vocab_id": deck["ids"]["山"], "text": "山"}, {"vocab_id": deck["ids"]["川"], "text": "山"}],
        deck_id=deck["slug"], mode="echo",
    )
    assert (await _sync(api, classroom["student"], operation))["score"] == 1.0
    assert [(e.mode, e.skill, e.given) for e in await _events(operation)] == [("echo", "writing", "山")] * 2

    homework = await api.post(
        "/assignments",
        json={"title": "Echo", "kind": "deck_practice", "classroom_ids": [classroom["id"]],
              "deck_id": deck["slug"], "mode": "echo", "question_count": 3},
        headers=classroom["teacher"],
    )
    assert homework.status_code == 201, homework.text
    report = await api.get("/stats/me", headers=classroom["student"])
    assert report.status_code == 200 and "echo" in report.text, report.text
