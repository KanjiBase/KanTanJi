"""What the KanTanJi tests that go through the API share."""

from __future__ import annotations

import uuid

import httpx
import pytest


@pytest.fixture
async def api(monkeypatch):
    monkeypatch.setenv("KANTANJI_LIBRARY_SYNC_ENABLED", "false")
    from app.core.config import get_settings
    from app.main import create_app
    from common import db

    get_settings.cache_clear()
    await db.dispose_all()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test/api/v1"
    ) as client:
        yield client
    await db.dispose_all()
    get_settings.cache_clear()


@pytest.fixture
def register(api):
    """Makes an account of a role and returns its authorisation header."""

    async def make(role: str) -> dict:
        response = await api.post(
            "/auth/register",
            json={"username": f"{role}_{uuid.uuid4().hex[:8]}", "password": "password123", "role": role},
        )
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return make


@pytest.fixture
async def classroom(api, register):
    teacher, student = await register("teacher"), await register("student")
    room = (await api.post("/classrooms", json={"name": "Class"}, headers=teacher)).json()
    joined = await api.post("/classrooms/join", json={"join_code": room["join_code"]}, headers=student)
    assert joined.status_code == 200, joined.text
    return {"id": room["id"], "teacher": teacher, "student": student}
