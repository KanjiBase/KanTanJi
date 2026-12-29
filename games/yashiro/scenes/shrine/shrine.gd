extends Control
## The shrine between runs (DESIGN.md "The shrine" and "The shop"): your shrine with the upgrades
## you own, the bamboo balance, the rituals (omikuji, ema, saisen), the charms for the next run,
## and the shop as a shelf of large items by section. Tapping an item opens its info card with a
## Buy that asks once more before Shop.buy.

const SECTIONS: PackedStringArray = ["towers", "branches", "talents", "charms", "shrine", "skins"]
const SECTION_PREFIX: Dictionary = {
	"towers": "tower.", "branches": "branch.", "talents": "talent.", "charms": "charm.",
	"shrine": "shrine.", "skins": "skin.",
}
const MARGIN: float = 48.0
const TILE := Vector2(260, 360)
const TILE_GAP: float = 24.0
## A shelf tile, top to bottom: the art, the name, the short line (wrapped and shrunk to fit its box
## whole, never trimmed), the price.
const TILE_ART_HEIGHT: float = 166.0
const TILE_NAME_Y: float = 184.0
const TILE_ROLE_BOX := Vector2(TILE.x - 28.0, 80.0)
const TILE_ROLE_Y: float = 222.0
const TILE_ROLE_LARGEST: int = 19
const TILE_ROLE_SMALLEST: int = 14
const TILE_ROLE_SPACING: int = -2
const SAISEN_ITEM: String = "offering.saisen"

var main: Node

var section: String = "charms"
var _catalogue: Dictionary = {}
var _owned: Dictionary = {}
var _state: ShrineState
var _rng := RandomNumberGenerator.new()

var _title: Label
var _balance_icon: TextureRect
var _balance: Label
var _view: ShrineView
var _rituals: HBoxContainer
var _loadout: VBoxContainer
var _tabs: HBoxContainer
var _shelf_bg: NinePatchRect
var _shelf: ScrollContainer
var _shelf_box: Control
var _message: Label
var _back: Button
var _tab_buttons: Dictionary = {}


## Where each part of the screen goes, from the viewport size alone.
static func layout_rects(screen: Vector2) -> Dictionary:
	var left_w: float = clampf(screen.x * 0.34, 600.0, 860.0)
	var right_x: float = MARGIN + left_w + MARGIN
	var right_w: float = screen.x - right_x - MARGIN
	var bottom: float = screen.y - MARGIN
	var view_h: float = clampf(screen.y * 0.28, 260.0, 520.0)
	var rituals_top: float = 208 + view_h + 16
	var loadout_top: float = rituals_top + 190 + 16
	var r: Dictionary = {}
	r["title"] = Rect2(MARGIN, 20, left_w, 100)
	r["balance"] = Rect2(MARGIN, 124, left_w, 72)
	r["view"] = Rect2(MARGIN, 208, left_w, view_h)
	r["rituals"] = Rect2(MARGIN, rituals_top, left_w, 190)
	r["loadout"] = Rect2(MARGIN, loadout_top, left_w, bottom - 84 - 16 - loadout_top)
	r["back"] = Rect2(MARGIN, bottom - 84, 260, 84)
	r["message"] = Rect2(right_x, bottom - 70, right_w, 70)
	r["tabs"] = Rect2(right_x, 28, right_w, 84)
	r["shelf"] = Rect2(right_x, 132, right_w, bottom - 70 - 16 - 132)
	return r


func _ready() -> void:
	UiTheme.fill_screen(self)
	UiTheme.paper(self)
	_rng.randomize()
	_state = ShrineState.current()
	_title = UiTheme.title_label(tr("shrine.title"), 84, UiTheme.INK)
	add_child(_title)
	_balance_icon = UiTheme.picture(Assets.texture(&"ui.icon.bamboo"))
	add_child(_balance_icon)
	_balance = UiTheme.label("…", 52, UiTheme.BAMBOO, 6)
	add_child(_balance)
	_view = ShrineView.new()
	add_child(_view)
	_rituals = HBoxContainer.new()
	_rituals.add_theme_constant_override(&"separation", 16)
	add_child(_rituals)
	_loadout = VBoxContainer.new()
	_loadout.add_theme_constant_override(&"separation", 8)
	add_child(_loadout)
	_tabs = HBoxContainer.new()
	_tabs.add_theme_constant_override(&"separation", 10)
	add_child(_tabs)
	for s: String in SECTIONS:
		var b := UiTheme.button(tr("shop.section." + s), 28)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.pressed.connect(show_section.bind(s))
		_tab_buttons[s] = b
		_tabs.add_child(b)
	_shelf_bg = UiTheme.nine_patch(&"shrine.shelf")
	add_child(_shelf_bg)
	_shelf = ScrollContainer.new()
	_shelf.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	add_child(_shelf)
	_message = UiTheme.label("", 30, UiTheme.VERMILION)
	_message.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_message.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	add_child(_message)
	_back = UiTheme.button(tr("common.back"), 34)
	UiTheme.secondary_button(_back)
	_back.pressed.connect(func() -> void: main.go_title())
	add_child(_back)
	layout(get_viewport_rect().size)
	get_viewport().size_changed.connect(func() -> void: layout(get_viewport_rect().size))
	_load(true)


func layout(screen: Vector2) -> void:
	size = screen
	var r: Dictionary = layout_rects(screen)
	_place(_title, r["title"])
	var bal: Rect2 = r["balance"]
	_place(_balance_icon, Rect2(bal.position, Vector2(bal.size.y, bal.size.y)))
	_place(_balance, Rect2(bal.position + Vector2(bal.size.y + 16, -4), Vector2(bal.size.x - bal.size.y - 16, bal.size.y)))
	_place(_view, r["view"])
	_place(_rituals, r["rituals"])
	_place(_loadout, r["loadout"])
	_place(_tabs, r["tabs"])
	_place(_shelf_bg, (r["shelf"] as Rect2).grow(12))
	_place(_shelf, r["shelf"])
	_place(_message, r["message"])
	_place(_back, r["back"])
	if not _catalogue.is_empty():
		_fill_shelf()


static func _place(c: Control, rect: Rect2) -> void:
	c.position = rect.position
	c.size = rect.size


func show_section(s: String) -> void:
	section = s
	for key: String in _tab_buttons:
		var b: Button = _tab_buttons[key]
		if key == s:
			b.remove_theme_stylebox_override(&"normal")
		else:
			UiTheme.secondary_button(b)
	_fill_shelf()


static func bamboo(balances: Variant) -> int:
	if balances is Array:
		for b: Variant in balances:
			if b is Dictionary and str(b.get("currency", "")) == "bamboo":
				return int(b.get("amount", 0))
	return 0


## The catalogue items of one shelf section, in the catalogue's order.
static func section_items(catalogue: Dictionary, s: String) -> Array:
	var out: Array = []
	for raw: Variant in catalogue.get("items", []):
		if str((raw as Dictionary).get("id", "")).begins_with(str(SECTION_PREFIX[s])):
			out.append(raw)
	return out


## Can this be bought now: "" or why not (owned, needs, cannot carry more).
static func buy_block(item: Dictionary, owned: Dictionary) -> String:
	var kind: String = str(item.get("kind", ""))
	var have: int = int(owned.get(str(item.get("id", "")), 0))
	if kind == "permanent" and have > 0:
		return "owned"
	if kind == "consumable" and have >= int(item.get("max_stack", 1)):
		return "full"
	for need: Variant in item.get("requires", []):
		if int(owned.get(str(need), 0)) <= 0:
			return "needs"
	return ""


func _load(refresh: bool) -> void:
	var catalogue: Dictionary = await Shop.catalogue(refresh)
	if catalogue.has("error"):
		_message.text = ErrorText.describe(catalogue)
		return
	_catalogue = catalogue
	_owned = Loadout.owned_from_catalogue(catalogue)
	_balance.text = str(bamboo(catalogue.get("balances", [])))
	var upgrades := PackedStringArray()
	for id: String in _owned:
		if id.begins_with("shrine.") and int(_owned[id]) > 0:
			upgrades.append(id)
	_view.owned = upgrades
	_fill_rituals()
	_fill_loadout()
	show_section(section)


# --- the shelf --------------------------------------------------------------------------------

func _fill_shelf() -> void:
	if _shelf_box != null:
		_shelf_box.queue_free()
	if section == "talents":
		_shelf_box = _talent_tree()
	else:
		_shelf_box = _tile_grid(section_items(_catalogue, section))
	_shelf.add_child(_shelf_box)


func _tile_grid(items: Array) -> Control:
	var grid := GridContainer.new()
	grid.columns = maxi(1, int((_shelf.size.x + TILE_GAP) / (TILE.x + TILE_GAP)))
	grid.add_theme_constant_override(&"h_separation", int(TILE_GAP))
	grid.add_theme_constant_override(&"v_separation", int(TILE_GAP))
	for raw: Variant in items:
		grid.add_child(_tile(raw))
	return grid


func _tile(item: Dictionary) -> Control:
	var id: String = str(item["id"])
	var card: Array = InfoCard.catalogue_card(id)
	var facts: Dictionary = InfoCard.facts(card[0], card[1])
	var have: int = int(_owned.get(id, 0))
	var tile := Button.new()
	tile.custom_minimum_size = TILE
	tile.focus_mode = Control.FOCUS_NONE
	var plank := StyleBoxFlat.new()
	plank.bg_color = UiTheme.WASHI.lightened(0.3) if have > 0 else UiTheme.WASHI
	plank.border_color = UiTheme.GOLD if have > 0 else UiTheme.INK.lightened(0.5)
	plank.set_border_width_all(4)
	plank.border_width_bottom = 14
	plank.set_corner_radius_all(14)
	for state: StringName in [&"normal", &"hover", &"pressed", &"focus"]:
		tile.add_theme_stylebox_override(state, plank)
	var art := UiTheme.picture(Assets.still(facts["art"]))
	art.position = Vector2(20, 14)
	art.size = Vector2(TILE.x - 40, TILE_ART_HEIGHT)
	tile.add_child(art)
	var name := UiTheme.label(tr(facts["name"]), 26, UiTheme.INK)
	name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	UiTheme.fit_label(name, TILE.x - 28, 1, 26, 18)
	name.position = Vector2(14, TILE_NAME_Y)
	name.mouse_filter = Control.MOUSE_FILTER_IGNORE
	tile.add_child(name)
	var line := UiTheme.label(tr(facts["role"]), TILE_ROLE_LARGEST, UiTheme.INDIGO)
	line.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	line.add_theme_constant_override(&"line_spacing", TILE_ROLE_SPACING)
	UiTheme.fit_label_in_box(line, TILE_ROLE_BOX, TILE_ROLE_LARGEST, TILE_ROLE_SMALLEST)
	line.position = Vector2(14, TILE_ROLE_Y)
	line.mouse_filter = Control.MOUSE_FILTER_IGNORE
	tile.add_child(line)
	var price := _price_row(item, have)
	price.position = Vector2(14, 304)
	price.size = Vector2(TILE.x - 28, 40)
	tile.add_child(price)
	if have > 0 and str(item.get("kind", "")) == "consumable":
		var badge := UiTheme.label("×%d" % have, 34, UiTheme.WASHI, 8)
		badge.position = Vector2(TILE.x - 86, 8)
		badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
		tile.add_child(badge)
	tile.pressed.connect(_open_card.bind(item))
	return tile


func _price_row(item: Dictionary, have: int) -> Control:
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if str(item.get("kind", "")) == "permanent" and have > 0:
		row.add_child(UiTheme.label(tr("card.owned"), 28, UiTheme.BAMBOO))
		return row
	var icon := UiTheme.picture(Assets.texture(&"ui.icon.bamboo"), Vector2(36, 36))
	row.add_child(icon)
	row.add_child(UiTheme.label(str(int(item.get("price", 0))), 30, UiTheme.BAMBOO))
	return row


func _open_card(item: Dictionary) -> void:
	var id: String = str(item["id"])
	var card: Array = InfoCard.catalogue_card(id)
	var block: String = buy_block(item, _owned)
	var price: int = int(item.get("price", 0))
	var text: String = ""
	if block == "":
		text = tr("card.buy") % price
	var c := InfoCard.open_with_action(self, card[0], card[1], text, tr("card.buy_sure") % price)
	c.action_pressed.connect(func() -> void:
		c.close()
		_buy(id, str(item.get("name", id))))
	if block == "needs":
		_message.text = tr("card.needs") % _needs_text(item)
	elif int(_owned.get(id, 0)) > 0 and id.begins_with("charm."):
		_message.text = tr("shop.loadout_hint")


func _needs_text(item: Dictionary) -> String:
	var names := PackedStringArray()
	for need: Variant in item.get("requires", []):
		for raw: Variant in _catalogue.get("items", []):
			if str(raw["id"]) == str(need):
				names.append(str(raw.get("name", need)))
	return ", ".join(names)


func _buy(item_id: String, name: String) -> void:
	var reply: Dictionary = await Shop.buy(item_id)
	if reply.has("error"):
		_message.text = tr("shrine.cannot_buy") if int(reply["error"]) == 409 else ErrorText.describe(reply)
		return
	_message.text = tr("shop.bought") % name
	await _load(true)


# --- talents as a small tree ------------------------------------------------------------------

func _talent_tree() -> Control:
	var tree := Control.new()
	var ids: Array = Rules.current.talents.keys()
	var col_w: float = _shelf.size.x / maxf(1.0, ids.size())
	var node: float = minf(150.0, col_w - 20.0)
	tree.custom_minimum_size = Vector2(_shelf.size.x, 120 + 3 * (node + 60))
	for i: int in ids.size():
		var talent_id: String = ids[i]
		var ranks: int = int(Rules.current.talents[talent_id]["ranks"])
		var x: float = i * col_w + (col_w - node) / 2.0
		var title := UiTheme.label(tr(InfoCard.name_key(&"talent", talent_id)), 24, UiTheme.WASHI, 6)
		title.position = Vector2(i * col_w, 0)
		title.size = Vector2(col_w, 70)
		title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		tree.add_child(title)
		for rank: int in range(1, ranks + 1):
			var y: float = 80 + (rank - 1) * (node + 60)
			if rank > 1:
				var stem := ColorRect.new()
				stem.color = UiTheme.GOLD if int(_owned.get(Loadout.talent_item(talent_id, rank), 0)) > 0 else UiTheme.WASHI.darkened(0.4)
				stem.position = Vector2(x + node / 2.0 - 4, y - 60)
				stem.size = Vector2(8, 60)
				tree.add_child(stem)
			tree.add_child(_talent_node(talent_id, rank, Rect2(x, y, node, node)))
	return tree


func _talent_node(talent_id: String, rank: int, rect: Rect2) -> Control:
	var item_id: String = Loadout.talent_item(talent_id, rank)
	var item: Dictionary = {}
	for raw: Variant in _catalogue.get("items", []):
		if str(raw["id"]) == item_id:
			item = raw
	var have: bool = int(_owned.get(item_id, 0)) > 0
	var open: bool = not item.is_empty() and buy_block(item, _owned) == ""
	var b := Button.new()
	b.focus_mode = Control.FOCUS_NONE
	b.position = rect.position
	b.size = rect.size
	var disc := StyleBoxFlat.new()
	disc.set_corner_radius_all(int(rect.size.x / 2.0))
	disc.bg_color = UiTheme.GOLD if have else (UiTheme.WASHI if open else UiTheme.WASHI.darkened(0.35))
	disc.border_color = UiTheme.VERMILION if open else UiTheme.INK
	disc.set_border_width_all(6 if open else 3)
	for state: StringName in [&"normal", &"hover", &"pressed", &"focus"]:
		b.add_theme_stylebox_override(state, disc)
	var art := UiTheme.picture(Assets.still(InfoCard.facts(&"talent", talent_id)["art"]))
	art.position = rect.size * 0.2
	art.size = rect.size * 0.45
	b.add_child(art)
	var label := UiTheme.label(["I", "II", "III"][rank - 1] if rank <= 3 else str(rank), 30, UiTheme.INK)
	label.position = Vector2(0, rect.size.y * 0.62)
	label.size = Vector2(rect.size.x, 40)
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(label)
	if not item.is_empty():
		b.pressed.connect(_open_card.bind(item))
	return b


# --- rituals ----------------------------------------------------------------------------------

func _fill_rituals() -> void:
	for c: Node in _rituals.get_children():
		c.queue_free()
	var day: String = ShrineState.today()
	var fortune_line: String = tr("ritual.omikuji_line")
	if not _state.can_draw(day):
		fortune_line = tr("ritual.tied") if _state.tied else (tr("ritual.used") if _state.fortune_spent else tr("ritual.drawn") % tr("fortune." + _state.fortune))
	_rituals.add_child(_ritual(&"shrine.omikuji", tr("ritual.omikuji"), fortune_line, _on_omikuji))
	var wish_line: String = tr("ritual.wish") % tr("wish." + _state.wish) if _state.wish != "" else tr("ritual.no_wish")
	_rituals.add_child(_ritual(&"shrine.ema", tr("ritual.ema"), wish_line, _on_ema))
	var saisen: Dictionary = Rules.current.rituals["saisen"]
	var saisen_line: String = tr("ritual.offered") if _state.saisen else tr("ritual.saisen_line") % [int(saisen["bamboo"]), int(saisen["spirit"])]
	_rituals.add_child(_ritual(&"shrine.saisen", tr("ritual.saisen"), saisen_line, _on_saisen))


func _ritual(art_id: StringName, title: String, line: String, on_tap: Callable) -> Control:
	var b := Button.new()
	b.focus_mode = Control.FOCUS_NONE
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var box := StyleBoxFlat.new()
	box.bg_color = UiTheme.WASHI.lightened(0.25)
	box.border_color = UiTheme.VERMILION
	box.set_border_width_all(3)
	box.set_corner_radius_all(14)
	for state: StringName in [&"normal", &"hover", &"pressed", &"focus"]:
		b.add_theme_stylebox_override(state, box)
	var v := VBoxContainer.new()
	v.set_anchors_preset(Control.PRESET_FULL_RECT)
	v.offset_left = 10
	v.offset_right = -10
	v.offset_top = 6
	v.offset_bottom = -6
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_theme_constant_override(&"separation", 2)
	var art := UiTheme.picture(Assets.texture(art_id), Vector2(0, 68))
	v.add_child(art)
	var t := UiTheme.label(title, 26, UiTheme.VERMILION)
	t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(t)
	var l := UiTheme.label(line, 17, UiTheme.INK)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size.x = 120
	l.max_lines_visible = 3
	v.add_child(l)
	b.add_child(v)
	b.pressed.connect(on_tap)
	return b


func _on_omikuji() -> void:
	var day: String = ShrineState.today()
	if _state.can_draw(day):
		_state.draw(day, _rng)
		_state.store()
		SaveGame.store()
		if main != null:
			main.sounds.play(&"sfx.suzu")
	var buttons: Array = []
	if _state.active_fortune(day) != "" and ShrineState.is_bad(_state.fortune):
		buttons.append([tr("ritual.tie"), func() -> void:
			_state.tie()
			_state.store()
			SaveGame.store()
			_fill_rituals()])
	var lines := PackedStringArray([_fortune_effect(_state.fortune)])
	if _state.tied:
		lines = PackedStringArray([tr("ritual.tied")])
	elif _state.fortune_spent:
		lines.append(tr("ritual.used"))
	_dialog(&"shrine.omikuji", tr("fortune." + _state.fortune), lines, buttons)
	_fill_rituals()


func _fortune_effect(fortune_id: String) -> String:
	var spec: Dictionary = Rules.current.rituals["omikuji"].get(fortune_id, {})
	for key: String in spec:
		return tr("fortune.effect." + key) % ("%d %%" % roundi(float(spec[key]) * 100.0))
	return ""


func _on_ema() -> void:
	var buttons: Array = []
	for wish_id: String in Rules.current.rituals["ema"]:
		buttons.append([tr("wish." + wish_id), func() -> void:
			_state.wish = wish_id
			_state.store()
			SaveGame.store()
			_fill_rituals()])
	_dialog(&"shrine.ema", tr("ritual.ema"), PackedStringArray([tr("ritual.ema_line"), tr("ritual.ema_reward")]), buttons)


func _on_saisen() -> void:
	if _state.saisen:
		_message.text = tr("ritual.offered")
		return
	var reply: Dictionary = await Shop.buy(SAISEN_ITEM)
	if reply.has("error"):
		_message.text = tr("shrine.cannot_buy") if int(reply["error"]) == 409 else ErrorText.describe(reply)
		return
	_state.saisen = true
	_state.store()
	SaveGame.store()
	_message.text = tr("ritual.offered")
	await _load(true)


## A small panel over the screen: art, a title, lines, and buttons that close it when pressed.
func _dialog(art_id: StringName, title: String, lines: PackedStringArray, buttons: Array) -> void:
	var cover := Control.new()
	cover.set_anchors_preset(Control.PRESET_FULL_RECT)
	cover.size = size
	add_child(cover)
	var dim := ColorRect.new()
	dim.color = Color(UiTheme.INK, 0.6)
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.gui_input.connect(func(e: InputEvent) -> void:
		if e is InputEventMouseButton and (e as InputEventMouseButton).pressed:
			cover.queue_free())
	cover.add_child(dim)
	var panel := PanelContainer.new()
	var width: float = minf(900, size.x - 2 * MARGIN)
	panel.custom_minimum_size = Vector2(width, 0)
	cover.add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override(&"separation", 14)
	panel.add_child(v)
	v.add_child(UiTheme.picture(Assets.texture(art_id), Vector2(0, 200)))
	var t := UiTheme.title_label(title, 64, UiTheme.VERMILION)
	t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(t)
	for line: String in lines:
		var l := UiTheme.label(line, 30, UiTheme.INK)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size.x = width - 80
		v.add_child(l)
	for entry: Array in buttons:
		var b := UiTheme.button(str(entry[0]), 32)
		var act: Callable = entry[1]
		b.pressed.connect(func() -> void:
			act.call()
			cover.queue_free())
		v.add_child(b)
	var close := UiTheme.button(tr("card.close"), 30)
	UiTheme.secondary_button(close)
	close.pressed.connect(cover.queue_free)
	v.add_child(close)
	panel.reset_size()
	panel.position = (size - panel.size) / 2.0


# --- the charms for the next run ----------------------------------------------------------------

func _fill_loadout() -> void:
	for c: Node in _loadout.get_children():
		c.queue_free()
	var slots: int = Loadout.from_owned(_owned).charm_slots()
	_loadout.add_child(UiTheme.label(tr("shop.loadout"), 30, UiTheme.INK))
	var row := HFlowContainer.new()
	row.add_theme_constant_override(&"h_separation", 14)
	row.add_theme_constant_override(&"v_separation", 8)
	_loadout.add_child(row)
	var counts: Dictionary = {}
	for i: int in slots:
		var slot := Button.new()
		slot.custom_minimum_size = Vector2(96, 96)
		slot.focus_mode = Control.FOCUS_NONE
		var box := StyleBoxFlat.new()
		box.bg_color = UiTheme.WASHI.darkened(0.08)
		box.border_color = UiTheme.GOLD
		box.set_border_width_all(4)
		box.set_corner_radius_all(16)
		for state: StringName in [&"normal", &"hover", &"pressed", &"focus"]:
			slot.add_theme_stylebox_override(state, box)
		if i < _state.charms.size():
			var charm_id: String = _state.charms[i]
			counts[charm_id] = int(counts.get(charm_id, 0)) + 1
			var art := UiTheme.picture(Assets.still(StringName(charm_id)))
			art.position = Vector2(10, 10)
			art.size = Vector2(76, 76)
			slot.add_child(art)
			slot.pressed.connect(func() -> void:
				_state.put_back(i)
				_state.store()
				_fill_loadout())
		row.add_child(slot)
	var owned_charms: Container = row
	for id: String in _owned:
		if not id.begins_with("charm.") or int(_owned[id]) <= int(counts.get(id, 0)):
			continue
		var take := Button.new()
		take.custom_minimum_size = Vector2(72, 96)
		take.focus_mode = Control.FOCUS_NONE
		take.flat = true
		take.tooltip_text = tr("shop.take")
		var art := UiTheme.picture(Assets.still(StringName(id)))
		art.set_anchors_preset(Control.PRESET_FULL_RECT)
		take.add_child(art)
		take.pressed.connect(func() -> void:
			var why: String = _state.take_charm(id, _owned, slots)
			_message.text = "" if why == "" else tr("shop.no_slot") if why == "no_slot" else tr("shop.none_owned")
			_state.store()
			_fill_loadout())
		owned_charms.add_child(take)
	var hint := UiTheme.label(tr("shop.loadout_hint"), 18, UiTheme.INDIGO)
	hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	hint.custom_minimum_size.x = _loadout.size.x
	_loadout.add_child(hint)
