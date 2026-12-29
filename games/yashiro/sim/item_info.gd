class_name ItemInfo extends RefCounted
## One item of the run's game session, with the traits a game may draw from (docs/ext-api.md "Traits").

const STANDINGS: PackedStringArray = ["new", "learning", "known", "faded", "often_missed"]
const KINDS: PackedStringArray = ["noun", "verb", "adjective", "other"]

var item: String = ""
var standing: String = "learning"
var kind: String = "other"
var level: int = 1
var families: PackedStringArray = PackedStringArray()


static func make(item_id: String, item_standing: String, word_kind: String = "other", word_level: int = 1,
		word_families: PackedStringArray = PackedStringArray()) -> ItemInfo:
	var info := ItemInfo.new()
	info.item = item_id
	info.standing = item_standing
	info.kind = word_kind
	info.level = clampi(word_level, 1, 5)
	info.families = word_families
	return info


## From one entry of `POST /sessions` → `items`.
static func from_session(entry: Dictionary) -> ItemInfo:
	# A session started before traits existed sends null.
	var raw: Variant = entry.get("traits")
	var traits: Dictionary = raw if raw is Dictionary else {}
	var fams := PackedStringArray()
	for f: Variant in traits.get("families", []):
		fams.append(str(f))
	return make(str(entry.get("item", "")), str(entry.get("standing", "learning")),
		str(traits.get("kind", "other")), int(traits.get("level", 1)), fams)


func shares_family(other: ItemInfo) -> String:
	for f: String in families:
		if other.families.has(f):
			return f
	return ""
