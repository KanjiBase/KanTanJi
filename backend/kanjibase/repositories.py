"""Database access. Only this module issues SQL; services work with its results."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Select, and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kanjibase.db.models import (
    OPEN_STATUSES,
    ChangeOp,
    ChangeStatus,
    Entity,
    EntityVersion,
    Job,
    JobStatus,
    Proposal,
    ProposalChange,
    ProposalComment,
    ProposalStatus,
    Publication,
    Release,
    Revision,
    Suppression,
    User,
)
from kanjibase.domain.documents import EntityType
from kanjibase.domain.search import SearchIndex
from kanjibase.domain.state import ContentState, Item


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: str) -> User | None:
        return await self.session.get(User, user_id)

    async def by_username(self, username: str) -> User | None:
        result = await self.session.execute(select(User).where(func.lower(User.username) == username.lower()))
        return result.scalar_one_or_none()

    async def count(self) -> int:
        return (await self.session.execute(select(func.count()).select_from(User))).scalar_one()

    async def list(self) -> Sequence[User]:
        return (await self.session.execute(select(User).order_by(User.username))).scalars().all()

    async def add(self, user: User) -> User:
        self.session.add(user)
        await self.session.flush()
        return user


#: (database, head revision) -> index. Content only changes through revisions,
#: so one index serves every search until the next merge.
_search_index: tuple[tuple[Any, ...], SearchIndex] | None = None


class ContentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # -- head ------------------------------------------------------------
    async def get(self, entity_id: str) -> Entity | None:
        return await self.session.get(Entity, entity_id)

    async def get_many(self, ids: Iterable[str]) -> dict[str, Entity]:
        ids = list(set(ids))
        if not ids:
            return {}
        rows = (await self.session.execute(select(Entity).where(Entity.id.in_(ids)))).scalars().all()
        return {row.id: row for row in rows}

    async def kanji_by_char(self, char: str) -> Entity | None:
        result = await self.session.execute(
            select(Entity).where(Entity.type == EntityType.kanji.value, Entity.key == char)
        )
        return result.scalars().first()

    async def kanji_ids(self, chars: Iterable[str]) -> dict[str, str]:
        """char -> entity id for the given characters (one query)."""
        chars = list(set(chars))
        if not chars:
            return {}
        rows = await self.session.execute(
            select(Entity.key, Entity.id).where(Entity.type == EntityType.kanji.value, Entity.key.in_(chars))
        )
        return {key: entity_id for key, entity_id in rows.all()}

    async def vocab_of(self, char: str) -> Sequence[Entity]:
        result = await self.session.execute(
            select(Entity).where(Entity.type == EntityType.vocab.value, Entity.parent == char)
        )
        return sorted(result.scalars().all(), key=lambda e: (e.data.get("position", 0), e.data["tango"]))

    async def search(
        self,
        entity_type: EntityType,
        *,
        query: str | None = None,
        keys: Sequence[str] | None = None,
        tag: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[Sequence[Entity], int]:
        tag = tag.strip() if tag and tag.strip() else None
        if (query and query.strip()) or tag:
            ranked = (await self.search_index()).search(entity_type, query or "", keys=keys, tag=tag)
            page = ranked[offset : offset + limit]
            found = await self.get_many(page)
            return [found[i] for i in page if i in found], len(ranked)
        stmt: Select = select(Entity).where(Entity.type == entity_type.value)
        if keys is not None:
            stmt = stmt.where(Entity.key.in_(list(keys)))
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        stmt = stmt.order_by(Entity.created_revision_id, Entity.key).offset(offset).limit(limit)
        return (await self.session.execute(stmt)).scalars().all(), total

    async def search_index(self) -> SearchIndex:
        global _search_index
        head = await self.head_revision()
        stamp = (str(self.session.bind.url), head.id if head else None, head.created_at if head else None)
        if _search_index is None or _search_index[0] != stamp:
            rows = await self.session.execute(
                select(Entity.id, Entity.type, Entity.key, Entity.data)
                .where(Entity.type.in_([EntityType.kanji.value, EntityType.vocab.value]))
                .order_by(Entity.created_revision_id, Entity.key)
            )
            _search_index = (stamp, SearchIndex(rows.tuples().all()))
        return _search_index[1]

    async def counts(self) -> dict[str, int]:
        rows = await self.session.execute(select(Entity.type, func.count()).group_by(Entity.type))
        return {t: n for t, n in rows.all()}

    async def load_state(self) -> ContentState:
        rows = (await self.session.execute(select(Entity.id, Entity.type, Entity.data))).all()
        return ContentState(Item(r.id, EntityType(r.type), r.data) for r in rows)

    # -- writes ----------------------------------------------------------
    async def add_revision(self, revision: Revision) -> Revision:
        self.session.add(revision)
        await self.session.flush()
        return revision

    async def put(self, entity: Entity) -> None:
        self.session.add(entity)

    async def remove(self, entity: Entity) -> None:
        await self.session.delete(entity)

    async def add_version(self, version: EntityVersion) -> None:
        self.session.add(version)

    # -- history ---------------------------------------------------------
    async def head_revision(self) -> Revision | None:
        result = await self.session.execute(select(Revision).order_by(Revision.id.desc()).limit(1))
        return result.scalar_one_or_none()

    async def get_revision(self, revision_id: int) -> Revision | None:
        return await self.session.get(Revision, revision_id)

    async def revisions(self, *, offset: int = 0, limit: int = 50) -> Sequence[Revision]:
        result = await self.session.execute(select(Revision).order_by(Revision.id.desc()).offset(offset).limit(limit))
        return result.scalars().all()

    async def versions_in(self, revision_id: int) -> Sequence[EntityVersion]:
        result = await self.session.execute(
            select(EntityVersion).where(EntityVersion.revision_id == revision_id).order_by(EntityVersion.id)
        )
        return result.scalars().all()

    async def history_of(self, entity_id: str) -> Sequence[tuple[EntityVersion, Revision]]:
        result = await self.session.execute(
            select(EntityVersion, Revision)
            .join(Revision, Revision.id == EntityVersion.revision_id)
            .where(EntityVersion.entity_id == entity_id)
            .order_by(EntityVersion.revision_id.desc())
        )
        return result.tuples().all()

    async def version_before(self, entity_id: str, revision_id: int) -> EntityVersion | None:
        result = await self.session.execute(
            select(EntityVersion)
            .where(EntityVersion.entity_id == entity_id, EntityVersion.revision_id < revision_id)
            .order_by(EntityVersion.revision_id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def state_at(self, revision_id: int) -> ContentState:
        """Rebuild the full content as it was right after ``revision_id``."""
        latest = (
            select(EntityVersion.entity_id, func.max(EntityVersion.revision_id).label("rev"))
            .where(EntityVersion.revision_id <= revision_id)
            .group_by(EntityVersion.entity_id)
            .subquery()
        )
        rows = await self.session.execute(
            select(EntityVersion).join(
                latest,
                (latest.c.entity_id == EntityVersion.entity_id) & (latest.c.rev == EntityVersion.revision_id),
            )
        )
        return ContentState(
            Item(v.entity_id, EntityType(v.entity_type), v.data)
            for v in rows.scalars().all()
            if v.op is not ChangeOp.delete and v.data is not None
        )

    # -- releases --------------------------------------------------------
    async def releases(self) -> Sequence[Release]:
        return (await self.session.execute(select(Release).order_by(Release.id.desc()))).scalars().all()

    async def release_by_tag(self, tag: str) -> Release | None:
        return (await self.session.execute(select(Release).where(Release.tag == tag))).scalar_one_or_none()

    async def add_release(self, release: Release) -> Release:
        self.session.add(release)
        await self.session.flush()
        return release


class ProposalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, proposal_id: int) -> Proposal | None:
        return await self.session.get(Proposal, proposal_id)

    async def add(self, proposal: Proposal) -> Proposal:
        self.session.add(proposal)
        await self.session.flush()
        return proposal

    async def reload(self, proposal: Proposal) -> Proposal:
        """Load relationships after writes (async sessions cannot lazy-load)."""
        await self.session.flush()
        await self.session.refresh(proposal, ["author", "resolved_by", "changes", "comments"])
        return proposal

    async def get_change(self, change_id: int) -> ProposalChange | None:
        return await self.session.get(ProposalChange, change_id)

    async def delete_changes(self, proposal: Proposal, ids: Iterable[int]) -> None:
        ids = set(ids)
        for change in [c for c in proposal.changes if c.id in ids]:
            proposal.changes.remove(change)
        await self.session.flush()

    async def add_comment(self, comment: ProposalComment) -> ProposalComment:
        self.session.add(comment)
        await self.session.flush()
        return comment

    async def list(
        self,
        *,
        statuses: Iterable[ProposalStatus] | None = None,
        author: str | None = None,
        source: str | None = None,
        entity_id: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Proposal], int]:
        stmt = select(Proposal)
        if statuses:
            stmt = stmt.where(Proposal.status.in_(list(statuses)))
        if author:
            # "user:<id>", "client:<fingerprint>" or a free-text name.
            kind, _, value = author.partition(":")
            if kind == "user":
                stmt = stmt.where(Proposal.author_id == value)
            elif kind == "client":
                stmt = stmt.where(Proposal.client_fingerprint == value, Proposal.author_id.is_(None))
            else:
                stmt = stmt.where(Proposal.author_name == author)
        if source:
            stmt = stmt.where(Proposal.source == source)
        if entity_id:
            stmt = stmt.where(
                Proposal.id.in_(select(ProposalChange.proposal_id).where(ProposalChange.entity_id == entity_id))
            )
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        stmt = stmt.order_by(Proposal.updated_at.desc()).offset(offset).limit(limit)
        return (await self.session.execute(stmt)).unique().scalars().all(), total

    async def pending_entities(self) -> dict[str, int]:
        """Entity id -> open proposal with a pending change to it."""
        stmt = (
            select(ProposalChange.entity_id, ProposalChange.proposal_id)
            .join(Proposal)
            .where(ProposalChange.status == ChangeStatus.pending, Proposal.status.in_(list(OPEN_STATUSES)))
        )
        return {entity_id: proposal_id for entity_id, proposal_id in await self.session.execute(stmt)}

    async def open_for_entities(self, ids: Iterable[str], *, exclude: int | None = None) -> Sequence[ProposalChange]:
        ids = list(set(ids))
        if not ids:
            return []
        stmt = (
            select(ProposalChange)
            .join(Proposal)
            .where(ProposalChange.entity_id.in_(ids), Proposal.status.in_(list(OPEN_STATUSES)))
        )
        if exclude is not None:
            stmt = stmt.where(Proposal.id != exclude)
        return (await self.session.execute(stmt)).scalars().all()

    async def authors(self) -> list[dict[str, Any]]:
        """Distinct proposers of open proposals, for the inbox filter."""
        rows = await self.session.execute(
            select(
                Proposal.author_id,
                Proposal.client_fingerprint,
                Proposal.author_name,
                func.count(),
                func.max(Proposal.updated_at),
            )
            .where(Proposal.status.in_(list(OPEN_STATUSES)))
            .group_by(Proposal.author_id, Proposal.client_fingerprint, Proposal.author_name)
        )
        return [
            {
                "author_id": a,
                "client": c,
                "name": n,
                "open": count,
                "last": last.isoformat() if isinstance(last, datetime) else last,
            }
            for a, c, n, count, last in rows.all()
        ]

    async def count_by(
        self,
        *,
        user_id: str | None = None,
        client: str | None = None,
        ip: str | None = None,
        since: datetime | None = None,
        open_only: bool = False,
    ) -> int:
        """Proposals of an account, or most guest proposals from this browser or
        this address — created since ``since``, or still waiting for review."""
        if user_id is not None:
            keys = [Proposal.author_id == user_id]
        else:
            keys = [
                and_(column == value, Proposal.author_id.is_(None))
                for column, value in ((Proposal.client_fingerprint, client), (Proposal.ip_fingerprint, ip))
                if value is not None
            ]
        counts = [0]
        for key in keys:
            stmt = select(func.count()).select_from(Proposal).where(key)
            if since is not None:
                stmt = stmt.where(Proposal.created_at >= since)
            if open_only:
                stmt = stmt.where(Proposal.status.in_(list(OPEN_STATUSES)))
            counts.append((await self.session.execute(stmt)).scalar_one())
        return max(counts)


class SuppressionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def all(self) -> Sequence[Suppression]:
        return (await self.session.execute(select(Suppression))).scalars().all()

    async def add(self, suppression: Suppression) -> Suppression:
        self.session.add(suppression)
        await self.session.flush()
        return suppression

    async def remove(self, finding_id: str) -> int:
        result = await self.session.execute(delete(Suppression).where(Suppression.finding_id == finding_id))
        return result.rowcount or 0


class JobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, job_id: str) -> Job | None:
        return await self.session.get(Job, job_id)

    async def by_cache_key(self, cache_key: str) -> Job | None:
        return (await self.session.execute(select(Job).where(Job.cache_key == cache_key))).scalar_one_or_none()

    async def add(self, job: Job) -> Job:
        self.session.add(job)
        await self.session.flush()
        return job

    async def next_queued(self) -> Job | None:
        stmt = select(Job).where(Job.status == JobStatus.queued).order_by(Job.created_at).limit(1)
        if self.session.bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def remove(self, job: Job) -> None:
        await self.session.delete(job)


class PublicationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, publication_id: str) -> Publication | None:
        return await self.session.get(Publication, publication_id)

    async def current(self) -> Publication | None:
        """What the public links serve: the newest finished build."""
        stmt = (
            select(Publication)
            .where(Publication.status == JobStatus.done)
            .order_by(Publication.finished_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def previous(self) -> Publication | None:
        """The finished build before the current one, kept for one more round."""
        stmt = (
            select(Publication)
            .where(Publication.status == JobStatus.done)
            .order_by(Publication.finished_at.desc())
            .offset(1)
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def find(self, revision_id: int, generator_version: int) -> Publication | None:
        """The latest build of a revision."""
        stmt = (
            select(Publication)
            .where(Publication.revision_id == revision_id, Publication.generator_version == generator_version)
            .order_by(Publication.generation.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def next_requested(self) -> Publication | None:
        stmt = (
            select(Publication)
            .where(Publication.status == JobStatus.queued)
            .order_by(Publication.started_at)
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def active(self) -> Publication | None:
        """The build under way or waiting, if any."""
        stmt = (
            select(Publication)
            .where(Publication.status.in_([JobStatus.queued, JobStatus.running]))
            .order_by(Publication.started_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def all(self) -> Sequence[Publication]:
        return (await self.session.execute(select(Publication))).scalars().all()

    async def remove(self, publication: Publication) -> None:
        await self.session.delete(publication)
