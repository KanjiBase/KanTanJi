extends GutTest
## The HUD says what the player can do now: Start wave in Prepare, Call next wave (with its bonus)
## once a wave has all come on, the focus charges as pips; the coming wave sits in a strip along
## the bottom edge, where no map has its path; gained spirit makes the counter pulse.

const F := preload("res://tests/sim/fixture.gd")
const SCREENS: Array[Vector2] = [Vector2(1920, 1080), Vector2(2400, 1080), Vector2(1920, 1440)]

var hud: BattleHud


func before_all() -> void:
	GameSettings.load_translations()
	Battle.load_battle_strings()
	TranslationServer.set_locale("en")


func before_each() -> void:
	hud = BattleHud.new()
	add_child_autofree(hud)
	hud.attach_leave(Button.new())


func test_start_wave_shows_in_prepare_only_and_waits_for_an_open_question() -> void:
	var r: Run = F.run(Loadout.full())
	hud.sync(r, 0.0)
	assert_true(hud.start_button().visible)
	assert_false(hud.start_button().disabled)
	assert_eq(hud.start_button().text, "Start wave")
	hud.sync(r, 0.0, true)
	assert_true(hud.start_button().disabled, "not while a question is open")
	RunShim.start_wave(r)
	r.step()
	hud.sync(r, 0.0)
	assert_false(hud.start_button().visible)


func test_pressing_start_wave_is_heard() -> void:
	watch_signals(hud)
	hud.start_button().pressed.emit()
	assert_signal_emitted(hud, "start_wave_pressed")


func test_call_next_wave_shows_its_bonus_once_the_wave_has_all_come_on() -> void:
	var r: Run = F.run(Loadout.full())
	RunShim.start_wave(r)
	r.step()
	hud.sync(r, 0.0)
	assert_false(hud.call_button().visible, "the wave is still coming on")
	F.empty_wave(r)
	F.hold_wave(r)
	hud.sync(r, 0.0)
	assert_true(hud.call_button().visible)
	assert_string_contains(hud.call_button().text, str(RunShim.call_bonus(r)))


func test_the_focus_pips_show_whole_charges() -> void:
	var r: Run = F.run(Loadout.full())
	RunShim.start_wave(r)
	F.empty_wave(r)
	hud.sync(r, 0.0)
	assert_eq(hud.focus_pips().lit(), RunShim.focus_max(r))
	RunShim.spend_focus(r)
	RunShim.spend_focus(r)
	hud.sync(r, 0.0)
	assert_eq(hud.focus_pips().lit(), RunShim.focus_max(r) - 2)
	assert_eq(hud.focus_pips().most, RunShim.focus_max(r))


func test_gained_spirit_landing_makes_the_counter_pulse() -> void:
	assert_false(hud.is_spirit_pulsing())
	hud.pulse_spirit()
	assert_true(hud.is_spirit_pulsing())


func test_the_strip_sits_along_the_bottom_off_every_path() -> void:
	for screen: Vector2 in SCREENS:
		var fit: Rect2 = Battle.board_fit(screen)
		var band: Rect2 = WaveStrip.cards_rect(screen, 8)
		band.position.y -= WaveStrip.TAB.y
		band.size.y += WaveStrip.TAB.y
		for id: String in Content.map_ids():
			for raw: Variant in Content.map(id)["paths"]:
				var pts: Array = raw
				for i: int in range(1, pts.size()):
					var a: Vector2 = fit.position + Vector2(float(pts[i - 1][0]), float(pts[i - 1][1])) * fit.size.x
					var b: Vector2 = fit.position + Vector2(float(pts[i][0]), float(pts[i][1])) * fit.size.x
					var half_width: float = Board.PATH_WIDTH * 0.5 * fit.size.x
					var low: float = maxf(a.y, b.y) + half_width
					var crosses_x: bool = maxf(a.x, b.x) >= band.position.x and minf(a.x, b.x) <= band.end.x
					assert_false(crosses_x and low > band.position.y, "%s path clear of the strip on %s" % [id, screen])


func test_the_strip_leaves_the_wave_button_free() -> void:
	for screen: Vector2 in SCREENS:
		assert_false(WaveStrip.cards_rect(screen, 8).intersects(BattleHud.wave_button_rect(screen)), str(screen))
		assert_true(Rect2(Vector2.ZERO, screen).encloses(BattleHud.wave_button_rect(screen)))


func test_the_strip_folds_away_and_a_card_opens_its_yokai() -> void:
	var r: Run = F.run(Loadout.full())
	hud.sync(r, 0.0)
	hud.show_preview(r.preview())
	var strip: WaveStrip = hud.strip()
	assert_true(strip.visible)
	assert_eq(strip.card_count(), r.preview().size())
	watch_signals(hud)
	strip.press(0)
	assert_signal_emitted_with_parameters(hud, "preview_pressed", [StringName(r.preview()[0]["kind"])])
	strip.toggle()
	assert_true(strip.collapsed)
	strip.toggle()
	assert_false(strip.collapsed)


func test_the_strip_hides_once_the_wave_starts() -> void:
	var r: Run = F.run(Loadout.full())
	hud.sync(r, 0.0)
	hud.show_preview(r.preview())
	RunShim.start_wave(r)
	r.step()
	hud.sync(r, 0.0)
	assert_false(hud.strip().visible)


func test_a_note_shows_until_tapped() -> void:
	hud.note("hello")
	assert_eq(hud.note_text(), "hello")
