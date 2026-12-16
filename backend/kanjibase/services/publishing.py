"""Public downloads: every published ordering and section, built ahead of time.

A single loop compares what should be published (the latest release, or the
latest data while nothing is released) with what exists and builds the
difference, so a release, a merge, a lost volume and a new generator all take the
same path. A publication is only a manifest; it replaces the previous one in one
commit, and until then the links keep serving the old files.

The files live in ``published/files/{fingerprint}/``, named by a hash of what
went into them. A file whose content did not change is therefore never built
twice, whichever revision or restart asks for it, and an interrupted build picks
up where it stopped. Each file is built by a process of its own (see
:mod:`kanjibase.services.publish_file`).

Every ordering is published once per language, under ``/{language}/{slug}``, and
only in the languages where enough of it is translated
(``publish_min_coverage``). The manifest records why an ordering has no
downloads in a language, so editors see what is missing.

Requests never build anything — they resolve against the manifest of the current
:class:`Publication` (see :mod:`kanjibase.api.downloads`).
"""

from __future__ import annotations

import asyncio
import copy
import dataclasses
import hashlib
import json
import logging
import shutil
import subprocess
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

import kanjibase
from kanjibase.core.config import Settings
from kanjibase.core.errors import Conflict, InvalidData
from kanjibase.db.models import JobStatus, Publication
from kanjibase.db.session import session_scope
from kanjibase.domain.slugs import DOWNLOAD_FORMATS, collection_slugs, unique_lessons
from kanjibase.domain.state import ContentState, Item
from kanjibase.generators.material import Material, Selection, build_material
from kanjibase.repositories import ContentRepository, PublicationRepository
from kanjibase.services.generation import state_for
from kanjibase.services.publish_file import DEFAULT_PAGE_POLICY, PAGE_POLICY, RESULT, options_for, write_snapshot

logger = logging.getLogger(__name__)

#: Raise when generators change, so that everything is built again.
GENERATOR_VERSION = 4

#: A sheet of every kanji is not something to print, and it took more memory
#: than the server has. Sections have their PDFs.
WHOLE_FORMATS = tuple(fmt for fmt in DOWNLOAD_FORMATS if fmt != "pdf")

HEARTBEAT_SECONDS = 30.0
#: How soon a requested build starts.
REQUEST_POLL_SECONDS = 5.0
ERROR_TAIL = 500


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(moment: datetime) -> datetime:
    """SQLite hands datetimes back without their timezone."""
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _stale_before(settings: Settings) -> datetime:
    return _now() - timedelta(minutes=settings.publish_stale_minutes)


def published_root(settings: Settings) -> Path:
    return settings.storage_dir / "published"


def files_root(settings: Settings) -> Path:
    return published_root(settings) / "files"


#: Across publications: language, ordering id and section key (``None`` for the whole ordering).
NodeKey = tuple[str, str, str | None]


@dataclass
class Target:
    """One downloadable set in one language: a section, or a whole ordering."""

    entry: dict[str, Any]  #: The manifest node that receives the files.
    key: NodeKey
    name: str  #: For messages.
    selection: Selection
    title: str
    ordering: str
    language: str
    section: str | None = None  #: ``None`` for the whole ordering.
    formats: tuple[str, ...] = DOWNLOAD_FORMATS


def _visible(collection: Item) -> list[dict[str, Any]]:
    return [lesson for lesson in unique_lessons(collection.data.get("lessons", [])) if not lesson.get("hidden")]


def coverage_percent(state: ContentState, lessons: list[dict[str, Any]], language: str) -> float:
    """Share of the kanji and words in these lessons that have a meaning in ``language``.

    The same entries the Translations page counts, so its number is the one that
    decides publishing.
    """
    chars = {char for lesson in lessons for char in lesson.get("kanji", [])}
    entries = [state.kanji_by_char[char] for char in chars if char in state.kanji_by_char]
    entries += [word for char in chars for word in state.vocab_by_kanji.get(char, [])]
    if not entries:
        return 0.0
    translated = sum(1 for entry in entries if (entry.data.get("meaning") or {}).get(language))
    return round(100 * translated / len(entries), 1)


def _unpublished_reason(collection: Item, lessons: list[dict[str, Any]], percent: float, threshold: float) -> str | None:
    if not lessons:
        return "empty"
    if not collection.data.get("name"):
        return "name"
    if percent < threshold:
        return "coverage"
    return None


def plan_targets(
    states: dict[str, ContentState], primary: str, threshold: float
) -> tuple[list[dict[str, Any]], list[Target], list[dict[str, Any]]]:
    """The manifest's skeleton, every set to fill it with, and the coverage of
    every ordering in every language.

    ``states`` holds the content composed in each language. Slugs follow the
    primary language's names, so an ordering has the same link in every language.
    """
    slugs = collection_slugs((c.id, c.data) for c in states[primary].collections)
    primary_names = {c.id: c.data.get("name", "") for c in states[primary].collections}
    orderings: list[dict[str, Any]] = []
    targets: list[Target] = []
    coverage: list[dict[str, Any]] = []
    for language, state in states.items():
        for collection in sorted(state.collections, key=lambda c: (c.data.get("name") or "", c.id)):
            if not collection.data.get("published", True):
                continue
            visible = _visible(collection)
            percent = coverage_percent(state, visible, language)
            reason = _unpublished_reason(collection, visible, percent, threshold)
            unnamed = [lesson["key"] for lesson in visible if not lesson.get("name")]
            coverage.append(
                {
                    "id": collection.id,
                    "name": primary_names.get(collection.id, ""),
                    "language": language,
                    "percent": percent,
                    "published": reason is None,
                    "reason": reason,
                    "unnamed_sections": unnamed,
                }
            )
            if reason is not None:
                continue
            named = slugs[collection.id]
            name = collection.data["name"]
            ordering: dict[str, Any] = {
                "id": collection.id,
                "language": language,
                "slug": named.slug,
                "name": name,
                "files": {},
                "pages": [],
                "sections": [],
            }
            orderings.append(ordering)
            prefix = f"{language}/{named.slug}"
            # Naming the sections leaves the hidden ones out of the whole-ordering files.
            whole = Selection(collection_id=collection.id, lesson_keys=[lesson["key"] for lesson in visible])
            targets.append(
                Target(ordering, (language, collection.id, None), prefix, whole, name, name, language, formats=WHOLE_FORMATS)
            )
            for lesson in visible:
                if not lesson.get("name"):
                    continue  # a section without a name in this language has no downloads in it
                section = {
                    "key": lesson["key"],
                    "slug": named.sections[lesson["key"]],
                    "name": lesson["name"],
                    "files": {},
                    "pages": [],
                }
                ordering["sections"].append(section)
                selection = Selection(collection_id=collection.id, lesson_keys=[lesson["key"]])
                title = f"{name} – {lesson['name']}"
                key = (language, collection.id, lesson["key"])
                targets.append(
                    Target(section, key, f"{prefix}/{section['slug']}", selection, title, name, language, lesson["name"])
                )
    return orderings, targets, coverage


def fingerprint(fmt: str, material: Material, salt: str = "") -> str:
    """Hash of everything a file is made from: the options and the selected data.

    A ``salt`` makes it differ anyway, for a build that must not reuse anything.
    """
    if fmt == "html" and PAGE_POLICY != DEFAULT_PAGE_POLICY:
        salt += PAGE_POLICY  # pages must be built for the policy they will be served with
    content = json.dumps([GENERATOR_VERSION, fmt, salt, dataclasses.asdict(material)], sort_keys=True, default=str)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:40]


def _command() -> list[str]:
    return [sys.executable, "-m", "kanjibase.services.publish_file"]


def _run_file(job: dict[str, Any], settings: Settings) -> str | None:
    """Build one file in its own process; returns what went wrong, if anything."""
    try:
        done = subprocess.run(
            _command(),
            input=json.dumps(job),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=settings.publish_file_timeout_seconds,
            cwd=Path(kanjibase.__file__).resolve().parents[1],
        )
    except subprocess.TimeoutExpired:
        return f"timed out after {settings.publish_file_timeout_seconds} s"
    if done.returncode != 0:
        return f"exit code {done.returncode}: {done.stderr.strip()[-ERROR_TAIL:]}"
    return None


async def _move(tree: Path, final: Path, *, attempts: int = 20) -> None:
    """Windows refuses while something (a virus scanner) still reads the new files."""
    for attempt in range(1, attempts + 1):
        try:
            tree.rename(final)
            return
        except PermissionError:
            if attempt == attempts:
                raise
            await asyncio.sleep(0.25)


async def _ensure_file(state: ContentState, target: Target, fmt: str, snapshot: Path, salt: str, settings: Settings) -> str:
    """Add one format to the target's manifest node, building it unless it exists.

    ``state`` and ``snapshot`` are the content in the target's language.
    Returns what happened to it, as a progress state.
    """
    options = options_for(fmt, target.selection, target.title, target.language)
    material = await asyncio.to_thread(build_material, state, options)
    if not material.real_kanji:
        return "skipped"  # nothing publishable in this set; it just has no files
    key = await asyncio.to_thread(fingerprint, fmt, material, salt)
    final = files_root(settings) / key
    reused = (final / RESULT).exists()
    if not reused:
        partial = files_root(settings) / f"{key}.tmp"
        shutil.rmtree(partial, ignore_errors=True)
        shutil.rmtree(final, ignore_errors=True)
        job = {
            "snapshot": str(snapshot),
            "out": str(partial),
            "fmt": fmt,
            "options": options.model_dump(mode="json"),
            "memory_mb": settings.publish_file_memory_mb,
        }
        # A thread, so the web process stays free while it waits.
        error = await asyncio.to_thread(_run_file, job, settings)
        if error:
            shutil.rmtree(partial, ignore_errors=True)
            raise RuntimeError(error)
        await _move(partial, final)
    result = json.loads((final / RESULT).read_text(encoding="utf-8"))
    for link, file in result["files"].items():
        target.entry["files"][link] = {**file, "path": f"files/{key}/{file['path']}"}
    target.entry["pages"] = result["pages"] or target.entry["pages"]
    if result.get("policy"):
        target.entry["page_policy"] = result["policy"]
    logger.info("%s %s/%s", "Reused" if reused else "Published", target.name, fmt)
    return "reused" if reused else "built"


async def _save_progress(publication_id: str, progress: dict[str, Any]) -> None:
    try:
        async with session_scope() as session:
            publication = await PublicationRepository(session).get(publication_id)
            if publication is not None:
                publication.progress = copy.deepcopy(progress)
                publication.heartbeat_at = _now()
    except Exception:  # noqa: BLE001 - a missed update must not cost the build
        logger.exception("Could not save publication progress")


def _nodes_by_key(manifest: dict[str, Any]) -> dict[NodeKey, dict[str, Any]]:
    out: dict[NodeKey, dict[str, Any]] = {}
    for ordering in manifest.get("orderings", []):
        language = ordering.get("language")
        if language is None:
            continue  # published before downloads had languages: nothing to keep
        out[(language, ordering["id"], None)] = ordering
        for section in ordering["sections"]:
            out[(language, ordering["id"], section["key"])] = section
    return out


def _keep_previous(target: Target, fmt: str, previous: dict[NodeKey, dict[str, Any]]) -> bool:
    """A failed file keeps the link of its last good version, if there is one."""
    node = previous.get(target.key)
    if node is None:
        return False
    kept = {
        link: {**file, "stale": True}
        for link, file in node["files"].items()
        if link == fmt or (fmt == "html" and link.startswith("html/"))
    }
    target.entry["files"].update(kept)
    if kept and fmt == "html":
        target.entry["pages"] = node["pages"]
        if node.get("page_policy"):
            target.entry["page_policy"] = node["page_policy"]
    return bool(kept)


async def _build(
    publication_id: str,
    states: dict[str, ContentState],
    snapshots: dict[str, Path],
    revision_id: int,
    salt: str,
    previous: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    files_root(settings).mkdir(parents=True, exist_ok=True)
    orderings, targets, coverage = plan_targets(states, settings.primary_language, settings.publish_min_coverage)
    steps = [(target, fmt) for target in targets for fmt in target.formats]
    items = [
        {
            "ordering": target.ordering,
            "section": target.section,
            "language": target.language,
            "format": fmt,
            "state": "waiting",
            "seconds": None,
        }
        for target, fmt in steps
    ]
    progress: dict[str, Any] = {
        "total": len(items),
        "done": 0,
        "reused": 0,
        "kept": 0,
        "failed": 0,
        "current": None,
        "items": items,
    }
    errors: list[str] = []
    earlier = _nodes_by_key(previous)
    for (target, fmt), item in zip(steps, items):
        item["state"] = "building"
        progress["current"] = f"{target.title} ({target.language}, {fmt})"
        await _save_progress(publication_id, progress)
        started = time.monotonic()
        try:
            item["state"] = await _ensure_file(
                states[target.language], target, fmt, snapshots[target.language], salt, settings
            )
        except Exception as exc:  # noqa: BLE001 - one bad file must not cost the others their links
            logger.error("Publishing %s/%s failed: %s", target.name, fmt, exc)
            errors.append(f"{target.name}/{fmt}: {exc}")
            item["state"] = "kept" if _keep_previous(target, fmt, earlier) else "failed"
            progress["kept" if item["state"] == "kept" else "failed"] += 1
        item["seconds"] = round(time.monotonic() - started, 1)
        progress["done"] += 1
        progress["reused"] += item["state"] == "reused"
    progress["current"] = None
    await _save_progress(publication_id, progress)
    manifest = {
        "revision_id": revision_id,
        "orderings": orderings,
        "coverage": coverage,
        "threshold": settings.publish_min_coverage,
        "errors": errors,
        "stale": progress["kept"],
    }
    size = sum(file["size"] for file in _manifest_files(manifest))
    logger.info("Published revision %s: %.1f MB, %d errors", revision_id, size / 1_000_000, len(errors))
    return {**manifest, "size": size}


def _manifest_files(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    nodes = [node for ordering in manifest.get("orderings", []) for node in [ordering, *ordering["sections"]]]
    return [file for node in nodes for file in node["files"].values()]


def _built_something(manifest: dict[str, Any]) -> bool:
    return any(not file.get("stale") for file in _manifest_files(manifest))


def _complete(publication: Publication, settings: Settings) -> bool:
    return all((published_root(settings) / file["path"]).exists() for file in _manifest_files(publication.manifest))


async def target_revision(content: ContentRepository) -> int | None:
    """What the links should serve — the same rule as ``/catalog``."""
    releases = await content.releases()
    if releases:
        return releases[0].revision_id
    head = await content.head_revision()
    return head.id if head else None


async def _heartbeat(publication_id: str) -> None:
    async with session_scope() as session:
        publication = await PublicationRepository(session).get(publication_id)
        if publication is not None:
            publication.heartbeat_at = _now()


@asynccontextmanager
async def _beating(publication_id: str) -> AsyncIterator[None]:
    """Show the build is alive, even during a file that takes minutes."""

    async def beat() -> None:
        while True:
            await asyncio.sleep(HEARTBEAT_SECONDS)
            try:
                await _heartbeat(publication_id)
            except Exception:  # noqa: BLE001 - the next beat tries again
                logger.exception("Publication heartbeat failed")

    task = asyncio.create_task(beat())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


async def _take_requested(session: AsyncSession, publication: Publication) -> tuple[str, int, bool] | None:
    now = _now()
    result = await session.execute(
        update(Publication)
        .where(Publication.id == publication.id, Publication.status == JobStatus.queued)
        .values(status=JobStatus.running, started_at=now, heartbeat_at=now)
    )
    return (publication.id, publication.revision_id, publication.force) if result.rowcount == 1 else None


async def _claim(settings: Settings) -> tuple[str, int, bool] | None:
    """Take on the build that is due, if any; several processes may be asking."""
    async with session_scope() as session:
        publications = PublicationRepository(session)
        requested = await publications.next_requested()
        if requested is not None:
            return await _take_requested(session, requested)
        revision_id = await target_revision(ContentRepository(session))
        if revision_id is None:
            return None
        publication = await publications.find(revision_id, GENERATOR_VERSION)
        if publication is None:
            publication = Publication(revision_id=revision_id, generator_version=GENERATOR_VERSION, status=JobStatus.running)
            session.add(publication)
            try:
                await session.flush()
            except IntegrityError:
                await session.rollback()  # another process was faster
                return None
            return publication.id, revision_id, False

        now = _now()
        fresh = _stale_before(settings)
        if publication.status is JobStatus.done and _complete(publication, settings):
            finished = _aware(publication.finished_at or now)
            if not publication.manifest.get("errors") or finished > now - timedelta(minutes=settings.publish_retry_minutes):
                return None
            # Some files failed last time; try them again, as a new build like any other.
            retry = Publication(
                revision_id=revision_id,
                generator_version=GENERATOR_VERSION,
                generation=publication.generation + 1,
                status=JobStatus.running,
            )
            session.add(retry)
            try:
                await session.flush()
            except IntegrityError:
                await session.rollback()  # another process was faster
                return None
            return retry.id, revision_id, False
        if publication.status is JobStatus.running and _aware(publication.heartbeat_at) > fresh:
            return None
        if publication.status is JobStatus.failed and _aware(publication.finished_at or now) > fresh:
            return None
        # Only one process wins a takeover: the heartbeat it read must still be there.
        result = await session.execute(
            update(Publication)
            .where(Publication.id == publication.id, Publication.heartbeat_at == publication.heartbeat_at)
            .values(status=JobStatus.running, started_at=now, heartbeat_at=now, finished_at=None, error=None)
        )
        return (publication.id, revision_id, publication.force) if result.rowcount == 1 else None


def _alive(publication: Publication, fresh: datetime) -> bool:
    """Waiting, or being built by a process that still reports in."""
    if publication.status is JobStatus.queued:
        return True
    return publication.status is JobStatus.running and _aware(publication.heartbeat_at) > fresh


async def _finish(publication_id: str, manifest: dict[str, Any], settings: Settings) -> None:
    async with session_scope() as session:
        publications = PublicationRepository(session)
        replaced = await publications.current()
        publication = await publications.get(publication_id)
        publication.manifest, publication.status = manifest, JobStatus.done
        publication.finished_at = _now()
        # The swap is this commit. What it replaces stays one more round, for
        # requests already on their way to the old files. Everything older goes,
        # also a running row that has stopped beating: nobody will finish it.
        fresh = _stale_before(settings)
        keep = {publication_id, replaced.id if replaced else publication_id}
        for other in await publications.all():
            if other.id not in keep and not _alive(other, fresh):
                await publications.remove(other)
    await _sweep(settings)


def _snapshot_path(publication_id: str, language: str, settings: Settings) -> Path:
    return published_root(settings) / f"{publication_id}.{language}.state.json"


async def _sweep(settings: Settings) -> None:
    """Delete everything the remaining publications do not use."""
    async with session_scope() as session:
        publications = await PublicationRepository(session).all()
        used = {file["path"].split("/")[1] for p in publications for file in _manifest_files(p.manifest)}
        running = {p.id for p in publications if p.status is JobStatus.running}
    for path in published_root(settings).iterdir():
        if path.is_dir():
            if path != files_root(settings):
                shutil.rmtree(path, ignore_errors=True)
        elif path.name.split(".", 1)[0] not in running:
            path.unlink(missing_ok=True)
    for path in files_root(settings).iterdir():
        if path.name not in used:
            shutil.rmtree(path, ignore_errors=True)


async def _fail(publication_id: str, message: str) -> None:
    async with session_scope() as session:
        publication = await PublicationRepository(session).get(publication_id)
        publication.status, publication.error = JobStatus.failed, message
        publication.finished_at = _now()


async def publish_once(settings: Settings) -> str | None:
    """Build what is due; returns the publication built, if one was."""
    claim = await _claim(settings)
    if claim is None:
        return None
    publication_id, revision_id, force = claim
    snapshots = {language: _snapshot_path(publication_id, language, settings) for language in settings.languages}
    try:
        states: dict[str, ContentState] = {}
        async with session_scope() as session:
            content = ContentRepository(session)
            for language in settings.languages:
                states[language], _ = await state_for(content, revision_id, language)
            current = await PublicationRepository(session).current()
            previous = current.manifest if current else {}
        published_root(settings).mkdir(parents=True, exist_ok=True)
        for language, state in states.items():
            await asyncio.to_thread(write_snapshot, state, snapshots[language])
        async with _beating(publication_id):
            salt = publication_id if force else ""
            manifest = await _build(publication_id, states, snapshots, revision_id, salt, previous, settings)
        if manifest["errors"] and not _built_something(manifest):
            # Everything failed: broken, not empty, so keep serving what there is.
            await _fail(publication_id, "; ".join(manifest["errors"][:5]))
            return None
    except Exception as exc:  # noqa: BLE001 - recorded, retried after the stale period
        logger.exception("Publication %s failed", publication_id)
        await _fail(publication_id, f"{type(exc).__name__}: {exc}")
        return None
    finally:
        for snapshot in snapshots.values():
            snapshot.unlink(missing_ok=True)
    await _finish(publication_id, manifest, settings)
    return publication_id


async def _is_requested() -> bool:
    async with session_scope() as session:
        return await PublicationRepository(session).next_requested() is not None


async def publish_forever(settings: Settings) -> None:  # pragma: no cover - loop
    logger.info("Publisher started")
    checked = -float(settings.publish_poll_seconds)
    while True:
        try:
            # The full check touches every file, so it runs less often than this one.
            if time.monotonic() - checked >= settings.publish_poll_seconds or await _is_requested():
                checked = time.monotonic()
                await publish_once(settings)
        except Exception:  # noqa: BLE001 - the next round tries again
            logger.exception("Publishing failed")
        await asyncio.sleep(REQUEST_POLL_SECONDS)


async def request_build(session: AsyncSession, *, force: bool, settings: Settings) -> Publication:
    """Queue a rebuild of what the links should serve."""
    if not settings.publish_enabled:
        raise Conflict("Publishing is switched off on this server.")
    publications = PublicationRepository(session)
    active = await publications.active()
    if active is not None and _alive(active, _stale_before(settings)):
        raise Conflict("A build is already under way.")
    revision_id = await target_revision(ContentRepository(session))
    if revision_id is None:
        raise InvalidData("There is no data yet.")
    latest = await publications.find(revision_id, GENERATOR_VERSION)
    now = _now()
    publication = Publication(
        revision_id=revision_id,
        generator_version=GENERATOR_VERSION,
        generation=latest.generation + 1 if latest else 0,
        force=force,
        status=JobStatus.queued,
        started_at=now,
        heartbeat_at=now,
    )
    session.add(publication)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise Conflict("A build is already under way.") from exc
    return publication


def _build_out(publication: Publication) -> dict[str, Any]:
    return {
        "status": publication.status.value,
        "force": publication.force,
        "revision_id": publication.revision_id,
        "started_at": publication.started_at.isoformat(),
        "progress": publication.progress,
    }


async def publishing_status(session: AsyncSession, settings: Settings, *, details: bool) -> dict[str, Any]:
    """What the links serve and what is being built; ``details`` adds error messages."""
    publications = PublicationRepository(session)
    content = ContentRepository(session)
    current = await publications.current()
    active = await publications.active()
    releases = await content.releases()
    out: dict[str, Any] = {
        "enabled": settings.publish_enabled,
        "release": releases[0].tag if releases else None,
        "revision_id": await target_revision(content),
        "current": None,
        "build": _build_out(active) if active is not None and _alive(active, _stale_before(settings)) else None,
    }
    if current is not None:
        errors = current.manifest.get("errors", [])
        out["current"] = {
            "revision_id": current.revision_id,
            "finished_at": current.finished_at.isoformat() if current.finished_at else None,
            "size": current.manifest.get("size", 0),
            "error_count": len(errors),
            "stale_count": current.manifest.get("stale", 0),
            "progress": current.progress,
            "coverage": current.manifest.get("coverage", []),
            **({"errors": errors} if details else {}),
        }
    out["threshold"] = settings.publish_min_coverage
    return out


def ordering_language(ordering: dict[str, Any], primary: str) -> str:
    """The language a manifest ordering was built in. One published before
    downloads had languages has none recorded: it was built in the primary one."""
    return ordering.get("language") or primary


def downloads_of(node: dict[str, Any], base: str) -> dict[str, dict[str, Any]]:
    """Format -> public path and size, for a manifest ordering or section."""
    return {
        fmt: {"url": f"{base}/{fmt}", "size": node["files"][fmt]["size"]}
        for fmt in DOWNLOAD_FORMATS
        if fmt in node["files"]
    }
