class_name Run extends RefCounted
## One battle: the rules of DESIGN.md, stepped at a fixed rate. Deterministic for a seed.
## Commands are called by the scene only after the matching question was answered right.
## Prepare waits for start_wave(); building, upgrading and repairing happen only then.

const STEP: float = 1.0 / 30.0
const COMBO_SPOTS: int = 4

var phase: StringName = &"prepare"
## The wave being prepared or fought, 1-based.
var wave: int = 0
var waves_total: int = 0
var lives: int = 0
var max_lives: int = 0
var spirit: int = 0
var combo: float = 1.0
var yokai: Array[Yokai] = []
var towers: Array[Tower] = []
var time: float = 0.0
var stars: int = 0
var map_id: String = ""
## Charm id → copies (or ofuda uses) still in hand, placed with place_charm.
var charms_left: Dictionary = {}
var stats: Dictionary = {
	"shields_broken": 0, "towers_lost": 0, "abilities_cast": 0, "kills": 0, "leaked": 0,
	"right": 0, "wrong": 0, "spirit_earned": 0,
}
## Item → questions asked about it this session (asked_about). Pass it to Tasks.for_action.
var asked: Dictionary = {}
## Focus charges for shield breaks; fractional while one regenerates.
var focus: float = 0.0
var focus_max: int = 0
## Seconds left of the festival's fireworks (hidden yokai revealed) and of a blizzard (range cut).
var fireworks_left: float = 0.0
var blizzard_left: float = 0.0

var _rules: Rules
var _loadout: Loadout
var _rng: RandomNumberGenerator
var _map: Dictionary = {}
var _paths: Array[PackedVector2Array] = []
var _lengths: PackedFloat32Array = PackedFloat32Array()
var _pads: Dictionary = {}
var _night: bool = false
var _items: Dictionary = {}
var _item_list: Array[ItemInfo] = []
var _plans: Array[PackedStringArray] = []
var _waves: Array = []
var _missed: PackedStringArray = PackedStringArray()
## The missed words the composed wave was built with (a reroll keeps them).
var _composed_missed: PackedStringArray = PackedStringArray()
var _missed_in_run: Dictionary = {}
var _queue: Array[Dictionary] = []
var _wave_clock: float = 0.0
var _events: Array[Dictionary] = []
var _cooldowns: Dictionary = {}
var _combo_step: int = 0
var _since_right: float = INF
var _combo_window: float = 15.0
var _next_uid: int = 1
var _ropes: Array[Dictionary] = []
var _salt: Array[Vector2] = []
var _omiki_ready: bool = false
var _double_damage: float = 0.0
var _spirit_mult: float = 1.0
var _speed_mult: float = 1.0
var _charge_mult: float = 1.0
var _link_crack: float = 0.5
var _focus_regen: float = 8.0
var _focus_regen_combo: float = 6.0
var _revive_lives: int = 0
var _ice: Array[Dictionary] = []
var _event_clock: float = 0.0


static func create(map: Dictionary, items: Array[ItemInfo], loadout: Loadout, rng_seed: int, rules: Rules = null) -> Run:
	var run := Run.new()
	run._setup(map, items, loadout, rng_seed, rules if rules != null else Rules.current)
	return run


func _setup(map: Dictionary, items: Array[ItemInfo], loadout: Loadout, rng_seed: int, rules: Rules) -> void:
	assert(rules != null, "Rules.current is not loaded (Content autoload)")
	_rules = rules
	_loadout = loadout
	_rng = RandomNumberGenerator.new()
	_rng.seed = rng_seed
	_map = map
	map_id = str(map.get("id", ""))
	_night = bool(map.get("night", false))
	for raw_path: Variant in map["paths"]:
		var pts := PackedVector2Array()
		for p: Variant in raw_path:
			pts.append(Vector2(float(p[0]), float(p[1])))
		_paths.append(pts)
		var length: float = 0.0
		for i: int in range(1, pts.size()):
			length += pts[i - 1].distance_to(pts[i])
		_lengths.append(length)
	for pad: Variant in map["pads"]:
		_pads[str(pad["id"])] = Vector2(float(pad["x"]), float(pad["y"]))
	for info: ItemInfo in items:
		_items[info.item] = info
		_item_list.append(info)
	_waves = Spawner.waves_for(map, rules)
	waves_total = mini(int(map.get("waves", _waves.size())), _waves.size())
	_plans = Spawner.plan(_item_list, rules, _rng, map)
	for patch: Variant in map.get("ice", []):
		_ice.append(patch)

	max_lives = int(rules.num("start_lives")) + loadout.talent("sacred_ground") * int(_talent_value("sacred_ground", "lives"))
	lives = max_lives
	var start: float = rules.num("start_spirit") + loadout.talent("deep_well") * _talent_value("deep_well", "start_spirit")
	if loadout.saisen:
		start += float(rules.rituals["saisen"]["spirit"])
	spirit = int(start)
	_charge_mult = 1.0 + loadout.talent("quick_mind") * _talent_value("quick_mind", "charge")
	var cracks: Array = rules.game["link_crack"]
	_link_crack = float(cracks[clampi(loadout.talent("kanji_resonance"), 0, cracks.size() - 1)])
	var quicker: float = loadout.talent("long_dawn") * _talent_value("long_dawn", "focus_regen")
	_focus_regen = rules.num("focus_regen_seconds") - quicker
	_focus_regen_combo = rules.num("focus_combo_regen_seconds") - quicker
	focus_max = int(rules.num("focus_max"))
	_combo_window = rules.num("combo_window")
	if loadout.fortune != "":
		var fortune: Dictionary = rules.rituals["omikuji"][loadout.fortune]
		_spirit_mult = 1.0 + float(fortune.get("spirit", 0.0))
		_speed_mult = 1.0 + float(fortune.get("yokai_speed", 0.0))
	for charm_id: String in loadout.charms:
		var spec: Dictionary = rules.charm(charm_id)
		var effect: Dictionary = spec["effect"]
		match str(spec["where"]):
			"shrine":
				if effect.has("combo_window"):
					_combo_window = float(effect["combo_window"])
				if effect.has("below"):
					_omiki_ready = true
				if effect.has("revive_lives"):
					_revive_lives = int(effect["revive_lives"])
				if effect.has("focus"):
					focus_max += int(effect["focus"])
			"yokai":
				charms_left[charm_id] = int(charms_left.get(charm_id, 0)) + int(effect["uses"])
			"wave":
				charms_left[charm_id] = int(charms_left.get(charm_id, 0)) + int(effect["rerolls"])
			_:
				charms_left[charm_id] = int(charms_left.get(charm_id, 0)) + 1
	focus = float(focus_max)
	_begin_prepare(1)


func _talent_value(talent_id: String, key: String) -> float:
	return float(_rules.talents[talent_id]["per_rank"][key])


# --- stepping -----------------------------------------------------------------------------------

func step() -> Array[Dictionary]:
	if phase == &"won" or phase == &"lost":
		return _flush()
	var dt: float = STEP
	time += dt
	for key: String in _cooldowns.keys():
		_cooldowns[key] = float(_cooldowns[key]) - dt
		if float(_cooldowns[key]) <= 0.0:
			_cooldowns.erase(key)
	_since_right += dt
	if _combo_step > 0 and _since_right > _combo_window:
		_set_combo(0)
	_double_damage = maxf(0.0, _double_damage - dt)
	_regen_focus(dt)
	for t: Tower in towers:
		t.cooldown_left = maxf(0.0, t.cooldown_left - dt)

	if phase == &"wave":
		_wave_clock += dt
		_map_events(dt)
		while not _queue.is_empty() and float(_queue[0]["time"]) <= _wave_clock:
			_spawn(_queue.pop_front())
		_move_yokai(dt)
		_yokai_attacks(dt)
		for t: Tower in towers:
			_tower_act(t, dt)
		_remove_dead()
		if phase == &"wave" and _queue.is_empty() and yokai.is_empty():
			_wave_cleared()
	return _flush()


func _flush() -> Array[Dictionary]:
	var out: Array[Dictionary] = _events
	_events = []
	return out


func _emit(type: String, fields: Dictionary = {}) -> void:
	var e: Dictionary = fields.duplicate()
	e["type"] = type
	_events.append(e)


func _begin_prepare(number: int) -> void:
	wave = number
	phase = &"prepare"
	# Composed now, not at wave start, so the preview cards are the yokai that will come. No shield
	# can be missed while preparing (the board is empty), so only a reroll changes the wave after this.
	_compose(number)
	_emit("wave_prepare", {"wave": wave, "preview": preview()})


func _compose(number: int) -> void:
	_composed_missed = _missed
	_queue = Spawner.compose(number, _plans[number - 1], _composed_missed, _items, _rules, _map, _rng)
	_missed = PackedStringArray()
	_fit_queue_to_budget()


## One card per word of the coming (or current) wave's spawn list, in spawn order:
## {kind, item, layers, count} — count is the bodies (a hitodama swarm has several).
func preview() -> Array:
	var cards: Array = []
	var index: Dictionary = {}
	for entry: Dictionary in _queue:
		var item: String = str(entry["item"])
		if index.has(item):
			cards[int(index[item])]["count"] += 1
			continue
		index[item] = cards.size()
		cards.append({"kind": entry["kind"], "item": item, "layers": int(entry["layers"]), "count": 1})
	return cards


func _begin_wave() -> void:
	phase = &"wave"
	_wave_clock = 0.0
	_event_clock = 0.0
	_emit("wave_start", {"wave": wave})


## Ends Prepare: the composed wave starts to spawn. Prepare has no timer.
func start_wave() -> String:
	if phase == &"won" or phase == &"lost":
		return "over"
	if phase != &"prepare":
		return "not_prepare"
	_begin_wave()
	return ""


## Once every yokai of the wave is on the board, starts the next wave at once (no Prepare) for
## bonus spirit: call_bonus_base + call_bonus_per_wave × the called wave's number.
func call_next_wave() -> String:
	var reason: String = can_call_next_wave()
	if reason != "":
		return reason
	var bonus: int = call_bonus()
	wave += 1
	_compose(wave)
	_add_spirit(bonus)
	_emit("wave_called", {"wave": wave, "bonus": bonus})
	_begin_wave()
	return ""


## The spirit call_next_wave() pays now: for the wave after the running one.
func call_bonus() -> int:
	return int(_rules.num("call_bonus_base") + _rules.num("call_bonus_per_wave") * (wave + 1))


## "" when call_next_wave() would start the next wave now.
func can_call_next_wave() -> String:
	if phase == &"won" or phase == &"lost":
		return "over"
	if phase != &"wave":
		return "not_wave"
	if wave >= waves_total:
		return "last_wave"
	if not _queue.is_empty():
		return "spawning"
	return ""


# --- focus --------------------------------------------------------------------------------------

## Uses one focus charge. The scene calls it when it asks a break (or boss) question, right or wrong.
func spend_focus() -> String:
	if phase != &"prepare" and phase != &"wave":
		return "over"
	if focus < 1.0:
		return "no_focus"
	focus -= 1.0
	_emit("focus", {"value": focus, "max": focus_max})
	return ""


## Seconds until the next whole charge; 0 when focus is full or a charge is ready.
func focus_ready_in() -> float:
	if focus >= 1.0 or focus >= float(focus_max):
		return 0.0
	return (1.0 - focus) * _focus_regen_now()


func _focus_regen_now() -> float:
	return _focus_regen_combo if combo >= _rules.num("focus_combo_at") else _focus_regen


func _regen_focus(dt: float) -> void:
	if focus >= float(focus_max):
		return
	var before: int = floori(focus)
	focus = minf(float(focus_max), focus + dt / _focus_regen_now())
	if floori(focus) != before:
		_emit("focus", {"value": focus, "max": focus_max})


# --- map events ---------------------------------------------------------------------------------

## The festival's fireworks and the snowy temple's blizzards, on the wave's clock.
func _map_events(dt: float) -> void:
	fireworks_left = maxf(0.0, fireworks_left - dt)
	blizzard_left = maxf(0.0, blizzard_left - dt)
	var before: float = _event_clock
	_event_clock += dt
	var fireworks: Dictionary = _map.get("fireworks", {})
	if not fireworks.is_empty() and _crossed(before, _event_clock, fireworks):
		fireworks_left = float(fireworks["seconds"])
		_emit("fireworks", {"seconds": fireworks_left})
	var blizzard: Dictionary = _map.get("blizzard", {})
	if not blizzard.is_empty() and (blizzard.get("waves", []) as Array).has(float(wave)) and _crossed(before, _event_clock, blizzard):
		blizzard_left = float(blizzard["seconds"])
		_emit("blizzard", {"seconds": blizzard_left, "range_cut": float(blizzard["range_cut"])})


## Whether a periodic event (`first` seconds into the wave, then every `every`) falls in (from, to].
static func _crossed(from: float, to: float, spec: Dictionary) -> bool:
	var first: float = float(spec.get("first", spec["every"]))
	var every: float = float(spec["every"])
	if to < first:
		return false
	var n_to: int = floori((to - first) / every)
	if from < first:
		return true
	return floori((from - first) / every) != n_to


func _wave_cleared() -> void:
	_add_spirit(int(_rules.num("wave_clear_spirit")))
	for t: Tower in towers:
		if not t.ruined and int(t.stat("heal_per_wave", 0)) > 0 and lives < max_lives:
			lives = mini(max_lives, lives + int(t.stat("heal_per_wave", 0)))
			_emit("healed", {"lives": lives, "by_tower": t.uid})
	_emit("wave_cleared", {"wave": wave})
	if wave >= waves_total:
		phase = &"won"
		var thresholds: Dictionary = _rules.game["stars"]
		stars = 1
		if lives >= int(thresholds["three"]):
			stars = 3
		elif lives >= int(thresholds["two"]):
			stars = 2
		_emit("won", {"stars": stars})
	else:
		_begin_prepare(wave + 1)


func _spawn(entry: Dictionary) -> Yokai:
	var y := Yokai.new()
	y.uid = _take_uid()
	y.item = str(entry["item"])
	y.kind = entry["kind"]
	y.path_index = int(entry["path_index"])
	y.hp = float(entry["hp"])
	y.max_hp = y.hp
	y.shield_layers = int(entry["layers"])
	y.gold = bool(entry["gold"])
	y.modifiers = entry["modifiers"]
	y.speed = float(entry["speed"])
	y.lives_cost = int(entry["lives"])
	y.kill_spirit = int(entry["kill_spirit"])
	y.leads = bool(entry["leads"])
	y.distance = float(entry.get("distance", 0.0))
	y.illusion = bool(entry.get("illusion", false))
	y.hidden = _night and (y.kind == &"kitsune" or y.kind == &"hitodama")
	var kspec: Dictionary = _rules.kind(y.kind)
	y.resist = kspec.get("resist", {})
	var traits: Dictionary = kspec.get("traits", {})
	if traits.has("phase") and not y.illusion:
		y.phase_left = int(traits["phase"]["passes"])
	y.position = path_position(y.distance, y.path_index)
	yokai.append(y)
	_emit("spawn", {"uid": y.uid})
	_fit_shields(y)
	return y


# --- the question budget ------------------------------------------------------------------------
# The server takes Tasks.MAX_PER_ITEM questions about a word per session. A shield layer is broken
# only by a question about its word, so no yokai may carry more layers than its word has questions
# left: past that the shield could never be broken and answering would stop being the way through.

## Counts a question asked about the item. The scene calls it for every question it asks the server.
func asked_about(item: String) -> void:
	asked[item] = int(asked.get(item, 0)) + 1


## A question counted by asked_about that the server never issued.
func unasked(item: String) -> void:
	asked[item] = maxi(0, int(asked.get(item, 0)) - 1)


func questions_left(item: String) -> int:
	return maxi(0, Tasks.MAX_PER_ITEM - int(asked.get(item, 0)))


## Shield layers the word still has to lose: on the board, in the composed wave not yet spawned,
## and in the planned waves after it (estimated from the word's own yokai kind; a word missed in
## this wave returns in the next with an extra layer).
func layers_ahead(item: String) -> int:
	var info: ItemInfo = _items.get(item)
	if info == null:
		return 0
	var total: int = 0
	for y: Yokai in yokai:
		if not y.dead and y.item == item:
			total += y.shield_layers
	for entry: Dictionary in _queue:
		if str(entry["item"]) == item:
			total += int(entry["layers"])
	var returning: bool = _missed.has(item)
	for w: int in range(wave + 1, waves_total + 1):
		var back: bool = returning and w == wave + 1
		if back or planned_words(w).has(item):
			total += Spawner.expected_layers(info, _missed_in_run.has(item), _rules)
			if back:
				total += int(_rules.num("missed_extra_layers"))
	return total


func _fit_queue_to_budget() -> void:
	var left: Dictionary = {}
	for entry: Dictionary in _queue:
		var item: String = str(entry["item"])
		if item == "":
			continue
		var budget: int = int(left.get(item, questions_left(item)))
		entry["layers"] = mini(int(entry["layers"]), budget)
		left[item] = budget - int(entry["layers"])


## Trims shields to the questions their words have left. `only` limits it to one yokai (a spawn,
## a regrown shield): trimming the others then could take a layer whose question is still open.
func _fit_shields(only: Yokai = null) -> void:
	if only != null:
		if only.item == "" or only.shield_layers <= 0:
			return
		var budget: int = questions_left(only.item)
		for y: Yokai in yokai:
			if y != only and not y.dead and y.item == only.item:
				budget -= y.shield_layers
		_trim_shield(only, maxi(0, budget))
		return
	var left: Dictionary = {}
	for y: Yokai in yokai:
		if y.dead or y.item == "" or y.shield_layers <= 0:
			continue
		var budget: int = int(left.get(y.item, questions_left(y.item)))
		_trim_shield(y, budget)
		left[y.item] = budget - y.shield_layers


func _trim_shield(y: Yokai, budget: int) -> void:
	if y.shield_layers <= budget:
		return
	y.shield_layers = budget
	_emit("shield_spent", {"uid": y.uid, "layers_left": y.shield_layers})
	if y.shield_layers == 0:
		_release_webs(y.uid)


func _take_uid() -> int:
	var uid: int = _next_uid
	_next_uid += 1
	return uid


# --- yokai --------------------------------------------------------------------------------------

func _move_yokai(dt: float) -> void:
	var before: Dictionary = {}
	for y: Yokai in yokai:
		before[y.uid] = y.distance
	for y: Yokai in yokai:
		if y.dead:
			continue
		for s: String in y.statuses.keys():
			y.statuses[s] = float(y.statuses[s]) - dt
			if float(y.statuses[s]) <= 0.0:
				y.statuses.erase(s)
		for k: String in y.timers.keys():
			y.timers[k] = float(y.timers[k]) - dt
		var traits: Dictionary = _rules.kind(y.kind).get("traits", {})
		if y.has_status("push"):
			y.distance = maxf(0.0, y.distance - y.speed * dt)
		elif not y.held() and not (y.threat_target != 0 and traits.has("neck")):
			y.distance += y.speed * _speed_factor(y) * dt
			if traits.has("hop") and float(y.timers.get("hop", 0.0)) <= 0.0:
				y.timers["hop"] = float(traits["hop"]["every"])
				y.distance += float(traits["hop"]["distance"])
				_emit("hopped", {"uid": y.uid})
	_hold_behind_walls(before)
	for y: Yokai in yokai:
		if y.dead:
			continue
		y.position = path_position(y.distance, y.path_index)
		if y.modifiers.has("warded") and y.timers.has("regrow") and float(y.timers["regrow"]) <= 0.0:
			y.timers.erase("regrow")
			# A layer the word has no question left for does not grow back.
			if y.shield_layers > 0 and y.shield_layers < questions_left(y.item):
				y.shield_layers += 1
				_emit("shield_regrown", {"uid": y.uid, "layers": y.shield_layers})
		if y.distance >= _lengths[y.path_index]:
			_leak(y)


func _speed_factor(y: Yokai) -> float:
	var factor: float = _speed_mult
	if y.has_status("slow"):
		factor *= 1.0 - y.slow_factor
	for rope: Dictionary in _ropes:
		if int(rope["path_index"]) == y.path_index and y.distance >= float(rope["distance"]):
			factor *= 1.0 - float(rope["slow"])
	for patch: Dictionary in _ice:
		if int(patch["path"]) == y.path_index and y.distance >= float(patch["from"]) and y.distance <= float(patch["to"]):
			factor *= 1.0 - float(patch["slow"])
	return factor


## A nurikabe blocks its path: a yokai that was behind it stays behind it.
func _hold_behind_walls(before: Dictionary) -> void:
	for wall: Yokai in yokai:
		if wall.dead or not _rules.kind(wall.kind).get("traits", {}).has("wall"):
			continue
		var gap: float = float(_rules.kind(wall.kind)["traits"]["wall"]["gap"])
		var line: float = wall.distance - gap
		for y: Yokai in yokai:
			if y == wall or y.dead or y.path_index != wall.path_index:
				continue
			var was: float = float(before.get(y.uid, y.distance))
			if was <= float(before.get(wall.uid, wall.distance)) and y.distance > line:
				y.distance = maxf(minf(was, y.distance), line)


func _leak(y: Yokai) -> void:
	y.dead = true
	_cancel_threat(y)
	var cost: int = 0 if y.illusion else y.lives_cost
	lives = maxi(0, lives - cost)
	stats["leaked"] = int(stats["leaked"]) + 1
	_emit("leaked", {"uid": y.uid, "lives_left": lives, "kind": y.kind, "wave": wave})
	_release_webs(y.uid)
	if _omiki_ready and lives > 0 and lives < int(_omiki_spec()["below"]):
		_omiki_ready = false
		lives = mini(max_lives, lives + int(_omiki_spec()["lives"]))
		_emit("charm_used", {"charm": "charm.omiki", "lives": lives})
	if lives <= 0 and _revive_lives > 0:
		lives = mini(max_lives, _revive_lives)
		_revive_lives = 0
		_emit("revived", {"lives": lives})
	if lives <= 0 and phase != &"lost":
		phase = &"lost"
		_emit("lost", {})


func _omiki_spec() -> Dictionary:
	return _rules.charm("charm.omiki")["effect"]


func _yokai_attacks(dt: float) -> void:
	for y: Yokai in yokai.duplicate():
		if y.dead or y.illusion:
			continue
		var traits: Dictionary = _rules.kind(y.kind).get("traits", {})
		if y.threat_target != 0:
			_wind_up(y, dt)
		for striker: String in ["club", "neck"]:
			if traits.has(striker) and y.threat_target == 0 and not y.held() and float(y.timers.get(striker, 0.0)) <= 0.0:
				var strike: Dictionary = traits[striker]
				var target: Tower = _nearest_tower(y.position, float(strike["range"]), [])
				if target != null:
					y.timers[striker] = float(strike["windup"]) + float(strike["interval"])
					y.threat_target = target.uid
					y.threat_left = float(strike["windup"])
					y.threat_damage = float(strike["damage"])
					_emit("tower_threat", {"tower_uid": target.uid, "by_uid": y.uid, "seconds": y.threat_left})
		if traits.has("slash"):
			var slash: Dictionary = traits["slash"]
			_warn_of_slashes(y, slash)
			for t: Tower in towers:
				if not t.ruined and not y.slashed.has(t.uid) and t.position.distance_to(y.position) <= float(slash["range"]):
					y.slashed[t.uid] = true
					_hit_tower(t, float(slash["damage"]), y.uid)
		if traits.has("brood"):
			_brood(y, traits["brood"])
		if traits.has("web") and y.shield_layers > 0:
			var web: Dictionary = traits["web"]
			if float(y.timers.get("web", 0.0)) <= 0.0:
				y.timers["web"] = float(web["interval"])
				var skip: Array[Tower] = []
				for t: Tower in towers:
					if t.webbed_by != 0:
						skip.append(t)
				for n: int in int(web["count"]):
					var t: Tower = _nearest_tower(y.position, float(web["range"]), skip)
					if t == null:
						break
					t.webbed_by = y.uid
					skip.append(t)
					_emit("tower_webbed", {"tower_uid": t.uid, "by_uid": y.uid})


## A strike announced by tower_threat lands when its wind-up ends. Holding the yokai (stun, bind,
## seal) in the meantime calls it off: the warning is there so the player can do exactly that.
func _wind_up(y: Yokai, dt: float) -> void:
	if y.held():
		_cancel_threat(y)
		return
	y.threat_left -= dt
	if y.threat_left > 0.0:
		return
	var t: Tower = find_tower(y.threat_target)
	y.threat_target = 0
	if t != null and not t.ruined:
		_hit_tower(t, y.threat_damage, y.uid)


func _cancel_threat(y: Yokai) -> void:
	if y.threat_target == 0:
		return
	_emit("threat_cancelled", {"tower_uid": y.threat_target, "by_uid": y.uid})
	y.threat_target = 0


## A kamaitachi's slash is warned of once per tower, when its path brings it within reach in the
## next `warn` seconds.
func _warn_of_slashes(y: Yokai, slash: Dictionary) -> void:
	var warn: float = float(slash["warn"])
	var reach: float = float(slash["range"])
	for t: Tower in towers:
		if t.ruined or y.slashed.has(t.uid) or y.warned.has(t.uid):
			continue
		var ahead: float = 0.0
		while ahead <= warn:
			var at: Vector2 = path_position(y.distance + y.speed * _speed_mult * ahead, y.path_index)
			if at.distance_to(t.position) <= reach:
				y.warned[t.uid] = true
				_emit("tower_threat", {"tower_uid": t.uid, "by_uid": y.uid, "seconds": ahead})
				break
			ahead += 0.25


## Jorōgumo lays spiderlings behind her: no shield, no word.
func _brood(y: Yokai, brood: Dictionary) -> void:
	if y.held() or float(y.timers.get("brood", 0.0)) > 0.0 or y.brood_made >= int(brood["max"]):
		return
	y.timers["brood"] = float(brood["every"])
	var kspec: Dictionary = _rules.kind(&"kumo")
	var hp_scale: float = float(_wave_spec().get("hp_scale", 1.0))
	for n: int in int(brood["count"]):
		if y.brood_made >= int(brood["max"]):
			break
		y.brood_made += 1
		_spawn({
			"item": "", "kind": &"kumo", "path_index": y.path_index,
			"hp": float(kspec["hp_base"]) * hp_scale, "layers": 0, "gold": false,
			"modifiers": PackedStringArray(), "speed": float(kspec["speed"]), "lives": int(kspec["lives"]),
			"kill_spirit": int(kspec["kill_spirit"]), "leads": false, "distance": maxf(0.0, y.distance - 15.0 * (n + 1)),
		})


func _wave_spec() -> Dictionary:
	if wave < 1 or wave > _waves.size():
		return {}
	return _waves[wave - 1]


func _nearest_tower(from: Vector2, within: float, skip: Array[Tower]) -> Tower:
	var best: Tower = null
	var best_d: float = within
	for t: Tower in towers:
		if t.ruined or skip.has(t):
			continue
		var d: float = t.position.distance_to(from)
		if d <= best_d:
			best = t
			best_d = d
	return best


func _hit_tower(t: Tower, damage: float, by_uid: int) -> void:
	t.hp -= damage
	_emit("tower_hit", {"tower_uid": t.uid, "damage": damage, "by_uid": by_uid})
	if t.hp > 0.0:
		return
	var ward: String = "charm.omamori.yakuyoke"
	if t.charms.has(ward):
		t.charms.remove_at(t.charms.find(ward))
		t.hp = t.max_hp
		_emit("tower_destroyed", {"tower_uid": t.uid, "saved_by": ward})
		return
	t.hp = 0.0
	t.ruined = true
	t.charge = 0.0
	t.webbed_by = 0
	t.charms = PackedStringArray()
	stats["towers_lost"] = int(stats["towers_lost"]) + 1
	_emit("tower_destroyed", {"tower_uid": t.uid, "saved_by": ""})
	_refresh_auras()


func _release_webs(spider_uid: int) -> void:
	for t: Tower in towers:
		if t.webbed_by == spider_uid:
			t.webbed_by = 0
			_emit("tower_unwebbed", {"tower_uid": t.uid})


# --- towers -------------------------------------------------------------------------------------

func _tower_act(t: Tower, dt: float) -> void:
	if t.ruined:
		return
	if t.cooldown_left <= 0.0:
		var passive: float = _rules.num("passive_charge") + t.aura_charge
		t.charge = minf(1.0, t.charge + passive * _charge_mult * dt)
	var stun_every: float = float(t.stat("stun_every", 0.0))
	if stun_every > 0.0:
		t.special_timer -= dt
		if t.special_timer <= 0.0:
			var stunned: Array[Yokai] = _in_range(t.position, float(t.stat("stun_radius", t.range_px())) * _range_factor())
			if not stunned.is_empty():
				t.special_timer = stun_every
				for y: Yokai in stunned:
					_add_status(y, "stun", float(t.stat("stun_seconds", 1.0)))
				_emit("ability", {"tower_uid": t.uid, "ability": "bonsho_toll"})
	var rate: float = float(t.stat("rate", 1.0))
	if t.webbed_by != 0:
		rate *= float(_web_rate())
	t.reload -= dt * rate
	if t.reload > 0.0:
		return
	var targets: Array[Yokai] = _targets(t.position, reach(t), int(t.stat("targets", 1)))
	if targets.is_empty():
		t.reload = 0.0
		return
	t.reload += 1.0
	for target: Yokai in targets:
		_fire(t, target)


## The tower's range now: a blizzard cuts it.
func reach(t: Tower) -> float:
	return t.range_px() * _range_factor()


func _range_factor() -> float:
	if blizzard_left <= 0.0:
		return 1.0
	return 1.0 - float((_map.get("blizzard", {}) as Dictionary).get("range_cut", 0.0))


func _web_rate() -> float:
	return float(_rules.kind(&"tsuchigumo")["traits"]["web"]["rate_mult"])


func _fire(t: Tower, target: Yokai) -> void:
	_emit("shot", {"tower_uid": t.uid, "target_uid": target.uid, "projectile": str(_rules.tower(t.tower_id)["projectile"])})
	var damage: float = float(t.stat("damage", 0.0))
	var splash: float = float(t.stat("splash", 0.0))
	var victims: Array[Yokai] = [target]
	if splash > 0.0:
		victims = _in_range(target.position, splash)
		if not victims.has(target):
			victims.append(target)
	for v: Yokai in victims:
		_damage(v, damage, t, splash > 0.0)
		if float(t.stat("stun", 0.0)) > 0.0:
			_add_status(v, "stun", float(t.stat("stun", 0.0)))
		if float(t.stat("slow", 0.0)) > 0.0:
			v.slow_factor = maxf(v.slow_factor if v.has_status("slow") else 0.0, float(t.stat("slow", 0.0)))
			_add_status(v, "slow", float(t.stat("slow_seconds", 1.0)))
	var chain: int = int(t.stat("chain", 0))
	if chain > 0:
		var info: ItemInfo = _items.get(target.item)
		var jumped: int = 0
		for other: Yokai in yokai.duplicate():
			if jumped >= chain:
				break
			if other == target or other.dead or info == null or not _items.has(other.item):
				continue
			if other.position.distance_to(target.position) > float(t.stat("chain_range", 0.0)):
				continue
			if info.shares_family(_items[other.item]) != "":
				jumped += 1
				_emit("shot", {"tower_uid": t.uid, "target_uid": other.uid, "projectile": "lightning"})
				_damage(other, damage, t, true)


## Tower and ability damage. Shields cut it unless broken; the cut shrinks as the shield cracks.
## The damage type (the tower's, or `type` for an ability) and area hits meet the yokai's resist.
func _damage(y: Yokai, base: float, t: Tower, area: bool, ignore_shield: bool = false, type: StringName = &"") -> void:
	if y.dead:
		return
	if t != null and y.phase_left > 0:
		y.phase_left -= 1
		_emit("hit", {"uid": y.uid, "damage": 0.0, "shielded": false, "resisted": 1.0, "phased": true, "damage_type": t.damage_type})
		return
	var amount: float = base
	if t != null:
		type = t.damage_type
		amount *= 1.0 + t.aura_damage
		if t.charms.has("charm.omamori.hissho"):
			amount *= 1.0 + float(_rules.charm("charm.omamori.hissho")["effect"]["damage"])
		if y.is_boss():
			amount *= float(t.stat("boss_mult", 1.0))
		if y.shield_layers > 0 and y.cracked > 0.0:
			amount *= float(t.stat("cracked_mult", 1.0))
		ignore_shield = ignore_shield or bool(t.stat("ignore_shield", false))
		if bool(t.stat("pierce_cracked", false)) and y.cracked > 0.0:
			ignore_shield = true
	if _double_damage > 0.0:
		amount *= 2.0
	var type_resist: float = y.resist_of(String(type)) if type != &"" else 0.0
	var taken: float = 1.0 - type_resist
	var resisted_by: StringName = type
	if area:
		var area_resist: float = y.resist_of("area")
		taken *= 1.0 - area_resist
		if area_resist > type_resist:
			resisted_by = &"area"
	amount *= taken
	if y.is_spirit():
		amount *= _spirit_bonus(y.position)
	if y.hidden and not _revealed(y.position):
		amount *= _rules.num("night_hidden_damage")
	var shielded: bool = y.shield_layers > 0 and not ignore_shield
	if shielded:
		var cut: float = _rules.num("shield_cut") * (1.0 - y.cracked)
		amount *= 1.0 - cut
	y.hp -= amount
	_emit("hit", {"uid": y.uid, "damage": amount, "shielded": shielded, "resisted": 1.0 - taken, "damage_type": type, "resisted_by": resisted_by})
	if y.kind == &"kitsune" and not y.illusion and y.hp > 0.0:
		_maybe_illusion(y)
	if y.hp <= 0.0:
		_kill(y)


func _spirit_bonus(at: Vector2) -> float:
	var bonus: float = 1.0
	var salt: Dictionary = _rules.charm("charm.morijio")["effect"]
	for p: Vector2 in _salt:
		if p.distance_to(at) <= float(salt["range"]):
			bonus = maxf(bonus, float(salt["spirit_damage"]))
	for m: Tower in towers:
		if not m.ruined and float(m.stat("spirit_mult", 0.0)) > 0.0 and m.position.distance_to(at) <= m.range_px():
			bonus = maxf(bonus, float(m.stat("spirit_mult", 1.0)))
	return bonus


func _revealed(at: Vector2) -> bool:
	if fireworks_left > 0.0:
		return true
	for m: Tower in towers:
		if not m.ruined and bool(m.stat("reveal", false)) and m.position.distance_to(at) <= m.range_px():
			return true
	return false


func _maybe_illusion(y: Yokai) -> void:
	var spec: Dictionary = _rules.kind(&"kitsune")["traits"]["illusion"]
	if float(y.timers.get("illusion", 0.0)) > 0.0 or y.illusions_made >= int(spec["max"]):
		return
	y.timers["illusion"] = float(spec["cooldown"])
	y.illusions_made += 1
	var copy: Yokai = _spawn({
		"item": "", "kind": &"kitsune", "path_index": y.path_index, "hp": y.max_hp * float(spec["hp_fraction"]),
		"layers": 0, "gold": false, "modifiers": PackedStringArray(), "speed": y.speed, "lives": 0,
		"kill_spirit": 0, "leads": false, "distance": y.distance + float(spec["ahead"]), "illusion": true,
	})
	copy.hidden = y.hidden


func _kill(y: Yokai) -> void:
	y.dead = true
	_cancel_threat(y)
	var reward: int = int(roundf(y.kill_spirit * combo * _spirit_mult))
	stats["kills"] = int(stats["kills"]) + 1
	_emit("killed", {"uid": y.uid, "spirit": reward})
	if reward > 0:
		_add_spirit(reward)
	_release_webs(y.uid)
	if y.modifiers.has("splitting"):
		var split: Dictionary = _rules.game["splitting"]
		for n: int in int(split["count"]):
			_spawn({
				"item": "", "kind": y.kind, "path_index": y.path_index, "hp": y.max_hp * float(split["hp_fraction"]),
				"layers": 0, "gold": false, "modifiers": PackedStringArray(), "speed": y.speed, "lives": 1,
				"kill_spirit": 1, "leads": false, "distance": maxf(0.0, y.distance - 20.0 * n),
			})


func _remove_dead() -> void:
	var alive: Array[Yokai] = []
	for y: Yokai in yokai:
		if not y.dead:
			alive.append(y)
	yokai = alive


func _add_status(y: Yokai, status: String, seconds: float) -> void:
	y.statuses[status] = maxf(float(y.statuses.get(status, 0.0)), seconds)


func progress(y: Yokai) -> float:
	return y.distance / _lengths[y.path_index]


func _in_range(at: Vector2, radius: float) -> Array[Yokai]:
	var out: Array[Yokai] = []
	for y: Yokai in yokai:
		if not y.dead and y.position.distance_to(at) <= radius:
			out.append(y)
	return out


## The `count` yokai in range furthest along their path.
func _targets(at: Vector2, radius: float, count: int) -> Array[Yokai]:
	var found: Array[Yokai] = _in_range(at, radius)
	found.sort_custom(func(a: Yokai, b: Yokai) -> bool: return progress(a) > progress(b))
	return found.slice(0, count)


func _refresh_auras() -> void:
	for t: Tower in towers:
		t.aura_damage = 0.0
		t.aura_charge = 0.0
	for m: Tower in towers:
		if m.ruined:
			continue
		var aura: float = float(m.stat("aura_damage", 0.0))
		var charge_aura: float = float(m.stat("aura_charge", 0.0))
		if aura <= 0.0 and charge_aura <= 0.0:
			continue
		for t: Tower in towers:
			if t == m or t.ruined or t.position.distance_to(m.position) > m.range_px():
				continue
			t.aura_damage = maxf(t.aura_damage, aura)
			t.aura_charge = maxf(t.aura_charge, charge_aura)


func _apply_stats(t: Tower) -> void:
	var spec: Dictionary = _rules.tower(t.tower_id)
	var tiers: Array = spec["tiers"]
	var s: Dictionary = (tiers[mini(t.tier, tiers.size()) - 1] as Dictionary).duplicate()
	if t.tier >= 3 and t.branch != "":
		var b: Dictionary = spec["branches"][t.branch]
		for key: String in b:
			s[key] = b[key]
	t.stats = s
	_refresh_auras()


# --- commands -----------------------------------------------------------------------------------

## "" if the action is allowed now, else a reason key. Keys: build "pad" or "pad:tower",
## upgrade "uid" or "uid:branch", repair, break and cast "uid". `without_question` checks the
## price of doing it with no question (when Tasks.for_action found no word to ask).
## "break" says whether a break may be asked now, so it needs a focus charge; break_shield()
## after the answer does not (the charge was spent when the question was asked).
func can(action: String, key: String, without_question: bool = false) -> String:
	if phase != &"prepare" and phase != &"wave":
		return "over"
	if action in ["build", "upgrade", "repair"] and phase != &"prepare":
		return "not_prepare"
	if _cooldowns.has(action + ":" + key.get_slice(":", 0)):
		return "cooldown"
	match action:
		"build":
			return _can_build(key.get_slice(":", 0), key.get_slice(":", 1) if key.contains(":") else "", without_question)
		"upgrade":
			return _can_upgrade(int(key.get_slice(":", 0)), key.get_slice(":", 1) if key.contains(":") else "", without_question)
		"repair":
			return _can_repair(int(key), without_question)
		"break":
			var reason: String = _can_break(int(key))
			if reason != "":
				return reason
			return "" if focus >= 1.0 else "no_focus"
		"cast":
			var t: Tower = find_tower(int(key))
			if t == null or t.ruined:
				return "no_tower"
			if t.charge < 1.0:
				return "not_charged"
			return "" if not yokai.is_empty() else "no_target"
	return "unknown_action"


func _can_build(pad_id: String, tower_id: String, without_question: bool) -> String:
	if not _pads.has(pad_id):
		return "no_pad"
	var existing: Tower = tower_on(pad_id)
	if existing != null and not existing.ruined:
		return "occupied"
	if tower_id == "":
		return ""
	if _rules.tower(tower_id).is_empty():
		return "unknown_tower"
	if not _loadout.has_tower(tower_id):
		return "not_owned"
	if spirit < build_cost(tower_id, without_question, pad_id):
		return "no_spirit"
	return ""


func _can_break(uid: int) -> String:
	var y: Yokai = find_yokai(uid)
	if y == null:
		return "no_target"
	return "" if y.shield_layers > 0 else "no_shield"


func _can_repair(uid: int, without_question: bool) -> String:
	var t: Tower = find_tower(uid)
	if t == null or t.ruined:
		return "no_tower"
	if t.hp >= t.max_hp:
		return "full_health"
	if spirit < repair_cost(uid, without_question):
		return "no_spirit"
	return ""


func _can_upgrade(uid: int, branch: String, without_question: bool) -> String:
	var t: Tower = find_tower(uid)
	if t == null or t.ruined:
		return "no_tower"
	if t.tier >= 3:
		return "max_tier"
	if t.tier == 2:
		if branch == "":
			return ""
		if not _rules.tower(t.tower_id)["branches"].has(branch):
			return "unknown_branch"
		if not _loadout.has_branch(t.tower_id, branch):
			return "not_owned"
	if spirit < upgrade_cost(uid, branch, without_question):
		return "no_spirit"
	return ""


## Each further standing tower of the type costs `cost_growth` more than the last. Rebuilding
## ruins (`pad_id` names the pad) costs rebuild_cost_factor of that.
func build_cost(tower_id: String, without_question: bool = false, pad_id: String = "") -> int:
	var spec: Dictionary = _rules.tower(tower_id)
	var standing: int = 0
	for t: Tower in towers:
		if t.tower_id == tower_id and not t.ruined:
			standing += 1
	var cost: float = roundf(float(spec.get("cost", 0)) * pow(1.0 + float(spec.get("cost_growth", 0.0)), standing))
	var existing: Tower = tower_on(pad_id) if pad_id != "" else null
	if existing != null and existing.ruined:
		cost *= _rules.num("rebuild_cost_factor")
	return _price(cost, without_question)


## Spirit to bring a damaged tower back to full health: its share of missing health times the
## tower's base cost times repair_cost_factor.
func repair_cost(tower_uid: int, without_question: bool = false) -> int:
	var t: Tower = find_tower(tower_uid)
	if t == null or t.ruined or t.hp >= t.max_hp:
		return 0
	var missing: float = (t.max_hp - t.hp) / t.max_hp
	var cost: float = maxf(1.0, missing * float(_rules.tower(t.tower_id)["cost"]) * _rules.num("repair_cost_factor"))
	return _price(cost, without_question)


func upgrade_cost(uid: int, branch: String = "", without_question: bool = false) -> int:
	var t: Tower = find_tower(uid)
	if t == null:
		return 0
	var spec: Dictionary = _rules.tower(t.tower_id)
	if t.tier == 1:
		return _price(float(spec["tiers"][1]["upgrade_cost"]), without_question)
	var b: String = branch if branch != "" else "a"
	return _price(float(spec["branches"][b]["upgrade_cost"]), without_question)


func _price(cost: float, without_question: bool) -> int:
	return int(ceilf(cost * (_rules.num("no_question_cost_mult") if without_question else 1.0)))


## Builds after a right Build answer, or `without_question` (at no_question_cost_mult × the
## spirit) when no word has a question to spare.
func build(pad_id: String, tower_id: String, without_question: bool = false) -> String:
	var reason: String = can("build", pad_id + ":" + tower_id, without_question)
	if reason != "":
		return reason
	var cost: int = build_cost(tower_id, without_question, pad_id)
	var old: Tower = tower_on(pad_id)
	if old != null:
		towers.erase(old)
	var spec: Dictionary = _rules.tower(tower_id)
	var t := Tower.new()
	t.uid = _take_uid()
	t.tower_id = tower_id
	t.pad_id = pad_id
	t.position = _pads[pad_id]
	t.max_hp = float(spec["hp"])
	t.hp = t.max_hp
	t.damage_type = StringName(str(spec["damage_type"]))
	for same: Tower in towers:
		if same.tower_id == tower_id and not same.ruined:
			t.cooldown_left = maxf(t.cooldown_left, same.cooldown_left)
	towers.append(t)
	_apply_stats(t)
	_add_spirit(-cost)
	_emit("built", {"tower_uid": t.uid, "pad_id": pad_id, "tower_id": tower_id, "rebuilt": old != null,
		"cost": cost, "without_question": without_question})
	return ""


## Upgrades after a right answer, or `without_question` at the higher price, as build().
func upgrade(tower_uid: int, branch: String = "", without_question: bool = false) -> String:
	var t: Tower = find_tower(tower_uid)
	if t != null and t.tier == 2 and branch == "":
		return "need_branch"
	var reason: String = can("upgrade", "%d:%s" % [tower_uid, branch] if branch != "" else str(tower_uid), without_question)
	if reason != "":
		return reason
	var cost: int = upgrade_cost(tower_uid, branch, without_question)
	t.tier += 1
	if t.tier == 3:
		t.branch = branch
	_apply_stats(t)
	_add_spirit(-cost)
	_emit("upgraded", {"tower_uid": t.uid, "tier": t.tier, "branch": t.branch, "cost": cost,
		"without_question": without_question})
	return ""


## Repairs a damaged tower to full health in Prepare, after a right answer or `without_question`
## at the higher price.
func repair(tower_uid: int, without_question: bool = false) -> String:
	var reason: String = can("repair", str(tower_uid), without_question)
	if reason != "":
		return reason
	var t: Tower = find_tower(tower_uid)
	_add_spirit(-repair_cost(tower_uid, without_question))
	t.hp = t.max_hp
	_emit("repaired", {"tower_uid": t.uid, "hp": t.hp})
	return ""


## Breaks one shield layer. Every other yokai whose word shares a kanji is cracked.
func break_shield(yokai_uid: int) -> String:
	if phase != &"prepare" and phase != &"wave":
		return "over"
	var reason: String = _can_break(yokai_uid)
	if reason != "":
		return reason
	var y: Yokai = find_yokai(yokai_uid)
	y.shield_layers -= 1
	y.cracked = 0.0
	stats["shields_broken"] = int(stats["shields_broken"]) + 1
	var reward: float = float(_rules.kind(y.kind)["break_spirit"]) * combo * _spirit_mult
	if y.gold:
		reward *= _rules.num("gold_break_mult")
	_emit("shield_broken", {"uid": y.uid, "layers_left": y.shield_layers, "spirit": int(roundf(reward))})
	_add_spirit(int(roundf(reward)))
	if y.modifiers.has("warded") and y.shield_layers > 0:
		y.timers["regrow"] = _rules.num("ward_regrow_seconds")
	if y.shield_layers == 0:
		_release_webs(y.uid)
	_crack_family(y)
	return ""


## After a wrong break: the yokai heals to full health. Its shield stays; the scene also calls
## mark_missed(item), so the word returns next wave.
func break_failed(yokai_uid: int) -> void:
	var y: Yokai = find_yokai(yokai_uid)
	if y == null:
		return
	y.hp = y.max_hp
	_emit("healed_full", {"uid": y.uid})


func _crack_family(source: Yokai) -> void:
	var info: ItemInfo = _items.get(source.item)
	if info == null or info.families.is_empty():
		return
	for other: Yokai in yokai:
		if other == source or other.dead or other.shield_layers <= 0 or not _items.has(other.item):
			continue
		if other.item == source.item:
			continue
		var family: String = info.shares_family(_items[other.item])
		if family != "" and other.cracked < _link_crack:
			other.cracked = _link_crack
			_emit("cracked", {"uid": other.uid, "by_uid": source.uid, "family": family})


## Fires a charged ability after a right answer, ×combo; `without_question` (no word to spare)
## fires it at ×1. Every tower of the type then waits out the ability's cooldown before charging.
func cast(tower_uid: int, without_question: bool = false) -> String:
	var reason: String = can("cast", str(tower_uid))
	if reason != "":
		return reason
	var t: Tower = find_tower(tower_uid)
	var ability: Dictionary = _rules.tower(t.tower_id)["ability"]
	# The ability belongs to the tower type (one task charges them all), so one cast empties every
	# tower of the type and starts the cooldown for all: several archers are not several kaburaya.
	for same: Tower in towers:
		if same.tower_id == t.tower_id and not same.ruined:
			same.charge = 0.0
			same.cooldown_left = float(ability["cooldown"])
	stats["abilities_cast"] = int(stats["abilities_cast"]) + 1
	var damage: float = float(ability.get("damage", 0.0)) * (1.0 if without_question else combo)
	var hit: Array[Yokai] = []
	match str(ability["effect"]):
		"push":
			hit = yokai.duplicate()
		"bind_area":
			var lead: Yokai = leading_yokai()
			hit = _in_range(lead.position, float(ability["radius"]))
		"bind_leading":
			hit = yokai.duplicate()
			hit.sort_custom(func(a: Yokai, b: Yokai) -> bool: return progress(a) > progress(b))
			hit = hit.slice(0, int(ability["count"]))
		"sun":
			hit = yokai.duplicate()
			_double_damage = float(ability["double_seconds"])
	for y: Yokai in hit:
		_add_status(y, str(ability["status"]), float(ability["seconds"]))
		if damage > 0.0:
			_damage(y, damage, null, false, false, t.damage_type)
	_emit("ability", {"tower_uid": t.uid, "ability": str(ability["id"])})
	return ""


## Charges every tower of that kind, scaled by the combo, except those whose ability is cooling
## down. The scene applies Tasks.charges() of each right answer, after answered(true) so the new
## combo counts.
func charge(tower_id: String, amount: float) -> void:
	for t: Tower in towers:
		if t.tower_id == tower_id and not t.ruined and t.cooldown_left <= 0.0:
			t.charge = minf(1.0, t.charge + amount * combo * _charge_mult)


## Feeds the focus combo. Right answers within the window step it up; a wrong one resets it.
func answered(right: bool) -> void:
	if right:
		stats["right"] = int(stats["right"]) + 1
		var next: int = mini(_combo_step + 1, COMBO_SPOTS - 1) if _since_right <= _combo_window else 0
		_since_right = 0.0
		_set_combo(next)
	else:
		stats["wrong"] = int(stats["wrong"]) + 1
		_set_combo(0)


func _set_combo(index: int) -> void:
	var steps: Array = _rules.game["combo_steps"]
	_combo_step = index
	var value: float = float(steps[index])
	if value != combo:
		combo = value
		_emit("combo", {"value": combo})


## After a wrong break answer: the word returns next wave, leading it, with one more shield layer.
## The miss used a question, so a shield its word can no longer pay for is spent here.
func mark_missed(item: String) -> void:
	if not _items.has(item):
		return
	_missed_in_run[item] = true
	if not _missed.has(item):
		_missed.append(item)
	_fit_shields()


func place_charm(charm_id: String, target: String) -> String:
	if phase != &"prepare" and phase != &"wave":
		return "over"
	if int(charms_left.get(charm_id, 0)) <= 0:
		return "not_owned"
	var spec: Dictionary = _rules.charm(charm_id)
	var effect: Dictionary = spec["effect"]
	match str(spec["where"]):
		"tower":
			var t: Tower = find_tower(int(target)) if target.is_valid_int() else null
			if t == null or t.ruined:
				return "no_tower"
			if t.charms.has(charm_id):
				return "already"
			t.charms.append(charm_id)
		"pad":
			if not _pads.has(target):
				return "no_pad"
			_salt.append(_pads[target])
		"path":
			var parts: PackedStringArray = target.split(":")
			if parts.size() != 2 or not parts[0].is_valid_int() or int(parts[0]) >= _paths.size():
				return "no_path"
			_ropes.append({"path_index": int(parts[0]), "distance": float(parts[1]), "slow": float(effect["slow"])})
		"yokai":
			var y: Yokai = find_yokai(int(target)) if target.is_valid_int() else null
			if y == null:
				return "no_target"
			_add_status(y, "sealed", float(effect["seal_seconds"]))
		"wave":
			return reroll_next_wave()
		_:
			return "automatic"
	charms_left[charm_id] = int(charms_left[charm_id]) - 1
	_emit("charm_placed", {"charm": charm_id, "target": target})
	return ""


## Kitsune-men: in Prepare, the coming wave's words (all but the missed ones returning) are
## swapped for other words of the session, and the wave is composed again. A stand-in must have
## questions to spare for the shield it would carry (else it would walk in with none to break);
## the words with most to spare come first, and slots no word can fill keep their old word.
func reroll_next_wave() -> String:
	var charm_id: String = "charm.kitsune_men"
	if phase == &"won" or phase == &"lost":
		return "over"
	if phase != &"prepare":
		return "not_prepare"
	if int(charms_left.get(charm_id, 0)) <= 0:
		return "not_owned"
	var current: PackedStringArray = _plans[wave - 1]
	var others: Array[ItemInfo] = []
	var spare: Dictionary = {}
	for info: ItemInfo in _item_list:
		if current.has(info.item) or _composed_missed.has(info.item):
			continue
		spare[info.item] = Tasks.spare(self, info.item, asked)
		if int(spare[info.item]) >= Spawner.expected_layers(info, _missed_in_run.has(info.item), _rules) + 1:
			others.append(info)
	if others.is_empty():
		return "no_words"
	# Words the next wave does not carry first, so scouting still points at the wave after.
	var later: PackedStringArray = planned_words(wave + 1)
	for i: int in range(others.size() - 1, 0, -1):
		var j: int = _rng.randi_range(0, i)
		var tmp: ItemInfo = others[i]
		others[i] = others[j]
		others[j] = tmp
	others.sort_custom(func(a: ItemInfo, b: ItemInfo) -> bool:
		if later.has(a.item) != later.has(b.item):
			return not later.has(a.item)
		return int(spare[a.item]) > int(spare[b.item]))
	var words := PackedStringArray()
	for info: ItemInfo in others:
		if words.size() >= current.size():
			break
		words.append(info.item)
	for item: String in current:
		if words.size() >= current.size():
			break
		words.append(item)
	_plans[wave - 1] = words
	_missed = _composed_missed
	_compose(wave)
	charms_left[charm_id] = int(charms_left[charm_id]) - 1
	_emit("charm_placed", {"charm": charm_id, "target": ""})
	_emit("wave_rerolled", {"wave": wave})
	_emit("wave_prepare", {"wave": wave, "preview": preview()})
	return ""


func cooldown(action: String, key: String, seconds: float) -> void:
	_cooldowns[action + ":" + key] = seconds


func has_cooldowns() -> bool:
	return not _cooldowns.is_empty()


## Seconds until the action's cooldown on that key (pad id for build, tower uid for upgrade) ends;
## 0 when there is none.
func cooldown_left(action: String, key: String) -> float:
	return float(_cooldowns.get(action + ":" + key, 0.0))


func _add_spirit(delta: int) -> void:
	if delta == 0:
		return
	spirit += delta
	if delta > 0:
		stats["spirit_earned"] = int(stats["spirit_earned"]) + delta
	_emit("spirit", {"value": spirit, "delta": delta})


# --- queries ------------------------------------------------------------------------------------

func path_position(distance: float, path_index: int) -> Vector2:
	var pts: PackedVector2Array = _paths[path_index]
	var left: float = maxf(0.0, distance)
	for i: int in range(1, pts.size()):
		var seg: float = pts[i - 1].distance_to(pts[i])
		if left <= seg:
			return pts[i - 1].lerp(pts[i], left / seg if seg > 0.0 else 0.0)
		left -= seg
	return pts[pts.size() - 1]


func path_length(path_index: int) -> float:
	return _lengths[path_index]


func path_count() -> int:
	return _paths.size()


func pads() -> Dictionary:
	return _pads


func find_yokai(uid: int) -> Yokai:
	for y: Yokai in yokai:
		if y.uid == uid and not y.dead:
			return y
	return null


func find_tower(uid: int) -> Tower:
	for t: Tower in towers:
		if t.uid == uid:
			return t
	return null


func tower_on(pad_id: String) -> Tower:
	for t: Tower in towers:
		if t.pad_id == pad_id:
			return t
	return null


func leading_yokai() -> Yokai:
	var best: Yokai = null
	for y: Yokai in yokai:
		if not y.dead and (best == null or progress(y) > progress(best)):
			best = y
	return best


func item_info(item: String) -> ItemInfo:
	return _items.get(item)


func items() -> Array[ItemInfo]:
	return _item_list


func planned_words(number: int) -> PackedStringArray:
	if number < 1 or number > _plans.size():
		return PackedStringArray()
	return _plans[number - 1]


## The words of the wave coming next: the one being prepared (as composed), or the one after the
## current wave. Missed words lead it.
func scouting_words() -> PackedStringArray:
	if phase == &"prepare":
		var composed := PackedStringArray()
		for card: Dictionary in preview():
			composed.append(str(card["item"]))
		return composed
	var upcoming: int = wave + 1
	if upcoming > waves_total:
		return PackedStringArray()
	var out: PackedStringArray = _missed.duplicate()
	for item: String in planned_words(upcoming):
		if not out.has(item):
			out.append(item)
	return out


## Session items from most to least in need of practice; words missed in this run first.
func weakest_words() -> PackedStringArray:
	var order: Array[ItemInfo] = _item_list.duplicate()
	order.sort_custom(func(a: ItemInfo, b: ItemInfo) -> bool:
		var ma: bool = _missed_in_run.has(a.item)
		var mb: bool = _missed_in_run.has(b.item)
		if ma != mb:
			return ma
		return Spawner.weakness(a) < Spawner.weakness(b))
	var out := PackedStringArray()
	for info: ItemInfo in order:
		out.append(info.item)
	return out


func was_missed(item: String) -> bool:
	return _missed_in_run.has(item)


func combo_window() -> float:
	return _combo_window


func link_crack() -> float:
	return _link_crack


func wish_fulfilled(wish_id: String) -> bool:
	var wish: Dictionary = _rules.rituals["ema"].get(wish_id, {})
	if wish.is_empty() or phase != &"won":
		return false
	var value: int = int(stats.get(str(wish["stat"]), 0))
	if wish.has("at_least"):
		return value >= int(wish["at_least"])
	return value <= int(wish["at_most"])
