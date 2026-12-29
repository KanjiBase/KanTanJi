extends GutTest
## The yokai, maps and charms added after the first play test.

const F := preload("res://tests/sim/fixture.gd")


func test_the_first_tower_shot_passes_through_a_yurei() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "onmyoji")
	var ghost: Yokai = F.place(r, "word:yama", &"yurei", 0, 1000.0)
	assert_eq(ghost.phase_left, 1)
	r._flush()
	r._fire(t, ghost)
	assert_eq(ghost.hp, ghost.max_hp, "the first shot passes through")
	assert_true(bool(F.of_type(r._flush(), "hit")[0]["phased"]))
	r._fire(t, ghost)
	assert_lt(ghost.hp, ghost.max_hp, "the second one lands")


func test_a_karakasa_hops_over_short_stretches() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var umbrella: Yokai = F.place(r, "word:yama", &"karakasa", 0, 100.0)
	var hop: Dictionary = Rules.current.kind(&"karakasa")["traits"]["hop"]
	var speed: float = float(Rules.current.kind(&"karakasa")["speed"])
	var events: Array[Dictionary] = F.steps(r, float(hop["every"]) + 0.1)
	assert_gte(F.of_type(events, "hopped").size(), 1)
	assert_gt(umbrella.distance - 100.0, speed * (float(hop["every"]) + 0.1) + float(hop["distance"]) - 5.0)


func test_no_yokai_passes_a_nurikabe_on_its_path() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var wall: Yokai = F.place(r, "word:yama", &"nurikabe", 2, 500.0, 100000.0)
	var tengu: Yokai = F.place(r, "word:denwa", &"tengu", 1, 300.0)
	var ahead: Yokai = F.place(r, "word:akai", &"tengu", 1, 700.0)
	F.steps(r, 10.0)
	var gap: float = float(Rules.current.kind(&"nurikabe")["traits"]["wall"]["gap"])
	assert_lte(tengu.distance, wall.distance - gap + 0.01, "the fast tengu is stuck behind the wall")
	assert_gt(ahead.distance, wall.distance, "one already past is not pulled back")
	assert_gt(wall.distance, 500.0, "the wall walks on, slowly")
	r._damage(wall, 1000000.0, null, false)
	F.steps(r, 1.0)
	assert_gt(tengu.distance, wall.distance, "with the wall gone it runs on")


func test_jorogumo_lays_wordless_spiderlings() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var spider: Yokai = F.place(r, "word:hashiru", &"jorogumo", 2, 1000.0, 100000.0)
	spider.speed = 0.0
	assert_true(spider.is_boss())
	F.steps(r, 0.2)
	var brood: Dictionary = Rules.current.kind(&"jorogumo")["traits"]["brood"]
	var young: Array[Yokai] = r.yokai.filter(func(y: Yokai) -> bool: return y.kind == &"kumo")
	assert_eq(young.size(), int(brood["count"]))
	for kumo: Yokai in young:
		assert_eq(kumo.item, "", "no word")
		assert_eq(kumo.shield_layers, 0, "no shield")
	F.steps(r, 120.0)
	assert_eq(spider.brood_made, int(brood["max"]), "she stops at the brood's maximum")


func test_special_slots_turn_ordinary_words_into_the_waves_new_yokai() -> void:
	var items: Dictionary = {}
	var planned := PackedStringArray()
	for i: int in 6:
		items["w%d" % i] = ItemInfo.make("w%d" % i, "learning", "noun", 3)
		planned.append("w%d" % i)
	items["new"] = ItemInfo.make("new", "new", "noun", 1)
	planned.append("new")
	var map: Dictionary = F.straight_map()
	map["wave_table"] = Rules.current.waves.duplicate(true)
	map["wave_table"][2]["specials"] = {"yurei": 1, "nurikabe": 2}
	var entries: Array[Dictionary] = Spawner.compose(3, planned, [], items, Rules.current, map, RandomNumberGenerator.new())
	var kinds: Array = entries.map(func(e: Dictionary) -> StringName: return e["kind"])
	assert_eq(kinds.count(&"yurei"), 1)
	assert_eq(kinds.count(&"nurikabe"), 2)
	var nopperabo: Array = entries.filter(func(e: Dictionary) -> bool: return str(e["item"]) == "new")
	assert_eq(nopperabo[0]["kind"], &"nopperabo", "a new word keeps the yokai that teaches it")
	var wall: Dictionary = entries.filter(func(e: Dictionary) -> bool: return e["kind"] == &"nurikabe")[0]
	var spec: Dictionary = Rules.current.kind(&"nurikabe")
	assert_eq(float(wall["hp"]), (float(spec["hp_base"]) + float(spec["hp_per_level"]) * 3) * float(map["wave_table"][2]["hp_scale"]),
		"the word's level still sets health")


func test_every_new_yokai_appears_on_some_map() -> void:
	var seen: Dictionary = {}
	for id: String in Content.map_ids():
		for w: Variant in Spawner.waves_for(Content.map(id), Rules.current):
			for kind: String in (w as Dictionary).get("specials", {}):
				seen[kind] = true
			if (w as Dictionary).has("boss_kind"):
				seen[str(w["boss_kind"])] = true
	for kind: String in ["yurei", "rokurokubi", "karakasa", "nurikabe", "jorogumo"]:
		assert_true(seen.has(kind), kind)


func test_rashomon_brings_jorogumo_mid_run_and_an_oni_lord_with_three_layers_last() -> void:
	var map: Dictionary = Content.map("rashomon")
	assert_true(map.has("flying_path"))
	var items: Dictionary = {}
	var planned := PackedStringArray()
	for i: int in 6:
		items["w%d" % i] = ItemInfo.make("w%d" % i, "learning", "noun", 2)
		planned.append("w%d" % i)
	var mid: Array[Dictionary] = Spawner.compose(4, planned, [], items, Rules.current, map, RandomNumberGenerator.new())
	assert_true(mid.any(func(e: Dictionary) -> bool: return e["kind"] == &"jorogumo"))
	var last: Array[Dictionary] = Spawner.compose(8, planned, [], items, Rules.current, map, RandomNumberGenerator.new())
	var lord: Array = last.filter(func(e: Dictionary) -> bool: return e["kind"] == &"oni")
	assert_eq(lord.size(), 1)
	assert_eq(int(lord[0]["layers"]), 3)


func test_festival_fireworks_reveal_hidden_yokai_while_they_last() -> void:
	var map: Dictionary = Content.map("festival_night")
	assert_true(bool(map["night"]))
	assert_eq((map["paths"] as Array).size(), 2, "two lanes")
	var r: Run = Run.create(map, F.words(), Loadout.from_owned({}), 1)
	F.empty_wave(r)
	F.hold_wave(r)
	var archer: Tower = F.tower(r, "p1", "archer")
	var fox: Yokai = F.place(r, "word:akai", &"kitsune", 0, 300.0, 1000.0)
	fox.speed = 0.0
	assert_true(fox.hidden)
	var fireworks: Dictionary = map["fireworks"]
	var events: Array[Dictionary] = F.steps(r, float(fireworks["first"]) + 0.1)
	assert_eq(float(F.of_type(events, "fireworks")[0]["seconds"]), float(fireworks["seconds"]))
	fox.hp = fox.max_hp
	r._fire(archer, fox)
	assert_almost_eq(fox.max_hp - fox.hp, 9.0, 0.001, "revealed: full damage")
	F.steps(r, float(fireworks["seconds"]))
	fox.hp = fox.max_hp
	r._fire(archer, fox)
	assert_almost_eq(fox.max_hp - fox.hp, 9.0 * Rules.current.num("night_hidden_damage"), 0.001, "hidden again")


func test_snow_temple_ice_slows_and_blizzards_cut_range_by_20_percent() -> void:
	var map: Dictionary = Content.map("snow_temple")
	var patch: Dictionary = map["ice"][0]
	var r: Run = Run.create(map, F.words(), Loadout.from_owned({}), 1)
	F.empty_wave(r)
	F.hold_wave(r)
	var on_ice: Yokai = F.place(r, "word:yama", &"kappa", 0, float(patch["from"]) + 10.0)
	var dry: Yokai = F.place(r, "word:denwa", &"kappa", 0, 20.0)
	F.steps(r, 1.0)
	var speed: float = float(Rules.current.kind(&"kappa")["speed"])
	assert_almost_eq(on_ice.distance - float(patch["from"]) - 10.0, speed * (1.0 - float(patch["slow"])), 2.0)
	assert_almost_eq(dry.distance - 20.0, speed, 2.0)
	var t: Tower = F.tower(r, "p1", "archer")
	var blizzard: Dictionary = map["blizzard"]
	assert_eq(float(blizzard["range_cut"]), 0.2)
	r.wave = int(blizzard["waves"][0])
	r._event_clock = 0.0
	var events: Array[Dictionary] = F.steps(r, float(blizzard["first"]) + 0.1)
	assert_eq(F.of_type(events, "blizzard").size(), 1)
	assert_almost_eq(r.reach(t), t.range_px() * 0.8, 0.001)
	F.steps(r, float(blizzard["seconds"]))
	assert_almost_eq(r.reach(t), t.range_px(), 0.001)


func test_the_new_maps_open_one_after_another_from_castle_town() -> void:
	assert_eq(Content.map("festival_night")["unlock_after"], "castle_town")
	assert_eq(Content.map("snow_temple")["unlock_after"], "festival_night")
	assert_eq(Content.map("rashomon")["unlock_after"], "snow_temple")


func test_kaeshi_fuda_raises_the_shrine_once_with_5_lives() -> void:
	var l: Loadout = Loadout.from_owned({})
	assert_eq(l.choose_charm("charm.kaeshi_fuda", {"charm.kaeshi_fuda": 1}), "")
	var r: Run = F.run(l)
	F.empty_wave(r)
	F.hold_wave(r)
	r.lives = 1
	F.place(r, "word:yama", &"kappa", 0, 2995.0)
	var events: Array[Dictionary] = F.steps(r, 0.3)
	assert_eq(r.lives, 5)
	assert_eq(r.phase, &"wave")
	assert_eq(int(F.of_type(events, "revived")[0]["lives"]), 5)
	r.lives = 1
	F.place(r, "word:denwa", &"kappa", 0, 2995.0)
	F.steps(r, 0.3)
	assert_eq(r.phase, &"lost", "only once")


func test_kitsune_men_rerolls_the_coming_wave_with_other_words() -> void:
	var l: Loadout = Loadout.from_owned({})
	assert_eq(l.choose_charm("charm.kitsune_men", {"charm.kitsune_men": 1}), "")
	var items: Array[ItemInfo] = Bot.sample_items(3, 24)
	var r: Run = Run.create(Content.map("bamboo_grove"), items, l, 3)
	var before: PackedStringArray = r.scouting_words()
	r._flush()
	assert_eq(r.reroll_next_wave(), "")
	var after: PackedStringArray = r.scouting_words()
	assert_eq(after.size(), before.size())
	for item: String in after:
		assert_false(before.has(item), item + " was in the old line-up")
	var events: Array[Dictionary] = r._flush()
	assert_eq(F.of_type(events, "wave_rerolled").size(), 1)
	assert_eq(F.of_type(events, "wave_prepare").size(), 1, "the cards are shown again")
	assert_eq(r.reroll_next_wave(), "not_owned", "one mask, one reroll")
	r.start_wave()
	assert_eq(r.reroll_next_wave(), "not_prepare")


func test_kitsune_men_never_brings_in_a_word_without_questions_for_its_shield() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.choose_charm("charm.kitsune_men", {"charm.kitsune_men": 1})
	var r: Run = Run.create(Content.map("bamboo_grove"), Bot.sample_items(3, 24), l, 3)
	var before: PackedStringArray = r.scouting_words()
	var fresh: String = ""
	for info: ItemInfo in r.items():
		if before.has(info.item) or r.planned_words(2).has(info.item):
			continue
		if fresh == "":
			fresh = info.item
		else:
			r.asked[info.item] = Tasks.MAX_PER_ITEM
	assert_ne(fresh, "", "a word with questions left stays")
	r._flush()
	assert_eq(r.reroll_next_wave(), "")
	var after: PackedStringArray = r.scouting_words()
	assert_eq(after.size(), before.size(), "the wave keeps its size")
	assert_true(after.has(fresh), "the word with most questions to spare comes first")
	for item: String in after:
		assert_gt(r.questions_left(item), Spawner.expected_layers(r.item_info(item), false, Rules.current), item + " has questions for its shield")


func test_kitsune_men_keeps_the_missed_words_that_return() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.choose_charm("charm.kitsune_men", {"charm.kitsune_men": 1})
	var r: Run = Run.create(Content.map("bamboo_grove"), Bot.sample_items(3, 24), l, 3)
	F.empty_wave(r)
	var missed: String = r.items()[0].item
	r.mark_missed(missed)
	r.step()
	assert_eq(r.phase, &"prepare")
	assert_eq(r.place_charm("charm.kitsune_men", ""), "", "placing the mask rerolls")
	assert_eq(r.scouting_words()[0], missed)
