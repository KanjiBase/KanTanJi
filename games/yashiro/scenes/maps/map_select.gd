extends Control
## The three maps with their best stars from the save. A map opens once the one before it is
## cleared (DESIGN.md "Maps").

var main: Node

var _message: Label
var _cards: Array[Button] = []


func _ready() -> void:
	UiTheme.fill_screen(self)
	UiTheme.paper(self)
	var title := UiTheme.title_label(tr("maps.title"), 96, UiTheme.INK)
	title.position = Vector2(100, 40)
	add_child(title)
	var row := HBoxContainer.new()
	row.position = Vector2(100, 230)
	row.add_theme_constant_override(&"separation", 40)
	add_child(row)
	var ids: PackedStringArray = Content.map_ids()
	for id: String in ids:
		row.add_child(_card(id, is_open(id, SaveGame.data), stars_of(id, SaveGame.data)))
	_message = UiTheme.label("", 32, UiTheme.VERMILION)
	_message.position = Vector2(100, 880)
	_message.size = Vector2(1720, 60)
	add_child(_message)
	var back := UiTheme.button(tr("common.back"), 34)
	UiTheme.secondary_button(back)
	back.position = Vector2(100, 960)
	back.size = Vector2(260, 84)
	back.pressed.connect(func() -> void: main.go_title())
	add_child(back)
	var shrine := UiTheme.button(tr("title.shrine"), 34)
	shrine.position = Vector2(400, 960)
	shrine.size = Vector2(300, 84)
	shrine.pressed.connect(func() -> void: main.go_shrine())
	add_child(shrine)


func say(text: String) -> void:
	if _message != null:
		_message.text = text


static func stars_of(map_id: String, save: Dictionary) -> int:
	var stars: Variant = save.get("stars", {})
	return int((stars as Dictionary).get(map_id, 0)) if stars is Dictionary else 0


## The first map is always open; another once it is in the save's opened list or the map it
## follows has a star.
static func is_open(map_id: String, save: Dictionary) -> bool:
	var after: Variant = Content.map(map_id).get("unlock_after")
	if after == null:
		return true
	var opened: Variant = save.get("opened", [])
	if opened is Array and (opened as Array).has(map_id):
		return true
	return stars_of(str(after), save) > 0


func _card(id: String, open: bool, stars: int) -> Button:
	var b := Button.new()
	b.custom_minimum_size = Vector2(540, 600)
	b.focus_mode = Control.FOCUS_NONE
	b.disabled = not open
	var thumb := TextureRect.new()
	thumb.texture = Assets.texture(StringName("map.%s.ground" % id))
	thumb.stretch_mode = TextureRect.STRETCH_TILE
	thumb.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	thumb.position = Vector2(30, 30)
	thumb.size = Vector2(480, 300)
	thumb.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if Content.map(id).get("night", false):
		thumb.modulate = Board.NIGHT_TINT
	b.add_child(thumb)
	var path := Line2D.new()
	var pts := PackedVector2Array()
	for p: Variant in Content.map(id)["paths"][0]:
		pts.append(Vector2(30, 30) + Vector2(float(p[0]), float(p[1])) * 0.25)
	path.points = pts
	path.width = 16
	path.default_color = Color("#c9a86a")
	path.joint_mode = Line2D.LINE_JOINT_ROUND
	b.add_child(path)
	var kanji := UiTheme.brush_label(tr("maps.kanji." + id), 84, UiTheme.WASHI, 10)
	kanji.position = Vector2(40, 330)
	kanji.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(kanji)
	var name := UiTheme.label(tr("battle.map." + id), 40, UiTheme.WASHI, 6)
	name.position = Vector2(40, 440)
	name.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(name)
	var row := StarRow.new()
	row.stars = stars
	row.position = Vector2(330, 360)
	row.size = Vector2(180, 60)
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(row)
	if not open:
		var lock := UiTheme.label(tr("maps.locked") % tr("battle.map." + str(Content.map(id).get("unlock_after", ""))), 28, UiTheme.WASHI, 6)
		lock.position = Vector2(40, 510)
		lock.size = Vector2(460, 80)
		lock.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		lock.mouse_filter = Control.MOUSE_FILTER_IGNORE
		b.add_child(lock)
	b.pressed.connect(_on_pick.bind(id))
	_cards.append(b)
	return b


func _on_pick(id: String) -> void:
	for c: Button in _cards:
		c.disabled = true
	say(tr("maps.loading"))
	_message.add_theme_color_override(&"font_color", UiTheme.INDIGO)
	main.play(id)
