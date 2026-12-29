extends GutTest
## The balance targets: answering is clearly the strongest play, never a gate. Bots play whole runs
## on the real maps; the seeds are fixed so a failure is reproducible with sim/balance.gd.
## Run lengths are battle time (run.time); balance.gd also prints the time a player feels, which
## adds the slowed battle while each question is open.

const SEEDS: Array[int] = [1, 2, 3, 4, 5]
const MAPS: Array[String] = ["bamboo_grove", "mountain_pass", "castle_town"]

## "map policy seed" → report, so tests that look at the same runs play them once.
var _reports: Dictionary = {}


func _play(map_id: String, policy: String, rng_seed: int) -> Dictionary:
	var key: String = "%s %s %d" % [map_id, policy, rng_seed]
	if not _reports.has(key):
		var l: Loadout = Loadout.from_owned({})
		var r: Run = Run.create(Content.map(map_id), Bot.sample_items(rng_seed), l, rng_seed)
		_reports[key] = Bot.new(policy, rng_seed, l).play(r)
	return _reports[key]


func _wins(map_id: String, policy: String) -> int:
	var wins: int = 0
	for s: int in SEEDS:
		if str(_play(map_id, policy, s)["result"]) == "won":
			wins += 1
	return wins


func _mean_seconds(map_id: String, policy: String) -> float:
	var total: float = 0.0
	for s: int in SEEDS:
		total += float(_play(map_id, policy, s)["seconds"])
	return total / SEEDS.size()


func test_a_perfect_player_wins_bamboo_grove_with_3_stars() -> void:
	for s: int in SEEDS:
		var report: Dictionary = _play("bamboo_grove", "perfect", s)
		assert_eq(str(report["result"]), "won", "seed %d" % s)
		assert_eq(int(report["stars"]), 3, "seed %d" % s)


func test_a_perfect_player_wins_the_later_maps_with_2_or_3_stars() -> void:
	for map_id: String in ["mountain_pass", "castle_town"]:
		for s: int in SEEDS:
			var report: Dictionary = _play(map_id, "perfect", s)
			assert_eq(str(report["result"]), "won", "%s seed %d" % [map_id, s])
			assert_gte(int(report["stars"]), 2, "%s seed %d" % [map_id, s])


func test_a_typical_player_wins_bamboo_grove_with_2_stars_or_more() -> void:
	for s: int in SEEDS:
		var report: Dictionary = _play("bamboo_grove", "typical", s)
		assert_eq(str(report["result"]), "won", "seed %d" % s)
		assert_gte(int(report["stars"]), 2, "seed %d" % s)


func test_a_typical_player_wins_every_map_at_least_4_times_in_5() -> void:
	for map_id: String in MAPS:
		assert_gte(_wins(map_id, "typical"), 4, map_id)


func test_a_player_who_never_answers_loses_by_wave_4() -> void:
	for map_id: String in MAPS:
		for s: int in SEEDS:
			var report: Dictionary = _play(map_id, "lazy", s)
			assert_eq(str(report["result"]), "lost", "%s seed %d" % [map_id, s])
			assert_lte(int(report["wave"]), 4, "%s seed %d" % [map_id, s])


func test_towers_alone_cannot_hold_without_breaking_shields() -> void:
	for s: int in SEEDS:
		var report: Dictionary = _play("bamboo_grove", "no_break", s)
		assert_lte(int(report["stars"]), 1, "seed %d: grinding through shields never earns more than a clear" % s)
	var wins: int = _wins("bamboo_grove", "no_break")
	assert_true(wins * 2 < SEEDS.size(), "most runs that never break a shield are lost (won %d)" % wins)
	for map_id: String in ["mountain_pass", "castle_town"]:
		assert_eq(_wins(map_id, "no_break"), 0, map_id)


func test_a_run_takes_about_6_to_8_minutes() -> void:
	for map_id: String in MAPS:
		for s: int in SEEDS:
			assert_between(float(_play(map_id, "perfect", s)["seconds"]), 240.0, 480.0, "%s perfect, seed %d" % [map_id, s])
			assert_between(float(_play(map_id, "typical", s)["seconds"]), 330.0, 660.0, "%s typical, seed %d" % [map_id, s])
		var perfect: float = _mean_seconds(map_id, "perfect")
		var typical: float = _mean_seconds(map_id, "typical")
		assert_between(perfect, 270.0, 420.0, map_id + ": a fast player's mean run")
		assert_between(typical, 360.0, 540.0, map_id + ": a typical player's mean run")
		assert_between((perfect + typical) / 2.0, 360.0, 480.0, map_id + ": between a fast and a typical player")


## The client asks for 30 items; a learner with a small deck may get fewer.
const SESSION_SIZES: Array[int] = [24, 30]


func test_the_question_budget_never_leaves_a_shield_unbreakable() -> void:
	for size: int in SESSION_SIZES:
		for map_id: String in MAPS:
			for policy: String in ["perfect", "typical", "no_break"]:
				for s: int in SEEDS:
					var l: Loadout = Loadout.from_owned({})
					var r: Run = Run.create(Content.map(map_id), Bot.sample_items(s, size), l, s)
					var bot := Bot.new(policy, s, l)
					var stuck: Array[String] = []
					var spent: Array[int] = [0]
					bot.on_events = func(events: Array[Dictionary]) -> void:
						for y: Yokai in r.yokai:
							# The open question was counted when asked and may still break a layer.
							var left: int = r.questions_left(y.item) + (1 if y.item == bot.open_item else 0)
							if not y.dead and y.item != "" and y.shield_layers > left:
								stuck.append("%s at %.1fs: %d layers, %d questions left" % [y.item, r.time, y.shield_layers, r.questions_left(y.item)])
						for e: Dictionary in events:
							if str(e["type"]) == "shield_spent":
								spent[0] += 1
					bot.play(r)
					var label: String = "%s %s seed %d, %d items" % [map_id, policy, s, size]
					assert_eq(stuck, [] as Array[String], label)
					for item: String in r.asked:
						assert_lte(int(r.asked[item]), Tasks.MAX_PER_ITEM, label)
					if policy != "typical":
						assert_eq(spent[0], 0, label + ": without misses the reserve covers every shield")
