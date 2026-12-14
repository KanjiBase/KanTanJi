"""When a student may read a handed-in test paper back, and when they may
sit it again.

A test says how many times it may be handed in (``max_attempts``, or no limit)
and when the papers come out (``results_shown``). Those two apply wherever the
test is sat, but each place counts and closes on its own:

* **the Tests tab**: attempts at the test itself, closing at the test's
  deadline;
* **homework that sets it**: attempts at that homework, closing at the
  homework's deadline.

Papers shown "on closing" come out a little after the closing time, not at
it: a paper started just before the deadline may still be handed in for
``HAND_IN_GRACE``, and nobody should be able to read the answers while
someone else can still hand theirs in. For the same reason, once that grace
is over a paper can no longer be handed in.

Only the paper is held back (the right answers, the teacher's notes, the
mistakes). The score is shown either way: on its own it gives the key away
for no question.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.models.classroom import ResultsRelease, ResultsShown

#: How long after closing a paper already under way may still be handed in,
#: when the answers come out on closing.
HAND_IN_GRACE = timedelta(minutes=30)


def rule_of(value: str | ResultsShown | None) -> ResultsShown:
    """The stored text as a rule; anything unknown is the cautious default."""
    try:
        return ResultsShown(value)
    except ValueError:
        return ResultsShown.on_close


@dataclass(frozen=True)
class Release:
    """One student, one test, one place."""

    rule: ResultsShown
    max_attempts: int | None
    attempts_used: int
    #: The place's closing time: the test's deadline, or the homework's.
    closes_at: datetime | None

    @property
    def shown_at(self) -> datetime | None:
        """``on_close``: when the papers come out. ``None`` for the other rules,
        or when there is no closing time (and so the papers never come out)."""
        if self.rule is ResultsShown.on_close and self.closes_at is not None:
            return self.closes_at + HAND_IN_GRACE
        return None

    @property
    def attempts_left(self) -> int | None:
        if self.max_attempts is None:
            return None
        return max(0, self.max_attempts - self.attempts_used)

    def shown(self, now: datetime) -> bool:
        if self.rule is ResultsShown.after_submit:
            return True
        if self.rule is ResultsShown.after_last_attempt:
            return self.attempts_left == 0
        moment = self.shown_at
        return moment is not None and now >= moment

    def hand_in_closed(self, now: datetime) -> bool:
        """Papers come out on closing and they are out: no more handing in."""
        moment = self.shown_at
        return moment is not None and now >= moment

    def after(self, attempts: int) -> "Release":
        """The same, with this many attempts used."""
        return Release(self.rule, self.max_attempts, attempts, self.closes_at)

    def public(self, now: datetime) -> ResultsRelease:
        return ResultsRelease(
            rule=self.rule,
            shown=self.shown(now),
            shown_at=self.shown_at,
            max_attempts=self.max_attempts,
            attempts_used=self.attempts_used,
        )
