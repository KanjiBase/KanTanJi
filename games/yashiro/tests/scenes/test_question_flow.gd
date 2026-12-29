extends GutTest
## The question panel's state machine: one question at a time, the battle slowed while it is up,
## right and wrong shown for their time, failures closing it with no effect.

const REQ: Dictionary = {"action": &"break", "context": {"yokai_uid": 4}, "task": {"skill": "meaning", "form": "choice", "item": "word:1"}}


func _choice() -> Dictionary:
	return {"question_id": "q1", "item": "word:1", "skill": "meaning", "form": "choice", "prompt": {"surface": "山"},
		"options": [{"id": "a", "text": "hora"}, {"id": "b", "text": "řeka"}, {"id": "c", "text": "les"}, {"id": "d", "text": "moře"}]}


func _typed() -> Dictionary:
	return {"question_id": "q2", "item": "word:1", "skill": "reading", "form": "typed", "prompt": {"surface": "山"}, "options": []}


func _open(question: Dictionary) -> QuestionFlow:
	var f := QuestionFlow.new()
	assert_true(f.begin(REQ))
	f.loaded(question)
	return f


func test_only_one_question_is_open_at_a_time() -> void:
	var f := QuestionFlow.new()
	assert_true(f.begin(REQ))
	assert_false(f.begin(REQ), "a second tap while loading opens nothing")
	f.loaded(_choice())
	assert_false(f.begin(REQ), "nor while the question is shown")


func test_the_battle_runs_slower_while_the_panel_is_up() -> void:
	var f := QuestionFlow.new()
	assert_eq(f.time_scale(false), 1.0)
	f.begin(REQ)
	assert_eq(f.time_scale(false), 0.4, "loading already slows it")
	assert_eq(f.time_scale(true), 0.2, "Calm slows it more")
	f.loaded(_choice())
	assert_eq(f.time_scale(false), 0.4)


func test_a_right_choice_shows_briefly_then_closes() -> void:
	var f := _open(_choice())
	assert_eq(f.state, QuestionFlow.State.OPEN)
	assert_eq(f.choose(0), "a")
	assert_eq(f.state, QuestionFlow.State.CHECKING)
	assert_eq(f.choose(1), "", "no second answer while checking")
	f.graded({"credit": 1, "solution": {"correct_option_id": "a"}})
	assert_eq(f.state, QuestionFlow.State.RIGHT)
	assert_true(f.is_right())
	assert_false(f.tick(QuestionFlow.RIGHT_SECONDS - 0.05))
	assert_true(f.tick(0.1), "closes after the right flash")
	assert_eq(f.state, QuestionFlow.State.CLOSED)
	assert_eq(f.time_scale(false), 1.0)


func test_a_wrong_choice_shows_the_solution_for_a_while() -> void:
	var f := _open(_choice())
	f.choose(1)
	f.graded({"credit": 0, "solution": {"surface": "山", "reading": "やま", "meaning": "hora", "correct_option_id": "a"}})
	assert_eq(f.state, QuestionFlow.State.WRONG)
	assert_false(f.is_right())
	assert_eq(f.correct_option(), "a")
	assert_eq(str(f.solution()["reading"]), "やま")
	assert_false(f.tick(1.1), "the solution stays 1.2 s")
	assert_true(f.tick(0.15))


func test_half_credit_still_counts_as_right_for_the_game() -> void:
	var f := _open(_typed())
	f.submit("yamo")
	f.graded({"credit": 0.5, "solution": {"reading": "やま"}})
	assert_true(f.is_right())
	assert_false(f.is_perfect(), "the solution is still shown")


func test_typed_answers_turn_romaji_into_kana_and_need_something_typed() -> void:
	var f := _open(_typed())
	assert_eq(f.choose(0), "", "a typed question has no options to choose")
	assert_eq(f.submit("   "), "")
	assert_eq(f.state, QuestionFlow.State.OPEN)
	assert_eq(f.submit("yaman"), "やまん", "a final n becomes ん on submit")
	assert_eq(f.typed_text, "やまん")
	assert_eq(f.state, QuestionFlow.State.CHECKING)


func test_choice_keys_one_to_four_and_a_to_d() -> void:
	assert_eq(QuestionFlow.key_index(KEY_1), 0)
	assert_eq(QuestionFlow.key_index(KEY_4), 3)
	assert_eq(QuestionFlow.key_index(KEY_A), 0)
	assert_eq(QuestionFlow.key_index(KEY_D), 3)
	assert_eq(QuestionFlow.key_index(KEY_E), -1)
	assert_eq(QuestionFlow.key_index(KEY_5), -1)


func test_an_option_out_of_range_is_ignored() -> void:
	var q: Dictionary = _choice()
	q["options"] = [{"id": "a", "text": "hora"}, {"id": "b", "text": "les"}]
	var f := _open(q)
	assert_eq(f.choose(3), "", "a choice may come with fewer than 4 options")
	assert_eq(f.state, QuestionFlow.State.OPEN)


func test_a_failed_question_closes_with_no_effect() -> void:
	var f := QuestionFlow.new()
	f.begin(REQ)
	f.loaded({"error": 429, "detail": "slow down"})
	assert_eq(f.state, QuestionFlow.State.CLOSED)
	assert_eq(int(f.error["error"]), 429)
	assert_true(f.begin(REQ), "the next tap may ask again")


func test_a_failed_answer_closes_with_no_effect() -> void:
	var f := _open(_choice())
	f.choose(2)
	f.graded({"error": 0, "detail": "offline"})
	assert_eq(f.state, QuestionFlow.State.CLOSED)
	assert_false(f.is_right())


func test_cancel_only_before_answering() -> void:
	var f := _open(_choice())
	assert_true(f.cancel())
	assert_eq(f.state, QuestionFlow.State.CLOSED)
	f = _open(_choice())
	f.choose(0)
	assert_false(f.cancel(), "an answer on its way cannot be taken back")


func test_a_late_reply_after_cancel_is_ignored() -> void:
	var f := QuestionFlow.new()
	f.begin(REQ)
	f.cancel()
	f.loaded(_choice())
	assert_eq(f.state, QuestionFlow.State.CLOSED)
