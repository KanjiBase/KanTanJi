class_name ActionMenu extends Control
## What a tap on a pad or tower offers: a radial menu of the towers you own (with their cost) on
## an empty pad or ruins, or the upgrade card of a tower (tier 2, then the two branches) with
## its ability when charged. Picking emits `picked(action, context, label)`; the battle asks it.

signal picked(action: StringName, context: Dictionary, label: String)

const RADIUS: float = 150.0
const BUTTON := Vector2(190, 150)

var _root: Control
var _open_for: String = ""
## The open menu's buttons by what they do ("build:archer", "upgrade", "upgrade:a", "cast").
var _by_key: Dictionary = {}


func _ready() -> void:
	UiTheme.fill_screen(self)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root = Control.new()
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)


func is_open() -> bool:
	return _open_for != ""


func open_for() -> String:
	return _open_for


func close() -> void:
	_open_for = ""
	_by_key.clear()
	for c: Node in _root.get_children():
		c.queue_free()


## The towers the loadout has, around the pad. A tower you cannot afford is shown, but disabled.
func open_build(run: Run, loadout: Loadout, pad_id: String, at: Vector2, no_question: bool = false) -> void:
	close()
	_open_for = "pad:" + pad_id
	var ids: PackedStringArray = PackedStringArray()
	for id: String in Content.TOWER_IDS:
		if loadout.has_tower(id):
			ids.append(id)
	var centre: Vector2 = _clamp_centre(at + Vector2(0, -60))
	var ring := _ring(centre)
	_root.add_child(ring)
	for i: int in ids.size():
		var id: String = ids[i]
		var angle: float = -PI / 2.0 + TAU * i / maxf(1.0, ids.size())
		if ids.size() == 2:
			angle = PI + PI * i
		var cost: int = run.build_cost(pad_id, id, no_question)
		var reason: String = run.can("build", pad_id + ":" + id, no_question)
		var b := _tower_button(StringName("tower.%s.t1" % id), tr("tower." + id), cost, reason)
		b.position = centre + Vector2(cos(angle), sin(angle)) * RADIUS - BUTTON / 2.0
		var label: String = tr("act.build") % tr("tower." + id)
		b.pressed.connect(func() -> void: picked.emit(&"build", {"pad_id": pad_id, "tower_id": id}, label))
		_by_key["build:" + id] = b
		_root.add_child(b)


## Tier 1: one card for tier 2. Tier 2: a card per branch (a second branch not bought is locked).
## A charged tower also offers its ability.
func open_tower(run: Run, loadout: Loadout, t: Tower, at: Vector2, cooldown_left: float, no_question: bool = false) -> void:
	close()
	_open_for = "tower:%d" % t.uid
	var cards: Array[Control] = []
	if t.tier == 1:
		var cost: int = run.upgrade_cost(t.uid, "", no_question)
		var b := _tower_button(StringName("tower.%s.t2" % t.tower_id), tr("menu.tier2"), cost, run.can("upgrade", str(t.uid), no_question))
		var label: String = tr("act.upgrade") % tr("tower." + t.tower_id)
		b.pressed.connect(func() -> void: picked.emit(&"upgrade", {"tower_uid": t.uid}, label))
		_by_key["upgrade"] = b
		cards.append(b)
	elif t.tier == 2:
		for branch: String in ["a", "b"]:
			var spec: Dictionary = Rules.current.tower(t.tower_id)["branches"][branch]
			var name: String = tr("branch." + str(spec["id"]))
			var reason: String = run.can("upgrade", "%d:%s" % [t.uid, branch], no_question)
			if not loadout.has_branch(t.tower_id, branch):
				reason = "not_owned"
			var b := _tower_button(StringName("tower.%s.t3%s" % [t.tower_id, branch]), name, run.upgrade_cost(t.uid, branch, no_question), reason)
			var label: String = tr("act.branch") % name
			b.pressed.connect(func() -> void: picked.emit(&"upgrade", {"tower_uid": t.uid, "branch": branch}, label))
			_by_key["upgrade:" + branch] = b
			cards.append(b)
	if t.charge >= 1.0:
		var ability: String = str(Rules.current.tower(t.tower_id)["ability"]["id"])
		var cast := UiTheme.button(tr("ability." + ability), 30)
		cast.custom_minimum_size = Vector2(BUTTON.x, 80)
		cast.size = Vector2(BUTTON.x + 40, 80)
		var label: String = tr("act.cast") % tr("ability." + ability)
		cast.pressed.connect(func() -> void: picked.emit(&"cast", {"tower_uid": t.uid}, label))
		cast.disabled = run.can("cast", str(t.uid)) != ""
		_by_key["cast"] = cast
		cards.append(cast)
	if cards.is_empty():
		var full := UiTheme.label(tr("menu.max_tier"), 30, UiTheme.WASHI, 8)
		cards.append(full)
	var width: float = 0.0
	for c: Control in cards:
		width += maxf(c.size.x, BUTTON.x) + 16.0
	var centre: Vector2 = _clamp_centre(at + Vector2(0, -230))
	var x: float = centre.x - width / 2.0
	for c: Control in cards:
		c.position = Vector2(x, centre.y - BUTTON.y / 2.0)
		x += maxf(c.size.x, BUTTON.x) + 16.0
		_root.add_child(c)
	if cooldown_left > 0.0:
		var wait := UiTheme.label(tr("menu.cooldown") % ceili(cooldown_left), 28, UiTheme.WASHI, 8)
		wait.position = Vector2(centre.x - 150, centre.y + BUTTON.y / 2.0 + 6)
		wait.size = Vector2(300, 40)
		wait.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		_root.add_child(wait)


## Presses one of the open menu's buttons, as a tap on it would; false when it is not there or disabled.
func press(key: String) -> bool:
	var b: Button = _by_key.get(key)
	if b == null or b.disabled:
		return false
	b.pressed.emit()
	return true


func _tower_button(art: StringName, title: String, cost: int, reason: String) -> Button:
	var b := UiTheme.button("", 24)
	b.custom_minimum_size = BUTTON
	b.size = BUTTON
	b.disabled = reason != ""
	var pic := TextureRect.new()
	pic.texture = Assets.texture(art)
	pic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	pic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	pic.position = Vector2(10, 4)
	pic.size = Vector2(BUTTON.x - 20, 86)
	pic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(pic)
	var name := UiTheme.label(title, 22, UiTheme.WASHI, 5)
	name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	name.size = Vector2(BUTTON.x, 28)
	name.position = Vector2(0, 86)
	name.clip_text = true
	name.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(name)
	var price := UiTheme.label("霊 %d" % cost, 24, UiTheme.GOLD if reason != "no_spirit" else UiTheme.SAKURA, 5)
	if reason == "not_owned":
		price.text = tr("menu.locked")
	price.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	price.size = Vector2(BUTTON.x, 30)
	price.position = Vector2(0, 112)
	price.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(price)
	return b


func _ring(centre: Vector2) -> Control:
	var ring := Panel.new()
	var box := StyleBoxFlat.new()
	box.bg_color = Color(UiTheme.INDIGO, 0.45)
	box.set_corner_radius_all(int(RADIUS + 110))
	box.set_border_width_all(4)
	box.border_color = Color(UiTheme.WASHI, 0.6)
	ring.add_theme_stylebox_override(&"panel", box)
	var r: float = RADIUS + 110.0
	ring.position = centre - Vector2(r, r)
	ring.size = Vector2(r, r) * 2.0
	ring.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return ring


static func _clamp_centre(c: Vector2) -> Vector2:
	return Vector2(clampf(c.x, 280.0, 1920.0 - 280.0), clampf(c.y, 270.0, 1080.0 - 200.0))
