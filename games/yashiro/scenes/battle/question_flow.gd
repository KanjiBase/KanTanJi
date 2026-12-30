class_name QuestionFlow extends RefCounted
## The question panel's states, without drawing: one question at a time, from the tap that asks
## it to the moment the panel closes. The panel (question_panel.gd) shows what this says.
##
##   CLOSED → begin() → LOADING → loaded() → OPEN → choose()/submit() → CHECKING → graded()
##   → RIGHT (RIGHT_SECONDS) or WRONG (the solution, WRONG_SECONDS) → CLOSED
## A failed request, or cancel() while OPEN, goes straight back to CLOSED with no effect.

enum State { CLOSED, LOADING, OPEN, CHECKING, RIGHT, WRONG }

const RIGHT_SECONDS: float = 0.6
const WRONG_SECONDS: float = 1.2
## A grade of at least this is a right answer for the game (typed answers one character off get 0.5).
const RIGHT_CREDIT: float = 0.5
const CHOICE_KEYS: Array[Key] = [KEY_1, KEY_2, KEY_3, KEY_4]
const LETTER_KEYS: Array[Key] = [KEY_A, KEY_B, KEY_C, KEY_D]

var state: State = State.CLOSED
## What was tapped: {action, context, task: {skill, form, item}}.
var request: Dictionary = {}
var question: Dictionary = {}
## The server's grade: {credit, solution: {surface, reading, meaning, correct_option_id}}.
var result: Dictionary = {}
var chosen_option: String = ""
var typed_text: String = ""
## The error of the request that closed the panel, {} otherwise.
var error: Dictionary = {}
var _left: float = 0.0


func is_busy() -> bool:
	return state != State.CLOSED


## The battle's time scale: full speed with the panel closed, slowed while it is up.
func time_scale(calm: bool) -> float:
	return 1.0 if state == State.CLOSED else GameSettings.question_scale(calm)


func begin(req: Dictionary) -> bool:
	if state != State.CLOSED:
		return false
	request = req
	question = {}
	result = {}
	chosen_option = ""
	typed_text = ""
	error = {}
	state = State.LOADING
	return true


func loaded(reply: Dictionary) -> void:
	if state != State.LOADING:
		return
	if reply.has("error"):
		_fail(reply)
		return
	question = reply
	state = State.OPEN


func is_typed() -> bool:
	return str(question.get("form", "")) == "typed"


func options() -> Array:
	return question.get("options", [])


## The option id picked by its index, or "" when no choice is open or the index is out of range.
func choose(index: int) -> String:
	if state != State.OPEN or is_typed() or index < 0 or index >= options().size():
		return ""
	chosen_option = str(options()[index]["id"])
	state = State.CHECKING
	return chosen_option


## The final kana sent for a typed answer, or "" when nothing can be sent.
func submit(raw: String) -> String:
	if state != State.OPEN or not is_typed():
		return ""
	var kana: String = Romaji.to_kana(raw.strip_edges(), true)
	if kana == "":
		return ""
	typed_text = kana
	state = State.CHECKING
	return kana


func graded(reply: Dictionary) -> void:
	if state != State.CHECKING:
		return
	if reply.has("error"):
		_fail(reply)
		return
	result = reply
	if is_right():
		state = State.RIGHT
		_left = RIGHT_SECONDS
	else:
		state = State.WRONG
		_left = WRONG_SECONDS


func is_right() -> bool:
	return float(result.get("credit", 0.0)) >= RIGHT_CREDIT


## Full credit: no solution to show.
func is_perfect() -> bool:
	return float(result.get("credit", 0.0)) >= 1.0


func solution() -> Dictionary:
	var s: Variant = result.get("solution", {})
	return s if s is Dictionary else {}


func correct_option() -> String:
	var id: Variant = solution().get("correct_option_id")
	return str(id) if id != null else ""


func cancel() -> bool:
	if state != State.OPEN and state != State.LOADING:
		return false
	state = State.CLOSED
	return true


## Advances the result display in real seconds; true on the tick it closes.
func tick(real_seconds: float) -> bool:
	if state != State.RIGHT and state != State.WRONG:
		return false
	_left -= real_seconds
	if _left > 0.0:
		return false
	state = State.CLOSED
	return true


## 0..3 for the keys 1–4 and A–D, -1 for any other key.
static func key_index(keycode: Key) -> int:
	var i: int = CHOICE_KEYS.find(keycode)
	if i >= 0:
		return i
	return LETTER_KEYS.find(keycode)


func _fail(reply: Dictionary) -> void:
	error = reply
	state = State.CLOSED
