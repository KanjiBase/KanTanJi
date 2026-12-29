class_name Run extends RefCounted
## One battle: the rules of DESIGN.md, stepped at a fixed rate. Deterministic for a seed.
## Commands are called by the scene only after the matching question was answered right.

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
var prepare_left: float = 0.0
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
var _missed: PackedStringArray = PackedStringArray()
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
var _prepare_seconds: float = 10.0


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
	waves_total = mini(int(map.get("waves", rules.waves.size())), rules.waves.size())
	_plans = Spawner.plan(_item_list, rules, _rng)

	max_lives = int(rules.num("start_lives")) + loadout.talent("sacred_ground") * int(_talent_value("sacred_ground", "lives"))
	lives = max_lives
	var start: float = rules.num("start_spirit") + loadout.talent("deep_well") * _talent_value("deep_well", "start_spirit")
	if loadout.saisen:
		start += float(rules.rituals["saisen"]["spirit"])
	spirit = int(start)
	_charge_mult = 1.0 + loadout.talent("quick_mind") * _talent_value("quick_mind", "charge")
	var cracks: Array = rules.game["link_crack"]
	_link_crack = float(cracks[clampi(loadout.talent("kanji_resonance"), 0, cracks.size() - 1)])
	_prepare_seconds = rules.num("prepare_seconds") + loadout.talent("long_dawn") * _talent_value("long_dawn", "prepare_seconds")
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
				if effect.has("lives"):
					_omiki_ready = true
			"yokai":
				charms_left[charm_id] = int(charms_left.get(charm_id, 0)) + int(effect["uses"])
			_:
				charms_left[charm_id] = int(charms_left.get(charm_id, 0)) + 1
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

	if phase == &"prepare":
		prepare_left -= dt
		if prepare_left <= 0.0:
			_begin_wave()
	elif phase == &"wave":
		_wave_clock += dt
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
	prepare_left = _prepare_seconds
	# Composed now, not at wave start, so the preview cards are the yokai that will come. No shield
	# can be missed while preparing (the board is empty), so nothing changes the wave after this.
	_queue = Spawner.compose(wave, _plans[wave - 1], _missed, _items, _rules, _map, _rng)
	_missed = PackedStringArray()
	_fit_queue_to_budget()
	_emit("wave_prepare", {"wave": wave, "seconds": prepare_left, "preview": preview()})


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
	_emit("wave_start", {"wave": wave})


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
	for y: Yokai in yokai:
		if y.dead:
			continue
		for s: String in y.statuses.keys():
			y.statuses[s] = float(y.statuses[s]) - dt
			if float(y.statuses[s]) <= 0.0:
				y.statuses.erase(s)
		for k: String in y.timers.keys():
			y.timers[k] = float(y.timers[k]) - dt
		if y.has_status("push"):
			y.distance = maxf(0.0, y.distance - y.speed * dt)
		elif not y.held():
			var factor: float = _speed_mult
			if y.has_status("slow"):
				factor *= 1.0 - y.slow_factor
			for rope: Dictionary in _ropes:
				if int(rope["path_index"]) == y.path_index and y.distance >= float(rope["distance"]):
					factor *= 1.0 - float(rope["slow"])
			y.distance += y.speed * factor * dt
		y.position = path_position(y.distance, y.path_index)
		if y.modifiers.has("warded") and y.timers.has("regrow") and float(y.timers["regrow"]) <= 0.0:
			y.timers.erase("regrow")
			# A layer the word has no question left for does not grow back.
			if y.shield_layers > 0 and y.shield_layers < questions_left(y.item):
				y.shield_layers += 1
				_emit("shield_regrown", {"uid": y.uid, "layers": y.shield_layers})
		if y.distance >= _lengths[y.path_index]:
			_leak(y)


func _leak(y: Yokai) -> void:
	y.dead = true
	var cost: int = 0 if y.illusion else y.lives_cost
	lives = maxi(0, lives - cost)
	stats["leaked"] = int(stats["leaked"]) + 1
	_emit("leaked", {"uid": y.uid, "lives_left": lives, "kind": y.kind, "wave": wave})
	_release_webs(y.uid)
	if _omiki_ready and lives > 0 and lives < int(_omiki_spec()["below"]):
		_omiki_ready = false
		lives = mini(max_lives, lives + int(_omiki_spec()["lives"]))
		_emit("charm_used", {"charm": "charm.omiki", "lives": lives})
	if lives <= 0 and phase != &"lost":
		phase = &"lost"
		_emit("lost", {})


func _omiki_spec() -> Dictionary:
	return _rules.charm("charm.omiki")["effect"]


func _yokai_attacks(_dt: float) -> void:
	for y: Yokai in yokai:
		if y.dead or y.illusion:
			continue
		var traits: Dictionary = _rules.kind(y.kind).get("traits", {})
		if traits.has("club") and not y.held():
			var club: Dictionary = traits["club"]
			if float(y.timers.get("club", 0.0)) <= 0.0:
				var target: Tower = _nearest_tower(y.position, float(club["range"]), [])
				if target != null:
					y.timers["club"] = float(club["interval"])
					_hit_tower(target, float(club["damage"]), y.uid)
		if traits.has("slash"):
			var slash: Dictionary = traits["slash"]
			for t: Tower in towers:
				if not t.ruined and not y.slashed.has(t.uid) and t.position.distance_to(y.position) <= float(slash["range"]):
					y.slashed[t.uid] = true
					_hit_tower(t, float(slash["damage"]), y.uid)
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
	var passive: float = _rules.num("passive_charge") + t.aura_charge
	t.charge = minf(1.0, t.charge + passive * _charge_mult * dt)
	var stun_every: float = float(t.stat("stun_every", 0.0))
	if stun_every > 0.0:
		t.special_timer -= dt
		if t.special_timer <= 0.0:
			var stunned: Array[Yokai] = _in_range(t.position, float(t.stat("stun_radius", t.range_px())))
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
	var targets: Array[Yokai] = _targets(t.position, t.range_px(), int(t.stat("targets", 1)))
	if targets.is_empty():
		t.reload = 0.0
		return
	t.reload += 1.0
	for target: Yokai in targets:
		_fire(t, target)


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
func _damage(y: Yokai, base: float, t: Tower, area: bool, ignore_shield: bool = false) -> void:
	if y.dead:
		return
	var amount: float = base
	if t != null:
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
	if area:
		amount *= 1.0 - float(_rules.kind(y.kind).get("area_resist", 0.0))
	if y.is_spirit():
		amount *= _spirit_bonus(y.position)
	if y.hidden and not _revealed(y.position):
		amount *= _rules.num("night_hidden_damage")
	var shielded: bool = y.shield_layers > 0 and not ignore_shield
	if shielded:
		var cut: float = _rules.num("shield_cut") * (1.0 - y.cracked)
		amount *= 1.0 - cut
	y.hp -= amount
	_emit("hit", {"uid": y.uid, "damage": amount, "shielded": shielded})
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
## upgrade "uid" or "uid:branch", break/cast "uid". `without_question` checks the price of doing
## it with no question (when Tasks.for_action found no word to ask).
func can(action: String, key: String, without_question: bool = false) -> String:
	if phase != &"prepare" and phase != &"wave":
		return "over"
	if _cooldowns.has(action + ":" + key.get_slice(":", 0)):
		return "cooldown"
	match action:
		"build":
			return _can_build(key.get_slice(":", 0), key.get_slice(":", 1) if key.contains(":") else "", without_question)
		"upgrade":
			return _can_upgrade(int(key.get_slice(":", 0)), key.get_slice(":", 1) if key.contains(":") else "", without_question)
		"break":
			var y: Yokai = find_yokai(int(key))
			if y == null:
				return "no_target"
			return "" if y.shield_layers > 0 else "no_shield"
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
	if spirit < build_cost(pad_id, tower_id, without_question):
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


func build_cost(pad_id: String, tower_id: String, without_question: bool = false) -> int:
	var cost: float = float(_rules.tower(tower_id).get("cost", 0))
	var existing: Tower = tower_on(pad_id)
	if existing != null and existing.ruined:
		cost *= _rules.num("rebuild_cost_factor")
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
	var cost: int = build_cost(pad_id, tower_id, without_question)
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


## Breaks one shield layer. Every other yokai whose word shares a kanji is cracked.
func break_shield(yokai_uid: int) -> String:
	var reason: String = can("break", str(yokai_uid))
	if reason != "":
		return reason
	var y: Yokai = find_yokai(yokai_uid)
	y.shield_layers -= 1
	y.cracked = 0.0
	stats["shields_broken"] = int(stats["shields_broken"]) + 1
	var reward: float = float(_rules.kind(y.kind)["break_spirit"]) * combo * _spirit_mult
	if y.gold:
		reward *= _rules.num("gold_break_mult")
	_emit("shield_broken", {"uid": y.uid, "layers_left": y.shield_layers})
	_add_spirit(int(roundf(reward)))
	if y.modifiers.has("warded") and y.shield_layers > 0:
		y.timers["regrow"] = _rules.num("ward_regrow_seconds")
	if y.shield_layers == 0:
		_release_webs(y.uid)
	_crack_family(y)
	return ""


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
## fires it at ×1.
func cast(tower_uid: int, without_question: bool = false) -> String:
	var reason: String = can("cast", str(tower_uid))
	if reason != "":
		return reason
	var t: Tower = find_tower(tower_uid)
	var ability: Dictionary = _rules.tower(t.tower_id)["ability"]
	t.charge = 0.0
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
			_damage(y, damage, null, false)
	_emit("ability", {"tower_uid": t.uid, "ability": str(ability["id"])})
	return ""


## Charges every tower of that kind, scaled by the combo. The scene applies Tasks.charges() of
## each right answer, after answered(true) so the new combo counts.
func charge(tower_id: String, amount: float) -> void:
	for t: Tower in towers:
		if t.tower_id == tower_id and not t.ruined:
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
		_:
			return "automatic"
	charms_left[charm_id] = int(charms_left[charm_id]) - 1
	_emit("charm_placed", {"charm": charm_id, "target": target})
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
