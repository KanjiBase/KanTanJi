"""ORM models.

Content is stored as typed JSON documents (:mod:`kanjibase.domain.documents`):

* ``entity`` holds the current state (the "head") — one row per kanji, word,
  collection or asset;
* ``revision`` + ``entity_version`` are the append-only history. Every accepted
  change writes the full new document, so any past state can be rebuilt and every
  entity has a blame log;
* ``proposal`` + ``proposal_change`` are pending edits — the pull requests.
  Nothing reaches ``entity`` except by merging a proposal.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kanjibase.db.base import Base, JsonType, TimestampMixin, utcnow


def new_id() -> str:
    return str(uuid.uuid4())


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e], native_enum=False, length=32)


class UserRole(str, enum.Enum):
    contributor = "contributor"
    reviewer = "reviewer"
    admin = "admin"


#: Roles allowed to merge or reject proposals.
REVIEW_ROLES = frozenset({UserRole.reviewer, UserRole.admin})


class ChangeOp(str, enum.Enum):
    create = "create"
    update = "update"
    delete = "delete"


class ProposalStatus(str, enum.Enum):
    open = "open"
    changes_requested = "changes_requested"
    merged = "merged"
    rejected = "rejected"
    withdrawn = "withdrawn"


OPEN_STATUSES = frozenset({ProposalStatus.open, ProposalStatus.changes_requested})


class ProposalSource(str, enum.Enum):
    web = "web"
    csv = "csv"
    sheets = "sheets"
    autofix = "autofix"
    api = "api"


class ChangeStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"


class JobStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class User(TimestampMixin, Base):
    __tablename__ = "user"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    email: Mapped[str | None] = mapped_column(String(256))
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[UserRole] = mapped_column(_enum(UserRole, "kb_user_role"), default=UserRole.contributor)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: Content languages whose texts this user may review and merge without
    #: the reviewer role (only proposals that change nothing but those texts).
    review_languages: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)


class Revision(Base):
    __tablename__ = "revision"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    author_id: Mapped[str | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    #: Who wrote the change (may be anonymous); ``author_id`` is who merged it.
    proposer: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    #: Plain integer, not a foreign key: proposals already point at revisions and
    #: a cycle would complicate table creation for no gain.
    proposal_id: Mapped[int | None] = mapped_column(Integer)
    change_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    author: Mapped[User | None] = relationship(lazy="joined")


class Entity(Base):
    __tablename__ = "entity"
    __table_args__ = (
        Index("ix_entity_type_key", "type", "key"),
        Index("ix_entity_type_parent", "type", "parent"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Display key: the character, the bare word, the collection name.
    key: Mapped[str] = mapped_column(String(256), nullable=False)
    #: For words: the kanji they are listed under.
    parent: Mapped[str | None] = mapped_column(String(16))
    data: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False)
    revision_id: Mapped[int] = mapped_column(ForeignKey("revision.id"), nullable=False)
    created_revision_id: Mapped[int] = mapped_column(ForeignKey("revision.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class EntityVersion(Base):
    __tablename__ = "entity_version"
    __table_args__ = (Index("ix_entity_version_entity", "entity_id", "revision_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    revision_id: Mapped[int] = mapped_column(ForeignKey("revision.id"), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(16), nullable=False)
    key: Mapped[str] = mapped_column(String(256), nullable=False)
    op: Mapped[ChangeOp] = mapped_column(_enum(ChangeOp, "kb_change_op"), nullable=False)
    #: Full document after the change; ``None`` for deletions.
    data: Mapped[dict[str, Any] | None] = mapped_column(JsonType)


class Release(Base):
    __tablename__ = "release"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tag: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    revision_id: Mapped[int] = mapped_column(ForeignKey("revision.id"), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Proposal(TimestampMixin, Base):
    __tablename__ = "proposal"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[ProposalStatus] = mapped_column(
        _enum(ProposalStatus, "kb_proposal_status"), default=ProposalStatus.open, nullable=False, index=True
    )
    source: Mapped[ProposalSource] = mapped_column(
        _enum(ProposalSource, "kb_proposal_source"), default=ProposalSource.web, nullable=False
    )

    # -- who --------------------------------------------------------------
    author_id: Mapped[str | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"), index=True)
    #: Self-reported by anonymous contributors; the username otherwise.
    author_name: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    author_email: Mapped[str | None] = mapped_column(String(256))
    #: Keyed hash of the anonymous browser token — groups one person's proposals.
    client_fingerprint: Mapped[str | None] = mapped_column(String(32), index=True)
    ip_fingerprint: Mapped[str | None] = mapped_column(String(32))

    base_revision_id: Mapped[int | None] = mapped_column(ForeignKey("revision.id"))
    merged_revision_id: Mapped[int | None] = mapped_column(ForeignKey("revision.id"))
    resolved_by_id: Mapped[str | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: ``{"error": n, "warning": n, "info": n}`` introduced by the proposal; cached for the inbox.
    check_summary: Mapped[dict[str, int]] = mapped_column(JsonType, default=dict, nullable=False)

    author: Mapped[User | None] = relationship(foreign_keys=[author_id], lazy="joined")
    resolved_by: Mapped[User | None] = relationship(foreign_keys=[resolved_by_id], lazy="joined")
    changes: Mapped[list[ProposalChange]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="ProposalChange.position",
        lazy="selectin",
    )
    comments: Mapped[list[ProposalComment]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="ProposalComment.created_at",
        lazy="selectin",
    )


class ProposalChange(Base):
    __tablename__ = "proposal_change"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("proposal.id", ondelete="CASCADE"), nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(16), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    op: Mapped[ChangeOp] = mapped_column(_enum(ChangeOp, "kb_change_op"), nullable=False)
    #: Document as the proposer saw it (``None`` for creations) — the merge base.
    base: Mapped[dict[str, Any] | None] = mapped_column(JsonType)
    #: Proposed document (``None`` for deletions).
    data: Mapped[dict[str, Any] | None] = mapped_column(JsonType)
    status: Mapped[ChangeStatus] = mapped_column(
        _enum(ChangeStatus, "kb_change_status"), default=ChangeStatus.pending, nullable=False
    )

    proposal: Mapped[Proposal] = relationship(back_populates="changes")


class ProposalComment(Base):
    __tablename__ = "proposal_comment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("proposal.id", ondelete="CASCADE"), nullable=False, index=True)
    change_id: Mapped[int | None] = mapped_column(ForeignKey("proposal_change.id", ondelete="SET NULL"))
    author_id: Mapped[str | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    author_name: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    proposal: Mapped[Proposal] = relationship(back_populates="comments")


class Suppression(Base):
    """A finding a reviewer marked as intended (a proper noun in capitals, ...)."""

    __tablename__ = "suppression"

    finding_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    rule: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Job(Base):
    """A generation request run by the worker (``kanjibase worker``)."""

    __tablename__ = "job"
    __table_args__ = (UniqueConstraint("cache_key", name="uq_job_cache_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False)
    revision_id: Mapped[int] = mapped_column(Integer, nullable=False)
    #: ``hash(kind, params, revision)`` — identical requests share one build.
    cache_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        _enum(JobStatus, "kb_job_status"), default=JobStatus.queued, nullable=False, index=True
    )
    #: Storage path of the produced file and its download name.
    result_file: Mapped[str | None] = mapped_column(String(512))
    result_name: Mapped[str | None] = mapped_column(String(256))
    error: Mapped[str | None] = mapped_column(Text)
    requested_by_id: Mapped[str | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Publication(Base):
    """The full set of ready-made downloads for one revision."""

    __tablename__ = "publication"
    __table_args__ = (
        UniqueConstraint("revision_id", "generator_version", "generation", name="uq_publication_revision_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    revision_id: Mapped[int] = mapped_column(ForeignKey("revision.id"), nullable=False)
    #: ``GENERATOR_VERSION`` that built it; raising that rebuilds the same revision.
    generator_version: Mapped[int] = mapped_column(Integer, nullable=False)
    #: Counts builds of the same revision someone asked for by hand.
    generation: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: Rebuild every file instead of reusing the unchanged ones.
    force: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: What is being built, for the Downloads page.
    progress: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        _enum(JobStatus, "kb_job_status"), default=JobStatus.running, nullable=False, index=True
    )
    #: Orderings, sections and their files: all a public URL resolves against.
    manifest: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    #: Touched after each file; a build that stops touching it has died.
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


__all__ = [
    "ChangeOp",
    "ChangeStatus",
    "Entity",
    "EntityVersion",
    "Job",
    "JobStatus",
    "OPEN_STATUSES",
    "Proposal",
    "ProposalChange",
    "ProposalComment",
    "ProposalSource",
    "ProposalStatus",
    "Publication",
    "REVIEW_ROLES",
    "Release",
    "Revision",
    "Suppression",
    "User",
    "UserRole",
]
