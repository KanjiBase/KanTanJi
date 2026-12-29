extends GutTest
## What the player sets up at the shrine reaches the next run and is kept in the save: charms
## within the slots and as far as owned, omikuji once a day (a bad one can be tied to the rack),
## the ema wish, and a saisen that is used by one run.

const ShrineScreen := preload("res://scenes/shrine/shrine.gd")
const DAY: String = "2026-12-29"

var _real_data: Dictionary
var _real_path: String


func before_each() -> void:
	_real_data = SaveGame.data
	_real_path = SaveGame.local_path
	SaveGame.local_path = "user://test_shrine_save.json"
	SaveGame.data = {}


func after_each() -> void:
	SaveGame.data = _real_data
	SaveGame.local_path = _real_path
	DirAccess.remove_absolute("user://test_shrine_save.json")


func _rng(seed_value: int) -> RandomNumberGenerator:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	return rng


func test_charms_fit_the_slots_and_what_is_owned() -> void:
	var s := ShrineState.new()
	var owned: Dictionary = {"charm.ofuda": 2, "charm.omiki": 1}
	assert_eq(s.take_charm("charm.ofuda", owned, 2), "")
	assert_eq(s.take_charm("charm.omiki", owned, 2), "")
	assert_eq(s.take_charm("charm.ofuda", owned, 2), "no_slot", "two slots without the shrine keeper")
	assert_eq(s.take_charm("charm.ofuda", owned, 3), "", "a third with it")
	assert_eq(s.take_charm("charm.ofuda", owned, 4), "not_owned", "only as many copies as owned")
	assert_eq(s.take_charm("charm.shimenawa", owned, 4), "not_owned")
	s.put_back(0)
	assert_eq(s.charms, PackedStringArray(["charm.omiki", "charm.ofuda"]))


func test_the_shrine_keeper_talent_opens_a_third_slot() -> void:
	assert_eq(Loadout.from_owned({}).charm_slots(), 2)
	assert_eq(Loadout.from_owned({"talent.shrine_keeper.1": 1}).charm_slots(), 3)


func test_the_loadout_takes_only_charms_still_owned() -> void:
	var s := ShrineState.new()
	s.charms = PackedStringArray(["charm.ofuda", "charm.omiki"])
	var l: Loadout = s.loadout_for({"charm.ofuda": 1}, DAY)
	assert_eq(l.charms, PackedStringArray(["charm.ofuda"]))
	assert_eq(s.charms, PackedStringArray(["charm.ofuda"]), "the one used up is dropped from the list")


func test_omikuji_is_drawn_once_a_day() -> void:
	var s := ShrineState.new()
	assert_true(s.can_draw(DAY))
	var fortune: String = s.draw(DAY, _rng(3))
	assert_true((Rules.current.rituals["omikuji"] as Dictionary).has(fortune))
	assert_false(s.can_draw(DAY), "once a day")
	assert_eq(s.draw(DAY, _rng(4)), "", "a second draw the same day gives nothing")
	assert_eq(s.fortune, fortune)
	assert_true(s.can_draw("2026-12-30"), "again tomorrow")


func test_todays_fortune_goes_to_one_run() -> void:
	var s := ShrineState.new()
	s.draw(DAY, _rng(1))
	var l: Loadout = s.loadout_for({}, DAY)
	assert_eq(l.fortune, s.fortune)
	s.run_started(l)
	assert_eq(s.loadout_for({}, DAY).fortune, "", "spent by the run")
	var stale := ShrineState.new()
	stale.omikuji_day = "2026-12-28"
	stale.fortune = "daikichi"
	assert_eq(stale.loadout_for({}, DAY).fortune, "", "yesterday's fortune is gone")


func test_a_bad_fortune_can_be_tied_to_the_rack() -> void:
	var s := ShrineState.new()
	s.omikuji_day = DAY
	s.fortune = "kichi"
	assert_eq(s.tie(), "not_bad", "only a bad fortune is tied")
	s.fortune = "kyo"
	assert_true(ShrineState.is_bad("kyo"))
	assert_eq(s.tie(), "")
	assert_eq(s.loadout_for({}, DAY).fortune, "", "a tied fortune has no effect")


func test_saisen_and_wish_reach_the_run() -> void:
	var s := ShrineState.new()
	s.saisen = true
	s.wish = "cast_5"
	var l: Loadout = s.loadout_for({}, DAY)
	assert_true(l.saisen)
	assert_eq(l.wish, "cast_5")
	s.run_started(l)
	assert_false(s.saisen, "one saisen pays for one run")
	assert_eq(s.wish, "cast_5", "the wish stays until changed")
	s.wish = "no_such_wish"
	assert_eq(s.loadout_for({}, DAY).wish, "")


func test_the_state_is_kept_in_the_save() -> void:
	var s := ShrineState.new()
	s.charms = PackedStringArray(["charm.ofuda"])
	s.wish = "break_15"
	s.saisen = true
	s.draw(DAY, _rng(2))
	s.store()
	assert_true(SaveGame.dirty)
	var back := ShrineState.current()
	assert_eq(back.charms, s.charms)
	assert_eq(back.wish, "break_15")
	assert_true(back.saisen)
	assert_eq(back.fortune, s.fortune)
	assert_eq(back.omikuji_day, DAY)
	var on_disk: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(SaveGame.local_path))
	assert_eq(on_disk["data"]["shrine"]["wish"], "break_15", "written to the file at once")


func test_the_shelf_sorts_the_catalogue_by_section() -> void:
	var cat: Dictionary = {"items": [{"id": "tower.monk"}, {"id": "charm.ofuda"}, {"id": "talent.deep_well.1"}, {"id": "shrine.torii"}, {"id": "offering.saisen"}, {"id": "skin.archer.autumn"}, {"id": "branch.archer.b"}]}
	assert_eq(ShrineScreen.section_items(cat, "towers").size(), 1)
	assert_eq(ShrineScreen.section_items(cat, "charms"), [{"id": "charm.ofuda"}])
	assert_eq(ShrineScreen.section_items(cat, "shrine"), [{"id": "shrine.torii"}], "the saisen is a ritual, not on the shelf")
	var all: int = 0
	for s: String in ShrineScreen.SECTIONS:
		all += ShrineScreen.section_items(cat, s).size()
	assert_eq(all, 6)


## A shelf tile shows its short line whole, never cut off with "…", in both languages.
func test_every_shelf_tiles_short_line_fits_whole_in_both_languages() -> void:
	GameSettings.load_translations()
	var catalogue: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://scenes/dev/shop_catalogue.json"))
	var ids := PackedStringArray()
	for s: String in ShrineScreen.SECTIONS:
		if s == "talents":
			continue
		for raw: Variant in ShrineScreen.section_items(catalogue, s):
			ids.append(str(raw["id"]))
	assert_gt(ids.size(), 10)
	for lang: String in ["en", "cs"]:
		TranslationServer.set_locale(lang)
		for id: String in ids:
			var card: Array = InfoCard.catalogue_card(id)
			var facts: Dictionary = InfoCard.facts(card[0], card[1])
			assert_true(UiTheme.text_fits_box(tr(facts["role"]), ShrineScreen.TILE_ROLE_BOX, ShrineScreen.TILE_ROLE_SMALLEST, ShrineScreen.TILE_ROLE_SPACING),
				"%s %s: %s" % [lang, id, tr(facts["role"])])
			assert_true(UiTheme.text_fits(tr(facts["name"]), ShrineScreen.TILE.x - 28.0, 1, 18), "%s %s name" % [lang, id])
	TranslationServer.set_locale("en")
	assert_lte(ShrineScreen.TILE_ROLE_Y + ShrineScreen.TILE_ROLE_BOX.y, 304.0, "the line ends above the price")


func test_what_can_be_bought() -> void:
	var monk: Dictionary = {"id": "tower.monk", "kind": "permanent", "requires": [], "max_stack": 1}
	assert_eq(ShrineScreen.buy_block(monk, {}), "")
	assert_eq(ShrineScreen.buy_block(monk, {"tower.monk": 1}), "owned")
	var nio: Dictionary = {"id": "branch.monk.b", "kind": "permanent", "requires": ["tower.monk"], "max_stack": 1}
	assert_eq(ShrineScreen.buy_block(nio, {}), "needs")
	var ofuda: Dictionary = {"id": "charm.ofuda", "kind": "consumable", "requires": [], "max_stack": 9}
	assert_eq(ShrineScreen.buy_block(ofuda, {"charm.ofuda": 8}), "")
	assert_eq(ShrineScreen.buy_block(ofuda, {"charm.ofuda": 9}), "full")


func test_charms_taken_into_a_run_are_used_up_on_the_server() -> void:
	var offline := OfflineTransport.new(3)
	offline.balance = 500
	var api: Node = autofree(preload("res://api/api.gd").new())
	api.transport = offline
	api.base_url = OfflineMode.BASE_URL
	api.token = "offline"
	var shop: Node = autofree(preload("res://api/shop.gd").new())
	shop.api = api
	shop.pending_path = "user://test_shrine_pending.json"
	await shop.buy("charm.ofuda")
	var l := Loadout.new()
	l.charms = PackedStringArray(["charm.ofuda", "charm.omiki"])
	await preload("res://scenes/main.gd").use_charms(l, shop)
	assert_eq(l.charms, PackedStringArray(["charm.ofuda"]), "a charm the server would not spend stays home")
	var owned: Dictionary = Loadout.owned_from_catalogue(offline.catalogue())
	assert_eq(int(owned["charm.ofuda"]), 0, "the one taken along is used up")
	DirAccess.remove_absolute("user://test_shrine_pending.json")
