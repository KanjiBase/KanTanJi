extends GutTest
## The offline pretend server behaves like the ext API where the game relies on it: no answer
## key before answering, local grading, hints only for new words, finish paying once under the
## cap, and a shop with a balance. It runs under the real Api and Session.

const ApiScript := preload("res://api/api.gd")
const SessionScript := preload("res://api/session.gd")
const ShopScript := preload("res://api/shop.gd")

var offline: OfflineTransport
var api: Node
var session: Node


func before_each() -> void:
	offline = OfflineTransport.new(5)
	api = autofree(ApiScript.new())
	api.transport = offline
	api.base_url = OfflineMode.BASE_URL
	api.token = "offline"
	session = autofree(SessionScript.new())
	session.api = api


func _item(items: Array[ItemInfo], standing: String) -> ItemInfo:
	for info: ItemInfo in items:
		if info.standing == standing:
			return info
	return null


func test_a_session_has_words_with_traits_and_shared_kanji_families() -> void:
	var items: Array[ItemInfo] = await session.start(30)
	assert_eq(items.size(), 30)
	var densha: ItemInfo = items[0]
	var denwa: ItemInfo = items[1]
	assert_eq(densha.kind, "noun")
	assert_ne(densha.shares_family(denwa), "", "電車 and 電話 share 電")
	assert_eq(densha.shares_family(items[9]), "", "電車 and 山 share nothing")
	for standing: String in ["new", "known", "faded", "often_missed"]:
		assert_not_null(_item(items, standing), "the sample has %s words" % standing)


func test_a_question_carries_no_answer_key() -> void:
	var items: Array[ItemInfo] = await session.start(30)
	var q: Dictionary = await session.ask(items[0].item, "meaning", "choice")
	assert_eq((q["options"] as Array).size(), 4)
	assert_false(JSON.stringify(q).contains("correct"), "nothing says which option is right")
	assert_eq(str(q["prompt"]["surface"]), "電車")
	var reading: Dictionary = await session.ask(items[0].item, "reading", "choice")
	assert_eq(str(reading["prompt"]["reading"]), "", "a reading question hides the reading")
	var recall: Dictionary = await session.ask(items[0].item, "recall", "choice")
	assert_eq(str(recall["prompt"]["surface"]), "", "a recall question shows only the meaning")
	assert_eq(str(recall["prompt"]["meaning"]), "train")


func test_choices_are_graded_and_the_solution_comes_with_the_answer() -> void:
	var items: Array[ItemInfo] = await session.start(30)
	var q: Dictionary = await session.ask(items[0].item, "meaning", "choice")
	var key: String = str(offline.answer_for(str(q["question_id"]))["option_id"])
	var wrong: String = ""
	for o: Variant in q["options"]:
		if str(o["id"]) != key:
			wrong = str(o["id"])
	var right_reply: Dictionary = await session.answer(str(q["question_id"]), key)
	assert_eq(int(right_reply["credit"]), 1)
	assert_eq(str(right_reply["solution"]["correct_option_id"]), key)
	var again: Dictionary = await session.answer(str(q["question_id"]), wrong)
	assert_eq(int(again["credit"]), 1, "one answer per question: the first one stands")
	var q2: Dictionary = await session.ask(items[0].item, "meaning", "choice")
	var wrong_reply: Dictionary = await session.answer(str(q2["question_id"]), str(q2["options"][0]["id"]) if str(q2["options"][0]["id"]) != str(offline.answer_for(str(q2["question_id"]))["option_id"]) else str(q2["options"][1]["id"]))
	assert_eq(int(wrong_reply["credit"]), 0)
	assert_eq(str(wrong_reply["solution"]["reading"]), "でんしゃ")


func test_typed_readings_are_graded_in_either_kana_script() -> void:
	var items: Array[ItemInfo] = await session.start(30)
	var q: Dictionary = await session.ask(items[0].item, "reading", "typed")
	assert_eq(str(q["typed_input"]), "kana")
	assert_eq(int((await session.answer(str(q["question_id"]), "", "でんしゃ"))["credit"]), 1)
	var q2: Dictionary = await session.ask(items[0].item, "recall", "typed")
	assert_eq(int((await session.answer(str(q2["question_id"]), "", "デンシャ"))["credit"]), 1, "katakana counts")
	var q3: Dictionary = await session.ask(items[0].item, "reading", "typed")
	assert_eq(int((await session.answer(str(q3["question_id"]), "", "でんわ"))["credit"]), 0)


func test_meanings_follow_the_language() -> void:
	offline.language = "cs"
	var items: Array[ItemInfo] = await session.start(30)
	var recall: Dictionary = await session.ask(items[0].item, "recall", "choice")
	assert_eq(str(recall["prompt"]["meaning"]), "vlak")


func test_hints_only_for_new_words() -> void:
	var items: Array[ItemInfo] = await session.start(30)
	var fresh: ItemInfo = _item(items, "new")
	var hint: Dictionary = await session.hint(fresh.item)
	assert_false(hint.has("error"))
	assert_ne(str(hint.get("reading", "")), "")
	var known: Dictionary = await session.hint(_item(items, "known").item)
	assert_eq(int(known.get("error", 0)), 422)


func test_finish_pays_once_under_the_daily_cap() -> void:
	offline.daily_cap = 7
	var start_balance: int = offline.balance
	var items: Array[ItemInfo] = await session.start(30)
	for n: int in 2:
		var q: Dictionary = await session.ask(items[n].item, "meaning", "choice")
		await session.answer(str(q["question_id"]), str(offline.answer_for(str(q["question_id"]))["option_id"]))
	var reply: Dictionary = await session.finish()
	assert_eq(int(reply["rewards"][0]["amount"]), 7, "2 right answers earn 10, the cap allows 7")
	assert_true(bool(reply["capped"]))
	assert_eq(offline.balance, start_balance + 7)
	var again: Dictionary = offline.route(HTTPClient.METHOD_POST, PackedStringArray(["sessions", "offline-1", "finish"]), {})
	assert_eq(int((JSON.parse_string(again["body"]) as Dictionary)["rewards"][0]["amount"]), 7, "finishing again pays nothing more")
	assert_eq(offline.balance, start_balance + 7)


func test_the_shop_sells_against_the_fake_balance() -> void:
	var shop: Node = autofree(ShopScript.new())
	shop.api = api
	offline.balance = 450
	var cat: Dictionary = await shop.catalogue()
	assert_gt((cat["items"] as Array).size(), 3)
	var monk: Dictionary = await shop.buy("tower.monk")
	assert_eq(int(monk["owned"]), 1)
	assert_eq(int(monk["balances"][0]["amount"]), 50)
	assert_eq(shop.owns("tower.monk"), 1)
	var miko: Dictionary = await shop.buy("tower.miko")
	assert_eq(int(miko.get("error", 0)), 409, "not enough bamboo")
	var again: Dictionary = await shop.buy("tower.monk")
	assert_eq(int(again["spent"]), 0, "a permanent item is bought once")


func test_offline_mode_is_never_on_by_itself() -> void:
	assert_false(OfflineMode.requested(PackedStringArray(), false, true), "the dev setting is ignored in a release build")
	assert_false(OfflineMode.requested(PackedStringArray(), true, false))
	assert_true(OfflineMode.requested(PackedStringArray(["--offline"]), false, false))
	assert_true(OfflineMode.requested(PackedStringArray(), true, true))
