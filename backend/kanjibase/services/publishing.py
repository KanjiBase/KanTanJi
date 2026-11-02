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

Requests never build anything — they resolve against the manifest of the current
:class:`Publication` (see :mod:`kanjibase.api.downloads`).
"""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import json
import logging
import shutil
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

import kanjibase
from kanjibase.core.config import Settings
from kanjibase.db.models import JobStatus, Publication
from kanjibase.db.session import session_scope
from kanjibase.domain.slugs import DOWNLOAD_FORMATS, collection_slugs, unique_lessons
from kanjibase.domain.state import ContentState
from kanjibase.generators.material import Material, Selection, build_material
from kanjibase.repositories import ContentRepository, PublicationRepository
from kanjibase.services.generation import state_for
from kanjibase.services.publish_file import RESULT, options_for, write_snapshot

logger = logging.getLogger(__name__)

#: Raise when generators change, so that everything is built again.
GENERATOR_VERSION = 2

#: A sheet of every kanji is not something to print, and it took more memory
#: than the server has. Sections have their PDFs.
WHOLE_FORMATS = tuple(fmt for fmt in DOWNLOAD_FORMATS if fmt != "pdf")

HEARTBEAT_SECONDS = 30.0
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


@dataclass
class Target:
    """One downloadable set: a section, or a whole ordering."""

    entry: dict[str, Any]  #: The manifest node that receives the files.
    name: str  #: For messages.
    selection: Selection
    title: str
    formats: tuple[str, ...] = DOWNLOAD_FORMATS


def plan_targets(state: ContentState) -> tuple[list[dict[str, Any]], list[Target]]:
    """The manifest's skeleton and every set to fill it with."""
    slugs = collection_slugs((c.id, c.data) for c in state.collections)
    orderings: list[dict[str, Any]] = []
    targets: list[Target] = []
    for collection in sorted(state.collections, key=lambda c: c.data["name"]):
        if not collection.data.get("published", True):
            continue
        named = slugs[collection.id]
        name = collection.data["name"]
        ordering: dict[str, Any] = {"id": collection.id, "slug": named.slug, "name": name, "files": {}, "pages": [], "sections": []}
        orderings.append(ordering)
        visible = [lesson for lesson in unique_lessons(collection.data.get("lessons", [])) if not lesson.get("hidden")]
        if not visible:
            continue
        # Naming the sections leaves the hidden ones out of the whole-ordering files.
        whole = Selection(collection_id=collection.id, lesson_keys=[lesson["key"] for lesson in visible])
        targets.append(Target(ordering, named.slug, whole, name, WHOLE_FORMATS))
        for lesson in visible:
            section = {
                "key": lesson["key"],
                "slug": named.sections[lesson["key"]],
                "name": lesson["name"],
                "files": {},
                "pages": [],
            }
            ordering["sections"].append(section)
            selection = Selection(collection_id=collection.id, lesson_keys=[lesson["key"]])
            targets.append(Target(section, f"{named.slug}/{section['slug']}", selection, f"{name} – {lesson['name']}"))
    return orderings, targets


def fingerprint(fmt: str, material: Material) -> str:
    """Hash of everything a file is made from: the options and the selected data."""
    content = json.dumps([GENERATOR_VERSION, fmt, dataclasses.asdict(material)], sort_keys=True, default=str)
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


async def _ensure_file(state: ContentState, target: Target, fmt: str, snapshot: Path, settings: Settings) -> None:
    """Add one format to the target's manifest node, building it unless it exists."""
    options = options_for(fmt, target.selection, target.title, settings.primary_language)
    material = await asyncio.to_thread(build_material, state, options)
    if not material.real_kanji:
        return  # nothing publishable in this set; it just has no files
    key = await asyncio.to_thread(fingerprint, fmt, material)
    final = files_root(settings) / key
    if not (final / RESULT).exists():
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
    logger.info("Published %s/%s", target.name, fmt)


async def _build(state: ContentState, snapshot: Path, revision_id: int, settings: Settings) -> dict[str, Any]:
    files_root(settings).mkdir(parents=True, exist_ok=True)
    orderings, targets = plan_targets(state)
    errors: list[str] = []
    for target in targets:
        for fmt in target.formats:
            try:
                await _ensure_file(state, target, fmt, snapshot, settings)
            except Exception as exc:  # noqa: BLE001 - one bad file must not cost the others their links
                logger.error("Publishing %s/%s failed: %s", target.name, fmt, exc)
                errors.append(f"{target.name}/{fmt}: {exc}")
    manifest = {"revision_id": revision_id, "orderings": orderings, "errors": errors}
    size = sum(file["size"] for file in _manifest_files(manifest))
    logger.info("Published revision %s: %.1f MB, %d errors", revision_id, size / 1_000_000, len(errors))
    return {**manifest, "size": size}


def _manifest_files(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    nodes = [node for ordering in manifest.get("orderings", []) for node in [ordering, *ordering["sections"]]]
    return [file for node in nodes for file in node["files"].values()]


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


async def _claim(settings: Settings) -> tuple[str, int] | None:
    """Take on the build that is due, if any; several processes may be asking."""
    async with session_scope() as session:
        revision_id = await target_revision(ContentRepository(session))
        if revision_id is None:
            return None
        publications = PublicationRepository(session)
        publication = await publications.find(revision_id, GENERATOR_VERSION)
        if publication is None:
            publication = Publication(revision_id=revision_id, generator_version=GENERATOR_VERSION, status=JobStatus.running)
            session.add(publication)
            try:
                await session.flush()
            except IntegrityError:
                await session.rollback()  # another process was faster
                return None
            return publication.id, revision_id

        now = _now()
        fresh = _stale_before(settings)
        if publication.status is JobStatus.done and _complete(publication, settings):
            return None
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
        return (publication.id, revision_id) if result.rowcount == 1 else None


async def _finish(publication_id: str, manifest: dict[str, Any], settings: Settings) -> None:
    async with session_scope() as session:
        publications = PublicationRepository(session)
        publication = await publications.get(publication_id)
        publication.manifest, publication.status = manifest, JobStatus.done
        publication.finished_at = _now()
        # The swap is this commit, so the old files can only go after it. A
        # running row goes too once it has stopped beating: nobody will finish it.
        fresh = _stale_before(settings)
        for other in await publications.all():
            alive = other.status is JobStatus.running and _aware(other.heartbeat_at) > fresh
            if other.id != publication_id and not alive:
                await publications.remove(other)
    await _sweep(settings)


def _snapshot_path(publication_id: str, settings: Settings) -> Path:
    return published_root(settings) / f"{publication_id}.state.json"


async def _sweep(settings: Settings) -> None:
    """Delete everything the current publication does not use."""
    async with session_scope() as session:
        publications = await PublicationRepository(session).all()
        used = {file["path"].split("/")[1] for p in publications for file in _manifest_files(p.manifest)}
        snapshots = {_snapshot_path(p.id, settings).name for p in publications if p.status is JobStatus.running}
    for path in published_root(settings).iterdir():
        if path.is_dir():
            if path != files_root(settings):
                shutil.rmtree(path, ignore_errors=True)
        elif path.name not in snapshots:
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
    publication_id, revision_id = claim
    snapshot = _snapshot_path(publication_id, settings)
    try:
        async with session_scope() as session:
            state, _ = await state_for(ContentRepository(session), revision_id)
        published_root(settings).mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(write_snapshot, state, snapshot)
        async with _beating(publication_id):
            manifest = await _build(state, snapshot, revision_id, settings)
        if manifest["errors"] and not _manifest_files(manifest):
            # Everything failed: broken, not empty, so keep serving what there is.
            await _fail(publication_id, "; ".join(manifest["errors"][:5]))
            return None
    except Exception as exc:  # noqa: BLE001 - recorded, retried after the stale period
        logger.exception("Publication %s failed", publication_id)
        await _fail(publication_id, f"{type(exc).__name__}: {exc}")
        return None
    finally:
        snapshot.unlink(missing_ok=True)
    await _finish(publication_id, manifest, settings)
    return publication_id


async def publish_forever(settings: Settings) -> None:  # pragma: no cover - loop
    logger.info("Publisher started")
    while True:
        try:
            await publish_once(settings)
        except Exception:  # noqa: BLE001 - the next round tries again
            logger.exception("Publishing failed")
        await asyncio.sleep(settings.publish_poll_seconds)


def downloads_of(node: dict[str, Any], base: str) -> dict[str, str]:
    """Format -> public path, for a manifest ordering or section."""
    return {fmt: f"{base}/{fmt}" for fmt in DOWNLOAD_FORMATS if fmt in node["files"]}
