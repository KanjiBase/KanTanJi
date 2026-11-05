from __future__ import annotations

import hashlib
import logging

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.deps import CurrentUserDep, DeckCatalogDep, OptionalUserDep, SessionDep
from app.schemas.deck import (
    CreateCustomDeckRequest,
    CsvDeckRequest,
    CsvDeckResponse,
    CsvIssuePublic,
    CustomDeckResponse,
    DeckDetailResponse,
    DeckListResponse,
    DeckSummary,
    ImportDeckRequest,
    ImportDeckResponse,
    UpdateCustomDeckRequest,
)
from app.services.deck_catalog import DeckCatalog, DeckCatalogError
from app.services.deck_csv import DeckCsvError, parse_deck_csv
from app.services.deck_io import deck_to_document

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/decks", tags=["decks"])


def _not_found(deck_id: str) -> HTTPException:
    """A deck that is missing, or is not yours — the two are indistinguishable.

    The id is deliberately left out of the message: it is a UUID that means
    nothing to a reader, and repeating it back is how an error turns into a
    wall of hex. It stays in the log line, where it is useful.
    """
    logger.info("Deck %s was not found for this caller", deck_id)
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="That deck was not found."
    )


async def _custom_response(catalog: DeckCatalog, deck_id: str, user_id: str) -> CustomDeckResponse:
    deck = await catalog.resolve(deck_id, user_id)
    selection = await catalog.get_selection(deck_id, user_id)
    if deck is None or selection is None:
        raise _not_found(deck_id)
    kanji, vocab_ids = selection
    return CustomDeckResponse(
        deck=DeckSummary.from_meta(deck.meta), kanji=kanji, vocab_ids=vocab_ids
    )


@router.get("", response_model=DeckListResponse)
async def list_decks(catalog: DeckCatalogDep, user: OptionalUserDep) -> DeckListResponse:
    """Built-in decks, plus the signed-in user's own decks."""
    metas = await catalog.list_for(user.id if user else None)
    return DeckListResponse(decks=[DeckSummary.from_meta(meta) for meta in metas])


# -- import / export --------------------------------------------------------
@router.post("/import", response_model=ImportDeckResponse, status_code=status.HTTP_201_CREATED)
async def import_deck(
    payload: ImportDeckRequest,
    catalog: DeckCatalogDep,
    session: SessionDep,
    user: CurrentUserDep,
) -> ImportDeckResponse:
    """Load a deck document into the database as a deck of your own.

    Imports are always personal. The shared library comes from KanjiBase,
    where content is reviewed and released (``app.services.library_sync``), so
    ``as_library`` is refused for everyone — administrators included — rather
    than letting a second, unreviewed way into the library survive.
    """
    if payload.as_library:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The shared library comes from KanjiBase. Import this as your own deck instead.",
        )
    try:
        deck = await catalog.import_document(
            payload.entries,
            slug=payload.slug,
            title=payload.title,
            owner_id=user.id,
        )
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()

    meta = deck.meta
    return ImportDeckResponse(
        deck=DeckSummary.from_meta(meta),
        imported_kanji=meta.kanji_count,
        imported_vocab=meta.vocab_count,
    )


@router.post("/import/csv", response_model=CsvDeckResponse)
async def read_csv_deck(payload: CsvDeckRequest, _: CurrentUserDep) -> CsvDeckResponse:
    """Read a sheet in the original spreadsheet format, exported as CSV.

    Nothing is saved: the answer is the deck document, plus any rows that
    could not be read, for the import screen to show before importing it
    with ``POST /decks/import``. CSV and JSON therefore share one way into the
    database. Signed-in only, like the import itself.
    """
    try:
        deck = parse_deck_csv(payload.text)
    except DeckCsvError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return CsvDeckResponse(
        entries=deck.entries,
        kanji_count=deck.kanji_count,
        word_count=deck.word_count,
        issues=[
            CsvIssuePublic(row=item.row, severity=item.severity, message=item.message)
            for item in deck.issues
        ],
        issue_count=deck.issue_count,
    )


@router.get("/{deck_id}/export")
async def export_deck(deck_id: str, catalog: DeckCatalogDep, user: OptionalUserDep) -> list[dict]:
    """The deck in the same JSON format the deck files use, ready to re-import."""
    deck = await catalog.resolve(deck_id, user.id if user else None)
    if deck is None:
        raise _not_found(deck_id)
    return deck_to_document(deck)


# -- custom decks -----------------------------------------------------------
@router.post("/custom", response_model=CustomDeckResponse, status_code=status.HTTP_201_CREATED)
async def create_custom_deck(
    payload: CreateCustomDeckRequest,
    catalog: DeckCatalogDep,
    session: SessionDep,
    user: CurrentUserDep,
) -> CustomDeckResponse:
    try:
        deck = await catalog.create_custom(
            user.id,
            title=payload.title,
            source_deck_id=payload.source_deck_id,
            kanji=payload.kanji,
            vocab_ids=payload.vocab_ids,
        )
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()
    return await _custom_response(catalog, deck.id, user.id)


@router.patch("/custom/{deck_id}", response_model=CustomDeckResponse)
async def update_custom_deck(
    deck_id: str,
    payload: UpdateCustomDeckRequest,
    catalog: DeckCatalogDep,
    session: SessionDep,
    user: CurrentUserDep,
) -> CustomDeckResponse:
    try:
        deck = await catalog.update_custom(
            deck_id,
            user.id,
            title=payload.title,
            kanji=payload.kanji,
            vocab_ids=payload.vocab_ids,
        )
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()
    return await _custom_response(catalog, deck.id, user.id)


@router.get("/custom/{deck_id}", response_model=CustomDeckResponse)
async def get_custom_deck(
    deck_id: str, catalog: DeckCatalogDep, user: CurrentUserDep
) -> CustomDeckResponse:
    """The stored selections, so the builder can reopen a deck for editing."""
    return await _custom_response(catalog, deck_id, user.id)


# Declared last so "/custom/..." and "/import" are never swallowed by {deck_id}.
@router.get("/{deck_id}", response_model=DeckDetailResponse)
async def get_deck(
    deck_id: str,
    request: Request,
    response: Response,
    catalog: DeckCatalogDep,
    user: OptionalUserDep,
) -> DeckDetailResponse | Response:
    """One deck in full.

    Carries an ``ETag``, so a device refreshing its offline copy can ask "has
    this changed?" with ``If-None-Match`` and get an empty 304 when it has not.
    That is what makes re-checking every saved deck on each sync cheap enough to
    do over mobile data. The tag is a hash of the body rather than a timestamp,
    because a custom deck changes when its *source* deck is edited, and no
    timestamp on the custom deck would notice.
    """
    deck = await catalog.resolve(deck_id, user.id if user else None)
    if deck is None:
        raise _not_found(deck_id)
    body = DeckDetailResponse.from_deck(deck)
    etag = 'W/"' + hashlib.sha1(body.model_dump_json().encode("utf-8")).hexdigest()[:24] + '"'
    # Per user (ownership flags are in the body), and always revalidated.
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    if etag in _etags(request.headers.get("if-none-match")):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    response.headers.update(headers)
    return body


def _etags(header: str | None) -> set[str]:
    if not header:
        return set()
    return {part.strip() for part in header.split(",") if part.strip()}


@router.delete("/{deck_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_deck(
    deck_id: str, catalog: DeckCatalogDep, session: SessionDep, user: CurrentUserDep
) -> Response:
    """Delete one of your own decks — imported or custom. The library stays put."""
    try:
        await catalog.delete_deck(deck_id, user.id)
    except DeckCatalogError as exc:
        raise _not_found(deck_id) from exc
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
