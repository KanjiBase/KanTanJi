"""Kanji rows are shared by every deck, so imports at the same moment meet on them."""

from __future__ import annotations

import asyncio


async def test_two_people_importing_the_same_new_kanji_at_once(api, register):
    # Not in the sample course nor in any other test's deck.
    kanji = ["鸞", "鱻", "龘"]
    learners = [await register("student") for _ in range(6)]

    async def bring_in(auth, order):
        return await api.post(
            "/decks/import",
            json={
                "slug": "rare",
                "title": "Rare",
                "entries": [{"kanji": one, "vocab": [{"tango": f"{one}<あ>", "imi": "rare"}]} for one in order],
            },
            headers=auth,
        )

    # In either order: rows taken in the order of the file could deadlock.
    answers = await asyncio.gather(
        *(bring_in(auth, kanji[::-1] if index % 2 else kanji) for index, auth in enumerate(learners)),
        return_exceptions=True,
    )
    assert [getattr(answer, "status_code", repr(answer)[:120]) for answer in answers] == [201] * 6
