"""The review workflow as a client sees it: every proposal route and status."""

from __future__ import annotations

from conftest import ANON, ANON_OTHER, kanji_doc

from contract.conftest import Course
from contract.helpers import ANY, assert_each, assert_error, assert_shape

AUTHOR = {"name": str, "user_id": ANY, "username": ANY, "role": ANY, "client": ANY, "anonymous": bool, "email": ANY}
SUMMARY = {
    "id": int,
    "title": str,
    "description": str,
    "status": str,
    "source": str,
    "author": AUTHOR,
    "trusted": bool,
    "base_revision_id": ANY,
    "merged_revision_id": ANY,
    "resolved_by": ANY,
    "resolved_at": ANY,
    "created_at": str,
    "updated_at": str,
    "counts": {"create": int, "update": int, "delete": int},
    "change_status": {"pending": int, "accepted": int, "rejected": int},
    "keys": list,
    "check_summary": dict,
    "comment_count": int,
}
CHANGE = {
    "id": int,
    "op": str,
    "entity_type": str,
    "entity_id": str,
    "key": str,
    "status": str,
    "state": ANY,
    "conflicts": list,
    "base": ANY,
    "data": ANY,
    "head": ANY,
    "result": ANY,
}
DETAIL = {**SUMMARY, "changes": list, "permissions": {"edit": bool, "review": bool, "withdraw": bool}, "checks": (dict, type(None)), "comments": list}


def update_one(course: Course, meaning: str) -> dict:
    return {"op": "update", "entity_type": "kanji", "entity_id": course.kanji_ids["一"], "data": kanji_doc(meaning=meaning)}


def create(char: str, meaning: str) -> dict:
    return {"op": "create", "entity_type": "kanji", "data": kanji_doc(char, meaning, onyomi=["シ"], kunyomi=[])}


async def propose(client, changes: list[dict], headers=ANON, **extra) -> dict:
    response = await client.post("/proposals", json={"title": "Edits", "changes": changes, **extra}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_returns_a_summary(client, course: Course):
    summary = await propose(client, [update_one(course, "jedna, první"), create("四", "čtyři")], author_name="Jana")
    assert_shape(summary, SUMMARY)
    assert summary["status"] == "open" and summary["source"] == "web"
    assert summary["counts"] == {"create": 1, "update": 1, "delete": 0}
    assert summary["change_status"] == {"pending": 2, "accepted": 0, "rejected": 0}
    assert summary["author"]["anonymous"] is True and summary["author"]["name"] == "Jana"


async def test_create_validates_input(client, course: Course):
    assert_error(await client.post("/proposals", json={"changes": []}, headers=ANON), 422)
    assert_error(await client.post("/proposals", json={"title": "x" * 257, "changes": [create("四", "čtyři")]}, headers=ANON), 422)
    bad_doc = {"op": "create", "entity_type": "kanji", "data": {"char": "四四"}}
    assert_error(await client.post("/proposals", json={"changes": [bad_doc]}, headers=ANON), 422)
    unknown = {"op": "update", "entity_type": "kanji", "entity_id": "00000000-0000-0000-0000-000000000000", "data": kanji_doc()}
    assert (await client.post("/proposals", json={"changes": [unknown]}, headers=ANON)).status_code in (404, 422)


async def test_detail(client, course: Course):
    summary = await propose(client, [update_one(course, "jedna, první")])
    detail = (await client.get(f"/proposals/{summary['id']}", headers=ANON)).json()
    assert_shape(detail, DETAIL)
    assert_each(detail["changes"], CHANGE)
    assert detail["permissions"] == {"edit": True, "review": False, "withdraw": True}
    assert detail["changes"][0]["state"] == "clean"
    assert isinstance(detail["checks"], dict), "an open proposal shows what it does to data quality"
    assert {"field": "meaning.cs", "before": "jedna", "after": "jedna, první"} in detail["changes"][0]["diff"]

    stranger = (await client.get(f"/proposals/{summary['id']}", headers=ANON_OTHER)).json()
    assert stranger["permissions"] == {"edit": False, "review": False, "withdraw": False}
    assert_error(await client.get("/proposals/999"), 404)


async def test_list_filters_and_sorts(client, course: Course, reviewer_headers):
    first = await propose(client, [update_one(course, "první")])
    second = await propose(client, [create("四", "čtyři")], headers=ANON_OTHER)
    await client.post(f"/proposals/{second['id']}/reject", json={}, headers=reviewer_headers)

    listed = (await client.get("/proposals")).json()
    assert_shape(listed, {"total": int, "items": list})
    assert_each(listed["items"], SUMMARY)
    assert listed["total"] == 3  # with the course's own merged seed

    open_only = (await client.get("/proposals", params={"open": True})).json()
    assert [p["id"] for p in open_only["items"]] == [first["id"]]
    rejected = (await client.get("/proposals", params={"status": "rejected"})).json()
    assert [p["id"] for p in rejected["items"]] == [second["id"]]
    mine = (await client.get("/proposals", params={"author": "me"}, headers=ANON)).json()
    assert [p["id"] for p in mine["items"]] == [first["id"]]
    assert (await client.get("/proposals", params={"author": "me"})).json() == {"total": 0, "items": []}
    about = (await client.get("/proposals", params={"entity_id": course.kanji_ids["一"]})).json()
    assert first["id"] in [p["id"] for p in about["items"]]

    for sort in ("updated", "created", "trusted", "author", "issues", "size"):
        assert (await client.get("/proposals", params={"sort": sort})).status_code == 200
    assert_error(await client.get("/proposals", params={"sort": "nonsense"}), 422)
    assert_error(await client.get("/proposals", params={"status": "nonsense"}), 422)


async def test_authors(client, course: Course):
    await propose(client, [update_one(course, "první")], author_name="Jana")
    authors = (await client.get("/proposals/authors")).json()
    assert isinstance(authors, list)
    assert any("Jana" in str(a) for a in authors)


async def test_add_edit_and_remove_changes(client, course: Course):
    summary = await propose(client, [update_one(course, "první")])
    pid = summary["id"]

    added = await client.post(f"/proposals/{pid}/changes", json=[create("四", "čtyři")], headers=ANON)
    assert added.status_code == 200, added.text
    assert_shape(added.json(), DETAIL)
    changes = added.json()["changes"]
    assert [c["key"] for c in changes] == ["一", "四"]

    clash = await client.post(f"/proposals/{pid}/changes", json=[update_one(course, "znovu")], headers=ANON)
    assert_error(clash, 422)

    edited = await client.put(
        f"/proposals/{pid}/changes/{changes[1]['id']}", json={"data": kanji_doc("四", "čtyřka", onyomi=["シ"], kunyomi=[])}, headers=ANON
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["changes"][1]["data"]["meaning"]["cs"] == "čtyřka"
    assert_error(await client.put(f"/proposals/{pid}/changes/999", json={"data": kanji_doc()}, headers=ANON), 404)

    removed = await client.delete(f"/proposals/{pid}/changes/{changes[1]['id']}", headers=ANON)
    assert removed.status_code == 200, removed.text
    assert [c["key"] for c in removed.json()["changes"]] == ["一"]
    assert_error(await client.delete(f"/proposals/{pid}/changes/{changes[1]['id']}", headers=ANON), 404)
    # The last change cannot be removed: the proposal would be empty.
    assert_error(await client.delete(f"/proposals/{pid}/changes/{changes[0]['id']}", headers=ANON), 422)


async def test_merge_creates_a_revision(client, course: Course, reviewer_headers):
    summary = await propose(client, [update_one(course, "první"), create("四", "čtyři")])
    merged = await client.post(f"/proposals/{summary['id']}/merge", json={"message": "Thanks"}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text
    body = merged.json()
    assert_shape(body, {"proposal": DETAIL})
    assert body["proposal"]["status"] == "merged" and body["proposal"]["checks"] is None
    revision = body["proposal"]["merged_revision_id"]
    assert revision == course.revision_id + 1

    assert (await client.get("/kanji/一")).json()["kanji"]["data"]["meaning"]["cs"] == "první"
    assert (await client.get("/kanji/四")).status_code == 200
    assert (await client.get("/revisions")).json()[0]["id"] == revision

    again = await client.post(f"/proposals/{summary['id']}/merge", json={}, headers=reviewer_headers)
    assert_error(again, 409)


async def test_partial_merge_and_reject(client, course: Course, reviewer_headers):
    summary = await propose(client, [update_one(course, "první"), create("四", "čtyři")])
    detail = (await client.get(f"/proposals/{summary['id']}")).json()
    keep, drop = detail["changes"]

    rejected = await client.post(
        f"/proposals/{summary['id']}/reject", json={"change_ids": [drop["id"]], "reason": "not now"}, headers=reviewer_headers
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["change_status"] == {"pending": 1, "accepted": 0, "rejected": 1}
    assert rejected.json()["comments"][-1]["body"] == "not now"

    merged = await client.post(f"/proposals/{summary['id']}/merge", json={"change_ids": [keep["id"]]}, headers=reviewer_headers)
    assert merged.json()["proposal"]["status"] == "merged"
    assert (await client.get("/kanji/四")).status_code == 404


async def test_merge_with_override(client, course: Course, reviewer_headers):
    summary = await propose(client, [update_one(course, "první")])
    change = (await client.get(f"/proposals/{summary['id']}")).json()["changes"][0]
    merged = await client.post(
        f"/proposals/{summary['id']}/merge",
        json={"overrides": {str(change["id"]): kanji_doc(meaning="první (upraveno)")}},
        headers=reviewer_headers,
    )
    assert merged.status_code == 200, merged.text
    assert (await client.get("/kanji/一")).json()["kanji"]["data"]["meaning"]["cs"] == "první (upraveno)"


async def test_request_changes_then_author_edits(client, course: Course, reviewer_headers):
    summary = await propose(client, [update_one(course, "první")])
    asked = await client.post(f"/proposals/{summary['id']}/request-changes", json={"reason": "typo"}, headers=reviewer_headers)
    assert asked.status_code == 200, asked.text
    assert asked.json()["status"] == "changes_requested"

    change_id = asked.json()["changes"][0]["id"]
    edited = await client.put(f"/proposals/{summary['id']}/changes/{change_id}", json={"data": kanji_doc(meaning="první!")}, headers=ANON)
    assert edited.json()["status"] == "open"


async def test_withdraw(client, course: Course):
    summary = await propose(client, [update_one(course, "první")])
    assert_error(await client.post(f"/proposals/{summary['id']}/withdraw", headers=ANON_OTHER), 403)
    withdrawn = await client.post(f"/proposals/{summary['id']}/withdraw", headers=ANON)
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "withdrawn"
    assert_error(await client.post(f"/proposals/{summary['id']}/withdraw", headers=ANON), 409)
    assert_error(await client.post(f"/proposals/{summary['id']}/changes", json=[create("四", "čtyři")], headers=ANON), 409)


async def test_comments(client, course: Course, contributor_headers):
    summary = await propose(client, [update_one(course, "první")])
    own = await client.post(f"/proposals/{summary['id']}/comments", json={"body": "Why?"}, headers=ANON)
    assert own.status_code == 201, own.text
    other = await client.post(f"/proposals/{summary['id']}/comments", json={"body": "Because."}, headers=contributor_headers)
    assert other.status_code == 201, other.text
    comments = other.json()["comments"]
    assert_each(comments, {"id": int, "body": str, "author": ANY, "created_at": str})
    assert [c["body"] for c in comments] == ["Why?", "Because."]
    assert other.json()["comment_count"] == 2

    assert_error(await client.post(f"/proposals/{summary['id']}/comments", json={"body": ""}, headers=ANON), 422)
    assert_error(await client.post(f"/proposals/{summary['id']}/comments", json={"body": "hi"}, headers=ANON_OTHER), 403)


async def test_bulk(client, course: Course, reviewer_headers):
    first = await propose(client, [update_one(course, "první")])
    second = await propose(client, [create("四", "čtyři")], headers=ANON_OTHER)
    results = await client.post(
        "/proposals/bulk", json={"ids": [first["id"], second["id"], 999], "action": "merge"}, headers=reviewer_headers
    )
    assert results.status_code == 200, results.text
    by_id = {r["id"]: r for r in results.json()}
    assert by_id[first["id"]]["ok"] is True and by_id[second["id"]]["ok"] is True
    assert by_id[999]["ok"] is False
    assert_error(await client.post("/proposals/bulk", json={"ids": [], "action": "merge"}, headers=reviewer_headers), 422)
    assert_error(await client.post("/proposals/bulk", json={"ids": [1], "action": "explode"}, headers=reviewer_headers), 422)
