extends GutTest
## Every UI string exists in English and Czech, and every key the scenes ask for is in the table.

const STRINGS := "res://i18n/strings.csv"
const SCENES := "res://scenes/"
## Keys built at run time from data ids: prefix → the ids it is used with.
const DYNAMIC: Dictionary = {
	"tower.": ["archer", "onmyoji", "monk", "miko"],
	"yokai.": ["kappa", "tengu", "kitsune", "hitodama", "nopperabo", "oni", "kamaitachi", "tsuchigumo"],
	"battle.map.": ["bamboo_grove", "mountain_pass", "castle_town"],
	"maps.kanji.": ["bamboo_grove", "mountain_pass", "castle_town"],
}


## Every scene table: strings.csv and each builder's own CSV under i18n/ (client.csv is the api's).
func _table() -> Dictionary:
	var out: Dictionary = {}
	for name: String in DirAccess.get_files_at("res://i18n/"):
		if not name.ends_with(".csv") or name == "client.csv":
			continue
		var file := FileAccess.open("res://i18n/" + name, FileAccess.READ)
		var header: PackedStringArray = file.get_csv_line()
		assert_eq(header, PackedStringArray(["keys", "en", "cs"]), name)
		while not file.eof_reached():
			var row: PackedStringArray = file.get_csv_line()
			if row.size() == 1 and row[0] == "":
				continue
			assert_false(out.has(row[0]), "%s in %s is in one table only" % [row[0], name])
			out[row[0]] = row
	return out


func test_every_key_has_english_and_czech() -> void:
	var table: Dictionary = _table()
	assert_gt(table.size(), 50)
	for key: String in table:
		var row: PackedStringArray = table[key]
		assert_eq(row.size(), 3, key)
		if row.size() == 3:
			assert_ne(row[1].strip_edges(), "", key + " has English")
			assert_ne(row[2].strip_edges(), "", key + " has Czech")
			assert_eq(row[1].count("%"), row[2].count("%"), key + " has the same placeholders in both")


func test_every_key_the_scenes_use_is_in_the_table() -> void:
	var table: Dictionary = _table()
	var used: Dictionary = {}
	var re := RegEx.create_from_string("(?:tr|translate)\\(\"([a-z0-9_.]+)\"\\)")
	for path: String in _scripts(SCENES):
		for m: RegExMatch in re.search_all(FileAccess.get_file_as_string(path)):
			used[m.get_string(1)] = path
	assert_gt(used.size(), 40)
	for key: String in used:
		assert_true(table.has(key), "%s (used in %s)" % [key, used[key]])


func test_keys_made_from_content_ids_exist() -> void:
	var table: Dictionary = _table()
	for prefix: String in DYNAMIC:
		for id: String in DYNAMIC[prefix]:
			assert_true(table.has(prefix + id), prefix + id)
	for tower_id: String in Rules.current.towers:
		var spec: Dictionary = Rules.current.towers[tower_id]
		assert_true(table.has("ability." + str(spec["ability"]["id"])), "ability of " + tower_id)
		for b: String in spec["branches"]:
			assert_true(table.has("branch." + str(spec["branches"][b]["id"])), "branch %s of %s" % [b, tower_id])
	for key: String in ["q.meaning", "q.reading", "q.recall", "q.reading_typed", "q.recall_typed"]:
		assert_true(table.has(key), key)


func test_every_refusal_reason_of_the_run_reads_as_a_sentence() -> void:
	var table: Dictionary = _table()
	var re := RegEx.create_from_string("return \"([a-z_]+)\"")
	for path: String in ["res://sim/run.gd"]:
		for m: RegExMatch in re.search_all(FileAccess.get_file_as_string(path)):
			assert_true(table.has("reason." + m.get_string(1)), "reason." + m.get_string(1))
	assert_true(table.has("reason.no_word"), "BattleActions' own reason")


func test_both_languages_load_and_differ() -> void:
	GameSettings.load_translations()
	var en: Translation = load("res://i18n/strings.en.translation")
	var cs: Translation = load("res://i18n/strings.cs.translation")
	assert_eq(en.get_message(&"title.play"), &"Play")
	assert_eq(cs.get_message(&"title.play"), &"Hrát")


func test_the_language_defaults_to_the_systems_when_we_have_it() -> void:
	assert_eq(GameSettings.default_language("cs"), "cs")
	assert_eq(GameSettings.default_language("en"), "en")
	assert_eq(GameSettings.default_language("ja"), "en")


func _scripts(dir: String) -> PackedStringArray:
	var out := PackedStringArray()
	for f: String in DirAccess.get_files_at(dir):
		if f.ends_with(".gd"):
			out.append(dir + f)
	for d: String in DirAccess.get_directories_at(dir):
		out.append_array(_scripts(dir + d + "/"))
	return out
