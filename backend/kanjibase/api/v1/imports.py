"""Importing sheets (CSV / JSON rows / Google Drive) as proposals."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, UploadFile

from kanjibase.api.deps import AuthorDep, CheckServiceDep, CurrentUserDep, ProposalServiceDep, SettingsDep
from kanjibase.core.errors import InvalidData
from kanjibase.db.models import ChangeOp, ProposalSource
from kanjibase.domain.documents import entity_key
from kanjibase.domain.state import Overlay
from kanjibase.importers.planner import ImportPlan, plan_import
from kanjibase.importers.sheet_rows import parse_sheets
from kanjibase.importers.sources import Rows, read_upload
from kanjibase.services.checks import delta_out
from kanjibase.services.proposals import proposal_summary

router = APIRouter(prefix="/imports", tags=["imports"])

Mode = Literal["merge", "mirror"]
MAX_PREVIEW_CHANGES = 300
MAX_TITLE = 256


def _default_title(names: list[str]) -> str:
    """Name as many sheets as fit the title column; the description lists them all."""
    title = f"Import {', '.join(names)}"
    for shown in range(len(names) - 1, 0, -1):
        if len(title) <= MAX_TITLE:
            break
        title = f"Import {', '.join(names[:shown])} and {len(names) - shown} more"
    return title[:MAX_TITLE]


async def _read(files: list[UploadFile], settings) -> dict[str, Rows]:
    if not files:
        raise InvalidData("Upload at least one CSV or JSON file.")
    sheets: dict[str, Rows] = {}
    for upload in files:
        raw = await upload.read()
        if len(raw) > settings.max_upload_bytes * 5:
            raise InvalidData(f"{upload.filename} is too large.")
        try:
            sheets.update(read_upload(upload.filename or "upload.csv", raw))
        except ValueError as exc:
            raise InvalidData(f"{upload.filename}: {exc}") from exc
    return sheets


async def _plan(sheets: dict[str, Rows], mode: Mode, checks, settings) -> tuple[ImportPlan, Any, Any]:
    parsed = parse_sheets(sheets, language=settings.primary_language)
    state, _ = await checks.head()
    plan = plan_import(parsed, state, language=settings.primary_language, mode=mode, tags=checks.reference.tags)
    overlay = [
        Overlay(c.entity_id, c.entity_type, None if c.op is ChangeOp.delete else c.data)
        for c in plan.changes
        if c.entity_id
    ]
    delta = (await checks.delta(overlay))[0] if overlay else None
    return plan, state, delta


@router.post("/preview")
async def preview(
    _: CurrentUserDep,
    checks: CheckServiceDep,
    settings: SettingsDep,
    files: Annotated[list[UploadFile], File()],
    mode: Annotated[Mode, Form()] = "merge",
) -> dict[str, Any]:
    """Dry run: parse problems, what would change, and the quality impact."""
    plan, state, delta = await _plan(await _read(files, settings), mode, checks, settings)
    sample = []
    for change in plan.changes[:MAX_PREVIEW_CHANGES]:
        head = state.get(change.entity_id) if change.entity_id else None
        data = change.data or (head.data if head else {})
        sample.append(
            {
                "op": change.op.value,
                "entity_type": change.entity_type.value,
                "key": entity_key(change.entity_type, data),
                "before": head.data if head else None,
                "after": change.data,
            }
        )
    return {
        "stats": plan.stats(),
        "issues": [i.as_dict() for i in plan.issues],
        "changes": sample,
        "change_total": len(plan.changes),
        "checks": delta_out(delta) if delta else None,
    }


@router.post("", status_code=201)
async def create(
    user: CurrentUserDep,
    author: AuthorDep,
    checks: CheckServiceDep,
    proposals: ProposalServiceDep,
    settings: SettingsDep,
    files: Annotated[list[UploadFile], File()],
    mode: Annotated[Mode, Form()] = "merge",
    title: Annotated[str, Form(max_length=MAX_TITLE)] = "",
) -> dict[str, Any]:
    sheets = await _read(files, settings)
    plan, _, _ = await _plan(sheets, mode, checks, settings)
    if not plan.changes:
        raise InvalidData("The sheets match the current data — nothing to propose.")
    issues = [i for i in plan.issues if i.severity != "info"]
    description = f"Imported from {', '.join(sheets)} ({mode})."
    if issues:
        description += "\n\nRows skipped or adjusted during parsing:\n" + "\n".join(
            f"- {i.sheet} row {i.row}: {i.message}" for i in issues[:100]
        )
    proposal = await proposals.create(
        title=title or _default_title(list(sheets)),
        description=description,
        changes=plan.changes,
        author=author,
        source=ProposalSource.csv,
    )
    await proposals.proposals.reload(proposal)
    return proposal_summary(proposal)
