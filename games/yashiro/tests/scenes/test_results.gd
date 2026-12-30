extends GutTest
## The results screen pays the run (Session.finish) before it lets the player leave: a run
## started meanwhile would race the finish of this one.

const RESULTS: PackedScene = preload("res://scenes/results/results.tscn")
const ResultsScript := preload("res://scenes/results/results.gd")
const ApiScript := preload("res://api/api.gd")
const FakeTransport := preload("res://tests/api/fake_transport.gd")

var _real_api: Node
var fake: FakeTransport


func before_all() -> void:
	GameSettings.load_translations()
	TranslationServer.set_locale("en")


func before_each() -> void:
	_real_api = Session.api
	fake = FakeTransport.new()
	var api: Node = autofree(ApiScript.new())
	api.transport = fake
	api.base_url = "http://test.local"
	api.token = "ktj_test"
	Session.api = api
	Session.session_id = "s1"


func after_each() -> void:
	Session.session_id = ""
	Session.api = _real_api


func _buttons(screen: Node) -> Array[Button]:
	var out: Array[Button] = []
	for c: Node in screen.get_children():
		if c is Button:
			out.append(c)
	return out


func test_again_and_maps_wait_for_the_finish_reply() -> void:
	fake.delay_frames = 4
	fake.reply(HTTPClient.METHOD_POST, "/sessions/s1/finish", 200, {"rewards": [{"currency": "bamboo", "amount": 12}]})
	var screen: Node = RESULTS.instantiate()
	add_child_autofree(screen)
	screen.call(&"show_summary", {"map_id": "bamboo_grove", "won": false, "right": 3, "wrong": 1, "missed": []})
	var buttons: Array[Button] = _buttons(screen)
	assert_eq(buttons.size(), 2, "Again and Maps")
	for b: Button in buttons:
		assert_true(b.disabled, b.text + " waits while the run is being paid")
	await wait_process_frames(8)
	for b: Button in buttons:
		assert_false(b.disabled, b.text + " once the reply is in")


func _fake_hint(item: String) -> Dictionary:
	await get_tree().process_frame
	if item == "word:gone":
		return {"error": 422}
	return {"surface": item, "reading": "よみ", "meaning": "meaning of " + item}


func test_the_new_words_met_are_listed_with_what_they_mean() -> void:
	var items: Array[ItemInfo] = []
	for entry: Array in [["word:1", "new"], ["word:2", "known"], ["word:3", "new"], ["word:gone", "new"]]:
		items.append(ItemInfo.from_session({"item": entry[0], "standing": entry[1], "traits": {"kind": "noun", "level": 1, "families": []}}))
	var met: Array = await ResultsScript.new_words(items, _fake_hint)
	assert_eq(met.size(), 2, "only the new words, and only those the server explains")
	assert_eq(str(met[0]["surface"]), "word:1")
	assert_eq(str(met[1]["meaning"]), "meaning of word:3")
