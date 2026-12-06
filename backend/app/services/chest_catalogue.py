"""The kinds of chest, from ``data/chests.json``.

Each chest says what comes out of it and how it is had::

    {"chests": [
      {"id": "streak", "name": {"en": "Streak chest"}, "earned": true,
       "drops": {"items": 1, "cards": 1}},
      {"id": "cards", "name": {"en": "Card chest"}, "cost": 40,
       "drops": {"cards": 1}, "for_practice": {"min_ratio": 0.5},
       "drop_rates": {"common": 0.5, ...}}
    ]}

* ``earned``: the streak chest, opened from the chests a practice streak earns
  (``Garden.chests``). At most one chest is earned.
* ``cost``: bought for this much bamboo and opened at once.
* ``for_practice``: one is given for every finished practice (homework
  attempts included) that counts: at least ``streak_min_questions`` questions,
  and at least ``min_ratio`` of the points. It waits, unopened, in
  ``owned_chests`` until it is opened. At most one chest is given for practice,
  and it need not have a ``cost``: without one it cannot be bought, only given.
* ``drops``: how many of each kind come out: ``items`` (garden items) and
  ``cards`` (collectible cards).
* ``drop_rates``: optional odds per rarity, else the catalogue's
  (``plants.json``).

A new chest is a new entry; a new kind of drop is a new key in ``DROP_KINDS``
and a branch in ``ChestService.open``. A malformed entry is skipped and
logged, and an unreadable file leaves just the streak chest, so a typo can
never make chests unopenable.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from app.models.garden import Rarity
from app.services.garden_catalogue import CatalogueError, parse_drop_rates

logger = logging.getLogger(__name__)

#: What a chest can drop.
DROP_KINDS = ("items", "cards")
#: The most of one kind a chest may drop.
MAX_DROPS = 10


@dataclass(frozen=True)
class PracticeAward:
    """A chest given for each finished practice that counts."""

    #: The share of the points a practice needs, 0–1. 0: any practice long
    #: enough to count towards the streak.
    min_ratio: float = 0.0


@dataclass(frozen=True)
class ChestType:
    id: str
    #: Name per language.
    name: dict[str, str]
    #: Opened from the chests a streak earns, rather than bought.
    earned: bool
    #: Bamboo, for a chest that can be bought; ``None`` for one that cannot.
    cost: int | None
    #: How many of each kind (``DROP_KINDS``) come out.
    drops: dict[str, int] = field(default_factory=dict)
    #: Its own odds per rarity, or ``None`` for the catalogue's.
    drop_rates: dict[Rarity, float] | None = None
    #: Given for practice, or ``None`` for a chest that is not.
    for_practice: PracticeAward | None = None


#: What is left when the file cannot be read: the streak chest as it always was,
#: plus a card.
DEFAULT_CHESTS = [
    ChestType(
        id="streak",
        name={"en": "Streak chest", "cs": "Truhla za sérii"},
        earned=True,
        cost=None,
        drops={"items": 1, "cards": 1},
    )
]


def parse_chest(raw: object) -> ChestType:
    if not isinstance(raw, dict):
        raise CatalogueError("A chest must be an object.")
    chest_id = raw.get("id")
    if not isinstance(chest_id, str) or not chest_id.strip() or len(chest_id) > 32:
        raise CatalogueError("A chest needs an 'id' of up to 32 characters.")
    names = raw.get("name") or {}
    if isinstance(names, str):
        names = {"en": names}
    if not isinstance(names, dict) or not all(isinstance(v, str) for v in names.values()):
        raise CatalogueError(f"Chest '{chest_id}': 'name' must be text, or text per language.")
    earned = bool(raw.get("earned", False))
    for_practice = _parse_practice(chest_id, raw.get("for_practice"))
    if earned and for_practice is not None:
        raise CatalogueError(f"Chest '{chest_id}' is earned by a streak, so it cannot also be given for practice.")
    cost = raw.get("cost")
    if earned or (cost is None and for_practice is not None):
        cost = None
    elif not isinstance(cost, int) or isinstance(cost, bool) or cost < 0:
        raise CatalogueError(f"Chest '{chest_id}' is bought, so it needs a 'cost' of 0 or more.")
    drops_raw = raw.get("drops")
    if not isinstance(drops_raw, dict):
        raise CatalogueError(f"Chest '{chest_id}' needs 'drops'.")
    unknown = set(drops_raw) - set(DROP_KINDS)
    if unknown:
        raise CatalogueError(f"Chest '{chest_id}' drops unknown kinds: {', '.join(sorted(unknown))}.")
    drops: dict[str, int] = {}
    for kind in DROP_KINDS:
        value = drops_raw.get(kind, 0)
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= MAX_DROPS:
            raise CatalogueError(f"Chest '{chest_id}': '{kind}' must be a whole number from 0 to {MAX_DROPS}.")
        if value:
            drops[kind] = value
    if not drops:
        raise CatalogueError(f"Chest '{chest_id}' drops nothing.")
    rates = parse_drop_rates(raw["drop_rates"]) if "drop_rates" in raw else None
    return ChestType(
        id=chest_id.strip(),
        name={str(k): v.strip() for k, v in names.items() if v.strip()} or {"en": chest_id},
        earned=earned,
        cost=cost,
        drops=drops,
        drop_rates=rates,
        for_practice=for_practice,
    )


def _parse_practice(chest_id: str, raw: object) -> PracticeAward | None:
    """``for_practice``: absent or false for none, true or an object for one."""
    if raw is None or raw is False:
        return None
    if raw is True:
        return PracticeAward()
    if not isinstance(raw, dict):
        raise CatalogueError(f"Chest '{chest_id}': 'for_practice' must be true or an object.")
    ratio = raw.get("min_ratio", 0.0)
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or not 0 <= ratio <= 1:
        raise CatalogueError(f"Chest '{chest_id}': 'for_practice.min_ratio' must be a number from 0 to 1.")
    return PracticeAward(min_ratio=float(ratio))


def parse_chests(raw: object) -> list[ChestType]:
    if not isinstance(raw, dict) or not isinstance(raw.get("chests"), list):
        raise CatalogueError("The chest file must be an object with a 'chests' list.")
    chests: list[ChestType] = []
    for item in raw["chests"]:
        try:
            chest = parse_chest(item)
        except CatalogueError as exc:
            logger.error("Skipping a chest: %s", exc)
            continue
        if any(other.id == chest.id for other in chests):
            logger.error("Skipping a second chest called '%s'.", chest.id)
            continue
        if chest.earned and any(other.earned for other in chests):
            logger.error("Skipping '%s': only one chest can be earned by a streak.", chest.id)
            continue
        if chest.for_practice and any(other.for_practice for other in chests):
            logger.error("Skipping '%s': only one chest can be given for practice.", chest.id)
            continue
        chests.append(chest)
    return chests


def practice_chest(chests: list[ChestType]) -> ChestType | None:
    """The chest given for practice, if there is one."""
    return next((chest for chest in chests if chest.for_practice is not None), None)


def load_chests(path: Path) -> list[ChestType]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogueError(f"Could not read the chest file {path}: {exc}") from exc
    return parse_chests(raw)


_cache: dict[Path, list[ChestType]] = {}


def cached_chests(path: Path) -> list[ChestType]:
    """The chests, read once per process; the default streak chest if the file
    is unusable or has no earned chest (streaks must always pay out)."""
    if path not in _cache:
        try:
            chests = load_chests(path)
        except CatalogueError as exc:
            logger.error("%s — only the streak chest is available.", exc)
            chests = []
        if not any(chest.earned for chest in chests):
            chests = [*DEFAULT_CHESTS, *chests]
        _cache[path] = chests
    return _cache[path]
