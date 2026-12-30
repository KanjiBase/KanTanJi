"""A learner's word KanjiBase lacks: suggested, reviewed, and linked once it is in.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)


@pytest.fixture
async def suggesting(api, kanjibase, monkeypatch):
    """KanTanJi with an account in KanjiBase, and nothing left from other tests. Call it for one round."""
    from sqlalchemy import delete

    from app.core.config import get_settings
    from app.db.models import WordProposal
    from app.db.session import session_scope
    from app.services import word_proposals

    async with session_scope() as session:
        await session.execute(delete(WordProposal))
    settings = get_settings()
    monkeypatch.setattr(settings, "kanjibase_username", "kantanji")
    monkeypatch.setattr(settings, "kanjibase_password", "password123")
    return lambda: word_proposals.run(settings)


async def _add(api, auth, deck: str, tango="火山<かざん>", meaning="sopka", **fields) -> str:
    """Returns the word's id."""
    before = {word["id"] for word in await _words(api, auth, deck)}
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "word.add", "deck_id": deck,
        "tango": tango, "meaning": meaning, "language": "cs", "propose": True, **fields,
    }
    await _sync(api, auth, operation)
    [word_id] = {word["id"] for word in await _words(api, auth, deck)} - before
    return word_id


async def _sync(api, auth, operation: dict) -> None:
    response = await api.post("/sync", json={"operations": [operation]}, headers=auth)
    assert [one["status"] for one in response.json()["results"]] == ["applied"], response.text


async def _pairings(api, auth) -> list[dict]:
    response = await api.get("/words/pairings", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["words"]


async def _states(api, auth) -> list[str]:
    return [word["state"] for word in await _pairings(api, auth)]


async def _pair(api, auth, word_id: str, entity_id: str | None, choice="replace") -> int:
    body = {"kb_entity_id": entity_id, "kb_choice": choice}
    return (await api.post(f"/words/{word_id}/pair", json=body, headers=auth)).status_code


async def _word(api, auth, deck: str, word_id: str) -> dict:
    return next(word for word in await _words(api, auth, deck) if word["id"] == word_id)


async def _words(api, auth, deck: str) -> list[dict]:
    entries = (await api.get(f"/decks/{deck}", headers=auth)).json()["entries"]
    return [word for entry in entries for word in entry["vocab"]]


async def _proposals(kanjibase, **params) -> list[dict]:
    return (await kanjibase.client.get("/proposals", params=params, headers=kanjibase.reviewer)).json()["items"]


async def _merge(kanjibase, proposal_id: int, **override) -> None:
    detail = (await kanjibase.client.get(f"/proposals/{proposal_id}", headers=kanjibase.reviewer)).text
    body = {}
    if override:
        import json

        [change] = json.loads(detail)["changes"]
        body = {"overrides": {change["id"]: {**change["data"], **override}}}
    merged = await kanjibase.client.post(f"/proposals/{proposal_id}/merge", json=body, headers=kanjibase.reviewer)
    assert merged.status_code == 200, merged.text


async def test_a_word_is_suggested_reviewed_and_replaced(api, register, own_deck, kanjibase, suggesting):
    auth = await register("student")
    deck = await own_deck(auth)
    word_id = await _add(api, auth, deck)
    assert await _states(api, auth) == ["waiting"]
    await suggesting()
    await suggesting()
    [proposal] = await _proposals(kanjibase)
    assert proposal["author"]["name"] == "KanTanJi learner"
    assert await _states(api, auth) == ["waiting"]

    await _merge(kanjibase, proposal["id"], meaning={"cs": "sopka, vulkán", "en": "volcano"})
    await suggesting()
    [pairing] = await _pairings(api, auth)
    assert (pairing["state"], pairing["theirs"]["meanings"]["en"]) == ("accepted", "volcano")
    # Nothing changes before the learner says so.
    assert (await _word(api, auth, deck, word_id))["kb_entity_id"] is None

    assert await _pair(api, auth, word_id, pairing["theirs"]["kb_entity_id"]) == 204
    word = await _word(api, auth, deck, word_id)
    assert word["kb_entity_id"] == pairing["theirs"]["kb_entity_id"]
    assert word["meanings"] == {"cs": "sopka, vulkán", "en": "volcano"}
    assert await _pairings(api, auth) == []


async def test_the_proposal_says_nothing_about_the_learner(api, register, own_deck, kanjibase, suggesting):
    auth = await register("student")
    me = (await api.get("/auth/me", headers=auth)).json()
    await _add(api, auth, await own_deck(auth))
    await suggesting()
    [proposal] = await _proposals(kanjibase)
    sent = (await kanjibase.client.get(f"/proposals/{proposal['id']}", headers=kanjibase.reviewer)).text
    assert "火山" in sent
    for personal in (me["id"], me["username"], me["display_name"]):
        assert personal not in sent


async def test_keeping_ones_own_text_only_links(api, register, own_deck, kanjibase, suggesting):
    auth = await register("student")
    deck = await own_deck(auth)
    word_id = await _add(api, auth, deck, meaning="moje")
    # Written otherwise in KanjiBase, so whose text the word keeps shows.
    entity = await kanjibase.add(kanji="火", tango="<火山><かざん>", meaning={"cs": "sopka"})
    # KanjiBase got it meanwhile: it is not suggested again.
    await suggesting()
    assert await _states(api, auth) == ["accepted"]
    assert len(await _proposals(kanjibase)) == 1
    assert await _pair(api, auth, word_id, entity, "keep") == 204
    word = await _word(api, auth, deck, word_id)
    # The learner's own, its reading split over the kanji when it was added.
    assert (word["kb_entity_id"], word["meanings"], word["tango_raw"]) == (entity, {"cs": "moje"}, "火<か>山<ざん>")


async def test_a_rejected_word_stays_and_can_be_left_alone(api, register, own_deck, kanjibase, suggesting):
    auth = await register("student")
    deck = await own_deck(auth)
    word_id = await _add(api, auth, deck)
    await suggesting()
    [proposal] = await _proposals(kanjibase)
    rejected = await kanjibase.client.post(
        f"/proposals/{proposal['id']}/reject", json={"reason": "no"}, headers=kanjibase.reviewer
    )
    assert rejected.status_code == 200, rejected.text
    await suggesting()
    assert await _states(api, auth) == ["rejected"]
    assert await _pair(api, auth, word_id, None) == 204
    assert await _pairings(api, auth) == []
    assert (await _word(api, auth, deck, word_id))["kb_entity_id"] is None


async def test_one_word_is_suggested_once(api, register, own_deck, kanjibase, suggesting):
    from sqlalchemy import update

    from app.db.models import WordProposal, WordProposalState
    from app.db.session import session_scope

    first, second = await register("student"), await register("student")
    await _add(api, first, await own_deck(first))
    await suggesting()
    # The answer to the first round got lost, and another learner meets the same word.
    async with session_scope() as session:
        await session.execute(update(WordProposal).values(state=WordProposalState.queued, proposal_id=None))
    await _add(api, second, await own_deck(second))
    await suggesting()
    [proposal] = await _proposals(kanjibase)
    await _merge(kanjibase, proposal["id"])
    await suggesting()
    assert (await _states(api, first), await _states(api, second)) == (["accepted"], ["accepted"])


async def test_what_does_not_fit_today_waits(api, register, own_deck, kanjibase, suggesting, monkeypatch):
    from app.core.config import get_settings
    from kanjibase.core.config import get_settings as kanjibase_settings

    monkeypatch.setattr(get_settings(), "word_proposals_per_day", 1)
    auth, other = await register("student"), await register("student")
    deck = await own_deck(auth)
    await _add(api, auth, deck)
    await _add(api, auth, deck, "犬<いぬ>", "pes")
    await suggesting()
    assert len(await _proposals(kanjibase)) == 1
    # KanjiBase's own limit: the words stay queued, and go once there is room.
    monkeypatch.setattr(kanjibase_settings(), "contributor_open_proposals", 1)
    await _add(api, other, await own_deck(other), "猫<ねこ>", "kočka")
    await suggesting()
    assert len(await _proposals(kanjibase)) == 1
    assert await _states(api, other) == ["waiting"]
    monkeypatch.setattr(kanjibase_settings(), "contributor_open_proposals", 50)
    await suggesting()
    assert len(await _proposals(kanjibase)) == 2


async def test_a_word_kanjibase_will_not_take_does_not_stop_the_others(api, register, own_deck, kanjibase, suggesting):
    auth = await register("student")
    deck = await own_deck(auth)
    await _add(api, auth, deck, language="xx", meaning="vulkan")  # no language of KanjiBase
    await _add(api, auth, deck, "犬<いぬ>", "pes")
    await suggesting()
    assert await _states(api, auth) == ["rejected", "waiting"]
    assert len(await _proposals(kanjibase)) == 1


async def test_without_an_account_nothing_is_suggested(api, register, own_deck, kanjibase):
    auth = await register("student")
    await _add(api, auth, await own_deck(auth))
    assert (await api.get("/words/pairings", headers=auth)).json() == {"can_propose": False, "words": []}


async def test_a_word_chosen_while_kanjibase_was_down_is_asked_about_later(
    api, register, own_deck, kanjibase, suggesting, monkeypatch
):
    from app.services import kanjibase_words
    from app.services.library_sync import KanjiBaseClient

    entity = await kanjibase.add(kanji="火", tango="火<か>山<ざん>", meaning={"cs": "sopka"})
    auth = await register("student")
    deck = await own_deck(auth)
    with monkeypatch.context() as down:
        down.setattr(kanjibase_words, "client_for", lambda settings: KanjiBaseClient("http://127.0.0.1:1"))
        word_id = await _add(api, auth, deck, kb_entity_id=entity)
        assert await _states(api, auth) == ["waiting"]
        assert await _pair(api, auth, word_id, entity) == 503
    assert await _states(api, auth) == ["accepted"]


async def test_linking_keeps_what_was_learned_and_the_star(api, register, own_deck, kanjibase, classroom):
    entity = await kanjibase.add(kanji="火", tango="火<か>山<ざん>", meaning={"cs": "sopka"})
    owner, classmate = classroom["teacher"], classroom["student"]
    deck = await own_deck(owner)
    word_id = await _add(api, owner, deck)
    put = await api.put(f"/classrooms/{classroom['id']}/decks/{deck}", headers=owner)
    assert put.status_code == 204, put.text

    now = datetime.now(timezone.utc).isoformat()
    for auth in (owner, classmate):
        await _sync(api, auth, {
            "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": deck, "mode": "tango_to_reading",
            "meaning_language": "cs", "started_at": now, "completed_at": now,
            "answers": [{"vocab_id": word_id, "text": "かざん"}],
        })
        await _sync(api, auth, {
            "op_id": str(uuid.uuid4()), "kind": "favourite.set", "item": f"word:{word_id}",
            "starred": True, "changed_at": now,
        })

    async def known(auth) -> list[tuple]:
        states = (await api.get("/schedule", headers=auth)).json()["states"]
        return [(one["item"], one["skill"], one["reviews"], one["stability"]) for one in states]

    async def words_met(auth) -> dict:
        return (await api.get("/stats/me", params={"days": 0}, headers=auth)).json()

    before = {id(auth): (await known(auth), await words_met(auth)) for auth in (owner, classmate)}
    assert await _pair(api, owner, word_id, entity) == 204
    for auth in (owner, classmate):
        states, stats = before[id(auth)]
        assert states and await known(auth) == [(f"word:{entity}", *rest) for _, *rest in states]
        stars = (await api.get("/favourites", headers=auth)).json()["favourites"]
        assert [(one["item"], one["starred"]) for one in stars] == [(f"word:{entity}", True)]
        assert (await words_met(auth))["totals"] == stats["totals"]


async def test_only_ones_own_unlinked_word_can_be_linked(api, register, own_deck, kanjibase):
    entity = await kanjibase.add(kanji="火", tango="火<か>山<ざん>", meaning={"cs": "sopka"})
    auth, other = await register("student"), await register("student")
    word_id = await _add(api, auth, await own_deck(auth))
    assert await _pair(api, other, word_id, entity) == 400
    assert await _pair(api, auth, word_id, str(uuid.uuid4())) == 400
    assert await _pair(api, auth, word_id, entity) == 204
    assert await _pair(api, auth, word_id, entity) == 400


async def test_a_device_cannot_name_its_word_as_another_one_to_take_over_what_others_learned(
    api, register, own_deck, kanjibase
):
    volcano = await kanjibase.add(kanji="火", tango="火<か>山<ざん>", meaning={"cs": "sopka"})
    dog = await kanjibase.add(kanji="犬", tango="犬<いぬ>", meaning={"cs": "pes"})
    victim, attacker = await register("student"), await register("student")
    star = {
        "op_id": str(uuid.uuid4()), "kind": "favourite.set", "item": f"word:{volcano}",
        "starred": True, "changed_at": datetime.now(timezone.utc).isoformat(),
    }
    await _sync(api, victim, star)

    # The name of a word is ``word:<KanjiBase id>``, or its own id until it is linked.
    word_id = await _add(api, attacker, await own_deck(attacker), "猫<ねこ>", "kočka", word_id=volcano)
    assert word_id != volcano
    await _pair(api, attacker, volcano, dog)
    assert await _pair(api, attacker, word_id, dog) == 204

    stars = (await api.get("/favourites", headers=victim)).json()["favourites"]
    assert [(one["item"], one["starred"]) for one in stars] == [(f"word:{volcano}", True)]
