"""Single place that knows about every deck a learner can practise.

Built-in decks come from JSON files; custom decks are selections a learner made
out of one of those. Everything downstream (the quiz service, the API) asks the
catalog for a ``Deck`` and does not care which kind it got.
"""

from __future__ import annotations

import logging

from app.models.custom_deck import CustomDeck, is_custom_deck_id
from app.models.deck import Deck, DeckMeta, KanjiEntry
from app.repositories.json_custom_deck_repository import JsonCustomDeckRepository
from app.repositories.json_deck_repository import JsonDeckRepository

logger = logging.getLogger(__name__)

MAX_TITLE_LENGTH = 64
MAX_CUSTOM_DECKS_PER_USER = 50


class DeckCatalogError(Exception):
    """Raised when a custom deck cannot be created or changed."""


class DeckCatalog:
    def __init__(self, decks: JsonDeckRepository, custom_decks: JsonCustomDeckRepository) -> None:
        self._decks = decks
        self._custom = custom_decks

    # -- reading ---------------------------------------------------------
    def list_for(self, user_id: str | None) -> list[DeckMeta]:
        """Built-in decks, plus this user's own decks when signed in."""
        metas = self._decks.list_decks()
        if user_id is None:
            return metas
        for custom in self._custom.list_for_owner(user_id):
            deck = self._materialise(custom)
            if deck is not None:
                metas.append(deck.meta)
        return metas

    def resolve(self, deck_id: str, user_id: str | None) -> Deck | None:
        """A ready-to-use deck, or ``None`` when it does not exist for this user."""
        built_in = self._decks.get_deck(deck_id)
        if built_in is not None:
            return built_in
        custom = self._owned_custom(deck_id, user_id)
        return self._materialise(custom) if custom else None

    def _owned_custom(self, deck_id: str, user_id: str | None) -> CustomDeck | None:
        if user_id is None or not is_custom_deck_id(deck_id):
            return None
        custom = self._custom.get(deck_id)
        # Someone else's deck is indistinguishable from a missing one.
        return custom if custom and custom.owner_id == user_id else None

    def get_custom(self, deck_id: str, user_id: str) -> CustomDeck | None:
        return self._owned_custom(deck_id, user_id)

    def _materialise(self, custom: CustomDeck) -> Deck | None:
        """Turn stored selections into a real deck by filtering the source."""
        source = self._decks.get_deck(custom.source_deck_id)
        if source is None:
            logger.warning(
                "Custom deck %s points at missing source deck %s", custom.id, custom.source_deck_id
            )
            return None

        whole_kanji = set(custom.kanji)
        picked_vocab = set(custom.vocab_ids)

        entries: list[KanjiEntry] = []
        for entry in source.entries:
            include_all = entry.kanji in whole_kanji
            vocab = [item for item in entry.vocab if include_all or item.id in picked_vocab]
            if vocab:
                entries.append(
                    KanjiEntry(
                        kanji=entry.kanji,
                        kunyomi=entry.kunyomi,
                        onyomi=entry.onyomi,
                        vocab=vocab,
                    )
                )

        return Deck(
            id=custom.id,
            title=custom.title,
            entries=entries,
            is_custom=True,
            source_deck_id=custom.source_deck_id,
        )

    # -- writing ---------------------------------------------------------
    def create_custom(
        self,
        owner_id: str,
        *,
        title: str,
        source_deck_id: str,
        kanji: list[str],
        vocab_ids: list[str],
    ) -> Deck:
        if len(self._custom.list_for_owner(owner_id)) >= MAX_CUSTOM_DECKS_PER_USER:
            raise DeckCatalogError(
                f"You already have {MAX_CUSTOM_DECKS_PER_USER} decks. Delete one first."
            )
        custom = CustomDeck(
            owner_id=owner_id,
            title=self._clean_title(title),
            source_deck_id=source_deck_id,
            kanji=[],
            vocab_ids=[],
        )
        return self._apply_selection(custom, kanji, vocab_ids)

    def update_custom(
        self,
        deck_id: str,
        owner_id: str,
        *,
        title: str | None = None,
        kanji: list[str] | None = None,
        vocab_ids: list[str] | None = None,
    ) -> Deck:
        custom = self._owned_custom(deck_id, owner_id)
        if custom is None:
            raise DeckCatalogError(f"Deck '{deck_id}' was not found.")
        if title is not None:
            custom.title = self._clean_title(title)
        return self._apply_selection(
            custom,
            custom.kanji if kanji is None else kanji,
            custom.vocab_ids if vocab_ids is None else vocab_ids,
        )

    def delete_custom(self, deck_id: str, owner_id: str) -> None:
        if self._owned_custom(deck_id, owner_id) is None:
            raise DeckCatalogError(f"Deck '{deck_id}' was not found.")
        self._custom.delete(deck_id)

    # -- validation ------------------------------------------------------
    @staticmethod
    def _clean_title(title: str) -> str:
        cleaned = " ".join(title.split())
        if not cleaned:
            raise DeckCatalogError("Give the deck a name.")
        return cleaned[:MAX_TITLE_LENGTH]

    def _apply_selection(
        self, custom: CustomDeck, kanji: list[str], vocab_ids: list[str]
    ) -> Deck:
        source = self._decks.get_deck(custom.source_deck_id)
        if source is None:
            raise DeckCatalogError(f"Deck '{custom.source_deck_id}' was not found.")

        known_kanji = {entry.kanji for entry in source.entries}
        known_vocab = {item.id for item in source.vocab}

        unknown_kanji = [value for value in kanji if value not in known_kanji]
        if unknown_kanji:
            raise DeckCatalogError(
                f"These kanji are not in {source.title}: {', '.join(unknown_kanji)}"
            )
        unknown_vocab = [value for value in vocab_ids if value not in known_vocab]
        if unknown_vocab:
            raise DeckCatalogError(f"{len(unknown_vocab)} selected word(s) are not in {source.title}.")

        # Dedupe while keeping the order the learner picked things in.
        custom.kanji = list(dict.fromkeys(kanji))
        custom.vocab_ids = list(dict.fromkeys(vocab_ids))

        deck = self._materialise(custom)
        if deck is None or not deck.vocab:
            raise DeckCatalogError("Pick at least one kanji or word to put in the deck.")

        self._custom.save(custom)
        return deck
