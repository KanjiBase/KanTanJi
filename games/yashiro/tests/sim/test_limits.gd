extends GutTest
## The limits from the first play test: building only in Prepare, calling waves early, focus for
## breaks, ability cooldowns, rising costs, repairs and a missed break healing the yokai.

const F := preload("res://tests/sim/fixture.gd")


func test_building_upgrading_and_repairing_wait_for_prepare() -> void:
	var r: Run = F.run()
	var t: Tower = F.tower(r, "p1", "archer")
	F.empty_wave(r)
	F.hold_wave(r)
	r.spirit = 1000
	assert_eq(r.build("p2", "archer"), "not_prepare")
	assert_eq(r.can("build", "p2:archer"), "not_prepare")
	assert_eq(r.upgrade(t.uid), "not_prepare")
	t.hp = 10.0
	assert_eq(r.repair(t.uid), "not_prepare")
	assert_eq(r.can("repair", str(t.uid)), "not_prepare")


func test_calling_the_next_wave_needs_every_yokai_spawned_and_pays_a_bonus() -> void:
	var r: Run = F.run()
	assert_eq(r.call_next_wave(), "not_wave")
	r.start_wave()
	assert_eq(r.call_next_wave(), "spawning", "wave 1 is still spawning")
	while not r._queue.is_empty():
		r.step()
	var before: int = r.spirit
	var on_board: int = r.yokai.size()
	assert_eq(r.call_next_wave(), "")
	assert_eq(r.wave, 2)
	assert_eq(r.phase, &"wave", "no Prepare in between")
	var bonus: int = int(Rules.current.num("call_bonus_base") + Rules.current.num("call_bonus_per_wave") * 2)
	assert_eq(r.spirit - before, bonus)
	var events: Array[Dictionary] = r._flush()
	assert_eq(int(F.of_type(events, "wave_called")[0]["bonus"]), bonus)
	assert_eq(F.of_type(events, "wave_start").size(), 1)
	assert_eq(r.yokai.size(), on_board, "the first wave's yokai stay on the board")
	assert_false(r.preview().is_empty(), "wave 2 is composed and spawning")


func test_the_last_wave_cannot_be_called_past() -> void:
	var r: Run = F.run(null, F.straight_map(1))
	F.empty_wave(r)
	F.hold_wave(r)
	assert_eq(r.call_next_wave(), "last_wave")


func test_asking_a_break_spends_a_focus_charge_and_three_run_out() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	assert_eq(r.focus_max, 3)
	for n: int in 3:
		assert_eq(r.can("break", str(y.uid)), "")
		assert_eq(r.spend_focus(), "")
	assert_eq(r.can("break", str(y.uid)), "no_focus")
	assert_eq(r.spend_focus(), "no_focus")
	assert_almost_eq(r.focus_ready_in(), Rules.current.num("focus_regen_seconds"), 0.001)
	assert_eq(r.break_shield(y.uid), "", "the answer to a question already asked still breaks")


func test_focus_comes_back_every_8_seconds_or_6_at_a_x2_combo() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	F.hold_wave(r)
	r.focus = 0.0
	F.steps(r, 7.9)
	assert_lt(r.focus, 1.0)
	var events: Array[Dictionary] = F.steps(r, 0.2)
	assert_gte(r.focus, 1.0)
	assert_eq(int(F.of_type(events, "focus")[0]["max"]), 3)
	r.focus = 0.0
	for n: int in 3:
		r.answered(true)
	assert_eq(r.combo, 2.0)
	F.steps(r, 5.9)
	assert_lt(r.focus, 1.0)
	F.steps(r, 0.2)
	assert_gte(r.focus, 1.0)


func test_focus_never_passes_its_maximum() -> void:
	var r: Run = F.run()
	F.steps(r, 60.0)
	assert_eq(r.focus, 3.0)
	assert_eq(r.focus_ready_in(), 0.0)


func test_suzu_adds_two_focus_charges() -> void:
	var l: Loadout = Loadout.from_owned({})
	assert_eq(l.choose_charm("charm.suzu", {"charm.suzu": 1}), "")
	var r: Run = F.run(l)
	assert_eq(r.focus_max, 5)
	assert_eq(r.focus, 5.0)


func test_after_a_cast_every_tower_of_the_type_cools_down_before_charging() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var a: Tower = F.tower(r, "far", "archer")
	var b: Tower = F.tower(r, "p4", "archer")
	var onmyoji: Tower = F.tower(r, "p1", "onmyoji")
	F.place(r, "word:yama", &"kappa", 2, 100.0)
	a.charge = 1.0
	b.charge = 1.0
	assert_eq(r.cast(a.uid), "")
	var cooldown: float = float(Rules.current.tower("archer")["ability"]["cooldown"])
	assert_between(cooldown, 20.0, 40.0)
	assert_eq(b.charge, 0.0, "one kaburaya for the type")
	assert_eq(b.cooldown_left, cooldown)
	assert_eq(r.can("cast", str(b.uid)), "not_charged")
	r.charge("archer", 0.5)
	assert_eq(a.charge, 0.0, "no charge while cooling")
	r.charge("onmyoji", 0.5)
	assert_gt(onmyoji.charge, 0.0, "other types charge as usual")
	F.steps(r, cooldown - 1.0)
	assert_eq(a.charge, 0.0, "not even the passive charge")
	F.steps(r, 1.1)
	r.charge("archer", 0.5)
	assert_gt(a.charge, 0.0)


func test_every_ability_has_a_cooldown_of_20_to_40_seconds() -> void:
	for tower_id: String in Rules.current.towers:
		assert_between(float(Rules.current.tower(tower_id)["ability"]["cooldown"]), 20.0, 40.0, tower_id)


func test_each_further_tower_of_a_type_costs_25_percent_more() -> void:
	var r: Run = F.run()
	r.spirit = 10000
	assert_eq(r.build_cost("archer"), 50)
	r.build("p1", "archer")
	assert_eq(r.build_cost("archer"), 63, "50 × 1.25, rounded")
	r.build("p2", "archer")
	assert_eq(r.build_cost("archer"), 78)
	assert_eq(r.build_cost("onmyoji"), 70, "per type")
	assert_eq(r.spirit, 10000 - 50 - 63)
	r.tower_on("p2").ruined = true
	assert_eq(r.build_cost("archer"), 63, "ruins do not count")
	assert_eq(r.build_cost("archer", false, "p2"), 32, "rebuilding ruins costs half")


func test_tier_3_costs_about_twice_tier_2() -> void:
	for tower_id: String in Rules.current.towers:
		var spec: Dictionary = Rules.current.tower(tower_id)
		var tier2: float = float(spec["tiers"][1]["upgrade_cost"])
		for b: String in ["a", "b"]:
			assert_almost_eq(float(spec["branches"][b]["upgrade_cost"]) / tier2, 2.0, 0.2, tower_id + " " + b)


func test_a_missed_break_heals_the_yokai_to_full_and_keeps_its_shield() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0, 200.0)
	y.hp = 20.0
	r.break_failed(y.uid)
	assert_eq(y.hp, 200.0)
	assert_eq(y.shield_layers, 2)
	assert_eq(int(F.of_type(r._flush(), "healed_full")[0]["uid"]), y.uid)


func test_a_damaged_tower_is_repaired_in_prepare_for_spirit_by_missing_health() -> void:
	var r: Run = F.run()
	var t: Tower = F.tower(r, "p1", "archer")
	assert_eq(r.repair(t.uid), "full_health")
	assert_eq(r.repair_cost(t.uid), 0)
	t.hp = t.max_hp * 0.5
	var cost: int = r.repair_cost(t.uid)
	var share: float = 0.5 * 50 * Rules.current.num("repair_cost_factor")
	assert_eq(cost, int(ceilf(share)))
	assert_eq(r.repair_cost(t.uid, true), int(ceilf(share * 2.0)), "without a question at double")
	var before: int = r.spirit
	assert_eq(r.repair(t.uid), "")
	assert_eq(t.hp, t.max_hp)
	assert_eq(before - r.spirit, cost)
	assert_eq(F.of_type(r._flush(), "repaired")[0]["tower_uid"], t.uid)
	t.hp = 1.0
	r.spirit = 0
	assert_eq(r.repair(t.uid), "no_spirit")
	t.ruined = true
	assert_eq(r.repair(t.uid), "no_tower", "ruins are rebuilt, not repaired")


func test_a_wrong_repair_cools_the_tower_down() -> void:
	var r: Run = F.run()
	var t: Tower = F.tower(r, "p1", "archer")
	t.hp = 10.0
	r.cooldown("repair", str(t.uid), 3.0)
	assert_eq(r.repair(t.uid), "cooldown")
	F.steps(r, 3.1)
	assert_eq(r.repair(t.uid), "")
