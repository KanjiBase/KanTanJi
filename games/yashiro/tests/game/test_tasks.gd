extends GutTest
## Tasks.for_action follows DESIGN.md "Actions and their tasks".

const F := preload("res://tests/sim/fixture.gd")


## Two waves of the six fixture words, so most words have questions to spare. (Eight waves of six
## words need more breaks than the server's budget allows; see the budget tests below.)
func _run(loadout: Loadout = null) -> Run:
	return F.run(loadout, F.straight_map(2))


func _wave_run(loadout: Loadout = null) -> Run:
	var r: Run = _run(loadout)
	F.empty_wave(r)
	return r


func _task(q: Dictionary) -> String:
	return "%s/%s" % [q.get("skill", ""), q.get("form", "")]


func test_breaking_asks_the_meaning_of_that_yokais_word() -> void:
	var r: Run = _wave_run()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	var q: Dictionary = Tasks.for_action(&"break", r, {"yokai_uid": y.uid}, {})
	assert_eq(q, {"skill": "meaning", "form": "choice", "item": "word:yama"})


func test_nothing_to_break_asks_nothing() -> void:
	var r: Run = _wave_run()
	var wisp: Yokai = F.place(r, "word:taberu", &"hitodama", 0, 100.0)
	assert_eq(Tasks.for_action(&"break", r, {"yokai_uid": wisp.uid}, {}), {})
	assert_eq(Tasks.for_action(&"break", r, {"yokai_uid": 999}, {}), {})


func test_a_boss_shield_asks_reading_then_meaning() -> void:
	var r: Run = _wave_run()
	var oni: Yokai = F.place(r, "word:hashiru", &"oni", 2, 100.0)
	assert_eq(_task(Tasks.for_action(&"boss", r, {"yokai_uid": oni.uid}, {})), "reading/choice")
	assert_eq(_task(Tasks.for_action(&"break", r, {"yokai_uid": oni.uid}, {})), "reading/choice", "tapping a boss asks its stage")
	r.break_shield(oni.uid)
	var q: Dictionary = Tasks.for_action(&"boss", r, {"yokai_uid": oni.uid}, {})
	assert_eq(_task(q), "meaning/choice")
	assert_eq(str(q["item"]), "word:hashiru")


func test_building_asks_recall_of_a_word_from_the_next_wave() -> void:
	var r: Run = _run()
	var q: Dictionary = Tasks.for_action(&"build", r, {"pad_id": "p1", "tower_id": "archer"}, {})
	assert_eq(_task(q), "recall/choice")
	assert_true(r.planned_words(1).has(str(q["item"])), "while preparing wave 1 it scouts wave 1")
	F.empty_wave(r)
	q = Tasks.for_action(&"build", r, {"pad_id": "p1", "tower_id": "archer"}, {})
	assert_true(r.planned_words(2).has(str(q["item"])), "during wave 1 it scouts wave 2")


func test_scouting_spreads_over_the_words_asked_least() -> void:
	var r: Run = _run()
	var planned: PackedStringArray = r.planned_words(1)
	var asked: Dictionary = {planned[0]: 2}
	var q: Dictionary = Tasks.for_action(&"build", r, {}, asked)
	assert_ne(str(q["item"]), planned[0])


func test_when_the_next_wave_is_used_up_the_weakest_word_is_asked() -> void:
	var r: Run = _run()
	var asked: Dictionary = {}
	for item: String in r.scouting_words():
		asked[item] = Tasks.MAX_PER_ITEM
	var q: Dictionary = Tasks.for_action(&"build", r, {}, asked)
	assert_false(q.is_empty())
	assert_false(r.scouting_words().has(str(q["item"])))


func test_no_item_is_asked_more_than_6_times() -> void:
	var r: Run = _wave_run()
	var asked: Dictionary = {}
	for info: ItemInfo in r.items():
		asked[info.item] = Tasks.MAX_PER_ITEM
	assert_eq(Tasks.for_action(&"build", r, {}, asked), {})
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	assert_eq(Tasks.for_action(&"break", r, {"yokai_uid": y.uid}, asked), {})


func test_upgrading_to_tier_2_asks_a_reading_choice_of_a_next_wave_word() -> void:
	var r: Run = _run()
	var t: Tower = F.tower(r, "p1", "archer")
	var q: Dictionary = Tasks.for_action(&"upgrade", r, {"tower_uid": t.uid}, {})
	assert_eq(_task(q), "reading/choice")
	assert_true(r.scouting_words().has(str(q["item"])))


func test_upgrading_to_tier_3_asks_the_weakest_word_typed() -> void:
	var r: Run = _wave_run()
	var t: Tower = F.tower(r, "p1", "archer", 2)
	# Asked more often than the others, and still the one asked: tier 3 goes by weakness, not by
	# spreading questions.
	var asked: Dictionary = {"word:hashiru": 2}
	var q: Dictionary = Tasks.for_action(&"upgrade", r, {"tower_uid": t.uid}, asked)
	assert_eq(_task(q), "reading/typed")
	assert_eq(str(q["item"]), "word:hashiru", "often missed is the weakest")
	r.mark_missed("word:yama")
	assert_eq(str(Tasks.for_action(&"upgrade", r, {"tower_uid": t.uid}, asked)["item"]), "word:yama", "missed this run comes first")
	asked["word:yama"] = Tasks.MAX_PER_ITEM - Tasks.reserve(r, "word:yama")
	assert_eq(str(Tasks.for_action(&"upgrade", r, {"tower_uid": t.uid}, asked)["item"]), "word:hashiru",
		"a word with nothing to spare is passed over for the next weakest")


func test_a_maxed_tower_asks_nothing() -> void:
	var r: Run = _run()
	var t: Tower = F.tower(r, "p1", "archer", 3, "a")
	assert_eq(Tasks.for_action(&"upgrade", r, {"tower_uid": t.uid}, {}), {})


func test_casting_asks_the_towers_own_task_about_the_leading_yokai() -> void:
	var r: Run = _wave_run(Loadout.full())
	F.place(r, "word:yama", &"kappa", 2, 100.0)
	F.place(r, "word:denwa", &"kappa", 2, 800.0)
	var expected: Dictionary = {"archer": "reading/choice", "onmyoji": "meaning/choice", "monk": "recall/typed", "miko": "recall/choice"}
	var pads: Array[String] = ["p1", "p2", "p3", "p4"]
	var i: int = 0
	for tower_id: String in expected:
		var t: Tower = F.tower(r, pads[i], tower_id)
		i += 1
		var q: Dictionary = Tasks.for_action(&"cast", r, {"tower_uid": t.uid}, {})
		assert_eq(_task(q), expected[tower_id], tower_id)
		assert_eq(str(q["item"]), "word:denwa", "the leading yokai's word")


func test_casting_skips_illusions_without_a_word() -> void:
	var r: Run = _wave_run()
	var t: Tower = F.tower(r, "far", "archer")
	F.place(r, "word:yama", &"kitsune", 1, 100.0)
	F.place(r, "", &"kitsune", 0, 900.0).illusion = true
	assert_eq(str(Tasks.for_action(&"cast", r, {"tower_uid": t.uid}, {})["item"]), "word:yama")


func _own_charge(tower_id: String) -> float:
	return float(Rules.current.tower(tower_id)["ability"]["charge_per_answer"])


func test_a_right_answer_charges_its_tasks_tower_and_every_tower_a_little() -> void:
	var general: float = Rules.current.num("answer_charge")
	var owners: Dictionary = {"reading/choice": "archer", "meaning/choice": "onmyoji", "recall/typed": "monk", "recall/choice": "miko"}
	for task: String in owners:
		var q: Dictionary = {"skill": task.get_slice("/", 0), "form": task.get_slice("/", 1), "item": "word:yama"}
		var charges: Dictionary = Tasks.charges(q)
		assert_eq(charges.size(), Rules.current.towers.size(), task)
		for tower_id: String in Rules.current.towers:
			var want: float = general + (_own_charge(tower_id) if tower_id == owners[task] else 0.0)
			assert_almost_eq(float(charges[tower_id]), want, 0.0001, "%s → %s" % [task, tower_id])
	var typed: Dictionary = Tasks.charges({"skill": "reading", "form": "typed", "item": "word:yama"})
	for tower_id: String in typed:
		assert_almost_eq(float(typed[tower_id]), general, 0.0001, "no tower casts with a typed reading")


func test_applying_the_charges_is_all_a_right_answer_adds() -> void:
	var r: Run = _wave_run()
	var archer: Tower = F.tower(r, "p1", "archer")
	var onmyoji: Tower = F.tower(r, "p2", "onmyoji")
	r.answered(true)
	assert_eq(archer.charge, 0.0, "the combo alone charges nothing")
	var charges: Dictionary = Tasks.charges({"skill": "reading", "form": "choice", "item": "word:yama"})
	for tower_id: String in charges:
		r.charge(tower_id, float(charges[tower_id]))
	var general: float = Rules.current.num("answer_charge")
	assert_almost_eq(archer.charge, general + _own_charge("archer"), 0.0001)
	assert_almost_eq(onmyoji.charge, general, 0.0001)


func test_the_reserve_counts_every_layer_still_to_break_plus_one() -> void:
	var r: Run = _wave_run()
	assert_eq(Tasks.reserve(r, "word:taberu"), 0, "a known word comes as unshielded wisps")
	var before: int = r.layers_ahead("word:yama")
	F.place(r, "word:yama", &"kappa", 2, 100.0)
	assert_eq(r.layers_ahead("word:yama"), before + 2, "the layers on the board count")
	assert_eq(Tasks.reserve(r, "word:yama"), before + 2 + 1, "and one more for a likely miss")


func test_scouting_never_takes_the_questions_a_shield_needs() -> void:
	var r: Run = _wave_run()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	var asked: Dictionary = {}
	for info: ItemInfo in r.items():
		asked[info.item] = Tasks.MAX_PER_ITEM
	asked["word:yama"] = Tasks.MAX_PER_ITEM - Tasks.reserve(r, "word:yama")
	assert_gt(Tasks.MAX_PER_ITEM - int(asked["word:yama"]), 0, "yama can still be asked")
	assert_eq(Tasks.for_action(&"build", r, {}, asked), {}, "but only to break its shields")
	assert_eq(Tasks.for_action(&"cast", r, {"tower_uid": F.tower(r, "p1", "archer").uid}, asked), {})
	assert_eq(str(Tasks.for_action(&"break", r, {"yokai_uid": y.uid}, asked)["item"]), "word:yama")
	asked["word:yama"] = int(asked["word:yama"]) - 1
	assert_eq(str(Tasks.for_action(&"build", r, {}, asked)["item"]), "word:yama", "one to spare")


func test_repairing_asks_the_meaning_of_a_word_from_the_next_wave() -> void:
	var r: Run = _run()
	var t: Tower = F.tower(r, "p1", "archer")
	t.hp = 10.0
	var q: Dictionary = Tasks.for_action(&"repair", r, {"tower_uid": t.uid}, {})
	assert_eq(_task(q), "meaning/choice")
	assert_true(r.scouting_words().has(str(q["item"])))
	t.ruined = true
	assert_eq(Tasks.for_action(&"repair", r, {"tower_uid": t.uid}, {}), {}, "ruins are rebuilt, not repaired")

