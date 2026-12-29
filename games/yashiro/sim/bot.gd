class_name Bot extends RefCounted
## Plays a whole run the way a player would, for balance tests and sim/balance.gd. Questions are not
## real: a policy's accuracy decides each answer, and the battle runs on at the question panel's
## speed while one is open.

## The battle's time scale while a question is open (DESIGN.md "The game never stops").
const QUESTION_TIME_SCALE: float = 0.4
const RECHECK_SECONDS: float = 0.25
const POLICIES: Dictionary = {
	"perfect": {"accuracy": 1.0, "answer_seconds": 2.5, "react_seconds": 0.3, "answers": true, "breaks": true},
	"typical": {"accuracy": 0.8, "answer_seconds": 4.0, "react_seconds": 2.0, "answers": true, "breaks": true},
	"no_break": {"accuracy": 1.0, "answer_seconds": 2.5, "react_seconds": 0.3, "answers": true, "breaks": false},
	"lazy": {"accuracy": 0.0, "answer_seconds": 0.0, "react_seconds": 0.0, "answers": false, "breaks": false},
}
const BUILD_ORDER: PackedStringArray = ["archer", "onmyoji", "archer", "monk", "onmyoji", "miko", "archer", "monk", "onmyoji", "archer"]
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
var _spirit_curve: Array[int] = []
var _questions: int = 0
var _right: int = 0
var _unasked: int = 0
var _leaks: Dictionary = {}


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
		if idle > 0.0 or not bool(_spec["answers"]):
			_step(run)
			idle -= Run.STEP
			continue
		var plan: Dictionary = _decide(run)
		if plan.is_empty():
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
	# While a question is open the battle runs at QUESTION_TIME_SCALE, so the player spends more
	# time than run.time on each one.
	var wall: float = run.time + _questions * float(_spec["answer_seconds"]) * (1.0 - QUESTION_TIME_SCALE)
	return {
		"policy": policy, "map": run.map_id, "result": String(run.phase), "wave": run.wave,
		"lives": run.lives, "stars": run.stars, "seconds": snappedf(run.time, 0.1),
		"wall_seconds": snappedf(wall, 0.1), "without_question": _unasked,
		"spirit_curve": _spirit_curve, "questions": _questions, "right": _right,
		"shields_broken": int(run.stats["shields_broken"]), "towers_lost": int(run.stats["towers_lost"]),
		"abilities": int(run.stats["abilities_cast"]), "towers": run.towers.size(), "leaks": _leaks,
	}


func _step(run: Run) -> void:
	var events: Array[Dictionary] = run.step()
	if on_events.is_valid():
		on_events.call(events)
	for e: Dictionary in events:
		if str(e["type"]) == "wave_prepare":
			_spirit_curve.append(run.spirit)
		elif str(e["type"]) == "leaked":
			var key: String = "w%d %s" % [int(e["wave"]), e["kind"]]
			_leaks[key] = int(_leaks.get(key, 0)) + 1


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
			&"cast":
				reason = run.cast(int(ctx["tower_uid"]), true)
		if reason == "":
			_unasked += 1
		return reason == ""
	var item: String = str(question["item"])
	run.asked_about(item)
	_questions += 1
	open_item = item
	var open_steps: int = int(roundf(float(_spec["answer_seconds"]) * QUESTION_TIME_SCALE / Run.STEP))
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
		&"break", &"boss":
			run.mark_missed(item)
	return true


## What a sensible player does next: stop what is about to leak, spend spirit, cast when it pays,
## then break any shield left.
func _decide(run: Run) -> Dictionary:
	var breaking: bool = run.phase == &"wave" and bool(_spec["breaks"])
	if breaking:
		var urgent: Yokai = _shield_target(run, 0.7)
		if urgent != null:
			return {"action": &"break", "context": {"yokai_uid": urgent.uid}}
	var build: Dictionary = _build_plan(run)
	if not build.is_empty():
		return build
	var upgrade: Dictionary = _upgrade_plan(run)
	if not upgrade.is_empty():
		return upgrade
	if breaking:
		var soon: Yokai = _shield_target(run, 0.4)
		if soon != null:
			return {"action": &"break", "context": {"yokai_uid": soon.uid}}
	if run.phase == &"wave":
		var caster: Tower = _caster(run)
		if caster != null:
			return {"action": &"cast", "context": {"tower_uid": caster.uid}}
	if run.phase == &"wave" and bool(_spec["breaks"]):
		var any: Yokai = _shield_target(run, 0.0)
		if any != null:
			return {"action": &"break", "context": {"yokai_uid": any.uid}}
	return {}


func _shield_target(run: Run, min_progress: float) -> Yokai:
	var best: Yokai = null
	for y: Yokai in run.yokai:
		if y.shield_layers <= 0 or not Tasks.can_ask(y.item, run.asked):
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


func _build_plan(run: Run) -> Dictionary:
	var built: int = 0
	for t: Tower in run.towers:
		if not t.ruined:
			built += 1
	var tower_id: String = BUILD_ORDER[built % BUILD_ORDER.size()]
	if not _loadout.has_tower(tower_id):
		tower_id = "archer" if built % 2 == 0 else "onmyoji"
	# Which word a build asks does not depend on the pad.
	var asks: bool = _asks(run, &"build", {})
	for pad_id: String in _pad_order:
		if run.can("build", pad_id + ":" + tower_id, not asks) == "":
			return {"action": &"build", "context": {"pad_id": pad_id, "tower_id": tower_id}}
	return {}


## Whether the action has a word to ask; without one it costs more (Run "without_question").
func _asks(run: Run, action: StringName, context: Dictionary) -> bool:
	return not Tasks.for_action(action, run, context, run.asked).is_empty()


func _upgrade_plan(run: Run) -> Dictionary:
	var best: Tower = null
	for t: Tower in run.towers:
		if t.ruined or t.tier >= 3:
			continue
		if best == null or t.tier < best.tier:
			best = t
	if best == null:
		return {}
	var branch: String = ""
	if best.tier == 2:
		branch = str(PREFERRED_BRANCH[best.tower_id])
		if not _loadout.has_branch(best.tower_id, branch):
			branch = "a"
	var key: String = str(best.uid) + (":" + branch if branch != "" else "")
	var context: Dictionary = {"tower_uid": best.uid, "branch": branch}
	if run.can("upgrade", key, not _asks(run, &"upgrade", context)) != "":
		return {}
	return {"action": &"upgrade", "context": context}


## Pads by how much path lies within a typical tower's reach, best first.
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
	for s: Array in scores:
		out.append(str(s[1]))
	return out
