"""End-to-end check of the statistics: recording, classifying, who sees what.

    KANTANJI_DATABASE_URL=postgresql+asyncpg://... python stats_test.py

Everything runs against throwaway accounts, so the demo users are untouched.
"""

from __future__ import annotations

# First: sets up the scratch KanjiBase and switches off the background sync
# before anything reads the settings.
from testlib import library_deck  # isort: skip

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import models
from app.db.session import dispose_engine, session_scope
from app.main import app
from app.models.deck import RubySegment as Ruby
from app.services.mistakes import classify_choice, classify_typed

DECK = library_deck()


def suffix() -> str:
    return uuid.uuid4().hex[:8]


def now() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------- classifier --
print("--- classifying mistakes ---")
READINGS = {
    "学": ["ガク", "まな・ぶ"],
    "校": ["コウ"],
    "生": ["セイ", "ショウ", "い・きる", "なま"],
    "年": ["ネン", "とし"],
    "一": ["イチ", "ひと・つ"],
}
GAKKOU = [Ruby(text="学", ruby="がっ"), Ruby(text="校", ruby="こう")]
ICHINENSEI = [Ruby(text="一", ruby="いち"), Ruby(text="年", ruby="ねん"), Ruby(text="生", ruby="せい")]

for typed, kinds, blamed in [
    ("がこう", ["small_tsu"], ["学"]),
    ("がくこう", ["small_tsu"], ["学"]),  # a missed sound change, not another reading
    ("かっこう", ["dakuten"], ["学"]),
    ("がっこ", ["long_vowel"], ["校"]),
    ("", ["blank"], ["学", "校"]),
    ("やま", ["wrong"], ["学", "校"]),
]:
    result = classify_typed(typed, "がっこう", 0.5, word="学校", segments=GAKKOU, readings=READINGS)
    assert (result.mistakes, result.blamed) == (kinds, blamed), (typed, result)
    print(f"学校 typed {typed or '(nothing)'!r}: {kinds} on {blamed}")

for typed, kinds, blamed in [
    ("いちねんなま", ["other_reading"], ["生"]),
    ("いちねんしょう", ["other_reading"], ["生"]),
    ("いちとしせい", ["other_reading"], ["年"]),
    ("いちねんんせい", ["wrong"], ["年"]),
]:
    result = classify_typed(typed, "いちねんせい", 0, word="一年生", segments=ICHINENSEI, readings=READINGS)
    assert (result.mistakes, result.blamed) == (kinds, blamed), (typed, result)
    print(f"一年生 typed {typed!r}: {kinds} on {blamed}")

assert classify_typed("きやく", "きゃく", 0.5, word="客").mistakes == ["small_kana"]
assert classify_typed("とけ", "とけい", 0.5, word="時計").mistakes == ["long_vowel"]
assert classify_typed("がっこう", "がっこう", 1, word="学校").mistakes == []
# Compared with a synonym, the reading cannot be split: the whole word is blamed.
assert classify_typed("すこ", "すこし", 0.5, word="少し").blamed == ["少"]

# The other kana: a mistake of its own, even for the whole word — every sound
# in it is right, so it is not "wrong". The other kinds look through the script.
for typed, expected, word, kinds in [
    ("てれび", "テレビ", "テレビ", ["wrong_kana"]),
    ("ガッコウ", "がっこう", "学校", ["wrong_kana"]),
    ("がっこウ", "がっこう", "学校", ["wrong_kana"]),
    ("テレヒ", "テレビ", "テレビ", ["dakuten"]),
    ("てれひ", "テレビ", "テレビ", ["wrong_kana", "dakuten"]),
    ("コーヒ", "コーヒー", "コーヒー", ["long_vowel"]),
]:
    result = classify_typed(typed, expected, 0, word=word)
    assert result.mistakes == kinds, (typed, expected, result)
    print(f"{word} typed {typed!r}: {kinds}")
result = classify_typed("ガッコウ", "がっこう", 0, word="学校", segments=GAKKOU, readings=READINGS)
assert (result.mistakes, result.blamed) == (["wrong_kana"], ["学", "校"]), result
assert classify_choice(0, word="テレビ", reading="テレビ", picked_word="てれび", picked_reading="てれび").mistakes == [
    "same_reading"
], "sounding alike does not depend on the script"

choice = classify_choice(0, word="学生", reading="がくせい", picked_word="先生", picked_reading="せんせい")
assert (choice.mistakes, choice.blamed, choice.confused_with) == (["shared_kanji"], ["学", "生"], "先生")
choice = classify_choice(0, word="橋", reading="はし", picked_word="箸", picked_reading="はし")
assert choice.mistakes == ["same_reading"]
assert classify_choice(1, word="橋", picked_word="箸").mistakes == []
print("choices: shared kanji, same reading; a right answer is no mistake")


with TestClient(app) as client:

    def register(role: str = "student") -> dict:
        name = f"stats_{role}_{suffix()}"
        response = client.post(
            "/api/v1/auth/register",
            json={"username": name, "password": "password123", "role": role},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        return {
            "name": name,
            "id": body["user"]["id"],
            "auth": {"Authorization": f"Bearer {body['access_token']}"},
        }

    def sync(user: dict, operations: list[dict]) -> list[dict]:
        response = client.post("/api/v1/sync", json={"operations": operations}, headers=user["auth"])
        assert response.status_code == 200, response.text
        return response.json()["results"]

    deck = client.get(f"/api/v1/decks/{DECK}").json()
    words: dict[str, dict] = {}
    for entry in deck["entries"]:
        for item in entry["vocab"]:
            words.setdefault(item["surface"], item)

    def practice(mode: str, answers: list[tuple[str, dict]], *, when: datetime | None = None, **extra) -> dict:
        return {
            "op_id": str(uuid.uuid4()),
            "kind": "practice.finished",
            "deck_id": DECK,
            "mode": mode,
            "completed_at": (when or now()).isoformat(),
            "answers": [{"vocab_id": words[surface]["id"], **given} for surface, given in answers],
            **extra,
        }

    def stats(user: dict, path: str = "/api/v1/stats/me", **params) -> dict:
        response = client.get(path, params=params, headers=user["auth"])
        assert response.status_code == 200, response.text
        return response.json()

    teacher = register("teacher")
    other_teacher = register("teacher")
    alice = register()
    bob = register()
    outsider = register()

    # ------------------------------------------------------------ recording --
    print("\n--- recording ---")
    empty = stats(alice)
    assert empty["totals"]["answers"] == 0 and empty["kanji"] == [] and empty["totals"]["streak"] == 0
    assert len(empty["series"]) == 30 and empty["bucket"] == "day", (len(empty["series"]), empty["bucket"])
    print("no answers yet: an empty report, 30 empty days")

    # Bob practises before joining the class: his teacher must never see it.
    before = sync(bob, [practice("tango_to_reading", [("三日", {"text": "みか"})], when=now() - timedelta(hours=1))])
    assert before[0]["status"] == "applied", before

    classroom = client.post("/api/v1/classrooms", json={"name": "Stats class"}, headers=teacher["auth"]).json()
    for student in (alice, bob):
        joined = client.post(
            "/api/v1/classrooms/join", json={"join_code": classroom["join_code"]}, headers=student["auth"]
        )
        assert joined.status_code == 200, joined.text

    reading = practice(
        "tango_to_reading",
        [
            ("三日", {"text": "みか"}),  # small っ, on 三
            ("一年生", {"text": "いちねんなま"}),  # another reading of 生
            ("学校", {"text": "かっこう"}),  # dakuten, on 学
            ("大学", {"text": "だいがく"}),
            ("先生", {"text": "せんせい"}),
            ("学生", {"text": "がくせい"}),
        ],
    )
    result = sync(alice, [reading])[0]
    assert result["status"] == "applied" and result["score"] == 4.0, result
    assert stats(alice)["totals"]["answers"] == 6

    replayed = sync(alice, [reading])[0]
    assert replayed["replayed"] is True
    assert stats(alice)["totals"]["answers"] == 6
    print("6 answers recorded; the replay added none")

    broken = practice("tango_to_reading", [("大学", {"text": "だいがく"})])
    broken["answers"][0]["vocab_id"] = str(uuid.uuid4())
    assert sync(alice, [broken])[0]["status"] == "rejected"
    assert stats(alice)["totals"]["answers"] == 6
    print("a rejected practice added none")

    choices = [
        practice("imi_to_tango", [("学生", {"chosen_word": "先生"}), ("大学", {"chosen_word": "大学"})]),
        practice("tango_to_imi", [("学校", {"chosen_meaning": words["大学"]["imi"]})]),
    ]
    assert all(r["status"] == "applied" for r in sync(alice, choices))

    mine = stats(alice)
    assert mine["totals"]["answers"] == 9 and mine["totals"]["sessions"] == 3, mine["totals"]
    assert mine["totals"]["streak"] == 1 and mine["totals"]["active_days"] == 1
    assert mine["subject"]["kind"] == "me"
    kanji = {k["kanji"]: k for k in mine["kanji"]}
    assert kanji["三"]["accuracy"] == 0.5 and kanji["三"]["blamed"] == 1, kanji["三"]
    assert kanji["日"]["accuracy"] == 1.0 and kanji["日"]["blamed"] == 0, "日 was read right"
    assert kanji["一"]["accuracy"] == 1.0 and kanji["年"]["accuracy"] == 1.0
    assert kanji["生"]["mistakes"] == {"other_reading": 1, "shared_kanji": 1}, kanji["生"]["mistakes"]
    assert kanji["三"]["status"] == "few", "one answer is not enough to judge"
    kinds = {m["kind"]: m for m in mine["mistakes"]}
    assert set(kinds) == {"small_tsu", "other_reading", "dakuten", "shared_kanji"}, set(kinds)
    assert kinds["shared_kanji"]["count"] == 2
    # Each mistake was made once: counted in its kind, but not listed — an
    # example or a mix-up is listed only from MIN_REPEATS (5) on.
    assert mine["thresholds"]["min_repeats"] == 5
    assert all(kind["examples"] == [] for kind in mine["mistakes"]) and mine["confusions"] == []
    pairs: dict = {}
    word = {w["word"]: w for w in mine["words"]}
    assert word["三日"]["typical_wrong"] == "みか" and word["三日"]["accuracy"] == 0.5
    modes = {m["mode"]: m["answers"] for m in mine["modes"]}
    assert modes == {"tango_to_reading": 6, "imi_to_tango": 2, "tango_to_imi": 1}, modes
    print(f"kanji: 三 {kanji['三']['accuracy']}, 日 {kanji['日']['accuracy']}; 生: {kanji['生']['mistakes']}")
    print(f"mistakes: {sorted(kinds)}; one-off examples and mix-ups not listed")

    # Made five times, the same mistake is listed, as an example and a mix-up.
    carol = register()
    repeated = [practice("tango_to_reading", [("三日", {"text": "みか"})]) for _ in range(5)]
    repeated += [practice("imi_to_tango", [("学生", {"chosen_word": "先生"})]) for _ in range(5)]
    repeated += [practice("imi_to_tango", [("学校", {"chosen_word": "大学"})]) for _ in range(4)]
    assert all(r["status"] == "applied" for r in sync(carol, repeated))
    theirs = stats(carol)
    tsu = next(m for m in theirs["mistakes"] if m["kind"] == "small_tsu")
    assert tsu["examples"] == [{"word": "三日", "expected": "みっか", "given": "みか", "count": 5}], tsu
    pairs = {(c["word"], c["confused_with"]): c for c in theirs["confusions"]}
    assert set(pairs) == {("学生", "先生")} and pairs[("学生", "先生")]["count"] == 5, pairs
    assert pairs[("学生", "先生")]["kind"] == "shared_kanji"
    shared = next(m for m in theirs["mistakes"] if m["kind"] == "shared_kanji")
    assert shared["count"] == 9, "the four 学校 → 大学 still count in the total"
    print("made 5 times: listed as an example and a mix-up; 4 times: only counted")

    # Three more misses of 三 make it weak (and the class's kanji to revisit).
    misses = [
        practice("tango_to_reading", [("三日", {"text": "さんにち"})]),
        practice("tango_to_reading", [("三日", {"text": "みっび"})]),
        practice("tango_to_reading", [("三日", {"text": "みか"}), ("学生", {"text": "がくせい"})]),
    ]
    assert all(r["status"] == "applied" for r in sync(alice, misses))
    mine = stats(alice)
    san = next(k for k in mine["kanji"] if k["kanji"] == "三")
    assert san["answers"] == 4 and san["status"] == "few"
    assert stats(alice, days=7)["totals"]["answers"] == 13
    assert len(stats(alice, days=90)["series"]) <= 14 and stats(alice, days=90)["bucket"] == "week"
    assert client.get("/api/v1/stats/me", params={"days": 12}, headers=alice["auth"]).status_code == 422
    print("windows: 7 and 90 days, all time; 12 days refused")

    # A course chosen: its kanji only, and its lessons.
    course = stats(alice, deck_id=DECK)
    assert course["scope"]["deck_id"] == DECK and course["lessons"], course["scope"]
    lesson_of_three = next(k["lesson"] for k in course["kanji"] if k["kanji"] == "三")
    lesson = next(l for l in course["lessons"] if l["key"] == lesson_of_three)
    assert lesson["answers"] >= 4 and lesson["practised"] >= 2, lesson
    print(f"with the course chosen: {len(course['lessons'])} lessons; 三 is in {lesson['name']!r}")

    # ---------------------------------------------------------------- class --
    print("\n--- the class ---")
    path = f"/api/v1/stats/classrooms/{classroom['id']}"
    report = stats(teacher, path)
    assert report["subject"]["kind"] == "classroom" and report["subject"]["member_count"] == 2
    assert report["totals"]["answers"] == 13, "Bob's practice before joining is not the teacher's to see"
    rows = {row["student_id"]: row for row in report["students"]}
    assert rows[bob["id"]]["answers"] == 0 and "inactive" in rows[bob["id"]]["flags"], rows[bob["id"]]
    assert rows[alice["id"]]["answers"] == 13 and rows[alice["id"]]["flags"] == [], rows[alice["id"]]
    assert rows[alice["id"]]["weak_kanji"] >= 1, rows[alice["id"]]
    assert "三" in report["revisit"], report["revisit"]
    print(f"13 answers (not Bob's from before he joined); revisit: {report['revisit']}")

    assert stats(bob)["totals"]["answers"] == 1, "Bob still sees his own"
    sync(bob, [practice("tango_to_reading", [("先生", {"text": "せんせい"})])])
    report = stats(teacher, path)
    assert report["totals"]["answers"] == 14
    assert {row["student_id"]: row for row in report["students"]}[bob["id"]]["flags"] == []

    one = stats(teacher, f"{path}/students/{alice['id']}")
    assert one["subject"]["kind"] == "student" and one["subject"]["joined_at"]
    assert one["totals"]["answers"] == 13 and one["students"] is None

    for who, url, code in [
        (other_teacher, path, 404),
        (other_teacher, f"{path}/students/{alice['id']}", 404),
        (teacher, f"{path}/students/{outsider['id']}", 404),
        (alice, path, 403),
        (teacher, f"/api/v1/stats/classrooms/{uuid.uuid4()}", 404),
    ]:
        response = client.get(url, headers=who["auth"])
        assert response.status_code == code, (url, response.status_code, response.text)
    print("another teacher, a student outside the class, a student asking: refused")

    left = client.delete(f"/api/v1/classrooms/{classroom['id']}/leave", headers=bob["auth"])
    assert left.status_code == 204, left.text
    report = stats(teacher, path)
    assert report["totals"]["answers"] == 13 and len(report["students"]) == 1
    assert client.get(f"{path}/students/{bob['id']}", headers=teacher["auth"]).status_code == 404
    print("Bob left: gone from the class's statistics")

    # ----------------------------------------------------- homework and tests --
    print("\n--- homework and tests ---")
    homework = client.post(
        "/api/v1/assignments",
        json={
            "classroom_ids": [classroom["id"]],
            "title": "Readings",
            "kind": "deck_practice",
            "deck_id": DECK,
            "mode": "tango_to_reading",
            "question_count": 2,
        },
        headers=teacher["auth"],
    )
    assert homework.status_code == 201, homework.text
    done = sync(
        alice,
        [
            practice(
                "tango_to_reading",
                [("大学", {"text": "だいがく"}), ("先生", {"text": "せんせ"})],
                assignment_id=homework.json()["id"],
            )
        ],
    )[0]
    assert done["status"] == "applied" and done["submission"], done

    made = client.post(
        "/api/v1/tests",
        json={
            "title": "Stats quiz",
            "classroom_ids": [classroom["id"]],
            "results_shown": "after_submit",
            "questions": [
                {
                    "answer_type": "choice",
                    "prompt": "大学",
                    "options": [{"text": "univerzita", "is_correct": True}, {"text": "škola"}],
                },
                {"answer_type": "text", "prompt": "学校", "expected_text": "がっこう"},
            ],
        },
        headers=teacher["auth"],
    )
    assert made.status_code == 201, made.text
    test = made.json()
    paper = client.post(f"/api/v1/tests/{test['id']}/attempts", headers=alice["auth"]).json()
    handed = client.post(
        f"/api/v1/quiz/sessions/{paper['id']}/submit",
        json={
            "answers": [
                {"question_id": q["id"], "option_id": next(o["id"] for o in q["options"] if o["text"] == "škola")}
                if q["answer_type"] == "choice"
                else {"question_id": q["id"], "text": "がこう"}
                for q in paper["questions"]
            ]
        },
        headers=alice["auth"],
    )
    assert handed.status_code == 200, handed.text

    analysis = client.get(f"/api/v1/stats/tests/{test['id']}", headers=teacher["auth"])
    assert analysis.status_code == 200, analysis.text
    analysis = analysis.json()
    assert analysis["submissions"] == 1 and analysis["students"] == 1
    questions = {q["prompt"]: q for q in analysis["questions"]}
    assert questions["大学"]["full_rate"] == 0 and questions["大学"]["wrong_answers"] == [{"given": "škola", "count": 1}]
    assert questions["大学"]["answer"] == "univerzita" and questions["大学"]["kanji"] == ["大", "学"]
    assert questions["学校"]["average"] == 0.5 and questions["学校"]["wrong_answers"][0]["given"] == "がこう"
    assert client.get(f"/api/v1/stats/tests/{test['id']}", headers=other_teacher["auth"]).status_code == 404
    assert client.get(f"/api/v1/stats/tests/{test['id']}", headers=alice["auth"]).status_code == 403
    print(f"question analysis: {[(q['prompt'], q['average']) for q in analysis['questions']]}")

    mine = stats(alice)
    assert mine["totals"]["answers"] == 17, mine["totals"]
    tsu = next(m for m in mine["mistakes"] if m["kind"] == "small_tsu")
    assert tsu["count"] >= 3 and tsu["examples"] == []


async def _sources() -> dict[str, int]:
    try:
        async with session_scope() as session:
            rows = (
                await session.execute(
                    select(models.AnswerEvent.source, models.AnswerEvent.mode).where(
                        models.AnswerEvent.user_id == uuid.UUID(alice["id"])
                    )
                )
            ).all()
            counts: dict[str, int] = {}
            for source, mode in rows:
                counts[f"{source}:{mode}"] = counts.get(f"{source}:{mode}", 0) + 1
            return counts
    finally:
        await dispose_engine()


sources = asyncio.run(_sources())
assert sources.get("homework:tango_to_reading") == 2 and sources.get("test:test") == 2, sources
print(f"sources: {sources}")
print("\nstatistics OK")
