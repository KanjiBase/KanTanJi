"""Command-line administration.

    python -m kanjibase.cli create-user alice --role reviewer
    python -m kanjibase.cli reset-password admin             # locked out of the UI
    python -m kanjibase.cli import sheets/*.csv --merge-as admin
    python -m kanjibase.cli import-sheets --merge-as admin   # Google Drive
    python -m kanjibase.cli reference build
    python -m kanjibase.cli export ./mirror                   # one JSON file per entry (git mirror)
    python -m kanjibase.cli worker
    python -m kanjibase.cli publish                           # build the public downloads now
    python -m kanjibase.cli backfill-slugs --merge-as admin   # store link names, so renames keep them

``import-sheets`` reads ``KANJIBASE_GOOGLE_SERVICE`` (service-account JSON) and
``KANJIBASE_GOOGLE_FOLDER`` (Drive folder id); the old ``GOOGLE_SERVICE`` /
``FOLDER_ID`` names work too.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import sys
from pathlib import Path

from kanjibase.core.config import get_settings
from kanjibase.db.models import ChangeOp, ProposalSource, UserRole
from kanjibase.db.session import dispose_engine, session_scope
from kanjibase.domain.documents import EntityType
from kanjibase.domain.slugs import collection_slugs
from kanjibase.importers.planner import plan_import
from kanjibase.importers.sheet_rows import parse_sheets
from kanjibase.importers.sources import fetch_google_sheets, read_upload
from kanjibase.repositories import ContentRepository, ProposalRepository, SuppressionRepository, UserRepository
from kanjibase.services.auth import AuthService
from kanjibase.services.checks import CheckService
from kanjibase.services.content import ContentService
from kanjibase.services.proposals import Author, ChangeInput, ProposalService


async def _create_user(args) -> None:
    password = args.password or getpass.getpass("Password: ")
    async with session_scope() as session:
        user = await AuthService(UserRepository(session), get_settings()).create_user(
            username=args.username, password=password, role=UserRole(args.role)
        )
        print(f"Created {user.username} ({user.role.value})")


async def _set_role(args) -> None:
    async with session_scope() as session:
        user = await UserRepository(session).by_username(args.username)
        if user is None:
            sys.exit(f"No user {args.username!r}")
        user.role = UserRole(args.role)
        print(f"{user.username} is now {user.role.value}")


async def _reset_password(args) -> None:
    password = args.password or getpass.getpass("New password: ")
    async with session_scope() as session:
        users = UserRepository(session)
        user = await users.by_username(args.username)
        if user is None:
            sys.exit(f"No user {args.username!r}")
        AuthService(users, get_settings()).set_password(user, password)
        print(f"Password of {user.username} changed")


async def _import(sheets: dict, args, source: ProposalSource) -> None:
    from kanjibase.external.reference import get_reference

    settings = get_settings()
    async with session_scope() as session:
        content = ContentRepository(session)
        reference = get_reference(settings.data_dir, settings.primary_language)
        checks = CheckService(content, SuppressionRepository(session), reference, language=settings.primary_language)
        parsed = parse_sheets(sheets, language=settings.primary_language)
        plan = plan_import(parsed, await content.load_state(), language=settings.primary_language, mode=args.mode)
        for issue in plan.issues:
            print(f"  [{issue.severity}] {issue.sheet} row {issue.row}: {issue.message}")
        print(f"Changes: {json.dumps(plan.stats()['changes'], ensure_ascii=False)}")
        if not plan.changes:
            return
        user = await UserRepository(session).by_username(args.merge_as) if args.merge_as else None
        if args.merge_as and user is None:
            sys.exit(f"No user {args.merge_as!r}")
        service = ProposalService(ProposalRepository(session), content, ContentService(content, reference), checks, settings)
        author = Author(user=user, name="import")
        proposal = await service.create(
            title=args.title or f"Import {', '.join(sheets)}",
            description="Imported from the command line.",
            changes=plan.changes,
            author=author,
            source=source,
        )
        print(f"Opened proposal #{proposal.id}")
        if user is not None:
            revision = await service.merge(proposal, author)
            print(f"Merged as revision {revision}")


async def _import_files(args) -> None:
    sheets = {}
    for path in args.files:
        sheets.update(read_upload(Path(path).name, Path(path).read_bytes()))
    await _import(sheets, args, ProposalSource.csv)


async def _import_google(args) -> None:
    service = os.environ.get("KANJIBASE_GOOGLE_SERVICE") or os.environ.get("GOOGLE_SERVICE")
    folder = os.environ.get("KANJIBASE_GOOGLE_FOLDER") or os.environ.get("FOLDER_ID")
    if not service or not folder:
        sys.exit("Set KANJIBASE_GOOGLE_SERVICE (service account JSON) and KANJIBASE_GOOGLE_FOLDER.")
    await _import(fetch_google_sheets(service, folder), args, ProposalSource.sheets)


def _export_name(item) -> str:
    if item.type is EntityType.vocab:
        key = f"{item.data.get('kanji') or ''}_{item.data['tango']}"
    else:
        key = item.data.get("char") or item.data.get("name") or item.data.get("title") or ""
    safe = "".join(c for c in key if c.isalnum() or c in "_-")[:40]
    return f"{safe}__{item.id}.json"


async def _export(args) -> None:
    """Every entry as ``<type>/<key>__<id>.json`` — a diff-friendly mirror to commit to git."""
    out = Path(args.directory)
    async with session_scope() as session:
        content = ContentRepository(session)
        state = await content.load_state()
        head = await content.head_revision()
    written = set()
    for item in state:
        path = out / item.type.value / _export_name(item)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(item.data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.add(path)
    for stale in out.glob("*/*.json"):
        if stale not in written:
            stale.unlink()
    revision = head.id if head else 0
    (out / "REVISION").write_text(f"{revision}\n", encoding="utf-8")
    print(f"Wrote {len(written)} entries at revision {revision} to {out}")


async def _backfill_slugs(args) -> None:
    """Store every ordering's and section's current link name, so renames keep it."""
    from kanjibase.external.reference import get_reference

    settings = get_settings()
    async with session_scope() as session:
        content = ContentRepository(session)
        state = await content.load_state()
        slugs = collection_slugs((c.id, c.data) for c in state.collections)
        changes = []
        for collection in state.collections:
            named = slugs[collection.id]
            lessons = [{**lesson, "slug": named.sections.get(lesson["key"], lesson.get("slug"))} for lesson in collection.data.get("lessons", [])]
            data = {**collection.data, "slug": named.slug, "lessons": lessons}
            if data != collection.data:
                changes.append(ChangeInput(ChangeOp.update, EntityType.collection, collection.id, data))
        print(f"{len(changes)} orderings to update")
        if not changes:
            return
        user = await UserRepository(session).by_username(args.merge_as)
        if user is None:
            sys.exit(f"No user {args.merge_as!r}")
        reference = get_reference(settings.data_dir, settings.primary_language)
        checks = CheckService(content, SuppressionRepository(session), reference, language=settings.primary_language)
        service = ProposalService(ProposalRepository(session), content, ContentService(content, reference), checks, settings)
        author = Author(user=user, name="backfill-slugs")
        proposal = await service.create(
            title="Store link names of orderings and sections",
            description="Written by kanjibase backfill-slugs; every public link stays the same.",
            changes=changes,
            author=author,
            source=ProposalSource.api,
        )
        print(f"Merged as revision {await service.merge(proposal, author)}")


async def _backfill_sheets(args) -> None:
    """Add what older imports of these sheets lost; never overwrites (see importers.backfill)."""
    from kanjibase.external.reference import get_reference
    from kanjibase.importers.backfill import plan_backfill

    settings = get_settings()
    sheets = {}
    for path in args.files:
        sheets.update(read_upload(Path(path).name, Path(path).read_bytes()))
    async with session_scope() as session:
        content = ContentRepository(session)
        parsed = parse_sheets(sheets, language=settings.primary_language)
        for issue in parsed.issues:
            if issue.severity != "info":
                print(f"  [{issue.severity}] {issue.sheet} row {issue.row}: {issue.message}")
        plan = plan_backfill(parsed, await content.load_state(), language=settings.primary_language)
        for kind, items in plan.added.items():
            print(f"{kind} ({len(items)}):")
            for item in items:
                print(f"  {item}")
        print(f"Kept from the database ({len(plan.kept)}):")
        for item in plan.kept:
            print(f"  {item}")
        print(f"{len(plan.changes)} entries to change")
        if args.dry_run or not plan.changes:
            return
        user = await UserRepository(session).by_username(args.merge_as) if args.merge_as else None
        if args.merge_as and user is None:
            sys.exit(f"No user {args.merge_as!r}")
        reference = get_reference(settings.data_dir, settings.primary_language)
        checks = CheckService(content, SuppressionRepository(session), reference, language=settings.primary_language)
        service = ProposalService(ProposalRepository(session), content, ContentService(content, reference), checks, settings)
        author = Author(user=user, name="backfill-sheets")
        proposal = await service.create(
            title=args.title or "Doplnění dat ztracených při importu",
            description="Written by kanjibase backfill-sheets: only adds what earlier imports dropped; "
            "values edited since are kept.\n\n" + plan.summary(),
            changes=plan.changes,
            author=author,
            source=ProposalSource.api,
        )
        print(f"Opened proposal #{proposal.id}")
        if user is not None:
            print(f"Merged as revision {await service.merge(proposal, author)}")


async def _publish(_args) -> None:
    from kanjibase.services.publishing import publish_once

    built = await publish_once(get_settings())
    print(f"Published {built}" if built else "Nothing to publish")


async def _worker(_args) -> None:
    from kanjibase.services.generation import work_forever

    await work_forever(get_settings())


def _reference(args) -> None:
    from kanjibase.external.reference import build_reference

    build_reference(
        get_settings().data_dir,
        kanjidic_path=Path(args.kanjidic) if args.kanjidic else None,
        furigana_path=Path(args.furigana) if args.furigana else None,
        strokes_path=Path(args.strokes) if args.strokes else None,
    )
    print("Reference extracts written to", get_settings().external_dir)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="kanjibase")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create-user")
    p.add_argument("username")
    p.add_argument("--role", default="contributor", choices=[r.value for r in UserRole])
    p.add_argument("--password")
    p.set_defaults(run=_create_user)

    p = sub.add_parser("set-role")
    p.add_argument("username")
    p.add_argument("role", choices=[r.value for r in UserRole])
    p.set_defaults(run=_set_role)

    p = sub.add_parser("reset-password")
    p.add_argument("username")
    p.add_argument("--password")
    p.set_defaults(run=_reset_password)

    for name, fn in (("import", _import_files), ("import-sheets", _import_google)):
        p = sub.add_parser(name)
        if name == "import":
            p.add_argument("files", nargs="+")
        p.add_argument("--mode", choices=["merge", "mirror"], default="merge")
        p.add_argument("--title")
        p.add_argument("--merge-as", help="Merge right away as this reviewer (initial import).")
        p.set_defaults(run=fn)

    p = sub.add_parser("export")
    p.add_argument("directory")
    p.set_defaults(run=_export)

    p = sub.add_parser("worker")
    p.set_defaults(run=_worker)

    p = sub.add_parser("publish")
    p.set_defaults(run=_publish)

    p = sub.add_parser("backfill-slugs")
    p.add_argument("--merge-as", required=True, help="Reviewer who merges the change.")
    p.set_defaults(run=_backfill_slugs)

    p = sub.add_parser("backfill-sheets", help="Add data that earlier imports of these sheets dropped.")
    p.add_argument("files", nargs="+")
    p.add_argument("--title")
    p.add_argument("--dry-run", action="store_true", help="Only print what would be added.")
    p.add_argument("--merge-as", help="Merge right away as this reviewer; otherwise the proposal stays open.")
    p.set_defaults(run=_backfill_sheets)

    p = sub.add_parser("reference")
    p.add_argument("action", choices=["build"])
    p.add_argument("--kanjidic", help="Local kanjidic2.xml(.gz) instead of downloading.")
    p.add_argument("--furigana", help="Local JmdictFurigana.json instead of downloading.")
    p.add_argument("--strokes", help="Local hanzi-writer-data-ja checkout instead of downloading.")
    p.set_defaults(run=None)

    args = parser.parse_args(argv)
    if args.command == "reference":
        _reference(args)
        return

    async def run() -> None:
        try:
            await args.run(args)
        finally:
            await dispose_engine()

    asyncio.run(run())


if __name__ == "__main__":
    main()
