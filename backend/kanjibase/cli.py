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
    python -m kanjibase.cli reference tags --genki ../data/genki.csv --jlpt --wanikani
    python -m kanjibase.cli import-genki ../data/genki.csv --dry-run --report genki-report.csv
    python -m kanjibase.cli backfill-tags --dry-run           # Genki / JLPT / WaniKani tags, add-only
    python -m kanjibase.cli split-translations --dry-run      # store entry texts as translations
    python -m kanjibase.cli apply-changeset changes.json --dry-run  # reviewed edits -> open proposal

``import-sheets`` reads ``KANJIBASE_GOOGLE_SERVICE`` (service-account JSON) and
``KANJIBASE_GOOGLE_FOLDER`` (Drive folder id); the old ``GOOGLE_SERVICE`` /
``FOLDER_ID`` names work too. ``reference tags --wanikani`` reads
``WANIKANI_API_TOKEN`` (without it only kanji get WaniKani levels).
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
from kanjibase.domain.translations import TRANSLATION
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
        plan = plan_import(
            parsed, await content.load_state(), language=settings.primary_language, mode=args.mode, tags=reference.tags
        )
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
    """Every entry as ``<type>/<key>__<id>.json`` and every stored translation
    as ``translation/<lang>__<id>.json`` — a diff-friendly mirror to commit to git."""
    out = Path(args.directory)
    async with session_scope() as session:
        content = ContentRepository(session)
        state = await content.load_state()
        translations = await content.stored_translations()
        head = await content.head_revision()
    files = [(out / item.type.value / _export_name(item), item.data) for item in state]
    files += [(out / TRANSLATION / f"{data['lang']}__{entity_id}.json", data) for entity_id, data in translations]
    written = set()
    for path, data in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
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
    from kanjibase.importers.tags import tag_changes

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
        plan.changes = tag_changes(plan.changes, get_reference(settings.data_dir, settings.primary_language).tags)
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


async def _open_proposal(session, content, args, *, name: str, title: str, description: str, changes, source) -> None:
    """Open a proposal with ``changes``; merge it when ``--merge-as`` names a reviewer."""
    from kanjibase.external.reference import get_reference

    settings = get_settings()
    user = await UserRepository(session).by_username(args.merge_as) if args.merge_as else None
    if args.merge_as and user is None:
        sys.exit(f"No user {args.merge_as!r}")
    reference = get_reference(settings.data_dir, settings.primary_language)
    checks = CheckService(content, SuppressionRepository(session), reference, language=settings.primary_language)
    service = ProposalService(ProposalRepository(session), content, ContentService(content, reference), checks, settings)
    author = Author(user=user, name=name)
    proposal = await service.create(title=title, description=description, changes=changes, author=author, source=source)
    print(f"Opened proposal #{proposal.id}")
    if user is not None:
        print(f"Merged as revision {await service.merge(proposal, author)}")


async def _apply_changeset(args) -> None:
    """Open a proposal from a reviewed changeset file, replayed onto the current head.

    The file is a JSON list of ``{op, entity_type, entity_id, label, base, data}``
    prepared against a backup. ``base`` is the entry as the backup had it; where the
    database has moved since, the change is merged field by field (as proposals
    rebase). An entry whose field the database changed differently, an update of a
    deleted entry or a create of a word that exists by now is left out and listed.
    """
    from kanjibase.domain import furigana
    from kanjibase.domain.diff import merge3
    from kanjibase.external.reference import get_reference
    from kanjibase.importers.tags import tag_changes

    settings = get_settings()
    entries = json.loads(Path(args.file).read_text(encoding="utf-8"))
    async with session_scope() as session:
        content = ContentRepository(session)
        state = await content.load_state()
        changes: list[ChangeInput] = []
        rebased: list[str] = []
        skipped: list[str] = []
        for entry in entries:
            label = entry.get("label") or entry["entity_id"]
            entity_type = EntityType(entry["entity_type"])
            if entry["op"] == "create":
                data = entry["data"]
                home = data.get("kanji") or data.get("anchor")
                surface = furigana.strip(data.get("tango", ""))
                if state.get(entry["entity_id"]) is not None or (
                    entity_type is EntityType.vocab
                    and any(furigana.strip(w.data["tango"]) == surface for w in state.vocab_by_kanji.get(home, []))
                ):
                    skipped.append(f"{label}: exists by now")
                    continue
                changes.append(ChangeInput(ChangeOp.create, entity_type, entry["entity_id"], data))
                continue
            head = state.get(entry["entity_id"])
            if head is None:
                skipped.append(f"{label}: deleted since the backup")
                continue
            data = entry["data"]
            if head.data != entry["base"]:
                merged = merge3(entry["base"], head.data, data)
                if merged.conflicts:
                    skipped.append(f"{label}: changed since the backup in {', '.join(merged.conflicts)}")
                    continue
                rebased.append(label)
                data = merged.merged
            if data != head.data:
                changes.append(ChangeInput(ChangeOp.update, entity_type, entry["entity_id"], data))
        changes = tag_changes(changes, get_reference(settings.data_dir, settings.primary_language).tags)
        print(f"{len(changes)} entries to change ({sum(c.op is ChangeOp.create for c in changes)} new)")
        print(f"Merged onto entries edited since the backup ({len(rebased)}):")
        for line in rebased:
            print(f"  {line}")
        print(f"Left out, review by hand ({len(skipped)}):")
        for line in skipped:
            print(f"  {line}")
        if args.dry_run or not changes:
            return
        await _open_proposal(
            session,
            content,
            args,
            name="apply-changeset",
            title=args.title or f"Changes from {Path(args.file).name}",
            description=f"Written by kanjibase apply-changeset from {Path(args.file).name}."
            + (f"\n\nLeft out (changed since): {len(skipped)}" if skipped else ""),
            changes=changes,
            source=ProposalSource.sheets,
        )


async def _backfill_tags(args) -> None:
    """Add Genki / JLPT / WaniKani tags to every kanji and word; never removes one."""
    from kanjibase.external.reference import get_reference
    from kanjibase.importers.tags import plan_tag_backfill

    settings = get_settings()
    index = get_reference(settings.data_dir, settings.primary_language).tags
    if not index:
        sys.exit("No tag lists installed - run `kanjibase reference tags` first.")
    print(f"Tag lists installed: {', '.join(sorted(index.namespaces))}")
    async with session_scope() as session:
        content = ContentRepository(session)
        plan = plan_tag_backfill(await content.load_state(), index)
        print(plan.summary())
        if args.verbose and plan.stale:
            print("Tags the lists do not support (fix by hand if wrong):")
            for line in plan.stale:
                print(f"  {line}")
        if args.dry_run or not plan.changes:
            return
        await _open_proposal(
            session,
            content,
            args,
            name="backfill-tags",
            title=args.title or "Štítky Genki / JLPT / WaniKani",
            description="Written by kanjibase backfill-tags: only adds tags from the reference lists; "
            "existing tags are kept.\n\n" + plan.summary(),
            changes=plan.changes,
            source=ProposalSource.api,
        )


async def _import_genki(args) -> None:
    """Create the Genki words the database lacks; report on the whole list."""
    from kanjibase.external.reference import get_reference
    from kanjibase.external.tag_sources import load_genki_hints, parse_genki
    from kanjibase.importers.genki import plan_genki_import, write_report

    settings = get_settings()
    reference = get_reference(settings.data_dir, settings.primary_language)
    genki = parse_genki(Path(args.file).read_text(encoding="utf-8-sig"))
    async with session_scope() as session:
        content = ContentRepository(session)
        own: set[str] = set()
        if args.repair_since is not None:
            from sqlalchemy import select

            from kanjibase.db.models import Entity

            rows = await session.execute(
                select(Entity.id).where(Entity.type == EntityType.vocab.value, Entity.created_revision_id > args.repair_since)
            )
            own = set(rows.scalars().all())
            print(f"Words created after revision {args.repair_since}: {len(own)}")
        plan = plan_genki_import(
            genki,
            await content.load_state(),
            reference,
            language=settings.primary_language,
            genki_hints=load_genki_hints(settings.external_dir),
            tags=reference.tags,
            allow_orphans=args.allow_orphans,
            own=own,
        )
        print(plan.summary())
        print("Per lesson:")
        for lesson, counts in plan.per_lesson().items():
            print(f"  L{lesson:02d}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        if args.report:
            write_report(plan, Path(args.report))
            print(f"Report written to {args.report}")
        if args.dry_run or not plan.changes:
            return
        await _open_proposal(
            session,
            content,
            args,
            name="import-genki",
            title=args.title or "Slovíčka Genki I + II",
            description="Written by kanjibase import-genki: words of Genki I + II missing from the database. "
            "Czech meanings come from the list's fifth column, English from the third.\n\n" + plan.summary(),
            changes=plan.changes,
            source=ProposalSource.csv,
        )


async def _split_translations(args) -> None:
    """Store the texts of entries written before translations existed as translation entities."""
    from kanjibase.external.reference import get_reference
    from kanjibase.services.translations import apply_split, plan_split

    settings = get_settings()
    async with session_scope() as session:
        content = ContentRepository(session)
        plan = plan_split(await content.combined_entities(), content.primary, content.languages)
        print(plan.summary())
        if args.dry_run or not plan.ready:
            return
        service = ContentService(content, get_reference(settings.data_dir, settings.primary_language))
        revision = await apply_split(plan, service)
        print(f"Revision {revision.id}: {len(plan.ready)} entries split" if revision else "Nothing to split")


async def _publish(_args) -> None:
    from kanjibase.services.publishing import publish_once

    built = await publish_once(get_settings())
    print(f"Published {built}" if built else "Nothing to publish")


async def _worker(_args) -> None:
    from kanjibase.services.generation import work_forever

    await work_forever(get_settings())


def _reference(args) -> None:
    from kanjibase.external.reference import build_reference

    if args.action == "tags":
        from kanjibase.external.tag_sources import build_tag_sources

        if not (args.genki or args.jlpt or args.wanikani):
            sys.exit("Name at least one list: --genki PATH, --jlpt, --wanikani")
        written = build_tag_sources(
            get_settings().data_dir,
            genki_path=Path(args.genki) if args.genki else None,
            jlpt=args.jlpt,
            jlpt_dir=Path(args.jlpt_dir) if args.jlpt_dir else None,
            kanji_data_path=Path(args.kanji_data) if args.kanji_data else None,
            wanikani=args.wanikani,
            wanikani_token=os.environ.get("WANIKANI_API_TOKEN"),
        )
        print("Tag lists written:", ", ".join(written))
        return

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

    p = sub.add_parser("apply-changeset", help="Open a proposal from a reviewed changeset (JSON).")
    p.add_argument("file")
    p.add_argument("--title")
    p.add_argument("--dry-run", action="store_true", help="Only print what would change.")
    p.add_argument("--merge-as", help="Merge right away as this reviewer; otherwise the proposal stays open.")
    p.set_defaults(run=_apply_changeset)

    p = sub.add_parser("backfill-tags", help="Add Genki / JLPT / WaniKani tags to existing kanji and words.")
    p.add_argument("--title")
    p.add_argument("--dry-run", action="store_true", help="Only print what would be added.")
    p.add_argument("--verbose", action="store_true", help="List tags the lists do not support.")
    p.add_argument("--merge-as", help="Merge right away as this reviewer; otherwise the proposal stays open.")
    p.set_defaults(run=_backfill_tags)

    p = sub.add_parser("import-genki", help="Create Genki I + II words the database lacks.")
    p.add_argument("file", help="data/genki.csv")
    p.add_argument("--title")
    p.add_argument("--dry-run", action="store_true", help="Only report.")
    p.add_argument("--report", help="Write a CSV report (one line per word) here.")
    p.add_argument("--allow-orphans", action="store_true", help="Also create words whose kanji have no entry yet.")
    p.add_argument(
        "--repair-since",
        type=int,
        metavar="REVISION",
        help="Re-place words an earlier run created after this revision: move them to the kanji this run "
        "would pick, delete copies of words that were already there.",
    )
    p.add_argument("--merge-as", help="Merge right away as this reviewer; otherwise the proposal stays open.")
    p.set_defaults(run=_import_genki)

    p = sub.add_parser("split-translations", help="Store entry texts as translation entities (no content change).")
    p.add_argument("--dry-run", action="store_true", help="Only report what would be split.")
    p.set_defaults(run=_split_translations)

    p = sub.add_parser("reference")
    p.add_argument("action", choices=["build", "tags"])
    p.add_argument("--kanjidic", help="Local kanjidic2.xml(.gz) instead of downloading.")
    p.add_argument("--furigana", help="Local JmdictFurigana.json instead of downloading.")
    p.add_argument("--strokes", help="Local hanzi-writer-data-ja checkout instead of downloading.")
    p.add_argument("--genki", help="tags: the Genki list (data/genki.csv).")
    p.add_argument("--jlpt", action="store_true", help="tags: JLPT levels (downloaded unless --jlpt-dir).")
    p.add_argument("--jlpt-dir", help="tags: folder with n1.csv ... n5.csv from open-anki-jlpt-decks.")
    p.add_argument("--kanji-data", help="tags: local kanji-data kanji.json instead of downloading.")
    p.add_argument("--wanikani", action="store_true", help="tags: WaniKani levels (vocabulary needs WANIKANI_API_TOKEN).")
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
