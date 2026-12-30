extends GutTest
## The limits of DESIGN.md "Changes after the first play test" as the battle applies them: build,
## upgrade and repair wait for Prepare, every break question spends a focus charge, a missed
## break heals the yokai to full, and Prepare waits for Start wave.

const F := preload("res://tests/sim/fixture.gd")


func _wave() -> Run:
	var r: Run = F.run(Loadout.full())
	r.start_wave()
	F.empty_wave(r)
	F.hold_wave(r)
	return r


func test_prepare_waits_for_start_wave() -> void:
	var r: Run = F.run(Loadout.full())
	for i: int in 30 * 40:
		r.step()
	assert_eq(r.phase, &"prepare", "no timer runs Prepare out")
	assert_eq(r.start_wave(), "")
	r.step()
	assert_eq(r.phase, &"wave")
	assert_eq(r.start_wave(), "not_prepare", "only from Prepare")


func test_building_upgrading_and_repairing_wait_for_prepare() -> void:
	var r: Run = F.run(Loadout.full())
	var t: Tower = F.tower(r, "p2", "archer")
	var a := BattleActions.new(r)
	assert_false(a.ask(&"build", {"pad_id": "p1", "tower_id": "archer"}, {}).has("refused"), "in Prepare")
	r.start_wave()
	F.empty_wave(r)
	F.hold_wave(r)
	assert_eq(str(a.ask(&"build", {"pad_id": "p1", "tower_id": "archer"}, {}).get("refused", "")), "not_prepare")
	assert_eq(str(a.ask(&"upgrade", {"tower_uid": t.uid}, {}).get("refused", "")), "not_prepare")
	t.hp = t.max_hp * 0.5
	assert_eq(str(a.ask(&"repair", {"tower_uid": t.uid}, {}).get("refused", "")), "not_prepare")


func test_a_repair_asks_a_meaning_choice_and_restores_the_tower() -> void:
	var r: Run = F.run(Loadout.full())
	var t: Tower = F.tower(r, "p2", "archer")
	t.hp = t.max_hp * 0.4
	var a := BattleActions.new(r)
	var req: Dictionary = a.ask(&"repair", {"tower_uid": t.uid}, {})
	assert_eq("%s/%s" % [req["task"]["skill"], req["task"]["form"]], "meaning/choice")
	var spirit: int = r.spirit
	var cost: int = r.repair_cost(t.uid)
	assert_gt(cost, 0, "a repair costs spirit by missing health")
	a.settle(req, true)
	assert_eq(a.apply(req), "")
	assert_eq(t.hp, t.max_hp)
	assert_eq(r.spirit, spirit - cost)


func test_a_full_tower_needs_no_repair() -> void:
	var r: Run = F.run(Loadout.full())
	var t: Tower = F.tower(r, "p2", "archer")
	assert_ne(r.can("repair", str(t.uid)), "")


func test_each_break_question_spends_a_focus_charge_and_none_left_refuses() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 3, 100.0)
	var a := BattleActions.new(r)
	var most: int = r.focus_max
	assert_almost_eq(r.focus, float(most), 0.01, "a wave starts with full focus")
	for i: int in most:
		var req: Dictionary = a.ask(&"break", {"yokai_uid": y.uid}, {})
		assert_false(req.has("refused"), "charge %d" % i)
		a.settle(req, false)
	assert_lt(r.focus, 1.0)
	var none: Dictionary = a.ask(&"break", {"yokai_uid": y.uid}, {})
	assert_eq(str(none.get("refused", "")), "no_focus")
	assert_gt(r.focus_ready_in(), 0.0, "the player is told when the next charge comes")


func test_a_break_question_that_is_never_answered_costs_no_focus() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 3, 100.0)
	var a := BattleActions.new(r)
	var before: float = r.focus
	var req: Dictionary = a.ask(&"break", {"yokai_uid": y.uid}, {})
	assert_false(req.has("refused"))
	assert_almost_eq(r.focus, before, 0.001, "asking (a request that then fails, or closing before answering) spends nothing")
	a.settle(req, true)
	assert_almost_eq(r.focus, before - 1.0, 0.001, "the answer spends the charge")


func test_focus_comes_back_with_time() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 3, 100.0)
	r.spend_focus()
	var before: float = r.focus
	F.steps(r, Rules.current.num("focus_regen_seconds") + 0.1)
	assert_gt(r.focus, before)
	assert_not_null(y)


func test_casting_and_building_spend_no_focus() -> void:
	var r: Run = F.run(Loadout.full())
	var a := BattleActions.new(r)
	var before: float = r.focus
	a.ask(&"build", {"pad_id": "p1", "tower_id": "archer"}, {})
	assert_almost_eq(r.focus, before, 0.001)


func test_a_missed_break_heals_the_yokai_to_full_and_keeps_its_shield() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	y.hp = y.max_hp * 0.3
	var a := BattleActions.new(r)
	var req: Dictionary = a.ask(&"break", {"yokai_uid": y.uid}, {})
	a.settle(req, false)
	assert_eq(y.hp, y.max_hp)
	assert_eq(y.shield_layers, 2)
	assert_true(r.was_missed("word:yama"))
	var events: Array[Dictionary] = r.step()
	var healed: Array[Dictionary] = F.of_type(events, "healed_full")
	assert_eq(healed.size(), 1, "the battle is told, to show it")


func test_a_right_break_does_not_heal() -> void:
	var r: Run = _wave()
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	y.hp = y.max_hp * 0.3
	var a := BattleActions.new(r)
	var req: Dictionary = a.ask(&"break", {"yokai_uid": y.uid}, {})
	a.settle(req, true)
	a.apply(req)
	assert_almost_eq(y.hp, y.max_hp * 0.3, 0.01)


func test_the_next_wave_can_be_called_once_this_one_has_all_come_on() -> void:
	var r: Run = F.run(Loadout.full())
	assert_ne(r.can_call_next_wave(), "", "not in Prepare")
	r.start_wave()
	r.step()
	assert_ne(r.can_call_next_wave(), "", "not while it is still coming on")
	F.empty_wave(r)
	F.hold_wave(r)
	assert_eq(r.can_call_next_wave(), "")
	var spirit: int = r.spirit
	var bonus: int = r.call_bonus()
	assert_eq(bonus, 15 + 5 * 2, "15 + 5 × the wave called")
	assert_eq(r.call_next_wave(), "")
	F.steps(r, 0.1)
	assert_eq(r.wave, 2)
	assert_eq(r.phase, &"wave", "it skips its Prepare")
	assert_gte(r.spirit, spirit + bonus)


func test_a_yokai_about_to_strike_a_tower_warns_before_it_lands() -> void:
	var r: Run = F.run(Loadout.full())
	var t: Tower = F.tower(r, "p1", "archer")
	r.start_wave()
	F.empty_wave(r)
	F.hold_wave(r)
	var club: Dictionary = Rules.current.kind(&"oni")["traits"]["club"]
	var oni: Yokai = F.place(r, "word:hashiru", &"oni", 2, 0.0)
	oni.distance = t.position.x - float(club["range"]) - oni.speed * 2.0
	oni.position = r.path_position(oni.distance, 0)
	var threat: Array[Dictionary] = []
	var hit_first: bool = false
	for i: int in 30 * 4:
		var events: Array[Dictionary] = r.step()
		if threat.is_empty() and not F.of_type(events, "tower_hit").is_empty():
			hit_first = true
		threat.append_array(F.of_type(events, "tower_threat"))
	assert_false(hit_first, "the warning comes before the blow")
	assert_eq(threat.size(), 1)
	assert_eq(int(threat[0]["tower_uid"]), t.uid)
	assert_gt(float(threat[0]["seconds"]), 0.0)
