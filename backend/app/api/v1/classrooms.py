"""Classrooms: teachers run them, students join them with a code."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import (
    ClassFileServiceDep,
    ClassroomServiceDep,
    CopyClassServiceDep,
    CurrentUserDep,
    CurriculumServiceDep,
    SessionDep,
    TeacherDep,
)
from app.models.classroom import Classroom, ClassroomDetail
from app.schemas.classroom import (
    ClassroomListResponse,
    CreateClassroomRequest,
    JoinClassroomRequest,
    PublicClassListResponse,
    StartRequest,
    UpdateClassroomRequest,
)
from app.schemas.copy_class import CopyClassRequest, CopyPlan, CopyPreviewRequest
from app.services.classroom_service import ClassroomError
from app.services.copy_class_service import CopyClassError
from app.services.curriculum_service import CurriculumError

router = APIRouter(prefix="/classrooms", tags=["classrooms"])


def _failed(exc: ClassroomError | CopyClassError | CurriculumError) -> HTTPException:
    # "Not found" and "not yours" deliberately look the same from outside.
    message = str(exc)
    code = (
        status.HTTP_404_NOT_FOUND
        if "was not found" in message
        else status.HTTP_400_BAD_REQUEST
    )
    return HTTPException(status_code=code, detail=message)


@router.get("", response_model=ClassroomListResponse)
async def list_classrooms(
    classrooms: ClassroomServiceDep, user: CurrentUserDep
) -> ClassroomListResponse:
    """Classes you teach and classes you have joined."""
    return ClassroomListResponse(classrooms=await classrooms.list_for(user))


@router.post("", response_model=Classroom, status_code=status.HTTP_201_CREATED)
async def create_classroom(
    payload: CreateClassroomRequest,
    classrooms: ClassroomServiceDep,
    curricula: CurriculumServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Classroom:
    """An empty class, or with a plan one whose units are made already."""
    try:
        classroom = await classrooms.create(
            teacher,
            name=payload.name,
            description=payload.description,
            meaning_language=payload.meaning_language,
        )
        if payload.ordering:
            await curricula.set_ordering(classroom.id, teacher, payload.ordering)
        if payload.plan:
            await curricula.build(classroom.id, teacher, payload.plan)
        if payload.ordering or payload.plan:
            classroom = await classrooms.one(classroom.id, teacher)
    except (ClassroomError, CurriculumError) as exc:
        raise _failed(exc) from exc
    await session.commit()
    return classroom


@router.post("/join", response_model=Classroom)
async def join_classroom(
    payload: JoinClassroomRequest,
    classrooms: ClassroomServiceDep,
    session: SessionDep,
    user: CurrentUserDep,
) -> Classroom:
    try:
        classroom = await classrooms.join(user, payload.join_code)
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return classroom


@router.get("/public", response_model=PublicClassListResponse)
async def list_public_classes(classrooms: ClassroomServiceDep, user: CurrentUserDep) -> PublicClassListResponse:
    """The class of each course, for anyone to join without a code."""
    return PublicClassListResponse(classrooms=await classrooms.public(user))


@router.post("/{classroom_id}/enrol", response_model=Classroom)
async def enrol_in_public_class(
    classroom_id: str, classrooms: ClassroomServiceDep, session: SessionDep, user: CurrentUserDep
) -> Classroom:
    try:
        classroom = await classrooms.enrol(user, classroom_id)
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return classroom


@router.put("/{classroom_id}/start", response_model=Classroom)
async def set_start(
    classroom_id: str,
    payload: StartRequest,
    classrooms: ClassroomServiceDep,
    session: SessionDep,
    user: CurrentUserDep,
) -> Classroom:
    """Where you start in a public class; the units before count as done."""
    try:
        classroom = await classrooms.set_start(classroom_id, user, payload.unit_id, character=payload.character)
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return classroom


@router.post("/{classroom_id}/copy/preview", response_model=CopyPlan)
async def preview_class_copy(
    classroom_id: str, payload: CopyPreviewRequest, copies: CopyClassServiceDep, teacher: TeacherDep
) -> CopyPlan:
    """The dates a copy would have. Nothing is written."""
    try:
        return await copies.preview(classroom_id, teacher, payload)
    except CopyClassError as exc:
        raise _failed(exc) from exc


@router.post("/{classroom_id}/copy", response_model=Classroom, status_code=status.HTTP_201_CREATED)
async def copy_class(
    classroom_id: str,
    payload: CopyClassRequest,
    copies: CopyClassServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Classroom:
    """A new class with the same curriculum, homework and tests on the dates
    given, without its students or their results."""
    try:
        classroom = await copies.copy(classroom_id, teacher, payload)
    except CopyClassError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return classroom


@router.get("/{classroom_id}", response_model=ClassroomDetail)
async def get_classroom(
    classroom_id: str, classrooms: ClassroomServiceDep, user: CurrentUserDep
) -> ClassroomDetail:
    try:
        return await classrooms.detail(classroom_id, user)
    except ClassroomError as exc:
        raise _failed(exc) from exc


@router.patch("/{classroom_id}", response_model=Classroom)
async def update_classroom(
    classroom_id: str,
    payload: UpdateClassroomRequest,
    classrooms: ClassroomServiceDep,
    curricula: CurriculumServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Classroom:
    try:
        if payload.ordering:
            await curricula.set_ordering(classroom_id, teacher, payload.ordering)
        classroom = await classrooms.update(
            classroom_id,
            teacher,
            name=payload.name,
            description=payload.description,
            archived=payload.archived,
            meaning_language=payload.meaning_language,
            regenerate_code=payload.regenerate_code,
        )
    except (ClassroomError, CurriculumError) as exc:
        raise _failed(exc) from exc
    await session.commit()
    return classroom


@router.delete("/{classroom_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_classroom(
    classroom_id: str,
    classrooms: ClassroomServiceDep,
    files: ClassFileServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Response:
    digests = await files.digests_of(classroom_id)
    try:
        await classrooms.delete(classroom_id, teacher)
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await files.forget(digests)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{classroom_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_classroom(
    classroom_id: str,
    classrooms: ClassroomServiceDep,
    session: SessionDep,
    user: CurrentUserDep,
) -> Response:
    try:
        await classrooms.leave(classroom_id, user)
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{classroom_id}/members/{student_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def remove_member(
    classroom_id: str,
    student_id: str,
    classrooms: ClassroomServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Response:
    try:
        await classrooms.remove_member(classroom_id, teacher, student_id)
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{classroom_id}/decks/{deck_id}", status_code=status.HTTP_204_NO_CONTENT)
async def share_deck(
    classroom_id: str,
    deck_id: str,
    classrooms: ClassroomServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Response:
    """Give the whole class access to one of your decks."""
    try:
        await classrooms.share_deck(classroom_id, teacher, deck_id)
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{classroom_id}/decks/{deck_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unshare_deck(
    classroom_id: str,
    deck_id: str,
    classrooms: ClassroomServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Response:
    try:
        await classrooms.unshare_deck(classroom_id, teacher, deck_id)
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
