extends GutTest
## The HUD says what the player can do now: Start wave in Prepare, Call next wave (with its bonus)
## once a wave has all come on, the focus charges as pips; the coming wave sits in a strip along
## the bottom edge, where no map has its path; gained spirit makes the counter pulse.

const F := preload("res://tests/sim/fixture.gd")
const SCREENS: Array[Vector2] = [Vector2(1920, 1080), Vector2(2400, 1080), Vector2(1920, 1440)]

var hud: BattleHud


func before_all() -> void:
	GameSettings.load_translations()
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
	r.start_wave()
	r.step()
	hud.sync(r, 0.0)
	assert_false(hud.start_button().visible)


func test_pressing_start_wave_is_heard() -> void:
	watch_signals(hud)
	hud.start_button().pressed.emit()
	assert_signal_emitted(hud, "start_wave_pressed")


func test_call_next_wave_shows_its_bonus_once_the_wave_has_all_come_on() -> void:
	var r: Run = F.run(Loadout.full())
	r.start_wave()
	r.step()
	hud.sync(r, 0.0)
	assert_false(hud.call_button().visible, "the wave is still coming on")
	F.empty_wave(r)
	F.hold_wave(r)
	hud.sync(r, 0.0)
	assert_true(hud.call_button().visible)
	assert_string_contains(hud.call_button().text, str(r.call_bonus()))


func test_the_focus_pips_show_whole_charges() -> void:
	var r: Run = F.run(Loadout.full())
	r.start_wave()
	F.empty_wave(r)
	hud.sync(r, 0.0)
	assert_eq(hud.focus_pips().lit(), r.focus_max)
	r.spend_focus()
	r.spend_focus()
	hud.sync(r, 0.0)
	assert_eq(hud.focus_pips().lit(), r.focus_max - 2)
	assert_eq(hud.focus_pips().most, r.focus_max)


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
		for count: int in [3, 8, 12, 16]:
			var cards: Rect2 = WaveStrip.cards_rect(screen, count)
			assert_false(cards.intersects(BattleHud.wave_button_rect(screen)), "%d cards on %s" % [count, screen])
			assert_lt(cards.end.y, screen.y, "%d cards on %s stay on screen" % [count, screen])
		assert_true(Rect2(Vector2.ZERO, screen).encloses(BattleHud.wave_button_rect(screen)))


func test_the_drawn_row_is_where_the_strip_says_it_is() -> void:
	var strip := WaveStrip.new()
	add_child_autofree(strip)
	var screen: Vector2 = strip.get_viewport_rect().size
	for count: int in [3, 12]:
		var preview: Array = []
		for i: int in count:
			preview.append({"kind": &"kappa", "item": "word:%d" % i, "layers": 2, "count": 1 + i % 3})
		strip.show_preview(preview)
		var drawn: Rect2 = strip.row_rect()
		var meant: Rect2 = WaveStrip.cards_rect(screen, count)
		assert_almost_eq(drawn.size.x, meant.size.x, 1.0, "%d cards are as wide as planned" % count)
		assert_almost_eq(drawn.position.x, meant.position.x, 1.0, "%d cards start where planned" % count)


func test_every_yokai_name_fits_its_card_in_both_languages() -> void:
	var strip := WaveStrip.new()
	add_child_autofree(strip)
	var preview: Array = []
	for kind: String in Rules.current.yokai:
		preview.append({"kind": StringName(kind), "item": "word:" + kind, "layers": 1, "count": 1})
	for lang: String in ["en", "cs"]:
		TranslationServer.set_locale(lang)
		strip.show_preview(preview)
		var names: int = 0
		for l: Node in strip.find_children("*", "Label", true, false):
			if not l.has_meta(&"name"):
				continue
			var label := l as Label
			names += 1
			var font_size: int = label.get_theme_font_size(&"font_size")
			assert_true(UiTheme.text_fits(label.text, label.size.x, 1, font_size), "%s: %s fits at %d" % [lang, label.text, font_size])
			assert_gte(font_size, WaveStrip.NAME_SMALLEST)
		assert_eq(names, preview.size())
	TranslationServer.set_locale("en")


func test_a_note_goes_to_the_side_away_from_what_it_explains() -> void:
	for screen: Vector2 in SCREENS:
		var note := Vector2(760, 130)
		var top_yokai := Vector2(screen.x / 2.0, 200)
		var r: Rect2 = BattleHud.note_rect(screen, note, top_yokai)
		var top: Rect2 = BattleHud.note_rect(screen, note, Vector2.INF)
		assert_gt(r.position.y, top.end.y, "a yokai up top: the note goes down")
		assert_false(r.grow(60.0).has_point(top_yokai), "clear of the yokai")
		assert_lte(r.end.y, screen.y - WaveStrip.band(screen).size.y, "above the strip")
		assert_lte(r.end.y, screen.y * (1.0 - QuestionPanel.HEIGHT_FRACTION), "above the question sheet")
		assert_lte(r.end.y, BattleHud.toast_top(screen), "above the toasts")
		var low_yokai := Vector2(screen.x / 2.0, screen.y - 300)
		assert_eq(BattleHud.note_rect(screen, note, low_yokai), top, "a yokai low down: the note stays up top")


func test_a_short_wave_keeps_full_size_cards() -> void:
	assert_eq(WaveStrip.card_scale(Vector2(1920, 1080), 6), 1.0)
	assert_lt(WaveStrip.card_scale(Vector2(1920, 1080), 14), 1.0)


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
	r.start_wave()
	r.step()
	hud.sync(r, 0.0)
	assert_false(hud.strip().visible)


func test_a_note_shows_until_tapped() -> void:
	hud.note("hello")
	assert_eq(hud.note_text(), "hello")
