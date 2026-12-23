"""End-to-end check against a real database.

    KANTANJI_DATABASE_URL=postgresql+asyncpg://... python smoke_test.py

Covers parsing, JWT handling, the grading rules, deck import/export, custom
decks, the garden and the text analyser.
"""

from __future__ import annotations

# First: sets up the scratch KanjiBase and switches off the background sync
# before anything reads the settings.
from testlib import library_deck  # isort: skip

import asyncio
import csv
import io
import json
import random
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from sqlalchemy import func, select, update
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import JwtConfig, create_access_token, decode_token
from app.db import models
from app.db.session import dispose_engine, session_scope
from app.main import app
from app.repositories.deck_repository import DeckRepository
from app.repositories.quiz_session_repository import QuizSessionRepository
from app.services.deck_catalog import DeckCatalog
from app.services.deck_io import deck_to_document, parse_deck_document
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services import answer_matching, deck_csv
from app.exercises.base import FULL_CREDIT, PARTIAL_CREDIT, GeneratorContext, GradeScope, credit_for
from app.exercises.registry import get_exercise
from app.services.garden_service import GardenService
from app.models.deck import KanjiEntry, RubySegment, VocabItem
from app.models.selection import WordSelection
from app.exercises import similarity
from app.exercises.imi_to_reading import ImiToReading
from app.exercises.imi_to_tango import ImiToTango
from app.exercises.tango_to_imi import TangoToImi
from app.exercises.tango_to_reading import TangoToReading
from app.services.kana import (
    contains_kanji,
    diff_readings,
    is_kanji,
    is_typable_reading,
    is_typable_word,
    normalise_reading,
    optional_forms,
)
from app.exercises.shared import segments_read
from app.models.sync import PracticeAnswer
from app.schemas.quiz import QuestionPublic
from app.services.quiz_service import QuizService
# Only to check the CSV reader against KanjiBase's reading of the same sheets.
from kanjibase.importers.sheet_rows import parse_sheets
from kanjibase.domain.documents import reading_texts

settings = get_settings()


def sync_grade(item, mode, typed, *, pool, deck):
    """How the sync grades one typed answer."""
    scope = GradeScope(deck, pool, GeneratorContext())
    grade = get_exercise(mode).grade(item, PracticeAnswer(vocab_id=item.id, text=typed), scope)
    return grade.credit, grade.compared_with


#: The sample course's library deck, synced from KanjiBase (see testlib.py).
DECK = library_deck()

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
GRADING = json.loads(
    (settings.data_dir / "grading-fixtures.json").read_text(encoding="utf-8")
)
FIXTURES = GRADING["cases"]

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

# A word with an optional part, (お)みず: both forms, and both right. Shared
# with check-grading.mts like the cases above.
print(
    f"\n--- optional parts ({len(GRADING['optional'])} words, "
    f"{len(GRADING['optional_grading'])} answers, shared fixtures) ---"
)
for case in GRADING["optional"]:
    forms, typable = optional_forms(case["text"]), is_typable_reading(case["text"])
    print(f"{case['text']:<12} → {' / '.join(forms):<24} typable={typable}")
    assert forms == case["forms"] and typable == case["typable"], (case, forms, typable)
for case in GRADING["optional_grading"]:
    grade = answer_matching.grade_reading(case["typed"], case["reading"])
    print(f"{case['typed']:<8} for {case['reading']:<10} credit={grade.credit} shown={grade.compared_with}")
    assert (grade.credit, grade.compared_with) == (case["credit"], case["compared"]), (case, grade)

# A word written the same as another entry (十分: じゅっぷん, じゅうぶん): right
# read either way, compared with the nearer reading. Shared with
# check-grading.mts like the cases above.
HOMOGRAPH_WORDS = [
    VocabItem(
        id=word["id"],
        deck_id="",
        kanji="",
        tango_raw=word["surface"],
        surface=word["surface"],
        reading=word["reading"],
        segments=[],
        imi=word["meaning"],
    )
    for word in GRADING["homograph_words"]
]
HOMOGRAPH_BY_ID = {word.id: word for word in HOMOGRAPH_WORDS}
print(f"\n--- words written the same ({len(GRADING['homographs'])} answers, shared fixtures) ---")
for case in GRADING["homographs"]:
    prompt = HOMOGRAPH_BY_ID[case["prompt"]]
    every = answer_matching.word_readings(prompt, HOMOGRAPH_WORDS, lambda word: word.imi)
    model, accepted = answer_matching.word_reading_answers(every)
    grade = answer_matching.grade_word_reading(case["typed"], every)
    shown = [item.reading for item in answer_matching.readings_shown(every, grade.compared_with)]
    print(
        f"{case['typed']:<8} for {prompt.surface} {prompt.reading:<8} credit={grade.credit} "
        f"compared={grade.compared_with} shown={' / '.join(shown)}"
    )
    assert (model, [item.text for item in accepted]) == (case["model"], case["accepted"]), (case, model, accepted)
    assert (grade.credit, grade.compared_with) == (case["credit"], case["compared"]), (case, grade)
    assert shown == case["shown"], (case, shown)

# ---------------------------------------------------------- distractors ----
# The rule that picks look-alike wrong options, checked against the same cases
# as its TypeScript port (`frontend/scripts/check-offline-quiz.mts`).
DISTRACTORS = json.loads(
    (settings.data_dir / "distractor-fixtures.json").read_text(encoding="utf-8")
)


def fixture_item(word: dict) -> VocabItem:
    return VocabItem(
        id=word["id"],
        deck_id="",
        kanji="",
        tango_raw=word["surface"],
        surface=word["surface"],
        reading=word["reading"],
        segments=[],
        imi=word["meaning"],
        labels=word["labels"],
    )


print("\n--- distractors (shared fixtures) ---")
WORDS = {word["id"]: word for word in DISTRACTORS["words"]}
ITEMS = [fixture_item(word) for word in DISTRACTORS["words"]]
BY_ID = {item.id: item for item in ITEMS}
fixture_lesson = lambda item: WORDS[item.id]["lesson"]  # noqa: E731

for case in DISTRACTORS["word_type"]:
    got = similarity.word_type(fixture_item({**case, "id": "x", "reading": "", "meaning": ""}))
    assert got == case["type"], (case, got)
for case in DISTRACTORS["score"]:
    got = similarity.score(
        fixture_item(case["candidate"]), fixture_item(case["prompt"]), lambda item: (
            case["candidate"]["lesson"] if item.id == case["candidate"]["id"] else case["prompt"]["lesson"]
        )
    )
    assert got == case["score"], (case["prompt"]["surface"], case["candidate"]["surface"], got)
for case in DISTRACTORS["too_close"]:
    assert similarity.meanings_too_close(case["a"], case["b"]) == case["close"], case
for case in DISTRACTORS["picks"]:
    picked = similarity.pick_distractors(
        BY_ID[case["prompt"]], ITEMS, case["count"], lambda item: item.imi, None, fixture_lesson
    )
    assert [item.id for item in picked] == case["expected"], (case, [i.surface for i in picked])
    print(
        f"{BY_ID[case['prompt']].surface:<6} -> "
        + ", ".join(f"{item.surface} ({item.imi})" for item in picked)
    )
print(
    f"{len(DISTRACTORS['word_type'])} word types, {len(DISTRACTORS['score'])} scores, "
    f"{len(DISTRACTORS['too_close'])} meaning pairs, {len(DISTRACTORS['picks'])} picks agree"
)

# ---------------------------------------------------------- tag filter ----
# Choosing tags: any within a group, all groups at once. The same cases as the
# device's `deckVocab` (`frontend/scripts/check-tags.mts`).
from app.models.deck import Deck as DomainDeck  # noqa: E402
from app.services.tag_groups import tag_group  # noqa: E402

TAG_FIXTURES = json.loads((settings.data_dir / "tag-filter-fixtures.json").read_text(encoding="utf-8"))
print("\n--- tag filter (shared fixtures) ---")
for case in TAG_FIXTURES["groups"]:
    assert tag_group(case["tag"]) == case["group"], (case, tag_group(case["tag"]))
for number, case in enumerate(TAG_FIXTURES["cases"]):
    word = VocabItem(
        id=f"w{number}", deck_id="", kanji="", tango_raw="x", surface="x", reading="x",
        segments=[], imi="x", labels=case["word"],
    )
    deck = DomainDeck(id="tags", db_id=uuid.uuid4(), title="tags", entries=[KanjiEntry(kanji="", kana=True, vocab=[word])])
    got = len(deck.vocab_in(WordSelection(labels=case["chosen"]))) == 1
    assert got == case["in"], (case, got)
print(f"{len(TAG_FIXTURES['groups'])} groups and {len(TAG_FIXTURES['cases'])} choices agree")

# What practice pays: the combo and the penalties. The same cases as the
# device's `offline/payout.ts` (`frontend/scripts/check-payout.mts`).
from app.services.practice_payout import PayoutRules, PayoutState, session_payout, step  # noqa: E402

PAYOUT = json.loads((settings.data_dir / "practice-payout-fixtures.json").read_text(encoding="utf-8"))
print("\n--- practice payout (shared fixtures) ---")
base = PAYOUT["rules"]
assert (
    base["per_point"], [tuple(tier) for tier in base["combo_tiers"]], base["miss_penalty"],
    base["miss_penalty_step"], base["miss_penalty_max"],
) == (
    settings.bamboo_per_point, [tuple(tier) for tier in settings.combo_tiers], settings.miss_penalty,
    settings.miss_penalty_step, settings.miss_penalty_max,
), "practice-payout-fixtures.json was written for different settings"
for case in PAYOUT["cases"]:
    raw = {**base, **case.get("rules", {})}
    rules = PayoutRules(
        per_point=raw["per_point"],
        combo_tiers=tuple((at, multiplier) for at, multiplier in raw["combo_tiers"]),
        miss_penalty=raw["miss_penalty"],
        miss_penalty_step=raw["miss_penalty_step"],
        miss_penalty_max=raw["miss_penalty_max"],
    )
    state = PayoutState()
    steps = [step(state, credit, rules) for credit in case["credits"]]
    assert [s.amount for s in steps] == case["amounts"], (case["name"], [s.amount for s in steps])
    assert [s.combo for s in steps] == case["combos"], (case["name"], [s.combo for s in steps])
    assert [s.combo_broken for s in steps] == case["broken"], (case["name"], [s.combo_broken for s in steps])
    whole = session_payout(case["credits"], rules)
    assert (whole.per_answer, whole.net, whole.best_combo, whole.lost_to_mistakes) == (
        case["amounts"], case["net"], case["best_combo"], case["lost"],
    ), (case["name"], whole)
print(f"{len(PAYOUT['cases'])} payout cases agree")

# ------------------------------------------------------- typed test answers --
# A teacher's typed question can accept its kana form and further answers,
# plain or regular expressions. Graded only on the server (tests are never
# played offline), so there is no port to share fixtures with.
print("\n--- typed test answers ---")
ACCEPTED = [
    answer_matching.AcceptedAnswer("生徒"),
    answer_matching.AcceptedAnswer("（がく|学）（せい|生）", is_pattern=True),
    answer_matching.AcceptedAnswer("first[- ]year +student", is_pattern=True),
]
for typed, credit, matched_by, shown in [
    ("学生", FULL_CREDIT, "model", "学生"),
    ("がくせい", FULL_CREDIT, "kana", "がくせい"),
    # The other script is a mistake, in a test as in practice.
    ("ガクセイ", 0.0, "model", "学生"),
    ("がくせイ", PARTIAL_CREDIT, "kana", "がくせい"),
    (" 生徒 ", FULL_CREDIT, "accepted", "生徒"),
    ("がく生", FULL_CREDIT, "pattern", "学生"),  # full-width brackets work as brackets
    ("First-year  student", FULL_CREDIT, "pattern", "学生"),  # case and spacing folded
    ("がくせー", PARTIAL_CREDIT, "kana", "がくせい"),  # nearest plain form, one off
    ("ねこ", 0.0, "model", "学生"),
]:
    grade = answer_matching.grade_typed(typed, "学生", kana="がくせい", accepted=ACCEPTED)
    assert (grade.credit, grade.matched_by, grade.compared_with) == (credit, matched_by, shown), (
        typed,
        grade,
    )
    print(f"  {typed!r:<24} -> {grade.credit} ({grade.matched_by}, shown {grade.compared_with})")

# Only a model answer: exactly the reading exercise's grading.
for typed, truth in [("がくせい", "がくせい"), ("がくせ", "がくせい"), ("がくせいい", "がくせい"), ("がっこう", "がくせい")]:
    distance, _ = diff_readings(normalise_reading(typed), truth)
    assert answer_matching.grade_typed(typed, truth).credit == credit_for(distance), typed

for bad in ["(がく", "がくせい|", ".*", "x" * 201, "  "]:
    try:
        answer_matching.compile_pattern(bad)
    except answer_matching.PatternError as exc:
        print(f"  refused {bad[:12]!r}: {exc}")
    else:
        raise AssertionError(f"{bad!r} should be refused")

# A pattern that backtracks without end gives up rather than stalling the server.
started = time.perf_counter()
assert not answer_matching.matches_pattern("(a|aa)+$", "a" * 60 + "b")
spent = time.perf_counter() - started
assert spent < 1.0, spent
print(f"  a runaway pattern gave up after {spent:.2f}s and counted as no match")

# ------------------------------------------------------------ CSV decks ----
# A deck exported from the original spreadsheet. KanjiBase reads the same
# sheets with its own parser; the real fixture must come out the same from both.
print("\n--- decks from a CSV sheet ---")
SHEET = json.loads(
    (Path(__file__).parent / "tests/kanjibase/fixtures/real-set-test-data.json").read_text(encoding="utf-8")
)
for delimiter, bom in [(";", "﻿"), (",", ""), ("\t", "")]:
    buffer = io.StringIO()
    csv.writer(buffer, delimiter=delimiter).writerows(SHEET)
    from_csv = deck_csv.parse_deck_csv(bom + buffer.getvalue())
    from_kanjibase = parse_sheets({"sheet": SHEET})
    assert sorted((e["kanji"], v["tango"], v["imi"]) for e in from_csv.entries for v in e["vocab"]) == sorted(
        (v["kanji"], v["tango"], v["meaning"]["cs"]) for v in from_kanjibase.vocab
    ), delimiter
    for entry in from_csv.entries:
        kanji = from_kanjibase.kanji[entry["kanji"]]
        # KanjiBase's readings carry an importance now ({text, significance}).
        assert entry["onyomi"] == ", ".join(reading_texts(kanji, "onyomi")), entry
        assert entry["kunyomi"] == ", ".join(reading_texts(kanji, "kunyomi")), entry
    assert from_csv.issues == [], from_csv.issues
print(
    f"  the real sheet: {from_csv.kanji_count} kanji, {from_csv.word_count} words, "
    "the same as KanjiBase reads it (; with a BOM, comma, tab)"
)
# The result is a deck document the JSON import accepts as it stands.
assert parse_deck_document(from_csv.entries, slug="sheet").vocab_count == from_csv.word_count

messy = deck_csv.parse_deck_csv(
    "$Kanji;大;imi;velký;onyomi;ダイ、タイ;kunyomi;おお.きい\n"
    "kanji;大;tango--;大<だい>学<がく>;imi;univerzita;raberu;meishi\n"
    'kanji;大;tango;大<おお>きい;imi;"velký; obrovský"\n'
    "kanji;大;imi;znovu\n"  # defined twice
    "kanji;犬;imi\n"  # odd cells
    "kanji;?;tango;?;imi;pes\n"  # what plain-"CSV" Excel makes of Japanese
    "ID;1;setto;Sada;subid;1;IDS;大\n"
    "foo;bar\n"
    "kanji;山;onyomi;サン\n"  # a kanji with no words
    ";;;\n"
)
big = messy.entries[0]
assert [entry["kanji"] for entry in messy.entries] == ["大"], messy.entries
assert big["onyomi"] == "ダイ, タイ" and big["kunyomi"] == "おお・きい", big
assert big["vocab"] == [
    {"tango": "大<だい>学<がく>", "imi": "univerzita", "labels": ["meishi"]},  # its raberu, as a tag
    {"tango": "大<おお>きい", "imi": "velký; obrovský"},  # a quoted delimiter stays in the cell
], big["vocab"]
found = {(issue.row, issue.severity) for issue in messy.issues}
assert {(4, "warning"), (5, "error"), (6, "error"), (8, "error")} <= found, messy.issues
messages = " | ".join(issue.message for issue in messy.issues)
assert "CSV UTF-8" in messages and "set or lesson row" in messages and "no words" in messages, messages
for issue in messy.issues:
    print(f"  row {issue.row} {issue.severity}: {issue.message}")
for bad in ["", "   \n"]:
    try:
        deck_csv.parse_deck_csv(bad)
    except deck_csv.DeckCsvError:
        pass
    else:
        raise AssertionError("an empty sheet should be refused")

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
        service = QuizService(catalog, settings, QuizSessionRepository(session), rewards=None)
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
            graded, _, _ = await service.answer(quiz, question.id, text=typed)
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
        pool = TangoToReading().generate(
            deck, GeneratorContext(question_count=500, choice_count=4)
        )
        assert all(question.expected_text for question in pool)
        print(f"{len(pool)} of {len(deck.vocab)} words are usable for the reading exercise")

        # Both multiple-choice exercises: one right answer per question — no
        # wrong option that means the same as any listing of the word, under
        # any of its own listings — and mostly look-alikes sharing a kanji.
        meanings_of: dict[str, list[str]] = {}
        for item in deck.vocab:
            meanings_of.setdefault(item.surface, []).append(item.imi)
        context = GeneratorContext(question_count=500, choice_count=4)
        for generator in (TangoToImi(), ImiToTango()):
            questions = generator.generate(deck, context)
            sharing = 0
            for question in questions:
                word = question.prompt.surface
                texts = [option.text for option in question.options]
                assert len(texts) == 4 and len(set(texts)) == 4, texts
                right = next(o for o in question.options if o.id == question.correct_option_id)
                wrong = [o.text for o in question.options if o is not right]
                if generator.key == "imi_to_tango":
                    assert right.text == word and question.prompt_meaning
                    assert all(option.segments for option in question.options)
                    wrong_meanings = [m for text in wrong for m in meanings_of[text]]
                    sharing += any(c in "".join(wrong) for c in word if is_kanji(c))
                else:
                    assert right.text == question.prompt.imi
                    wrong_meanings = wrong
                assert not any(
                    similarity.meanings_too_close(m, answer)
                    for m in wrong_meanings
                    for answer in meanings_of[word]
                ), (word, wrong_meanings)
            print(f"{generator.key}: {len(questions)} questions, each with one right answer")
            if generator.key == "imi_to_tango":
                print(f"  {sharing} of {len(questions)} offer a look-alike sharing a kanji")
                assert sharing > len(questions) * 0.6, sharing

        # Meaning → word, written: over the whole course, the reading and the
        # kanji spelling are both right, and one character off is half.
        written = ImiToReading().generate(deck, context)
        assert len(written) == len(
            [item for item in deck.vocab if is_typable_word(item.reading)]
        ), len(written)
        for question in written:
            item = question.prompt
            assert question.prompt_kind == "meaning" and question.prompt_meaning
            key = dict(model=question.expected_text or "", accepted=question.accepted_answers)

            def credit(typed: str) -> float:
                return answer_matching.grade_typed(typed, key["model"], accepted=key["accepted"]).credit

            # A word with an optional part, (お)みず, is right both ways.
            for form in optional_forms(item.reading):
                assert credit(form) == FULL_CREDIT, (item.surface, form)
            if contains_kanji(item.surface):
                for form in optional_forms(item.surface):
                    assert credit(form) == FULL_CREDIT, (item.surface, form)
        print(f"imi_to_reading: {len(written)} questions; reading and kanji both accepted")

        # Words with no kanji: the deck's kana section, never counted as a
        # kanji, and asked among their own kind.
        kana_words = [
            ("ちょっと", "trochu, chvilku"),
            ("すこし", "trochu"),
            ("とても", "velmi"),
            ("ここ", "tady, zde"),
            ("テレビ", "televize"),
            ("ラジオ", "rádio"),
            ("カメラ", "fotoaparát"),
            ("コーヒー", "káva"),
        ]
        group = KanjiEntry(
            kanji="",
            kana=True,
            vocab=[
                VocabItem(
                    id=f"kana-{index}",
                    deck_id=deck.id,
                    kanji="",
                    tango_raw=surface,
                    surface=surface,
                    reading=surface,
                    segments=[RubySegment(text=surface)],
                    imi=meaning_cs,
                )
                for index, (surface, meaning_cs) in enumerate(kana_words)
            ],
        )
        with_kana = deck.model_copy(update={"entries": [*deck.entries, group]})
        assert group.kana and not deck.entries[0].kana
        assert with_kana.meta.kanji_count == deck.meta.kanji_count, "the kana section is not a kanji"
        assert with_kana.meta.vocab_count == deck.meta.vocab_count + len(kana_words)
        kana = {surface for surface, _ in kana_words}
        kana_meanings = {meaning_cs for _, meaning_cs in kana_words}

        # Every kana prompt, many times over with the jitter on: its look-alikes
        # are always kana, whatever kanji word happens to sound alike.
        rng = random.Random(7)
        whole_pool = with_kana.vocab
        for item in group.vocab:
            for _ in range(30):
                picked = similarity.pick_distractors(item, whole_pool, 3, lambda word: word.imi, rng)
                assert all(word.surface in kana for word in picked), (item.surface, picked)
        print(f"kana words: every look-alike written in kana ({len(group.vocab)} words, 30 draws each)")
        # Both choice exercises ask them, with those options.
        small = GeneratorContext(question_count=len(with_kana.vocab), choice_count=4, rng=random.Random(3))
        kana_choice = [
            q for q in ImiToTango().generate(with_kana, small) if q.prompt.surface in kana
        ]
        assert kana_choice and all(
            option.text in kana for q in kana_choice for option in q.options
        ), kana_choice
        kana_meaning = [
            q for q in TangoToImi().generate(with_kana, small) if q.prompt.surface in kana
        ]
        assert kana_meaning and all(
            option.text in kana_meanings for q in kana_meaning for option in q.options
        )

        questions = {
            q.prompt.surface: q
            for q in ImiToReading().generate(with_kana, GeneratorContext(question_count=600, choice_count=4))
        }
        chotto, terebi = questions["ちょっと"], questions["テレビ"]

        def credit_for_question(question, typed: str) -> float:
            return answer_matching.grade_typed(
                typed, question.expected_text or "", accepted=question.accepted_answers
            ).credit

        assert credit_for_question(chotto, "ちょっと") == FULL_CREDIT
        assert credit_for_question(chotto, "すこし") == FULL_CREDIT, "a synonym is right"
        assert credit_for_question(chotto, "ちょと") == PARTIAL_CREDIT
        assert credit_for_question(chotto, "とても") == 0.0
        assert credit_for_question(terebi, "テレビ") == FULL_CREDIT, "typed in katakana"
        assert credit_for_question(terebi, "てれび") == 0.0, "hiragana for a katakana word is a mistake"
        assert credit_for_question(terebi, "テレび") == PARTIAL_CREDIT, "one kana in the other script"
        print("kana words written: exact, a synonym, one off (½); katakana must be typed as katakana")

        # A word with an optional part: (お)水, said おみず or みず. Both written
        # exercises ask it (they used to leave it out), and it is right both
        # ways, on the server and when a device's practice is graded on sync.
        omizu = VocabItem(
            id="opt-omizu",
            deck_id=deck.id,
            kanji="水",
            tango_raw="(お)水＜みず＞",
            surface="(お)水",
            reading="(お)みず",
            segments=[RubySegment(text="(お)"), RubySegment(text="水", ruby="みず")],
            imi="voda",
        )
        only_water = deck.model_copy(update={"entries": [KanjiEntry(kanji="水", vocab=[omizu])]})
        one = GeneratorContext(question_count=1, choice_count=4, rng=random.Random(1))
        asked = [
            *TangoToReading().generate(only_water, one),
            *ImiToReading().generate(only_water, one),
        ]
        assert len(asked) == 2, asked
        expected_credit = {"おみず": FULL_CREDIT, "みず": FULL_CREDIT, "おみ": PARTIAL_CREDIT, "すし": 0.0}
        for question in asked:
            assert question.expected_text == "おみず", question.expected_text
            for typed, want in expected_credit.items():
                assert credit_for_question(question, typed) == want, (question.expected_text, typed)
        written_question = asked[1]
        assert credit_for_question(written_question, "お水") == FULL_CREDIT
        assert credit_for_question(written_question, "水") == FULL_CREDIT
        for mode in ("tango_to_reading", "imi_to_reading"):
            assert omizu in get_exercise(mode).pool(only_water, GeneratorContext()), mode
            for typed, want in expected_credit.items():
                got, _ = sync_grade(omizu, mode, typed, pool=[omizu], deck=only_water)
                assert got == want, (mode, typed, got)
            assert sync_grade(omizu, mode, "", pool=[omizu], deck=only_water) == (0.0, "おみず"), mode
        assert sync_grade(omizu, "tango_to_reading", "みず", pool=[omizu], deck=only_water)[1] == "みず", "the form typed is shown"
        print("(お)水: asked in both written exercises; おみず and みず both right, here and on sync")

        # 十分 is two words, じゅっぷん and じゅうぶん. Word → reading shows only
        # 十分, so either reading is right, live and when a session syncs.
        def juubun(id_: str, reading: str, ruby: tuple[str, str], meaning: str) -> VocabItem:
            return VocabItem(
                id=id_,
                deck_id=deck.id,
                kanji="十",
                tango_raw=f"十＜{ruby[0]}＞分＜{ruby[1]}＞",
                surface="十分",
                reading=reading,
                segments=[RubySegment(text="十", ruby=ruby[0]), RubySegment(text="分", ruby=ruby[1])],
                imi=meaning,
            )

        minutes = juubun("hg-minutes", "じゅっぷん", ("じゅっ", "ぷん"), "deset minut")
        enough = juubun("hg-enough", "じゅうぶん", ("じゅう", "ぶん"), "dostatek, dost")
        both = [minutes, enough]
        ten = deck.model_copy(update={"entries": [KanjiEntry(kanji="十", vocab=both)]})
        two = GeneratorContext(question_count=2, choice_count=4, rng=random.Random(2))
        read = TangoToReading().generate(ten, two)
        assert len(read) == 2, read
        for question in read:
            readings = [item.reading for item in question.readings]
            assert readings[0] == question.prompt.reading, "the word's own reading first"
            assert sorted(readings) == ["じゅうぶん", "じゅっぷん"], readings
            for typed in ("じゅっぷん", "じゅうぶん"):
                assert credit_for_question(question, typed) == FULL_CREDIT, (question.prompt.reading, typed)
            public = QuestionPublic.from_question(question, 0).model_dump_json()
            assert "じゅうぶん" not in public and "じゅっぷん" not in public, "no reading ships with the question"
        for item in both:
            for typed in ("じゅっぷん", "じゅうぶん"):
                got = sync_grade(item, "tango_to_reading", typed, pool=both, deck=ten)
                assert got == (FULL_CREDIT, typed), (item.reading, typed, got)
        # Meaning → word, written, shows the meaning: じゅうぶん is not "deset minut".
        assert sync_grade(minutes, "imi_to_reading", "じゅうぶん", pool=both, deck=ten)[0] == 0.0
        # A mistake against the other reading is pinned with that entry's furigana:
        # じゅぶん, one off じゅうぶん, is the 十's long vowel, not the 分's.
        assert segments_read(minutes, "じゅうぶん", both) is enough.segments
        assert segments_read(minutes, "じゅっぷん", both) is minutes.segments
        assert segments_read(minutes, None, both) is minutes.segments
        print("十分: じゅっぷん and じゅうぶん both right in word → reading, here and on sync")


asyncio.run(check_grading())

# ------------------------------------------------------------ garden care --
# `care_for` is a pure function of two columns, so it can be checked against a
# table of rows that were never saved — no clock to wind forward, no fixtures.
print("\n--- garden care ---")


def care(hours_idle: float | None, streak: int):
    row = models.Garden(
        user_id=uuid.uuid4(),
        bamboo=0,
        ground="grass",
        care_streak=streak,
        last_practised_at=(
            None
            if hours_idle is None
            else datetime.now(timezone.utc) - timedelta(hours=hours_idle)
        ),
    )
    # `care_for` never touches the repository, so it does not need a real one.
    return GardenService(None, settings).care_for(row)  # type: ignore[arg-type]


LIMIT = settings.garden_idle_hours
TARGET = settings.garden_recovery_sessions

CARE_CASES = [
    (1, TARGET, "thriving", 0, "practised today, streak intact"),
    (LIMIT - 1, TARGET, "thriving", 0, "just inside the idle window"),
    (1, 1, "recovering", TARGET - 1, "came back after a gap, two sessions to go"),
    (1, TARGET - 1, "recovering", 1, "one more session to full health"),
    (LIMIT + 1, TARGET, "wilting", 0, "past the window, starting to suffer"),
    (LIMIT * 2 + 1, TARGET, "wilted", 0, "left for days"),
    (LIMIT * 2 + 1, 1, "wilted", TARGET - 1, "neglected and mid-recovery"),
]

for hours, streak, expected_stage, expected_left, why in CARE_CASES:
    state = care(hours, streak)
    print(
        f"  idle {hours:>5.0f}h  streak {streak}  -> {state.stage.value:<10} "
        f"health {state.health:.2f}  {state.sessions_to_recover} to go   ({why})"
    )
    assert state.stage.value == expected_stage, (why, state.stage)
    assert state.sessions_to_recover == expected_left, (why, state.sessions_to_recover)

# Health only ever falls as the garden is left longer.
curve = [care(hours, TARGET).health for hours in (1, LIMIT + 1, LIMIT * 2, LIMIT * 6)]
assert curve == sorted(curve, reverse=True), curve
assert curve[0] == 1.0 and curve[-1] > 0, "a neglected garden fades but never dies"
print(f"  health curve as it is left: {[round(value, 2) for value in curve]}")

# Each session on the way back is visible, so recovery feels like progress.
climb = [care(1, streak).health for streak in range(1, TARGET + 1)]
assert climb == sorted(climb), climb
print(f"  health as sessions are completed: {[round(value, 2) for value in climb]}")

# The journey the mechanic actually promises: leave it, come back, and it takes
# exactly `TARGET` sessions to get right. Walked here rather than against the
# API because it spans days, and `next_streak` is pure so it needs no clock.
service = GardenService(None, settings)  # type: ignore[arg-type]
now = datetime.now(timezone.utc)
neglected = now - timedelta(hours=LIMIT * 3)

assert care(LIMIT * 3, TARGET).stage.value == "wilted"
streak = service.next_streak(neglected, TARGET, now)
assert streak == 1, "a session after a long gap restarts the streak"

journey = []
last = now
# `streak` already reflects the first session, so the counter starts at one.
for session in range(1, TARGET + 2):
    state = care(0.5, streak)
    journey.append(
        f"after {session} session(s): {state.stage.value} ({state.sessions_to_recover} to go)"
    )
    if state.stage.value == "thriving":
        break
    # The next session an hour later, well inside the window.
    last = last + timedelta(hours=1)
    streak = service.next_streak(last - timedelta(hours=1), streak, last)

for line in journey:
    print(f"  recovery — {line}")
assert care(0.5, streak).stage.value == "thriving"
assert len(journey) == TARGET, f"recovery should take exactly {TARGET} sessions, took {len(journey)}"

# The device runs a TypeScript port of the same rules so the garden can wilt and
# recover offline. Both sides are checked against one shared table, so a change
# to either shows up as a failure instead of a garden that looks different on
# the phone than on the server.
fixtures = json.loads((settings.data_dir / "care-fixtures.json").read_text(encoding="utf-8"))
assert (fixtures["idle_hours"], fixtures["recovery_sessions"]) == (LIMIT, TARGET), (
    "care-fixtures.json was generated with different settings; regenerate it"
)
for case in fixtures["care"]:
    state = care(case["idle_hours"], case["streak"])
    assert state.stage.value == case["stage"], case
    assert state.sessions_to_recover == case["sessions_to_recover"], case
    assert abs(state.health - case["health"]) < 1e-3, (case, state.health)
for case in fixtures["next_streak"]:
    last = None if case["gap_hours"] is None else now - timedelta(hours=case["gap_hours"])
    assert service.next_streak(last, case["streak"], now) == case["next"], case
print(f"  shared care fixtures: {len(fixtures['care'])} states, {len(fixtures['next_streak'])} streak steps agree")

# ----------------------------------------------------------- streak chests --
print("\n--- streak chests ---")
from collections import Counter  # noqa: E402
import random  # noqa: E402

from app.models.garden import Plant, Rarity  # noqa: E402
from app.services.garden_catalogue import (  # noqa: E402
    CatalogueError,
    load_catalogue,
    parse_drop_rates,
)
from app.services.garden_service import (  # noqa: E402
    chests_from_days,
    classify_practice,
    earns_practice_chest,
    pick_drop,
)

# The catalogue: every item has a rarity, and the drop rates sit next to the prices.
catalogue = load_catalogue(settings.plants_path)
assert catalogue.plants and all(isinstance(p.rarity, Rarity) for p in catalogue.plants)
assert set(catalogue.drop_rates) == set(Rarity)
assert abs(sum(catalogue.drop_rates.values()) - 1.0) < 1e-9, catalogue.drop_rates
assert {p.rarity for p in catalogue.plants} == set(Rarity), "every rarity has at least one item"
print("rarities:", dict(Counter(p.rarity.value for p in catalogue.plants)))
print("drop rates:", {r.value: round(v, 3) for r, v in catalogue.drop_rates.items()})
assert parse_drop_rates({"common": 3, "rare": 1, "epic": 0, "legendary": 0}) == {
    Rarity.common: 0.75, Rarity.rare: 0.25, Rarity.epic: 0.0, Rarity.legendary: 0.0,
}, "rates are weights, normalised"
for bad, why in [
    ({"common": 1, "rare": 1, "epic": 1}, "a rarity is missing"),
    ({"common": 1, "rare": -1, "epic": 1, "legendary": 1}, "a negative chance"),
    ({"common": 0, "rare": 0, "epic": 0, "legendary": 0}, "every chance is 0"),
    ({"common": 1, "rare": 1, "epic": 1, "legendary": 1, "mythic": 1}, "an unknown rarity"),
    ({"common": "lots", "rare": 1, "epic": 1, "legendary": 1}, "not a number"),
    ([0.6, 0.3], "not an object"),
]:
    try:
        parse_drop_rates(bad)
    except CatalogueError:
        print(f"  refused: {why}")
    else:
        raise AssertionError(f"accepted a bad drop_rates block: {why}")

# A chest rolls a rarity by its rate, then an item of that rarity.
rng = random.Random(20261101)
ROLLS = 10_000
rolled = Counter(pick_drop(catalogue.plants, catalogue.drop_rates, rng).rarity for _ in range(ROLLS))
for rarity, rate in catalogue.drop_rates.items():
    share = rolled[rarity] / ROLLS
    print(f"  {rarity.value:<9} expected {rate:.3f}, rolled {share:.3f}")
    assert abs(share - rate) < 0.02, (rarity, share, rate)
# A rarity no item has hands its chance to the others: a chest always drops something.
commons = [p for p in catalogue.plants if p.rarity is Rarity.common]
assert {pick_drop(commons, catalogue.drop_rates, rng).rarity for _ in range(200)} == {Rarity.common}
assert pick_drop([], catalogue.drop_rates, rng) is None
# Within a rarity every item is equally likely.
legendary = [p for p in catalogue.plants if p.rarity is Rarity.legendary]
spread = Counter(pick_drop(legendary, catalogue.drop_rates, rng).id for _ in range(2_000))
assert all(abs(n / 2_000 - 1 / len(legendary)) < 0.05 for n in spread.values()), spread

# The streak rules, from the table the device is checked against too.
streak = json.loads((settings.data_dir / "streak-fixtures.json").read_text(encoding="utf-8"))
rules = streak["rules"]
assert (
    rules["streak_days"], rules["streak_perfect"], rules["streak_half_sessions"],
    rules["streak_half_ratio"], rules["streak_min_questions"],
) == (
    settings.streak_days, settings.streak_perfect_sessions, settings.streak_half_sessions,
    settings.streak_half_ratio, settings.streak_min_questions,
), "streak-fixtures.json was written for different settings"
for case in streak["practices"]:
    kind = classify_practice(
        case["score"], case["max_score"],
        min_questions=rules["streak_min_questions"], half_ratio=rules["streak_half_ratio"],
    )
    assert (kind is not None) == case["counts"], case
    if kind is not None:
        assert kind == (case["perfect"], case["qualifying"]), (case, kind)
for case in streak["days"]:
    assert service.day_complete(case["perfect"], case["qualifying"]) == case["complete"], case
for case in streak["chests"]:
    days = [datetime.fromisoformat(day).date() for day in case["days"]]
    assert chests_from_days(days, rules["streak_days"]) == case["chests"], case
for case in streak["practice_chests"]:
    earns = earns_practice_chest(
        case["score"], case["max_score"], min_questions=rules["streak_min_questions"], min_ratio=case["min_ratio"]
    )
    assert earns == case["earns"], case
print(
    f"  shared streak fixtures: {len(streak['practices'])} practices, {len(streak['days'])} days, "
    f"{len(streak['chests'])} chest cases, {len(streak['practice_chests'])} practice chest cases agree"
)
# Adding a day never takes a chest away, whatever order the days arrive in.
pool = [datetime(2026, 10, 1).date() + timedelta(days=i) for i in range(40) if i % 9 != 4]
shuffled = random.Random(7).sample(pool, len(pool))
earned = [chests_from_days(shuffled[: n + 1], 7) for n in range(len(shuffled))]
assert earned == sorted(earned), "chests earned must never go down as days are added"
assert earned[-1] == chests_from_days(pool, 7)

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
    assert {m["key"] for m in modes} == {"tango_to_imi", "tango_to_reading", "imi_to_tango", "imi_to_reading"}

    # The seeded demo account must work — it is what the login screen advertises.
    login = client.post("/api/v1/auth/login", json={"username": "demo", "password": "demo1234"})
    assert login.status_code == 200, login.text

    # Everything below runs as a throwaway account. The garden assertions depend
    # on the starting bamboo balance, and sharing `demo` made them fail once its
    # balance had been spent down by earlier runs.
    account = f"smoke_{uuid.uuid4().hex[:8]}"
    registered = client.post(
        "/api/v1/auth/register", json={"username": account, "password": "password123"}
    )
    assert registered.status_code == 201, registered.text
    auth = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    print(f"running as a fresh account: {account}")

    assert client.get("/api/v1/auth/me", headers=auth).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code
        == 401
    )

    # -- profile ------------------------------------------------------------
    print()
    print("--- profile ---")
    renamed = client.patch(
        "/api/v1/auth/me", json={"display_name": "  Renamed  Learner  "}, headers=auth
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["display_name"] == "Renamed Learner", "whitespace is collapsed"
    assert renamed.json()["username"] == account, "the username is not editable"
    assert client.get("/api/v1/auth/me", headers=auth).json()["display_name"] == "Renamed Learner"
    print(f"display name -> {renamed.json()['display_name']!r} (username unchanged)")

    for bad, why in [({"display_name": ""}, "empty"), ({"display_name": "   "}, "blank")]:
        code = client.patch("/api/v1/auth/me", json=bad, headers=auth).status_code
        assert code in (400, 422), (why, code)
    assert client.patch("/api/v1/auth/me", json={"display_name": "x"}).status_code == 401

    # Changing the password requires proving you know the current one.
    for body, why in [
        ({"current_password": "wrong-one", "new_password": "newpassword123"}, "wrong current"),
        ({"current_password": "password123", "new_password": "short"}, "too short"),
        ({"current_password": "password123", "new_password": "password123"}, "unchanged"),
    ]:
        response = client.post("/api/v1/auth/password", json=body, headers=auth)
        assert response.status_code in (400, 422), (why, response.status_code, response.text)
        print(f"rejected ({why})")

    changed = client.post(
        "/api/v1/auth/password",
        json={"current_password": "password123", "new_password": "a-better-password"},
        headers=auth,
    )
    assert changed.status_code == 200, changed.text
    assert len(changed.json()["access_token"].split(".")) == 3, "a fresh token comes back"
    assert (
        client.post(
            "/api/v1/auth/login", json={"username": account, "password": "password123"}
        ).status_code
        == 401
    ), "the old password must stop working"
    assert (
        client.post(
            "/api/v1/auth/login", json={"username": account, "password": "a-better-password"}
        ).status_code
        == 200
    )
    print("password changed; old one rejected, new one accepted")

    # The token issued before the change still works — these are stateless JWTs
    # with no revocation list, which is a documented limitation.
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 200
    auth = {"Authorization": f"Bearer {changed.json()['access_token']}"}

    # -- import / export ----------------------------------------------------
    print("\n--- import / export ---")
    exported = client.get(f"/api/v1/decks/{DECK}/export")
    assert exported.status_code == 200, exported.text
    document = exported.json()
    print(f"exported {len(document)} kanji entries, {sum(len(e['vocab']) for e in document)} words")

    # The export must be re-importable and produce identical rows: same kanji,
    # same words, same markup, in the same order as the deck itself.
    reparsed = parse_deck_document(document, slug="roundtrip")
    assert len(reparsed.entries) == len(document)
    source = client.get(f"/api/v1/decks/{DECK}").json()
    assert [e["kanji"] for e in document] == [e["kanji"] for e in source["entries"]]
    assert [v["tango"] for e in document for v in e["vocab"]] == [
        v["tango_raw"] for e in source["entries"] for v in e["vocab"]
    ]
    assert [item.tango_raw for entry in reparsed.entries for item in entry.vocab] == [
        v["tango"] for e in document for v in e["vocab"]
    ]
    print("export matches the deck exactly (lossless round trip)")

    # Whatever the library holds (JSON decks, KanjiBase courses, or both), an
    # import of one's own must leave it exactly as it was.
    library_before = {d["id"] for d in client.get("/api/v1/decks").json()["decks"]}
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
    assert public == library_before and DECK in public, f"the library must be untouched, got {public}"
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

    # A CSV sheet is read by the server, then imported like any JSON document.
    sheet = io.StringIO()
    csv.writer(sheet, delimiter=";").writerows(SHEET)
    read = client.post("/api/v1/decks/import/csv", json={"text": sheet.getvalue()}, headers=auth)
    assert read.status_code == 200, read.text
    sheet_deck = read.json()
    assert (sheet_deck["kanji_count"], sheet_deck["word_count"], sheet_deck["issue_count"]) == (
        from_csv.kanji_count,
        from_csv.word_count,
        0,
    ), sheet_deck
    from_sheet = client.post(
        "/api/v1/decks/import",
        json={"slug": "smoke-csv", "title": "From a sheet", "entries": sheet_deck["entries"]},
        headers=auth,
    )
    assert from_sheet.status_code == 201, from_sheet.text
    assert from_sheet.json()["imported_vocab"] == sheet_deck["word_count"], from_sheet.json()
    print(f"imported a CSV sheet: {sheet_deck['kanji_count']} kanji, {sheet_deck['word_count']} words")
    assert client.post("/api/v1/decks/import/csv", json={"text": "kanji;一"}).status_code == 401
    assert (
        client.post("/api/v1/decks/import/csv", json={"text": "  "}, headers=auth).status_code == 400
    )
    assert (
        client.delete(f"/api/v1/decks/{from_sheet.json()['deck']['id']}", headers=auth).status_code
        == 204
    )

    # Words with no kanji, in a deck of one's own: an empty "kanji" is the
    # kana section, which is not counted as a kanji and exports as it came.
    kana_deck = client.post(
        "/api/v1/decks/import",
        json={
            "slug": "smoke-kana",
            "title": "Kana words",
            "entries": [
                *document[:2],
                {"kanji": "", "vocab": [{"tango": "ちょっと", "imi": "trochu"}, {"tango": "テレビ", "imi": "televize"}]},
            ],
        },
        headers=auth,
    )
    assert kana_deck.status_code == 201, kana_deck.text
    assert kana_deck.json()["imported_kanji"] == 2, kana_deck.json()
    kana_id = kana_deck.json()["deck"]["id"]
    listed = {d["id"]: d for d in client.get("/api/v1/decks", headers=auth).json()["decks"]}
    assert listed[kana_id]["kanji_count"] == 2, listed[kana_id]
    detail = client.get(f"/api/v1/decks/{kana_id}", headers=auth).json()
    groups = [entry for entry in detail["entries"] if entry["kana"]]
    assert [v["surface"] for v in groups[0]["vocab"]] == ["ちょっと", "テレビ"], groups
    exported = client.get(f"/api/v1/decks/{kana_id}/export", headers=auth).json()
    assert exported[-1]["kanji"] == "", exported[-1]
    reimported = client.post(
        "/api/v1/decks/import",
        json={"slug": "smoke-kana-again", "title": "Again", "entries": exported},
        headers=auth,
    )
    assert reimported.status_code == 201 and reimported.json()["imported_vocab"] == len(
        detail["entries"][0]["vocab"]
    ) + len(detail["entries"][1]["vocab"]) + 2, reimported.text
    practised = client.post(
        "/api/v1/quiz/sessions",
        json={"deck_id": kana_id, "mode": "imi_to_reading", "question_count": 50},
        headers=auth,
    )
    assert practised.status_code == 201, practised.text
    print(f"a deck with kana words: {listed[kana_id]['kanji_count']} kanji + a kana section; exported and re-imported")
    misfiled = client.post(
        "/api/v1/decks/import",
        json={"slug": "smoke-misfiled", "entries": [{"kanji": "", "vocab": [{"tango": "学<がく>生<せい>", "imi": "student"}]}]},
        headers=auth,
    )
    assert misfiled.status_code == 400, misfiled.text
    sheet_kana = client.post(
        "/api/v1/decks/import/csv",
        json={"text": "kanji;一;tango;一<いち>;imi;jedna\ntango;ちょっと;imi;trochu\ntango;学<がく>生<せい>;imi;student\n"},
        headers=auth,
    ).json()
    assert sheet_kana["kanji_count"] == 1 and sheet_kana["word_count"] == 2, sheet_kana
    assert sheet_kana["entries"][-1]["kanji"] == "" and sheet_kana["kana_word_count"] == 1, sheet_kana
    assert [issue["row"] for issue in sheet_kana["issues"]] == [3], sheet_kana["issues"]
    print("a sheet's word rows without a kanji join the kana words; a word with kanji there is refused")
    anchored = client.post(
        "/api/v1/decks/import/csv",
        json={"text": "kanji;味;tango;味<あじ>;imi;chuť\nanchor;味;tango;あじわう;imi;vychutnat\n"
                      "kanji;味;anchor;味;tango;あ;imi;x\n"},
        headers=auth,
    ).json()
    assert [(e["kanji"], [v["tango"] for v in e["vocab"]]) for e in anchored["entries"]] == [
        ("味", ["味<あじ>", "あじわう"])
    ], anchored["entries"]
    assert [issue["row"] for issue in anchored["issues"]] == [3], anchored["issues"]
    named = client.post(
        "/api/v1/decks/import",
        json={"slug": "named", "entries": [{"kanji": "かな", "vocab": [{"tango": "ちょっと", "imi": "trochu"}]}]},
        headers=auth,
    )
    assert named.status_code == 201 and named.json()["imported_kanji"] == 0, named.text
    assert client.delete(f"/api/v1/decks/{named.json()['deck']['id']}", headers=auth).status_code == 204
    print("an 'anchor' row files its word under that kanji; KanjiBase's かな block imports as the kana section")
    for deck_id in (kana_id, reimported.json()["deck"]["id"]):
        assert client.delete(f"/api/v1/decks/{deck_id}", headers=auth).status_code == 204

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
    # The first answer of a session: a point if right, the first penalty if
    # wrong — which, with nothing earned yet, takes nothing from the wallet.
    expected = settings.bamboo_per_point if answer["score"] >= 1 else -settings.miss_penalty
    assert answer["bamboo_awarded"] == expected, answer
    assert after == before + max(0, expected) and answer["bamboo_balance"] == after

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

    # Meaning -> word: the prompt is only the meaning; the word is the answer.
    words = client.post(
        "/api/v1/quiz/sessions",
        json={"deck_id": DECK, "mode": "imi_to_tango", "question_count": 2, "choice_count": 4},
        headers=auth,
    )
    assert words.status_code == 201, words.text
    question = words.json()["questions"][0]
    prompt = question["prompt"]
    assert prompt["meaning"] and prompt["surface"] == prompt["reading"] == "" and prompt["segments"] == []
    assert len(question["options"]) == 4 and all(o["segments"] for o in question["options"])
    marked = client.post(
        f"/api/v1/quiz/sessions/{words.json()['id']}/answers",
        json={"question_id": question["id"], "option_id": question["options"][0]["id"]},
        headers=auth,
    ).json()
    right = next(o["text"] for o in question["options"] if o["id"] == marked["correct_option_id"])
    options = [o["text"] for o in question["options"]]
    print(f"meaning -> word: '{prompt['meaning']}' is {right}; options {options}")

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

    # -- a deck's own kanji data ------------------------------------------
    # The shared kanji rows are KanjiBase's. An import used to overwrite their
    # readings, changing the library for everyone (kantantext/importfix.md).
    print("\n--- a deck's own kanji data ---")
    library = client.get(f"/api/v1/decks/{DECK}").json()
    k1, k2 = library["entries"][0], library["entries"][1]
    assert k1["kunyomi"] or k1["onyomi"], "the first library kanji should have readings"
    lone = "鬱"
    assert lone not in {e["kanji"] for e in library["entries"]}
    own = client.post(
        "/api/v1/decks/import",
        json={
            "slug": "own-readings",
            "title": "Own readings",
            "entries": [
                {"kanji": k1["kanji"], "kunyomi": "ちがう", "onyomi": "チガウ",
                 "vocab": [{"tango": k1["vocab"][0]["tango_raw"], "imi": "mine"}]},
                {"kanji": k2["kanji"], "vocab": [{"tango": k2["vocab"][0]["tango_raw"], "imi": "mine too"}]},
                {"kanji": lone, "onyomi": "ウツ", "vocab": [{"tango": "鬱<うつ>", "imi": "gloom"}]},
            ],
        },
        headers=auth,
    )
    assert own.status_code == 201, own.text
    own_id = own.json()["deck"]["id"]
    after = client.get(f"/api/v1/decks/{DECK}").json()
    assert (after["entries"][0]["kunyomi"], after["entries"][0]["onyomi"]) == (k1["kunyomi"], k1["onyomi"])
    assert (after["entries"][1]["kunyomi"], after["entries"][1]["onyomi"]) == (k2["kunyomi"], k2["onyomi"])
    print(f"the library's {k1['kanji']} and {k2['kanji']} kept their readings")
    mine = {e["kanji"]: e for e in client.get(f"/api/v1/decks/{own_id}", headers=auth).json()["entries"]}
    assert (mine[k1["kanji"]]["kunyomi"], mine[k1["kanji"]]["onyomi"]) == (["ちがう"], ["チガウ"])
    assert (mine[k2["kanji"]]["kunyomi"], mine[k2["kanji"]]["onyomi"]) == (k2["kunyomi"], k2["onyomi"])
    assert mine[k2["kanji"]]["meanings"] == k2["meanings"]
    assert mine[lone]["onyomi"] == ["ウツ"]
    print(f"the import shows its own {k1['kanji']}, and the library's {k2['kanji']} where it gave none")
    exported = client.get(f"/api/v1/decks/{own_id}/export", headers=auth).json()
    again = client.post(
        "/api/v1/decks/import", json={"slug": "again", "entries": exported}, headers=auth
    ).json()["deck"]["id"]
    assert [
        (e["kanji"], e["kunyomi"], e["onyomi"], [v["tango_raw"] for v in e["vocab"]])
        for e in client.get(f"/api/v1/decks/{again}", headers=auth).json()["entries"]
    ] == [(e["kanji"], e["kunyomi"], e["onyomi"], [v["tango_raw"] for v in e["vocab"]]) for e in mine.values()]
    assert client.delete(f"/api/v1/decks/{again}", headers=auth).status_code == 204
    print("its export imports back to the same deck")
    lone_reading = next(
        t for t in client.post("/api/v1/analyze", json={"text": lone}).json()["tokens"] if t["surface"] == lone
    )
    assert not lone_reading["reading"], lone_reading
    print(f"the Reader does not know {lone}: only a personal deck has it")

    # -- custom decks from several sources ----------------------------------
    print("\n--- custom decks from several sources ---")
    both = client.post(
        "/api/v1/decks/custom",
        json={
            "title": "Both",
            "sources": [
                {"deck_id": DECK, "kanji": [k1["kanji"]]},
                {"deck_id": own_id, "kanji": [k1["kanji"], lone]},
            ],
        },
        headers=auth,
    )
    assert both.status_code == 201, both.text
    both_id = both.json()["deck"]["id"]
    merged = client.get(f"/api/v1/decks/{both_id}", headers=auth).json()
    assert [e["kanji"] for e in merged["entries"]] == [k1["kanji"], lone], merged["entries"]
    first = merged["entries"][0]
    assert (first["kunyomi"], first["onyomi"]) == (k1["kunyomi"], k1["onyomi"]), "the first source's readings"
    assert {v["deck_id"] for v in first["vocab"]} == {DECK, own_id}
    assert len(first["vocab"]) == len(k1["vocab"]) + 1
    assert merged["source_deck_ids"] == [DECK, own_id] and merged["source_deck_id"] == DECK
    listed = next(d for d in client.get("/api/v1/decks", headers=auth).json()["decks"] if d["id"] == both_id)
    assert (listed["kanji_count"], listed["vocab_count"]) == (2, len(k1["vocab"]) + 2), listed
    print(f"{k1['kanji']} from both sources is one entry of {len(first['vocab'])} words; counts agree")
    reopened = client.get(f"/api/v1/decks/custom/{both_id}", headers=auth).json()
    assert [(s["deck_id"], s["kanji"]) for s in reopened["sources"]] == [
        (DECK, [k1["kanji"]]),
        (own_id, [k1["kanji"], lone]),
    ], reopened["sources"]
    # An older client's edit applies to the first source and keeps the others.
    legacy = client.patch(
        f"/api/v1/decks/custom/{both_id}", json={"kanji": [k2["kanji"]]}, headers=auth
    ).json()
    assert [(s["deck_id"], s["kanji"]) for s in legacy["sources"]] == [
        (DECK, [k2["kanji"]]),
        (own_id, [k1["kanji"], lone]),
    ], legacy["sources"]
    for payload, why in [
        ({"title": "x", "sources": [{"deck_id": both_id, "kanji": [k1["kanji"]]}]}, "a custom deck as a source"),
        ({"title": "x", "sources": [{"deck_id": DECK, "kanji": [k1["kanji"]]}] * 2}, "the same source twice"),
        ({"title": "x", "sources": []}, "no source"),
        ({"title": "x", "sources": [{"deck_id": own_id, "kanji": [k2["kanji"] + "x"]}]}, "a kanji not there"),
    ]:
        refused = client.post("/api/v1/decks/custom", json=payload, headers=auth)
        assert refused.status_code == 400, (why, refused.text)
        print(f"refused ({why}): {refused.json()['detail']}")
    assert client.delete(f"/api/v1/decks/{own_id}", headers=auth).status_code == 204
    left = client.get(f"/api/v1/decks/{both_id}", headers=auth).json()
    assert left["source_deck_ids"] == [DECK] and [e["kanji"] for e in left["entries"]] == [k2["kanji"]]
    print("deleting one source keeps the deck with the other")
    assert client.delete(f"/api/v1/decks/{both_id}", headers=auth).status_code == 204

    # -- import, matched against KanjiBase ---------------------------------
    print("\n--- an import matched against KanjiBase ---")
    library = client.get(f"/api/v1/decks/{DECK}").json()
    k1, k2 = library["entries"][0], library["entries"][1]
    assert len(k1["vocab"]) >= 2 and len(k2["vocab"]) >= 2
    document = [
        {"kanji": k1["kanji"], "kunyomi": "ちがう", "onyomi": "チガウ", "imi": "my meaning",
         "vocab": [{"tango": k1["vocab"][0]["tango_raw"], "imi": "mine"}]},
        {"kanji": k2["kanji"], "vocab": [{"tango": k2["vocab"][0]["tango_raw"], "imi": "mine"}]},
        {"kanji": "鬱", "vocab": [{"tango": "鬱<うつ>", "imi": "gloom"}]},
        {"kanji": "", "vocab": [{"tango": "ちょっと", "imi": "a little"}]},
    ]
    preview = client.post(
        "/api/v1/decks/import/preview", json={"format": "json", "entries": document}, headers=auth
    )
    assert preview.status_code == 200, preview.text
    preview = preview.json()
    assert (preview["kanji_count"], preview["kana_word_count"]) == (3, 1), preview
    matched = {m["kanji"]: m for m in preview["matches"]}
    assert set(matched) == {k1["kanji"], k2["kanji"]}, "鬱 is not in the library; the kana words are no kanji"
    first, second = matched[k1["kanji"]], matched[k2["kanji"]]
    assert first["readings_differ"] and first["meaning_differs"] and first["file"]["meaning"] == "my meaning"
    assert first["library"]["onyomi"] == k1["onyomi"] and first["courses"]
    assert {w["surface"] for w in first["extra_words"]} == {v["surface"] for v in k1["vocab"][1:]}
    assert not second["readings_differ"] and not second["meaning_differs"], "the file gives none for it"
    assert len(second["extra_words"]) == len(k2["vocab"]) - 1
    print(
        f"preview: {k1['kanji']} differs (readings, meaning, {len(first['extra_words'])} more words); "
        f"{k2['kanji']} only lacks {len(second['extra_words'])} words; 鬱 is not in the library"
    )
    # The document to edit on the page, in one clean shape.
    clean = preview["document"]
    assert clean[0] == {
        "kanji": k1["kanji"], "onyomi": ["チガウ"], "kunyomi": ["ちがう"], "imi": "my meaning",
        "vocab": [{"tango": k1["vocab"][0]["tango_raw"], "imi": "mine", "labels": []}],
    }, clean[0]
    assert clean[1]["onyomi"] == [] and clean[1]["imi"] == "" and clean[-1]["kanji"] == ""
    assert preview["language"] == "cs" and preview["unchanged_count"] == 0
    # A kanji just like the library's is listed too, with what KanjiBase has.
    k3 = library["entries"][2]
    same = client.post(
        "/api/v1/decks/import/preview",
        json={"format": "json", "entries": [{
            "kanji": k3["kanji"], "kunyomi": k3["kunyomi"], "onyomi": k3["onyomi"],
            "vocab": [{"tango": v["tango_raw"], "imi": v["imi"]} for v in k3["vocab"]],
        }]},
        headers=auth,
    ).json()
    assert [m["kanji"] for m in same["matches"]] == [k3["kanji"]] and same["unchanged_count"] == 1
    assert same["matches"][0]["library"]["meanings"] and not same["matches"][0]["readings_differ"]
    print(f"{k3['kanji']}, the same as the library's, is listed with KanjiBase's data too")
    assert client.post(
        "/api/v1/decks/import/preview", json={"format": "json", "entries": [{"no": "kanji"}]}, headers=auth
    ).status_code == 400
    sheet = client.post(
        "/api/v1/decks/import/preview",
        json={"format": "csv", "text": f"kanji;{k1['kanji']};imi;from a sheet\nkanji;{k1['kanji']};tango;{k1['vocab'][0]['tango_raw']};imi;x\n"},
        headers=auth,
    ).json()
    assert sheet["matches"][0]["file"]["meaning"] == "from a sheet", sheet["matches"]

    one_extra = first["extra_words"][0]["kb_entity_id"]
    taken = client.post(
        "/api/v1/decks/import",
        json={
            "slug": "with-kanjibase",
            "entries": document,
            "kanjibase": [
                {"kanji": k1["kanji"], "readings": True, "words": [one_extra, "not-a-real-id"]},
                {"kanji": k2["kanji"], "meaning": True, "words": True},
                # Nothing to take for a kanji the library does not have.
                {"kanji": "鬱", "readings": True, "words": True},
            ],
        },
        headers=auth,
    )
    assert taken.status_code == 201, taken.text
    taken_id = taken.json()["deck"]["id"]
    deck = {e["kanji"]: e for e in client.get(f"/api/v1/decks/{taken_id}", headers=auth).json()["entries"]}
    one = deck[k1["kanji"]]
    assert (one["kunyomi"], one["onyomi"]) == (k1["kunyomi"], k1["onyomi"]), "KanjiBase's readings"
    assert one["meanings"] == {"cs": "my meaning"}, "and the file's own meaning, kept"
    assert [v["surface"] for v in one["vocab"]] == [k1["vocab"][0]["surface"], first["extra_words"][0]["surface"]]
    copied = one["vocab"][1]
    assert copied["meanings"] == next(v for v in k1["vocab"] if v["surface"] == copied["surface"])["meanings"]
    assert len(deck[k2["kanji"]]["vocab"]) == len(k2["vocab"]), "every missing word of the second"
    assert [v["surface"] for v in deck["鬱"]["vocab"]] == ["鬱"] and deck["鬱"]["kunyomi"] == []
    after = client.get(f"/api/v1/decks/{DECK}").json()["entries"][0]
    assert (after["kunyomi"], after["onyomi"]) == (k1["kunyomi"], k1["onyomi"]), "the library is untouched"
    print("imported taking KanjiBase's readings and some words; the file's meaning kept; nothing forged taken")
    # Keeping the file's data is the default.
    kept = client.post(
        "/api/v1/decks/import", json={"slug": "kept", "entries": document}, headers=auth
    ).json()["deck"]["id"]
    mine = {e["kanji"]: e for e in client.get(f"/api/v1/decks/{kept}", headers=auth).json()["entries"]}
    assert (mine[k1["kanji"]]["kunyomi"], len(mine[k1["kanji"]]["vocab"])) == (["ちがう"], 1)
    print("without choices, the file's data is kept as it is")
    for deck_id in (taken_id, kept):
        assert client.delete(f"/api/v1/decks/{deck_id}", headers=auth).status_code == 204

    # -- tags --------------------------------------------------------------
    print("\n--- word tags ---")
    tagged = client.post(
        "/api/v1/decks/import",
        json={
            "slug": "tagged",
            "title": "Tagged",
            "entries": [
                {"kanji": k1["kanji"], "vocab": [
                    {"tango": k1["vocab"][0]["tango_raw"], "imi": "one", "labels": ["meishi", " food ", "meishi"]},
                    {"tango": k1["vocab"][1]["tango_raw"], "imi": "two", "tags": "godan, verbs"},
                ]},
                {"kanji": "", "vocab": [{"tango": "ちょっと", "imi": "a little"}]},
            ],
        },
        headers=auth,
    )
    assert tagged.status_code == 201, tagged.text
    tagged_id = tagged.json()["deck"]["id"]
    words = [v for e in client.get(f"/api/v1/decks/{tagged_id}", headers=auth).json()["entries"] for v in e["vocab"]]
    assert [w["labels"] for w in words] == [["meishi", "food"], ["godan", "verbs"], []], [w["labels"] for w in words]
    exported = client.get(f"/api/v1/decks/{tagged_id}/export", headers=auth).json()
    assert exported[0]["vocab"][0]["labels"] == ["meishi", "food"] and "labels" not in exported[1]["vocab"][0]
    sheet = client.post(
        "/api/v1/decks/import/preview",
        json={"format": "csv", "text": f"kanji;{k1['kanji']};tango;{k1['vocab'][0]['tango_raw']};imi;x;raberu;godan;raberu;meishi;tag;a, b\n"},
        headers=auth,
    ).json()
    assert sheet["entries"][0]["vocab"][0]["labels"] == ["godan", "meishi", "a", "b"], sheet["entries"]
    assert sheet["document"][0]["vocab"][0]["labels"] == ["godan", "meishi", "a", "b"]
    print("tags read from JSON (labels or tags) and CSV (raberu, tag), kept, exported")

    # -- the deck editor ------------------------------------------------------
    print("\n--- the deck editor ---")
    opened = client.get(f"/api/v1/decks/{tagged_id}/editor", headers=auth)
    assert opened.status_code == 200, opened.text
    opened = opened.json()
    doc = opened["document"]
    assert [e["kanji"] for e in doc] == [k1["kanji"], ""], doc
    assert doc[0]["kanjibase_readings"] and doc[0]["kanjibase_meaning"], "the import gave none of its own"
    assert all(w["id"] for e in doc for w in e["vocab"])
    assert opened["matches"][0]["kanji"] == k1["kanji"], "matched against the library, as an import is"
    kept_id, dropped_id = doc[0]["vocab"][0]["id"], doc[0]["vocab"][1]["id"]
    kana_id = doc[1]["vocab"][0]["id"]
    # A custom deck built on the word that stays.
    built = client.post(
        "/api/v1/decks/custom",
        json={"title": "On tagged", "sources": [{"deck_id": tagged_id, "kanji": [], "vocab_ids": [kept_id]}]},
        headers=auth,
    )
    assert built.status_code == 201, built.text
    built_id = built.json()["deck"]["id"]

    edited = [
        {
            "kanji": k1["kanji"], "onyomi": ["ジブン"], "kunyomi": [], "imi": "own meaning",
            "vocab": [
                {"id": kept_id, "tango": doc[0]["vocab"][0]["tango"], "imi": "one, edited", "labels": ["food"]},
                {"tango": "新<あたら>しい", "imi": "new", "labels": ["i"]},
            ],
        },
        {"kanji": "鬱", "vocab": [{"tango": "鬱<うつ>", "imi": "gloom"}]},
        {"kanji": "", "vocab": [{"id": kana_id, "tango": "ちょっと", "imi": "a little bit"}, {"tango": "とても", "imi": "very"}]},
    ]
    saved = client.put(
        f"/api/v1/decks/{tagged_id}/content",
        json={"title": "Tagged, edited", "entries": edited, "kanjibase": [{"kanji": k1["kanji"], "meaning": True}]},
        headers=auth,
    )
    assert saved.status_code == 200, saved.text
    saved = saved.json()
    assert (saved["added"], saved["removed"]) == (3, 1) and saved["deck"]["title"] == "Tagged, edited", saved
    after = client.get(f"/api/v1/decks/{tagged_id}", headers=auth).json()
    by_kanji = {e["kanji"]: e for e in after["entries"]}
    one = by_kanji[k1["kanji"]]
    assert one["onyomi"] == ["ジブン"], "own readings typed in"
    assert one["meanings"] == library["entries"][0]["meanings"], "KanjiBase's meaning chosen: followed"
    assert [(v["id"], v["imi"], v["labels"]) for v in one["vocab"]][0] == (kept_id, "one, edited", ["food"])
    assert all(v["id"] != dropped_id for e in after["entries"] for v in e["vocab"]), "the left-out word is gone"
    assert [v["surface"] for v in by_kanji["鬱"]["vocab"]] == ["鬱"] and after["entries"][-1]["kana"]
    assert [(v["id"], v["imi"]) for v in by_kanji[""]["vocab"]][0] == (kana_id, "a little bit")
    custom = client.get(f"/api/v1/decks/{built_id}", headers=auth).json()
    assert [v["id"] for e in custom["entries"] for v in e["vocab"]] == [kept_id], "the custom deck kept its word"
    assert [v["imi"] for e in custom["entries"] for v in e["vocab"]] == ["one, edited"]
    reopened = client.get(f"/api/v1/decks/{tagged_id}/editor", headers=auth).json()["document"]
    assert reopened[0]["kanjibase_meaning"] and not reopened[0]["kanjibase_readings"]
    print("edited in place: ids kept, a word added and one removed, a kanji and a kana word added, "
          "own readings, KanjiBase's meaning; the custom deck on it still works")

    for refused_id, why in [(DECK, "a course"), (built_id, "a custom deck")]:
        assert client.get(f"/api/v1/decks/{refused_id}/editor", headers=auth).status_code == 404, why
    assert client.put(
        f"/api/v1/decks/{tagged_id}/content", json={"entries": [{"kanji": "", "vocab": []}]}, headers=auth
    ).status_code == 400, "a deck with no words is refused"
    assert client.put(
        f"/api/v1/decks/{tagged_id}/content",
        json={"entries": [{"kanji": "", "vocab": [{"tango": "学生<がくせい>", "imi": "x"}]}]},
        headers=auth,
    ).status_code == 400, "a word with kanji among the words without"
    stranger = client.post(
        "/api/v1/auth/register", json={"username": f"stranger_{uuid.uuid4().hex[:8]}", "password": "password123"}
    ).json()
    stranger_auth = {"Authorization": f"Bearer {stranger['access_token']}"}
    assert client.get(f"/api/v1/decks/{tagged_id}/editor", headers=stranger_auth).status_code == 404
    assert client.put(
        f"/api/v1/decks/{tagged_id}/content", json={"entries": edited}, headers=stranger_auth
    ).status_code == 400
    client.request("DELETE", "/api/v1/auth/me", json={"password": "password123"}, headers=stranger_auth)
    print("refused: a course, a custom deck, an empty deck, a misfiled kana word, someone else's deck")
    for deck_id in (built_id, tagged_id):
        assert client.delete(f"/api/v1/decks/{deck_id}", headers=auth).status_code == 204

    # -- lessons, and meanings in two languages --------------------------------
    print("\n--- lessons and two languages ---")
    k2 = library["entries"][1]
    lessoned = client.post(
        "/api/v1/decks/import",
        json={
            "slug": "lessoned",
            "title": "Lessoned",
            "entries": [
                {"kanji": k1["kanji"], "lesson": " Lekce  1 ", "meanings": {"cs": "jedna", "en": "one"}, "vocab": [
                    {"tango": k1["vocab"][0]["tango_raw"], "imi": "slovo", "meanings": {"cs": "slovo", "en": "word"}},
                ]},
                {"kanji": k2["kanji"], "lesson": 2, "vocab": [{"tango": k2["vocab"][0]["tango_raw"], "imi": "druhé"}]},
                {"kanji": "", "vocab": [
                    {"tango": "ちょっと", "imi": "trochu", "lesson": "Lekce 1"},
                    {"tango": "とても", "imi": "velmi", "lesson": "2"},
                    {"tango": "もう", "meanings": {"en": "already"}},
                ]},
            ],
        },
        headers=auth,
    )
    assert lessoned.status_code == 201, lessoned.text
    lessoned_id = lessoned.json()["deck"]["id"]
    detail = client.get(f"/api/v1/decks/{lessoned_id}", headers=auth).json()
    assert [lesson["name"] for lesson in detail["lessons"]] == ["Lekce 1", "2"], detail["lessons"]
    key1, key2 = (lesson["key"] for lesson in detail["lessons"])
    assert detail["lessons"][0]["kanji"] == [k1["kanji"]] and detail["lesson_count"] == 2
    by_kanji = {entry["kanji"]: entry for entry in detail["entries"]}
    assert (by_kanji[k1["kanji"]]["lesson"], by_kanji[k2["kanji"]]["lesson"], by_kanji[""]["lesson"]) == (key1, key2, None)
    assert [v["lesson"] for v in by_kanji[""]["vocab"]] == [key1, key2, None], "words without kanji, one by one"
    assert by_kanji[k1["kanji"]]["vocab"][0]["meanings"] == {"cs": "slovo", "en": "word"}
    assert by_kanji[""]["vocab"][2]["imi"] == "already", "a word with an English meaning only"
    listed = {d["id"]: d for d in client.get("/api/v1/decks", headers=auth).json()["decks"]}
    assert listed[lessoned_id]["lesson_count"] == 2, "the list counts a personal deck's lessons too"
    exported = client.get(f"/api/v1/decks/{lessoned_id}/export", headers=auth).json()
    assert [entry.get("lesson") for entry in exported] == ["Lekce 1", "2", None], exported
    assert [v.get("lesson") for v in exported[2]["vocab"]] == ["Lekce 1", "2", None]
    assert exported[0]["vocab"][0]["meanings"] == {"cs": "slovo", "en": "word"}
    again = client.post(
        "/api/v1/decks/import", json={"slug": "again", "title": "Again", "entries": exported}, headers=auth
    ).json()["deck"]["id"]
    again_detail = client.get(f"/api/v1/decks/{again}", headers=auth).json()
    assert [lesson["name"] for lesson in again_detail["lessons"]] == ["Lekce 1", "2"]
    assert [v["lesson"] is not None for v in again_detail["entries"][-1]["vocab"]] == [True, True, False]
    assert client.delete(f"/api/v1/decks/{again}", headers=auth).status_code == 204
    print("lessons from a file (kanji, and words without kanji one by one), counted, exported by name and "
          "imported back; a word's meanings in both languages")

    # The deck editor: rename a lesson (its key stays), drop one, add one.
    opened = client.get(f"/api/v1/decks/{lessoned_id}/editor", headers=auth).json()
    assert opened["lessons"] == [{"key": key1, "name": "Lekce 1"}, {"key": key2, "name": "2"}]
    doc = opened["document"]
    assert [entry.get("lesson") for entry in doc] == [key1, key2, None]
    assert [v.get("lesson") for v in doc[2]["vocab"]] == [key1, key2, None]
    assert doc[0]["vocab"][0]["meanings"] == {"cs": "slovo", "en": "word"}
    doc[1]["lesson"] = "new-1"
    doc[1]["vocab"][0]["meanings"] = {"cs": "druhé", "en": "second"}
    doc[2]["vocab"][1]["lesson"] = "new-1"
    doc[0]["vocab"][0].pop("meanings")
    lessons = [{"key": key1, "name": "První"}, {"key": "new-1", "name": "Třetí"}]
    saved = client.put(
        f"/api/v1/decks/{lessoned_id}/content", json={"entries": doc, "lessons": lessons}, headers=auth
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["kanji"] == 1, saved.json()
    detail = client.get(f"/api/v1/decks/{lessoned_id}", headers=auth).json()
    assert [lesson["name"] for lesson in detail["lessons"]] == ["První", "Třetí"]
    assert detail["lessons"][0]["key"] == key1, "a renamed lesson keeps its key (homework stores it)"
    key3 = detail["lessons"][1]["key"]
    assert key3 not in (key2, "new-1"), "a new lesson gets a key of its own"
    by_kanji = {entry["kanji"]: entry for entry in detail["entries"]}
    assert by_kanji[k2["kanji"]]["lesson"] == key3
    assert [v["lesson"] for v in by_kanji[""]["vocab"]] == [key1, key3, None]
    assert by_kanji[k2["kanji"]]["vocab"][0]["meanings"] == {"cs": "druhé", "en": "second"}
    assert by_kanji[k1["kanji"]]["vocab"][0]["meanings"] == {}, "an English meaning cleared"
    doc[0]["lesson"] = "nope"
    assert client.put(
        f"/api/v1/decks/{lessoned_id}/content", json={"entries": doc, "lessons": lessons}, headers=auth
    ).status_code == 400, "an entry naming a lesson the deck has not"
    print("editor: a lesson renamed (key kept), one dropped, one added; kanji and words moved; "
          "an English meaning added and one cleared")

    # Kanji typed into an editor, looked up in KanjiBase.
    looked = client.post(
        "/api/v1/decks/library/lookup",
        json={"kanji": [k1["kanji"], "鬱", "ニ"], "words": [k1["vocab"][0]["tango_raw"]]},
        headers=auth,
    )
    assert looked.status_code == 200, looked.text
    looked = looked.json()["matches"]
    assert [match["kanji"] for match in looked] == [k1["kanji"]], looked
    assert looked[0]["library"]["meanings"] and looked[0]["courses"]
    surfaces = [word["surface"] for word in looked[0]["extra_words"]]
    assert k1["vocab"][0]["surface"] not in surfaces and k1["vocab"][1]["surface"] in surfaces
    assert client.post("/api/v1/decks/library/lookup", json={"kanji": ["一"]}).status_code == 401
    print("a kanji typed in is looked up in KanjiBase; words the deck has are not offered again")

    # A deck built from it (and from the course), divided into lessons of its own.
    kana_words = [v["id"] for v in by_kanji[""]["vocab"]]
    built_lessons = [
        # 鬱 is not in the deck; k1 and the second word are listed twice (the first lesson keeps them).
        {"key": "new-1", "name": "  Week   one ", "kanji": [k1["kanji"], "鬱"], "vocab_ids": kana_words[:2]},
        {"key": "new-2", "name": "Week two", "kanji": [k2["kanji"], k1["kanji"]], "vocab_ids": [kana_words[1]]},
    ]
    built = client.post(
        "/api/v1/decks/custom",
        json={
            "title": "Built in lessons",
            "sources": [
                {"deck_id": lessoned_id, "kanji": [k1["kanji"], ""]},
                {"deck_id": DECK, "kanji": [k2["kanji"]]},
            ],
            "lessons": built_lessons,
        },
        headers=auth,
    )
    assert built.status_code == 201, built.text
    built_id = built.json()["deck"]["id"]
    stored = built.json()["lessons"]
    assert [lesson["name"] for lesson in stored] == ["Week one", "Week two"], stored
    bk1, bk2 = (lesson["key"] for lesson in stored)
    assert {bk1, bk2}.isdisjoint({"new-1", "new-2", key1, key3}), "the builder's keys are replaced by keys of its own"
    assert (stored[0]["kanji"], stored[1]["kanji"]) == ([k1["kanji"]], [k2["kanji"]]), stored
    assert (stored[0]["vocab_ids"], stored[1]["vocab_ids"]) == (sorted(kana_words[:2]), []), stored
    assert built.json()["deck"]["lesson_count"] == 2
    detail = client.get(f"/api/v1/decks/{built_id}", headers=auth).json()
    assert [(lesson["key"], lesson["kanji"]) for lesson in detail["lessons"]] == [(bk1, [k1["kanji"]]), (bk2, [k2["kanji"]])]
    built_by_kanji = {entry["kanji"]: entry for entry in detail["entries"]}
    assert (built_by_kanji[k1["kanji"]]["lesson"], built_by_kanji[k2["kanji"]]["lesson"], built_by_kanji[""]["lesson"]) == (bk1, bk2, None)
    assert [v["lesson"] for v in built_by_kanji[""]["vocab"]] == [bk1, bk1, None], "words without kanji, one by one"
    assert all(v["lesson"] is None for v in built_by_kanji[k2["kanji"]]["vocab"]), "a kanji's words follow the kanji"
    listed = {d["id"]: d for d in client.get("/api/v1/decks", headers=auth).json()["decks"]}
    assert listed[built_id]["lesson_count"] == 2, "the list counts a built deck's lessons"
    reopened = client.get(f"/api/v1/decks/custom/{built_id}", headers=auth).json()
    assert reopened["lessons"] == stored, "the builder reopens a deck with its lessons"

    # Renamed and one dropped: the key stays, the dropped lesson's kanji is in none.
    patched = client.patch(
        f"/api/v1/decks/custom/{built_id}",
        json={"lessons": [{"key": bk1, "name": "Week 1", "kanji": [k1["kanji"]], "vocab_ids": [kana_words[0]]}]},
        headers=auth,
    )
    assert patched.status_code == 200, patched.text
    assert [(lesson["key"], lesson["name"]) for lesson in patched.json()["lessons"]] == [(bk1, "Week 1")]
    detail = client.get(f"/api/v1/decks/{built_id}", headers=auth).json()
    built_by_kanji = {entry["kanji"]: entry for entry in detail["entries"]}
    assert (built_by_kanji[k1["kanji"]]["lesson"], built_by_kanji[k2["kanji"]]["lesson"]) == (bk1, None)
    assert [v["lesson"] for v in built_by_kanji[""]["vocab"]] == [bk1, None, None]
    renamed = client.patch(f"/api/v1/decks/custom/{built_id}", json={"title": "Built, renamed"}, headers=auth)
    assert renamed.status_code == 200 and renamed.json()["lessons"] == patched.json()["lessons"],         "a save without lessons keeps them"
    twice = [{"key": "a", "name": "A"}, {"key": "a", "name": "B"}]
    assert client.patch(
        f"/api/v1/decks/custom/{built_id}", json={"lessons": twice}, headers=auth
    ).status_code == 400, "a key listed twice"
    unnamed = [{"key": "a", "name": "  "}]
    assert client.patch(
        f"/api/v1/decks/custom/{built_id}", json={"lessons": unnamed}, headers=auth
    ).status_code == 400, "a lesson without a name"
    cleared = client.patch(f"/api/v1/decks/custom/{built_id}", json={"lessons": []}, headers=auth)
    assert cleared.status_code == 200 and cleared.json()["lessons"] == []
    detail = client.get(f"/api/v1/decks/{built_id}", headers=auth).json()
    assert detail["lessons"] == [] and detail["lesson_count"] == 0, "no lessons: the deck is in one piece again"
    assert client.delete(f"/api/v1/decks/{built_id}", headers=auth).status_code == 204
    print("a built deck in lessons of its own: keys made, kanji and words without kanji put in them (one lesson "
          "each, only what the deck has), reopened; renamed (key kept), one dropped, kept on a rename, cleared")
    on_it = client.post(
        "/api/v1/decks/custom",
        json={"title": "On lessoned", "sources": [{"deck_id": lessoned_id, "kanji": [k1["kanji"]]}]},
        headers=auth,
    ).json()["deck"]["id"]
    usage = client.get(f"/api/v1/decks/{lessoned_id}/usage", headers=auth).json()
    assert usage == {"classes": [], "custom_decks": [], "custom_decks_deleted": ["On lessoned"],
                     "others_custom_decks": 0, "others_custom_decks_deleted": 0,
                     "homework": [], "answers": 0}, usage
    assert client.get(f"/api/v1/decks/{on_it}/usage", headers=auth).json()["custom_decks"] == []
    assert client.get(f"/api/v1/decks/{DECK}/usage", headers=auth).status_code == 404, "not yours"
    assert client.delete(f"/api/v1/decks/{lessoned_id}", headers=auth).status_code == 204
    assert client.get(f"/api/v1/decks/{on_it}", headers=auth).status_code == 404,         "a deck built from it alone goes with it, as the usage said"
    print("usage before deleting names the decks built on it alone, which go with it")

    # -- garden -------------------------------------------------------------
    print("\n--- garden ---")
    assert client.get("/api/v1/garden").status_code == 401
    garden = client.get("/api/v1/garden", headers=auth).json()
    shop = client.get("/api/v1/garden/shop", headers=auth).json()["plants"]
    assert len(shop) > 5
    assert garden["ground"] in garden["grounds"]
    assert {p["category"] for p in shop} >= {"plants", "water", "decor", "animals"}
    print(f"shop: {len(shop)} items across {sorted({p['category'] for p in shop})}")

    # A fresh garden has never been neglected.
    assert garden["care"]["stage"] == "thriving", garden["care"]
    assert garden["care"]["health"] == 1.0 and garden["care"]["sessions_to_recover"] == 0

    cheapest, second = sorted(shop, key=lambda p: p["cost"])[:2]

    # A new account's bamboo does not buy even the cheapest item, so this one
    # is given exactly enough for the two it buys below, straight in the table.
    async def fund(bamboo: int) -> None:
        async with session_scope() as session:
            user_id = select(models.User.id).where(models.User.username == account).scalar_subquery()
            await session.execute(update(models.Garden).where(models.Garden.user_id == user_id).values(bamboo=bamboo))

    client.portal.call(fund, cheapest["cost"] + second["cost"])
    garden = client.get("/api/v1/garden", headers=auth).json()

    placed = client.post(
        "/api/v1/garden/items",
        json={"plant_id": cheapest["id"], "x": 0.25, "y": 0.6},
        headers=auth,
    )
    assert placed.status_code == 201, placed.text
    placed = placed.json()
    item = placed["items"][-1]
    print(f"placed {cheapest['id']} at (0.25, 0.6): {garden['bamboo']} -> {placed['bamboo']}")
    assert placed["bamboo"] == garden["bamboo"] - cheapest["cost"]
    assert item["scale"] == 1.0 and item["z"] >= 1

    # Free placement means overlapping is allowed — that is the whole point.
    second_placed = client.post(
        "/api/v1/garden/items",
        json={"plant_id": second["id"], "x": 0.25, "y": 0.6, "scale": 1.8},
        headers=auth,
    )
    assert second_placed.status_code == 201, second_placed.text
    stacked = second_placed.json()["items"][-1]
    assert stacked["z"] > item["z"], "a new item lands in front"
    assert stacked["scale"] == 1.8
    print(f"stacked {second['id']} on the same spot at z={stacked['z']}, scale {stacked['scale']}")

    for payload, why in [
        ({"plant_id": cheapest["id"], "x": 1.4, "y": 0.5}, "x off the scene"),
        ({"plant_id": cheapest["id"], "x": 0.5, "y": -0.2}, "y off the scene"),
    ]:
        code = client.post("/api/v1/garden/items", json=payload, headers=auth).status_code
        assert code == 422, (why, code)
    assert (
        client.post(
            "/api/v1/garden/items", json={"plant_id": "nope", "x": 0.5, "y": 0.5}, headers=auth
        ).status_code
        == 400
    ), "unknown plant"

    # Moving, resizing and restacking are free.
    before_move = second_placed.json()["bamboo"]
    moved = client.patch(
        f"/api/v1/garden/items/{item['id']}",
        json={"x": 0.8, "y": 0.2, "scale": 99.0, "bring_to_front": True},
        headers=auth,
    ).json()
    front = next(i for i in moved["items"] if i["id"] == item["id"])
    assert moved["bamboo"] == before_move, "rearranging must not cost bamboo"
    assert front["x"] == 0.8 and front["y"] == 0.2
    assert front["scale"] == settings.garden_max_scale, "an absurd scale is clamped, not rejected"
    assert front["z"] > stacked["z"]
    print(f"moved and resized for free; scale clamped to {front['scale']}")

    assert (
        client.patch(
            f"/api/v1/garden/items/{item['id']}",
            json={"bring_to_front": True, "send_to_back": True},
            headers=auth,
        ).status_code
        == 422
    ), "cannot go both ways at once"
    assert client.patch("/api/v1/garden/items/999999", json={"x": 0.1}, headers=auth).status_code == 400

    ground = client.put("/api/v1/garden/ground", json={"ground": "sand"}, headers=auth).json()
    assert ground["ground"] == "sand"
    assert client.put("/api/v1/garden/ground", json={"ground": "lava"}, headers=auth).status_code == 422
    print("ground set to sand; an unknown surface was rejected")

    removed = client.delete(f"/api/v1/garden/items/{item['id']}", headers=auth).json()
    assert removed["bamboo"] == ground["bamboo"] + cheapest["cost"] // 2
    print(f"removed one: {ground['bamboo']} -> {removed['bamboo']}")

    emptied = client.delete("/api/v1/garden/items", headers=auth).json()
    assert emptied["items"] == []
    assert emptied["bamboo"] == removed["bamboo"] + second["cost"] // 2
    print(f"cleared the scene, everything refunded: {removed['bamboo']} -> {emptied['bamboo']}")

    # Finishing a session is what the garden watches — not the score.
    before_practice = client.get("/api/v1/garden", headers=auth).json()["care"]
    short = client.post(
        "/api/v1/quiz/sessions",
        json={"deck_id": DECK, "mode": "tango_to_imi", "question_count": 2},
        headers=auth,
    ).json()
    for item in short["questions"]:
        # Deliberately always the first option: turning up has to count even
        # when every answer is wrong.
        client.post(
            f"/api/v1/quiz/sessions/{short['id']}/answers",
            json={"question_id": item["id"], "option_id": item["options"][0]["id"]},
            headers=auth,
        )
    after_practice = client.get("/api/v1/garden", headers=auth).json()["care"]
    print(
        f"practised: last_practised_at {before_practice['last_practised_at']} "
        f"-> {after_practice['last_practised_at']}"
    )
    assert after_practice["last_practised_at"] > before_practice["last_practised_at"]
    assert after_practice["stage"] == "thriving"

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

    # -- deleting the account ------------------------------------------------
    # Last, because it removes the throwaway account everything above used.
    print("\n--- account deletion ---")
    first_kanji = client.get(f"/api/v1/decks/{DECK}").json()["entries"][0]["kanji"]
    kept = client.post(
        "/api/v1/decks/custom",
        json={"title": "Doomed", "source_deck_id": DECK, "kanji": [first_kanji], "vocab_ids": []},
        headers=auth,
    )
    assert kept.status_code == 201, kept.text
    owned = {d["id"] for d in client.get("/api/v1/decks", headers=auth).json()["decks"] if d["is_owner"]}
    assert owned, "the account should own a deck before it is deleted"
    wrong = client.request("DELETE", "/api/v1/auth/me", json={"password": "not-my-password"}, headers=auth)
    assert wrong.status_code == 400, wrong.text
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 200, "a wrong password deletes nothing"
    print("a wrong password is refused and deletes nothing")

    gone = client.request("DELETE", "/api/v1/auth/me", json={"password": "a-better-password"}, headers=auth)
    assert gone.status_code == 204, gone.text
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 401, "the token dies with the account"
    assert client.post(
        "/api/v1/auth/login", json={"username": account, "password": "a-better-password"}
    ).status_code == 401
    assert client.get("/api/v1/garden", headers=auth).status_code == 401

    async def leftovers() -> tuple[int, int]:
        async with session_scope() as session:
            users = await session.scalar(
                select(func.count()).select_from(models.User).where(models.User.username == account)
            )
            decks = await session.scalar(
                select(func.count()).select_from(models.Deck).where(
                    models.Deck.id.in_([uuid.UUID(d) for d in owned if len(d) == 36])
                )
            )
        await dispose_engine()
        return int(users or 0), int(decks or 0)

# Checked once the client has closed: its event loop owned the connection pool,
# so the database is only reachable from a fresh loop now.
users_left, decks_left = asyncio.run(leftovers())
assert (users_left, decks_left) == (0, 0), (users_left, decks_left)
print(f"deleted: the account, its token, its garden and its {len(owned)} deck(s)")

print("\nOK")
sys.exit(0)
