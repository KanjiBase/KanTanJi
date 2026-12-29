extends GutTest

const ApiScript := preload("res://api/api.gd")
const ShopScript := preload("res://api/shop.gd")
const FakeTransport := preload("res://tests/api/fake_transport.gd")
const GET := HTTPClient.METHOD_GET
const POST := HTTPClient.METHOD_POST
const BUY_MONK := "/apps/yashiro/shop/tower.monk"
const USE_CHARM := "/apps/yashiro/items/charm.omamori.yakuyoke/use"
const PENDING := "user://test_shop_pending.json"

var api: Node
var fake: FakeTransport
var shop: Node


func before_each() -> void:
	fake = FakeTransport.new()
	api = autofree(ApiScript.new())
	api.transport = fake
	api.base_url = "http://test.local"
	api.token = "ktj_secret"
	shop = _fresh_shop()


func after_each() -> void:
	if FileAccess.file_exists(PENDING):
		DirAccess.remove_absolute(PENDING)


## Another Shop on the same files: the game after a restart.
func _fresh_shop() -> Node:
	var fresh: Node = autofree(ShopScript.new())
	fresh.api = api
	fresh.pending_path = PENDING
	return fresh


func _catalogue() -> void:
	fake.reply(GET, "/apps/yashiro/shop", 200, {"items": [
		{"id": "tower.monk", "kind": "permanent", "price": 400, "owned": 0},
		{"id": "charm.omamori.yakuyoke", "kind": "consumable", "price": 50, "owned": 2},
	], "balances": [{"currency": "bamboo", "amount": 812}]})
	await shop.catalogue()


func _sent_id(index: int, field: String) -> String:
	return fake.requests[index]["body"][field]


func test_the_catalogue_is_fetched_once() -> void:
	await _catalogue()
	var again: Dictionary = await shop.catalogue()
	assert_eq(fake.requests.size(), 1)
	assert_eq(again["balances"][0]["amount"], 812.0)
	assert_eq(shop.owns("charm.omamori.yakuyoke"), 2)
	assert_eq(shop.owns("tower.unknown"), 0)


func test_refresh_fetches_the_catalogue_again() -> void:
	await _catalogue()
	fake.reply(GET, "/apps/yashiro/shop", 200, {"items": [], "balances": []})
	await shop.catalogue(true)
	assert_eq(fake.requests.size(), 2)


func test_a_failed_catalogue_is_not_cached() -> void:
	fake.fail(GET, "/apps/yashiro/shop")
	var reply: Dictionary = await shop.catalogue()
	assert_eq(reply["error"], ApiTransport.NETWORK_ERROR)
	await _catalogue()
	assert_eq(fake.requests.size(), 2)


func test_buy_sends_a_fresh_purchase_id_and_no_price() -> void:
	await _catalogue()
	fake.reply(POST, BUY_MONK, 200, {"item": "tower.monk", "owned": 1, "spent": 400, "balances": [{"currency": "bamboo", "amount": 412}]})
	var reply: Dictionary = await shop.buy("tower.monk")
	assert_eq(reply["owned"], 1.0)
	var body: Dictionary = fake.requests[1]["body"]
	assert_eq(body.keys(), ["purchase_id"])
	assert_not_null(RegEx.create_from_string("^[0-9a-f-]{36}$").search(body["purchase_id"]))
	assert_eq(shop.owns("tower.monk"), 1)
	var cached: Dictionary = await shop.catalogue()
	assert_eq(cached["balances"][0]["amount"], 412.0)


func test_a_buy_that_got_no_reply_is_retried_with_the_same_id() -> void:
	fake.fail(POST, BUY_MONK)
	fake.reply(POST, BUY_MONK, 200, {"item": "tower.monk", "owned": 1, "spent": 400})
	fake.reply(POST, BUY_MONK, 200, {"item": "tower.monk", "owned": 1, "spent": 0})
	await shop.buy("tower.monk")
	await shop.buy("tower.monk")
	await shop.buy("tower.monk")
	assert_eq(_sent_id(0, "purchase_id"), _sent_id(1, "purchase_id"), "the retry is the same purchase")
	assert_ne(_sent_id(1, "purchase_id"), _sent_id(2, "purchase_id"), "a new buy after it went through")


func test_a_server_error_keeps_the_id_for_the_retry() -> void:
	fake.reply(POST, BUY_MONK, 502)
	fake.reply(POST, BUY_MONK, 200, {"owned": 1})
	await shop.buy("tower.monk")
	await shop.buy("tower.monk")
	assert_eq(_sent_id(0, "purchase_id"), _sent_id(1, "purchase_id"))


func test_a_refused_buy_is_not_retried_with_its_id() -> void:
	fake.reply(POST, BUY_MONK, 409, {"detail": "Not enough bamboo."})
	fake.reply(POST, BUY_MONK, 200, {"owned": 1})
	var refused: Dictionary = await shop.buy("tower.monk")
	assert_eq(refused, {"error": 409, "detail": "Not enough bamboo.", "body": {"detail": "Not enough bamboo."}})
	await shop.buy("tower.monk")
	assert_ne(_sent_id(0, "purchase_id"), _sent_id(1, "purchase_id"))


func test_ids_are_per_item() -> void:
	fake.fail(POST, BUY_MONK)
	fake.reply(POST, "/apps/yashiro/shop/tower.miko", 200, {"owned": 1})
	await shop.buy("tower.monk")
	await shop.buy("tower.miko")
	assert_ne(_sent_id(0, "purchase_id"), _sent_id(1, "purchase_id"))


func test_use_sends_a_use_id_and_retries_with_it() -> void:
	await _catalogue()
	fake.fail(POST, USE_CHARM)
	fake.reply(POST, USE_CHARM, 200, {"item": "charm.omamori.yakuyoke", "owned": 1})
	await shop.use("charm.omamori.yakuyoke")
	assert_eq(shop.owns("charm.omamori.yakuyoke"), 2, "unchanged until the server says")
	var reply: Dictionary = await shop.use("charm.omamori.yakuyoke")
	assert_eq(reply["owned"], 1.0)
	assert_eq(_sent_id(1, "use_id"), _sent_id(2, "use_id"))
	assert_eq(shop.owns("charm.omamori.yakuyoke"), 1)


func test_the_id_is_kept_on_disk_before_the_request_goes_out() -> void:
	fake.delay_frames = 2
	fake.reply(POST, BUY_MONK, 200, {"owned": 1})
	shop.buy("tower.monk")
	var kept: Variant = JSON.parse_string(FileAccess.get_file_as_string(PENDING))
	assert_eq(kept["purchase"]["tower.monk"], _sent_id(0, "purchase_id"))
	await wait_frames(4)


func test_a_buy_that_got_no_reply_is_retried_with_the_same_id_after_a_restart() -> void:
	fake.fail(POST, BUY_MONK)
	fake.reply(POST, BUY_MONK, 200, {"item": "tower.monk", "owned": 1, "spent": 400})
	fake.reply(POST, BUY_MONK, 200, {"item": "tower.monk", "owned": 1, "spent": 0})
	await shop.buy("tower.monk")
	await _fresh_shop().buy("tower.monk")
	assert_eq(_sent_id(0, "purchase_id"), _sent_id(1, "purchase_id"), "the same purchase after the restart")
	await _fresh_shop().buy("tower.monk")
	assert_ne(_sent_id(1, "purchase_id"), _sent_id(2, "purchase_id"), "the settled id is gone from disk")


func test_a_use_that_got_no_reply_is_retried_with_the_same_id_after_a_restart() -> void:
	fake.reply(POST, USE_CHARM, 503)
	fake.reply(POST, USE_CHARM, 200, {"item": "charm.omamori.yakuyoke", "owned": 1})
	await shop.use("charm.omamori.yakuyoke")
	await _fresh_shop().use("charm.omamori.yakuyoke")
	assert_eq(_sent_id(0, "use_id"), _sent_id(1, "use_id"))


func test_a_refused_buy_is_cleared_from_disk() -> void:
	fake.reply(POST, BUY_MONK, 409, {"detail": "Not enough bamboo."})
	fake.reply(POST, BUY_MONK, 200, {"owned": 1})
	await shop.buy("tower.monk")
	await _fresh_shop().buy("tower.monk")
	assert_ne(_sent_id(0, "purchase_id"), _sent_id(1, "purchase_id"))
