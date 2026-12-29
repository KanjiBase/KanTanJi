extends GutTest
## What pads and yokai show of the new rules: a tower's warning before a strike and its flash when
## hit, ruins marked for rebuilding, the lock in a wave, the ability's cooldown ring, the range
## circle and a blizzard's cut; a yokai's green heal after a missed break, the New word label, and
## shield rings placed from the kind's manifest numbers.


func before_all() -> void:
	GameSettings.load_translations()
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


func test_healed_rises_clear_of_a_teaching_yokais_labels() -> void:
	var v: YokaiView = _view(_yokai(&"nopperabo"))
	v.position = Vector2(500, 600)
	v.mark_new("New word")
	v.teach("電車\nでんしゃ · train")
	var at: Vector2 = Battle.healed_at(v, -INF)
	assert_gt(at.y - Battle.HEALED_RISE, v.labels_top() + 32.0 + 76.0, "it ends below the New word label and the word")
	assert_gte(absf(at.x - v.position.x), Battle.HEALED_SIDE, "beside the body")
	var plain: YokaiView = _view(_yokai(&"kappa"))
	plain.position = Vector2(500, 600)
	assert_lt(Battle.healed_at(plain, -INF).y, plain.centre().y, "over the head when nothing is there")
	plain.position = Vector2(500, 120)
	assert_gte(Battle.healed_at(plain, 100.0).y - Battle.HEALED_RISE, 100.0, "never rising under the HUD")


func test_labels_on_a_top_path_stay_below_the_hud() -> void:
	var v: YokaiView = _view(_yokai(&"nopperabo"))
	v.position = Vector2(500, 60)
	v.label_floor = 0.0
	v.mark_new("New word")
	v.teach("電車\nでんしゃ · train")
	assert_gte(v.labels_top(), 0.0)
	v.position = Vector2(500, 700)
	v.advance(0.016)
	assert_lt(v.labels_top(), v.centre().y, "with room, over the head as before")


func test_a_pooled_view_forgets_the_label() -> void:
	var v: YokaiView = _view(_yokai(&"nopperabo"))
	v.mark_new("New word")
	v.setup(_yokai(&"kappa"))
	assert_eq(v.new_label(), "")


func test_shield_rings_follow_the_kinds_manifest_numbers() -> void:
	var id: String = "yokai.kappa.walk"
	var saved: Dictionary = Assets._entries[id].duplicate()
	var feet: Vector2 = Assets.anchor(StringName(id))
	Assets._entries[id]["shield"] = [feet.x + 10.0, feet.y - 40.0]
	Assets._entries[id]["shield_radius"] = 50.0
	var spec: Vector3 = YokaiView.shield_spec(StringName(id), 2.0)
	Assets._entries[id] = saved
	assert_almost_eq(spec.x, 20.0, 0.01)
	assert_almost_eq(spec.y, -80.0, 0.01)
	assert_almost_eq(spec.z, 100.0, 0.01, "scaled with the view")


func test_every_kinds_rings_sit_on_its_body() -> void:
	for kind: String in Rules.current.yokai:
		var walk := StringName("yokai.%s.walk" % kind)
		var spec: Vector3 = YokaiView.shield_spec(walk, 1.0)
		var feet: Vector2 = Assets.anchor(walk)
		assert_lt(spec.y, 0.0, kind + " above the feet")
		assert_lt(-spec.y, feet.y, kind + " below the head")
		assert_gt(spec.z, 10.0, kind + " has a ring size")


func test_the_rings_mirror_with_the_yokai() -> void:
	var view: YokaiView = _view(_yokai(&"kitsune", 2))
	var right: float = view.centre().x - view.position.x
	assert_gt(right, 0.0, "the fox's body sits right of its feet")
	view.face(-1)
	assert_almost_eq(view.centre().x - view.position.x, -right, 0.01)


func test_a_hit_half_resisted_or_more_shows_the_puff() -> void:
	assert_true(Battle.shows_resisted({"resisted": 0.75}))
	assert_true(Battle.shows_resisted({"resisted": 0.5}), "kappa vs spirit, kitsune vs area: the smallest resistance in content")
	assert_false(Battle.shows_resisted({"resisted": 0.2}))
	assert_false(Battle.shows_resisted({}), "a hit from the old sim has no resisted")


func test_every_resistance_in_content_is_big_enough_to_show() -> void:
	for kind: String in Rules.current.yokai:
		var r: Dictionary = Rules.current.kind(StringName(kind)).get("resist", {})
		for k: String in r:
			if float(r[k]) > 0.0:
				assert_true(Battle.shows_resisted({"resisted": float(r[k])}), "%s resists %s" % [kind, k])


func test_the_puff_names_the_shooters_damage_type_or_the_kinds_strongest() -> void:
	assert_eq(Battle.resisted_type(&"hitodama", &"spirit"), &"spirit")
	assert_eq(Battle.resisted_type(&"hitodama", &""), &"physical", "hitodama shrug off physical damage")
	assert_eq(Battle.resisted_type(&"kitsune", null), &"area")
	assert_eq(Battle.resisted_type(&"kitsune", "area"), &"area", "the sim names area when area took most of the hit")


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


func test_every_prop_ground_and_path_a_board_draws_is_in_the_manifest() -> void:
	for map_id: String in Content.map_ids():
		assert_true(Assets.has(StringName("map.%s.ground" % map_id)), map_id)
		for spec: Array in Board.PROPS.get(map_id, []):
			var id := String(spec[0])
			assert_true(Assets.has(StringName(id + ".sway") if Board.SWAY_LOOPS.has(id) else StringName(id)), id)
	for id: StringName in Board.PATH_TEXTURE.values():
		assert_true(Assets.has(id), String(id))


## Fireworks light the festival without whiting it out: they burst above the top lane, are drawn
## under the towers and yokai, and lighten the board only part of the way.
func test_fireworks_stay_in_the_sky_under_the_yokai() -> void:
	var board := Board.new()
	add_child_autofree(board)
	var map: Dictionary = Content.map("festival_night")
	board.build(map)
	var w := BoardWeather.new()
	add_child_autofree(w)
	var lit: Array[float] = [0.0]
	w.lighten = func(k: float) -> void: lit[0] = maxf(lit[0], k)
	w.setup("festival_night")
	board.put_under_entities(w.sky())
	assert_eq(w.sky().get_parent(), board)
	assert_lt(w.sky().get_index(), board.entities.get_index(), "drawn under the towers and yokai")
	var top_lane: float = INF
	for path: Variant in map["paths"]:
		for p: Variant in path:
			top_lane = minf(top_lane, float(p[1]))
	w.fireworks(4.0)
	var seen: int = 0
	for i: int in 50:
		w._process(0.1)
		for at: Vector2 in w.shells():
			seen += 1
			assert_between(at.y, BoardWeather.SKY_BAND.x, BoardWeather.SKY_BAND.y)
			assert_lt(at.y + BoardWeather.SHELL_RADIUS * 0.5, top_lane, "a shell bursts above the top lane")
	assert_gt(seen, 0)
	assert_lte(lit[0], BoardWeather.GLOW_LIGHTEN, "the board is lit part of the way, never to day")


func test_the_festival_is_lit_at_its_stalls_and_lanterns() -> void:
	var board := Board.new()
	add_child_autofree(board)
	var map: Dictionary = Content.map("festival_night")
	board.build(map)
	var stall: Array = map["stalls"][0]
	var near: bool = false
	for at: Vector2 in board.light_spots():
		near = near or at.distance_to(Vector2(float(stall[0]), float(stall[1]))) < 120.0
	assert_true(near, "a stall's lanterns glow")
	var lights: int = 0
	for c: Node in board.get_children():
		if c is PointLight2D:
			lights += 1
	assert_eq(lights, board.light_spots().size() + 1, "one light per glowing spot, and the shrine")


func test_a_towers_cards_never_cover_the_hud_strip() -> void:
	for tower_y: float in [150.0, 300.0, 500.0, 800.0]:
		var top: float = ActionMenu.cards_centre_y(tower_y) - ActionMenu.CARD.y * 0.5
		assert_gte(top, Battle.HUD_STRIP, "a tower at y %d" % tower_y)
	assert_lt(ActionMenu.cards_centre_y(800.0), 800.0, "above the tower when there is room")


func test_the_build_ring_shows_each_towers_role_and_damage_type() -> void:
	var menu := ActionMenu.new()
	add_child_autofree(menu)
	var r: Run = Run.create(Content.map("bamboo_grove"), Bot.sample_items(3, 24), Loadout.full(), 3)
	menu.open_build(r, Loadout.full(), str(r.pads().keys()[0]), Vector2(960, 540))
	var rects: Array[Rect2] = []
	for id: String in Content.TOWER_IDS:
		var caption: Control = menu.part("caption:" + id)
		assert_not_null(caption, id)
		var role: Array[String] = []
		var damage: Array[String] = []
		for n: Node in caption.find_children("*", "", true, false):
			if n is Label and (n as Label).text == tr(ActionMenu.role_key(id)):
				role.append((n as Label).text)
			if n is TextureRect and n.has_meta(&"damage_type"):
				damage.append(str(n.get_meta(&"damage_type")))
				assert_eq((n as TextureRect).texture, Assets.still(StringName("ui.damage." + str(n.get_meta(&"damage_type")))))
		assert_eq(role.size(), 1, id + " shows its role")
		assert_eq(damage, [str(Rules.current.tower(id)["damage_type"])] as Array[String], id + " shows its damage type")
		var rect := Rect2(caption.position, caption.size)
		for other: Rect2 in rects:
			assert_false(rect.intersects(other), id + "'s caption overlaps another")
		rects.append(rect)


## Every role line a build slot or upgrade card shows, in both languages, fits its two lines at a
## size the menu allows, and the card's two lines end above its price.
func test_every_role_line_fits_its_slot_and_card_in_both_languages() -> void:
	var card_keys: Array[String] = ["role.tier2"]
	for id: String in Rules.current.towers:
		for b: String in ["a", "b"]:
			card_keys.append("role.branch." + str(Rules.current.tower(id)["branches"][b]["id"]))
	var font: Font = Assets.font(&"ui")
	var card_lines: float = (font.get_height(ActionMenu.CARD_ROLE_LARGEST) + ActionMenu.CARD_ROLE_SPACING) * ActionMenu.CARD_ROLE_LINES
	assert_lte(ActionMenu.CARD_ROLE_Y + card_lines, ActionMenu.CARD_PRICE_Y + 4.0, "two role lines end above the price")
	for lang: String in ["en", "cs"]:
		TranslationServer.set_locale(lang)
		for key: String in card_keys:
			assert_true(UiTheme.text_fits(tr(key), ActionMenu.CARD_ROLE_WIDTH, ActionMenu.CARD_ROLE_LINES, ActionMenu.ROLE_SMALLEST),
				"%s %s fits the card" % [lang, key])
		for id: String in Content.TOWER_IDS:
			assert_true(UiTheme.text_fits(tr(ActionMenu.role_key(id)), ActionMenu.CAPTION.x, ActionMenu.CAPTION_ROLE_LINES, ActionMenu.ROLE_SMALLEST),
				"%s %s fits the build slot" % [lang, id])
	TranslationServer.set_locale("en")


func test_a_top_row_tower_keeps_its_badge_and_warning_on_the_board() -> void:
	var low: PadView = _pad(_tower())
	low.setup("p1", Vector2(500, 600))
	assert_eq(low.badge_offset(), PadView.BADGE_OFFSET)
	var top: PadView = _pad(_tower())
	top.setup("p2", Vector2(500, 40))
	assert_gte(top.position.y + top.badge_offset().y - PadView.BADGE_RADIUS, 0.0, "badge below the map's top edge")
	assert_gte(top.position.y + top.threat_offset().y - 34.0, 0.0, "warning below the map's top edge")


func test_it_rains_at_rashomon_only() -> void:
	for map_id: String in ["rashomon", "bamboo_grove"]:
		var w := BoardWeather.new()
		add_child_autofree(w)
		w.setup(map_id)
		assert_eq(w.is_raining(), map_id == "rashomon", map_id)


func test_the_snowy_temples_ice_lies_on_its_path() -> void:
	var board := Board.new()
	add_child_autofree(board)
	board.build(Content.map("snow_temple"))
	var ice: int = 0
	for c: Node in board.get_children():
		if c is Sprite2D and (c as Sprite2D).texture == Assets.texture(&"map.prop.ice"):
			ice += 1
			assert_lt(board.path_distance((c as Sprite2D).position), 1.0)
	assert_gt(ice, 4)


func test_the_info_card_opens_and_closes() -> void:
	var parent := Control.new()
	add_child_autofree(parent)
	InfoCard.open(parent, &"yokai", "hitodama")
	var card: InfoCard = parent.get_child(0) as InfoCard
	assert_not_null(card)
	assert_eq(card.kind, &"yokai")
	card.close()
	await wait_frames(2)
	assert_eq(parent.get_child_count(), 0, "Close removes it")


func test_the_info_card_says_what_a_yokai_resists() -> void:
	var takes: Array = InfoCard.facts(&"yokai", "hitodama")["takes"]
	assert_eq(takes, [{"type": "physical", "percent": 25}], "hitodama take a quarter of physical damage")


func test_the_info_card_of_a_tower_names_its_damage_type() -> void:
	var keys: Array = []
	for n: Dictionary in InfoCard.facts(&"tower", "onmyoji")["numbers"]:
		keys.append(n["value_key"])
	assert_has(keys, "card.damage.spirit")
