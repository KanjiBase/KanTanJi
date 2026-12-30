extends GutTest
## Taps → questions → commands, per DESIGN.md "Actions and their tasks": each action asks its own
## task, a right answer does the command and charges the towers whose task it was, a wrong one
## costs only what the table says.

const F := preload("res://tests/sim/fixture.gd")


func _wave() -> Run:
	var r: Run = F.run(Loadout.full())
	F.empty_wave(r)
	F.hold_wave(r)
	return r


func _task(req: Dictionary) -> String:
	var t: Dictionary = req.get("task", {})
	return "%s/%s" % [t.get("skill", ""), t.get("form", "")]


func test_tapping_a_yokai_asks_its_words_meaning_and_a_right_answer_breaks_a_layer() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	var a := BattleActions.new(r)
	var req: Dictionary = a.ask(&"break", {"yokai_uid": y.uid}, {})
	assert_eq(_task(req), "meaning/choice")
	assert_eq(str(req["task"]["item"]), "word:yama")
	a.settle(req, true)
	assert_eq(y.shield_layers, 2, "nothing breaks before the answer lands")
	assert_eq(a.apply(req), "")
	assert_eq(y.shield_layers, 1)


func test_a_wrong_break_keeps_the_shield_and_the_word_returns() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	var a := BattleActions.new(r)
	var req: Dictionary = a.ask(&"break", {"yokai_uid": y.uid}, {})
	a.settle(req, false)
	assert_eq(y.shield_layers, 2)
	assert_true(r.was_missed("word:yama"), "run.mark_missed")
	assert_eq(r.combo, 1.0)


func test_a_yokai_without_a_shield_asks_nothing() -> void:
	var r: Run = _wave()
	var wisp: Yokai = F.place(r, "word:taberu", &"hitodama", 0, 100.0)
	var req: Dictionary = BattleActions.new(r).ask(&"break", {"yokai_uid": wisp.uid}, {})
	assert_eq(str(req.get("refused", "")), "no_shield")


func test_a_boss_asks_reading_then_meaning() -> void:
	var r: Run = _wave()
	var oni: Yokai = F.place(r, "word:hashiru", &"oni", 2, 100.0)
	var a := BattleActions.new(r)
	var first: Dictionary = a.ask(&"break", {"yokai_uid": oni.uid}, {})
	assert_eq(_task(first), "reading/choice")
	a.settle(first, true)
	a.apply(first)
	assert_eq(_task(a.ask(&"break", {"yokai_uid": oni.uid}, {})), "meaning/choice")


func test_building_asks_recall_and_a_right_answer_places_the_tower_for_its_cost() -> void:
	var r: Run = F.run(Loadout.full())
	var a := BattleActions.new(r)
	var spirit: int = r.spirit
	var req: Dictionary = a.ask(&"build", {"pad_id": "p1", "tower_id": "archer"}, {})
	assert_eq(_task(req), "recall/choice")
	assert_true(r.scouting_words().has(str(req["task"]["item"])), "a word from the next wave")
	a.settle(req, true)
	assert_eq(a.apply(req), "")
	assert_not_null(r.tower_on("p1"))
	assert_eq(r.spirit, spirit - int(Rules.current.tower("archer")["cost"]))


func test_a_wrong_build_costs_nothing_and_cools_the_pad() -> void:
	var r: Run = F.run(Loadout.full())
	var a := BattleActions.new(r)
	var spirit: int = r.spirit
	var req: Dictionary = a.ask(&"build", {"pad_id": "p1", "tower_id": "archer"}, {})
	a.settle(req, false)
	assert_null(r.tower_on("p1"))
	assert_eq(r.spirit, spirit)
	assert_eq(r.can("build", "p1:archer"), "cooldown")
	assert_almost_eq(r.cooldown_left("build", "p1"), Rules.current.num("wrong_cooldown"), 0.001, "shown on the pad")
	assert_eq(r.can("build", "p2:archer"), "", "only that pad")
	F.steps(r, Rules.current.num("wrong_cooldown") + 0.1)
	assert_eq(r.cooldown_left("build", "p1"), 0.0)


func test_a_tower_you_cannot_afford_asks_no_question() -> void:
	var r: Run = F.run(Loadout.full())
	r.spirit = 0
	var req: Dictionary = BattleActions.new(r).ask(&"build", {"pad_id": "p1", "tower_id": "archer"}, {})
	assert_eq(str(req.get("refused", "")), "no_spirit")


func test_a_tower_not_owned_asks_no_question() -> void:
	var r: Run = F.run(Loadout.from_owned({}))
	var req: Dictionary = BattleActions.new(r).ask(&"build", {"pad_id": "p1", "tower_id": "monk"}, {})
	assert_eq(str(req.get("refused", "")), "not_owned")


func test_upgrading_asks_reading_choice_then_typed_for_the_branch() -> void:
	var r: Run = F.run(Loadout.full())
	var t: Tower = F.tower(r, "p1", "archer")
	r.spirit = 1000
	var a := BattleActions.new(r)
	var tier2: Dictionary = a.ask(&"upgrade", {"tower_uid": t.uid}, {})
	assert_eq(_task(tier2), "reading/choice")
	a.settle(tier2, true)
	a.apply(tier2)
	assert_eq(t.tier, 2)
	var branch: Dictionary = a.ask(&"upgrade", {"tower_uid": t.uid, "branch": "b"}, {})
	assert_eq(_task(branch), "reading/typed")
	a.settle(branch, true)
	assert_eq(a.apply(branch), "")
	assert_eq(t.tier, 3)
	assert_eq(t.branch, "b")


func test_a_wrong_upgrade_cools_the_tower() -> void:
	var r: Run = F.run(Loadout.full())
	var t: Tower = F.tower(r, "p1", "archer")
	r.spirit = 1000
	var a := BattleActions.new(r)
	a.settle(a.ask(&"upgrade", {"tower_uid": t.uid}, {}), false)
	assert_eq(t.tier, 1)
	assert_eq(r.can("upgrade", str(t.uid)), "cooldown")
	assert_gt(r.cooldown_left("upgrade", str(t.uid)), 0.0)


func test_casting_asks_the_towers_own_task_and_a_wrong_answer_keeps_the_charge() -> void:
	var r: Run = _wave()
	F.place(r, "word:yama", &"kappa", 1, 300.0)
	var t: Tower = F.tower(r, "p1", "monk")
	t.charge = 1.0
	var a := BattleActions.new(r)
	var req: Dictionary = a.ask(&"cast", {"tower_uid": t.uid}, {})
	assert_eq(_task(req), "recall/typed", "the monk's task")
	a.settle(req, false)
	assert_eq(t.charge, 1.0)
	a.settle(req, true)
	assert_eq(a.apply(req), "")
	assert_eq(t.charge, 0.0)


func test_an_uncharged_tower_cannot_cast() -> void:
	var r: Run = _wave()
	var t: Tower = F.tower(r, "p1", "archer")
	assert_eq(str(BattleActions.new(r).ask(&"cast", {"tower_uid": t.uid}, {}).get("refused", "")), "not_charged")


func test_a_right_answer_charges_the_towers_whose_task_it_was() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	var archer: Tower = F.tower(r, "p1", "archer")
	var onmyoji: Tower = F.tower(r, "p2", "onmyoji")
	var a := BattleActions.new(r)
	var charged: PackedStringArray = a.settle(a.ask(&"break", {"yokai_uid": y.uid}, {}), true)
	assert_eq(charged, PackedStringArray(["onmyoji"]), "meaning/choice is the onmyōji's task")
	assert_gt(onmyoji.charge, archer.charge)


func test_right_answers_feed_the_combo_and_a_wrong_one_resets_it() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 3, 100.0)
	var a := BattleActions.new(r)
	var req: Dictionary = a.ask(&"break", {"yokai_uid": y.uid}, {})
	a.settle(req, true)
	a.settle(req, true)
	assert_gt(r.combo, 1.0)
	a.settle(req, false)
	assert_eq(r.combo, 1.0)


func test_a_target_gone_before_the_answer_lands_says_so() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	var a := BattleActions.new(r)
	var req: Dictionary = a.ask(&"break", {"yokai_uid": y.uid}, {})
	a.settle(req, true)
	y.dead = true
	r.yokai.erase(y)
	assert_eq(a.apply(req), "no_target")


func test_a_word_asked_six_times_is_not_asked_again() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	var req: Dictionary = BattleActions.new(r).ask(&"break", {"yokai_uid": y.uid}, {"word:yama": Tasks.MAX_PER_ITEM})
	assert_eq(str(req.get("refused", "")), "no_word")


func _spend_all_questions(r: Run) -> void:
	for info: ItemInfo in r.items():
		for i: int in Tasks.MAX_PER_ITEM:
			r.asked_about(info.item)


func test_the_build_menu_asks_the_question_it_prefetched() -> void:
	var r: Run = F.run(Loadout.full())
	var a := BattleActions.new(r)
	var offered: Dictionary = a.offer(&"build", {"pad_id": "p1"}, r.asked)
	assert_false(offered.is_empty())
	r.asked_about(str(offered["item"]))
	var req: Dictionary = a.ask(&"build", {"pad_id": "p1", "tower_id": "archer"}, r.asked)
	assert_eq(req["task"], offered, "the pick asks the question prefetched when the menu opened")


func test_reopening_a_menu_offers_the_question_still_waiting() -> void:
	var r: Run = F.run(Loadout.full())
	var t: Tower = F.tower(r, "p1", "archer")
	var a := BattleActions.new(r)
	var first: Dictionary = a.offer(&"upgrade", {"tower_uid": t.uid}, r.asked)
	r.asked_about(str(first["item"]))
	assert_eq(a.offer(&"upgrade", {"tower_uid": t.uid}, r.asked), first, "no second question is prefetched")
	var req: Dictionary = a.ask(&"upgrade", {"tower_uid": t.uid}, r.asked)
	assert_eq(req["task"], first)


func test_with_no_word_to_spare_a_build_is_done_without_a_question_at_double_spirit() -> void:
	var r: Run = F.run(Loadout.full())
	_spend_all_questions(r)
	var a := BattleActions.new(r)
	assert_true(a.offer(&"build", {"pad_id": "p1"}, r.asked).is_empty())
	assert_true(a.without_question(&"build", {"pad_id": "p1"}, r.asked))
	var spirit: int = r.spirit
	var req: Dictionary = a.ask(&"build", {"pad_id": "p1", "tower_id": "archer"}, r.asked)
	assert_true(bool(req["without_question"]))
	assert_true((req["task"] as Dictionary).is_empty())
	var cost: int = r.build_cost("archer", true, "p1")
	assert_gt(cost, r.build_cost("archer", false, "p1"))
	assert_eq(a.apply(req), "")
	assert_eq(r.spirit, spirit - cost)


func test_with_no_word_to_spare_a_tower_you_can_afford_only_once_is_refused() -> void:
	var r: Run = F.run(Loadout.full())
	_spend_all_questions(r)
	r.spirit = r.build_cost("archer", false, "p1")
	var req: Dictionary = BattleActions.new(r).ask(&"build", {"pad_id": "p1", "tower_id": "archer"}, r.asked)
	assert_eq(str(req.get("refused", "")), "no_spirit", "the doubled price is what counts")


func test_with_no_word_to_spare_a_cast_fires_without_a_question() -> void:
	var r: Run = _wave()
	F.place(r, "word:yama", &"kappa", 1, 300.0)
	var t: Tower = F.tower(r, "p1", "archer")
	t.charge = 1.0
	_spend_all_questions(r)
	var a := BattleActions.new(r)
	var req: Dictionary = a.ask(&"cast", {"tower_uid": t.uid}, r.asked)
	assert_true(bool(req["without_question"]))
	assert_eq(a.apply(req), "")
	assert_eq(t.charge, 0.0)
