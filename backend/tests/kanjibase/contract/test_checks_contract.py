"""Data-quality checks: rules, the health report, previews, fixes, suppressions."""

from __future__ import annotations

from conftest import ANON, seed, vocab_doc

from contract.conftest import Course
from contract.helpers import ANY, assert_each, assert_error, assert_shape

RULE = {"code": str, "title": str, "description": str, "severity": str, "category": str, "needs_reference": bool}
FINDING = {
    "id": str,
    "rule": str,
    "severity": str,
    "entity_type": str,
    "entity_id": str,
    "key": ANY,
    "field": ANY,
    "message": str,
    "fix": ANY,
    "related": list,
    "kanji": ANY,
    "proposal": ANY,
}
HEALTH = {"summary": {"error": int, "warning": int, "info": int}, "by_rule": dict, "suppressed": int, "skipped_rules": list, "findings": list}


async def test_rules(client):
    rules = (await client.get("/checks/rules")).json()
    assert_each(rules, RULE)
    codes = [r["code"] for r in rules]
    assert len(codes) == len(set(codes))
    assert {r["severity"] for r in rules} <= {"error", "warning", "info"}
    assert {"kanji.duplicate", "vocab.duplicate", "collection.unknown_kanji", "text.capitalized"} <= set(codes)


async def test_health_report(client, course: Course):
    health = (await client.get("/checks/health")).json()
    assert_shape(health, HEALTH)
    assert_each(health["findings"], FINDING)
    assert health["by_rule"]["collection.repeated_kanji"] == 1
    assert sum(health["summary"].values()) == len(health["findings"])


async def test_health_on_an_empty_database(client):
    health = (await client.get("/checks/health")).json()
    assert_shape(health, HEALTH)
    assert health["findings"] == []


async def test_preview_reports_what_a_change_would_do(client, course: Course):
    change = {"op": "create", "entity_type": "vocab", "data": vocab_doc("三", "三<みっ>つ", "tři  kusy")}
    preview = await client.post("/checks/preview", json={"changes": [change]})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert_shape(body, {"introduced": list, "resolved": list})
    assert "text.whitespace" in {f["rule"] for f in body["introduced"]}
    assert "kanji.one_word" in {f["rule"] for f in body["resolved"]}
    assert_error(await client.post("/checks/preview", json={"changes": []}), 422)


async def test_fixes_bundle_findings_into_a_proposal(client, course: Course, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "vocab", "data": vocab_doc("三", "三<みっ>つ", "tři  kusy")}])
    health = (await client.get("/checks/health")).json()
    spaces = next(f for f in health["findings"] if f["rule"] == "text.whitespace")

    fixed = await client.post("/checks/fixes", json={"finding_ids": [spaces["id"]]}, headers=ANON)
    assert fixed.status_code == 201, fixed.text
    proposal = fixed.json()
    assert proposal["source"] == "autofix" and proposal["counts"]["update"] == 1

    # The finding now points at the open proposal that fixes it.
    again = (await client.get("/checks/health")).json()
    assert next(f for f in again["findings"] if f["id"] == spaces["id"])["proposal"] == proposal["id"]
    assert_error(await client.post("/checks/fixes", json={"finding_ids": [spaces["id"]]}, headers=ANON), 404)


async def test_autofix_on_an_empty_database_has_nothing_to_do(client):
    assert_error(await client.post("/checks/autofix", json={}, headers=ANON), 404)


async def test_autofix_bundles_every_safe_fix(client, course: Course):
    health = (await client.get("/checks/health")).json()
    safe = [f for f in health["findings"] if f["fix"] and f["fix"]["safe"]]
    fixed = await client.post("/checks/autofix", json={}, headers=ANON)
    assert fixed.status_code == 201, fixed.text
    assert fixed.json()["source"] == "autofix"
    assert sum(fixed.json()["counts"].values()) == len({f["entity_id"] for f in safe})
    # Judgement calls stay out: the repeated kanji needs a person to decide.
    detail = (await client.get(f"/proposals/{fixed.json()['id']}")).json()
    assert course.collection_id not in {c["entity_id"] for c in detail["changes"]}


async def test_suppress_and_unsuppress(client, course: Course, reviewer_headers):
    health = (await client.get("/checks/health")).json()
    one_word = next(f for f in health["findings"] if f["rule"] == "kanji.one_word")

    suppressed = await client.post(
        "/checks/suppressions", json={"finding_id": one_word["id"], "reason": "fine for now"}, headers=reviewer_headers
    )
    assert suppressed.status_code == 204, suppressed.text
    after = (await client.get("/checks/health")).json()
    assert after["suppressed"] == 1
    assert one_word["id"] not in {f["id"] for f in after["findings"]}

    assert_error(
        await client.post("/checks/suppressions", json={"finding_id": "no-such-finding"}, headers=reviewer_headers), 404
    )

    restored = await client.delete(f"/checks/suppressions/{one_word['id']}", headers=reviewer_headers)
    assert restored.status_code == 204, restored.text
    back = (await client.get("/checks/health")).json()
    assert back["suppressed"] == 0
    assert one_word["id"] in {f["id"] for f in back["findings"]}
