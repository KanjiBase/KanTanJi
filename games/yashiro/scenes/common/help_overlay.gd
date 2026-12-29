class_name HelpOverlay extends Control
## "How to play": one illustrated card per thing to know (build in Prepare, start the wave, break
## shields with focus, abilities, towers in danger, the info cards), over any screen. The title
## shows it once by itself (save key `help_seen`) and on its button after that.

signal closed

const SEEN_KEY: String = "help_seen"
const MARGIN: float = 48.0
const GAP: float = 24.0
## Step → the pictures drawn on its card, back to front: [asset id, centre (share of the picture
## area), height (share of it)].
const STEPS: Array = [
	["help.build", [[&"pad", Vector2(0.5, 0.78), 0.32], [&"tower.archer.t1", Vector2(0.5, 0.5), 0.8]]],
	["help.start", [[&"ui.button.start_wave", Vector2(0.5, 0.5), 0.45], [&"ui.icon.spirit", Vector2(0.82, 0.3), 0.3]]],
	["help.break", [[&"yokai.kappa.walk", Vector2(0.45, 0.55), 0.75], [&"yokai.shield", Vector2(0.45, 0.48), 0.6], [&"ui.focus.on", Vector2(0.85, 0.25), 0.3]]],
	["help.abilities", [[&"tower.onmyoji.t2", Vector2(0.45, 0.55), 0.85], [&"ui.icon.combo", Vector2(0.72, 0.2), 0.3]]],
	["help.danger", [[&"tower.archer.t2", Vector2(0.45, 0.58), 0.8], [&"ui.threat", Vector2(0.45, 0.14), 0.28]]],
	["help.info", [[&"ui.card.info", Vector2(0.5, 0.5), 0.8], [&"charm.ofuda", Vector2(0.5, 0.5), 0.5]]],
]

var _dim: ColorRect
var _title: Label
var _close: Button
var _cards: Array[Control] = []


static func seen(save: Dictionary) -> bool:
	return bool(save.get(SEEN_KEY, false))


static func open(parent: Node) -> HelpOverlay:
	var h := HelpOverlay.new()
	parent.add_child(h)
	return h


## Title, the step cards (3 a row, or 2 on a tall screen) and Close, from the viewport size.
static func layout_rects(screen: Vector2) -> Dictionary:
	var columns: int = 3 if screen.x / screen.y >= 1.5 else 2
	var rows: int = ceili(float(STEPS.size()) / columns)
	var top: float = MARGIN + 110
	var bottom: float = screen.y - MARGIN - 84 - GAP
	var w: float = (screen.x - 2 * MARGIN - (columns - 1) * GAP) / columns
	var h: float = (bottom - top - (rows - 1) * GAP) / rows
	var cards: Array[Rect2] = []
	for i: int in STEPS.size():
		cards.append(Rect2(MARGIN + (i % columns) * (w + GAP), top + (i / columns) * (h + GAP), w, h))
	return {"title": Rect2(MARGIN, MARGIN, screen.x - 2 * MARGIN, 100), "cards": cards,
		"close": Rect2(screen.x - MARGIN - 320, screen.y - MARGIN - 84, 320, 84)}


func _ready() -> void:
	UiTheme.fill_screen(self)
	mouse_filter = Control.MOUSE_FILTER_STOP
	_dim = ColorRect.new()
	_dim.color = Color(UiTheme.INDIGO, 0.92)
	_dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(_dim)
	_title = UiTheme.title_label(tr("help.title"), 80, UiTheme.WASHI, 8)
	add_child(_title)
	for step: Array in STEPS:
		var card := _card(str(step[0]), step[1])
		_cards.append(card)
		add_child(card)
	_close = UiTheme.button(tr("help.close"), 38)
	_close.pressed.connect(close)
	add_child(_close)
	layout(get_viewport_rect().size)
	get_viewport().size_changed.connect(func() -> void: layout(get_viewport_rect().size))


func layout(screen: Vector2) -> void:
	size = screen
	var r: Dictionary = layout_rects(screen)
	_title.position = (r["title"] as Rect2).position
	_title.size = (r["title"] as Rect2).size
	_close.position = (r["close"] as Rect2).position
	_close.size = (r["close"] as Rect2).size
	for i: int in _cards.size():
		var rect: Rect2 = r["cards"][i]
		_cards[i].position = rect.position
		_cards[i].size = rect.size


## Marks the help seen in the save and closes it.
func close() -> void:
	if not seen(SaveGame.data):
		SaveShim.set_value(SEEN_KEY, true)
	closed.emit()
	queue_free()


func _card(text_key: String, pictures: Array) -> Control:
	var card := HelpCard.new()
	card.pictures = pictures
	card.text = tr(text_key)
	return card


## One step: a washi card with its pictures above and its sentence below, placed by hand from
## the card's size (a wrapping label inside containers would size the card from one word a line).
class HelpCard extends Control:
	var pictures: Array = []
	var text: String = ""
	var _bg: NinePatchRect
	var _art: HelpPicture
	var _label: Label

	func _ready() -> void:
		_bg = UiTheme.nine_patch(&"ui.panel")
		add_child(_bg)
		_art = HelpPicture.new()
		_art.pictures = pictures
		add_child(_art)
		_label = UiTheme.label(text, 26, UiTheme.INK)
		_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		_label.vertical_alignment = VERTICAL_ALIGNMENT_TOP
		add_child(_label)
		resized.connect(_layout)
		_layout()

	func _layout() -> void:
		_bg.size = size
		var text_h: float = minf(130.0, size.y * 0.45)
		_art.position = Vector2(24, 20)
		_art.size = Vector2(size.x - 48, size.y - text_h - 36)
		_label.position = Vector2(28, size.y - text_h - 12)
		_label.size = Vector2(size.x - 56, text_h)
		_label.custom_minimum_size = Vector2(size.x - 56, 0)


## The pictures of one step, drawn into whatever size the card gives them.
class HelpPicture extends Control:
	var pictures: Array = []

	func _ready() -> void:
		resized.connect(queue_redraw)

	func _draw() -> void:
		for p: Array in pictures:
			var tex: Texture2D = ArtShim.texture(p[0])
			var h: float = size.y * float(p[2])
			var w: float = h * tex.get_size().x / maxf(1.0, tex.get_size().y)
			var centre: Vector2 = size * (p[1] as Vector2)
			draw_texture_rect(tex, Rect2(centre - Vector2(w, h) / 2.0, Vector2(w, h)), false)
