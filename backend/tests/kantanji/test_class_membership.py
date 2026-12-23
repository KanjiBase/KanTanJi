"""Who sees what of a class: its teacher, its students, and a teacher who is one of them."""

from __future__ import annotations

import pytest


@pytest.fixture
async def attended(api, register, classroom):
    """A teacher with a class of their own who has joined a colleague's."""
    colleague = await register("teacher")
    own = (await api.post("/classrooms", json={"name": "Own"}, headers=colleague)).json()
    detail = (await api.get(f"/classrooms/{classroom['id']}", headers=classroom["teacher"])).json()
    joined = await api.post("/classrooms/join", json={"join_code": detail["join_code"]}, headers=colleague)
    assert joined.status_code == 200, joined.text
    return {"id": classroom["id"], "own": own["id"], "teacher": classroom["teacher"], "auth": colleague}


async def _homework(api, auth, room_id: str, title: str) -> dict:
    test = await api.post(
        "/tests",
        json={
            "title": f"Test of {title}",
            "classroom_ids": [room_id],
            "results_shown": "after_submit",
            "questions": [{"answer_type": "text", "prompt": "一", "expected_text": "secret-key"}],
        },
        headers=auth,
    )
    assert test.status_code == 201, test.text
    made = await api.post(
        "/assignments",
        json={"classroom_ids": [room_id], "title": title, "kind": "test", "test_id": test.json()["id"]},
        headers=auth,
    )
    assert made.status_code == 201, made.text
    return made.json()


async def test_only_the_teacher_is_told_who_is_in_the_class(api, classroom):
    path = f"/classrooms/{classroom['id']}"
    seen = (await api.get(path, headers=classroom["student"])).json()
    assert seen["members"] == []
    assert seen["member_count"] == 1
    assert len((await api.get(path, headers=classroom["teacher"])).json()["members"]) == 1


async def test_a_teacher_sees_the_classes_they_joined_besides_their_own(api, attended):
    rooms = (await api.get("/classrooms", headers=attended["auth"])).json()["classrooms"]
    codes = {room["id"]: room["join_code"] for room in rooms}
    assert set(codes) == {attended["own"], attended["id"]}
    assert codes[attended["own"]]
    assert codes[attended["id"]] is None

    detail = (await api.get(f"/classrooms/{attended['id']}", headers=attended["auth"])).json()
    assert detail["members"] == [] and detail["join_code"] is None


async def test_a_teacher_cannot_change_a_class_they_only_joined(api, attended):
    path = f"/classrooms/{attended['id']}"
    auth = attended["auth"]
    assert (await api.patch(path, json={"name": "Mine"}, headers=auth)).status_code == 404
    assert (await api.post(f"{path}/units", json={"title": "Mine"}, headers=auth)).status_code == 404
    assert (await api.delete(path, headers=auth)).status_code == 404


async def test_homework_is_the_teachers_or_the_students_by_class_not_by_role(api, attended):
    await _homework(api, attended["auth"], attended["own"], "set by me")
    theirs = await _homework(api, attended["teacher"], attended["id"], "set for me")

    answer = await api.get("/assignments", headers=attended["auth"])
    by_title = {item["title"]: item for item in answer.json()["assignments"]}
    assert set(by_title) == {"set by me", "set for me"}
    assert by_title["set by me"]["submissions"] == []
    # A classmate's results are for the class's teacher alone.
    assert by_title["set for me"]["submissions"] is None
    assert by_title["set for me"]["class_size"] is None

    started = await api.post(f"/assignments/{theirs['id']}/attempts", headers=attended["auth"])
    assert started.status_code == 201, started.text
    available = await api.get("/tests/available", headers=attended["auth"])
    assert [test["title"] for test in available.json()] == ["Test of set for me"]
    assert "secret-key" not in started.text + available.text

    only = await api.get("/assignments", params={"classroom_id": attended["id"]}, headers=attended["auth"])
    assert [item["title"] for item in only.json()["assignments"]] == ["set for me"]


async def test_a_teacher_can_leave_a_class_they_joined(api, attended):
    left = await api.delete(f"/classrooms/{attended['id']}/leave", headers=attended["auth"])
    assert left.status_code == 204
    rooms = (await api.get("/classrooms", headers=attended["auth"])).json()["classrooms"]
    assert [room["id"] for room in rooms] == [attended["own"]]
