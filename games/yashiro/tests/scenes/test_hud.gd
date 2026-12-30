extends GutTest
## The HUD lays itself out from the viewport: on a phone's 2400×1080, on 1920×1080 and on 4:3 the
## plates stay on screen, apart, and the combo plate hugs the right edge.

var hud: BattleHud


func before_all() -> void:
	GameSettings.load_translations()
	TranslationServer.set_locale("en")


func before_each() -> void:
	hud = BattleHud.new()
	add_child_autofree(hud)
	var leave := Button.new()
	hud.attach_leave(leave)


func _plates() -> Array[Rect2]:
	var out: Array[Rect2] = []
	for c: Node in hud.get_children():
		if c is NinePatchRect or c is Button:
			out.append((c as Control).get_rect())
	return out


func test_the_top_bar_fits_every_screen() -> void:
	for screen: Vector2 in [Vector2(1920, 1080), Vector2(2400, 1080), Vector2(1920, 1440)]:
		hud.layout(screen)
		var plates: Array[Rect2] = _plates()
		assert_eq(plates.size(), 4, "spirit and lives, Leave, wave, combo")
		var seen: Array[Rect2] = []
		for r: Rect2 in plates:
			assert_true(Rect2(Vector2.ZERO, screen).encloses(r), "%s on a %s screen" % [r, screen])
			for other: Rect2 in seen:
				assert_false(r.intersects(other), "%s clear of %s on %s" % [r, other, screen])
			seen.append(r)
		var right_edge: float = 0.0
		for r: Rect2 in plates:
			right_edge = maxf(right_edge, r.end.x)
		assert_almost_eq(right_edge, screen.x - BattleHud.MARGIN, 0.5, "the combo sits at the right edge of %s" % screen)


func test_the_combo_meter_fills_with_the_time_left() -> void:
	var run: Run = preload("res://tests/sim/fixture.gd").run()
	run.answered(true)
	run.answered(true)
	hud.sync(run, 1.0)
	var full: float = hud._fill.size.x
	hud.sync(run, 0.5)
	assert_almost_eq(hud._fill.size.x, full * 0.5, 1.0)
