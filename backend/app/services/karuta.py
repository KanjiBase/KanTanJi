"""Karuta with your own cards: a round pays for being played to the end.

The device lays some of the learner's cards on the table and calls out a
meaning or a reading; the learner takes the card it belongs to. A wrong card
costs nothing and the call stays until the right card is taken, so every
finished round takes exactly ``karuta_calls`` cards, and every finished round
pays the same (PRINCIPLES.md, 8): ``karuta_bamboo``, plus
``karuta_mastered_bonus`` for each card taken whose kanji the learner knows for
good, which practice over weeks earns, not this round. Rounds are paid up to
``karuta_rounds_paid_per_day`` a day; more can be played for fun.

Only cards of kanji the learner has practised (memory step 1 or more) are
dealt: a chest can bring a kanji not met yet, and a call for it could not be
answered but by guessing. The round is played on the device, so the server
only checks that what was taken is the learner's own such cards, and
remembers each round by its id
(``sync_receipts``), so a retried request is answered the same and never
paid twice.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db import models
from app.repositories.garden_repository import GardenRepository
from app.services.card_service import CardError, CardService
from app.services.card_wish import local_day
from app.services.garden_service import GardenService
from app.services.memory_levels import LEARNED, MASTERED

RECEIPT_KIND = "karuta.finished"


@dataclass
class KarutaOutcome:
    #: Bamboo the round paid: nothing once the day's paid rounds are used up.
    bamboo: int
    #: Cards taken whose kanji is known for good.
    mastered: int
    #: This round was among the day's paid ones.
    paid: bool
    #: Paid rounds left today, after this one.
    rounds_left: int
    balance: int


class Karuta:
    def __init__(
        self,
        session: AsyncSession,
        cards: CardService,
        gardens: GardenRepository,
        garden: GardenService,
        settings: Settings,
    ) -> None:
        self._session = session
        self._cards = cards
        self._gardens = gardens
        self._garden = garden
        self._settings = settings

    @property
    def calls(self) -> int:
        return max(1, self._settings.karuta_calls)

    async def finish(
        self, user_id: str, round_id: uuid.UUID, taken: list[str], utc_offset_minutes: int,
        now: datetime | None = None,
    ) -> KarutaOutcome:
        owner = _uuid(user_id)
        await self._session.execute(select(models.User.id).where(models.User.id == owner).with_for_update())
        receipt = await self._session.get(models.SyncReceipt, (owner, round_id))
        if receipt is not None:
            if receipt.kind != RECEIPT_KIND:
                raise CardError("That id belongs to something else.")
            return KarutaOutcome(**receipt.result)

        if len(taken) != self.calls or len(set(taken)) != len(taken):
            raise CardError(f"A finished round takes {self.calls} different cards.")
        collection = await self._cards.collection(user_id)
        views = {view.card.id: view for view in collection.cards if view.copies}
        if any(card_id not in views for card_id in taken):
            raise CardError("Only your own cards can be on the table.")
        if any(views[card_id].level < LEARNED for card_id in taken):
            raise CardError("Only cards of kanji you have practised can be on the table.")

        mastered = sum(1 for card_id in taken if views[card_id].level >= MASTERED)
        day = local_day(now or datetime.now(timezone.utc), utc_offset_minutes)
        record = await self._gardens.practice_day(owner, day)
        record.karuta += 1
        per_day = max(0, self._settings.karuta_rounds_paid_per_day)
        paid = record.karuta <= per_day
        bamboo = self._settings.karuta_bamboo + mastered * self._settings.karuta_mastered_bonus if paid else 0
        balance = await self._garden.apply_bamboo(user_id, bamboo)
        outcome = KarutaOutcome(
            bamboo=bamboo, mastered=mastered, paid=paid, rounds_left=max(0, per_day - record.karuta),
            balance=balance,
        )
        self._session.add(models.SyncReceipt(
            user_id=owner, op_id=round_id, kind=RECEIPT_KIND, status="applied", result=asdict(outcome),
        ))
        await self._session.flush()
        return outcome


def _uuid(user_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(user_id))
    except ValueError as exc:
        raise CardError("Not signed in.") from exc
