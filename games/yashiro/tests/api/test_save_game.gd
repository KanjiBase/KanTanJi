extends GutTest

const ApiScript := preload("res://api/api.gd")
const SaveScript := preload("res://api/save_game.gd")
const FakeTransport := preload("res://tests/api/fake_transport.gd")
const GET := HTTPClient.METHOD_GET
const PUT := HTTPClient.METHOD_PUT
const SAVE := "/apps/yashiro/save"
const LOCAL := "user://test_save.json"

var api: Node
var fake: FakeTransport
var save: Node


func before_each() -> void:
	fake = FakeTransport.new()
	api = autofree(ApiScript.new())
	api.transport = fake
	api.base_url = "http://test.local"
	api.token = "ktj_secret"
	save = autofree(SaveScript.new())
	save.api = api
	save.local_path = LOCAL


func after_each() -> void:
	if FileAccess.file_exists(LOCAL):
		DirAccess.remove_absolute(LOCAL)


func _local() -> Dictionary:
	return JSON.parse_string(FileAccess.get_file_as_string(LOCAL))


func _write_local(saved: Dictionary) -> void:
	var file := FileAccess.open(LOCAL, FileAccess.WRITE)
	file.store_string(JSON.stringify(saved))
	file.close()


func _me(display_name: String = "Aiko") -> void:
	fake.reply(GET, "/me", 200, {"display_name": display_name, "scopes": ["practice"], "app": "yashiro"})


## Signed in as Aiko with an empty save on the server; the requests so far are forgotten.
func _signed_in() -> void:
	_me()
	fake.reply(GET, SAVE, 200, {"version": 0, "data": {}})
	await save.load_save()
	fake.requests.clear()


func test_merge_keeps_the_best_stars_every_map_and_the_newer_settings() -> void:
	var mine := {"stars": {"bamboo_grove": 3, "river": 1}, "opened": ["river", "bamboo_grove"],
		"settings": {"calm": true}, "settings_at": 200, "last_map": "river"}
	var theirs := {"stars": {"bamboo_grove": 2, "river": 2, "pass": 1}, "opened": ["bamboo_grove", "pass"],
		"settings": {"calm": false, "volume": 0.5}, "settings_at": 100, "last_map": "pass", "tutorial": true}
	var merged: Dictionary = SaveScript.merge(mine, theirs)
	assert_eq(merged["stars"], {"bamboo_grove": 3, "river": 2, "pass": 1})
	assert_eq(merged["opened"], ["bamboo_grove", "pass", "river"])
	assert_eq(merged["settings"], {"calm": true})
	assert_eq(merged["settings_at"], 200)
	assert_eq(merged["last_map"], "river", "this device wins other keys")
	assert_eq(merged["tutorial"], true, "keys only the other side has are kept")


func test_merge_takes_their_settings_when_newer() -> void:
	var merged: Dictionary = SaveScript.merge(
		{"settings": {"calm": true}, "settings_at": 100},
		{"settings": {"calm": false}, "settings_at": 300})
	assert_eq(merged["settings"], {"calm": false})
	assert_eq(merged["settings_at"], 300)


func test_merge_of_two_empty_saves() -> void:
	assert_eq(SaveScript.merge({}, {}), {"stars": {}, "opened": [], "settings": {}, "settings_at": 0})


func test_store_puts_the_save_with_its_version() -> void:
	await _signed_in()
	save.version = 7
	save.record_stars("bamboo_grove", 2)
	save.open_map("river")
	fake.reply(PUT, SAVE, 200, {"version": 8, "updated_at": "…"})
	await save.store()
	assert_eq(fake.requests[0]["body"], {"version": 7.0, "data": {"stars": {"bamboo_grove": 2.0}, "opened": ["river"]}})
	assert_eq(save.version, 8)
	assert_false(save.dirty)
	assert_eq(_local()["version"], 8.0)
	assert_eq(_local()["dirty"], false)


func test_stars_only_go_up() -> void:
	save.record_stars("bamboo_grove", 3)
	save.record_stars("bamboo_grove", 1)
	assert_eq(save.data["stars"]["bamboo_grove"], 3)


func test_a_change_is_written_to_disk_at_once() -> void:
	save.record_stars("bamboo_grove", 2)
	assert_true(save.dirty)
	assert_eq(_local()["dirty"], true)
	assert_eq(_local()["data"]["stars"], {"bamboo_grove": 2.0})
	save.open_map("river")
	assert_eq(_local()["data"]["opened"], ["river"])
	save.set_setting("calm", true)
	assert_eq(_local()["data"]["settings"], {"calm": true})
	assert_gt(int(_local()["data"]["settings_at"]), 0)
	assert_eq(fake.requests.size(), 0, "sending is store()'s job")


func test_any_other_key_is_set_and_written_at_once() -> void:
	save.set_value("shrine", {"wish": "ema.calm"})
	assert_true(save.dirty)
	assert_eq(_local()["data"]["shrine"], {"wish": "ema.calm"})


func test_setting_a_key_to_what_it_is_changes_nothing() -> void:
	save.data = {"help_seen": true}
	save.set_value("help_seen", true)
	assert_false(save.dirty)


func test_what_changes_nothing_is_not_marked_dirty() -> void:
	await _signed_in()
	save.data = {"stars": {"bamboo_grove": 3}, "opened": ["river"]}
	save.record_stars("bamboo_grove", 2)
	save.open_map("river")
	assert_false(save.dirty)


func test_a_conflict_merges_with_the_stored_save_and_retries_once() -> void:
	await _signed_in()
	save.version = 3
	save.data = {"stars": {"bamboo_grove": 3}, "opened": ["bamboo_grove"]}
	fake.reply(PUT, SAVE, 409, {"detail": "The save changed."})
	fake.reply(GET, SAVE, 200, {"version": 5, "data": {"stars": {"bamboo_grove": 1, "river": 2}, "opened": ["river"]}})
	fake.reply(PUT, SAVE, 200, {"version": 6})
	await save.store()
	assert_eq(fake.paths(), [SAVE, SAVE, SAVE])
	var retry: Dictionary = fake.requests[2]["body"]
	assert_eq(retry["version"], 5.0)
	assert_eq(retry["data"]["stars"], {"bamboo_grove": 3.0, "river": 2.0})
	assert_eq(retry["data"]["opened"], ["bamboo_grove", "river"])
	assert_eq(save.version, 6)
	assert_false(save.dirty)
	assert_eq(save.last_error, {})


func test_a_second_conflict_is_not_retried_again() -> void:
	await _signed_in()
	save.version = 3
	fake.reply(PUT, SAVE, 409, {"detail": "The save changed."})
	fake.reply(GET, SAVE, 200, {"version": 5, "data": {}})
	fake.reply(PUT, SAVE, 409, {"detail": "The save changed again."})
	await save.store()
	assert_eq(fake.requests.size(), 3)
	assert_eq(save.last_error["error"], 409)
	assert_true(save.dirty, "still to be sent")
	assert_eq(fake.unexpected, [])


func test_offline_the_save_stays_local_until_the_next_store() -> void:
	api.token = ""
	save.record_stars("bamboo_grove", 1)
	await save.store()
	assert_eq(fake.requests.size(), 0)
	assert_true(save.dirty)
	assert_eq(_local()["data"]["stars"]["bamboo_grove"], 1.0)


func test_a_network_error_keeps_the_change_dirty() -> void:
	await _signed_in()
	fake.fail(PUT, SAVE)
	await save.store()
	assert_true(save.dirty)
	assert_eq(save.last_error["error"], ApiTransport.NETWORK_ERROR)


func test_load_takes_the_server_save_when_nothing_is_pending() -> void:
	_me()
	fake.reply(GET, SAVE, 200, {"version": 4, "data": {"stars": {"river": 2}}, "updated_at": "…"})
	await save.load_save()
	assert_eq(save.version, 4)
	assert_eq(save.data["stars"]["river"], 2.0)
	assert_eq(_local()["version"], 4.0)


func test_load_merges_and_sends_a_change_made_offline() -> void:
	_write_local({"version": 2, "dirty": true, "data": {"stars": {"bamboo_grove": 3}}})
	_me()
	fake.reply(GET, SAVE, 200, {"version": 4, "data": {"stars": {"river": 2}}})
	fake.reply(PUT, SAVE, 200, {"version": 5})
	await save.load_save()
	assert_eq(fake.paths(), ["/me", SAVE, SAVE])
	assert_eq(fake.requests[2]["body"]["version"], 4.0)
	assert_eq(fake.requests[2]["body"]["data"]["stars"], {"bamboo_grove": 3.0, "river": 2.0})
	assert_eq(save.version, 5)
	assert_false(save.dirty)


func test_load_offline_reads_the_local_copy() -> void:
	api.token = ""
	_write_local({"version": 2, "dirty": false, "data": {"opened": ["river"]}})
	await save.load_save()
	assert_eq(save.data["opened"], ["river"])
	assert_eq(save.version, 2)
	assert_eq(fake.requests.size(), 0)


func test_the_save_remembers_its_server_and_account() -> void:
	await _signed_in()
	assert_eq(_local()["owner"], SaveScript.owner_of("http://test.local", "Aiko"))
	assert_ne(SaveScript.owner_of("http://test.local", "Aiko"), SaveScript.owner_of("http://other.local", "Aiko"))
	assert_ne(SaveScript.owner_of("http://test.local", "Aiko"), SaveScript.owner_of("http://test.local", "Ben"))


func test_another_accounts_save_is_not_merged_in() -> void:
	_write_local({"version": 9, "dirty": true, "owner": SaveScript.owner_of("http://test.local", "Ben"),
		"data": {"stars": {"bamboo_grove": 3}, "opened": ["pass"]}})
	_me("Aiko")
	fake.reply(GET, SAVE, 200, {"version": 4, "data": {"stars": {"river": 1}}})
	await save.load_save()
	assert_eq(fake.paths(), ["/me", SAVE], "nothing of Ben's is sent to Aiko's save")
	assert_eq(save.data, {"stars": {"river": 1.0}})
	assert_eq(save.version, 4)
	assert_false(save.dirty)
	assert_eq(_local()["owner"], SaveScript.owner_of("http://test.local", "Aiko"))


func test_the_same_save_on_another_server_is_not_merged_in() -> void:
	_write_local({"version": 9, "dirty": true, "owner": SaveScript.owner_of("http://other.local", "Aiko"),
		"data": {"stars": {"bamboo_grove": 3}}})
	_me("Aiko")
	fake.reply(GET, SAVE, 200, {"version": 0, "data": {}})
	await save.load_save()
	assert_eq(fake.paths(), ["/me", SAVE])
	assert_eq(save.data, {})


func test_a_save_from_before_any_account_is_taken_by_the_first() -> void:
	_write_local({"version": 0, "dirty": true, "data": {"stars": {"bamboo_grove": 2}}})
	_me("Aiko")
	fake.reply(GET, SAVE, 200, {"version": 1, "data": {}})
	fake.reply(PUT, SAVE, 200, {"version": 2})
	await save.load_save()
	assert_eq(fake.requests[2]["body"]["data"]["stars"], {"bamboo_grove": 2.0})
	assert_eq(_local()["owner"], SaveScript.owner_of("http://test.local", "Aiko"))


func test_store_learns_the_account_before_sending() -> void:
	_write_local({"version": 3, "dirty": false, "owner": SaveScript.owner_of("http://test.local", "Ben"),
		"data": {"stars": {"pass": 3}}})
	api.token = ""
	await save.load_save()
	api.token = "ktj_aiko"
	_me("Aiko")
	fake.reply(GET, SAVE, 200, {"version": 6, "data": {"opened": ["river"]}})
	save.record_stars("bamboo_grove", 1)
	await save.store()
	assert_eq(fake.paths(), ["/me", SAVE], "Ben's save never reaches Aiko's")
	assert_eq(save.data, {"opened": ["river"]})


func test_without_knowing_the_account_nothing_is_synced() -> void:
	_write_local({"version": 3, "dirty": true, "data": {"stars": {"pass": 3}}})
	fake.fail(GET, "/me")
	await save.load_save()
	assert_eq(fake.paths(), ["/me"])
	assert_eq(save.last_error["error"], ApiTransport.NETWORK_ERROR)
	assert_true(save.dirty)
	assert_eq(save.data["stars"]["pass"], 3.0)
