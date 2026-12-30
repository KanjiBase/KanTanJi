"""End-to-end check of the library sync from KanjiBase.

    KANTANJI_DATABASE_URL=postgresql+asyncpg://... python library_sync_test.py

KanjiBase runs in-process on a throwaway SQLite file, so its real data is never
touched; our app uses the database named by ``KANTANJI_DATABASE_URL`` and the
test removes every library deck it created. Both are driven over ``httpx``'s
ASGI transport inside one event loop, which is also how ``LibrarySync`` reaches
KanjiBase here (in production it is a plain HTTP URL).

What it proves, in order:

* nothing reaches the app before KanjiBase tags a release;
* a released course becomes one library deck, with its lessons, both
  languages' meanings and the words' importance levels;
* an unchanged release is a no-op;
* **a word keeps its row id when KanjiBase edits it**, so a learner's custom
  deck still contains it — the whole reason the sync is an upsert;
* a word KanjiBase deletes leaves the custom deck, and only that word;
* following the latest merge instead (``kanjibase_follow = "latest"``), the
  course built from KanjiBase's latest data equals the ``app.json`` KanjiBase
  serves; a merge reaches the app without a release, in place; and a sync with
  nothing new merged downloads nothing big;
* every course gets a public class, one unit to each lesson, owned by the
  curator; an unchanged release keeps it as it is;
* a course taken off the catalogue is archived: gone from the list, still
  resolvable for the custom decks built from it; its public class closes;
* the old way into the library, an admin JSON import, is refused.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

# KanjiBase reads its settings at import time; point it at a scratch SQLite
# file before anything imports it.
_SCRATCH = Path(tempfile.mkdtemp(prefix="kb-sync-test-"))
os.environ["KANJIBASE_DATABASE_URL"] = f"sqlite+aiosqlite:///{(_SCRATCH / 'kb.sqlite').as_posix()}"
os.environ["KANJIBASE_STORAGE_DIR"] = str(_SCRATCH / "storage")
os.environ["KANJIBASE_WEB_DIST_DIR"] = str(_SCRATCH / "no-web")
os.environ["KANJIBASE_ADMIN_PASSWORD"] = ""
# The suite runs its own syncs; the app must not start a background one.
os.environ["KANTANJI_LIBRARY_SYNC_ENABLED"] = "false"
os.environ.setdefault(
    "KANJIBASE_DATA_DIR", str(Path(__file__).resolve().parents[1] / "kanjibase" / "data")
)

import httpx  # noqa: E402
from sqlalchemy import delete, select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db import models  # noqa: E402
from app.db.session import dispose_engine, session_scope  # noqa: E402
from app.main import create_app as create_mobile_app  # noqa: E402
from app.repositories.library_repository import word_row_id  # noqa: E402
from app.services.curator import CURATOR_ID  # noqa: E402
from app.services.kanjibase_latest import LatestKanjiBaseClient  # noqa: E402
from app.services.library_sync import KanjiBaseClient, LibrarySync  # noqa: E402
from common import db as common_db  # noqa: E402
from kanjibase.core.config import get_settings as get_kb_settings  # noqa: E402
from kanjibase.db import session as kb_session  # noqa: E402
from kanjibase.db.base import Base as KbBase  # noqa: E402
from kanjibase.db.models import UserRole as KbRole  # noqa: E402
from kanjibase.domain.translations import translation_id  # noqa: E402
from kanjibase.main import create_app as create_kb_app  # noqa: E402
from kanjibase.repositories import UserRepository as KbUsers  # noqa: E402
from kanjibase.services.auth import AuthService as KbAuth  # noqa: E402


def ok(label: str) -> None:
    print(f"  ok  {label}")


async def kb_token(settings, username: str, role: KbRole) -> dict[str, str]:
    async with kb_session.session_scope() as session:
        auth = KbAuth(KbUsers(session), settings)
        user = await auth.create_user(username=username, password="password123", role=role)
        return {"Authorization": f"Bearer {auth.token_for(user)}"}


async def propose_and_merge(kb: httpx.AsyncClient, reviewer: dict, changes: list[dict]) -> None:
    made = await kb.post("/proposals", json={"title": "sync test", "changes": changes}, headers=reviewer)
    assert made.status_code == 201, made.text
    merged = await kb.post(f"/proposals/{made.json()['id']}/merge", json={}, headers=reviewer)
    assert merged.status_code == 200, merged.text


async def entities(kb: httpx.AsyncClient, kind: str) -> list[dict]:
    return (await kb.get("/entities", params={"type": kind})).json()["items"]


def kanji(char: str, cs: str, en: str, tags: list[str] | None = None) -> dict:
    data = {"char": char, "meaning": {"cs": cs, "en": en}, "onyomi": ["オン"], "kunyomi": ["くん"]}
    return {"op": "create", "entity_type": "kanji", "data": {**data, **({"tags": tags} if tags else {})}}


def texts(kind: str, target_id: str, lang: str, **fields) -> dict:
    """A proposal for one entry's text in one language."""
    data = {"target_type": kind, "target_id": target_id, "lang": lang, **fields}
    return {"op": "create", "entity_type": "translation", "entity_id": translation_id(target_id, lang), "data": data}


def word(kanji_char: str, tango: str, cs: str, en: str, labels: list[str] | None = None, tags: list[str] | None = None) -> dict:
    data = {"kanji": kanji_char, "tango": tango, "meaning": {"cs": cs, "en": en}}
    if labels:
        data["labels"] = labels
    if tags:
        data["tags"] = tags
    return {"op": "create", "entity_type": "vocab", "data": data}


async def main() -> None:
    kb_settings = get_kb_settings()
    async with kb_session.get_engine().begin() as connection:
        await connection.run_sync(KbBase.metadata.create_all)
    reviewer = await kb_token(kb_settings, "reviewer", KbRole.reviewer)
    admin = await kb_token(kb_settings, "admin", KbRole.admin)

    kb_app = create_kb_app(kb_settings)
    mobile_app = create_mobile_app()
    kb_transport = httpx.ASGITransport(app=kb_app)
    kb = httpx.AsyncClient(transport=kb_transport, base_url="http://kb/api/v1")
    api = httpx.AsyncClient(transport=httpx.ASGITransport(app=mobile_app), base_url="http://app/api/v1")
    settings = get_settings().model_copy(update={"kanjibase_follow": "release", "kanjibase_require_release": True})

    def sync():
        return LibrarySync(settings, KanjiBaseClient("http://kb/api/v1", client=kb)).run()

    # Following the latest merge, over a client that counts the big downloads.
    exports: list[str] = []

    async def count_exports(request: httpx.Request) -> None:
        if request.url.path.endswith("/export"):
            exports.append(str(request.url))

    latest_kb = httpx.AsyncClient(transport=kb_transport, base_url="http://kb/api/v1", event_hooks={"request": [count_exports]})
    latest_settings = settings.model_copy(update={"kanjibase_follow": "latest"})

    def latest_client() -> LatestKanjiBaseClient:
        return LatestKanjiBaseClient("http://kb/api/v1", client=latest_kb)

    def sync_latest():
        return LibrarySync(latest_settings, latest_client()).run()

    course_id = None
    try:
        # ------------------------------------------------------ a course --
        print("--- a course in KanjiBase ---")
        await propose_and_merge(
            kb,
            reviewer,
            [
                kanji("一", "jedna", "one", tags=["wk:1", "jlpt:N5"]),
                kanji("二", "dva", "two"),
                kanji("三", "tři", "three"),
                word("一", "一<いち>", "jedna", "one", labels=["meishi"], tags=["numbers", "genki:L01", "jlpt:N5"]),
                word("一", "一<いち>三<さん>", "jedna tři", "one three"),
                word("二", "二<に>", "dva", "two"),
                word("二", "二<ふた>つ", "dvě věci", "two things"),
                word("三", "三<さん>", "tři", "three"),
                {
                    "op": "create",
                    "entity_type": "collection",
                    "data": {
                        "name": f"Sync test {uuid.uuid4().hex[:6]}",
                        "lessons": [
                            {"key": "1", "name": "Lekce 1", "order": 1, "kanji": ["一", "二"]},
                            {"key": "2", "name": "Lekce 2", "order": 2, "kanji": ["三"]},
                        ],
                    },
                },
            ],
        )
        course_id = (await entities(kb, "collection"))[0]["id"]
        slug = f"kb-{course_id}"

        summary = await sync()
        assert summary.skipped and "release" in summary.skipped, summary
        assert (await api.get(f"/decks/{slug}")).status_code == 404
        ok("nothing reaches the app before a release is tagged")

        assert (await kb.post("/releases", json={"tag": "t1"}, headers=admin)).status_code == 201
        summary = await sync()
        assert summary.error is None and summary.release == "t1", summary
        assert summary.courses[0]["created"] and summary.courses[0]["words_added"] == 5, summary.courses
        ok(f"release t1 synced: {summary.courses[0]}")

        deck = (await api.get(f"/decks/{slug}")).json()
        assert deck["kind"] == "library" and deck["release"] == "t1" and deck["lesson_count"] == 2
        assert [(lesson["key"], lesson["kanji"]) for lesson in deck["lessons"]] == [("1", ["一", "二"]), ("2", ["三"])]
        by_char = {entry["kanji"]: entry for entry in deck["entries"]}
        assert by_char["三"]["lesson"] == "2" and by_char["一"]["meanings"] == {"cs": "jedna", "en": "one"}
        words = {item["tango_raw"]: item for entry in deck["entries"] for item in entry["vocab"]}
        assert words["一<いち>"]["meanings"] == {"cs": "jedna", "en": "one"}
        assert words["一<いち>"]["imi"] == "jedna", "imi carries the primary language"
        assert words["一<いち>"]["level"] == 0 and words["一<いち>三<さん>"]["level"] == 2
        # KanjiBase's grammar labels and its tags make one list of tags here.
        assert words["一<いち>"]["labels"] == ["meishi", "genki:L01", "jlpt:N5", "numbers"], words["一<いち>"]["labels"]
        assert words["一<いち>三<さん>"]["labels"] == []
        kanji_tags = {entry["kanji"]: entry["tags"] for entry in deck["entries"]}
        assert kanji_tags["一"] == ["jlpt:N5", "wk:1"] and kanji_tags["二"] == [], kanji_tags
        listed = (await api.get("/decks")).json()["decks"]
        assert any(item["id"] == slug and item["lesson_count"] == 2 for item in listed)
        ok("one library deck: lessons, both languages, importance levels")
        ok("words carry KanjiBase's labels and tags as one list; kanji carry their own tags")

        again = await sync()
        assert again.courses == [] and again.unchanged, again
        ok("an unchanged release does nothing")

        async def public_class() -> tuple[models.Classroom, list[models.ClassUnit]]:
            async with session_scope() as session:
                room = await session.scalar(
                    select(models.Classroom)
                    .join(models.Deck, models.Deck.id == models.Classroom.ordering_id)
                    .where(models.Classroom.public, models.Deck.slug == slug)
                )
                units = list(await session.scalars(
                    select(models.ClassUnit).where(models.ClassUnit.classroom_id == room.id).order_by(models.ClassUnit.position)
                )) if room else []
                return room, units

        room, units = await public_class()
        assert room is not None and room.teacher_id == CURATOR_ID and not room.archived, room
        assert [unit.lesson_key for unit in units] == ["1", "2"], units
        assert not again.public_classes_failed, again
        ok("the course has a public class: a unit to each lesson, owned by the curator")

        # ------------------------------- lessons and languages in practice --
        print("\n--- practising lessons, in either language ---")
        from datetime import datetime, timezone

        def practice(answers, **fields):
            return {
                "op_id": str(uuid.uuid4()),
                "kind": "practice.finished",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "deck_id": slug,
                "mode": "tango_to_imi",
                "answers": answers,
                **fields,
            }

        player = await api.post("/auth/register", json={"username": f"p_{uuid.uuid4().hex[:8]}", "password": "password123"})
        player_auth = {"Authorization": f"Bearer {player.json()['access_token']}"}

        async def sync_ops(ops, who=None):
            response = await api.post("/sync", json={"operations": ops}, headers=who or player_auth)
            assert response.status_code == 200, response.text
            return response.json()["results"]

        one, san = words["一<いち>"], words["三<さん>"]
        results = await sync_ops(
            [
                # The English meaning, shown in English: right.
                practice([{"vocab_id": one["id"], "chosen_meaning": "one"}], meaning_language="en"),
                # The English meaning, but the session says it showed Czech: wrong.
                practice([{"vocab_id": one["id"], "chosen_meaning": "one"}], meaning_language="cs"),
                # A lesson-2 word in a lesson-1 session: not a word this session could ask.
                practice([{"vocab_id": san["id"], "chosen_meaning": "tři"}], lesson_keys=["1"]),
                # A level-2 word in a "readable now" session: likewise.
                practice([{"vocab_id": words["一<いち>三<さん>"]["id"], "chosen_meaning": "jedna tři"}], max_level=0),
            ]
        )
        assert results[0]["status"] == "applied" and results[0]["score"] == 1.0, results[0]
        assert results[1]["status"] == "applied" and results[1]["score"] == 0.0, results[1]
        assert results[2]["status"] == "rejected" and results[3]["status"] == "rejected", results[2:]
        ok("meanings are graded in the language they were shown in")
        ok("a session cannot answer words outside its lessons or level")

        # Meaning -> word draws from the same lessons and is graded by the word.
        results = await sync_ops(
            [
                practice([{"vocab_id": one["id"], "chosen_word": "一"}], mode="imi_to_tango", lesson_keys=["1"]),
                practice([{"vocab_id": san["id"], "chosen_word": "三"}], mode="imi_to_tango", lesson_keys=["1"]),
            ]
        )
        assert results[0]["status"] == "applied" and results[0]["score"] == 1.0, results[0]
        assert results[1]["status"] == "rejected", results[1]
        ok("meaning -> word keeps to its lessons too")

        teacher = await api.post("/auth/register", json={"username": f"t_{uuid.uuid4().hex[:8]}", "password": "password123", "role": "teacher"})
        teacher_auth = {"Authorization": f"Bearer {teacher.json()['access_token']}"}
        room = (await api.post("/classrooms", json={"name": "Lessons"}, headers=teacher_auth)).json()
        assert (await api.post("/classrooms/join", json={"join_code": room["join_code"]}, headers=player_auth)).status_code == 200
        bad = await api.post(
            f"/classrooms/{room['id']}/assignments",
            json={"title": "x", "kind": "deck_practice", "deck_id": slug, "mode": "tango_to_imi", "lesson_keys": ["nope"]},
            headers=teacher_auth,
        )
        assert bad.status_code == 400, bad.text
        homework = await api.post(
            f"/classrooms/{room['id']}/assignments",
            json={"title": "Lesson 1, readable words", "kind": "deck_practice", "deck_id": slug,
                  "mode": "tango_to_imi", "question_count": 10, "lesson_keys": ["1"], "max_level": 0},
            headers=teacher_auth,
        )
        assert homework.status_code == 201, homework.text
        homework = homework.json()
        assert homework["lesson_keys"] == ["1"] and homework["max_level"] == 0
        # Lesson 1 at level 0 holds three words, so the whole paper is three answers.
        pool = [w for w in words.values() if w["tango_raw"] in ("一<いち>", "二<に>", "二<ふた>つ")]
        paper = [{"vocab_id": w["id"], "chosen_meaning": w["meanings"]["cs"]} for w in pool]
        results = await sync_ops(
            [
                practice(paper, assignment_id=homework["id"], lesson_keys=["1"], max_level=0),
                practice(paper, assignment_id=homework["id"]),  # forgot the lessons
            ]
        )
        assert results[0]["status"] == "applied" and results[0]["submission"]["passed"], results[0]
        assert results[1]["status"] == "rejected" and "other words" in results[1]["reason"], results[1]
        ok("homework covers chosen lessons and a level; an attempt on other lessons is refused")

        # Meaning -> word can be set as homework too, and is filed by the word picked.
        words_homework = await api.post(
            f"/classrooms/{room['id']}/assignments",
            json={"title": "Lesson 1, pick the word", "kind": "deck_practice", "deck_id": slug,
                  "mode": "imi_to_tango", "question_count": 10, "lesson_keys": ["1"], "max_level": 0},
            headers=teacher_auth,
        )
        assert words_homework.status_code == 201, words_homework.text
        word_paper = [{"vocab_id": w["id"], "chosen_word": w["surface"]} for w in pool]
        results = await sync_ops(
            [
                practice(word_paper, mode="imi_to_tango", assignment_id=words_homework.json()["id"],
                         lesson_keys=["1"], max_level=0),
                # The right paper, played as the other exercise.
                practice(paper, assignment_id=words_homework.json()["id"], lesson_keys=["1"], max_level=0),
            ]
        )
        assert results[0]["status"] == "applied" and results[0]["submission"]["passed"], results[0]
        assert results[1]["status"] == "rejected", results[1]
        ok("meaning -> word homework is filed; the same lessons as another exercise are refused")
        assert (await api.delete(f"/classrooms/{room['id']}", headers=teacher_auth)).status_code in (200, 204)

        # ------------------------------------- a learner builds on it --
        print("\n--- a learner's custom deck ---")
        name = f"sync_{uuid.uuid4().hex[:8]}"
        registered = await api.post("/auth/register", json={"username": name, "password": "password123"})
        assert registered.status_code == 201, registered.text
        auth = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        one_id = words["一<いち>"]["id"]
        futatsu_id = words["二<ふた>つ"]["id"]
        made = await api.post(
            "/decks/custom",
            json={"title": "Mine", "source_deck_id": slug, "kanji": [], "vocab_ids": [one_id, futatsu_id, words["三<さん>"]["id"]]},
            headers=auth,
        )
        assert made.status_code == 201, made.text
        custom_id = made.json()["deck"]["id"]

        # ------------------------------------------ KanjiBase edits it --
        print("\n--- KanjiBase edits, adds and deletes words ---")
        kb_words = {item["data"]["tango"]: item for item in await entities(kb, "vocab")}
        kb_kanji = {item["data"]["char"]: item for item in await entities(kb, "kanji")}
        one = kb_words["一<いち>"]
        await propose_and_merge(
            kb,
            reviewer,
            [
                {"op": "update", "entity_type": "vocab", "entity_id": one["id"],
                 "data": {**one["data"], "meaning": {"cs": "jednička", "en": "number one"}, "tags": ["genki:L02"]}},
                {"op": "update", "entity_type": "kanji", "entity_id": kb_kanji["一"]["id"],
                 "data": {**kb_kanji["一"]["data"], "tags": ["jlpt:N4"]}},
                {"op": "delete", "entity_type": "vocab", "entity_id": kb_words["二<ふた>つ"]["id"]},
                word("三", "三<みっ>つ", "tři věci", "three things"),
            ],
        )
        assert (await kb.post("/releases", json={"tag": "t2"}, headers=admin)).status_code == 201
        summary = await sync()
        result = summary.courses[0]
        assert (result["words_added"], result["words_updated"], result["words_removed"]) == (1, 1, 1), result
        ok(f"release t2: {result['words_added']} added, {result['words_updated']} updated, {result['words_removed']} removed")

        deck = (await api.get(f"/decks/{slug}")).json()
        words = {item["tango_raw"]: item for entry in deck["entries"] for item in entry["vocab"]}
        assert words["一<いち>"]["id"] == one_id, "an edited word keeps its row id"
        async with session_scope() as session:
            library_deck = await session.scalar(select(models.Deck).where(models.Deck.kb_collection_id == course_id))
            assert one_id == str(word_row_id(library_deck.id, one["id"])), "the id is derived, not stored by chance"
        assert words["一<いち>"]["meanings"]["en"] == "number one" and words["一<いち>"]["imi"] == "jednička"
        assert words["一<いち>"]["labels"] == ["meishi", "genki:L02"], words["一<いち>"]["labels"]
        assert {entry["kanji"]: entry["tags"] for entry in deck["entries"]}["一"] == ["jlpt:N4"]
        ok("the edited word kept its id and took the new meaning")
        ok("changed tags reach the word and the kanji at the next release")

        mine = (await api.get(f"/decks/{custom_id}", headers=auth)).json()
        kept = {item["tango_raw"] for entry in mine["entries"] for item in entry["vocab"]}
        assert kept == {"一<いち>", "三<さん>"}, kept
        assert {item["meanings"]["en"] for entry in mine["entries"] for item in entry["vocab"] if item["tango_raw"] == "一<いち>"} == {"number one"}
        ok("the custom deck kept the edited word (with its new meaning) and lost only the deleted one")

        # ------------------------------------------ words without kanji --
        # KanjiBase files a kana word under its anchor kanji, which takes it
        # into that kanji's lesson. One without an anchor belongs to no course,
        # so it never reaches the app.
        print("\n--- words written without kanji ---")
        await propose_and_merge(
            kb,
            reviewer,
            [
                {"op": "create", "entity_type": "vocab",
                 "data": {"kanji": None, "anchor": "三", "tango": "さんかく", "meaning": {"cs": "trojúhelník", "en": "triangle"}}},
                {"op": "create", "entity_type": "vocab",
                 "data": {"kanji": None, "tango": "ちょっと", "meaning": {"cs": "trochu", "en": "a little"}}},
            ],
        )
        assert (await kb.post("/releases", json={"tag": "t2b"}, headers=admin)).status_code == 201
        summary = await sync()
        assert summary.error is None and summary.courses[0]["words_added"] == 1, summary.courses
        deck = (await api.get(f"/decks/{slug}")).json()
        by_char = {entry["kanji"]: entry for entry in deck["entries"]}
        anchored = next(item for item in by_char["三"]["vocab"] if item["surface"] == "さんかく")
        assert anchored["kanji"] == "三" and anchored["level"] == 0 and anchored["reading"] == "さんかく"
        assert by_char["三"]["lesson"] == "2"
        assert not any(entry.get("kana") for entry in deck["entries"]), "a course has no kana section"
        assert "ちょっと" not in {item["surface"] for entry in deck["entries"] for item in entry["vocab"]}
        ok("an anchored kana word arrives under its anchor, in its lesson; an unanchored one does not")

        # ------------------------------------------ every language's texts --
        print("\n--- names, notes, examples and coverage per language ---")
        kb_words = {item["data"]["tango"]: item for item in await entities(kb, "vocab")}
        kb_kanji = {item["data"]["char"]: item for item in await entities(kb, "kanji")}
        course_now = (await entities(kb, "collection"))[0]
        san_kb = kb_words["三<さん>"]
        await propose_and_merge(
            kb,
            reviewer,
            [
                {"op": "update", "entity_type": "vocab", "entity_id": san_kb["id"],
                 "data": {**san_kb["data"], "notes": [{"label": "Pozn.", "text": "číslo"}],
                          "examples": [{"text": "三<さん>まで。", "translation": "Do tří."}]}},
            ],
        )
        await propose_and_merge(
            kb,
            reviewer,
            [
                texts("kanji", kb_kanji["三"]["id"], "hr", meaning="tri"),
                texts("vocab", san_kb["id"], "hr", meaning="tri", notes=[{"label": "Bilj.", "text": "broj"}],
                      examples=[{"text": "三<さん>まで。", "translation": "Do tri."}]),
                texts("collection", course_now["id"], "hr", name="Tečaj", lessons=[{"key": "1", "name": "Prva"}]),
            ],
        )
        assert (await kb.post("/releases", json={"tag": "t2c"}, headers=admin)).status_code == 201
        summary = await sync()
        assert summary.error is None, summary
        response = await api.get(f"/decks/{slug}")
        deck = response.json()
        words = {item["tango_raw"]: item for entry in deck["entries"] for item in entry["vocab"]}
        assert deck["titles"] == {"cs": course_now["data"]["name"], "hr": "Tečaj"}, deck["titles"]
        assert [row["language"] for row in deck["coverage"]] == ["cs", "en", "hr"], deck["coverage"]
        coverage = {row["language"]: row["percent"] for row in deck["coverage"]}
        assert coverage["cs"] == coverage["en"] == 100.0 and 0 < coverage["hr"] < 100, coverage
        assert [lesson["names"] for lesson in deck["lessons"]] == [{"cs": "Lekce 1", "hr": "Prva"}, {"cs": "Lekce 2"}]
        san = words["三<さん>"]
        assert {lang: notes[0]["text"] for lang, notes in san["notes"].items()} == {"cs": "číslo", "hr": "broj"}, san["notes"]
        [example] = san["examples"]
        assert example["translations"] == {"cs": "Do tří.", "hr": "Do tri."} and example["segments"][0]["ruby"] == "さん"
        listed = next(item for item in (await api.get("/decks")).json()["decks"] if item["id"] == slug)
        assert listed["coverage"] == deck["coverage"] and listed["titles"] == deck["titles"]
        ok("names, notes, examples and coverage arrive in every language that has them")

        # Strict per language: 一<いち> has no Croatian meaning, so a Croatian
        # session cannot have asked it, whatever the exercise.
        results = await sync_ops(
            [
                practice([{"vocab_id": san["id"], "chosen_meaning": "tri"}], meaning_language="hr"),
                practice([{"vocab_id": one_id, "chosen_meaning": "jednička"}], meaning_language="hr"),
                practice([{"vocab_id": one_id, "text": "いち"}], mode="tango_to_reading", meaning_language="hr"),
            ]
        )
        assert results[0]["status"] == "applied" and results[0]["score"] == 1.0, results[0]
        assert results[1]["status"] == results[2]["status"] == "rejected", results[1:]
        tokens = (await api.post("/analyze", json={"text": "一", "language": "hr"})).json()["tokens"]
        assert tokens[0]["reading"] == "いち" and not tokens[0]["imi"], tokens
        ok("a word without a meaning in the language is not asked, and nothing is borrowed for it")

        # What the migration that added them does: forget the revision, so the
        # same release is fetched again and fills the courses in place.
        async with session_scope() as session:
            library_deck = await session.scalar(select(models.Deck).where(models.Deck.kb_collection_id == course_id))
            library_deck.kb_revision_id = None
            library_deck.titles, library_deck.coverage = {}, []
        summary = await sync()
        result = summary.courses[0]
        assert (result["words_added"], result["words_removed"]) == (0, 0), result
        refilled = (await api.get(f"/decks/{slug}")).json()
        assert refilled == deck, "refilled in place, with the same word ids"
        ok("a course whose revision was cleared is filled again, in place")

        # ------------------------------------ following the latest merge --
        print("\n--- following the latest merge, without a release ---")
        # Nothing merged since t2c: built from the latest data, the course is
        # exactly what KanjiBase's app.json serves.
        async with latest_client() as client:
            built_catalog = await client.catalog()
            built = await client.course(course_id, revision_id=None)
        served_catalog = (await kb.get("/catalog")).json()
        served = (await kb.get(f"/catalog/collections/{course_id}/app.json")).json()
        assert json.loads(json.dumps(built)) == served, "the course built from /export differs from app.json"
        assert (built_catalog["release"], built_catalog["revision_id"]) == ("t2c", served_catalog["revision_id"]), built_catalog
        assert [c["id"] for c in built_catalog["collections"]] == [c["id"] for c in served_catalog["collections"]]
        ok("built from KanjiBase's latest data, the course equals its app.json")

        deck = (await api.get(f"/decks/{slug}")).json()
        san_row = next(item for entry in deck["entries"] for item in entry["vocab"] if item["tango_raw"] == "三<さん>")
        san_kb = next(item for item in await entities(kb, "vocab") if item["data"]["tango"] == "三<さん>")
        await propose_and_merge(
            kb,
            reviewer,
            [{"op": "update", "entity_type": "vocab", "entity_id": san_kb["id"],
              "data": {**san_kb["data"], "meaning": {"cs": "trojka", "en": "a three"}}}],
        )
        head = (await kb.get("/revisions", params={"limit": 1})).json()[0]["id"]

        summary = await sync()
        assert summary.courses == [] and summary.unchanged, summary
        ok("following releases, a merge without a release changes nothing")

        exports.clear()
        summary = await sync_latest()
        assert summary.error is None and summary.skipped is None, summary
        assert summary.release is None and summary.revision_id == head, summary
        result = summary.courses[0]
        assert (result["words_added"], result["words_updated"], result["words_removed"]) == (0, 1, 0), result
        assert len(exports) == 1, exports
        deck = (await api.get(f"/decks/{slug}")).json()
        san = next(item for entry in deck["entries"] for item in entry["vocab"] if item["tango_raw"] == "三<さん>")
        assert san["id"] == san_row["id"], "the edited word keeps its row id"
        assert san["meanings"] == {"cs": "trojka", "en": "a three"} and san["imi"] == "trojka", san
        assert deck["release"] is None, "the deck is on a merge, not a release"
        async with session_scope() as session:
            library_deck = await session.scalar(select(models.Deck).where(models.Deck.kb_collection_id == course_id))
            assert library_deck.kb_revision_id == head, library_deck.kb_revision_id
        ok("following the latest merge, the edit arrived without a release, in place (one export downloaded)")

        exports.clear()
        again = await sync_latest()
        assert again.courses == [] and again.unchanged and not exports, (again, exports)
        ok("nothing new merged: the course is unchanged and no export is downloaded")

        # ------------------------------------- the course is withdrawn --
        print("\n--- the course is taken off the catalogue ---")
        course = (await entities(kb, "collection"))[0]
        await propose_and_merge(
            kb,
            reviewer,
            [{"op": "update", "entity_type": "collection", "entity_id": course["id"], "data": {**course["data"], "published": False}}],
        )
        # Following the latest merge, the course is off the catalogue at once.
        async with latest_client() as client:
            assert course["id"] not in [c["id"] for c in (await client.catalog())["collections"]]
        assert course["id"] in [c["id"] for c in (await kb.get("/catalog")).json()["collections"]], "until t3"
        ok("following the latest merge, an unpublished course leaves the catalogue without a release")
        assert (await kb.post("/releases", json={"tag": "t3"}, headers=admin)).status_code == 201
        summary = await sync()
        assert summary.archived, summary
        listed = (await api.get("/decks")).json()["decks"]
        assert all(item["id"] != slug for item in listed), "an archived course is not offered"
        assert (await api.get(f"/decks/{slug}")).status_code == 200, "but it still resolves"
        assert (await api.get(f"/decks/{custom_id}", headers=auth)).status_code == 200
        ok("archived: off the list, still resolvable, custom deck intact")
        room, _ = await public_class()
        assert room.archived, "nobody new joins the class of a course that is gone"
        ok("its public class is closed to newcomers")

        # ----------------------------------------- the old way is closed --
        refused = await api.post(
            "/decks/import",
            json={"slug": "sneaky", "as_library": True, "entries": [{"kanji": "一", "vocab": [{"tango": "一<いち>", "imi": "x"}]}]},
            headers=auth,
        )
        assert refused.status_code == 403, refused.text
        ok("a JSON import into the library is refused: the library comes from KanjiBase")

        await api.delete(f"/decks/{custom_id}", headers=auth)
    finally:
        # Library decks are visible to everyone — never leave one behind.
        if course_id is not None:
            async with session_scope() as session:
                decks = select(models.Deck.id).where(models.Deck.kb_collection_id == course_id)
                await session.execute(
                    delete(models.Classroom).where(models.Classroom.public, models.Classroom.ordering_id.in_(decks))
                )
                await session.execute(delete(models.Deck).where(models.Deck.kb_collection_id == course_id))
        await kb.aclose()
        await latest_kb.aclose()
        await api.aclose()
        await common_db.dispose_all()
        await dispose_engine()

    print("\nlibrary sync test: PASS")


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(0)
