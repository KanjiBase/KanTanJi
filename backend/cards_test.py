"""Collectible cards and the kinds of chest.

    KANTANJI_DATABASE_URL=postgresql+asyncpg://.../kantanji_test python cards_test.py

Covers the chest list (``data/chests.json``), buying the garden and the card
chest, the streak chest dropping an item and a card, the collection page's
data, and combining cards — with the combine count changed to show it is a
setting.
"""

from __future__ import annotations

from testlib import library_deck  # isort: skip

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import get_settings
from app.db import models
from app.db.session import session_scope
from app.main import app

DECK = library_deck()
settings = get_settings()
RARITIES = ["common", "rare", "epic", "legendary"]


def check(ok: bool, label: str) -> None:
    assert ok, label
    print(f"  ok  {label}")


with TestClient(app) as client:
    me = client.post(
        "/api/v1/auth/register", json={"username": f"cards_{uuid.uuid4().hex[:8]}", "password": "password123"}
    ).json()
    auth = {"Authorization": f"Bearer {me['access_token']}"}
    user_id = uuid.UUID(me["user"]["id"])

    def run(fn, *args):
        return client.portal.call(fn, *args)

    async def set_garden(bamboo: int, chests: int = 0) -> None:
        async with session_scope() as session:
            await session.execute(
                update(models.Garden).where(models.Garden.user_id == user_id).values(bamboo=bamboo, chests=chests)
            )

    async def give(card_id: str, rarity: str, count: int) -> None:
        async with session_scope() as session:
            existing = await session.get(models.UserCard, (user_id, card_id, rarity))
            if existing is None:
                session.add(models.UserCard(user_id=user_id, card_id=card_id, rarity=rarity, count=count))
            else:
                existing.count += count

    async def ensure_kanji(character: str) -> None:
        async with session_scope() as session:
            if await session.scalar(select(models.Kanji).where(models.Kanji.character == character)) is None:
                session.add(models.Kanji(character=character, kunyomi=[], onyomi=["ウツ"], meanings={"en": "gloom"}))

    def owned(card_id: str) -> dict:
        cards = client.get("/api/v1/cards", headers=auth).json()["cards"]
        return next((card["owned"] for card in cards if card["id"] == card_id), None)

    client.get("/api/v1/garden", headers=auth)  # the garden row exists from here

    # -- the collection, before anything -------------------------------------
    print("--- the collection ---")
    course = client.get(f"/api/v1/decks/{DECK}").json()
    kanji = list(dict.fromkeys(entry["kanji"] for entry in course["entries"] if entry["kanji"]))
    collection = client.get("/api/v1/cards", headers=auth).json()
    pool = [card for card in collection["cards"] if card["in_pool"]]
    check(collection["total"] == len(pool) and set(kanji) <= {card["face"] for card in pool},
          f"every kanji of the course is a card to collect ({collection['total']})")
    check(all(card["id"] == f"kanji:{card['face']}" and card["kind"] == "kanji" for card in pool), "cards are kanji:<kanji>")
    check(collection["collected"] == 0 and all(not card["owned"] for card in pool), "nothing owned yet")
    check(collection["combine_count"] == settings.card_combine_count == 3, "three copies combine, by default")
    check(collection["rarities"] == RARITIES, "rarities from the most common up")
    first = pool[0]
    check(bool(first["meanings"]) and first["set"] == course["title"], "a card carries its meanings and its course")
    assert client.get("/api/v1/cards").status_code == 401

    # -- the kinds of chest -----------------------------------------------------
    print("--- the chests ---")
    listed = client.get("/api/v1/garden/chests", headers=auth).json()
    by_id = {chest["id"]: chest for chest in listed["chests"]}
    check(set(by_id) == {"streak", "garden", "cards"}, f"three chests from chests.json ({sorted(by_id)})")
    check(by_id["streak"]["earned"] and by_id["streak"]["cost"] is None and by_id["streak"]["drops"] == {"items": 1, "cards": 1},
          "the streak chest is earned and drops an item and a card")
    check(by_id["garden"]["drops"] == {"items": 1} and by_id["cards"]["drops"] == {"cards": 1},
          "the garden chest drops an item, the card chest a card")
    check(all(abs(sum(chest["drop_rates"].values()) - 1) < 1e-9 for chest in listed["chests"]), "each has odds summing to 1")

    garden_cost, card_cost = by_id["garden"]["cost"], by_id["cards"]["cost"]
    run(set_garden, card_cost - 1)
    poor = client.post("/api/v1/garden/chests/cards/open", headers=auth)
    check(poor.status_code == 400 and "bamboo" in poor.json()["detail"], f"too little bamboo is refused ({poor.json()['detail']})")
    check(client.post("/api/v1/garden/chests/nope/open", headers=auth).status_code == 400, "an unknown chest is refused")

    run(set_garden, 1000)
    opened = client.post("/api/v1/garden/chests/cards/open", headers=auth)
    check(opened.status_code == 200, opened.text)
    opened = opened.json()
    drop = opened["cards"][0]
    check(opened["chest"] == "cards" and opened["items"] == [] and opened["plant"] is None and len(opened["cards"]) == 1,
          "the card chest gives one card and no item")
    check(drop["rarity"] in RARITIES and drop["new"] and drop["card"]["kind"] == "kanji", f"a new card: {drop['card']['face']} ({drop['rarity']})")
    check(opened["garden"]["bamboo"] == 1000 - card_cost and opened["garden"]["inventory"] == {}, "paid for in bamboo; the shelf is untouched")
    check(owned(drop["card"]["id"]) == {drop["rarity"]: 1}, "the card is in the collection, at its rarity")
    check(client.get("/api/v1/cards", headers=auth).json()["collected"] == 1, "one card collected")

    garden_chest = client.post("/api/v1/garden/chests/garden/open", headers=auth).json()
    item = garden_chest["items"][0]
    check(len(garden_chest["items"]) == 1 and garden_chest["cards"] == [] and garden_chest["plant"]["id"] == item["id"],
          f"the garden chest gives one item: {item['name']}")
    check(garden_chest["garden"]["inventory"] == {item["id"]: 1} and garden_chest["garden"]["bamboo"] == 1000 - card_cost - garden_cost,
          "it lands on the shelf, paid for in bamboo")

    run(set_garden, 0, 1)
    streak = client.post("/api/v1/garden/chests/open", headers=auth).json()
    check(len(streak["items"]) == 1 and len(streak["cards"]) == 1 and streak["chest"] == "streak", "the streak chest gives an item and a card")
    check(streak["garden"]["chests"] == 0 and streak["garden"]["bamboo"] == 0, "it takes the earned chest, not bamboo")
    check(client.post("/api/v1/garden/chests/streak/open", headers=auth).status_code == 400, "no chest left to open")

    # -- combining ----------------------------------------------------------------
    print("--- combining ---")
    target = next(card for card in pool if not owned(card["id"]))["id"]
    run(give, target, "common", 4)
    combined = client.post("/api/v1/cards/combine", json={"card_id": target, "rarity": "common"}, headers=auth)
    check(combined.status_code == 200 and combined.json()["made"] == "rare", combined.text)
    check(combined.json()["card"]["owned"] == {"common": 1, "rare": 1}, "three commons became a rare; one common is left")
    short = client.post("/api/v1/cards/combine", json={"card_id": target, "rarity": "common"}, headers=auth)
    check(short.status_code == 400 and "3" in short.json()["detail"], f"too few copies is refused ({short.json()['detail']})")
    run(give, target, "legendary", 5)
    top = client.post("/api/v1/cards/combine", json={"card_id": target, "rarity": "legendary"}, headers=auth)
    check(top.status_code == 400, f"legendary is the top ({top.json()['detail']})")

    # The count is a setting.
    settings.card_combine_count = 2
    try:
        run(give, target, "rare", 1)
        two = client.post("/api/v1/cards/combine", json={"card_id": target, "rarity": "rare"}, headers=auth)
        check(two.status_code == 200 and two.json()["card"]["owned"] == {"common": 1, "epic": 1, "legendary": 5},
              "with the setting at 2, two rares make an epic")
        check(client.get("/api/v1/cards", headers=auth).json()["combine_count"] == 2, "and the page is told")
    finally:
        settings.card_combine_count = 3

    # A card that has left the pool stays in the collection.
    run(ensure_kanji, "鬱")
    run(give, "kanji:鬱", "epic", 1)
    run(give, "word:none", "common", 1)
    listed = client.get("/api/v1/cards", headers=auth).json()
    gone = [card for card in listed["cards"] if not card["in_pool"]]
    check([card["id"] for card in gone] == ["kanji:鬱"] and gone[0]["owned"] == {"epic": 1},
          "an owned kanji outside the pool is still listed; a card of an unknown kind is not")
    check(listed["total"] == collection["total"], "the pool is unchanged")

    client.request("DELETE", "/api/v1/auth/me", json={"password": "password123"}, headers=auth)
    print("\nOK")
