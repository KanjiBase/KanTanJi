class_name BattleHud extends Control
## Spirit, lives, the wave, the focus combo with its flame, the wave banner, the Prepare phase's
## cards of the coming wave, short toasts and tutorial tips.

const CARD_SIZE := Vector2(150, 176)

var _spirit: Label
var _lives: Label
var _wave: Label
var _combo: Label
var _combo_bar: ProgressBar
var _flame: Node2D
var _banner: Label
var _banner_sub: Label
var _banner_tween: Tween
var _cards: HBoxContainer
var _cards_box: Control
var _countdown: ProgressBar
var _toast: Label
var _toast_left: float = 0.0
var _tip: Label
var _spirit_value: int = -1
var _lives_value: int = -1
var _combo_value: float = -1.0
var _pop_spirit: float = 0.0
var _pop_lives: float = 0.0
var _shown_phase: StringName = &""
var _shown_wave: int = -1


func _ready() -> void:
	UiTheme.fill_screen(self)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	var bar := _plate(Vector2(16, 8), Vector2(560, 80))
	_icon(bar, &"ui.icon.spirit", Vector2(52, 40))
	_spirit = UiTheme.label("0", 48, UiTheme.GOLD, 8)
	_spirit.position = Vector2(96, 6)
	bar.add_child(_spirit)
	_icon(bar, &"ui.icon.life", Vector2(320, 40))
	_lives = UiTheme.label("10", 48, UiTheme.WASHI, 8)
	_lives.position = Vector2(364, 6)
	bar.add_child(_lives)

	var mid := _plate(Vector2(760, 8), Vector2(400, 80))
	_wave = UiTheme.label("", 40, UiTheme.WASHI, 8)
	_wave.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_wave.size = Vector2(400, 60)
	_wave.position = Vector2(0, 2)
	mid.add_child(_wave)
	_countdown = _bar(Vector2(40, 58), Vector2(320, 12), UiTheme.GOLD)
	mid.add_child(_countdown)

	var right := _plate(Vector2(1920 - 16 - 360, 8), Vector2(360, 80))
	_icon(right, &"ui.icon.combo", Vector2(52, 40))
	_combo = UiTheme.label("×1", 52, UiTheme.WASHI, 8)
	_combo.position = Vector2(100, 2)
	right.add_child(_combo)
	_combo_bar = _bar(Vector2(104, 62), Vector2(230, 8), UiTheme.VERMILION)
	right.add_child(_combo_bar)
	_flame = Assets.scene(&"particles.fire").instantiate() as Node2D
	_flame.position = Vector2(52, 30)
	_flame.visible = false
	right.add_child(_flame)
	right.move_child(_flame, 0)

	_cards_box = Control.new()
	_cards_box.position = Vector2(0, 120)
	_cards_box.size = Vector2(1920, CARD_SIZE.y + 60)
	_cards_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_cards_box)
	var cards_title := UiTheme.label(tr("hud.next_wave"), 28, UiTheme.WASHI, 8)
	cards_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	cards_title.size = Vector2(1920, 40)
	_cards_box.add_child(cards_title)
	_cards = HBoxContainer.new()
	_cards.alignment = BoxContainer.ALIGNMENT_CENTER
	_cards.position = Vector2(0, 42)
	_cards.size = Vector2(1920, CARD_SIZE.y)
	_cards.add_theme_constant_override(&"separation", 14)
	_cards.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_cards_box.add_child(_cards)
	_cards_box.visible = false

	_banner = UiTheme.label("", 120, UiTheme.VERMILION, 18)
	_banner.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	_banner.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_banner.size = Vector2(1920, 200)
	_banner.position = Vector2(0, 330)
	_banner.pivot_offset = Vector2(960, 100)
	_banner.visible = false
	add_child(_banner)
	_banner_sub = UiTheme.label("", 44, UiTheme.INK, 10)
	_banner_sub.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	_banner_sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_banner_sub.size = Vector2(1920, 60)
	_banner_sub.position = Vector2(0, 520)
	_banner_sub.visible = false
	add_child(_banner_sub)

	_toast = UiTheme.label("", 38, UiTheme.WASHI, 10)
	_toast.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_toast.size = Vector2(1920, 60)
	_toast.position = Vector2(0, 560)
	_toast.visible = false
	add_child(_toast)
	_tip = UiTheme.label("", 34, UiTheme.INK, 10)
	_tip.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	_tip.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_tip.size = Vector2(1920, 56)
	_tip.position = Vector2(0, 990)
	_tip.visible = false
	add_child(_tip)


func sync(run: Run, combo_left: float) -> void:
	if run.spirit != _spirit_value:
		if _spirit_value >= 0:
			_pop_spirit = 0.25
		_spirit_value = run.spirit
		_spirit.text = str(run.spirit)
	if run.lives != _lives_value:
		if _lives_value >= 0 and run.lives < _lives_value:
			_pop_lives = 0.4
		_lives_value = run.lives
		_lives.text = str(run.lives)
	if run.combo != _combo_value:
		_combo_value = run.combo
		_combo.text = "×%s" % (str(int(run.combo)) if is_equal_approx(run.combo, roundf(run.combo)) else str(run.combo))
		_flame.visible = run.combo >= 2.0
		_combo.add_theme_color_override(&"font_color", UiTheme.GOLD if run.combo >= 2.0 else UiTheme.WASHI)
	_combo_bar.value = combo_left
	_combo_bar.visible = run.combo > 1.0
	if run.phase != _shown_phase or run.wave != _shown_wave:
		_shown_phase = run.phase
		_shown_wave = run.wave
		_wave.text = tr("hud.prepare" if run.phase == &"prepare" else "hud.wave") % [run.wave, run.waves_total]
		_countdown.visible = run.phase == &"prepare"
		_cards_box.visible = run.phase == &"prepare" and _cards.get_child_count() > 0
	if run.phase == &"prepare":
		_countdown.value = clampf(run.prepare_left / maxf(1.0, Rules.current.num("prepare_seconds")), 0.0, 1.0)


func _process(delta: float) -> void:
	if _pop_spirit > 0.0:
		_pop_spirit = maxf(0.0, _pop_spirit - delta)
		_spirit.scale = Vector2.ONE * (1.0 + _pop_spirit)
	if _pop_lives > 0.0:
		_pop_lives = maxf(0.0, _pop_lives - delta)
		_lives.add_theme_color_override(&"font_color", UiTheme.VERMILION if _pop_lives > 0.0 else UiTheme.WASHI)
	if _toast_left > 0.0:
		_toast_left -= delta
		_toast.modulate.a = clampf(_toast_left / 0.3, 0.0, 1.0)
		if _toast_left <= 0.0:
			_toast.visible = false


## The coming wave as cards: each yokai's picture, its name, and a mark for gold and new words.
func show_preview(preview: Array) -> void:
	for c: Node in _cards.get_children():
		c.queue_free()
	for entry: Variant in preview:
		var e: Dictionary = entry
		_cards.add_child(_card(StringName(e.get("kind", &"kappa")), bool(e.get("gold", false))))


func banner(text: String, sub: String = "") -> void:
	_banner.text = text
	var japanese: bool = text != "" and text.unicode_at(0) >= 0x3000
	_banner.add_theme_font_override(&"font", Assets.font(&"brush" if japanese else &"ui"))
	_banner.add_theme_font_size_override(&"font_size", 150 if japanese else 120)
	_banner_sub.text = sub
	_banner.visible = true
	_banner_sub.visible = sub != ""
	if _banner_tween != null:
		_banner_tween.kill()
	_banner.scale = Vector2(1.6, 1.6)
	_banner.modulate.a = 0.0
	_banner_sub.modulate.a = 0.0
	_banner_tween = create_tween()
	_banner_tween.tween_property(_banner, ^"scale", Vector2.ONE, 0.25).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	_banner_tween.parallel().tween_property(_banner, ^"modulate:a", 1.0, 0.15)
	_banner_tween.parallel().tween_property(_banner_sub, ^"modulate:a", 1.0, 0.3)
	_banner_tween.tween_interval(1.1)
	_banner_tween.tween_property(_banner, ^"modulate:a", 0.0, 0.35)
	_banner_tween.parallel().tween_property(_banner_sub, ^"modulate:a", 0.0, 0.35)


func toast(text: String, seconds: float = 1.6) -> void:
	_toast.text = text
	_toast.visible = true
	_toast.modulate.a = 1.0
	_toast_left = seconds


func tip(text: String) -> void:
	_tip.text = text
	_tip.visible = text != ""


func _card(kind: StringName, gold: bool) -> Control:
	var card := PanelContainer.new()
	card.custom_minimum_size = CARD_SIZE
	card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var inner := Control.new()
	inner.custom_minimum_size = CARD_SIZE - Vector2(20, 20)
	inner.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(inner)
	var frames: SpriteFrames = Assets.frames(StringName("yokai.%s.walk" % kind))
	var pic := TextureRect.new()
	pic.texture = frames.get_frame_texture(&"default", 0)
	pic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	pic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	pic.position = Vector2(-4, -14)
	pic.size = Vector2(CARD_SIZE.x - 12, 120)
	pic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if gold:
		var glow := TextureRect.new()
		glow.texture = Assets.texture(&"yokai.gold")
		glow.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		glow.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		glow.position = pic.position
		glow.size = pic.size
		glow.mouse_filter = Control.MOUSE_FILTER_IGNORE
		inner.add_child(glow)
	inner.add_child(pic)
	var name := UiTheme.label(tr("yokai." + String(kind)), 22, UiTheme.INK)
	name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	name.size = Vector2(CARD_SIZE.x - 20, 30)
	name.position = Vector2(0, 112)
	name.clip_text = true
	inner.add_child(name)
	return card


func _plate(at: Vector2, size: Vector2) -> Control:
	var plate := NinePatchRect.new()
	plate.texture = Assets.texture(&"ui.panel.dark")
	var m: Array = Assets.patch(&"ui.panel.dark")
	if m.size() == 4:
		plate.patch_margin_left = m[0]
		plate.patch_margin_top = m[1]
		plate.patch_margin_right = m[2]
		plate.patch_margin_bottom = m[3]
	plate.position = at
	plate.size = size
	plate.mouse_filter = Control.MOUSE_FILTER_IGNORE
	plate.modulate = Color(1, 1, 1, 0.9)
	add_child(plate)
	return plate


func _icon(parent: Control, id: StringName, centre: Vector2) -> void:
	var t := TextureRect.new()
	t.texture = Assets.texture(id)
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.size = Vector2(64, 64)
	t.position = centre - t.size / 2.0
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(t)


static func _bar(at: Vector2, size: Vector2, fill: Color) -> ProgressBar:
	var b := ProgressBar.new()
	b.position = at
	b.size = size
	b.min_value = 0.0
	b.max_value = 1.0
	b.show_percentage = false
	b.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var bg := StyleBoxFlat.new()
	bg.bg_color = Color(UiTheme.INK, 0.6)
	bg.set_corner_radius_all(6)
	var fg := StyleBoxFlat.new()
	fg.bg_color = fill
	fg.set_corner_radius_all(6)
	b.add_theme_stylebox_override(&"background", bg)
	b.add_theme_stylebox_override(&"fill", fg)
	return b
