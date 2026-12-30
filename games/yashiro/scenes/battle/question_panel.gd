class_name QuestionPanel extends Control
## The bottom sheet (40 % of the screen) that slides up over the running battle with one
## question: the prompt big in the brush font, four answers with A–D badges (keys 1–4 or A–D), or
## a typed answer with live romaji → kana. QuestionFlow holds the state; this draws it and talks
## to the Session. It lays itself out from the viewport, so any width and 4:3 fit.

signal answered(req: Dictionary, right: bool, from: Vector2, text: String, solution: Dictionary)
signal closed(req: Dictionary)
signal failed(req: Dictionary, error: Dictionary)

const HEIGHT_FRACTION: float = 0.4
const SLIDE_SECONDS: float = 0.18
const BADGES: Array[StringName] = [&"ui.question.badge.a", &"ui.question.badge.b", &"ui.question.badge.c", &"ui.question.badge.d"]
const MARGIN: float = 40.0
const GAP: float = 22.0
## The left column (action, caption, prompt) takes this share of the sheet's width.
const PROMPT_SHARE: float = 0.36
const MAX_BUTTON_HEIGHT: float = 150.0
const BADGE_SIZE: float = 72.0

var flow := QuestionFlow.new()
## The Session autoload, or a stand-in in tests.
var session: Node

var _sheet: Control
var _left: Control
var _caption: Label
var _action: Label
var _reading: Label
var _prompt: Label
var _meaning: Label
var _grid: Control
var _buttons: Array[Button] = []
var _badges: Array[TextureRect] = []
var _typed_box: Control
var _field: LineEdit
var _kana: Label
var _submit: Button
var _solution: Label
var _waiting: Label
var _close: Button
var _tween: Tween
var _shown: bool = false
var _box_normal: StyleBoxTexture
var _box_pressed: StyleBoxTexture
var _box_right: StyleBoxTexture
var _box_wrong: StyleBoxTexture
var _ticket: int = 0
var _answer_font: int = 40


func _ready() -> void:
	if session == null:
		session = get_node_or_null(^"/root/Session")
	theme = UiTheme.shared()
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_box_normal = _answer_box(&"ui.question.answer")
	_box_pressed = _answer_box(&"ui.question.answer.pressed")
	_box_right = _answer_box(&"ui.question.answer.right")
	_box_wrong = _answer_box(&"ui.question.answer.wrong")
	_build()
	_sheet.visible = false
	get_viewport().size_changed.connect(_on_viewport_resized)
	layout(get_viewport_rect().size)


func _on_viewport_resized() -> void:
	layout(get_viewport_rect().size)


## Places everything for a viewport of that size: the sheet spans the width and 40 % of the height.
func layout(screen: Vector2) -> void:
	position = Vector2.ZERO
	size = screen
	var h: float = roundf(screen.y * HEIGHT_FRACTION)
	_sheet.size = Vector2(screen.x, h)
	if _tween == null or not _tween.is_running():
		_sheet.position = Vector2(0.0, screen.y - h if _shown else screen.y)
	var inner := Rect2(MARGIN, MARGIN * 0.7, screen.x - MARGIN * 2.0, h - MARGIN * 1.7)
	var solution_h: float = 52.0
	var left_w: float = roundf(inner.size.x * PROMPT_SHARE)
	_left.position = inner.position
	_left.size = Vector2(left_w, inner.size.y)
	_action.size = Vector2(left_w, 34)
	_caption.position = Vector2(0, 34)
	_caption.size = Vector2(left_w, 44)
	var prompt_top: float = 84.0
	var prompt_h: float = maxf(80.0, inner.size.y - prompt_top)
	_reading.position = Vector2(0, prompt_top - 4.0)
	_reading.size = Vector2(left_w, 46)
	_prompt.position = Vector2(0, prompt_top + 30.0)
	_prompt.size = Vector2(left_w, prompt_h - 30.0)
	_meaning.position = Vector2(0, prompt_top)
	_meaning.size = Vector2(left_w, prompt_h)

	var right := Rect2(inner.position.x + left_w + GAP * 2.0, inner.position.y,
		inner.size.x - left_w - GAP * 2.0, inner.size.y - solution_h)
	_grid.position = right.position
	_grid.size = right.size
	var bw: float = floorf((right.size.x - GAP) / 2.0)
	var bh: float = minf(MAX_BUTTON_HEIGHT, floorf((right.size.y - GAP) / 2.0))
	var top: float = maxf(0.0, (right.size.y - (bh * 2.0 + GAP)) / 2.0)
	_answer_font = int(clampf(bh * 0.3, 26.0, 44.0))
	for i: int in _buttons.size():
		var b: Button = _buttons[i]
		b.position = Vector2((i % 2) * (bw + GAP), top + (i / 2) * (bh + GAP))
		b.size = Vector2(bw, bh)
		var badge: TextureRect = _badges[i]
		var bs: float = minf(BADGE_SIZE, bh - 20.0)
		badge.size = Vector2(bs, bs)
		badge.position = Vector2(16.0, (bh - bs) / 2.0)
	_typed_box.position = right.position
	_typed_box.size = right.size
	_kana.size = Vector2(right.size.x, 96)
	var row_y: float = minf(right.size.y - 96.0, 120.0)
	var submit_w: float = 240.0
	_field.position = Vector2(0, row_y)
	_field.size = Vector2(right.size.x - submit_w - GAP, 96)
	_submit.position = Vector2(right.size.x - submit_w, row_y)
	_submit.size = Vector2(submit_w, 96)
	_solution.position = Vector2(inner.position.x, inner.end.y - solution_h + 6.0)
	_solution.size = Vector2(inner.size.x, solution_h)
	_waiting.position = right.position + right.size / 2.0 - Vector2(60, 80)
	_close.position = Vector2(screen.x - 96.0, -36.0)
	_close.size = Vector2(76, 76)


func _build() -> void:
	_sheet = Control.new()
	_sheet.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_sheet)
	var bg := NinePatchRect.new()
	bg.texture = Assets.texture(&"ui.question.panel")
	var m: Array = Assets.patch(&"ui.question.panel")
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

	_left = Control.new()
	_left.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_sheet.add_child(_left)
	_action = UiTheme.label("", 26, UiTheme.VERMILION)
	_left.add_child(_action)
	_caption = UiTheme.label("", 32, UiTheme.INK)
	_left.add_child(_caption)
	_reading = UiTheme.label("", 34, UiTheme.INDIGO)
	_reading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_left.add_child(_reading)
	_prompt = UiTheme.brush_label("", 132, UiTheme.INK)
	_prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_prompt.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_left.add_child(_prompt)
	_meaning = UiTheme.label("", 54, UiTheme.INK)
	_meaning.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_meaning.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_meaning.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_left.add_child(_meaning)
	_waiting = UiTheme.brush_label("…", 120, UiTheme.INDIGO)
	_sheet.add_child(_waiting)

	_grid = Control.new()
	_grid.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_sheet.add_child(_grid)
	for i: int in 4:
		var b := UiTheme.button("", 40)
		b.clip_text = true
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		for state: StringName in [&"normal", &"hover", &"focus", &"disabled"]:
			b.add_theme_stylebox_override(state, _box_normal)
		b.add_theme_stylebox_override(&"pressed", _box_pressed)
		b.add_theme_stylebox_override(&"hover_pressed", _box_pressed)
		for c: StringName in [&"font_color", &"font_hover_color", &"font_focus_color", &"font_pressed_color", &"font_hover_pressed_color", &"font_disabled_color"]:
			b.add_theme_color_override(c, UiTheme.INK)
		b.add_theme_constant_override(&"outline_size", 0)
		b.pressed.connect(_on_option.bind(i))
		var badge := TextureRect.new()
		badge.texture = Assets.texture(BADGES[i])
		badge.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		badge.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
		b.add_child(badge)
		_grid.add_child(b)
		_buttons.append(b)
		_badges.append(badge)

	_typed_box = Control.new()
	_typed_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_sheet.add_child(_typed_box)
	_kana = UiTheme.label("", 64, UiTheme.INK)
	_kana.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_typed_box.add_child(_kana)
	_field = LineEdit.new()
	_field.add_theme_font_size_override(&"font_size", 48)
	_field.placeholder_text = tr("q.type_romaji")
	_field.text_changed.connect(_on_typing)
	_field.text_submitted.connect(func(_t: String) -> void: _on_submit())
	_typed_box.add_child(_field)
	_submit = UiTheme.button(tr("q.submit"), 40)
	_submit.pressed.connect(_on_submit)
	_typed_box.add_child(_submit)
	_solution = UiTheme.label("", 40, UiTheme.VERMILION)
	_solution.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_sheet.add_child(_solution)

	_close = UiTheme.button("×", 40)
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
	_paint(_buttons[index], _box_pressed)
	_grade(await session.answer(str(flow.question["question_id"]), option_id), _buttons[index])


## Types into the answer field as the keyboard would (live romaji → kana included).
func type_text(text: String) -> void:
	_field.text += text
	_on_typing(_field.text)


func submit_typed() -> void:
	_on_submit()


func option_buttons() -> Array[Button]:
	return _buttons


## The sheet's rectangle on the screen once it is fully up.
func sheet_rect() -> Rect2:
	return Rect2(Vector2(0.0, size.y - _sheet.size.y), _sheet.size)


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
		var room: float = _left.size.x / maxf(1.0, surface.length())
		_prompt.add_theme_font_size_override(&"font_size", int(clampf(room * 0.85, 72.0, 132.0)))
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
				b.add_theme_font_size_override(&"font_size", int(_answer_font * (0.75 if long else 1.0)))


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
			_shake(_buttons[i])
		else:
			_buttons[i].modulate = Color(1, 1, 1, 0.45)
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
		_paint(b, _box_normal)
		b.modulate = Color.WHITE
		b.disabled = false


func _paint(b: Button, box: StyleBoxTexture) -> void:
	b.add_theme_stylebox_override(&"disabled", box)
	b.add_theme_stylebox_override(&"normal", box)


## A wrong pick shudders, so the miss is felt before the right answer is read.
func _shake(b: Button) -> void:
	var x: float = b.position.x
	var tw := b.create_tween()
	for k: int in 4:
		tw.tween_property(b, ^"position:x", x + (12.0 if k % 2 == 0 else -12.0), 0.04)
	tw.tween_property(b, ^"position:x", x, 0.04)


func _slide(show: bool) -> void:
	if show == _shown:
		return
	_shown = show
	if _tween != null:
		_tween.kill()
	var screen: Vector2 = size
	var h: float = _sheet.size.y
	_sheet.visible = true
	_tween = create_tween().set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
	if show:
		_sheet.position.y = screen.y
		_tween.tween_property(_sheet, ^"position:y", screen.y - h, SLIDE_SECONDS)
	else:
		_field.release_focus()
		_tween.tween_property(_sheet, ^"position:y", screen.y, SLIDE_SECONDS)
		_tween.tween_callback(func() -> void: _sheet.visible = false)


func _answer_box(id: StringName) -> StyleBoxTexture:
	var box := StyleBoxTexture.new()
	box.texture = Assets.texture(id)
	var m: Array = Assets.patch(id)
	if m.size() == 4:
		box.texture_margin_left = m[0]
		box.texture_margin_top = m[1]
		box.texture_margin_right = m[2]
		box.texture_margin_bottom = m[3]
	# The text starts after the A–D badge; the right margin leaves room for the tick or cross.
	box.content_margin_left = BADGE_SIZE + 34.0
	box.content_margin_right = 48.0
	box.content_margin_top = 8.0
	box.content_margin_bottom = 12.0
	return box
