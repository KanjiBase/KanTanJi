extends GutTest
## The balance targets: answering is clearly the strongest play, never a gate, and never enough to
## do everything (focus, Prepare-only building, cooldowns and rising costs limit it). Bots play whole runs
## on the real maps; the seeds are fixed so a failure is reproducible with sim/balance.gd.
## Run lengths are the time a player spends: battle time (run.time) plus, for every question, the
## part of its answer time the slowed battle does not count (rules question_time_scale).

const SEEDS: Array[int] = [1, 2, 3, 4, 5]
const MAPS: Array[String] = ["bamboo_grove", "mountain_pass", "castle_town", "festival_night", "snow_temple", "rashomon"]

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


func _mean_felt_seconds(map_id: String, policy: String) -> float:
	var total: float = 0.0
	for s: int in SEEDS:
		total += float(_play(map_id, policy, s)["wall_seconds"])
	return total / SEEDS.size()


func test_a_perfect_player_wins_the_first_two_maps_with_3_stars() -> void:
	for map_id: String in ["bamboo_grove", "mountain_pass"]:
		for s: int in SEEDS:
			var report: Dictionary = _play(map_id, "perfect", s)
			assert_eq(str(report["result"]), "won", "%s seed %d" % [map_id, s])
			assert_eq(int(report["stars"]), 3, "%s seed %d" % [map_id, s])


func test_a_perfect_player_wins_the_later_maps_with_2_or_3_stars() -> void:
	for map_id: String in MAPS.slice(2):
		for s: int in SEEDS:
			var report: Dictionary = _play(map_id, "perfect", s)
			assert_eq(str(report["result"]), "won", "%s seed %d" % [map_id, s])
			assert_gte(int(report["stars"]), 2, "%s seed %d" % [map_id, s])


## Answering everything is not enough to have everything: spirit runs short, so even a perfect
## player leaves pads empty or below tier 3 and has to choose what to build.
func test_a_perfect_player_cannot_build_every_pad_to_tier_3() -> void:
	for map_id: String in MAPS.slice(0, 3):
		var pads: int = (Content.map(map_id)["pads"] as Array).size()
		for s: int in SEEDS:
			var report: Dictionary = _play(map_id, "perfect", s)
			var tier_3: int = int((report["tiers"] as Array)[2])
			assert_gte(pads - tier_3, 1, "%s seed %d: %s, %d empty" % [map_id, s, str(report["tiers"]), int(report["empty_pads"])])


func test_a_typical_player_wins_the_first_three_maps_at_least_4_times_in_5() -> void:
	for map_id: String in MAPS.slice(0, 3):
		assert_gte(_wins(map_id, "typical"), 4, map_id)


func test_a_typical_player_wins_the_last_three_maps_at_least_3_times_in_5() -> void:
	for map_id: String in MAPS.slice(3):
		assert_gte(_wins(map_id, "typical"), 3, map_id)


func test_a_player_who_never_answers_loses_by_wave_4() -> void:
	for map_id: String in MAPS:
		for s: int in SEEDS:
			var report: Dictionary = _play(map_id, "lazy", s)
			assert_eq(str(report["result"]), "lost", "%s seed %d" % [map_id, s])
			assert_lte(int(report["wave"]), 4, "%s seed %d" % [map_id, s])


func test_towers_alone_cannot_hold_without_breaking_shields() -> void:
	for map_id: String in MAPS:
		assert_eq(_wins(map_id, "no_break"), 0, map_id)


## The time a player spends, questions included (DESIGN.md "Short runs"): a fast, sure player's
## run averages 6 to 9 minutes, a typical player's 10 to 14, most of it answering.
func test_a_run_takes_6_to_9_minutes_fast_and_10_to_14_typical() -> void:
	for map_id: String in MAPS:
		assert_between(_mean_felt_seconds(map_id, "perfect"), 360.0, 540.0, map_id + ": a fast player's mean run")
		assert_between(_mean_felt_seconds(map_id, "typical"), 600.0, 840.0, map_id + ": a typical player's mean run")


## The bot's clock counts a question as the panel does: the battle runs on at the panel's slowed
## time scale while it is open, and the player spends the rest of the answer time on top.
func test_the_bots_clock_counts_question_time_at_the_panels_scale() -> void:
	var report: Dictionary = _play("bamboo_grove", "typical", 1)
	var scale: float = GameSettings.question_scale(false)
	var expected: float = float(report["seconds"]) + int(report["questions"]) * float(Bot.POLICIES["typical"]["answer_seconds"]) * (1.0 - scale)
	assert_almost_eq(float(report["wall_seconds"]), expected, 0.2)
	assert_gt(int(report["questions"]), 0)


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
