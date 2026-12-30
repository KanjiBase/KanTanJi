extends Node
## Autoload `Content`: reads content/*.json once, checks every id and number the sim relies on,
## and installs the result as `Rules.current`. A content mistake is an error at startup, not a
## crash mid-battle; tests assert `errors` is empty.

const DIR: String = "res://content/"
const SCREEN: Vector2 = Vector2(1920, 1080)
## Pads stay off the HUD strip along the bottom of the screen (120 px) with room for their art.
const PAD_MAX_Y: float = 900.0
## A tower stands about 100 px above its pad: higher up it would reach under the HUD's top strip.
const PAD_MIN_Y: float = 100.0
const TOWER_IDS: PackedStringArray = ["archer", "onmyoji", "monk", "miko"]
const KINDS: PackedStringArray = [
	"kappa", "tengu", "kitsune", "hitodama", "nopperabo", "oni", "kamaitachi", "tsuchigumo",
	"yurei", "rokurokubi", "karakasa", "nurikabe", "jorogumo", "kumo",
]
const BOSS_KINDS: PackedStringArray = ["oni", "tsuchigumo", "jorogumo"]
## Kinds a wave's special slots may turn a word into (not bosses, not wordless spiderlings).
const SPECIAL_KINDS: PackedStringArray = ["yurei", "rokurokubi", "karakasa", "nurikabe", "kamaitachi"]
const DAMAGE_TYPES: PackedStringArray = ["physical", "spirit"]
const CHARM_IDS: PackedStringArray = [
	"charm.omamori.yakuyoke", "charm.omamori.hissho", "charm.omamori.gakugyo", "charm.ofuda",
	"charm.shimenawa", "charm.morijio", "charm.omiki", "charm.suzu", "charm.kaeshi_fuda",
	"charm.kitsune_men",
]
const TALENT_IDS: PackedStringArray = ["deep_well", "sacred_ground", "quick_mind", "kanji_resonance", "long_dawn", "shrine_keeper"]
const CHARM_PLACES: PackedStringArray = ["tower", "shrine", "yokai", "path", "pad", "wave"]
const ABILITY_EFFECTS: PackedStringArray = ["push", "bind_area", "bind_leading", "sun"]
## The (skill, form) pairs the server can ask (docs/ext-api.md "Questions").
const TASKS: Array[String] = ["meaning/choice", "reading/choice", "reading/typed", "recall/choice", "recall/typed"]
const RULE_KEYS: PackedStringArray = [
	"start_spirit", "start_lives", "shield_cut", "combo_steps", "combo_window",
	"link_crack", "stars", "wave_clear_spirit", "missed_extra_layers", "rebuild_cost_factor",
	"repair_cost_factor", "answer_charge", "passive_charge", "gold_break_mult", "ward_regrow_seconds",
	"swift_speed", "night_hidden_damage", "splitting", "wrong_cooldown", "no_question_cost_mult",
	"focus_max", "focus_regen_seconds", "focus_combo_regen_seconds", "focus_combo_at",
	"call_bonus_base", "call_bonus_per_wave", "question_time_scale", "calm_time_scale",
]
const WAVE_COUNT: int = 8

var rules: Rules
var maps: Dictionary = {}
var errors: PackedStringArray = PackedStringArray()


func _init() -> void:
	load_all()


func load_all() -> void:
	errors = PackedStringArray()
	rules = Rules.new()
	rules.game = _read(DIR + "rules.json")
	rules.towers = _read(DIR + "towers.json")
	rules.yokai = _read(DIR + "yokai.json")
	rules.charms = _read(DIR + "charms.json")
	rules.talents = _read(DIR + "talents.json")
	rules.rituals = _read(DIR + "rituals.json")
	rules.waves = _read(DIR + "waves.json").get("waves", [])
	maps = {}
	for file: String in DirAccess.get_files_at(DIR + "maps"):
		if file.ends_with(".json"):
			maps[file.get_basename()] = _read(DIR + "maps/" + file)
	errors.append_array(validate(rules, maps))
	for e: String in errors:
		push_error("content: " + e)
	Rules.current = rules


func map(id: String) -> Dictionary:
	return maps.get(id, {})


## Map ids in the order they open (each after the one it names in unlock_after).
func map_ids() -> PackedStringArray:
	var out := PackedStringArray()
	var previous: Variant = null
	for _n: int in maps.size():
		for id: String in maps:
			if maps[id].get("unlock_after") == previous and not out.has(id):
				out.append(id)
				previous = id
				break
	return out


func _read(path: String) -> Dictionary:
	var text: String = FileAccess.get_file_as_string(path)
	if text == "":
		errors.append("%s is missing or empty" % path)
		return {}
	var parsed: Variant = JSON.parse_string(text)
	if not parsed is Dictionary:
		errors.append("%s is not a JSON object" % path)
		return {}
	return parsed


## `catalogue_ids`, when given, are the server catalogue's item ids (data/game-catalogs/yashiro.json);
## every shop id the content names must be one of them. The game does not have the file, so only
## tests pass it.
static func validate(r: Rules, all_maps: Dictionary, catalogue_ids: PackedStringArray = PackedStringArray()) -> PackedStringArray:
	var e := PackedStringArray()
	if not catalogue_ids.is_empty():
		for id: String in shop_ids(r):
			if not catalogue_ids.has(id):
				e.append("'%s' is not in the server catalogue" % id)
	for key: String in RULE_KEYS:
		if not r.game.has(key):
			e.append("rules.json: missing '%s'" % key)
	if r.game.has("combo_steps") and (r.game["combo_steps"] as Array).size() != 4:
		e.append("rules.json: combo_steps needs 4 steps")
	if r.game.has("link_crack") and (r.game["link_crack"] as Array).size() != int(r.talents.get("kanji_resonance", {}).get("ranks", 3)) + 1:
		e.append("rules.json: link_crack needs one value per kanji_resonance rank plus the base")
	_check_ids(e, "towers.json", r.towers.keys(), TOWER_IDS)
	for id: String in r.towers:
		_check_tower(e, id, r.towers[id])
	_check_ids(e, "yokai.json", r.yokai.keys(), KINDS)
	for kind: String in r.yokai:
		_check_kind(e, kind, r.yokai[kind])
	_check_ids(e, "charms.json", r.charms.keys(), CHARM_IDS)
	for id: String in r.charms:
		var c: Dictionary = r.charms[id]
		if not CHARM_PLACES.has(str(c.get("where", ""))):
			e.append("charms.json: %s has no valid 'where'" % id)
		if not c.get("effect") is Dictionary:
			e.append("charms.json: %s has no effect" % id)
	_check_ids(e, "talents.json", r.talents.keys(), TALENT_IDS)
	for id: String in r.talents:
		if int(r.talents[id].get("ranks", 0)) < 1 or not r.talents[id].get("per_rank") is Dictionary:
			e.append("talents.json: %s needs ranks and per_rank" % id)
	for key: String in ["saisen", "omikuji", "ema"]:
		if not r.rituals.has(key):
			e.append("rituals.json: missing '%s'" % key)
	_check_waves(e, "waves.json", r.waves)
	for id: String in all_maps:
		_check_map(e, id, all_maps[id], all_maps, r)
	return e


static func _check_waves(e: PackedStringArray, where: String, waves: Array) -> void:
	if waves.size() != WAVE_COUNT:
		e.append("%s: needs %d waves, has %d" % [where, WAVE_COUNT, waves.size()])
	for i: int in waves.size():
		var w: Dictionary = waves[i]
		for key: String in ["words", "spacing", "hp_scale"]:
			if not w.has(key):
				e.append("%s: wave %d misses '%s'" % [where, i + 1, key])
		for m: String in w.get("modifiers", {}):
			if not m in ["warded", "swift", "splitting"]:
				e.append("%s: wave %d has unknown modifier '%s'" % [where, i + 1, m])
		# The first two waves teach the game: no boss on any map.
		if i < 2 and (int(w.get("max_bosses", 1)) > 0 or bool(w.get("boss", false))):
			e.append("%s: wave %d is a tutorial wave and may not bring a boss" % [where, i + 1])
		if w.has("boss_kind") and not BOSS_KINDS.has(str(w["boss_kind"])):
			e.append("%s: wave %d boss_kind must be a boss kind" % [where, i + 1])
		var specials: Variant = w.get("specials", {})
		if not specials is Dictionary:
			e.append("%s: wave %d specials must be {kind: count}" % [where, i + 1])
			continue
		for kind: String in specials:
			if not SPECIAL_KINDS.has(kind):
				e.append("%s: wave %d has unknown special '%s'" % [where, i + 1, kind])


## Every shop item id the content refers to: tower unlocks, second branches, talent ranks, charms
## and the saisen offering.
static func shop_ids(r: Rules) -> PackedStringArray:
	var ids := PackedStringArray()
	for tower_id: String in r.towers:
		var item: Variant = r.towers[tower_id].get("shop_item")
		if item != null:
			ids.append(str(item))
		ids.append(Loadout.branch_item(tower_id, "b"))
	for talent_id: String in r.talents:
		for rank: int in range(1, int(r.talents[talent_id].get("ranks", 0)) + 1):
			ids.append(Loadout.talent_item(talent_id, rank))
	for charm_id: String in r.charms:
		ids.append(charm_id)
	if r.rituals.get("saisen") is Dictionary:
		ids.append(str(r.rituals["saisen"].get("shop_item", "")))
	return ids


static func _check_ids(e: PackedStringArray, file: String, have: Array, want: PackedStringArray) -> void:
	for id: Variant in have:
		if not want.has(str(id)):
			e.append("%s: unknown id '%s'" % [file, id])
	for id: String in want:
		if not have.has(id):
			e.append("%s: missing '%s'" % [file, id])


static func _check_tower(e: PackedStringArray, id: String, t: Dictionary) -> void:
	for key: String in ["cost", "cost_growth", "damage_type", "hp", "projectile", "task", "tiers", "branches", "ability"]:
		if not t.has(key):
			e.append("towers.json: %s misses '%s'" % [id, key])
			return
	if not DAMAGE_TYPES.has(str(t["damage_type"])):
		e.append("towers.json: %s damage_type must be physical or spirit" % id)
	var task: Dictionary = t["task"]
	if not TASKS.has("%s/%s" % [task.get("skill", ""), task.get("form", "")]):
		e.append("towers.json: %s has a task the server cannot ask" % id)
	var shop_item: Variant = t.get("shop_item")
	if shop_item != null and str(shop_item) != "tower." + id:
		e.append("towers.json: %s shop_item must be null or 'tower.%s'" % [id, id])
	var tiers: Array = t["tiers"]
	if tiers.size() != 2:
		e.append("towers.json: %s needs tiers 1 and 2 (tier 3 is a branch)" % id)
	for tier: Variant in tiers:
		for key: String in ["damage", "rate", "range", "upgrade_cost"]:
			if not (tier as Dictionary).has(key):
				e.append("towers.json: %s tier misses '%s'" % [id, key])
	for b: String in ["a", "b"]:
		var branch: Dictionary = t["branches"].get(b, {})
		for key: String in ["id", "damage", "rate", "range", "upgrade_cost"]:
			if not branch.has(key):
				e.append("towers.json: %s branch %s misses '%s'" % [id, b, key])
	var ability: Dictionary = t["ability"]
	for key: String in ["id", "effect", "status", "seconds", "charge_per_answer", "cooldown"]:
		if not ability.has(key):
			e.append("towers.json: %s ability misses '%s'" % [id, key])
	if not ABILITY_EFFECTS.has(str(ability.get("effect", ""))):
		e.append("towers.json: %s ability has an unknown effect" % id)


static func _check_kind(e: PackedStringArray, kind: String, k: Dictionary) -> void:
	for key: String in ["hp_base", "hp_per_level", "speed", "shield_layers", "resist", "lives", "kill_spirit", "break_spirit"]:
		if not k.has(key):
			e.append("yokai.json: %s misses '%s'" % [kind, key])
	var resist: Dictionary = k.get("resist", {})
	for key: String in ["physical", "spirit", "area"]:
		if not resist.has(key) or float(resist[key]) < 0.0 or float(resist[key]) > 1.0:
			e.append("yokai.json: %s resist needs '%s' in 0..1" % [kind, key])
	var traits: Dictionary = k.get("traits", {})
	var needs: Dictionary = {
		"kitsune": "illusion", "oni": "club", "kamaitachi": "slash", "tsuchigumo": "web",
		"yurei": "phase", "rokurokubi": "neck", "karakasa": "hop", "nurikabe": "wall", "jorogumo": "brood",
	}
	if needs.has(kind) and not traits.has(needs[kind]):
		e.append("yokai.json: %s needs trait '%s'" % [kind, needs[kind]])
	if kind == "hitodama" and not k.has("swarm"):
		e.append("yokai.json: hitodama needs 'swarm'")


static func _check_map(e: PackedStringArray, id: String, m: Dictionary, all_maps: Dictionary, r: Rules) -> void:
	if str(m.get("id", "")) != id:
		e.append("maps/%s.json: id must be '%s'" % [id, id])
	var paths: Array = m.get("paths", [])
	if paths.is_empty():
		e.append("maps/%s.json: no paths" % id)
	for p: Variant in paths:
		if (p as Array).size() < 2:
			e.append("maps/%s.json: a path needs at least 2 points" % id)
	for key: String in ["spawn_paths"]:
		for i: Variant in m.get(key, []):
			if int(i) < 0 or int(i) >= paths.size():
				e.append("maps/%s.json: %s refers to path %s" % [id, key, i])
	if m.has("flying_path") and (int(m["flying_path"]) < 0 or int(m["flying_path"]) >= paths.size()):
		e.append("maps/%s.json: flying_path refers to a missing path" % id)
	var pads: Array = m.get("pads", [])
	if pads.size() < 8 or pads.size() > 10:
		e.append("maps/%s.json: needs 8–10 pads, has %d" % [id, pads.size()])
	var seen: Dictionary = {}
	for pad: Variant in pads:
		var d: Dictionary = pad
		var pid: String = str(d.get("id", ""))
		if pid == "" or seen.has(pid):
			e.append("maps/%s.json: pad id '%s' empty or repeated" % [id, pid])
		seen[pid] = true
		var x: float = float(d.get("x", -1))
		var y: float = float(d.get("y", -1))
		if x < 0.0 or x > SCREEN.x or y < PAD_MIN_Y or y > PAD_MAX_Y:
			e.append("maps/%s.json: pad %s is off the playfield" % [id, pid])
	var after: Variant = m.get("unlock_after")
	if after != null and not all_maps.has(str(after)):
		e.append("maps/%s.json: unlock_after names unknown map '%s'" % [id, after])
	if int(m.get("waves", 0)) < 1 or int(m.get("waves", 0)) > r.waves.size():
		e.append("maps/%s.json: waves must be 1..%d" % [id, r.waves.size()])
	if m.has("final_boss") and not BOSS_KINDS.has(str(m["final_boss"])):
		e.append("maps/%s.json: final_boss must be a boss kind" % id)
	if m.has("final_boss_layers") and (int(m["final_boss_layers"]) < 1 or int(m["final_boss_layers"]) > 3):
		e.append("maps/%s.json: final_boss_layers must be 1..3" % id)
	if m.has("wave_table"):
		_check_waves(e, "maps/%s.json wave_table" % id, m["wave_table"])
	for patch: Variant in m.get("ice", []):
		var d: Dictionary = patch
		if int(d.get("path", -1)) < 0 or int(d.get("path", -1)) >= paths.size() or float(d.get("to", 0)) <= float(d.get("from", 0)):
			e.append("maps/%s.json: an ice patch needs a path and from < to" % id)
	for key: String in ["fireworks", "blizzard"]:
		if m.has(key) and float((m[key] as Dictionary).get("every", 0)) <= 0.0:
			e.append("maps/%s.json: %s needs 'every' and 'seconds'" % [id, key])
