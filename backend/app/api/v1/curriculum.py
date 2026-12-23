"""A class's curriculum: read by its students, planned by its teacher."""

from __future__ import annotations

from collections.abc import Awaitable

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUserDep, CurriculumServiceDep, SessionDep, TeacherDep
from app.models.curriculum import Curriculum
from app.schemas.curriculum import (
    BuildUnitsRequest,
    MoveUnitsRequest,
    ReorderUnitsRequest,
    UnitInput,
    WorkOfDeletedUnit,
)
from app.services.curriculum_service import CurriculumError

router = APIRouter(prefix="/classrooms/{classroom_id}", tags=["curriculum"])


def _failed(exc: CurriculumError) -> HTTPException:
    message = str(exc)
    code = status.HTTP_404_NOT_FOUND if "was not found" in message else status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=code, detail=message)


async def _saved(change: Awaitable[Curriculum], session: SessionDep) -> Curriculum:
    try:
        curriculum = await change
    except CurriculumError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return curriculum


@router.get("/curriculum", response_model=Curriculum)
async def read_curriculum(
    classroom_id: str, curricula: CurriculumServiceDep, user: CurrentUserDep
) -> Curriculum:
    """Units in order. A student gets only the title and date of one not open yet."""
    try:
        return await curricula.read(classroom_id, user)
    except CurriculumError as exc:
        raise _failed(exc) from exc


@router.post("/units", response_model=Curriculum, status_code=status.HTTP_201_CREATED)
async def add_unit(
    classroom_id: str, payload: UnitInput, curricula: CurriculumServiceDep, session: SessionDep, teacher: TeacherDep
) -> Curriculum:
    """A new unit at the end."""
    return await _saved(curricula.add_unit(classroom_id, teacher, payload), session)


@router.put("/units/order", response_model=Curriculum)
async def reorder_units(
    classroom_id: str,
    payload: ReorderUnitsRequest,
    curricula: CurriculumServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Curriculum:
    return await _saved(curricula.reorder(classroom_id, teacher, payload.unit_ids), session)


@router.post("/units/open", response_model=Curriculum)
async def open_all_units(
    classroom_id: str, curricula: CurriculumServiceDep, session: SessionDep, teacher: TeacherDep
) -> Curriculum:
    """Open every unit at once."""
    return await _saved(curricula.open_all(classroom_id, teacher), session)


@router.post("/units/build", response_model=Curriculum, status_code=status.HTTP_201_CREATED)
async def build_units(
    classroom_id: str,
    payload: BuildUnitsRequest,
    curricula: CurriculumServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Curriculum:
    """Add units made from a deck's lessons."""
    return await _saved(curricula.build(classroom_id, teacher, payload), session)


@router.put("/units/{unit_id}", response_model=Curriculum)
async def update_unit(
    classroom_id: str,
    unit_id: str,
    payload: UnitInput,
    curricula: CurriculumServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Curriculum:
    """Replace a unit. Homework and tests left out of it stay set for the class."""
    return await _saved(curricula.update_unit(classroom_id, unit_id, teacher, payload), session)


@router.delete("/units/{unit_id}", response_model=Curriculum)
async def delete_unit(
    classroom_id: str,
    unit_id: str,
    curricula: CurriculumServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
    work: WorkOfDeletedUnit | None = None,
) -> Curriculum:
    """`work` says what becomes of the homework and tests in it; needed when it has any."""
    return await _saved(curricula.delete_unit(classroom_id, unit_id, teacher, work=work), session)


@router.post("/units/{unit_id}/move", response_model=Curriculum)
async def move_units(
    classroom_id: str,
    unit_id: str,
    payload: MoveUnitsRequest,
    curricula: CurriculumServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Curriculum:
    """Move this unit and the later ones by some days, with their work's dates."""
    return await _saved(
        curricula.move_from(classroom_id, unit_id, teacher, days=payload.days, zone_name=payload.time_zone),
        session,
    )
