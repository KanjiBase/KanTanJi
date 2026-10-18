"""Populate a database from the JSON that ships with the app.

Run automatically on start-up (see ``app.main``) and on demand through the CLI.
Seeding is idempotent: decks are replaced by slug, plants upserted by id, and
the demo user only created when missing.
"""

from __future__ import annotations

import json
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.garden import Plant
from app.models.user import UserRole
from app.repositories.deck_repository import DeckRepository
from app.repositories.garden_repository import GardenRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthError, AuthService
from app.services.deck_catalog import DeckCatalog
from app.services.deck_io import DeckDocumentError, parse_deck_file

logger = logging.getLogger(__name__)


async def seed_decks(session: AsyncSession, settings: Settings, *, force: bool = False) -> int:
    """Import every ``data/decks/*.json`` file. Skips decks that already exist."""
    decks_dir = settings.decks_dir
    if not decks_dir.is_dir():
        logger.warning("Deck directory %s does not exist", decks_dir)
        return 0

    repository = DeckRepository(session)
    catalog = DeckCatalog(session, repository)
    imported = 0

    for path in sorted(decks_dir.glob("*.json")):
        if not force and await repository.get_by_slug(path.stem) is not None:
            logger.info("Deck %s already present, skipping", path.stem)
            continue
        try:
            parsed = parse_deck_file(path)
        except DeckDocumentError as exc:
            logger.error("Skipping %s: %s", path.name, exc)
            continue
        # No owner: seeded decks belong to the shared library.
        await catalog.import_parsed(parsed, owner_id=None)
        imported += 1

    return imported


async def seed_plants(session: AsyncSession, settings: Settings) -> int:
    path = settings.plants_path
    if not path.is_file():
        logger.warning("Plant catalogue %s does not exist", path)
        return 0
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read plant catalogue %s: %s", path, exc)
        return 0

    plants: list[Plant] = []
    for item in raw:
        try:
            plants.append(Plant.model_validate(item))
        except ValueError as exc:
            logger.error("Skipping malformed plant entry: %s", exc)

    count = await GardenRepository(session).replace_catalogue(plants)
    logger.info("Seeded %d plant(s)", count)
    return count


async def seed_demo_user(session: AsyncSession, settings: Settings) -> bool:
    """Create one account per role, so every role is reachable out of the box.

    The admin is seeded here rather than left to `python -m app.cli set-role`
    because otherwise the admin-only features — publishing a deck to the shared
    library — cannot be tried at all on a fresh database without reading the
    docs first. Registration still refuses to grant admin: this is the install
    step doing it, not a user asking.
    """
    if not settings.seed_demo_user:
        return False

    users = UserRepository(session)
    auth = AuthService(users, settings)
    created = False

    accounts = (
        (settings.demo_username, settings.demo_password, "Demo student", UserRole.student),
        (settings.demo_teacher_username, settings.demo_teacher_password, "Demo teacher", UserRole.teacher),
        (settings.demo_admin_username, settings.demo_admin_password, "Demo admin", UserRole.admin),
    )
    for username, password, display_name, role in accounts:
        if await users.get_by_username(username) is not None:
            continue
        try:
            # `register` takes the role directly; the self-service restriction
            # lives in the API schema, which is not involved here.
            await auth.register(username, password, display_name, role)
        except AuthError as exc:  # pragma: no cover - defensive
            logger.error("Could not seed %s: %s", username, exc)
            continue
        logger.info("Seeded %s user '%s'", role.value, username)
        created = True

    return created


async def seed_all(session: AsyncSession, settings: Settings, *, force: bool = False) -> dict:
    return {
        "decks": await seed_decks(session, settings, force=force),
        "plants": await seed_plants(session, settings),
        "demo_user": await seed_demo_user(session, settings),
    }
