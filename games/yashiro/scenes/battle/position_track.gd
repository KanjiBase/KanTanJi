class_name PositionTrack extends RefCounted
## Where each yokai was before and after the last sim step, so drawing can blend between them
## (the sim steps at 30 Hz; the screen may draw at any rate and at 0.4× speed while a question is
## open). A yokai seen for the first time starts where it is, never sliding in from (0, 0).

var _before: Dictionary = {}
var _after: Dictionary = {}
var _stamp: Dictionary = {}
var _step: int = 0


## Call after each run.step().
func record(yokai: Array[Yokai]) -> void:
	_step += 1
	for y: Yokai in yokai:
		var uid: int = y.uid
		if _after.has(uid):
			_before[uid] = _after[uid]
		else:
			_before[uid] = y.position
		_after[uid] = y.position
		_stamp[uid] = _step
	if _stamp.size() > yokai.size():
		_forget_missing()


func has(uid: int) -> bool:
	return _after.has(uid)


## Between the last two steps: alpha 0 is the step before, 1 the latest.
func at(uid: int, alpha: float) -> Vector2:
	var to: Vector2 = _after.get(uid, Vector2.ZERO)
	var from: Vector2 = _before.get(uid, to)
	return from.lerp(to, clampf(alpha, 0.0, 1.0))


## The direction of the last step's movement along x: -1, 0 or 1.
func heading(uid: int) -> int:
	var dx: float = (_after.get(uid, Vector2.ZERO) as Vector2).x - (_before.get(uid, Vector2.ZERO) as Vector2).x
	if absf(dx) < 0.01:
		return 0
	return 1 if dx > 0.0 else -1


func _forget_missing() -> void:
	for uid: int in _stamp.keys():
		if int(_stamp[uid]) != _step:
			_stamp.erase(uid)
			_before.erase(uid)
			_after.erase(uid)
