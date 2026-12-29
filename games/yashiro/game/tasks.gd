class_name Tasks extends RefCounted
## Which question an action asks (DESIGN.md "Actions and their tasks"). Pure: reads the run, never
## changes it.

## The server allows this many questions about one item in a session (docs/ext-api.md).
const MAX_PER_ITEM: int = 6

const BREAK: Dictionary = {"skill": "meaning", "form": "choice"}
const BUILD: Dictionary = {"skill": "recall", "form": "choice"}
const UPGRADE_TIER_2: Dictionary = {"skill": "reading", "form": "choice"}
const UPGRADE_TIER_3: Dictionary = {"skill": "reading", "form": "typed"}
const BOSS_STAGE_1: Dictionary = {"skill": "reading", "form": "choice"}
const BOSS_STAGE_2: Dictionary = {"skill": "meaning", "form": "choice"}


## → {"skill", "form", "item"} or {} when no word fits. `asked` is item → questions asked so far.
static func for_action(action: StringName, run: Run, context: Dictionary, asked: Dictionary) -> Dictionary:
	match action:
		&"break":
			var y: Yokai = run.find_yokai(int(context.get("yokai_uid", 0)))
			if y == null or y.shield_layers <= 0:
				return {}
			if y.is_boss():
				return for_action(&"boss", run, context, asked)
			return _about(BREAK, y.item, run, asked)
		&"boss":
			var boss: Yokai = run.find_yokai(int(context.get("yokai_uid", 0)))
			if boss == null or boss.shield_layers <= 0:
				return {}
			return _about(BOSS_STAGE_1 if boss_stage(boss) == 1 else BOSS_STAGE_2, boss.item, run, asked)
		&"build":
			return _pick(BUILD, [run.scouting_words(), run.weakest_words()], asked)
		&"upgrade":
			var t: Tower = run.find_tower(int(context.get("tower_uid", 0)))
			if t == null or t.ruined or t.tier >= 3:
				return {}
			if t.tier == 1:
				return _pick(UPGRADE_TIER_2, [run.scouting_words(), run.weakest_words()], asked)
			return _pick(UPGRADE_TIER_3, [run.weakest_words()], asked)
		&"cast":
			var caster: Tower = run.find_tower(int(context.get("tower_uid", 0)))
			if caster == null or caster.ruined:
				return {}
			var task: Dictionary = Rules.current.tower(caster.tower_id)["task"]
			var lead := PackedStringArray()
			var leader: Yokai = _leading_with_word(run)
			if leader != null:
				lead.append(leader.item)
			return _pick(task, [lead, run.scouting_words(), run.weakest_words()], asked)
	return {}


## Stage 1 (reading) while more than one layer is left, stage 2 (meaning) for the last one.
static func boss_stage(y: Yokai) -> int:
	return 1 if y.shield_layers > 1 else 2


## What a right answer to `question` ({skill, form, …}) charges: tower id → charge, for
## Run.charge(). Every tower type gets the small general charge (rules "answer_charge"); the
## type whose own task this was gets its ability's charge_per_answer on top.
static func charges(question: Dictionary) -> Dictionary:
	var out: Dictionary = {}
	var general: float = Rules.current.num("answer_charge")
	for id: String in Rules.current.towers:
		var spec: Dictionary = Rules.current.towers[id]
		var task: Dictionary = spec["task"]
		var amount: float = general
		if str(task["skill"]) == str(question.get("skill", "")) and str(task["form"]) == str(question.get("form", "")):
			amount += float(spec["ability"]["charge_per_answer"])
		out[id] = amount
	return out


static func can_ask(item: String, asked: Dictionary) -> bool:
	return item != "" and int(asked.get(item, 0)) < MAX_PER_ITEM


static func _about(task: Dictionary, item: String, run: Run, asked: Dictionary) -> Dictionary:
	if run.item_info(item) == null or not can_ask(item, asked):
		return {}
	return {"skill": task["skill"], "form": task["form"], "item": item}


## From the first group that still has a word to ask, the word asked least often (the earlier on
## a tie), so questions spread over the words.
static func _pick(task: Dictionary, groups: Array[PackedStringArray], asked: Dictionary) -> Dictionary:
	for candidates: PackedStringArray in groups:
		var best: String = ""
		var best_count: int = MAX_PER_ITEM
		for item: String in candidates:
			var n: int = int(asked.get(item, 0))
			if n < best_count:
				best = item
				best_count = n
		if best != "":
			return {"skill": task["skill"], "form": task["form"], "item": best}
	return {}


static func _leading_with_word(run: Run) -> Yokai:
	var best: Yokai = null
	for y: Yokai in run.yokai:
		if y.item != "" and not y.dead and (best == null or run.progress(y) > run.progress(best)):
			best = y
	return best
