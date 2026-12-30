class_name Rules extends RefCounted
## The balance numbers a battle reads, parsed from content/*.json by the Content autoload.
## The sim reads only this, never files, so tests and the balance script can run it headless.

static var current: Rules

var game: Dictionary = {}
var towers: Dictionary = {}
var yokai: Dictionary = {}
var charms: Dictionary = {}
var waves: Array = []
var talents: Dictionary = {}
var rituals: Dictionary = {}


func num(key: String) -> float:
	assert(game.has(key), "rules.json has no '%s'" % key)
	return float(game[key])


func tower(id: String) -> Dictionary:
	return towers.get(id, {})


func kind(id: StringName) -> Dictionary:
	return yokai.get(String(id), {})


func wave(number: int) -> Dictionary:
	if number < 1 or number > waves.size():
		return {}
	return waves[number - 1]


func charm(id: String) -> Dictionary:
	return charms.get(id, {})


func duplicate_rules() -> Rules:
	var r := Rules.new()
	r.game = game.duplicate(true)
	r.towers = towers.duplicate(true)
	r.yokai = yokai.duplicate(true)
	r.charms = charms.duplicate(true)
	r.waves = waves.duplicate(true)
	r.talents = talents.duplicate(true)
	r.rituals = rituals.duplicate(true)
	return r
