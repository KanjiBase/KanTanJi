"""A quiz being taken is kept by the database, not by the running server."""

import asyncio
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

LESSONS = {"1": [("山", "やま", "hora"), ("川", "かわ", "řeka"), ("木", "き", "strom"), ("火", "ひ", "oheň")]}

READ = """
import asyncio, sys
import httpx
from app.main import create_app

async def main():
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test/api/v1") as api:
        answer = await api.get(sys.argv[1], headers={"Authorization": sys.argv[2]})
        print(answer.status_code, answer.text)

asyncio.run(main())
"""


async def _paper(api, classroom) -> dict:
    test = await api.post(
        "/tests",
        json={
            "title": "Test", "description": "", "classroom_ids": [classroom["id"]], "results_shown": "after_submit",
            "parts": [
                {"kind": "reading", "title": "Tale", "settings": {"text": "昔々"}},
                {"kind": "questions", "title": "One", "questions": [
                    {"answer_type": "choice", "prompt": "山", "options": [
                        {"text": "hora", "is_correct": True}, {"text": "řeka", "note": "That is 川."}]},
                    {"answer_type": "text", "prompt": "学生", "expected_text": "がくせい",
                     "accepted_answers": [{"text": "gaku.*", "is_pattern": True}], "points": 2}]},
            ],
        },
        headers=classroom["teacher"],
    )
    assert test.status_code == 201, test.text
    paper = await api.post(f"/tests/{test.json()['id']}/attempts", headers=classroom["student"])
    assert paper.status_code == 201, paper.text
    return paper.json()


def _answers(paper: dict) -> dict:
    choice, typed = paper["questions"]
    right = next(option["id"] for option in choice["options"] if option["text"] == "hora")
    return {"answers": [{"question_id": choice["id"], "option_id": right}, {"question_id": typed["id"], "text": "gakusei"}]}


async def test_a_paper_is_there_for_another_run_of_the_server(api, classroom):
    paper = await _paper(api, classroom)
    path = f"/quiz/sessions/{paper['id']}"
    other = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-c", READ, path, classroom["student"]["Authorization"]],
        cwd=Path(__file__).resolve().parents[2], env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True, text=True, encoding="utf-8",
    )
    status, _, body = other.stdout.strip().splitlines()[-1].partition(" ")
    assert status == "200", other.stdout + other.stderr
    same = (await api.get(path, headers=classroom["student"])).json()
    assert body == (await api.get(path, headers=classroom["student"])).text
    assert same == paper

    done = (await api.post(f"{path}/submit", json=_answers(paper), headers=classroom["student"])).json()
    assert (done["progress"]["score"], done["progress"]["max_score"]) == (3, 3)
    assert done["review"][0]["options"] and "That is 川." in str(done["review"])


async def test_a_paper_handed_in_twice_at_once_counts_once(api, classroom):
    paper = await _paper(api, classroom)
    send = lambda: api.post(  # noqa: E731
        f"/quiz/sessions/{paper['id']}/submit", json=_answers(paper), headers=classroom["student"]
    )
    codes = sorted(response.status_code for response in await asyncio.gather(send(), send()))
    assert codes == [200, 400]
    [test] = (await api.get("/tests/available", headers=classroom["student"])).json()
    assert test["attempts"] == 1


async def test_practice_goes_on_where_it_was(api, course):
    deck = await course(LESSONS)
    session = (await api.post("/quiz/sessions", json={"deck_id": str(deck["id"]), "question_count": 4})).json()
    path = f"/quiz/sessions/{session['id']}"
    for count, question in enumerate(session["questions"], 1):
        answer = {"question_id": question["id"], "option_id": question["options"][0]["id"]}
        assert (await api.post(f"{path}/answers", json=answer)).status_code == 200
        assert (await api.post(f"{path}/answers", json=answer)).status_code == 400
        assert (await api.get(path)).json()["progress"]["answered"] == count


async def test_old_ones_and_those_of_a_deleted_account_go(api, classroom, course, monkeypatch):
    from sqlalchemy import func, select, update

    from app.db import models
    from app.db.session import session_scope
    from app.repositories import quiz_session_repository

    deck = await course(LESSONS)
    row = models.QuizSessionRow
    paper = await _paper(api, classroom)
    async with session_scope() as session:
        await session.execute(update(row).values(created_at=row.created_at - timedelta(days=6)))
    await api.post("/quiz/sessions", json={"deck_id": str(deck["id"])})
    path = f"/quiz/sessions/{paper['id']}"
    assert (await api.get(path, headers=classroom["student"])).status_code == 200
    async with session_scope() as session:
        await session.execute(update(row).values(created_at=row.created_at - timedelta(days=2)))
    await api.post("/quiz/sessions", json={"deck_id": str(deck["id"])})
    assert (await api.get(path, headers=classroom["student"])).status_code == 404

    monkeypatch.setattr(quiz_session_repository, "GUEST_SESSIONS", 2)
    kept = await _paper(api, classroom)
    for _ in range(4):
        assert (await api.post("/quiz/sessions", json={"deck_id": str(deck["id"])})).status_code == 201
    async with session_scope() as session:
        assert await session.scalar(select(func.count()).where(row.owner_id.is_(None))) == 2
        owner = await session.scalar(select(row.owner_id).where(row.owner_id.is_not(None)))
        assert owner is not None
        await session.execute(models.User.__table__.delete().where(models.User.id == owner))
    async with session_scope() as session:
        assert await session.scalar(select(func.count()).where(row.owner_id == owner)) == 0
    assert kept
