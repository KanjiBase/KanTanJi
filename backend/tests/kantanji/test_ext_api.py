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
    assert session["items"] and all(set(item) == {"item", "standing"} for item in session["items"])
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
    }
