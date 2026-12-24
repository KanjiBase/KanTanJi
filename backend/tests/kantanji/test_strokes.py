"""How kanji are written, for the drawing exercise. No database is needed."""

from __future__ import annotations

import httpx
import pytest

from app.main import create_app


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://test/api/v1") as client:
        yield client


async def test_the_strokes_of_the_characters_asked_for(client):
    response = await client.get("/strokes", params={"characters": "学十学あx"})
    assert response.status_code == 200, response.text
    characters = response.json()["characters"]
    assert list(characters)[:2] == ["学", "十"] and "x" not in characters
    assert len(characters["学"]["strokes"]) == len(characters["学"]["medians"]) == 8
    assert characters["十"]["medians"][0][0] == [103, 442]


@pytest.mark.parametrize("characters", ["", "学" * 101])
async def test_a_request_is_of_a_hundred_at_most(client, characters):
    assert (await client.get("/strokes", params={"characters": characters})).status_code == 422


async def test_the_licence_goes_with_the_data(client):
    response = await client.get("/strokes/licence")
    assert response.status_code == 200 and response.json()["text"].startswith("ARPHIC PUBLIC LICENSE")
