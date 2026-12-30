extends GutTest
## Building, upgrading, branches, abilities, tower health and ruins.

const F := preload("res://tests/sim/fixture.gd")


func test_building_costs_spirit_and_fills_the_pad() -> void:
	var r: Run = F.run()
	assert_eq(r.build("p1", "archer"), "")
	assert_eq(r.spirit, 120 - 50)
	assert_eq(r.build("p1", "onmyoji"), "occupied")
	assert_eq(r.build("nowhere", "archer"), "no_pad")
	r.spirit = 10
	assert_eq(r.build("p2", "archer"), "no_spirit")


func test_monk_and_miko_need_their_shop_item() -> void:
	var r: Run = F.run()
	assert_eq(r.build("p1", "monk"), "not_owned")
	assert_eq(r.build("p1", "miko"), "not_owned")
	var owned: Run = F.run(Loadout.from_owned({"tower.monk": 1}))
	assert_eq(owned.build("p1", "monk"), "")


func test_a_cooldown_blocks_the_pad_after_a_wrong_answer() -> void:
	var r: Run = F.run()
	r.cooldown("build", "p1", 3.0)
	assert_eq(r.build("p1", "archer"), "cooldown")
	assert_eq(r.build("p2", "archer"), "", "other pads stay open")
	F.steps(r, 3.1)
	assert_eq(r.build("p1", "archer"), "")


func test_cooldown_left_counts_down_with_the_steps() -> void:
	var r: Run = F.run()
	assert_eq(r.cooldown_left("build", "p1"), 0.0)
	assert_false(r.has_cooldowns())
	r.cooldown("build", "p1", 3.0)
	assert_true(r.has_cooldowns())
	F.steps(r, 1.0)
	assert_almost_eq(r.cooldown_left("build", "p1"), 2.0, Run.STEP)
	assert_eq(r.cooldown_left("build", "p2"), 0.0, "only that pad")
	assert_eq(r.cooldown_left("upgrade", "p1"), 0.0, "only that action")
	F.steps(r, 2.1)
	assert_eq(r.cooldown_left("build", "p1"), 0.0)
	assert_false(r.has_cooldowns())


func test_upgrades_go_tier_2_then_a_branch() -> void:
	var r: Run = F.run()
	r.spirit = 1000
	r.build("p1", "archer")
	var t: Tower = r.tower_on("p1")
	assert_eq(r.upgrade(t.uid), "")
	assert_eq(t.tier, 2)
	assert_eq(r.upgrade(t.uid), "need_branch")
	assert_eq(r.upgrade(t.uid, "b"), "not_owned", "the second branch is bought in the shop")
	assert_eq(r.upgrade(t.uid, "a"), "")
	assert_eq(t.tier, 3)
	assert_eq(t.branch, "a")
	assert_eq(float(t.stat("range")), 380.0)
	assert_eq(r.upgrade(t.uid, "a"), "max_tier")


func test_the_b_branch_opens_with_its_shop_item() -> void:
	var r: Run = F.run(Loadout.from_owned({"branch.archer.b": 1}))
	var t: Tower = F.tower(r, "p1", "archer", 3, "b")
	assert_eq(t.branch, "b")
	assert_eq(int(t.stat("targets")), 3)


func test_upgrade_cost_comes_from_the_tier_and_branch() -> void:
	var r: Run = F.run()
	var t: Tower = F.tower(r, "p1", "onmyoji")
	assert_eq(r.upgrade_cost(t.uid), 70)
	r.spirit = 1000
	r.upgrade(t.uid)
	assert_eq(r.upgrade_cost(t.uid, "a"), 140, "tier 3 costs twice tier 2")


func test_a_clubbed_tower_falls_to_ruins() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	t.hp = 10.0
	var oni: Yokai = F.place(r, "word:hashiru", &"oni", 2, 1000.0)
	oni.speed = 0.0
	var events: Array[Dictionary] = F.steps(r, _club_windup() + 0.2)
	assert_true(t.ruined)
	var destroyed: Dictionary = F.of_type(events, "tower_destroyed")[0]
	assert_eq(int(destroyed["tower_uid"]), t.uid)
	assert_eq(str(destroyed["saved_by"]), "")
	assert_eq(int(r.stats["towers_lost"]), 1)


func _club_windup() -> float:
	return float(Rules.current.kind(&"oni")["traits"]["club"]["windup"])


func test_ruins_do_not_fire() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	t.ruined = true
	F.place(r, "word:yama", &"kappa", 0, 1000.0)
	assert_eq(F.of_type(F.steps(r, 2.0), "shot").size(), 0)


func test_rebuilding_ruins_costs_half_and_keeps_tier_1_only() -> void:
	var r: Run = F.run()
	var t: Tower = F.tower(r, "p1", "archer", 2)
	t.ruined = true
	assert_eq(r.build_cost("archer", false, "p1"), 25)
	var before: int = r.spirit
	assert_eq(r.build("p1", "archer"), "")
	assert_eq(before - r.spirit, 25)
	var rebuilt: Tower = r.tower_on("p1")
	assert_eq(rebuilt.tier, 1)
	assert_false(rebuilt.ruined)
	assert_eq(r.towers.size(), 1)


func test_the_yakuyoke_charm_burns_up_instead_of_the_tower() -> void:
	var l: Loadout = Loadout.from_owned({})
	l.choose_charm("charm.omamori.yakuyoke", {"charm.omamori.yakuyoke": 1})
	var r: Run = F.run(l)
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	assert_eq(r.place_charm("charm.omamori.yakuyoke", str(t.uid)), "")
	assert_eq(r.place_charm("charm.omamori.yakuyoke", str(t.uid)), "not_owned", "one copy taken along")
	t.hp = 10.0
	var oni: Yokai = F.place(r, "word:hashiru", &"oni", 2, 1000.0)
	oni.speed = 0.0
	var events: Array[Dictionary] = F.steps(r, _club_windup() + 0.2)
	assert_false(t.ruined)
	assert_eq(t.hp, t.max_hp)
	assert_eq(str(F.of_type(events, "tower_destroyed")[0]["saved_by"]), "charm.omamori.yakuyoke")
	assert_false(t.charms.has("charm.omamori.yakuyoke"))
	t.hp = 10.0
	var club: Dictionary = Rules.current.kind(&"oni")["traits"]["club"]
	F.steps(r, float(club["interval"]) + float(club["windup"]) + 0.2)
	assert_true(t.ruined, "the second destruction is final")


func test_kamaitachi_slash_each_tower_once_as_they_pass() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var a: Tower = F.tower(r, "p1", "archer")
	var b: Tower = F.tower(r, "p2", "archer")
	var weasel: Yokai = F.place(r, "word:yama", &"kamaitachi", 5, 900.0, 100000.0)
	var events: Array[Dictionary] = F.steps(r, 4.0)
	assert_gt(weasel.distance, 1300.0)
	var slash: float = float(Rules.current.kind(&"kamaitachi")["traits"]["slash"]["damage"])
	assert_eq(a.max_hp - a.hp, slash)
	assert_eq(b.max_hp - b.hp, slash)
	assert_eq(F.of_type(events, "tower_hit").size(), 2)


func test_tsuchigumo_webs_halve_fire_rate_until_its_shield_breaks() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	var spider: Yokai = F.place(r, "word:hashiru", &"tsuchigumo", 2, 1000.0, 100000.0)
	spider.speed = 0.0
	F.steps(r, 0.5)
	assert_eq(t.webbed_by, spider.uid)
	var slow_shots: int = F.of_type(F.steps(r, 10.0), "shot").size()
	r.break_shield(spider.uid)
	assert_eq(t.webbed_by, spider.uid, "one layer left: still webbed")
	r.break_shield(spider.uid)
	assert_eq(t.webbed_by, 0)
	var free_shots: int = F.of_type(F.steps(r, 10.0), "shot").size()
	assert_almost_eq(float(slow_shots) / free_shots, 0.5, 0.1)


func test_charge_scales_with_combo_and_quick_mind() -> void:
	var l: Loadout = Loadout.from_owned({"talent.quick_mind.1": 1})
	var r: Run = F.run(l)
	var t: Tower = F.tower(r, "p1", "archer")
	r.answered(true)
	r.answered(true)
	var before: float = t.charge
	r.charge("archer", 0.2)
	assert_almost_eq(t.charge - before, 0.2 * 1.5 * 1.1, 0.0001)


func test_casting_needs_a_full_charge_and_uses_it_up() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	F.place(r, "word:yama", &"kappa", 2, 1500.0)
	assert_eq(r.cast(t.uid), "not_charged")
	t.charge = 1.0
	assert_eq(r.cast(t.uid), "")
	assert_eq(t.charge, 0.0)
	assert_eq(int(r.stats["abilities_cast"]), 1)


func test_kaburaya_drives_every_yokai_back_along_the_path() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "far", "archer")
	var a: Yokai = F.place(r, "word:yama", &"kappa", 2, 1500.0)
	var b: Yokai = F.place(r, "word:denwa", &"tengu", 1, 500.0)
	t.charge = 1.0
	r.cast(t.uid)
	F.steps(r, 1.0)
	assert_lt(a.distance, 1500.0)
	assert_lt(b.distance, 500.0)


func test_seiman_seal_binds_yokai_inside_the_star_around_the_leader() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "far", "onmyoji")
	var lead: Yokai = F.place(r, "word:yama", &"kappa", 2, 1500.0)
	var near: Yokai = F.place(r, "word:denwa", &"kappa", 2, 1300.0)
	var away: Yokai = F.place(r, "word:akai", &"kappa", 2, 400.0)
	t.charge = 1.0
	r.cast(t.uid)
	F.steps(r, 2.0)
	assert_eq(lead.distance, 1500.0)
	assert_eq(near.distance, 1300.0)
	assert_gt(away.distance, 400.0)


func test_fudo_rope_ties_the_leading_five() -> void:
	var r: Run = F.run(Loadout.from_owned({"tower.monk": 1}))
	F.empty_wave(r)
	var t: Tower = F.tower(r, "far", "monk")
	var all: Array[Yokai] = []
	for n: int in 6:
		all.append(F.place(r, "word:yama", &"kappa", 2, 200.0 + n * 100.0))
	t.charge = 1.0
	r.cast(t.uid)
	F.steps(r, 1.0)
	assert_gt(all[0].distance, 200.0, "the sixth from the front walks on")
	for n: int in range(1, 6):
		assert_eq(all[n].distance, 200.0 + n * 100.0)


func test_ama_no_iwato_stuns_all_and_doubles_damage_for_3_seconds() -> void:
	var r: Run = F.run(Loadout.from_owned({"tower.miko": 1}))
	F.empty_wave(r)
	var miko: Tower = F.tower(r, "far", "miko")
	F.tower(r, "p1", "archer")
	var y: Yokai = F.place(r, "word:yama", &"kappa", 0, 900.0)
	miko.charge = 1.0
	r.cast(miko.uid)
	assert_true(y.has_status("stun"))
	var hits: Array[Dictionary] = F.of_type(F.steps(r, 2.0), "hit")
	var archer_hit: Dictionary = hits[hits.size() - 1]
	assert_almost_eq(float(archer_hit["damage"]), 18.0, 0.001)


func test_ability_damage_grows_with_the_combo() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "far", "archer")
	var y: Yokai = F.place(r, "word:yama", &"kappa", 0, 500.0)
	for n: int in 4:
		r.answered(true)
	t.charge = 1.0
	r.cast(t.uid)
	assert_eq(y.max_hp - y.hp, 10.0 * 3.0)


func test_tametomo_pierces_cracked_shields_and_doubles_on_bosses() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer", 3, "a")
	var y: Yokai = F.place(r, "word:denwa", &"kappa", 2, 1000.0)
	y.cracked = 0.5
	var boss: Yokai = F.place(r, "word:hashiru", &"oni", 0, 900.0)
	r._fire(t, y)
	r._fire(t, boss)
	assert_eq(y.max_hp - y.hp, 24.0)
	assert_eq(boss.max_hp - boss.hp, 48.0)


func test_hamaya_hits_three_and_punishes_cracked_shields() -> void:
	var r: Run = F.run(Loadout.from_owned({"branch.archer.b": 1}))
	F.empty_wave(r)
	F.tower(r, "p1", "archer", 3, "b")
	var cracked: Yokai = F.place(r, "word:denwa", &"kappa", 1, 1020.0)
	cracked.cracked = 0.5
	F.place(r, "word:yama", &"kappa", 0, 1010.0)
	F.place(r, "word:akai", &"kappa", 0, 1000.0)
	F.place(r, "word:densha", &"kappa", 0, 990.0)
	var shot: Array[Dictionary] = []
	while shot.is_empty():
		shot = F.of_type(r.step(), "shot")
	assert_eq(shot.size(), 3)
	assert_almost_eq(cracked.max_hp - cracked.hp, 16.0 * 1.6 * (1.0 - 0.75 * 0.5), 0.001)


func test_raijin_lightning_jumps_along_kanji_links() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "onmyoji", 3, "a")
	var densha: Yokai = F.place(r, "word:densha", &"kappa", 0, 1000.0)
	var denwa: Yokai = F.place(r, "word:denwa", &"kappa", 0, 1350.0)
	var yama: Yokai = F.place(r, "word:yama", &"kappa", 0, 1350.0)
	r._fire(t, densha)
	assert_gt(denwa.max_hp - denwa.hp, 0.0, "shares 電")
	assert_eq(yama.max_hp - yama.hp, 0.0)


func test_yuki_onna_slows() -> void:
	var r: Run = F.run(Loadout.from_owned({"branch.onmyoji.b": 1}))
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "onmyoji", 3, "b")
	var y: Yokai = F.place(r, "word:yama", &"kappa", 0, 1000.0)
	r._fire(t, y)
	assert_true(y.has_status("slow"))
	assert_eq(y.slow_factor, 0.4)


func test_bonsho_tolls_an_area_stun() -> void:
	var r: Run = F.run(Loadout.from_owned({"tower.monk": 1}))
	F.empty_wave(r)
	F.tower(r, "p1", "monk", 3, "a")
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 1000.0)
	var events: Array[Dictionary] = r.step()
	assert_eq(str(F.of_type(events, "ability")[0]["ability"]), "bonsho_toll")
	assert_true(y.has_status("stun"))


func test_nio_ignores_shields() -> void:
	var r: Run = F.run(Loadout.from_owned({"tower.monk": 1, "branch.monk.b": 1}))
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "monk", 3, "b")
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 1000.0)
	r._fire(t, y)
	assert_eq(y.max_hp - y.hp, 80.0)


func test_miko_aura_strengthens_towers_in_range() -> void:
	var r: Run = F.run(Loadout.from_owned({"tower.miko": 1}))
	F.empty_wave(r)
	var archer: Tower = F.tower(r, "p1", "archer")
	F.tower(r, "p2", "miko")
	assert_eq(archer.aura_damage, 0.15)
	var y: Yokai = F.place(r, "word:yama", &"kappa", 0, 1000.0)
	r._fire(archer, y)
	assert_almost_eq(y.max_hp - y.hp, 9.0 * 1.15, 0.001)


func test_kagura_suzu_heals_a_life_each_wave_and_charges_neighbours() -> void:
	var r: Run = F.run(Loadout.from_owned({"tower.miko": 1, "branch.miko.b": 1}))
	F.empty_wave(r)
	var archer: Tower = F.tower(r, "p1", "archer")
	F.tower(r, "p2", "miko", 3, "b")
	assert_eq(archer.aura_charge, 0.02)
	r.lives = 7
	r.step()
	assert_eq(r.lives, 8)


func test_onusa_reveals_hidden_yokai_and_hurts_spirits_double() -> void:
	var night: Dictionary = F.straight_map()
	night["night"] = true
	var r: Run = F.run(Loadout.from_owned({"tower.miko": 1}), night)
	F.empty_wave(r)
	var archer: Tower = F.tower(r, "p1", "archer")
	var fox: Yokai = F.place(r, "word:akai", &"kitsune", 0, 1000.0)
	assert_true(fox.hidden)
	r._fire(archer, fox)
	var fogged: float = fox.max_hp - fox.hp
	assert_almost_eq(fogged, 9.0 * Rules.current.num("night_hidden_damage"), 0.001)
	F.tower(r, "p2", "miko", 3, "a")
	var wisp: Yokai = F.place(r, "word:taberu", &"hitodama", 0, 1000.0)
	r._fire(archer, wisp)
	var physical: float = 1.0 - float(Rules.current.kind(&"hitodama")["resist"]["physical"])
	assert_almost_eq(wisp.max_hp - wisp.hp, 9.0 * 1.25 * 2.0 * physical, 0.001, "revealed, aura, spirit bonus, resist")


func _hit_of(events: Array[Dictionary], uid: int) -> Dictionary:
	for e: Dictionary in F.of_type(events, "hit"):
		if int(e["uid"]) == uid:
			return e
	return {}


func test_a_hit_is_shielded_only_when_the_shield_cut_it() -> void:
	var r: Run = F.run(Loadout.full())
	F.empty_wave(r)
	var archer: Tower = F.tower(r, "p1", "archer")
	var nio: Tower = F.tower(r, "p2", "monk", 3, "b")
	var tametomo: Tower = F.tower(r, "p3", "archer", 3, "a")
	var y: Yokai = F.place(r, "word:yama", &"kappa", 2, 1000.0, 100000.0)
	r._flush()
	r._fire(archer, y)
	assert_true(bool(_hit_of(r._flush(), y.uid)["shielded"]), "a plain hit on a shield")
	r._fire(nio, y)
	assert_false(bool(_hit_of(r._flush(), y.uid)["shielded"]), "Niō ignores the shield")
	r._fire(tametomo, y)
	assert_true(bool(_hit_of(r._flush(), y.uid)["shielded"]), "Tametomo pierces only cracked shields")
	y.cracked = 0.5
	r._fire(tametomo, y)
	assert_false(bool(_hit_of(r._flush(), y.uid)["shielded"]), "a cracked shield is pierced")


func test_a_tsuchigumo_that_leaks_releases_its_webs() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	F.hold_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	var spider: Yokai = F.place(r, "word:hashiru", &"tsuchigumo", 2, 1000.0, 100000.0)
	F.steps(r, 0.5)
	assert_eq(t.webbed_by, spider.uid)
	spider.distance = r.path_length(0) - 1.0
	var events: Array[Dictionary] = F.steps(r, 0.5)
	assert_eq(F.of_type(events, "leaked").size(), 1)
	assert_eq(t.webbed_by, 0, "the web goes with the spider")
	assert_eq(F.of_type(events, "tower_unwebbed").size(), 1)


func test_without_a_question_building_and_upgrading_cost_double() -> void:
	var r: Run = F.run()
	var cost: int = r.build_cost("archer")
	assert_eq(r.build_cost("archer", true), cost * 2)
	r.spirit = cost * 2 - 1
	assert_eq(r.can("build", "p1:archer", true), "no_spirit")
	assert_eq(r.build("p1", "archer", true), "no_spirit")
	r.spirit = cost * 2
	assert_eq(r.build("p1", "archer", true), "")
	assert_eq(r.spirit, 0)
	var t: Tower = r.tower_on("p1")
	var up: int = r.upgrade_cost(t.uid)
	r.spirit = up * 2
	assert_eq(r.upgrade(t.uid, "", true), "")
	assert_eq(r.spirit, 0)
	assert_eq(t.tier, 2)


func test_a_cast_without_a_question_fires_without_the_combo() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "far", "archer")
	var y: Yokai = F.place(r, "word:yama", &"kappa", 0, 100.0)
	for n: int in 3:
		r.answered(true)
	t.charge = 1.0
	assert_eq(r.cast(t.uid, true), "")
	var base: float = float(Rules.current.tower("archer")["ability"]["damage"])
	assert_eq(y.max_hp - y.hp, base, "×1, though the combo is ×%s" % r.combo)
