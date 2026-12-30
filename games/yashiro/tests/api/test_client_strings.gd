extends GutTest

const ClientStrings := preload("res://tests/api/client_strings.gd")
const ApiScript := preload("res://api/api.gd")
const ConnectScript := preload("res://api/connect.gd")
const FakeTransport := preload("res://tests/api/fake_transport.gd")
const API_DIR := "res://api/"

var strings: ClientStrings


func before_each() -> void:
	strings = ClientStrings.new()
	strings.add("cs")


func after_each() -> void:
	strings.remove()


func _sources() -> Dictionary:
	var out := {}
	for name in DirAccess.get_files_at(API_DIR):
		if name.ends_with(".gd"):
			out[name] = FileAccess.get_file_as_string(API_DIR + name)
	return out


func test_every_string_has_english_and_czech_with_the_same_placeholders() -> void:
	var placeholder := RegEx.create_from_string("%[sd]")
	var table := ClientStrings.rows()
	assert_gt(table.size(), 0)
	for key: String in table:
		var row: Dictionary = table[key]
		assert_true(key.begins_with("CLIENT_"), key + " keeps clear of the battle's keys")
		assert_ne(str(row.get("en", "")), "", key)
		assert_ne(str(row.get("cs", "")), "", key)
		var en := placeholder.search_all(row["en"]).map(func(m: RegExMatch) -> String: return m.get_string())
		var cs := placeholder.search_all(row["cs"]).map(func(m: RegExMatch) -> String: return m.get_string())
		assert_eq(cs, en, key)


## Every request's error passes through these, so they must format even before the table is
## registered: a status or code is appended outside the translated text.
func test_error_texts_have_no_placeholders() -> void:
	var table := ClientStrings.rows()
	for key: String in table:
		if key != "CLIENT_CONNECT_INSTRUCTIONS":
			assert_false(str(table[key]["en"]).contains("%"), key)
			assert_false(str(table[key]["cs"]).contains("%"), key)


func test_every_key_the_client_uses_is_in_the_table() -> void:
	var used := RegEx.create_from_string("(?:tr|translate)\\(\"([A-Z0-9_]+)\"\\)")
	var table := ClientStrings.rows()
	var seen := 0
	var sources := _sources()
	for name: String in sources:
		for found in used.search_all(sources[name]):
			seen += 1
			assert_true(table.has(found.get_string(1)), "%s: %s" % [name, found.get_string(1)])
	assert_eq(seen, table.size(), "every key in the table is used once")


func test_no_detail_for_the_player_is_written_out_in_english() -> void:
	var literal := RegEx.create_from_string("\"detail\"[:,] \"[A-Za-z]")
	var sources := _sources()
	for name: String in sources:
		if name == "transport.gd":
			continue  # the base class's placeholder reply, never sent in the game
		assert_null(literal.search(sources[name]), name)


func test_the_connect_instructions_are_in_the_players_language() -> void:
	var conn: Node = autofree(ConnectScript.new())
	conn.user_code = "KQ7M-X4PD"
	assert_eq(conn.instructions(), "Otevřete v KanTanJi Nastavení → Aplikace a tokeny a zadejte kód KQ7M-X4PD")
	TranslationServer.set_locale("en")
	assert_eq(conn.instructions(), "Open KanTanJi Settings → Apps and tokens and enter the code KQ7M-X4PD")


func test_the_clients_own_errors_are_in_the_players_language() -> void:
	var api: Node = autofree(ApiScript.new())
	var fake := FakeTransport.new()
	api.transport = fake
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/me")
	assert_eq(reply["detail"], "Není vybrán žádný server.")
	api.base_url = "http://test.local"
	fake.reply(HTTPClient.METHOD_GET, "/wallet", 502, "<html>Bad gateway</html>")
	var bad: Dictionary = await api.request(HTTPClient.METHOD_GET, "/wallet")
	assert_eq(bad["detail"], "Server odpověděl chybou. (HTTP 502)")
	assert_eq(HttpTransport._describe(HTTPRequest.RESULT_TIMEOUT), "Server neodpověděl včas.")
