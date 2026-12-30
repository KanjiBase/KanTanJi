"""How firmly something is known, in five steps: the server's copy of
``frontend/src/lib/memory.ts``, held to the same cases
(``data/memory-fixtures.json``).

A step goes by how many days a memory lasts, which practice changes and time
off does not, so a break takes no step away (PRINCIPLES.md, 9).
"""

from __future__ import annotations

#: The days from which each step above the first begins.
STEPS = (2, 7, 21, 90)
#: The first step above nothing: met, and remembered two days or more.
LEARNED = 1
#: The top step.
MASTERED = len(STEPS)


def level_of(stability: float) -> int:
    return sum(1 for days in STEPS if stability >= days)
