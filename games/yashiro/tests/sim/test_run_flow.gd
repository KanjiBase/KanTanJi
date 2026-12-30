extends GutTest
## Phases, the focus combo, spirit, lives, stars and determinism.

const F := preload("res://tests/sim/fixture.gd")


func test_prepare_waits_for_the_player_to_start_the_wave() -> void:
	var r: Run = F.run()
	assert_eq(r.phase, &"prepare")
	assert_eq(r.wave, 1)
	var first: Array[Dictionary] = r.step()
	var prep: Dictionary = F.of_type(first, "wave_prepare")[0]
	assert_eq(int(prep["wave"]), 1)
	assert_false((prep["preview"] as Array).is_empty(), "the wave's yokai are shown as cards")
	F.steps(r, 120.0)
	assert_eq(r.phase, &"prepare", "Prepare has no timer")
	assert_eq(r.start_wave(), "")
	assert_eq(r.phase, &"wave")
	assert_eq(F.of_type(r.step(), "wave_start").size(), 1)
	assert_eq(r.start_wave(), "not_prepare")


func test_long_dawn_makes_focus_come_back_half_a_second_sooner_a_rank() -> void:
	var l: Loadout = Loadout.from_owned({"talent.long_dawn.1": 1, "talent.long_dawn.2": 1})
	var r: Run = F.run(l)
	r.focus = 0.0
	assert_almost_eq(r.focus_ready_in(), Rules.current.num("focus_regen_seconds") - 1.0, 0.001)


func test_no_enemies_come_during_prepare() -> void:
	var r: Run = F.run()
	var events: Array[Dictionary] = F.steps(r, 60.0)
	assert_eq(F.of_type(events, "spawn").size(), 0)


func test_combo_steps_up_with_right_answers_within_the_window() -> void:
	var r: Run = F.run()
	var seen: Array[float] = []
	for n: int in 5:
		r.answered(true)
		seen.append(r.combo)
		F.steps(r, 5.0)
	assert_eq(seen, [1.0, 1.5, 2.0, 3.0, 3.0] as Array[float])


func test_a_wrong_answer_resets_the_combo() -> void:
	var r: Run = F.run()
	r.answered(true)
	r.answered(true)
	r.answered(false)
	assert_eq(r.combo, 1.0)


func test_the_combo_fades_after_15_seconds_without_a_right_answer() -> void:
	var r: Run = F.run()
	r.answered(true)
	r.answered(true)
	F.steps(r, 14.5)
	assert_eq(r.combo, 1.5)
	F.steps(r, 1.0)
	assert_eq(r.combo, 1.0)
	r.answered(true)
	assert_eq(r.combo, 1.0, "a new chain starts at x1")


func test_the_gakugyo_charm_stretches_the_window_to_25_seconds() -> void:
	var l: Loadout = Loadout.from_owned({})
	assert_eq(l.choose_charm("charm.omamori.gakugyo", {"charm.omamori.gakugyo": 1}), "")
	var r: Run = F.run(l)
	assert_eq(r.combo_window(), 25.0)
	r.answered(true)
	F.steps(r, 20.0)
	r.answered(true)
	assert_eq(r.combo, 1.5)


func test_starting_spirit_lives_and_their_talents() -> void:
	var base: Run = F.run()
	assert_eq(base.spirit, 120)
	assert_eq(base.lives, 10)
	var l: Loadout = Loadout.from_owned({"talent.deep_well.1": 1, "talent.deep_well.2": 1, "talent.sacred_ground.1": 1})
	l.saisen = true
	var boosted: Run = F.run(l)
	assert_eq(boosted.spirit, 120 + 20 + 15, "deep well +10 a rank, saisen +15")
	assert_eq(boosted.lives, 11)


func test_kills_pay_spirit_times_the_combo_and_fortune() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.fortune = "daikichi"
	var r: Run = F.run(l)
	F.empty_wave(r)
	r.answered(true)
	r.answered(true)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 0, 100.0, 1.0)
	var before: int = r.spirit
	r._damage(y, 5.0, null, false)
	var kill: float = float(Rules.current.kind(&"kappa")["kill_spirit"])
	assert_eq(r.spirit - before, int(roundf(kill * 1.5 * 1.5)))


func test_a_leak_costs_lives_and_the_run_is_lost_at_zero() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	F.hold_wave(r)
	r.lives = 2
	F.place(r, "word:yama", &"kappa", 0, 2990.0)
	var events: Array[Dictionary] = F.steps(r, 0.5)
	assert_eq(r.lives, 1)
	assert_eq(int(F.of_type(events, "leaked")[0]["lives_left"]), 1)
	F.place(r, "word:hashiru", &"oni", 0, 2995.0)
	events = F.steps(r, 0.5)
	assert_eq(r.lives, 0)
	assert_eq(r.phase, &"lost")
	assert_eq(F.of_type(events, "lost").size(), 1)


func test_omiki_restores_3_lives_once_below_4() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.choose_charm("charm.omiki", {"charm.omiki": 1})
	var r: Run = F.run(l)
	F.empty_wave(r)
	F.hold_wave(r)
	r.lives = 4
	F.place(r, "word:yama", &"kappa", 0, 2995.0)
	F.steps(r, 0.3)
	assert_eq(r.lives, 6, "4 - 1 = 3, below 4, +3")
	r.lives = 3
	F.place(r, "word:denwa", &"kappa", 0, 2995.0)
	F.steps(r, 0.3)
	assert_eq(r.lives, 2, "only once")


func _clear_one_wave_with(lives: int) -> Run:
	var r: Run = F.run(null, F.straight_map(1))
	F.empty_wave(r)
	r.lives = lives
	r.step()
	return r


func test_stars_one_for_clearing_two_for_6_lives_three_for_10() -> void:
	assert_eq(_clear_one_wave_with(10).stars, 3)
	assert_eq(_clear_one_wave_with(9).stars, 2)
	assert_eq(_clear_one_wave_with(6).stars, 2)
	assert_eq(_clear_one_wave_with(5).stars, 1)
	var r: Run = _clear_one_wave_with(1)
	assert_eq(r.phase, &"won")
	assert_eq(r.stars, 1)


func test_a_cleared_wave_pays_a_bonus_and_opens_the_next_prepare() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var before: int = r.spirit
	var events: Array[Dictionary] = r.step()
	assert_eq(r.spirit - before, 20)
	assert_eq(r.phase, &"prepare")
	assert_eq(r.wave, 2)
	assert_eq(F.of_type(events, "wave_cleared").size(), 1)


func test_the_same_seed_gives_the_same_battle() -> void:
	assert_eq(_battle_log(11), _battle_log(11))
	assert_ne(_battle_log(11), _battle_log(12))


func _battle_log(rng_seed: int) -> String:
	var map: Dictionary = Content.map("bamboo_grove")
	var l: Loadout = Loadout.from_owned({})
	var r: Run = Run.create(map, Bot.sample_items(rng_seed), l, rng_seed)
	var bot := Bot.new("typical", rng_seed, l)
	var report: Dictionary = bot.play(r, 120.0)
	return JSON.stringify([report, r.spirit, r.lives, r.yokai.size(), r.towers.size()])


func test_ema_wishes_are_judged_on_a_won_run() -> void:
	var r: Run = _clear_one_wave_with(10)
	assert_true(r.wish_fulfilled("no_tower_lost"))
	assert_false(r.wish_fulfilled("break_15"))
	r.stats["shields_broken"] = 15
	assert_true(r.wish_fulfilled("break_15"))


## Each word's first body in spawn order, as preview cards list them.
func _cards_spawned(r: Run, events: Array[Dictionary], into: Array) -> void:
	for e: Dictionary in F.of_type(events, "spawn"):
		var y: Yokai = r.find_yokai(int(e["uid"]))
		if y == null or y.item == "":
			continue
		if into.any(func(c: Dictionary) -> bool: return str(c["item"]) == y.item):
			continue
		into.append({"kind": y.kind, "item": y.item, "layers": y.shield_layers})


func test_the_prepare_preview_is_exactly_what_the_wave_spawns() -> void:
	# Castle town: oni promotions on waves 4 and 8, kamaitachi elites, the earth spider as finale.
	var l: Loadout = Loadout.from_owned({})
	var r: Run = Run.create(Content.map("castle_town"), Bot.sample_items(3), l, 3)
	var bot := Bot.new("perfect", 3, l)
	var previews: Dictionary = {}
	var spawned: Dictionary = {}
	var collect: Callable = func(events: Array[Dictionary]) -> void:
		for e: Dictionary in F.of_type(events, "wave_prepare"):
			previews[int(e["wave"])] = e["preview"]
			spawned[int(e["wave"])] = []
		_cards_spawned(r, events, spawned[r.wave])
	collect.call(r._flush())
	bot.on_events = collect
	bot.play(r)
	assert_eq(str(r.phase), "won", "the bot clears the map so every wave is checked")
	var kinds_seen: Dictionary = {}
	for w: int in previews:
		var cards: Array = []
		for c: Dictionary in previews[w]:
			cards.append({"kind": c["kind"], "item": c["item"], "layers": c["layers"]})
			kinds_seen[c["kind"]] = true
		assert_eq(cards, spawned[w], "wave %d" % w)
	for kind: StringName in [&"oni", &"kamaitachi", &"tsuchigumo"]:
		assert_true(kinds_seen.has(kind), "the run had a %s to preview" % kind)


func test_a_question_never_issued_gives_its_count_back() -> void:
	var r: Run = F.run()
	r.asked_about("word:yama")
	r.asked_about("word:yama")
	r.unasked("word:yama")
	assert_eq(r.questions_left("word:yama"), Tasks.MAX_PER_ITEM - 1)
	r.unasked("word:yama")
	r.unasked("word:yama")
	assert_eq(r.questions_left("word:yama"), Tasks.MAX_PER_ITEM, "never below zero asked")
