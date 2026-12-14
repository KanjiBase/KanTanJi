"""Generation jobs: build packs on request, cache identical requests.

A request is keyed by its options and the data revision, so a second person
asking for the same pack gets the finished file immediately. Jobs run either in
the web process (default, fine for one container) or in ``kanjibase worker``.
"""

from __future__ import annotations

import logging
import re
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kanjibase.core.config import Settings
from kanjibase.core.errors import Forbidden, InvalidData, NotFound
from kanjibase.db.models import Job, JobStatus, User
from kanjibase.db.session import session_scope
from kanjibase.domain.state import ContentState
from kanjibase.generators import json_deck, sheet
from kanjibase.generators.material import Format, GenerateOptions, build_material
from kanjibase.repositories import ContentRepository, JobRepository
from kanjibase.services.limits import BUILD_COST, BuildBudget, identity_keys, pack_kanji_limit, tier_limit
from kanjibase.services.storage import LocalStorage

logger = logging.getLogger(__name__)

EXTENSIONS = {
    Format.anki: ("apkg", "application/octet-stream"),
    Format.pdf: ("pdf", "application/pdf"),
    Format.html: ("html", "text/html; charset=utf-8"),
    Format.json: ("json", "application/json"),
    Format.lively: ("json", "application/json"),
}


def filename_for(title: str, fmt: Format) -> str:
    stem = re.sub(r"[^\w\-]+", "_", title, flags=re.UNICODE).strip("_") or "kantanji"
    return f"{stem}.{EXTENSIONS[fmt][0]}"


def produce(state: ContentState, options: GenerateOptions, settings: Settings, out_path: Path) -> tuple[str, dict[str, Any]]:
    """Build one file; returns (download name, info)."""
    material = build_material(state, options)
    if not material.kanji:
        raise InvalidData("The selection contains no publishable kanji.")
    info: dict[str, Any] = {"kanji": len(material.real_kanji), "words": sum(len(k.words) for k in material.kanji)}
    if material.missing:
        info["missing"] = material.missing
    match options.format:
        case Format.json | Format.lively:
            out_path.write_bytes(json_deck.render(material))
        case Format.html:
            out_path.write_bytes(sheet.render(material))
        case Format.pdf:
            out_path.write_bytes(sheet.render_pdf(material))
        case Format.anki:
            from kanjibase.generators import anki

            info["notes"] = anki.render(material, settings.data_dir, out_path)
    return filename_for(material.title, options.format), info


async def state_for(
    content: ContentRepository, revision_id: int | None, language: str | None = None
) -> tuple[ContentState, int]:
    """The content at ``revision_id`` (default: the latest), its texts in
    ``language`` (default: the primary language)."""
    head = await content.head_revision()
    if head is None:
        raise InvalidData("There is no data yet.")
    if revision_id is None or revision_id == head.id:
        return await content.load_state(language), head.id
    return await content.state_at(revision_id, language), revision_id


class GenerationService:
    def __init__(self, jobs: JobRepository, content: ContentRepository, settings: Settings) -> None:
        self.jobs = jobs
        self.content = content
        self.settings = settings

    async def check_size(self, options: GenerateOptions, author, revision_id: int | None) -> None:
        """Guests may not build huge packs: a PDF of every kanji ties the server up for minutes."""
        limit = pack_kanji_limit(author, self.settings, options.format)
        if limit is None:
            return
        state, _ = await state_for(self.content, revision_id, options.language)
        try:
            count = len(build_material(state, options).real_kanji)
        except ValueError as exc:
            raise InvalidData(str(exc)) from exc
        if count > limit:
            raise Forbidden(
                f"Without an account a pack can hold at most {limit} kanji ({count} chosen) — "
                "pick fewer lessons, or sign in."
            )

    async def request(
        self,
        options: GenerateOptions,
        user: User | None,
        revision_id: int | None = None,
        *,
        author=None,
        budget: BuildBudget | None = None,
    ) -> tuple[Job, bool]:
        """Find or queue the job; returns (job, needs_running).

        With ``author``, guests' pack size is limited, and with ``budget`` too,
        every build that is not already cached is charged to the requester.
        """
        head = await self.content.head_revision()
        if head is None:
            raise InvalidData("There is no data yet.")
        if options.language not in self.content.languages:
            raise InvalidData(f"{options.language} is not a configured language.")
        revision = revision_id or head.id
        if author is not None:
            await self.check_size(options, author, revision)

        def charge() -> None:
            if author is not None and budget is not None:
                s = self.settings
                limit = tier_limit(author, s.anonymous_build_points_per_hour, s.contributor_build_points_per_hour)
                budget.charge(identity_keys(author, s), BUILD_COST[options.format], limit)

        key = options.cache_key(revision)
        job = await self.jobs.by_cache_key(key)
        if job is not None:
            if job.status is JobStatus.failed:
                charge()
                job.status, job.error = JobStatus.queued, None
                return job, True
            if job.status is JobStatus.done and not LocalStorage(self.settings.storage_dir).output_path(job.result_file or "x").exists():
                charge()
                job.status = JobStatus.queued  # file cleaned up; rebuild
                return job, True
            return job, False
        charge()
        job = await self.jobs.add(
            Job(
                kind=options.format.value,
                params=options.model_dump(mode="json"),
                revision_id=revision,
                cache_key=key,
                requested_by_id=user.id if user else None,
            )
        )
        return job, True

    async def get(self, job_id: str) -> Job:
        job = await self.jobs.get(job_id)
        if job is None:
            raise NotFound("Job not found.")
        return job


async def run_job(job_id: str, settings: Settings) -> None:
    """Execute one job in its own session (background task or worker)."""
    async with session_scope() as session:
        job = await JobRepository(session).get(job_id)
        if job is None or job.status not in (JobStatus.queued, JobStatus.running):
            return
        job.status, job.started_at = JobStatus.running, datetime.now(timezone.utc)
        await session.commit()
        try:
            options = GenerateOptions.model_validate(job.params)
            state, _ = await state_for(ContentRepository(session), job.revision_id, options.language)
            storage = LocalStorage(settings.storage_dir)
            relative = f"{job.id}.{EXTENSIONS[options.format][0]}"
            name, info = produce(state, options, settings, storage.output_path(relative))
            job.result_file, job.result_name = relative, name
            job.params = {**job.params, "_info": info}
            job.status = JobStatus.done
        except Exception as exc:  # noqa: BLE001 - reported to the requester
            logger.exception("Job %s failed", job.id)
            job.status = JobStatus.failed
            job.error = exc.message if isinstance(exc, InvalidData) else f"{type(exc).__name__}: {exc}"
            if not isinstance(exc, InvalidData):
                job.error += "\n" + traceback.format_exc(limit=3)
        job.finished_at = datetime.now(timezone.utc)


async def work_forever(settings: Settings, *, poll_seconds: float = 2.0) -> None:  # pragma: no cover - loop
    import asyncio

    from kanjibase.services.publishing import publish_forever

    logger.info("Worker started")
    # Kept referenced for as long as the loop below runs.
    publisher = asyncio.create_task(publish_forever(settings)) if settings.publish_enabled else None
    while True:
        async with session_scope() as session:
            job = await JobRepository(session).next_queued()
            job_id = job.id if job else None
        if job_id:
            await run_job(job_id, settings)
        else:
            await asyncio.sleep(poll_seconds)


def job_out(job: Job, api_prefix: str) -> dict[str, Any]:
    info = (job.params or {}).get("_info", {})
    return {
        "id": job.id,
        "format": job.kind,
        "status": job.status.value,
        "revision_id": job.revision_id,
        "error": job.error.split("\n")[0] if job.error else None,
        "name": job.result_name,
        "info": info,
        "download": f"{api_prefix}/jobs/{job.id}/download" if job.status is JobStatus.done else None,
        "created_at": job.created_at.isoformat(),
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }
