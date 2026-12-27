"""What an account chose, kept the same on its devices: the newest change wins.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

NOW = datetime.now(timezone.utc)
SETUP = {"exercises": ["card_meaning", "tango_to_reading"], "decks": [{"deck_id": "own", "lesson": None}], "count": 25, "every": True}


def _set(key: str, value: dict, *, at: datetime = NOW) -> dict:
    return {
        "op_id": str(uuid.uuid4()), "kind": "preference.set",
        "key": key, "value": value, "changed_at": at.isoformat(),
    }


async def _sync(api, auth, *operations: dict) -> list[dict]:
    response = await api.post("/sync", json={"operations": list(operations)}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["results"]


async def _stored(api, auth) -> dict[str, dict]:
    response = await api.get("/preferences", headers=auth)
    assert response.status_code == 200, response.text
    return {item["key"]: item for item in response.json()["preferences"]}


@pytest.mark.parametrize("newest_first", [False, True])
async def test_the_newest_change_wins_whatever_order_it_arrives_in(api, register, newest_first):
    auth = await register("student")
    older = _set("progress:all", {"days": 7}, at=NOW - timedelta(hours=1))
    newer = _set("progress:all", {"days": 90})
    for operation in (newer, older) if newest_first else (older, newer):
        [result] = await _sync(api, auth, operation)
        # Overtaken is not an error: there is nothing to tell the learner.
        assert result["status"] == "applied", result
    assert (await _stored(api, auth))["progress:all"]["value"]["days"] == 90


async def test_how_big_a_set_of_cards_is_can_be_chosen(api, register):
    auth = await register("student")
    [kept] = await _sync(api, auth, _set("today", {"size": 37}))
    [refused] = await _sync(api, auth, _set("today", {"size": 0}))
    assert (kept["status"], refused["status"]) == ("applied", "rejected")
    assert (await _stored(api, auth))["today"]["value"] == {"size": 37}


async def test_my_progress_remembers_every_filter(api, register):
    auth = await register("student")
    chosen = {
        "days": 7, "deck_id": "kb-x", "lesson": "L1", "mode": "tango_to_reading", "skill": "reading",
        "source": "homework", "tags": ["jlpt:N5"], "kind": "dakuten",
    }
    # A device of an older version knows only the period and the deck.
    results = await _sync(api, auth, _set("progress:all", chosen), _set(f"progress:{uuid.uuid4()}", {"days": 30, "deck_id": None}))
    assert [one["status"] for one in results] == ["applied", "applied"]
    assert (await _stored(api, auth))["progress:all"]["value"] == chosen


async def test_the_learning_order_its_start_and_the_active_decks_are_remembered(api, register):
    auth = await register("student")
    order = {"deck_id": "course", "start": "整"}
    active = {"decks": [{"deck_id": "course", "lesson": "L3"}, {"deck_id": "own", "lesson": None}]}
    [kept, too, refused] = await _sync(
        api, auth, _set("order", order), _set("activeDecks", active), _set("activeDecks", {"decks": [{"lesson": "L3"}]})
    )
    assert (kept["status"], too["status"], refused["status"]) == ("applied", "applied", "rejected")
    stored = await _stored(api, auth)
    assert (stored["order"]["value"], stored["activeDecks"]["value"]) == (order, active)


async def test_how_japanese_is_written_is_one_of_three(api, register):
    auth = await register("student")
    [kept, refused] = await _sync(api, auth, _set("script", {"script": "learnt"}), _set("script", {"script": "romaji"}))
    assert (kept["status"], refused["status"]) == ("applied", "rejected")
    assert (await _stored(api, auth))["script"]["value"] == {"script": "learnt", "furigana": "tap"}


async def test_furigana_waits_for_a_tap_or_is_always_shown(api, register):
    auth = await register("student")
    [kept, refused] = await _sync(
        api, auth,
        _set("script", {"script": "kanji", "furigana": "always"}),
        _set("script", {"script": "kanji", "furigana": "never"}),
    )
    assert (kept["status"], refused["status"]) == ("applied", "rejected")
    assert (await _stored(api, auth))["script"]["value"] == {"script": "kanji", "furigana": "always"}


async def test_each_set_remembers_its_exercise(api, register):
    auth = await register("student")
    typed = {"mode": "imi_to_reading", "options": {"require_kanji": True}}
    [kept] = await _sync(api, auth, _set("bundles", {"review": typed}))
    [refused] = await _sync(api, auth, _set("bundles", {"review": {"mode": "x" * 33}}))
    assert (kept["status"], refused["status"]) == ("applied", "rejected")
    stored = (await _stored(api, auth))["bundles"]["value"]
    assert {name: value for name, value in stored.items() if value} == {"review": {**typed, "size": None}}


async def test_a_practice_takes_a_kind_of_word_instead_of_decks(api, register):
    auth = await register("student")
    results = await _sync(
        api, auth,
        *(
            _set("practice:all", {"setup": {"exercises": ["card_meaning"], "decks": kind}}, at=NOW + timedelta(seconds=place))
            for place, kind in enumerate(("known", "mine", "kanjibase", "everything"))
        ),
    )
    assert [one["status"] for one in results] == ["applied", "applied", "applied", "rejected"]
    assert (await _stored(api, auth))["practice:all"]["value"]["setup"]["decks"] == "kanjibase"


async def test_each_key_is_its_own_choice(api, register):
    auth, other = await register("student"), await register("student")
    room = str(uuid.uuid4())
    await _sync(
        api, auth,
        _set("focus", {"classroom_id": room}),
        _set("practice:all", {"setup": {"exercises": ["imi_to_reading"], "decks": "active", "options": {"require_kanji": True}}}),
        _set(f"practice:{room}", {
            "setup": {"exercises": ["card_meaning"], "decks": [{"deck_id": "kb-x", "lesson": "5"}], "count": 30},
            "class_covers": ["1", "5"],
        }),
    )
    stored = await _stored(api, auth)
    assert set(stored) == {"focus", "practice:all", f"practice:{room}"}
    assert stored["focus"]["value"] == {"classroom_id": room}
    assert stored["practice:all"]["value"]["setup"]["options"] == {"require_kanji": True}
    assert stored[f"practice:{room}"]["value"]["setup"]["decks"] == [{"deck_id": "kb-x", "lesson": "5"}]
    assert stored[f"practice:{room}"]["value"]["class_covers"] == ["1", "5"]
    assert await _stored(api, other) == {}
    assert (await api.get("/preferences")).status_code == 401


async def test_practices_are_saved_under_a_name(api, register):
    auth = await register("student")
    saved = {"id": "a", "name": "Evening", "setup": SETUP}
    [kept] = await _sync(api, auth, _set("setups", {"setups": [saved]}))
    assert kept["status"] == "applied"
    [stored] = (await _stored(api, auth))["setups"]["value"]["setups"]
    assert (stored["name"], stored["setup"]) == ("Evening", {**SETUP, "labels": [], "options": {}, "readable": False})


async def test_all_my_study_is_a_choice_too(api, register):
    auth = await register("student")
    await _sync(api, auth, _set("focus", {"classroom_id": None}))
    assert (await _stored(api, auth))["focus"]["value"] == {"classroom_id": None}


async def test_a_clock_running_ahead_does_not_win_forever(api, register):
    auth = await register("student")
    await _sync(api, auth, _set("progress:all", {"days": 7}, at=NOW + timedelta(days=400)))
    assert datetime.fromisoformat((await _stored(api, auth))["progress:all"]["changed_at"]) <= datetime.now(timezone.utc)
    await _sync(api, auth, _set("progress:all", {"days": 30}, at=datetime.now(timezone.utc)))
    assert (await _stored(api, auth))["progress:all"]["value"]["days"] == 30


async def test_sending_it_again_changes_nothing(api, register):
    auth = await register("student")
    first = _set("progress:all", {"days": 7}, at=NOW - timedelta(minutes=2))
    await _sync(api, auth, first, _set("progress:all", {"days": 90}, at=NOW - timedelta(minutes=1)))
    [again] = await _sync(api, auth, first)
    assert (again["status"], again["replayed"]) == ("applied", True)
    assert (await _stored(api, auth))["progress:all"]["value"]["days"] == 90


async def test_what_is_not_a_preference_is_refused_without_holding_up_the_rest(api, register):
    auth = await register("student")
    refused = [
        _set("theme", {"dark": True}),
        _set("practice", {}),
        _set("practice:somebody", {}),
        _set("focus", {}),
        _set("focus", {"classroom_id": "3.B"}),
        _set("progress:all", {"days": "often"}),
        _set("practice:all", {"setup": {"exercises": [], "decks": "active"}}),
        _set("practice:all", {"setup": {"exercises": ["card_meaning"], "decks": "every"}}),
        _set("today", {"size": 201}),
        _set("setups", {"setups": [{"id": str(n), "name": "x", "setup": SETUP} for n in range(31)]}),
    ]
    results = await _sync(api, auth, *refused, _set("progress:all", {"days": 7}))
    assert [r["status"] for r in results] == ["rejected"] * len(refused) + ["applied"]
    assert [r["op_id"] for r in results[:-1]] == [op["op_id"] for op in refused]
    assert set(await _stored(api, auth)) == {"progress:all"}


async def test_an_account_can_store_only_so_many(api, register, monkeypatch):
    from app.services import preference_service

    monkeypatch.setattr(preference_service, "MAX_PREFERENCES", 2)
    auth = await register("student")
    results = await _sync(
        api, auth,
        *(_set(f"progress:{uuid.uuid4()}", {"days": 7}) for _ in range(2)),
        _set("progress:all", {"days": 7}),
    )
    assert [r["status"] for r in results] == ["applied", "applied", "rejected"]
