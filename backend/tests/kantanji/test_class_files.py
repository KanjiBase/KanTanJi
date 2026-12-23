"""Handouts, passages to read, and steps students mark as done.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import io
import os
import uuid
import zipfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

PDF = b"%PDF-1.4 numbers"


OFFICE = "application/vnd.openxmlformats-officedocument."


def office(
    main: str, *types: str, link: str = "officeDocument", to: str | None = None, prolog: str = "",
    packed: int = zipfile.ZIP_DEFLATED,
) -> bytes:
    """A file whose main part, and others, are declared to be of these types,
    with a link of a type, perhaps to somewhere outside."""
    raw = io.BytesIO()
    outside = f' TargetMode="External" Target="{to}"' if to else ""
    with zipfile.ZipFile(raw, "w", packed) as archive:
        parts = "".join(f'<Override PartName="/p{at}" ContentType="{kind}"/>' for at, kind in enumerate((main, *types)))
        archive.writestr("[Content_Types].xml", f'<?xml version="1.0"?>{prolog}<Types>{parts}</Types>')
        archive.writestr("_rels/.rels", f'<Relationships><Relationship Type="http://x/{link}"{outside}/></Relationships>')
    return raw.getvalue()


WORD = OFFICE + "wordprocessingml.document.main+xml"


async def _upload(api, room: dict, raw: bytes = PDF, name: str = "numbers.pdf", who: str = "teacher"):
    return await api.post(f"/classrooms/{room['id']}/files", files={"file": (name, raw)}, headers=room[who])


async def _names(api, room: dict, auth: dict) -> list[str]:
    response = await api.get(f"/classrooms/{room['id']}/files", headers=auth)
    assert response.status_code == 200, response.text
    return [file["name"] for file in response.json()["files"]]


async def _opens(api, file_id: str, auth: dict, raw: bytes = PDF) -> bool:
    response = await api.get(f"/files/{file_id}/link", headers=auth)
    if response.status_code == 404:
        return False
    assert response.status_code == 200, response.text
    return (await api.get(response.json()["path"])).content == raw


async def _mark(api, auth: dict, step_id: str, done: bool = True) -> dict:
    operation = {"op_id": str(uuid.uuid4()), "kind": "step.marked", "step_id": step_id, "done": done}
    response = await api.post("/sync", json={"operations": [operation]}, headers=auth)
    return response.json()["results"][0]


async def _items(api, room: dict, who: str = "student") -> list[dict]:
    response = await api.get(f"/classrooms/{room['id']}/curriculum", headers=room[who])
    return [step for unit in response.json()["units"] for step in unit["items"]]


def _stored() -> list[Path]:
    return [path for path in Path(os.environ["KANTANJI_CLASS_FILES_DIR"]).rglob("*") if path.is_file()]


async def test_a_file_opens_only_to_whom_the_plan_has_opened_it(api, classroom, register, plan):
    file = (await _upload(api, classroom)).json()
    assert (file["name"], file["mime"], file["size"]) == ("numbers.pdf", "application/pdf", len(PDF))
    stranger, student = await register("student"), classroom["student"]
    await register("teacher")
    assert await _names(api, classroom, classroom["teacher"]) == ["numbers.pdf"]
    assert (await api.get(f"/classrooms/{classroom['id']}/files", headers=stranger)).status_code == 404

    # Not in the plan yet, then in a unit that is closed, then in one that is open.
    assert await _names(api, classroom, student) == [] and not await _opens(api, file["id"], student)
    step = {"kind": "file", "file_id": file["id"]}
    await plan(classroom, {"title": "Later", "opening": "later", "items": [step]})
    assert await _names(api, classroom, student) == [] and not await _opens(api, file["id"], student)
    assert await _items(api, classroom) == []
    await plan(classroom, {"title": "Now", "items": [step]})
    assert await _names(api, classroom, student) == ["numbers.pdf"] and await _opens(api, file["id"], student)
    [shown] = await _items(api, classroom)
    assert shown["file"] == {key: file[key] for key in ("id", "name", "mime", "size")}
    assert not await _opens(api, file["id"], stranger)
    assert (await api.get(f"/files/{file['id']}/link")).status_code == 401

    # A step that waits says what it is called, not where it is.
    unit = {"title": "Now", "items": [{**step, "opens_at": "2090-01-01T00:00:00Z"}]}
    await plan(classroom, unit)
    [shown] = await _items(api, classroom)
    assert (shown["title"], shown["is_open"], shown["file"]) == ("numbers.pdf", False, None)
    assert not await _opens(api, file["id"], student)

    path = f"/classrooms/{classroom['id']}/files/{file['id']}"
    changed = await api.patch(path, json={"always_available": True, "name": "a.pdf"}, headers=classroom["teacher"])
    assert changed.status_code == 200, changed.text
    assert await _names(api, classroom, student) == ["a.pdf"] and await _opens(api, file["id"], student)


async def test_links_expire_and_are_for_one_file(api, classroom, monkeypatch):
    from app.services import class_file_service

    teacher = classroom["teacher"]
    one, other = [(await _upload(api, classroom, name=name)).json()["id"] for name in ("1.pdf", "2.pdf")]
    link = (await api.get(f"/files/{one}/link", headers=teacher)).json()["path"]
    token = link.split("token=")[1]
    opened = await api.get(link)
    assert opened.headers["x-content-type-options"] == "nosniff"
    assert opened.headers["content-disposition"].startswith("inline")
    assert (await api.get(f"/files/{other}/content", params={"token": token})).status_code == 403
    # Nor does the link sign anybody in, or a login open files.
    assert (await api.get("/auth/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401
    login = teacher["Authorization"].split()[1]
    assert (await api.get(f"/files/{one}/content", params={"token": login})).status_code == 403

    monkeypatch.setattr(class_file_service, "LINK_SECONDS", -1)
    link = (await api.get(f"/files/{one}/link", headers=teacher)).json()["path"]
    assert (await api.get(link)).status_code == 403


async def test_only_the_teacher_changes_files(api, classroom, register):
    file = (await _upload(api, classroom)).json()
    path = f"/classrooms/{classroom['id']}/files/{file['id']}"
    other = await register("teacher")
    assert (await _upload(api, classroom, who="student")).status_code == 403
    assert (await _upload(api, {**classroom, "teacher": other})).status_code == 404
    for auth, code in ((classroom["student"], 403), (other, 404)):
        assert (await api.patch(path, json={"name": "x"}, headers=auth)).status_code == code
        assert (await api.delete(path, headers=auth)).status_code == code


@pytest.mark.parametrize(
    ("raw", "mime"),
    [
        (PDF, "application/pdf"),
        (b"\x89PNG\r\n\x1a\n...", "image/png"),
        (b"\x00\x00\x00\x20ftypM4A ....", "audio/mp4"),
        (office(WORD), OFFICE + "wordprocessingml.document"),
        (office(OFFICE + "spreadsheetml.sheet.main+xml"), OFFICE + "spreadsheetml.sheet"),
        (office(OFFICE + "presentationml.presentation.main+xml"), OFFICE + "presentationml.presentation"),
        # A macro, whatever its part is called.
        (office(WORD, "application/vnd.ms-office.vbaProject"), None),
        (office("application/vnd.ms-word.document.macroEnabled.main+xml"), None),
        (office(WORD, link="vbaProject"), None),
        (office(WORD, prolog="<!DOCTYPE Types>"), None),
        (office("text/plain"), None),
        # Loaded from elsewhere as soon as it is opened.
        (office(WORD, link="attachedTemplate", to="https://example.org/a.dotm"), None),
        (office(WORD, link="attachedTemplate", to="file://server/a.dotm"), None),
        (office(WORD, link="attachedTemplate", to="file:///C:/a.dotm"), OFFICE + "wordprocessingml.document"),
        (office(WORD, link="hyperlink", to="https://example.org"), OFFICE + "wordprocessingml.document"),
        # Unpacks to more than is worth reading, or in an unusual way.
        (office(WORD, prolog=" " * 5_000_000), None),
        (office(WORD, packed=zipfile.ZIP_BZIP2), None),
        (b"PK\x03\x04 broken", None),
        (b"<svg onload='alert(1)'></svg>", None),
        (b"<html><script>alert(1)</script>", None),
        (b"MZ program", None),
    ],
)
def test_the_type_is_told_by_the_content(raw, mime):
    from app.services.class_file_types import class_file_type

    assert class_file_type(raw) == mime


async def test_wrong_types_and_sizes_are_refused(api, classroom, monkeypatch):
    from app.core.config import get_settings

    refused = await _upload(api, classroom, b"<svg></svg>", "numbers.pdf")
    assert refused.status_code == 400 and "type of file" in refused.json()["detail"]
    assert (await _upload(api, classroom, b"")).status_code == 400
    monkeypatch.setattr(get_settings(), "class_file_max_bytes", 30)
    monkeypatch.setattr(get_settings(), "class_files_quota", 40)
    assert "at most" in (await _upload(api, classroom, PDF + b"x" * 30)).json()["detail"]
    assert (await _upload(api, classroom)).status_code == 201
    # The same content again takes no more room; other content does.
    assert (await _upload(api, classroom, name="again.pdf")).status_code == 201
    full = await _upload(api, classroom, PDF + b"x" * 13)
    assert full.status_code == 400 and "together" in full.json()["detail"]
    assert len(_stored()) == 1


async def test_a_name_keeps_no_folder(api, classroom):
    for given, kept in (("../../etc/x.pdf", "x.pdf"), ("C:\\Users\\me\\y.PDF", "y.PDF")):
        assert (await _upload(api, classroom, name=given)).json()["name"] == kept


async def test_a_name_ends_as_its_type_does(api, classroom):
    file = (await _upload(api, classroom, name="sheet.docm")).json()
    assert file["name"] == "sheet.docm.pdf"
    path = f"/classrooms/{classroom['id']}/files/{file['id']}"
    renamed = await api.patch(path, json={"name": "run.exe"}, headers=classroom["teacher"])
    assert [one["name"] for one in renamed.json()["files"]] == ["run.exe.pdf"]


async def test_content_goes_with_its_teacher(api, classroom):
    await _upload(api, classroom, PDF + uuid.uuid4().bytes)
    assert len(_stored()) == 1
    gone = await api.request("DELETE", "/auth/me", json={"password": "password123"}, headers=classroom["teacher"])
    assert gone.status_code == 204, gone.text
    assert _stored() == []


async def test_content_goes_with_the_last_class_that_has_it(api, classroom, plan):
    teacher = classroom["teacher"]
    # Content no other test's class has.
    raw = PDF + uuid.uuid4().bytes
    file = (await _upload(api, classroom, raw)).json()
    await plan(classroom, {"title": "One", "items": [{"kind": "file", "file_id": file["id"], "title": "Sheet"}]})
    path = f"/classrooms/{classroom['id']}"
    dates = (
        await api.post(f"{path}/copy/preview", json={"mode": "undated", "time_zone": "UTC"}, headers=teacher)
    ).json()
    body = {
        "name": "Copy", "units": [{"id": unit["id"], "opening": "now"} for unit in dates["units"]], "work": [],
    }
    copied = await api.post(f"{path}/copy", json=body, headers=teacher)
    assert copied.status_code == 201, copied.text
    copy = {**classroom, "id": copied.json()["id"]}
    [step] = await _items(api, copy, "teacher")
    assert step["title"] == "Sheet" and step["file"]["id"] != file["id"]

    # Deleting a file takes its steps along, here and not in the copy.
    assert (await api.delete(f"{path}/files/{file['id']}", headers=teacher)).json()["files"] == []
    assert await _items(api, classroom, "teacher") == []
    assert await _opens(api, step["file"]["id"], teacher, raw) and len(_stored()) == 1
    assert (await api.delete(f"/classrooms/{copy['id']}", headers=teacher)).status_code == 204
    assert _stored() == []


async def test_a_file_of_another_class_cannot_be_used(api, classroom):
    teacher = classroom["teacher"]
    other = {**classroom, "id": (await api.post("/classrooms", json={"name": "B"}, headers=teacher)).json()["id"]}
    file = (await _upload(api, other)).json()
    unit = {"title": "One", "items": [{"kind": "file", "file_id": file["id"]}]}
    refused = await api.post(f"/classrooms/{classroom['id']}/units", json=unit, headers=teacher)
    assert refused.status_code == 400 and "file of this class" in refused.json()["detail"]


async def test_what_is_marked_as_done_opens_what_waits_for_it(api, classroom, register, plan):
    student, teacher = classroom["student"], classroom["teacher"]
    curriculum = await plan(classroom, {"title": "One", "items": [
        {"kind": "reading", "title": "Tale", "settings": {"text": "昔々", "mark": True}},
        {"kind": "note", "title": "Just look"},
        {"kind": "note", "title": "Prize", "settings": {"text": "well read"}},
    ]})
    tale, look, prize = [step["id"] for step in curriculum["units"][0]["items"]]
    path = f"/classrooms/{classroom['id']}/steps/{prize}"
    waiting = {"kind": "note", "title": "Prize", "settings": {"text": "well read"}, "after": [{"step_id": tale}]}
    assert (await api.put(path, json=waiting, headers=teacher)).status_code == 200
    # What nobody marks cannot be waited for.
    refused = await api.put(path, json={**waiting, "after": [{"step_id": look}]}, headers=teacher)
    assert refused.status_code == 400

    first, plain, last = await _items(api, classroom)
    assert (first["settings"]["text"], first["done"], first["total"]) == ("昔々", 0, 1)
    assert plain["total"] is None and (last["is_open"], last["settings"]) == (False, {})
    for step_id in (look, prize, str(uuid.uuid4())):
        assert (await _mark(api, student, step_id))["status"] == "rejected"
    assert (await _mark(api, await register("student"), tale))["status"] == "rejected"

    assert (await _mark(api, student, tale))["status"] == "applied"
    first, _, last = await _items(api, classroom)
    assert first["done"] == 1 and last["settings"]["text"] == "well read"
    assert (await _mark(api, student, tale, done=False))["status"] == "applied"
    assert (await _items(api, classroom))[2]["is_open"] is False


async def test_a_reading_needs_its_text(api, classroom):
    for settings in ({}, {"text": "  "}, {"text": "あ" * 5001}):
        unit = {"title": "One", "items": [{"kind": "reading", "settings": settings}]}
        response = await api.post(f"/classrooms/{classroom['id']}/units", json=unit, headers=classroom["teacher"])
        assert response.status_code == 400, response.text
