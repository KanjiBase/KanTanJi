"""Classrooms: teachers run them, students join them with a code."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import ClassroomServiceDep, CurrentUserDep, SessionDep, TeacherDep
from app.models.classroom import Classroom, ClassroomDetail
from app.schemas.classroom import (
    ClassroomListResponse,
    CreateClassroomRequest,
    JoinClassroomRequest,
    SetStudiesRequest,
    UpdateClassroomRequest,
)
from app.services.classroom_service import ClassroomError

router = APIRouter(prefix="/classrooms", tags=["classrooms"])


def _failed(exc: ClassroomError) -> HTTPException:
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
    """Classes you teach, or classes you have joined."""
    return ClassroomListResponse(classrooms=await classrooms.list_for(user))


@router.post("", response_model=Classroom, status_code=status.HTTP_201_CREATED)
async def create_classroom(
    payload: CreateClassroomRequest,
    classrooms: ClassroomServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Classroom:
    try:
        classroom = await classrooms.create(
            teacher,
            name=payload.name,
            description=payload.description,
            meaning_language=payload.meaning_language,
        )
    except ClassroomError as exc:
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
    session: SessionDep,
    teacher: TeacherDep,
) -> Classroom:
    try:
        classroom = await classrooms.update(
            classroom_id,
            teacher,
            name=payload.name,
            description=payload.description,
            archived=payload.archived,
            meaning_language=payload.meaning_language,
            regenerate_code=payload.regenerate_code,
        )
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return classroom


@router.delete("/{classroom_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_classroom(
    classroom_id: str,
    classrooms: ClassroomServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Response:
    try:
        await classrooms.delete(classroom_id, teacher)
    except ClassroomError as exc:
        raise _failed(exc) from exc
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


@router.put("/{classroom_id}/studies", response_model=Classroom)
async def set_studies(
    classroom_id: str,
    payload: SetStudiesRequest,
    classrooms: ClassroomServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Classroom:
    """What the class studies, in order. Your own decks in it are shared with the class."""
    try:
        classroom = await classrooms.set_studies(
            classroom_id, teacher, [(study.deck_id, study.lesson_keys) for study in payload.studies]
        )
    except ClassroomError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return classroom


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
