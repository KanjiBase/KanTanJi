extends GutTest
## Content files load and refer only to real ids.

func test_the_shipped_content_has_no_errors() -> void:
	assert_eq(Content.errors, PackedStringArray())
	assert_not_null(Rules.current)


func test_six_maps_open_one_after_another() -> void:
	assert_eq(Content.map_ids(), PackedStringArray(["bamboo_grove", "mountain_pass", "castle_town",
		"festival_night", "snow_temple", "rashomon"]))
	assert_eq(Content.map("bamboo_grove")["pads"].size(), 8)
	assert_eq(Content.map("mountain_pass")["pads"].size(), 10)
	assert_eq(Content.map("castle_town")["pads"].size(), 10)
	assert_eq(Content.map("mountain_pass")["paths"].size(), 2)
	assert_true(bool(Content.map("mountain_pass")["night"]))
	assert_true(Content.map("castle_town").has("flying_path"))


## The server's catalogue is the source of shop ids. Read here, in the test: the game fetches it
## with GET /apps/yashiro/shop and never reads the repo file at runtime.
func _catalogue_ids() -> PackedStringArray:
	var path: String = ProjectSettings.globalize_path("res://").path_join("../../data/game-catalogs/yashiro.json")
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	assert_true(parsed is Dictionary, "catalogue at " + path)
	var ids := PackedStringArray()
	for entry: Variant in (parsed as Dictionary).get("items", []):
		ids.append(str((entry as Dictionary)["id"]))
	return ids


func test_every_shop_id_in_content_is_in_the_servers_catalogue() -> void:
	var ids: PackedStringArray = _catalogue_ids()
	assert_true(ids.has("offering.saisen"))
	assert_eq(Content.validate(Rules.current, Content.maps, ids), PackedStringArray())


func test_a_shop_id_missing_from_the_catalogue_fails() -> void:
	var ids: PackedStringArray = _catalogue_ids()
	var r: Rules = Rules.current.duplicate_rules()
	r.rituals["saisen"]["shop_item"] = "ritual.saisen"
	var errors: PackedStringArray = Content.validate(r, Content.maps, ids)
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("ritual.saisen")), str(errors))
	r = Rules.current.duplicate_rules()
	r.charms["charm.lucky_cat"] = {"where": "tower", "effect": {}}
	errors = Content.validate(r, Content.maps, ids)
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("charm.lucky_cat") and e.contains("catalogue")), str(errors))


func test_archer_and_onmyoji_are_free() -> void:
	assert_null(Rules.current.towers["archer"]["shop_item"])
	assert_null(Rules.current.towers["onmyoji"]["shop_item"])


func _broken(change: Callable) -> PackedStringArray:
	var r: Rules = Rules.current.duplicate_rules()
	var maps: Dictionary = Content.maps.duplicate(true)
	change.call(r, maps)
	return Content.validate(r, maps)


func test_an_unknown_tower_id_fails_loudly() -> void:
	var errors: PackedStringArray = _broken(func(r: Rules, _m: Dictionary) -> void: r.towers["ninja"] = r.towers["archer"])
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("ninja")))


func test_an_unknown_charm_id_fails_loudly() -> void:
	var errors: PackedStringArray = _broken(func(r: Rules, _m: Dictionary) -> void: r.charms["charm.lucky_cat"] = {"where": "tower", "effect": {}})
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("charm.lucky_cat")))


func test_a_missing_yokai_kind_fails_loudly() -> void:
	var errors: PackedStringArray = _broken(func(r: Rules, _m: Dictionary) -> void: r.yokai.erase("oni"))
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("oni")))


func test_a_task_the_server_cannot_ask_fails() -> void:
	var errors: PackedStringArray = _broken(func(r: Rules, _m: Dictionary) -> void: r.towers["archer"]["task"] = {"skill": "meaning", "form": "typed"})
	assert_false(errors.is_empty())


func test_a_pad_on_the_hud_strip_fails() -> void:
	var errors: PackedStringArray = _broken(func(_r: Rules, m: Dictionary) -> void: m["bamboo_grove"]["pads"][0]["y"] = 1000)
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("off the playfield")))
	errors = _broken(func(_r: Rules, m: Dictionary) -> void: m["bamboo_grove"]["pads"][0]["y"] = 40)
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("off the playfield")), "a pad so high its tower stands under the HUD")


func test_an_unknown_map_to_unlock_after_fails() -> void:
	var errors: PackedStringArray = _broken(func(_r: Rules, m: Dictionary) -> void: m["castle_town"]["unlock_after"] = "moon")
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("moon")))


func test_a_tower_without_a_damage_type_or_cooldown_fails() -> void:
	var errors: PackedStringArray = _broken(func(r: Rules, _m: Dictionary) -> void: r.towers["archer"]["damage_type"] = "fire")
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("damage_type")), str(errors))
	errors = _broken(func(r: Rules, _m: Dictionary) -> void: r.towers["archer"]["ability"].erase("cooldown"))
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("cooldown")), str(errors))


func test_a_yokai_without_resistances_fails() -> void:
	var errors: PackedStringArray = _broken(func(r: Rules, _m: Dictionary) -> void: r.yokai["kappa"].erase("resist"))
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("kappa") and e.contains("resist")), str(errors))


func test_a_boss_in_a_tutorial_wave_of_a_map_table_fails() -> void:
	var errors: PackedStringArray = _broken(func(_r: Rules, m: Dictionary) -> void: m["rashomon"]["wave_table"][1]["boss"] = true)
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("rashomon") and e.contains("tutorial")), str(errors))


func test_an_unknown_special_yokai_fails() -> void:
	var errors: PackedStringArray = _broken(func(_r: Rules, m: Dictionary) -> void: m["snow_temple"]["wave_table"][3]["specials"] = {"oni": 1})
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("special")), str(errors))


func test_a_wrong_shop_item_for_a_tower_fails() -> void:
	var errors: PackedStringArray = _broken(func(r: Rules, _m: Dictionary) -> void: r.towers["monk"]["shop_item"] = "monk")
	assert_false(errors.is_empty())
