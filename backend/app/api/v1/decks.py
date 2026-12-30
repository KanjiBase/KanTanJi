from __future__ import annotations

import json
import logging
import uuid

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.conditional import conditional
from app.api.deps import CurrentUserDep, DeckCatalogDep, DeckWordsDep, KanjiBaseCopiesDep, OptionalUserDep, SessionDep, SettingsDep
from app.api.kanjibase_errors import kanjibase_unreachable
from app.models.kanjibase_copy import CopyDecision, CopyFound, CopyReplaced
from app.schemas.deck import (
    CreateCustomDeckRequest,
    CsvDeckRequest,
    CsvDeckResponse,
    CsvIssuePublic,
    CustomDeckResponse,
    CustomLessonInput,
    DeckDetailResponse,
    DeckEditorResponse,
    DeckListResponse,
    DeckSummary,
    DeckUsageResponse,
    ImportDeckRequest,
    ExtraWordPublic,
    FileKanjiPublic,
    ImportDeckResponse,
    ImportPreviewRequest,
    ImportPreviewResponse,
    KanjiMatchPublic,
    LessonPublic,
    LibraryKanjiPublic,
    LibraryLookupRequest,
    LibraryLookupResponse,
    MergeDecksRequest,
    MergeDecksResponse,
    MoveWordsRequest,
    MoveWordsResponse,
    SaveDeckContentRequest,
    SaveDeckContentResponse,
    SourcePick,
    UpdateCustomDeckRequest,
)
from app.repositories.deck_repository import CustomLesson, SourceSelection
from app.services.deck_catalog import DeckCatalog, DeckCatalogError
from app.services.deck_csv import DeckCsvError, parse_deck_csv
from app.services.deck_io import (
    DeckDocumentError,
    deck_to_document,
    parse_deck_document,
    parsed_lessons,
    parsed_to_document,
)
from app.services.library_match import KanjiChoiceInput
from app.services.library_sync import LibrarySyncError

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
    return CustomDeckResponse(
        deck=DeckSummary.from_meta(deck.meta),
        sources=[
            SourcePick(deck_id=pick.deck_id, kanji=pick.kanji, vocab_ids=pick.vocab_ids)
            for pick in selection
        ],
        kanji=[value for pick in selection for value in pick.kanji],
        vocab_ids=[value for pick in selection for value in pick.vocab_ids],
        lessons=[
            CustomLessonInput(key=lesson.key, name=lesson.name, kanji=lesson.kanji, vocab_ids=lesson.vocab_ids)
            for lesson in await catalog.get_custom_lessons(deck_id, user_id)
        ],
    )


def _selections(picks: list[SourcePick]) -> list[SourceSelection]:
    return [SourceSelection(pick.deck_id, list(pick.kanji), list(pick.vocab_ids)) for pick in picks]


def _lessons(lessons: list[CustomLessonInput] | None) -> list[CustomLesson] | None:
    if lessons is None:
        return None
    return [
        CustomLesson(key=lesson.key, name=lesson.name, kanji=list(lesson.kanji), vocab_ids=list(lesson.vocab_ids))
        for lesson in lessons
    ]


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
            choices=[
                KanjiChoiceInput(
                    kanji=choice.kanji,
                    readings=choice.readings,
                    meaning=choice.meaning,
                    words=choice.words,
                )
                for choice in payload.kanjibase
            ],
            lessons=None if payload.lessons is None else [lesson.model_dump() for lesson in payload.lessons],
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


@router.post("/import/preview", response_model=ImportPreviewResponse)
async def preview_import(
    payload: ImportPreviewRequest, catalog: DeckCatalogDep, settings: SettingsDep, _: CurrentUserDep
) -> ImportPreviewResponse:
    """Read a deck file and compare its kanji with the library, saving nothing.

    For CSV and JSON alike: the deck document ``POST /decks/import`` takes,
    the rows that could not be read, and — for every kanji the synced library
    (KanjiBase) also teaches — how its readings, meaning and words compare,
    so the learner can choose what to take from KanjiBase.
    """
    issues: list[CsvIssuePublic] = []
    issue_count = 0
    if payload.format == "csv":
        if not payload.text:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The sheet is empty.")
        try:
            sheet = parse_deck_csv(payload.text)
        except DeckCsvError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        entries = sheet.entries
        issues = [CsvIssuePublic(row=i.row, severity=i.severity, message=i.message) for i in sheet.issues]
        issue_count = sheet.issue_count
    else:
        entries = payload.entries
        if entries is None:
            try:
                entries = json.loads(payload.text or "")
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail="That is not valid JSON."
                ) from exc

    parsed = None
    if entries:
        try:
            parsed = parse_deck_document(entries, slug="preview")
        except DeckDocumentError as exc:
            # A sheet's problems are already listed row by row; a JSON file's
            # are the whole answer.
            if payload.format == "json":
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    matches, unchanged = await catalog.match_library(parsed) if parsed is not None else ([], 0)

    return ImportPreviewResponse(
        entries=entries if isinstance(entries, list) else [],
        kanji_count=sum(1 for e in parsed.entries if not e.kana) if parsed else 0,
        word_count=parsed.vocab_count if parsed else 0,
        kana_word_count=sum(len(e.vocab) for e in parsed.entries if e.kana) if parsed else 0,
        issues=issues,
        issue_count=issue_count,
        matches=_matches_public(matches),
        unchanged_count=unchanged,
        document=parsed_to_document(parsed, language=settings.library_primary_language) if parsed else [],
        language=settings.library_primary_language,
        lessons=[LessonPublic(**lesson) for lesson in parsed_lessons(parsed)] if parsed else [],
    )


@router.post("/library/lookup", response_model=LibraryLookupResponse)
async def lookup_library_kanji(
    payload: LibraryLookupRequest, catalog: DeckCatalogDep, _: CurrentUserDep
) -> LibraryLookupResponse:
    """What KanjiBase (the library) has for kanji typed into the import page or
    the deck editor: readings, meaning, courses, and its words the deck lacks."""
    matches = await catalog.lookup_kanji(payload.kanji, payload.words)
    return LibraryLookupResponse(matches=_matches_public(matches))


def _matches_public(matches) -> list[KanjiMatchPublic]:
    """KanjiBase matches as the import page and the deck editor show them."""
    return [
        KanjiMatchPublic(
            kanji=m.kanji,
            courses=m.courses,
            library=LibraryKanjiPublic(
                kunyomi=m.library_kunyomi, onyomi=m.library_onyomi, meanings=m.library_meanings
            ),
            file=FileKanjiPublic(kunyomi=m.file_kunyomi, onyomi=m.file_onyomi, meaning=m.file_meaning),
            readings_differ=m.readings_differ,
            meaning_differs=m.meaning_differs,
            extra_words=[
                ExtraWordPublic(
                    kb_entity_id=w.kb_entity_id,
                    tango=w.tango_raw,
                    surface=w.surface,
                    reading=w.reading,
                    imi=w.imi,
                    meanings=w.meanings,
                    labels=w.labels,
                )
                for w in m.extra_words
            ],
        )
        for m in matches
    ]


@router.get("/{deck_id}/editor", response_model=DeckEditorResponse)
async def open_deck_editor(deck_id: str, catalog: DeckCatalogDep, user: CurrentUserDep) -> DeckEditorResponse:
    """One of your own imported decks, to edit: every kanji and word, with
    what KanjiBase has for its kanji."""
    try:
        opened = await catalog.editor_document(deck_id, user.id)
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return DeckEditorResponse(
        deck=DeckSummary.from_meta(opened.meta),
        document=opened.document,
        matches=_matches_public(opened.matches),
        unchanged_count=opened.unchanged,
        language=opened.language,
        lessons=[LessonPublic(**lesson) for lesson in opened.lessons],
    )


@router.put("/{deck_id}/content", response_model=SaveDeckContentResponse)
async def save_deck_content(
    deck_id: str,
    payload: SaveDeckContentRequest,
    catalog: DeckCatalogDep,
    session: SessionDep,
    user: CurrentUserDep,
) -> SaveDeckContentResponse:
    """Save the deck editor's document over one of your own imported decks.

    Updated in place: a word sent with its ``id`` keeps it, so custom decks,
    homework and practice waiting to sync that use it are unaffected.
    """
    try:
        deck, counts = await catalog.save_content(
            deck_id,
            user.id,
            payload.entries,
            title=payload.title,
            choices=[
                KanjiChoiceInput(
                    kanji=choice.kanji, readings=choice.readings, meaning=choice.meaning, words=choice.words
                )
                for choice in payload.kanjibase
            ],
            lessons=[lesson.model_dump() for lesson in payload.lessons],
            opened_words=payload.opened_words,
        )
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()
    return SaveDeckContentResponse(deck=DeckSummary.from_meta(deck.meta), **counts)


@router.post("/merge", response_model=MergeDecksResponse)
async def merge_decks(payload: MergeDecksRequest, words: DeckWordsDep, user: CurrentUserDep) -> MergeDecksResponse:
    """Put your own imported decks together. Words both have are kept once, with
    what is known about either; the decks merged into the first one are gone."""
    try:
        deck_id = await words.merge(user.id, payload.deck_ids, payload.title, payload.parts)
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return MergeDecksResponse(deck_id=deck_id)


@router.post("/words/move", response_model=MoveWordsResponse)
async def move_words(payload: MoveWordsRequest, words: DeckWordsDep, user: CurrentUserDep) -> MoveWordsResponse:
    """Move or copy words between your own imported decks. Moved ones keep their ids."""
    try:
        result = await words.move(
            user.id, payload.from_deck, payload.word_ids, target_id=payload.to_deck, new_title=payload.new_title,
            lesson_key=payload.lesson, copy=payload.copy_words,
        )
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return MoveWordsResponse(deck_id=result.deck_id, moved=result.moved, joined=result.joined)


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
        kana_word_count=deck.kana_word_count,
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
            sources=_selections(payload.picks()),
            lessons=_lessons(payload.lessons),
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
    sources = None if payload.sources is None else _selections(payload.sources)
    if sources is None and (payload.kanji is not None or payload.vocab_ids is not None):
        # An older client changing the selection of a one-source deck: it
        # applies to the first source, and the others are kept as they are.
        current = await catalog.get_selection(deck_id, user.id)
        if not current:
            raise _not_found(deck_id)
        first = current[0]
        sources = [
            SourceSelection(
                first.deck_id,
                first.kanji if payload.kanji is None else payload.kanji,
                first.vocab_ids if payload.vocab_ids is None else payload.vocab_ids,
            ),
            *current[1:],
        ]
    try:
        deck = await catalog.update_custom(
            deck_id, user.id, title=payload.title, sources=sources, lessons=_lessons(payload.lessons)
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
    # Per user (ownership flags are in the body), and always revalidated.
    return conditional(DeckDetailResponse.from_deck(deck), request, response)


@router.get("/{deck_id}/kanjibase", response_model=CopyFound)
async def compare_with_kanjibase(deck_id: uuid.UUID, copies: KanjiBaseCopiesDep, user: CurrentUserDep) -> CopyFound:
    """Which decks of an order have the words of one of your imported decks, and what differs."""
    try:
        return await copies.compare(user.id, deck_id)
    except DeckCatalogError as exc:
        raise _not_found(str(deck_id)) from exc


@router.post("/{deck_id}/kanjibase", response_model=CopyReplaced)
async def replace_by_kanjibase(
    deck_id: uuid.UUID, payload: CopyDecision, copies: KanjiBaseCopiesDep, user: CurrentUserDep
) -> CopyReplaced:
    """Give your deck up for KanjiBase's, its other words going where you say. What you know stays."""
    try:
        return CopyReplaced(deck_ids=await copies.replace(user.id, deck_id, payload))
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LibrarySyncError as exc:
        raise kanjibase_unreachable(exc) from exc


@router.get("/{deck_id}/usage", response_model=DeckUsageResponse)
async def deck_usage(deck_id: str, catalog: DeckCatalogDep, user: CurrentUserDep) -> DeckUsageResponse:
    """What uses one of your decks: asked before deleting it, so the
    confirmation can say what will stop working."""
    try:
        usage = await catalog.deck_usage(deck_id, user.id)
    except DeckCatalogError as exc:
        raise _not_found(deck_id) from exc
    return DeckUsageResponse(
        classes=usage.classes,
        custom_decks=usage.custom_decks,
        custom_decks_deleted=usage.custom_decks_deleted,
        others_custom_decks=usage.others_custom_decks,
        others_custom_decks_deleted=usage.others_custom_decks_deleted,
        homework=usage.homework,
        answers=usage.answers,
    )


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
