class_name BattleHud extends Control
## Spirit, lives, the wave and its focus charges, the combo meter with its flame, the wave banner,
## the Prepare strip of the coming wave, the wave buttons (Start wave in Prepare, Call next wave
## once a wave has all come on, the kitsune-men reroll), the equipped charms, toasts, tips and the
## one-time notes. It lays itself out from the viewport, so any width and 4:3 fit.

signal start_wave_pressed
signal call_wave_pressed
signal reroll_pressed
signal preview_pressed(kind: StringName)
signal charm_pressed(charm_id: String)

const MARGIN: float = 16.0
const PLATE_H: float = 80.0
const LEFT_W: float = 520.0
const WAVE_W: float = 400.0
const COMBO_W: float = 380.0
const LEAVE_W: float = 140.0
const BANNER_SIZE := Vector2(1000, 170)
const WAVE_BUTTON := Vector2(380, 112)
const REROLL_BUTTON := Vector2(250, 84)
const CHARM_ICON: float = 60.0
const SPIRIT_PULSE: float = 0.45
const FOCUS_SHAKE: float = 0.5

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
var _focus: FocusPips
var _banner_box: Control
var _banner_plate: TextureRect
var _banner: Label
var _banner_sub: Label
var _banner_tween: Tween
var _strip: WaveStrip
var _buttons: Control
var _start: Button
var _call: Button
var _reroll: Button
var _charms: VBoxContainer
var _toast: Label
var _toast_left: float = 0.0
var _tip: Label
var _note: PanelContainer
var _note_avoid: Vector2 = Vector2.INF
var _note_text: Label
var _note_left: float = 0.0
var _leave: Control
var _spirit_value: int = -1
var _lives_value: int = -1
var _combo_value: float = -1.0
var _combo_left: float = -1.0
var _pop_spirit: float = 0.0
var _pop_lives: float = 0.0
var _shown_phase: StringName = &""
var _shown_wave: int = -1
var _shown_bonus: int = -1
var _has_preview: bool = false


func _ready() -> void:
	theme = UiTheme.shared()
	mouse_filter = Control.MOUSE_FILTER_IGNORE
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
	_wave = UiTheme.label("", 32, UiTheme.WASHI, 8)
	_wave.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_wave.size = Vector2(WAVE_W, 44)
	_wave.position = Vector2(0, 0)
	_mid.add_child(_wave)
	_focus = FocusPips.new()
	_focus.position = Vector2(30, 44)
	_focus.size = Vector2(WAVE_W - 60, 30)
	_mid.add_child(_focus)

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

	_strip = WaveStrip.new()
	_strip.visible = false
	_strip.card_pressed.connect(func(kind: StringName) -> void: preview_pressed.emit(kind))
	add_child(_strip)

	_buttons = Control.new()
	_buttons.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_buttons)
	_start = _wave_button(tr("hud.start_wave"), 40)
	_start.pressed.connect(func() -> void: start_wave_pressed.emit())
	_call = _wave_button("", 30)
	_call.pressed.connect(func() -> void: call_wave_pressed.emit())
	_reroll = UiTheme.button(tr("hud.reroll"), 26)
	UiTheme.secondary_button(_reroll)
	_reroll.size = REROLL_BUTTON
	_reroll.visible = false
	_reroll.pressed.connect(func() -> void: reroll_pressed.emit())
	_buttons.add_child(_reroll)
	_charms = VBoxContainer.new()
	_charms.add_theme_constant_override(&"separation", 10)
	_charms.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_charms)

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
	_note = PanelContainer.new()
	_note.visible = false
	_note.mouse_filter = Control.MOUSE_FILTER_STOP
	_note.gui_input.connect(func(event: InputEvent) -> void:
		if event is InputEventMouseButton and (event as InputEventMouseButton).pressed:
			_note.visible = false
			_note_left = 0.0)
	add_child(_note)
	_note_text = UiTheme.label("", 28, UiTheme.INK)
	_note_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_note_text.custom_minimum_size = Vector2(720, 0)
	_note.add_child(_note_text)
	get_viewport().size_changed.connect(_on_viewport_resized)
	layout(get_viewport_rect().size)


## The battle's Leave button; it sits by the spirit and lives plate.
func attach_leave(button: Control) -> void:
	_leave = button
	add_child(button)
	layout(size)


func _on_viewport_resized() -> void:
	layout(get_viewport_rect().size)


## Places everything for a viewport of that size: plates along the top edge, the Prepare strip
## and the wave buttons along the bottom, the charms down the left margin (outside the board).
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
	_strip.layout(screen)
	_buttons.position = Vector2.ZERO
	_buttons.size = screen
	var wave_rect: Rect2 = wave_button_rect(screen)
	for b: Button in [_start, _call]:
		b.position = wave_rect.position
		b.size = wave_rect.size
	_reroll.position = Vector2(MARGIN + CHARM_ICON + MARGIN * 2.0, screen.y - REROLL_BUTTON.y - MARGIN)
	_charms.position = Vector2(MARGIN + 4.0, 8.0 + PLATE_H + 40.0)
	_banner_box.position = Vector2((screen.x - BANNER_SIZE.x) / 2.0, screen.y * 0.3)
	_toast.position = Vector2(0, toast_top(screen))
	_toast.size = Vector2(screen.x, 60)
	_tip.position = Vector2(0, screen.y - WaveStrip.band(screen).size.y - 64.0)
	_tip.size = Vector2(screen.x, 56)
	_note.position = note_rect(screen, _note.get_combined_minimum_size(), _note_avoid).position


## Start wave and Call next wave share the bottom-right corner, clear of the strip's cards.
static func wave_button_rect(screen: Vector2) -> Rect2:
	return Rect2(screen.x - WAVE_BUTTON.x - MARGIN, screen.y - WAVE_BUTTON.y - MARGIN, WAVE_BUTTON.x, WAVE_BUTTON.y)


func sync(run: Run, combo_left: float, busy: bool = false) -> void:
	if run.spirit != _spirit_value:
		if _spirit_value >= 0 and run.spirit > _spirit_value:
			_pop_spirit = maxf(_pop_spirit, 0.25)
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
	_focus.show_focus(run.focus, run.focus_max)
	var preparing: bool = run.phase == &"prepare"
	if run.phase != _shown_phase or run.wave != _shown_wave:
		_shown_phase = run.phase
		_shown_wave = run.wave
		_wave.text = tr("hud.prepare" if preparing else "hud.wave") % [run.wave, run.waves_total]
		_strip.visible = preparing and _has_preview
		_shown_bonus = -1
	_start.visible = preparing
	_start.disabled = busy
	var can_call: bool = (run.can_call_next_wave() == "")
	_call.visible = can_call
	_call.disabled = busy
	if can_call and run.call_bonus() != _shown_bonus:
		_shown_bonus = run.call_bonus()
		_call.text = tr("hud.call_wave") % _shown_bonus
	_reroll.visible = preparing and int(run.charms_left.get("charm.kitsune_men", 0)) > 0
	_reroll.disabled = busy


## The equipped charms down the left margin; a tap opens a charm's info card.
func show_charms(charm_ids: PackedStringArray) -> void:
	for c: Node in _charms.get_children():
		c.queue_free()
	for id: String in charm_ids:
		var b := TextureButton.new()
		b.texture_normal = Assets.texture(StringName(id))
		b.ignore_texture_size = true
		b.stretch_mode = TextureButton.STRETCH_KEEP_ASPECT_CENTERED
		b.custom_minimum_size = Vector2(CHARM_ICON, CHARM_ICON)
		b.tooltip_text = id
		b.pressed.connect(func() -> void: charm_pressed.emit(id))
		_charms.add_child(b)


func _process(delta: float) -> void:
	if _pop_spirit > 0.0:
		_pop_spirit = maxf(0.0, _pop_spirit - delta)
		_spirit.scale = Vector2.ONE * (1.0 + _pop_spirit)
		_spirit.add_theme_color_override(&"font_color", Color.WHITE if _pop_spirit > 0.3 else UiTheme.GOLD)
	if _pop_lives > 0.0:
		_pop_lives = maxf(0.0, _pop_lives - delta)
		_lives.add_theme_color_override(&"font_color", UiTheme.VERMILION if _pop_lives > 0.0 else UiTheme.WASHI)
	if _toast_left > 0.0:
		_toast_left -= delta
		_toast.modulate.a = clampf(_toast_left / 0.3, 0.0, 1.0)
		if _toast_left <= 0.0:
			_toast.visible = false
	if _note_left > 0.0:
		_note_left -= delta
		if _note_left <= 0.0:
			_note.visible = false


## The spirit counter on the screen, where gained spirit flies to.
func spirit_anchor() -> Vector2:
	return _left.position + _spirit.position + Vector2(40, 36)


## Gained spirit arrived: the counter swells and glows.
func pulse_spirit() -> void:
	_pop_spirit = SPIRIT_PULSE


func is_spirit_pulsing() -> bool:
	return _pop_spirit > 0.0


## A tap that needed a focus charge: the pips shake red.
func focus_refused() -> void:
	_focus.refuse(FOCUS_SHAKE)


func focus_pips() -> FocusPips:
	return _focus


func strip() -> WaveStrip:
	return _strip


func start_button() -> Button:
	return _start


func call_button() -> Button:
	return _call


func reroll_button() -> Button:
	return _reroll


func show_preview(preview: Array) -> void:
	_strip.show_preview(preview)
	_has_preview = not preview.is_empty()
	_strip.visible = _shown_phase == &"prepare" and _has_preview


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


func toast(text: String, seconds: float = 1.6, color: Color = UiTheme.WASHI) -> void:
	_toast.text = text
	_toast.add_theme_color_override(&"font_color", color)
	_toast.visible = true
	_toast.modulate.a = 1.0
	_toast_left = seconds


func toast_text() -> String:
	return _toast.text if _toast.visible else ""


func tip(text: String) -> void:
	_tip.text = text
	_tip.visible = text != ""


## A longer explanation on washi under the top bar, until tapped or `seconds` pass.
## A note of a few lines, under the top plates or, when `avoid` (a point on the screen, such as the
## yokai the note explains) is nearer to that, low on the board above where the question sheet
## comes up, so it never covers it.
func note(text: String, seconds: float = 9.0, avoid: Vector2 = Vector2.INF) -> void:
	_note_text.text = text
	_note.visible = true
	_note_left = seconds
	_note_avoid = avoid
	_note.reset_size()
	layout(size)


func note_box() -> Rect2:
	return Rect2(_note.position, _note.size)


static func toast_top(screen: Vector2) -> float:
	return screen.y * 0.52


## Where a note of that size goes: top or bottom, whichever is farther from `avoid`.
static func note_rect(screen: Vector2, note_size: Vector2, avoid: Vector2) -> Rect2:
	var w: float = maxf(760.0, note_size.x)
	var x: float = (screen.x - w) / 2.0
	var top := Rect2(x, 8.0 + PLATE_H + 24.0, w, note_size.y)
	if avoid == Vector2.INF:
		return top
	# Above the toasts and where the question sheet comes up, so neither hides it.
	var bottom_end: float = minf(screen.y - WaveStrip.band(screen).size.y - 64.0, minf(toast_top(screen), screen.y * (1.0 - QuestionPanel.HEIGHT_FRACTION))) - 12.0
	var bottom := Rect2(x, bottom_end - note_size.y, w, note_size.y)
	return top if top.get_center().distance_to(avoid) >= bottom.get_center().distance_to(avoid) else bottom


func note_text() -> String:
	return _note_text.text if _note.visible else ""


func _wave_button(text: String, font_size: int) -> Button:
	var b := UiTheme.button(text, font_size)
	for state: StringName in [&"normal", &"hover", &"focus", &"pressed"]:
		var box: StyleBoxTexture = UiTheme.texture_box(&"ui.button.start_wave.pressed" if state == &"pressed" else &"ui.button.start_wave")
		# The left of the art is its taiko emblem: the text starts after it.
		box.content_margin_left = box.texture_margin_left + 8.0
		b.add_theme_stylebox_override(state, box)
	b.visible = false
	_buttons.add_child(b)
	return b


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


## The focus charges (集中) as pips: whole charges lit, the next one filling as it comes back.
class FocusPips extends Control:
	const PIP: float = 11.0
	const STEP: float = 30.0

	var value: float = -1.0
	var most: int = 0
	var _refuse_left: float = 0.0

	func _init() -> void:
		mouse_filter = Control.MOUSE_FILTER_IGNORE

	func show_focus(focus: float, focus_max: int) -> void:
		if absf(focus - value) < 0.01 and focus_max == most:
			return
		value = focus
		most = focus_max
		queue_redraw()

	func lit() -> int:
		return int(floorf(value + 0.0001))

	func refuse(seconds: float) -> void:
		_refuse_left = seconds
		queue_redraw()

	func _process(delta: float) -> void:
		if _refuse_left > 0.0:
			_refuse_left = maxf(0.0, _refuse_left - delta)
			queue_redraw()

	func _draw() -> void:
		var font: Font = get_theme_default_font()
		draw_string(font, Vector2(0, 23), "集中", HORIZONTAL_ALIGNMENT_LEFT, -1, 22, UiTheme.WASHI)
		var shake: float = sin(_refuse_left * 60.0) * 5.0 * (_refuse_left / 0.5)
		var x0: float = 66.0 + shake
		for i: int in most:
			var c := Vector2(x0 + i * STEP, 15)
			draw_circle(c, PIP + 2.0, UiTheme.INK)
			if i < lit():
				draw_circle(c, PIP, UiTheme.FROST)
				draw_circle(c + Vector2(-3, -3), PIP * 0.35, Color(1, 1, 1, 0.7))
			else:
				draw_circle(c, PIP, UiTheme.VERMILION.darkened(0.5) if _refuse_left > 0.0 else UiTheme.INDIGO)
				if i == lit():
					var part: float = value - float(lit())
					if part > 0.0:
						draw_arc(c, PIP - 2.0, -PI / 2.0, -PI / 2.0 + TAU * part, 20, UiTheme.FROST, 4.0)
