class_name WaveStrip extends Control
## The coming wave in Prepare, as a compact strip of cards along the bottom edge, where no map
## has its path, so it never hides what the player is building around. Each card shows the
## yokai, a gold glow for a faded word, its shield layers and how many come; tapping one opens
## that yokai's info card. The tab above it folds the strip away and back.

signal card_pressed(kind: StringName)

const CARD := Vector2(104, 118)
const GAP: float = 8.0
const TAB := Vector2(260, 40)
const BOTTOM: float = 6.0
const MAX_RINGS: int = 4
## A card's name shrinks from the largest size to fit its width on one line (Tsuchigumo, Rokurokubi).
const NAME_WIDTH: float = CARD.x - 16.0
const NAME_LARGEST: int = 18
const NAME_SMALLEST: int = 13

var collapsed: bool = false

var _cards: HBoxContainer
var _tab: Button
var _shield_texture: Texture2D
var _count: int = 0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_shield_texture = Assets.texture(&"yokai.shield")
	_tab = UiTheme.button("", 22)
	UiTheme.secondary_button(_tab)
	_tab.size = TAB
	_tab.pressed.connect(toggle)
	add_child(_tab)
	_cards = HBoxContainer.new()
	_cards.add_theme_constant_override(&"separation", int(GAP))
	_cards.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_cards)
	_update_tab()


## The strip's band: the full width, CARD tall plus the tab, against the bottom edge.
static func band(screen: Vector2) -> Rect2:
	var h: float = CARD.y + TAB.y + BOTTOM
	return Rect2(0.0, screen.y - h, screen.x, h)


## Where the cards sit for `count` of them, centred along the bottom edge between the corner
## buttons (charms on the left, Start wave on the right); a long wave's cards shrink to fit.
static func cards_rect(screen: Vector2, count: int) -> Rect2:
	var k: float = card_scale(screen, count)
	var w: float = _row_width(count) * k
	return Rect2((screen.x - w) / 2.0, screen.y - CARD.y * k - BOTTOM, w, CARD.y * k)


## 1, or less when `count` cards at full size would reach under a corner button.
static func card_scale(screen: Vector2, count: int) -> float:
	var room: float = screen.x - 2.0 * (BattleHud.WAVE_BUTTON.x + 2.0 * BattleHud.MARGIN)
	return clampf(room / maxf(1.0, _row_width(count)), 0.0, 1.0)


static func _row_width(count: int) -> float:
	return maxf(0.0, count * (CARD.x + GAP) - GAP)


func layout(screen: Vector2) -> void:
	var b: Rect2 = band(screen)
	position = b.position
	size = b.size
	var r: Rect2 = cards_rect(screen, _count)
	var k: float = card_scale(screen, _count)
	_cards.position = r.position - b.position
	_cards.scale = Vector2(k, k)
	_cards.size = r.size / maxf(k, 0.01)
	_tab.position = Vector2((screen.x - TAB.x) / 2.0, (r.position.y - b.position.y - TAB.y) if not collapsed else b.size.y - TAB.y - BOTTOM)


func toggle() -> void:
	collapsed = not collapsed
	_cards.visible = not collapsed
	_update_tab()
	layout(get_viewport_rect().size)


func _update_tab() -> void:
	_tab.text = (tr("hud.next_wave") + "  ▴") if collapsed else (tr("hud.next_wave") + "  ▾")


func card_count() -> int:
	return _count


## The card row as drawn now, in screen pixels (tests).
func row_rect() -> Rect2:
	return Rect2(position + _cards.position, _cards.get_combined_minimum_size() * _cards.scale)


## Presses a card as a tap would (tests and the demo bot).
func press(index: int) -> void:
	if index >= 0 and index < _cards.get_child_count():
		card_pressed.emit(StringName(_cards.get_child(index).get_meta(&"kind")))


func show_preview(preview: Array) -> void:
	for c: Node in _cards.get_children():
		_cards.remove_child(c)
		c.queue_free()
	for entry: Variant in preview:
		var e: Dictionary = entry
		_cards.add_child(_card(StringName(e.get("kind", &"kappa")), bool(e.get("gold", false)),
			int(e.get("layers", 0)), int(e.get("count", 1))))
	_count = preview.size()
	layout(get_viewport_rect().size)


func _card(kind: StringName, gold: bool, layers: int, count: int) -> Control:
	var card := PanelContainer.new()
	card.custom_minimum_size = CARD
	# The theme's panel pads its content for text; a card is a picture, and must stay CARD wide so
	# cards_rect() knows where the row ends.
	var frame: StyleBoxTexture = UiTheme.texture_box(&"ui.panel")
	frame.content_margin_left = 8
	frame.content_margin_right = 8
	frame.content_margin_top = 8
	frame.content_margin_bottom = 8
	card.add_theme_stylebox_override(&"panel", frame)
	card.mouse_filter = Control.MOUSE_FILTER_STOP
	card.set_meta(&"kind", kind)
	card.gui_input.connect(func(event: InputEvent) -> void:
		var mb := event as InputEventMouseButton
		if mb != null and mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT:
			card_pressed.emit(kind))
	var inner := Control.new()
	inner.custom_minimum_size = CARD - Vector2(16, 16)
	inner.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(inner)
	var pic_rect := Rect2(-10, -16, CARD.x, 92)
	if gold:
		inner.add_child(_fit(Assets.texture(&"yokai.gold"), pic_rect))
	inner.add_child(_fit(Assets.frames(StringName("yokai.%s.walk" % kind)).get_frame_texture(&"default", 0), pic_rect))
	if layers > 0:
		# The pale shield art vanishes on washi, so the layers sit on an indigo tab.
		var tab := Panel.new()
		var box := StyleBoxFlat.new()
		box.bg_color = UiTheme.INDIGO
		box.set_corner_radius_all(10)
		tab.add_theme_stylebox_override(&"panel", box)
		var shown: int = mini(layers, MAX_RINGS)
		tab.size = Vector2(8 + shown * 18 + 10, 28)
		tab.position = Vector2(-6, -8)
		tab.mouse_filter = Control.MOUSE_FILTER_IGNORE
		inner.add_child(tab)
		for i: int in shown:
			tab.add_child(_fit(_shield_texture, Rect2(3 + i * 18, 1, 26, 26)))
	if count > 1:
		var many := UiTheme.label("×%d" % count, 24, UiTheme.VERMILION, 6)
		many.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
		many.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		many.size = Vector2(CARD.x - 16, 30)
		many.position = Vector2(0, 50)
		inner.add_child(many)
	var name := UiTheme.label(tr("yokai." + String(kind)), NAME_LARGEST, UiTheme.INK)
	name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	name.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	UiTheme.fit_label(name, NAME_WIDTH, 1, NAME_LARGEST, NAME_SMALLEST)
	name.size.y = 26.0
	name.position = Vector2(0, 76)
	name.set_meta(&"name", true)
	inner.add_child(name)
	return card


static func _fit(texture: Texture2D, r: Rect2) -> TextureRect:
	var t := TextureRect.new()
	t.texture = texture
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.position = r.position
	t.size = r.size
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return t
