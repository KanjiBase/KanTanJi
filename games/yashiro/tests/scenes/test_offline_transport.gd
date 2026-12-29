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


func test_the_sample_is_rich_enough_for_a_real_session() -> void:
	var words: Array[Dictionary] = offline.deal(1000)
	assert_gte(words.size(), 200, "at least 200 sample words")
	var kinds: Dictionary = {}
	var standings: Dictionary = {}
	var levels: Dictionary = {}
	for w: Dictionary in words:
		kinds[w["kind"]] = int(kinds.get(w["kind"], 0)) + 1
		standings[w["standing"]] = int(standings.get(w["standing"], 0)) + 1
		levels[int(w["level"])] = true
		for key: String in ["surface", "reading", "romaji", "en", "cs"]:
			assert_ne(str(w.get(key, "")), "", "%s has %s" % [w.get("surface", "?"), key])
	for kind: String in ["noun", "verb", "adjective"]:
		assert_gte(int(kinds.get(kind, 0)), 30, "plenty of %ss" % kind)
	for standing: String in ["new", "known", "faded", "often_missed"]:
		assert_gte(int(standings.get(standing, 0)), 5, "a few %s words" % standing)
	for level: int in [1, 2, 3, 4, 5]:
		assert_true(levels.has(level), "level %d" % level)


func test_every_sample_romaji_types_the_reading() -> void:
	for w: Dictionary in offline.deal(1000):
		assert_eq(Romaji.to_kana(str(w["romaji"]), true), str(w["reading"]), str(w["surface"]))


func test_a_session_mixes_standings_by_the_queue_rule_and_has_kanji_families() -> void:
	var items: Array[ItemInfo] = await session.start(30)
	assert_eq(items.size(), 30)
	var known: int = 0
	var fresh: int = 0
	var shared: int = 0
	for info: ItemInfo in items:
		known += 1 if info.standing == "known" else 0
		fresh += 1 if info.standing == "new" else 0
		for other: ItemInfo in items:
			if other != info and info.shares_family(other) != "":
				shared += 1
	assert_eq(known, 9, "30 % known")
	assert_eq(fresh, 3, "10 % new")
	assert_gt(shared, 0, "some words share a kanji, so the kanji link shows")


func test_a_question_carries_no_answer_key() -> void:
	var items: Array[ItemInfo] = await session.start(30)
	var w: Dictionary = offline.word(items[0].item)
	var q: Dictionary = await session.ask(items[0].item, "meaning", "choice")
	assert_eq((q["options"] as Array).size(), 4)
	assert_false(JSON.stringify(q).contains("correct"), "nothing says which option is right")
	assert_eq(str(q["prompt"]["surface"]), str(w["surface"]))
	var reading: Dictionary = await session.ask(items[0].item, "reading", "choice")
	assert_eq(str(reading["prompt"]["reading"]), "", "a reading question hides the reading")
	var recall: Dictionary = await session.ask(items[0].item, "recall", "choice")
	assert_eq(str(recall["prompt"]["surface"]), "", "a recall question shows only the meaning")
	assert_eq(str(recall["prompt"]["meaning"]), str(w["en"]))


func test_options_never_repeat_and_vary_between_questions() -> void:
	var hayai: Dictionary = {}
	for w: Dictionary in offline.deal(1000):
		if str(w["surface"]) == "速い":
			hayai = w
	assert_false(hayai.is_empty(), "the sample has 速い, read like 早い")
	for skill: String in ["meaning", "reading", "recall"]:
		var seen: Dictionary = {}
		for n: int in 8:
			var others: Array[Dictionary] = offline.distractors(hayai, 3, skill)
			var texts: Dictionary = {}
			for o: Dictionary in others:
				var text: String = str(o["reading"]) if skill == "reading" else (str(o["surface"]) if skill == "recall" else str(o["en"]))
				assert_false(texts.has(text), "%s options differ from each other" % skill)
				texts[text] = true
				seen[text] = true
				assert_eq(str(o["kind"]), "adjective", "a distractor of the same kind")
			if skill == "reading":
				assert_false(texts.has("はやい"), "no option reads like the answer")
		assert_gt(seen.size(), 5, "%s options change between questions" % skill)


func test_choices_are_graded_and_the_solution_comes_with_the_answer() -> void:
	var items: Array[ItemInfo] = await session.start(30)
	var w: Dictionary = offline.word(items[0].item)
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
	assert_eq(str(wrong_reply["solution"]["reading"]), str(w["reading"]))


func test_typed_readings_are_graded_in_either_kana_script() -> void:
	var items: Array[ItemInfo] = await session.start(30)
	var reading: String = str(offline.word(items[0].item)["reading"])
	var q: Dictionary = await session.ask(items[0].item, "reading", "typed")
	assert_eq(str(q["typed_input"]), "kana")
	assert_eq(int((await session.answer(str(q["question_id"]), "", reading))["credit"]), 1)
	var q2: Dictionary = await session.ask(items[0].item, "recall", "typed")
	assert_eq(int((await session.answer(str(q2["question_id"]), "", Romaji.to_katakana(reading)))["credit"]), 1, "katakana counts")
	var q3: Dictionary = await session.ask(items[0].item, "reading", "typed")
	assert_eq(int((await session.answer(str(q3["question_id"]), "", reading + "か"))["credit"]), 0)


func test_meanings_follow_the_language() -> void:
	offline.language = "cs"
	var items: Array[ItemInfo] = await session.start(30)
	var recall: Dictionary = await session.ask(items[0].item, "recall", "choice")
	assert_eq(str(recall["prompt"]["meaning"]), str(offline.word(items[0].item)["cs"]))


func test_the_fake_shop_sells_what_the_server_catalogue_sells() -> void:
	var path: String = ProjectSettings.globalize_path("res://").path_join("../../data/game-catalogs/yashiro.json")
	var server: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(path))
	var offline_items: Array = offline.catalogue()["items"]
	var ids: Dictionary = {}
	for e: Variant in offline_items:
		ids[str(e["id"])] = int(e["price"])
	assert_eq(ids.size(), (server["items"] as Array).size(), "the same number of items")
	for e: Variant in server["items"]:
		assert_true(ids.has(str(e["id"])), "%s is sold offline" % e["id"])
		assert_eq(int(ids.get(str(e["id"]), -1)), int(e["price"]), "%s costs the same" % e["id"])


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
	assert_false(OfflineMode.requested(PackedStringArray(["--offline"]), false, false), "the flag is ignored in a release build")
	assert_true(OfflineMode.requested(PackedStringArray(["--offline"]), true, false))
	assert_true(OfflineMode.requested(PackedStringArray(), true, true))
