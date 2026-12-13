"""Proposals: open, review, merge, reject — singly or in bulk."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from kanjibase.api.deps import AuthorDep, CurrentUserDep, ProposalServiceDep
from kanjibase.db.models import OPEN_STATUSES, ChangeOp, ProposalSource, ProposalStatus
from kanjibase.domain.documents import EntityType
from kanjibase.services.proposals import ChangeInput, proposal_summary

router = APIRouter(prefix="/proposals", tags=["proposals"])


class ChangeIn(BaseModel):
    op: ChangeOp
    entity_type: EntityType
    entity_id: str | None = None
    data: dict[str, Any] | None = None

    def to_input(self) -> ChangeInput:
        return ChangeInput(self.op, self.entity_type, self.entity_id, self.data)


class ProposalIn(BaseModel):
    title: str = Field("", max_length=256)
    description: str = ""
    changes: list[ChangeIn] = Field(min_length=1)
    #: Anonymous contributors may leave a contact.
    author_name: str | None = Field(None, max_length=128)
    author_email: str | None = Field(None, max_length=256)


class MergeIn(BaseModel):
    change_ids: list[int] | None = None
    message: str | None = None
    #: change id -> document to merge instead of the proposed one.
    overrides: dict[int, dict[str, Any]] | None = None


class RejectIn(BaseModel):
    change_ids: list[int] | None = None
    reason: str = ""


class ReasonIn(BaseModel):
    reason: str = ""


class CommentIn(BaseModel):
    body: str = Field(min_length=1)
    change_id: int | None = None


class ChangeEditIn(BaseModel):
    data: dict[str, Any]


class BulkIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)
    action: Literal["merge", "reject"]
    reason: str = ""


@router.post("", status_code=201)
async def create(body: ProposalIn, author: AuthorDep, service: ProposalServiceDep) -> dict[str, Any]:
    if author.user is None and (body.author_name or body.author_email):
        from dataclasses import replace

        author = replace(author, name=body.author_name or author.name, email=body.author_email)
    proposal = await service.create(
        title=body.title,
        description=body.description,
        changes=[c.to_input() for c in body.changes],
        author=author,
        source=ProposalSource.web,
    )
    await service.proposals.reload(proposal)
    return proposal_summary(proposal, show_contact=True)  # the author's own proposal


@router.get("")
async def list_proposals(
    service: ProposalServiceDep,
    viewer: AuthorDep,
    status: list[ProposalStatus] | None = Query(None),
    open: bool = False,
    author: str | None = None,
    source: ProposalSource | None = None,
    entity_id: str | None = None,
    sort: Literal["updated", "created", "trusted", "author", "issues", "size"] = "trusted",
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
) -> dict[str, Any]:
    statuses = list(OPEN_STATUSES) if open else status
    if author == "me":
        # The viewer's own proposals: by account, or for guests by this browser's token.
        if viewer.user is not None:
            author = f"user:{viewer.user.id}"
        elif (client := service.client_fingerprint(viewer)) is not None:
            author = f"client:{client}"
        else:
            return {"total": 0, "items": []}
    # Sorting needs the whole filtered set; open queues are small enough.
    rows, total = await service.proposals.list(
        statuses=statuses, author=author, source=source.value if source else None, entity_id=entity_id, limit=5000
    )
    items = [proposal_summary(p, show_contact=viewer.is_reviewer) for p in rows]
    keys = {
        "updated": lambda p: p["updated_at"],
        "created": lambda p: p["created_at"],
        "trusted": lambda p: (p["trusted"], p["updated_at"]),
        "author": lambda p: (p["author"]["name"].lower(), p["author"]["client"] or "", p["updated_at"]),
        "issues": lambda p: (p["check_summary"].get("error", 0), p["check_summary"].get("warning", 0)),
        "size": lambda p: sum(p["counts"].values()),
    }
    reverse = sort != "author"
    items.sort(key=keys[sort], reverse=reverse)
    return {"total": total, "items": items[offset : offset + limit]}


@router.get("/authors")
async def authors(service: ProposalServiceDep) -> list[dict[str, Any]]:
    return await service.proposals.authors()


@router.post("/bulk")
async def bulk(body: BulkIn, _: CurrentUserDep, author: AuthorDep, service: ProposalServiceDep) -> list[dict[str, Any]]:
    """Reviewers, and reviewers of a language for proposals that only change its texts."""
    return await service.bulk(body.ids, body.action, author, body.reason)


@router.get("/{proposal_id}")
async def detail(
    proposal_id: int,
    author: AuthorDep,
    service: ProposalServiceDep,
    offset: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=2000),
    q: str | None = None,
    state: str | None = None,
) -> dict[str, Any]:
    proposal = await service.get(proposal_id)
    return await service.detail(proposal, author, offset=offset, limit=limit, query=q, state=state)


async def _reloaded(service, proposal_id: int, author) -> dict[str, Any]:
    proposal = await service.get(proposal_id)
    await service.proposals.reload(proposal)
    return await service.detail(proposal, author)


@router.post("/{proposal_id}/changes")
async def add_changes(
    proposal_id: int, body: list[ChangeIn], author: AuthorDep, service: ProposalServiceDep
) -> dict[str, Any]:
    await service.add_changes(await service.get(proposal_id), [c.to_input() for c in body], author)
    return await _reloaded(service, proposal_id, author)


@router.put("/{proposal_id}/changes/{change_id}")
async def edit_change(
    proposal_id: int, change_id: int, body: ChangeEditIn, author: AuthorDep, service: ProposalServiceDep
) -> dict[str, Any]:
    await service.edit_change(await service.get(proposal_id), change_id, body.data, author)
    return await _reloaded(service, proposal_id, author)


@router.delete("/{proposal_id}/changes/{change_id}")
async def remove_change(
    proposal_id: int, change_id: int, author: AuthorDep, service: ProposalServiceDep
) -> dict[str, Any]:
    await service.remove_change(await service.get(proposal_id), change_id, author)
    return await _reloaded(service, proposal_id, author)


@router.post("/{proposal_id}/merge")
async def merge(proposal_id: int, body: MergeIn, author: AuthorDep, service: ProposalServiceDep) -> dict[str, Any]:
    revision_id = await service.merge(
        await service.get(proposal_id),
        author,
        change_ids=body.change_ids,
        message=body.message,
        overrides=body.overrides,
    )
    return {"revision_id": revision_id, "proposal": await _reloaded(service, proposal_id, author)}


@router.post("/{proposal_id}/reject")
async def reject(proposal_id: int, body: RejectIn, author: AuthorDep, service: ProposalServiceDep) -> dict[str, Any]:
    await service.reject(await service.get(proposal_id), author, change_ids=body.change_ids, reason=body.reason)
    return await _reloaded(service, proposal_id, author)


@router.post("/{proposal_id}/request-changes")
async def request_changes(
    proposal_id: int, body: ReasonIn, author: AuthorDep, service: ProposalServiceDep
) -> dict[str, Any]:
    await service.request_changes(await service.get(proposal_id), author, body.reason)
    return await _reloaded(service, proposal_id, author)


@router.post("/{proposal_id}/withdraw")
async def withdraw(proposal_id: int, author: AuthorDep, service: ProposalServiceDep) -> dict[str, Any]:
    await service.withdraw(await service.get(proposal_id), author)
    return await _reloaded(service, proposal_id, author)


@router.post("/{proposal_id}/comments", status_code=201)
async def comment(proposal_id: int, body: CommentIn, author: AuthorDep, service: ProposalServiceDep) -> dict[str, Any]:
    await service.comment(await service.get(proposal_id), body.body, author, body.change_id)
    return await _reloaded(service, proposal_id, author)
