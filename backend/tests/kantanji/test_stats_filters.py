"""Statistics narrowed to a lesson, an exercise, a skill, a source or a tag, and
flash cards told apart from what the app graded.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from tests.kantanji.migrating import needs_database

pytestmark = needs_database


@pytest.fixture
async def deck(course):
    """Two lessons of two words each; those of kanji 山 and 火 are tagged."""
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope

    made = await course({
        "L1": [("山", "やま", "hora"), ("川", "かわ", "řeka")],
        "L2": [("火", "ひ", "oheň"), ("水", "みず", "voda")],
    })
    async with session_scope() as session:
        await session.execute(
            update(models.VocabItem)
            .where(models.VocabItem.id.in_([uuid.UUID(made["words"][word]) for word in "山火"]))
            .values(labels=["nature"])
        )
    return made


def _practice(deck: dict, answers: list[dict]) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "meaning_language": "cs",
        "completed_at": now, "utc_offset_minutes": 0, "decks": [{"deck_id": deck["slug"]}],
        "answers": [{"deck_id": deck["slug"], **answer} for answer in answers],
    }


async def _sync(api, auth, deck: dict, *sessions: list[dict]) -> None:
    operations = [_practice(deck, answers) for answers in sessions]
    results = (await api.post("/sync", json={"operations": operations}, headers=auth)).json()["results"]
    assert [one["status"] for one in results] == ["applied"] * len(sessions), results


def _typed(deck: dict, word: str, text: str) -> dict:
    return {"mode": "tango_to_reading", "vocab_id": deck["words"][word], "text": text}


def _written(deck: dict, word: str, text: str) -> dict:
    return {"mode": "imi_to_reading", "vocab_id": deck["words"][word], "text": text}


def _card(deck: dict, word: str, rating: str) -> dict:
    return {"mode": "card_meaning", "item": f"word:{deck['words'][word]}", "rating": rating}


async def _practised(api, auth, deck: dict) -> None:
    await _sync(
        api, auth, deck,
        [_typed(deck, "山", "やま"), _typed(deck, "川", "うみ"), _typed(deck, "火", "ひ"), _written(deck, "水", "みす")],
        [_card(deck, "山", "again"), _card(deck, "川", "hard"), _card(deck, "火", "good")],
    )


async def _report(api, auth, path: str = "/stats/me", **params) -> dict:
    response = await api.get(path, params=params, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def _words(report: dict) -> set[str]:
    return {word["word"] for word in report["words"]}


@pytest.mark.parametrize(
    ("filters", "words", "cards"),
    [
        ({}, "山川火水", 3),
        ({"lesson": "L1"}, "山川", 2),
        ({"mode": "tango_to_reading"}, "山川火", 0),
        ({"skill": "recall"}, "水", 0),
        ({"skill": "meaning"}, "", 3),
        ({"source": "practice"}, "山川火水", 3),
        ({"source": "homework"}, "", 0),
        ({"tag": "nature"}, "山火", 2),
        ({"tag": "nature", "lesson": "L2", "mode": "tango_to_reading"}, "火", 0),
    ],
    ids=str,
)
async def test_each_filter_narrows_the_report(api, register, deck, filters, words, cards):
    auth = await register("student")
    await _practised(api, auth, deck)
    report = await _report(api, auth, deck_id=deck["slug"], **filters)
    assert _words(report) == set(words)
    assert report["totals"]["answers"] == len(words)
    assert report["cards"]["seen"] == cards
    # That somebody practised today is so, whichever exercise is looked at.
    assert report["totals"]["streak"] == 1


async def test_a_filter_that_needs_a_deck_says_so(api, classroom, deck):
    teacher, student, room = classroom["teacher"], classroom["student"], f"/stats/classrooms/{classroom['id']}"
    for auth, path, params in [
        (student, "/stats/me", {"lesson": "L1"}),
        (student, "/stats/me", {"tag": "nature"}),
        (student, "/stats/me", {"lesson": "L1", "classroom_id": classroom["id"]}),
        (student, "/stats/me", {"skill": "juggling"}),
        (student, "/stats/me", {"source": "dreams"}),
        (teacher, room, {"tag": "nature"}),
        (teacher, room, {"lesson": "L1"}),
    ]:
        assert (await api.get(path, params=params, headers=auth)).status_code == 422, (path, params)


async def test_the_tags_of_what_a_class_studies(api, classroom, deck, study):
    await study(classroom, {"deck_id": deck["slug"]})
    await _practised(api, classroom["student"], deck)
    report = await _report(api, classroom["student"], classroom_id=classroom["id"], tag="nature")
    assert _words(report) == {"山", "火"}


async def test_a_word_says_what_it_is_and_which_mistakes_were_made(api, register, deck):
    auth = await register("student")
    await _practised(api, auth, deck)
    words = {word["word"]: word for word in (await _report(api, auth))["words"]}
    assert all(word["item"].startswith("word:") for word in words.values())
    assert len({word["item"] for word in words.values()}) == 4
    assert words["山"]["mistakes"] == {}
    assert words["水"]["mistakes"] == {"dakuten": 1}


async def test_cards_are_in_no_accuracy_and_their_split_is_the_learners_own(api, classroom, deck):
    student, teacher = classroom["student"], classroom["teacher"]
    await _sync(api, student, deck, [_typed(deck, "山", "やま")], [_card(deck, word, "again") for word in "山川火"])
    mine = await _report(api, student)
    assert mine["totals"]["accuracy"] == 1
    assert mine["cards"] == {"seen": 3, "again": 3, "hard": 0, "good": 0}
    assert [mode["mode"] for mode in mine["modes"]] == ["tango_to_reading"]

    room = f"/stats/classrooms/{classroom['id']}"
    whole = await _report(api, teacher, room)
    [row] = whole["students"]
    for report in (whole, await _report(api, teacher, f"{room}/students/{row['student_id']}")):
        assert report["cards"] == {"seen": 3, "again": None, "hard": None, "good": None}


async def test_a_student_is_not_idle_for_not_having_done_one_exercise(api, classroom, deck):
    await _sync(api, classroom["student"], deck, [_typed(deck, "山", "やま")])
    report = await _report(api, classroom["teacher"], f"/stats/classrooms/{classroom['id']}", mode="imi_to_reading")
    [row] = report["students"]
    assert (row["answers"], row["flags"]) == (0, [])
    assert row["last_at"] is not None
