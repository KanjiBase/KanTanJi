extends Control
## The maps with their best stars from the save, in a grid laid out from the viewport. A map opens
## once the one before it is cleared (DESIGN.md "Maps", "New maps"); a locked one says which.

const MARGIN: float = 48.0
const GAP: float = 28.0
const COLUMNS: int = 3
## SHIM until the play test's maps land in content/maps (ARCHITECTURE.md "Additions after the
## first play test"): map id → the map it opens after. Shown locked while Content lacks them; the
## integrator deletes this once Content.map_ids() lists all six.
const COMING_MAPS: Dictionary = {"festival_night": "castle_town", "snow_temple": "festival_night", "rashomon": "snow_temple"}

var main: Node

var _title: Label
var _message: Label
var _back: Button
var _shrine: Button
var _cards: Array[Button] = []


static func map_list() -> PackedStringArray:
	var ids: PackedStringArray = Content.map_ids()
	for id: String in COMING_MAPS:
		if not ids.has(id):
			ids.append(id)
	return ids


static func unlock_after(map_id: String) -> String:
	if Content.maps.has(map_id):
		var after: Variant = Content.map(map_id).get("unlock_after")
		return "" if after == null else str(after)
	return str(COMING_MAPS.get(map_id, ""))


## Where each part goes: title, the card grid (rows of COLUMNS), message, Back and Shrine.
static func layout_rects(screen: Vector2, count: int) -> Dictionary:
	var rows: int = ceili(float(count) / COLUMNS)
	var grid_top: float = 150.0
	var grid_bottom: float = screen.y - MARGIN - 84 - 70
	var card_w: float = (screen.x - 2 * MARGIN - (COLUMNS - 1) * GAP) / COLUMNS
	var card_h: float = (grid_bottom - grid_top - (rows - 1) * GAP) / maxf(1.0, rows)
	var cards: Array[Rect2] = []
	for i: int in count:
		var col: int = i % COLUMNS
		var row: int = i / COLUMNS
		cards.append(Rect2(MARGIN + col * (card_w + GAP), grid_top + row * (card_h + GAP), card_w, card_h))
	return {
		"title": Rect2(MARGIN, 20, screen.x - 2 * MARGIN, 110),
		"cards": cards,
		"message": Rect2(MARGIN, grid_bottom + 8, screen.x - 2 * MARGIN, 56),
		"back": Rect2(MARGIN, screen.y - MARGIN - 84, 260, 84),
		"shrine": Rect2(MARGIN + 300, screen.y - MARGIN - 84, 300, 84),
	}


func _ready() -> void:
	UiTheme.fill_screen(self)
	UiTheme.paper(self)
	_title = UiTheme.title_label(tr("maps.title"), 90, UiTheme.INK)
	add_child(_title)
	for id: String in map_list():
		var card := _card(id, is_open(id, SaveGame.data), stars_of(id, SaveGame.data))
		add_child(card)
	_message = UiTheme.label("", 32, UiTheme.VERMILION)
	add_child(_message)
	_back = UiTheme.button(tr("common.back"), 34)
	UiTheme.secondary_button(_back)
	_back.pressed.connect(func() -> void: main.go_title())
	add_child(_back)
	_shrine = UiTheme.button(tr("title.shrine"), 34)
	_shrine.pressed.connect(func() -> void: main.go_shrine())
	add_child(_shrine)
	layout(get_viewport_rect().size)
	get_viewport().size_changed.connect(func() -> void: layout(get_viewport_rect().size))


func layout(screen: Vector2) -> void:
	size = screen
	var r: Dictionary = layout_rects(screen, _cards.size())
	_set_rect(_title, r["title"])
	_set_rect(_message, r["message"])
	_set_rect(_back, r["back"])
	_set_rect(_shrine, r["shrine"])
	for i: int in _cards.size():
		_set_rect(_cards[i], (r["cards"] as Array)[i])
		_cards[i].queue_redraw()


static func _set_rect(c: Control, rect: Rect2) -> void:
	c.position = rect.position
	c.size = rect.size


func say(text: String) -> void:
	if _message != null:
		_message.text = text


static func stars_of(map_id: String, save: Dictionary) -> int:
	var stars: Variant = save.get("stars", {})
	return int((stars as Dictionary).get(map_id, 0)) if stars is Dictionary else 0


## The first map is always open; another once it is in the save's opened list or the map it
## follows has a star. A map content does not have yet is never open.
static func is_open(map_id: String, save: Dictionary) -> bool:
	if not Content.maps.has(map_id):
		return false
	var after: String = unlock_after(map_id)
	if after == "":
		return true
	var opened: Variant = save.get("opened", [])
	if opened is Array and (opened as Array).has(map_id):
		return true
	return stars_of(after, save) > 0


func _card(id: String, open: bool, stars: int) -> Button:
	var b := MapCard.new()
	b.map_id = id
	b.open = open
	b.stars = stars
	if not open:
		b.lock_text = tr("maps.locked") % tr("mapinfo.name." + unlock_after(id))
	b.focus_mode = Control.FOCUS_NONE
	b.disabled = not open
	b.pressed.connect(_on_pick.bind(id))
	_cards.append(b)
	return b


func _on_pick(id: String) -> void:
	for c: Button in _cards:
		c.disabled = true
	say(tr("maps.loading"))
	_message.add_theme_color_override(&"font_color", UiTheme.INDIGO)
	main.play(id)


## One map: its ground and path as a thumbnail, the kanji, name, a line about it, the stars, and
## for a locked map which one to clear first. Everything sized from the card's own size.
class MapCard extends Button:
	var map_id: String = ""
	var open: bool = false
	var stars: int = 0
	var lock_text: String = ""

	var _thumb: TextureRect
	var _path: Line2D
	var _kanji: Label
	var _name: Label
	var _line: Label
	var _stars: StarRow
	var _lock: Label

	func _ready() -> void:
		clip_contents = true
		_thumb = TextureRect.new()
		_thumb.texture = ArtShim.texture(StringName("map.%s.ground" % map_id))
		_thumb.stretch_mode = TextureRect.STRETCH_TILE
		_thumb.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		_thumb.mouse_filter = Control.MOUSE_FILTER_IGNORE
		if bool(Content.map(map_id).get("night", false)) or map_id == "festival_night":
			_thumb.modulate = Board.NIGHT_TINT
		if map_id == "snow_temple":
			_thumb.modulate = UiTheme.FROST.lightened(0.4)
		add_child(_thumb)
		_path = Line2D.new()
		_path.default_color = Color("#c9a86a")
		_path.joint_mode = Line2D.LINE_JOINT_ROUND
		add_child(_path)
		_kanji = UiTheme.brush_label(tr("mapinfo.kanji." + map_id), 80, UiTheme.WASHI, 10)
		_kanji.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(_kanji)
		_name = UiTheme.label(tr("mapinfo.name." + map_id), 36, UiTheme.WASHI, 6)
		_name.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_name.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		add_child(_name)
		_line = UiTheme.label(tr("mapinfo.line." + map_id), 24, UiTheme.WASHI, 5)
		_line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		_line.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(_line)
		_stars = StarRow.new()
		_stars.stars = stars
		_stars.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(_stars)
		if not open:
			modulate = Color(0.82, 0.82, 0.82)
			_lock = UiTheme.label(lock_text, 26, UiTheme.WASHI, 6)
			_lock.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			_lock.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
			_lock.mouse_filter = Control.MOUSE_FILTER_IGNORE
			add_child(_lock)
		resized.connect(_layout)
		_layout()

	func _layout() -> void:
		var pad: float = 22.0
		var thumb := Rect2(pad, pad, size.x - 2 * pad, size.y * 0.48)
		_thumb.position = thumb.position
		_thumb.size = thumb.size
		var scale: float = minf(thumb.size.x / Board.SIZE.x, thumb.size.y / Board.SIZE.y)
		var offset: Vector2 = thumb.position + (thumb.size - Board.SIZE * scale) / 2.0
		var pts := PackedVector2Array()
		var paths: Array = Content.map(map_id).get("paths", [])
		if not paths.is_empty():
			for p: Variant in paths[0]:
				pts.append(offset + Vector2(clampf(float(p[0]), 0.0, Board.SIZE.x), float(p[1])) * scale)
		_path.points = pts
		_path.width = maxf(8.0, 130.0 * scale)
		var row_h: float = clampf(size.y * 0.17, 50.0, 76.0)
		var below: float = thumb.end.y + 6
		_kanji.add_theme_font_size_override(&"font_size", int(row_h * 0.85))
		_kanji.position = Vector2(pad, below - row_h * 0.12)
		var kanji_w: float = _kanji.get_minimum_size().x
		var star_h: float = clampf(thumb.size.y * 0.2, 34.0, 56.0)
		_stars.size = Vector2(star_h * 3.3, star_h)
		_stars.position = thumb.end - _stars.size - Vector2(10, 8)
		_name.position = Vector2(pad + kanji_w + 16, below + (row_h - 44) / 2.0)
		_name.size = Vector2(maxf(10.0, size.x - pad - _name.position.x), 44)
		_line.position = Vector2(pad, below + row_h + 4)
		_line.size = Vector2(size.x - 2 * pad, maxf(10.0, size.y - _line.position.y - 10))
		_line.custom_minimum_size.x = size.x - 2 * pad
		if _lock != null:
			_lock.position = Vector2(pad + size.x * 0.25, thumb.position.y + (thumb.size.y - 80) / 2.0)
			_lock.size = Vector2(size.x * 0.75 - 2 * pad - 12, 80)
			_lock.custom_minimum_size.x = _lock.size.x
