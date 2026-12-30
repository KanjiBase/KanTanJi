"""Which items a game session is dealt, out of those it may use.

A game asks for a handful of items and then makes questions of them as it
likes. Most of the hand is what is fading, some is known (to keep it), a
little is new, and what was answered today comes only when nothing else is
left. Each item carries a label of how it stands, never a count of what waits
(PRINCIPLES.md, 9).

The device deals the same way for games played on it
(``frontend/src/lib/queue.ts``); both are held to ``data/queue-fixtures.json``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.models.schedule import ItemState
from app.services.fsrs import RETENTION, Memory, retrievability

Mix = Literal["mixed", "review", "new"]
Standing = Literal["new", "learning", "known", "faded", "often_missed"]

#: Share of the hand new items may take.
NEW_SHARE: dict[Mix, float] = {"mixed": 0.1, "review": 0.0, "new": 0.5}
#: Days a memory must hold before the item counts as known, not learning.
KNOWN_AFTER = 7
#: From this difficulty, 1 to 10, an item forgotten before keeps being missed.
TRICKY = 7


@dataclass(frozen=True)
class Candidate:
    item: str
    #: Where it comes among new items; ``None``: it may not be new in this session.
    new_order: int | None = None


@dataclass(frozen=True)
class Dealt:
    item: str
    standing: Standing


@dataclass(frozen=True)
class _Known:
    item: str
    recall: float
    standing: Standing


def _recall(state: ItemState, now: datetime) -> float:
    days = max(0.0, (now - state.last_reviewed_at).total_seconds()) / 86400
    return retrievability(Memory(state.stability, state.difficulty), days)


def standing_of(states: Sequence[ItemState], now: datetime) -> Standing:
    """How an item stands, from its states in the skills that matter; none: new."""
    if not states:
        return "new"
    return _standing(states, min(_recall(state, now) for state in states))


def _local_day(at: datetime, offset_minutes: int) -> str:
    return (at + timedelta(minutes=offset_minutes)).date().isoformat()


def _standing(states: Sequence[ItemState], recall: float) -> Standing:
    if any(state.lapses > 0 and state.difficulty >= TRICKY for state in states):
        return "often_missed"
    if recall < RETENTION:
        return "faded"
    if min(state.stability for state in states) < KNOWN_AFTER:
        return "learning"
    return "known"


class _Hand:
    def __init__(self) -> None:
        self.dealt: list[Dealt] = []
        self._items: set[str] = set()

    def add(self, cards: Iterable[Dealt], up_to: int) -> None:
        for card in cards:
            if len(self.dealt) >= up_to:
                return
            if card.item in self._items:
                continue
            self._items.add(card.item)
            self.dealt.append(card)


def deal(
    candidates: Sequence[Candidate],
    states: Sequence[ItemState],
    *,
    skills: Sequence[str],
    size: int,
    now: datetime,
    offset_minutes: int = 0,
    mix: Mix = "mixed",
) -> list[Dealt]:
    """Up to ``size`` of the candidates. An item is judged by its states in the
    skills asked about, or, never asked in those, by any it has."""
    by_item: dict[str, list[ItemState]] = {}
    for state in states:
        by_item.setdefault(state.item, []).append(state)
    today = _local_day(now, offset_minutes)

    known: list[_Known] = []
    fresh: list[tuple[int, int, str]] = []
    answered_today: list[_Known] = []
    seen: set[str] = set()
    for place, candidate in enumerate(candidates):
        if candidate.item in seen:
            continue
        seen.add(candidate.item)
        own = by_item.get(candidate.item, [])
        if not own:
            if candidate.new_order is not None:
                fresh.append((candidate.new_order, place, candidate.item))
            continue
        relevant = [state for state in own if state.skill in skills] or own
        recall = min(_recall(state, now) for state in relevant)
        entry = _Known(candidate.item, recall, _standing(relevant, recall))
        if any(_local_day(state.last_reviewed_at, offset_minutes) == today for state in own):
            answered_today.append(entry)
        else:
            known.append(entry)

    # Best remembered first: what is closest to being kept is the most worth saving.
    known.sort(key=lambda one: -one.recall)
    faded = [Dealt(one.item, one.standing) for one in known if one.recall < RETENTION]
    holding = [Dealt(one.item, one.standing) for one in reversed(known) if one.recall >= RETENTION]
    new = [Dealt(item, "new") for _, _, item in sorted(fresh)]
    answered_today.sort(key=lambda one: one.recall)
    again = [Dealt(one.item, one.standing) for one in answered_today]

    new_places = int(size * NEW_SHARE[mix])
    rest = size - new_places
    faded_places = (2 * rest + 1) // 3

    hand = _Hand()
    if mix == "new":
        hand.add(new, new_places)
    start = len(hand.dealt)
    # One place is for the most faded, or it would wait for ever behind the rest.
    hand.add(faded, start + faded_places - 1)
    hand.add(reversed(faded), start + faded_places)
    hand.add(holding, len(hand.dealt) + rest - faded_places)
    if mix != "new":
        hand.add(new, len(hand.dealt) + new_places)
    for more in (holding, faded, new, again):
        hand.add(more, size)
    return hand.dealt
