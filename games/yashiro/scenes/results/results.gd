extends Control
## After a run: the stars, the bamboo the server paid for the answers (and when the day's cap was
## reached), the words missed with their answers, and "again".

var main: Node

var _summary: Dictionary = {}
var _rewards: Label
var _again: Button
var _maps: Button


func _ready() -> void:
	UiTheme.fill_screen(self)
	UiTheme.paper(self)


func show_summary(summary: Dictionary) -> void:
	_summary = summary
	var won: bool = bool(summary.get("won", false))
	var title := UiTheme.title_label(tr("battle.won") if won else tr("battle.lost"), 120, UiTheme.VERMILION if won else UiTheme.INDIGO, 10)
	title.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	title.position = Vector2(100, 30)
	add_child(title)
	var stars := StarRow.new()
	stars.stars = int(summary.get("stars", 0))
	stars.position = Vector2(110, 210)
	stars.size = Vector2(330, 100)
	add_child(stars)
	var line := UiTheme.label(tr("results.line") % [int(summary.get("right", 0)), int(summary.get("right", 0)) + int(summary.get("wrong", 0)), int(summary.get("lives", 0))], 34, UiTheme.INK)
	line.position = Vector2(110, 330)
	add_child(line)
	var stats: Dictionary = summary.get("stats", {})
	var more := UiTheme.label(tr("results.stats") % [int(stats.get("shields_broken", 0)), int(stats.get("kills", 0)), int(stats.get("abilities_cast", 0))], 28, UiTheme.INDIGO)
	more.position = Vector2(110, 384)
	add_child(more)

	var bamboo := TextureRect.new()
	bamboo.texture = Assets.texture(&"ui.icon.bamboo")
	bamboo.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	bamboo.position = Vector2(100, 450)
	bamboo.size = Vector2(80, 80)
	add_child(bamboo)
	_rewards = UiTheme.label(tr("results.paying"), 40, UiTheme.BAMBOO)
	_rewards.position = Vector2(196, 456)
	_rewards.size = Vector2(760, 160)
	_rewards.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(_rewards)

	var missed_title := UiTheme.label(tr("results.missed"), 36, UiTheme.INK)
	missed_title.position = Vector2(1000, 60)
	add_child(missed_title)
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(1000, 120)
	scroll.size = Vector2(840, 760)
	add_child(scroll)
	var list := VBoxContainer.new()
	list.add_theme_constant_override(&"separation", 12)
	scroll.add_child(list)
	var missed: Array = summary.get("missed", [])
	if missed.is_empty():
		list.add_child(UiTheme.label(tr("results.none_missed"), 32, UiTheme.BAMBOO))
	for raw: Variant in missed:
		list.add_child(_word_row(raw))

	_again = UiTheme.button(tr("results.again"), 44)
	_again.disabled = true
	_again.position = Vector2(100, 920)
	_again.size = Vector2(380, 110)
	_again.pressed.connect(func() -> void:
		_again.disabled = true
		main.play(str(_summary.get("map_id", "bamboo_grove"))))
	add_child(_again)
	_maps = UiTheme.button(tr("results.maps"), 36)
	UiTheme.secondary_button(_maps)
	_maps.disabled = true
	_maps.position = Vector2(520, 920)
	_maps.size = Vector2(320, 110)
	_maps.pressed.connect(func() -> void: main.go_maps())
	add_child(_maps)
	_record(summary)
	_finish()


func _word_row(raw: Dictionary) -> Control:
	var row := PanelContainer.new()
	var box := HBoxContainer.new()
	box.add_theme_constant_override(&"separation", 24)
	row.add_child(box)
	var surface := UiTheme.brush_label(str(raw.get("surface", "")), 60, UiTheme.INK)
	surface.custom_minimum_size = Vector2(260, 0)
	box.add_child(surface)
	var text := VBoxContainer.new()
	text.add_child(UiTheme.label(str(raw.get("reading", "")), 34, UiTheme.VERMILION))
	text.add_child(UiTheme.label(str(raw.get("meaning", "")), 30, UiTheme.INK))
	box.add_child(text)
	return row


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
