"""Collectible cards and the kinds of chest.

    KANTANJI_DATABASE_URL=postgresql+asyncpg://.../kantanji_test python cards_test.py

Covers the chest list (``data/chests.json``), buying the garden and the card
chest, the streak chest dropping items and cards, opening a chest given for
practice, the collection page's data and its ETag, and combining cards — with
the combine count changed to show it is a setting. What each chest drops and
costs is read from the file, so changing the numbers there needs no change
here.
"""

from __future__ import annotations

from testlib import library_deck  # isort: skip

import json
import uuid
from collections import Counter

from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from app.core.config import get_settings
from app.db import models
from app.db.session import session_scope
from app.main import app
from app.services.chest_catalogue import parse_chests, practice_chest

DECK = library_deck()
settings = get_settings()
RARITIES = ["common", "rare", "epic", "legendary"]
FILE = {chest["id"]: chest for chest in json.loads(settings.chests_path.read_text(encoding="utf-8"))["chests"]}


def check(ok: bool, label: str) -> None:
    assert ok, label
    print(f"  ok  {label}")


# -- reading chests.json: the chest given for practice ---------------------------
print("--- the catalogue ---")
given = parse_chests({"chests": [
    {"id": "streak", "earned": True, "drops": {"items": 1}},
    {"id": "cards", "cost": 40, "drops": {"cards": 2}, "for_practice": {"min_ratio": 0.5}},
    {"id": "gift", "drops": {"cards": 1}, "for_practice": True},
    {"id": "both", "earned": True, "drops": {"cards": 1}, "for_practice": True},
    {"id": "odd", "drops": {"cards": 1}, "for_practice": {"min_ratio": 2}},
    {"id": "free", "drops": {"cards": 1}},
]})
check([chest.id for chest in given] == ["streak", "cards"],
      "a second chest for practice, an earned one for practice, a ratio above 1 and a bought one with no cost are skipped")
check(practice_chest(given).id == "cards" and practice_chest(given).for_practice.min_ratio == 0.5 and given[1].cost == 40,
      "the chest for practice keeps its price and its ratio")
alone = parse_chests({"chests": [{"id": "gift", "drops": {"cards": 1}, "for_practice": True}]})
check(alone[0].cost is None and alone[0].for_practice.min_ratio == 0, "given for practice, it needs no cost; true means any score")
check(practice_chest(parse_chests({"chests": [{"id": "garden", "cost": 5, "drops": {"items": 1}}]})) is None,
      "no chest given for practice: none")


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

    async def give_chest(chest_id: str, count: int) -> None:
        async with session_scope() as session:
            existing = await session.get(models.OwnedChest, (user_id, chest_id))
            if existing is None:
                session.add(models.OwnedChest(user_id=user_id, chest_id=chest_id, count=count))
            else:
                existing.count = count

    async def give(card_id: str, rarity: str, count: int) -> None:
        async with session_scope() as session:
            existing = await session.get(models.UserCard, (user_id, card_id, rarity))
            if existing is None:
                session.add(models.UserCard(user_id=user_id, card_id=card_id, rarity=rarity, count=count))
            else:
                existing.count += count

    async def clear_cards(card_id: str) -> None:
        async with session_scope() as session:
            await session.execute(
                delete(models.UserCard).where(models.UserCard.user_id == user_id, models.UserCard.card_id == card_id)
            )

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
    check(set(by_id) == set(FILE) >= {"streak", "garden", "cards"}, f"the chests of chests.json ({sorted(by_id)})")
    check(all(by_id[key]["drops"] == FILE[key]["drops"] for key in FILE), "each drops what the file says")
    check(by_id["streak"]["earned"] and by_id["streak"]["cost"] is None and set(by_id["streak"]["drops"]) == {"items", "cards"},
          "the streak chest is earned and drops items and cards")
    check(set(by_id["garden"]["drops"]) == {"items"} and set(by_id["cards"]["drops"]) == {"cards"},
          "the garden chest drops items, the card chest cards")
    check(by_id["cards"]["practice_min_ratio"] == FILE["cards"]["for_practice"]["min_ratio"]
          and by_id["garden"]["practice_min_ratio"] is None and by_id["streak"]["practice_min_ratio"] is None,
          f"the card chest is the one given for practice (from {by_id['cards']['practice_min_ratio']:.0%} of the points)")
    check(listed["owned"] == {}, "none given yet")
    check(all(abs(sum(chest["drop_rates"].values()) - 1) < 1e-9 for chest in listed["chests"]), "each has odds summing to 1")
    n_items, n_cards = FILE["garden"]["drops"]["items"], FILE["cards"]["drops"]["cards"]

    garden_cost, card_cost = by_id["garden"]["cost"], by_id["cards"]["cost"]
    run(set_garden, card_cost - 1)
    poor = client.post("/api/v1/garden/chests/cards/open", headers=auth)
    check(poor.status_code == 400 and "bamboo" in poor.json()["detail"], f"too little bamboo is refused ({poor.json()['detail']})")
    check(client.post("/api/v1/garden/chests/nope/open", headers=auth).status_code == 400, "an unknown chest is refused")

    wallet = card_cost + garden_cost  # exactly enough for one of each
    run(set_garden, wallet)
    opened = client.post("/api/v1/garden/chests/cards/open", headers=auth)
    check(opened.status_code == 200, opened.text)
    opened = opened.json()
    drop = opened["cards"][0]
    check(opened["chest"] == "cards" and opened["items"] == [] and opened["plant"] is None and len(opened["cards"]) == n_cards,
          f"the card chest gives {n_cards} card(s) and no item")
    check(drop["rarity"] in RARITIES and drop["new"] and drop["card"]["kind"] == "kanji", f"a new card: {drop['card']['face']} ({drop['rarity']})")
    check(opened["garden"]["bamboo"] == wallet - card_cost and opened["garden"]["inventory"] == {}, "paid for in bamboo; the shelf is untouched")
    dropped = Counter((item["card"]["id"], item["rarity"]) for item in opened["cards"])
    check(all(owned(card)[rarity] == count for (card, rarity), count in dropped.items()), "every card is in the collection, at its rarity")
    first_cards = len({card for card, _ in dropped})
    check(sum(item["new"] for item in opened["cards"]) == first_cards, "each card is new only the first time it drops")
    check(client.get("/api/v1/cards", headers=auth).json()["collected"] == first_cards, f"{first_cards} card(s) collected")

    garden_chest = client.post("/api/v1/garden/chests/garden/open", headers=auth).json()
    item = garden_chest["items"][0]
    check(len(garden_chest["items"]) == n_items and garden_chest["cards"] == [] and garden_chest["plant"]["id"] == item["id"],
          f"the garden chest gives {n_items} item(s): {item['name']}")
    check(sum(garden_chest["garden"]["inventory"].values()) == n_items
          and garden_chest["garden"]["bamboo"] == wallet - card_cost - garden_cost,
          "they land on the shelf, paid for in bamboo")

    run(set_garden, 0, 1)
    streak = client.post("/api/v1/garden/chests/open", headers=auth).json()
    check(len(streak["items"]) == FILE["streak"]["drops"]["items"] and len(streak["cards"]) == FILE["streak"]["drops"]["cards"]
          and streak["chest"] == "streak", "the streak chest gives what the file says")
    check(streak["garden"]["chests"] == 0 and streak["garden"]["bamboo"] == 0, "it takes the earned chest, not bamboo")
    check(client.post("/api/v1/garden/chests/streak/open", headers=auth).status_code == 400, "no chest left to open")

    # -- a chest given for practice -------------------------------------------
    print("--- a chest given for practice ---")
    none = client.post("/api/v1/garden/chests/cards/open?owned=true", headers=auth)
    check(none.status_code == 400 and "no card chest" in none.json()["detail"], f"none given: refused ({none.json()['detail']})")
    run(set_garden, 7)
    run(give_chest, "cards", 2)
    check(client.get("/api/v1/garden", headers=auth).json()["owned_chests"] == {"cards": 2}, "the garden lists the chests waiting")
    check(client.get("/api/v1/garden/chests", headers=auth).json()["owned"] == {"cards": 2}, "and so does the chest list")
    given = client.post("/api/v1/garden/chests/cards/open?owned=true", headers=auth)
    check(given.status_code == 200 and len(given.json()["cards"]) == n_cards, given.text)
    check(given.json()["garden"]["owned_chests"] == {"cards": 1} and given.json()["garden"]["bamboo"] == 7,
          "it takes a chest given, not bamboo, even with too little bamboo to buy one")
    client.post("/api/v1/garden/chests/cards/open?owned=true", headers=auth)
    check(client.get("/api/v1/garden", headers=auth).json()["owned_chests"] == {}, "the last one opened: none left")
    check(client.post("/api/v1/garden/chests/cards/open?owned=true", headers=auth).status_code == 400, "and none to open")
    check(client.post("/api/v1/garden/chests/streak/open?owned=true", headers=auth).status_code == 400,
          "the streak chest is only ever opened from a streak's, whatever is asked")

    # -- the collection's ETag -----------------------------------------------------
    first = client.get("/api/v1/cards", headers=auth)
    tag = first.headers.get("etag")
    check(bool(tag) and first.headers.get("cache-control") == "private, no-cache", f"the collection carries an ETag ({tag})")
    same = client.get("/api/v1/cards", headers={**auth, "If-None-Match": tag})
    check(same.status_code == 304 and not same.content, "unchanged: an empty 304")

    # -- combining ----------------------------------------------------------------
    print("--- combining ---")
    # Chests drop several cards, so a small course may have none left unowned.
    target = pool[-1]["id"]
    run(clear_cards, target)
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
    changed = client.get("/api/v1/cards", headers={**auth, "If-None-Match": tag})
    check(changed.status_code == 200 and changed.headers.get("etag") != tag, "after combining, the old tag gets the new collection")

    client.request("DELETE", "/api/v1/auth/me", json={"password": "password123"}, headers=auth)
    print("\nOK")
