extends Node
## Autoload Session: one game session per run (docs/ext-api.md "Starting a session" onwards).
##
## prefetch() asks a question ahead so ask() can return it at once when the player taps. At most
## one question per item+skill+form waits in the cache, and every request counts towards the
## server's cap of questions per item, so prefetching never spends a word's questions.

const APP := "yashiro"
const SKILLS: Array[String] = ["meaning", "reading", "recall"]
const FORMS: Array[String] = ["choice", "typed"]
const MIX := "mixed"
const OPTIONS := 4
const MAX_QUESTIONS_PER_ITEM := 6

## A question request is about to go to the server (an ask() that found nothing prefetched, or a
## prefetch). The battle counts it in Run.asked.
signal question_requested(item: String)
## That request surely issued nothing (429, or it was never sent): the count goes back, here and
## in Run.asked, or the battle would think the item has fewer questions left than it has.
signal question_returned(item: String)

var api: Node
var session_id: String = ""
var items: Array[ItemInfo] = []
## The error of the last start() that returned no items.
var last_error: Dictionary = {}

var _asked: Dictionary[String, int] = {}
var _cached: Dictionary[String, Dictionary] = {}
var _in_flight: Dictionary[String, Flight] = {}
## Bumped whenever the session is replaced or dropped, so a reply that arrives later can tell it
## belongs to a session that is gone.
var _generation: int = 0


## A prefetch on its way. Its own object, so an ask() waiting on it resumes outside the session
## node's signal emission (a node cannot be freed while it emits).
class Flight extends RefCounted:
	signal landed


func _ready() -> void:
	if api == null:
		api = get_node("/root/Api")


## Without deck_ids the server deals from the learner's own decks.
func start(size: int = 30, deck_ids: PackedStringArray = PackedStringArray()) -> Array[ItemInfo]:
	_reset()
	var body := {"size": size, "skills": SKILLS, "forms": FORMS, "mix": MIX, "app": APP}
	if not deck_ids.is_empty():
		body["deck_ids"] = Array(deck_ids)
	var reply: Dictionary = await api.request(HTTPClient.METHOD_POST, "/sessions", body)
	if reply.has("error"):
		last_error = reply
		return items
	session_id = str(reply.get("session_id", ""))
	for entry: Variant in reply.get("items", []):
		if entry is Dictionary:
			items.append(ItemInfo.from_session(entry))
	return items


## The question, without its answer key. Returns a prefetched one at once, or waits for the
## prefetch of the same question that is still on its way.
func ask(item: String, skill: String, form: String) -> Dictionary:
	var key := _key(item, skill, form)
	if _in_flight.has(key):
		await _in_flight[key].landed
	if _cached.has(key):
		var question: Dictionary = _cached[key]
		_cached.erase(key)
		return question
	return await _request_question(item, skill, form)


func prefetch(item: String, skill: String, form: String) -> void:
	var key := _key(item, skill, form)
	if _in_flight.has(key) or _cached.has(key) or questions_left(item) <= 0 or session_id == "":
		return
	var flight := Flight.new()
	_in_flight[key] = flight
	var for_generation: int = _generation
	var question := await _request_question(item, skill, form)
	if for_generation == _generation:
		_in_flight.erase(key)
		if not question.has("error"):
			_cached[key] = question
	flight.landed.emit()


func is_prefetched(item: String, skill: String, form: String) -> bool:
	return _cached.has(_key(item, skill, form))


## How many more questions this run may ask about the item.
func questions_left(item: String) -> int:
	return MAX_QUESTIONS_PER_ITEM - _asked.get(item, 0)


## Questions asked so far per item, for game/tasks.gd.
func asked_counts() -> Dictionary:
	return _asked.duplicate()


func answer(question_id: String, option_id: String = "", text: String = "") -> Dictionary:
	var body := {"question_id": question_id}
	if option_id != "":
		body["option_id"] = option_id
	else:
		body["text"] = text
	return await _post("/answers", body)


func hint(item: String) -> Dictionary:
	return await _post("/hints", {"item": item})


## Rewards, capped, balances. Finishing again returns the same result, so after an error worth
## retrying (no reply, 429, 5xx) the session stays open and finish() may be called again.
func finish() -> Dictionary:
	var for_generation: int = _generation
	var reply := await _post("/finish", null)
	if for_generation == _generation and not _retryable(reply):
		_reset()
	return reply


static func _retryable(reply: Dictionary) -> bool:
	if not reply.has("error"):
		return false
	var status: int = reply["error"]
	return status == ApiTransport.NETWORK_ERROR or status == 429 or status >= 500


## Counted before it is sent, so prefetches side by side cannot pass the cap together; given back
## only when the server surely issued nothing. No reply after sending keeps the count: the
## question may exist on the server and count towards its cap.
func _request_question(item: String, skill: String, form: String) -> Dictionary:
	_asked[item] = _asked.get(item, 0) + 1
	question_requested.emit(item)
	var for_generation: int = _generation
	var reply := await _post("/questions", {"item": item, "skill": skill, "form": form, "options": OPTIONS})
	if for_generation == _generation and _issued_nothing(reply):
		_asked[item] -= 1
		question_returned.emit(item)
	return reply


static func _issued_nothing(reply: Dictionary) -> bool:
	return reply.get("error", -1) == 429 or reply.get("sent", true) == false


func _post(path: String, body: Variant) -> Dictionary:
	if session_id == "":
		return {"error": 404, "detail": tr("CLIENT_NO_SESSION"), "sent": false}
	return await api.request(HTTPClient.METHOD_POST, "/sessions/%s%s" % [session_id.uri_encode(), path], body)


func _reset() -> void:
	_generation += 1
	session_id = ""
	items = []
	last_error = {}
	_asked.clear()
	_cached.clear()
	_in_flight.clear()


static func _key(item: String, skill: String, form: String) -> String:
	return "%s|%s|%s" % [item, skill, form]
