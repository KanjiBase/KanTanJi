extends Control
## Title: the shrine at dusk in parallax layers (title.layer.0..3, drifting gently) under the
## logo; Play, the shrine, how to play, and settings (language, Calm, sound, music, the account).
## Laid out from the viewport. The how-to-play overlay shows by itself once.

const LAYERS: int = 4
## How far each layer drifts (logical px) and how fast; the far sky barely moves.
const DRIFT: Array[float] = [6.0, 14.0, 24.0, 38.0]
const DRIFT_SPEED: float = 0.18
const OVERSCAN: float = 48.0
const MARGIN: float = 48.0

var main: Node

var _settings: Control
var _layers: Array[TextureRect] = []
var _logo: TextureRect
var _tagline: Label
var _menu: VBoxContainer
var _account: Label
var _time: float = 0.0


## Where each part goes, from the viewport size alone.
static func layout_rects(screen: Vector2) -> Dictionary:
	var logo_h: float = clampf(screen.y * 0.26, 220.0, 380.0)
	var logo_w: float = logo_h * 2.2
	var menu_top: float = maxf(screen.y * 0.44, logo_h + 150.0)
	var menu_x: float = maxf(MARGIN, screen.x * 0.07)
	return {
		"logo": Rect2((screen.x - logo_w) / 2.0, screen.y * 0.04, logo_w, logo_h),
		"tagline": Rect2(screen.x / 2.0 - 600, screen.y * 0.04 + logo_h + 8, 1200, 56),
		"menu": Rect2(menu_x, menu_top, 460, 4 * 96 + 24 + 3 * 22),
		"settings": Rect2(menu_x + 460 + 60, menu_top, 600, 420),
		"account": Rect2(menu_x, screen.y - 70, screen.x - 2 * menu_x, 50),
	}


func _ready() -> void:
	UiTheme.fill_screen(self)
	_scene()
	_tagline = UiTheme.label(tr("title.tagline"), 36, UiTheme.WASHI, 8)
	_tagline.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(_tagline)

	_menu = VBoxContainer.new()
	_menu.add_theme_constant_override(&"separation", 22)
	add_child(_menu)
	var play := UiTheme.button(tr("title.play"), 52)
	play.custom_minimum_size = Vector2(460, 120)
	play.pressed.connect(_on_play)
	_menu.add_child(play)
	var shrine := UiTheme.button(tr("title.shrine"), 40)
	shrine.custom_minimum_size = Vector2(460, 96)
	shrine.pressed.connect(func() -> void: main.go_shrine() if _connected() else main.go_connect())
	_menu.add_child(shrine)
	var help := UiTheme.button(tr("help.open"), 40)
	help.custom_minimum_size = Vector2(460, 96)
	UiTheme.secondary_button(help)
	help.pressed.connect(func() -> void: HelpOverlay.open(self))
	_menu.add_child(help)
	var settings := UiTheme.button(tr("title.settings"), 40)
	settings.custom_minimum_size = Vector2(460, 96)
	UiTheme.secondary_button(settings)
	settings.pressed.connect(func() -> void: _settings.visible = not _settings.visible)
	_menu.add_child(settings)
	_build_settings()

	_account = UiTheme.label(_account_text(), 26, UiTheme.WASHI, 6)
	add_child(_account)
	layout(get_viewport_rect().size)
	get_viewport().size_changed.connect(func() -> void: layout(get_viewport_rect().size))
	if not HelpOverlay.seen(SaveGame.data):
		HelpOverlay.open(self)


func layout(screen: Vector2) -> void:
	size = screen
	var r: Dictionary = layout_rects(screen)
	for layer: TextureRect in _layers:
		layer.position = Vector2(-OVERSCAN, -OVERSCAN)
		layer.size = screen + Vector2(2 * OVERSCAN, 2 * OVERSCAN)
	_place(_logo, r["logo"])
	_place(_tagline, r["tagline"])
	_menu.position = (r["menu"] as Rect2).position
	_settings.position = (r["settings"] as Rect2).position
	_place(_account, r["account"])


static func _place(c: Control, rect: Rect2) -> void:
	c.position = rect.position
	c.size = rect.size


## The layers drift on slow sines, the nearer the further, so the dusk breathes.
static func drift(layer: int, time: float) -> Vector2:
	var amp: float = DRIFT[layer]
	return Vector2(sin(time * DRIFT_SPEED + layer * 1.3) * amp, cos(time * DRIFT_SPEED * 0.7 + layer) * amp * 0.25)


func _process(delta: float) -> void:
	_time += delta
	for i: int in _layers.size():
		_layers[i].position = Vector2(-OVERSCAN, -OVERSCAN) + drift(i, _time)


func _connected() -> bool:
	return main != null and main.connected()


func _on_play() -> void:
	if _connected():
		main.go_maps()
	else:
		main.go_connect()


func _account_text() -> String:
	if OfflineMode.is_on():
		return tr("title.offline")
	if Connect.is_connected_to_server():
		return tr("title.connected") % Api.base_url
	return tr("title.not_connected")


## The dusk in layers, back to front, and the logo over its quiet top. Until the layers exist the
## single title.background stands in for them (SHIM, see ArtShim).
func _scene() -> void:
	for i: int in LAYERS:
		var id := StringName("title.layer.%d" % i)
		if not Assets.has(id) and i > 0:
			continue
		var layer := TextureRect.new()
		layer.texture = Assets.texture(id) if Assets.has(id) else Assets.texture(&"title.background")
		layer.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		layer.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
		layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_layers.append(layer)
		add_child(layer)
	_logo = UiTheme.picture(Assets.texture(&"title.logo"))
	add_child(_logo)


func _build_settings() -> void:
	_settings = PanelContainer.new()
	_settings.custom_minimum_size = Vector2(600, 0)
	_settings.visible = false
	add_child(_settings)
	var box := VBoxContainer.new()
	box.add_theme_constant_override(&"separation", 14)
	_settings.add_child(box)
	var langs := HBoxContainer.new()
	langs.add_theme_constant_override(&"separation", 12)
	langs.add_child(UiTheme.label(tr("settings.language"), 32))
	for code: String in GameSettings.LANGUAGES:
		var b := UiTheme.button(code.to_upper(), 30)
		if code != GameSettings.language():
			UiTheme.secondary_button(b)
		b.pressed.connect(func() -> void:
			GameSettings.change("language", code)
			GameSettings.apply_language()
			if OfflineMode.is_on():
				OfflineMode.transport.language = code
			main.go_title())
		langs.add_child(b)
	box.add_child(langs)
	box.add_child(_toggle(tr("settings.calm"), "calm", false))
	box.add_child(_toggle(tr("settings.sfx"), "sfx", true))
	box.add_child(_toggle(tr("settings.music"), "music", true))
	if Connect.is_connected_to_server() and not OfflineMode.is_on():
		var out := UiTheme.button(tr("settings.sign_out"), 30)
		UiTheme.secondary_button(out)
		out.pressed.connect(func() -> void:
			Connect.sign_out()
			main.go_title())
		box.add_child(out)


func _toggle(text: String, key: String, default: bool) -> CheckButton:
	var c := CheckButton.new()
	c.text = text
	c.add_theme_font_size_override(&"font_size", 32)
	c.button_pressed = bool(GameSettings.value(key, default))
	c.focus_mode = Control.FOCUS_NONE
	c.toggled.connect(func(on: bool) -> void:
		GameSettings.change(key, on)
		if key == "music" and main != null:
			if on:
				main.sounds.music(&"music.shrine")
			else:
				main.sounds.stop_music())
	return c
