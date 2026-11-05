"""The garden's catalogue file: the items with their prices and rarities, and
the chance of each rarity dropping from a chest.

Both live in ``data/plants.json`` so a price and the odds of winning the item
are tuned in one place::

    {
      "drop_rates": {"common": 0.6, "rare": 0.27, "epic": 0.1, "legendary": 0.03},
      "plants": [{"id": "bamboo_shoot", "cost": 10, "rarity": "common", ...}, ...]
    }

The rates are weights: they are normalised here, so they need not add up to 1.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from app.models.garden import Plant, Rarity

logger = logging.getLogger(__name__)


class CatalogueError(ValueError):
    """The catalogue file cannot be used."""


@dataclass(frozen=True)
class Catalogue:
    plants: list[Plant]
    #: Each rarity's share of the drops, summing to 1.
    drop_rates: dict[Rarity, float]


def parse_drop_rates(raw: object) -> dict[Rarity, float]:
    """Validate and normalise a ``drop_rates`` block."""
    if not isinstance(raw, dict):
        raise CatalogueError("drop_rates must be an object of rarity → chance.")
    unknown = set(raw) - {rarity.value for rarity in Rarity}
    if unknown:
        raise CatalogueError(f"drop_rates names unknown rarities: {', '.join(sorted(unknown))}.")
    rates: dict[Rarity, float] = {}
    for rarity in Rarity:
        if rarity.value not in raw:
            raise CatalogueError(f"drop_rates has no chance for '{rarity.value}'.")
        value = raw[rarity.value]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise CatalogueError(f"The chance for '{rarity.value}' must be a number of 0 or more.")
        rates[rarity] = float(value)
    total = sum(rates.values())
    if total <= 0:
        raise CatalogueError("At least one rarity needs a chance above 0.")
    return {rarity: value / total for rarity, value in rates.items()}


def parse_catalogue(raw: object) -> Catalogue:
    """The catalogue from the file's parsed JSON. Malformed items are skipped."""
    if not isinstance(raw, dict) or not isinstance(raw.get("plants"), list):
        raise CatalogueError("The catalogue must be an object with a 'plants' list.")
    rates = parse_drop_rates(raw.get("drop_rates"))
    plants: list[Plant] = []
    for item in raw["plants"]:
        try:
            plants.append(Plant.model_validate(item))
        except ValueError as exc:
            logger.error("Skipping malformed plant entry: %s", exc)
    return Catalogue(plants=plants, drop_rates=rates)


def load_catalogue(path: Path) -> Catalogue:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogueError(f"Could not read the plant catalogue {path}: {exc}") from exc
    return parse_catalogue(raw)


_cache: dict[Path, Catalogue] = {}


def cached_drop_rates(path: Path) -> dict[Rarity, float]:
    """The drop rates, read once per process. Even odds if the file is unusable,
    so a broken file can never make a chest impossible to open."""
    if path not in _cache:
        try:
            _cache[path] = load_catalogue(path)
        except CatalogueError as exc:
            logger.error("%s — chests fall back to even odds.", exc)
            even = 1.0 / len(Rarity)
            _cache[path] = Catalogue(plants=[], drop_rates={rarity: even for rarity in Rarity})
    return _cache[path].drop_rates
