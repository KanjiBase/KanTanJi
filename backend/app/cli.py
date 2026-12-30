"""Command line tools for the database.

    python -m app.cli seed [--force]         import data/ into the database
    python -m app.cli import <file> [--slug] import one deck JSON file
    python -m app.cli export <deck> [-o f]   write a deck back out as JSON
    python -m app.cli decks                  list what is in the database
    python -m app.cli seed-stats             made-up practice for the statistics (development)
    python -m app.cli seed-learners          learners at each point of a guided class (development)
    python -m app.cli seed-word-labels       labels for the sample course in KanjiBase (development)
    python -m app.cli seed-word-tags         tags for KanjiBase, borrowed from kantanji.eu (development)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.db import models
from app.db.seed import seed_all
from app.db.seed_labels import SeedError, seed_word_labels
from app.db.seed_tags import DEFAULT_SOURCE, seed_word_tags
from app.db.seed_learners import seed_learners
from app.db.seed_stats import seed_stats
from app.db.session import dispose_engine, session_scope
from app.repositories.deck_repository import DeckRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.user_repository import UserRepository
from app.services.deck_catalog import DeckCatalog, DeckCatalogError
from app.services.library_sync import LibrarySync
from app.services.schedule_service import ScheduleService
from app.services.deck_io import deck_to_json

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


async def _seed(args: argparse.Namespace) -> int:
    settings = get_settings()
    async with session_scope() as session:
        result = await seed_all(session, settings, force=args.force)
    print(f"plants: {result['plants']}, demo users created: {result['demo_user']}")
    return 0


async def _seed_stats(args: argparse.Namespace) -> int:
    try:
        async with session_scope() as session:
            result = await seed_stats(session, get_settings())
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(
        f"{result['answers']} answers in the course {result['deck']!r} for "
        f"{', '.join(result['students'])}, in the class {result['classroom']!r} "
        f"(join code {result['join_code']})"
    )
    return 0


async def _seed_tags(args: argparse.Namespace) -> int:
    try:
        result = await seed_word_tags(get_settings(), args.source)
    except SeedError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if not result["release"]:
        print("Nothing to tag: every entry the source knows already has tags here.")
        return 0
    print(
        f"Tagged {result['kanji']} kanji and {result['vocab']} words in KanjiBase, released as "
        f"{result['release']}. Now: python -m app.cli sync-library"
    )
    return 0


async def _seed_labels(args: argparse.Namespace) -> int:
    try:
        result = await seed_word_labels(get_settings())
    except SeedError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if not result["updated"]:
        print("Every sample word KanjiBase has already has its labels; nothing to do.")
        return 0
    print(
        f"Labelled {result['updated']} words in KanjiBase, released as {result['release']}. "
        "Now: python -m app.cli sync-library"
    )
    return 0


async def _export(args: argparse.Namespace) -> int:
    async with session_scope() as session:
        catalog = DeckCatalog(session, DeckRepository(session))
        deck = await catalog.resolve(args.deck, None)
    if deck is None:
        print(f"Deck '{args.deck}' was not found.", file=sys.stderr)
        return 1

    payload = deck_to_json(deck)
    if args.output:
        Path(args.output).write_text(payload, encoding="utf-8")
        print(f"wrote {args.output} ({len(deck.vocab)} words)")
    else:
        print(payload)
    return 0


async def _list_decks(args: argparse.Namespace) -> int:
    async with session_scope() as session:
        metas = await DeckRepository(session).metas(None)
    if args.json:
        print(json.dumps([m.model_dump(mode="json", exclude={"db_id"}) for m in metas], indent=2))
    else:
        for meta in metas:
            print(f"{meta.id:<24} {meta.kanji_count:>4} kanji {meta.vocab_count:>5} words  {meta.title}")
    return 0


async def _sync_library(args: argparse.Namespace) -> int:
    summary = await LibrarySync(get_settings()).run(force=args.force)
    if summary.error:
        print(f"Sync failed: {summary.error}", file=sys.stderr)
        return 1
    if summary.skipped:
        print(f"Nothing synced: {summary.skipped}")
        return 0
    print(f"KanjiBase revision {summary.revision_id} (release {summary.release or 'none'})")
    for course in summary.courses:
        status = "new" if course["created"] else "updated"
        print(
            f"  {status:<8} {course['title']}: {course['lessons']} lessons, {course['kanji']} kanji, "
            f"+{course['words_added']} ~{course['words_updated']} -{course['words_removed']} words"
        )
        for note in course["notes"]:
            print(f"           ! {note}")
    for title in summary.unchanged:
        print(f"  unchanged {title}")
    for title in summary.archived:
        print(f"  archived {title}")
    return 0


async def _rebuild_schedule(args: argparse.Namespace) -> int:
    async with session_scope() as session:
        learners = await ScheduleService(ScheduleRepository(session)).rebuild_all()
    print(f"Worked out the schedule of {learners} learners from their answers.")
    return 0


async def _set_role(args: argparse.Namespace) -> int:
    async with session_scope() as session:
        users = UserRepository(session)
        record = await users.get_by_username(args.username)
        if record is None:
            print(f"No user named '{args.username}'.", file=sys.stderr)
            return 1
        previous = record.role.value
        record.role = models.UserRole(args.role)
    print(f"{args.username}: {previous} -> {args.role}")
    return 0


async def _list_users(args: argparse.Namespace) -> int:
    async with session_scope() as session:
        rows = await session.scalars(select(models.User).order_by(models.User.created_at))
        for row in rows:
            print(f"{row.username:<24} {row.role.value:<8} {row.display_name}")
    return 0


async def _seed_learners(args: argparse.Namespace) -> int:
    try:
        async with session_scope() as session:
            result = await seed_learners(session, get_settings())
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"In {result['classroom']!r}: {', '.join(result['learners'])}")
    if result["skipped"]:
        print(f"Not made, as the library has one course: {', '.join(result['skipped'])}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="app.cli", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    seed = sub.add_parser("seed", help="seed the garden catalogue and the demo accounts")
    seed.add_argument("--force", action="store_true", help="kept for compatibility; has no effect")
    seed.set_defaults(handler=_seed)

    demo = sub.add_parser(
        "seed-stats",
        help="six weeks of made-up practice for a demo class, to show the statistics (development only)",
    )
    demo.set_defaults(handler=_seed_stats)

    learners = sub.add_parser(
        "seed-learners",
        help="demo learners at each point of a guided class, the demo student's password (development only)",
    )
    learners.set_defaults(handler=_seed_learners)

    labels = sub.add_parser(
        "seed-word-labels",
        help="label the sample course's words in KanjiBase, then release (development only)",
    )
    labels.set_defaults(handler=_seed_labels)

    tags = sub.add_parser(
        "seed-word-tags",
        help="copy another KanjiBase's tags onto this one's kanji and words, then release (development only)",
    )
    tags.add_argument("--source", default=DEFAULT_SOURCE, help=f"the KanjiBase API to read (default {DEFAULT_SOURCE})")
    tags.set_defaults(handler=_seed_tags)

    syncer = sub.add_parser("sync-library", help="update the library from KanjiBase (its latest merge, or release: KANTANJI_KANJIBASE_FOLLOW)")
    syncer.add_argument("--force", action="store_true", help="re-apply courses whose release is unchanged")
    syncer.set_defaults(handler=_sync_library)

    schedule = sub.add_parser("rebuild-schedule", help="work out what every learner knows from their answers again")
    schedule.set_defaults(handler=_rebuild_schedule)

    exporter = sub.add_parser("export", help="write a deck out as JSON")
    exporter.add_argument("deck", help="deck id or slug")
    exporter.add_argument("-o", "--output", help="file to write (default: stdout)")
    exporter.set_defaults(handler=_export)

    listing = sub.add_parser("decks", help="list decks in the database")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(handler=_list_decks)

    users = sub.add_parser("users", help="list accounts and their roles")
    users.set_defaults(handler=_list_users)

    role = sub.add_parser("set-role", help="grant a role (the only way to make an admin)")
    role.add_argument("username")
    role.add_argument("role", choices=[item.value for item in models.UserRole])
    role.set_defaults(handler=_set_role)

    return parser


async def _run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return await args.handler(args)
    except DeckCatalogError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        await dispose_engine()


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(_run(argv))


if __name__ == "__main__":
    raise SystemExit(main())
