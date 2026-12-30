class_name BattleActions extends RefCounted
## What a tap asks and what its answer does (DESIGN.md "Actions and their tasks"). The question
## comes from game/tasks.gd; the effect is a Run command, run only after a right answer, or at
## once without a question when no word has one to spare.
##
##   offer(action, context, asked) → the task a menu's action will ask (prefetch it), or {}
##   ask(action, context, asked)   → {action, context, task, without_question} or {refused: reason}
##   settle(req, right)            → the combo, ability charge and, when wrong, the cost
##   apply(req)                    → the command itself ("" or a reason), when the answer lands
##
## `asked` is run.asked: the questions already asked per word. Build, upgrade and repair wait for
## Prepare ("not_prepare"). A break needs a focus charge to be asked ("no_focus" without one) and
## spends it when its answer is graded, right or wrong: a request that fails or a question closed
## with the cross costs nothing.

const NO_QUESTION_ACTIONS: Array[StringName] = [&"build", &"upgrade", &"cast", &"repair"]
const BREAKS: Array[StringName] = [&"break", &"boss"]

var run: Run
## The task each menu offered (see offer()), until a pick asks it.
var _offered: Dictionary = {}


func _init(for_run: Run) -> void:
	run = for_run


## The task a menu's action will ask, chosen once when the menu opens so that the question the
## battle prefetches is the very one a pick then asks. Opening the menu again offers the same task
## while it waits (its question is still in the Session's cache). {} when no word has a question
## to spare: the action is then done without one.
func offer(action: StringName, context: Dictionary, asked: Dictionary) -> Dictionary:
	var key: String = _offer_key(action, context)
	if key == "":
		return {}
	if _offered.has(key):
		return _offered[key]
	var task: Dictionary = Tasks.for_action(action, run, context, asked)
	if not task.is_empty():
		_offered[key] = task
	return task


## Whether the action would be done without a question now (Tasks found no word to spare).
func without_question(action: StringName, context: Dictionary, asked: Dictionary) -> bool:
	return NO_QUESTION_ACTIONS.has(action) and _task_for(action, context, asked).is_empty()


func ask(action: StringName, context: Dictionary, asked: Dictionary) -> Dictionary:
	var task: Dictionary = _task_for(action, context, asked)
	var no_question: bool = task.is_empty() and NO_QUESTION_ACTIONS.has(action)
	var reason: String = check(action, context, no_question)
	if reason != "":
		return {"refused": reason}
	if task.is_empty() and not no_question:
		return {"refused": "no_word"}
	_offered.erase(_offer_key(action, context))
	return {"action": action, "context": context, "task": task, "without_question": no_question}


## "" when the action could be done now, else the Run's reason key. A break with no focus charge
## left is refused before anything else is checked.
func check(action: StringName, context: Dictionary, no_question: bool = false) -> String:
	var reason: String = run.can(String(_run_action(action)), command_key(action, context), no_question)
	if reason == "" and BREAKS.has(action) and run.focus < 1.0:
		return "no_focus"
	return reason


## Feeds the answer to the run: a break's focus charge, the combo, every tower's charge (most for the towers whose own
## task it was), and on a wrong answer that action's cost (a cooldown, or the word marked to
## return). Returns the tower ids whose own task it was, when right.
func settle(req: Dictionary, right: bool) -> PackedStringArray:
	run.answered(right)
	var task: Dictionary = req["task"]
	var ctx: Dictionary = req["context"]
	if BREAKS.has(StringName(req["action"])):
		run.spend_focus()
	if right:
		var charges: Dictionary = Tasks.charges(task)
		for tower_id: String in charges:
			run.charge(tower_id, float(charges[tower_id]))
		return own_task_of(task)
	var wait: float = Rules.current.num("wrong_cooldown")
	match StringName(req["action"]):
		&"build":
			run.cooldown("build", str(ctx["pad_id"]), wait)
		&"upgrade":
			run.cooldown("upgrade", str(ctx["tower_uid"]), wait)
		&"repair":
			run.cooldown("repair", str(ctx["tower_uid"]), wait)
		&"break", &"boss":
			run.mark_missed(str(task["item"]))
			run.break_failed(int(ctx["yokai_uid"]))
	return PackedStringArray()


## The command of a right answer (or of a pick without a question). "" when it happened, else the
## reason it could not any more (the yokai is gone, spirit was spent meanwhile).
func apply(req: Dictionary) -> String:
	var ctx: Dictionary = req["context"]
	var no_question: bool = bool(req.get("without_question", false))
	match StringName(req["action"]):
		&"build":
			return run.build(str(ctx["pad_id"]), str(ctx["tower_id"]), no_question)
		&"upgrade":
			return run.upgrade(int(ctx["tower_uid"]), str(ctx.get("branch", "")), no_question)
		&"break", &"boss":
			return run.break_shield(int(ctx["yokai_uid"]))
		&"cast":
			return run.cast(int(ctx["tower_uid"]), no_question)
		&"repair":
			return run.repair(int(ctx["tower_uid"]), no_question)
	return "unknown_action"


## The towers whose ability is charged by this kind of question (their own task).
static func own_task_of(task: Dictionary) -> PackedStringArray:
	var out := PackedStringArray()
	for id: String in Rules.current.towers:
		var own: Dictionary = Rules.current.towers[id]["task"]
		if str(own["skill"]) == str(task.get("skill", "")) and str(own["form"]) == str(task.get("form", "")):
			out.append(id)
	return out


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
		&"cast", &"repair":
			return str(context.get("tower_uid", 0))
	return ""


func _task_for(action: StringName, context: Dictionary, asked: Dictionary) -> Dictionary:
	var offered: Dictionary = _offered.get(_offer_key(action, context), {})
	if not offered.is_empty():
		return offered
	if action == &"repair":
		return Tasks.for_action(&"repair", run, context, asked)
	return Tasks.for_action(action, run, context, asked)


## Menus offer one task per kind of question: any build asks the same task whatever the pad or
## tower, and an upgrade asks by the tier it leads to. Breaks and casts are asked on the tap.
func _offer_key(action: StringName, context: Dictionary) -> String:
	match action:
		&"build":
			return "build"
		&"repair":
			return "repair"
		&"upgrade":
			var t: Tower = run.find_tower(int(context.get("tower_uid", 0)))
			return "upgrade:%d" % t.tier if t != null else ""
	return ""


static func _run_action(action: StringName) -> StringName:
	return &"break" if action == &"boss" else action
