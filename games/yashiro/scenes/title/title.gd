extends Control
## Title: the shrine at dusk under the logo, Play, the shrine, and settings
## (language, Calm, sound, music, the account).

var main: Node

var _settings: Control


func _ready() -> void:
	UiTheme.fill_screen(self)
	_scene()
	var tagline := UiTheme.label(tr("title.tagline"), 36, UiTheme.WASHI, 8)
	tagline.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	tagline.set_anchors_preset(Control.PRESET_CENTER_TOP)
	tagline.offset_left = -600
	tagline.offset_right = 600
	tagline.offset_top = 392
	tagline.offset_bottom = 444
	add_child(tagline)

	var menu := VBoxContainer.new()
	menu.position = Vector2(140, 500)
	menu.add_theme_constant_override(&"separation", 22)
	add_child(menu)
	var play := UiTheme.button(tr("title.play"), 52)
	play.custom_minimum_size = Vector2(460, 120)
	play.pressed.connect(_on_play)
	menu.add_child(play)
	var shrine := UiTheme.button(tr("title.shrine"), 40)
	shrine.custom_minimum_size = Vector2(460, 96)
	shrine.pressed.connect(func() -> void: main.go_shrine() if _connected() else main.go_connect())
	menu.add_child(shrine)
	var settings := UiTheme.button(tr("title.settings"), 40)
	settings.custom_minimum_size = Vector2(460, 96)
	UiTheme.secondary_button(settings)
	settings.pressed.connect(func() -> void: _settings.visible = not _settings.visible)
	menu.add_child(settings)
	_build_settings()

	var account := UiTheme.label(_account_text(), 26, UiTheme.WASHI, 6)
	account.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	account.offset_left = 140
	account.offset_top = -64
	account.offset_bottom = -20
	add_child(account)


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


## The shrine at dusk (title.background, covering any screen) and the logo over its quiet top.
func _scene() -> void:
	var bg := TextureRect.new()
	bg.texture = Assets.texture(&"title.background")
	bg.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	bg.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bg)
	var logo := TextureRect.new()
	logo.texture = Assets.texture(&"title.logo")
	logo.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	logo.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	var half: Vector2 = logo.texture.get_size() / 2.0
	logo.set_anchors_preset(Control.PRESET_CENTER_TOP)
	logo.offset_left = -half.x
	logo.offset_right = half.x
	logo.offset_top = 240.0 - half.y
	logo.offset_bottom = 240.0 + half.y
	logo.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(logo)


func _build_settings() -> void:
	_settings = PanelContainer.new()
	_settings.position = Vector2(640, 400)
	_settings.custom_minimum_size = Vector2(560, 0)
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
