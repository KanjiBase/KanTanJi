"""Fixtures for the HTTP contract tests: people in every role and one course."""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from conftest import ANON, kanji_doc, seed, vocab_doc


@pytest.fixture
def people(admin_headers, reviewer_headers, contributor_headers) -> dict[str, dict[str, str]]:
    """Request headers per kind of caller, least to most trusted."""
    return {
        "nobody": {},
        "guest": dict(ANON),
        "contributor": contributor_headers,
        "reviewer": reviewer_headers,
        "admin": admin_headers,
    }


@dataclass(frozen=True)
class Course:
    collection_id: str
    kanji_ids: dict[str, str]
    vocab_ids: list[str]
    revision_id: int


def lesson(key: str, name: str, kanji: list[str], order: int, **extra) -> dict:
    return {"key": key, "name": name, "order": order, "kanji": kanji, **extra}


COURSE_CHANGES = [
    {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
    {"op": "create", "entity_type": "kanji", "data": kanji_doc("二", "dva", onyomi=["ニ"], kunyomi=["ふた・つ"])},
    {"op": "create", "entity_type": "kanji", "data": kanji_doc("三", "tři", onyomi=["サン"], kunyomi=["みっ・つ"])},
    {"op": "create", "entity_type": "vocab", "data": vocab_doc()},
    {"op": "create", "entity_type": "vocab", "data": vocab_doc("一", "一<ひと>つ", "jeden kus")},
    {"op": "create", "entity_type": "vocab", "data": vocab_doc("二", "二<ふた>つ", "dva kusy")},
    {"op": "create", "entity_type": "vocab", "data": vocab_doc("二", "一<いち>二<に>", "dvanáct")},
    {"op": "create", "entity_type": "vocab", "data": vocab_doc("三", "三<さん>", "tři")},
    {
        "op": "create",
        "entity_type": "collection",
        "data": {
            "name": "Japonský kurz",
            "lessons": [
                lesson("1", "Lekce 1", ["一", "二"], 1),
                lesson("2", "Lekce 2", ["三"], 2),
                lesson("x", "Skrytá", ["一"], 3, hidden=True),
            ],
        },
    },
]


@pytest.fixture
async def course(client, reviewer_headers, admin_headers) -> Course:
    """A small course, merged through the review workflow and released."""
    await seed(client, reviewer_headers, COURSE_CHANGES)
    collections = (await client.get("/entities", params={"type": "collection"})).json()["items"]
    kanji = (await client.get("/entities", params={"type": "kanji"})).json()["items"]
    vocab = (await client.get("/entities", params={"type": "vocab"})).json()["items"]
    release = await client.post("/releases", json={"tag": "2026.12", "notes": "first"}, headers=admin_headers)
    assert release.status_code == 201, release.text
    return Course(
        collection_id=collections[0]["id"],
        kanji_ids={k["data"]["char"]: k["id"] for k in kanji},
        vocab_ids=[v["id"] for v in vocab],
        revision_id=release.json()["revision_id"],
    )


@pytest.fixture
async def scene(client, course: Course, people) -> dict:
    """The course plus what routes with ids in their path act on: an open
    two-change proposal by the guest, the contributor's account and a file."""
    proposal = await client.post(
        "/proposals",
        json={
            "title": "Guest edits",
            "changes": [
                {"op": "update", "entity_type": "kanji", "entity_id": course.kanji_ids["一"], "data": kanji_doc(meaning="jedna, první")},
                {"op": "create", "entity_type": "kanji", "data": kanji_doc("四", "čtyři", onyomi=["シ"], kunyomi=["よ・つ"])},
            ],
        },
        headers=people["guest"],
    )
    assert proposal.status_code == 201, proposal.text
    detail = (await client.get(f"/proposals/{proposal.json()['id']}")).json()
    contributor = (await client.get("/auth/me", headers=people["contributor"])).json()
    upload = await client.post("/files", files={"file": ("s.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "image/png")})
    return {
        "course": course,
        "collection_id": course.collection_id,
        "kanji_id": course.kanji_ids["一"],
        "proposal_id": detail["id"],
        "change_id": detail["changes"][1]["id"],
        "contributor_id": contributor["id"],
        "file_digest": upload.json()["file"],
    }
