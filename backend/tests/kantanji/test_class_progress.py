"""*My progress* for a class: only what the class studies counts.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

FIRST = {"1": [("山", "やま", "hora")], "2": [("川", "かわ", "řeka")], "3": [("空", "そら", "obloha")]}
SECOND = {"1": [("火", "ひ", "oheň")], "2": [("水", "みず", "voda")]}


async def _study(api, room: dict, *studies: dict) -> None:
    response = await api.put(
        f"/classrooms/{room['id']}/studies", json={"studies": list(studies)}, headers=room["teacher"]
    )
    assert response.status_code == 200, response.text


async def _practise(api, auth: dict, deck_id: str, words: dict[str, str]) -> None:
    """Knows what every word means; ``words`` maps row ids to meanings."""
    now = datetime.now(timezone.utc).isoformat()
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": deck_id,
        "mode": "tango_to_imi", "meaning_language": "cs", "started_at": now, "completed_at": now,
        "answers": [{"vocab_id": word, "chosen_meaning": meaning} for word, meaning in words.items()],
    }
    response = await api.post("/sync", json={"operations": [operation]}, headers=auth)
    [result] = response.json()["results"]
    assert (result["status"], result["score"]) == ("applied", float(len(words))), result


async def _practise_course(api, auth: dict, made: dict, lessons: dict) -> None:
    meanings = {surface: meaning for taught in lessons.values() for surface, _, meaning in taught}
    await _practise(api, auth, made["slug"], {made["words"][s]: m for s, m in meanings.items()})


async def _progress(api, auth: dict, **params):
    return await api.get("/stats/me", params={"days": 30, **params}, headers=auth)


def _words(report: dict) -> set[str]:
    return {word["word"] for word in report["words"]}


async def test_only_the_lessons_the_class_covers_count(api, classroom, course):
    first, second = await course(FIRST), await course(SECOND)
    student = classroom["student"]
    await _practise_course(api, student, first, FIRST)
    await _practise_course(api, student, second, SECOND)

    await _study(api, classroom, {"deck_id": first["slug"], "lesson_keys": ["2"]})
    report = (await _progress(api, student, classroom_id=classroom["id"])).json()
    assert {k["kanji"] for k in report["kanji"]} == _words(report) == {"川"}
    assert report["totals"]["answers"] == 1
    assert [lesson["key"] for lesson in report["lessons"]] == ["2"]
    assert report["scope"]["classroom_id"] == classroom["id"]
    assert [(s["deck_id"], s["lesson_keys"]) for s in report["scope"]["studies"]] == [(first["slug"], ["2"])]

    # Several decks add up, a whole one beside part of another.
    await _study(
        api, classroom, {"deck_id": first["slug"], "lesson_keys": ["1", "2"]}, {"deck_id": second["slug"]}
    )
    report = (await _progress(api, student, classroom_id=classroom["id"])).json()
    assert {k["kanji"] for k in report["kanji"]} == {"山", "川", "火", "水"}
    assert report["totals"]["answers"] == 4
    assert report["lessons"] == []


async def test_words_without_kanji_count_with_their_lesson(api, classroom, own_deck):
    teacher, student = classroom["teacher"], classroom["student"]
    deck_id = await own_deck(teacher)
    deck = (await api.get(f"/decks/{deck_id}", headers=teacher)).json()
    [first, second] = [lesson["key"] for lesson in deck["lessons"]]
    await _study(api, classroom, {"deck_id": deck_id, "lesson_keys": [first]})
    everything = {item["id"]: item["imi"] for entry in deck["entries"] for item in entry["vocab"]}
    assert len(everything) == 4
    await _practise(api, student, deck_id, everything)

    report = (await _progress(api, student, classroom_id=classroom["id"])).json()
    assert _words(report) == {"山", "それ"}
    await _study(api, classroom, {"deck_id": deck_id, "lesson_keys": [second]})
    report = (await _progress(api, student, classroom_id=classroom["id"])).json()
    assert _words(report) == {"川", "これ"}


async def test_a_class_that_studies_nothing_yet_limits_nothing(api, classroom, course):
    made = await course(FIRST)
    await _practise_course(api, classroom["student"], made, FIRST)
    report = (await _progress(api, classroom["student"], classroom_id=classroom["id"])).json()
    assert report["totals"]["answers"] == 3
    assert report["scope"]["studies"] == []


async def test_only_somebody_of_the_class_may_ask(api, classroom, register):
    assert (await _progress(api, classroom["teacher"], classroom_id=classroom["id"])).status_code == 200
    for outsider in (await register("student"), await register("teacher")):
        assert (await _progress(api, outsider, classroom_id=classroom["id"])).status_code == 404
    assert (await _progress(api, classroom["student"], classroom_id="nonsense")).status_code == 404
    both = await _progress(api, classroom["student"], classroom_id=classroom["id"], deck_id="x")
    assert both.status_code == 422
