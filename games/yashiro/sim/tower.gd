class_name Tower extends RefCounted
## One tower on a pad. Read-only for scenes; only Run changes it.

var uid: int = 0
var tower_id: String = ""
var pad_id: String = ""
var position: Vector2 = Vector2.ZERO
var tier: int = 1
var branch: String = ""
var hp: float = 1.0
var max_hp: float = 1.0
var charge: float = 0.0
## Seconds before the ability can charge again after a cast.
var cooldown_left: float = 0.0
## &"physical" or &"spirit", from towers.json.
var damage_type: StringName = &"physical"
var charms: PackedStringArray = PackedStringArray()
var ruined: bool = false
## uid of the tsuchigumo whose web slows this tower, 0 when free.
var webbed_by: int = 0
## Current combat numbers: the tier's, overlaid by the branch's at tier 3.
var stats: Dictionary = {}
var reload: float = 0.0
var special_timer: float = 0.0
var aura_damage: float = 0.0
var aura_charge: float = 0.0


func stat(key: String, default: Variant = 0.0) -> Variant:
	return stats.get(key, default)


func range_px() -> float:
	return float(stats.get("range", 0.0))
