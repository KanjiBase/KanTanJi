extends GutTest

const ApiScript := preload("res://api/api.gd")
const FakeTransport := preload("res://tests/api/fake_transport.gd")
const ClientStrings := preload("res://tests/api/client_strings.gd")

var api: Node
var fake: FakeTransport


func before_each() -> void:
	fake = FakeTransport.new()
	api = autofree(ApiScript.new())
	api.transport = fake
	api.base_url = "http://test.local"
	api.token = "ktj_secret"


func test_request_builds_url_method_and_json_body() -> void:
	fake.reply(HTTPClient.METHOD_POST, "/sessions", 200, {"session_id": "s1"})
	var reply: Dictionary = await api.request(HTTPClient.METHOD_POST, "/sessions", {"size": 5})
	assert_eq(reply, {"session_id": "s1"})
	var sent: Dictionary = fake.requests[0]
	assert_eq(sent["url"], "http://test.local/api/ext/v1/sessions")
	assert_eq(sent["method"], HTTPClient.METHOD_POST)
	assert_eq(sent["body"], {"size": 5.0})
	assert_eq(fake.header(0, "Content-Type"), "application/json")
	assert_eq(fake.header(0, "Accept"), "application/json")


func test_a_request_without_body_sends_no_content_type() -> void:
	fake.reply(HTTPClient.METHOD_GET, "/me", 200, {"display_name": "Aiko"})
	await api.request(HTTPClient.METHOD_GET, "/me")
	assert_eq(fake.requests[0]["body"], null)
	assert_eq(fake.header(0, "Content-Type"), "")


func test_the_token_goes_in_a_bearer_header() -> void:
	fake.reply(HTTPClient.METHOD_GET, "/me", 200, {})
	await api.request(HTTPClient.METHOD_GET, "/me")
	assert_eq(fake.header(0, "Authorization"), "Bearer ktj_secret")


func test_no_token_no_authorization_header() -> void:
	api.token = ""
	fake.reply(HTTPClient.METHOD_POST, "/connect", 200, {})
	await api.request(HTTPClient.METHOD_POST, "/connect", {})
	assert_eq(fake.header(0, "Authorization"), "")


func test_without_a_server_nothing_is_sent() -> void:
	api.base_url = ""
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/me")
	assert_eq(reply["error"], ApiTransport.NETWORK_ERROR)
	assert_true(reply["detail"] is String)
	assert_eq(fake.requests.size(), 0)


func test_base_url_is_normalised() -> void:
	var cases := {
		"https://kantanji.example": "https://kantanji.example",
		"https://kantanji.example/": "https://kantanji.example",
		"https://kantanji.example/api/ext/v1/": "https://kantanji.example",
		"  kantanji.example  ": "https://kantanji.example",
		"localhost:8010": "http://localhost:8010",
		"127.0.0.1:8000/": "http://127.0.0.1:8000",
		"http://192.168.1.5:3000": "http://192.168.1.5:3000",
		"https://host/prefix/": "https://host/prefix",
		"": "",
	}
	for typed: String in cases:
		api.base_url = typed
		assert_eq(api.base_url, cases[typed], typed)


func test_plain_http_only_for_this_machine_and_the_local_network() -> void:
	var cases := {
		"localhost": "http://localhost",
		"localhost/kantanji": "http://localhost/kantanji",
		"127.0.0.1": "http://127.0.0.1",
		"192.168.1.20:8000": "http://192.168.1.20:8000",
		"10.0.0.7": "http://10.0.0.7",
		"172.16.4.2:3000": "http://172.16.4.2:3000",
		"172.31.255.255": "http://172.31.255.255",
		"localhost.example.com": "https://localhost.example.com",
		"127.0.0.1.example.com": "https://127.0.0.1.example.com",
		"localhostile.net": "https://localhostile.net",
		"172.32.0.1": "https://172.32.0.1",
		"172.15.0.1": "https://172.15.0.1",
		"192.169.1.1": "https://192.169.1.1",
		"11.0.0.1": "https://11.0.0.1",
		"192.168.1": "https://192.168.1",
		"192.168.1.300": "https://192.168.1.300",
		"10.0.0.7.nip.io": "https://10.0.0.7.nip.io",
	}
	for typed: String in cases:
		api.base_url = typed
		assert_eq(api.base_url, cases[typed], typed)


func test_error_statuses_become_error_dictionaries_with_the_detail() -> void:
	for status: int in [401, 403, 404, 409, 410, 413, 422, 429]:
		fake.reply(HTTPClient.METHOD_GET, "/wallet", status, {"detail": "Because %d." % status})
		var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/wallet")
		assert_eq(reply["error"], status, str(status))
		assert_eq(reply["detail"], "Because %d." % status, str(status))


func test_an_error_without_json_still_has_a_detail() -> void:
	var strings := ClientStrings.new()
	strings.add("en")
	fake.reply(HTTPClient.METHOD_GET, "/wallet", 502, "<html>Bad gateway</html>")
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/wallet")
	assert_eq(reply["error"], 502)
	assert_eq(reply["detail"], "The server answered with an error. (HTTP 502)")
	strings.remove()


func test_a_validation_error_list_is_turned_into_text() -> void:
	fake.reply(HTTPClient.METHOD_POST, "/sessions", 422, {"detail": [{"loc": ["body", "size"], "msg": "too big"}]})
	var reply: Dictionary = await api.request(HTTPClient.METHOD_POST, "/sessions", {})
	assert_eq(reply["error"], 422)
	assert_string_contains(reply["detail"], "too big")


func test_an_error_keeps_the_server_body() -> void:
	fake.reply(HTTPClient.METHOD_PUT, "/apps/yashiro/save", 409, {"detail": "Stale.", "version": 3})
	var reply: Dictionary = await api.request(HTTPClient.METHOD_PUT, "/apps/yashiro/save", {})
	assert_eq(reply["body"]["version"], 3.0)


func test_too_many_requests_carries_retry_after() -> void:
	fake.reply(HTTPClient.METHOD_GET, "/me", 429, {"detail": "Slow down."}, PackedStringArray(["Retry-After: 30"]))
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/me")
	assert_eq(reply["retry_after"], 30)


func test_no_reply_is_a_network_error() -> void:
	fake.fail(HTTPClient.METHOD_GET, "/me", "The server did not answer in time.")
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/me")
	assert_eq(reply, {"error": ApiTransport.NETWORK_ERROR, "detail": "The server did not answer in time."})


func test_a_request_that_never_left_says_so() -> void:
	fake.fail_unsent(HTTPClient.METHOD_GET, "/me")
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/me")
	assert_eq(reply["error"], ApiTransport.NETWORK_ERROR)
	assert_eq(reply["sent"], false)
	api.base_url = ""
	var unsent: Dictionary = await api.request(HTTPClient.METHOD_GET, "/me")
	assert_eq(unsent["sent"], false)


func test_a_json_array_comes_back_as_items() -> void:
	fake.reply(HTTPClient.METHOD_GET, "/decks", 200, [{"id": "genki-1", "title": "Genki 1"}])
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/decks")
	assert_eq(reply["items"][0]["id"], "genki-1")


func test_an_empty_success_is_an_empty_dictionary() -> void:
	fake.reply(HTTPClient.METHOD_POST, "/x", 204)
	var reply: Dictionary = await api.request(HTTPClient.METHOD_POST, "/x")
	assert_eq(reply, {})


func test_a_success_that_is_not_json_is_an_error() -> void:
	fake.reply(HTTPClient.METHOD_GET, "/me", 200, "<html>login page</html>")
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/me")
	assert_eq(reply["error"], 200)


func test_401_tells_the_game_it_is_signed_out() -> void:
	watch_signals(api)
	fake.reply(HTTPClient.METHOD_GET, "/me", 401, {"detail": "Bad token."})
	await api.request(HTTPClient.METHOD_GET, "/me")
	assert_signal_emitted(api, "unauthorized")


func test_request_at_goes_to_another_server_without_the_token() -> void:
	watch_signals(api)
	fake.reply(HTTPClient.METHOD_POST, "/connect", 401, {"detail": "No."})
	var reply: Dictionary = await api.request_at("192.168.1.20:8000", HTTPClient.METHOD_POST, "/connect", {})
	assert_eq(reply["error"], 401)
	assert_eq(fake.requests[0]["url"], "http://192.168.1.20:8000/api/ext/v1/connect")
	assert_eq(fake.header(0, "Authorization"), "")
	assert_signal_not_emitted(api, "unauthorized", "the token in use was not the one refused")
	assert_eq(api.base_url, "http://test.local")


func test_uuid_v4_has_the_version_and_variant_bits() -> void:
	var regex := RegEx.create_from_string("^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
	var seen := {}
	for i in 50:
		var id := Uuid.v4()
		assert_not_null(regex.search(id), id)
		seen[id] = true
	assert_eq(seen.size(), 50)
