extends Control
## After a run: the stars, the bamboo the server paid for the answers (and when the day's cap was
## reached), the words missed with their answers, the new words met with what they mean, and
## "again". Laid out from the viewport.

const MARGIN: float = 48.0

var main: Node

var _summary: Dictionary = {}
var _rewards: Label
var _again: Button
var _maps: Button
var _left: VBoxContainer
var _scroll: ScrollContainer
var _list: VBoxContainer
var _new_list: VBoxContainer
var _title: Label


## The left column (outcome, stars, numbers, bamboo), the word lists on the right, the buttons.
static func layout_rects(screen: Vector2) -> Dictionary:
	var left_w: float = clampf(screen.x * 0.45, 820.0, 1000.0)
	var right_x: float = MARGIN + left_w + MARGIN
	return {
		"left": Rect2(MARGIN, 24, left_w, screen.y - 24 - MARGIN - 110 - 24),
		"words": Rect2(right_x, 40, screen.x - right_x - MARGIN, screen.y - 40 - MARGIN),
		"again": Rect2(MARGIN, screen.y - MARGIN - 110, 380, 110),
		"maps": Rect2(MARGIN + 420, screen.y - MARGIN - 110, 320, 110),
	}


func _ready() -> void:
	UiTheme.fill_screen(self)
	UiTheme.paper(self)
	get_viewport().size_changed.connect(func() -> void: layout(get_viewport_rect().size))


func layout(screen: Vector2) -> void:
	size = screen
	if _left == null:
		return
	var r: Dictionary = layout_rects(screen)
	_set_rect(_left, r["left"])
	_set_rect(_scroll, r["words"])
	_list.custom_minimum_size = Vector2((r["words"] as Rect2).size.x - 24, 0)
	_set_rect(_again, r["again"])
	_set_rect(_maps, r["maps"])


static func _set_rect(c: Control, rect: Rect2) -> void:
	c.position = rect.position
	c.size = rect.size


func show_summary(summary: Dictionary) -> void:
	_summary = summary
	var won: bool = bool(summary.get("won", false))
	_left = VBoxContainer.new()
	_left.add_theme_constant_override(&"separation", 14)
	add_child(_left)
	_title = UiTheme.title_label(tr("battle.won") if won else tr("battle.lost"), 120, UiTheme.VERMILION if won else UiTheme.INDIGO, 10)
	_title.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	_left.add_child(_title)
	var stars := StarRow.new()
	stars.stars = int(summary.get("stars", 0))
	stars.custom_minimum_size = Vector2(330, 100)
	_left.add_child(stars)
	var right: int = int(summary.get("right", 0))
	_left.add_child(UiTheme.label(tr("results.line") % [right, right + int(summary.get("wrong", 0)), int(summary.get("lives", 0))], 34, UiTheme.INK))
	var stats: Dictionary = summary.get("stats", {})
	_left.add_child(UiTheme.label(tr("results.stats") % [int(stats.get("shields_broken", 0)), int(stats.get("kills", 0)), int(stats.get("abilities_cast", 0))], 28, UiTheme.INDIGO))
	var pay := HBoxContainer.new()
	pay.add_theme_constant_override(&"separation", 16)
	pay.add_child(UiTheme.picture(Assets.texture(&"ui.icon.bamboo"), Vector2(80, 80)))
	_rewards = UiTheme.label(tr("results.paying"), 40, UiTheme.BAMBOO)
	_rewards.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_rewards.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	pay.add_child(_rewards)
	_left.add_child(pay)

	_scroll = ScrollContainer.new()
	_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	add_child(_scroll)
	_list = VBoxContainer.new()
	_list.add_theme_constant_override(&"separation", 12)
	_scroll.add_child(_list)
	_list.add_child(UiTheme.label(tr("results.missed"), 36, UiTheme.INK))
	var missed: Array = summary.get("missed", [])
	if missed.is_empty():
		_list.add_child(UiTheme.label(tr("results.none_missed"), 32, UiTheme.BAMBOO))
	for raw: Variant in missed:
		_list.add_child(word_row(raw))
	_list.add_child(UiTheme.label(tr("results.new_words"), 36, UiTheme.INK))
	_new_list = VBoxContainer.new()
	_new_list.add_theme_constant_override(&"separation", 12)
	_list.add_child(_new_list)

	_again = UiTheme.button(tr("results.again"), 44)
	_again.disabled = true
	_again.pressed.connect(func() -> void:
		_again.disabled = true
		main.play(str(_summary.get("map_id", "bamboo_grove"))))
	add_child(_again)
	_maps = UiTheme.button(tr("results.maps"), 36)
	UiTheme.secondary_button(_maps)
	_maps.disabled = true
	_maps.pressed.connect(func() -> void: main.go_maps())
	add_child(_maps)
	layout(get_viewport_rect().size)
	_record(summary)
	_finish()


static func word_row(raw: Dictionary) -> Control:
	var row := PanelContainer.new()
	var box := HBoxContainer.new()
	box.add_theme_constant_override(&"separation", 24)
	row.add_child(box)
	var surface := UiTheme.brush_label(str(raw.get("surface", "")), 60, UiTheme.INK)
	surface.custom_minimum_size = Vector2(260, 0)
	box.add_child(surface)
	var text := VBoxContainer.new()
	text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	text.add_child(UiTheme.label(str(raw.get("reading", "")), 34, UiTheme.VERMILION))
	var meaning := UiTheme.label(str(raw.get("meaning", "")), 30, UiTheme.INK)
	meaning.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	text.add_child(meaning)
	box.add_child(text)
	return row


## The session's new words with what they mean, from the server's hints (asked before the
## session is finished, while it still answers them).
static func new_words(items: Array[ItemInfo], hints: Callable) -> Array:
	var out: Array = []
	for info: ItemInfo in items:
		if info.standing != "new":
			continue
		var hint: Dictionary = await hints.call(info.item)
		if not hint.has("error"):
			out.append(hint)
	return out


## Best stars per map and the next map opened, kept in the save.
func _record(summary: Dictionary) -> void:
	if not bool(summary.get("won", false)):
		return
	var map_id: String = str(summary.get("map_id", ""))
	SaveGame.record_stars(map_id, int(summary.get("stars", 0)))
	for id: String in Content.map_ids():
		if Content.map(id).get("unlock_after") == map_id:
			SaveGame.open_map(id)
	SaveGame.store()


func _finish() -> void:
	var met: Array = await new_words(Session.items, Session.hint)
	if met.is_empty():
		_new_list.add_child(UiTheme.label(tr("results.no_new"), 30, UiTheme.INDIGO))
	for raw: Variant in met:
		_new_list.add_child(word_row(raw))
	# Leaving waits until this run is paid: Session keeps one session at a time, and a run started
	# from the maps would otherwise race the finish.
	var reply: Dictionary = await Session.finish()
	_rewards.text = rewards_text(reply)
	_again.disabled = false
	_maps.disabled = false


static func rewards_text(reply: Dictionary) -> String:
	if reply.has("error"):
		return ErrorText.describe(reply)
	var amount: int = 0
	for r: Variant in reply.get("rewards", []):
		if str(r.get("currency", "")) == "bamboo":
			amount += int(r.get("amount", 0))
	var text: String = TranslationServer.translate("results.bamboo") % amount
	if bool(reply.get("capped", false)):
		text += "\n" + TranslationServer.translate("results.capped")
	return text
