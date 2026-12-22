"""Custom packs, the public catalogue and data exports."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from kanjibase.api.deps import (
    AuthorDep,
    ContentRepositoryDep,
    JobRepositoryDep,
    OptionalUserDep,
    PublicationRepositoryDep,
    SessionDep,
    SettingsDep,
)
from kanjibase.core.errors import InvalidData, NotFound
from kanjibase.db.models import JobStatus
from kanjibase.domain.coverage import coverage_percent
from kanjibase.domain.documents import CONTENT_TYPES, EntityType
from kanjibase.domain.translations import TRANSLATION
from kanjibase.external.reference import ATTRIBUTION
from kanjibase.generators.json_deck import app_library_document, deck_document
from kanjibase.generators.material import Format, GenerateOptions, Selection, build_material
from kanjibase.services.generation import EXTENSIONS, GenerationService, job_out, run_job, state_for
from kanjibase.services.limits import BuildBudget, pack_kanji_limit
from kanjibase.services.publishing import downloads_of, ordering_language
from kanjibase.services.storage import LocalStorage

router = APIRouter(tags=["generate"])

FORMATS = [
    {"format": Format.anki, "title": "Anki deck", "description": "Flashcards with stroke-order practice. Keeps your review history when you update."},
    {"format": Format.pdf, "title": "PDF study sheet", "description": "Printable sheet: readings, meaning and words per kanji."},
    {"format": Format.html, "title": "Web page", "description": "Study sheet for the browser; tap to show furigana."},
    {"format": Format.json, "title": "KanTanJi app deck", "description": "JSON deck for the KanTanJi mobile app."},
    {"format": Format.lively, "title": "LivelyKanji", "description": "JSON for the LivelyKanji wallpaper app."},
]


#: What the public downloads hold, in plain words, for the Downloads page.
DOWNLOAD_FORMATS_INFO = [
    {"key": "anki", "title": "Anki", "description": "Flashcards for the kanji and the words you can already read at this point. Best for most learners. Importing a newer version keeps your review history."},
    {"key": "anki-advanced", "title": "Anki advanced", "description": "The same deck plus words that use kanji from later sections, for more vocabulary sooner."},
    {"key": "pdf", "title": "PDF", "description": "Printable study sheet for one section: readings, meanings and words of each kanji."},
    {"key": "html", "title": "Web pages", "description": "One page per kanji with animated stroke order, words and example sentences. To read in the browser or embed in a course site."},
    {"key": "json", "title": "App", "description": "Deck for the KanTanJi mobile app."},
    {"key": "lively", "title": "LivelyKanji", "description": "Data for the LivelyKanji wallpaper app."},
]


@router.get("/generate/formats")
async def formats() -> dict[str, Any]:
    return {"formats": FORMATS, "options_schema": GenerateOptions.model_json_schema()}


class GenerateIn(BaseModel):
    options: GenerateOptions
    #: Build from a release (tag) instead of the latest data.
    release: str | None = None


async def _queue(
    options: GenerateOptions,
    revision_id: int | None,
    user,
    author,
    budget: BuildBudget,
    session,
    jobs,
    content,
    settings,
    background: BackgroundTasks,
) -> dict[str, Any]:
    service = GenerationService(jobs, content, settings)
    job, needs_run = await service.request(options, user, revision_id, author=author, budget=budget)
    await session.commit()
    if needs_run and settings.inline_jobs:
        background.add_task(run_job, job.id, settings)
    return job_out(job, settings.api_root)


@router.post("/generate", status_code=202)
async def generate(
    body: GenerateIn,
    request: Request,
    background: BackgroundTasks,
    user: OptionalUserDep,
    author: AuthorDep,
    session: SessionDep,
    jobs: JobRepositoryDep,
    content: ContentRepositoryDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    revision_id = None
    if body.release:
        release = await content.release_by_tag(body.release)
        if release is None:
            raise NotFound(f"Release {body.release} not found.")
        revision_id = release.revision_id
    return await _queue(
        body.options, revision_id, user, author, request.app.state.build_budget, session, jobs, content, settings, background
    )


@router.post("/generate/preview")
async def preview(body: GenerateIn, content: ContentRepositoryDep, author: AuthorDep, settings: SettingsDep) -> dict[str, Any]:
    """What a pack would contain — instant, for the builder's live summary."""
    state, revision = await state_for(content, None, body.options.language)
    try:
        material = build_material(state, body.options)
    except ValueError as exc:
        raise InvalidData(str(exc)) from exc
    words = sum(len(k.words) for k in material.kanji)
    cards = 0
    if body.options.format is Format.anki:
        per = 2 if body.options.reverse_cards else 1
        cards = per * (words + (len(material.real_kanji) if body.options.include_kanji else 0))
    return {
        "title": material.title,
        "revision_id": revision,
        "kanji": [k.char for k in material.real_kanji],
        "kanji_count": len(material.real_kanji),
        "word_count": words,
        "card_count": cards,
        "missing": material.missing,
        #: Most kanji this requester may build into one pack; null when unlimited.
        "max_kanji": pack_kanji_limit(author, settings, body.options.format),
        "by_significance": {
            str(level): sum(1 for k in material.kanji for w in k.words if min(w.significance, 2) == level)
            for level in (0, 1, 2)
        },
    }


@router.get("/jobs/{job_id}")
async def job_status(job_id: str, jobs: JobRepositoryDep, content: ContentRepositoryDep, settings: SettingsDep) -> dict[str, Any]:
    job = await GenerationService(jobs, content, settings).get(job_id)
    return job_out(job, settings.api_root)


@router.get("/jobs/{job_id}/download")
async def download(job_id: str, jobs: JobRepositoryDep, content: ContentRepositoryDep, settings: SettingsDep) -> FileResponse:
    job = await GenerationService(jobs, content, settings).get(job_id)
    if job.status is not JobStatus.done or not job.result_file:
        raise NotFound("The file is not ready.")
    path = LocalStorage(settings.storage_dir).output_path(job.result_file)
    if not path.exists():
        raise NotFound("The file has been cleaned up — request it again.")
    return FileResponse(path, media_type=EXTENSIONS[Format(job.kind)][1], filename=job.result_name)


# -- catalogue --------------------------------------------------------------
def _catalogue_entries(
    state, primary_state, manifest: dict[str, Any], language: str, primary_language: str, downloads_root: str
) -> list[dict[str, Any]]:
    """The published orderings in ``language``, with links to the files that are ready.

    An ordering is listed whatever its translation, with its coverage, so a
    learner sees what is coming and a translator what is missing. Names it has
    no text for are ``None``; ``primary_name`` says which ordering it is.
    """
    orderings = [(ordering_language(o, primary_language), o) for o in manifest.get("orderings", [])]
    built = {o["id"]: o for lang, o in orderings if lang == language}
    languages_of: dict[str, list[str]] = {}
    for lang, o in orderings:
        languages_of.setdefault(o["id"], []).append(lang)
    out = []
    for collection in sorted(state.collections, key=lambda c: (c.data.get("name") or "", c.id)):
        if not collection.data.get("published", True):
            continue
        primary = primary_state.get(collection.id)
        ordering = built.get(collection.id)
        sections = {section["key"]: section for section in ordering["sections"]} if ordering else {}
        base = f"{downloads_root}/{language}/{ordering['slug']}" if ordering else ""
        lessons = []
        ordered = sorted(collection.data.get("lessons", []), key=lambda lesson: lesson.get("order", 0))
        visible = [lesson for lesson in ordered if not lesson.get("hidden")]
        for lesson in visible:
            section = sections.get(lesson["key"])
            lessons.append(
                {
                    "key": lesson["key"],
                    "name": lesson.get("name") or None,
                    "kanji": lesson["kanji"],
                    "order": lesson.get("order", 0),
                    "downloads": downloads_of(section, f"{base}/{section['slug']}") if section else {},
                }
            )
        out.append(
            {
                "id": collection.id,
                "name": collection.data.get("name") or None,
                "primary_name": primary.data.get("name", "") if primary else "",
                "description": collection.data.get("description", ""),
                "lessons": lessons,
                "kanji_count": len({c for lesson in lessons for c in lesson["kanji"]}),
                "coverage": coverage_percent(state, visible, language),
                "published": ordering is not None,
                #: Languages this ordering has downloads in.
                "languages": languages_of.get(collection.id, []),
                "downloads": downloads_of(ordering, base) if ordering else {},
            }
        )
    return out


@router.get("/catalog")
async def catalog(
    content: ContentRepositoryDep, publications: PublicationRepositoryDep, settings: SettingsDep, language: str | None = None
) -> dict[str, Any]:
    language = language or settings.primary_language
    if language not in settings.languages:
        raise InvalidData(f"{language} is not a configured language.")
    releases = await content.releases()
    revision_id = releases[0].revision_id if releases else None
    state = primary_state = revision = None
    if await content.head_revision():
        state, revision = await state_for(content, revision_id, language)
        primary_state = state if language == settings.primary_language else (await state_for(content, revision_id))[0]
    publication = await publications.current()
    manifest = publication.manifest if publication else {}
    return {
        "release": releases[0].tag if releases else None,
        "revision_id": revision,
        "language": language,
        "languages": settings.languages,
        #: Percent an ordering needs in a language before it is published in it.
        "threshold": settings.publish_min_coverage,
        "collections": (
            _catalogue_entries(state, primary_state, manifest, language, settings.primary_language, settings.downloads_root)
            if state
            else []
        ),
        "formats": FORMATS,
        "download_formats": DOWNLOAD_FORMATS_INFO,
        "attribution": ATTRIBUTION,
        #: The links lag behind the data; they switch once the new build is done.
        "publishing": state is not None and (publication is None or publication.revision_id != revision),
    }


@router.get("/catalog/decks/{collection_id}/{lesson_key}.json")
async def mobile_deck(collection_id: str, lesson_key: str, content: ContentRepositoryDep, settings: SettingsDep) -> JSONResponse:
    """A lesson in the mobile app's deck format — the integration point that
    replaces ``data/decks/*.json`` for the mobile backend."""
    state, _ = await state_for(content, None)
    options = GenerateOptions(
        format=Format.json,
        selection=Selection(collection_id=collection_id, lesson_keys=[lesson_key]),
        language=settings.primary_language,
    )
    try:
        material = build_material(state, options)
    except ValueError as exc:
        raise NotFound(str(exc)) from exc
    return JSONResponse(deck_document(material))


#: Built app documents, keyed by (collection, revision). Revisions never
#: change, so an entry can only go stale by being evicted.
_APP_DOCUMENTS: dict[tuple[str, int], dict[str, Any]] = {}
_APP_DOCUMENTS_MAX = 64


@router.get("/catalog/collections/{collection_id}/app.json")
async def app_library(collection_id: str, request: Request, content: ContentRepositoryDep) -> Response:
    """A whole course for the KanTanJi app's library, from the latest release.

    The integration point the mobile backend syncs from (see
    ``app/services/library_sync.py`` there). Carries stable ids, every
    language's texts and coverage, lessons and word importance levels, and an ETag per
    revision so an unchanged course costs a 304. Like ``/catalog``, it serves
    the latest release, or the latest data while nothing has been released yet
    (``release`` is then ``null``, and the app may choose to wait).
    """
    releases = await content.releases()
    if not await content.head_revision():
        raise NotFound("There is no data yet.")
    revision = releases[0].revision_id if releases else (await content.head_revision()).id
    etag = f'W/"kb-{revision}"'
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    if etag in {part.strip() for part in (request.headers.get("if-none-match") or "").split(",")}:
        return Response(status_code=304, headers=headers)

    key = (collection_id, revision)
    document = _APP_DOCUMENTS.get(key)
    if document is None:
        # The primary language first, so an unknown course is refused after one load.
        state, _ = await state_for(content, revision)
        collection = state.get(collection_id)
        if collection is None or collection.type is not EntityType.collection or not collection.data.get("published", True):
            raise NotFound("Collection not found.")
        options = GenerateOptions(
            format=Format.json,
            selection=Selection(collection_id=collection_id),
            max_significance=9,
        )
        try:
            material = build_material(state, options, every_language=True)
        except ValueError as exc:
            raise NotFound(str(exc)) from exc
        states = {
            lang: state if lang == content.primary else (await state_for(content, revision, lang))[0]
            for lang in content.languages
        }
        document = app_library_document(
            material,
            collection,
            states=states,
            primary=content.primary,
            release=releases[0].tag if releases else None,
            revision_id=revision,
        )
        if len(_APP_DOCUMENTS) >= _APP_DOCUMENTS_MAX:
            _APP_DOCUMENTS.pop(next(iter(_APP_DOCUMENTS)))
        _APP_DOCUMENTS[key] = document
    return JSONResponse(document, headers=headers)


@router.get("/export")
async def export(content: ContentRepositoryDep) -> dict[str, Any]:
    """Canonical, stably ordered dump of all content — for backups and the git mirror."""
    state, revision = await state_for(content, None)
    by_type: dict[str, list[dict[str, Any]]] = {}
    for entity_type in CONTENT_TYPES:
        items = sorted(state.of_type(entity_type), key=lambda i: i.id)
        by_type[entity_type.value] = [{"id": i.id, **i.data} for i in items]
    # Entries carry only their primary-language text in full; the rest lives here.
    by_type[TRANSLATION] = [{"id": entity_id, **data} for entity_id, data in await content.stored_translations()]
    return {"revision_id": revision, "attribution": ATTRIBUTION, **by_type}
