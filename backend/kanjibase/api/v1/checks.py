"""Data-quality checks: dashboard, live preview of unsaved edits, autofixes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from kanjibase.api.deps import AuthorDep, CheckServiceDep, ProposalServiceDep, ReviewerDep
from kanjibase.api.v1.proposals import ChangeIn
from kanjibase.checks.engine import all_rules
from kanjibase.core.errors import NotFound
from kanjibase.db.models import ChangeOp, ProposalSource
from kanjibase.domain.state import Overlay
from kanjibase.services.checks import delta_out
from kanjibase.services.content import validated
from kanjibase.services.proposals import ChangeInput, proposal_summary

router = APIRouter(prefix="/checks", tags=["checks"])


@router.get("/rules")
async def rules() -> list[dict[str, Any]]:
    return [r.as_dict() for r in all_rules()]


@router.get("/health")
async def health(checks: CheckServiceDep) -> dict[str, Any]:
    return await checks.health()


class PreviewIn(BaseModel):
    changes: list[ChangeIn] = Field(min_length=1, max_length=5000)


@router.post("/preview")
async def preview(body: PreviewIn, checks: CheckServiceDep) -> dict[str, Any]:
    """What these (unsaved) changes would do to data quality — powers the live
    feedback in the editor before anything is proposed."""
    overlay = []
    for change in body.changes:
        entity_id = change.entity_id or "preview"
        if change.op is ChangeOp.delete:
            overlay.append(Overlay(entity_id, change.entity_type, None))
        else:
            overlay.append(Overlay(entity_id, change.entity_type, validated(change.entity_type, change.data)))
    delta, _ = await checks.delta(overlay)
    return delta_out(delta)


class FixIn(BaseModel):
    finding_ids: list[str] = Field(min_length=1, max_length=2000)
    title: str = ""


@router.post("/fixes", status_code=201)
async def propose_fixes(
    body: FixIn, author: AuthorDep, checks: CheckServiceDep, proposals: ProposalServiceDep
) -> dict[str, Any]:
    """Bundle the fixes of the chosen findings into one proposal.

    Several fixes for one entry are applied one after another, so a
    capitalisation fix and a whitespace fix of the same meaning both land.
    """
    fixed, labels = await checks.compose_fixes(body.finding_ids)
    changes = [ChangeInput(ChangeOp.update, o.type, o.id, o.data) for o in fixed.values()]
    if not changes:
        raise NotFound("None of these findings has an automatic fix (or they are already fixed).")
    proposal = await proposals.create(
        title=body.title or f"Automatic fixes ({len(changes)} entries)",
        description="Generated from data-quality findings:\n" + "\n".join(f"- {label}" for label in labels[:50]),
        changes=changes,
        author=author,
        source=ProposalSource.autofix,
    )
    await proposals.proposals.reload(proposal)
    return proposal_summary(proposal)


class SuppressIn(BaseModel):
    finding_id: str
    reason: str = ""


@router.post("/suppressions", status_code=204)
async def suppress(body: SuppressIn, reviewer: ReviewerDep, checks: CheckServiceDep) -> None:
    _, report = await checks.head()
    finding = next((f for f in report.findings if f.fingerprint == body.finding_id), None)
    if finding is None:
        raise NotFound("Finding not found (already fixed?).")
    await checks.suppress(finding.as_dict(), reason=body.reason, user=reviewer)


@router.delete("/suppressions/{finding_id}", status_code=204)
async def unsuppress(finding_id: str, _: ReviewerDep, checks: CheckServiceDep) -> None:
    await checks.unsuppress(finding_id)
