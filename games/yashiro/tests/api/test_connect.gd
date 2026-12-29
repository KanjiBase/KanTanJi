extends GutTest

const ApiScript := preload("res://api/api.gd")
const FakeTransport := preload("res://tests/api/fake_transport.gd")
const ClientStrings := preload("res://tests/api/client_strings.gd")
const POST := HTTPClient.METHOD_POST


## Records the waits instead of sleeping, so polling runs at once.
class QuickConnect extends "res://api/connect.gd":
	var slept: Array[float] = []
	## Runs once, during the next wait: what the player does while the game polls.
	var during_sleep: Callable

	func _sleep(seconds: float) -> void:
		slept.append(seconds)
		if during_sleep.is_valid():
			var act := during_sleep
			during_sleep = Callable()
			act.call()


var api: Node
var fake: FakeTransport
var conn: QuickConnect


func before_each() -> void:
	fake = FakeTransport.new()
	api = autofree(ApiScript.new())
	api.transport = fake
	conn = autofree(QuickConnect.new())
	conn.api = api
	conn.auth_path = "user://test_auth.cfg"
	conn.key_path = "user://test_install.key"


func after_each() -> void:
	for path in ["user://test_auth.cfg", "user://test_install.key"]:
		if FileAccess.file_exists(path):
			DirAccess.remove_absolute(path)


func _start(interval: int = 5, expires_in: int = 600) -> Dictionary:
	fake.reply(POST, "/connect", 200, {"device_code": "dev-1", "user_code": "KQ7M-X4PD", "expires_in": expires_in, "interval": interval})
	return await conn.start("localhost:8010", "Yashiro on Pixel 7")


func _poll(status: int, body: Variant = null) -> void:
	fake.reply(POST, "/connect/poll", status, body)


func test_start_asks_for_a_code_without_a_token() -> void:
	api.token = "ktj_old"
	var reply := await _start()
	assert_eq(reply, {"user_code": "KQ7M-X4PD", "expires_in": 600})
	var sent: Dictionary = fake.requests[0]
	assert_eq(sent["url"], "http://localhost:8010/api/ext/v1/connect")
	assert_eq(sent["body"], {"app": "yashiro", "name": "Yashiro on Pixel 7", "scopes": ["practice", "progress:read", "spend"]})
	assert_eq(fake.header(0, "Authorization"), "")


func test_the_device_name_is_cut_to_what_the_server_takes() -> void:
	fake.reply(POST, "/connect", 200, {"device_code": "d", "user_code": "C", "expires_in": 600, "interval": 5})
	await conn.start("localhost:8010", "x".repeat(80))
	assert_eq(String(fake.requests[0]["body"]["name"]).length(), 60)


func test_instructions_name_the_settings_page_and_the_code() -> void:
	var strings := ClientStrings.new()
	strings.add("en")
	await _start()
	assert_eq(conn.instructions(), "Open KanTanJi Settings → Apps and tokens and enter the code KQ7M-X4PD")
	strings.remove()


func test_start_passes_a_server_error_through() -> void:
	fake.reply(POST, "/connect", 429, {"detail": "Too many codes."})
	var reply: Dictionary = await conn.start("localhost:8010", "Yashiro")
	assert_eq(reply["error"], 429)


func test_polling_waits_the_interval_until_approved() -> void:
	watch_signals(conn)
	await _start(5)
	_poll(200, {"status": "pending"})
	_poll(200, {"status": "pending"})
	_poll(200, {"status": "approved", "token": "ktj_new", "app": "yashiro", "scopes": ["practice"]})
	var result: Dictionary = await conn.poll_until_done()
	assert_eq(result, {"status": "approved"})
	assert_eq(conn.slept, [5.0, 5.0, 5.0], "a wait before every poll")
	assert_eq(fake.paths(), ["/connect", "/connect/poll", "/connect/poll", "/connect/poll"])
	assert_eq(fake.requests[1]["body"], {"device_code": "dev-1"})
	assert_eq(api.token, "ktj_new")
	assert_true(conn.is_connected_to_server())
	assert_signal_emitted(conn, "connected")


func test_polling_too_fast_slows_down() -> void:
	await _start(5)
	_poll(429, {"detail": "Slow down."})
	_poll(200, {"status": "approved", "token": "ktj_new"})
	await conn.poll_until_done()
	assert_eq(conn.slept, [5.0, 10.0])


func test_polling_stops_on_410() -> void:
	await _start(5)
	_poll(410, {"detail": "This code has expired."})
	_poll(200, {"status": "approved", "token": "ktj_never"})
	var result: Dictionary = await conn.poll_until_done()
	assert_eq(result, {"status": "expired"})
	assert_eq(fake.paths().count("/connect/poll"), 1)
	assert_eq(api.token, "")
	var again: Dictionary = await conn.poll_until_done()
	assert_eq(again, {"status": "expired"}, "the code is gone")
	assert_eq(fake.paths().count("/connect/poll"), 1)


func test_a_410_names_why_the_code_is_gone() -> void:
	var cases := {"denied": "denied", "expired": "expired", "collected": "expired", "": "expired"}
	for reason: String in cases:
		await _start(5)
		_poll(410, {"detail": "Gone.", "reason": reason} if reason != "" else {"detail": "Gone."})
		var result: Dictionary = await conn.poll_until_done()
		assert_eq(result, {"status": cases[reason]}, reason)


func test_no_reply_keeps_polling() -> void:
	await _start(5)
	fake.fail(POST, "/connect/poll")
	_poll(200, {"status": "approved", "token": "ktj_new"})
	var result: Dictionary = await conn.poll_until_done()
	assert_eq(result, {"status": "approved"})


func test_polling_gives_up_when_the_code_expires() -> void:
	await _start(5, 10)
	_poll(200, {"status": "pending"})
	_poll(200, {"status": "pending"})
	_poll(200, {"status": "pending"})
	var result: Dictionary = await conn.poll_until_done()
	assert_eq(result, {"status": "expired"})
	assert_eq(fake.paths().count("/connect/poll"), 2)


func test_a_denied_reply_ends_polling() -> void:
	await _start(5)
	_poll(200, {"status": "denied"})
	var result: Dictionary = await conn.poll_until_done()
	assert_eq(result, {"status": "denied"})


func test_signing_out_while_polling_ends_the_loop_without_another_request() -> void:
	await _start(5)
	_poll(200, {"status": "approved", "token": "ktj_never"})
	conn.during_sleep = conn.sign_out
	var result: Dictionary = await conn.poll_until_done()
	assert_eq(result, {"status": "cancelled"})
	assert_eq(fake.paths().count("/connect/poll"), 0)
	assert_eq(api.token, "")


func test_cancelling_while_polling_ends_the_loop_without_another_request() -> void:
	await _start(5)
	conn.during_sleep = conn.cancel
	var result: Dictionary = await conn.poll_until_done()
	assert_eq(result, {"status": "cancelled"})
	assert_eq(fake.paths().count("/connect/poll"), 0)


func test_a_new_start_while_polling_does_not_poll_twice() -> void:
	await _start(5)
	fake.reply(POST, "/connect", 200, {"device_code": "dev-2", "user_code": "ABCD-EFGH", "expires_in": 600, "interval": 5})
	conn.during_sleep = func() -> void: conn.start("localhost:8010", "Yashiro")
	var first: Dictionary = await conn.poll_until_done()
	assert_eq(first, {"status": "cancelled"}, "the first loop leaves the new code alone")
	assert_eq(conn.user_code, "ABCD-EFGH")

	_poll(200, {"status": "approved", "token": "ktj_new"})
	var second: Dictionary = await conn.poll_until_done()
	assert_eq(second, {"status": "approved"})
	assert_eq(fake.paths().count("/connect/poll"), 1)
	assert_eq(fake.requests[2]["body"], {"device_code": "dev-2"})


func test_signing_out_while_a_poll_is_on_its_way_keeps_the_game_signed_out() -> void:
	await _start(5)
	fake.delay_frames = 2
	_poll(200, {"status": "approved", "token": "ktj_late"})
	var result: Array = [{}]
	var run := func() -> void: result[0] = await conn.poll_until_done()
	run.call()
	assert_eq(fake.paths().count("/connect/poll"), 1, "the poll is on its way")
	conn.sign_out()
	for i in 10:
		await get_tree().process_frame
	assert_eq(result[0], {"status": "cancelled"})
	assert_eq(api.token, "")
	assert_false(FileAccess.file_exists("user://test_auth.cfg"))


func test_another_error_ends_polling_with_it() -> void:
	await _start(5)
	_poll(404, {"detail": "Unknown code."})
	var result: Dictionary = await conn.poll_until_done()
	assert_eq(result["error"], 404)


func test_the_token_is_kept_encrypted_and_read_back() -> void:
	await _start(5)
	_poll(200, {"status": "approved", "token": "ktj_kept"})
	await conn.poll_until_done()
	assert_true(FileAccess.file_exists("user://test_auth.cfg"))
	var raw := FileAccess.get_file_as_bytes("user://test_auth.cfg").get_string_from_ascii()
	assert_false(raw.contains("ktj_kept"), "not readable as plain text")

	var other_api: Node = autofree(ApiScript.new())
	var later: QuickConnect = autofree(QuickConnect.new())
	later.api = other_api
	later.auth_path = conn.auth_path
	later.key_path = conn.key_path
	assert_true(later.load_stored())
	assert_eq(other_api.token, "ktj_kept")
	assert_eq(other_api.base_url, "http://localhost:8010")


func test_a_token_kept_under_another_install_key_is_not_read() -> void:
	await _start(5)
	_poll(200, {"status": "approved", "token": "ktj_kept"})
	await conn.poll_until_done()
	DirAccess.remove_absolute("user://test_install.key")
	var other_api: Node = autofree(ApiScript.new())
	var later: QuickConnect = autofree(QuickConnect.new())
	later.api = other_api
	later.auth_path = conn.auth_path
	later.key_path = conn.key_path
	assert_false(later.load_stored())
	assert_engine_error("md5")
	assert_eq(other_api.token, "")


func test_sign_out_forgets_the_token() -> void:
	await _start(5)
	_poll(200, {"status": "approved", "token": "ktj_kept"})
	await conn.poll_until_done()
	conn.sign_out()
	assert_eq(api.token, "")
	assert_false(conn.is_connected_to_server())
	assert_false(FileAccess.file_exists("user://test_auth.cfg"))


func _connected_to_localhost() -> void:
	await _start(5)
	_poll(200, {"status": "approved", "token": "ktj_old"})
	await conn.poll_until_done()


func _stored_token() -> String:
	var other_api: Node = autofree(ApiScript.new())
	var later: QuickConnect = autofree(QuickConnect.new())
	later.api = other_api
	later.auth_path = conn.auth_path
	later.key_path = conn.key_path
	later.load_stored()
	return "%s %s" % [other_api.base_url, other_api.token]


func test_starting_a_new_connection_keeps_the_working_one_until_approved() -> void:
	await _connected_to_localhost()
	fake.reply(POST, "/connect", 200, {"device_code": "dev-2", "user_code": "ABCD-EFGH", "expires_in": 600, "interval": 5})
	await conn.start("192.168.1.20:8000", "Yashiro")
	var sent: Dictionary = fake.requests[2]
	assert_eq(sent["url"], "http://192.168.1.20:8000/api/ext/v1/connect")
	assert_eq(fake.header(2, "Authorization"), "", "the old token is not sent to the new server")
	assert_eq(api.token, "ktj_old")
	assert_eq(api.base_url, "http://localhost:8010")
	assert_true(conn.is_connected_to_server())
	assert_eq(_stored_token(), "http://localhost:8010 ktj_old")

	_poll(200, {"status": "pending"})
	_poll(200, {"status": "approved", "token": "ktj_new"})
	await conn.poll_until_done()
	assert_eq(fake.requests[3]["url"], "http://192.168.1.20:8000/api/ext/v1/connect/poll")
	assert_eq(fake.header(3, "Authorization"), "")
	assert_eq(api.token, "ktj_new")
	assert_eq(api.base_url, "http://192.168.1.20:8000")
	assert_eq(_stored_token(), "http://192.168.1.20:8000 ktj_new")


func test_cancelling_a_new_connection_leaves_the_working_one() -> void:
	await _connected_to_localhost()
	fake.reply(POST, "/connect", 200, {"device_code": "dev-2", "user_code": "ABCD-EFGH", "expires_in": 600, "interval": 5})
	await conn.start("192.168.1.20:8000", "Yashiro")
	conn.cancel()
	assert_eq(conn.user_code, "")
	assert_eq(api.token, "ktj_old")
	assert_eq(api.base_url, "http://localhost:8010")
	assert_eq(_stored_token(), "http://localhost:8010 ktj_old")
	await conn.poll_until_done()
	assert_eq(fake.paths().count("/connect/poll"), 1, "nothing more is polled")
	assert_eq(api.token, "ktj_old")


func test_a_failed_new_connection_leaves_the_working_one() -> void:
	await _connected_to_localhost()
	fake.fail(POST, "/connect")
	var reply: Dictionary = await conn.start("192.168.1.20:8000", "Yashiro")
	assert_eq(reply["error"], ApiTransport.NETWORK_ERROR)
	assert_eq(api.token, "ktj_old")
	assert_eq(api.base_url, "http://localhost:8010")


func test_the_web_page_sign_in_is_used_with_the_page_origin() -> void:
	watch_signals(conn)
	var stored := JSON.stringify({"token": "jwt.abc", "user": {"username": "aiko"}})
	assert_true(conn.use_web_session(stored, "https://kantanji.example"))
	assert_eq(api.token, "jwt.abc")
	assert_eq(api.base_url, "https://kantanji.example")
	assert_signal_emitted(conn, "connected")


func test_no_web_sign_in_means_not_connected() -> void:
	for stored: String in ["", "not json", JSON.stringify({"user": {}}), JSON.stringify({"token": ""})]:
		assert_false(conn.use_web_session(stored, "https://kantanji.example"), stored)
	assert_eq(api.token, "")


func test_from_web_page_does_nothing_off_the_web() -> void:
	assert_false(conn.from_web_page())
