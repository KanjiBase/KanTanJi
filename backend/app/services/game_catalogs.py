"""What each game's shop sells, from ``data/game-catalogs/<app>.json``.

Read once when the server starts, and checked then: a catalogue that would
let an item be bought for nothing, or require one that does not exist, stops
the server rather than quietly selling something else. An app without a
catalogue sells nothing, so it cannot spend.

::

    {"app": "yashiro", "items": [
      {"id": "tower.monk", "name": {"en": "Monk", "cs": "Mnich"}, "kind": "permanent",
       "price": 400, "requires": [], "max_stack": 1}
    ]}

* ``permanent``: owned once. ``consumable``: a stack of up to ``max_stack``,
  used up one at a time. ``instant``: used up the moment it is bought.
* ``requires``: items that must be owned first.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

ItemKind = Literal["permanent", "consumable", "instant"]
KINDS: tuple[ItemKind, ...] = get_args(ItemKind)
APP_NAME = re.compile(r"^[a-z][a-z0-9-]{1,31}$")
ITEM_ID = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_]+)*$")
ITEM_ID_LENGTH = 64
#: The language every name must have; others fall back to it.
DEFAULT_LANGUAGE = "en"


class CatalogError(Exception):
    """A catalogue the server will not start with."""


@dataclass(frozen=True)
class CatalogItem:
    id: str
    names: dict[str, str]
    kind: ItemKind
    price: int
    requires: tuple[str, ...]
    max_stack: int

    def name_in(self, language: str | None) -> str:
        return self.names.get(language or DEFAULT_LANGUAGE) or self.names[DEFAULT_LANGUAGE]


@dataclass(frozen=True)
class Catalog:
    app: str
    #: In the file's order, which is the order a shop lists them in.
    items: dict[str, CatalogItem]


def load_catalogs(directory: Path) -> dict[str, Catalog]:
    """Every catalogue in ``directory``, by app; none when it does not exist."""
    if not directory.is_dir():
        return {}
    catalogs = [load_catalog(path) for path in sorted(directory.glob("*.json"))]
    return {catalog.app: catalog for catalog in catalogs}


def load_catalog(path: Path) -> Catalog:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CatalogError(f"{path.name}: cannot be read ({exc}).") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        raise CatalogError(f"{path.name}: needs an object with an 'items' list.")
    app = raw.get("app")
    if app != path.stem or not APP_NAME.match(app):
        raise CatalogError(f"{path.name}: 'app' must be the file's name, a valid app name.")

    items: dict[str, CatalogItem] = {}
    for entry in raw["items"]:
        item = _item(path.name, entry)
        if item.id in items:
            raise CatalogError(f"{path.name}: '{item.id}' is listed twice.")
        items[item.id] = item
    for item in items.values():
        for required in item.requires:
            if required not in items:
                raise CatalogError(f"{path.name}: '{item.id}' requires '{required}', which is not in the catalogue.")
            if items[required].kind != "permanent":
                raise CatalogError(f"{path.name}: '{item.id}' requires '{required}', which is not kept once bought.")
    _no_cycles(path.name, items)
    return Catalog(app=app, items=items)


def _item(file: str, entry: object) -> CatalogItem:
    if not isinstance(entry, dict):
        raise CatalogError(f"{file}: every item is an object.")
    item_id = entry.get("id")
    if not isinstance(item_id, str) or len(item_id) > ITEM_ID_LENGTH or not ITEM_ID.match(item_id):
        raise CatalogError(f"{file}: {item_id!r} is not an item id (lower-case words joined by dots).")
    names = entry.get("name")
    if (
        not isinstance(names, dict)
        or not all(isinstance(text, str) and text.strip() for text in names.values())
        or not names.get(DEFAULT_LANGUAGE)
    ):
        raise CatalogError(f"{file}: '{item_id}' needs a name in '{DEFAULT_LANGUAGE}', and no empty ones.")
    kind = entry.get("kind")
    if kind not in KINDS:
        raise CatalogError(f"{file}: '{item_id}' has kind {kind!r}, not one of {', '.join(KINDS)}.")
    price = entry.get("price")
    if not isinstance(price, int) or isinstance(price, bool) or price <= 0:
        raise CatalogError(f"{file}: '{item_id}' needs a price above zero.")
    requires = entry.get("requires", [])
    if not isinstance(requires, list) or not all(isinstance(one, str) for one in requires) or item_id in requires:
        raise CatalogError(f"{file}: '{item_id}' requires a list of other items' ids.")
    max_stack = entry.get("max_stack", 1)
    if not isinstance(max_stack, int) or isinstance(max_stack, bool) or max_stack < 1:
        raise CatalogError(f"{file}: '{item_id}' needs a max_stack of at least 1.")
    if kind != "consumable" and max_stack != 1:
        raise CatalogError(f"{file}: '{item_id}' is {kind}, so its max_stack is 1.")
    return CatalogItem(
        id=item_id, names=dict(names), kind=kind, price=price, requires=tuple(dict.fromkeys(requires)),
        max_stack=max_stack,
    )


def _no_cycles(file: str, items: dict[str, CatalogItem]) -> None:
    done: set[str] = set()

    def visit(item_id: str, path: tuple[str, ...]) -> None:
        if item_id in path:
            raise CatalogError(f"{file}: '{item_id}' requires itself through {' -> '.join(path)}.")
        if item_id in done:
            return
        for required in items[item_id].requires:
            visit(required, (*path, item_id))
        done.add(item_id)

    for item_id in items:
        visit(item_id, ())
