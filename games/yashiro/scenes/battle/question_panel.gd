class_name QuestionPanel extends Control
## The bottom sheet (40 % of the screen) that slides up over the running battle with one
## question: the prompt big in the brush font, four answers with A–D badges (keys 1–4 or A–D), or
## a typed answer with live romaji → kana. QuestionFlow holds the state; this draws it and talks
## to the Session.

signal answered(req: Dictionary, right: bool, from: Vector2, text: String, solution: Dictionary)
signal closed(req: Dictionary)
signal failed(req: Dictionary, error: Dictionary)

const HEIGHT_FRACTION: float = 0.4
const SLIDE_SECONDS: float = 0.18
const LETTERS: PackedStringArray = ["A", "B", "C", "D"]

var flow := QuestionFlow.new()
## The Session autoload, or a stand-in in tests.
var session: Node

var _sheet: Control
var _caption: Label
var _action: Label
var _reading: Label
var _prompt: Label
var _meaning: Label
var _grid: GridContainer
var _buttons: Array[Button] = []
var _typed_box: Control
var _field: LineEdit
var _kana: Label
var _submit: Button
var _solution: Label
var _waiting: Label
var _close: Button
var _tween: Tween
var _shown: bool = false
var _box_right: StyleBoxFlat
var _box_wrong: StyleBoxFlat
var _box_faded: StyleBoxFlat
var _ticket: int = 0


func _ready() -> void:
	if session == null:
		session = get_node_or_null(^"/root/Session")
	UiTheme.fill_screen(self)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_box_right = _flat(UiTheme.BAMBOO)
	_box_wrong = _flat(UiTheme.INK)
	_box_faded = _flat(UiTheme.WASHI.darkened(0.12))
	_box_faded.border_color = Color(UiTheme.INK, 0.4)
	_build()
	_sheet.visible = false


func _build() -> void:
	_sheet = Control.new()
	_sheet.size = Vector2(get_viewport_rect().size.x, get_viewport_rect().size.y * HEIGHT_FRACTION)
	_sheet.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_sheet)
	var bg := NinePatchRect.new()
	bg.texture = Assets.texture(&"ui.panel")
	var m: Array = Assets.patch(&"ui.panel")
	if m.size() == 4:
		bg.patch_margin_left = m[0]
		bg.patch_margin_top = m[1]
		bg.patch_margin_right = m[2]
		bg.patch_margin_bottom = m[3]
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.offset_left = -12
	bg.offset_right = 12
	bg.offset_bottom = 40
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_sheet.add_child(bg)

	var left := Control.new()
	left.position = Vector2(48, 26)
	left.size = Vector2(700, 380)
	left.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_sheet.add_child(left)
	_action = UiTheme.label("", 26, UiTheme.VERMILION)
	_action.position = Vector2(0, 0)
	left.add_child(_action)
	_caption = UiTheme.label("", 32, UiTheme.INK)
	_caption.position = Vector2(0, 36)
	left.add_child(_caption)
	_reading = UiTheme.label("", 34, UiTheme.INDIGO)
	_reading.position = Vector2(0, 104)
	_reading.size = Vector2(700, 48)
	_reading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	left.add_child(_reading)
	_prompt = UiTheme.brush_label("", 132, UiTheme.INK)
	_prompt.position = Vector2(0, 140)
	_prompt.size = Vector2(700, 200)
	_prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_prompt.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	left.add_child(_prompt)
	_meaning = UiTheme.label("", 54, UiTheme.INK)
	_meaning.position = Vector2(0, 120)
	_meaning.size = Vector2(700, 240)
	_meaning.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_meaning.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_meaning.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	left.add_child(_meaning)
	_waiting = UiTheme.brush_label("…", 120, UiTheme.INDIGO)
	_waiting.position = Vector2(1180, 120)
	_sheet.add_child(_waiting)

	_grid = GridContainer.new()
	_grid.columns = 2
	_grid.position = Vector2(790, 40)
	_grid.size = Vector2(1080, 340)
	_grid.add_theme_constant_override(&"h_separation", 24)
	_grid.add_theme_constant_override(&"v_separation", 24)
	_sheet.add_child(_grid)
	for i: int in 4:
		var b := UiTheme.button("", 40)
		b.custom_minimum_size = Vector2(528, 136)
		b.clip_text = true
		b.alignment = HORIZONTAL_ALIGNMENT_CENTER
		b.pressed.connect(_on_option.bind(i))
		var badge := UiTheme.label(LETTERS[i], 30, UiTheme.INK)
		var circle := StyleBoxFlat.new()
		circle.bg_color = UiTheme.WASHI
		circle.set_corner_radius_all(26)
		circle.set_border_width_all(3)
		circle.border_color = UiTheme.INK
		badge.add_theme_stylebox_override(&"normal", circle)
		badge.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		badge.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		badge.size = Vector2(52, 52)
		badge.position = Vector2(14, 14)
		badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
		b.add_child(badge)
		_grid.add_child(b)
		_buttons.append(b)

	_typed_box = Control.new()
	_typed_box.position = Vector2(800, 60)
	_typed_box.size = Vector2(1060, 330)
	_typed_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_sheet.add_child(_typed_box)
	_kana = UiTheme.label("", 64, UiTheme.INK)
	_kana.position = Vector2(0, 0)
	_kana.size = Vector2(1060, 96)
	_kana.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_typed_box.add_child(_kana)
	_field = LineEdit.new()
	_field.position = Vector2(60, 110)
	_field.size = Vector2(700, 96)
	_field.add_theme_font_size_override(&"font_size", 48)
	_field.placeholder_text = tr("q.type_romaji")
	_field.text_changed.connect(_on_typing)
	_field.text_submitted.connect(func(_t: String) -> void: _on_submit())
	_typed_box.add_child(_field)
	_submit = UiTheme.button(tr("q.submit"), 40)
	_submit.position = Vector2(790, 110)
	_submit.size = Vector2(240, 96)
	_submit.pressed.connect(_on_submit)
	_typed_box.add_child(_submit)
	_solution = UiTheme.label("", 40, UiTheme.VERMILION)
	_solution.position = Vector2(48, 352)
	_solution.size = Vector2(1824, 56)
	_solution.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_sheet.add_child(_solution)

	_close = UiTheme.button("×", 40)
	_close.position = Vector2(1920 - 96, -36)
	_close.size = Vector2(76, 76)
	_close.pressed.connect(cancel)
	UiTheme.secondary_button(_close)
	_sheet.add_child(_close)


func is_busy() -> bool:
	return flow.is_busy()


func time_scale(calm: bool) -> float:
	return flow.time_scale(calm)


## Asks the request's question; false while another question is open.
func open(req: Dictionary) -> bool:
	if not flow.begin(req):
		return false
	_reset_view()
	_slide(true)
	var task: Dictionary = req["task"]
	_action.text = str(req.get("label", ""))
	_caption.text = tr(caption_key(str(task["skill"]), str(task["form"])))
	_ask(task)
	return true


func cancel() -> void:
	var req: Dictionary = flow.request
	if flow.cancel():
		_ticket += 1
		_slide(false)
		closed.emit(req)


## Picks an option by index, as a tap or the keys 1–4/A–D do.
func choose(index: int) -> void:
	var option_id: String = flow.choose(index)
	if option_id == "":
		return
	_grade(await session.answer(str(flow.question["question_id"]), option_id), _buttons[index])


## Types into the answer field as the keyboard would (live romaji → kana included).
func type_text(text: String) -> void:
	_field.text += text
	_on_typing(_field.text)


func submit_typed() -> void:
	_on_submit()


func option_buttons() -> Array[Button]:
	return _buttons


static func caption_key(skill: String, form: String) -> String:
	if form == "typed":
		return "q.%s_typed" % skill
	return "q." + skill


func _ask(task: Dictionary) -> void:
	_ticket += 1
	var ticket: int = _ticket
	var reply: Dictionary = await session.ask(str(task["item"]), str(task["skill"]), str(task["form"]))
	if ticket != _ticket:
		return
	var req: Dictionary = flow.request
	flow.loaded(reply)
	if flow.state == QuestionFlow.State.OPEN:
		_show_question()
	elif not flow.error.is_empty():
		_slide(false)
		failed.emit(req, flow.error)


func _show_question() -> void:
	_waiting.visible = false
	var q: Dictionary = flow.question
	var prompt: Dictionary = q.get("prompt", {}) if q.get("prompt") is Dictionary else {}
	var surface: String = str(prompt.get("surface", ""))
	if surface != "":
		_prompt.text = surface
		_prompt.add_theme_font_size_override(&"font_size", 132 if surface.length() <= 3 else 100)
		_reading.text = str(prompt.get("reading", ""))
		_meaning.text = ""
	else:
		_prompt.text = ""
		_reading.text = ""
		_meaning.text = str(prompt.get("meaning", ""))
	if flow.is_typed():
		_typed_box.visible = true
		_field.editable = true
		_field.clear()
		_kana.text = ""
		_field.grab_focus()
	else:
		_grid.visible = true
		var options: Array = flow.options()
		for i: int in _buttons.size():
			var b: Button = _buttons[i]
			b.visible = i < options.size()
			b.disabled = false
			if i < options.size():
				b.text = str(options[i]["text"])
				var long: bool = b.text.length() > 14
				b.add_theme_font_size_override(&"font_size", 32 if long else 44)


func _on_option(index: int) -> void:
	choose(index)


func _on_typing(text: String) -> void:
	var kana: String = Romaji.to_kana(text)
	if kana != text:
		_field.text = kana
		_field.caret_column = kana.length()
	_kana.text = Romaji.to_kana(_field.text, true)


func _on_submit() -> void:
	var text: String = flow.submit(_field.text)
	if text == "":
		return
	_field.editable = false
	_grade(await session.answer(str(flow.question["question_id"]), "", text), _submit)


func _grade(reply: Dictionary, from: Control) -> void:
	var req: Dictionary = flow.request
	flow.graded(reply)
	if flow.state == QuestionFlow.State.CLOSED:
		_slide(false)
		failed.emit(req, flow.error)
		return
	var right: bool = flow.is_right()
	var solution: Dictionary = flow.solution()
	for b: Button in _buttons:
		b.disabled = true
	var correct: String = flow.correct_option()
	var options: Array = flow.options()
	for i: int in mini(options.size(), _buttons.size()):
		var id: String = str(options[i]["id"])
		if id == correct:
			_paint(_buttons[i], _box_right)
		elif id == flow.chosen_option and not right:
			_paint(_buttons[i], _box_wrong)
		else:
			_paint(_buttons[i], _box_faded, Color(UiTheme.INK, 0.45))
	if not flow.is_perfect() or flow.is_typed():
		_solution.text = "%s  %s · %s" % [solution.get("surface", ""), solution.get("reading", ""), solution.get("meaning", "")]
		_solution.add_theme_color_override(&"font_color", UiTheme.BAMBOO if right else UiTheme.VERMILION)
	var shown: String = from.text if from is Button else ""
	if flow.is_typed():
		shown = flow.typed_text
	var centre: Vector2 = from.get_global_rect().get_center()
	answered.emit(req, right, centre, shown, solution)


func _process(delta: float) -> void:
	var req: Dictionary = flow.request
	if flow.tick(delta):
		_slide(false)
		closed.emit(req)


func _unhandled_key_input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null or not key.pressed or key.echo:
		return
	if key.keycode == KEY_ESCAPE and flow.state == QuestionFlow.State.OPEN:
		cancel()
		get_viewport().set_input_as_handled()
		return
	if flow.state != QuestionFlow.State.OPEN or flow.is_typed():
		return
	var index: int = QuestionFlow.key_index(key.keycode)
	if index >= 0:
		get_viewport().set_input_as_handled()
		choose(index)


func _reset_view() -> void:
	_waiting.visible = true
	_grid.visible = false
	_typed_box.visible = false
	_prompt.text = ""
	_reading.text = ""
	_meaning.text = ""
	_solution.text = ""
	for b: Button in _buttons:
		b.remove_theme_stylebox_override(&"disabled")
		b.remove_theme_stylebox_override(&"normal")
		b.remove_theme_color_override(&"font_disabled_color")
		b.remove_theme_constant_override(&"outline_size")
		b.disabled = false


func _paint(b: Button, box: StyleBoxFlat, text: Color = UiTheme.WASHI) -> void:
	b.add_theme_stylebox_override(&"disabled", box)
	b.add_theme_stylebox_override(&"normal", box)
	b.add_theme_color_override(&"font_disabled_color", text)
	b.add_theme_constant_override(&"outline_size", 0 if text.a < 1.0 else 4)


func _slide(show: bool) -> void:
	if show == _shown:
		return
	_shown = show
	if _tween != null:
		_tween.kill()
	var h: float = get_viewport_rect().size.y * HEIGHT_FRACTION
	_sheet.visible = true
	_tween = create_tween().set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
	if show:
		_sheet.position.y = get_viewport_rect().size.y
		_tween.tween_property(_sheet, ^"position:y", get_viewport_rect().size.y - h, SLIDE_SECONDS)
	else:
		_field.release_focus()
		_tween.tween_property(_sheet, ^"position:y", get_viewport_rect().size.y, SLIDE_SECONDS)
		_tween.tween_callback(func() -> void: _sheet.visible = false)


static func _flat(color: Color) -> StyleBoxFlat:
	var box := StyleBoxFlat.new()
	box.bg_color = color
	box.set_corner_radius_all(18)
	box.set_border_width_all(5)
	box.border_color = UiTheme.INK
	box.set_content_margin_all(12)
	return box
