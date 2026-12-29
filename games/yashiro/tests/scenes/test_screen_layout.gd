extends GutTest
## The menus lay themselves out from the viewport: at 1920×1080, on a phone's 2400×1080 and on
## 4:3 (1920×1440) every part of the title, connect, maps, shrine, results and help screens stays
## on screen and clear of the others.

const Title := preload("res://scenes/title/title.gd")
const ConnectScreen := preload("res://scenes/connect/connect_screen.gd")
const MapSelect := preload("res://scenes/maps/map_select.gd")
const ShrineScreen := preload("res://scenes/shrine/shrine.gd")
const Results := preload("res://scenes/results/results.gd")
const SCREENS: Array[Vector2] = [Vector2(1920, 1080), Vector2(2400, 1080), Vector2(1920, 1440)]


func _check(rects: Dictionary, screen: Vector2, what: String, overlap_ok: Array = []) -> void:
	var flat: Array = []
	for key: String in rects:
		if rects[key] is Array:
			for i: int in (rects[key] as Array).size():
				flat.append(["%s %d" % [key, i], rects[key][i]])
		else:
			flat.append([key, rects[key]])
	var all := Rect2(Vector2.ZERO, screen)
	for i: int in flat.size():
		var a: Rect2 = flat[i][1]
		assert_true(all.encloses(a), "%s: %s %s inside %s" % [what, flat[i][0], a, screen])
		assert_gt(a.size.x, 0.0, "%s: %s has a width" % [what, flat[i][0]])
		assert_gt(a.size.y, 0.0, "%s: %s has a height" % [what, flat[i][0]])
		for j: int in range(i + 1, flat.size()):
			var pair: String = "%s/%s" % [flat[i][0], flat[j][0]]
			if overlap_ok.has(pair):
				continue
			assert_false(a.intersects(flat[j][1]), "%s on %s: %s clear of %s" % [what, screen, flat[i][0], flat[j][0]])


func test_the_title_fits_every_screen() -> void:
	for screen: Vector2 in SCREENS:
		_check(Title.layout_rects(screen), screen, "title")


func test_the_connect_screen_fits_every_screen() -> void:
	for screen: Vector2 in SCREENS:
		_check(ConnectScreen.layout_rects(screen), screen, "connect")


func test_six_maps_fit_every_screen() -> void:
	for screen: Vector2 in SCREENS:
		var r: Dictionary = MapSelect.layout_rects(screen, 6)
		_check(r, screen, "maps")
		for card: Rect2 in r["cards"]:
			assert_gte(card.size.y, 300.0, "a map card is big enough to read on %s" % screen)


func test_the_maps_list_all_six() -> void:
	var ids: PackedStringArray = MapSelect.map_list()
	assert_eq(ids.size(), 6)
	assert_eq(ids[0], "bamboo_grove")
	assert_eq(ids[5], "rashomon")
	for i: int in range(1, ids.size()):
		assert_eq(MapSelect.unlock_after(ids[i]), ids[i - 1], "%s opens after %s" % [ids[i], ids[i - 1]])


func test_a_map_thumbnail_draws_every_walking_path() -> void:
	GameSettings.load_translations()
	for id: String in MapSelect.map_list():
		var map: Dictionary = Content.map(id)
		var walking: int = (map["paths"] as Array).size() - (1 if map.get("flying_path") != null else 0)
		var card := MapSelect.MapCard.new()
		card.map_id = id
		card.open = true
		card.size = Vector2(560, 420)
		add_child_autofree(card)
		var drawn: int = 0
		for c: Node in card.get_children():
			if c is Line2D and (c as Line2D).points.size() > 1:
				drawn += 1
		assert_eq(drawn, walking, id)
	assert_eq((Content.map("festival_night")["paths"] as Array).size(), 2, "the festival has two lanes to draw")


func test_a_map_opens_after_the_one_before_is_cleared() -> void:
	assert_true(MapSelect.is_open("bamboo_grove", {}))
	assert_false(MapSelect.is_open("mountain_pass", {}))
	assert_true(MapSelect.is_open("mountain_pass", {"stars": {"bamboo_grove": 1}}))
	assert_true(MapSelect.is_open("mountain_pass", {"opened": ["mountain_pass"]}))


func test_the_shrine_fits_every_screen() -> void:
	for screen: Vector2 in SCREENS:
		var r: Dictionary = ShrineScreen.layout_rects(screen)
		_check(r, screen, "shrine")
		assert_gte((r["shelf"] as Rect2).size.x, ShrineScreen.TILE.x * 3, "three large items a row on %s" % screen)


func test_the_results_fit_every_screen() -> void:
	for screen: Vector2 in SCREENS:
		_check(Results.layout_rects(screen), screen, "results")


func test_the_help_fits_every_screen() -> void:
	for screen: Vector2 in SCREENS:
		var r: Dictionary = HelpOverlay.layout_rects(screen)
		_check(r, screen, "help")
		assert_eq((r["cards"] as Array).size(), HelpOverlay.STEPS.size())


func test_the_title_layers_drift_gently() -> void:
	for layer: int in Title.LAYERS:
		for t: float in [0.0, 3.0, 17.5, 60.0]:
			var d: Vector2 = Title.drift(layer, t)
			assert_lte(absf(d.x), Title.OVERSCAN, "a layer never shows its edge")
			assert_lte(absf(d.y), Title.OVERSCAN)
	assert_lt(absf(Title.drift(0, 5.0).x - Title.drift(0, 5.1).x), 1.0, "slow, not jittery")


func test_the_help_shows_once() -> void:
	assert_false(HelpOverlay.seen({}))
	assert_true(HelpOverlay.seen({"help_seen": true}))
