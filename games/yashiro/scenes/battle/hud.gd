class_name BattleHud extends Control
## Spirit, lives, the wave, the focus combo meter with its flame, the wave banner, the Prepare
## phase's cards of the coming wave (each yokai with its shield layers and how many come), short
## toasts and tutorial tips. It lays itself out from the viewport, so any width and 4:3 fit.

const CARD_SIZE := Vector2(150, 196)
const MARGIN: float = 16.0
const PLATE_H: float = 80.0
const LEFT_W: float = 520.0
const WAVE_W: float = 400.0
const COMBO_W: float = 380.0
const LEAVE_W: float = 140.0
const BANNER_SIZE := Vector2(1000, 170)
const MAX_RINGS_ON_CARD: int = 4

var _left: Control
var _mid: Control
var _right: Control
var _spirit: Label
var _lives: Label
var _wave: Label
var _combo: Label
var _meter: NinePatchRect
var _fill: NinePatchRect
var _flame: AnimatedSprite2D
var _banner_box: Control
var _banner_plate: TextureRect
var _banner: Label
var _banner_sub: Label
var _banner_tween: Tween
var _cards: HBoxContainer
var _cards_box: Control
var _cards_title: Label
var _countdown: ProgressBar
var _toast: Label
var _toast_left: float = 0.0
var _tip: Label
var _leave: Control
var _spirit_value: int = -1
var _lives_value: int = -1
var _combo_value: float = -1.0
var _combo_left: float = -1.0
var _pop_spirit: float = 0.0
var _pop_lives: float = 0.0
var _shown_phase: StringName = &""
var _shown_wave: int = -1
var _shield_texture: Texture2D


func _ready() -> void:
	theme = UiTheme.shared()
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_shield_texture = Assets.texture(&"yokai.shield")
	_left = _plate(Vector2(LEFT_W, PLATE_H))
	_icon(_left, &"ui.icon.spirit", Vector2(52, 40))
	_spirit = UiTheme.label("0", 48, UiTheme.GOLD, 8)
	_spirit.position = Vector2(96, 6)
	_spirit.pivot_offset = Vector2(20, 36)
	_left.add_child(_spirit)
	_icon(_left, &"ui.icon.life", Vector2(300, 40))
	_lives = UiTheme.label("10", 48, UiTheme.WASHI, 8)
	_lives.position = Vector2(344, 6)
	_left.add_child(_lives)

	_mid = _plate(Vector2(WAVE_W, PLATE_H))
	_wave = UiTheme.label("", 40, UiTheme.WASHI, 8)
	_wave.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_wave.size = Vector2(WAVE_W, 60)
	_wave.position = Vector2(0, 2)
	_mid.add_child(_wave)
	_countdown = _bar(Vector2(40, 58), Vector2(WAVE_W - 80, 12), UiTheme.GOLD)
	_mid.add_child(_countdown)

	_right = _plate(Vector2(COMBO_W, PLATE_H))
	_flame = AnimatedSprite2D.new()
	_flame.sprite_frames = Assets.frames(&"ui.combo.flame")
	_flame.position = Vector2(50, 36)
	_flame.scale = Vector2(0.62, 0.62)
	_flame.play(&"default")
	_right.add_child(_flame)
	_combo = UiTheme.label("×1", 40, UiTheme.WASHI, 8)
	_combo.position = Vector2(92, 4)
	_right.add_child(_combo)
	_meter = _nine(&"ui.combo.meter")
	_meter.position = Vector2(214, 22)
	_meter.size = Vector2(COMBO_W - 232, 36)
	_right.add_child(_meter)
	_fill = _nine(&"ui.combo.fill")
	_fill.position = _meter.position
	_fill.size = _meter.size
	_right.add_child(_fill)

	_cards_box = Control.new()
	_cards_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_cards_box)
	_cards_title = UiTheme.label(tr("hud.next_wave"), 28, UiTheme.WASHI, 8)
	_cards_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_cards_box.add_child(_cards_title)
	_cards = HBoxContainer.new()
	_cards.alignment = BoxContainer.ALIGNMENT_CENTER
	_cards.position = Vector2(0, 42)
	_cards.add_theme_constant_override(&"separation", 14)
	_cards.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_cards_box.add_child(_cards)
	_cards_box.visible = false

	_banner_box = Control.new()
	_banner_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_banner_box.size = BANNER_SIZE
	_banner_box.pivot_offset = BANNER_SIZE / 2.0
	_banner_box.visible = false
	add_child(_banner_box)
	_banner_plate = TextureRect.new()
	_banner_plate.texture = Assets.texture(&"ui.banner.wave")
	_banner_plate.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_banner_plate.size = BANNER_SIZE
	_banner_plate.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_banner_box.add_child(_banner_plate)
	_banner = UiTheme.label("", 84, UiTheme.WASHI, 10)
	_banner.add_theme_color_override(&"font_outline_color", UiTheme.INK)
	_banner.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_banner.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_banner.size = Vector2(BANNER_SIZE.x - 160, BANNER_SIZE.y - 20)
	_banner.position = Vector2(80, 4)
	_banner.clip_text = true
	_banner_box.add_child(_banner)
	_banner_sub = UiTheme.label("", 40, UiTheme.INK, 10)
	_banner_sub.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	_banner_sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_banner_sub.size = Vector2(BANNER_SIZE.x + 400, 60)
	_banner_sub.position = Vector2(-200, BANNER_SIZE.y + 6)
	_banner_box.add_child(_banner_sub)

	_toast = UiTheme.label("", 38, UiTheme.WASHI, 10)
	_toast.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_toast.visible = false
	add_child(_toast)
	_tip = UiTheme.label("", 34, UiTheme.INK, 10)
	_tip.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	_tip.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_tip.visible = false
	add_child(_tip)
	get_viewport().size_changed.connect(_on_viewport_resized)
	layout(get_viewport_rect().size)


## The battle's Leave button; it sits by the spirit and lives plate.
func attach_leave(button: Control) -> void:
	_leave = button
	add_child(button)
	layout(size)


func _on_viewport_resized() -> void:
	layout(get_viewport_rect().size)


## Places everything for a viewport of that size: plates along the top edge, the banner, toasts and
## cards centred, the tip near the bottom.
func layout(screen: Vector2) -> void:
	position = Vector2.ZERO
	size = screen
	_left.position = Vector2(MARGIN, 8)
	if _leave != null:
		_leave.position = Vector2(MARGIN * 2.0 + LEFT_W, 14)
		_leave.size = Vector2(LEAVE_W, 68)
	_right.position = Vector2(screen.x - MARGIN - COMBO_W, 8)
	var left_end: float = MARGIN * 3.0 + LEFT_W + LEAVE_W
	var mid_x: float = clampf((screen.x - WAVE_W) / 2.0, left_end, _right.position.x - MARGIN - WAVE_W)
	_mid.position = Vector2(mid_x, 8)
	_cards_box.position = Vector2(0, 112)
	_cards_box.size = Vector2(screen.x, CARD_SIZE.y + 60)
	_cards_title.size = Vector2(screen.x, 40)
	_cards.size = Vector2(screen.x, CARD_SIZE.y)
	_banner_box.position = Vector2((screen.x - BANNER_SIZE.x) / 2.0, screen.y * 0.3)
	_toast.position = Vector2(0, screen.y * 0.52)
	_toast.size = Vector2(screen.x, 60)
	_tip.position = Vector2(0, screen.y - 90.0)
	_tip.size = Vector2(screen.x, 56)


func sync(run: Run, combo_left: float) -> void:
	if run.spirit != _spirit_value:
		if _spirit_value >= 0 and run.spirit > _spirit_value:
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
		_flame.visible = run.combo > 1.0
		_flame.scale = Vector2.ONE * (0.5 + 0.12 * run.combo)
		_combo.add_theme_color_override(&"font_color", UiTheme.GOLD if run.combo >= 2.0 else UiTheme.WASHI)
	var left: float = combo_left if run.combo > 1.0 else 0.0
	if absf(left - _combo_left) > 0.004:
		_combo_left = left
		_fill.visible = left > 0.0
		# A nine-patch narrower than its two side margins would fold over itself.
		var min_w: float = float(_fill.patch_margin_left + _fill.patch_margin_right)
		_fill.size.x = maxf(min_w, _meter.size.x * left)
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


## The spirit counter on the screen, where gained spirit flies to.
func spirit_anchor() -> Vector2:
	return _left.position + _spirit.position + Vector2(40, 36)


## The coming wave as cards: each yokai's picture and name, a gold glow for faded words, its
## shield layers as rings, and how many come.
func show_preview(preview: Array) -> void:
	for c: Node in _cards.get_children():
		c.queue_free()
	for entry: Variant in preview:
		var e: Dictionary = entry
		_cards.add_child(_card(StringName(e.get("kind", &"kappa")), bool(e.get("gold", false)),
			int(e.get("layers", 0)), int(e.get("count", 1))))
	_cards_box.visible = _shown_phase == &"prepare" and not preview.is_empty()


func banner(text: String, sub: String = "") -> void:
	_banner.text = text
	var japanese: bool = text != "" and text.unicode_at(0) >= 0x3000
	_banner.add_theme_font_override(&"font", Assets.font(&"brush" if japanese else &"ui"))
	_banner.add_theme_font_size_override(&"font_size", 96 if japanese else 72)
	_banner_sub.text = sub
	_banner_box.visible = true
	_banner_sub.visible = sub != ""
	if _banner_tween != null:
		_banner_tween.kill()
	_banner_box.scale = Vector2(1.4, 1.4)
	_banner_box.modulate.a = 0.0
	_banner_tween = create_tween()
	_banner_tween.tween_property(_banner_box, ^"scale", Vector2.ONE, 0.25).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	_banner_tween.parallel().tween_property(_banner_box, ^"modulate:a", 1.0, 0.15)
	_banner_tween.tween_interval(1.1)
	_banner_tween.tween_property(_banner_box, ^"modulate:a", 0.0, 0.35)
	_banner_tween.tween_callback(func() -> void: _banner_box.visible = false)


func toast(text: String, seconds: float = 1.6) -> void:
	_toast.text = text
	_toast.visible = true
	_toast.modulate.a = 1.0
	_toast_left = seconds


func tip(text: String) -> void:
	_tip.text = text
	_tip.visible = text != ""


func _card(kind: StringName, gold: bool, layers: int, count: int) -> Control:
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
	if layers > 0:
		# The pale shield art vanishes on washi, so the layers sit on an indigo tab.
		var tab := Panel.new()
		var box := StyleBoxFlat.new()
		box.bg_color = UiTheme.INDIGO
		box.set_corner_radius_all(14)
		tab.add_theme_stylebox_override(&"panel", box)
		var shown: int = mini(layers, MAX_RINGS_ON_CARD)
		tab.size = Vector2(14 + shown * 28 + 14, 42)
		tab.position = Vector2(-4, -6)
		tab.mouse_filter = Control.MOUSE_FILTER_IGNORE
		inner.add_child(tab)
		for i: int in shown:
			var ring := TextureRect.new()
			ring.texture = _shield_texture
			ring.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
			ring.size = Vector2(38, 38)
			ring.position = Vector2(4 + i * 28, 2)
			ring.mouse_filter = Control.MOUSE_FILTER_IGNORE
			tab.add_child(ring)
	if count > 1:
		var many := UiTheme.label("×%d" % count, 30, UiTheme.VERMILION, 6)
		many.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
		many.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		many.size = Vector2(CARD_SIZE.x - 24, 40)
		many.position = Vector2(0, 74)
		inner.add_child(many)
	var name := UiTheme.label(tr("yokai." + String(kind)), 22, UiTheme.INK)
	name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	name.size = Vector2(CARD_SIZE.x - 20, 30)
	name.position = Vector2(0, 130)
	name.clip_text = true
	inner.add_child(name)
	return card


func _plate(plate_size: Vector2) -> NinePatchRect:
	var plate := _nine(&"ui.panel.dark")
	plate.size = plate_size
	plate.modulate = Color(1, 1, 1, 0.9)
	add_child(plate)
	return plate


static func _nine(id: StringName) -> NinePatchRect:
	var n := NinePatchRect.new()
	n.texture = Assets.texture(id)
	var m: Array = Assets.patch(id)
	if m.size() == 4:
		n.patch_margin_left = m[0]
		n.patch_margin_top = m[1]
		n.patch_margin_right = m[2]
		n.patch_margin_bottom = m[3]
	n.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return n


func _icon(parent: Control, id: StringName, centre: Vector2) -> void:
	var t := TextureRect.new()
	t.texture = Assets.texture(id)
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.size = Vector2(64, 64)
	t.position = centre - t.size / 2.0
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(t)


static func _bar(at: Vector2, bar_size: Vector2, fill: Color) -> ProgressBar:
	var b := ProgressBar.new()
	b.position = at
	b.size = bar_size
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
