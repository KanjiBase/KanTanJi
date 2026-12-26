"""Anki exports to test with, made by Anki itself."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

DAY_MS = 86_400_000


@dataclass
class Deck:
    """Notes of one type in one deck. ``notes``: Anki's id (or ``None`` for one of its own) and the fields."""

    name: str
    fields: list[str]
    notes: list[tuple[str | None, list[str]]]
    #: Front and back of each kind of card.
    cards: list[tuple[str, str]]
    #: For each note, the reviews of its first card: how many days ago, and the button.
    reviews: dict[int, list[tuple[float, int]]] = field(default_factory=dict)
    type_name: str = ""


def write(path: Path, decks: list[Deck], *, legacy: bool = False) -> Path:
    """An ``.apkg`` or a ``.colpkg``, by the path's ending; ``legacy`` in the format before 2022."""
    from anki.collection import Collection, DeckIdLimit, ExportAnkiPackageOptions

    collection = Collection(str(path.parent / f"{path.stem}-source.anki2"))
    now = int(time.time() * 1000)
    roots = set()
    for deck in decks:
        deck_id = collection.decks.id(deck.name)
        roots.add(collection.decks.id(deck.name.split("::")[0]))
        model = collection.models.new(deck.type_name or f"Type of {deck.name}")
        for name in deck.fields:
            collection.models.add_field(model, collection.models.new_field(name))
        for place, (front, back) in enumerate(deck.cards):
            template = collection.models.new_template(f"Card {place + 1}")
            template["qfmt"], template["afmt"] = front, back
            collection.models.add_template(model, template)
        model = collection.models.get(collection.models.add_dict(model).id)
        for index, (guid, values) in enumerate(deck.notes):
            note = collection.new_note(model)
            if guid is not None:
                note.guid = guid
            note.fields = list(values)
            collection.add_note(note, deck_id)
            for days_ago, ease in deck.reviews.get(index, []):
                # A millisecond apart, as each review is known by when it was.
                now += 1
                collection.db.execute(
                    "INSERT INTO revlog (id, cid, usn, ease, ivl, lastIvl, factor, time, type) VALUES (?,?,0,?,1,1,2500,1000,1)",
                    int(now - days_ago * DAY_MS), note.cards()[0].id, ease,
                )
    if path.suffix == ".colpkg":
        collection.export_collection_package(str(path), include_media=False, legacy=legacy)
    else:
        assert len(roots) == 1, "an .apkg here is of one deck"
        options = ExportAnkiPackageOptions(with_scheduling=True, with_deck_configs=False, with_media=False, legacy=legacy)
        collection.export_anki_package(out_path=str(path), options=options, limit=DeckIdLimit(roots.pop()))
        collection.close()
    return path
