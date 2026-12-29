extends GutTest
## Which yokai a word becomes, their traits, wave modifiers and charms.

const F := preload("res://tests/sim/fixture.gd")


func test_a_word_becomes_its_yokai() -> void:
	assert_eq(Spawner.kind_for(ItemInfo.make("w", "learning", "noun")), &"kappa")
	assert_eq(Spawner.kind_for(ItemInfo.make("w", "learning", "verb")), &"tengu")
	assert_eq(Spawner.kind_for(ItemInfo.make("w", "learning", "adjective")), &"kitsune")
	assert_eq(Spawner.kind_for(ItemInfo.make("w", "learning", "other")), &"kappa")
	assert_eq(Spawner.kind_for(ItemInfo.make("w", "faded", "verb")), &"tengu")
	assert_eq(Spawner.kind_for(ItemInfo.make("w", "known", "noun")), &"hitodama")
	assert_eq(Spawner.kind_for(ItemInfo.make("w", "new", "noun")), &"nopperabo")
	assert_eq(Spawner.kind_for(ItemInfo.make("w", "often_missed", "noun")), &"oni")


func _items(standings: Array[String]) -> Dictionary:
	var out: Dictionary = {}
	for i: int in standings.size():
		out["w%d" % i] = ItemInfo.make("w%d" % i, standings[i], "noun", 2)
	return out


func _compose(wave: int, standings: Array[String], map: Dictionary = F.straight_map()) -> Array[Dictionary]:
	var items: Dictionary = _items(standings)
	var rng := RandomNumberGenerator.new()
	rng.seed = 3
	return Spawner.compose(wave, PackedStringArray(items.keys()), PackedStringArray(), items, Rules.current, map, rng)


func test_faded_words_glow_gold() -> void:
	var entries: Array[Dictionary] = _compose(1, ["faded", "learning"])
	assert_true(bool(entries[0]["gold"]))
	assert_false(bool(entries[1]["gold"]))


func test_known_words_come_as_swarms_of_3_to_5_unshielded_wisps() -> void:
	for s: int in 10:
		var items: Dictionary = _items(["known"])
		var rng := RandomNumberGenerator.new()
		rng.seed = s
		var entries: Array[Dictionary] = Spawner.compose(1, ["w0"], [], items, Rules.current, F.straight_map(), rng)
		assert_between(entries.size(), 3, 5)
		for e: Dictionary in entries:
			assert_eq(e["kind"], &"hitodama")
			assert_eq(int(e["layers"]), 0)


func test_a_word_level_sets_health() -> void:
	var low: Dictionary = {"a": ItemInfo.make("a", "learning", "noun", 1)}
	var high: Dictionary = {"a": ItemInfo.make("a", "learning", "noun", 5)}
	var rng := RandomNumberGenerator.new()
	var hp_low: float = float(Spawner.compose(1, ["a"], [], low, Rules.current, F.straight_map(), rng)[0]["hp"])
	var hp_high: float = float(Spawner.compose(1, ["a"], [], high, Rules.current, F.straight_map(), rng)[0]["hp"])
	var scale: float = float(Rules.current.wave(1)["hp_scale"])
	assert_almost_eq(hp_high - hp_low, 4.0 * float(Rules.current.kind(&"kappa")["hp_per_level"]) * scale, 0.001)


func test_waves_4_and_8_promote_the_weakest_word_to_an_oni() -> void:
	var w4: Array[Dictionary] = _compose(4, ["known", "learning", "faded", "known", "learning"])
	var kinds: Array = w4.map(func(e: Dictionary) -> StringName: return e["kind"])
	assert_eq(kinds.count(&"oni"), 1)
	var oni: Dictionary = w4.filter(func(e: Dictionary) -> bool: return e["kind"] == &"oni")[0]
	assert_eq(str(oni["item"]), "w2", "faded is the weakest standing here")
	assert_eq(int(oni["layers"]), 2, "a two-layer shield")
	var w3: Array[Dictionary] = _compose(3, ["learning", "faded"])
	assert_false(w3.any(func(e: Dictionary) -> bool: return e["kind"] == &"oni"))


func test_tutorial_waves_never_send_an_oni() -> void:
	var w1: Array[Dictionary] = _compose(1, ["often_missed", "learning"])
	assert_false(w1.any(func(e: Dictionary) -> bool: return e["kind"] == &"oni"))
	var w5: Array[Dictionary] = _compose(5, ["often_missed", "learning"])
	assert_true(w5.any(func(e: Dictionary) -> bool: return e["kind"] == &"oni"))


func test_the_castle_town_finale_is_the_earth_spider() -> void:
	var map: Dictionary = Content.map("castle_town")
	var finale: Array[Dictionary] = _compose(8, ["learning", "faded", "learning"], map)
	assert_true(finale.any(func(e: Dictionary) -> bool: return e["kind"] == &"tsuchigumo"))
	var mid: Array[Dictionary] = _compose(4, ["learning", "faded", "learning"], map)
	assert_true(mid.any(func(e: Dictionary) -> bool: return e["kind"] == &"oni"))


func test_late_waves_bring_kamaitachi_elites() -> void:
	var w7: Array[Dictionary] = _compose(7, ["learning", "learning", "learning", "learning", "learning"])
	var elites: int = int(Rules.current.wave(7)["elites"])
	assert_eq(w7.filter(func(e: Dictionary) -> bool: return e["kind"] == &"kamaitachi").size(), elites)


func test_tengu_cut_across_on_the_flying_path() -> void:
	var map: Dictionary = Content.map("castle_town")
	var items: Dictionary = {"t": ItemInfo.make("t", "learning", "verb"), "k": ItemInfo.make("k", "learning", "noun")}
	var entries: Array[Dictionary] = Spawner.compose(1, ["t", "k"], [], items, Rules.current, map, RandomNumberGenerator.new())
	for e: Dictionary in entries:
		var want: int = int(map["flying_path"]) if str(e["item"]) == "t" else 0
		assert_eq(int(e["path_index"]), want)


func test_two_path_maps_send_yokai_down_both() -> void:
	var map: Dictionary = Content.map("mountain_pass")
	var entries: Array[Dictionary] = _compose(3, ["learning", "learning", "learning", "learning"], map)
	var lanes: Dictionary = {}
	for e: Dictionary in entries:
		lanes[int(e["path_index"])] = true
	assert_eq(lanes.size(), 2)


func test_the_wave_plan_is_fixed_at_the_start_and_scouted_ahead() -> void:
	var r: Run = F.run()
	assert_eq(r.scouting_words(), r.planned_words(1), "while preparing, the coming wave")
	r.start_wave()
	assert_eq(r.scouting_words(), r.planned_words(2), "during a wave, the next one")
	for w: int in range(1, 9):
		assert_eq(r.planned_words(w).size(), mini(int(Rules.current.wave(w)["words"]), F.words().size()))


func test_kitsune_shrug_off_half_of_area_damage() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var fox: Yokai = F.place(r, "word:akai", &"kitsune", 0, 1000.0)
	r._damage(fox, 10.0, null, true)
	assert_eq(fox.max_hp - fox.hp, 5.0)


func test_a_hit_kitsune_leaves_an_unshielded_illusion_that_costs_no_life() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var fox: Yokai = F.place(r, "word:akai", &"kitsune", 1, 2900.0)
	r._damage(fox, 1.0, null, false)
	var copies: Array[Yokai] = r.yokai.filter(func(y: Yokai) -> bool: return y.illusion)
	assert_eq(copies.size(), 1)
	var copy: Yokai = copies[0]
	assert_eq(copy.shield_layers, 0)
	assert_eq(copy.item, "", "nothing to ask about")
	assert_gt(copy.distance, fox.distance, "it runs ahead and draws fire")
	r._damage(fox, 1.0, null, false)
	assert_eq(r.yokai.filter(func(y: Yokai) -> bool: return y.illusion).size(), 1, "one per cooldown")
	fox.speed = 0.0
	var lives: int = r.lives
	F.steps(r, 3.0)
	assert_true(copy.dead)
	assert_eq(r.lives, lives)


func test_nopperabo_are_slow() -> void:
	var slow: float = float(Rules.current.kind(&"nopperabo")["speed"])
	for kind: String in ["kappa", "tengu", "kitsune", "hitodama", "kamaitachi"]:
		assert_lt(slow, float(Rules.current.kind(StringName(kind))["speed"]), kind)


func test_kappa_carry_the_heaviest_ordinary_shield() -> void:
	var kappa: int = int(Rules.current.kind(&"kappa")["shield_layers"])
	for kind: String in ["tengu", "kitsune", "hitodama", "nopperabo", "kamaitachi"]:
		assert_gt(kappa, int(Rules.current.kind(StringName(kind))["shield_layers"]), kind)


func test_swift_yokai_run_30_percent_faster() -> void:
	var items: Dictionary = {"a": ItemInfo.make("a", "learning", "noun")}
	var rules: Rules = Rules.current.duplicate_rules()
	rules.waves[0]["modifiers"] = {"swift": 1.0}
	var e: Dictionary = Spawner.compose(1, ["a"], [], items, rules, F.straight_map(), RandomNumberGenerator.new())[0]
	assert_almost_eq(float(e["speed"]), float(Rules.current.kind(&"kappa")["speed"]) * 1.3, 0.001)


func test_splitting_yokai_break_into_two_on_death() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 0, 1000.0, 10.0)
	y.modifiers = PackedStringArray(["splitting"])
	r._damage(y, 20.0, null, false)
	var parts: Array[Yokai] = r.yokai.filter(func(z: Yokai) -> bool: return not z.dead)
	assert_eq(parts.size(), 2)
	assert_eq(parts[0].shield_layers, 0)


func test_hissho_adds_20_percent_damage() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.choose_charm("charm.omamori.hissho", {"charm.omamori.hissho": 1})
	var r: Run = F.run(l)
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	r.place_charm("charm.omamori.hissho", str(t.uid))
	var y: Yokai = F.place(r, "word:yama", &"kappa", 0, 1000.0)
	r._fire(t, y)
	assert_almost_eq(y.max_hp - y.hp, 9.0 * 1.2, 0.001)


func test_shimenawa_slows_yokai_past_it_by_30_percent() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.choose_charm("charm.shimenawa", {"charm.shimenawa": 1})
	var r: Run = F.run(l)
	F.empty_wave(r)
	assert_eq(r.place_charm("charm.shimenawa", "0:500"), "")
	var before: Yokai = F.place(r, "word:yama", &"kappa", 0, 100.0)
	var after: Yokai = F.place(r, "word:denwa", &"kappa", 0, 600.0)
	F.steps(r, 1.0)
	var speed: float = float(Rules.current.kind(&"kappa")["speed"])
	assert_almost_eq(before.distance - 100.0, speed, 2.0)
	assert_almost_eq(after.distance - 600.0, speed * 0.7, 2.0)


func test_morijio_doubles_damage_to_spirits_near_its_pad() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.choose_charm("charm.morijio", {"charm.morijio": 1})
	var r: Run = F.run(l)
	F.empty_wave(r)
	r.place_charm("charm.morijio", "p1")
	var wisp: Yokai = F.place(r, "word:taberu", &"hitodama", 0, 1000.0)
	var kappa: Yokai = F.place(r, "word:yama", &"kappa", 0, 1000.0)
	r._damage(wisp, 5.0, null, false)
	r._damage(kappa, 5.0, null, false)
	assert_eq(wisp.max_hp - wisp.hp, 10.0)
	assert_eq(kappa.max_hp - kappa.hp, 5.0)


func test_ofuda_seals_a_yokai_for_4_seconds_three_times() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.choose_charm("charm.ofuda", {"charm.ofuda": 1})
	var r: Run = F.run(l)
	F.empty_wave(r)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	assert_eq(r.place_charm("charm.ofuda", str(y.uid)), "")
	F.steps(r, 3.9)
	assert_eq(y.distance, 100.0)
	assert_eq(y.shield_layers, 2, "the shield stays")
	F.steps(r, 0.3)
	assert_gt(y.distance, 100.0)
	assert_eq(r.place_charm("charm.ofuda", str(y.uid)), "")
	assert_eq(r.place_charm("charm.ofuda", str(y.uid)), "")
	assert_eq(r.place_charm("charm.ofuda", str(y.uid)), "not_owned")


func test_a_charm_not_taken_along_cannot_be_placed() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	assert_eq(r.place_charm("charm.omamori.hissho", str(t.uid)), "not_owned")


func test_a_kyo_fortune_makes_yokai_10_percent_faster() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.fortune = "kyo"
	var r: Run = F.run(l)
	F.empty_wave(r)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 0, 0.0)
	F.steps(r, 1.0)
	assert_almost_eq(y.distance, float(Rules.current.kind(&"kappa")["speed"]) * 1.1, 2.0)
