class_name InfoCard extends Control
## What a tower, branch, ability, yokai, charm, talent or shop item does (DESIGN.md "Telling the
## player what things do"): its art, name, one-line role, the numbers read from content, its damage
## type or what it resists, and the task it asks. Opened over any screen; tap outside or Close.
##
## `facts()` decides what the card says without drawing, so tests read it headless.

signal closed
signal action_pressed

const SCENE_PATH: String = "res://scenes/common/info_card.tscn"
const KINDS: Array[StringName] = [&"tower", &"branch", &"ability", &"yokai", &"charm", &"talent", &"item"]
## Yokai the first play test adds (ARCHITECTURE.md "Additions after the first play test"): carded
## before their content lands, so the card is ready when they appear.
const NEW_KINDS: PackedStringArray = ["yurei", "rokurokubi", "karakasa", "nurikabe", "jorogumo", "kumo"]
const BOSSES: PackedStringArray = ["oni", "tsuchigumo", "jorogumo"]
const DAMAGE_TYPES: PackedStringArray = ["physical", "spirit", "area"]
## Branch stats worth a line, in this order (overlaid on tier 2, ARCHITECTURE.md "Content").
const BRANCH_STATS: PackedStringArray = [
	"splash", "stun", "pierce_cracked", "boss_mult", "targets", "cracked_mult", "chain", "slow",
	"stun_every", "ignore_shield", "reveal", "spirit_mult", "aura_damage", "aura_charge", "heal_per_wave",
]
const PERCENT_KEYS: PackedStringArray = ["damage", "slow", "charge", "aura_damage", "aura_charge", "yokai_speed", "spirit", "cost_growth"]
## Shares that read as an amount, not a bonus ("slows by 30 %").
const UNSIGNED_KEYS: PackedStringArray = ["slow", "yokai_speed"]
const SECOND_KEYS: PackedStringArray = ["seconds", "seal_seconds", "combo_window", "cooldown", "stun", "stun_every", "prepare_seconds"]
const TIMES_KEYS: PackedStringArray = ["spirit_damage", "boss_mult", "cracked_mult", "spirit_mult"]
const TALENT_ART: Dictionary = {
	"deep_well": &"ui.icon.spirit", "sacred_ground": &"ui.icon.life", "quick_mind": &"ui.icon.combo",
	"kanji_resonance": &"fx.shatter", "long_dawn": &"ui.star.on", "shrine_keeper": &"shrine.base",
}
const MAX_SIZE := Vector2(1320, 880)
const ART_W: float = 380.0
const MARGIN: float = 32.0

var kind: StringName = &"tower"
var id: String = ""
## When set, the card shows this button (e.g. Buy); a confirm text makes the first tap ask first.
var action_text: String = ""
var confirm_text: String = ""

var _panel: NinePatchRect
var _dim: ColorRect
var _body: HBoxContainer
var _action: Button
var _close: Button
var _confirming: bool = false
## Wrapping labels get their width from the layout: a wrapping label with none would ask for one
## word a line and grow the card off the screen.
var _wrapping: Array[Label] = []
var _body_size: Vector2 = Vector2.ZERO


## Opens the card for `kind`/`id` over `parent` (any Control or CanvasLayer).
static func open(parent: Node, card_kind: StringName, card_id: String) -> void:
	open_with_action(parent, card_kind, card_id)


## The same with an action button; connect to `action_pressed` (sent after the confirm tap).
static func open_with_action(parent: Node, card_kind: StringName, card_id: String, text: String = "", confirm: String = "") -> InfoCard:
	var card: InfoCard = (load(SCENE_PATH) as PackedScene).instantiate()
	card.kind = card_kind
	card.id = card_id
	card.action_text = text
	card.confirm_text = confirm
	parent.add_child(card)
	return card


## Which card a shop catalogue item opens: [kind, id].
static func catalogue_card(item_id: String, rules: Rules = null) -> Array:
	var r: Rules = rules if rules != null else Rules.current
	var parts: PackedStringArray = item_id.split(".")
	match parts[0]:
		"tower":
			return [&"tower", parts[1]]
		"branch":
			return [&"branch", str(r.towers[parts[1]]["branches"][parts[2]]["id"])]
		"talent":
			return [&"talent", parts[1]]
		"charm":
			return [&"charm", item_id]
	return [&"item", item_id]


## Every card the game can open, as [kind, id]: content's ids, the new yokai and `catalogue_ids`.
static func all_cards(catalogue_ids: PackedStringArray, rules: Rules = null) -> Array:
	var r: Rules = rules if rules != null else Rules.current
	var out: Array = []
	for tower_id: String in r.towers:
		var spec: Dictionary = r.towers[tower_id]
		out.append([&"tower", tower_id])
		out.append([&"ability", str(spec["ability"]["id"])])
		for b: String in spec["branches"]:
			out.append([&"branch", str(spec["branches"][b]["id"])])
	for k: String in r.yokai:
		out.append([&"yokai", k])
	for k: String in NEW_KINDS:
		if not r.yokai.has(k):
			out.append([&"yokai", k])
	for c: String in r.charms:
		out.append([&"charm", c])
	for t: String in r.talents:
		out.append([&"talent", t])
	for item_id: String in catalogue_ids:
		var card: Array = catalogue_card(item_id, r)
		if not _has_card(out, card):
			out.append(card)
	return out


static func name_key(card_kind: StringName, card_id: String) -> String:
	return "card.%s.%s.name" % [card_kind, _key_id(card_kind, card_id)]


static func role_key(card_kind: StringName, card_id: String) -> String:
	return "card.%s.%s.role" % [card_kind, _key_id(card_kind, card_id)]


## What the card says, without drawing:
## {name, role (keys), art (asset id), numbers: [{label, label_arg, value, value_key, value_arg, icon}],
##  tasks: [{when, task}] (keys; `when` "" for a sentence of its own), takes: [{type, percent}]}.
static func facts(card_kind: StringName, card_id: String, rules: Rules = null) -> Dictionary:
	var r: Rules = rules if rules != null else Rules.current
	var f: Dictionary = {"name": name_key(card_kind, card_id), "role": role_key(card_kind, card_id),
		"art": &"", "numbers": [], "tasks": [], "takes": []}
	match card_kind:
		&"tower":
			_tower_facts(f, card_id, r)
		&"branch":
			_branch_facts(f, card_id, r)
		&"ability":
			_ability_facts(f, card_id, r)
		&"yokai":
			_yokai_facts(f, card_id, r)
		&"charm":
			_charm_facts(f, card_id, r)
		&"talent":
			_talent_facts(f, card_id, r)
		&"item":
			_item_facts(f, card_id, r)
	return f


## A content number as the card writes it: shares as percent, durations in seconds, factors as ×.
static func format_number(key: String, value: Variant) -> String:
	if value is bool:
		return ""
	var v: float = float(value)
	if PERCENT_KEYS.has(key) and absf(v) < 1.0:
		return ("%d %%" if UNSIGNED_KEYS.has(key) else "+%d %%") % roundi(v * 100.0)
	if SECOND_KEYS.has(key):
		return "%s s" % _plain(v)
	if TIMES_KEYS.has(key):
		return "×%s" % _plain(v)
	return _plain(v)


## Where the card sits: centred, at most MAX_SIZE, inside the screen with a margin.
static func card_rect(screen: Vector2) -> Rect2:
	var s := Vector2(minf(MAX_SIZE.x, screen.x - 2.0 * MARGIN), minf(MAX_SIZE.y, screen.y - 2.0 * MARGIN))
	return Rect2((screen - s) / 2.0, s)


func _ready() -> void:
	UiTheme.fill_screen(self)
	mouse_filter = Control.MOUSE_FILTER_STOP
	_dim = ColorRect.new()
	_dim.color = Color(UiTheme.INK, 0.6)
	_dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	_dim.gui_input.connect(func(e: InputEvent) -> void:
		var mb := e as InputEventMouseButton
		if mb != null and mb.pressed:
			close())
	add_child(_dim)
	_panel = UiTheme.nine_patch(ArtShim.resolve(&"ui.card.info"))
	_panel.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_panel)
	_build(facts(kind, id))
	layout(get_viewport_rect().size)
	get_viewport().size_changed.connect(_on_resized)


func layout(screen: Vector2) -> void:
	size = screen
	var r: Rect2 = card_rect(screen)
	_panel.position = r.position
	_panel.size = r.size
	_body.position = Vector2(48, 44)
	for l: Label in _wrapping:
		l.custom_minimum_size.x = r.size.x - 96 - ART_W - 40
	_body_size = r.size - Vector2(96, 44 + 140)
	_body.size = _body_size
	var buttons_y: float = r.size.y - 124
	_close.position = Vector2(r.size.x - 48 - 260, buttons_y)
	_close.size = Vector2(260, 84)
	if _action != null:
		_action.position = Vector2(48, buttons_y)
		_action.size = Vector2(minf(560, r.size.x - 400), 84)


func close() -> void:
	closed.emit()
	queue_free()


func _on_resized() -> void:
	layout(get_viewport_rect().size)


func _build(f: Dictionary) -> void:
	_body = HBoxContainer.new()
	_body.add_theme_constant_override(&"separation", 40)
	# A container never shrinks below the minimum it had, and its labels learn their width only
	# in layout(): shrink it back to its rect once they have.
	_body.minimum_size_changed.connect(func() -> void: _body.size = _body_size)
	_panel.add_child(_body)
	var frame := PanelContainer.new()
	frame.custom_minimum_size = Vector2(ART_W, 0)
	frame.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var washi := StyleBoxFlat.new()
	washi.bg_color = UiTheme.WASHI.darkened(0.04)
	washi.border_color = UiTheme.VERMILION
	washi.set_border_width_all(4)
	washi.set_corner_radius_all(18)
	frame.add_theme_stylebox_override(&"panel", washi)
	var art := TextureRect.new()
	art.texture = ArtShim.texture(f["art"])
	art.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	art.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	art.custom_minimum_size = Vector2(ART_W - 40, ART_W - 40)
	frame.add_child(art)
	_body.add_child(frame)

	var text := VBoxContainer.new()
	text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	text.add_theme_constant_override(&"separation", 10)
	_body.add_child(text)
	text.add_child(UiTheme.title_label(tr(f["name"]), 64, UiTheme.INK))
	var role := UiTheme.label(tr(f["role"]), 30, UiTheme.INDIGO)
	role.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_wrapping.append(role)
	text.add_child(role)
	var grid := GridContainer.new()
	grid.columns = 2
	grid.add_theme_constant_override(&"h_separation", 24)
	grid.add_theme_constant_override(&"v_separation", 4)
	for n: Dictionary in f["numbers"]:
		grid.add_child(_number_label(n))
		grid.add_child(_number_value(n))
	if not (f["numbers"] as Array).is_empty():
		text.add_child(grid)
	if not (f["takes"] as Array).is_empty():
		text.add_child(_takes_row(f["takes"]))
	text.add_child(UiTheme.label(tr("card.tasks"), 28, UiTheme.VERMILION))
	for t: Dictionary in f["tasks"]:
		var line: String = tr(t["task"]) if str(t["when"]) == "" else "%s: %s" % [tr(t["when"]), tr(t["task"])]
		var l := UiTheme.label(line, 26, UiTheme.INK)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		_wrapping.append(l)
		text.add_child(l)

	_close = UiTheme.button(tr("card.close"), 34)
	UiTheme.secondary_button(_close)
	_close.pressed.connect(close)
	_panel.add_child(_close)
	if action_text != "":
		_action = UiTheme.button(action_text, 34)
		_action.pressed.connect(_on_action)
		_panel.add_child(_action)


func _on_action() -> void:
	if confirm_text != "" and not _confirming:
		_confirming = true
		_action.text = confirm_text
		return
	_action.disabled = true
	action_pressed.emit()


func _number_label(n: Dictionary) -> Control:
	var row := HBoxContainer.new()
	row.add_theme_constant_override(&"separation", 10)
	if StringName(n["icon"]) != &"":
		var icon := TextureRect.new()
		icon.texture = ArtShim.texture(n["icon"])
		icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		icon.custom_minimum_size = Vector2(36, 36)
		row.add_child(icon)
	var label: String = tr(n["label"])
	if n["label_arg"] != null:
		label = label % n["label_arg"]
	row.add_child(UiTheme.label(label, 26, UiTheme.INK.lightened(0.25)))
	return row


func _number_value(n: Dictionary) -> Label:
	var value: String = str(n["value"])
	if str(n["value_key"]) != "":
		value = tr(n["value_key"])
		if n["value_arg"] != null:
			value = value % n["value_arg"]
	var l := UiTheme.label(value, 28, UiTheme.INK)
	l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	return l


func _takes_row(takes: Array) -> Control:
	var row := HBoxContainer.new()
	row.add_theme_constant_override(&"separation", 14)
	row.add_child(UiTheme.label(tr("card.num.takes"), 26, UiTheme.INK.lightened(0.25)))
	for t: Dictionary in takes:
		var icon := TextureRect.new()
		icon.texture = ArtShim.texture(StringName("ui.damage." + str(t["type"])))
		icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		icon.custom_minimum_size = Vector2(44, 44)
		row.add_child(icon)
		row.add_child(UiTheme.label("%s %d %%" % [tr("card.damage." + str(t["type"])), int(t["percent"])], 28, UiTheme.VERMILION))
	return row


# --- facts per kind -------------------------------------------------------------------------

static func _number(label: String, value: String, icon: StringName = &"", value_key: String = "", value_arg: Variant = null, label_arg: Variant = null) -> Dictionary:
	return {"label": label, "label_arg": label_arg, "value": value, "value_key": value_key, "value_arg": value_arg, "icon": icon}


static func _task(when: String, task: String) -> Dictionary:
	return {"when": when, "task": task}


static func _task_key(task: Dictionary) -> String:
	return "card.task.%s_%s" % [task["skill"], task["form"]]


static func _tower_facts(f: Dictionary, tower_id: String, r: Rules) -> void:
	var spec: Dictionary = r.towers[tower_id]
	var t1: Dictionary = spec["tiers"][0]
	f["art"] = StringName("tower.%s.t1" % tower_id)
	var numbers: Array = f["numbers"]
	numbers.append(_number("card.num.cost", _plain(float(spec["cost"])), &"ui.icon.spirit"))
	if spec.has("cost_growth"):
		numbers.append(_number("card.num.cost_growth", format_number("cost_growth", spec["cost_growth"])))
	numbers.append(_number("card.num.hp", _plain(float(spec["hp"])), &"ui.icon.life"))
	numbers.append(_number("card.num.damage", _plain(float(t1["damage"]))))
	numbers.append(_number("card.num.rate", _plain(float(t1["rate"]))))
	numbers.append(_number("card.num.range", _plain(float(t1["range"]))))
	if spec.has("damage_type"):
		var dt: String = str(spec["damage_type"])
		numbers.append(_number("card.num.damage_type", "", StringName("ui.damage." + dt), "card.damage." + dt))
	if (spec["ability"] as Dictionary).has("cooldown"):
		numbers.append(_number("card.num.cooldown", format_number("cooldown", spec["ability"]["cooldown"])))
	var tasks: Array = f["tasks"]
	tasks.append(_task("card.when.build", "card.task.recall_choice"))
	tasks.append(_task("card.when.upgrade", "card.task.reading_choice"))
	tasks.append(_task("card.when.branch", "card.task.reading_typed"))
	tasks.append(_task("card.when.repair", "card.task.meaning_choice"))
	tasks.append(_task("card.when.cast", _task_key(spec["task"])))


static func _branch_facts(f: Dictionary, branch_id: String, r: Rules) -> void:
	for tower_id: String in r.towers:
		var branches: Dictionary = r.towers[tower_id]["branches"]
		for letter: String in branches:
			var b: Dictionary = branches[letter]
			if str(b["id"]) != branch_id:
				continue
			f["art"] = StringName("tower.%s.t3%s" % [tower_id, letter])
			var numbers: Array = f["numbers"]
			numbers.append(_number("card.num.upgrade_cost", _plain(float(b["upgrade_cost"])), &"ui.icon.spirit"))
			numbers.append(_number("card.num.damage", _plain(float(b["damage"]))))
			numbers.append(_number("card.num.rate", _plain(float(b["rate"]))))
			numbers.append(_number("card.num.range", _plain(float(b["range"]))))
			for stat: String in BRANCH_STATS:
				if b.has(stat):
					if b[stat] is bool:
						numbers.append(_number("card.stat." + stat, "", &"", "card.stat.yes"))
					else:
						numbers.append(_number("card.stat." + stat, format_number(stat, b[stat])))
			(f["tasks"] as Array).append(_task("card.when.branch", "card.task.reading_typed"))
			return


static func _ability_facts(f: Dictionary, ability_id: String, r: Rules) -> void:
	for tower_id: String in r.towers:
		var spec: Dictionary = r.towers[tower_id]
		var a: Dictionary = spec["ability"]
		if str(a["id"]) != ability_id:
			continue
		f["art"] = StringName("tower.%s.t2" % tower_id)
		var numbers: Array = f["numbers"]
		for key: String in ["damage", "seconds", "radius", "count", "cooldown"]:
			if a.has(key):
				numbers.append(_number("card.num." + key, format_number(key, a[key]) if key != "damage" else _plain(float(a[key]))))
		(f["tasks"] as Array).append(_task("card.when.cast", _task_key(spec["task"])))
		return


static func _yokai_facts(f: Dictionary, kind_id: String, r: Rules) -> void:
	f["art"] = StringName("yokai.%s.walk" % kind_id)
	var spec: Dictionary = r.yokai.get(kind_id, {})
	var layers: int = int(spec.get("shield_layers", 1))
	if not spec.is_empty():
		var numbers: Array = f["numbers"]
		var low: float = float(spec["hp_base"]) + float(spec["hp_per_level"])
		var high: float = float(spec["hp_base"]) + float(spec["hp_per_level"]) * 5.0
		numbers.append(_number("card.num.hp", "%s–%s" % [_plain(low), _plain(high)], &"ui.icon.life"))
		numbers.append(_number("card.num.speed", _plain(float(spec["speed"]))))
		numbers.append(_number("card.num.shields", str(layers), &"yokai.shield"))
		numbers.append(_number("card.num.lives", _plain(float(spec["lives"])), &"ui.icon.life"))
		f["takes"] = takes(spec)
	var tasks: Array = f["tasks"]
	if layers <= 0 or kind_id == "kumo":
		tasks.append(_task("", "card.task.no_shield"))
	elif BOSSES.has(kind_id):
		tasks.append(_task("card.when.break", "card.task.boss"))
	else:
		tasks.append(_task("card.when.break", "card.task.meaning_choice"))


## The share of each damage type a yokai still takes, for the types it resists. `resist` holds the
## share each type loses (as `hit.resisted`); a kind without it only knows `area_resist`.
static func takes(spec: Dictionary) -> Array:
	var resist: Dictionary = {}
	if spec.get("resist") is Dictionary:
		resist = spec["resist"]
	elif float(spec.get("area_resist", 0.0)) > 0.0:
		resist = {"area": spec["area_resist"]}
	var out: Array = []
	for t: String in DAMAGE_TYPES:
		var cut: float = float(resist.get(t, 0.0))
		if cut > 0.0:
			out.append({"type": t, "percent": roundi((1.0 - cut) * 100.0)})
	return out


static func _charm_facts(f: Dictionary, charm_id: String, r: Rules) -> void:
	f["art"] = StringName(charm_id)
	var spec: Dictionary = r.charms.get(charm_id, {})
	var numbers: Array = f["numbers"]
	if spec.has("where"):
		numbers.append(_number("card.num.where", "", &"", "card.where." + str(spec["where"])))
	var effect: Dictionary = spec.get("effect", {})
	for key: String in effect:
		numbers.append(_number("card.effect." + key, format_number(key, effect[key])))
	(f["tasks"] as Array).append(_task("", "card.task.none"))


static func _talent_facts(f: Dictionary, talent_id: String, r: Rules) -> void:
	f["art"] = TALENT_ART.get(talent_id, &"ui.icon.spirit")
	var spec: Dictionary = r.talents[talent_id]
	var numbers: Array = f["numbers"]
	for rank: int in range(1, int(spec["ranks"]) + 1):
		if talent_id == "kanji_resonance":
			var crack: float = float((r.game["link_crack"] as Array)[rank])
			numbers.append(_number("shop.rank", "", &"", "card.talent.link_crack", "%d %%" % roundi(crack * 100.0), rank))
			continue
		var per_rank: Dictionary = spec["per_rank"]
		for key: String in per_rank:
			var total: float = float(per_rank[key]) * rank
			var shown: String = "%d %%" % roundi(total * 100.0) if PERCENT_KEYS.has(key) else _plain(total)
			numbers.append(_number("shop.rank", "", &"", "card.talent." + key, shown, rank))
	(f["tasks"] as Array).append(_task("", "card.task.none"))


static func _item_facts(f: Dictionary, item_id: String, r: Rules) -> void:
	var parts: PackedStringArray = item_id.split(".")
	match parts[0]:
		"offering":
			f["art"] = &"shrine.saisen"
			var saisen: Dictionary = r.rituals["saisen"]
			(f["numbers"] as Array).append(_number("card.num.start_spirit", "+" + _plain(float(saisen["spirit"])), &"ui.icon.spirit"))
		"shrine":
			f["art"] = StringName(item_id)
		"skin":
			f["art"] = StringName("tower.%s.t2" % parts[1])
	(f["tasks"] as Array).append(_task("", "card.task.none"))


static func _key_id(card_kind: StringName, card_id: String) -> String:
	return card_id.trim_prefix("charm.") if card_kind == &"charm" else card_id


static func _has_card(cards: Array, card: Array) -> bool:
	for c: Array in cards:
		if c[0] == card[0] and c[1] == card[1]:
			return true
	return false


static func _plain(v: float) -> String:
	return str(int(v)) if is_equal_approx(v, roundf(v)) else str(snappedf(v, 0.01))
