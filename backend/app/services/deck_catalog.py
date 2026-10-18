"""Single place that knows about every deck a learner can practise.

Three kinds of deck live side by side, all behind the same interface:

``library``
    Ships with the app, or was published by an administrator — through the CLI or
    through ``POST /decks/import`` with ``as_library``. Owns its rows, addressed
    by slug, visible to everybody.
``personal``
    Imported by a learner from their own JSON. Owns its rows, addressed by UUID,
    visible only to them — so an ordinary import can neither collide with nor
    overwrite the shared library.
``custom``
    A selection of kanji and words out of a deck the learner can see. Stores
    references, never copies, so it cannot drift from its source.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.db.models import CONTENT_KINDS, DeckKind
from app.models.deck import Deck, DeckMeta
from app.repositories.deck_repository import DeckRepository
from app.services.deck_io import DeckDocumentError, ParsedDeck, deck_to_document, parse_deck_document

logger = logging.getLogger(__name__)

MAX_TITLE_LENGTH = 64
MAX_DECKS_PER_USER = 50


class DeckCatalogError(Exception):
    """Raised when a deck cannot be created, changed or imported."""


class DeckCatalog:
    def __init__(self, session: AsyncSession, decks: DeckRepository) -> None:
        self._session = session
        self._decks = decks

    # -- reading ---------------------------------------------------------
    async def list_for(self, user_id: str | None) -> list[DeckMeta]:
        return await self._decks.metas(_owner_uuid(user_id))

    async def resolve(self, deck_id: str, user_id: str | None) -> Deck | None:
        """A ready-to-use deck, or ``None`` when it does not exist for this user."""
        row = await self._visible_row(deck_id, user_id)
        if row is None:
            return None
        deck = await self._decks.load(row)
        # The repository has no idea who is asking; this layer does.
        owner = _owner_uuid(user_id)
        deck.is_owner = owner is not None and row.owner_id == owner
        return deck

    async def _visible_row(self, deck_id: str, user_id: str | None) -> models.Deck | None:
        row = await self._decks.resolve(deck_id)
        if row is None:
            return None
        if row.kind is DeckKind.library:
            return row
        owner = _owner_uuid(user_id)
        if owner is None:
            return None
        if row.owner_id == owner:
            return row
        # A teacher can share a deck with a class; everyone in it may use it.
        if await self._decks.is_shared_with(row, owner):
            return row
        # Someone else's deck is indistinguishable from a missing one.
        return None

    async def _owned_row(self, deck_id: str, user_id: str) -> models.Deck | None:
        """Visible *and* yours. Editing is never allowed on a shared deck."""
        row = await self._visible_row(deck_id, user_id)
        owner = _owner_uuid(user_id)
        return row if row is not None and owner is not None and row.owner_id == owner else None

    async def get_selection(self, deck_id: str, user_id: str) -> tuple[list[str], list[str]] | None:
        row = await self._owned_row(deck_id, user_id)
        if row is None or row.kind is not DeckKind.custom:
            return None
        return await self._decks.get_selection(row)

    # -- custom decks ----------------------------------------------------
    async def create_custom(
        self,
        owner_id: str,
        *,
        title: str,
        source_deck_id: str,
        kanji: list[str],
        vocab_ids: list[str],
    ) -> Deck:
        owner = await self._check_quota(owner_id)

        source = await self._visible_row(source_deck_id, owner_id)
        if source is None or source.kind not in CONTENT_KINDS:
            raise DeckCatalogError("That deck was not found.")

        deck = await self._decks.create_custom(
            owner_id=owner, title=_clean_title(title), source=source
        )
        return await self._apply_selection(deck, source, kanji, vocab_ids)

    async def update_custom(
        self,
        deck_id: str,
        owner_id: str,
        *,
        title: str | None = None,
        kanji: list[str] | None = None,
        vocab_ids: list[str] | None = None,
    ) -> Deck:
        row = await self._owned_row(deck_id, owner_id)
        if row is None or row.kind is not DeckKind.custom:
            raise DeckCatalogError("That deck was not found.")
        source = await self._session.get(models.Deck, row.source_deck_id)
        if source is None:
            raise DeckCatalogError("The deck this was built from no longer exists.")

        if title is not None:
            row.title = _clean_title(title)

        current_kanji, current_vocab = await self._decks.get_selection(row)
        return await self._apply_selection(
            row,
            source,
            current_kanji if kanji is None else kanji,
            current_vocab if vocab_ids is None else vocab_ids,
        )

    async def delete_deck(self, deck_id: str, owner_id: str) -> None:
        """Delete a deck the caller owns. The shared library is not deletable here."""
        row = await self._owned_row(deck_id, owner_id)
        if row is None:
            raise DeckCatalogError("That deck was not found.")
        await self._decks.delete(row)

    async def _apply_selection(
        self,
        deck: models.Deck,
        source: models.Deck,
        kanji: list[str],
        vocab_ids: list[str],
    ) -> Deck:
        # Dedupe while keeping the order the learner picked things in.
        kanji = list(dict.fromkeys(kanji))
        vocab_ids = list(dict.fromkeys(vocab_ids))

        known_kanji = await self._decks.kanji_ids_in_deck(source, kanji)
        unknown = [value for value in kanji if value not in known_kanji]
        if unknown:
            raise DeckCatalogError(
                f"These kanji are not in {source.title}: {', '.join(unknown)}"
            )

        known_vocab = await self._decks.vocab_ids_in_deck(source, vocab_ids)
        if len(known_vocab) != len(vocab_ids):
            missing = len(vocab_ids) - len(known_vocab)
            raise DeckCatalogError(f"{missing} selected word(s) are not in {source.title}.")

        await self._decks.set_selection(
            deck,
            kanji_ids=[known_kanji[value] for value in kanji],
            vocab_ids=list(known_vocab),
        )

        loaded = await self._decks.load(deck)
        if not loaded.vocab:
            raise DeckCatalogError("Pick at least one kanji or word to put in the deck.")
        return loaded

    # -- import / export -------------------------------------------------
    async def import_document(
        self,
        raw: object,
        *,
        slug: str,
        title: str | None = None,
        owner_id: str | None = None,
    ) -> Deck:
        """Import a JSON deck document.

        With an owner the result is that user's own deck; without one it becomes
        part of the shared library. Passing no owner is privileged: the callers
        that do are the CLI and the import route, which first checks for admin.
        """
        try:
            parsed = parse_deck_document(raw, slug=slug, title=title)
        except DeckDocumentError as exc:
            raise DeckCatalogError(str(exc)) from exc
        return await self.import_parsed(parsed, owner_id=owner_id)

    async def import_parsed(self, parsed: ParsedDeck, *, owner_id: str | None = None) -> Deck:
        owner = await self._check_quota(owner_id) if owner_id is not None else None
        row = await self._decks.write_deck_content(parsed, owner_id=owner)
        logger.info(
            "Imported deck %s (%s): %d kanji, %d words",
            parsed.slug,
            "personal" if owner else "library",
            len(parsed.entries),
            parsed.vocab_count,
        )
        return await self._decks.load(row)

    async def export_document(self, deck_id: str, user_id: str | None) -> list[dict] | None:
        deck = await self.resolve(deck_id, user_id)
        return deck_to_document(deck) if deck else None

    # -- helpers ---------------------------------------------------------
    async def _check_quota(self, owner_id: str) -> uuid.UUID:
        owner = _owner_uuid(owner_id)
        if owner is None:
            raise DeckCatalogError("Not signed in.")
        if await self._decks.count_owned(owner) >= MAX_DECKS_PER_USER:
            raise DeckCatalogError(
                f"You already have {MAX_DECKS_PER_USER} decks. Delete one first."
            )
        return owner


def _clean_title(title: str) -> str:
    cleaned = " ".join(title.split())
    if not cleaned:
        raise DeckCatalogError("Give the deck a name.")
    return cleaned[:MAX_TITLE_LENGTH]


def _owner_uuid(user_id: str | None) -> uuid.UUID | None:
    if user_id is None:
        return None
    try:
        return uuid.UUID(user_id)
    except (ValueError, AttributeError, TypeError):
        return None
