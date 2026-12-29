class_name Yokai extends RefCounted
## One yokai on the board. Read-only for scenes; only Run changes it.

const BOSSES: Array[StringName] = [&"oni", &"tsuchigumo"]
const SPIRITS: Array[StringName] = [&"hitodama"]

var uid: int = 0
var item: String = ""
var kind: StringName = &"kappa"
var path_index: int = 0
var distance: float = 0.0
var position: Vector2 = Vector2.ZERO
var hp: float = 1.0
var max_hp: float = 1.0
var shield_layers: int = 0
var cracked: float = 0.0
var statuses: Dictionary = {}
var gold: bool = false
var illusion: bool = false
var hidden: bool = false
var modifiers: PackedStringArray = PackedStringArray()
var speed: float = 60.0
var lives_cost: int = 1
var kill_spirit: int = 0
var dead: bool = false
var leads: bool = false
var timers: Dictionary = {}
var slashed: Dictionary = {}
var illusions_made: int = 0
var slow_factor: float = 0.0
var crossed_ropes: int = 0


func is_boss() -> bool:
	return BOSSES.has(kind)


func is_spirit() -> bool:
	return illusion or SPIRITS.has(kind)


func has_status(status: String) -> bool:
	return float(statuses.get(status, 0.0)) > 0.0


func held() -> bool:
	return has_status("stun") or has_status("bound") or has_status("sealed")
