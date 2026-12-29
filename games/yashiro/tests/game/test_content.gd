extends GutTest
## Content files load and refer only to real ids.

const SHOP_ID: String = "^(tower\\.[a-z_]+|branch\\.[a-z_]+\\.b|talent\\.[a-z_]+\\.[1-3]|charm\\.[a-z_.]+|ritual\\.[a-z_]+)$"


func test_the_shipped_content_has_no_errors() -> void:
	assert_eq(Content.errors, PackedStringArray())
	assert_not_null(Rules.current)


func test_three_maps_open_one_after_another() -> void:
	assert_eq(Content.map_ids(), PackedStringArray(["bamboo_grove", "mountain_pass", "castle_town"]))
	assert_eq(Content.map("bamboo_grove")["pads"].size(), 8)
	assert_eq(Content.map("mountain_pass")["pads"].size(), 10)
	assert_eq(Content.map("castle_town")["pads"].size(), 10)
	assert_eq(Content.map("mountain_pass")["paths"].size(), 2)
	assert_true(bool(Content.map("mountain_pass")["night"]))
	assert_true(Content.map("castle_town").has("flying_path"))


func test_every_shop_id_follows_the_catalogue_naming() -> void:
	var re := RegEx.create_from_string(SHOP_ID)
	var ids: PackedStringArray = []
	for t: String in Rules.current.towers:
		var item: Variant = Rules.current.towers[t]["shop_item"]
		if item != null:
			ids.append(str(item))
		ids.append(Loadout.branch_item(t, "b"))
	for talent: String in Rules.current.talents:
		for rank: int in range(1, int(Rules.current.talents[talent]["ranks"]) + 1):
			ids.append(Loadout.talent_item(talent, rank))
	ids.append_array(PackedStringArray(Rules.current.charms.keys()))
	ids.append(str(Rules.current.rituals["saisen"]["shop_item"]))
	for id: String in ids:
		assert_not_null(re.search(id), id)
	assert_true(ids.has("tower.monk"))
	assert_true(ids.has("tower.miko"))
	assert_true(ids.has("charm.omamori.yakuyoke"))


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


func test_an_unknown_map_to_unlock_after_fails() -> void:
	var errors: PackedStringArray = _broken(func(_r: Rules, m: Dictionary) -> void: m["castle_town"]["unlock_after"] = "moon")
	assert_true(Array(errors).any(func(e: String) -> bool: return e.contains("moon")))


func test_a_wrong_shop_item_for_a_tower_fails() -> void:
	var errors: PackedStringArray = _broken(func(r: Rules, _m: Dictionary) -> void: r.towers["monk"]["shop_item"] = "monk")
	assert_false(errors.is_empty())
