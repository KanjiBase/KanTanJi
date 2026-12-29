"""The external API games use: sessions, questions, answers, one payout."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import update

LESSONS = {
    "L1": [("山", "やま", "hora"), ("川", "かわ", "řeka"), ("木", "き", "strom"), ("花", "はな", "květina")],
    "L2": [("水", "みず", "voda"), ("火", "ひ", "oheň")],
}
MEANINGS = {surface: meaning for words in LESSONS.values() for surface, _, meaning in words}
READINGS = {surface: reading for words in LESSONS.values() for surface, reading, _ in words}


@pytest.fixture
async def ext(api):
    from app.api.ext.limits import limiter

    limiter.clear()
    async with httpx.AsyncClient(transport=api._transport, base_url="http://test/api/ext/v1") as client:
        yield client
    limiter.clear()


@pytest.fixture
def settings_env(monkeypatch):
    from app.core.config import get_settings

    def change(**values):
        for name, value in values.items():
            monkeypatch.setenv(f"KANTANJI_{name.upper()}", str(value))
        get_settings.cache_clear()

    yield change
    get_settings.cache_clear()


async def start(ext, auth, deck, **fields):
    body = {
        "deck_ids": [deck["slug"]], "language": "cs", "size": 6,
        "skills": ["meaning", "reading", "recall"], "forms": ["choice", "typed"], **fields,
    }
    response = await ext.post("/sessions", json=body, headers=auth)
    assert response.status_code == 201, response.text
    return response.json()


async def ask(ext, auth, session, item, skill="meaning", form="choice", options=4):
    response = await ext.post(
        f"/sessions/{session['session_id']}/questions",
        json={"item": item, "skill": skill, "form": form, "options": options},
        headers=auth,
    )
    assert response.status_code == 201, response.text
    return response.json()


def surface_of(question) -> str:
    return question["prompt"]["surface"]


def right_option(question) -> str:
    meaning = MEANINGS[surface_of(question)]
    return next(option["id"] for option in question["options"] if option["text"] == meaning)


def wrong_option(question) -> str:
    meaning = MEANINGS[surface_of(question)]
    return next(option["id"] for option in question["options"] if option["text"] != meaning)


async def answer(ext, auth, session, question, option_id=None, text=None):
    response = await ext.post(
        f"/sessions/{session['session_id']}/answers",
        json={"question_id": question["question_id"], "option_id": option_id, "text": text},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    return response.json()


async def bamboo(ext, auth) -> int:
    return (await ext.get("/wallet", headers=auth)).json()["balances"][0]["amount"]


async def test_no_answer_key_reaches_the_game(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck)
    assert session["items"] and all(set(item) == {"item", "standing", "traits"} for item in session["items"])
    assert all(set(item["traits"]) == {"kind", "level", "families"} for item in session["items"])
    named = {surface for words in LESSONS.values() for word in words for surface in word}
    assert not any(text in str(session["items"]) for text in named)
    assert {item["standing"] for item in session["items"]} == {"new"}

    meaning = await ask(ext, auth, session, session["items"][0]["item"])
    assert "correct_option_id" not in str(meaning) and len(meaning["options"]) == 4

    reading = await ask(ext, auth, session, session["items"][0]["item"], skill="reading")
    word = surface_of(reading)
    assert reading["prompt"]["reading"] == "" and READINGS[word] not in str(reading["prompt"])

    recall = await ask(ext, auth, session, session["items"][0]["item"], skill="recall")
    assert recall["prompt"]["surface"] == "" and recall["prompt"]["meaning"]


async def test_an_answer_is_graded_once_and_brings_its_solution(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck)
    item = session["items"][0]["item"]

    question = await ask(ext, auth, session, item)
    first = await answer(ext, auth, session, question, right_option(question))
    assert first["credit"] == 1 and first["counts"] == 1 and first["moves_schedule"]
    assert first["solution"]["meaning"] == MEANINGS[surface_of(question)]
    assert first["solution"]["correct_option_id"] == right_option(question)
    assert await answer(ext, auth, session, question, wrong_option(question)) == first

    missed = await ask(ext, auth, session, item)
    assert (await answer(ext, auth, session, missed, wrong_option(missed)))["credit"] == 0

    typed = await ask(ext, auth, session, item, skill="reading", form="typed")
    assert typed["options"] == []
    graded = await answer(ext, auth, session, typed, text=READINGS[surface_of(typed)])
    assert graded["credit"] == 1


async def test_finishing_pays_once(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    before = await bamboo(ext, auth)
    session = await start(ext, auth, deck)
    for item in session["items"][:2]:
        question = await ask(ext, auth, session, item["item"])
        await answer(ext, auth, session, question, right_option(question))

    path = f"/sessions/{session['session_id']}/finish"
    finished = await ext.post(path, headers=auth)
    assert finished.status_code == 200, finished.text
    paid = finished.json()["rewards"][0]["amount"]
    assert paid == 20 and not finished.json()["capped"]
    assert {entry["standing"] for entry in finished.json()["progress"]} == {"learning"}

    again = await ext.post(path, headers=auth)
    assert again.json() == finished.json()
    assert await bamboo(ext, auth) == before + paid
    late = await ext.post(f"/sessions/{session['session_id']}/questions", json={
        "item": session["items"][0]["item"], "skill": "meaning", "form": "choice",
    }, headers=auth)
    assert late.status_code == 409


async def test_a_pick_between_two_leaves_the_schedule_alone(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck)
    item = session["items"][0]["item"]
    question = await ask(ext, auth, session, item, options=2)
    assert len(question["options"]) == 2
    result = await answer(ext, auth, session, question, right_option(question))
    assert result["credit"] == 1 and not result["moves_schedule"]

    finished = (await ext.post(f"/sessions/{session['session_id']}/finish", headers=auth)).json()
    # Paid flat, like a flash card.
    assert finished["rewards"][0]["amount"] == 5
    schedule = (await api.get("/schedule", headers=auth)).json()
    assert item not in {state["item"] for state in schedule["states"]}


async def test_three_options_count_for_half(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck)
    question = await ask(ext, auth, session, session["items"][0]["item"], options=3)
    result = await answer(ext, auth, session, question, right_option(question))
    assert result["credit"] == 1 and result["counts"] == 0.5 and result["moves_schedule"]


async def test_past_the_days_game_bamboo_playing_still_teaches(api, ext, register, course, settings_env):
    settings_env(game_bamboo_per_day=15)
    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck)
    for item in session["items"][:3]:
        question = await ask(ext, auth, session, item["item"])
        await answer(ext, auth, session, question, right_option(question))
    finished = (await ext.post(f"/sessions/{session['session_id']}/finish", headers=auth)).json()
    assert finished["rewards"][0]["amount"] == 15 and finished["capped"]
    assert len(finished["progress"]) == 3

    second = await start(ext, auth, deck)
    question = await ask(ext, auth, second, second["items"][0]["item"])
    await answer(ext, auth, second, question, right_option(question))
    finished = (await ext.post(f"/sessions/{second['session_id']}/finish", headers=auth)).json()
    assert finished["rewards"][0]["amount"] == 0 and finished["capped"]
    states = (await api.get("/schedule", headers=auth)).json()["states"]
    assert second["items"][0]["item"] in {state["item"] for state in states}


async def test_game_answers_are_recorded_as_the_games(api, ext, register, course):
    from sqlalchemy import select

    from app.db import models
    from app.db.session import session_scope

    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck, app="tower")
    question = await ask(ext, auth, session, session["items"][0]["item"])
    await answer(ext, auth, session, question, right_option(question))
    await ext.post(f"/sessions/{session['session_id']}/finish", headers=auth)
    async with session_scope() as db:
        rows = (await db.execute(
            select(models.AnswerEvent.source, models.AnswerEvent.app)
            .where(models.AnswerEvent.attempt_id == uuid.UUID(session["session_id"]))
        )).all()
    assert rows == [("game", "tower")]


async def test_an_item_outside_the_session_cannot_be_asked(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck)
    response = await ext.post(
        f"/sessions/{session['session_id']}/questions",
        json={"item": "word:not-dealt", "skill": "meaning", "form": "choice"}, headers=auth,
    )
    assert response.status_code == 422
    other = await register("student")
    theirs = await ext.post(
        f"/sessions/{session['session_id']}/questions",
        json={"item": session["items"][0]["item"], "skill": "meaning", "form": "choice"}, headers=other,
    )
    assert theirs.status_code == 404


async def test_an_expired_session_pays_nothing(api, ext, register, course):
    from app.db import models
    from app.db.session import session_scope

    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck)
    question = await ask(ext, auth, session, session["items"][0]["item"])
    await answer(ext, auth, session, question, right_option(question))
    async with session_scope() as db:
        await db.execute(
            update(models.GameSession)
            .where(models.GameSession.id == uuid.UUID(session["session_id"]))
            .values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        )
        await db.commit()
    assert (await ext.post(f"/sessions/{session['session_id']}/finish", headers=auth)).status_code == 410


async def test_a_personal_token_does_what_its_scopes_allow(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    token = {"name": "Tower", "app": "tower", "password": "password123"}
    reader = (await api.post("/tokens", json={**token, "scopes": ["progress:read"]}, headers=auth)).json()
    player = (await api.post("/tokens", json={**token, "scopes": ["practice"]}, headers=auth)).json()
    as_reader = {"Authorization": f"Bearer {reader['secret']}"}
    as_player = {"Authorization": f"Bearer {player['secret']}"}

    assert (await ext.get("/wallet", headers=as_reader)).status_code == 200
    assert (await ext.post("/sessions", json={"deck_ids": [deck["slug"]]}, headers=as_reader)).status_code == 403
    assert (await ext.get("/wallet", headers=as_player)).status_code == 403
    me = (await ext.get("/me", headers=as_player)).json()
    assert me["app"] == "tower" and me["scopes"] == ["practice"]
    played = await start(ext, as_player, deck, app="something-else")
    finished = (await ext.post(f"/sessions/{played['session_id']}/finish", headers=as_player)).json()
    # The wallet is progress:read's to see.
    assert finished["balances"] == [] and finished["rewards"][0]["currency"] == "bamboo"

    await api.delete(f"/tokens/{player['token']['id']}", headers=auth)
    assert (await ext.get("/me", headers=as_player)).status_code == 401
    assert (await ext.get("/me")).status_code == 401


FAMILIES = {
    "L1": [("山", "やま", "hora"), ("川", "かわ", "řeka"), ("火山", "かざん", "sopka"), ("小川", "おがわ", "potok")],
    "L2": [("見る", "みる", "vidět"), ("大きい", "おおきい", "velký")],
}


async def traits_by_word(ext, auth, deck) -> dict[str, dict]:
    session = await start(ext, auth, deck, size=6, mix="new")
    return {
        surface_of(await ask(ext, auth, session, item["item"])): item["traits"] for item in session["items"]
    }


async def test_items_carry_their_kind_level_and_kanji_families(api, ext, register, course):
    auth, deck = await register("student"), await course(FAMILIES)
    traits = await traits_by_word(ext, auth, deck)
    assert {word: one["kind"] for word, one in traits.items()} == {
        "山": "noun", "川": "noun", "火山": "noun", "小川": "noun", "見る": "verb", "大きい": "adjective",
    }
    # Two lessons: the first is level 1, the second halfway up.
    assert {word: one["level"] for word, one in traits.items()} == {
        "山": 1, "川": 1, "火山": 1, "小川": 1, "見る": 3, "大きい": 3,
    }
    [mountain], [river] = traits["山"]["families"], traits["川"]["families"]
    assert mountain != river
    fire, small = traits["火山"]["families"][0], traits["小川"]["families"][0]
    assert traits["火山"]["families"] == [fire, mountain] and traits["小川"]["families"] == [small, river]
    assert len({mountain, river, fire, small, *traits["見る"]["families"], *traits["大きい"]["families"]}) == 6


async def test_kanji_families_are_drawn_again_for_every_session(api, ext, register, course):
    auth, deck = await register("student"), await course(FAMILIES)
    first, second = await traits_by_word(ext, auth, deck), await traits_by_word(ext, auth, deck)
    assert first["山"]["families"] != second["山"]["families"]
    assert second["火山"]["families"][1] == second["山"]["families"][0]


async def hint(ext, auth, session, item):
    return await ext.post(f"/sessions/{session['session_id']}/hints", json={"item": item}, headers=auth)


async def test_a_new_word_can_be_shown_before_it_is_asked(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck)
    item = session["items"][0]["item"]
    shown = await hint(ext, auth, session, item)
    assert shown.status_code == 200, shown.text
    word = shown.json()["surface"]
    assert shown.json() == {"item": item, "surface": word, "reading": READINGS[word], "meaning": MEANINGS[word]}
    assert surface_of(await ask(ext, auth, session, item)) == word
    assert (await hint(ext, auth, session, item)).json() == shown.json()
    assert (await hint(ext, auth, session, "word:not-dealt")).status_code == 422


async def test_after_a_hint_a_right_answer_counts_half(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    session = await start(ext, auth, deck)
    shown, plain = session["items"][0]["item"], session["items"][1]["item"]
    before = await ask(ext, auth, session, shown)
    assert (await hint(ext, auth, session, shown)).status_code == 200

    for question in (before, await ask(ext, auth, session, shown, skill="reading", form="typed")):
        text = READINGS[surface_of(question)] if question["form"] == "typed" else None
        option = right_option(question) if question["form"] == "choice" else None
        result = await answer(ext, auth, session, question, option, text)
        assert result["credit"] == 1 and result["counts"] == 0.5
    other = await ask(ext, auth, session, plain)
    assert (await answer(ext, auth, session, other, right_option(other)))["counts"] == 1

    finished = (await ext.post(f"/sessions/{session['session_id']}/finish", headers=auth)).json()
    assert finished["rewards"][0]["amount"] == 20


async def test_only_a_new_word_gets_a_hint(api, ext, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    first = await start(ext, auth, deck)
    item = first["items"][0]["item"]
    question = await ask(ext, auth, first, item)
    await answer(ext, auth, first, question, right_option(question))
    await ext.post(f"/sessions/{first['session_id']}/finish", headers=auth)

    second = await start(ext, auth, deck, mix="review")
    assert [one["standing"] for one in second["items"] if one["item"] == item] == ["learning"]
    refused = await hint(ext, auth, second, item)
    assert refused.status_code == 422 and refused.json()["detail"]


async def test_too_many_requests_wait(api, ext, register, settings_env):
    settings_env(ext_requests_per_minute=3)
    auth = await register("student")
    statuses = [(await ext.get("/me", headers=auth)).status_code for _ in range(4)]
    assert statuses == [200, 200, 200, 429]


async def test_any_page_may_call_the_external_api_but_not_the_apps(settings_env):
    from app.main import create_app

    settings_env(cors_origins='["https://app.example"]')
    preflight = {"Origin": "https://game.example", "Access-Control-Request-Method": "POST"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://test") as root:
        opened = await root.options("/api/ext/v1/sessions", headers=preflight)
        listed = await root.options("/api/v1/auth/me", headers=preflight)
        own = await root.options("/api/v1/auth/me", headers={**preflight, "Origin": "https://app.example"})
    assert opened.headers.get("access-control-allow-origin") == "*"
    assert listed.headers.get("access-control-allow-origin") is None
    assert own.headers.get("access-control-allow-origin") == "https://app.example"


def test_the_external_api_reaches_nothing_else():
    from app.main import create_app

    paths = {route.path for route in create_app().routes if route.path.startswith("/api/ext")}
    assert paths == {
        "/api/ext/v1/me", "/api/ext/v1/currencies", "/api/ext/v1/wallet", "/api/ext/v1/decks",
        "/api/ext/v1/sessions", "/api/ext/v1/sessions/{session_id}/questions",
        "/api/ext/v1/sessions/{session_id}/answers", "/api/ext/v1/sessions/{session_id}/finish",
        "/api/ext/v1/sessions/{session_id}/hints",
    }
