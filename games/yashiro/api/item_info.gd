class_name ItemInfo
extends RefCounted
## One item of a game session: what the game may draw from it without learning its answer
## (docs/ext-api.md "Traits of a session item"). Built by Session, read by the sim.

var item: String = ""
## new, learning, known, faded or often_missed.
var standing: String = ""
## noun, verb, adjective or other.
var kind: String = "other"
## 1–5, earlier lessons lower.
var level: int = 1
## Opaque ids, one per kanji, random per session: shared ids mean a shared kanji.
var families: PackedStringArray = PackedStringArray()


static func from_dict(data: Dictionary) -> ItemInfo:
	var info := ItemInfo.new()
	info.item = str(data.get("item", ""))
	info.standing = str(data.get("standing", ""))
	var traits: Variant = data.get("traits")
	if traits is Dictionary:
		info.kind = str(traits.get("kind", info.kind))
		info.level = int(traits.get("level", info.level))
		info.families = PackedStringArray(traits.get("families", []))
	return info
