"""Downloads are published per language, once enough of an ordering is translated."""

from __future__ import annotations

from conftest import ANON
from test_publishing import course, stub_slow_generators
from test_translation_workflow import _text

from kanjibase.core.config import Settings
from kanjibase.services.publishing import publish_once

import pytest


DATA = "http://test/data"


async def _ids(client) -> dict[str, str]:
    one = (await client.get("/kanji/一")).json()
    two = (await client.get("/kanji/二")).json()
    words = {w["data"]["tango"]: w["id"] for w in one["vocab"]}
    collection = (await client.get("/catalog")).json()["collections"][0]["id"]
    return {
        "一": one["kanji"]["id"],
        "二": two["kanji"]["id"],
        "いち": words["一<いち>"],
        "いちに": words["一<いち>二<に>"],
        "course": collection,
    }


async def _add_croatian(client, reviewer_headers, texts: list[dict]) -> None:
    changes = [_text("create", {"lang": "hr", **t}) for t in texts]
    proposal = await client.post("/proposals", json={"changes": changes}, headers=ANON)
    assert proposal.status_code == 201, proposal.text
    merged = await client.post(f"/proposals/{proposal.json()['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text


def _coverage(status: dict, language: str) -> dict:
    return next(c for c in status["current"]["coverage"] if c["language"] == language)


async def test_an_ordering_is_published_in_a_language_once_it_is_translated_enough(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    ids = await _ids(client)
    # Three of its four kanji and words, and only the first section's name.
    await _add_croatian(
        client,
        reviewer_headers,
        [
            {"target_type": "collection", "target_id": ids["course"], "name": "Japanski tečaj",
             "lessons": [{"key": "1", "name": "Lekcija 1"}]},
            {"target_type": "kanji", "target_id": ids["一"], "meaning": "jedan"},
            {"target_type": "kanji", "target_id": ids["二"], "meaning": "dva"},
            {"target_type": "vocab", "target_id": ids["いち"], "meaning": "jedan"},
        ],
    )
    assert await publish_once(settings)

    assert (await client.get(f"{DATA}/hr/japonsky-kurz/json")).status_code == 404
    assert (await client.get(f"{DATA}/cs/japonsky-kurz/json")).status_code == 200
    status = (await client.get("/publishing")).json()
    assert status["threshold"] == 80
    assert _coverage(status, "hr") | {"id": None} == {
        "id": None, "name": "Japonský kurz", "language": "hr", "percent": 75.0, "published": False, "reason": "coverage", "unnamed_sections": ["2"]
    }
    assert _coverage(status, "en")["reason"] == "name", "no English name: nothing to publish in English"
    assert _coverage(status, "cs")["published"] is True
    catalogue = (await client.get("/catalog", params={"language": "hr"})).json()
    [entry] = catalogue["collections"]
    assert catalogue["language"] == "hr" and catalogue["threshold"] == 80
    assert entry["name"] == "Japanski tečaj" and entry["primary_name"] == "Japonský kurz"
    assert entry["coverage"] == 75.0 and entry["published"] is False and entry["downloads"] == {}
    assert entry["languages"] == ["cs"]
    assert [lesson["name"] for lesson in entry["lessons"]] == ["Lekcija 1", None]

    await _add_croatian(client, reviewer_headers, [{"target_type": "vocab", "target_id": ids["いちに"], "meaning": "dvanaest"}])
    assert await publish_once(settings)

    # The same link as in Czech, under the language; the content all Croatian.
    deck = (await client.get(f"{DATA}/hr/japonsky-kurz/json")).json()
    assert {w["imi"] for k in deck for w in k["vocab"]} == {"jedan", "dvanaest"}
    assert (await client.get(f"{DATA}/hr/japonsky-kurz/lekce-1/json")).status_code == 200
    assert (await client.get(f"{DATA}/hr/japonsky-kurz/lekce-2/json")).status_code == 404, "no Croatian name"
    czech = (await client.get(f"{DATA}/cs/japonsky-kurz/json")).json()
    assert {w["imi"] for k in czech for w in k["vocab"]} == {"jedna", "dvanáct"}
    catalogue = (await client.get("/catalog", params={"language": "hr"})).json()
    [entry] = catalogue["collections"]
    assert entry["published"] is True and entry["languages"] == ["cs", "hr"]
    assert entry["downloads"]["json"]["url"] == "/data/hr/japonsky-kurz/json"
    assert entry["lessons"][0]["downloads"]["json"]["url"] == "/data/hr/japonsky-kurz/lekce-1/json"
    assert entry["lessons"][1]["downloads"] == {}
    assert (await client.get(f"{DATA}/en/japonsky-kurz/json")).status_code == 404
    assert (await client.get(f"{DATA}/de/japonsky-kurz/json")).status_code == 404


async def test_the_threshold_is_a_setting(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    monkeypatch.setattr(settings, "publish_min_coverage", 0.0)
    await course(client, reviewer_headers)
    ids = await _ids(client)
    await _add_croatian(client, reviewer_headers, [{"target_type": "collection", "target_id": ids["course"], "name": "Tečaj"}])
    assert await publish_once(settings)
    # Published, but nothing in it has Croatian text: no files to offer.
    catalogue = (await client.get("/catalog", params={"language": "hr"})).json()
    assert catalogue["collections"][0]["coverage"] == 0.0 and catalogue["collections"][0]["downloads"] == {}


async def test_the_catalogue_refuses_an_unknown_language(client, reviewer_headers):
    await course(client, reviewer_headers)
    assert (await client.get("/catalog", params={"language": "de"})).status_code == 422


@pytest.mark.parametrize("value", [-1, 101])
def test_the_threshold_is_a_percentage(value):
    with pytest.raises(ValueError):
        Settings(publish_min_coverage=value)


async def test_links_from_before_languages_move_to_the_primary_language(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    for old, new in (("japonsky-kurz/anki", "cs/japonsky-kurz/anki"), ("japonsky-kurz/lekce-1/html/一", "cs/japonsky-kurz/lekce-1/html/%E4%B8%80")):
        moved = await client.get(f"http://test/data/{old}")
        assert moved.status_code == 301 and moved.headers["location"] == f"/data/{new}", (old, moved.headers)
        assert (await client.get(f"http://test{moved.headers['location']}")).status_code == 200


async def test_a_publication_from_before_languages_serves_the_primary_language(client, reviewer_headers, settings, monkeypatch):
    """Until the first build after an upgrade swaps in, the live publication
    is one whose orderings have no language: it holds the primary language's files."""
    from sqlalchemy import select

    from kanjibase.db.models import Publication
    from kanjibase.db.session import session_scope

    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    async with session_scope() as session:
        publication = (await session.execute(select(Publication))).scalar_one()
        orderings = [{k: v for k, v in o.items() if k != "language"} for o in publication.manifest["orderings"] if o["language"] == "cs"]
        publication.manifest = {**publication.manifest, "orderings": orderings}

    assert (await client.get(f"{DATA}/cs/japonsky-kurz/anki")).status_code == 200
    moved = await client.get(f"{DATA}/japonsky-kurz/anki")
    assert moved.status_code == 301 and moved.headers["location"] == "/data/cs/japonsky-kurz/anki"
    assert (await client.get(f"{DATA}/hr/japonsky-kurz/anki")).status_code == 404
    catalogue = (await client.get("/catalog")).json()
    assert catalogue["collections"][0]["downloads"]["anki"]["url"] == "/data/cs/japonsky-kurz/anki"
