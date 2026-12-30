"""What practice pays: a combo of right answers multiplies the bamboo, and
every mistake costs some — more for several in a row.

One answer at a time, in the order they were given:

- **Right** (full credit): the combo grows by one and the answer pays a point
  at the combo's multiplier (``combo_tiers``: ×1.5 from 3 in a row, ×2 from 6,
  ×3 from 10, by default).
- **Near miss** (a typed answer one kana off, half credit): half a point at the
  current multiplier. The combo neither grows nor breaks — a typo is not
  treated like not knowing the word.
- **Wrong** (no credit): the combo is gone and bamboo is taken —
  ``miss_penalty``, then ``miss_penalty_step`` more for each further wrong
  answer in a row, up to ``miss_penalty_max``. Any answer that earns credit
  starts the count again. A cap equal to the first penalty makes it flat.

Mistakes are paid for out of what the session earns, never out of the wallet:
a session that comes to less than nothing pays nothing (:func:`settle`).

The device runs the same rules (``frontend/src/offline/payout.ts``) to show the
bamboo as it is earned, and both are held to ``data/practice-payout-fixtures.json``.
A combo lasts one session. With nothing paid per point (a guest, who has no
wallet) nothing is taken either.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

from app.exercises.base import FULL_CREDIT


@dataclass(frozen=True)
class PayoutRules:
    per_point: int
    #: ``(answers in a row, multiplier)``, any order.
    combo_tiers: Sequence[tuple[int, float]] = ()
    miss_penalty: int = 0
    miss_penalty_step: int = 0
    miss_penalty_max: int = 0


@dataclass
class PayoutState:
    """Where a session stands: right answers in a row, wrong answers in a row."""

    combo: int = 0
    misses: int = 0


@dataclass(frozen=True)
class Step:
    #: Bamboo for this answer; negative for a mistake.
    amount: int
    #: The multiplier it was paid at (1 for a mistake).
    multiplier: float
    #: Right answers in a row after it.
    combo: int
    #: It ended a combo of at least the first tier.
    combo_broken: bool


@dataclass
class SessionPayout:
    #: What each answer counts for, mistakes negative.
    per_answer: list[int] = field(default_factory=list)
    #: What the session pays: never below zero.
    net: int = 0
    best_combo: int = 0
    #: What mistakes actually took from the session's earnings, as a positive
    #: number.
    lost_to_mistakes: int = 0


def multiplier_for(combo: int, rules: PayoutRules) -> float:
    """The multiplier of the highest tier the combo has reached, or 1."""
    best_at, best = 0, 1.0
    for at, multiplier in rules.combo_tiers:
        if at <= combo and at >= best_at:
            best_at, best = at, multiplier
    return best


def _first_tier(rules: PayoutRules) -> int:
    return min((at for at, _ in rules.combo_tiers), default=0)


def step(state: PayoutState, credit: float, rules: PayoutRules) -> Step:
    """Pay one answer and move ``state`` on."""
    if rules.per_point <= 0:
        return Step(amount=0, multiplier=1.0, combo=state.combo, combo_broken=False)

    if credit >= FULL_CREDIT:
        state.combo += 1
        state.misses = 0
        multiplier = multiplier_for(state.combo, rules)
        # Floored per answer, as every client shows it.
        amount = math.floor(rules.per_point * multiplier + 1e-9)
        return Step(amount=amount, multiplier=multiplier, combo=state.combo, combo_broken=False)

    if credit > 0:
        state.misses = 0
        multiplier = multiplier_for(state.combo, rules)
        amount = math.floor(credit * rules.per_point * multiplier + 1e-9)
        return Step(amount=amount, multiplier=multiplier, combo=state.combo, combo_broken=False)

    penalty = min(
        rules.miss_penalty + rules.miss_penalty_step * state.misses,
        rules.miss_penalty_max,
    )
    first = _first_tier(rules)
    broken = first > 0 and state.combo >= first
    state.misses += 1
    state.combo = 0
    return Step(amount=-max(0, penalty), multiplier=1.0, combo=0, combo_broken=broken)


def settle(amounts: Sequence[int]) -> tuple[int, int]:
    """What a session's answers come to: ``(net, lost_to_mistakes)``.

    Penalties count against what the session earns, so a later right answer
    pays back an earlier mistake. A bad session ends at zero instead of below:
    it earns nothing but takes nothing already in the wallet. What mistakes
    lost is every penalty when the session earned enough to cover them, else
    all it earned.
    """
    earned = sum(amount for amount in amounts if amount > 0)
    net = max(0, sum(amounts))
    return net, earned - net


def cards_payout(before: int, count: int, *, per_card: int, paid_per_day: int) -> int:
    """What ``count`` flash cards pay after ``before`` others on the same day:
    the same for every rating, so an honest *Not yet* costs nothing, and only
    for so many a day, so tapping through them earns nothing more."""
    return per_card * (min(before + count, paid_per_day) - min(before, paid_per_day))


def session_payout(credits: Sequence[float], rules: PayoutRules) -> SessionPayout:
    """Every answer of a finished session, in the order given."""
    state = PayoutState()
    payout = SessionPayout()
    for credit in credits:
        paid = step(state, credit, rules)
        payout.per_answer.append(paid.amount)
        payout.best_combo = max(payout.best_combo, paid.combo)
    payout.net, payout.lost_to_mistakes = settle(payout.per_answer)
    return payout


def game_payout(
    answers: Sequence[tuple[float, bool]], rules: PayoutRules, *, flat: int, before: int, per_day: int
) -> tuple[int, bool]:
    """What a game session pays, and whether the day's limit cut it.

    ``answers`` are ``(counts, flat)`` in the order given (``app.exercises.evidence``):
    flat ones (a pick between two) pay ``flat`` each and stay out of the combo,
    the rest pay as practice does. All games together pay at most ``per_day``
    a day; ``before`` is what they paid earlier that day."""
    earned = session_payout([counts for counts, is_flat in answers if not is_flat], rules).net
    earned += flat * sum(1 for _, is_flat in answers if is_flat)
    paid = min(earned, max(0, per_day - before))
    return paid, paid < earned
