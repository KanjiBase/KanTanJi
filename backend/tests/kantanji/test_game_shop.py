"""A game's shop: bamboo spent on what the server's catalogue sells."""

from __future__ import annotations

import asyncio
import json
import uuid

import pytest
from sqlalchemy import func, select, update

from app.db import models
from app.db.session import session_scope

SHOP = "/apps/yashiro/shop"


async def with_bamboo(api, auth, amount: int) -> None:
    await api.get("/garden", headers=auth)
    me = (await api.get("/auth/me", headers=auth)).json()
    async with session_scope() as db:
        await db.execute(update(models.Garden).where(models.Garden.user_id == uuid.UUID(me["id"])).values(bamboo=amount))
        await db.commit()


async def bamboo(api, auth) -> int:
    return (await api.get("/garden", headers=auth)).json()["bamboo"]


async def buy(ext, auth, item, purchase_id=None):
    return await ext.post(f"{SHOP}/{item}", json={"purchase_id": purchase_id or str(uuid.uuid4())}, headers=auth)


async def use(ext, auth, item, use_id=None):
    return await ext.post(f"/apps/yashiro/items/{item}/use", json={"use_id": use_id or str(uuid.uuid4())}, headers=auth)


async def token(api, auth, scopes, app="yashiro") -> dict:
    made = await api.post(
        "/tokens", json={"name": "Game", "app": app, "scopes": scopes, "password": "password123"}, headers=auth
    )
    assert made.status_code == 201, made.text
    return {"Authorization": f"Bearer {made.json()['secret']}"}


async def test_the_shop_lists_the_catalogue_with_what_is_owned(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 812)
    shop = await ext.get(SHOP, headers=auth)
    assert shop.status_code == 200, shop.text
    items = {item["id"]: item for item in shop.json()["items"]}
    assert items["tower.monk"] == {
        "id": "tower.monk", "name": "Monk", "kind": "permanent", "price": 400, "requires": [], "max_stack": 1,
        "owned": 0,
    }
    assert items["talent.deep_well.2"]["requires"] == ["talent.deep_well.1"]
    assert shop.json()["balances"] == [{"currency": "bamboo", "amount": 812}]
    czech = (await ext.get(SHOP, params={"language": "cs"}, headers=auth)).json()["items"]
    assert next(item["name"] for item in czech if item["id"] == "tower.monk") == "Mnich"


async def test_buying_takes_the_catalogues_price(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 812)
    bought = await buy(ext, auth, "tower.monk")
    assert bought.status_code == 200, bought.text
    assert bought.json() == {
        "item": "tower.monk", "owned": 1, "spent": 400, "balances": [{"currency": "bamboo", "amount": 412}],
    }
    assert await bamboo(api, auth) == 412
    owned = {item["id"]: item["owned"] for item in (await ext.get(SHOP, headers=auth)).json()["items"]}
    assert owned["tower.monk"] == 1


async def test_not_enough_bamboo_buys_nothing(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 399)
    refused = await buy(ext, auth, "tower.monk")
    assert refused.status_code == 409 and refused.json()["detail"]
    assert await bamboo(api, auth) == 399


async def test_not_enough_bamboo_does_not_tell_the_balance_without_progress_read(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 399)
    spender = await token(api, auth, ["practice", "spend"])
    refused = await buy(ext, spender, "tower.monk")
    assert refused.status_code == 409
    assert refused.json()["detail"] == "Not enough bamboo: this costs 400."


async def test_what_an_item_requires_is_bought_first(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 1000)
    assert (await buy(ext, auth, "talent.deep_well.2")).status_code == 422
    assert (await buy(ext, auth, "branch.monk.b")).status_code == 422
    assert await bamboo(api, auth) == 1000
    assert (await buy(ext, auth, "talent.deep_well.1")).status_code == 200
    assert (await buy(ext, auth, "talent.deep_well.2")).status_code == 200
    assert await bamboo(api, auth) == 700


async def test_a_permanent_item_bought_again_costs_nothing(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 500)
    await buy(ext, auth, "tower.monk")
    again = await buy(ext, auth, "tower.monk")
    assert again.status_code == 200
    assert again.json()["owned"] == 1 and again.json()["spent"] == 0
    assert await bamboo(api, auth) == 100


async def test_buying_what_is_owned_already_stores_nothing(api, ext, register):
    """A game resending with fresh ids must not fill the receipts table."""
    auth = await register("student")
    await with_bamboo(api, auth, 500)
    first = str(uuid.uuid4())
    await buy(ext, auth, "tower.monk", first)
    for _ in range(3):
        assert (await buy(ext, auth, "tower.monk")).json()["spent"] == 0
    me = (await api.get("/auth/me", headers=auth)).json()
    async with session_scope() as db:
        receipts = await db.scalar(
            select(func.count()).select_from(models.GameReceipt).where(models.GameReceipt.user_id == uuid.UUID(me["id"]))
        )
    assert receipts == 1
    assert (await buy(ext, auth, "tower.monk", first)).json()["spent"] == 400


async def test_a_consumable_stacks_up_to_its_limit(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 1000)
    for count in range(1, 10):
        bought = await buy(ext, auth, "charm.ofuda")
        assert bought.json()["owned"] == count
    over = await buy(ext, auth, "charm.ofuda")
    assert over.status_code == 409
    assert await bamboo(api, auth) == 1000 - 9 * 30


async def test_an_instant_item_is_used_up_when_bought(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 25)
    for _ in range(2):
        bought = await buy(ext, auth, "offering.saisen")
        assert bought.json()["owned"] == 0 and bought.json()["spent"] == 10
    assert await bamboo(api, auth) == 5
    assert (await use(ext, auth, "offering.saisen")).status_code == 422


async def test_the_same_purchase_sent_again_changes_nothing(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 200)
    purchase_id = str(uuid.uuid4())
    first = await buy(ext, auth, "charm.ofuda", purchase_id)
    again = await buy(ext, auth, "charm.ofuda", purchase_id)
    assert again.status_code == 200 and again.json() == first.json()
    assert await bamboo(api, auth) == 170
    assert (await buy(ext, auth, "charm.morijio", purchase_id)).status_code == 409


async def test_using_an_item_takes_one_from_the_stack(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 200)
    await buy(ext, auth, "charm.omamori.yakuyoke")
    await buy(ext, auth, "charm.omamori.yakuyoke")
    use_id = str(uuid.uuid4())
    used = await use(ext, auth, "charm.omamori.yakuyoke", use_id)
    assert used.status_code == 200 and used.json() == {"item": "charm.omamori.yakuyoke", "owned": 1}
    assert (await use(ext, auth, "charm.omamori.yakuyoke", use_id)).json() == used.json()
    assert (await use(ext, auth, "charm.omamori.yakuyoke")).json()["owned"] == 0
    none_left = await use(ext, auth, "charm.omamori.yakuyoke")
    assert none_left.status_code == 409
    assert (await use(ext, auth, "charm.omiki")).status_code == 409


async def test_only_what_is_used_up_can_be_used(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 500)
    await buy(ext, auth, "tower.monk")
    assert (await use(ext, auth, "tower.monk")).status_code == 422


async def test_a_personal_token_spends_only_in_its_own_apps_shop(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 500)
    other_game = await token(api, auth, ["practice", "spend"], app="tower")
    assert (await ext.get(SHOP, headers=other_game)).status_code == 403
    assert (await buy(ext, other_game, "charm.ofuda")).status_code == 403
    assert await bamboo(api, auth) == 500

    own = await token(api, auth, ["practice", "spend"])
    assert (await buy(ext, own, "charm.ofuda")).status_code == 200


async def test_spending_needs_the_spend_scope(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 500)
    player = await token(api, auth, ["practice", "progress:read"])
    assert (await ext.get(SHOP, headers=player)).status_code == 200
    refused = await buy(ext, player, "charm.ofuda")
    assert refused.status_code == 403
    assert (await use(ext, player, "charm.ofuda")).status_code == 403
    assert await bamboo(api, auth) == 500


async def test_the_wallet_shows_only_with_progress_read(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 500)
    spender = await token(api, auth, ["practice", "spend"])
    assert (await ext.get(SHOP, headers=spender)).json()["balances"] == []
    bought = await buy(ext, spender, "charm.ofuda")
    assert bought.json()["balances"] == [] and bought.json()["spent"] == 30


async def test_an_app_without_a_catalogue_cannot_spend(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 500)
    assert (await ext.get("/apps/tower/shop", headers=auth)).status_code == 404
    response = await ext.post("/apps/tower/shop/charm.ofuda", json={"purchase_id": str(uuid.uuid4())}, headers=auth)
    assert response.status_code == 404
    assert (await buy(ext, auth, "nothing.like.this")).status_code == 404
    assert await bamboo(api, auth) == 500


async def test_two_purchases_at_once_cannot_overspend(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 100)
    results = await asyncio.gather(*(buy(ext, auth, item) for item in ("charm.omiki", "charm.omamori.yakuyoke")))
    assert sorted(result.status_code for result in results) == [200, 409]
    assert await bamboo(api, auth) == 40


async def test_the_same_purchase_twice_at_once_is_paid_once(api, ext, register):
    auth = await register("student")
    await with_bamboo(api, auth, 100)
    purchase_id = str(uuid.uuid4())
    results = await asyncio.gather(*(buy(ext, auth, "charm.ofuda", purchase_id) for _ in range(2)))
    assert [result.status_code for result in results] == [200, 200]
    assert results[0].json() == results[1].json()
    assert await bamboo(api, auth) == 70


# -- the catalogue files --------------------------------------------------------
def write(tmp_path, items, app="game"):
    path = tmp_path / f"{app}.json"
    path.write_text(json.dumps({"app": app, "items": items}), encoding="utf-8")
    return tmp_path


def item(item_id, **fields):
    return {"id": item_id, "name": {"en": item_id}, "kind": "permanent", "price": 10, "requires": [], **fields}


@pytest.mark.parametrize(
    "items",
    [
        [item("a"), item("a")],
        [item("a", requires=["b"])],
        [item("a", price=0)],
        [item("a", price=-5)],
        [item("a", kind="rental")],
        [item("a", name={"cs": "jen česky"})],
        [item("a", requires=["b"]), item("b", requires=["a"])],
        [item("a", kind="consumable", max_stack=0)],
        [item("a", max_stack=3)],
        [item("a", requires=["b"]), item("b", kind="consumable", max_stack=3)],
        [item("Not An Id")],
    ],
    ids=[
        "an id twice", "requires an unknown id", "free", "negative price", "unknown kind", "no English name",
        "requires itself", "an empty stack", "a stack of something kept", "requires something used up",
        "a malformed id",
    ],
)
def test_a_broken_catalogue_stops_the_server(tmp_path, items):
    from app.services.game_catalogs import CatalogError, load_catalogs

    with pytest.raises(CatalogError):
        load_catalogs(write(tmp_path, items))


def test_a_catalogue_names_its_own_app(tmp_path):
    from app.services.game_catalogs import CatalogError, load_catalogs

    assert set(load_catalogs(write(tmp_path, [item("a")], app="game"))) == {"game"}
    (tmp_path / "game.json").rename(tmp_path / "other.json")
    with pytest.raises(CatalogError):
        load_catalogs(tmp_path)


def test_the_shipped_catalogues_load():
    from app.core.config import get_settings
    from app.services.game_catalogs import load_catalogs

    catalogs = load_catalogs(get_settings().game_catalogs_dir)
    yashiro = catalogs["yashiro"].items
    assert yashiro["tower.monk"].price == 400 and yashiro["tower.miko"].price == 600
    assert yashiro["talent.long_dawn.3"].requires == ("talent.long_dawn.2",)
    assert yashiro["charm.ofuda"].max_stack == 9 and yashiro["offering.saisen"].kind == "instant"
    assert all(set(one.names) == {"en", "cs"} for one in yashiro.values())
