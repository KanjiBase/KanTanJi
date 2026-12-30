class_name Bot extends RefCounted
## Plays a whole run the way a player would, for balance tests and sim/balance.gd. Questions are not
## real: a policy's accuracy decides each answer, and the battle runs on at the question panel's
## speed while one is open. It keeps the run's limits: it builds, upgrades and repairs only in
## Prepare and then starts the wave, breaks a shield only with a focus charge, and casts when an
## ability has charged again after its cooldown.

## The battle's time scale while a question is open (DESIGN.md "The game never stops").
const RECHECK_SECONDS: float = 0.25
const POLICIES: Dictionary = {
	"perfect": {"accuracy": 1.0, "answer_seconds": 2.5, "react_seconds": 0.3, "answers": true, "breaks": true, "calls": true},
	"typical": {"accuracy": 0.8, "answer_seconds": 4.0, "react_seconds": 2.0, "answers": true, "breaks": true, "calls": false},
	"no_break": {"accuracy": 1.0, "answer_seconds": 2.5, "react_seconds": 0.3, "answers": true, "breaks": false, "calls": false},
	"lazy": {"accuracy": 0.0, "answer_seconds": 0.0, "react_seconds": 0.0, "answers": false, "breaks": false, "calls": false},
}
## The perfect player calls the next wave early only while it has less spirit than this to spend.
const CALL_BELOW_SPIRIT: int = 60
const PREFERRED_BRANCH: Dictionary = {"archer": "a", "onmyoji": "a", "monk": "b", "miko": "b"}

var policy: String
## Called with each step's events, for tests that watch a whole run.
var on_events: Callable = Callable()
## The item of the question open now, "" when none.
var open_item: String = ""
var _spec: Dictionary
var _rng: RandomNumberGenerator
var _loadout: Loadout
var _pad_order: PackedStringArray = PackedStringArray()
var _pad_cover: Dictionary = {}
var _spirit_curve: Array[int] = []
var _questions: int = 0
var _right: int = 0
var _unasked: int = 0
var _leaks: Dictionary = {}
var _income: Dictionary = {"breaks": 0, "kills": 0, "other": 0}
var _timeline: PackedStringArray = PackedStringArray()


func _init(policy_name: String, rng_seed: int, loadout: Loadout) -> void:
	assert(POLICIES.has(policy_name), "unknown bot policy " + policy_name)
	policy = policy_name
	_spec = POLICIES[policy_name]
	_rng = RandomNumberGenerator.new()
	_rng.seed = rng_seed
	_loadout = loadout


## A session like the ext API deals: mostly faded, some known, a few new and often missed.
static func sample_items(rng_seed: int, size: int = 30) -> Array[ItemInfo]:
	var rng := RandomNumberGenerator.new()
	rng.seed = rng_seed
	var out: Array[ItemInfo] = []
	var family_pool: int = int(size * 0.8)
	for i: int in size:
		var r: float = rng.randf()
		var standing: String = "faded"
		if r > 0.95:
			standing = "often_missed"
		elif r > 0.88:
			standing = "learning"
		elif r > 0.78:
			standing = "new"
		elif r > 0.5:
			standing = "known"
		var k: float = rng.randf()
		var kind: String = "noun" if k < 0.5 else ("verb" if k < 0.75 else ("adjective" if k < 0.9 else "other"))
		var fams := PackedStringArray()
		for n: int in rng.randi_range(1, 2):
			var f: String = "f%d" % rng.randi_range(1, family_pool)
			if not fams.has(f):
				fams.append(f)
		out.append(ItemInfo.make("word:%d" % (i + 1), standing, kind, rng.randi_range(1, 4), fams))
	return out


## Plays until the run is won or lost and reports how it went.
func play(run: Run, max_seconds: float = 1500.0) -> Dictionary:
	_pad_order = _rank_pads(run)
	var idle: float = float(_spec["react_seconds"])
	var waiting: bool = false
	while (run.phase == &"prepare" or run.phase == &"wave") and run.time < max_seconds:
		if not bool(_spec["answers"]):
			run.start_wave()
			_step(run)
			continue
		if idle > 0.0:
			_step(run)
			idle -= Run.STEP
			continue
		var plan: Dictionary = _decide(run)
		if plan.is_empty():
			# In Prepare a wrong answer's cooldown is worth waiting out; otherwise the wave starts.
			if run.phase == &"prepare" and not run.has_cooldowns():
				run.start_wave()
				continue
			if _safe_to_call(run) and run.call_next_wave() == "":
				continue
			_step(run)
			idle = RECHECK_SECONDS
			waiting = false
			continue
		if not waiting and float(_spec["react_seconds"]) > 0.0:
			waiting = true
			idle = float(_spec["react_seconds"])
			continue
		waiting = false
		if _ask_and_act(run, plan):
			idle = 0.0
		else:
			_step(run)
			idle = RECHECK_SECONDS
	_spirit_curve.append(run.spirit)
	# While a question is open the battle runs at question_time_scale, so the player spends more
	# time than run.time on each one.
	var wall: float = run.time + _questions * float(_spec["answer_seconds"]) * (1.0 - _question_scale())
	return {
		"policy": policy, "map": run.map_id, "result": String(run.phase), "wave": run.wave,
		"lives": run.lives, "stars": run.stars, "seconds": snappedf(run.time, 0.1),
		"wall_seconds": snappedf(wall, 0.1), "without_question": _unasked,
		"spirit_curve": _spirit_curve, "questions": _questions, "right": _right,
		"shields_broken": int(run.stats["shields_broken"]), "towers_lost": int(run.stats["towers_lost"]),
		"abilities": int(run.stats["abilities_cast"]), "towers": run.towers.size(), "leaks": _leaks,
		"tiers": _tiers(run), "empty_pads": run.pads().size() - _standing(run),
		"timeline": " ".join(_timeline),
		"income": {"breaks": _income["breaks"], "kills": _income["kills"],
			"other": int(_income["other"]) - int(_income["breaks"]) - int(_income["kills"])},
	}


## Standing towers by tier: [tier 1, tier 2, tier 3].
static func _tiers(run: Run) -> Array[int]:
	var out: Array[int] = [0, 0, 0]
	for t: Tower in run.towers:
		if not t.ruined:
			out[t.tier - 1] += 1
	return out


static func _standing(run: Run) -> int:
	var n: int = 0
	for t: Tower in run.towers:
		if not t.ruined:
			n += 1
	return n


func _step(run: Run) -> void:
	var events: Array[Dictionary] = run.step()
	if on_events.is_valid():
		on_events.call(events)
	for e: Dictionary in events:
		if str(e["type"]) == "wave_prepare":
			_spirit_curve.append(run.spirit)
			_timeline.append("p%d@%d" % [int(e["wave"]), int(run.time)])
		elif str(e["type"]) == "wave_start":
			_timeline.append("s%d@%d" % [int(e["wave"]), int(run.time)])
		elif str(e["type"]) == "leaked":
			var key: String = "w%d %s" % [int(e["wave"]), e["kind"]]
			_leaks[key] = int(_leaks.get(key, 0)) + 1
		elif str(e["type"]) == "shield_broken":
			_income["breaks"] = int(_income["breaks"]) + int(e["spirit"])
		elif str(e["type"]) == "killed":
			_income["kills"] = int(_income["kills"]) + int(e["spirit"])
		elif str(e["type"]) == "spirit" and int(e["delta"]) > 0:
			_income["other"] = int(_income["other"]) + int(e["delta"])


## Asks the plan's question and acts on the answer, or acts without a question when no word has
## one to spare. False when nothing could be done.
func _ask_and_act(run: Run, plan: Dictionary) -> bool:
	var action: StringName = plan["action"]
	var ctx: Dictionary = plan["context"]
	var question: Dictionary = Tasks.for_action(action, run, ctx, run.asked)
	if question.is_empty():
		var reason: String = "no_question"
		match action:
			&"build":
				reason = run.build(str(ctx["pad_id"]), str(ctx["tower_id"]), true)
			&"upgrade":
				reason = run.upgrade(int(ctx["tower_uid"]), str(ctx.get("branch", "")), true)
			&"repair":
				reason = run.repair(int(ctx["tower_uid"]), true)
			&"cast":
				reason = run.cast(int(ctx["tower_uid"]), true)
		if reason == "":
			_unasked += 1
		return reason == ""
	var item: String = str(question["item"])
	if action == &"break" or action == &"boss":
		if run.spend_focus() != "":
			return false
	run.asked_about(item)
	_questions += 1
	open_item = item
	var open_steps: int = int(roundf(float(_spec["answer_seconds"]) * _question_scale() / Run.STEP))
	for n: int in open_steps:
		_step(run)
		if run.phase != &"prepare" and run.phase != &"wave":
			open_item = ""
			return true
	open_item = ""
	var right: bool = _rng.randf() < float(_spec["accuracy"])
	run.answered(right)
	if right:
		_right += 1
		var charges: Dictionary = Tasks.charges(question)
		for tower_id: String in charges:
			run.charge(tower_id, float(charges[tower_id]))
		match action:
			&"build":
				run.build(str(ctx["pad_id"]), str(ctx["tower_id"]))
			&"upgrade":
				run.upgrade(int(ctx["tower_uid"]), str(ctx.get("branch", "")))
			&"repair":
				run.repair(int(ctx["tower_uid"]))
			&"break", &"boss":
				run.break_shield(int(ctx["yokai_uid"]))
			&"cast":
				run.cast(int(ctx["tower_uid"]))
		return true
	var wait: float = Rules.current.num("wrong_cooldown")
	match action:
		&"build":
			run.cooldown("build", str(ctx["pad_id"]), wait)
		&"upgrade":
			run.cooldown("upgrade", str(ctx["tower_uid"]), wait)
		&"repair":
			run.cooldown("repair", str(ctx["tower_uid"]), wait)
		&"break", &"boss":
			run.mark_missed(item)
			run.break_failed(int(ctx["yokai_uid"]))
	return true


## What a sensible player does next. In Prepare: repair, then spend spirit on towers. In a wave:
## stop what is about to leak, cast when it pays, then break any shield left.
func _decide(run: Run) -> Dictionary:
	if run.phase == &"prepare":
		var repair: Dictionary = _repair_plan(run)
		if not repair.is_empty():
			return repair
		return _best_purchase(run)
	if run.phase != &"wave":
		return {}
	var breaking: bool = bool(_spec["breaks"])
	if breaking:
		var urgent: Yokai = _shield_target(run, 0.6)
		if urgent != null:
			return {"action": &"break", "context": {"yokai_uid": urgent.uid}}
	var caster: Tower = _caster(run)
	if caster != null:
		return {"action": &"cast", "context": {"tower_uid": caster.uid}}
	if breaking:
		var any: Yokai = _shield_target(run, 0.0)
		if any != null:
			return {"action": &"break", "context": {"yokai_uid": any.uid}}
	return {}


## A confident player calls the next wave early when the board is under control: everything has
## spawned, nothing is past half way, and focus is ready for the newcomers.
func _safe_to_call(run: Run) -> bool:
	if not bool(_spec["calls"]) or run.can_call_next_wave() != "" or run.focus < float(run.focus_max) - 0.5:
		return false
	# Calling skips the next Prepare, so only with nothing worth buying in it.
	if run.wave < 2 or run.spirit >= CALL_BELOW_SPIRIT:
		return false
	for y: Yokai in run.yokai:
		if run.progress(y) > 0.5 or y.shield_layers > 0 or y.is_boss():
			return false
	return true


func _repair_plan(run: Run) -> Dictionary:
	for t: Tower in run.towers:
		if t.ruined or t.hp > t.max_hp * 0.6:
			continue
		var asks: bool = _asks(run, &"repair", {"tower_uid": t.uid})
		if run.can("repair", str(t.uid), not asks) == "":
			return {"action": &"repair", "context": {"tower_uid": t.uid}}
	return {}


func _shield_target(run: Run, min_progress: float) -> Yokai:
	var best: Yokai = null
	for y: Yokai in run.yokai:
		if y.shield_layers <= 0 or not Tasks.can_ask(y.item, run.asked) or run.can("break", str(y.uid)) != "":
			continue
		var p: float = run.progress(y) + (0.2 if y.is_boss() else 0.0)
		if p < min_progress:
			continue
		if best == null or p > run.progress(best) + (0.2 if best.is_boss() else 0.0):
			best = y
	return best


func _caster(run: Run) -> Tower:
	var threats: int = 0
	var boss: bool = false
	for y: Yokai in run.yokai:
		if not y.illusion:
			threats += 1
			boss = boss or y.is_boss()
	var lead: Yokai = run.leading_yokai()
	if lead == null or run.progress(lead) < 0.3 or (threats < 3 and not boss):
		return null
	for t: Tower in run.towers:
		if run.can("cast", str(t.uid)) == "":
			return t
	return null


## The build or upgrade that adds the most useful damage per spirit: damage per second against
## the coming wave's resistances, on a pad weighed by how much path it covers. Rising tower
## prices make upgrades the better buy after a few towers, and poor pads are left empty.
func _best_purchase(run: Run) -> Dictionary:
	var need: Dictionary = _type_need(run)
	var best: Dictionary = {}
	var best_value: float = 0.0
	var asks_build: bool = _asks(run, &"build", {})
	for tower_id: String in Rules.current.towers:
		if not _loadout.has_tower(tower_id):
			continue
		var spec: Dictionary = Rules.current.tower(tower_id)
		var dps: float = _dps(spec["tiers"][0]) * float(need[str(spec["damage_type"])])
		for pad_id: String in _pad_order:
			if run.can("build", pad_id + ":" + tower_id, not asks_build) != "":
				continue
			var cost: int = run.build_cost(tower_id, not asks_build, pad_id)
			var value: float = dps * float(_pad_cover[pad_id]) / maxf(1.0, float(cost))
			if value > best_value:
				best_value = value
				best = {"action": &"build", "context": {"pad_id": pad_id, "tower_id": tower_id}}
			break
	for t: Tower in run.towers:
		if t.ruined or t.tier >= 3:
			continue
		var spec: Dictionary = Rules.current.tower(t.tower_id)
		var branch: String = ""
		var next: Dictionary = spec["tiers"][1]
		if t.tier == 2:
			branch = str(PREFERRED_BRANCH[t.tower_id])
			if not _loadout.has_branch(t.tower_id, branch):
				branch = "a"
			next = (spec["tiers"][1] as Dictionary).duplicate()
			next.merge(spec["branches"][branch], true)
		var context: Dictionary = {"tower_uid": t.uid, "branch": branch}
		var asks: bool = _asks(run, &"upgrade", context)
		if run.can("upgrade", str(t.uid) + (":" + branch if branch != "" else ""), not asks) != "":
			continue
		var gain: float = (_dps(next) - _dps(t.stats)) * float(need[String(t.damage_type)]) * float(_pad_cover[t.pad_id])
		var value: float = gain / maxf(1.0, float(run.upgrade_cost(t.uid, branch, not asks)))
		if value > best_value:
			best_value = value
			best = {"action": &"upgrade", "context": context}
	return best


## A rough damage per second of a tier's (or branch's) numbers, for comparing purchases.
static func _dps(stats: Dictionary) -> float:
	var dps: float = float(stats.get("damage", 0.0)) * float(stats.get("rate", 1.0)) * float(stats.get("targets", 1))
	dps *= 1.0 + float(stats.get("splash", 0.0)) / 150.0
	dps *= 1.0 + 0.1 * float(stats.get("chain", 0))
	if bool(stats.get("ignore_shield", false)):
		dps *= 1.5
	if float(stats.get("stun_every", 0.0)) > 0.0 or float(stats.get("slow", 0.0)) > 0.0:
		dps *= 1.2
	return dps + 40.0 * float(stats.get("aura_damage", 0.0))


## How much of each damage type the coming wave's yokai take, 0..1, from their resistances.
static func _type_need(run: Run) -> Dictionary:
	var bodies: int = 0
	var taken: Dictionary = {"physical": 0.0, "spirit": 0.0}
	for card: Dictionary in run.preview():
		var resist: Dictionary = Rules.current.kind(card["kind"]).get("resist", {})
		bodies += int(card["count"])
		for type: String in taken:
			taken[type] = float(taken[type]) + int(card["count"]) * (1.0 - float(resist.get(type, 0.0)))
	for type: String in taken:
		taken[type] = float(taken[type]) / bodies if bodies > 0 else 1.0
	return taken


## Whether the action has a word to ask; without one it costs more (Run "without_question").
func _asks(run: Run, action: StringName, context: Dictionary) -> bool:
	return not Tasks.for_action(action, run, context, run.asked).is_empty()


## Pads by how much path lies within a typical tower's reach, best first; _pad_cover keeps each
## pad's share of the best pad's coverage.
func _rank_pads(run: Run) -> PackedStringArray:
	var reach: float = 250.0
	var scores: Array = []
	var pads: Dictionary = run.pads()
	for pad_id: String in pads:
		var at: Vector2 = pads[pad_id]
		var covered: float = 0.0
		for p: int in run.path_count():
			var d: float = 0.0
			while d < run.path_length(p):
				if run.path_position(d, p).distance_to(at) <= reach:
					covered += 1.0
				d += 20.0
		scores.append([covered, pad_id])
	scores.sort_custom(func(a: Array, b: Array) -> bool: return float(a[0]) > float(b[0]) or (float(a[0]) == float(b[0]) and str(a[1]) < str(b[1])))
	var out := PackedStringArray()
	var top: float = maxf(1.0, float(scores[0][0])) if not scores.is_empty() else 1.0
	for s: Array in scores:
		out.append(str(s[1]))
		_pad_cover[str(s[1])] = float(s[0]) / top
	return out


static func _question_scale() -> float:
	return Rules.current.num("question_time_scale")
