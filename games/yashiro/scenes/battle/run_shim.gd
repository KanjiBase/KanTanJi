class_name RunShim extends RefCounted
## INTEGRATION SHIM, to be removed when the rules builder's Run lands: the battle scene calls the
## Run members of ARCHITECTURE.md "Additions after the first play test" through here. When the Run
## has them (`has_contract`), every function forwards to it; until then each stands in for the
## rule with the least it takes, so the scene can be built and filmed. The integrator replaces
## `RunShim.f(run, …)` with `run.f(…)` and deletes this file.
##
## Stand-ins that touch the Run's private state (removed with the shim): Prepare held open until
## start_wave, call_next_wave, the focus charges (kept in the Run's metadata), break_failed's heal,
## repair, and the events the old sim cannot emit (healed_full, tower_threat, fireworks, blizzard).

const FOCUS_MAX: int = 3
const FOCUS_SECONDS: float = 8.0
const FOCUS_SECONDS_FAST: float = 6.0
const SUZU_CHARGES: int = 2
const CALL_BONUS_BASE: int = 15
const CALL_BONUS_PER_WAVE: int = 5
const THREAT_LEAD: float = 2.5
const PHYSICAL_TOWERS: PackedStringArray = ["archer", "monk"]
const RESIST: Dictionary = {
	&"hitodama": {"physical": 0.75}, &"yurei": {"physical": 0.75},
	&"kappa": {"spirit": 0.5}, &"nurikabe": {"spirit": 0.5}, &"kitsune": {"area": 0.5},
}
const PREPARE_ONLY: PackedStringArray = ["build", "upgrade", "repair"]


static func has_contract(run: Run) -> bool:
	return run.has_method(&"start_wave")


## Each frame, before stepping: the old sim counts Prepare down; the new one waits for start_wave.
static func hold_prepare(run: Run) -> void:
	if has_contract(run) or run.phase != &"prepare":
		return
	if int(run.get_meta(&"shim_started", 0)) != run.wave:
		run.prepare_left = 1.0e6


static func start_wave(run: Run) -> String:
	if has_contract(run):
		return str(run.call(&"start_wave"))
	if run.phase != &"prepare":
		return "not_prepare"
	run.set_meta(&"shim_started", run.wave)
	run.prepare_left = 0.0
	return ""


## Every yokai of the running wave has come on: the moment Call next wave is offered.
static func all_spawned(run: Run) -> bool:
	if run.phase != &"wave":
		return false
	var queue: Variant = run.get(&"_queue")
	return queue is Array and (queue as Array).is_empty()


static func can_call_next_wave(run: Run) -> bool:
	return all_spawned(run) and run.wave < run.waves_total


static func call_bonus(run: Run) -> int:
	return CALL_BONUS_BASE + CALL_BONUS_PER_WAVE * (run.wave + 1)


static func call_next_wave(run: Run) -> String:
	if has_contract(run):
		return str(run.call(&"call_next_wave"))
	if not can_call_next_wave(run):
		return "not_ready"
	var bonus: int = call_bonus(run)
	run.call(&"_begin_prepare", run.wave + 1)
	run.call(&"_begin_wave")
	run.call(&"_add_spirit", bonus)
	_queue_event(run, {"type": "wave_called", "wave": run.wave, "bonus": bonus})
	return ""


# --- focus --------------------------------------------------------------------------------------

static func focus_max(run: Run) -> int:
	if has_contract(run):
		return int(run.get(&"focus_max"))
	var loadout: Variant = run.get(&"_loadout")
	var suzu: bool = loadout is Loadout and (loadout as Loadout).charms.has("charm.suzu")
	return FOCUS_MAX + (SUZU_CHARGES if suzu else 0)


static func focus(run: Run) -> float:
	if has_contract(run):
		return float(run.get(&"focus"))
	var at: float = float(run.get_meta(&"shim_focus_at", 0.0))
	var have: float = float(run.get_meta(&"shim_focus", float(focus_max(run))))
	return minf(float(focus_max(run)), have + (run.time - at) / _focus_seconds(run))


static func spend_focus(run: Run) -> String:
	if has_contract(run):
		return str(run.call(&"spend_focus"))
	var have: float = focus(run)
	if have < 1.0:
		return "no_focus"
	run.set_meta(&"shim_focus", have - 1.0)
	run.set_meta(&"shim_focus_at", run.time)
	return ""


static func focus_ready_in(run: Run) -> float:
	if has_contract(run):
		return float(run.call(&"focus_ready_in"))
	var have: float = focus(run)
	if have >= float(focus_max(run)):
		return 0.0
	return (ceilf(have + 0.0001) - have) * _focus_seconds(run)


static func _focus_seconds(run: Run) -> float:
	return FOCUS_SECONDS_FAST if run.combo >= 2.0 else FOCUS_SECONDS


# --- misses, repairs, rerolls -------------------------------------------------------------------

static func break_failed(run: Run, yokai_uid: int) -> void:
	if has_contract(run):
		run.call(&"break_failed", yokai_uid)
		return
	var y: Yokai = run.find_yokai(yokai_uid)
	if y == null:
		return
	y.hp = y.max_hp
	_queue_event(run, {"type": "healed_full", "uid": yokai_uid})


static func repair_cost(run: Run, tower_uid: int) -> int:
	if has_contract(run):
		return int(run.call(&"repair_cost", tower_uid))
	var t: Tower = run.find_tower(tower_uid)
	if t == null or t.ruined:
		return 0
	return int(ceilf((t.max_hp - t.hp) * 0.5))


static func repair(run: Run, tower_uid: int, without_question: bool = false) -> String:
	if has_contract(run):
		return str(run.call(&"repair", tower_uid, without_question))
	var reason: String = can(run, "repair", str(tower_uid), without_question)
	if reason != "":
		return reason
	var t: Tower = run.find_tower(tower_uid)
	run.call(&"_add_spirit", -repair_cost(run, tower_uid) * (2 if without_question else 1))
	t.hp = t.max_hp
	_queue_event(run, {"type": "repaired", "tower_uid": tower_uid, "hp": t.hp})
	return ""


## The repair question: meaning, choice, about a next-wave word (Tasks &"repair").
static func repair_task(run: Run, context: Dictionary, asked: Dictionary) -> Dictionary:
	var task: Dictionary = Tasks.for_action(&"repair", run, context, asked)
	if not task.is_empty() or has_contract(run):
		return task
	var scout: Dictionary = Tasks.for_action(&"build", run, context, asked)
	if scout.is_empty():
		return {}
	return {"skill": "meaning", "form": "choice", "item": scout["item"]}


static func reroll_next_wave(run: Run) -> String:
	if has_contract(run):
		return str(run.call(&"reroll_next_wave"))
	return "unknown_action"


## "" when the action could be done now. Build, upgrade and repair wait for Prepare.
static func can(run: Run, action: String, key: String, without_question: bool = false) -> String:
	if PREPARE_ONLY.has(action) and (run.phase == &"wave"):
		return "not_prepare"
	if action == "repair" and not has_contract(run):
		var t: Tower = run.find_tower(int(key))
		if t == null or t.ruined:
			return "no_tower"
		if t.hp >= t.max_hp:
			return "full_health"
		if run.cooldown_left("repair", key) > 0.0:
			return "cooldown"
		return "" if run.spirit >= repair_cost(run, t.uid) * (2 if without_question else 1) else "no_spirit"
	return run.can(action, key, without_question)


## The build price on that pad: the new Run's price rises per tower of the type (no pad argument).
static func build_cost(run: Run, pad_id: String, tower_id: String, without_question: bool = false) -> int:
	if run.get_method_argument_count(&"build_cost") == 2:
		return int(run.call(&"build_cost", tower_id, without_question))
	return run.build_cost(pad_id, tower_id, without_question)


# --- towers and yokai ---------------------------------------------------------------------------

## Seconds before the tower's ability may charge again after a cast.
static func ability_cooldown(t: Tower) -> float:
	var left: Variant = t.get(&"cooldown_left")
	return float(left) if left != null else 0.0


static func ability_cooldown_total(t: Tower) -> float:
	var ability: Dictionary = Rules.current.tower(t.tower_id)["ability"]
	return float(ability.get("cooldown", 30.0))


static func damage_type(tower_id: String) -> StringName:
	var spec: Dictionary = Rules.current.tower(tower_id)
	if spec.has("damage_type"):
		return StringName(spec["damage_type"])
	return &"physical" if PHYSICAL_TOWERS.has(tower_id) else &"spirit"


## Share of each damage type a kind shrugs off: {physical, spirit, area}, 0..1.
static func resist(kind: StringName) -> Dictionary:
	var spec: Dictionary = Rules.current.kind(kind)
	var out: Dictionary = {"physical": 0.0, "spirit": 0.0, "area": float(spec.get("area_resist", 0.0))}
	var given: Dictionary = spec.get("resist", RESIST.get(kind, {}))
	for k: String in given:
		out[k] = float(given[k])
	return out


# --- events the old sim cannot emit -------------------------------------------------------------

## Call after each run.step(); [] once the Run emits these itself (except the shim's own queue).
static func extra_events(run: Run) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	if has_contract(run):
		return out
	var queued: Array = run.get_meta(&"shim_events", [])
	for e: Variant in queued:
		out.append(e as Dictionary)
	queued.clear()
	if run.phase == &"wave":
		_threats(run, out)
		_weather(run, out)
	return out


static func _queue_event(run: Run, e: Dictionary) -> void:
	var queued: Array = run.get_meta(&"shim_events", [])
	queued.append(e)
	run.set_meta(&"shim_events", queued)


## A clubbing or slashing yokai warns once per tower, THREAT_LEAD seconds of walking before it reaches it.
static func _threats(run: Run, out: Array[Dictionary]) -> void:
	var warned: Dictionary = run.get_meta(&"shim_warned", {})
	for y: Yokai in run.yokai:
		var traits: Dictionary = Rules.current.kind(y.kind).get("traits", {})
		var reach: float = 0.0
		if traits.has("club"):
			reach = float(traits["club"]["range"])
		elif traits.has("slash"):
			reach = float(traits["slash"]["range"])
		if reach <= 0.0:
			continue
		for t: Tower in run.towers:
			var key: String = "%d:%d" % [y.uid, t.uid]
			if t.ruined or warned.has(key):
				continue
			var d: float = t.position.distance_to(y.position) - reach
			if d > 0.0 and d < y.speed * THREAT_LEAD:
				warned[key] = true
				out.append({"type": "tower_threat", "tower_uid": t.uid, "by_uid": y.uid, "seconds": d / maxf(1.0, y.speed)})
	run.set_meta(&"shim_warned", warned)


static func _weather(run: Run, out: Array[Dictionary]) -> void:
	var every: float = 0.0
	var kind: String = ""
	match run.map_id:
		"festival_night":
			every = 6.0
			kind = "fireworks"
		"snow_temple":
			every = 18.0
			kind = "blizzard"
	if every <= 0.0:
		return
	var due: float = float(run.get_meta(&"shim_weather_at", run.time + 2.0))
	if run.time < due:
		run.set_meta(&"shim_weather_at", due)
		return
	run.set_meta(&"shim_weather_at", run.time + every)
	if kind == "fireworks":
		out.append({"type": "fireworks", "seconds": 1.6})
	else:
		out.append({"type": "blizzard", "seconds": 7.0, "range_cut": 0.2})
