class_name InfoCardShim extends Control
## INTEGRATION SHIM, to be removed: the battle opens info cards through `InfoCardShim.open`, which
## hands over to the shared card (scenes/common/info_card.gd, `InfoCard.open(parent, kind, id)`,
## made by the meta builder) when it exists, and otherwise shows this minimal card: the name and
## the numbers the battle knows. The integrator replaces `InfoCardShim.open` with `InfoCard.open`.

const SHARED := "res://scenes/common/info_card.gd"
const SIZE := Vector2(620, 380)
const KINDS: Array[StringName] = [&"tower", &"branch", &"ability", &"yokai", &"charm", &"talent"]

var kind: StringName = &""
var id: String = ""


static func open(parent: Node, card_kind: StringName, card_id: String) -> void:
	if ResourceLoader.exists(SHARED):
		(load(SHARED) as GDScript).call(&"open", parent, card_kind, card_id)
		return
	for c: Node in parent.get_children():
		if c is InfoCardShim:
			c.queue_free()
	var card := InfoCardShim.new()
	card.kind = card_kind
	card.id = card_id
	parent.add_child(card)


## The open shim card under `parent`, or null.
static func find(parent: Node) -> InfoCardShim:
	for c: Node in parent.get_children():
		if c is InfoCardShim and not c.is_queued_for_deletion():
			return c
	return null


func _ready() -> void:
	theme = UiTheme.shared()
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	var dim := ColorRect.new()
	dim.color = Color(UiTheme.INK, 0.45)
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(dim)
	var panel := PanelContainer.new()
	panel.custom_minimum_size = SIZE
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(panel)
	var screen: Vector2 = get_viewport_rect().size
	panel.position = (screen - SIZE) / 2.0
	var col := VBoxContainer.new()
	col.add_theme_constant_override(&"separation", 10)
	panel.add_child(col)
	var title := UiTheme.label(title_of(kind, id), 44, UiTheme.INK)
	col.add_child(title)
	for line: String in lines_of(kind, id):
		var l := UiTheme.label(line, 28, UiTheme.INK)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size = Vector2(SIZE.x - 40, 0)
		col.add_child(l)
	var hint := UiTheme.label(tr("info.tap_to_close"), 22, Color(UiTheme.INK, 0.6))
	col.add_child(hint)


func _gui_input(event: InputEvent) -> void:
	var mb := event as InputEventMouseButton
	if mb != null and mb.pressed:
		accept_event()
		queue_free()


static func title_of(card_kind: StringName, card_id: String) -> String:
	match card_kind:
		&"tower":
			return TranslationServer.translate("tower." + card_id)
		&"branch", &"ability", &"yokai":
			return TranslationServer.translate(String(card_kind) + "." + card_id)
	return card_id.get_slice(".", card_id.get_slice_count(".") - 1).capitalize()


## What the battle can say about it without the shared card: numbers and the damage it deals or takes.
static func lines_of(card_kind: StringName, card_id: String) -> PackedStringArray:
	var out := PackedStringArray()
	match card_kind:
		&"tower":
			var spec: Dictionary = Rules.current.tower(card_id)
			if spec.is_empty():
				return out
			var t1: Dictionary = spec["tiers"][0]
			out.append(TranslationServer.translate("info.numbers") % [int(t1["damage"]), float(t1["rate"]), int(t1["range"])])
			out.append(TranslationServer.translate("info.damage." + String(RunShim.damage_type(card_id))))
		&"yokai":
			var spec: Dictionary = Rules.current.kind(StringName(card_id))
			if spec.is_empty():
				return out
			out.append(TranslationServer.translate("info.yokai_numbers") % [int(spec.get("shield_layers", 0)), int(spec.get("speed", 0))])
			var r: Dictionary = RunShim.resist(StringName(card_id))
			for k: String in ["physical", "spirit", "area"]:
				if float(r[k]) > 0.0:
					out.append(TranslationServer.translate("info.resists." + k) % roundi(float(r[k]) * 100.0))
	return out
