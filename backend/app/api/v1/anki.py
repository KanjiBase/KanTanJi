"""Decks and progress from Anki."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import ValidationError

from app.api.deps import AnkiImportDep, CurrentUserDep, SessionDep, SettingsDep
from app.models.anki import AnkiChoices, AnkiPreview, AnkiResult
from app.services.anki_package import AnkiPackageError
from app.services.deck_catalog import DeckCatalogError
from app.services.library_sync import LibrarySyncError

router = APIRouter(prefix="/decks/import/anki", tags=["decks"])

MAX_FILES = 5


def uploaded(files: Annotated[list[UploadFile], File()], settings: SettingsDep) -> list[UploadFile]:
    if len(files) > MAX_FILES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"At most {MAX_FILES} files at once.")
    if sum(file.size or 0 for file in files) > settings.anki_max_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"At most {settings.anki_max_bytes // (1024 * 1024)} MB. Export it from Anki without media.",
        )
    return files


def decided(choices: Annotated[str, Form(max_length=2_000_000)] = "{}") -> AnkiChoices:
    try:
        return AnkiChoices.model_validate_json(choices)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Those choices could not be read.") from exc


FilesDep = Annotated[list[UploadFile], Depends(uploaded)]
ChoicesDep = Annotated[AnkiChoices, Depends(decided)]


def _failed(exc: Exception) -> HTTPException:
    if isinstance(exc, LibrarySyncError):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "KanjiBase cannot be reached right now.")
    return HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


@router.post("/preview", response_model=AnkiPreview)
async def preview(user: CurrentUserDep, files: FilesDep, choices: ChoicesDep, anki: AnkiImportDep) -> AnkiPreview:
    """What an export (.apkg or .colpkg) holds and how much of it is recognised. Keeps nothing."""
    try:
        return await anki.preview(user, [file.file for file in files], choices)
    except (AnkiPackageError, LibrarySyncError) as exc:
        raise _failed(exc) from exc


@router.post("", response_model=AnkiResult)
async def import_anki(
    user: CurrentUserDep, files: FilesDep, choices: ChoicesDep, anki: AnkiImportDep, session: SessionDep
) -> AnkiResult:
    """Take over the reviews, and make decks where asked. Reviews taken before are not taken twice."""
    try:
        result = await anki.run(user, [file.file for file in files], choices)
    except (AnkiPackageError, DeckCatalogError, LibrarySyncError) as exc:
        raise _failed(exc) from exc
    await session.commit()
    return result
