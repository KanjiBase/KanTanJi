extends GutTest
## What the shop and the save add to a run.


func test_a_new_player_has_the_free_towers_and_their_a_branches() -> void:
	var l: Loadout = Loadout.from_owned({})
	assert_eq(l.towers, PackedStringArray(["archer", "onmyoji"]))
	assert_true(l.has_branch("archer", "a"))
	assert_false(l.has_branch("archer", "b"))
	assert_eq(l.talent("deep_well"), 0)
	assert_eq(l.charm_slots(), 2)


func test_bought_towers_and_branches_unlock() -> void:
	var l: Loadout = Loadout.from_owned({"tower.monk": 1, "branch.monk.b": 1, "branch.archer.b": 1})
	assert_true(l.has_tower("monk"))
	assert_false(l.has_tower("miko"))
	assert_true(l.has_branch("monk", "b"))
	assert_true(l.has_branch("archer", "b"))


func test_a_branch_without_its_tower_does_nothing() -> void:
	var l: Loadout = Loadout.from_owned({"branch.miko.b": 1})
	assert_false(l.has_tower("miko"))
	assert_false(l.has_branch("miko", "b"))


func test_talent_rank_is_the_highest_rank_owned() -> void:
	var l: Loadout = Loadout.from_owned({"talent.quick_mind.1": 1, "talent.quick_mind.2": 1, "talent.long_dawn.1": 1})
	assert_eq(l.talent("quick_mind"), 2)
	assert_eq(l.talent("long_dawn"), 1)


func test_shrine_keeper_opens_a_third_charm_slot() -> void:
	assert_eq(Loadout.from_owned({"talent.shrine_keeper.1": 1}).charm_slots(), 3)


func test_choosing_charms_respects_slots_and_what_is_owned() -> void:
	var owned: Dictionary = {"charm.ofuda": 2, "charm.omiki": 1, "charm.morijio": 1}
	var l: Loadout = Loadout.from_owned(owned)
	assert_eq(l.choose_charm("charm.omamori.hissho", owned), "not_owned")
	assert_eq(l.choose_charm("charm.nope", owned), "unknown")
	assert_eq(l.choose_charm("charm.ofuda", owned), "")
	assert_eq(l.choose_charm("charm.ofuda", owned), "")
	assert_eq(l.choose_charm("charm.omiki", owned), "no_slot")
	assert_eq(l.charms, PackedStringArray(["charm.ofuda", "charm.ofuda"]))


func test_owned_counts_come_from_the_shop_catalogue() -> void:
	var catalogue: Dictionary = {"items": [{"id": "tower.monk", "owned": 1}, {"id": "charm.ofuda", "owned": 3}], "balances": []}
	assert_eq(Loadout.owned_from_catalogue(catalogue), {"tower.monk": 1, "charm.ofuda": 3})


func test_full_owns_everything() -> void:
	var l: Loadout = Loadout.full()
	assert_eq(l.towers.size(), 4)
	assert_eq(l.talent("kanji_resonance"), 3)
	assert_eq(l.talent("shrine_keeper"), 1)
	assert_true(l.has_branch("miko", "b"))
