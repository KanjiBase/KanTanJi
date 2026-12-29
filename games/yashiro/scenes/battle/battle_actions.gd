class_name BattleActions extends RefCounted
## What a tap asks and what its answer does (DESIGN.md "Actions and their tasks"). The question
## comes from game/tasks.gd; the effect is a Run command, run only after a right answer.
##
##   ask(action, context, asked) → {action, context, task} or {refused: reason}
##   settle(req, right)          → the combo, ability charge and, when wrong, the cost
##   apply(req)                  → the command itself ("" or a reason), when the answer lands

var run: Run
## Cooldowns this scene started, "action:key" → seconds left, so pads and towers can show them.
## Run keeps the authoritative ones; these tick with the same sim steps.
var cooldowns: Dictionary = {}


func _init(for_run: Run) -> void:
	run = for_run


func ask(action: StringName, context: Dictionary, asked: Dictionary) -> Dictionary:
	var reason: String = check(action, context)
	if reason != "":
		return {"refused": reason}
	var task: Dictionary = Tasks.for_action(action, run, context, asked)
	if task.is_empty():
		return {"refused": "no_word"}
	return {"action": action, "context": context, "task": task}


## "" when the action could be done now, else the Run's reason key.
func check(action: StringName, context: Dictionary) -> String:
	return run.can(String(_run_action(action)), command_key(action, context))


## Feeds the answer to the run: the combo, the charge of the towers whose task it was, and on a
## wrong answer that action's cost (a cooldown, or the word marked to return).
func settle(req: Dictionary, right: bool) -> PackedStringArray:
	run.answered(right)
	var task: Dictionary = req["task"]
	var ctx: Dictionary = req["context"]
	var charged := PackedStringArray()
	if right:
		charged = Tasks.towers_charged_by(str(task["skill"]), str(task["form"]))
		for tower_id: String in charged:
			run.charge(tower_id, float(Rules.current.tower(tower_id)["ability"]["charge_per_answer"]))
		return charged
	var wait: float = Rules.current.num("wrong_cooldown")
	match StringName(req["action"]):
		&"build":
			_cool("build", str(ctx["pad_id"]), wait)
		&"upgrade":
			_cool("upgrade", str(ctx["tower_uid"]), wait)
		&"break", &"boss":
			run.mark_missed(str(task["item"]))
	return charged


## The command of a right answer. "" when it happened, else the reason it could not any more
## (the yokai is gone, spirit was spent meanwhile).
func apply(req: Dictionary) -> String:
	var ctx: Dictionary = req["context"]
	match StringName(req["action"]):
		&"build":
			return run.build(str(ctx["pad_id"]), str(ctx["tower_id"]))
		&"upgrade":
			return run.upgrade(int(ctx["tower_uid"]), str(ctx.get("branch", "")))
		&"break", &"boss":
			return run.break_shield(int(ctx["yokai_uid"]))
		&"cast":
			return run.cast(int(ctx["tower_uid"]))
	return "unknown_action"


func tick(seconds: float) -> void:
	for key: String in cooldowns.keys():
		var left: float = float(cooldowns[key]) - seconds
		if left <= 0.0:
			cooldowns.erase(key)
		else:
			cooldowns[key] = left


func cooldown_left(action: String, key: String) -> float:
	return float(cooldowns.get(action + ":" + key, 0.0))


static func command_key(action: StringName, context: Dictionary) -> String:
	match action:
		&"build":
			var tower_id: String = str(context.get("tower_id", ""))
			return str(context.get("pad_id", "")) + (":" + tower_id if tower_id != "" else "")
		&"upgrade":
			var branch: String = str(context.get("branch", ""))
			return str(context.get("tower_uid", 0)) + (":" + branch if branch != "" else "")
		&"break", &"boss":
			return str(context.get("yokai_uid", 0))
		&"cast":
			return str(context.get("tower_uid", 0))
	return ""


static func _run_action(action: StringName) -> StringName:
	return &"break" if action == &"boss" else action


func _cool(action: String, key: String, seconds: float) -> void:
	run.cooldown(action, key, seconds)
	cooldowns[action + ":" + key] = seconds
