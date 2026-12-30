extends GutTest
## The panel drives QuestionFlow from taps and keys and reports the answer with where it came
## from (the answer flies from that button).

const REQ: Dictionary = {"action": &"break", "context": {"yokai_uid": 4}, "task": {"skill": "meaning", "form": "choice", "item": "word:1"}}


class FakeSession extends Node:
	var question: Dictionary = {}
	var grade: Dictionary = {}
	var sent: Array = []

	func ask(_item: String, _skill: String, _form: String) -> Dictionary:
		return question

	func answer(question_id: String, option_id: String = "", text: String = "") -> Dictionary:
		sent.append([question_id, option_id, text])
		return grade


var panel: QuestionPanel
var fake: FakeSession
var answers: Array = []


func before_each() -> void:
	answers = []
	fake = FakeSession.new()
	add_child_autofree(fake)
	panel = QuestionPanel.new()
	panel.session = fake
	add_child_autofree(panel)
	panel.answered.connect(func(req: Dictionary, right: bool, from: Vector2, text: String, solution: Dictionary) -> void:
		# Where each button is at the moment of the answer: the sheet may still be sliding.
		var centres: Array[Vector2] = []
		for b: Button in panel.option_buttons():
			centres.append(b.get_global_rect().get_center())
		answers.append({"req": req, "right": right, "from": from, "text": text, "solution": solution, "centres": centres}))


func _choice() -> Dictionary:
	return {"question_id": "q1", "item": "word:1", "skill": "meaning", "form": "choice", "prompt": {"surface": "山", "reading": "やま"},
		"options": [{"id": "a", "text": "hora"}, {"id": "b", "text": "řeka"}, {"id": "c", "text": "les"}, {"id": "d", "text": "moře"}]}


func _key(code: Key) -> void:
	var e := InputEventKey.new()
	e.keycode = code
	e.pressed = true
	panel._unhandled_key_input(e)


func test_key_c_answers_the_third_option() -> void:
	fake.question = _choice()
	fake.grade = {"credit": 1, "solution": {"surface": "山", "reading": "やま", "meaning": "hora", "correct_option_id": "c"}}
	assert_true(panel.open(REQ))
	await wait_process_frames(1)
	assert_eq(panel.flow.state, QuestionFlow.State.OPEN)
	_key(KEY_C)
	await wait_process_frames(1)
	assert_eq(fake.sent, [["q1", "c", ""]])
	assert_eq(answers.size(), 1)
	assert_true(answers[0]["right"])
	assert_eq(answers[0]["text"], "les", "the chosen answer is what flies")
	assert_eq(answers[0]["from"], answers[0]["centres"][2], "from the button that was pressed")


func test_number_keys_do_nothing_in_a_typed_question() -> void:
	fake.question = {"question_id": "q2", "item": "word:1", "skill": "reading", "form": "typed", "prompt": {"surface": "山"}, "options": []}
	fake.grade = {"credit": 1, "solution": {"reading": "やま"}}
	panel.open(REQ)
	await wait_process_frames(1)
	_key(KEY_1)
	assert_eq(fake.sent, [])
	panel.type_text("ya")
	panel.type_text("ma")
	panel.submit_typed()
	await wait_process_frames(1)
	assert_eq(fake.sent, [["q2", "", "やま"]], "romaji typed becomes kana")
	assert_true(answers[0]["right"])


func test_the_panel_closes_after_a_wrong_answer_and_its_solution() -> void:
	fake.question = _choice()
	fake.grade = {"credit": 0, "solution": {"surface": "山", "reading": "やま", "meaning": "hora", "correct_option_id": "a"}}
	var closed: Array = []
	panel.closed.connect(func(req: Dictionary) -> void: closed.append(req))
	panel.open(REQ)
	await wait_process_frames(1)
	panel.choose(1)
	await wait_process_frames(1)
	assert_false(answers[0]["right"])
	assert_eq(str(answers[0]["solution"]["meaning"]), "hora")
	panel._process(QuestionFlow.WRONG_SECONDS + 0.01)
	assert_eq(closed.size(), 1)
	assert_false(panel.is_busy())


func test_a_failed_question_reports_and_closes() -> void:
	fake.question = {"error": 0, "detail": "offline"}
	var failures: Array = []
	panel.failed.connect(func(_req: Dictionary, error: Dictionary) -> void: failures.append(error))
	panel.open(REQ)
	await wait_process_frames(1)
	assert_eq(failures.size(), 1)
	assert_false(panel.is_busy())


func _in_sheet(c: Control) -> Rect2:
	return Rect2(c.get_global_rect().position - panel._sheet.global_position, c.get_global_rect().size)


func test_the_sheet_lays_out_from_the_viewport_at_any_width_and_4_3() -> void:
	for screen: Vector2 in [Vector2(1920, 1080), Vector2(2400, 1080), Vector2(1920, 1440)]:
		panel.layout(screen)
		var sheet: Rect2 = panel.sheet_rect()
		assert_eq(sheet.size, Vector2(screen.x, roundf(screen.y * QuestionPanel.HEIGHT_FRACTION)), str(screen))
		assert_eq(sheet.end.y, screen.y, "at the bottom of %s" % screen)
		var inside := Rect2(Vector2.ZERO, sheet.size)
		var rects: Array[Rect2] = []
		for b: Button in panel.option_buttons():
			var r: Rect2 = _in_sheet(b)
			assert_true(inside.encloses(r), "answer %s inside the sheet at %s" % [r, screen])
			assert_gt(r.size.x, 300.0, "a wide tap target at %s" % screen)
			assert_gt(r.size.y, 90.0, "a tall tap target at %s" % screen)
			for other: Rect2 in rects:
				assert_false(r.intersects(other), "answers do not overlap at %s" % screen)
			rects.append(r)
		assert_false(_in_sheet(panel._left).intersects(rects[0]), "the prompt column keeps clear of the answers at %s" % screen)
		assert_true(Rect2(Vector2(0, -60), sheet.size + Vector2(0, 60)).encloses(_in_sheet(panel._close)), "× on screen at %s" % screen)
