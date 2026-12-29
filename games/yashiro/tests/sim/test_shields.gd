extends GutTest
## Shields, breaking them, kanji links and words that come back.

const F := preload("res://tests/sim/fixture.gd")


func _first_hit(r: Run, uid: int) -> Dictionary:
	for n: int in 90:
		for e: Dictionary in r.step():
			if str(e["type"]) == "hit" and int(e["uid"]) == uid:
				return e
	return {}


func test_a_shield_cuts_tower_damage_by_75_percent() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	F.tower(r, "p1", "archer")
	var shielded: Yokai = F.place(r, "word:yama", &"kappa", 2, 1000.0)
	var hit: Dictionary = _first_hit(r, shielded.uid)
	assert_true(bool(hit["shielded"]))
	assert_almost_eq(float(hit["damage"]), 9.0 * 0.25, 0.001)


func test_an_unshielded_yokai_takes_full_damage() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	F.tower(r, "p1", "archer")
	var bare: Yokai = F.place(r, "word:yama", &"kappa", 0, 1000.0)
	assert_almost_eq(float(_first_hit(r, bare.uid)["damage"]), 9.0, 0.001)


func test_breaking_takes_one_layer_and_pays_spirit() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	var before: int = r.spirit
	assert_eq(r.break_shield(y.uid), "")
	assert_eq(y.shield_layers, 1)
	assert_eq(r.spirit - before, _break_spirit())
	var broken: Dictionary = F.of_type(r.step(), "shield_broken")[0]
	assert_eq(broken["layers_left"], 1)
	assert_eq(int(broken["spirit"]), _break_spirit(), "the event names the spirit, to show it at the yokai")


func _break_spirit() -> int:
	return int(Rules.current.kind(&"kappa")["break_spirit"])


func test_a_shield_pays_more_than_the_kill() -> void:
	for kind: String in ["kappa", "tengu", "kitsune", "nopperabo", "yurei", "karakasa"]:
		var spec: Dictionary = Rules.current.kind(StringName(kind))
		assert_gt(int(spec["break_spirit"]), int(spec["kill_spirit"]), kind)


func test_breaking_without_a_shield_is_refused() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var y: Yokai = F.place(r, "word:taberu", &"hitodama", 0, 100.0)
	assert_eq(r.break_shield(y.uid), "no_shield")


func test_a_gold_faded_yokai_pays_double_for_its_shield() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var y: Yokai = F.place(r, "word:densha", &"kappa", 1, 100.0)
	y.gold = true
	var before: int = r.spirit
	r.break_shield(y.uid)
	assert_eq(r.spirit - before, _break_spirit() * 2)


func test_the_combo_multiplies_shield_spirit() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	r.answered(true)
	r.answered(true)
	r.answered(true)
	assert_eq(r.combo, 2.0)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 1, 100.0)
	var before: int = r.spirit
	r.break_shield(y.uid)
	assert_eq(r.spirit - before, _break_spirit() * 2)


func test_breaking_a_word_cracks_every_yokai_sharing_a_kanji() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var densha: Yokai = F.place(r, "word:densha", &"kappa", 2, 100.0)
	var denwa: Yokai = F.place(r, "word:denwa", &"kappa", 2, 200.0)
	var yama: Yokai = F.place(r, "word:yama", &"kappa", 2, 300.0)
	r.break_shield(densha.uid)
	assert_eq(denwa.cracked, 0.5, "電車 cracks 電話 by half")
	assert_eq(yama.cracked, 0.0, "no shared kanji, no crack")
	var cracked: Array[Dictionary] = F.of_type(r.step(), "cracked")
	assert_eq(cracked.size(), 1)
	assert_eq(int(cracked[0]["uid"]), denwa.uid)
	assert_eq(int(cracked[0]["by_uid"]), densha.uid)
	assert_eq(str(cracked[0]["family"]), "den")


func test_a_cracked_shield_lets_more_damage_through() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	F.tower(r, "p1", "archer")
	var y: Yokai = F.place(r, "word:denwa", &"kappa", 2, 1000.0)
	y.cracked = 0.5
	assert_almost_eq(float(_first_hit(r, y.uid)["damage"]), 9.0 * (1.0 - 0.75 * 0.5), 0.001)


func _crack_with_resonance(rank: int) -> float:
	var l: Loadout = Loadout.from_owned({})
	l.talents["kanji_resonance"] = rank
	var r: Run = F.run(l)
	F.empty_wave(r)
	var densha: Yokai = F.place(r, "word:densha", &"kappa", 2, 100.0)
	var denwa: Yokai = F.place(r, "word:denwa", &"kappa", 2, 200.0)
	r.break_shield(densha.uid)
	return denwa.cracked


func test_kanji_resonance_deepens_the_crack_50_65_80_100_percent() -> void:
	assert_eq(_crack_with_resonance(0), 0.5, "base")
	assert_eq(_crack_with_resonance(1), 0.65, "rank 1")
	assert_eq(_crack_with_resonance(2), 0.8, "rank 2")
	assert_eq(_crack_with_resonance(3), 1.0, "rank 3")


func test_a_fully_cracked_shield_lets_all_damage_through() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	F.tower(r, "p1", "archer")
	var y: Yokai = F.place(r, "word:denwa", &"kappa", 2, 1000.0)
	y.cracked = 1.0
	assert_almost_eq(float(_first_hit(r, y.uid)["damage"]), 9.0, 0.001)


func test_a_missed_word_leads_the_next_wave_with_one_more_layer() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	r.mark_missed("word:yama")
	assert_eq(r.scouting_words()[0], "word:yama", "the next wave's scouting starts with it")
	while r.phase != &"prepare":
		r.step()
	r.start_wave()
	var spawned: Array[Yokai] = []
	while spawned.is_empty():
		for e: Dictionary in r.step():
			if str(e["type"]) == "spawn":
				spawned.append(r.find_yokai(int(e["uid"])))
	var lead: Yokai = spawned[0]
	assert_eq(lead.item, "word:yama")
	assert_true(lead.leads)
	assert_eq(lead.shield_layers, int(Rules.current.kind(&"kappa")["shield_layers"]) + 1)


func test_a_missed_known_word_comes_back_as_its_word_kind_not_a_swarm() -> void:
	var known: ItemInfo = ItemInfo.make("w", "known", "verb")
	assert_eq(Spawner.kind_for(known), &"hitodama")
	assert_eq(Spawner.kind_for(known, true), &"tengu")


func test_a_word_missed_twice_returns_once() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	r.mark_missed("word:yama")
	r.mark_missed("word:yama")
	assert_eq(r.scouting_words().count("word:yama"), 1)


func test_warded_shields_regrow_unless_fully_broken() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	y.modifiers = PackedStringArray(["warded"])
	var z: Yokai = F.place(r, "word:denwa", &"tengu", 1, 100.0)
	z.modifiers = PackedStringArray(["warded"])
	r.break_shield(y.uid)
	r.break_shield(z.uid)
	F.steps(r, Rules.current.num("ward_regrow_seconds") + 0.2)
	assert_eq(y.shield_layers, 2, "a layer left: the broken one grows back")
	assert_eq(z.shield_layers, 0, "fully broken stays broken")


func test_a_yokai_never_carries_more_layers_than_its_word_has_questions_left() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	for n: int in Tasks.MAX_PER_ITEM - 1:
		r.asked_about("word:yama")
	assert_eq(r.questions_left("word:yama"), 1)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 100.0)
	assert_eq(y.shield_layers, 1, "one question left: one layer")
	assert_eq(F.of_type(r._flush(), "shield_spent").size(), 1)
	r.asked_about("word:yama")
	assert_eq(y.shield_layers, 1, "the open question can still break it")
	r.answered(false)
	r.mark_missed("word:yama")
	assert_eq(y.shield_layers, 0, "missed with no question left: the shield is spent")
	assert_eq(int(F.of_type(r._flush(), "shield_spent")[0]["layers_left"]), 0)


func test_a_wave_is_composed_within_the_question_budget() -> void:
	var r: Run = F.run()
	var word: String = r.planned_words(2)[0]
	for n: int in Tasks.MAX_PER_ITEM:
		r.asked_about(word)
	F.empty_wave(r)
	var prep: Array = []
	while prep.is_empty():
		prep = F.of_type(r.step(), "wave_prepare").filter(func(e: Dictionary) -> bool: return int(e["wave"]) == 2)
	var cards: Array = (prep[0]["preview"] as Array).filter(func(c: Dictionary) -> bool: return str(c["item"]) == word)
	assert_false(cards.is_empty(), "the word is in wave 2")
	for card: Dictionary in cards:
		assert_eq(int(card["layers"]), 0, "a word with no questions left comes unshielded")
