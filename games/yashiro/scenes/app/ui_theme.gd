class_name UiTheme extends RefCounted
## The ink-and-paper look for every Control (ARCHITECTURE.md "Assets", palette), built once from
## Assets and set on the root window so every screen inherits it.

const INDIGO := Color("#1f2a44")
const WASHI := Color("#f3ead8")
const VERMILION := Color("#d8432e")
const BAMBOO := Color("#5f8f3e")
const GOLD := Color("#e0b341")
const INK := Color("#22201d")
const SAKURA := Color("#f2b8c6")
const FROST := Color("#9fd3e6")

const BODY_SIZE: int = 34
const SMALL_SIZE: int = 26

static var _shared: Theme


## The one theme every root Control of the game sets. A theme does not pass through the
## Node2D and CanvasLayer parents the battle uses, so each root Control carries it itself.
static func shared() -> Theme:
	if _shared == null:
		_shared = build()
	return _shared


static func build() -> Theme:
	var t := Theme.new()
	t.default_font = Assets.font(&"ui")
	t.default_font_size = BODY_SIZE
	t.set_color(&"font_color", &"Label", INK)
	t.set_color(&"font_outline_color", &"Label", WASHI)
	for state: StringName in [&"normal", &"hover", &"focus"]:
		t.set_stylebox(state, &"Button", texture_box(&"ui.button"))
	t.set_stylebox(&"pressed", &"Button", texture_box(&"ui.button.pressed"))
	t.set_stylebox(&"hover_pressed", &"Button", texture_box(&"ui.button.pressed"))
	t.set_stylebox(&"disabled", &"Button", texture_box(&"ui.button.disabled"))
	for c: StringName in [&"font_color", &"font_hover_color", &"font_focus_color", &"font_pressed_color", &"font_hover_pressed_color"]:
		t.set_color(c, &"Button", WASHI)
	t.set_color(&"font_disabled_color", &"Button", WASHI.darkened(0.3))
	t.set_color(&"font_outline_color", &"Button", INK)
	t.set_constant(&"outline_size", &"Button", 4)
	t.set_stylebox(&"panel", &"Panel", texture_box(&"ui.panel"))
	t.set_stylebox(&"panel", &"PanelContainer", texture_box(&"ui.panel"))
	var field := StyleBoxFlat.new()
	field.bg_color = WASHI.lightened(0.4)
	field.border_color = INK
	field.set_border_width_all(4)
	field.set_corner_radius_all(10)
	field.set_content_margin_all(16)
	t.set_stylebox(&"normal", &"LineEdit", field)
	var focused := field.duplicate() as StyleBoxFlat
	focused.border_color = VERMILION
	t.set_stylebox(&"focus", &"LineEdit", focused)
	t.set_color(&"font_color", &"LineEdit", INK)
	t.set_color(&"caret_color", &"LineEdit", VERMILION)
	t.set_color(&"font_color", &"CheckButton", INK)
	t.set_color(&"font_hover_color", &"CheckButton", INK)
	t.set_color(&"font_pressed_color", &"CheckButton", INK)
	t.set_color(&"font_hover_pressed_color", &"CheckButton", INK)
	t.set_color(&"font_focus_color", &"CheckButton", INK)
	var empty := StyleBoxEmpty.new()
	for state: StringName in [&"normal", &"hover", &"pressed", &"focus", &"hover_pressed"]:
		t.set_stylebox(state, &"CheckButton", empty)
	return t


## A NinePatchRect of a panel asset, its margins from the manifest.
static func nine_patch(id: StringName) -> NinePatchRect:
	var n := NinePatchRect.new()
	n.texture = Assets.texture(id)
	var m: Array = Assets.patch(id)
	if m.size() == 4:
		n.patch_margin_left = m[0]
		n.patch_margin_top = m[1]
		n.patch_margin_right = m[2]
		n.patch_margin_bottom = m[3]
	return n


## A picture that keeps its aspect inside the rect it is given.
static func picture(texture: Texture2D, min_size: Vector2 = Vector2.ZERO) -> TextureRect:
	var t := TextureRect.new()
	t.texture = texture
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.custom_minimum_size = min_size
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return t


static func secondary_button(b: Button) -> void:
	var box := texture_box(&"ui.button.secondary")
	for state: StringName in [&"normal", &"hover", &"focus"]:
		b.add_theme_stylebox_override(state, box)
	b.add_theme_color_override(&"font_color", WASHI)
	b.add_theme_color_override(&"font_hover_color", WASHI)
	b.add_theme_color_override(&"font_focus_color", WASHI)


static func texture_box(id: StringName) -> StyleBoxTexture:
	var box := StyleBoxTexture.new()
	box.texture = Assets.texture(id)
	var m: Array = Assets.patch(id)
	if m.size() == 4:
		box.texture_margin_left = m[0]
		box.texture_margin_top = m[1]
		box.texture_margin_right = m[2]
		box.texture_margin_bottom = m[3]
	box.content_margin_left = 26
	box.content_margin_right = 26
	box.content_margin_top = 12
	box.content_margin_bottom = 16
	return box


static func label(text: String, size: int = BODY_SIZE, color: Color = INK, outline: int = 0) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override(&"font_size", size)
	l.add_theme_color_override(&"font_color", color)
	if outline > 0:
		l.add_theme_constant_override(&"outline_size", outline)
		l.add_theme_color_override(&"font_outline_color", INK if color.get_luminance() > 0.5 else WASHI)
	return l


static func brush_label(text: String, size: int, color: Color = INK, outline: int = 0) -> Label:
	var l := label(text, size, color, outline)
	l.add_theme_font_override(&"font", Assets.font(&"brush"))
	return l


static func button(text: String, size: int = BODY_SIZE) -> Button:
	var b := Button.new()
	b.text = text
	b.add_theme_font_size_override(&"font_size", size)
	b.focus_mode = Control.FOCUS_NONE
	return b


## Makes a screen's root Control cover the viewport. Anchors alone do not size a Control whose
## parent is not a Control (the screens hang under Main, a plain Node).
static func fill_screen(c: Control) -> void:
	c.set_anchors_preset(Control.PRESET_TOP_LEFT)
	c.position = Vector2.ZERO
	c.size = c.get_viewport_rect().size
	c.theme = shared()


## Brush for Japanese, the UI face for Latin text (the brush face has no Latin of its own).
static func title_label(text: String, size: int, color: Color, outline: int = 0) -> Label:
	for ch: String in text:
		if ch.unicode_at(0) >= 0x3000:
			return brush_label(text, size, color, outline)
	return label(text, int(size * 0.8), color, outline)


## A full-screen washi background with the paper overlay.
static func paper(parent: Node) -> void:
	var bg := ColorRect.new()
	bg.color = WASHI
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(bg)
	parent.add_child(paper_overlay())


static func paper_overlay(amount: float = 0.16) -> ColorRect:
	var overlay := ColorRect.new()
	overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var mat := ShaderMaterial.new()
	mat.shader = Assets.shader(&"washi")
	mat.set_shader_parameter(&"amount", amount)
	overlay.material = mat
	return overlay
