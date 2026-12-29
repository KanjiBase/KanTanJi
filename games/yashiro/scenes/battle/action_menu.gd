class_name ActionMenu extends Control
## What a tap on a pad or tower offers: on an empty pad or ruins, the radial build menu (every
## tower in a slot with its name, role and cost, a lock on those not bought); on a tower, its
## upgrade card (tier 2, then a card per branch with the branch's art and role), a repair card
## when it is damaged, and its ability when charged. Building, upgrading and repairing happen in
## Prepare only, so in a wave a tower offers its ability alone. Prices rise with each tower of a
## type, marked with ▲. Every slot and card has an i button (`info(kind, id)`); picking emits
## `picked(action, context, label)` and the battle asks it. When no word has a question to spare
## the prices shown are the doubled ones, with a note saying so.

signal picked(action: StringName, context: Dictionary, label: String)
signal info(kind: StringName, id: String)

const RADIUS: float = 150.0
const SLOT := Vector2(112, 112)
const CARD := Vector2(224, 308)
const CARD_GAP: float = 18.0
const EDGE: float = 24.0
const INFO_BUTTON := Vector2(40, 40)

var _root: Control
var _open_for: String = ""
var _selected: int = 0
## The open menu's buttons by what they do ("build:archer", "upgrade", "upgrade:a", "cast").
var _by_key: Dictionary = {}


func _ready() -> void:
	theme = UiTheme.shared()
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root = Control.new()
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)


func is_open() -> bool:
	return _open_for != ""


func open_for() -> String:
	return _open_for


## The uid of the tower whose card is open (its range is drawn), 0 when none.
func selected_tower() -> int:
	return _selected


func close() -> void:
	_open_for = ""
	_selected = 0
	_by_key.clear()
	for c: Node in _root.get_children():
		c.queue_free()


## Every tower around the pad: those not bought locked, those you cannot afford disabled.
func open_build(run: Run, loadout: Loadout, pad_id: String, at: Vector2, no_question: bool = false) -> void:
	close()
	_open_for = "pad:" + pad_id
	var centre: Vector2 = _clamp(at + Vector2(0, -60), Vector2(RADIUS + SLOT.x, RADIUS + SLOT.y))
	_root.add_child(_centred(&"ui.radial.ring", centre))
	var ids: PackedStringArray = Content.TOWER_IDS
	for i: int in ids.size():
		var id: String = ids[i]
		var angle: float = -PI / 2.0 + TAU * i / maxf(1.0, ids.size())
		var at_slot: Vector2 = centre + Vector2(cos(angle), sin(angle)) * RADIUS
		var reason: String = run.can("build", pad_id + ":" + id, no_question)
		var owned: bool = loadout.has_tower(id)
		var cost: int = run.build_cost(id, no_question, pad_id)
		var b := _slot(id, owned, cost, reason, risen(run, pad_id, id, cost, no_question))
		b.position = at_slot - SLOT / 2.0
		var label: String = tr("act.build") % tr("tower." + id)
		b.pressed.connect(func() -> void: picked.emit(&"build", {"pad_id": pad_id, "tower_id": id}, label))
		_by_key["build:" + id] = b
		_root.add_child(b)
		var name := UiTheme.label(tr("tower." + id), 20, UiTheme.WASHI, 6)
		name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		name.size = Vector2(170, 26)
		name.position = at_slot + Vector2(-85, SLOT.y * 0.5 + 34.0)
		name.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(name)
		_root.add_child(_info_button(&"tower", id, at_slot + Vector2(SLOT.x * 0.5 - 6.0, -SLOT.y * 0.5 - 6.0)))
	var cancel := TextureButton.new()
	cancel.texture_normal = Assets.texture(&"ui.radial.cancel")
	cancel.size = Vector2(72, 72)
	cancel.position = centre - cancel.size / 2.0
	cancel.pressed.connect(close)
	_root.add_child(cancel)
	_note(tr("menu.hold_for_info"), centre + Vector2(0, RADIUS + SLOT.y * 0.5 + 76.0))
	if no_question:
		_note(tr("menu.no_question"), centre + Vector2(0, RADIUS + SLOT.y * 0.5 + 116.0))


## Whether this build costs more than the tower's first one: a ▲ marks the rise.
static func risen(run: Run, pad_id: String, tower_id: String, cost: int, no_question: bool) -> bool:
	var base: float = float(Rules.current.tower(tower_id).get("cost", 0))
	var existing: Tower = run.tower_on(pad_id)
	if existing != null and existing.ruined:
		base *= Rules.current.num("rebuild_cost_factor")
	if no_question:
		base *= Rules.current.num("no_question_cost_mult")
	return float(cost) > ceilf(base)


## In Prepare: tier 1 offers one card for tier 2, tier 2 a card per branch (a second branch not
## bought is locked), and a damaged tower a repair card. A charged tower also offers its ability,
## the one thing a tower offers during a wave.
func open_tower(run: Run, loadout: Loadout, t: Tower, at: Vector2, cooldown_left: float, no_question: bool = false) -> void:
	close()
	_open_for = "tower:%d" % t.uid
	_selected = t.uid
	var cards: Array[Control] = []
	var preparing: bool = run.phase == &"prepare"
	if preparing and t.tier == 1:
		var b := _card(StringName("ui.card.%s.t2" % t.tower_id), tr("menu.tier2"), run.upgrade_cost(t.uid, "", no_question),
			run.can("upgrade", str(t.uid), no_question), tr("role.tier2"))
		var label: String = tr("act.upgrade") % tr("tower." + t.tower_id)
		b.pressed.connect(func() -> void: picked.emit(&"upgrade", {"tower_uid": t.uid}, label))
		b.add_child(_info_button(&"tower", t.tower_id, Vector2(CARD.x - 24.0, 24.0)))
		_by_key["upgrade"] = b
		cards.append(b)
	elif preparing and t.tier == 2:
		for branch: String in ["a", "b"]:
			var spec: Dictionary = Rules.current.tower(t.tower_id)["branches"][branch]
			var branch_id: String = str(spec["id"])
			var name: String = tr("branch." + branch_id)
			var reason: String = run.can("upgrade", "%d:%s" % [t.uid, branch], no_question)
			if not loadout.has_branch(t.tower_id, branch):
				reason = "not_owned"
			var b := _card(StringName("ui.card.%s.t3%s" % [t.tower_id, branch]), name, run.upgrade_cost(t.uid, branch, no_question),
				reason, tr("role.branch." + branch_id))
			var label: String = tr("act.branch") % name
			b.pressed.connect(func() -> void: picked.emit(&"upgrade", {"tower_uid": t.uid, "branch": branch}, label))
			b.add_child(_info_button(&"branch", branch_id, Vector2(CARD.x - 24.0, 24.0)))
			_by_key["upgrade:" + branch] = b
			cards.append(b)
	if preparing and t.hp < t.max_hp:
		var cost: int = run.repair_cost(t.uid, no_question)
		var fix := UiTheme.button(tr("menu.repair") % cost, 28)
		fix.size = Vector2(CARD.x, 96)
		var reason: String = run.can("repair", str(t.uid), no_question)
		fix.disabled = reason != ""
		var label: String = tr("act.repair") % tr("tower." + t.tower_id)
		fix.pressed.connect(func() -> void: picked.emit(&"repair", {"tower_uid": t.uid}, label))
		_by_key["repair"] = fix
		cards.append(fix)
	if t.charge >= 1.0:
		var ability: String = str(Rules.current.tower(t.tower_id)["ability"]["id"])
		var cast := UiTheme.button(tr("ability." + ability), 30)
		cast.size = Vector2(CARD.x, 96)
		var label: String = tr("act.cast") % tr("ability." + ability)
		cast.pressed.connect(func() -> void: picked.emit(&"cast", {"tower_uid": t.uid}, label))
		cast.disabled = run.can("cast", str(t.uid)) != ""
		_by_key["cast"] = cast
		cards.append(cast)
	if cards.is_empty():
		var full := UiTheme.label(tr("menu.max_tier") if preparing else tr("menu.between_waves"), 30, UiTheme.WASHI, 8)
		full.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		full.size = Vector2(CARD.x + 80, 48)
		cards.append(full)
	var width: float = -CARD_GAP
	for c: Control in cards:
		width += c.size.x + CARD_GAP
	var centre: Vector2 = _clamp(Vector2(at.x, cards_centre_y(at.y)), Vector2(width / 2.0, CARD.y / 2.0 + 30.0))
	var x: float = centre.x - width / 2.0
	for c: Control in cards:
		c.position = Vector2(x, centre.y - c.size.y / 2.0)
		x += c.size.x + CARD_GAP
		_root.add_child(c)
	var below: float = centre.y + CARD.y / 2.0 + 30.0
	if cooldown_left > 0.0:
		_note(tr("menu.cooldown") % ceili(cooldown_left), Vector2(centre.x, below))
		below += 44.0
	if no_question and t.tier < 3:
		_note(tr("menu.no_question"), Vector2(centre.x, below))


## Presses one of the open menu's buttons, as a tap on it would; false when it is not there or disabled.
func press(key: String) -> bool:
	var b: BaseButton = _by_key.get(key)
	if b == null or b.disabled:
		return false
	b.pressed.emit()
	return true


## The small i in a corner of a slot or card: its info card.
func _info_button(kind: StringName, id: String, centre: Vector2) -> Button:
	var b := UiTheme.button("i", 22)
	UiTheme.secondary_button(b)
	b.size = INFO_BUTTON
	b.position = centre - INFO_BUTTON / 2.0
	b.pressed.connect(func() -> void: info.emit(kind, id))
	_by_key["info:%s:%s" % [kind, id]] = b
	return b


## A tower's slot of the radial menu: its icon, a lock when not bought, its price under it (▲ when
## it has risen with the towers of its type already built).
func _slot(id: String, owned: bool, cost: int, reason: String, cost_risen: bool = false) -> TextureButton:
	var b := TextureButton.new()
	b.texture_normal = Assets.texture(&"ui.radial.slot" if owned else &"ui.radial.slot.locked")
	b.size = SLOT
	b.disabled = reason != ""
	b.add_child(_fit(Assets.texture(StringName("ui.radial.icon." + id)), Rect2(8, 8, SLOT.x - 16, SLOT.y - 16)))
	if not owned:
		b.add_child(_fit(Assets.texture(&"ui.radial.lock"), Rect2(Vector2.ZERO, SLOT)))
	elif reason != "":
		b.modulate = Color(0.7, 0.7, 0.72)
	var pill := _fit(Assets.texture(&"ui.radial.cost"), Rect2(SLOT.x / 2.0 - 48.0, SLOT.y - 12.0, 96, 44))
	b.add_child(pill)
	var price := UiTheme.label((str(cost) + ("▲" if cost_risen else "")) if owned else tr("menu.locked"), 24 if owned else 16,
		UiTheme.WASHI if reason != "no_spirit" else UiTheme.SAKURA, 4)
	price.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	price.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	# The pill's left third holds its spirit mark; the number sits on the right two thirds.
	price.position = Vector2(32, 0) if owned else Vector2(2, 0)
	price.size = Vector2(62, 44) if owned else Vector2(92, 44)
	pill.add_child(price)
	return b


## An upgrade card: the tier's art in the window, the name, its role and the price in the plain
## lower third.
func _card(art: StringName, title: String, cost: int, reason: String, role: String = "") -> TextureButton:
	var b := TextureButton.new()
	b.texture_normal = Assets.texture(art)
	b.ignore_texture_size = true
	b.stretch_mode = TextureButton.STRETCH_SCALE
	b.size = CARD
	b.disabled = reason != ""
	if reason != "":
		b.modulate = Color(0.72, 0.72, 0.74)
	var selected := _fit(Assets.texture(&"ui.card.selected"), Rect2(Vector2.ZERO, CARD))
	selected.visible = false
	b.add_child(selected)
	b.mouse_entered.connect(func() -> void: selected.visible = not b.disabled)
	b.mouse_exited.connect(func() -> void: selected.visible = false)
	var name := UiTheme.label(title, 24, UiTheme.INK)
	name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	name.size = Vector2(CARD.x - 20, 32)
	name.position = Vector2(10, CARD.y * 0.69)
	name.clip_text = true
	b.add_child(name)
	if role != "":
		var line := UiTheme.label(role, 16, Color(UiTheme.INK, 0.8))
		line.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		line.size = Vector2(CARD.x - 20, 22)
		line.position = Vector2(10, CARD.y * 0.69 + 31.0)
		line.clip_text = true
		b.add_child(line)
	var price := UiTheme.label("霊 %d" % cost, 24, UiTheme.VERMILION if reason != "no_spirit" else UiTheme.INK)
	if reason == "not_owned":
		price.text = tr("menu.locked")
	price.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	price.size = Vector2(CARD.x - 20, 32)
	price.position = Vector2(10, CARD.y * 0.69 + 54.0)
	b.add_child(price)
	return b


func _note(text: String, centre: Vector2) -> void:
	var l := UiTheme.label(text, 28, UiTheme.WASHI, 8)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.size = Vector2(620, 40)
	l.position = centre - Vector2(310, 20)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(l)


static func _fit(texture: Texture2D, r: Rect2) -> TextureRect:
	var t := TextureRect.new()
	t.texture = texture
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.position = r.position
	t.size = r.size
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return t


static func _centred(id: StringName, centre: Vector2) -> TextureRect:
	var texture: Texture2D = Assets.texture(id)
	return _fit(texture, Rect2(centre - texture.get_size() / 2.0, texture.get_size()))


## Keeps a menu of that half-size fully on the screen.
## Where a tower's cards are centred: above the tower, or below it when above would reach under
## the HUD's top strip (where the spirit and wave counters are).
static func cards_centre_y(tower_y: float) -> float:
	var above: float = tower_y - CARD.y * 0.5 - 120.0
	if above - CARD.y * 0.5 >= Battle.HUD_STRIP + EDGE:
		return above
	return tower_y + CARD.y * 0.5 + 60.0


func _clamp(c: Vector2, half: Vector2) -> Vector2:
	var screen: Vector2 = get_viewport_rect().size
	return Vector2(clampf(c.x, half.x + EDGE, maxf(half.x + EDGE, screen.x - half.x - EDGE)),
		clampf(c.y, half.y + EDGE, maxf(half.y + EDGE, screen.y - half.y - EDGE)))
