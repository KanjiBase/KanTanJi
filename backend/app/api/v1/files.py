"""The files of a class, for its teacher to manage and its students to open."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.api.deps import ClassFileServiceDep, CurrentUserDep, SessionDep, SettingsDep, TeacherDep
from app.models.class_file import ClassFile, ClassFiles, FileLink
from app.services.class_file_service import ClassFileError
from app.services.class_file_types import opens_in_browser

router = APIRouter(tags=["class files"])


class ChangeFileRequest(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    always_available: bool | None = None


def _failed(exc: ClassFileError) -> HTTPException:
    message = str(exc)
    code = status.HTTP_404_NOT_FOUND if "was not found" in message else status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=code, detail=message)


@router.get("/classrooms/{classroom_id}/files", response_model=ClassFiles)
async def list_files(classroom_id: str, files: ClassFileServiceDep, user: CurrentUserDep) -> ClassFiles:
    """A student gets those always available and those in what is open to them."""
    try:
        return await files.list(classroom_id, user)
    except ClassFileError as exc:
        raise _failed(exc) from exc


@router.post("/classrooms/{classroom_id}/files", response_model=ClassFile, status_code=status.HTTP_201_CREATED)
async def upload_file(
    classroom_id: str,
    file: Annotated[UploadFile, File()],
    files: ClassFileServiceDep,
    session: SessionDep,
    settings: SettingsDep,
    teacher: TeacherDep,
) -> ClassFile:
    # One byte more than allowed says it is too large without reading the rest.
    raw = await file.read(settings.class_file_max_bytes + 1)
    try:
        added = await files.add(classroom_id, teacher, file.filename or "", raw)
    except ClassFileError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return added


@router.patch("/classrooms/{classroom_id}/files/{file_id}", response_model=ClassFiles)
async def change_file(
    classroom_id: str,
    file_id: str,
    payload: ChangeFileRequest,
    files: ClassFileServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> ClassFiles:
    try:
        changed = await files.change(
            classroom_id, file_id, teacher, name=payload.name, always_available=payload.always_available
        )
    except ClassFileError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return changed


@router.delete("/classrooms/{classroom_id}/files/{file_id}", response_model=ClassFiles)
async def delete_file(
    classroom_id: str, file_id: str, files: ClassFileServiceDep, session: SessionDep, teacher: TeacherDep
) -> ClassFiles:
    """With the steps of the plan that show it."""
    try:
        left = await files.delete(classroom_id, file_id, teacher)
    except ClassFileError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return left


@router.get("/files/{file_id}/link", response_model=FileLink)
async def file_link(file_id: str, files: ClassFileServiceDep, user: CurrentUserDep) -> FileLink:
    """An address that opens the file without signing in, for a few minutes."""
    try:
        return await files.link(file_id, user)
    except ClassFileError as exc:
        raise _failed(exc) from exc


@router.get("/files/{file_id}/content", response_class=FileResponse)
async def file_content(file_id: str, token: str, files: ClassFileServiceDep) -> FileResponse:
    try:
        content = await files.content(file_id, token)
    except ClassFileError as exc:
        code = status.HTTP_404_NOT_FOUND if "was not found" in str(exc) else status.HTTP_403_FORBIDDEN
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return FileResponse(
        content.path,
        media_type=content.mime,
        filename=content.name,
        content_disposition_type="inline" if opens_in_browser(content.mime) else "attachment",
        headers={
            "X-Content-Type-Options": "nosniff",
            # No ``sandbox``: browsers refuse to show a PDF in one.
            "Content-Security-Policy": "default-src 'none'; img-src 'self'; media-src 'self'; object-src 'self'; style-src 'unsafe-inline'",
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "no-referrer",
        },
    )
