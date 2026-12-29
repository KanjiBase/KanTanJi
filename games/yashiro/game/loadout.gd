class_name Loadout extends RefCounted
## What the shop and the save add to one run: towers and branches unlocked, talent ranks,
## the charms taken along, and the free rituals (saisen, omikuji, ema).

const BASE_CHARM_SLOTS: int = 2

## Tower ids the player may build.
var towers: PackedStringArray = PackedStringArray()
## tower id → branches unlocked ("a" with the tower, "b" from the shop).
var branches: Dictionary = {}
## talent id → rank (0 when not owned).
var talents: Dictionary = {}
## Charm ids taken into this run, one entry per copy.
var charms: PackedStringArray = PackedStringArray()
var saisen: bool = false
## Omikuji fortune id from content/rituals.json, "" when none or tied to the rack.
var fortune: String = ""
## Ema wish id from content/rituals.json, "" when none.
var wish: String = ""


## The loadout of someone who owns `owned` (shop item id → count, as the catalogue's `owned`).
static func from_owned(owned: Dictionary, rules: Rules = null) -> Loadout:
	var r: Rules = rules if rules != null else Rules.current
	var l := Loadout.new()
	for tower_id: String in r.towers:
		var spec: Dictionary = r.towers[tower_id]
		var shop_item: Variant = spec.get("shop_item")
		if shop_item == null or int(owned.get(str(shop_item), 0)) > 0:
			l.towers.append(tower_id)
			var unlocked: PackedStringArray = ["a"]
			if int(owned.get(branch_item(tower_id, "b"), 0)) > 0:
				unlocked.append("b")
			l.branches[tower_id] = unlocked
	for talent_id: String in r.talents:
		var ranks: int = int(r.talents[talent_id]["ranks"])
		var rank: int = 0
		for n: int in range(1, ranks + 1):
			if int(owned.get(talent_item(talent_id, n), 0)) > 0:
				rank = n
		l.talents[talent_id] = rank
	return l


## Everything unlocked and every talent at full rank: dev scenes and the balance ceiling.
static func full(rules: Rules = null) -> Loadout:
	var r: Rules = rules if rules != null else Rules.current
	var owned: Dictionary = {}
	for tower_id: String in r.towers:
		var shop_item: Variant = r.towers[tower_id].get("shop_item")
		if shop_item != null:
			owned[str(shop_item)] = 1
		owned[branch_item(tower_id, "b")] = 1
	for talent_id: String in r.talents:
		for n: int in range(1, int(r.talents[talent_id]["ranks"]) + 1):
			owned[talent_item(talent_id, n)] = 1
	return from_owned(owned, r)


## shop item id → owned count, from `GET /apps/yashiro/shop`.
static func owned_from_catalogue(catalogue: Dictionary) -> Dictionary:
	var owned: Dictionary = {}
	for entry: Variant in catalogue.get("items", []):
		var d: Dictionary = entry
		owned[str(d.get("id", ""))] = int(d.get("owned", 0))
	return owned


static func branch_item(tower_id: String, branch: String) -> String:
	return "branch.%s.%s" % [tower_id, branch]


static func talent_item(talent_id: String, rank: int) -> String:
	return "talent.%s.%d" % [talent_id, rank]


func has_tower(tower_id: String) -> bool:
	return towers.has(tower_id)


func has_branch(tower_id: String, branch: String) -> bool:
	var unlocked: PackedStringArray = branches.get(tower_id, PackedStringArray())
	return unlocked.has(branch)


func talent(talent_id: String) -> int:
	return int(talents.get(talent_id, 0))


func charm_slots() -> int:
	return BASE_CHARM_SLOTS + talent("shrine_keeper")


## Takes one copy of a charm into the run. "" on success, else a reason key.
func choose_charm(charm_id: String, owned: Dictionary, rules: Rules = null) -> String:
	var r: Rules = rules if rules != null else Rules.current
	if not r.charms.has(charm_id):
		return "unknown"
	if charms.size() >= charm_slots():
		return "no_slot"
	if charms.count(charm_id) >= int(owned.get(charm_id, 0)):
		return "not_owned"
	charms.append(charm_id)
	return ""
