"""End-to-end check against a real database.

    KANTANJI_DATABASE_URL=postgresql+asyncpg://... python smoke_test.py

Covers parsing, JWT handling, the grading rules, deck import/export, custom
decks, the garden and the text analyser.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time

import jwt
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import JwtConfig, create_access_token, decode_token
from app.db.session import dispose_engine, session_scope
from app.main import app
from app.repositories.deck_repository import DeckRepository
from app.services.deck_catalog import DeckCatalog
from app.services.deck_io import deck_to_document, parse_deck_document
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.generators import FULL_CREDIT, PARTIAL_CREDIT, GeneratorContext
from app.services.generators.tango_to_reading import TangoToReadingGenerator
from app.services.kana import diff_readings, normalise_reading
from app.services.quiz_service import QuizService

settings = get_settings()
DECK = "Elementary_1-80"

# ---------------------------------------------------------------- furigana --
CASES = [
    "一<いち>年<ねん>生<せい>",
    "＜一日＞＜ついたち＞",
    "お＜土産＞＜みやげ＞",
    "ローマ法＜ほう＞王＜おう＞",
    "(お)正＜しょう＞月＜がつ＞",
    "チェコ人＜じん＞",
    "玉＜たま＞ねぎ",
    "一＜ひと＞人＜り＞っ子＜こ＞",
    "日＜に＞本＜ほん＞、日＜にっ＞本＜ぽん＞",
    "～足＜そく＞",
    "田＜た＞んぼ",
]

print("--- furigana parser ---")
for raw in CASES:
    segments = parse_tango(raw)
    rendered = " ".join(f"{s.text}[{s.ruby}]" if s.ruby else s.text for s in segments)
    print(f"{raw:<28} surface={surface_of(segments):<10} reading={reading_of(segments):<14} {rendered}")

# ------------------------------------------------------- reading comparison --
# The same cases are checked against the TypeScript port by
# `frontend/scripts/check-grading.mts`. Practice runs offline, so these rules
# exist in two languages; sharing the fixtures is what stops them drifting.
FIXTURES = json.loads(
    (settings.data_dir / "grading-fixtures.json").read_text(encoding="utf-8")
)["cases"]

print(f"\n--- reading comparison ({len(FIXTURES)} shared fixtures) ---")
for case in FIXTURES:
    typed, expected = case["typed"], case["expected"]
    distance, cells = diff_readings(normalise_reading(typed), expected)
    credit = (
        FULL_CREDIT if distance == 0 else PARTIAL_CREDIT if distance == 1 else 0.0
    )
    marks = "".join("○" if cell.status == "match" else "✗" for cell in cells)
    print(f"{typed:<14} vs {expected:<10} distance={distance:<2} credit={credit:<4} {marks}")
    assert distance == case["distance"], (typed, expected, distance, case["distance"])
    assert credit == case["credit"], (typed, expected, credit, case["credit"])

# ------------------------------------------------------------------- JWT ----
print("\n--- json web tokens ---")
config = JwtConfig(
    secret_key=settings.secret_key,
    algorithm=settings.jwt_algorithm,
    issuer=settings.jwt_issuer,
    audience=settings.jwt_audience,
)
token = create_access_token("user-123", config=config, ttl_seconds=60)
header = jwt.get_unverified_header(token)
body = jwt.decode(token, options={"verify_signature": False}, audience=config.audience)
print(f"header: {header}")
print(f"claims: {sorted(body)}")
assert header["alg"] == settings.jwt_algorithm
assert {"sub", "iss", "aud", "iat", "nbf", "exp", "jti", "typ"} <= set(body)

claims = decode_token(token, config=config)
assert claims is not None and claims.subject == "user-123"
print(f"round trip ok, expires {claims.expires_at.isoformat()}")

wrong_secret = JwtConfig("another-secret", config.algorithm, config.issuer, config.audience)
assert decode_token(token, config=wrong_secret) is None, "forged signature must be rejected"
wrong_audience = JwtConfig(config.secret_key, config.algorithm, config.issuer, "someone-else")
assert decode_token(token, config=wrong_audience) is None, "wrong audience must be rejected"
wrong_issuer = JwtConfig(config.secret_key, config.algorithm, "someone-else", config.audience)
assert decode_token(token, config=wrong_issuer) is None, "wrong issuer must be rejected"
assert decode_token("not.a.token", config=config) is None
expired = create_access_token("user-123", config=config, ttl_seconds=-10)
assert decode_token(expired, config=config) is None, "expired token must be rejected"

# An unsigned "alg: none" token must not be accepted.
forged = jwt.encode({"sub": "admin", "iss": config.issuer, "aud": config.audience}, key="", algorithm="none")
assert decode_token(forged, config=config) is None, "alg=none must be rejected"
print("rejected: forged signature, wrong audience, wrong issuer, expired, alg=none")

# ------------------------------------------------------------ grading rules --
print("\n--- grading through the quiz service ---")


async def check_grading() -> None:
    try:
        await _check_grading()
    finally:
        # This asyncio.run owns its own loop; hand the pool back before the
        # TestClient below opens a new one.
        await dispose_engine()


async def _check_grading() -> None:
    async with session_scope() as session:
        catalog = DeckCatalog(session, DeckRepository(session))
        service = QuizService(catalog, settings, rewards=None)
        quiz = await service.create_session(
            DECK, mode="tango_to_reading", question_count=6, seed=42
        )
        scores = []
        for position, question in enumerate(quiz.questions):
            truth = question.expected_text or ""
            if position % 3 == 0:
                typed = truth
            elif position % 3 == 1:
                typed = truth[:-1] + ("あ" if truth[-1] != "あ" else "い")
            else:
                typed = "ぬぬぬぬぬ"
            graded, _, _ = await service.answer(quiz.id, question.id, text=typed)
            scores.append(graded.score)
            print(
                f"{question.prompt.surface:<8} expected={truth:<12} "
                f"typed={typed:<12} score={graded.score}"
            )
        assert scores == [1.0, 0.5, 0.0, 1.0, 0.5, 0.0], scores
        assert quiz.score == 3.0 and quiz.correct_count == 2
        print(f"session score = {quiz.score} / {len(quiz.questions)}")

        # The reading generator must only pick words that are actually typable.
        deck = await catalog.resolve(DECK, None)
        pool = TangoToReadingGenerator().generate(
            deck, GeneratorContext(question_count=500, choice_count=4)
        )
        assert all(question.expected_text for question in pool)
        print(f"{len(pool)} of {len(deck.vocab)} words are usable for the reading exercise")


asyncio.run(check_grading())

# ------------------------------------------------------------------- api ----
print("\n--- api ---")
with TestClient(app) as client:
    assert client.get("/").status_code == 200
    health = client.get("/api/v1/health").json()
    print("health:", health)
    assert health["database"] == "ok"

    decks = client.get("/api/v1/decks").json()["decks"]
    print("decks:", decks)
    assert decks[0]["id"] == DECK

    modes = client.get("/api/v1/quiz/modes").json()["modes"]
    assert {m["key"] for m in modes} == {"tango_to_imi", "tango_to_reading"}

    login = client.post("/api/v1/auth/login", json={"username": "demo", "password": "demo1234"})
    assert login.status_code == 200, login.text
    auth = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.get("/api/v1/auth/me", headers=auth).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code
        == 401
    )

    # -- import / export ----------------------------------------------------
    print("\n--- import / export ---")
    exported = client.get(f"/api/v1/decks/{DECK}/export")
    assert exported.status_code == 200, exported.text
    document = exported.json()
    print(f"exported {len(document)} kanji entries, {sum(len(e['vocab']) for e in document)} words")

    # The export must be re-importable and produce identical rows.
    reparsed = parse_deck_document(document, slug="roundtrip")
    assert len(reparsed.entries) == len(document)
    original = json.loads((settings.decks_dir / f"{DECK}.json").read_text(encoding="utf-8"))
    assert [e["kanji"] for e in document] == [e["kanji"] for e in original]
    assert [v["tango"] for e in document for v in e["vocab"]] == [
        v["tango"] for e in original for v in e["vocab"] if v.get("tango") and v.get("imi")
    ]
    print("export matches the source file exactly (lossless round trip)")

    imported = client.post(
        "/api/v1/decks/import",
        json={"slug": "smoke-import", "title": "Smoke import", "entries": document[:3]},
        headers=auth,
    )
    assert imported.status_code == 201, imported.text
    imported_deck = imported.json()["deck"]
    print("imported:", imported.json())
    assert imported.json()["imported_kanji"] == 3

    # An API import is personal: it is visible to its owner only and must never
    # be able to overwrite the shared library.
    assert imported_deck["is_custom"] is True
    assert imported_deck["id"] != "smoke-import", "personal decks are addressed by uuid"
    mine = {d["id"] for d in client.get("/api/v1/decks", headers=auth).json()["decks"]}
    public = {d["id"] for d in client.get("/api/v1/decks").json()["decks"]}
    assert imported_deck["id"] in mine and imported_deck["id"] not in public
    assert public == {DECK}, f"the library must be untouched, got {public}"
    print("import stayed personal; library still just:", public)

    # It is a real deck: practisable, exportable, deletable.
    practise = client.post(
        "/api/v1/quiz/sessions",
        json={"deck_id": imported_deck["id"], "question_count": 2},
        headers=auth,
    )
    assert practise.status_code == 201, practise.text
    assert client.get(f"/api/v1/decks/{imported_deck['id']}/export", headers=auth).status_code == 200

    assert (
        client.post("/api/v1/decks/import", json={"slug": "x", "entries": []}).status_code == 401
    ), "import must require auth"
    bad = client.post(
        "/api/v1/decks/import", json={"slug": "bad", "entries": [{"no": "kanji"}]}, headers=auth
    )
    assert bad.status_code == 400, bad.text
    print("rejected a malformed document:", bad.json()["detail"])

    assert client.delete(f"/api/v1/decks/{imported_deck['id']}", headers=auth).status_code == 204
    assert client.delete(f"/api/v1/decks/{DECK}", headers=auth).status_code == 404, (
        "the shared library must not be deletable through the API"
    )
    print("deleted the imported deck; the library deck refused deletion")

    # -- quiz ---------------------------------------------------------------
    print("\n--- quiz ---")
    created = client.post(
        "/api/v1/quiz/sessions",
        json={"deck_id": DECK, "mode": "tango_to_imi", "question_count": 3, "choice_count": 4},
        headers=auth,
    )
    assert created.status_code == 201, created.text
    choice_session = created.json()
    first = choice_session["questions"][0]
    assert len({o["text"] for o in first["options"]}) == 4

    before = client.get("/api/v1/garden", headers=auth).json()["bamboo"]
    answer = client.post(
        f"/api/v1/quiz/sessions/{choice_session['id']}/answers",
        json={"question_id": first["id"], "option_id": first["options"][0]["id"]},
        headers=auth,
    ).json()
    after = client.get("/api/v1/garden", headers=auth).json()["bamboo"]
    print(f"choice answer: score {answer['score']}, bamboo {before} -> {after}")
    assert after - before == int(answer["score"] * 10)

    reading = client.post(
        "/api/v1/quiz/sessions",
        json={"deck_id": DECK, "mode": "tango_to_reading", "question_count": 2},
        headers=auth,
    ).json()
    question = reading["questions"][0]
    assert question["options"] == [] and question["prompt"]["reading"] == ""
    assert all(seg["ruby"] is None for seg in question["prompt"]["segments"])
    typed = client.post(
        f"/api/v1/quiz/sessions/{reading['id']}/answers",
        json={"question_id": question["id"], "text": "まちがい"},
        headers=auth,
    ).json()
    print(f"typed answer for {question['prompt']['surface']}: expected {typed['expected_text']}")
    assert typed["diff"]

    # -- custom decks -------------------------------------------------------
    print("\n--- custom decks ---")
    full = client.get(f"/api/v1/decks/{DECK}").json()
    first_entry, second_entry = full["entries"][0], full["entries"][1]
    picked = [item["id"] for item in second_entry["vocab"][:2]]

    assert (
        client.post(
            "/api/v1/decks/custom",
            json={"title": "x", "source_deck_id": DECK, "kanji": [], "vocab_ids": []},
        ).status_code
        == 401
    )

    made = client.post(
        "/api/v1/decks/custom",
        json={
            "title": "  Numbers drill  ",
            "source_deck_id": DECK,
            "kanji": [first_entry["kanji"]],
            "vocab_ids": picked,
        },
        headers=auth,
    )
    assert made.status_code == 201, made.text
    custom = made.json()["deck"]
    want = len(first_entry["vocab"]) + len(picked)
    print(f"created {custom['id']}: {custom['title']!r}, {custom['vocab_count']} words")
    assert custom["title"] == "Numbers drill" and custom["vocab_count"] == want

    visible = {d["id"] for d in client.get("/api/v1/decks", headers=auth).json()["decks"]}
    anonymous = {d["id"] for d in client.get("/api/v1/decks").json()["decks"]}
    assert custom["id"] in visible and custom["id"] not in anonymous
    assert client.get(f"/api/v1/decks/{custom['id']}").status_code == 404

    detail = client.get(f"/api/v1/decks/{custom['id']}", headers=auth).json()
    surfaces = {i["surface"] for e in detail["entries"] for i in e["vocab"]}
    quiz_session = client.post(
        "/api/v1/quiz/sessions",
        json={"deck_id": custom["id"], "mode": "tango_to_imi", "question_count": 3},
        headers=auth,
    )
    assert quiz_session.status_code == 201, quiz_session.text
    drawn = {q["prompt"]["surface"] for q in quiz_session.json()["questions"]}
    print("quiz drew from:", drawn)
    assert drawn <= surfaces
    assert (
        client.post(
            "/api/v1/quiz/sessions", json={"deck_id": custom["id"], "mode": "tango_to_imi"}
        ).status_code
        == 400
    ), "guests cannot practise someone's custom deck"

    edited = client.patch(
        f"/api/v1/decks/custom/{custom['id']}",
        json={"title": "Renamed", "kanji": [first_entry["kanji"]], "vocab_ids": []},
        headers=auth,
    ).json()
    assert edited["deck"]["title"] == "Renamed"
    assert edited["deck"]["vocab_count"] == len(first_entry["vocab"])
    reopened = client.get(f"/api/v1/decks/custom/{custom['id']}", headers=auth).json()
    assert reopened["kanji"] == [first_entry["kanji"]] and reopened["vocab_ids"] == []
    print(f"edited to {edited['deck']['vocab_count']} words and reopened cleanly")

    for payload, why in [
        ({"title": "Nothing", "source_deck_id": DECK, "kanji": [], "vocab_ids": []}, "empty"),
        ({"title": "Bad", "source_deck_id": DECK, "kanji": ["Ω"], "vocab_ids": []}, "unknown kanji"),
        ({"title": "Bad", "source_deck_id": "nope", "kanji": ["一"], "vocab_ids": []}, "bad source"),
    ]:
        response = client.post("/api/v1/decks/custom", json=payload, headers=auth)
        assert response.status_code == 400, (why, response.text)
        print(f"rejected ({why}): {response.json()['detail']}")

    assert client.delete(f"/api/v1/decks/{custom['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/v1/decks/{custom['id']}", headers=auth).status_code == 404

    # -- garden -------------------------------------------------------------
    print("\n--- garden ---")
    assert client.get("/api/v1/garden").status_code == 401
    garden = client.get("/api/v1/garden", headers=auth).json()
    shop = client.get("/api/v1/garden/shop", headers=auth).json()["plants"]
    assert garden["size"] == 8 and len(shop) > 5

    taken = {(t["x"], t["y"]) for t in garden["tiles"]}
    spot = next((x, y) for y in range(8) for x in range(8) if (x, y) not in taken)
    cheapest, second = sorted(shop, key=lambda p: p["cost"])[:2]

    planted = client.post(
        "/api/v1/garden/tiles",
        json={"x": spot[0], "y": spot[1], "plant_id": cheapest["id"]},
        headers=auth,
    ).json()
    print(f"planted {cheapest['id']} at {spot}: {garden['bamboo']} -> {planted['bamboo']}")
    assert planted["bamboo"] == garden["bamboo"] - cheapest["cost"]

    for payload, why in [
        ({"x": spot[0], "y": spot[1], "plant_id": cheapest["id"]}, "same plant twice"),
        ({"x": 8, "y": 0, "plant_id": cheapest["id"]}, "out of bounds"),
        ({"x": 0, "y": 0, "plant_id": "nope"}, "unknown plant"),
    ]:
        assert client.post("/api/v1/garden/tiles", json=payload, headers=auth).status_code == 400, why

    replaced = client.post(
        "/api/v1/garden/tiles",
        json={"x": spot[0], "y": spot[1], "plant_id": second["id"]},
        headers=auth,
    ).json()
    assert replaced["bamboo"] == planted["bamboo"] + cheapest["cost"] // 2 - second["cost"]
    print(f"replaced with {second['id']}: {planted['bamboo']} -> {replaced['bamboo']}")

    cleared = client.delete(f"/api/v1/garden/tiles/{spot[0]}/{spot[1]}", headers=auth).json()
    assert cleared["bamboo"] == replaced["bamboo"] + second["cost"] // 2
    print(f"dug up: {replaced['bamboo']} -> {cleared['bamboo']}")

    # -- text analyser ------------------------------------------------------
    print("\n--- text analyser ---")
    sample = "私は日本語を勉強しています。一年生の学生です。山田先生は大学で日本文学を教えます。"
    analysis = client.post("/api/v1/analyze", json={"text": sample}).json()
    print(f"input: {sample}")
    print(
        f"{analysis['total_kanji']} kanji ({analysis['distinct_kanji']} distinct, "
        f"{analysis['unknown_kanji']} not in the library), "
        f"{analysis['matched_words']} words matched"
    )
    rendered = []
    for tok in analysis["tokens"]:
        if tok["kind"] == "text":
            rendered.append(tok["surface"])
        else:
            rendered.append(f"{tok['surface']}[{tok['reading'] or '?'}]")
    print("annotated:", "".join(rendered))

    assert "".join(t["surface"] for t in analysis["tokens"]) == sample, "must be lossless"
    words = [t for t in analysis["tokens"] if t["kind"] == "word"]
    assert words, "expected at least one dictionary hit"
    assert all(t["reading"] for t in words)
    assert any(t["kind"] == "kanji" for t in analysis["tokens"]), "expected a per-kanji fallback"
    assert any(not k["known"] for k in analysis["kanji"]), "expected some kanji outside the deck"
    longest = max(words, key=lambda t: len(t["surface"]))
    print(f"longest match: {longest['surface']} -> {longest['reading']} ({longest['imi']})")
    assert len(longest["surface"]) > 1, "longest-match should beat single characters"

    kana_only = client.post("/api/v1/analyze", json={"text": "ひらがなだけ"}).json()
    assert kana_only["total_kanji"] == 0
    assert [t["kind"] for t in kana_only["tokens"]] == ["text"]
    print("kana-only text is passed through untouched")

    assert client.post("/api/v1/analyze", json={"text": ""}).status_code == 422
    too_long = client.post("/api/v1/analyze", json={"text": "字" * 6000})
    assert too_long.status_code == 413, too_long.status_code
    print("rejected empty and over-long input")

print("\nOK")
sys.exit(0)
