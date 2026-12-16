"""The review workflow end to end, through the HTTP API."""

from __future__ import annotations

from conftest import ANON, ANON_OTHER, kanji_doc, seed, vocab_doc


async def _kanji_id(client, char="一"):
    response = await client.get(f"/kanji/{char}")
    assert response.status_code == 200, response.text
    return response.json()["kanji"]["id"]


async def test_anonymous_proposal_merged_by_reviewer(client, reviewer_headers):
    created = await client.post(
        "/proposals",
        json={
            "title": "Add 一",
            "changes": [
                {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
                {"op": "create", "entity_type": "vocab", "data": vocab_doc(meaning="Jedna")},
                {"op": "create", "entity_type": "vocab", "data": vocab_doc(tango="一<ひと>つ", meaning="Jeden")},
            ],
        },
        headers=ANON,
    )
    assert created.status_code == 201, created.text
    summary = created.json()
    assert summary["author"]["anonymous"] and summary["author"]["name"] == "Jana"
    assert summary["counts"]["create"] == 3
    # The capitalised meaning is flagged before anyone merges.
    assert summary["check_summary"]["warning"] >= 1

    detail = (await client.get(f"/proposals/{summary['id']}", headers=ANON)).json()
    assert detail["permissions"] == {"edit": True, "review": False, "withdraw": True}
    assert {c["state"] for c in detail["changes"]} == {"clean"}
    assert any(f["rule"] == "text.capitalized" for f in detail["checks"]["introduced"])

    # Nothing is visible before the merge.
    assert (await client.get("/kanji/一")).status_code == 404

    # Anonymous visitors cannot merge their own work.
    assert (await client.post(f"/proposals/{summary['id']}/merge", json={}, headers=ANON)).status_code == 403

    merged = await client.post(f"/proposals/{summary['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text
    assert merged.json()["proposal"]["status"] == "merged"

    kanji = (await client.get("/kanji/一")).json()
    assert kanji["kanji"]["data"]["meaning"]["cs"] == "jedna"
    assert kanji["vocab"][0]["data"]["anki_guid"] == "一.一いちtango".replace("いち", "")
    assert kanji["reference"]["radical"]["number"] == 1

    history = (await client.get(f"/entities/{kanji['kanji']['id']}/history")).json()
    assert history[0]["proposer"] == "Jana" and history[0]["merged_by"] == "reviewer"


async def test_edit_creates_field_diff_and_rebases(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    kanji_id = await _kanji_id(client)

    # Two people edit different fields of the same kanji.
    first = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "kanji", "entity_id": kanji_id, "data": kanji_doc(meaning="jedna, první")}]},
        headers=ANON,
    )
    second = await client.post(
        "/proposals",
        json={
            "changes": [
                {"op": "update", "entity_type": "kanji", "entity_id": kanji_id, "data": kanji_doc(onyomi=["イチ", "イツ"])}
            ]
        },
        headers=ANON_OTHER,
    )
    first_id, second_id = first.json()["id"], second.json()["id"]
    detail = (await client.get(f"/proposals/{second_id}")).json()
    assert detail["overlapping_proposals"] == [first_id]
    assert detail["changes"][0]["diff"] == [
        {
            "field": "onyomi",
            "before": [{"text": "イチ", "significance": 0}],
            "after": [{"text": "イチ", "significance": 0}, {"text": "イツ", "significance": 0}],
            "added": [{"text": "イツ", "significance": 0}],
            "removed": [],
        }
    ]

    assert (await client.post(f"/proposals/{first_id}/merge", json={}, headers=reviewer_headers)).status_code == 200
    detail = (await client.get(f"/proposals/{second_id}")).json()
    assert detail["changes"][0]["state"] == "rebased"
    assert (await client.post(f"/proposals/{second_id}/merge", json={}, headers=reviewer_headers)).status_code == 200

    data = (await client.get("/kanji/一")).json()["kanji"]["data"]
    assert data["meaning"]["cs"] == "jedna, první" and [r["text"] for r in data["onyomi"]] == ["イチ", "イツ"]


async def test_conflict_blocks_merge_until_resolved(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    kanji_id = await _kanji_id(client)
    a = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "kanji", "entity_id": kanji_id, "data": kanji_doc(meaning="A")}]},
        headers=ANON,
    )
    b = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "kanji", "entity_id": kanji_id, "data": kanji_doc(meaning="B")}]},
        headers=ANON_OTHER,
    )
    await client.post(f"/proposals/{a.json()['id']}/merge", json={}, headers=reviewer_headers)

    detail = (await client.get(f"/proposals/{b.json()['id']}")).json()
    change = detail["changes"][0]
    assert change["state"] == "conflict" and change["conflicts"] == ["meaning.cs"]

    blocked = await client.post(f"/proposals/{b.json()['id']}/merge", json={}, headers=reviewer_headers)
    assert blocked.status_code == 409
    assert blocked.json()["details"][0]["fields"] == ["meaning.cs"]

    resolved = await client.post(
        f"/proposals/{b.json()['id']}/merge",
        json={"overrides": {str(change["id"]): kanji_doc(meaning="A, B")}},
        headers=reviewer_headers,
    )
    assert resolved.status_code == 200, resolved.text
    assert (await client.get("/kanji/一")).json()["kanji"]["data"]["meaning"]["cs"] == "A, B"


async def test_partial_merge_and_reject(client, reviewer_headers):
    created = await client.post(
        "/proposals",
        json={
            "changes": [
                {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
                {"op": "create", "entity_type": "kanji", "data": kanji_doc("二", "dva", onyomi=["ニ"], kunyomi=["ふた"])},
            ]
        },
        headers=ANON,
    )
    proposal_id = created.json()["id"]
    detail = (await client.get(f"/proposals/{proposal_id}")).json()
    first, second = detail["changes"]

    out = await client.post(f"/proposals/{proposal_id}/merge", json={"change_ids": [first["id"]]}, headers=reviewer_headers)
    assert out.json()["proposal"]["status"] == "open"
    out = await client.post(
        f"/proposals/{proposal_id}/reject",
        json={"change_ids": [second["id"]], "reason": "二 needs more readings"},
        headers=reviewer_headers,
    )
    body = out.json()
    assert body["status"] == "merged"
    assert body["change_status"] == {"pending": 0, "accepted": 1, "rejected": 1}
    assert body["comments"][0]["body"] == "二 needs more readings"
    assert (await client.get("/kanji/二")).status_code == 404


async def test_author_can_edit_and_withdraw_but_strangers_cannot(client, reviewer_headers):
    created = await client.post(
        "/proposals", json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}]}, headers=ANON
    )
    proposal_id = created.json()["id"]
    change_id = (await client.get(f"/proposals/{proposal_id}")).json()["changes"][0]["id"]

    stranger = await client.put(
        f"/proposals/{proposal_id}/changes/{change_id}", json={"data": kanji_doc(meaning="x")}, headers=ANON_OTHER
    )
    assert stranger.status_code == 403
    edited = await client.put(
        f"/proposals/{proposal_id}/changes/{change_id}", json={"data": kanji_doc(meaning="jedna!")}, headers=ANON
    )
    assert edited.status_code == 200
    assert edited.json()["changes"][0]["data"]["meaning"]["cs"] == "jedna!"

    assert (await client.post(f"/proposals/{proposal_id}/withdraw", headers=ANON_OTHER)).status_code == 403
    withdrawn = await client.post(f"/proposals/{proposal_id}/withdraw", headers=ANON)
    assert withdrawn.json()["status"] == "withdrawn"


async def test_every_reviewer_edit_shows_in_the_proposal(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    entity_id = (await client.get("/kanji/一")).json()["kanji"]["id"]
    created = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "kanji", "entity_id": entity_id, "data": kanji_doc(meaning="první")}]},
        headers=ANON,
    )
    proposal_id = created.json()["id"]
    change_id = (await client.get(f"/proposals/{proposal_id}")).json()["changes"][0]["id"]

    for meaning in ("jednička", "jedinka"):
        edited = await client.put(
            f"/proposals/{proposal_id}/changes/{change_id}", json={"data": kanji_doc(meaning=meaning)}, headers=reviewer_headers
        )
        assert edited.status_code == 200, edited.text
        change = (await client.get(f"/proposals/{proposal_id}")).json()["changes"][0]
        assert change["data"]["meaning"]["cs"] == change["result"]["meaning"]["cs"] == meaning
        assert [d["after"] for d in change["diff"]] == [meaning]

    assert (await client.post(f"/proposals/{proposal_id}/merge", json={}, headers=reviewer_headers)).status_code == 200
    assert (await client.get("/kanji/一")).json()["kanji"]["data"]["meaning"]["cs"] == "jedinka"


async def test_saving_a_resolved_document_clears_the_conflict(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    entity_id = (await client.get("/kanji/一")).json()["kanji"]["id"]

    def update(meaning):
        return {"changes": [{"op": "update", "entity_type": "kanji", "entity_id": entity_id, "data": kanji_doc(meaning=meaning)}]}

    created = await client.post("/proposals", json=update("první"), headers=ANON)
    proposal_id = created.json()["id"]
    await seed(client, reviewer_headers, update("jednička")["changes"])
    change = (await client.get(f"/proposals/{proposal_id}")).json()["changes"][0]
    assert change["state"] == "conflict"

    out = await client.put(
        f"/proposals/{proposal_id}/changes/{change['id']}", json={"data": kanji_doc(meaning="jedinka")}, headers=reviewer_headers
    )
    assert out.status_code == 200, out.text
    change = (await client.get(f"/proposals/{proposal_id}")).json()["changes"][0]
    assert change["state"] == "clean" and [d["after"] for d in change["diff"]] == ["jedinka"]
    assert (await client.post(f"/proposals/{proposal_id}/merge", json={}, headers=reviewer_headers)).status_code == 200


async def test_invalid_documents_are_rejected(client):
    bad = await client.post(
        "/proposals",
        json={"changes": [{"op": "create", "entity_type": "kanji", "data": {"char": "一二"}}]},
        headers=ANON,
    )
    assert bad.status_code == 422
    assert bad.json()["details"][0]["loc"] == ["char"]


async def test_duplicate_kanji_cannot_be_created(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    again = await client.post(
        "/proposals", json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}]}, headers=ANON
    )
    proposal_id = again.json()["id"]
    detail = (await client.get(f"/proposals/{proposal_id}")).json()
    assert detail["changes"][0]["state"] == "exists"
    assert (await client.post(f"/proposals/{proposal_id}/merge", json={}, headers=reviewer_headers)).status_code == 409


async def test_unchanged_update_is_refused(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    kanji_id = await _kanji_id(client)
    same = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "kanji", "entity_id": kanji_id, "data": kanji_doc()}]},
        headers=ANON,
    )
    assert same.status_code == 422


async def test_inbox_filters_sorting_and_bulk(client, reviewer_headers, contributor_headers):
    for i, headers in enumerate([ANON, ANON, ANON_OTHER, contributor_headers]):
        char = "一二三四"[i]
        response = await client.post(
            "/proposals",
            json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc(char, f"m{i}", onyomi=[], kunyomi=[])}]},
            headers=headers,
        )
        assert response.status_code == 201

    inbox = (await client.get("/proposals", params={"open": True})).json()
    assert inbox["total"] == 4
    # Signed-in contributors come first.
    assert inbox["items"][0]["trusted"] is True

    authors = (await client.get("/proposals/authors")).json()
    jana = next(a for a in authors if a["name"] == "Jana")
    assert jana["open"] == 2
    mine = (await client.get("/proposals", params={"open": True, "author": f"client:{jana['client']}"})).json()
    assert mine["total"] == 2

    ids = [p["id"] for p in mine["items"]]
    assert (await client.post("/proposals/bulk", json={"ids": ids, "action": "merge"}, headers=ANON)).status_code == 401
    results = (await client.post("/proposals/bulk", json={"ids": ids, "action": "merge"}, headers=reviewer_headers)).json()
    assert all(r["ok"] for r in results)
    assert (await client.get("/proposals", params={"open": True})).json()["total"] == 2
    assert (await client.get("/stats")).json()["counts"]["kanji"] == 2


async def test_my_proposals_for_guests_and_accounts(client, contributor_headers):
    for i, headers in enumerate([ANON, ANON, ANON_OTHER, contributor_headers]):
        char = "一二三四"[i]
        response = await client.post(
            "/proposals",
            json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc(char, f"m{i}", onyomi=[], kunyomi=[])}]},
            headers=headers,
        )
        assert response.status_code == 201

    def titles(page):
        return sorted(p["keys"][0] for p in page["items"])

    # Guests see what they proposed from this browser, and nothing without a token.
    assert titles((await client.get("/proposals", params={"author": "me"}, headers=ANON)).json()) == ["一", "二"]
    assert titles((await client.get("/proposals", params={"author": "me"}, headers=ANON_OTHER)).json()) == ["三"]
    assert (await client.get("/proposals", params={"author": "me"})).json() == {"total": 0, "items": []}
    # Signed-in users see their account's proposals.
    assert titles((await client.get("/proposals", params={"author": "me"}, headers=contributor_headers)).json()) == ["四"]


async def test_bulk_reports_individual_failures(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    ok = await client.post(
        "/proposals",
        json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc("二", "dva")}]},
        headers=ANON,
    )
    dup = await client.post(
        "/proposals", json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}]}, headers=ANON
    )
    results = (
        await client.post(
            "/proposals/bulk", json={"ids": [ok.json()["id"], dup.json()["id"]], "action": "merge"}, headers=reviewer_headers
        )
    ).json()
    assert [r["ok"] for r in results] == [True, False]
    assert (await client.get("/kanji/二")).status_code == 200


async def test_comments_and_request_changes(client, reviewer_headers):
    created = await client.post(
        "/proposals", json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}]}, headers=ANON
    )
    proposal_id = created.json()["id"]
    # Strangers without an account cannot comment on someone else's proposal.
    assert (await client.post(f"/proposals/{proposal_id}/comments", json={"body": "hi"}, headers=ANON_OTHER)).status_code == 403
    out = await client.post(
        f"/proposals/{proposal_id}/request-changes", json={"reason": "Add kun'yomi"}, headers=reviewer_headers
    )
    assert out.json()["status"] == "changes_requested"
    reply = await client.post(f"/proposals/{proposal_id}/comments", json={"body": "done"}, headers=ANON)
    assert [c["body"] for c in reply.json()["comments"]] == ["Add kun'yomi", "done"]


async def test_deleting_an_entry(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    kanji_id = await _kanji_id(client)
    await seed(client, reviewer_headers, [{"op": "delete", "entity_type": "kanji", "entity_id": kanji_id}])
    assert (await client.get("/kanji/一")).status_code == 404
    history = (await client.get(f"/entities/{kanji_id}/history")).json()
    assert [h["op"] for h in history] == ["delete", "create"]


async def test_revisions_listing(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    revisions = (await client.get("/revisions")).json()
    assert len(revisions) == 1 and revisions[0]["change_count"] == 1
    detail = (await client.get(f"/revisions/{revisions[0]['id']}")).json()
    assert detail["changes"][0]["key"] == "一"


async def test_anonymous_rate_limit(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "anonymous_proposals_per_hour", 2)
    for i in range(2):
        r = await client.post(
            "/proposals",
            json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc("一二"[i])}]},
            headers=ANON,
        )
        assert r.status_code == 201
    r = await client.post(
        "/proposals", json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc("三")}]}, headers=ANON
    )
    assert r.status_code == 429


async def test_guest_contact_is_visible_only_to_reviewers_and_author(client, reviewer_headers):
    body = {"author_email": "jana@example.org", "changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}]}
    created = (await client.post("/proposals", json=body, headers=ANON)).json()
    assert created["author"]["email"] == "jana@example.org"
    pid = created["id"]
    assert (await client.get(f"/proposals/{pid}", headers=ANON_OTHER)).json()["author"]["email"] is None
    assert (await client.get("/proposals", headers=ANON_OTHER)).json()["items"][0]["author"]["email"] is None
    assert (await client.get(f"/proposals/{pid}", headers=ANON)).json()["author"]["email"] == "jana@example.org"
    assert (await client.get(f"/proposals/{pid}", headers=reviewer_headers)).json()["author"]["email"] == "jana@example.org"
    assert (await client.get("/proposals", headers=reviewer_headers)).json()["items"][0]["author"]["email"] == "jana@example.org"


async def test_ip_address_is_not_an_ownership_credential(client):
    # A guest without a browser token: their proposal has no anonymous owner.
    created = await client.post(
        "/proposals", json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}]}
    )
    pid = created.json()["id"]
    # Sending the client's IP (the test transport uses 127.0.0.1) as the token does not help.
    spoof = {"X-KB-Client": "127.0.0.1"}
    assert (await client.post(f"/proposals/{pid}/withdraw", headers=spoof)).status_code == 403
    assert (await client.get(f"/proposals/{pid}", headers=spoof)).json()["permissions"]["edit"] is False


async def test_rate_limit_survives_rotating_browser_tokens(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "anonymous_proposals_per_hour", 2)
    for i, char in enumerate("一二三"):
        r = await client.post(
            "/proposals",
            json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc(char)}]},
            headers={"X-KB-Client": f"fresh-token-{i}"},
        )
        assert r.status_code == (201 if i < 2 else 429)


async def _words(client, char):
    return {w["data"]["tango"]: w for w in (await client.get(f"/kanji/{char}")).json()["vocab"]}


async def _moving_setup(client, reviewer_headers):
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
            {"op": "create", "entity_type": "kanji", "data": kanji_doc("二", "dva")},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc(position=0)},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc(tango="一<ひと>つ", meaning="jeden", position=1)},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc("二", "二<に>", "dva", position=0)},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc("二", "二<ふた>つ", "dva kusy", position=1)},
        ],
    )
    return (await _words(client, "一"))["一<ひと>つ"]


async def test_moving_a_word_to_another_kanji(client, reviewer_headers):
    word = await _moving_setup(client, reviewer_headers)
    moved = {**word["data"], "kanji": "二"}
    created = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": moved}]},
        headers=ANON,
    )
    assert created.status_code == 201, created.text
    detail = (await client.get(f"/proposals/{created.json()['id']}")).json()
    assert [d["field"] for d in detail["changes"][0]["diff"]] == ["kanji"]

    merged = await client.post(f"/proposals/{created.json()['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text
    assert "一<ひと>つ" not in await _words(client, "一")
    target = (await client.get("/kanji/二")).json()["vocab"]
    # Goes to the end of its new kanji's list, and keeps its Anki note.
    assert [w["data"]["tango"] for w in target] == ["二<に>", "二<ふた>つ", "一<ひと>つ"]
    assert target[-1]["id"] == word["id"] and target[-1]["data"]["position"] == 2
    assert target[-1]["data"]["anki_guid"] == word["data"]["anki_guid"]


async def test_a_moved_word_without_a_guid_keeps_the_one_it_was_exported_with(client, reviewer_headers):
    word = await _moving_setup(client, reviewer_headers)
    moved = {**word["data"], "kanji": "二", "anki_guid": None}
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": moved}])
    assert (await _words(client, "二"))["一<ひと>つ"]["data"]["anki_guid"] == word["data"]["anki_guid"]


async def test_a_word_cannot_move_to_a_missing_kanji(client, reviewer_headers):
    word = await _moving_setup(client, reviewer_headers)
    created = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": {**word["data"], "kanji": "三"}}]},
        headers=ANON,
    )
    assert created.status_code == 422 and "三" in created.text

    # ...unless the same proposal adds that kanji.
    created = await client.post(
        "/proposals",
        json={
            "changes": [
                {"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": {**word["data"], "kanji": "三"}},
                {"op": "create", "entity_type": "kanji", "data": kanji_doc("三", "tři")},
            ]
        },
        headers=ANON,
    )
    assert created.status_code == 201, created.text
    detail = (await client.get(f"/proposals/{created.json()['id']}")).json()
    move = next(c for c in detail["changes"] if c["entity_type"] == "vocab")
    # Merging the move alone would leave the word under nothing.
    alone = await client.post(f"/proposals/{detail['id']}/merge", json={"change_ids": [move["id"]]}, headers=reviewer_headers)
    assert alone.status_code == 409 and "三" in alone.text
    merged = await client.post(f"/proposals/{detail['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text
    assert (await _words(client, "三"))["一<ひと>つ"]["data"]["position"] == 0


async def test_editing_a_change_into_a_move_checks_the_target(client, reviewer_headers):
    word = await _moving_setup(client, reviewer_headers)
    created = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": {**word["data"], "meaning": {"cs": "jeden kus"}}}]},
        headers=ANON,
    )
    proposal_id = created.json()["id"]
    change_id = (await client.get(f"/proposals/{proposal_id}")).json()["changes"][0]["id"]
    url = f"/proposals/{proposal_id}/changes/{change_id}"
    missing = await client.put(url, json={"data": {**word["data"], "kanji": "三"}}, headers=ANON)
    assert missing.status_code == 422
    edited = await client.put(url, json={"data": {**word["data"], "kanji": "二"}}, headers=ANON)
    assert edited.status_code == 200, edited.text
    merged = await client.post(f"/proposals/{proposal_id}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text
    assert "一<ひと>つ" in await _words(client, "二")


async def test_a_move_to_a_kanji_deleted_meanwhile_conflicts(client, reviewer_headers):
    word = await _moving_setup(client, reviewer_headers)
    created = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": {**word["data"], "kanji": "二"}}]},
        headers=ANON,
    )
    kanji_id = await _kanji_id(client, "二")
    await seed(client, reviewer_headers, [{"op": "delete", "entity_type": "kanji", "entity_id": kanji_id}])
    merged = await client.post(f"/proposals/{created.json()['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 409
    assert "一<ひと>つ" in await _words(client, "一")


async def test_a_word_moved_with_a_position_of_its_own_keeps_it(client, reviewer_headers):
    word = await _moving_setup(client, reviewer_headers)
    moved = {**word["data"], "kanji": "二", "position": 0}
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": moved}])
    assert (await _words(client, "二"))["一<ひと>つ"]["data"]["position"] == 0


async def test_guest_open_proposals_are_capped(client, settings, monkeypatch, reviewer_headers):
    monkeypatch.setattr(settings, "anonymous_open_proposals", 2)
    ids = []
    for char in "一二":
        r = await client.post(
            "/proposals", json={"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc(char)}]}, headers=ANON
        )
        ids.append(r.json()["id"])
    third = {"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc("三")}]}
    r = await client.post("/proposals", json=third, headers=ANON)
    assert r.status_code == 429 and "waiting for review" in r.json()["detail"]
    # Counted per address too, so a fresh browser token does not help.
    assert (await client.post("/proposals", json=third, headers={"X-KB-Client": "fresh"})).status_code == 429
    # Once one is reviewed, there is room again.
    await client.post(f"/proposals/{ids[0]}/reject", json={}, headers=reviewer_headers)
    assert (await client.post("/proposals", json=third, headers=ANON)).status_code == 201


async def test_contributor_limits_and_reviewer_exemption(client, settings, monkeypatch, contributor_headers, reviewer_headers):
    monkeypatch.setattr(settings, "contributor_proposals_per_hour", 1)
    body = lambda char: {"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc(char)}]}  # noqa: E731
    assert (await client.post("/proposals", json=body("一"), headers=contributor_headers)).status_code == 201
    assert (await client.post("/proposals", json=body("二"), headers=contributor_headers)).status_code == 429
    monkeypatch.setattr(settings, "contributor_open_proposals", 1)
    for char in "三四":
        assert (await client.post("/proposals", json=body(char), headers=reviewer_headers)).status_code == 201


async def test_guest_proposal_size_is_capped(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "anonymous_proposal_changes", 2)
    changes = [{"op": "create", "entity_type": "kanji", "data": kanji_doc(c)} for c in "一二三"]
    r = await client.post("/proposals", json={"changes": changes}, headers=ANON)
    assert r.status_code == 422 and "at most 2 changes" in r.json()["detail"]
    created = (await client.post("/proposals", json={"changes": changes[:2]}, headers=ANON)).json()
    # Growing it later counts as well.
    assert (await client.post(f"/proposals/{created['id']}/changes", json=changes[2:], headers=ANON)).status_code == 422
