extends GutTest
## Every tower, branch, ability, yokai, charm, talent and shop item has an info card that says what
## it does in English and Czech, with its numbers read from content and the task it asks.

const I18N := "res://i18n/"


func before_all() -> void:
	GameSettings.load_translations()
	TranslationServer.set_locale("en")


func _catalogue_ids() -> PackedStringArray:
	var path: String = ProjectSettings.globalize_path("res://").path_join("../../data/game-catalogs/yashiro.json")
	var doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(path))
	var out := PackedStringArray()
	for e: Variant in doc["items"]:
		out.append(str(e["id"]))
	return out


func _table() -> Dictionary:
	var out: Dictionary = {}
	for f: String in DirAccess.get_files_at(I18N):
		if not f.ends_with(".csv"):
			continue
		var file := FileAccess.open(I18N + f, FileAccess.READ)
		file.get_csv_line()
		while not file.eof_reached():
			var row: PackedStringArray = file.get_csv_line()
			if row.size() == 3:
				out[row[0]] = row
	return out


func _has_both(table: Dictionary, key: String) -> bool:
	if not table.has(key):
		return false
	var row: PackedStringArray = table[key]
	return row[1].strip_edges() != "" and row[2].strip_edges() != ""


func test_every_id_in_content_and_the_catalogue_has_a_card_in_both_languages() -> void:
	var table: Dictionary = _table()
	var cards: Array = InfoCard.all_cards(_catalogue_ids())
	assert_gt(cards.size(), 50)
	for card: Array in cards:
		for key: String in [InfoCard.name_key(card[0], card[1]), InfoCard.role_key(card[0], card[1])]:
			assert_true(_has_both(table, key), key)


func test_every_catalogue_item_opens_a_card() -> void:
	var cards: Array = InfoCard.all_cards(_catalogue_ids())
	for item_id: String in _catalogue_ids():
		var card: Array = InfoCard.catalogue_card(item_id)
		assert_true(InfoCard.KINDS.has(card[0]), item_id)
		assert_true(InfoCard._has_card(cards, card), item_id)
	assert_eq(InfoCard.catalogue_card("branch.archer.b"), [&"branch", "hamaya"])
	assert_eq(InfoCard.catalogue_card("talent.quick_mind.2"), [&"talent", "quick_mind"])
	assert_eq(InfoCard.catalogue_card("tower.monk"), [&"tower", "monk"])
	assert_eq(InfoCard.catalogue_card("charm.ofuda"), [&"charm", "charm.ofuda"])
	assert_eq(InfoCard.catalogue_card("shrine.torii"), [&"item", "shrine.torii"])


func test_every_label_a_card_writes_is_translated() -> void:
	var table: Dictionary = _table()
	for card: Array in InfoCard.all_cards(_catalogue_ids()):
		var f: Dictionary = InfoCard.facts(card[0], card[1])
		var where: String = "%s %s" % card
		assert_ne(StringName(f["art"]), &"", where + " has art")
		for n: Dictionary in f["numbers"]:
			assert_true(_has_both(table, str(n["label"])), "%s: %s" % [where, n["label"]])
			if str(n["value_key"]) != "":
				assert_true(_has_both(table, str(n["value_key"])), "%s: %s" % [where, n["value_key"]])
		assert_false((f["tasks"] as Array).is_empty(), where + " says what it asks")
		for t: Dictionary in f["tasks"]:
			assert_true(_has_both(table, str(t["task"])), "%s: %s" % [where, t["task"]])
			if str(t["when"]) != "":
				assert_true(_has_both(table, str(t["when"])), "%s: %s" % [where, t["when"]])


func test_a_tower_card_reads_its_numbers_and_tasks_from_content() -> void:
	var spec: Dictionary = Rules.current.towers["archer"]
	var f: Dictionary = InfoCard.facts(&"tower", "archer")
	var numbers: Dictionary = {}
	for n: Dictionary in f["numbers"]:
		numbers[n["label"]] = n["value"]
	assert_eq(numbers["card.num.cost"], str(int(spec["cost"])))
	assert_eq(numbers["card.num.damage"], str(int(spec["tiers"][0]["damage"])))
	assert_eq(numbers["card.num.range"], str(int(spec["tiers"][0]["range"])))
	var tasks: Dictionary = {}
	for t: Dictionary in f["tasks"]:
		tasks[t["when"]] = t["task"]
	assert_eq(tasks["card.when.build"], "card.task.recall_choice", "build: pick the word for a meaning")
	assert_eq(tasks["card.when.upgrade"], "card.task.reading_choice")
	assert_eq(tasks["card.when.branch"], "card.task.reading_typed")
	assert_eq(tasks["card.when.cast"], "card.task.reading_choice", "the archer's own task")
	assert_eq(InfoCard.facts(&"tower", "monk")["tasks"][4]["task"], "card.task.recall_typed")


func test_a_tower_shows_its_damage_type_and_cooldown_when_content_has_them() -> void:
	var r: Rules = Rules.current.duplicate_rules()
	r.towers["archer"]["damage_type"] = "physical"
	r.towers["archer"]["ability"]["cooldown"] = 30
	var f: Dictionary = InfoCard.facts(&"tower", "archer", r)
	var found: Dictionary = {}
	for n: Dictionary in f["numbers"]:
		found[n["label"]] = n
	assert_eq(found["card.num.damage_type"]["value_key"], "card.damage.physical")
	assert_eq(found["card.num.damage_type"]["icon"], &"ui.damage.physical")
	assert_eq(found["card.num.cooldown"]["value"], "30 s")


func test_a_yokai_card_shows_what_it_resists() -> void:
	var r: Rules = Rules.current.duplicate_rules()
	r.yokai["hitodama"]["resist"] = {"physical": 0.75, "spirit": 0.0, "area": 0.0}
	assert_eq(InfoCard.facts(&"yokai", "hitodama", r)["takes"], [{"type": "physical", "percent": 25}], "takes 25 % of physical damage")
	assert_eq(InfoCard.facts(&"yokai", "kitsune")["takes"], [{"type": "area", "percent": 50}])
	assert_eq(InfoCard.facts(&"yokai", "kappa")["takes"], [{"type": "spirit", "percent": 50}])
	assert_eq(InfoCard.facts(&"yokai", "tengu")["takes"], [], "resists nothing")


func test_a_yokai_card_says_what_breaking_it_asks() -> void:
	assert_eq(InfoCard.facts(&"yokai", "kappa")["tasks"], [{"when": "card.when.break", "task": "card.task.meaning_choice"}])
	assert_eq(InfoCard.facts(&"yokai", "oni")["tasks"], [{"when": "card.when.break", "task": "card.task.boss"}])
	assert_eq(InfoCard.facts(&"yokai", "hitodama")["tasks"], [{"when": "", "task": "card.task.no_shield"}])
	assert_eq(InfoCard.facts(&"yokai", "kumo")["tasks"], [{"when": "", "task": "card.task.no_shield"}], "spiderlings have no word")


func test_the_nopperabo_card_says_it_teaches_a_new_word() -> void:
	TranslationServer.set_locale("en")
	assert_string_contains(str(TranslationServer.translate(InfoCard.role_key(&"yokai", "nopperabo"))), "new word")
	TranslationServer.set_locale("cs")
	assert_string_contains(str(TranslationServer.translate(InfoCard.role_key(&"yokai", "nopperabo"))), "Nové slovo")
	TranslationServer.set_locale("en")


func test_charm_and_talent_numbers_come_from_content() -> void:
	var gakugyo: Dictionary = InfoCard.facts(&"charm", "charm.omamori.gakugyo")
	var labels: Dictionary = {}
	for n: Dictionary in gakugyo["numbers"]:
		labels[n["label"]] = n
	assert_eq(labels["card.num.where"]["value_key"], "card.where.shrine")
	assert_eq(labels["card.effect.combo_window"]["value"], "%d s" % int(Rules.current.charms["charm.omamori.gakugyo"]["effect"]["combo_window"]))
	var deep: Array = InfoCard.facts(&"talent", "deep_well")["numbers"]
	assert_eq(deep.size(), 3, "one line per rank")
	assert_eq(deep[2]["value_arg"], str(int(Rules.current.talents["deep_well"]["per_rank"]["start_spirit"]) * 3), "rank III adds up the ranks")
	var resonance: Array = InfoCard.facts(&"talent", "kanji_resonance")["numbers"]
	assert_eq(resonance[2]["value_arg"], "%d %%" % roundi(float(Rules.current.game["link_crack"][3]) * 100.0))


func test_numbers_read_as_players_read_them() -> void:
	assert_eq(InfoCard.format_number("damage", 0.2), "+20 %")
	assert_eq(InfoCard.format_number("slow", 0.3), "30 %")
	assert_eq(InfoCard.format_number("seal_seconds", 4), "4 s")
	assert_eq(InfoCard.format_number("spirit_damage", 2.0), "×2")
	assert_eq(InfoCard.format_number("rate", 1.4), "1.4")


func test_the_card_fits_every_screen() -> void:
	for screen: Vector2 in [Vector2(1920, 1080), Vector2(2400, 1080), Vector2(1920, 1440), Vector2(1280, 720)]:
		var r: Rect2 = InfoCard.card_rect(screen)
		assert_true(Rect2(Vector2.ZERO, screen).encloses(r), "%s on %s" % [r, screen])
		assert_almost_eq(r.get_center(), screen / 2.0, Vector2(0.5, 0.5))


func test_open_shows_a_card_and_close_removes_it() -> void:
	var host := Control.new()
	add_child_autofree(host)
	InfoCard.open(host, &"yokai", "kappa")
	assert_eq(host.get_child_count(), 1)
	var card: InfoCard = host.get_child(0)
	assert_eq(card.id, "kappa")
	card.close()
	await wait_process_frames(2)
	assert_eq(host.get_child_count(), 0)


func test_a_buy_action_asks_once_more_before_it_fires() -> void:
	var host := Control.new()
	add_child_autofree(host)
	var card: InfoCard = InfoCard.open_with_action(host, &"charm", "charm.ofuda", "Buy · 30", "Sure?")
	watch_signals(card)
	card._action.pressed.emit()
	assert_signal_not_emitted(card, "action_pressed", "the first tap only asks")
	assert_eq(card._action.text, "Sure?")
	card._action.pressed.emit()
	assert_signal_emitted(card, "action_pressed")
