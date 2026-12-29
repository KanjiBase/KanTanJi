extends GutTest
## What pads and yokai show of the new rules: a tower's warning before a strike and its flash when
## hit, ruins marked for rebuilding, the lock in a wave, the ability's cooldown ring, the range
## circle and a blizzard's cut; a yokai's green heal after a missed break, the New word label, and
## shield rings placed from the kind's manifest numbers.


func before_all() -> void:
	GameSettings.load_translations()
	Battle.load_battle_strings()
	TranslationServer.set_locale("en")


func _tower() -> Tower:
	var t := Tower.new()
	t.uid = 3
	t.tower_id = "archer"
	t.max_hp = 100.0
	t.hp = 100.0
	return t


func _pad(t: Tower) -> PadView:
	var pad := PadView.new()
	add_child_autofree(pad)
	pad.sync(t, 0.0)
	return pad


func test_a_threatened_tower_warns_until_struck() -> void:
	var pad: PadView = _pad(_tower())
	pad.threaten(2.0)
	assert_true(pad.is_threatened())
	pad.advance(1.0)
	assert_true(pad.is_threatened(), "the countdown runs")
	pad.struck()
	assert_false(pad.is_threatened(), "the blow landed")


func test_a_warning_ends_by_itself_when_the_strike_does_not_come() -> void:
	var pad: PadView = _pad(_tower())
	pad.threaten(1.0)
	pad.advance(1.1)
	assert_false(pad.is_threatened())


func test_ruins_say_to_rebuild_in_prepare() -> void:
	var t: Tower = _tower()
	t.ruined = true
	var pad: PadView = _pad(t)
	var shown: bool = false
	for c: Node in pad.get_child(pad.get_child_count() - 1).get_children():
		if c is Label and (c as Label).visible and (c as Label).text == "Rebuild in Prepare":
			shown = true
	assert_true(shown)


func test_a_pad_in_a_wave_says_why_not() -> void:
	var pad: PadView = _pad(null)
	pad.say_locked("Between waves")
	assert_eq(pad.lock_note(), "Between waves")
	pad.advance(PadView.LOCK_SECONDS + 0.1)
	assert_eq(pad.lock_note(), "")


func test_the_ability_rests_after_a_cast() -> void:
	var pad: PadView = _pad(_tower())
	pad.sync_ability(20.0, 30.0)
	assert_true(pad.ability_cooling())
	pad.sync_ability(0.0, 30.0)
	assert_false(pad.ability_cooling())


func test_the_range_circle_shows_with_the_blizzard_cut() -> void:
	var pad: PadView = _pad(_tower())
	assert_false(pad.range_shown())
	pad.show_range(true, 250.0, 0.2)
	assert_true(pad.range_shown())


func _yokai(kind: StringName, layers: int = 1) -> Yokai:
	var y := Yokai.new()
	y.uid = 9
	y.kind = kind
	y.shield_layers = layers
	y.hp = 30.0
	y.max_hp = 100.0
	return y


func _view(y: Yokai) -> YokaiView:
	var v := YokaiView.new()
	add_child_autofree(v)
	v.setup(y)
	return v


func test_a_missed_break_heals_with_a_green_refill() -> void:
	var y: Yokai = _yokai(&"kappa")
	var v: YokaiView = _view(y)
	y.hp = y.max_hp
	v.heal_full()
	assert_true(v.is_healing())
	v.advance(YokaiView.HEAL_SECONDS + 0.05)
	assert_false(v.is_healing())


func test_a_nopperabo_wears_the_new_word_label_until_it_dies() -> void:
	var v: YokaiView = _view(_yokai(&"nopperabo"))
	v.mark_new("New word")
	assert_eq(v.new_label(), "New word")
	v.die()
	assert_eq(v.new_label(), "")


func test_a_pooled_view_forgets_the_label() -> void:
	var v: YokaiView = _view(_yokai(&"nopperabo"))
	v.mark_new("New word")
	v.setup(_yokai(&"kappa"))
	assert_eq(v.new_label(), "")


func test_shield_rings_follow_the_kinds_manifest_numbers() -> void:
	var id: String = "yokai.kappa.walk"
	var saved: Dictionary = Assets._entries[id].duplicate()
	var feet: Vector2 = Assets.anchor(StringName(id))
	Assets._entries[id]["shield_anchor"] = [feet.x + 10.0, feet.y - 40.0]
	Assets._entries[id]["shield_radius"] = 50.0
	var spec: Vector3 = YokaiView.shield_spec(StringName(id), false, 1.0)
	Assets._entries[id] = saved
	assert_almost_eq(spec.x, 10.0, 0.01)
	assert_almost_eq(spec.y, -40.0, 0.01)
	assert_almost_eq(spec.z, 50.0, 0.01)


func test_without_manifest_numbers_the_ring_sits_above_the_feet_around_the_body() -> void:
	for kind: StringName in [&"kappa", &"oni"]:
		var spec: Vector3 = YokaiView.shield_spec(StringName("yokai.%s.walk" % kind), kind == &"oni", 1.0)
		var feet: Vector2 = Assets.anchor(StringName("yokai.%s.walk" % kind))
		assert_lt(spec.y, 0.0, "above the feet")
		assert_gt(-spec.y, feet.y * 0.25)
		assert_lt(-spec.y, feet.y * 0.75, "about the body's middle")


func test_a_hit_mostly_resisted_shows_the_puff() -> void:
	assert_true(Battle.shows_resisted({"resisted": 0.75}))
	assert_false(Battle.shows_resisted({"resisted": 0.5}))
	assert_false(Battle.shows_resisted({}), "a hit from the old sim has no resisted")


func test_the_puff_names_the_shooters_damage_type_or_the_kinds_strongest() -> void:
	assert_eq(Battle.resisted_type(&"hitodama", &"spirit"), &"spirit")
	assert_eq(Battle.resisted_type(&"hitodama", &""), &"physical", "hitodama shrug off physical damage")
	assert_eq(Battle.resisted_type(&"kitsune", null), &"area")


func test_the_effects_pool_the_resisted_puffs() -> void:
	var fx := BattleEffects.new()
	add_child_autofree(fx)
	for i: int in BattleEffects.PUFFS + 3:
		fx.resisted(Vector2(100, 100), &"physical", "resisted")
	assert_eq(fx.puffs_shown(), BattleEffects.PUFFS, "no more than the pool, nothing allocated")
	fx._process(BattleEffects.PUFF_SECONDS + 0.1)
	assert_eq(fx.puffs_shown(), 0)


func test_the_board_slides_up_only_as_far_as_the_target_needs() -> void:
	var sheet_top: float = 648.0
	assert_eq(Battle.pan_for(300.0, sheet_top, 432.0), 0.0, "clear already")
	assert_almost_eq(Battle.pan_for(700.0, sheet_top, 432.0), -(700.0 - (sheet_top - Battle.PAN_CLEARANCE)), 0.01)
	assert_eq(Battle.pan_for(5000.0, sheet_top, 432.0), -432.0, "never more than the sheet is high")


func test_the_flying_route_is_not_drawn_as_a_road() -> void:
	var board := Board.new()
	add_child_autofree(board)
	board.build(Content.map("castle_town"))
	assert_eq(board.flying_path(), 1)
	var roads: int = 0
	for c: Node in board.get_children():
		if c is Line2D and (c as Line2D).texture != null:
			roads += 1
	assert_eq(roads, 1, "only the walking path is a textured road")


func test_new_map_art_falls_back_to_existing_art() -> void:
	for id: StringName in [&"map.prop.stall", &"map.snow_temple.ground", &"map.prop.gate_rashomon"]:
		assert_true(Assets.has(Board.art(id)), String(id))


func test_the_info_card_opens_and_closes() -> void:
	var parent := Control.new()
	add_child_autofree(parent)
	InfoCardShim.open(parent, &"yokai", "hitodama")
	if ResourceLoader.exists(InfoCardShim.SHARED):
		pass_test("the shared card is in; its own tests cover it")
		return
	var card: InfoCardShim = InfoCardShim.find(parent)
	assert_not_null(card)
	assert_eq(card.kind, &"yokai")
	assert_true(InfoCardShim.lines_of(&"yokai", "hitodama").size() >= 2, "numbers and the physical resistance")


func test_the_info_card_of_a_tower_names_its_damage_type() -> void:
	var lines: PackedStringArray = InfoCardShim.lines_of(&"tower", "onmyoji")
	assert_true(lines.has("Spirit damage"), str(lines))
