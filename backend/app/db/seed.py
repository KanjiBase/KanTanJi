"""Populate a database with what ships with the app.

Run automatically on start-up (see ``app.main``) and on demand through the CLI.
Seeding is idempotent: plants are upserted by id, and the demo accounts only
created when missing. Library decks are not seeded: they come from KanjiBase
(``app.services.library_sync``).
"""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.user import UserRole
from app.repositories.garden_repository import GardenRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthError, AuthService
from app.services.garden_catalogue import CatalogueError, load_catalogue

logger = logging.getLogger(__name__)


async def seed_plants(session: AsyncSession, settings: Settings) -> int:
    path = settings.plants_path
    if not path.is_file():
        logger.warning("Plant catalogue %s does not exist", path)
        return 0
    try:
        catalogue = load_catalogue(path)
    except CatalogueError as exc:
        logger.error("%s", exc)
        return 0

    count = await GardenRepository(session).replace_catalogue(catalogue.plants)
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
        "plants": await seed_plants(session, settings),
        "demo_user": await seed_demo_user(session, settings),
    }
