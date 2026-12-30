extends GutTest
## Damage types and resistances, and the warnings before a yokai strikes a tower.

const F := preload("res://tests/sim/fixture.gd")


func _hit_on(events: Array[Dictionary], uid: int) -> Dictionary:
	for e: Dictionary in F.of_type(events, "hit"):
		if int(e["uid"]) == uid:
			return e
	return {}


func test_archer_and_monk_deal_physical_onmyoji_and_miko_spirit_damage() -> void:
	var want: Dictionary = {"archer": "physical", "monk": "physical", "onmyoji": "spirit", "miko": "spirit"}
	var r: Run = F.run(Loadout.full())
	for tower_id: String in want:
		assert_eq(str(Rules.current.tower(tower_id)["damage_type"]), want[tower_id], tower_id)
	assert_eq(F.tower(r, "p1", "archer").damage_type, &"physical")
	assert_eq(F.tower(r, "p2", "onmyoji").damage_type, &"spirit")


func test_wisps_and_ghosts_take_a_quarter_of_physical_damage() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var archer: Tower = F.tower(r, "p1", "archer")
	for kind: StringName in [&"hitodama", &"yurei"]:
		var y: Yokai = F.place(r, "", kind, 0, 1000.0)
		y.phase_left = 0
		r._flush()
		r._fire(archer, y)
		var hit: Dictionary = _hit_on(r._flush(), y.uid)
		assert_almost_eq(float(hit["damage"]), 9.0 * 0.25, 0.001, String(kind))
		assert_almost_eq(float(hit["resisted"]), 0.75, 0.001, String(kind))


func test_kappa_and_nurikabe_take_half_of_spirit_damage() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	for kind: StringName in [&"kappa", &"nurikabe"]:
		var y: Yokai = F.place(r, "", kind, 0, 1000.0)
		r._damage(y, 10.0, null, false, false, &"spirit")
		assert_almost_eq(y.max_hp - y.hp, 5.0, 0.001, String(kind))
		var physical: Yokai = F.place(r, "", kind, 0, 1000.0)
		r._damage(physical, 10.0, null, false, false, &"physical")
		assert_almost_eq(physical.max_hp - physical.hp, 10.0, 0.001, String(kind) + " physical")


func test_an_ability_hits_with_its_towers_damage_type() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "far", "onmyoji")
	var kappa: Yokai = F.place(r, "word:yama", &"kappa", 0, 1500.0)
	t.charge = 1.0
	r.cast(t.uid)
	var base: float = float(Rules.current.tower("onmyoji")["ability"]["damage"])
	assert_almost_eq(kappa.max_hp - kappa.hp, base * 0.5, 0.001)


func test_area_resist_and_type_resist_stack() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var fox: Yokai = F.place(r, "word:akai", &"kitsune", 0, 1000.0)
	r._flush()
	r._damage(fox, 10.0, null, true, false, &"spirit")
	var hit: Dictionary = _hit_on(r._flush(), fox.uid)
	assert_almost_eq(float(hit["damage"]), 5.0, 0.001)
	assert_almost_eq(float(hit["resisted"]), 0.5, 0.001)
	assert_eq(StringName(hit["resisted_by"]), &"area", "the puff names area, not the talisman's spirit")


func test_an_oni_warns_before_its_club_lands_and_holding_it_calls_the_blow_off() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	var oni: Yokai = F.place(r, "word:hashiru", &"oni", 2, 1000.0, 100000.0)
	oni.speed = 0.0
	var club: Dictionary = Rules.current.kind(&"oni")["traits"]["club"]
	var events: Array[Dictionary] = F.steps(r, 0.1)
	var threat: Dictionary = F.of_type(events, "tower_threat")[0]
	assert_eq(int(threat["tower_uid"]), t.uid)
	assert_eq(int(threat["by_uid"]), oni.uid)
	assert_eq(float(threat["seconds"]), float(club["windup"]))
	assert_gte(float(club["windup"]), 2.0, "a few seconds to react")
	events = F.steps(r, float(club["windup"]) - 0.3)
	assert_eq(t.hp, t.max_hp, "nothing lands during the warning")
	r._add_status(oni, "stun", 1.0)
	events = F.steps(r, 0.5)
	assert_eq(t.hp, t.max_hp, "a held oni loses its blow")
	assert_eq(F.of_type(events, "threat_cancelled").size(), 1)


func test_the_warned_club_lands_when_the_wind_up_ends() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	var oni: Yokai = F.place(r, "word:hashiru", &"oni", 2, 1000.0, 100000.0)
	oni.speed = 0.0
	var club: Dictionary = Rules.current.kind(&"oni")["traits"]["club"]
	var events: Array[Dictionary] = F.steps(r, float(club["windup"]) + 0.1)
	assert_eq(t.max_hp - t.hp, float(club["damage"]))
	assert_eq(int(F.of_type(events, "tower_hit")[0]["by_uid"]), oni.uid)


func test_killing_a_striker_calls_its_blow_off() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	var oni: Yokai = F.place(r, "word:hashiru", &"oni", 0, 1000.0, 100000.0)
	oni.speed = 0.0
	F.steps(r, 0.1)
	r._damage(oni, 1000000.0, null, false)
	var events: Array[Dictionary] = F.steps(r, 3.0)
	assert_eq(t.hp, t.max_hp)
	assert_eq(F.of_type(events, "threat_cancelled").size(), 1)


func test_a_kamaitachi_is_warned_of_before_it_slashes() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p2", "archer")
	var weasel: Yokai = F.place(r, "word:yama", &"kamaitachi", 5, 700.0, 100000.0)
	var warned_at: float = -1.0
	var slashed_at: float = -1.0
	for n: int in 150:
		for e: Dictionary in r.step():
			if str(e["type"]) == "tower_threat" and int(e["tower_uid"]) == t.uid:
				warned_at = r.time
				assert_eq(int(e["by_uid"]), weasel.uid)
			if str(e["type"]) == "tower_hit" and int(e["tower_uid"]) == t.uid:
				slashed_at = r.time
	assert_gt(warned_at, 0.0, "warned")
	assert_gt(slashed_at, warned_at)
	assert_gte(slashed_at - warned_at, 1.5, "seconds ahead, not a frame")


func test_a_rokurokubi_stops_to_strike_a_tower_then_walks_on() -> void:
	var r: Run = F.run()
	F.empty_wave(r)
	var t: Tower = F.tower(r, "p1", "archer")
	var neck: Yokai = F.place(r, "word:yama", &"rokurokubi", 0, 800.0, 100000.0)
	var strike: Dictionary = Rules.current.kind(&"rokurokubi")["traits"]["neck"]
	var events: Array[Dictionary] = []
	while F.of_type(events, "tower_threat").is_empty():
		events = r.step()
	var stopped_at: float = neck.distance
	F.steps(r, float(strike["windup"]) * 0.5)
	assert_eq(neck.distance, stopped_at, "it stands still while its neck reaches")
	F.steps(r, float(strike["windup"]) * 0.5 + 0.1)
	assert_eq(t.max_hp - t.hp, float(strike["damage"]))
	F.steps(r, 1.0)
	assert_gt(neck.distance, stopped_at, "then walks on")
	assert_gt(float(strike["range"]), t.range_px() * 0.9, "it strikes from about a tower's reach")
