"""Suggesting learners' words to KanjiBase, and hearing what became of them.

Done by the background loop and not while a word is being added, so KanjiBase
being away never stands in a learner's way. KanTanJi signs in to KanjiBase with
an account of its own: a proposal says nothing about who suggested the word.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.core.config import Settings
from app.db.models import VocabItem, WordProposal, WordProposalState
from app.db.session import session_scope
from app.repositories.word_proposal_repository import WordProposalRepository
from app.services import kanjibase_words
from app.services.kana import is_kanji
from app.services.library_sync import KanjiBaseBusy, KanjiBaseClient, KanjiBaseRefused, LibrarySyncError

logger = logging.getLogger(__name__)

_LOCK_KEY = 0x6B62_7770
_GONE = {"rejected", "withdrawn"}


def can_propose(settings: Settings) -> bool:
    return bool(settings.kanjibase_username and settings.kanjibase_password)


async def run_periodically(settings: Settings) -> None:
    """The background loop, started by ``app.main`` beside the library's."""
    await asyncio.sleep(settings.kanjibase_start_delay_seconds)
    while True:
        try:
            await run(settings)
        except Exception:  # never let the loop die
            logger.exception("Suggesting words to KanjiBase crashed")
        await asyncio.sleep(max(60, settings.kanjibase_poll_seconds))


async def run(settings: Settings) -> None:
    """One round: ask about those under review, then send the new ones."""
    if not can_propose(settings):
        return
    async with session_scope() as session:
        # One process at a time; released with the transaction.
        if not await session.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": _LOCK_KEY}):
            return
        proposals = WordProposalRepository(session)
        if not await proposals.in_state(WordProposalState.queued, WordProposalState.open):
            return
        try:
            async with kanjibase_words.client_for(settings) as client:
                await client.sign_in(settings.kanjibase_username, settings.kanjibase_password)
                await _ask(client, proposals)
                await _send(client, proposals, settings)
        except LibrarySyncError as exc:
            # What was heard so far is kept; the next round goes on from there.
            logger.warning("Words were not all suggested to KanjiBase: %s", exc)


async def _ask(client: KanjiBaseClient, proposals: WordProposalRepository) -> None:
    for row, _ in await proposals.in_state(WordProposalState.open):
        status = (await client.proposals_about(row.entity_id)).get(row.proposal_id)
        if status == "merged":
            row.state = WordProposalState.accepted
        # Or KanjiBase no longer knows of it at all.
        elif status is None or status in _GONE:
            row.state = WordProposalState.rejected
    await proposals.flush()


async def _send(client: KanjiBaseClient, proposals: WordProposalRepository, settings: Settings) -> None:
    under_review = {
        (word.surface, word.reading): row for row, word in await proposals.in_state(WordProposalState.open)
    }
    a_day_ago = datetime.now(timezone.utc) - timedelta(days=1)
    for row, word in await proposals.in_state(WordProposalState.queued):
        name = (word.surface, word.reading)
        if word.kb_entity_id is not None:
            row.state = WordProposalState.settled
            continue
        if (known := await _in_kanjibase(client, word)) is not None:
            row.entity_id, row.state = known, WordProposalState.accepted
            continue
        if (same := under_review.get(name)) is not None:
            row.entity_id, row.proposal_id, row.state = same.entity_id, same.proposal_id, WordProposalState.open
            continue
        if await proposals.sent_since(row.user_id, a_day_ago) >= settings.word_proposals_per_day:
            continue
        try:
            # Found when the answer to an earlier round was lost.
            sent = max(await client.proposals_about(row.entity_id), default=None)
            row.proposal_id = sent or await client.propose(_proposal(row, word))
        except KanjiBaseBusy as exc:
            logger.info("KanjiBase takes no more suggestions for now: %s", exc)
            return
        except KanjiBaseRefused as exc:
            logger.warning("KanjiBase refused a suggested word: %s", exc)
            row.state = WordProposalState.rejected
            continue
        row.state, row.sent_at = WordProposalState.open, datetime.now(timezone.utc)
        under_review[name] = row
        await proposals.flush()


async def _in_kanjibase(client: KanjiBaseClient, word: VocabItem) -> str | None:
    found = await kanjibase_words.lookup(client, word.surface)
    return next(
        (one.kb_entity_id for one in found.words if (one.surface, one.reading) == (word.surface, word.reading)), None
    )


def _proposal(row: WordProposal, word: VocabItem) -> dict:
    return {
        "title": f"{word.surface} ({word.reading})",
        "description": "Suggested by a KanTanJi learner.",
        "changes": [
            {
                "op": "create",
                "entity_type": "vocab",
                "entity_id": row.entity_id,
                "data": {
                    "kanji": next((char for char in word.surface if is_kanji(char)), None),
                    "tango": word.tango_raw,
                    "meaning": dict(word.meanings),
                },
            }
        ],
    }
