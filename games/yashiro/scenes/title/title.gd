extends Control
## Title: the shrine at dusk with a few yokai on the path, Play, the shrine, and settings
## (language, Calm, sound, music, the account).

var main: Node

var _settings: Control


func _ready() -> void:
	UiTheme.fill_screen(self)
	UiTheme.paper(self)
	_scene()
	var title := UiTheme.brush_label("社", 260, UiTheme.VERMILION, 16)
	title.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	title.position = Vector2(120, 40)
	add_child(title)
	var name := UiTheme.brush_label("Yashiro", 120, UiTheme.INK, 12)
	name.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	name.position = Vector2(420, 120)
	add_child(name)
	var tagline := UiTheme.label(tr("title.tagline"), 36, UiTheme.INK, 8)
	tagline.position = Vector2(430, 270)
	add_child(tagline)

	var menu := VBoxContainer.new()
	menu.position = Vector2(140, 420)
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

	var account := UiTheme.label(_account_text(), 26, UiTheme.INDIGO, 6)
	account.position = Vector2(140, 1010)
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


## The shrine at the end of the path, its upgrades around it, and yokai walking up.
func _scene() -> void:
	var ground := TextureRect.new()
	ground.texture = Assets.texture(&"map.bamboo_grove.ground")
	ground.stretch_mode = TextureRect.STRETCH_TILE
	ground.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	ground.position = Vector2(900, 0)
	ground.size = Vector2(1020, 1080)
	ground.modulate = Color(1, 1, 1, 0.9)
	ground.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(ground)
	var fade := TextureRect.new()
	var g := Gradient.new()
	g.set_color(0, UiTheme.WASHI)
	g.set_color(1, Color(UiTheme.WASHI, 0.0))
	var gt := GradientTexture2D.new()
	gt.gradient = g
	gt.width = 64
	gt.height = 8
	fade.texture = gt
	fade.position = Vector2(900, 0)
	fade.size = Vector2(320, 1080)
	fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(fade)
	var world := Node2D.new()
	add_child(world)
	var path := Line2D.new()
	path.points = PackedVector2Array([Vector2(1000, 1100), Vector2(1250, 860), Vector2(1380, 700), Vector2(1560, 640)])
	path.width = 110
	path.texture = Assets.texture(&"map.path.dirt")
	path.texture_mode = Line2D.LINE_TEXTURE_TILE
	path.texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
	path.joint_mode = Line2D.LINE_JOINT_ROUND
	world.add_child(path)
	var sorted := Node2D.new()
	sorted.y_sort_enabled = true
	world.add_child(sorted)
	for spec: Array in [[&"shrine.sakura", Vector2(1800, 560), 0.75], [&"shrine.base", Vector2(1610, 640), 0.85],
			[&"shrine.torii", Vector2(1420, 760), 0.75], [&"shrine.lanterns", Vector2(1260, 720), 0.6],
			[&"shrine.komainu", Vector2(1530, 860), 0.6], [&"map.prop.bamboo", Vector2(1060, 520), 0.8],
			[&"map.prop.bamboo", Vector2(1880, 980), 0.8], [&"map.prop.bamboo", Vector2(980, 760), 0.7]]:
		var s := Sprite2D.new()
		s.texture = Assets.texture(spec[0])
		s.centered = false
		s.offset = -Assets.anchor(spec[0])
		s.position = spec[1]
		s.scale = Vector2(spec[2], spec[2])
		sorted.add_child(s)
	for spec: Array in [[&"kappa", Vector2(1160, 990)], [&"hitodama", Vector2(1300, 860)], [&"kitsune", Vector2(1080, 1080)]]:
		var y := AnimatedSprite2D.new()
		var id := StringName("yokai.%s.walk" % spec[0])
		y.sprite_frames = Assets.frames(id)
		y.centered = false
		y.offset = -Assets.anchor(id)
		y.position = spec[1]
		y.scale = Vector2(0.9, 0.9)
		y.play(&"default")
		sorted.add_child(y)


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
