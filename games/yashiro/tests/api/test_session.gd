extends GutTest

const ApiScript := preload("res://api/api.gd")
const SessionScript := preload("res://api/session.gd")
const FakeTransport := preload("res://tests/api/fake_transport.gd")
const POST := HTTPClient.METHOD_POST
const QUESTIONS := "/sessions/s1/questions"

var api: Node
var fake: FakeTransport
var session: Node


func before_each() -> void:
	fake = FakeTransport.new()
	api = autofree(ApiScript.new())
	api.transport = fake
	api.base_url = "http://test.local"
	api.token = "ktj_secret"
	session = autofree(SessionScript.new())
	session.api = api


func _start() -> Array[ItemInfo]:
	fake.reply(POST, "/sessions", 200, {"session_id": "s1", "expires_at": "…", "items": [
		{"item": "word:densha", "standing": "faded", "traits": {"kind": "noun", "level": 3, "families": ["f3", "f9"]}},
		{"item": "word:taberu", "standing": "new", "traits": {"kind": "verb", "level": 1, "families": ["f1"]}},
	]})
	return await session.start(24)


func _question(qid: String, item: String = "word:densha") -> Dictionary:
	return {"question_id": qid, "item": item, "skill": "meaning", "form": "choice", "prompt": {}, "options": []}


func test_start_asks_for_yashiros_skills_forms_and_mix() -> void:
	await _start()
	assert_eq(fake.requests[0]["body"], {
		"size": 24.0, "skills": ["meaning", "reading", "recall"], "forms": ["choice", "typed"],
		"mix": "mixed", "app": "yashiro",
	})
	assert_eq(session.session_id, "s1")
	assert_false(fake.requests[0]["body"].has("deck_ids"), "the server picks the learner's own decks")


func test_start_may_name_the_decks() -> void:
	fake.reply(POST, "/sessions", 200, {"session_id": "s1", "items": []})
	await session.start(10, PackedStringArray(["genki-1", "genki-2"]))
	assert_eq(fake.requests[0]["body"]["deck_ids"], ["genki-1", "genki-2"])


func test_start_returns_typed_items_with_their_traits() -> void:
	var items := await _start()
	assert_eq(items.size(), 2)
	var first: ItemInfo = items[0]
	assert_eq(first.item, "word:densha")
	assert_eq(first.standing, "faded")
	assert_eq(first.kind, "noun")
	assert_eq(first.level, 3)
	assert_eq(first.families, PackedStringArray(["f3", "f9"]))
	assert_eq(items[1].kind, "verb")


func test_item_info_without_traits_is_an_other_word_of_level_one() -> void:
	var info := ItemInfo.from_session({"item": "word:x", "standing": "known"})
	assert_eq([info.item, info.standing, info.kind, info.level, info.families.size()], ["word:x", "known", "other", 1, 0])


func test_a_failed_start_returns_no_items_and_keeps_the_error() -> void:
	fake.reply(POST, "/sessions", 429, {"detail": "Too many sessions today."})
	var items: Array[ItemInfo] = await session.start()
	assert_eq(items.size(), 0)
	assert_eq(session.last_error["error"], 429)
	assert_eq(session.session_id, "")


func test_ask_requests_a_question_with_four_options() -> void:
	await _start()
	fake.reply(POST, QUESTIONS, 200, _question("q1"))
	var question: Dictionary = await session.ask("word:densha", "meaning", "choice")
	assert_eq(question["question_id"], "q1")
	assert_eq(fake.requests[1]["body"], {"item": "word:densha", "skill": "meaning", "form": "choice", "options": 4.0})


func test_a_prefetched_question_is_returned_without_asking_again() -> void:
	await _start()
	fake.reply(POST, QUESTIONS, 200, _question("q1"))
	await session.prefetch("word:densha", "meaning", "choice")
	assert_true(session.is_prefetched("word:densha", "meaning", "choice"))
	var question: Dictionary = await session.ask("word:densha", "meaning", "choice")
	assert_eq(question["question_id"], "q1")
	assert_eq(fake.paths().count(QUESTIONS), 1)
	assert_false(session.is_prefetched("word:densha", "meaning", "choice"), "used once")


func test_the_cache_is_per_item_skill_and_form() -> void:
	await _start()
	fake.reply(POST, QUESTIONS, 200, _question("q1"))
	fake.reply(POST, QUESTIONS, 200, _question("q2"))
	await session.prefetch("word:densha", "meaning", "choice")
	var other: Dictionary = await session.ask("word:densha", "reading", "choice")
	assert_eq(other["question_id"], "q2")
	assert_true(session.is_prefetched("word:densha", "meaning", "choice"))


func test_prefetching_the_same_question_twice_asks_once() -> void:
	await _start()
	fake.reply(POST, QUESTIONS, 200, _question("q1"))
	await session.prefetch("word:densha", "meaning", "choice")
	await session.prefetch("word:densha", "meaning", "choice")
	assert_eq(fake.paths().count(QUESTIONS), 1)
	assert_eq(fake.unexpected, [])


func test_ask_waits_for_a_prefetch_still_on_its_way() -> void:
	await _start()
	fake.delay_frames = 3
	fake.reply(POST, QUESTIONS, 200, _question("q1"))
	session.prefetch("word:densha", "meaning", "choice")
	var question: Dictionary = await session.ask("word:densha", "meaning", "choice")
	assert_eq(question["question_id"], "q1")
	assert_eq(fake.paths().count(QUESTIONS), 1)


func test_prefetch_respects_the_six_questions_per_item() -> void:
	await _start()
	for i in 6:
		fake.reply(POST, QUESTIONS, 200, _question("q%d" % i))
		await session.ask("word:densha", "meaning", "choice")
	assert_eq(session.questions_left("word:densha"), 0)
	await session.prefetch("word:densha", "reading", "choice")
	assert_eq(fake.paths().count(QUESTIONS), 6)
	assert_eq(session.asked_counts(), {"word:densha": 6})


func test_prefetches_count_towards_the_cap() -> void:
	await _start()
	fake.reply(POST, QUESTIONS, 200, _question("q1"))
	await session.prefetch("word:densha", "meaning", "choice")
	assert_eq(session.questions_left("word:densha"), 5)
	await session.ask("word:densha", "meaning", "choice")
	assert_eq(session.questions_left("word:densha"), 5, "the prefetched one is not counted again")


func test_a_failed_prefetch_is_not_cached() -> void:
	await _start()
	fake.reply(POST, QUESTIONS, 422, {"detail": "Not in the session."})
	fake.reply(POST, QUESTIONS, 200, _question("q2"))
	await session.prefetch("word:densha", "meaning", "choice")
	assert_false(session.is_prefetched("word:densha", "meaning", "choice"))
	var question: Dictionary = await session.ask("word:densha", "meaning", "choice")
	assert_eq(question["question_id"], "q2")


func test_a_question_refused_as_too_many_requests_gives_its_count_back() -> void:
	await _start()
	fake.reply(POST, QUESTIONS, 429, {"detail": "Slow down."})
	var reply: Dictionary = await session.ask("word:densha", "meaning", "choice")
	assert_eq(reply["error"], 429)
	assert_eq(session.questions_left("word:densha"), 6)


func test_a_question_that_never_left_gives_its_count_back() -> void:
	await _start()
	fake.fail_unsent(POST, QUESTIONS)
	await session.prefetch("word:densha", "meaning", "choice")
	assert_eq(session.questions_left("word:densha"), 6)


func test_a_question_lost_after_sending_keeps_its_count() -> void:
	await _start()
	fake.fail(POST, QUESTIONS, "The server did not answer in time.")
	await session.ask("word:densha", "meaning", "choice")
	assert_eq(session.questions_left("word:densha"), 5, "the server may have issued it")


func test_a_count_given_back_after_a_new_session_does_not_touch_the_new_one() -> void:
	await _start()
	fake.delay_frames = 2
	fake.reply(POST, QUESTIONS, 429, {"detail": "Slow down."})
	session.prefetch("word:densha", "meaning", "choice")
	await _start()
	await wait_frames(4)
	assert_eq(session.questions_left("word:densha"), 6)


func test_a_new_session_drops_the_old_cache() -> void:
	await _start()
	fake.reply(POST, QUESTIONS, 200, _question("q1"))
	await session.prefetch("word:densha", "meaning", "choice")
	await _start()
	assert_false(session.is_prefetched("word:densha", "meaning", "choice"))
	assert_eq(session.questions_left("word:densha"), 6)


func test_answer_sends_the_option_or_the_text() -> void:
	await _start()
	fake.reply(POST, "/sessions/s1/answers", 200, {"question_id": "q1", "credit": 1})
	fake.reply(POST, "/sessions/s1/answers", 200, {"question_id": "q2", "credit": 0})
	var right: Dictionary = await session.answer("q1", "o3")
	await session.answer("q2", "", "でんしゃ")
	assert_eq(right["credit"], 1.0)
	assert_eq(fake.requests[1]["body"], {"question_id": "q1", "option_id": "o3"})
	assert_eq(fake.requests[2]["body"], {"question_id": "q2", "text": "でんしゃ"})


func test_hint_asks_about_the_item() -> void:
	await _start()
	fake.reply(POST, "/sessions/s1/hints", 200, {"item": "word:taberu", "surface": "食べる"})
	var hint: Dictionary = await session.hint("word:taberu")
	assert_eq(hint["surface"], "食べる")
	assert_eq(fake.requests[1]["body"], {"item": "word:taberu"})


func test_without_a_session_nothing_is_sent() -> void:
	var reply: Dictionary = await session.ask("word:densha", "meaning", "choice")
	assert_eq(reply["error"], 404)
	assert_eq(fake.requests.size(), 0)


func test_finish_ends_the_session() -> void:
	await _start()
	fake.reply(POST, "/sessions/s1/finish", 200, {"rewards": [{"currency": "bamboo", "amount": 35}], "capped": false})
	var result: Dictionary = await session.finish()
	assert_eq(result["rewards"][0]["amount"], 35.0)
	assert_eq(fake.requests[1]["body"], null)
	assert_eq(session.session_id, "")


func test_finish_without_a_reply_can_be_tried_again() -> void:
	await _start()
	fake.fail(POST, "/sessions/s1/finish")
	fake.reply(POST, "/sessions/s1/finish", 200, {"rewards": []})
	var first: Dictionary = await session.finish()
	assert_eq(first["error"], ApiTransport.NETWORK_ERROR)
	assert_eq(session.session_id, "s1")
	var second: Dictionary = await session.finish()
	assert_false(second.has("error"))


func test_an_expired_session_is_over() -> void:
	await _start()
	fake.reply(POST, "/sessions/s1/finish", 410, {"detail": "Expired."})
	await session.finish()
	assert_eq(session.session_id, "")


func test_a_finish_reply_for_a_session_already_replaced_leaves_the_new_one_alone() -> void:
	await _start()
	fake.delay_frames = 4
	fake.reply(POST, "/sessions/s1/finish", 200, {"rewards": []})
	var replies: Array = []
	var finishing := func() -> void: replies.append(await session.finish())
	finishing.call()
	fake.delay_frames = 0
	fake.reply(POST, "/sessions", 200, {"session_id": "s2", "items": [{"item": "word:yama", "standing": "known"}]})
	await session.start(24)
	assert_eq(session.session_id, "s2")
	await wait_frames(6)
	assert_eq(replies.size(), 1, "the old finish did come back")
	assert_eq(session.session_id, "s2", "and did not end the new session")
	assert_eq(session.items.size(), 1)


func test_every_question_sent_is_announced_once() -> void:
	await _start()
	var announced: Array[String] = []
	session.question_requested.connect(func(item: String) -> void: announced.append(item))
	fake.reply(POST, QUESTIONS, 200, _question("q1"))
	fake.reply(POST, QUESTIONS, 200, _question("q2", "word:taberu"))
	await session.prefetch("word:densha", "meaning", "choice")
	await session.ask("word:densha", "meaning", "choice")
	await session.ask("word:taberu", "meaning", "choice")
	assert_eq(announced, ["word:densha", "word:taberu"] as Array[String], "the prefetched question is not announced again")


func test_a_question_the_server_never_issued_is_given_back_to_the_listener() -> void:
	await _start()
	var counted: Dictionary = {}
	session.question_requested.connect(func(item: String) -> void: counted[item] = int(counted.get(item, 0)) + 1)
	session.question_returned.connect(func(item: String) -> void: counted[item] = int(counted.get(item, 0)) - 1)
	fake.reply(POST, QUESTIONS, 429, {"detail": "Too many requests."})
	await session.ask("word:densha", "meaning", "choice")
	assert_eq(int(counted.get("word:densha", 0)), 0, "the 429 issued nothing, so the listener's count is back to 0")
	fake.reply(POST, QUESTIONS, 200, _question("q1"))
	await session.ask("word:densha", "meaning", "choice")
	assert_eq(int(counted.get("word:densha", 0)), 1)
